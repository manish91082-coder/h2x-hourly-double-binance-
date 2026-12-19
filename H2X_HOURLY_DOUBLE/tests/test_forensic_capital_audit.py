import unittest
from H2X_HOURLY_DOUBLE.forensic_capital_audit import audit

class CapitalAuditTests(unittest.TestCase):
    def test_policy_boundary(self):
        result=audit({"transactions":[
            {"side":"BUY","symbol":"A","minute":0,"cash_before":1},
            {"side":"SELL"},
            {"side":"BUY","symbol":"B","minute":2,"cash_before":0.9}]})
        self.assertEqual(result["buy_count"],2)
        self.assertEqual(result["allocation_violations"],2)
        self.assertTrue(result["rows"][0]["assumed_minimum_fits_before_costs"])
        self.assertFalse(result["rows"][1]["assumed_minimum_fits_before_costs"])
        self.assertFalse(result["historical_execution_verified"])
        self.assertEqual(result["live_orders"],0)
    def test_empty(self):
        self.assertEqual(audit({"transactions":[]})["buy_count"],0)
