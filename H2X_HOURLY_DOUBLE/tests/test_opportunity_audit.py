import unittest
from H2X_HOURLY_DOUBLE.opportunity_audit import evaluate

def row(t,s,score,y,h=60):
    return {"symbol":s,"feature_time_ms":t,"features":{"available_at_ms":t,"return_60s":score},"outcome":{"horizon_seconds":h,"label_available_at_ms":t+h*1000,"print_return":y}}

class OpportunityTest(unittest.TestCase):
    def test_rank_not_outcome(self):
        r=evaluate([row(0,"A",.02,-.1),row(0,"B",.01,.5)],fee_bps=0,spread_bps=0,slippage_bps=0)
        self.assertAlmostEqual(r["complete_case_diagnostic"]["ending_capital"],9)
    def test_missing_not_replaced(self):
        r=evaluate([row(0,"A",.02,None),row(0,"B",.01,.5)])
        self.assertEqual(r["missing_selected_outcomes"],1)
        self.assertFalse(r["full_path_verified"])
    def test_overlap(self):
        r=evaluate([row(0,"A",.02,.1,300),row(60000,"A",.02,.1,300)],horizon=300)
        self.assertEqual(r["selected"],1)
    def test_cost_gate(self):
        self.assertEqual(evaluate([row(0,"A",.0001,.5)])["selected"],0)
    def test_duplicate(self):
        x=row(0,"A",.02,.1)
        with self.assertRaises(ValueError):
            evaluate([x,x])
    def test_timestamp(self):
        x=row(0,"A",.02,.1)
        x["features"]["available_at_ms"]=1
        with self.assertRaises(ValueError):
            evaluate([x])
