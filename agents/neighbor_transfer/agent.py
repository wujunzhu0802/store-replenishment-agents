"""Agent A4: Neighbor Transfer Agent (owner: member C)."""

from typing import Any, Dict

from core.models import AgentResult, Delegation
from skills.neighbor_transfer_matcher.matcher import match_transferable

AGENT_ID = "A4"
AGENT_NAME = "邻店可调匹配 Agent"


def run(delegation: Delegation, snapshot: Dict[str, Any]) -> AgentResult:
    context = delegation.context
    store = context["store"]
    sku = context["sku"]
    evidence_ref = f"neighbor_stock:{sku}"
    neighbor_stock = snapshot.get("neighbor_stock")

    metrics = match_transferable(neighbor_stock, sku, rules=snapshot.get("rules"))
    return AgentResult(
        agent_id=AGENT_ID,
        task_id=delegation.task_id,
        snapshot_at=delegation.snapshot_at,
        status=metrics["status"],
        result={"store": store, "sku": sku, "metrics": metrics},
        evidence_refs=[evidence_ref],
        rules_hit=metrics["rules_hit"],
        delegation=delegation.to_dict(),
    )
