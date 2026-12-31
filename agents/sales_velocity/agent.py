"""Agent A1: Sales Velocity Agent (owner: team lead)."""

from typing import Any, Dict

from core.models import AgentResult, Delegation
from skills.sales_velocity_estimator.estimator import estimate

AGENT_ID = "A1"
AGENT_NAME = "销售速度测算 Agent"


def run(delegation: Delegation, snapshot: Dict[str, Any]) -> AgentResult:
    context = delegation.context
    store = context["store"]
    sku = context["sku"]
    snapshot_at = delegation.snapshot_at
    evidence_ref = f"sales_7d:{store}:{sku}"

    series = snapshot.get("sales_7d", {}).get(store, {}).get(sku)
    if series is None:
        return AgentResult(
            agent_id=AGENT_ID,
            task_id=delegation.task_id,
            snapshot_at=snapshot_at,
            status="failed",
            failure_reason=f"缺少销售流水：{evidence_ref}",
            evidence_refs=[evidence_ref],
            delegation=delegation.to_dict(),
        )

    metrics = estimate(
        series,
        promotion_dates=snapshot.get("promotion_dates"),
        rules=snapshot.get("rules"),
    )
    return AgentResult(
        agent_id=AGENT_ID,
        task_id=delegation.task_id,
        snapshot_at=snapshot_at,
        status=metrics["status"],
        result={"store": store, "sku": sku, "metrics": metrics},
        evidence_refs=[evidence_ref],
        rules_hit=metrics["rules_hit"],
        delegation=delegation.to_dict(),
    )
