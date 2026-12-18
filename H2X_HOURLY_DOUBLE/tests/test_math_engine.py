import unittest

from H2X_HOURLY_DOUBLE.math_engine import (
    assess_hour,
    hourly_target,
    maximum_trade_risk_usdt,
    strict_ladder,
)


class H2XMathTests(unittest.TestCase):
    def test_hourly_target(self):
        self.assertEqual(hourly_target(10.0), 20.0)
        self.assertEqual(hourly_target(20.0), 40.0)

    def test_strict_ladder(self):
        self.assertEqual(strict_ladder(10.0, 4), [10.0, 20.0, 40.0, 80.0, 160.0])

    def test_hit(self):
        self.assertEqual(assess_hour(10.0, 20.0)["status"], "HIT")

    def test_miss_is_never_rounded_up_to_hit(self):
        result = assess_hour(10.0, 19.999999)
        self.assertEqual(result["status"], "MISSED")
        self.assertGreater(result["gap_to_target_usdt"], 0)

    def test_risk_budget(self):
        self.assertEqual(maximum_trade_risk_usdt(10.0), 0.025)

    def test_invalid_equity(self):
        with self.assertRaises(ValueError):
            hourly_target(0)
        with self.assertRaises(ValueError):
            strict_ladder(10.0, -1)


if __name__ == "__main__":
    unittest.main()
