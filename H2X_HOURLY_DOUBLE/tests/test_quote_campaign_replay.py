import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from decimal import Decimal
from unittest.mock import patch

from H2X_HOURLY_DOUBLE.quote_campaign_replay import _pick_batches, _summarize_replay, evaluate_campaign


START = datetime(2026, 12, 20, tzinfo=timezone.utc)


def batch(second, shard, poll, request_offset=0):
    received = START + timedelta(seconds=second)
    requested = received + timedelta(seconds=request_offset)
    quote = {"symbol": "PAIR", "bidPrice": "0.99", "askPrice": "1",
             "bidQty": "100", "askQty": "100",
             "received_utc": received.isoformat(), "request_started_utc": requested.isoformat()}
    return received, requested, shard, poll, {"PAIR": quote}


class QuoteCampaignReplayTests(unittest.TestCase):
    def test_first_complete_batch_wins_and_no_quote_borrows_across_bin_edge(self):
        end = START + timedelta(seconds=15)
        result = _pick_batches([
            batch(1, "a", 1), batch(2, "b", 1),
            batch(5, "a", 2, request_offset=-1),
            batch(11, "b", 2), batch(15, "b", 3),
        ], [(START, end)], {"PAIR"})
        self.assertEqual({slot: rows[:2] for slot, rows in result[0].items()}, {0: ("a", 1), 2: ("b", 2)})

    def test_a_missing_bin_blocks_the_candidate(self):
        evidence = {
            "campaign": "fixture", "shard_sha256": {str(i): "x" for i in range(6)},
            "all_symbol_sampling_gate_pass": True,
            "by_symbol": {"PAIR": {"observed_overlapping_handoffs": 5}},
        }
        with patch("H2X_HOURLY_DOUBLE.quote_campaign_replay.stitch", return_value=evidence), \
                patch("H2X_HOURLY_DOUBLE.quote_campaign_replay._read_batches",
                      return_value=([batch(1, "a", 1)], {"PAIR"}, (START, []))), \
                patch("H2X_HOURLY_DOUBLE.quote_campaign_replay.propose_signal_keys") as policy:
            result = evaluate_campaign(Path("."), START, START + timedelta(days=1))
        self.assertEqual(result["blocked"], "MISSING_COMPLETE_IN_BIN_QUOTES")
        self.assertEqual(len(result["missing_5s_slot_starts_utc"]), 17279)
        self.assertFalse(result["candidate_replayed"])
        self.assertIsNone(result["modeled_ending_equity_usdt"])
        policy.assert_not_called()

    def test_complete_synthetic_grid_reconciles_flat_candidate_over_24_hours(self):
        evidence = {
            "campaign": "fixture", "shard_sha256": {str(i): "x" for i in range(6)},
            "all_symbol_sampling_gate_pass": True,
            "by_symbol": {"PAIR": {"observed_overlapping_handoffs": 5}},
        }
        batches = [batch(second, str(second // 14400), second // 5 + 1)
                   for second in range(0, 86400, 5)]
        exchange = [{"symbol": "PAIR", "filters": []}]
        with patch("H2X_HOURLY_DOUBLE.quote_campaign_replay.stitch", return_value=evidence), \
                patch("H2X_HOURLY_DOUBLE.quote_campaign_replay._read_batches",
                      return_value=(batches, {"PAIR"}, (START, exchange))):
            result = evaluate_campaign(Path("."), START, START + timedelta(days=1))
        self.assertTrue(result["candidate_replayed"])
        self.assertEqual(result["fully_scored_utc_hours"], 24)
        self.assertEqual(result["hourly_doubling_hits"], 0)
        self.assertEqual(result["modeled_ending_equity_usdt"], "10")
        self.assertFalse(result["execution_verified"])
        best = result["best_modeled_utc_hour"]
        self.assertEqual(best["start_utc"], START.isoformat())
        self.assertEqual(best["net_equity_multiple"], "1")
        self.assertEqual(best["shortfall_to_2x_usdt"], "10")

    def test_clock_offset_excludes_fractional_bins_without_faking_coverage(self):
        offset = START + timedelta(seconds=7)
        evidence = {
            "campaign": "offset-fixture", "shard_sha256": {str(i): "x" for i in range(6)},
            "all_symbol_sampling_gate_pass": True,
            "by_symbol": {"PAIR": {"observed_overlapping_handoffs": 5}},
        }
        batches = [batch(second, str((second - 7) // 14400), (second - 7) // 5 + 1)
                   for second in range(7, 86407, 5)]
        exchange = [{"symbol": "PAIR", "filters": []}]
        with patch("H2X_HOURLY_DOUBLE.quote_campaign_replay.stitch", return_value=evidence), \
                patch("H2X_HOURLY_DOUBLE.quote_campaign_replay._read_batches",
                      return_value=(batches, {"PAIR"}, (START, exchange))):
            result = evaluate_campaign(Path("."), offset, offset + timedelta(days=1))
        self.assertTrue(result["candidate_replayed"])
        self.assertEqual(result["fully_scored_utc_hours"], 23)
        self.assertEqual(result["modeled_ending_equity_usdt"], "10")
        self.assertEqual(len(result["non_trading_sub_bin_tails"]), 2)
        self.assertNotIn("missing_5s_slot_starts_utc", result)

    def test_closed_equity_drawdown_and_no_trade_comparison(self):
        runs = [{
            "outcomes": {"MODELED_ROUND_TRIP": 2},
            "stopped_reason": "DAILY_REALIZED_LOSS",
            "trades": [{"modeled_equity_usdt": "12"}, {"modeled_equity_usdt": "9"}],
        }]
        completed = _summarize_replay(runs, Decimal("9"))
        self.assertEqual(completed["maximum_closed_equity_drawdown_fraction"], "0.25")
        self.assertEqual(completed["net_difference_from_no_trade_usdt"], "-1")
        self.assertEqual(completed["slice_stops_by_reason"], {"DAILY_REALIZED_LOSS": 1})
        partial = _summarize_replay(runs, None)
        self.assertIsNone(partial["net_difference_from_no_trade_usdt"])
        self.assertEqual(partial["closed_equity_statistics_scope"], "resolved_prefix")
