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


class ChronologicalOracleTests(unittest.TestCase):
    def test_flat_and_hidden_range(self):
        from H2X_HOURLY_DOUBLE.opportunity_bound import chronological_oracle
        bars = {"A": [{"open":100,"close":100,"low":50,"high":200}]*60}
        self.assertAlmostEqual(chronological_oracle(bars), 1)
        self.assertAlmostEqual(chronological_oracle(bars, .0003, .001), 1)

    def test_compounding_and_costs(self):
        from H2X_HOURLY_DOUBLE.opportunity_bound import chronological_oracle
        bars = {"A": [{"open":100,"close":101}]*60}
        self.assertAlmostEqual(chronological_oracle(bars), 1.01**60)
        self.assertLess(chronological_oracle(bars,.0003,.001), chronological_oracle(bars))

    def test_no_same_minute_switch(self):
        from H2X_HOURLY_DOUBLE.opportunity_bound import chronological_oracle
        bars = {"A":[{"open":1,"close":1}]*60,"B":[{"open":1,"close":1}]*60}
        bars["A"][1]={"open":2,"close":2}
        bars["B"][1]={"open":1,"close":2}
        self.assertAlmostEqual(chronological_oracle(bars),2)
