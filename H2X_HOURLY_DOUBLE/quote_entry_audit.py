"""Offline entry feasibility for a hypothetical top-of-book limit buy."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
import gzip
import json
from pathlib import Path

from H2X_HOURLY_DOUBLE.quantity_feasibility import assess


def _timestamp(value):
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() != timedelta(0):
        raise ValueError("quote evidence requires UTC timestamps")
    return timestamp


def _entry_status(quote, filters, equity):
    bid, ask, bid_size, ask_size = (
        Decimal(quote[field]) for field in ("bidPrice", "askPrice", "bidQty", "askQty")
    )
    if any(not value.is_finite() or value <= 0 for value in (bid, ask, bid_size, ask_size)) or bid > ask:
        raise ValueError("invalid top-of-book evidence")
    price_filter = filters["PRICE_FILTER"]
    low, high, tick = (Decimal(price_filter[field]) for field in ("minPrice", "maxPrice", "tickSize"))
    if any(not value.is_finite() or value < 0 for value in (low, high, tick)):
        raise ValueError("invalid price filter")
    if (low and ask < low) or (high and ask > high) or (tick and ask % tick):
        return "PRICE_FILTER"
    sizing = assess(equity, ask, filters)
    if not sizing["modeled_gate_pass"]:
        return "BUDGET_OR_QUANTITY_FILTER"
    if Decimal(sizing["quantity"]) > ask_size:
        return "DISPLAYED_ASK_TOO_SMALL"
    return "MODELED_ENTRY_FEASIBLE"


def audit(manifest, quotes, *, equity="10", latency_ms=250, max_wait_ms=10_000):
    if not 0 <= latency_ms < max_wait_ms:
        raise ValueError("invalid latency or wait")
    capital = Decimal(equity)
    if not capital.is_finite() or capital <= 0:
        raise ValueError("invalid equity")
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

    latency = timedelta(milliseconds=latency_ms)
    max_wait = timedelta(milliseconds=max_wait_ms)
    counts = Counter()
    for symbol, rows in timeline.items():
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
            counts[_entry_status(candidate, filters[symbol], capital)] += 1
    usable = sum(map(len, timeline.values()))
    expected = evidence["expected_non_warmup_rows"]
    return {
        "session_id": manifest["session_id"],
        "trigger_source": manifest["trigger_source"],
        "reference_equity_usdt": str(capital),
        "simulated_latency_ms": latency_ms,
        "max_wait_ms": max_wait_ms,
        "expected_non_warmup_rows": expected,
        "usable_non_warmup_rows": usable,
        "missing_expected_rows": max(0, expected - usable),
        "outside_window_rows": late_rows,
        "outcomes": dict(sorted(counts.items())),
        "execution_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("quotes", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    with gzip.open(args.quotes, "rt", encoding="utf-8") as handle:
        report = audit(manifest, (json.loads(line) for line in handle))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
