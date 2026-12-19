import unittest
from H2X_HOURLY_DOUBLE.trade_pagination import collect

class PaginationTests(unittest.TestCase):
    def test_boundary(self):
        pages=iter([[{"T":1,"a":10},{"T":2,"a":11}],[{"T":3,"a":12},{"T":5,"a":13}]])
        rows,meta=collect(lambda _:next(pages),0,5,limit=2)
        self.assertEqual(len(rows),3)
        self.assertEqual(meta["termination"],"right_boundary_observed")
        self.assertFalse(meta["coverage_verified"])
    def test_gap(self):
        with self.assertRaises(ValueError):
            collect(lambda _:[{"T":1,"a":1},{"T":2,"a":3}],0,5,limit=2)
    def test_budget(self):
        with self.assertRaises(ValueError):
            collect(lambda _:[{"T":1,"a":1}],0,5,max_pages=1,limit=1)
