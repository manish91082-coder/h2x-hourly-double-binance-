"""Coverage gate for fixed 24-hour scheduled quote-evidence windows."""
import argparse
from datetime import timedelta
import json
from pathlib import Path

from H2X_HOURLY_DOUBLE.quote_entry_audit import _timestamp


def coverage(manifests, window_start_utc):
    """Count scheduled collection time using nominal boundaries, with no gap filling."""
    start = _timestamp(window_start_utc)
    if start.hour or start.minute or start.second or start.microsecond:
        raise ValueError("fixed daily window must start at UTC midnight")
    end = start + timedelta(days=1)
    hour = timedelta(hours=1)
    intervals = []
    excluded = {}
    seen = set()
    for manifest in manifests:
        session_id = manifest["session_id"]
        if session_id in seen:
            raise ValueError("duplicate session manifest")
        seen.add(session_id)
        if manifest["trigger_source"] != "schedule":
            excluded[session_id] = "NOT_SCHEDULED"
            continue
        if manifest["duration_seconds_requested"] != 3600 or manifest["duration_seconds_actual"] < 3600:
            excluded[session_id] = "INCOMPLETE_DURATION"
            continue

        observed_start = _timestamp(manifest["session_start_utc"])
        observed_end = _timestamp(manifest["paper_cycle"]["cycle_end_utc"])
        if observed_end - observed_start != hour or _timestamp(manifest["session_end_utc"]) < observed_end:
            raise ValueError("inconsistent session boundaries")

        quote = manifest.get("quote_evidence")
        if manifest["snapshot_status"] != "DATA_VALID" or not quote:
            excluded[session_id] = "MISSING_VALID_QUOTE_SESSION"
            continue
        expected = quote["expected_non_warmup_rows"]
        if expected <= 0 or quote["rows"] - quote["warmup_rows"] != expected:
            excluded[session_id] = "MISSING_EXPECTED_QUOTE_ROWS"
            continue

        if observed_start < end and observed_end > start:
            intervals.append((max(start, observed_start), min(end, observed_end), session_id))
    gaps = []
    cursor = start
    for left, right, _ in sorted(intervals):
        if left > cursor:
            gaps.append((cursor, left))
        cursor = max(cursor, right)
    if cursor < end:
        gaps.append((cursor, end))
    missing_seconds = sum((right - left).total_seconds() for left, right in gaps)
    return {
        "window_start_utc": start.isoformat(),
        "window_end_utc": end.isoformat(),
        "covered_seconds": (end - start).total_seconds() - missing_seconds,
        "missing_seconds": missing_seconds,
        "session_manifest_coverage_complete": not gaps,
        "gaps": [{"start_utc": left.isoformat(), "end_utc": right.isoformat()} for left, right in gaps],
        "included_sessions": [session_id for _, _, session_id in sorted(intervals)],
        "excluded_sessions": excluded,
        "quote_bytes_verified": False,
        "execution_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("window_start_utc")
    parser.add_argument("manifests", nargs="+", type=Path)
    args = parser.parse_args()
    manifests = (json.loads(path.read_text(encoding="utf-8")) for path in args.manifests)
    print(json.dumps(coverage(manifests, args.window_start_utc), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
