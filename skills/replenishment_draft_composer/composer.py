"""Skill: replenishment-draft-composer (owner: member D, used by A5)."""

from typing import Any, Dict, List


def compose_draft(
    upstream_results: Dict[str, Dict[str, Any]],
    store: str,
    sku: str,
    rules: Dict[str, Any],
    degraded_reasons: List[str],
) -> Dict[str, Any]:
    """Merge A1-A4 results into a human-confirmable replenishment draft."""
    evidence_refs = sorted(
        {ref for item in upstream_results.values() for ref in item.get("evidence_refs", [])}
    )
    if degraded_reasons:
        return {
            "status": "needs_review",
            "action": "人工决策",
            "primary_action": "人工决策",
            "quantity": None,
            "reason": "上游存在失败或快照不一致，禁止硬算；" + "；".join(degraded_reasons),
            "evidence_refs": evidence_refs,
            "rules_hit": ["degraded_to_human"],
            "approval_required": True,
        }

    a1 = upstream_results["A1"]["result"]["metrics"]
    a2 = upstream_results["A2"]["result"]["metrics"]
    a3 = upstream_results["A3"]["result"]["metrics"]
    a4 = upstream_results["A4"]["result"]["metrics"]

    if any(item.get("status") != "success" for item in [a1, a2, a3, a4]):
        return {
            "status": "needs_review",
            "action": "人工决策",
            "primary_action": "人工决策",
            "quantity": None,
            "reason": "存在 needs_review 的上游指标，需人工补齐后再决策",
            "evidence_refs": evidence_refs,
            "rules_hit": ["upstream_needs_review"],
            "approval_required": True,
        }

    daily_avg = a1["daily_avg"]
    target_demand = a1["target_demand"]
    safety_demand = a1["safety_demand"]
    onhand = a2["onhand_qty"]
    on_time_transit = a3["on_time_qty"]
    delayed_transit = a3["delayed_qty"]
    neighbor_total = a4["total_transferable"]
    candidates = a4["candidates"]

    # Only on-time transit may be counted toward the target horizon; delayed
    # transit is tracked as a risk and never silently treated as available.
    projected = onhand + on_time_transit
    gap_target = max(0, target_demand - projected)
    gap_safety = max(0, safety_demand - onhand)

    rules_hit = ["four_way_merge", "transit_excluded_from_onhand"]
    if delayed_transit:
        rules_hit.append("delayed_transit_risk")
    if a1["trend"] == "rising":
        rules_hit.append("rising_demand_watch")

    if gap_target == 0 and gap_safety == 0:
        action = "不动作"
        primary_qty = 0
        transfer_qty = 0
        purchase_qty = 0
    elif neighbor_total > 0 and gap_target > 0:
        action = "邻店调拨"
        transfer_qty = min(neighbor_total, gap_target)
        purchase_qty = gap_target - transfer_qty
        primary_qty = transfer_qty
    else:
        action = "本店补货"
        transfer_qty = 0
        purchase_qty = gap_target
        primary_qty = purchase_qty

    transfer_plan = []
    remaining = transfer_qty
    for candidate in candidates:
        if remaining <= 0:
            break
        take = min(remaining, candidate["transferable_qty"])
        if take > 0:
            transfer_plan.append({"from_store": candidate["store"], "qty": take})
            remaining -= take

    notes = [
        f"日均销量 {daily_avg}，安全需求 {safety_demand}，目标需求 {target_demand}",
        f"现货 {onhand}，按期在途 {on_time_transit}，邻店可调 {neighbor_total}",
    ]
    if delayed_transit:
        notes.append(f"延迟在途 {delayed_transit}，不计入按期可用量")
    if purchase_qty > 0:
        notes.append(f"调拨后仍需本店补货 {purchase_qty}，由店长与区域经理确认")
    if rules.get("human_approval_required", True):
        notes.append("本单仅为建议草稿，不自动改库存、不下采购单")

    return {
        "status": "success",
        "action": action,
        "primary_action": action,
        "quantity": primary_qty,
        "transfer_qty": transfer_qty,
        "transfer_plan": transfer_plan,
        "purchase_qty": purchase_qty,
        "gap_target": gap_target,
        "gap_safety": gap_safety,
        "reason": "；".join(notes),
        "evidence_refs": evidence_refs,
        "rules_hit": rules_hit,
        "approval_required": bool(rules.get("human_approval_required", True)),
    }
