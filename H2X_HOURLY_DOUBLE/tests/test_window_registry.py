import unittest
from H2X_HOURLY_DOUBLE.window_registry import validate

def w(t,i):
    return {"start_ms":t,"end_ms":t+3600000,"artifact_id":i,"sha256":"a"*64}

class RegistryTests(unittest.TestCase):
    def test_adjacent(self):
        self.assertEqual(validate([w(3600000,2),w(0,1)]),[w(0,1),w(3600000,2)])
    def test_overlap(self):
        with self.assertRaises(ValueError):
            validate([w(0,1),w(0,2)])
    def test_duplicate_artifact(self):
        with self.assertRaises(ValueError):
            validate([w(0,1),w(3600000,1)])
    def test_digest(self):
        with self.assertRaises(ValueError):
            validate([dict(w(0,1),sha256="bad")])

    def test_actual_bytes(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from H2X_HOURLY_DOUBLE.window_registry import verify_artifact
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"artifact"
            p.write_bytes(b"market data")
            entry=dict(w(0,1),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertTrue(verify_artifact(entry,p))
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_artifact(entry,p)

    def test_legacy_alignment(self):
        entry=w(60000,1)
        with self.assertRaises(ValueError):
            validate([entry])
        self.assertEqual(validate([entry],legacy=True),[entry])
        with self.assertRaises(ValueError):
            validate([w(1,1)],legacy=True)

    def test_legacy_bytes(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from H2X_HOURLY_DOUBLE.window_registry import verify_artifact
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"artifact"
            p.write_bytes(b"legacy")
            entry=dict(w(60000,1),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertTrue(verify_artifact(entry,p,legacy=True))
            with self.assertRaises(ValueError):
                verify_artifact(entry,p)
            p.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_artifact(entry,p,legacy=True)
