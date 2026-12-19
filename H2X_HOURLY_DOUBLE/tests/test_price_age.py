import unittest
from H2X_HOURLY_DOUBLE.price_age import annotate

class AgeTests(unittest.TestCase):
    def test_age(self):
        rows=[{"available_at_ms":i*5000,"last_print":1 if i==1 else None} for i in range(1,5)]
        x=list(annotate(rows))
        self.assertEqual([r["bounded_print"] for r in x],[1,1,1,None])
        self.assertEqual(x[2]["age_upper_bound_ms"],15000)
    def test_prefix(self):
        a=[{"available_at_ms":5000,"last_print":None}]
        self.assertEqual(list(annotate(a)),list(annotate(a+[{"available_at_ms":10000,"last_print":2}]))[:1])
    def test_gap(self):
        with self.assertRaises(ValueError):
            list(annotate([{"available_at_ms":5000,"last_print":1},{"available_at_ms":15000,"last_print":1}]))
