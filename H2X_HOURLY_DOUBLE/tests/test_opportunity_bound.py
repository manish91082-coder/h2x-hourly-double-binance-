import unittest
from H2X_HOURLY_DOUBLE.opportunity_bound import hourly_bound


class OpportunityBoundTests(unittest.TestCase):
    def test_flat_market(self):
        bars = {"A": [{"low": 100, "high": 100} for _ in range(60)]}
        self.assertAlmostEqual(hourly_bound(bars), 1)
        self.assertAlmostEqual(hourly_bound(bars, 0.0003, 0.001), 1)

    def test_repeated_range(self):
        bars = {"A": [{"low": 100, "high": 101} for _ in range(60)]}
        self.assertAlmostEqual(hourly_bound(bars), 1.01 ** 60, places=9)
        self.assertLess(hourly_bound(bars, 0.0003, 0.001), hourly_bound(bars))

    def test_cross_minute_holding(self):
        bars = {"A": [{"low": 100, "high": 100}]*30 + [{"low": 200, "high": 200}]*30}
        self.assertAlmostEqual(hourly_bound(bars), 2)

    def test_invalid_data(self):
        for low, high in [(0, 1), (2, 1), (float("nan"), 1)]:
            with self.assertRaises(ValueError):
                hourly_bound({"A": [{"low": low, "high": high}]*60})
        with self.assertRaises(ValueError):
            hourly_bound({"A": []})
