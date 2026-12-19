import unittest
from H2X_HOURLY_DOUBLE.constrained_oracle import benchmark

class ConstrainedOracleTests(unittest.TestCase):
    def test_fee_inclusive_initial_lockout(self):
        bars={"A":[{"open":100,"close":200}]*60}
        self.assertEqual(benchmark(bars),{"multiple":1.0,"trades":0})
    def test_flat_market(self):
        bars={"A":[{"open":100,"close":100}]*60}
        self.assertEqual(benchmark(bars,initial=20)["trades"],0)
    def test_residual_cash(self):
        bars={"A":[{"open":100,"close":200}]+[{"open":100,"close":100}]*59}
        result=benchmark(bars,initial=20,friction=0,fee=0)
        self.assertAlmostEqual(result["multiple"],1.5)
        self.assertEqual(result["trades"],1)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            benchmark({"A":[]})
        with self.assertRaises(ValueError):
            benchmark({"A":[{"open":0,"close":100}]*60})
