#!/usr/bin/env python3
"""Fail-closed quality gate for the latest persisted H2X public snapshot."""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

EXPECTED_SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
CANDLE_INTERVAL_MS = 60_000
EXPECTED_CANDLE_COUNT = 60
MAX_SERVER_TIME_LAG_MS = 180_000
MAX_COLLECTION_SERVER_DRIFT_MS = 120_000


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _finite_number(value: Any, field: str) -> float:
    _require(isinstance(value, (int, float)) and not isinstance(value, bool), f"{field} must be numeric")
    number = float(value)
    _require(math.isfinite(number), f"{field} must be finite")
    return number


def validate_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate a complete four-symbol snapshot; partial records remain auditable but fail this gate."""
    _require(isinstance(snapshot, dict), "snapshot must be an object")
    _require(snapshot.get("schema_version") == "1.0", "unsupported schema_version")
    _require(snapshot.get("project") == "H2X_HOURLY_DOUBLE", "wrong project identifier")
    _require(snapshot.get("mode") == "PUBLIC_MARKET_DATA_ONLY", "snapshot is not public-data-only")
    _require(snapshot.get("snapshot_status") == "DATA_VALID", "snapshot_status is not DATA_VALID")
    _require(snapshot.get("orders_placed") == 0, "orders_placed must be exactly zero")
    _require(snapshot.get("private_account_access") is False, "private_account_access must be false")

    requested = snapshot.get("symbols_requested")
    _require(isinstance(requested, list), "symbols_requested must be a list")
    _require(tuple(requested) == EXPECTED_SYMBOLS, "symbols_requested does not match the locked watchlist")

    server_time = snapshot.get("binance_server_time_ms")
    _require(isinstance(server_time, int) and not isinstance(server_time, bool), "binance_server_time_ms must be an integer")

    collected_text = snapshot.get("collected_at_utc")
    _require(isinstance(collected_text, str), "collected_at_utc must be a string")
    collected = datetime.fromisoformat(collected_text.replace("Z", "+00:00"))
    _require(collected.tzinfo is not None and collected.utcoffset() is not None, "collected_at_utc must include a timezone")
    collection_ms = int(collected.timestamp() * 1000)
    drift_ms = collection_ms - server_time
    _require(-5_000 <= drift_ms <= MAX_COLLECTION_SERVER_DRIFT_MS, "collection/server timestamp drift is outside the accepted window")

    results = snapshot.get("results")
    _require(isinstance(results, list), "results must be a list")
    _require(len(results) == len(EXPECTED_SYMBOLS), "results must contain exactly four symbols")
    by_symbol: dict[str, dict[str, Any]] = {}
    for result in results:
        _require(isinstance(result, dict), "each symbol result must be an object")
        symbol = result.get("symbol")
        _require(symbol in EXPECTED_SYMBOLS, f"unexpected symbol result: {symbol}")
        _require(symbol not in by_symbol, f"duplicate symbol result: {symbol}")
        by_symbol[symbol] = result

    _require(set(by_symbol) == set(EXPECTED_SYMBOLS), "one or more watchlist symbols are missing")
    for symbol in EXPECTED_SYMBOLS:
        item = by_symbol[symbol]
        _require(item.get("status") == "DATA_VALID", f"{symbol} is not DATA_VALID")
        _require(item.get("spot_trading_allowed") is True, f"{symbol} Spot status is not enabled")

        candle_count = item.get("closed_1m_candles_used")
        _require(candle_count == EXPECTED_CANDLE_COUNT, f"{symbol} must use exactly 60 closed one-minute candles")

        first_open = item.get("first_candle_open_time_ms")
        last_close = item.get("last_candle_close_time_ms")
        _require(isinstance(first_open, int) and not isinstance(first_open, bool), f"{symbol} first candle timestamp must be integer")
        _require(isinstance(last_close, int) and not isinstance(last_close, bool), f"{symbol} last candle timestamp must be integer")
        _require(first_open % CANDLE_INTERVAL_MS == 0, f"{symbol} first candle is off the UTC minute grid")
        _require(last_close - first_open == EXPECTED_CANDLE_COUNT * CANDLE_INTERVAL_MS - 1, f"{symbol} candle window is not exactly 60 contiguous minutes")
        _require(last_close < server_time, f"{symbol} final candle is not fully closed at Binance server time")
        _require(server_time - last_close <= MAX_SERVER_TIME_LAG_MS, f"{symbol} latest closed candle is stale")

        spread = _finite_number(item.get("spread_bps"), f"{symbol}.spread_bps")
        _require(spread >= 0, f"{symbol} spread cannot be negative")
        min_notional = _finite_number(item.get("minimum_notional_usdt"), f"{symbol}.minimum_notional_usdt")
        _require(min_notional > 0, f"{symbol} minimum notional must be positive")

    _require(snapshot.get("symbols_valid") == len(EXPECTED_SYMBOLS), "symbols_valid count does not equal four")
    return {
        "status": "PASS",
        "symbols_valid": len(EXPECTED_SYMBOLS),
        "closed_1m_candles_per_symbol": EXPECTED_CANDLE_COUNT,
        "snapshot_status": "DATA_VALID",
        "orders_placed": 0,
        "private_account_access": False,
        "collection_server_drift_ms": drift_ms,
    }


def validate_jsonl(path: Path) -> dict[str, Any]:
    _require(path.is_file(), f"snapshot file does not exist: {path}")
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    _require(bool(lines), "snapshot file contains no records")
    records = [json.loads(line) for line in lines]
    summary = validate_snapshot(records[-1])
    summary["records_in_file"] = len(records)
    summary["validated_file"] = str(path)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default=None, help="Snapshot JSONL file; defaults to latest YYYY-MM-DD.jsonl")
    args = parser.parse_args()

    if args.path:
        path = Path(args.path)
    else:
        files = sorted(Path("H2X_HOURLY_DOUBLE/data/snapshots").glob("*.jsonl"))
        if not files:
            raise FileNotFoundError("no snapshot JSONL files found")
        path = files[-1]

    print(json.dumps(validate_jsonl(path), sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print(f"H2X snapshot quality gate FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
