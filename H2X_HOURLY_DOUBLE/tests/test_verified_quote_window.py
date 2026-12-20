import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from H2X_HOURLY_DOUBLE.verified_quote_window import _read_session


class VerifiedQuoteWindowTests(unittest.TestCase):
    def test_equal_counts_do_not_hide_a_long_receipt_gap(self):
        manifest = {
            "quote_evidence": {"path": "session_fixture.quotes.jsonl.gz"},
            "duration_seconds_requested": 3600,
            "sample_interval_seconds": 5,
            "universe_symbols": ["PAIR"],
            "book_poll_cycles": 720,
        }
        audit_result = {
            "usable_non_warmup_rows": 719,
            "outside_window_rows": 0,
            "missing_expected_rows": 0,
            "receipt_gaps_by_symbol": {"PAIR": {"gaps_exceeding_wait_limit": 1}},
        }
        with TemporaryDirectory() as directory, \
                patch("H2X_HOURLY_DOUBLE.verified_quote_window.audit", return_value=audit_result):
            path = Path(directory) / "session_fixture.json"
            path.with_suffix(".quotes.jsonl.gz").write_bytes(gzip.compress(json.dumps({
                "bidPrice": "1", "askPrice": "1.01", "bidQty": "10", "askQty": "10",
            }).encode()))
            with self.assertRaisesRegex(ValueError, "receipt gap"):
                _read_session(path, manifest)
            audit_result["receipt_gaps_by_symbol"]["PAIR"]["gaps_exceeding_wait_limit"] = 0
            self.assertEqual(_read_session(path, manifest)["usable_rows"], 719)
