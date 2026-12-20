"""Offline entry feasibility for a hypothetical top-of-book limit buy."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
import gzip
import json
from pathlib import Path

from H2X_HOURLY_DOUBLE.intrahour_cycle import DEFAULT_MAX_POSITION_FRACTION, DEFAULT_MAX_RISK_FRACTION
from H2X_HOURLY_DOUBLE.quantity_feasibility import assess


FEE = Decimal("0.001")
STOP_DISTANCE = Decimal("0.0025")


def _timestamp(value):
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() != timedelta(0):
        raise ValueError("quote evidence requires UTC timestamps")
    return timestamp


def _book_prices(quote):
    bid, ask, bid_size, ask_size = (
        Decimal(quote[field]) for field in ("bidPrice", "askPrice", "bidQty", "askQty")
    )
    if any(not value.is_finite() or value <= 0 for value in (bid, ask, bid_size, ask_size)) or bid > ask:
        raise ValueError("invalid top-of-book evidence")
    return bid, ask, bid_size, ask_size


def _price_allowed(price, filters):
    price_filter = filters["PRICE_FILTER"]
    low, high, tick = (Decimal(price_filter[field]) for field in ("minPrice", "maxPrice", "tickSize"))
    if any(not value.is_finite() or value < 0 for value in (low, high, tick)):
        raise ValueError("invalid price filter")
    return not ((low and price < low) or (high and price > high) or (tick and price % tick))


def _entry_status(quote, filters, equity):
    _, ask, _, ask_size = _book_prices(quote)
    if not _price_allowed(ask, filters):
        return "PRICE_FILTER"
    sizing = assess(equity, ask, filters)
    if not sizing["modeled_gate_pass"]:
        return "BUDGET_OR_QUANTITY_FILTER"
    if Decimal(sizing["quantity"]) > ask_size:
        return "DISPLAYED_ASK_TOO_SMALL"
    return "MODELED_ENTRY_FEASIBLE"


def _round_trip(rows, requests, entry_index, filters, capital, latency, max_wait, hold, *, risk_equity=None, decision_quote=None,
                slippage=Decimal(0)):
    _, entered, entry = rows[entry_index]
    entry_bid, entry_ask, _, ask_size = _book_prices(entry)
    bid, ask = (entry_bid, entry_ask) if decision_quote is None else _book_prices(decision_quote)[:2]
    if decision_quote is not None and (entry_ask > ask or not _price_allowed(ask, filters)):
        return "BUY_LIMIT_NOT_MARKETABLE", None
    stop = min(bid, ask * (1 - STOP_DISTANCE))
    entry_factor = (1 + FEE) * (1 + slippage)
    exit_factor = (1 - FEE) * (1 - slippage)
    loss_per_unit = ask * entry_factor - stop * exit_factor
    risk_fraction = Decimal(str(DEFAULT_MAX_RISK_FRACTION))
    risk_cap = (capital if risk_equity is None else risk_equity) * risk_fraction
    if risk_equity is not None:
        risk_fraction = risk_cap / capital
    allocation = min(
        Decimal(str(DEFAULT_MAX_POSITION_FRACTION)),
        risk_fraction * ask * entry_factor / loss_per_unit,
    )
    sizing = assess(capital, ask, filters, allocation=allocation, fee=entry_factor - 1)
    quantity = Decimal(sizing["quantity"])
    if (not sizing["modeled_gate_pass"] or quantity > ask_size
            or quantity * loss_per_unit > risk_cap):
        return "ROUND_TRIP_SIZE_REJECTED", None

    stop_at_entry = decision_quote is not None and entry_bid <= stop
    exit_signal = entered if stop_at_entry else entered + hold
    # A stop is observable only when the lower bid has been received by the collector.
    for index in range(entry_index + 1, len(rows)):
        _, received, quote = rows[index]
        if received >= exit_signal:
            break
        if _book_prices(quote)[0] <= stop:
            exit_signal = received
            break
    index = bisect_left(requests, exit_signal + latency, lo=entry_index + 1)
    if index == len(rows) or rows[index][1] > exit_signal + max_wait:
        return "EXIT_QUOTE_UNAVAILABLE", None

    exit_bid, _, bid_size, _ = _book_prices(rows[index][2])
    notional = exit_bid * quantity
    limits = [filters[name] for name in ("MIN_NOTIONAL", "NOTIONAL") if name in filters]
    if (quantity > bid_size or not _price_allowed(exit_bid, filters)
            or any(notional < Decimal(limit["minNotional"]) for limit in limits)
            or ("NOTIONAL" in filters and notional > Decimal(filters["NOTIONAL"]["maxNotional"]))):
        return "EXIT_FILTER_OR_SIZE_REJECTED", None
    pnl = notional * exit_factor - ask * quantity * entry_factor
    return "MODELED_ROUND_TRIP", (pnl, rows[index][1])


def _prepare_quotes(manifest, quotes):
    evidence = manifest["quote_evidence"]
    if evidence["schema_version"] != 1 or evidence["timestamp_basis"] != "collector_wall_clock_request_interval":
        raise ValueError("unsupported quote evidence")
    symbols = set(manifest["universe_symbols"])
    start = _timestamp(manifest["session_start_utc"])
    end = _timestamp(manifest["paper_cycle"]["cycle_end_utc"])
    filters_received = _timestamp(evidence["exchange_info"]["received_utc"])
    if not _timestamp(evidence["exchange_info"]["request_started_utc"]) <= filters_received <= start < end:
        raise ValueError("invalid filter snapshot or session timing")
    filters = {}
    for row in evidence["exchange_info"]["symbols"]:
        symbol = row["symbol"]
        by_type = {item["filterType"]: item for item in row["filters"]}
        if symbol in filters or len(by_type) != len(row["filters"]):
            raise ValueError("duplicate symbol or filter")
        filters[symbol] = by_type
    if symbols != filters.keys():
        raise ValueError("missing or unexpected symbol filters")

    seen = set()
    timeline = defaultdict(list)
    late_rows = warmup_rows = 0
    for quote in quotes:
        symbol, poll = quote["symbol"], quote["poll_index"]
        requested = _timestamp(quote["request_started_utc"])
        received = _timestamp(quote["received_utc"])
        if symbol not in symbols or type(poll) is not int or not 1 <= poll <= manifest["book_poll_cycles"]:
            raise ValueError("invalid quote identity")
        if (symbol, poll) in seen or requested > received or quote["warmup"] is not (poll == 1):
            raise ValueError("duplicate quote or invalid timing")
        seen.add((symbol, poll))
        if quote["warmup"]:
            warmup_rows += 1
        elif not start <= requested <= received < end:
            late_rows += 1
        else:
            timeline[symbol].append((requested, received, quote))
    if len(seen) != evidence["rows"] or warmup_rows != evidence["warmup_rows"]:
        raise ValueError("manifest quote counts differ from evidence")

    return evidence, symbols, start, end, filters, timeline, late_rows


def audit(manifest, quotes, *, equity="10", latency_ms=250, max_wait_ms=10_000,
          hold_ms=None, probe_window=None):
    if not 0 <= latency_ms < max_wait_ms or (hold_ms is not None and hold_ms <= 0):
        raise ValueError("invalid latency or wait")
    capital = Decimal(equity)
    if not capital.is_finite() or capital <= 0:
        raise ValueError("invalid equity")
    evidence, symbols, start, end, filters, timeline, late_rows = _prepare_quotes(manifest, quotes)

    if probe_window is not None:
        probe_start, probe_end = map(_timestamp, probe_window)
        if probe_start >= probe_end:
            raise ValueError("invalid probe window")

    latency = timedelta(milliseconds=latency_ms)
    max_wait = timedelta(milliseconds=max_wait_ms)
    counts = Counter()
    round_trips = Counter()
    returns = []
    hold = timedelta(milliseconds=hold_ms) if hold_ms is not None else None
    for symbol, rows in timeline.items():
        if probe_window is not None:
            rows = [row for row in rows if probe_start <= row[0] <= row[1] < probe_end]
        rows.sort(key=lambda row: (row[0], row[2]["poll_index"]))
        requests = [row[0] for row in rows]
        for index, (_, signal_available, _) in enumerate(rows):
            # Probe each receipt as a hypothetical decision time. Only future requests may fill it.
            next_index = bisect_left(requests, signal_available + latency, lo=index + 1)
            if next_index == len(rows):
                counts["NO_SUBSEQUENT_QUOTE"] += 1
                continue
            _, received, candidate = rows[next_index]
            if received > signal_available + max_wait:
                counts["QUOTE_TIMEOUT"] += 1
                continue
            status = _entry_status(candidate, filters[symbol], capital)
            counts[status] += 1
            if hold is not None and status in {"MODELED_ENTRY_FEASIBLE", "DISPLAYED_ASK_TOO_SMALL"}:
                exit_status, modeled_close = _round_trip(
                    rows, requests, next_index, filters[symbol], capital, latency, max_wait, hold,
                )
                round_trips[exit_status] += 1
                if modeled_close is not None:
                    returns.append(modeled_close[0])
    receipt_gaps = {}
    for symbol in sorted(symbols):
        receipts = sorted(row[1] for row in timeline.get(symbol, ()))
        boundaries = [start, *receipts, end]
        gaps = [right - left for left, right in zip(boundaries, boundaries[1:])]
        receipt_gaps[symbol] = {
            "rows": len(receipts),
            "max_gap_ms": round(max(gaps).total_seconds() * 1000, 3),
            "gaps_exceeding_wait_limit": sum(gap > max_wait for gap in gaps),
        }
    usable = sum(map(len, timeline.values()))
    expected = evidence["expected_non_warmup_rows"]
    report = {
        "session_id": manifest["session_id"],
        "trigger_source": manifest["trigger_source"],
        "reference_equity_usdt": str(capital),
        "simulated_latency_ms": latency_ms,
        "max_wait_ms": max_wait_ms,
        "expected_non_warmup_rows": expected,
        "usable_non_warmup_rows": usable,
        "missing_expected_rows": max(0, expected - usable),
        "outside_window_rows": late_rows,
        "receipt_gaps_by_symbol": receipt_gaps,
        "outcomes": dict(sorted(counts.items())),
        "execution_verified": False,
    }
    if hold is not None:
        report["standalone_round_trip_probes"] = {
            "hold_ms": hold_ms,
            "stop_distance": str(STOP_DISTANCE),
            "fee_rate_per_side": str(FEE),
            "outcomes": dict(sorted(round_trips.items())),
            "profitable_probes": sum(value > 0 for value in returns),
            "min_pnl_usdt": str(min(returns)) if returns else None,
            "max_pnl_usdt": str(max(returns)) if returns else None,
            "capital_path_reconciled": False,
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("quotes", type=Path)
    parser.add_argument("--hold-ms", type=int, help="Optional standalone round-trip probe holding time")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    with gzip.open(args.quotes, "rt", encoding="utf-8") as handle:
        report = audit(manifest, (json.loads(line) for line in handle), hold_ms=args.hold_ms)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
