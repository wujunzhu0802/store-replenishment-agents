"""Evaluation harness: assert expected outcomes for every preset scenario."""

from __future__ import annotations

from typing import Any, Dict, List

from harness.runner import run as harness_run
from harness.scenarios import build_scenarios


def evaluate() -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    for scenario in build_scenarios():
        expect = scenario["expect"]
        try:
            report = harness_run(scenario["snapshot"], audit_path=None)
        except Exception as exc:  # noqa: BLE001 - evaluation must record failures
            results.append({"key": scenario["key"], "name": scenario["name"],
                            "passed": False, "detail": f"运行异常: {exc}"})
            continue

        failures: List[str] = []
        status = report["status"]
        if expect.get("status") and status != expect["status"]:
            failures.append(f"status={status}，期望 {expect['status']}")
        sku1 = report.get("sku_reports", {}).get("SKU-1001", {})
        draft = sku1.get("draft") or {}
        if expect.get("sku1001_action") and draft.get("action") != expect["sku1001_action"]:
            failures.append(f"SKU-1001 action={draft.get('action')}，期望 {expect['sku1001_action']}")
        sku2 = report.get("sku_reports", {}).get("SKU-1002", {})
        if expect.get("sku1002_action"):
            actual2 = (sku2.get("draft") or {}).get("action")
            if actual2 != expect["sku1002_action"]:
                failures.append(f"SKU-1002 action={actual2}，期望 {expect['sku1002_action']}")
        if expect.get("error_contains"):
            if expect["error_contains"] not in report.get("error", ""):
                failures.append(f"错误信息未包含 {expect['error_contains']}")
        if expect.get("promotion_excluded"):
            a1 = sku1.get("agent_results", [{}])[0]
            metrics = a1.get("result", {}).get("metrics", {})
            if "promotion_day_excluded" not in metrics.get("rules_hit", []):
                failures.append("A1 未命中 promotion_day_excluded")
        if expect.get("delayed_risk"):
            hits = [r for item in sku1.get("agent_results", [])
                    for r in item.get("rules_hit", [])]
            if "delayed_transit_risk" not in hits:
                failures.append("A5 未标记 delayed_transit_risk")

        results.append({
            "key": scenario["key"],
            "name": scenario["name"],
            "passed": not failures,
            "detail": "通过" if not failures else "；".join(failures),
            "status": status,
            "duration_ms": report.get("duration_ms"),
        })
    passed = sum(1 for r in results if r["passed"])
    return {"total": len(results), "passed": passed, "failed": len(results) - passed,
            "results": results}
