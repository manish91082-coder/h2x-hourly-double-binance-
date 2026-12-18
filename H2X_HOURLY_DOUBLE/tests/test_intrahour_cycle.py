import unittest
from datetime import datetime, timedelta, timezone

from H2X_HOURLY_DOUBLE.intrahour_cycle import (
    IntrahourCycle,
    compounded_equity,
    required_underlying_move_pct,
    trades_required_to_compound,
)


class IntrahourMathTests(unittest.TestCase):
    def test_five_usdt_position_needs_about_two_hundred_percent_move(self):
        result = required_underlying_move_pct(
            10.0, 5.0, fee_rate_per_side=0.001,
            spread_bps_full_round_trip=2.0, slippage_bps_per_side=1.0,
        )
        self.assertGreater(result, 200.0)
        self.assertLess(result, 201.0)

    def test_full_equity_position_needs_about_one_hundred_percent_move(self):
        result = required_underlying_move_pct(10.0, 10.0)
        self.assertGreater(result, 100.0)
        self.assertLess(result, 101.0)

    def test_compounding_trade_count(self):
        self.assertEqual(trades_required_to_compound(0.10), 8)
        self.assertEqual(trades_required_to_compound(0.05), 15)
        self.assertEqual(trades_required_to_compound(0.02), 36)

    def test_compounded_equity(self):
        self.assertGreaterEqual(compounded_equity(10.0, 0.10, 8), 20.0)

    def test_invalid_costs_rejected(self):
        with self.assertRaises(ValueError):
            required_underlying_move_pct(10, 5, fee_rate_per_side=-0.1)

    def test_one_hour_cycle_target(self):
        cycle = IntrahourCycle("cycle-1", "2026-12-18T06:00:00Z")
        self.assertEqual(cycle.target_equity_usdt, 20.0)
        self.assertEqual(cycle.status_at("2026-12-18T06:30:00Z"), "IN_PROGRESS")

    def test_multiple_sequential_trades_are_allowed(self):
        cycle = IntrahourCycle("cycle-2", "2026-12-18T06:00:00Z")
        trade1 = cycle.record_closed_long_trade(
            trade_id="t1", symbol="BTCUSDT",
            entry_time_utc="2026-12-18T06:01:00Z",
            exit_time_utc="2026-12-18T06:02:00Z",
            entry_price=50, exit_price=50.40, quantity=0.1,
            planned_stop_price=49.85,
            entry_fee_usdt=0.005, exit_fee_usdt=0.005,
            minimum_notional_usdt=5,
        )
        trade2 = cycle.record_closed_long_trade(
            trade_id="t2", symbol="ETHUSDT",
            entry_time_utc="2026-12-18T06:03:00Z",
            exit_time_utc="2026-12-18T06:04:00Z",
            entry_price=50, exit_price=50.40, quantity=0.1,
            planned_stop_price=49.85,
            entry_fee_usdt=0.005, exit_fee_usdt=0.005,
            minimum_notional_usdt=5,
        )
        self.assertGreater(trade1["net_realized_pnl_usdt"], 0)
        self.assertGreater(trade2["net_realized_pnl_usdt"], 0)
        self.assertEqual(len(cycle.trades), 2)
        self.assertAlmostEqual(cycle.current_equity_usdt, 10.06, places=6)

    def test_risk_budget_compounds_with_current_reconciled_equity(self):
        cycle = IntrahourCycle("cycle-compound-risk", "2026-12-18T06:00:00Z")
        first = cycle.record_closed_long_trade(
            trade_id="first", symbol="BTCUSDT",
            entry_time_utc="2026-12-18T06:01:00Z",
            exit_time_utc="2026-12-18T06:02:00Z",
            entry_price=100.0, exit_price=100.8, quantity=0.05,
            planned_stop_price=99.7008,
            entry_fee_usdt=0.005, exit_fee_usdt=0.00504,
            minimum_notional_usdt=5.0,
        )
        second = cycle.record_closed_long_trade(
            trade_id="second", symbol="ETHUSDT",
            entry_time_utc="2026-12-18T06:03:00Z",
            exit_time_utc="2026-12-18T06:04:00Z",
            entry_price=100.0, exit_price=100.8, quantity=0.05014,
            planned_stop_price=99.7008,
            entry_fee_usdt=0.005014, exit_fee_usdt=0.005054,
            minimum_notional_usdt=5.0,
        )
        self.assertGreater(second["risk_cap_limit_usdt"], first["risk_cap_limit_usdt"])
        self.assertAlmostEqual(first["risk_cap_limit_usdt"],10.0*0.0025,places=8)
        self.assertAlmostEqual(second["risk_cap_limit_usdt"],cycle.starting_equity_usdt*0.0025+first["net_realized_pnl_usdt"]*0.0025,places=8)

    def test_trade_risk_budget_includes_costs(self):
        cycle = IntrahourCycle("cycle-3", "2026-12-18T06:00:00Z")
        with self.assertRaisesRegex(ValueError, "risk budget"):
            cycle.record_closed_long_trade(
                trade_id="t1", symbol="BTCUSDT",
                entry_time_utc="2026-12-18T06:01:00Z",
                exit_time_utc="2026-12-18T06:02:00Z",
                entry_price=50, exit_price=50.40, quantity=0.1,
                planned_stop_price=49.80,
                entry_fee_usdt=0.005, exit_fee_usdt=0.005,
                minimum_notional_usdt=5,
            )

    def test_position_cap_enforced(self):
        cycle = IntrahourCycle("cycle-4", "2026-12-18T06:00:00Z")
        with self.assertRaisesRegex(ValueError, "position exceeds"):
            cycle.record_closed_long_trade(
                trade_id="t1", symbol="BTCUSDT",
                entry_time_utc="2026-12-18T06:01:00Z",
                exit_time_utc="2026-12-18T06:02:00Z",
                entry_price=100, exit_price=100.40, quantity=0.1,
                planned_stop_price=99.99,
                entry_fee_usdt=0.001, exit_fee_usdt=0.001,
                minimum_notional_usdt=5,
            )

    def test_target_hit_stops_later_entries(self):
        cycle = IntrahourCycle("cycle-5", "2026-12-18T06:00:00Z")
        cycle.record_closed_long_trade(
            trade_id="t1", symbol="BTCUSDT",
            entry_time_utc="2026-12-18T06:01:00Z",
            exit_time_utc="2026-12-18T06:02:00Z",
            entry_price=50, exit_price=151, quantity=0.1,
            planned_stop_price=49.99,
            entry_fee_usdt=0.005, exit_fee_usdt=0.0151,
            minimum_notional_usdt=5,
        )
        self.assertEqual(cycle.status_at("2026-12-18T06:03:00Z"), "HIT_EARLY")
        with self.assertRaisesRegex(ValueError, "target already reached"):
            cycle.record_closed_long_trade(
                trade_id="t2", symbol="BTCUSDT",
                entry_time_utc="2026-12-18T06:04:00Z",
                exit_time_utc="2026-12-18T06:05:00Z",
                entry_price=50, exit_price=50.40, quantity=0.1,
                planned_stop_price=49.85,
                entry_fee_usdt=0.005, exit_fee_usdt=0.005,
                minimum_notional_usdt=5,
            )

    def test_overlapping_positions_rejected(self):
        cycle = IntrahourCycle("cycle-6", "2026-12-18T06:00:00Z")
        cycle.record_closed_long_trade(
            trade_id="t1", symbol="BTCUSDT",
            entry_time_utc="2026-12-18T06:01:00Z",
            exit_time_utc="2026-12-18T06:03:00Z",
            entry_price=50, exit_price=50.40, quantity=0.1,
            planned_stop_price=49.85,
            entry_fee_usdt=0.005, exit_fee_usdt=0.005,
            minimum_notional_usdt=5,
        )
        with self.assertRaisesRegex(ValueError, "overlapping or out-of-order"):
            cycle.record_closed_long_trade(
                trade_id="t2", symbol="ETHUSDT",
                entry_time_utc="2026-12-18T06:02:00Z",
                exit_time_utc="2026-12-18T06:04:00Z",
                entry_price=50, exit_price=50.40, quantity=0.1,
                planned_stop_price=49.85,
                entry_fee_usdt=0.005, exit_fee_usdt=0.005,
                minimum_notional_usdt=5,
            )

    def test_cycle_final_statuses(self):
        cycle = IntrahourCycle("cycle-7", "2026-12-18T06:00:00Z")
        self.assertEqual(cycle.status_at("2026-12-18T07:00:00Z"), "NOT_EVALUATED")
        cycle.activate_paper_strategy()
        self.assertEqual(cycle.status_at("2026-12-18T07:00:00Z"), "MISSED")


if __name__ == "__main__":
    unittest.main()
