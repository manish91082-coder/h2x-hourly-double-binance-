"""Verify scheduled quote inputs and run the frozen probe only on a complete window."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from zlib import error as ZlibError

from H2X_HOURLY_DOUBLE.forward_quote_coverage import coverage
from H2X_HOURLY_DOUBLE.quote_entry_audit import _book_prices, audit


def _read_session(path, manifest):
    quote_path = path.with_suffix(".quotes.jsonl.gz")
    if quote_path.name != Path(manifest["quote_evidence"]["path"]).name:
        raise ValueError("manifest quote path does not match the session file")
    compressed = quote_path.read_bytes()
    quotes = [json.loads(row) for row in gzip.decompress(compressed).splitlines()]
    for quote in quotes:
        _book_prices(quote)
    result = audit(manifest, quotes)
    polls = math.ceil(manifest["duration_seconds_requested"] / manifest["sample_interval_seconds"])
    symbols = len(manifest["universe_symbols"])
    if (manifest["book_poll_cycles"] != polls
            or result["usable_non_warmup_rows"] != (polls - 1) * symbols
            or result["outside_window_rows"] or result["missing_expected_rows"]):
        raise ValueError("quote rows do not cover the reported polling grid")
    if any(gaps["gaps_exceeding_wait_limit"] for gaps in result["receipt_gaps_by_symbol"].values()):
        raise ValueError("in-session receipt gap exceeds the frozen quote wait limit")
    return {
        "manifest": manifest,
        "quotes": quotes,
        "sha256": hashlib.sha256(compressed).hexdigest(),
        "usable_rows": result["usable_non_warmup_rows"],
    }


def evaluate_window(window_start_utc, manifest_paths):
    paths = {}
    manifests = []
    for path in manifest_paths:
        path = Path(path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifests.append(manifest)
        paths[manifest["session_id"]] = path
    proposed = coverage(manifests, window_start_utc)
    included = set(proposed["included_sessions"])
    verified = {}
    rejected = {}
    for manifest in manifests:
        session = manifest["session_id"]
        if session not in included:
            continue
        try:
            verified[session] = _read_session(paths[session], manifest)
        except (OSError, EOFError, KeyError, TypeError, ValueError, ArithmeticError, ZlibError) as exc:
            rejected[session] = f"{type(exc).__name__}: {exc}"

    result = coverage([item["manifest"] for item in verified.values()], window_start_utc)
    complete = result["session_manifest_coverage_complete"]
    report = {
        "coverage": result,
        "manifest_exclusions": proposed["excluded_sessions"],
        "rejected_quote_evidence": rejected,
        "verified_quote_evidence": {
            session: {"sha256": item["sha256"], "usable_rows": item["usable_rows"]}
            for session, item in verified.items()
        },
        "complete_window_replay_run": complete,
        "capital_path_reconciled": False,
    }
    if complete:
        # Keep the session probes separate. Their time spans can overlap and do not form an equity path.
        bounds = (result["window_start_utc"], result["window_end_utc"])
        report["frozen_session_probes"] = {
            session: audit(item["manifest"], item["quotes"], hold_ms=5000, probe_window=bounds)
            for session, item in verified.items()
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window_start_utc")
    parser.add_argument("manifests", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(evaluate_window(args.window_start_utc, args.manifests), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
