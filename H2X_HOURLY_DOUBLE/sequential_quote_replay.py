"""Offline one-position reconciliation for caller-supplied, timestamped signal keys."""
from bisect import bisect_left
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from H2X_HOURLY_DOUBLE.quote_entry_audit import _book_prices, _prepare_quotes, _round_trip


def _risk_stop(equity, day_opening, peak):
    if equity <= day_opening * Decimal("0.99"):
        return "DAILY_REALIZED_LOSS"
    if equity <= peak * Decimal("0.97"):
        return "REALIZED_DRAWDOWN"
    return None


def replay_session(manifest, quotes, signal_keys, *, opening_equity="10",
                   day_opening_equity=None, prior_peak_equity=None, hold_ms=5000, slippage_rate="0"):
    """Replay in receipt order; an unresolved exit makes ending equity unknown."""
    if hold_ms <= 0:
        raise ValueError("holding period must be positive")
    slippage = Decimal(slippage_rate)
    if not slippage.is_finite() or not 0 <= slippage < 1:
        raise ValueError("invalid modeled slippage")
    opening = Decimal(opening_equity)
    day_opening = opening if day_opening_equity is None else Decimal(day_opening_equity)
    peak = opening if prior_peak_equity is None else Decimal(prior_peak_equity)
    if (any(not amount.is_finite() or amount <= 0 for amount in (opening, day_opening, peak))
            or peak < opening or peak < day_opening):
        raise ValueError("invalid opening capital state")

    evidence, _, start, end, filters, timeline, late_rows = _prepare_quotes(manifest, quotes)
    if (end - timedelta(microseconds=1)).date() != start.date():
        raise ValueError("a session crossing UTC midnight requires separate daily risk state")
    if late_rows or sum(map(len, timeline.values())) != evidence["expected_non_warmup_rows"]:
        raise ValueError("incomplete session quote evidence")

    decisions = {}
    quote_requests = {}
    for symbol, rows in timeline.items():
        rows.sort(key=lambda row: (row[0], row[2]["poll_index"]))
        quote_requests[symbol] = [row[0] for row in rows]
        for index, (_, received, quote) in enumerate(rows):
            _book_prices(quote)
            decisions[(symbol, quote["poll_index"])] = (received, index)
    keys = list(signal_keys)
    if len(keys) != len(set(keys)) or any(key not in decisions for key in keys):
        raise ValueError("duplicate or unknown signal key")

    latency = timedelta(milliseconds=250)
    max_wait = timedelta(seconds=10)
    hold = timedelta(milliseconds=hold_ms)
    equity = opening
    free_at = start
    counts = Counter()
    trades = []
    stop = _risk_stop(equity, day_opening, peak)
    for symbol, poll in sorted(keys, key=lambda key: (decisions[key][0], key)):
        if stop is not None:
            break

        decision_time, index = decisions[symbol, poll]
        if decision_time <= free_at and free_at != start:
            counts["POSITION_OR_ORDER_ACTIVE"] += 1
            continue
        rows = timeline[symbol]
        requests = quote_requests[symbol]
        entry = bisect_left(requests, decision_time + latency, lo=index + 1)
        deadline = min(decision_time + max_wait, end)
        if entry == len(rows) or rows[entry][1] > deadline:
            free_at = deadline
            counts["ENTRY_QUOTE_UNAVAILABLE"] += 1
            continue
        free_at = rows[entry][1]
        status, close = _round_trip(
            rows, requests, entry, filters[symbol], equity, latency, max_wait, hold,
            risk_equity=min(opening, equity), decision_quote=rows[index][2], slippage=slippage,
        )
        counts[status] += 1
        if close is None:
            if status in {"BUY_LIMIT_NOT_MARKETABLE", "ROUND_TRIP_SIZE_REJECTED"}:
                continue
            stop = status
            break
        pnl, free_at = close
        equity += pnl
        peak = max(peak, equity)
        stop = _risk_stop(equity, day_opening, peak)
        trades.append({
            "symbol": symbol, "signal_poll": poll, "signal_utc": decision_time.isoformat(),
            "entry_utc": rows[entry][1].isoformat(), "exit_utc": free_at.isoformat(),
            "net_pnl_usdt": str(pnl), "modeled_equity_usdt": str(equity),
        })

    unresolved = stop in {"EXIT_QUOTE_UNAVAILABLE", "EXIT_FILTER_OR_SIZE_REJECTED"}
    return {
        "session_id": manifest["session_id"],
        "opening_equity_usdt": str(opening),
        "hold_ms": hold_ms,
        "modeled_slippage_per_side": str(slippage),
        "modeled_ending_equity_usdt": None if unresolved else str(equity),
        "resolved_trade_count": len(trades),
        "outcomes": dict(sorted(counts.items())),
        "stopped_reason": stop,
        "trades": trades,
        "execution_verified": False,
        "signal_causality_verified": False,
    }
