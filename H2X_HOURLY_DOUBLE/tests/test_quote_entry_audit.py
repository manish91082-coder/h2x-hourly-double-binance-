import unittest
from datetime import datetime, timedelta, timezone

from H2X_HOURLY_DOUBLE.quote_entry_audit import audit


class QuoteEntryAuditTests(unittest.TestCase):
    def test_wait_and_size_gates_use_future_quotes(self):
        start = datetime(2026, 12, 20, tzinfo=timezone.utc)
        evidence = {
            "schema_version": 1, "timestamp_basis": "collector_wall_clock_request_interval",
            "rows": 4, "warmup_rows": 0, "expected_non_warmup_rows": 5,
            "exchange_info": {
                "request_started_utc": start.isoformat(), "received_utc": start.isoformat(),
                "symbols": [{"symbol": "PAIR", "filters": [
                    {"filterType": "PRICE_FILTER", "minPrice": "0.01", "maxPrice": "10", "tickSize": "0.01"},
                    {"filterType": "LOT_SIZE", "minQty": "0.01", "maxQty": "100", "stepSize": "0.01"},
                    {"filterType": "MIN_NOTIONAL", "minNotional": "1"},
                ]}],
            },
        }
        manifest = {
            "session_id": "test", "trigger_source": "local", "quote_evidence": evidence,
            "universe_symbols": ["PAIR"], "session_start_utc": start.isoformat(), "book_poll_cycles": 5,
            "paper_cycle": {"cycle_end_utc": (start + timedelta(seconds=60)).isoformat()},
        }
        raw = {"symbol": "PAIR", "bidPrice": "0.99", "askPrice": "1.00", "bidQty": "50", "warmup": False}
        rows = [
            {**raw, "poll_index": index, "askQty": size,
             "request_started_utc": (start + timedelta(seconds=second)).isoformat(),
             "received_utc": (start + timedelta(seconds=second, milliseconds=10)).isoformat()}
            for index, second, size in [(2, 1, "1"), (3, 2, "1"), (4, 20, "10"), (5, 21, "10")]
        ]
        result = audit(manifest, rows)
        self.assertEqual(result["missing_expected_rows"], 1)
        self.assertEqual(result["receipt_gaps_by_symbol"], {
            "PAIR": {"rows": 4, "max_gap_ms": 38990.0, "gaps_exceeding_wait_limit": 2},
        })
        self.assertFalse(result["execution_verified"])
        self.assertEqual(result["outcomes"], {
            "DISPLAYED_ASK_TOO_SMALL": 1, "MODELED_ENTRY_FEASIBLE": 1,
            "NO_SUBSEQUENT_QUOTE": 1, "QUOTE_TIMEOUT": 1,
        })
        with self.assertRaisesRegex(ValueError, "duplicate quote"):
            audit(manifest, rows + rows[:1])

        diagnostic = audit(manifest, rows, hold_ms=500)["standalone_round_trip_probes"]
        self.assertEqual(diagnostic["outcomes"], {
            "EXIT_QUOTE_UNAVAILABLE": 1, "ROUND_TRIP_SIZE_REJECTED": 1,
        })
        self.assertIsNone(diagnostic["max_pnl_usdt"])

        rows[1]["askQty"] = "20"
        rows[2].update(
            bidPrice="1.02", askPrice="1.03",
            request_started_utc=(start + timedelta(seconds=3)).isoformat(),
            received_utc=(start + timedelta(seconds=3, milliseconds=10)).isoformat(),
        )
        diagnostic = audit(manifest, rows, hold_ms=500)["standalone_round_trip_probes"]
        self.assertEqual(diagnostic["outcomes"]["MODELED_ROUND_TRIP"], 1)
        self.assertEqual(diagnostic["profitable_probes"], 1)
        self.assertFalse(diagnostic["capital_path_reconciled"])

        clipped = audit(
            manifest, rows, hold_ms=500,
            probe_window=((start + timedelta(milliseconds=1500)).isoformat(),
                          (start + timedelta(seconds=3, milliseconds=5)).isoformat()),
        )
        self.assertEqual(clipped["outcomes"], {"NO_SUBSEQUENT_QUOTE": 1})
        self.assertEqual(clipped["usable_non_warmup_rows"], 4)
        self.assertEqual(clipped["standalone_round_trip_probes"]["outcomes"], {})
