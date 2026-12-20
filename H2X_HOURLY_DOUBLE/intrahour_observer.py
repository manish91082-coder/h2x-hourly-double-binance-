#!/usr/bin/env python3
"""Continuous 60-minute public-market observer for H2X; never submits orders."""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import json
import math
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

try:
    from .collect_market_snapshot import request_json, parse_closed_klines, spread_bps
    from .intrahour_cycle import IntrahourCycle, required_underlying_move_pct, trades_required_to_compound
except ImportError:  # Direct execution from a GitHub Actions runner.
    from collect_market_snapshot import request_json, parse_closed_klines, spread_bps
    from intrahour_cycle import IntrahourCycle, required_underlying_move_pct, trades_required_to_compound

CORE_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
STABLE_BASES = {
    "USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USDE", "USD1",
    "USDS", "USDD", "EUR", "AEUR", "EURI", "UST", "USTC", "PYUSD",
    "RLUSD", "RWUSD", "U",
}
TOKENIZED_EQUITY_BASES = {"NVDAB", "SOXLB", "SOXSB", "SNDKB"}
TOKENIZED_COMMODITY_BASES = {"XAUT", "PAXG"}
LEVERAGED_SUFFIXES = ("UP", "DOWN", "BULL", "BEAR", "2L", "2S", "3L", "3S", "5L", "5S")
MAX_UNIVERSE = 30
MIN_24H_QUOTE_VOLUME_USDT = 1_000_000.0
MAX_MIN_NOTIONAL_USDT = 10.0
INITIAL_EQUITY_USDT = 10.0


def _min_notional(meta: dict[str, Any]) -> float | None:
    for item in meta.get("filters", []):
        if item.get("filterType") in ("NOTIONAL", "MIN_NOTIONAL"):
            value = item.get("minNotional")
            if value is not None:
                return float(value)
    return None


def _effective_minimum_notional(meta: dict[str, Any], ticker: dict[str, Any]) -> float | None:
    """Combine exchange notional floor with quantity-step minimum at current price."""
    price = float(ticker.get("lastPrice", 0.0) or 0.0)
    if not math.isfinite(price) or price <= 0:
        return None
    requirements: list[float] = []
    notional_floor = _min_notional(meta)
    if notional_floor is not None:
        requirements.append(notional_floor)
    for item in meta.get("filters", []):
        if item.get("filterType") in ("LOT_SIZE", "MARKET_LOT_SIZE"):
            min_qty = float(item.get("minQty", 0.0) or 0.0)
            if min_qty > 0:
                requirements.append(min_qty * price)
    return max(requirements) if requirements else None


def _market_context(features: dict[str, Any], spread_mean_bps: float | None) -> str:
    """Apply spread/liquidity conditions to descriptive context labels, never a trade signal."""
    if spread_mean_bps is None or not math.isfinite(spread_mean_bps) or spread_mean_bps > 5.0:
        return "NO_CLEAR_CONTEXT"
    trend = features.get("trend_context")
    if (
        trend == "UP_TREND"
        and float(features.get("return_5m_pct", 0.0)) > 0
        and float(features.get("return_15m_pct", 0.0)) > 0
        and float(features.get("taker_buy_share_60m", 0.0)) >= 0.52
        and float(features.get("last_minute_volume_ratio_vs_prior_20") or 0.0) >= 1.2
    ):
        return "MOMENTUM_LONG_CONTEXT"
    if (
        trend == "DOWN_TREND"
        and float(features.get("return_5m_pct", 0.0)) < 0
        and float(features.get("return_15m_pct", 0.0)) < 0
        and float(features.get("taker_buy_share_60m", 1.0)) <= 0.48
    ):
        return "DOWNTREND_CONTEXT"
    return "NO_CLEAR_CONTEXT"


def select_universe(
    exchange_info: dict[str, Any],
    ticker_rows: list[dict[str, Any]],
    *,
    max_symbols: int = MAX_UNIVERSE,
    min_quote_volume_usdt: float = MIN_24H_QUOTE_VOLUME_USDT,
    max_min_notional_usdt: float = MAX_MIN_NOTIONAL_USDT,
) -> list[dict[str, Any]]:
    """Pick liquid USDT Spot pairs that could fit within the 10 USDT reference account."""
    if max_symbols < len(CORE_SYMBOLS):
        raise ValueError("max_symbols must allow all four core pairs")
    ticker_by_symbol = {
        row.get("symbol"): row for row in ticker_rows
        if isinstance(row, dict) and row.get("symbol")
    }
    eligible: list[dict[str, Any]] = []
    for meta in exchange_info.get("symbols", []):
        symbol = meta.get("symbol", "")
        base = meta.get("baseAsset", "")
        if not (
            symbol.endswith("USDT")
            and meta.get("quoteAsset") == "USDT"
            and meta.get("status") == "TRADING"
            and meta.get("isSpotTradingAllowed") is True
            and base not in STABLE_BASES
            and base not in TOKENIZED_EQUITY_BASES
            and base not in TOKENIZED_COMMODITY_BASES
            and not (base.endswith("B") and base != "BNB")
            and not any(base.endswith(suffix) for suffix in LEVERAGED_SUFFIXES)
        ):
            continue
        ticker = ticker_by_symbol.get(symbol, {})
        quote_volume = float(ticker.get("quoteVolume", 0.0) or 0.0)
        minimum = _effective_minimum_notional(meta, ticker)
        if minimum is None or minimum > max_min_notional_usdt:
            continue
        row = dict(meta)
        row["minimum_notional_usdt"] = minimum
        row["effective_minimum_notional_usdt"] = minimum
        row["quote_volume_24h_usdt"] = quote_volume
        eligible.append(row)

    by_symbol = {row["symbol"]: row for row in eligible}
    missing_core = [symbol for symbol in CORE_SYMBOLS if symbol not in by_symbol]
    if missing_core:
        raise ValueError("Core watchlist is not eligible under current Spot filters: " + ", ".join(missing_core))

    core = [by_symbol[symbol] for symbol in CORE_SYMBOLS]
    others = [
        row for row in eligible
        if row["symbol"] not in CORE_SYMBOLS
        and row["quote_volume_24h_usdt"] >= min_quote_volume_usdt
    ]
    others.sort(key=lambda row: row["quote_volume_24h_usdt"], reverse=True)
    selected = core + others[:max_symbols - len(core)]
    return selected


def _ema(values: list[float], period: int) -> float:
    if not values:
        raise ValueError("EMA needs at least one value")
    alpha = 2.0 / (period + 1.0)
    value = values[0]
    for item in values[1:]:
        value = alpha * item + (1.0 - alpha) * value
    return value


def calculate_features(
    candles: list[dict[str, Any]],
    raw_closed_rows: list[list[Any]],
    *,
    spread_bps_observed: float,
) -> dict[str, Any]:
    """Build descriptive intrahour features. Context labels are not entry signals."""
    if len(candles) != 60 or len(raw_closed_rows) != 60:
        raise ValueError("exactly 60 validated closed one-minute candles are required")
    closes = [float(item["close"]) for item in candles]
    opens = [float(item["open"]) for item in candles]
    quote_volumes = [float(item["quote_volume"]) for item in candles]
    taker_buy_quote = [float(row[10]) for row in raw_closed_rows]
    log_returns = [
        math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))
    ]
    if not all(math.isfinite(x) for x in closes + quote_volumes + taker_buy_quote):
        raise ValueError("non-finite values in validated candles")

    def return_pct(lookback: int) -> float:
        if lookback >= len(closes):
            return ((closes[-1] / opens[0]) - 1.0) * 100.0
        return ((closes[-1] / closes[-1 - lookback]) - 1.0) * 100.0

    median_volume = statistics.median(quote_volumes[-21:-1])
    total_quote = sum(quote_volumes)
    taker_share = sum(taker_buy_quote) / total_quote if total_quote > 0 else 0.0
    ema9 = _ema(closes, 9)
    ema21 = _ema(closes, 21)
    ema50 = _ema(closes, 50)

    true_ranges = []
    for index in range(len(candles) - 14, len(candles)):
        current_candle = candles[index]
        previous_close = closes[index - 1] if index > 0 else float(current_candle["open"])
        high = float(current_candle["high"])
        low = float(current_candle["low"])
        true_ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    atr14 = statistics.mean(true_ranges)
    previous_20_high = max(float(item["high"]) for item in candles[-21:-1])
    previous_20_low = min(float(item["low"]) for item in candles[-21:-1])
    last_candle = candles[-1]
    last_raw = raw_closed_rows[-1]
    if closes[-1] > ema9 > ema21:
        trend = "UP_TREND"
    elif closes[-1] < ema9 < ema21:
        trend = "DOWN_TREND"
    else:
        trend = "RANGE_OR_MIXED"

    context = "NO_CLEAR_CONTEXT"
    if (
        trend == "UP_TREND"
        and return_pct(5) > 0
        and return_pct(15) > 0
        and taker_share >= 0.52
        and median_volume > 0
        and quote_volumes[-1] / median_volume >= 1.2
        and spread_bps_observed <= 5.0
    ):
        context = "MOMENTUM_LONG_CONTEXT"
    elif (
        trend == "DOWN_TREND"
        and return_pct(5) < 0
        and return_pct(15) < 0
        and taker_share <= 0.48
        and spread_bps_observed <= 5.0
    ):
        context = "DOWNTREND_CONTEXT"

    return {
        "closed_1m_candles_used": 60,
        "first_candle_open_time_ms": int(candles[0]["open_time_ms"]),
        "last_candle_close_time_ms": int(candles[-1]["close_time_ms"]),
        "last_closed_price": closes[-1],
        "last_candle_open_time_ms": int(last_candle["open_time_ms"]),
        "last_candle_close_time_ms": int(last_candle["close_time_ms"]),
        "last_candle_open": float(last_candle["open"]),
        "last_candle_high": float(last_candle["high"]),
        "last_candle_low": float(last_candle["low"]),
        "last_candle_close": float(last_candle["close"]),
        "last_candle_base_volume": float(last_candle["base_volume"]),
        "last_candle_quote_volume": float(last_candle["quote_volume"]),
        "last_candle_taker_buy_base_volume": float(last_raw[9]),
        "last_candle_taker_buy_quote_volume": float(last_raw[10]),
        "atr14_usdt": atr14,
        "previous_20m_high": previous_20_high,
        "previous_20m_low": previous_20_low,
        "return_1m_pct": return_pct(1),
        "return_5m_pct": return_pct(5),
        "return_15m_pct": return_pct(15),
        "return_60m_pct": return_pct(60),
        "realized_volatility_60m_pct": math.sqrt(sum(x * x for x in log_returns)) * 100.0,
        "quote_volume_60m_usdt": total_quote,
        "taker_buy_share_60m": taker_share,
        "last_minute_quote_volume_usdt": quote_volumes[-1],
        "last_minute_volume_ratio_vs_prior_20": quote_volumes[-1] / median_volume if median_volume > 0 else None,
        "ema9": ema9,
        "ema21": ema21,
        "ema50": ema50,
        "trend_context": trend,
        "market_context": context,
        "context_is_validated_trade_signal": False,
    }


def _fetch_symbol_features(symbol: str, server_time_ms: int) -> dict[str, Any]:
    raw_rows = request_json("/api/v3/klines", {
        "symbol": symbol,
        "interval": "1m",
        "limit": "62",
    })
    if not isinstance(raw_rows, list):
        raise ValueError("unexpected Binance kline response")
    candles = parse_closed_klines(raw_rows, server_time_ms)
    if len(candles) < 60:
        raise ValueError(f"only {len(candles)} fully closed candles received")
    candles = candles[-60:]
    closed_by_open = {
        int(row[0]): row for row in raw_rows
        if isinstance(row, list) and len(row) >= 11 and int(row[6]) < server_time_ms
    }
    used_rows = [closed_by_open[int(item["open_time_ms"])] for item in candles]
    # Actual spread is supplied later from the independently polled order book.
    features = calculate_features(candles, used_rows, spread_bps_observed=1e6)
    return features


def _fetch_book_tickers(symbols: list[str]) -> dict[str, dict[str, Any]]:
    encoded = json.dumps(symbols, separators=(",", ":"))
    try:
        response = request_json("/api/v3/ticker/bookTicker", {"symbols": encoded})
        if isinstance(response, list):
            return {row["symbol"]: row for row in response if isinstance(row, dict) and row.get("symbol")}
    except Exception:
        pass

    # Fallback is deliberately bounded to the selected top-30 universe.
    books: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        future_map = {
            pool.submit(request_json, "/api/v3/ticker/bookTicker", {"symbol": symbol}): symbol
            for symbol in symbols
        }
        for future in concurrent.futures.as_completed(future_map):
            symbol = future_map[future]
            try:
                result = future.result()
                if isinstance(result, dict):
                    books[symbol] = result
            except Exception:
                continue
    return books


def _quote_evidence(
    book: dict[str, Any], symbol: str, request_started: datetime,
    received: datetime, poll_index: int, *, warmup: bool,
) -> dict[str, Any]:
    if book.get("symbol") != symbol or received < request_started:
        raise ValueError("invalid quote identity or receipt interval")
    fields = ("bidPrice", "bidQty", "askPrice", "askQty")
    raw = {field: book[field] for field in fields}
    if any(not isinstance(value, str) for value in raw.values()):
        raise ValueError("quote prices and quantities must be decimal strings")
    try:
        bid, bid_qty, ask, ask_qty = (Decimal(raw[field]) for field in fields)
    except InvalidOperation as exc:
        raise ValueError("invalid quote decimal") from exc
    if any(not value.is_finite() or value <= 0 for value in (bid, bid_qty, ask, ask_qty)) or bid > ask:
        raise ValueError("invalid top-of-book prices or quantities")
    return {
        "symbol": symbol,
        "request_started_utc": request_started.isoformat(),
        "received_utc": received.isoformat(),
        "poll_index": poll_index,
        "warmup": warmup,
        **raw,
    }


def _empty_book_accumulator() -> dict[str, Any]:
    return {
        "samples": 0,
        "spread_sum_bps": 0.0,
        "spread_min_bps": None,
        "spread_max_bps": None,
        "mid_min": None,
        "mid_max": None,
        "last_bid": None,
        "last_ask": None,
        "last_mid": None,
        "last_spread_bps": None,
    }


def _update_book_accumulator(acc: dict[str, Any], book: dict[str, Any]) -> None:
    bid = float(book["bidPrice"])
    ask = float(book["askPrice"])
    mid = (bid + ask) / 2.0
    spread = spread_bps(bid, ask)
    acc["samples"] += 1
    acc["spread_sum_bps"] += spread
    acc["spread_min_bps"] = spread if acc["spread_min_bps"] is None else min(acc["spread_min_bps"], spread)
    acc["spread_max_bps"] = spread if acc["spread_max_bps"] is None else max(acc["spread_max_bps"], spread)
    acc["mid_min"] = mid if acc["mid_min"] is None else min(acc["mid_min"], mid)
    acc["mid_max"] = mid if acc["mid_max"] is None else max(acc["mid_max"], mid)
    acc["last_bid"] = bid
    acc["last_ask"] = ask
    acc["last_mid"] = mid
    acc["last_spread_bps"] = spread


def _reset_book_accumulators(symbols: list[str]) -> dict[str, dict[str, Any]]:
    return {symbol: _empty_book_accumulator() for symbol in symbols}


def expected_book_poll_cycles(duration_seconds: int, poll_interval_seconds: float) -> int:
    """Count scheduled samples at t=0 and each interval strictly before the end boundary."""
    if duration_seconds <= 0 or poll_interval_seconds <= 0:
        raise ValueError("duration and poll interval must be positive")
    return math.ceil(duration_seconds / poll_interval_seconds)


def _book_summary(acc: dict[str, Any]) -> dict[str, Any]:
    count = int(acc["samples"])
    return {
        "book_samples": count,
        "spread_mean_bps": acc["spread_sum_bps"] / count if count else None,
        "spread_min_bps": acc["spread_min_bps"],
        "spread_max_bps": acc["spread_max_bps"],
        "best_bid": acc["last_bid"],
        "best_ask": acc["last_ask"],
        "mid_price": acc["last_mid"],
        "spread_bps": acc["last_spread_bps"],
        "mid_min_during_sample": acc["mid_min"],
        "mid_max_during_sample": acc["mid_max"],
    }


def _write_gzip_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8", newline="\n", compresslevel=6) as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")


def run_session(
    *,
    duration_seconds: int = 3600,
    poll_interval_seconds: float = 5.0,
    trigger_source: str = "local",
    run_id: str | None = None,
    output_root: str = "H2X_HOURLY_DOUBLE/data",
) -> dict[str, Any]:
    if not 1 <= duration_seconds <= 3600:
        raise ValueError("duration_seconds must be between 1 and 3600")
    if not 1 <= poll_interval_seconds <= 60:
        raise ValueError("poll_interval_seconds must be between 1 and 60")
    if trigger_source not in ("schedule", "workflow_dispatch", "push", "local"):
        raise ValueError("unsupported trigger_source")

    initialization_started = datetime.now(timezone.utc)
    session_id = run_id or (initialization_started.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8])

    filters_requested_at = datetime.now(timezone.utc)
    exchange_info = request_json("/api/v3/exchangeInfo")
    filters_received_at = datetime.now(timezone.utc)
    tickers = request_json("/api/v3/ticker/24hr")
    if not isinstance(exchange_info, dict) or not isinstance(tickers, list):
        raise RuntimeError("Binance exchangeInfo/24hr ticker response schema invalid")
    universe = select_universe(exchange_info, tickers)
    symbols = [row["symbol"] for row in universe]
    metadata = {row["symbol"]: row for row in universe}

    book_acc = _reset_book_accumulators(symbols)
    feature_cache: dict[str, dict[str, Any]] = {}
    data_errors: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    quote_records: list[dict[str, Any]] = []
    total_book_poll_cycles = 0
    successful_book_poll_cycles = 0
    feature_refreshes = 0

    def refresh_features() -> tuple[int, datetime]:
        nonlocal feature_refreshes
        server = request_json("/api/v3/time")
        server_ms = int(server["serverTime"])
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = {
                pool.submit(_fetch_symbol_features, symbol, server_ms): symbol
                for symbol in symbols
            }
            for future in concurrent.futures.as_completed(futures):
                symbol = futures[future]
                try:
                    feature_cache[symbol] = future.result()
                    data_errors.pop(symbol, None)
                except Exception as exc:
                    data_errors[symbol] = f"{type(exc).__name__}: {exc}"[:500]
        feature_refreshes += 1
        return server_ms, datetime.now(timezone.utc)

    def append_feature_records(sampled_at: datetime) -> None:
        for symbol in symbols:
            feature = feature_cache.get(symbol)
            acc_summary = _book_summary(book_acc[symbol])
            if feature is None:
                records.append({
                    "session_id": session_id,
                    "sampled_at_utc": sampled_at.isoformat(),
                    "symbol": symbol,
                    "status": "DATA_REJECTED",
                    "error": data_errors.get(symbol, "feature data unavailable"),
                    **acc_summary,
                })
            else:
                avg_spread = acc_summary["spread_mean_bps"]
                feature_row = dict(feature)
                feature_row["spread_bps_observed"] = avg_spread
                feature_row["market_context"] = _market_context(feature_row, avg_spread)
                records.append({
                    "session_id": session_id,
                    "sampled_at_utc": sampled_at.isoformat(),
                    "symbol": symbol,
                    "status": "DATA_VALID",
                    "quote_volume_24h_usdt": metadata[symbol]["quote_volume_24h_usdt"],
                    "minimum_notional_usdt": metadata[symbol]["minimum_notional_usdt"],
                    **acc_summary,
                    **feature_row,
                })
            book_acc[symbol] = _empty_book_accumulator()

    def collect_book_poll(*, warmup: bool) -> None:
        nonlocal total_book_poll_cycles, successful_book_poll_cycles
        total_book_poll_cycles += 1
        request_started = datetime.now(timezone.utc)
        books = _fetch_book_tickers(symbols)
        received = datetime.now(timezone.utc)
        if books:
            successful_book_poll_cycles += 1
        for symbol, book in books.items():
            if symbol not in book_acc:
                continue
            try:
                _update_book_accumulator(book_acc[symbol], book)
            except Exception as exc:
                data_errors[f"{symbol}:book"] = f"{type(exc).__name__}: {exc}"[:300]
            try:
                quote_records.append(_quote_evidence(
                    book, symbol, request_started, received, total_book_poll_cycles, warmup=warmup,
                ))
            except (KeyError, ValueError) as exc:
                data_errors[f"{symbol}:quote_evidence"] = f"{type(exc).__name__}: {exc}"[:300]

    # Warm up data and order-book polling before the 60-minute capital clock starts.
    collect_book_poll(warmup=True)

    last_server_time_ms, last_feature_at = refresh_features()
    session_start = datetime.now(timezone.utc)
    start_monotonic = time.monotonic()
    deadline = start_monotonic + duration_seconds
    append_feature_records(session_start)

    next_book_poll = start_monotonic + poll_interval_seconds
    next_feature_refresh = start_monotonic + 60.0

    while True:
        now = time.monotonic()
        if now >= deadline:
            break

        if now >= next_book_poll:
            try:
                collect_book_poll(warmup=False)
            except Exception as exc:
                data_errors["book_ticker_batch"] = f"{type(exc).__name__}: {exc}"[:500]

            now_after_poll = time.monotonic()
            next_book_poll += poll_interval_seconds
            while next_book_poll <= now_after_poll:
                next_book_poll += poll_interval_seconds

        now = time.monotonic()
        if now >= next_feature_refresh and now < deadline:
            last_server_time_ms, last_feature_at = refresh_features()
            append_feature_records(last_feature_at)
            next_feature_refresh += 60.0
            while next_feature_refresh <= time.monotonic():
                next_feature_refresh += 60.0

        next_wakeup = min(deadline, next_book_poll, next_feature_refresh)
        sleep_for = next_wakeup - time.monotonic()
        if sleep_for > 0:
            time.sleep(sleep_for)

    # Final refresh captures the completed 60-minute boundary; it is not an order signal.
    last_server_time_ms, last_feature_at = refresh_features()
    append_feature_records(last_feature_at)
    session_end = datetime.now(timezone.utc)
    actual_duration = time.monotonic() - start_monotonic

    expected_book_cycles = expected_book_poll_cycles(duration_seconds, poll_interval_seconds)
    missed_book_cycles = max(0, expected_book_cycles - total_book_poll_cycles)
    paper_cycle = IntrahourCycle(
        cycle_id=session_id,
        start_time_utc=session_start.isoformat(),
        starting_equity_usdt=INITIAL_EQUITY_USDT,
        duration_seconds=duration_seconds,
    )
    paper_cycle_summary = paper_cycle.as_dict(session_end)

    date_dir = session_start.strftime("%Y-%m-%d")
    session_dir = Path(output_root) / "intrahour" / date_dir
    compressed_path = session_dir / f"session_{session_id}.jsonl.gz"
    manifest_path = session_dir / f"session_{session_id}.json"
    _write_gzip_jsonl(compressed_path, records)
    quotes_path = session_dir / f"session_{session_id}.quotes.jsonl.gz"
    _write_gzip_jsonl(quotes_path, quote_records)

    record_by_symbol = {
        symbol: next(
            (row for row in reversed(records) if row.get("symbol") == symbol and row.get("status") == "DATA_VALID"),
            None,
        )
        for symbol in CORE_SYMBOLS
    }
    core_results: list[dict[str, Any]] = []
    for symbol in CORE_SYMBOLS:
        row = record_by_symbol[symbol]
        meta = metadata.get(symbol)
        if row is None or meta is None:
            core_results.append({
                "symbol": symbol,
                "status": "DATA_REJECTED",
                "error": "No complete core-symbol feature record in this session",
            })
        else:
            core_results.append({
                "symbol": symbol,
                "market_status": meta.get("status"),
                "spot_trading_allowed": meta.get("isSpotTradingAllowed"),
                "best_bid": row.get("best_bid"),
                "best_ask": row.get("best_ask"),
                "spread_bps": row.get("spread_bps") if row.get("spread_bps") is not None else row.get("spread_mean_bps"),
                "minimum_notional_usdt": meta["minimum_notional_usdt"],
                "closed_1m_candles_used": row["closed_1m_candles_used"],
                "first_candle_open_time_ms": row["first_candle_open_time_ms"],
                "last_candle_close_time_ms": row["last_candle_close_time_ms"],
                "status": "DATA_VALID",
            })

    valid_core_count = sum(1 for row in core_results if row.get("status") == "DATA_VALID")
    snapshot = {
        "schema_version": "1.0",
        "project": "H2X_HOURLY_DOUBLE",
        "mode": "PUBLIC_MARKET_DATA_ONLY",
        "trigger_source": trigger_source,
        "orders_placed": 0,
        "private_account_access": False,
        "collected_at_utc": session_end.isoformat(),
        "binance_server_time_ms": last_server_time_ms,
        "symbols_requested": list(CORE_SYMBOLS),
        "symbols_valid": valid_core_count,
        "snapshot_status": "DATA_VALID" if valid_core_count == len(CORE_SYMBOLS) else "PARTIAL",
        "source_endpoints": [
            "/api/v3/exchangeInfo", "/api/v3/ticker/24hr",
            "/api/v3/ticker/bookTicker", "/api/v3/time", "/api/v3/klines",
        ],
        "results": core_results,
        "intrahour_session": {
            "session_id": session_id,
            "session_start_utc": session_start.isoformat(),
            "session_end_utc": session_end.isoformat(),
            "duration_seconds_requested": duration_seconds,
            "duration_seconds_actual": round(actual_duration, 3),
            "poll_interval_seconds": poll_interval_seconds,
            "expected_book_poll_cycles": expected_book_cycles,
            "book_poll_cycles": total_book_poll_cycles,
            "book_poll_cycles_with_data": successful_book_poll_cycles,
            "missed_book_poll_cycles": missed_book_cycles,
            "book_poll_coverage_fraction": (
                total_book_poll_cycles / expected_book_cycles if expected_book_cycles else 0.0
            ),
            "feature_refreshes": feature_refreshes,
            "universe_size": len(symbols),
            "universe_symbols": symbols,
            "minute_feature_records": len(records),
            "compressed_records_path": str(compressed_path),
        },
        "paper_cycle": paper_cycle_summary,
        "note": "Continuous intrahour public-market observation only. Context labels are descriptive and are not validated trade signals. No real or paper orders were executed.",
    }

    snapshot_date = session_end.strftime("%Y-%m-%d")
    snapshot_path = Path(output_root) / "snapshots" / f"{snapshot_date}.jsonl"
    _append_jsonl(snapshot_path, snapshot)

    manifest = {
        "project": "H2X_HOURLY_DOUBLE",
        "session_id": session_id,
        "trigger_source": trigger_source,
        "initialization_started_utc": initialization_started.isoformat(),
        "session_start_utc": session_start.isoformat(),
        "session_end_utc": session_end.isoformat(),
        "duration_seconds_requested": duration_seconds,
        "duration_seconds_actual": round(actual_duration, 3),
        "sample_interval_seconds": poll_interval_seconds,
        "expected_book_poll_cycles": expected_book_cycles,
        "book_poll_cycles": total_book_poll_cycles,
        "book_poll_cycles_with_data": successful_book_poll_cycles,
        "missed_book_poll_cycles": missed_book_cycles,
        "book_poll_coverage_fraction": (
            total_book_poll_cycles / expected_book_cycles if expected_book_cycles else 0.0
        ),
        "universe_size": len(symbols),
        "universe_symbols": symbols,
        "feature_refreshes": feature_refreshes,
        "minute_feature_records": len(records),
        "compressed_records_path": str(compressed_path),
        "quote_evidence": {
            "schema_version": 1,
            "source_endpoint": "/api/v3/ticker/bookTicker",
            "timestamp_basis": "collector_wall_clock_request_interval",
            "exchange_event_timestamps_available": False,
            "path": str(quotes_path),
            "rows": len(quote_records),
            "warmup_rows": sum(row["warmup"] for row in quote_records),
            "expected_non_warmup_rows": (expected_book_cycles - 1) * len(symbols),
            "exchange_info": {
                "source_endpoint": "/api/v3/exchangeInfo",
                "request_started_utc": filters_requested_at.isoformat(),
                "received_utc": filters_received_at.isoformat(),
                "symbols": [row for row in exchange_info["symbols"] if row["symbol"] in metadata],
            },
        },
        "daily_quality_snapshot_path": str(snapshot_path),
        "snapshot_status": snapshot["snapshot_status"],
        "symbols_valid": valid_core_count,
        "paper_cycle": paper_cycle_summary,
        "paper_strategy_active": False,
        "paper_trades_executed": 0,
        "live_trading_enabled": False,
        "orders_placed": 0,
        "private_account_access": False,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration-seconds", type=int, default=3600)
    parser.add_argument("--poll-interval-seconds", type=float, default=5.0)
    parser.add_argument("--trigger-source", choices=("schedule", "workflow_dispatch", "push", "local"), default="local")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args()
    manifest = run_session(
        duration_seconds=args.duration_seconds,
        poll_interval_seconds=args.poll_interval_seconds,
        trigger_source=args.trigger_source,
        run_id=args.run_id,
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X intrahour observer failed closed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
