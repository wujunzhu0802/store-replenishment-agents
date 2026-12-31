"""Orchestration runner: builds delegations, fans out, merges, and logs."""

import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Tuple

from core.models import AgentResult, Delegation
from core.snapshot import validate_snapshot
from skills.fanout_orchestrator.orchestrator import fanout, merge
from skills.replenishment_audit_logger.logger import AuditLogger
from skills.snapshot_contract_validator.validator import (
    validate_delegation,
    validate_snapshot_contract,
)

ALL_AGENT_IDS = ["A1", "A2", "A3", "A4", "A5"]

AGENT_SPECS: Dict[str, Dict[str, Any]] = {
    "A1": {
        "name": "销售速度测算 Agent",
        "read": ["sales_7d", "promotion_dates", "rules"],
        "write": ["速度指标"],
        "expected_output": "日均销量、趋势标签、预测缺口与计算口径",
        "completion_criteria": ["口径写清", "有效天数不足时标记 needs_review"],
    },
    "A2": {
        "name": "本店库存核查 Agent",
        "read": ["onhand_stock", "rules"],
        "write": ["可用量卡"],
        "expected_output": "货架与后仓现货可用量、过期标记与盘点提示",
        "completion_criteria": ["现货与在途分开", "过期数据标记需盘点"],
    },
    "A3": {
        "name": "在途货追踪 Agent",
        "read": ["inbound_transit", "rules"],
        "write": ["在途卡"],
        "expected_output": "在途数量、预计到货日与延迟风险标记",
        "completion_criteria": ["在途不计入现货", "到货日必须注明"],
    },
    "A4": {
        "name": "邻店可调匹配 Agent",
        "read": ["neighbor_stock", "rules"],
        "write": ["可调清单"],
        "expected_output": "可调门店、可调数量、调拨约束与排除原因",
        "completion_criteria": ["只列允许跨店调的 SKU", "不可达标未查到"],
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


# Register agents in member order.
from agents.sales_velocity.agent import AGENT_ID as A1_ID, run as a1_run  # noqa: E402
from agents.onhand_stock.agent import AGENT_ID as A2_ID, run as a2_run  # noqa: E402
from agents.inbound_transit.agent import AGENT_ID as A3_ID, run as a3_run  # noqa: E402
from agents.neighbor_transfer.agent import AGENT_ID as A4_ID, run as a4_run  # noqa: E402

register_agent(A1_ID, a1_run, AGENT_SPECS[A1_ID])
register_agent(A2_ID, a2_run, AGENT_SPECS[A2_ID])
register_agent(A3_ID, a3_run, AGENT_SPECS[A3_ID])
register_agent(A4_ID, a4_run, AGENT_SPECS[A4_ID])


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
) -> Delegation:
    spec = AGENT_SPECS[agent_id]
    return Delegation(
        target=f"{spec['name']} / {store} / {sku}",
        context={
            "snapshot_at": snapshot_at,
            "store": store,
            "sku": sku,
            "rules": snapshot.get("rules", {}),
        },
        permissions={"read": spec["read"], "write": spec["write"], "auto_write_external": False},
        expected_output=spec["expected_output"],
        completion_criteria=spec["completion_criteria"],
        failure_behavior="标记 failed 并输出失败原因，汇合阶段降级为人工决策",
        task_id=task_id,
        snapshot_at=snapshot_at,
    )


def run(snapshot: Dict[str, Any], audit_path: str = "logs/audit.jsonl") -> Dict[str, Any]:
    """Run all registered agents for every SKU in the snapshot."""
    validate_snapshot_contract(snapshot)
    validate_snapshot(snapshot)
    task_id = _make_task_id(snapshot["snapshot_at"])
    store = snapshot["target_store"]
    snapshot_at = snapshot["snapshot_at"]
    registered_ids = sorted(AGENT_RUNNERS.keys())
    logger = AuditLogger(audit_path)

    sku_reports: Dict[str, Any] = {}
    for sku in snapshot["sku_list"]:
        tasks: List[Tuple[str, Callable[[], AgentResult]]] = []
        for agent_id in registered_ids:
            delegation = _build_delegation(agent_id, task_id, snapshot_at, store, sku, snapshot)
            validate_delegation(delegation)
            runner_fn = AGENT_RUNNERS[agent_id]

            def execute(fn=runner_fn, d=delegation, s=snapshot):
                return fn(d, s)

            tasks.append((agent_id, execute))

        results = fanout(tasks)
        for result in results:
            logger.log(result)
        decision = merge(results, registered_ids, snapshot_at)
        sku_reports[sku] = {
            "agent_results": [item.to_dict() for item in results],
            "merge": decision,
        }

    pending = [agent_id for agent_id in ALL_AGENT_IDS if agent_id not in registered_ids]
    degraded = any(report["merge"]["status"] == "degraded" for report in sku_reports.values())
    if degraded:
        overall_status = "degraded"
    elif pending:
        overall_status = "partial"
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
    }
