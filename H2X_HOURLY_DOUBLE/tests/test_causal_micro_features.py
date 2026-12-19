import unittest
from H2X_HOURLY_DOUBLE.causal_micro_features import extract

def rows(n):
    return [{"available_at_ms":i*5000,"last_print":str(i+1),"buy_quote_volume":"2","sell_quote_volume":"1","aggregate_trade_count":1} for i in range(1,n+1)]

class CausalTests(unittest.TestCase):
    def test_prefix_invariance(self):
        a=rows(24)
        b=a+rows(36)[24:]
        self.assertEqual(list(extract(a)),list(extract(b))[:1])
    def test_missing(self):
        a=rows(24)
        a[-1]["last_print"]=None
        x=list(extract(a))[0]
        self.assertIsNone(x["return_5s"])
        self.assertIsNone(x["realized_volatility_60s"])
    def test_gap(self):
        a=rows(24)
        del a[5]
        with self.assertRaises(ValueError):
            list(extract(a))
