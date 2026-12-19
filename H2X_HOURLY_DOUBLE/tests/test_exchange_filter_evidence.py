import unittest
from H2X_HOURLY_DOUBLE.exchange_filter_evidence import parse_snapshot

class ExchangeEvidenceTests(unittest.TestCase):
    def test_current_only(self):
        row={"symbol":"A","status":"TRADING","filters":[
            {"filterType":"LOT_SIZE","stepSize":"0.01","minQty":"0.01","maxQty":"100"},
            {"filterType":"MIN_NOTIONAL","minNotional":"5"}]}
        result=parse_snapshot({"symbols":[row]},"2026-12-19T00:00:00Z",["A","B"])
        self.assertTrue(result["records"]["A"]["limit_order_filter_fields_present"])
        self.assertEqual(result["missing_symbols"],["B"])
        self.assertEqual(result["historical_applicability"],"UNVERIFIED")
        self.assertFalse(result["records"]["A"]["execution_verified"])
    def test_missing_filters(self):
        result=parse_snapshot({"symbols":[{"symbol":"A","filters":[]}]},"2026-12-19T00:00:00Z",["A"])
        self.assertFalse(result["records"]["A"]["limit_order_filter_fields_present"])
    def test_timezone_required(self):
        with self.assertRaises(ValueError):
            parse_snapshot({"symbols":[]},"2026-12-19T00:00:00",[])
