"""FastAPI MVP demo: project portal + interactive five-agent replenishment harness."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from harness.contracts import check_contract
from harness.evaluation import evaluate
from harness.runner import get_agent_specs, run as harness_run
from harness.scenarios import build_scenarios, get_scenario
from kb.store import get_kb
from server import auth
from server import workbench as wb

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"
PROMPT_MD = ROOT / "docs" / "DEVELOPMENT_PROMPT.md"
PROMPT_DOCX = ROOT / "docs" / "门店补货与库存调拨_系统开发提示词.docx"
AUDIT_LOG = ROOT / "logs" / "audit.jsonl"

app = FastAPI(title="门店补货与库存调拨 · 多智能体 MVP 演示", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


class RunRequest(BaseModel):
    scenario_key: Optional[str] = None
    snapshot: Optional[Dict[str, Any]] = None


class ContractRequest(BaseModel):
    snapshot: Dict[str, Any]


class SearchRequest(BaseModel):
    q: str
    top_k: int = 5


class PlanRequest(BaseModel):
    snapshot: Dict[str, Any]
    note: str = ""


class OrderDecisionRequest(BaseModel):
    task_id: str
    sku: str
    decision: str
    transfer_qty: int = 0
    purchase_qty: int = 0
    approver: str = ""
    note: str = ""
    reason: str = ""
    transfer_plan: Optional[List[Dict[str, Any]]] = None
    target_store: str = ""


class StoreRequest(BaseModel):
    code: str
    name: str
    role: str = "邻店"
    transfer_group: str = "SH-A"


class SkuRequest(BaseModel):
    code: str
    name: str
    unit: str = "件"
    category: str = "普通商品"
    transferable: bool = True


class LoginRequest(BaseModel):
    username: str
    password: str


class ResetChallengeRequest(BaseModel):
    username: str


class ResetPasswordRequest(BaseModel):
    username: str
    answer: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


def _require_bearer_if_present(authorization: Optional[str]) -> None:
    """Validate a token when supplied, while keeping legacy unauthenticated calls working."""
    token = auth.bearer_token(authorization)
    if token is not None and auth.verify(token) is None:
        raise HTTPException(status_code=401, detail="登录状态已失效，请重新登录")


def _catalog() -> List[Dict[str, Any]]:
    with CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    return FileResponse(str(STATIC / "index.html"))


@app.get("/api/auth/demo-accounts")
def auth_demo_accounts() -> Dict[str, Any]:
    return auth.demo_accounts()


@app.post("/api/auth/login")
def auth_login(req: LoginRequest) -> Dict[str, Any]:
    result = auth.login(req.username, req.password)
    if not result["ok"]:
        raise HTTPException(status_code=401, detail=result["error"])
    return {"token": result["token"], "user": result["user"]}


@app.post("/api/auth/reset-challenge")
def auth_reset_challenge(req: ResetChallengeRequest) -> Dict[str, Any]:
    challenge = auth.reset_challenge(req.username)
    if not challenge:
        raise HTTPException(status_code=404, detail="账号不存在，请核对后重试")
    return challenge


@app.post("/api/auth/reset-password")
def auth_reset_password(req: ResetPasswordRequest) -> Dict[str, Any]:
    result = auth.reset_password(req.username, req.answer, req.new_password)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.post("/api/auth/change-password")
def auth_change_password(
    req: ChangePasswordRequest,
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    result = auth.change_password(auth.bearer_token(authorization), req.old_password, req.new_password)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@app.get("/api/auth/me")
def auth_me(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    user = auth.verify(auth.bearer_token(authorization))
    if not user:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return {"user": user}


@app.post("/api/auth/logout")
def auth_logout(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    auth.logout(auth.bearer_token(authorization))
    return {"ok": True}


@app.get("/api/health")
def health() -> Dict[str, Any]:
    kb = get_kb()
    return {
        "status": "ok",
        "service": "store-replenishment-mvp",
        "agents": 5,
        "skills": 8,
        "kb_documents": len(kb.documents()),
        "kb_chunks": len(kb.chunks()),
        "catalog_projects": len(_catalog()),
    }


@app.get("/api/project")
def project_info() -> Dict[str, Any]:
    catalog = _catalog()
    return {
        "title": "门店补货与库存调拨",
        "one_liner": "面向连锁门店的补货与库存调拨多智能体系统，并行测算销售速度、现有库存、在途货和邻店可调货，汇合生成经人工确认的补货调拨建议。",
        "catalog_total": len(catalog),
        "difficulty": 2,
        "mode": "并行扇出",
        "duration": "3-4 天",
        "industry": "零售",
        "github": "https://github.com/wujunzhu0802/store-replenishment-agents",
        "tech_stack": ["FastAPI", "Harness 工程", "知识库系统 (SQLite + CJK Bigram BM25)", "Python 标准库多智能体"],
        "agent_specs": get_agent_specs(),
    }


@app.get("/api/catalog")
def catalog(q: str = "", industry: str = "", mode: str = "") -> Dict[str, Any]:
    items = _catalog()
    if q:
        q = q.lower()
        items = [x for x in items if q in x["title"].lower() or q in x["background"].lower()
                 or q in x["id"].lower() or q in x["industry"].lower()]
    if industry:
        items = [x for x in items if industry in x["industry"] or industry in x.get("category", "")]
    if mode:
        items = [x for x in items if x["mode"] == mode]
    return {"total": len(items), "items": items}


@app.get("/api/scenarios")
def scenarios() -> List[Dict[str, Any]]:
    return build_scenarios()


@app.post("/api/mvp/run")
def mvp_run(req: RunRequest) -> Dict[str, Any]:
    snapshot = req.snapshot
    if snapshot is None:
        if not req.scenario_key:
            raise HTTPException(status_code=400, detail="请提供 scenario_key 或 snapshot")
        scenario = get_scenario(req.scenario_key)
        if not scenario:
            raise HTTPException(status_code=404, detail=f"场景不存在: {req.scenario_key}")
        snapshot = scenario["snapshot"]
    try:
        return harness_run(snapshot, audit_path=None)
    except Exception as exc:  # noqa: BLE001 - convert to structured API rejection
        return {
            "status": "rejected",
            "stage": "contract_guard",
            "error": str(exc),
            "contract": check_contract(snapshot),
            "approval_gate": {"gate": "BLOCKED", "external_write_enabled": False},
        }


@app.post("/api/harness/contracts")
def contracts(req: ContractRequest) -> Dict[str, Any]:
    return check_contract(req.snapshot)


@app.get("/api/harness/specs")
def specs() -> List[Dict[str, Any]]:
    return get_agent_specs()


@app.post("/api/harness/evaluate")
def run_evaluation() -> Dict[str, Any]:
    return evaluate()


@app.get("/api/kb/documents")
def kb_documents() -> Dict[str, Any]:
    kb = get_kb()
    return {"total": len(kb.documents()), "documents": kb.documents(),
            "chunks": len(kb.chunks())}


@app.get("/api/kb/search")
def kb_search(q: str = "", top_k: int = 5) -> Dict[str, Any]:
    kb = get_kb()
    hits = kb.search(q, top_k=top_k) if q.strip() else []
    return {"query": q, "total": len(hits), "results": hits}


@app.post("/api/kb/search")
def kb_search_post(req: SearchRequest) -> Dict[str, Any]:
    return kb_search(req.q, req.top_k)


@app.get("/api/audit")
def audit(limit: int = 20) -> Dict[str, Any]:
    lines: List[str] = []
    if AUDIT_LOG.exists():
        lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    return {"count": len(lines), "records": [json.loads(x) for x in lines if x.strip()]}


@app.get("/api/prompt")
def prompt_text() -> Dict[str, Any]:
    if not PROMPT_MD.exists():
        raise HTTPException(status_code=404, detail="提示词文档尚未生成")
    return {"title": "门店补货与库存调拨 · 系统开发提示词",
            "content": PROMPT_MD.read_text(encoding="utf-8"),
            "docx_available": PROMPT_DOCX.exists()}


@app.get("/api/prompt/download")
def prompt_download() -> FileResponse:
    if not PROMPT_DOCX.exists():
        raise HTTPException(status_code=404, detail="docx 文档尚未生成")
    return FileResponse(str(PROMPT_DOCX), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=PROMPT_DOCX.name)


# ---------------------------------------------------------------------------
# Operational workbench APIs (business user flow)
# ---------------------------------------------------------------------------

@app.get("/api/workbench/meta")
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


@app.post("/api/master/stores")
def save_store(req: StoreRequest, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _require_bearer_if_present(authorization)
    try:
        return wb.upsert_store(req.code, req.name, req.role, req.transfer_group)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/master/skus")
def save_sku(req: SkuRequest, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _require_bearer_if_present(authorization)
    try:
        return wb.upsert_sku(req.code, req.name, req.unit, req.category, req.transferable)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/plan")
def create_plan(req: PlanRequest, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    """Run the five-agent calculation on a business snapshot and persist the task."""
    _require_bearer_if_present(authorization)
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
    return {"task_id": task_id, "created_at": wb.now_iso(), "report": report}


@app.get("/api/tasks")
def list_tasks(limit: int = 30) -> Dict[str, Any]:
    items = wb.list_tasks(limit=limit)
    return {"total": len(items), "items": items}


@app.get("/api/tasks/{task_id}")
def get_task(task_id: str) -> Dict[str, Any]:
    item = wb.get_task(task_id)
    if not item:
        raise HTTPException(status_code=404, detail="任务不存在")
    return item


@app.post("/api/orders/confirm")
def confirm_order(req: OrderDecisionRequest, authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    _require_bearer_if_present(authorization)
    try:
        orders = wb.decide_order(
            task_id=req.task_id, sku=req.sku, decision=req.decision,
            transfer_qty=req.transfer_qty, purchase_qty=req.purchase_qty,
            approver=req.approver, note=req.note, reason=req.reason,
            transfer_plan=req.transfer_plan, target_store=req.target_store,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"orders": orders, "pending_drafts": len(wb.pending_drafts())}


@app.get("/api/orders")
def list_orders(status: str = "", limit: int = 100) -> Dict[str, Any]:
    items = wb.list_orders(status=status, limit=limit)
    return {"total": len(items), "items": items, "pending_drafts": wb.pending_drafts()}


@app.get("/api/orders/export")
def export_orders(kind: str = "all") -> Response:
    content = wb.orders_csv(kind)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="replenishment-orders.csv"'},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
