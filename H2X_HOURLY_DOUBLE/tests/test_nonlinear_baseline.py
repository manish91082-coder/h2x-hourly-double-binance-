import unittest
from H2X_HOURLY_DOUBLE.nonlinear_baseline import benchmark

def rows(start,n):
    out=[]
    for i in range(n):
        x=(i%11-5)/5
        t=start+i*120000
        out.append({"feature_time_ms":t,"features":{"return_60s":x},"outcome":{"horizon_seconds":60,"label_available_at_ms":t+60000,"print_return":x*x*.01}})
    return out

class NonlinearTest(unittest.TestCase):
    def test_quadratic_signal(self):
        r=benchmark(rows(0,110),rows(20000000,55))
        self.assertEqual(r["expanded_features"],63)
        self.assertLess(r["models"]["quadratic_1.0"]["mae"],r["models"]["zero"]["mae"])
        self.assertFalse(r["executable_return_verified"])
    def test_leakage(self):
        with self.assertRaises(ValueError):
            benchmark(rows(0,110),rows(1000,55))
    def test_small_sample(self):
        with self.assertRaises(ValueError):
            benchmark(rows(0,10),rows(20000000,55))
