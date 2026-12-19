import unittest
from H2X_HOURLY_DOUBLE.cross_asset_panel import align

class PanelTests(unittest.TestCase):
    def test_alignment(self):
        x=align({"A":[{"available_at_ms":120000,"return_60s":.01}],"B":[{"available_at_ms":120000,"return_60s":None}]},["A","B"],0,120000)
        self.assertEqual(x[0]["valid_return_count"],1)
        self.assertEqual(x[0]["missing_return_symbols"],["B"])
    def test_missing_asset(self):
        with self.assertRaises(ValueError):
            align({},["A"],0,120000)
    def test_wrong_time(self):
        with self.assertRaises(ValueError):
            align({"A":[{"available_at_ms":60000}]},["A"],0,120000)
