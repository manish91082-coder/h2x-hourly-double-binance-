import unittest
from H2X_HOURLY_DOUBLE.maximum_performance import evaluate,TARGET

def row(c,level="held_out",start=0):
    return dict(strategy="baseline",evidence=level,start_ms=start,end_ms=start+86400000,initial_capital=10,net_ending_capital=c)

class MaximumPerformanceTests(unittest.TestCase):
    def test_separation(self):
        result={r["evidence"]:r for r in evaluate([row(12),row(100,"oracle")])}
        self.assertEqual(result["held_out"]["best_observed_net_capital"],12)
        self.assertFalse(result["oracle"]["universal_maximum_verified"])
    def test_distribution(self):
        r=evaluate([row(8),row(12,start=86400000),row(10,start=172800000)])[0]
        self.assertEqual((r["median_net_capital"],r["worst_net_capital"],r["target_hits"]),(10,8,0))
    def test_overlap(self):
        self.assertTrue(evaluate([row(10),row(11,start=3600000)])[0]["overlapping_windows"])
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            evaluate([row(10),row(11)])
    def test_target(self):
        self.assertEqual(evaluate([row(TARGET)])[0]["target_hits"],1)
    def test_invalid(self):
        for c in (-1,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                evaluate([row(c)])
