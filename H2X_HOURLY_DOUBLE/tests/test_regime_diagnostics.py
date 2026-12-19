import unittest
from H2X_HOURLY_DOUBLE.regime_diagnostics import describe

class RegimeTests(unittest.TestCase):
    def test_relative(self):
        x=list(describe([{"available_at_ms":60000,"assets":{"A":{"available_at_ms":60000,"return_60s":.02},"B":{"available_at_ms":60000,"return_60s":0},"C":{"available_at_ms":60000,"return_60s":None}}}]))[0]
        self.assertEqual(x["median_return"],.01)
        self.assertEqual(x["relative_returns"],{"A":.01,"B":-.01})
        self.assertEqual(x["positive_fraction"],.5)
    def test_empty_observations(self):
        x=list(describe([{"available_at_ms":60000,"assets":{"A":{"available_at_ms":60000,"return_60s":None}}}]))[0]
        self.assertIsNone(x["median_return"])
        self.assertFalse(x["predictive_validated"])
