"""Agent A5: Replenishment Draft Composer Agent (owner: member D)."""

from typing import Any, Dict

from core.models import AgentResult, Delegation
from skills.replenishment_draft_composer.composer import compose_draft

AGENT_ID = "A5"
AGENT_NAME = "补货建议草稿 Agent"


def run(delegation: Delegation, snapshot: Dict[str, Any]) -> AgentResult:
    context = delegation.context
    upstream = context["upstream_results"]
    degraded_reasons = context.get("degraded_reasons", [])
    metrics = compose_draft(
        upstream_results=upstream,
        store=context["store"],
        sku=context["sku"],
        rules=snapshot.get("rules", {}),
        degraded_reasons=degraded_reasons,
    )
    return AgentResult(
        agent_id=AGENT_ID,
        task_id=delegation.task_id,
        snapshot_at=delegation.snapshot_at,
        status=metrics["status"],
        result={"store": context["store"], "sku": context["sku"], "draft": metrics},
        evidence_refs=metrics["evidence_refs"],
        rules_hit=metrics["rules_hit"],
        delegation=delegation.to_dict(),
    )
