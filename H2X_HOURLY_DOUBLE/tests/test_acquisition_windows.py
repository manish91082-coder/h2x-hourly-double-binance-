import unittest
from H2X_HOURLY_DOUBLE.acquisition_windows import plan,HOUR

class WindowPlanTests(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(plan(3*HOUR+60000,[],2),[{"start_ms":HOUR,"end_ms":2*HOUR},{"start_ms":2*HOUR,"end_ms":3*HOUR}])
    def test_lag(self):
        self.assertEqual(plan(3*HOUR,[],1)[0]["end_ms"],2*HOUR)
    def test_legacy_overlap(self):
        existing=[{"start_ms":HOUR+60000,"end_ms":2*HOUR+60000,"artifact_id":1,"sha256":"a"*64}]
        self.assertEqual(plan(4*HOUR+60000,existing,3),[{"start_ms":3*HOUR,"end_ms":4*HOUR}])
    def test_invalid(self):
        for count in (0,25,True):
            with self.assertRaises(ValueError):
                plan(30*HOUR,[],count)
