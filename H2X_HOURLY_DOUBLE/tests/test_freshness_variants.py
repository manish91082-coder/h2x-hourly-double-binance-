import unittest
from H2X_HOURLY_DOUBLE.freshness_variants import variants

class VariantTests(unittest.TestCase):
    def test_caps(self):
        bins=[{"available_at_ms":t,"last_print":100 if t==5000 else 110 if t==65000 else None} for t in range(5000,70001,5000)]
        x=dict(variants(bins,[70000]))
        self.assertIsNone(x[5000][0]["return_60s"])
        self.assertAlmostEqual(x[10000][0]["return_60s"],.1)
    def test_prefix(self):
        bins=[{"available_at_ms":t,"last_print":1} for t in range(5000,70001,5000)]
        self.assertEqual(list(variants(bins,[65000])),list(variants(bins[:-1],[65000])))
