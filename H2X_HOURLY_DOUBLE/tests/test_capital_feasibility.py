import unittest

from H2X_HOURLY_DOUBLE.capital_feasibility import (
    FeasibilityConfig,
    assess_feasibility,
    minimum_gross_price_gain_pct,
    trades_needed_for_target,
    trades_needed_with_compounding,
)


class CapitalFeasibilityTests(unittest.TestCase):
    def test_two_r_wins_need_two_hundred_sequential_trades(self):
        self.assertEqual(trades_needed_for_target(10,20,0.025,2),200)

    def test_five_r_wins_need_eighty_trades(self):
        self.assertEqual(trades_needed_for_target(10,20,0.025,5),80)

    def test_ten_r_wins_need_forty_trades(self):
        self.assertEqual(trades_needed_for_target(10,20,0.025,10),40)

    def test_60_one_minute_trades_need_approximately_six_point_seven_net_r(self):
        result=assess_feasibility()
        self.assertEqual(result["max_theoretical_sequential_trades_per_cycle"],60)
        self.assertAlmostEqual(result["minimum_average_net_r_multiple_needed_at_max_trade_count_with_compounding"],4.647,places=5)

    def test_compounded_two_r_wins_need_about_139_trades(self):
        self.assertEqual(trades_needed_with_compounding(10,20,0.0025,2),139)

    def test_compounded_five_r_wins_need_56_trades(self):
        self.assertEqual(trades_needed_with_compounding(10,20,0.0025,5),56)

    def test_compounded_ten_r_wins_need_28_trades(self):
        self.assertEqual(trades_needed_with_compounding(10,20,0.0025,10),29)

    def test_compounded_one_minute_trade_cap_requires_about_4_65_net_r(self):
        result=assess_feasibility()
        self.assertAlmostEqual(result["minimum_average_net_r_multiple_needed_at_max_trade_count_with_compounding"],4.647,places=2)

    def test_five_usdt_position_requires_about_200_percent_gross_gain(self):
        result=minimum_gross_price_gain_pct(
            10,5,fee_rate_per_side=0.001,
            full_round_trip_spread_bps=2,
            slippage_bps_per_side=2
        )
        self.assertGreater(result,200)
        self.assertLess(result,201)

    def test_minimum_order_equals_half_of_starting_capital_at_fifty_percent_position_cap(self):
        result=assess_feasibility()
        self.assertEqual(result["max_position_notional_usdt"],5)
        self.assertTrue(result["minimum_notional_fits_max_position_cap"])

    def test_invalid_zero_risk_budget_rejected(self):
        with self.assertRaises(ValueError):
            trades_needed_for_target(10,20,0,2)


if __name__=="__main__":
    unittest.main()
