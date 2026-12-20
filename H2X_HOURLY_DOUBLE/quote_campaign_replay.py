"""Convert verified public quote shards to a fail-closed, causal offline candidate replay."""
import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path

from H2X_HOURLY_DOUBLE.continuation_signal import REFERENCE_CAPITAL, SLIPPAGE_SENSITIVITY, propose_signal_keys
from H2X_HOURLY_DOUBLE.quote_entry_audit import _timestamp
from H2X_HOURLY_DOUBLE.quote_shard_capture import POLL_SECONDS, stitch
from H2X_HOURLY_DOUBLE.sequential_quote_replay import replay_session


def _hour_slices(start, end):
    while start < end:
        next_hour = start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        stop = min(next_hour, end)
        yield start, stop
        start = stop


def _pick_batches(batches, intervals, symbols):
    """Select the first fully observed batch inside each bin using receipts only."""
    per_bin = [dict() for _ in intervals]
    position = 0
    for received, requested, shard, poll, rows in sorted(batches, key=lambda row: row[:4]):
        while position < len(intervals) and received >= intervals[position][1]:
            position += 1
        if position == len(intervals):
            break
        start, stop = intervals[position]
        if requested < start or received < start:
            continue
        slot = int((received - start).total_seconds() // POLL_SECONDS)
        slot_start = start + timedelta(seconds=slot * POLL_SECONDS)
        if requested < slot_start or set(rows) != symbols or received >= stop:
            continue
        per_bin[position].setdefault(slot, (shard, poll, rows))
    return per_bin


def _read_batches(root, hashes):
    batches = []
    earliest_filters = None
    symbols = None
    seen_shards = set()
    for path in sorted(root.rglob("shard.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        shard = str(manifest["shard"])
        raw = (path.parent / "quotes.jsonl.gz").read_bytes()
        if shard in seen_shards or hashlib.sha256(raw).hexdigest() != hashes.get(shard):
            raise ValueError("shard changed after verification")
        seen_shards.add(shard)
        symbols = set(manifest["symbols"])
        observed = _timestamp(manifest["filters_observed_utc"])
        if earliest_filters is None or observed < earliest_filters[0]:
            earliest_filters = (observed, manifest["exchange_symbols"])

        grouped = defaultdict(dict)
        for line in gzip.decompress(raw).splitlines():
            row = json.loads(line)
            grouped[row["poll_index"]][row["symbol"]] = row
        for poll, rows in grouped.items():
            if set(rows) != symbols:
                continue
            times = {(row["received_utc"], row["request_started_utc"]) for row in rows.values()}
            if len(times) != 1:
                continue
            received, requested = times.pop()
            batches.append((_timestamp(received), _timestamp(requested), shard, poll, rows))
    if seen_shards != hashes.keys() or earliest_filters is None:
        raise ValueError("missing verified shard")
    return batches, symbols, earliest_filters


def _derived_session(campaign, index, start, end, chosen, symbols, filters):
    observed, exchange_symbols = filters
    rows = [
        {**row, "poll_index": slot + 1, "warmup": slot == 0,
         "source_shard": shard, "source_poll_index": poll}
        for slot, (shard, poll, batch) in sorted(chosen.items())
        for _, row in sorted(batch.items())
    ]
    source_timestamp = observed.isoformat()
    return {
        "session_id": f"campaign-{campaign}-slice-{index:02d}",
        "trigger_source": "overlap_campaign",
        "session_start_utc": start.isoformat(),
        "paper_cycle": {"cycle_end_utc": end.isoformat()},
        "book_poll_cycles": len(chosen),
        "universe_symbols": sorted(symbols),
        "quote_evidence": {
            "schema_version": 1, "timestamp_basis": "collector_wall_clock_request_interval",
            "rows": len(rows), "warmup_rows": len(symbols),
            "expected_non_warmup_rows": len(rows) - len(symbols),
            "exchange_info": {
                "request_started_utc": source_timestamp, "received_utc": source_timestamp,
                "request_start_is_receipt_bound_only": True, "symbols": exchange_symbols,
            },
        },
    }, rows


def _summarize_replay(runs, ending_equity):
    peak = REFERENCE_CAPITAL
    drawdown = Decimal(0)
    outcomes = Counter()
    stops = Counter()
    completed = 0
    for run in runs:
        outcomes.update(run["outcomes"])
        if run["stopped_reason"] is not None:
            stops[run["stopped_reason"]] += 1
        for trade in run["trades"]:
            closed_equity = Decimal(trade["modeled_equity_usdt"])
            peak = max(peak, closed_equity)
            drawdown = max(drawdown, (peak - closed_equity) / peak)
            completed += 1
    return {
        "closed_trade_count": completed,
        "maximum_closed_equity_drawdown_fraction": str(drawdown),
        "closed_equity_statistics_scope": "full_window" if ending_equity is not None else "resolved_prefix",
        "net_difference_from_no_trade_usdt": (
            str(ending_equity - REFERENCE_CAPITAL) if ending_equity is not None else None
        ),
        "quote_and_trade_outcomes": dict(sorted(outcomes.items())),
        "slice_stops_by_reason": dict(sorted(stops.items())),
    }


def evaluate_campaign(root, start, end):
    if end - start != timedelta(days=1):
        raise ValueError("candidate evaluation requires an exact 24-hour window")
    evidence = stitch(root, start, end)
    result = {
        "campaign": evidence["campaign"],
        "window_start_utc": start.isoformat(), "window_end_utc": end.isoformat(),
        "shard_sha256": evidence["shard_sha256"],
        "receipt_sampling_pass": evidence["all_symbol_sampling_gate_pass"],
        "five_overlapping_handoffs": all(
            row["observed_overlapping_handoffs"] == 5 for row in evidence["by_symbol"].values()
        ),
        "candidate_replayed": False,
        "no_trade_ending_equity_usdt": str(REFERENCE_CAPITAL),
        "modeled_ending_equity_usdt": None,
        "hourly_doubling_hits": None,
        "fully_scored_utc_hours": None,
        "best_modeled_utc_hour": None,
        "execution_verified": False,
        "formal_ledger_written": False,
    }
    if (len(evidence["shard_sha256"]) != 6 or not result["receipt_sampling_pass"]
            or not result["five_overlapping_handoffs"]):
        result["blocked"] = "SHARD_RECEIPT_EVIDENCE_INCOMPLETE"
        return result

    batches, symbols, filters = _read_batches(root, evidence["shard_sha256"])
    if filters[0] > start:
        result["blocked"] = "FILTER_SNAPSHOT_NOT_AVAILABLE_AT_START"
        return result
    intervals = []
    tails = []
    step = timedelta(seconds=POLL_SECONDS)
    for left, right in _hour_slices(start, end):
        grid_end = left + ((right - left) // step) * step
        if grid_end > left:
            intervals.append((left, grid_end))
        if grid_end < right:
            tails.append({"start_utc": grid_end.isoformat(), "end_utc": right.isoformat()})
    result["non_trading_sub_bin_tails"] = tails
    slots = _pick_batches(batches, intervals, symbols)
    del batches
    missing = []
    for (left, right), chosen in zip(intervals, slots):
        expected = (right - left) // step
        missing.extend((left + slot * step).isoformat() for slot in range(expected) if slot not in chosen)
    if missing:
        result["blocked"] = "MISSING_COMPLETE_IN_BIN_QUOTES"
        result["missing_5s_slot_starts_utc"] = missing
        return result

    equity = daily_opening = peak = REFERENCE_CAPITAL
    current_date = start.date()
    runs = []
    hits = scored_hours = 0
    best_hour = None
    best_multiple = Decimal(0)
    for index, ((left, right), chosen) in enumerate(zip(intervals, slots), 1):
        if left.date() != current_date:
            daily_opening, current_date = equity, left.date()
        manifest, quotes = _derived_session(evidence["campaign"], index, left, right, chosen, symbols, filters)
        opening = equity
        keys = propose_signal_keys(manifest, quotes)
        replay = replay_session(manifest, quotes, keys, opening_equity=equity,
                                day_opening_equity=daily_opening, prior_peak_equity=peak,
                                hold_ms=60_000, slippage_rate=SLIPPAGE_SENSITIVITY)
        runs.append(replay)
        if replay["modeled_ending_equity_usdt"] is None:
            result.update(candidate_replayed=True, blocked=replay["stopped_reason"], slices=runs,
                          performance_summary=_summarize_replay(runs, None))
            return result
        equity = Decimal(replay["modeled_ending_equity_usdt"])
        peak = max([peak, *(Decimal(trade["modeled_equity_usdt"]) for trade in replay["trades"])])
        if right - left == timedelta(hours=1):
            scored_hours += 1
            hits += equity >= 2 * opening
            multiple = equity / opening
            if best_hour is None or multiple > best_multiple:
                best_multiple = multiple
                best_hour = {
                    "start_utc": left.isoformat(), "end_utc": right.isoformat(),
                    "opening_equity_usdt": str(opening), "ending_equity_usdt": str(equity),
                    "net_equity_multiple": str(multiple),
                    "shortfall_to_2x_usdt": str(max(Decimal(0), 2 * opening - equity)),
                }
    result.update(candidate_replayed=True, modeled_ending_equity_usdt=str(equity),
                  hourly_doubling_hits=hits, fully_scored_utc_hours=scored_hours, slices=runs,
                  best_modeled_utc_hour=best_hour,
                  performance_summary=_summarize_replay(runs, equity))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--start", required=True, type=_timestamp)
    parser.add_argument("--end", required=True, type=_timestamp)
    args = parser.parse_args()
    print(json.dumps(evaluate_campaign(args.root, args.start, args.end), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
