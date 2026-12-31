"""Tests for member A deliverables: onhand stock checker and A2."""

import unittest

from core.snapshot import load_snapshot
from orchestrator import runner
from skills.stock_onhand_checker.checker import check_onhand

SAMPLE = "data/sample_snapshot.json"


class OnhandCheckerTests(unittest.TestCase):
    def test_shelf_plus_backroom(self):
        metrics = check_onhand({"shelf": 8, "backroom": 12})
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["onhand_qty"], 20)
        self.assertFalse(metrics["transit_included"])

    def test_stale_requires_count(self):
        metrics = check_onhand({"shelf": 8, "backroom": 12, "stale": True})
        self.assertEqual(metrics["status"], "needs_review")
        self.assertTrue(metrics["count_required"])
        self.assertIn("stale_stock_needs_count", metrics["rules_hit"])

    def test_invalid_fields(self):
        metrics = check_onhand({"shelf": -1, "backroom": 12})
        self.assertEqual(metrics["status"], "needs_review")

    def test_missing_record(self):
        metrics = check_onhand(None)
        self.assertEqual(metrics["status"], "failed")


class AgentA2Tests(unittest.TestCase):
    def test_a2_in_runner(self):
        report = runner.run(load_snapshot(SAMPLE), audit_path=None)
        self.assertIn("A2", report["registered_agents"])
        results = {
            item["agent_id"]: item
            for item in report["sku_reports"]["SKU-1001"]["agent_results"]
        }
        self.assertEqual(results["A2"]["status"], "success")
        self.assertEqual(results["A2"]["result"]["metrics"]["onhand_qty"], 20)


if __name__ == "__main__":
    unittest.main()
