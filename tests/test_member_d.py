"""Tests for member D deliverables and full five-agent integration."""

import copy
import unittest

from core.snapshot import load_snapshot
from orchestrator import runner
from skills.replenishment_draft_composer.composer import compose_draft

SAMPLE = "data/sample_snapshot.json"


class DraftComposerTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = load_snapshot(SAMPLE)
        self.report = runner.run(self.snapshot, audit_path=None)
        self.upstream = {
            item["agent_id"]: item
            for item in self.report["sku_reports"]["SKU-1001"]["agent_results"]
            if item["agent_id"] != "A5"
        }

    def test_neighbor_transfer_draft(self):
        draft = compose_draft(
            self.upstream,
            "SH-A01",
            "SKU-1001",
            self.snapshot["rules"],
            [],
        )
        self.assertEqual(draft["status"], "success")
        self.assertEqual(draft["action"], "邻店调拨")
        self.assertEqual(draft["transfer_qty"], 21)
        self.assertEqual(draft["purchase_qty"], 65)
        self.assertTrue(draft["approval_required"])
        self.assertEqual(len(draft["transfer_plan"]), 2)

    def test_degraded_never_hard_calculates(self):
        draft = compose_draft(
            self.upstream,
            "SH-A01",
            "SKU-1001",
            self.snapshot["rules"],
            ["A2 failed: missing stock"],
        )
        self.assertEqual(draft["action"], "人工决策")
        self.assertIsNone(draft["quantity"])


class FullIntegrationTests(unittest.TestCase):
    def test_all_five_agents_registered(self):
        report = runner.run(load_snapshot(SAMPLE), audit_path=None)
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["registered_agents"], ["A1", "A2", "A3", "A4", "A5"])
        self.assertEqual(report["pending_agents"], [])
        self.assertEqual(report["audit_summary"]["total"], 10)

        sku1 = report["sku_reports"]["SKU-1001"]
        self.assertEqual(sku1["draft"]["action"], "邻店调拨")
        self.assertEqual(sku1["draft"]["transfer_qty"], 21)
        self.assertEqual(sku1["draft"]["purchase_qty"], 65)

        sku2 = report["sku_reports"]["SKU-1002"]
        self.assertEqual(sku2["draft"]["action"], "不动作")

    def test_partial_failure_degrades_to_human(self):
        snapshot = copy.deepcopy(load_snapshot(SAMPLE))
        del snapshot["onhand_stock"]["SH-A01"]["SKU-1001"]
        report = runner.run(snapshot, audit_path=None)
        self.assertEqual(report["status"], "degraded")
        sku1 = report["sku_reports"]["SKU-1001"]
        self.assertEqual(sku1["merge"]["status"], "degraded")
        self.assertEqual(sku1["draft"]["action"], "人工决策")
        self.assertIsNone(sku1["draft"]["quantity"])


if __name__ == "__main__":
    unittest.main()
