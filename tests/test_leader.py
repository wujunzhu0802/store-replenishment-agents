"""Tests for team lead deliverables: base skills and A1."""

import copy
import unittest

from core.models import AgentResult, Delegation
from core.snapshot import load_snapshot
from orchestrator import runner
from skills.fanout_orchestrator.orchestrator import fanout, merge
from skills.replenishment_audit_logger.logger import AuditLogger
from skills.sales_velocity_estimator.estimator import estimate
from skills.snapshot_contract_validator.validator import (
    ValidationError,
    validate_delegation,
    validate_snapshot_contract,
)

SAMPLE = "data/sample_snapshot.json"


class ValidatorTests(unittest.TestCase):
    def test_valid_snapshot(self):
        info = validate_snapshot_contract(load_snapshot(SAMPLE))
        self.assertTrue(info["valid"])
        self.assertEqual(info["sku_count"], 2)

    def test_snapshot_time_mismatch(self):
        bad = load_snapshot(SAMPLE)
        bad["sales_7d"]["snapshot_at"] = "2026-12-23T09:00:00+08:00"
        with self.assertRaises(ValidationError):
            validate_snapshot_contract(bad)

    def test_delegation_six_fields(self):
        d = Delegation(
            target="A1",
            context={"snapshot_at": "t1"},
            permissions={"read": ["sales_7d"]},
            expected_output="metrics",
            completion_criteria=["口径写清"],
            failure_behavior="人工决策",
            task_id="task-1",
            snapshot_at="t1",
        )
        self.assertTrue(validate_delegation(d)["valid"])

        d.expected_output = ""
        with self.assertRaises(ValidationError):
            validate_delegation(d)


class EstimatorTests(unittest.TestCase):
    def test_basic_velocity_and_trend(self):
        metrics = estimate([12, 15, 14, 18, 20, 25, 22], rules={"safety_days": 3, "target_days": 7})
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["daily_avg"], 18.0)
        self.assertEqual(metrics["trend"], "rising")
        self.assertEqual(metrics["safety_demand"], 54)
        self.assertEqual(metrics["target_demand"], 126)

    def test_promotion_day_exclusion(self):
        series = [
            {"date": "2026-12-19", "qty": 10},
            {"date": "2026-12-20", "qty": 99},
            {"date": "2026-12-21", "qty": 10},
            {"date": "2026-12-22", "qty": 10},
        ]
        metrics = estimate(series, promotion_dates=["2026-12-20"])
        self.assertEqual(metrics["valid_days"], 3)
        self.assertEqual(metrics["daily_avg"], 10.0)
        self.assertIn("promotion_day_excluded", metrics["rules_hit"])

    def test_insufficient_days(self):
        metrics = estimate([5, 6])
        self.assertEqual(metrics["status"], "needs_review")
        self.assertIsNone(metrics["daily_avg"])
        self.assertIn("insufficient_valid_days", metrics["rules_hit"])


class OrchestratorTests(unittest.TestCase):
    def test_fanout_preserves_failure(self):
        def ok():
            return AgentResult("A1", "t1", "s1", "success")

        def boom():
            raise RuntimeError("bad data")

        results = fanout([("A1", ok), ("A2", boom)])
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].status, "success")
        self.assertEqual(results[1].status, "failed")
        self.assertIn("bad data", results[1].failure_reason)

    def test_merge_degrades_on_failure(self):
        results = [
            AgentResult("A1", "t1", "s1", "success"),
            AgentResult("A2", "t1", "s1", "failed", failure_reason="missing"),
        ]
        decision = merge(results, ["A1", "A2"], "s1")
        self.assertEqual(decision["status"], "degraded")
        self.assertEqual(decision["action"], "人工决策")

    def test_audit_logger(self):
        logger = AuditLogger()
        logger.log(AgentResult("A1", "t1", "s1", "success"))
        logger.log_human_override("t1", "本店补货", "店长")
        self.assertEqual(logger.summary()["total"], 2)


class RunnerTests(unittest.TestCase):
    def test_a1_result_in_runner(self):
        snapshot = load_snapshot(SAMPLE)
        report = runner.run(snapshot, audit_path=None)
        self.assertEqual(report["status"], "partial")
        self.assertIn("A1", report["registered_agents"])
        self.assertNotIn("A1", report["pending_agents"])
        results = {
            item["agent_id"]: item
            for item in report["sku_reports"]["SKU-1001"]["agent_results"]
        }
        a1 = results["A1"]
        self.assertEqual(a1["status"], "success")
        self.assertEqual(a1["result"]["metrics"]["daily_avg"], 18.0)


if __name__ == "__main__":
    unittest.main()
