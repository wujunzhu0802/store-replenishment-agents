"""System, catalog, registry, observability and policy analysis endpoints."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from core.config import get_settings
from core.observability import metrics_snapshot
from core.registry import registry
from core.workflow import ReplenishmentWorkflow
from harness.runner import get_agent_specs
from kb.store import get_kb
from server.api.schemas import InventoryPolicyRequest
from skills.inventory_policy_analyzer.analyzer import analyze_inventory_policy

router = APIRouter(tags=["system"])

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalog.json"
PROMPT_MD = ROOT / "docs" / "DEVELOPMENT_PROMPT.md"
PROMPT_DOCX = ROOT / "docs" / "门店补货与库存调拨_系统开发提示词.docx"
AUDIT_LOG = ROOT / "logs" / "audit.jsonl"


def _catalog() -> List[Dict[str, Any]]:
    with CATALOG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@router.get("/api/health")
def health() -> Dict[str, Any]:
    kb = get_kb()
    settings = get_settings()
    registry.discover()
    return {
        "status": "ok",
        "service": "store-replenishment-mvp",
        "version": settings.version,
        "environment": settings.environment,
        "agents": len(registry.agents()),
        "skills": len(registry.skills()),
        "kb_documents": len(kb.documents()),
        "kb_chunks": len(kb.chunks()),
        "catalog_projects": len(_catalog()),
    }


@router.get("/api/version")
def version() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "version": settings.version,
        "environment": settings.environment,
        "framework": "layered-core + api routers + workflow checkpoints + structured observability",
        "config": settings.as_dict(),
    }


@router.get("/api/registry")
def component_registry() -> Dict[str, Any]:
    return registry.describe()


@router.get("/api/metrics")
def metrics() -> Dict[str, Any]:
    return metrics_snapshot()


@router.get("/api/project")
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


@router.get("/api/catalog")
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


@router.post("/api/analysis/inventory-policy")
def inventory_policy(req: InventoryPolicyRequest) -> Dict[str, Any]:
    return analyze_inventory_policy(
        req.snapshot,
        z=req.z,
        order_cost=req.order_cost,
        holding_cost_rate=req.holding_cost_rate,
        default_lead_time_days=req.default_lead_time_days,
    )


@router.get("/api/audit")
def audit(limit: int = 20) -> Dict[str, Any]:
    lines: List[str] = []
    if AUDIT_LOG.exists():
        lines = AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    return {"count": len(lines), "records": [json.loads(x) for x in lines if x.strip()]}


@router.get("/api/prompt")
def prompt_text() -> Dict[str, Any]:
    if not PROMPT_MD.exists():
        raise HTTPException(status_code=404, detail="提示词文档尚未生成")
    return {"title": "门店补货与库存调拨 · 系统开发提示词",
            "content": PROMPT_MD.read_text(encoding="utf-8"),
            "docx_available": PROMPT_DOCX.exists()}


@router.get("/api/prompt/download")
def prompt_download() -> FileResponse:
    if not PROMPT_DOCX.exists():
        raise HTTPException(status_code=404, detail="docx 文档尚未生成")
    return FileResponse(str(PROMPT_DOCX), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=PROMPT_DOCX.name)


@router.get("/api/workflow")
def list_workflows(limit: int = 30) -> Dict[str, Any]:
    items = ReplenishmentWorkflow().store.list(limit=limit)
    return {"total": len(items), "items": items}


@router.get("/api/workflow/{task_id}")
def get_workflow(task_id: str) -> Dict[str, Any]:
    state = ReplenishmentWorkflow().store.get(task_id)
    if not state:
        raise HTTPException(status_code=404, detail="任务检查点不存在")
    return state.to_dict(include_payload=False)
