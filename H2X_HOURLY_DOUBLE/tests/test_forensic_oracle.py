import unittest
from H2X_HOURLY_DOUBLE.forensic_oracle import reconstruct


class ForensicTests(unittest.TestCase):
    def test_flat_no_trade(self):
        result = reconstruct({"A":[{"open":100,"close":100}]*60})
        self.assertEqual(result["multiple"],1)
        self.assertEqual(result["transactions"],[])

    def test_ledger_reconciliation(self):
        result = reconstruct({"A":[{"open":100,"close":102}]*60})
        balance = 1.0
        held = None
        last_sell = -1
        for t in result["transactions"]:
            q, p = t["quantity"], t["raw_price"]
            if t["side"] == "BUY":
                self.assertIsNone(held)
                self.assertGreater(t["minute"],last_sell)
                self.assertAlmostEqual(balance,q*p*1.0003+t["fee"])
                held = (t["symbol"],q)
                balance = 0
            else:
                self.assertEqual(held,(t["symbol"],q))
                balance = q*p*.9997-t["fee"]
                self.assertAlmostEqual(balance,t["cash_after"])
                held = None
                last_sell = t["minute"]
        self.assertIsNone(held)
        self.assertAlmostEqual(balance,result["multiple"])
        self.assertTrue(result["reconciled"])
