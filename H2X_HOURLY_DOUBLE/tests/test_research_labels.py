import unittest
from H2X_HOURLY_DOUBLE.research_labels import labels

class LabelTests(unittest.TestCase):
    def test_maturity(self):
        rows=[{"available_at_ms":t,"last_print":100 if t<120000 else 110} for t in range(60000,120001,5000)]
        x=list(labels(rows))
        self.assertEqual(len(x),1)
        self.assertEqual(x[0]["label_available_at_ms"],120000)
        self.assertAlmostEqual(x[0]["print_return"],.1)
        self.assertFalse(x[0]["executable_return_verified"])
    def test_missing(self):
        rows=[{"available_at_ms":t,"last_print":None} for t in range(60000,120001,5000)]
        self.assertIsNone(list(labels(rows))[0]["print_return"])
    def test_gap(self):
        with self.assertRaises(ValueError):
            list(labels([{"available_at_ms":0,"last_print":1},{"available_at_ms":10000,"last_print":1}]))
