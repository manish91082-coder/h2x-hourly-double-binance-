import unittest
from H2X_HOURLY_DOUBLE.panel_quality import summarize

class QualityTests(unittest.TestCase):
    def test_missing(self):
        x=list(summarize([{"available_at_ms":60000,"assets":{"A":{"available_at_ms":60000,"return_60s":.02},"B":{"available_at_ms":60000,"return_60s":None}}}]))[0]
        self.assertEqual(x["coverage_fraction"],.5)
        self.assertEqual(x["median_observed_return"],.02)
        self.assertEqual(x["missing_symbols"],["B"])
    def test_mismatch(self):
        with self.assertRaises(ValueError):
            list(summarize([{"available_at_ms":60000,"assets":{"A":{"available_at_ms":0}}}]))
    def test_empty(self):
        with self.assertRaises(ValueError):
            list(summarize([{"available_at_ms":60000,"assets":{}}]))
