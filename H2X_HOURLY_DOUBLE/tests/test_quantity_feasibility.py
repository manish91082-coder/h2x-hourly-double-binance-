import unittest
from decimal import Decimal
from H2X_HOURLY_DOUBLE.quantity_feasibility import assess

def filters(minimum="1"):
    return {"LOT_SIZE":{"stepSize":"0.1","minQty":"0.1","maxQty":"1000"},
            "NOTIONAL":{"minNotional":minimum,"maxNotional":"10000"}}

class QuantityTests(unittest.TestCase):
    def test_one_vs_five(self):
        self.assertTrue(assess(10,1,filters())["modeled_gate_pass"])
        self.assertFalse(assess(10,1,filters("5"))["modeled_gate_pass"])
    def test_rounding(self):
        x=assess(10,3,filters())
        self.assertEqual(Decimal(x["quantity"]),Decimal("1.6"))
        self.assertEqual(Decimal(x["residual_cash"]),Decimal("5.1952"))
        self.assertFalse(x["execution_verified"])
    def test_invalid(self):
        with self.assertRaises(ValueError):
            assess(10,0,filters())
