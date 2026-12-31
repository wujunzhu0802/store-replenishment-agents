"""Skill: sales-velocity-estimator (owner: team lead, used by A1)."""

import math
import statistics
from typing import Any, Dict, List, Optional, Sequence


def _extract_values(
    series: Sequence[Any],
    promotion_dates: Optional[Sequence[str]],
) -> Dict[str, Any]:
    """Accept either plain numbers or date-quantity dicts."""
    promo = set(promotion_dates or [])
    if not series:
        return {"values": [], "note": "销售流水为空", "excluded_promotions": 0}

    if isinstance(series[0], dict):
        values = []
        excluded = 0
        for item in series:
            if item.get("date") in promo:
                excluded += 1
                continue
            qty = item.get("qty")
            if isinstance(qty, (int, float)) and qty >= 0:
                values.append(qty)
        note = (
            f"已按促销日剔除 {excluded} 条记录"
            if promo
            else "提供日期级流水，未配置促销日"
        )
        return {"values": values, "note": note, "excluded_promotions": excluded}

    values = [float(x) for x in series if isinstance(x, (int, float)) and x >= 0]
    note = (
        "当前为无日期的 7 日汇总数组，促销日剔除规则需日期级流水；本次按完整区间统计"
        if promo
        else "按完整 7 日区间统计"
    )
    return {"values": values, "note": note, "excluded_promotions": 0}


def estimate(
    sales_series: Sequence[Any],
    promotion_dates: Optional[Sequence[str]] = None,
    rules: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute daily velocity, trend, anomalies and demand estimates."""
    extracted = _extract_values(sales_series, promotion_dates)
    values = extracted["values"]
    rules = rules or {}
    safety_days = rules.get("safety_days", 3)
    target_days = rules.get("target_days", 7)

    rules_hit = ["sales_velocity_7d"]
    if extracted["excluded_promotions"] > 0:
        rules_hit.append("promotion_day_excluded")

    if len(values) < 3:
        return {
            "status": "needs_review",
            "valid_days": len(values),
            "daily_avg": None,
            "total": sum(values),
            "trend": "unknown",
            "spike": False,
            "slow_moving": False,
            "safety_demand": None,
            "target_demand": None,
            "note": extracted["note"] + "；有效天数不足 3 天，需人工复核",
            "rules_hit": rules_hit + ["insufficient_valid_days"],
        }

    daily_avg = sum(values) / len(values)
    split = len(values) // 2
    early = sum(values[:split]) / split if split else daily_avg
    late = sum(values[split:]) / (len(values) - split)
    ratio = late / early if early > 0 else float("inf")
    if ratio >= 1.25:
        trend = "rising"
        rules_hit.append("rising_trend")
    elif ratio <= 0.75:
        trend = "declining"
        rules_hit.append("declining_trend")
    else:
        trend = "stable"

    deviation = statistics.pstdev(values) if len(values) > 1 else 0.0
    spike = max(values) > max(daily_avg * 1.5, daily_avg + 2 * deviation)
    slow_moving = daily_avg < 1
    if spike:
        rules_hit.append("sales_spike")
    if slow_moving:
        rules_hit.append("slow_moving")

    return {
        "status": "success",
        "valid_days": len(values),
        "daily_avg": round(daily_avg, 2),
        "total": sum(values),
        "trend": trend,
        "spike": spike,
        "slow_moving": slow_moving,
        "safety_demand": math.ceil(daily_avg * safety_days),
        "target_demand": math.ceil(daily_avg * target_days),
        "note": extracted["note"],
        "rules_hit": rules_hit,
    }
