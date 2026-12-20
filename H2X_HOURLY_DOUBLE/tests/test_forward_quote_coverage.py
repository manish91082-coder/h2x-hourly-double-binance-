import unittest
from datetime import datetime, timedelta, timezone

from H2X_HOURLY_DOUBLE.forward_quote_coverage import coverage


START = datetime(2026, 12, 20, tzinfo=timezone.utc)


def session(index, *, offset_seconds=0, source="schedule", rows=720):
    start = START + timedelta(hours=index, seconds=offset_seconds)
    end = start + timedelta(hours=1)
    return {
        "session_id": str(index),
        "trigger_source": source,
        "duration_seconds_requested": 3600,
        "duration_seconds_actual": 3601,
        "session_start_utc": start.isoformat(),
        "session_end_utc": (end + timedelta(seconds=1)).isoformat(),
        "paper_cycle": {"cycle_end_utc": end.isoformat()},
        "snapshot_status": "DATA_VALID",
        "quote_evidence": {"rows": rows, "warmup_rows": 1, "expected_non_warmup_rows": 719},
    }


class ForwardQuoteCoverageTests(unittest.TestCase):
    def test_complete_daily_session_coverage_is_not_fill_evidence(self):
        result = coverage([session(i) for i in range(24)], START.isoformat())
        self.assertEqual(result["covered_seconds"], 86400)
        self.assertTrue(result["session_manifest_coverage_complete"])
        self.assertFalse(result["quote_bytes_verified"])
        self.assertFalse(result["execution_verified"])

    def test_smoke_missing_quotes_and_scheduler_drift_leave_gaps(self):
        result = coverage([
            session(0, offset_seconds=5),
            session(1, source="push"),
            session(2, rows=719),
            *(session(i) for i in range(3, 24)),
        ], START.isoformat())
        self.assertEqual(result["missing_seconds"], 7200)
        self.assertEqual(result["gaps"][0]["end_utc"], (START + timedelta(seconds=5)).isoformat())
        self.assertEqual(result["excluded_sessions"], {
            "1": "NOT_SCHEDULED", "2": "MISSING_EXPECTED_QUOTE_ROWS",
        })
        self.assertFalse(result["session_manifest_coverage_complete"])

    def test_overlap_is_not_counted_twice(self):
        result = coverage([session(0), session(1, offset_seconds=-10)], START.isoformat())
        self.assertEqual(result["covered_seconds"], 7190)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            coverage([session(0), session(0)], START.isoformat())

    def test_rolling_window_clips_final_second(self):
        result = coverage([session(i) for i in range(24)], (START + timedelta(seconds=1)).isoformat())
        self.assertEqual(result["covered_seconds"], 86399)
        self.assertEqual(result["missing_seconds"], 1)
        self.assertEqual(result["gaps"][0]["start_utc"], (START + timedelta(days=1)).isoformat())
