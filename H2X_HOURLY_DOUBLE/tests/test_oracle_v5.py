import unittest
from H2X_HOURLY_DOUBLE.oracle_v5 import benchmark

def record(n):
    return {"status":"TRADING","limit_order_filter_fields_present":True,
            "filters":{"LOT_SIZE":{"stepSize":"0.01","minQty":"0.01","maxQty":"100000"},
                       "NOTIONAL":{"minNotional":str(n),"maxNotional":"100000"}}}

class OracleV5Tests(unittest.TestCase):
    def test_lower_minimum(self):
        bars={"A":[{"open":1,"close":2}]+[{"open":1,"close":1}]*59}
        self.assertGreater(benchmark(bars,{"A":record(1)})["multiple"],1)
        self.assertEqual(benchmark(bars,{"A":record(5)})["trades"],0)
    def test_missing_evidence(self):
        self.assertEqual(benchmark({"A":[{"open":1,"close":2}]*60},{})["multiple"],1)
    def test_flat(self):
        self.assertEqual(benchmark({"A":[{"open":1,"close":1}]*60},{"A":record(1)})["trades"],0)
