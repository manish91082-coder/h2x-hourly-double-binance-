import gzip
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from H2X_HOURLY_DOUBLE.quote_shard_capture import stitch


START = datetime(2026, 12, 20, tzinfo=timezone.utc)


def moment(seconds):
    return (START + timedelta(seconds=seconds)).isoformat()


def fixture(root, shard, left, right, offsets):
    path = root / str(shard)
    path.mkdir()
    records = [
        {"symbol": "PAIR", "poll_index": i, "warmup": False,
         "request_started_utc": moment(second), "received_utc": moment(second),
         "bidPrice": "1.00", "askPrice": "1.01", "bidQty": "5", "askQty": "5"}
        for i, second in enumerate(offsets, 1)
    ]
    raw = gzip.compress("\n".join(json.dumps(row) for row in records).encode())
    (path / "quotes.jsonl.gz").write_bytes(raw)
    manifest = {
        "campaign": "test", "shard": str(shard), "symbols": ["PAIR"],
        "start_utc": moment(left), "end_utc": moment(right), "filters_observed_utc": moment(0),
        "timestamp_basis": "collector_wall_clock_request_interval",
        "exchange_symbols": [{"symbol": "PAIR", "filters": []}],
        "samples": len(records), "expected_polls": len(records),
        "quote_sha256": hashlib.sha256(raw).hexdigest(),
    }
    (path / "shard.json").write_text(json.dumps(manifest))


class QuoteShardCaptureTests(unittest.TestCase):
    def test_overlapping_shards_are_stitched_without_duplicate_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, 0, 0, 20, [0, 5, 10, 15])
            fixture(root, 1, 10, 30, [10, 15, 20, 25])
            result = stitch(root, START, START + timedelta(seconds=30))
        self.assertTrue(result["all_symbol_sampling_gate_pass"])
        self.assertTrue(result["all_symbols_with_overlapping_handoff"])
        self.assertEqual(result["by_symbol"]["PAIR"]["distinct_receipts"], 6)

    def test_nominal_overlap_does_not_cover_a_real_receipt_gap(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, 0, 0, 20, [0, 5])
            fixture(root, 1, 10, 30, [20, 25])
            result = stitch(root, START, START + timedelta(seconds=30))
        self.assertFalse(result["all_symbol_sampling_gate_pass"])
        self.assertFalse(result["all_symbols_with_overlapping_handoff"])
        self.assertEqual(result["by_symbol"]["PAIR"]["gaps"], [{"from": moment(5), "to": moment(20)}])

    def test_corrupt_quote_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, 0, 0, 20, [0, 5])
            (root / "0" / "quotes.jsonl.gz").write_bytes(b"corrupted")
            with self.assertRaisesRegex(ValueError, "digest"):
                stitch(root, START, START + timedelta(seconds=20))
