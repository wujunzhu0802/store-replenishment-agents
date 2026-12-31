"""Agent A2: On-hand Stock Agent (owner: member A)."""

from typing import Any, Dict

from core.models import AgentResult, Delegation
from skills.stock_onhand_checker.checker import check_onhand

AGENT_ID = "A2"
AGENT_NAME = "本店库存核查 Agent"


def run(delegation: Delegation, snapshot: Dict[str, Any]) -> AgentResult:
    context = delegation.context
    store = context["store"]
    sku = context["sku"]
    evidence_ref = f"onhand_stock:{store}:{sku}"
    record = snapshot.get("onhand_stock", {}).get(store, {}).get(sku)

    metrics = check_onhand(
        record,
        rules=snapshot.get("rules"),
        snapshot_at=delegation.snapshot_at,
    )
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
