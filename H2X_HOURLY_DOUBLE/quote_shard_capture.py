"""Capture and verify bounded public Binance quote shards without changing the H2X ledger."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import json
from pathlib import Path
import time

from H2X_HOURLY_DOUBLE.collect_market_snapshot import request_json
from H2X_HOURLY_DOUBLE.intrahour_observer import _quote_evidence, select_universe
from H2X_HOURLY_DOUBLE.quote_entry_audit import _book_prices, _timestamp


POLL_SECONDS = 5
MAX_SHARD_SECONDS = 4 * 3600 + 20 * 60
MAX_RECEIPT_GAP = timedelta(seconds=10)


def _utc_now():
    return datetime.now(timezone.utc)


def _get_exchange_rows(symbols):
    payload = request_json("/api/v3/exchangeInfo", {"symbols": json.dumps(symbols, separators=(",", ":"))})
    rows = payload["symbols"]
    if len(rows) != len(symbols) or {row["symbol"] for row in rows} != set(symbols):
        raise ValueError("exchange filters do not match the frozen universe")
    return sorted(rows, key=lambda row: row["symbol"])


def freeze_universe():
    exchange = request_json("/api/v3/exchangeInfo")
    tickers = request_json("/api/v3/ticker/24hr")
    return [row["symbol"] for row in select_universe(exchange, tickers)]


def capture(output, *, campaign, shard, symbols, start, duration):
    if not 0 < duration <= MAX_SHARD_SECONDS or not symbols or len(symbols) != len(set(symbols)):
        raise ValueError("invalid shard duration or universe")
    filters = _get_exchange_rows(symbols)
    filters_observed = _utc_now()
    end = start + timedelta(seconds=duration)
    output.mkdir(parents=True, exist_ok=False)
    quote_path = output / "quotes.jsonl.gz"
    missing = rejected = samples = 0
    seen = set(symbols)
    expected = (duration + POLL_SECONDS - 1) // POLL_SECONDS
    query = {"symbols": json.dumps(symbols, separators=(",", ":"))}
    with gzip.open(quote_path, "wt", encoding="utf-8", newline="\n", compresslevel=6) as out:
        for tick in range(expected):
            target = start + timedelta(seconds=tick * POLL_SECONDS)
            wait = (target - _utc_now()).total_seconds()
            if wait > 0:
                time.sleep(wait)
            request_start = _utc_now()
            if request_start >= min(end, target + timedelta(seconds=POLL_SECONDS)):
                missing += 1
                continue
            try:
                books = request_json("/api/v3/ticker/bookTicker", query)
            except (OSError, ValueError, RuntimeError):
                missing += 1
                continue
            received = _utc_now()
            if not isinstance(books, list) or received >= end:
                missing += 1
                continue
            collected = {}
            duplicates = set()
            for book in books:
                if not isinstance(book, dict) or book.get("symbol") not in seen:
                    continue
                symbol = book["symbol"]
                if symbol in collected:
                    duplicates.add(symbol)
                try:
                    collected[symbol] = _quote_evidence(book, symbol, request_start, received, tick + 1, warmup=False)
                except (KeyError, ValueError):
                    rejected += 1
            for symbol, quote in sorted(collected.items()):
                if symbol not in duplicates:
                    out.write(json.dumps(quote, separators=(",", ":")) + "\n")
                    samples += 1

    manifest = {
        "campaign": campaign, "shard": shard, "start_utc": start.isoformat(), "end_utc": end.isoformat(),
        "symbols": symbols, "filters_observed_utc": filters_observed.isoformat(),
        "exchange_symbols": filters, "quote_sha256": hashlib.sha256(quote_path.read_bytes()).hexdigest(),
        "samples": samples, "expected_polls": expected, "missed_polls": missing, "rejected_rows": rejected,
        "timestamp_basis": "collector_wall_clock_request_interval",
    }
    (output / "shard.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def stitch(root, start, end):
    if start >= end:
        raise ValueError("invalid evaluation interval")
    receipts = defaultdict(set)
    shard_ranges = defaultdict(dict)
    fingerprints = {}
    campaign = symbols = filter_version = None
    for path in sorted(root.rglob("shard.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        shard = str(manifest["shard"])
        if shard in fingerprints:
            raise ValueError("duplicate shard")
        expected_symbols = set(manifest["symbols"])
        shard_start = _timestamp(manifest["start_utc"])
        shard_end = _timestamp(manifest["end_utc"])
        if manifest["timestamp_basis"] != "collector_wall_clock_request_interval" or shard_start >= shard_end:
            raise ValueError("invalid shard timing")
        if _timestamp(manifest["filters_observed_utc"]) >= shard_end:
            raise ValueError("exchange filter observation outside shard evidence")
        filters = sorted(manifest["exchange_symbols"], key=lambda row: row["symbol"])
        if len(filters) != len(expected_symbols) or {row["symbol"] for row in filters} != expected_symbols:
            raise ValueError("invalid exchange filter identity")
        if campaign is None:
            campaign, symbols, filter_version = manifest["campaign"], expected_symbols, filters
        elif (campaign, symbols, filter_version) != (manifest["campaign"], expected_symbols, filters):
            raise ValueError("inconsistent campaign, universe or exchange filters")
        compressed = (path.parent / "quotes.jsonl.gz").read_bytes()
        digest = hashlib.sha256(compressed).hexdigest()
        if digest != manifest["quote_sha256"]:
            raise ValueError("quote digest does not match manifest")
        fingerprints[shard] = digest
        keys = set()
        by_symbol = defaultdict(list)
        for row in gzip.decompress(compressed).splitlines():
            quote = json.loads(row)
            symbol = quote["symbol"]
            poll = quote["poll_index"]
            requested = _timestamp(quote["request_started_utc"])
            received = _timestamp(quote["received_utc"])
            if (symbol not in symbols or type(poll) is not int or not 1 <= poll <= manifest["expected_polls"]
                    or (symbol, poll) in keys or quote["warmup"] is not False
                    or not shard_start <= requested <= received < shard_end):
                raise ValueError("invalid shard quote identity or timing")
            _book_prices(quote)
            keys.add((symbol, poll))
            if start <= received < end:
                by_symbol[symbol].append(received)
                receipts[symbol].add(received)
        if len(keys) != manifest["samples"]:
            raise ValueError("quote row count does not match manifest")
        for symbol, times in by_symbol.items():
            shard_ranges[symbol][shard] = (min(times), max(times))
    if not fingerprints or not symbols:
        raise ValueError("no capture shard evidence found")

    report = {}
    for symbol in sorted(symbols):
        times = sorted(receipts[symbol])
        bounds = [start, *times, end]
        gaps = [(left, right) for left, right in zip(bounds, bounds[1:]) if right - left > MAX_RECEIPT_GAP]
        ranges = sorted(shard_ranges[symbol].values())
        handoffs = sum(left[1] > right[0] for left, right in zip(ranges, ranges[1:]))
        report[symbol] = {
            "distinct_receipts": len(times), "observed_overlapping_handoffs": handoffs,
            "max_gap_ms": round(max(right - left for left, right in zip(bounds, bounds[1:])).total_seconds() * 1000, 3),
            "gaps": [{"from": left.isoformat(), "to": right.isoformat()} for left, right in gaps],
        }
    return {
        "campaign": campaign, "shard_sha256": fingerprints,
        "window_start_utc": start.isoformat(), "window_end_utc": end.isoformat(),
        "max_allowed_receipt_gap_ms": 10_000,
        "all_symbol_sampling_gate_pass": all(row["distinct_receipts"] and not row["gaps"] for row in report.values()),
        "all_symbols_with_overlapping_handoff": all(row["observed_overlapping_handoffs"] for row in report.values()),
        "by_symbol": report,
        "slot_ledger_written": False, "execution_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze-universe")
    take = sub.add_parser("capture")
    take.add_argument("output", type=Path)
    take.add_argument("--campaign", required=True)
    take.add_argument("--shard", required=True)
    take.add_argument("--symbols", required=True, type=json.loads)
    take.add_argument("--start", required=True, type=_timestamp)
    take.add_argument("--duration", required=True, type=int)
    check = sub.add_parser("verify")
    check.add_argument("root", type=Path)
    check.add_argument("--start", required=True, type=_timestamp)
    check.add_argument("--end", required=True, type=_timestamp)
    args = parser.parse_args()
    if args.command == "freeze-universe":
        result = freeze_universe()
    elif args.command == "capture":
        result = capture(args.output, campaign=args.campaign, shard=args.shard,
                         symbols=args.symbols, start=args.start, duration=args.duration)
    else:
        result = stitch(args.root, args.start, args.end)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
