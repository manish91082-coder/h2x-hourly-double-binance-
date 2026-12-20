import unittest

from H2X_HOURLY_DOUBLE.hourly_eligibility import eligible
from H2X_HOURLY_DOUBLE.opportunity_audit import evaluate


class HourlyEligibilityTests(unittest.TestCase):
    def test_hour_end_allows_maturity_but_excludes_later_exits(self):
        timestamp = 3_540_000
        panel = iter([{"available_at_ms": timestamp, "assets": {
            "A": {"available_at_ms": timestamp, "return_60s": 0.02},
        }}])
        rows = list(eligible(panel, {}, 0, 3_600_000))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["outcome"]["label_available_at_ms"], 3_600_000)
        self.assertTrue(rows[0]["outcome"]["label_absent"])

    def test_missing_top_ranked_outcome_cannot_select_runner_up(self):
        timestamp = 60_000
        panel = [{"available_at_ms": timestamp, "assets": {
            "A": {"available_at_ms": timestamp, "return_60s": 0.02},
            "B": {"available_at_ms": timestamp, "return_60s": 0.01},
        }}]
        labels = {"B": [{
            "feature_time_ms": timestamp, "horizon_seconds": 60,
            "label_available_at_ms": 120_000, "print_return": 0.08,
        }]}
        result = evaluate(eligible(panel, labels, 0, 3_600_000))
        self.assertEqual(result["selected"], 1)
        self.assertEqual(result["missing_selected_outcomes"], 1)
        self.assertEqual(result["complete_case_diagnostic"]["trades"], 0)
        self.assertFalse(result["full_path_verified"])
