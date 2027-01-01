"""Inventory policy analysis: ABC/XYZ classification, safety stock, ROP and EOQ.

Inspired by open-source inventory optimization practices (EOQ / safety stock /
reorder point models, e.g. sumedha-01/inventory-optimization-python and
mdimran-scm/inventory-optimization, MIT). Re-implemented with the Python
standard library and strict no-silent-zero guardrails consistent with R1-R8.
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Dict, List, Optional

POLICY_VERSION = "1.0.0"


def _valid_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _extract_sales(snapshot: Dict[str, Any], store: str, sku: str) -> tuple[List[float], int]:
    """Return (valid quantities, invalid record count); never silently drop bad data."""
    sales = snapshot.get("sales_7d", {})
    store_sales = sales.get(store) if isinstance(sales, dict) else None
    if isinstance(store_sales, dict) and sku in store_sales:
        raw = store_sales[sku]
    else:
        raw = sales.get(sku) if isinstance(sales, dict) else None
    if not isinstance(raw, list):
        return [], 1
    out: List[float] = []
    invalid = 0
    for item in raw:
        qty = item.get("qty") if isinstance(item, dict) else item
        if _valid_number(qty) and qty >= 0:
            out.append(float(qty))
        else:
            invalid += 1
    return out, invalid


def _onhand(snapshot: Dict[str, Any], store: str, sku: str) -> Optional[float]:
    stock = snapshot.get("onhand_stock", {})
    store_stock = stock.get(store, {}) if isinstance(stock, dict) else {}
    entry = store_stock.get(sku) if isinstance(store_stock, dict) else None
    if isinstance(entry, dict):
        shelf = entry.get("shelf", 0)
        backroom = entry.get("backroom", 0)
        if _valid_number(shelf) and _valid_number(backroom):
            return float(shelf) + float(backroom)
    elif _valid_number(entry):
        return float(entry)
    return None


def _price_map(snapshot: Dict[str, Any]) -> Dict[str, float]:
    prices: Dict[str, float] = {}
    catalog = snapshot.get("sku_catalog", {})
    if isinstance(catalog, dict):
        for sku, entry in catalog.items():
            if isinstance(entry, dict) and _valid_number(entry.get("unit_price")) and entry["unit_price"] > 0:
                prices[sku] = float(entry["unit_price"])
    return prices


def analyze_inventory_policy(
    snapshot: Dict[str, Any],
    *,
    z: float = 1.65,
    order_cost: float = 50.0,
    holding_cost_rate: float = 0.25,
    default_lead_time_days: float = 3.0,
    annual_days: int = 365,
) -> Dict[str, Any]:
    """Return per-SKU ABC/XYZ, safety stock, reorder point and EOQ with evidence.

    Any invalid parameter or insufficient/malformed sales data produces
    status=needs_review with explicit reasons -- never a silent zero.
    """
    reasons: List[str] = []
    if not _valid_number(z) or z <= 0:
        reasons.append("invalid_policy_param: z 必须为正数")
    if not _valid_number(order_cost) or order_cost <= 0:
        reasons.append("invalid_policy_param: order_cost 必须为正数")
    if not _valid_number(holding_cost_rate) or holding_cost_rate <= 0:
        reasons.append("invalid_policy_param: holding_cost_rate 必须为正数")
    if not _valid_number(default_lead_time_days) or default_lead_time_days <= 0:
        reasons.append("invalid_policy_param: default_lead_time_days 必须为正数")
    if reasons:
        return {
            "status": "needs_review",
            "policy_version": POLICY_VERSION,
            "reasons": reasons,
            "sku_policies": {},
            "summary": {},
        }

    store = snapshot.get("target_store", "")
    skus = snapshot.get("sku_list", [])
    if not isinstance(skus, list) or not skus:
        return {
            "status": "needs_review",
            "policy_version": POLICY_VERSION,
            "reasons": ["sku_list 缺失或为空"],
            "sku_policies": {},
            "summary": {},
        }
    prices = _price_map(snapshot)
    rules = snapshot.get("rules", {}) if isinstance(snapshot.get("rules"), dict) else {}
    transit = snapshot.get("inbound_transit", {}) if isinstance(snapshot.get("inbound_transit"), dict) else {}
    transit_store = transit.get(store, {}) if isinstance(transit, dict) else {}

    metrics: Dict[str, Dict[str, Any]] = {}
    for sku in skus:
        values, invalid_records = _extract_sales(snapshot, store, sku)
        if invalid_records:
            metrics[sku] = {
                "status": "needs_review",
                "invalid_records": invalid_records,
                "reasons": [f"存在 {invalid_records} 条非法销量记录（负数/非数值/布尔）"],
            }
            continue
        if len(values) < 3:
            metrics[sku] = {"status": "needs_review", "reasons": ["有效销量天数不足 3 天"]}
            continue
        daily_avg = sum(values) / len(values)
        std = statistics.pstdev(values) if len(values) > 1 else 0.0
        cv = std / daily_avg if daily_avg > 0 else None
        lead_time = float(rules.get("lead_time_days", default_lead_time_days))
        if not _valid_number(lead_time) or lead_time <= 0:
            metrics[sku] = {"status": "needs_review", "reasons": ["lead_time_days 非法"]}
            continue
        safety_stock = math.ceil(z * std * math.sqrt(lead_time))
        reorder_point = math.ceil(daily_avg * lead_time + safety_stock)
        price = prices.get(sku)
        annual_demand = daily_avg * annual_days
        eoq: Optional[int] = None
        if price and price > 0:
            eoq = math.ceil(math.sqrt(2 * annual_demand * order_cost / (price * holding_cost_rate)))
        onhand = _onhand(snapshot, store, sku)
        coverage_days = round(onhand / daily_avg, 2) if onhand is not None and daily_avg > 0 else None
        metrics[sku] = {
            "status": "success",
            "daily_avg": round(daily_avg, 3),
            "demand_std": round(std, 3),
            "cv": round(cv, 3) if cv is not None else None,
            "annual_demand": round(annual_demand, 2),
            "unit_price": price,
            "lead_time_days": lead_time,
            "safety_stock": safety_stock,
            "reorder_point": reorder_point,
            "eoq": eoq,
            "onhand": onhand,
            "coverage_days": coverage_days,
            "transit_orders": len(transit_store.get(sku, [])) if isinstance(transit_store, dict) else 0,
        }

    valid = {sku: m for sku, m in metrics.items() if m["status"] == "success"}
    value_basis = "demand_value" if any(m.get("unit_price") for m in valid.values()) else "demand_quantity"
    ranked = sorted(
        valid.items(),
        key=lambda kv: kv[1]["annual_demand"] * (kv[1].get("unit_price") or 1),
        reverse=True,
    )
    total = sum(m["annual_demand"] * (m.get("unit_price") or 1) for _, m in ranked)
    cumulative = 0.0
    for sku, m in ranked:
        share_before = cumulative / total if total > 0 else 0
        m["abc_class"] = "A" if share_before < 0.80 else ("B" if share_before < 0.95 else "C")
        cumulative += m["annual_demand"] * (m.get("unit_price") or 1)
        cv = m.get("cv")
        m["xyz_class"] = "Z" if cv is None else ("X" if cv <= 0.5 else ("Y" if cv <= 1.0 else "Z"))
        m["policy_code"] = f"{m['abc_class']}{m['xyz_class']}"
        m["priority"] = "高" if m["policy_code"] in {"AX", "AY", "BX"} else "常规"

    review_skus = [sku for sku, m in metrics.items() if m["status"] == "needs_review"]
    overall = "needs_review" if review_skus else "success"
    summary = {
        "analyzed_skus": len(valid),
        "needs_review_skus": review_skus,
        "abc_counts": {
            grade: sum(1 for m in valid.values() if m.get("abc_class") == grade)
            for grade in ("A", "B", "C")
        },
        "xyz_counts": {
            grade: sum(1 for m in valid.values() if m.get("xyz_class") == grade)
            for grade in ("X", "Y", "Z")
        },
        "value_basis": value_basis,
        "below_reorder_point": [
            sku for sku, m in valid.items()
            if m.get("onhand") is not None and m["onhand"] < m["reorder_point"]
        ],
    }
    return {
        "status": overall,
        "policy_version": POLICY_VERSION,
        "parameters": {
            "z": z, "order_cost": order_cost, "holding_cost_rate": holding_cost_rate,
            "default_lead_time_days": default_lead_time_days, "annual_days": annual_days,
        },
        "sku_policies": metrics,
        "summary": summary,
        "evidence_refs": ["skills/inventory_policy_analyzer/SKILL.md"],
        "rules_hit": ["POLICY_ABC_XYZ", "POLICY_SAFETY_STOCK", "POLICY_ROP", "POLICY_EOQ"],
        "note": "策略分析仅供人工决策参考，不自动改库存、不下单，也不替代 R1-R8 五路 Agent 结论。",
    }
