import unittest
from H2X_HOURLY_DOUBLE.cost_sensitivity import factor, simulate

class CostTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertAlmostEqual(factor(.01,10,5,5),1.01*.999**2*.9995**2)
    def test_no_trade(self):
        self.assertEqual(simulate([])["ending_capital"],10)
    def test_compounding(self):
        r=simulate([{"entry_ms":0,"exit_ms":60,"print_return":.1},{"entry_ms":60,"exit_ms":120,"print_return":-.1}],fee_bps=0,spread_bps=0,slippage_bps=0)
        self.assertAlmostEqual(r["ending_capital"],9.9)
        self.assertAlmostEqual(r["max_drawdown"],.1)
        self.assertFalse(r["executable_return_verified"])
    def test_overlap(self):
        with self.assertRaises(ValueError):
            simulate([{"entry_ms":0,"exit_ms":60,"print_return":0},{"entry_ms":59,"exit_ms":120,"print_return":0}])
    def test_invalid(self):
        for args in [(-1.1,0,0,0),(0,-1,0,0),(float("nan"),0,0,0)]:
            with self.assertRaises(ValueError):
                factor(*args)
