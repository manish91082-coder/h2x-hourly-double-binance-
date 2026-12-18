#!/usr/bin/env python3
"""Download reproducible Binance Spot 1-minute OHLCV history; public endpoints only."""
from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import hashlib
import json
import math
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from .collect_market_snapshot import request_json
    from .intrahour_observer import CORE_SYMBOLS, select_universe
except ImportError:
    from collect_market_snapshot import request_json
    from intrahour_observer import CORE_SYMBOLS, select_universe

INTERVAL_MS = 60_000
DEFAULT_LOOKBACK_DAYS = 30
WARMUP_MINUTES = 60
DEFAULT_MAX_SYMBOLS = 30
DEFAULT_MIN_QUOTE_VOLUME_USDT = 1_000_000.0
DEFAULT_MAX_MIN_NOTIONAL_USDT = 10.0


class RequestPacer:
    """Share a conservative global request cadence across worker threads."""

    def __init__(self, minimum_interval_seconds: float = 0.15) -> None:
        if minimum_interval_seconds <= 0:
            raise ValueError("request interval must be positive")
        self.minimum_interval_seconds = minimum_interval_seconds
        self.lock = threading.Lock()
        self.next_request_at = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            delay = self.next_request_at - now
            if delay > 0:
                time.sleep(delay)
                now = time.monotonic()
            self.next_request_at = max(now, self.next_request_at) + self.minimum_interval_seconds


def normalize_klines(
    rows: list[list[Any]],
    *,
    start_time_ms: int,
    end_time_ms: int,
    require_full_coverage: bool,
) -> list[dict[str, Any]]:
    """Validate OHLCV, timestamps, duplicates and gaps for the requested 1m range."""
    if start_time_ms % INTERVAL_MS or end_time_ms % INTERVAL_MS:
        raise ValueError("history range boundaries must align to UTC minute")
    normalized: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 11:
            raise ValueError("unexpected Binance kline schema")
        open_ms = int(row[0])
        close_ms = int(row[6])
        if open_ms < start_time_ms or open_ms >= end_time_ms:
            continue
        if open_ms % INTERVAL_MS != 0 or close_ms != open_ms + INTERVAL_MS - 1:
            raise ValueError("candle timestamp is not aligned to the one-minute grid")
        open_price, high, low, close = map(float, row[1:5])
        base_volume = float(row[5])
        quote_volume = float(row[7])
        taker_buy_base = float(row[9])
        taker_buy_quote = float(row[10])
        values = (open_price, high, low, close, base_volume, quote_volume, taker_buy_base, taker_buy_quote)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("non-finite OHLCV field")
        if min(open_price, high, low, close) <= 0 or min(base_volume, quote_volume, taker_buy_base, taker_buy_quote) < 0:
            raise ValueError("non-positive price or negative volume")
        if high < max(open_price, close, low) or low > min(open_price, close, high):
            raise ValueError("invalid OHLC relationship")
        normalized.append({
            "open_time_ms":open_ms,
            "close_time_ms":close_ms,
            "open":open_price,
            "high":high,
            "low":low,
            "close":close,
            "base_volume":base_volume,
            "quote_volume":quote_volume,
            "taker_buy_base_volume":taker_buy_base,
            "taker_buy_quote_volume":taker_buy_quote,
            "trade_count":int(row[8]),
        })

    normalized.sort(key=lambda item: item["open_time_ms"])
    previous = None
    for candle in normalized:
        open_ms = int(candle["open_time_ms"])
        if previous is not None:
            if open_ms == previous:
                raise ValueError("duplicate one-minute candle")
            if open_ms != previous + INTERVAL_MS:
                raise ValueError("gap or out-of-order one-minute candle")
        previous = open_ms

    expected_count = (end_time_ms - start_time_ms) // INTERVAL_MS
    if require_full_coverage and len(normalized) != expected_count:
        raise ValueError(
            f"full coverage required: expected {expected_count} candles, received {len(normalized)}"
        )
    return normalized


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_symbol_history(
    symbol: str,
    *,
    start_time_ms: int,
    end_time_ms: int,
    pacer: RequestPacer,
    retries: int = 4,
) -> list[dict[str, Any]]:
    rows: list[list[Any]] = []
    cursor = start_time_ms
    while cursor < end_time_ms:
        payload = None
        last_error = None
        for attempt in range(retries):
            try:
                pacer.wait()
                payload = request_json("/api/v3/klines", {
                    "symbol":symbol,
                    "interval":"1m",
                    "startTime":str(cursor),
                    "endTime":str(end_time_ms - 1),
                    "limit":"1000",
                })
                if not isinstance(payload, list):
                    raise ValueError("Binance kline response is not a list")
                break
            except Exception as exc:
                last_error = exc
                time.sleep(min(2 ** attempt, 8))
        else:
            raise RuntimeError(f"{symbol} historical request failed: {last_error}")

        if not payload:
            break
        page = [row for row in payload if isinstance(row, list) and len(row) >= 11]
        if not page:
            raise ValueError(f"{symbol} returned a non-empty page with no valid candles")
        page.sort(key=lambda row: int(row[0]))
        rows.extend(page)
        last_open = int(page[-1][0])
        next_cursor = last_open + INTERVAL_MS
        if next_cursor <= cursor:
            raise ValueError(f"{symbol} pagination did not advance")
        cursor = next_cursor
        if len(page) < 1000:
            break

    return normalize_klines(
        rows,
        start_time_ms=start_time_ms,
        end_time_ms=end_time_ms,
        require_full_coverage=False,
    )



def aligned_cycle_end_ms(server_time_ms: int, cycle_start_minute_utc: int = 22) -> int:
    """Return the most recent scheduled cycle boundary at minute 22 UTC."""
    if not 0 <= cycle_start_minute_utc <= 59:
        raise ValueError("cycle_start_minute_utc must be in [0,59]")
    now = datetime.fromtimestamp(server_time_ms / 1000, timezone.utc)
    boundary = now.replace(minute=cycle_start_minute_utc, second=0, microsecond=0)
    if int(boundary.timestamp() * 1000) > server_time_ms:
        boundary -= timedelta(hours=1)
    return int(boundary.timestamp() * 1000)


def collect_dataset(
    *,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    max_symbols: int = DEFAULT_MAX_SYMBOLS,
    workers: int = 4,
    request_interval_seconds: float = 0.15,
    output_dir: str = "H2X_HOURLY_DOUBLE/data/historical/raw",
    manifest_path: str = "H2X_HOURLY_DOUBLE/data/research/historical_dataset_manifest.json",
) -> dict[str, Any]:
    if not 1 <= lookback_days <= 90:
        raise ValueError("lookback_days must be between 1 and 90")
    if max_symbols < len(CORE_SYMBOLS) or max_symbols > 30:
        raise ValueError("max_symbols must be between 4 and 30")
    if not 1 <= workers <= 8:
        raise ValueError("workers must be between 1 and 8")

    server_time = request_json("/api/v3/time")
    server_ms = int(server_time["serverTime"])
    # Use the most recent H2X scheduled cycle boundary, not an arbitrary wall-clock minute.\n    end_time_ms = aligned_cycle_end_ms(server_ms, cycle_start_minute_utc=22)\n    warmup_ms = WARMUP_MINUTES * INTERVAL_MS
    test_start_ms = end_time_ms - lookback_days * 24 * 60 * INTERVAL_MS
    fetch_start_ms = test_start_ms - warmup_ms

    exchange_info = request_json("/api/v3/exchangeInfo")
    tickers = request_json("/api/v3/ticker/24hr")
    if not isinstance(exchange_info, dict) or not isinstance(tickers, list):
        raise RuntimeError("Binance exchangeInfo/24hr schema invalid")

    universe = select_universe(
        exchange_info,
        tickers,
        max_symbols=max_symbols,
        min_quote_volume_usdt=DEFAULT_MIN_QUOTE_VOLUME_USDT,
        max_min_notional_usdt=DEFAULT_MAX_MIN_NOTIONAL_USDT,
    )
    symbols = [item["symbol"] for item in universe]
    metadata = {item["symbol"]:item for item in universe}
    pacer = RequestPacer(request_interval_seconds)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True,exist_ok=True)

    results: dict[str, dict[str, Any]] = {}
    def worker(symbol: str) -> tuple[str,list[dict[str,Any]],str | None]:
        try:
            candles = fetch_symbol_history(
                symbol,start_time_ms=fetch_start_ms,end_time_ms=end_time_ms,pacer=pacer
            )
            return symbol,candles,None
        except Exception as exc:
            return symbol,[],f"{type(exc).__name__}: {exc}"[:1000]

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(worker,symbol) for symbol in symbols]
        for future in concurrent.futures.as_completed(futures):
            symbol,candles,error = future.result()
            expected = (end_time_ms-fetch_start_ms)//INTERVAL_MS
            coverage = len(candles)/expected if expected else 0.0
            # A symbol with internal gaps is rejected by normalize_klines.
            status = "DATA_VALID" if error is None and len(candles)==expected else "PARTIAL"
            if error is not None:
                status = "DATA_REJECTED"
            file_path = out_dir / f"{symbol}.jsonl.gz"
            if candles:
                temp_path = file_path.with_suffix(file_path.suffix+".tmp")
                with gzip.open(temp_path,"wt",encoding="utf-8",newline="\n",compresslevel=6) as handle:
                    for candle in candles:
                        handle.write(json.dumps({"symbol":symbol,**candle},sort_keys=True,separators=(",",":"))+"\n")
                temp_path.replace(file_path)
                digest = sha256_file(file_path)
            else:
                digest = None
            results[symbol] = {
                "symbol":symbol,
                "status":status,
                "error":error,
                "candles_received":len(candles),
                "candles_expected":expected,
                "coverage_fraction":round(coverage,8),
                "file":str(file_path) if candles else None,
                "file_size_bytes":file_path.stat().st_size if candles else 0,
                "sha256":digest,
                "minimum_notional_usdt":metadata[symbol]["minimum_notional_usdt"],
                "quote_volume_24h_usdt":metadata[symbol]["quote_volume_24h_usdt"],
            }

    missing_core = [
        symbol for symbol in CORE_SYMBOLS
        if results.get(symbol,{}).get("status") != "DATA_VALID"
    ]
    if missing_core:
        raise RuntimeError("Core historical data failed full-coverage gate: "+", ".join(missing_core))

    valid_symbols = [symbol for symbol in symbols if results[symbol]["status"]=="DATA_VALID"]
    manifest = {
        "schema_version":"1.0",
        "dataset_id":f"binance-spot-1m-{lookback_days}d-{datetime.fromtimestamp(test_start_ms/1000,timezone.utc).strftime('%Y%m%dT%H%MZ')}",
        "project":"H2X_HOURLY_DOUBLE",
        "source":"Binance public Spot /api/v3/klines",
        "source_endpoints":["/api/v3/time","/api/v3/exchangeInfo","/api/v3/ticker/24hr","/api/v3/klines"],
        "mode":"PUBLIC_HISTORICAL_MARKET_DATA_ONLY",
        "generated_at_utc":datetime.now(timezone.utc).isoformat(),
        "binance_server_time_ms":server_ms,
        "lookback_days":lookback_days,
        "warmup_minutes":WARMUP_MINUTES,
        "fetch_start_time_ms":fetch_start_ms,
        "evaluation_start_time_ms":test_start_ms,
        "end_time_ms_exclusive":end_time_ms,
        "evaluation_cycle_count":lookback_days*24,
        "expected_candles_per_symbol":(end_time_ms-fetch_start_ms)//INTERVAL_MS,
        "universe_size":len(symbols),
        "symbols_requested":symbols,
        "symbols_valid":valid_symbols,
        "symbols_valid_count":len(valid_symbols),
        "symbols_partial_or_rejected":[symbol for symbol in symbols if results[symbol]["status"]!="DATA_VALID"],
        "results":{symbol:results[symbol] for symbol in symbols},
        "quality_gate":"PASS" if len(valid_symbols)>=len(CORE_SYMBOLS) else "FAIL",
        "orders_placed":0,
        "private_account_access":False,
        "note":"Historical OHLCV only. Historical bid/ask spread is not present in this dataset and must be modelled as a sensitivity assumption in the backtest.",
    }
    target_manifest = Path(manifest_path)
    target_manifest.parent.mkdir(parents=True,exist_ok=True)
    target_manifest.write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    return manifest


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookback-days",type=int,default=DEFAULT_LOOKBACK_DAYS)
    parser.add_argument("--max-symbols",type=int,default=DEFAULT_MAX_SYMBOLS)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--request-interval-seconds",type=float,default=0.15)
    parser.add_argument("--output-dir",default="H2X_HOURLY_DOUBLE/data/historical/raw")
    parser.add_argument("--manifest",default="H2X_HOURLY_DOUBLE/data/research/historical_dataset_manifest.json")
    args=parser.parse_args()
    manifest=collect_dataset(
        lookback_days=args.lookback_days,max_symbols=args.max_symbols,workers=args.workers,
        request_interval_seconds=args.request_interval_seconds,output_dir=args.output_dir,manifest_path=args.manifest
    )
    print(json.dumps({
        "dataset_id":manifest["dataset_id"],
        "lookback_days":manifest["lookback_days"],
        "symbols_valid_count":manifest["symbols_valid_count"],
        "universe_size":manifest["universe_size"],
        "evaluation_cycle_count":manifest["evaluation_cycle_count"],
        "quality_gate":manifest["quality_gate"],
        "manifest":args.manifest,
    },indent=2))
    return 0


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"H2X historical download failed closed: {type(exc).__name__}: {exc}",file=sys.stderr)
        raise SystemExit(1)
