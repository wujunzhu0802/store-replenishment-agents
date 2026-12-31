"""Tests for member B deliverables: inbound transit tracker and A3."""

import unittest

from core.snapshot import load_snapshot
from orchestrator import runner
from skills.inbound_transit_tracker.tracker import track_transit

SAMPLE = "data/sample_snapshot.json"


class TransitTrackerTests(unittest.TestCase):
    def test_on_time_order(self):
        metrics = track_transit(
            [{"qty": 20, "eta": "2026-12-26", "status": "on_time"}],
            snapshot_at="2026-12-24T09:00:00+08:00",
        )
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["total_transit_qty"], 20)
        self.assertEqual(metrics["delayed_qty"], 0)
        self.assertFalse(metrics["included_in_onhand"])

    def test_empty_list_means_no_transit(self):
        metrics = track_transit([], snapshot_at="2026-12-24T09:00:00+08:00")
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["total_transit_qty"], 0)
        self.assertIsNone(metrics["earliest_eta"])

    def test_missing_data_needs_review(self):
        metrics = track_transit(None)
        self.assertEqual(metrics["status"], "needs_review")
        self.assertIn("transit_missing", metrics["rules_hit"])

    def test_delayed_by_date(self):
        metrics = track_transit(
            [{"qty": 5, "eta": "2026-12-20", "status": "on_time"}],
            snapshot_at="2026-12-24T09:00:00+08:00",
        )
        self.assertEqual(metrics["delayed_qty"], 5)
        self.assertIn("transit_delayed", metrics["rules_hit"])


class AgentA3Tests(unittest.TestCase):
    def test_a3_in_runner(self):
        report = runner.run(load_snapshot(SAMPLE), audit_path=None)
        self.assertIn("A3", report["registered_agents"])
        results = {
            item["agent_id"]: item
            for item in report["sku_reports"]["SKU-1001"]["agent_results"]
        }
        self.assertEqual(results["A3"]["status"], "success")
        self.assertEqual(results["A3"]["result"]["metrics"]["total_transit_qty"], 20)


if __name__ == "__main__":
    unittest.main()
