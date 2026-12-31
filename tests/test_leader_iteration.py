"""Regression tests for team lead iteration: contract guard, fanout traceability and merge."""

import unittest

from core.models import AgentResult, Delegation
from skills.fanout_orchestrator.orchestrator import fanout, merge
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


if __name__ == "__main__":
    unittest.main()
