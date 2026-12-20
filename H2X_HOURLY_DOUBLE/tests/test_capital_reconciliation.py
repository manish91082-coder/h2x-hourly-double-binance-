import unittest
from H2X_HOURLY_DOUBLE.capital_reconciliation import reconcile

def hours(f=1):
    return [{"start_ms":i*3600000,"end_ms":(i+1)*3600000,"factor":f,"full_path_verified":True} for i in range(24)]

class CapitalTest(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(reconcile(hours(2))["ending_capital"],167772160)
    def test_no_trade(self):
        self.assertEqual(reconcile(hours())["ending_capital"],10)
    def test_missing(self):
        h=hours()
        h[4]["full_path_verified"]=False
        r=reconcile(h)
        self.assertIsNone(r["ending_capital"])
        self.assertEqual(r["hours"][3]["capital"],10)
        self.assertFalse(r["full_path_verified"])
    def test_gap(self):
        h=hours()
        h[4]["start_ms"]+=1
        with self.assertRaises(ValueError):
            reconcile(h)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            reconcile(hours(-1))
    def test_variable(self):
        h=hours()
        h[0]["factor"]=.5
        h[1]["factor"]=2
        self.assertEqual(reconcile(h)["ending_capital"],10)
    def test_zero(self):
        self.assertEqual(reconcile(hours(0))["ending_capital"],0)
