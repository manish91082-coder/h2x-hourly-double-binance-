import unittest
from H2X_HOURLY_DOUBLE.relative_strength import enrich

def panel(values):
    return [{"available_at_ms":60000,"assets":{str(i):{"available_at_ms":60000,"return_60s":v} for i,v in enumerate(values)}}]

class RelativeStrengthTest(unittest.TestCase):
    def test_rank_and_ties(self):
        a=next(enrich(panel([0.,1.,1.,2.])))["assets"]
        self.assertEqual(a["1"]["relative_rank_60s"],.5)
        self.assertEqual(a["3"]["relative_return_60s"],1.)
    def test_coverage(self):
        a=next(enrich(panel([0.,1.,None,None])))["assets"]
        self.assertEqual(a["0"]["market_coverage"],.5)
        self.assertIsNone(a["0"]["relative_return_60s"])
    def test_timestamp(self):
        p=panel([0.,1.])
        p[0]["assets"]["0"]["available_at_ms"]=120000
        with self.assertRaises(ValueError):
            list(enrich(p))
