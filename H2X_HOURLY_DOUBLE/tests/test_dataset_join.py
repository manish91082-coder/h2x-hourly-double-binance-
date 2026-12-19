import unittest
from H2X_HOURLY_DOUBLE.dataset_join import join, partition

class JoinTests(unittest.TestCase):
    def test_join(self):
        p=[{"available_at_ms":60000,"assets":{"A":{"available_at_ms":60000,"return_60s":.01}}}]
        y={"A":[{"feature_time_ms":60000,"horizon_seconds":60,"label_available_at_ms":120000,"print_return":.02}]}
        rows=list(join(p,y))
        self.assertEqual(len(rows),1)
        self.assertNotIn("print_return",rows[0]["features"])
        self.assertEqual(len(partition(rows,120000,240000)["purged"]),1)
    def test_partition(self):
        rows=[{"feature_time_ms":t,"outcome":{"label_available_at_ms":t+60000}} for t in (0,60000,120000,180000,240000)]
        p=partition(rows,120000,240000)
        self.assertEqual({k:len(v) for k,v in p.items()},{"train":1,"validation":1,"test":1,"purged":2})
    def test_bad_maturity(self):
        with self.assertRaises(ValueError):
            list(join([],{"A":[{"feature_time_ms":0,"horizon_seconds":60,"label_available_at_ms":1}]}))
