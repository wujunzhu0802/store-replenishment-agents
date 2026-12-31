"""Regression tests for team lead iteration: contract guard, fanout traceability and merge."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.models import AgentResult, Delegation
from skills.fanout_orchestrator.orchestrator import fanout, merge
from skills.replenishment_audit_logger.logger import AuditLogger
from skills.sales_velocity_estimator.estimator import estimate
from skills.snapshot_contract_validator.validator import (
    ValidationError,
    validate_delegation,
)


def _delegation(**overrides):
    data = dict(
        target="A1 / SH-A01 / SKU-1001",
        context={"snapshot_at": "s1"},
        permissions={"read": ["sales_7d"], "write": ["速度指标"], "auto_write_external": False},
        expected_output="日均销量",
        completion_criteria=["口径写清"],
        failure_behavior="人工决策",
        task_id="task-1",
        snapshot_at="s1",
    )
    data.update(overrides)
    return Delegation(**data)


class ContractGuardIterationTests(unittest.TestCase):
    def test_external_write_flag_rejected(self):
        d = _delegation(permissions={"read": ["sales_7d"], "auto_write_external": True})
        with self.assertRaises(ValidationError) as ctx:
            validate_delegation(d)
        self.assertIn("auto_write_external", str(ctx.exception))

    def test_malformed_permissions_rejected(self):
        d = _delegation(permissions=["sales_7d"], completion_criteria="口径写清")
        with self.assertRaises(ValidationError) as ctx:
            validate_delegation(d)
        self.assertIn("permissions must be a dict", str(ctx.exception))
        self.assertIn("completion_criteria must be a list", str(ctx.exception))

    def test_valid_delegation_reports_external_write_blocked(self):
        info = validate_delegation(_delegation())
        self.assertTrue(info["valid"])
        self.assertTrue(info["external_write_blocked"])


class FanoutMergeIterationTests(unittest.TestCase):
    def test_failed_callable_keeps_task_and_snapshot_identity(self):
        def boom():
            raise RuntimeError("bad data")

        results = fanout([("A2", boom)], task_id="task-9", snapshot_at="s1")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].status, "failed")
        self.assertEqual(results[0].task_id, "task-9")
        self.assertEqual(results[0].snapshot_at, "s1")

    def test_merge_degrades_on_needs_review(self):
        results = [
            AgentResult("A1", "t1", "s1", "success"),
            AgentResult("A2", "t1", "s1", "needs_review", failure_reason="stale"),
        ]
        decision = merge(results, ["A1", "A2"], "s1")
        self.assertEqual(decision["status"], "degraded")
        self.assertFalse(decision["ready_for_draft"])
        self.assertEqual(decision["action"], "人工决策")
        self.assertEqual(decision["needs_review_agents"], ["A2"])
        self.assertTrue(any("needs_review" in r for r in decision["degraded_reasons"]))


class EstimatorHardeningTests(unittest.TestCase):
    def test_negative_and_non_numeric_records_force_review(self):
        metrics = estimate([10, -3, "bad", 12, 14, 16, 18])
        self.assertEqual(metrics["status"], "needs_review")
        self.assertEqual(metrics["invalid_records"], 2)
        self.assertIn("invalid_sales_records", metrics["rules_hit"])
        self.assertIsNone(metrics["daily_avg"])

    def test_mixed_date_series_does_not_crash(self):
        series = [
            {"date": "2026-12-25", "qty": 10},
            "bad-row",
            {"date": "2026-12-26", "qty": 12},
            {"date": "2026-12-27", "qty": 14},
            {"date": "2026-12-28", "qty": True},
        ]
        metrics = estimate(series, promotion_dates=["2026-12-25"])
        self.assertEqual(metrics["status"], "needs_review")
        self.assertEqual(metrics["promotion_excluded_dates"], ["2026-12-25"])
        self.assertEqual(metrics["invalid_records"], 2)

    def test_invalid_rule_days_force_review(self):
        metrics = estimate([10, 12, 14, 16, 18, 20, 22], rules={"safety_days": 0, "target_days": 7})
        self.assertEqual(metrics["status"], "needs_review")
        self.assertIn("invalid_rule_params", metrics["rules_hit"])
        self.assertIsNone(metrics["target_demand"])

    def test_promotion_excluded_dates_reported(self):
        series = [
            {"date": "2026-12-19", "qty": 10},
            {"date": "2026-12-20", "qty": 99},
            {"date": "2026-12-21", "qty": 10},
            {"date": "2026-12-22", "qty": 10},
        ]
        metrics = estimate(series, promotion_dates=["2026-12-20"])
        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["promotion_excluded_dates"], ["2026-12-20"])
        self.assertEqual(metrics["invalid_records"], 0)


class AuditLoggerIterationTests(unittest.TestCase):
    def test_parallel_writes_keep_jsonl_lines_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            logger = AuditLogger(str(path))
            with ThreadPoolExecutor(max_workers=6) as pool:
                list(pool.map(lambda i: logger.log(AgentResult("A1", f"t{i}", "s1", "success")), range(30)))
            lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 30)
            self.assertEqual(len({r["task_id"] for r in lines}), 30)

    def test_read_records_filters_and_replays_from_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            logger = AuditLogger(str(path))
            logger.log(AgentResult("A1", "task-1", "s1", "success"))
            logger.log(AgentResult("A2", "task-2", "s1", "failed"))
            logger.log_human_override("task-1", "本店补货", "林岚")
            self.assertEqual(len(logger.read_records(task_id="task-1")), 2)
            self.assertEqual(len(logger.read_records(agent_id="A2")), 1)
            fresh = AuditLogger(str(path))
            self.assertEqual(len(fresh.read_records()), 3)


class RunnerTraceIterationTests(unittest.TestCase):
    def test_run_exposes_execution_trace_and_duration(self):
        from core.snapshot import load_snapshot
        from orchestrator import runner

        report = runner.run(load_snapshot("data/sample_snapshot.json"), audit_path=None)
        self.assertGreaterEqual(report["duration_ms"], 0)
        trace = report["sku_reports"]["SKU-1001"]["execution_trace"]
        self.assertEqual([t["agent_id"] for t in trace], ["A1", "A2", "A3", "A4", "A5"])
        for item in trace:
            self.assertIn("duration_ms", item)
            self.assertIn("status", item)

    def test_duplicate_sku_rejected(self):
        from core.snapshot import load_snapshot
        from orchestrator import runner

        snapshot = load_snapshot("data/sample_snapshot.json")
        snapshot["sku_list"].append("SKU-1001")
        with self.assertRaises(ValueError):
            runner.run(snapshot, audit_path=None)

    def test_needs_review_upstream_degrades_whole_task(self):
        from core.snapshot import load_snapshot
        from orchestrator import runner

        snapshot = load_snapshot("data/sample_snapshot.json")
        snapshot["sales_7d"]["SH-A01"]["SKU-1001"] = [10, -1, 12, 14, 15, 16, 17]
        report = runner.run(snapshot, audit_path=None)
        self.assertEqual(report["sku_reports"]["SKU-1001"]["sku_status"], "degraded")
        self.assertEqual(report["sku_reports"]["SKU-1001"]["merge"]["action"], "人工决策")
        self.assertIn("A1", report["sku_reports"]["SKU-1001"]["merge"]["needs_review_agents"])


if __name__ == "__main__":
    unittest.main()
