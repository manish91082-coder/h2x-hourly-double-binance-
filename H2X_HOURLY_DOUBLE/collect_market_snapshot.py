#!/usr/bin/env python3
"""Collect a compact public Binance Spot snapshot. Never places orders."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_HOSTS = (
    "https://data-api.binance.vision",
    "https://api.binance.com",
    "https://api-gcp.binance.com",
    "https://api1.binance.com",
)
SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
USER_AGENT = "H2X-public-market-research/1.0"


def request_json(path: str, params: dict[str, str] | None = None) -> object:
    query = "?" + urlencode(params or {})
    failures: list[str] = []
    for host in API_HOSTS:
        request = Request(
            host + path + query,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urlopen(request, timeout=20) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, RuntimeError, ValueError) as exc:
            failures.append(f"{host}: {type(exc).__name__}: {exc}")
            time.sleep(0.25)
    raise RuntimeError("All Binance public API hosts failed: " + " | ".join(failures))


def parse_closed_klines(rows: list[list[object]], server_time_ms: int) -> list[dict[str, float | int]]:
    """Validate rows and keep only fully closed 1m candles."""
    candles: list[dict[str, float | int]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 8:
            raise ValueError("Unexpected kline schema")
        open_time = int(row[0])
        close_time = int(row[6])
        if close_time >= server_time_ms:
            continue
        open_price, high, low, close = map(float, row[1:5])
        base_volume = float(row[5])
        quote_volume = float(row[7])
        values = (open_price, high, low, close, base_volume, quote_volume)
        if not all(math.isfinite(v) for v in values):
            raise ValueError("Non-finite candle value")
        if min(open_price, high, low, close) <= 0 or min(base_volume, quote_volume) < 0:
            raise ValueError("Non-positive price or negative volume")
        if high < max(open_price, close, low) or low > min(open_price, close, high):
            raise ValueError("Invalid OHLC relationship")
        candles.append({
            "open_time_ms": open_time,
            "close_time_ms": close_time,
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "base_volume": base_volume,
            "quote_volume": quote_volume,
        })
    candles.sort(key=lambda candle: int(candle["open_time_ms"]))
    previous_open_time: int | None = None
    for candle in candles:
        open_time = int(candle["open_time_ms"])
        close_time = int(candle["close_time_ms"])
        if open_time % 60_000 != 0:
            raise ValueError("One-minute candle open time is off the UTC minute grid")
        if close_time != open_time + 59_999:
            raise ValueError("One-minute candle close time does not match its interval")
        if previous_open_time is not None:
            delta = open_time - previous_open_time
            if delta == 0:
                raise ValueError("Duplicate one-minute candle timestamp")
            if delta != 60_000:
                raise ValueError("Gap or out-of-order interval in one-minute candles")
        previous_open_time = open_time
    return candles[-60:]


def spread_bps(bid: float, ask: float) -> float:
    if bid <= 0 or ask <= 0 or ask < bid:
        raise ValueError("Invalid bid/ask")
    midpoint = (bid + ask) / 2.0
    return round((ask - bid) / midpoint * 10_000.0, 6)


def minimum_notional(exchange_info: dict[str, object]) -> float | None:
    symbols = exchange_info.get("symbols", [])
    if not symbols:
        return None
    filters = symbols[0].get("filters", [])
    for item in filters:
        if item.get("filterType") in ("NOTIONAL", "MIN_NOTIONAL"):
            value = item.get("minNotional")
            if value is not None:
                return float(value)
    return None


def collect_symbol(symbol: str, server_time_ms: int) -> dict[str, object]:
    info = request_json("/api/v3/exchangeInfo", {"symbol": symbol})
    info_symbols = info.get("symbols", [])
    if len(info_symbols) != 1:
        raise ValueError("Symbol metadata missing or ambiguous")
    metadata = info_symbols[0]
    if metadata.get("status") != "TRADING" or not metadata.get("isSpotTradingAllowed", False):
        raise ValueError("Symbol is not enabled for Spot trading")

    book = request_json("/api/v3/ticker/bookTicker", {"symbol": symbol})
    bid = float(book["bidPrice"])
    ask = float(book["askPrice"])
    candles_raw = request_json("/api/v3/klines", {
        "symbol": symbol,
        "interval": "1m",
        "limit": "62",
    })
    candles = parse_closed_klines(candles_raw, server_time_ms)
    if len(candles) < 60:
        raise ValueError(f"Need 60 closed one-minute candles; received {len(candles)}")

    first = candles[0]
    last = candles[-1]
    closes = [float(candle["close"]) for candle in candles]
    log_returns = [
        math.log(closes[index] / closes[index - 1])
        for index in range(1, len(closes))
    ]
    realized_vol = math.sqrt(sum(value * value for value in log_returns))
    quote_volume = sum(float(candle["quote_volume"]) for candle in candles)

    return {
        "symbol": symbol,
        "market_status": metadata.get("status"),
        "spot_trading_allowed": metadata.get("isSpotTradingAllowed"),
        "best_bid": bid,
        "best_ask": ask,
        "spread_bps": spread_bps(bid, ask),
        "minimum_notional_usdt": minimum_notional(info),
        "closed_1m_candles_used": len(candles),
        "first_candle_open_time_ms": first["open_time_ms"],
        "last_candle_close_time_ms": last["close_time_ms"],
        "return_over_observation_window_pct": round((float(last["close"]) / float(first["open"]) - 1.0) * 100.0, 6),
        "realized_volatility_observation_pct": round(realized_vol * 100.0, 6),
        "quote_volume_usdt_observation": round(quote_volume, 4),
        "status": "DATA_VALID",
    }


def build_snapshot(trigger_source: str = "local") -> dict[str, object]:
    server = request_json("/api/v3/time")
    server_time_ms = int(server["serverTime"])
    results: list[dict[str, object]] = []
    valid_count = 0
    for symbol in SYMBOLS:
        try:
            item = collect_symbol(symbol, server_time_ms)
            valid_count += 1
        except Exception as exc:
            item = {
                "symbol": symbol,
                "status": "DATA_REJECTED",
                "error": f"{type(exc).__name__}: {exc}"[:1200],
            }
        results.append(item)
    if valid_count == 0:
        raise RuntimeError("No watchlist symbol passed market-data validation")
    return {
        "schema_version": "1.0",
        "project": "H2X_HOURLY_DOUBLE",
        "mode": "PUBLIC_MARKET_DATA_ONLY",
        "trigger_source": trigger_source,
        "orders_placed": 0,
        "private_account_access": False,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "binance_server_time_ms": server_time_ms,
        "symbols_requested": list(SYMBOLS),
        "symbols_valid": valid_count,
        "snapshot_status": "DATA_VALID" if valid_count == len(SYMBOLS) else "PARTIAL",
        "source_endpoints": ["/api/v3/time", "/api/v3/exchangeInfo", "/api/v3/ticker/bookTicker", "/api/v3/klines"],
        "results": results,
        "note": "Research snapshot only; not a trade signal, backtest, profitability claim or exchange order.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=None, help="Optional JSONL output path")
    parser.add_argument("--trigger-source", choices=("schedule", "workflow_dispatch", "push", "local"), default="local")
    args = parser.parse_args()
    snapshot = build_snapshot(trigger_source=args.trigger_source)
    if args.output:
        output = Path(args.output)
    else:
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        output = Path("H2X_HOURLY_DOUBLE/data/snapshots") / f"{date}.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(snapshot, sort_keys=True, separators=(",", ":")) + "\n")
    print(json.dumps({
        "snapshot_status": snapshot["snapshot_status"],
        "symbols_valid": snapshot["symbols_valid"],
        "collected_at_utc": snapshot["collected_at_utc"],
        "output": str(output),
        "orders_placed": 0,
    }, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X snapshot failed closed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
