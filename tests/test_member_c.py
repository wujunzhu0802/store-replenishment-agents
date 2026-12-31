"""Tests for member C deliverables: neighbor transfer matcher and A4."""

import unittest

from core.snapshot import load_snapshot
from orchestrator import runner
from skills.neighbor_transfer_matcher.matcher import match_transferable

SAMPLE = "data/sample_snapshot.json"


class NeighborMatcherTests(unittest.TestCase):
    def test_sorted_candidates(self):
        stock = {
            "SH-A02": {"SKU-1001": {"transferable": 15}},
            "SH-A03": {"SKU-1001": {"transferable": 6}},
        }
        metrics = match_transferable(stock, "SKU-1001")
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["total_transferable"], 21)
        self.assertEqual(metrics["candidates"][0]["store"], "SH-A02")

    def test_transferable_only_filter(self):
        stock = {"SH-A02": {"SKU-1001": {"transferable": 15, "allowed": False}}}
        metrics = match_transferable(stock, "SKU-1001", {"transferable_only": True})
        self.assertEqual(metrics["total_transferable"], 0)
        self.assertIn("不允许跨店调拨", metrics["excluded"][0]["reason"])

    def test_missing_neighbor_data(self):
        metrics = match_transferable(None, "SKU-1001")
        self.assertEqual(metrics["status"], "needs_review")
        self.assertIn("neighbor_data_unavailable", metrics["rules_hit"])


class AgentA4Tests(unittest.TestCase):
    def test_a4_in_runner(self):
        report = runner.run(load_snapshot(SAMPLE), audit_path=None)
        self.assertIn("A4", report["registered_agents"])
        results = {
            item["agent_id"]: item
            for item in report["sku_reports"]["SKU-1001"]["agent_results"]
        }
        self.assertEqual(results["A4"]["status"], "success")
        self.assertEqual(results["A4"]["result"]["metrics"]["total_transferable"], 21)


if __name__ == "__main__":
    unittest.main()
