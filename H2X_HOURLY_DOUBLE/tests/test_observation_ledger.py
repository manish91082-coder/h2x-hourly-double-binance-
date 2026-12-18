import unittest
from datetime import datetime, timezone

from H2X_HOURLY_DOUBLE.record_observation import (
    empty_ledger,
    record_scheduled_observation,
)


def snapshot(collected_at, status="DATA_VALID", symbols_valid=4, source="schedule"):
    collected = datetime.fromisoformat(collected_at.replace("Z", "+00:00"))
    collected_ms = int(collected.timestamp() * 1000)
    server_time = collected_ms - 5_000
    last_close = (server_time // 60_000) * 60_000 - 1
    first_open = last_close - (60 * 60_000 - 1)
    symbols = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
    results = []
    for index, symbol in enumerate(symbols):
        results.append({
            "symbol": symbol,
            "status": "DATA_VALID" if index < symbols_valid else "DATA_REJECTED",
            "spot_trading_allowed": True,
            "closed_1m_candles_used": 60,
            "first_candle_open_time_ms": first_open,
            "last_candle_close_time_ms": last_close,
            "spread_bps": 1.25,
            "minimum_notional_usdt": 5.0,
        })
    return {
        "schema_version": "1.0",
        "project": "H2X_HOURLY_DOUBLE",
        "mode": "PUBLIC_MARKET_DATA_ONLY",
        "trigger_source": source,
        "collected_at_utc": collected.isoformat(),
        "binance_server_time_ms": server_time,
        "symbols_requested": list(symbols),
        "symbols_valid": symbols_valid,
        "snapshot_status": status,
        "orders_placed": 0,
        "private_account_access": False,
        "results": results,
    }

class ObservationLedgerTests(unittest.TestCase):
    def test_non_scheduled_snapshot_is_ignored(self):
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T06:17:00Z", source="push"),
            empty_ledger(),
            "run-1",
        )
        self.assertEqual(outcome, "IGNORED_NON_SCHEDULED")
        self.assertEqual(ledger["slots"], [])

    def test_first_successful_scheduled_snapshot_starts_window(self):
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T06:17:00Z"),
            empty_ledger(),
            "run-1",
        )
        self.assertEqual(outcome, "FORMAL_WINDOW_STARTED")
        self.assertEqual(ledger["formal_window_start_utc"], "2026-12-18T06:00:00Z")
        self.assertEqual(ledger["formal_window_end_exclusive_utc"], "2027-01-17T06:00:00Z")
        self.assertEqual(ledger["summary"]["success_slots"], 1)

    def test_data_valid_label_with_failed_quality_is_not_success(self):
        bad = snapshot("2026-12-18T06:17:00Z")
        bad["symbols_valid"] = 3
        bad["results"][-1]["status"] = "DATA_REJECTED"
        ledger, outcome = record_scheduled_observation(bad, empty_ledger(), "run-bad")
        self.assertEqual(outcome, "PRESTART_FAILED_RECORDED")
        self.assertIsNone(ledger["formal_window_start_utc"])
        self.assertEqual(ledger["prestart_attempts"][0]["status"], "FAILED")

    def test_quality_failed_slot_inside_window_is_counted_failed(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        bad = snapshot("2026-12-18T07:17:00Z")
        bad["results"][0]["last_candle_close_time_ms"] -= 60_000
        ledger, outcome = record_scheduled_observation(bad, ledger, "run-2")
        self.assertEqual(outcome, "FAILED")
        self.assertEqual(ledger["summary"]["failed_slots"], 1)

    def test_partial_before_start_is_preserved_but_does_not_start_window(self):
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T06:17:00Z", status="PARTIAL", symbols_valid=3),
            empty_ledger(),
            "run-1",
        )
        self.assertEqual(outcome, "PRESTART_PARTIAL_RECORDED")
        self.assertIsNone(ledger["formal_window_start_utc"])
        self.assertEqual(len(ledger["prestart_attempts"]), 1)

    def test_intrahour_slot_uses_cycle_start_not_collection_end(self):
        sample = snapshot("2026-12-18T07:22:05Z")
        sample["intrahour_session"] = {
            "session_start_utc": "2026-12-18T06:22:05Z",
            "session_end_utc": "2026-12-18T07:22:05Z",
            "duration_seconds_requested": 3600,
            "duration_seconds_actual": 3602,
        }
        ledger, outcome = record_scheduled_observation(sample, empty_ledger(), "run-hour")
        self.assertEqual(outcome, "FORMAL_WINDOW_STARTED")
        self.assertEqual(ledger["slots"][0]["slot_utc"], "2026-12-18T06:00:00Z")
        self.assertEqual(ledger["slots"][0]["cycle_start_utc"], "2026-12-18T06:22:05Z")

    def test_first_success_after_prestart_partial_starts_window(self):
        ledger, _ = record_scheduled_observation(
            snapshot("2026-12-18T06:17:00Z", status="PARTIAL", symbols_valid=3),
            empty_ledger(),
            "run-1",
        )
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T07:17:00Z"),
            ledger,
            "run-2",
        )
        self.assertEqual(outcome, "FORMAL_WINDOW_STARTED")
        self.assertEqual(ledger["summary"]["success_slots"], 1)
        self.assertEqual(len(ledger["prestart_attempts"]), 1)

    def test_missing_hour_is_immutable_gap_entry(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        ledger, outcome = record_scheduled_observation(snapshot("2026-12-18T08:17:00Z"), ledger, "run-3")
        self.assertEqual(outcome, "SUCCESS")
        self.assertEqual(ledger["summary"]["missed_slots"], 1)
        self.assertEqual(ledger["slots"][1]["slot_utc"], "2026-12-18T07:00:00Z")
        self.assertEqual(ledger["slots"][1]["status"], "MISSED")

    def test_partial_inside_window_is_recorded_as_partial(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T07:17:00Z", status="PARTIAL", symbols_valid=2),
            ledger,
            "run-2",
        )
        self.assertEqual(outcome, "PARTIAL")
        self.assertEqual(ledger["summary"]["partial_slots"], 1)

    def test_duplicate_slot_does_not_overwrite_first_result(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        ledger, outcome = record_scheduled_observation(
            snapshot("2026-12-18T06:45:00Z", status="PARTIAL", symbols_valid=2),
            ledger,
            "run-2",
        )
        self.assertEqual(outcome, "DUPLICATE_SLOT_RECORDED_WITHOUT_OVERWRITE")
        self.assertEqual(ledger["slots"][0]["status"], "SUCCESS")
        self.assertEqual(len(ledger["duplicate_slot_attempts"]), 1)

    def test_late_slot_does_not_backfill_or_overwrite(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T08:17:00Z"), ledger, "run-3")
        ledger, outcome = record_scheduled_observation(snapshot("2026-12-18T07:45:00Z"), ledger, "late-run")
        self.assertEqual(outcome, "LATE_ATTEMPT_FOR_MISSED_SLOT_NOT_BACKFILLED")
        self.assertEqual(ledger["slots"][1]["status"], "MISSED")
        self.assertEqual(len(ledger["late_or_out_of_order_attempts"]), 1)

    def test_window_closes_after_720_expected_slots(self):
        ledger, _ = record_scheduled_observation(snapshot("2026-12-18T06:17:00Z"), empty_ledger(), "run-1")
        ledger, outcome = record_scheduled_observation(snapshot("2027-01-17T06:17:00Z"), ledger, "run-721")
        self.assertEqual(outcome, "FORMAL_WINDOW_CLOSED")
        self.assertEqual(ledger["formal_window_status"], "COMPLETE")
        self.assertEqual(len(ledger["slots"]), 720)
        self.assertEqual(ledger["summary"]["remaining_slots"], 0)


if __name__ == "__main__":
    unittest.main()
