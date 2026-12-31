"""Agent A3: Inbound Transit Agent (owner: member B)."""

from typing import Any, Dict

from core.models import AgentResult, Delegation
from skills.inbound_transit_tracker.tracker import track_transit

AGENT_ID = "A3"
AGENT_NAME = "在途货追踪 Agent"


def run(delegation: Delegation, snapshot: Dict[str, Any]) -> AgentResult:
    context = delegation.context
    store = context["store"]
    sku = context["sku"]
    evidence_ref = f"inbound_transit:{store}:{sku}"
    orders = snapshot.get("inbound_transit", {}).get(store, {}).get(sku)

    metrics = track_transit(orders, snapshot_at=delegation.snapshot_at)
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
