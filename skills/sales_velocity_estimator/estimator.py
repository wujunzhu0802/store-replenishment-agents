"""Skill: sales-velocity-estimator (owner: team lead, used by A1)."""

import math
import statistics
from typing import Any, Dict, List, Optional, Sequence


def _is_valid_qty(value: Any) -> bool:
    """Reject booleans, non-numbers and negative quantities explicitly."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= 0
        and math.isfinite(value)
    )


def _extract_values(
    series: Sequence[Any],
    promotion_dates: Optional[Sequence[str]],
) -> Dict[str, Any]:
    """Accept either plain numbers or date-quantity dicts, never silently drop bad data."""
    promo = set(promotion_dates or [])
    empty = {
        "values": [],
        "note": "销售流水为空",
        "excluded_promotions": 0,
        "promotion_excluded_dates": [],
        "invalid_records": 0,
    }
    if not series:
        return empty

    if isinstance(series[0], dict):
        values = []
        excluded_dates = []
        invalid = 0
        for item in series:
            if not isinstance(item, dict):
                invalid += 1
                continue
            date = item.get("date")
            if date in promo:
                excluded_dates.append(date)
                continue
            qty = item.get("qty")
            if _is_valid_qty(qty):
                values.append(float(qty))
            else:
                invalid += 1
        note = (
            f"已按促销日剔除 {len(excluded_dates)} 条记录"
            if promo
            else "提供日期级流水，未配置促销日"
        )
        if invalid:
            note += f"；发现 {invalid} 条非法销量记录"
        return {
            "values": values,
            "note": note,
            "excluded_promotions": len(excluded_dates),
            "promotion_excluded_dates": excluded_dates,
            "invalid_records": invalid,
        }

    values = []
    invalid = 0
    for x in series:
        if _is_valid_qty(x):
            values.append(float(x))
        else:
            invalid += 1
    note = (
        "当前为无日期的 7 日汇总数组，促销日剔除规则需日期级流水；本次按完整区间统计"
        if promo
        else "按完整 7 日区间统计"
    )
    if invalid:
        note += f"；发现 {invalid} 条非法销量记录"
    return {
        "values": values,
        "note": note,
        "excluded_promotions": 0,
        "promotion_excluded_dates": [],
        "invalid_records": invalid,
    }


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

    invalid_records = extracted["invalid_records"]
    invalid_params = not (
        _is_valid_qty(safety_days)
        and safety_days > 0
        and _is_valid_qty(target_days)
        and target_days > 0
    )
    if invalid_records:
        rules_hit.append("invalid_sales_records")
    if invalid_params:
        rules_hit.append("invalid_rule_params")

    common_fields = {
        "valid_days": len(values),
        "total": sum(values),
        "promotion_excluded_dates": extracted["promotion_excluded_dates"],
        "invalid_records": invalid_records,
    }

    if invalid_records or invalid_params:
        return {
            "status": "needs_review",
            "daily_avg": None,
            "trend": "unknown",
            "spike": False,
            "slow_moving": False,
            "safety_demand": None,
            "target_demand": None,
            "note": extracted["note"] + "；存在非法输入，禁止硬算，需人工复核",
            "rules_hit": rules_hit,
            **common_fields,
        }

    if len(values) < 3:
        return {
            "status": "needs_review",
            "daily_avg": None,
            "trend": "unknown",
            "spike": False,
            "slow_moving": False,
            "safety_demand": None,
            "target_demand": None,
            "note": extracted["note"] + "；有效天数不足 3 天，需人工复核",
            "rules_hit": rules_hit + ["insufficient_valid_days"],
            **common_fields,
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
        "daily_avg": round(daily_avg, 2),
        "trend": trend,
        "spike": spike,
        "slow_moving": slow_moving,
        "safety_demand": math.ceil(daily_avg * safety_days),
        "target_demand": math.ceil(daily_avg * target_days),
        "note": extracted["note"],
        "rules_hit": rules_hit,
        **common_fields,
    }
