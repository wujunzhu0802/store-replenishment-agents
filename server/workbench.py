"""Operational workbench storage: master data, calculation tasks, and approved orders."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "workbench.sqlite3"
SAMPLE_PATH = ROOT / "data" / "sample_snapshot.json"

CN_TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(CN_TZ).isoformat(timespec="seconds")


def today_str() -> str:
    return datetime.now(CN_TZ).date().isoformat()


def last_7_days() -> List[str]:
    end = datetime.now(CN_TZ).date()
    return [(end - timedelta(days=6 - i)).isoformat() for i in range(7)]


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS stores (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT '邻店',
            transfer_group TEXT NOT NULL DEFAULT 'SH-A',
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS skus (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT '件',
            category TEXT NOT NULL DEFAULT '普通商品',
            transferable INTEGER NOT NULL DEFAULT 1,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            store TEXT NOT NULL,
            snapshot_at TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            snapshot_json TEXT NOT NULL,
            report_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            order_type TEXT NOT NULL,
            sku TEXT NOT NULL,
            store_from TEXT NOT NULL DEFAULT '',
            store_to TEXT NOT NULL DEFAULT '',
            qty INTEGER NOT NULL,
            approver TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_created ON tasks(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at DESC);
        """
    )
    cur.execute("SELECT COUNT(*) FROM stores")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO stores (code, name, role, transfer_group, active) VALUES (?,?,?,?,1)",
            [
                ("SH-A01", "上海 A 区主店", "本店", "SH-A"),
                ("SH-A02", "上海 A 区二店", "邻店", "SH-A"),
                ("SH-A03", "上海 A 区三店", "邻店", "SH-A"),
            ],
        )
    cur.execute("SELECT COUNT(*) FROM skus")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO skus (code, name, unit, category, transferable, active) VALUES (?,?,?,?,?,1)",
            [
                ("SKU-1001", "高频快消品 A", "件", "快消", 1),
                ("SKU-1002", "低速平稳品 B", "件", "日用", 1),
                ("SKU-1003", "生鲜乳品 C", "盒", "生鲜", 0),
            ],
        )
    conn.commit()
    conn.close()


def stores() -> List[Dict[str, Any]]:
    init_db()
    conn = _conn()
    rows = conn.execute("SELECT * FROM stores WHERE active=1 ORDER BY role DESC, code").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def skus() -> List[Dict[str, Any]]:
    init_db()
    conn = _conn()
    rows = conn.execute("SELECT * FROM skus WHERE active=1 ORDER BY code").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def upsert_store(code: str, name: str, role: str, transfer_group: str) -> Dict[str, Any]:
    code = str(code or "").strip().upper()
    name = str(name or "").strip()
    if not code or not name:
        raise ValueError("门店编码与名称不能为空")
    if role not in ("本店", "邻店"):
        raise ValueError("门店角色只能是「本店」或「邻店」")
    init_db()
    conn = _conn()
    conn.execute(
        "INSERT INTO stores (code, name, role, transfer_group, active) VALUES (?,?,?,?,1) "
        "ON CONFLICT(code) DO UPDATE SET name=excluded.name, role=excluded.role, "
        "transfer_group=excluded.transfer_group, active=1",
        (code, name, role, str(transfer_group or "SH-A").strip()),
    )
    conn.commit()
    conn.close()
    return {"code": code, "name": name, "role": role, "transfer_group": transfer_group}


def upsert_sku(code: str, name: str, unit: str, category: str, transferable: bool) -> Dict[str, Any]:
    code = str(code or "").strip().upper()
    name = str(name or "").strip()
    if not code or not name:
        raise ValueError("SKU 编码与名称不能为空")
    init_db()
    conn = _conn()
    conn.execute(
        "INSERT INTO skus (code, name, unit, category, transferable, active) VALUES (?,?,?,?,?,1) "
        "ON CONFLICT(code) DO UPDATE SET name=excluded.name, unit=excluded.unit, "
        "category=excluded.category, transferable=excluded.transferable, active=1",
        (code, name, str(unit or "件").strip(), str(category or "普通商品").strip(),
         1 if transferable else 0),
    )
    conn.commit()
    conn.close()
    return {"code": code, "name": name, "unit": unit, "category": category,
            "transferable": bool(transferable)}


def default_rules() -> Dict[str, Any]:
    return {
        "safety_days": 3,
        "target_days": 7,
        "transferable_only": True,
        "human_approval_required": True,
    }


def default_snapshot() -> Dict[str, Any]:
    """Build an editable business snapshot seeded from master data and sample values."""
    init_db()
    with SAMPLE_PATH.open("r", encoding="utf-8") as fh:
        sample = json.load(fh)
    st = stores()
    own = next((x["code"] for x in st if x["role"] == "本店"), "SH-A01")
    neighbors = [x["code"] for x in st if x["role"] == "邻店"]
    days = last_7_days()
    snapshot_at = f"{today_str()}T09:00:00+08:00"
    sku_codes = [x["code"] for x in skus()][:2]
    sales_series = {
        "SKU-1001": [12, 15, 14, 18, 20, 25, 22],
        "SKU-1002": [4, 3, 5, 4, 2, 3, 4],
    }
    onhand = {
        "SKU-1001": {"shelf": 8, "backroom": 12},
        "SKU-1002": {"shelf": 30, "backroom": 45},
    }
    transit = {
        "SKU-1001": [{"qty": 20, "eta": (datetime.now(CN_TZ).date() + timedelta(days=2)).isoformat(),
                      "status": "on_time"}],
        "SKU-1002": [],
    }
    neighbor_qty = {
        "SKU-1001": {neighbors[0] if len(neighbors) > 0 else "SH-A02": 15,
                     neighbors[1] if len(neighbors) > 1 else "SH-A03": 6},
        "SKU-1002": {neighbors[0] if len(neighbors) > 0 else "SH-A02": 0,
                     neighbors[1] if len(neighbors) > 1 else "SH-A03": 10},
    }
    result: Dict[str, Any] = {
        "snapshot_at": snapshot_at,
        "target_store": own,
        "sku_list": sku_codes,
        "sales_7d": {
            own: {
                code: [{"date": d, "qty": sales_series.get(code, [0] * 7)[i]} for i, d in enumerate(days)]
                for code in sku_codes
            }
        },
        "promotion_dates": [],
        "onhand_stock": {own: {code: dict(onhand.get(code, {"shelf": 0, "backroom": 0})) for code in sku_codes}},
        "inbound_transit": {own: {code: list(transit.get(code, [])) for code in sku_codes}},
        "neighbor_stock": {
            n: {
                code: {
                    "transferable": neighbor_qty.get(code, {}).get(n, 0),
                    "allowed": bool(next((s for s in skus() if s["code"] == code), {}).get("transferable", True)),
                }
                for code in sku_codes
            }
            for n in neighbors
        },
        "rules": default_rules(),
    }
    # Keep sample's promotion date only when it falls inside the current 7-day window.
    if "2026-12-20" in days:
        result["promotion_dates"] = ["2026-12-20"]
    return result


def save_task(snapshot: Dict[str, Any], report: Dict[str, Any], note: str = "") -> str:
    init_db()
    task_id = report.get("task_id") or f"TASK-{datetime.now(CN_TZ).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    conn = _conn()
    conn.execute(
        "INSERT INTO tasks (id, created_at, store, snapshot_at, note, status, snapshot_json, report_json) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (task_id, now_iso(), str(snapshot.get("target_store", "")),
         str(snapshot.get("snapshot_at", "")), str(note or ""), str(report.get("status", "")),
         json.dumps(snapshot, ensure_ascii=False), json.dumps(report, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()
    return task_id


def list_tasks(limit: int = 30) -> List[Dict[str, Any]]:
    init_db()
    conn = _conn()
    rows = conn.execute(
        "SELECT id, created_at, store, snapshot_at, note, status, snapshot_json FROM tasks "
        "ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    out = []
    for r in rows:
        item = {k: r[k] for k in ["id", "created_at", "store", "snapshot_at", "note", "status"]}
        try:
            snap = json.loads(r["snapshot_json"])
            item["sku_list"] = snap.get("sku_list", [])
        except Exception:
            item["sku_list"] = []
        out.append(item)
    return out


def get_task(task_id: str) -> Optional[Dict[str, Any]]:
    init_db()
    conn = _conn()
    row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    conn.close()
    if not row:
        return None
    item = dict(row)
    item["snapshot"] = json.loads(item.pop("snapshot_json"))
    item["report"] = json.loads(item.pop("report_json"))
    return item


def _order_id(prefix: str) -> str:
    return f"{prefix}-{datetime.now(CN_TZ).strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"


def decide_order(
    task_id: str,
    sku: str,
    decision: str,
    transfer_qty: int = 0,
    purchase_qty: int = 0,
    approver: str = "",
    note: str = "",
    reason: str = "",
    transfer_plan: Optional[List[Dict[str, Any]]] = None,
    target_store: str = "",
) -> List[Dict[str, Any]]:
    """Persist a human decision on one SKU draft and issue formal order records."""
    if decision not in ("confirm", "reject"):
        raise ValueError("decision 只能是 confirm 或 reject")
    task = get_task(task_id)
    if not task:
        raise ValueError("任务不存在")
    if decision == "reject":
        order = {
            "id": _order_id("REJ"), "task_id": task_id, "order_type": "驳回",
            "sku": sku, "store_from": "", "store_to": target_store, "qty": 0,
            "approver": approver or "店长", "status": "rejected",
            "note": note or "人工驳回", "reason": reason, "created_at": now_iso(),
        }
        _insert_order(order)
        return [order]

    created: List[Dict[str, Any]] = []
    remaining = max(0, int(transfer_qty))
    plan = transfer_plan or []
    if remaining > 0 and not plan:
        raise ValueError("调拨数量大于 0 时必须提供调出门店计划")
    for item in plan:
        if remaining <= 0:
            break
        take = min(remaining, int(item.get("qty", 0)))
        if take <= 0:
            continue
        order = {
            "id": _order_id("TR"), "task_id": task_id, "order_type": "调拨单",
            "sku": sku, "store_from": item.get("from_store", ""), "store_to": target_store,
            "qty": take, "approver": approver or "区域经理", "status": "confirmed",
            "note": note or "", "reason": reason, "created_at": now_iso(),
        }
        _insert_order(order)
        created.append(order)
        remaining -= take
    if int(purchase_qty) > 0:
        order = {
            "id": _order_id("PO"), "task_id": task_id, "order_type": "补货单",
            "sku": sku, "store_from": "供应商", "store_to": target_store,
            "qty": int(purchase_qty), "approver": approver or "店长", "status": "confirmed",
            "note": note or "", "reason": reason, "created_at": now_iso(),
        }
        _insert_order(order)
        created.append(order)
    if not created:
        order = {
            "id": _order_id("NOACT"), "task_id": task_id, "order_type": "不动作确认",
            "sku": sku, "store_from": "", "store_to": target_store, "qty": 0,
            "approver": approver or "店长", "status": "confirmed",
            "note": note or "人工确认无需补货调拨", "reason": reason, "created_at": now_iso(),
        }
        _insert_order(order)
        created.append(order)
    return created


def _insert_order(order: Dict[str, Any]) -> None:
    conn = _conn()
    conn.execute(
        "INSERT INTO orders (id, task_id, order_type, sku, store_from, store_to, qty, "
        "approver, status, note, reason, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (order["id"], order["task_id"], order["order_type"], order["sku"],
         order["store_from"], order["store_to"], order["qty"], order["approver"],
         order["status"], order["note"], order["reason"], order["created_at"]),
    )
    conn.commit()
    conn.close()


def list_orders(status: str = "", limit: int = 100) -> List[Dict[str, Any]]:
    init_db()
    conn = _conn()
    if status:
        rows = conn.execute(
            "SELECT * FROM orders WHERE status=? ORDER BY created_at DESC LIMIT ?", (status, limit)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    items = [dict(r) for r in rows]
    sku_map = {s["code"]: s["name"] for s in skus()}
    store_map = {s["code"]: s["name"] for s in stores()}
    for item in items:
        item["sku_name"] = sku_map.get(item["sku"], "")
        item["store_from_name"] = store_map.get(item["store_from"], item["store_from"])
        item["store_to_name"] = store_map.get(item["store_to"], item["store_to"])
    return items


def orders_csv(kind: str = "all") -> str:
    rows = list_orders(limit=1000)
    if kind == "confirmed":
        rows = [r for r in rows if r["status"] == "confirmed" and r["qty"] > 0]
    elif kind in ("调拨单", "补货单"):
        rows = [r for r in rows if r["order_type"] == kind and r["status"] == "confirmed"]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["单号", "单据类型", "任务号", "SKU", "商品名称", "调出/来源", "调入门店",
                     "数量", "审批人", "状态", "备注", "测算依据", "创建时间"])
    for r in rows:
        writer.writerow([r["id"], r["order_type"], r["task_id"], r["sku"], r["sku_name"],
                         r["store_from_name"], r["store_to_name"], r["qty"], r["approver"],
                         r["status"], r["note"], r["reason"], r["created_at"]])
    return "\ufeff" + buf.getvalue()


def pending_drafts(limit: int = 1) -> List[Dict[str, Any]]:
    """Drafts from the most recent task that have not been decided yet."""
    init_db()
    conn = _conn()
    rows = conn.execute("SELECT id FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    out: List[Dict[str, Any]] = []
    for row in rows:
        task = get_task(row["id"])
        if not task or task["status"] in ("rejected",):
            continue
        decided = {
            (o["task_id"], o["sku"])
            for o in list_orders(limit=1000)
            if o["status"] in ("confirmed", "rejected")
        }
        for sku, rep in task["report"].get("sku_reports", {}).items():
            if (task["id"], sku) in decided:
                continue
            draft = rep.get("draft") or {}
            out.append({
                "task_id": task["id"],
                "created_at": task["created_at"],
                "store": task["store"],
                "sku": sku,
                "action": draft.get("action"),
                "transfer_qty": draft.get("transfer_qty", 0),
                "purchase_qty": draft.get("purchase_qty", 0),
                "gap_target": draft.get("gap_target", 0),
                "transfer_plan": draft.get("transfer_plan", []),
                "reason": draft.get("reason", ""),
                "status": draft.get("status", "needs_review"),
            })
    return out
