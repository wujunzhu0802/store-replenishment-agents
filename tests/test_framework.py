"""Tests for the restructured framework: config, observability, registry, workflow, policy."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from core.config import Settings
from core.errors import InvalidTransitionError
from core.observability import (
    bind_context,
    correlation_context,
    counter,
    get_logger,
    metrics_snapshot,
    reset_context,
    reset_metrics,
    timed,
)
from core.registry import ComponentRegistry
from core.workflow import CheckpointStore, ReplenishmentWorkflow
from server.api import routes_system
from skills.inventory_policy_analyzer.analyzer import analyze_inventory_policy


def sample_snapshot():
    return {
        "snapshot_at": "2026-12-24T09:00:00+08:00",
        "target_store": "SH-A01",
        "sku_list": ["SKU-1001", "SKU-1002"],
        "sales_7d": {
            "SH-A01": {
                "SKU-1001": [12, 15, 14, 18, 20, 25, 22],
                "SKU-1002": [4, 3, 5, 4, 2, 3, 4],
            }
        },
        "promotion_dates": ["2026-12-20"],
        "onhand_stock": {
            "SH-A01": {"SKU-1001": {"shelf": 8, "backroom": 12},
                       "SKU-1002": {"shelf": 30, "backroom": 45}}
        },
        "inbound_transit": {
            "SH-A01": {"SKU-1001": [{"qty": 20, "eta": "2026-12-26", "status": "on_time"}],
                       "SKU-1002": []}
        },
        "neighbor_stock": {
            "SH-A02": {"SKU-1001": {"transferable": 15}, "SKU-1002": {"transferable": 0}},
            "SH-A03": {"SKU-1001": {"transferable": 6}, "SKU-1002": {"transferable": 10}},
        },
        "rules": {"safety_days": 3, "target_days": 7, "transferable_only": True,
                  "human_approval_required": True},
    }


class TestConfig(unittest.TestCase):
    DOTENV = Path(tempfile.gettempdir()) / "__nonexistent__.env"

    def test_from_env_overrides_and_types(self):
        s = Settings.from_env(
            env={
                "ENVIRONMENT": "testing",
                "SESSION_TTL_HOURS": "6",
                "MAX_FAILED_LOGINS": "3",
                "LOG_TO_STDOUT": "true",
                "AUDIT_PATH": "None",
                "FANOUT_MAX_WORKERS": "2",
            },
            dotenv_path=self.DOTENV,
        )
        self.assertEqual(s.environment, "testing")
        self.assertEqual(s.session_ttl_hours, 6)
        self.assertEqual(s.max_failed_logins, 3)
        self.assertTrue(s.log_to_stdout)
        self.assertIsNone(s.audit_path)
        self.assertTrue(s.path("data").is_absolute())

    def test_invalid_settings_rejected(self):
        with self.assertRaises(ValueError):
            Settings.from_env(env={"ENVIRONMENT": "staging"},
                              dotenv_path=self.DOTENV)
        with self.assertRaises(ValueError):
            Settings.from_env(env={"FANOUT_MAX_WORKERS": "0"},
                              dotenv_path=self.DOTENV)


class TestObservability(unittest.TestCase):
    def setUp(self):
        reset_metrics()
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("APP_LOG_PATH")
        os.environ["APP_LOG_PATH"] = str(Path(self.tmp.name) / "app.jsonl")
        from core.config import reload_settings
        reload_settings({"APP_LOG_PATH": os.environ["APP_LOG_PATH"]})

    def tearDown(self):
        if self.old is None:
            os.environ.pop("APP_LOG_PATH", None)
        else:
            os.environ["APP_LOG_PATH"] = self.old
        from core.config import reload_settings
        reload_settings()
        self.tmp.cleanup()
        del self.tmp

    def test_context_binding_and_json_log(self):
        token = bind_context(request_id="req-123", task_id="t-1")
        try:
            rec = get_logger("test").info("unit.event", value=42)
            self.assertEqual(rec["request_id"], "req-123")
            self.assertEqual(rec["task_id"], "t-1")
            self.assertEqual(rec["value"], 42)
        finally:
            reset_context(token)
        lines = (Path(self.tmp.name) / "app.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertTrue(any(json.loads(line)["event"] == "unit.event" for line in lines))
        with correlation_context(request_id="req-456"):
            self.assertEqual(get_logger("test").info("nested")["request_id"], "req-456")

    def test_metrics_counters_and_timing(self):
        counter("unit.runs", 2)
        with timed("unit.step"):
            pass
        snap = metrics_snapshot()
        self.assertEqual(snap["counters"]["unit.runs"], 2)
        self.assertIn("unit.step", snap["timings"])
        self.assertGreaterEqual(snap["timings"]["unit.step"]["avg_ms"], 0)


class TestRegistry(unittest.TestCase):
    def test_builtin_components_discovered(self):
        desc = routes_system.component_registry()
        self.assertEqual(desc["counts"]["agents"], 5)
        self.assertGreaterEqual(desc["counts"]["skills"], 9)
        ids = [a["agent_id"] for a in desc["agents"]]
        self.assertEqual(ids, ["A1", "A2", "A3", "A4", "A5"])
        self.assertTrue(all(a["owner"] for a in desc["agents"]))

    def test_custom_registry(self):
        from core.registry import AgentSpec, SkillSpec
        reg = ComponentRegistry()
        reg.register_skill(SkillSpec(name="demo-skill", description="demo", runner=lambda: 1))
        reg.register_agent(AgentSpec(agent_id="A9", name="demo", stage="fanout", runner=lambda a, b: a))
        self.assertEqual(reg.describe()["counts"], {"agents": 1, "skills": 1})
        self.assertEqual(reg.skill_runner("demo-skill")(), 1)


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CheckpointStore(str(Path(self.tmp.name) / "wf.jsonl"))
        self.wf = ReplenishmentWorkflow(store=self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_start_interrupt_and_resume(self):
        def fake_run(snapshot):
            return {"status": "ready", "approval_gate": {"external_write_enabled": False}, "sku_reports": {}}

        state = self.wf.start(sample_snapshot(), task_id="TASK-TEST-1", run_fn=fake_run)
        self.assertEqual(state.stage, "awaiting_approval")
        self.assertEqual(state.status, "awaiting_approval")
        self.assertEqual(len(state.checkpoints), 4)
        resumed = self.wf.resume("TASK-TEST-1", "approved", approver="林岚", note="确认补货")
        self.assertEqual(resumed.stage, "approved")
        self.assertEqual(resumed.human_decision["approver"], "林岚")
        self.assertEqual(len(self.store.history("TASK-TEST-1")), 5)
        with self.assertRaises(InvalidTransitionError):
            self.wf.resume("TASK-TEST-1", "approved")

    def test_rejected_snapshot_never_reaches_approval(self):
        def fake_run(snapshot):
            return {"status": "rejected", "error": "契约拦截"}

        state = self.wf.start(sample_snapshot(), task_id="TASK-TEST-2", run_fn=fake_run)
        self.assertEqual(state.stage, "rejected")
        self.assertEqual(state.status, "rejected")


class TestInventoryPolicy(unittest.TestCase):
    def test_abc_xyz_rop_eoq(self):
        snap = sample_snapshot()
        snap["sku_catalog"] = {"SKU-1001": {"unit_price": 20}, "SKU-1002": {"unit_price": 5}}
        out = analyze_inventory_policy(snap)
        self.assertEqual(out["status"], "success")
        p1 = out["sku_policies"]["SKU-1001"]
        self.assertEqual(p1["abc_class"], "A")
        self.assertGreater(p1["safety_stock"], 0)
        self.assertGreater(p1["reorder_point"], p1["safety_stock"])
        self.assertGreater(p1["eoq"], 0)
        self.assertEqual(out["summary"]["value_basis"], "demand_value")

    def test_invalid_params_and_bad_sales(self):
        snap = sample_snapshot()
        self.assertEqual(analyze_inventory_policy(snap, z=-1)["status"], "needs_review")
        snap["sales_7d"]["SH-A01"]["SKU-1001"] = [12, -3, "bad", 18, 20, 25, 22]
        out = analyze_inventory_policy(snap)
        self.assertEqual(out["status"], "needs_review")
        self.assertIn("SKU-1001", out["summary"]["needs_review_skus"])


class TestSystemRoutes(unittest.TestCase):
    def test_health_version_metrics_and_policy(self):
        health = routes_system.health()
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["agents"], 5)
        self.assertGreaterEqual(health["skills"], 9)
        self.assertIn("version", routes_system.version())
        self.assertIn("counters", routes_system.metrics())
        out = routes_system.inventory_policy(
            routes_system.InventoryPolicyRequest(snapshot=sample_snapshot())
        )
        self.assertEqual(out["status"], "success")

    def test_workflow_list_route(self):
        self.assertIn("total", routes_system.list_workflows())


if __name__ == "__main__":
    unittest.main()
