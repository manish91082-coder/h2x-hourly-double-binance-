import unittest
from H2X_HOURLY_DOUBLE.multivariate_baseline import benchmark

def rows(start,n):
    return [{"feature_time_ms":start+i*60000,"features":{"return_60s":(i%7-3)*.001,"imbalance_60s":None},"outcome":{"horizon_seconds":60,"label_available_at_ms":start+(i+1)*60000,"print_return":(i%7-3)*.002}} for i in range(n)]

class TestMultivariate(unittest.TestCase):
    def test_signal_and_missing(self):
        result=benchmark(rows(0,100),rows(7000000,30))
        self.assertLess(result["models"]["ridge_0.01"]["mae"],result["models"]["zero"]["mae"])
        self.assertFalse(result["executable_return_verified"])
    def test_leakage(self):
        with self.assertRaises(ValueError):
            benchmark(rows(0,100),rows(1000,30))
    def test_small_sample(self):
        with self.assertRaises(ValueError):
            benchmark(rows(0,5),rows(7000000,30))
