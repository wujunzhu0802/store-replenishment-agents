"""Skill: inbound-transit-tracker (owner: member B, used by A3)."""

from typing import Any, Dict, List, Optional


def track_transit(
    transit_orders: Optional[List[Dict[str, Any]]],
    snapshot_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Track inbound orders without mixing transit into on-hand stock."""
    if transit_orders is None:
        return {
            "status": "needs_review",
            "total_transit_qty": None,
            "on_time_qty": None,
            "delayed_qty": None,
            "earliest_eta": None,
            "delayed_items": [],
            "note": "在途数据缺失，标待采集，不默认无在途",
            "rules_hit": ["transit_missing"],
        }

    rules_hit = ["transit_tracked_separately"]
    snapshot_date = str(snapshot_at)[:10] if snapshot_at else None
    total_qty = 0
    on_time_qty = 0
    delayed_qty = 0
    delayed_items: List[Dict[str, Any]] = []
    etas: List[str] = []
    invalid_items = 0

    for item in transit_orders:
        qty = item.get("qty")
        eta = str(item.get("eta", ""))
        status = str(item.get("status", ""))
        if not isinstance(qty, (int, float)) or qty < 0 or not eta:
            invalid_items += 1
            continue
        total_qty += qty
        etas.append(eta)
        is_delayed = status == "delayed" or (snapshot_date is not None and eta < snapshot_date)
        if is_delayed:
            delayed_qty += qty
            delayed_items.append({"qty": qty, "eta": eta, "status": status or "late"})
            rules_hit.append("transit_delayed")
        else:
            on_time_qty += qty

    if invalid_items:
        rules_hit.append("transit_invalid_items")

    return {
        "status": "needs_review" if invalid_items else "success",
        "total_transit_qty": total_qty,
        "on_time_qty": on_time_qty,
        "delayed_qty": delayed_qty,
        "earliest_eta": min(etas) if etas else None,
        "delayed_items": delayed_items,
        "included_in_onhand": False,
        "note": (
            f"存在 {invalid_items} 条无效在途记录，需人工核对"
            if invalid_items
            else "在途货单独列示，未计入现货可用量"
        ),
        "rules_hit": sorted(set(rules_hit)),
    }
