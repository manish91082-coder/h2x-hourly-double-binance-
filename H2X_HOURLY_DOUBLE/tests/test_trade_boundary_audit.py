import unittest
from H2X_HOURLY_DOUBLE.trade_boundary_audit import audit

class BoundaryTests(unittest.TestCase):
    def test_adjacent(self):
        x=audit([{"a":2,"T":10},{"a":3,"T":19}],10,20,{"a":1,"T":9},{"a":4,"T":20})
        self.assertTrue(x["adjacent_boundaries_verified"])
        self.assertFalse(x["independent_coverage_verified"])
    def test_missing(self):
        self.assertFalse(audit([{"a":2,"T":10}],10,20,None,{"a":3,"T":20})["adjacent_boundaries_verified"])
    def test_gap(self):
        self.assertFalse(audit([{"a":2,"T":10},{"a":4,"T":19}],10,20,{"a":1,"T":9},{"a":5,"T":20})["adjacent_boundaries_verified"])
