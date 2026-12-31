"""Skill: stock-onhand-checker (owner: member A, used by A2)."""

from typing import Any, Dict, Optional


def check_onhand(
    stock_record: Optional[Dict[str, Any]],
    rules: Optional[Dict[str, Any]] = None,
    snapshot_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Merge shelf and backroom stock into available on-hand quantity.

    Inbound transit is deliberately NOT included; it belongs to A3.
    """
    if not isinstance(stock_record, dict):
        return {
            "status": "failed",
            "onhand_qty": None,
            "shelf": None,
            "backroom": None,
            "count_required": False,
            "note": "本店库存快照缺失",
            "rules_hit": ["onhand_missing"],
        }

    rules_hit = ["onhand_shelf_backroom_sum"]
    shelf = stock_record.get("shelf")
    backroom = stock_record.get("backroom")
    issues = []
    for key, value in [("shelf", shelf), ("backroom", backroom)]:
        if not isinstance(value, (int, float)) or value < 0:
            issues.append(f"{key} 字段缺失或非法")

    record_snapshot = stock_record.get("snapshot_at")
    if snapshot_at and record_snapshot and record_snapshot != snapshot_at:
        issues.append(f"库存快照时间不一致: {record_snapshot} != {snapshot_at}")
        rules_hit.append("onhand_snapshot_mismatch")

    stale = bool(stock_record.get("stale", False))
    as_of = stock_record.get("as_of")
    if stale or (snapshot_at and as_of and str(as_of)[:10] != str(snapshot_at)[:10]):
        issues.append("库存数据过期或日期不一致，需盘点")
        rules_hit.append("stale_stock_needs_count")

    if issues:
        return {
            "status": "needs_review",
            "onhand_qty": None,
            "shelf": shelf,
            "backroom": backroom,
            "count_required": True,
            "note": "；".join(issues),
            "rules_hit": rules_hit,
        }

    return {
        "status": "success",
        "onhand_qty": shelf + backroom,
        "shelf": shelf,
        "backroom": backroom,
        "count_required": False,
        "transit_included": False,
        "note": "货架与后仓现货合计，不含在途库存",
        "rules_hit": rules_hit,
    }
