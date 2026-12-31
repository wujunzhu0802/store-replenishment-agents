"""Skill: neighbor-transfer-matcher (owner: member C, used by A4)."""

from typing import Any, Dict, List, Optional


def match_transferable(
    neighbor_stock: Optional[Dict[str, Any]],
    sku: str,
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Filter neighboring stores that can transfer the requested SKU."""
    rules = rules or {}
    if not isinstance(neighbor_stock, dict):
        return {
            "status": "needs_review",
            "total_transferable": None,
            "candidates": [],
            "excluded": [],
            "note": "邻店数据不可达，标「未查到」，不默认无可调库存",
            "rules_hit": ["neighbor_data_unavailable"],
        }

    rules_hit = ["neighbor_transfer_matched"]
    transferable_only = bool(rules.get("transferable_only", True))
    if transferable_only:
        rules_hit.append("transferable_only_filter")

    candidates: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for store, sku_map in neighbor_stock.items():
        entry = sku_map.get(sku) if isinstance(sku_map, dict) else None
        if not isinstance(entry, dict):
            continue
        qty = entry.get("transferable", 0)
        allowed = entry.get("allowed", True)
        if not isinstance(qty, (int, float)) or qty < 0:
            excluded.append({"store": store, "reason": "可调数量非法"})
            continue
        if transferable_only and not allowed:
            excluded.append({"store": store, "reason": "不允许跨店调拨"})
            continue
        if qty > 0:
            candidates.append({"store": store, "transferable_qty": qty})
        else:
            excluded.append({"store": store, "reason": "无富余可调库存"})

    candidates.sort(key=lambda item: item["transferable_qty"], reverse=True)
    total = sum(item["transferable_qty"] for item in candidates)
    return {
        "status": "success",
        "total_transferable": total,
        "candidates": candidates,
        "excluded": excluded,
        "note": (
            "找到可跨店调拨库存"
            if candidates
            else "未找到可跨店调拨库存，需考虑本店补货"
        ),
        "rules_hit": rules_hit,
    }
