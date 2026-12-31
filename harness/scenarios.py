"""Preset demo scenarios derived from the sample snapshot."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "sample_snapshot.json"


def load_base_snapshot() -> Dict[str, Any]:
    with SAMPLE_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _base() -> Dict[str, Any]:
    return copy.deepcopy(load_base_snapshot())


def build_scenarios() -> List[Dict[str, Any]]:
    base = _base()
    scenarios: List[Dict[str, Any]] = []

    scenarios.append({
        "key": "normal",
        "name": "标准示例快照",
        "badge": "正常流程",
        "description": "使用 data/sample_snapshot.json 原样运行，验证五路并行与三选一建议草稿。",
        "snapshot": base,
        "expect": {"status": "ready", "sku1001_action": "邻店调拨", "sku1002_action": "不动作"},
    })

    stockout = _base()
    stockout["sales_7d"]["SH-A01"]["SKU-1001"] = [26, 28, 30, 32, 35, 38, 40]
    stockout["onhand_stock"]["SH-A01"]["SKU-1001"] = {"shelf": 2, "backroom": 3}
    stockout["inbound_transit"]["SH-A01"]["SKU-1001"] = [
        {"qty": 15, "eta": "2026-12-30", "status": "delayed"}
    ]
    scenarios.append({
        "key": "stockout",
        "name": "断货急缺 + 在途延迟",
        "badge": "风险场景",
        "description": "销量走高、现货见底、采购在途延迟，验证延迟在途不计入可用量且优先邻店调拨。",
        "snapshot": stockout,
        "expect": {"status": "ready", "sku1001_action": "邻店调拨", "delayed_risk": True},
    })

    overstock = _base()
    overstock["sales_7d"]["SH-A01"]["SKU-1001"] = [8, 7, 6, 6, 5, 4, 4]
    overstock["onhand_stock"]["SH-A01"]["SKU-1001"] = {"shelf": 60, "backroom": 120}
    overstock["inbound_transit"]["SH-A01"]["SKU-1001"] = [
        {"qty": 30, "eta": "2026-12-27", "status": "on_time"}
    ]
    scenarios.append({
        "key": "overstock",
        "name": "压库存风险",
        "badge": "防过量",
        "description": "销量下滑、现货与在途充足，验证系统输出「不动作」而非硬推补货。",
        "snapshot": overstock,
        "expect": {"status": "ready", "sku1001_action": "不动作"},
    })

    promo = _base()
    promo["sales_7d"]["SH-A01"]["SKU-1001"] = [
        {"date": "2026-12-18", "qty": 12},
        {"date": "2026-12-19", "qty": 15},
        {"date": "2026-12-20", "qty": 80},
        {"date": "2026-12-21", "qty": 14},
        {"date": "2026-12-22", "qty": 13},
        {"date": "2026-12-23", "qty": 16},
        {"date": "2026-12-24", "qty": 15},
    ]
    promo["promotion_dates"] = ["2026-12-20"]
    scenarios.append({
        "key": "promotion",
        "name": "促销日异常剔除",
        "badge": "口径校验",
        "description": "日期级流水含促销日销量 80，验证 estimator 剔除促销日后再计算日均与趋势。",
        "snapshot": promo,
        "expect": {"status": "ready", "promotion_excluded": True},
    })

    partial = _base()
    del partial["onhand_stock"]["SH-A01"]["SKU-1001"]
    scenarios.append({
        "key": "partial_failure",
        "name": "部分失败降级",
        "badge": "安全降级",
        "description": "隐藏 SKU-1001 的本店现货数据，验证 A2 显式失败且 A5 只输出「人工决策」。",
        "snapshot": partial,
        "expect": {"status": "degraded", "sku1001_action": "人工决策"},
    })

    mismatch = _base()
    mismatch["neighbor_stock"]["snapshot_at"] = "2026-12-23T09:00:00+08:00"
    scenarios.append({
        "key": "snapshot_mismatch",
        "name": "快照不一致拒绝",
        "badge": "契约拦截",
        "description": "邻店数据混入前一天快照，验证契约校验在扇出前直接拒绝执行。",
        "snapshot": mismatch,
        "expect": {"status": "rejected", "error_contains": "snapshot time mismatch"},
    })

    return scenarios


def get_scenario(key: str) -> Dict[str, Any] | None:
    for item in build_scenarios():
        if item["key"] == key:
            return item
    return None
