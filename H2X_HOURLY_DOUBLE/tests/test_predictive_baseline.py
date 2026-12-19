import unittest
from H2X_HOURLY_DOUBLE.predictive_baseline import benchmark

def row(t,x,y):
    return {"feature_time_ms":t,"features":{"return_60s":x},"outcome":{"horizon_seconds":60,"label_available_at_ms":t+60000,"print_return":y}}

class BaselineTests(unittest.TestCase):
    def test_linear(self):
        r=benchmark([row(0,1,2),row(60000,2,4)],[row(180000,3,6)])
        self.assertAlmostEqual(r["models"]["linear"]["mse"],0)
        self.assertFalse(r["executable_return_verified"])
    def test_leakage(self):
        with self.assertRaises(ValueError):
            benchmark([row(0,1,2),row(60000,2,4)],[row(120000,3,6)])
    def test_missing(self):
        with self.assertRaises(ValueError):
            benchmark([row(0,1,2),row(60000,2,4)],[row(180000,None,6)])
