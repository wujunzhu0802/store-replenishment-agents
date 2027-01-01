"""Orchestration runner: builds delegations, fans out, merges, and logs."""

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from core import registry as component_registry
from core.models import AgentResult, Delegation
from core.observability import counter, get_logger, timed
from core.snapshot import validate_snapshot
from skills.fanout_orchestrator.orchestrator import fanout, merge
from skills.replenishment_audit_logger.logger import AuditLogger
from skills.snapshot_contract_validator.validator import (
    validate_delegation,
    validate_snapshot_contract,
)

ALL_AGENT_IDS = ["A1", "A2", "A3", "A4", "A5"]
FANOUT_AGENT_IDS = ["A1", "A2", "A3", "A4"]
SYNTHESIS_AGENT_IDS = ["A5"]

AGENT_SPECS: Dict[str, Dict[str, Any]] = {
    "A1": {
        "name": "销售速度测算 Agent",
        "owner": "吴君竹",
        "stage": "fanout",
        "read": ["sales_7d", "promotion_dates", "rules"],
        "write": ["速度指标"],
        "expected_output": "日均销量、趋势标签、预测缺口与计算口径",
        "completion_criteria": ["口径写清", "有效天数不足时标记 needs_review"],
    },
    "A2": {
        "name": "本店库存核查 Agent",
        "owner": "季茹意",
        "stage": "fanout",
        "read": ["onhand_stock", "rules"],
        "write": ["可用量卡"],
        "expected_output": "货架与后仓现货可用量、过期标记与盘点提示",
        "completion_criteria": ["现货与在途分开", "过期数据标记需盘点"],
    },
    "A3": {
        "name": "在途货追踪 Agent",
        "owner": "王星童",
        "stage": "fanout",
        "read": ["inbound_transit", "rules"],
        "write": ["在途卡"],
        "expected_output": "在途数量、预计到货日与延迟风险标记",
        "completion_criteria": ["在途不计入现货", "到货日必须注明"],
    },
    "A4": {
        "name": "邻店可调匹配 Agent",
        "owner": "雷施佳",
        "stage": "fanout",
        "read": ["neighbor_stock", "rules"],
        "write": ["可调清单"],
        "expected_output": "可调门店、可调数量、调拨约束与排除原因",
        "completion_criteria": ["只列允许跨店调的 SKU", "不可达标未查到"],
    },
    "A5": {
        "name": "补货建议草稿 Agent",
        "owner": "张诗卉",
        "stage": "synthesize",
        "read": ["A1-A4 结构化结果", "rules"],
        "write": ["调拨单草稿"],
        "expected_output": "本店补货 / 邻店调拨 / 不动作建议草稿与证据引用",
        "completion_criteria": ["任一路失败则输出人工决策", "不自动改库存或下单"],
    },
}

AGENT_RUNNERS: Dict[str, Callable[[Delegation, Dict[str, Any]], AgentResult]] = {}


def register_agent(
    agent_id: str,
    runner: Callable[[Delegation, Dict[str, Any]], AgentResult],
    spec: Dict[str, Any],
) -> None:
    AGENT_RUNNERS[agent_id] = runner
    AGENT_SPECS[agent_id] = spec
    component_registry.registry.register_agent(
        component_registry.AgentSpec(
            agent_id=agent_id,
            name=spec.get("name", agent_id),
            owner=spec.get("owner", ""),
            stage=spec.get("stage", "fanout"),
            read=list(spec.get("read", [])),
            write=list(spec.get("write", [])),
            expected_output=spec.get("expected_output", ""),
            completion_criteria=list(spec.get("completion_criteria", [])),
            runner=runner,
        )
    )


# Register agents in member order.
from agents.sales_velocity.agent import AGENT_ID as A1_ID, run as a1_run  # noqa: E402
from agents.onhand_stock.agent import AGENT_ID as A2_ID, run as a2_run  # noqa: E402
from agents.inbound_transit.agent import AGENT_ID as A3_ID, run as a3_run  # noqa: E402
from agents.neighbor_transfer.agent import AGENT_ID as A4_ID, run as a4_run  # noqa: E402
from agents.draft_composer.agent import AGENT_ID as A5_ID, run as a5_run  # noqa: E402

register_agent(A1_ID, a1_run, AGENT_SPECS[A1_ID])
register_agent(A2_ID, a2_run, AGENT_SPECS[A2_ID])
register_agent(A3_ID, a3_run, AGENT_SPECS[A3_ID])
register_agent(A4_ID, a4_run, AGENT_SPECS[A4_ID])
register_agent(A5_ID, a5_run, AGENT_SPECS[A5_ID])


def _make_task_id(snapshot_at: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"replenish-{stamp}-{uuid.uuid4().hex[:6]}"


def _build_delegation(
    agent_id: str,
    task_id: str,
    snapshot_at: str,
    store: str,
    sku: str,
    snapshot: Dict[str, Any],
    extra_context: Optional[Dict[str, Any]] = None,
) -> Delegation:
    spec = AGENT_SPECS[agent_id]
    context: Dict[str, Any] = {
        "snapshot_at": snapshot_at,
        "store": store,
        "sku": sku,
        "rules": snapshot.get("rules", {}),
    }
    if extra_context:
        context.update(extra_context)
    return Delegation(
        target=f"{spec['name']} / {store} / {sku}",
        context=context,
        permissions={"read": spec["read"], "write": spec["write"], "auto_write_external": False},
        expected_output=spec["expected_output"],
        completion_criteria=spec["completion_criteria"],
        failure_behavior="标记 failed 并输出失败原因，汇合阶段降级为人工决策",
        task_id=task_id,
        snapshot_at=snapshot_at,
    )


def _execute_agent(
    agent_id: str,
    delegation: Delegation,
    snapshot: Dict[str, Any],
) -> AgentResult:
    validate_delegation(delegation)
    return AGENT_RUNNERS[agent_id](delegation, snapshot)


def run(snapshot: Dict[str, Any], audit_path: Optional[str] = "logs/audit.jsonl") -> Dict[str, Any]:
    """Run fan-out A1-A4 first, then synthesis A5 when all upstream paths are ready."""
    counter("orchestrator.runs")
    with timed("orchestrator.run"):
        return _run(snapshot, audit_path)


def _run(snapshot: Dict[str, Any], audit_path: Optional[str] = "logs/audit.jsonl") -> Dict[str, Any]:
    validate_snapshot_contract(snapshot)
    validate_snapshot(snapshot)
    started_at = time.perf_counter()
    sku_list = snapshot["sku_list"]
    if len(set(sku_list)) != len(sku_list):
        raise ValueError("duplicate sku in sku_list: 同一任务 SKU 必须唯一")
    task_id = _make_task_id(snapshot["snapshot_at"])
    store = snapshot["target_store"]
    snapshot_at = snapshot["snapshot_at"]
    registered_ids = sorted(AGENT_RUNNERS.keys())
    fanout_ids = [aid for aid in FANOUT_AGENT_IDS if aid in registered_ids]
    synthesis_ids = [aid for aid in SYNTHESIS_AGENT_IDS if aid in registered_ids]
    logger = AuditLogger(audit_path)

    sku_reports: Dict[str, Any] = {}
    for sku in sku_list:
        tasks: List[Tuple[str, Callable[[], AgentResult]]] = []
        for agent_id in fanout_ids:
            delegation = _build_delegation(agent_id, task_id, snapshot_at, store, sku, snapshot)

            def execute(aid=agent_id, d=delegation, s=snapshot):
                return _execute_agent(aid, d, s)

            tasks.append((agent_id, execute))

        timings: Dict[str, float] = {}
        results = fanout(tasks, task_id=task_id, snapshot_at=snapshot_at, timings=timings)
        for result in results:
            logger.log(result)
        decision = merge(results, fanout_ids, snapshot_at)
        results_by_id = {item.agent_id: item.to_dict() for item in results}
        execution_trace = [
            {
                "agent_id": item.agent_id,
                "status": item.status,
                "duration_ms": timings.get(item.agent_id),
                "failure_reason": item.failure_reason,
            }
            for item in results
        ]

        a5_result: Optional[AgentResult] = None
        for agent_id in synthesis_ids:
            delegation = _build_delegation(
                agent_id,
                task_id,
                snapshot_at,
                store,
                sku,
                snapshot,
                extra_context={
                    "upstream_results": results_by_id,
                    "degraded_reasons": decision["degraded_reasons"],
                },
            )
            a5_started = time.perf_counter()
            try:
                a5_result = _execute_agent(agent_id, delegation, snapshot)
            except Exception as exc:  # noqa: BLE001 - log synthesis failure explicitly
                a5_result = AgentResult(
                    agent_id=agent_id,
                    task_id=task_id,
                    snapshot_at=snapshot_at,
                    status="failed",
                    failure_reason=f"{type(exc).__name__}: {exc}",
                )
            timings[agent_id] = round((time.perf_counter() - a5_started) * 1000, 2)
            logger.log(a5_result)
            if a5_result.status == "failed":
                decision = {
                    **decision,
                    "status": "degraded",
                    "ready_for_draft": False,
                    "degraded_reasons": decision["degraded_reasons"] + [a5_result.failure_reason],
                    "action": "人工决策",
                }
            results.append(a5_result)
            execution_trace.append(
                {
                    "agent_id": agent_id,
                    "status": a5_result.status,
                    "duration_ms": timings[agent_id],
                    "failure_reason": a5_result.failure_reason,
                }
            )

        draft = a5_result.result.get("draft") if a5_result else None
        if decision["status"] == "degraded":
            sku_status = "degraded"
        elif draft and draft.get("action") == "人工决策":
            sku_status = "human_decision_required"
        else:
            sku_status = "ready"

        sku_reports[sku] = {
            "agent_results": [item.to_dict() for item in results],
            "merge": decision,
            "draft": draft,
            "sku_status": sku_status,
            "execution_trace": execution_trace,
        }

    pending = [agent_id for agent_id in ALL_AGENT_IDS if agent_id not in registered_ids]
    statuses = [report["sku_status"] for report in sku_reports.values()]
    if "degraded" in statuses:
        overall_status = "degraded"
    elif pending:
        overall_status = "partial"
    elif "human_decision_required" in statuses:
        overall_status = "human_decision_required"
    else:
        overall_status = "ready"

    return {
        "task_id": task_id,
        "snapshot_at": snapshot_at,
        "target_store": store,
        "status": overall_status,
        "registered_agents": registered_ids,
        "pending_agents": pending,
        "sku_reports": sku_reports,
        "audit_summary": logger.summary(),
        "duration_ms": round((time.perf_counter() - started_at) * 1000, 2),
    }
