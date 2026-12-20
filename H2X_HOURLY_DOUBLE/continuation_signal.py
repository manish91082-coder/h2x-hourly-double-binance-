"""Preregistered receipt-causal continuation signal for offline research."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from statistics import median

from H2X_HOURLY_DOUBLE.quote_entry_audit import FEE, _book_prices, _entry_status, _prepare_quotes
from H2X_HOURLY_DOUBLE.sequential_quote_replay import replay_session


SLIPPAGE_SENSITIVITY = Decimal("0.0003")
REFERENCE_CAPITAL = Decimal("10")


def propose_signal_keys(manifest, quotes):
    """Return decision-time quote keys, without estimating portfolio returns."""
    evidence, symbols, start, end, filters, timeline, late_rows = _prepare_quotes(manifest, quotes)
    if late_rows or sum(map(len, timeline.values())) != evidence["expected_non_warmup_rows"]:
        raise ValueError("incomplete session quote evidence")
    polls = defaultdict(dict)
    for symbol, rows in timeline.items():
        for _, received, quote in rows:
            _book_prices(quote)
            polls[quote["poll_index"]][symbol] = (received, quote)

    # A common receipt time prevents a selected symbol from borrowing a later panel member.
    panels = []
    for poll, entries in sorted(polls.items()):
        if entries.keys() != symbols:
            continue
        times = {received for received, _ in entries.values()}
        if len(times) == 1:
            panels.append((times.pop(), poll, {symbol: quote for symbol, (_, quote) in entries.items()}))
    panels.sort(key=lambda panel: (panel[0], panel[1]))
    times = [panel[0] for panel in panels]

    minute = timedelta(minutes=1)
    freshness = timedelta(seconds=10)
    # Bound both entry and exit timing, including the full one-minute hold.
    reserve = timedelta(seconds=80, milliseconds=500)
    boundary = start.replace(second=0, microsecond=0)
    if boundary < start:
        boundary += minute
    signals = []
    while boundary + reserve < end:
        index = bisect_left(times, boundary)
        boundary += minute
        if index == len(times) or times[index] > boundary - minute + freshness:
            continue
        observed, poll, current = panels[index]
        if observed + reserve >= end:
            continue
        past_time = observed - minute
        past_index = bisect_right(times, past_time) - 1
        if past_index < 0 or times[past_index] < past_time - freshness:
            continue
        past = panels[past_index][2]
        returns = {}
        for symbol in symbols:
            bid, ask, _, _ = _book_prices(current[symbol])
            past_bid, past_ask, _, _ = _book_prices(past[symbol])
            returns[symbol] = (bid + ask) / (past_bid + past_ask) - 1
        benchmark = median(returns.values())
        if benchmark <= 0:
            continue

        qualified = []
        for symbol, change in returns.items():
            quote = current[symbol]
            if _entry_status(quote, filters[symbol], REFERENCE_CAPITAL) != "MODELED_ENTRY_FEASIBLE":
                continue
            bid, ask, _, _ = _book_prices(quote)
            hurdle = ask * (1 + FEE) * (1 + SLIPPAGE_SENSITIVITY) / (
                bid * (1 - FEE) * (1 - SLIPPAGE_SENSITIVITY)
            ) - 1
            excess = change - benchmark - hurdle
            if excess > 0:
                qualified.append((excess, symbol))
        if qualified:
            _, selected = min(qualified, key=lambda item: (-item[0], item[1]))
            signals.append((selected, poll))
    return signals


def evaluate_candidate_session(manifest, quotes):
    """Run the frozen single-session hypothesis against a flat 10 USDT baseline."""
    quotes = list(quotes)
    signals = propose_signal_keys(manifest, quotes)
    return {
        "candidate": "receipt_causal_cross_sectional_continuation_v1",
        "no_trade_ending_equity_usdt": str(REFERENCE_CAPITAL),
        "signal_count": len(signals),
        "modeled_candidate": replay_session(
            manifest, quotes, signals, opening_equity=REFERENCE_CAPITAL, hold_ms=60_000,
            slippage_rate=SLIPPAGE_SENSITIVITY,
        ),
    }
