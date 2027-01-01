"""Operational workbench endpoints: plans, approvals, orders and master data."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import Response

from core.workflow import ReplenishmentWorkflow
from harness.contracts import check_contract
from harness.runner import run as harness_run
from server import workbench as wb
from server.api.deps import require_bearer_if_present
from server.api.schemas import OrderDecisionRequest, PlanRequest, SkuRequest, StoreRequest

router = APIRouter(tags=["workbench"])
workflow = ReplenishmentWorkflow()


@router.get("/api/workbench/meta")
def workbench_meta() -> Dict[str, Any]:
    wb.init_db()
    return {
        "stores": wb.stores(),
        "skus": wb.skus(),
        "default_rules": wb.default_rules(),
        "default_snapshot": wb.default_snapshot(),
        "server_time": wb.now_iso(),
        "pending_drafts": len(wb.pending_drafts()),
        "confirmed_orders": len([o for o in wb.list_orders(limit=1000) if o["status"] == "confirmed"]),
    }


@router.post("/api/master/stores")
def save_store(req: StoreRequest, authorization: Optional[str] = Header(default=None),
               cookie: Optional[str] = Header(default=None), token: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    require_bearer_if_present(authorization, cookie, token)
    try:
        return wb.upsert_store(req.code, req.name, req.role, req.transfer_group)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/master/skus")
def save_sku(req: SkuRequest, authorization: Optional[str] = Header(default=None),
             cookie: Optional[str] = Header(default=None), token: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    require_bearer_if_present(authorization, cookie, token)
    try:
        return wb.upsert_sku(req.code, req.name, req.unit, req.category, req.transferable)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/plan")
def create_plan(req: PlanRequest, authorization: Optional[str] = Header(default=None),
                cookie: Optional[str] = Header(default=None), token: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    """Run the five-agent calculation on a business snapshot and persist the task."""
    require_bearer_if_present(authorization, cookie, token)
    try:
        report = harness_run(req.snapshot, audit_path=None)
    except Exception as exc:  # noqa: BLE001 - structured rejection
        report = {
            "status": "rejected",
            "stage": "contract_guard",
            "error": str(exc),
            "contract": check_contract(req.snapshot),
            "approval_gate": {"gate": "BLOCKED", "external_write_enabled": False},
        }
    task_id = wb.save_task(req.snapshot, report, req.note)
    report["task_id"] = task_id
    workflow.record_plan(task_id, req.snapshot, report)
    return {"task_id": task_id, "created_at": wb.now_iso(), "report": report}


@router.get("/api/tasks")
def list_tasks(limit: int = 30) -> Dict[str, Any]:
    items = wb.list_tasks(limit=limit)
    return {"total": len(items), "items": items}


@router.get("/api/tasks/{task_id}")
def get_task(task_id: str) -> Dict[str, Any]:
    item = wb.get_task(task_id)
    if not item:
        raise HTTPException(status_code=404, detail="任务不存在")
    return item


@router.post("/api/orders/confirm")
def confirm_order(req: OrderDecisionRequest, authorization: Optional[str] = Header(default=None),
                  cookie: Optional[str] = Header(default=None), token: Optional[str] = Query(default=None)) -> Dict[str, Any]:
    require_bearer_if_present(authorization, cookie, token)
    try:
        orders = wb.decide_order(
            task_id=req.task_id, sku=req.sku, decision=req.decision,
            transfer_qty=req.transfer_qty, purchase_qty=req.purchase_qty,
            approver=req.approver, note=req.note, reason=req.reason,
            transfer_plan=req.transfer_plan, target_store=req.target_store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    workflow.record_decision(
        req.task_id, "rejected" if req.decision == "reject" else "approved",
        approver=req.approver, note=req.note or req.reason, orders=orders,
    )
    return {"orders": orders, "pending_drafts": len(wb.pending_drafts())}


@router.get("/api/orders")
def list_orders(status: str = "", limit: int = 100) -> Dict[str, Any]:
    items = wb.list_orders(status=status, limit=limit)
    return {"total": len(items), "items": items, "pending_drafts": wb.pending_drafts()}


@router.get("/api/orders/export")
def export_orders(kind: str = "all") -> Response:
    content = wb.orders_csv(kind)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="replenishment-orders.csv"'},
    )
