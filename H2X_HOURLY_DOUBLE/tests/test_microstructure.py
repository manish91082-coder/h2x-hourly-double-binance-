import unittest
from H2X_HOURLY_DOUBLE.microstructure import reconstruct

def trade(t,a,m=False):
    return {"T":t,"a":a,"p":"2","q":"3","m":m}

class MicrostructureTests(unittest.TestCase):
    def test_boundary(self):
        x=list(reconstruct([trade(4999,1),trade(5000,2,True)],0,60000))
        self.assertEqual(len(x),12)
        self.assertEqual(x[0]["buy_quote_volume"],"6")
        self.assertEqual(x[1]["sell_quote_volume"],"6")
        self.assertEqual(x[2]["aggregate_trade_count"],0)
        self.assertIsNone(x[0]["trailing_60s_imbalance"])
        self.assertEqual(x[-1]["trailing_60s_imbalance"],"0")
        self.assertTrue(x[-1]["feature_refresh"])
        self.assertFalse(x[-1]["executable_quote_verified"])
    def test_gap(self):
        with self.assertRaises(ValueError):
            list(reconstruct([trade(1,1),trade(2,3)],0,5000))
    def test_empty(self):
        x=list(reconstruct([],0,5000))
        self.assertIsNone(x[0]["last_print"])
        self.assertFalse(x[0]["coverage_verified"])
