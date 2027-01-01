"""Harness contract, evaluation and knowledge-base endpoints."""

from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from harness.contracts import check_contract
from harness.evaluation import evaluate
from harness.runner import get_agent_specs, run as harness_run
from harness.scenarios import build_scenarios, get_scenario
from kb.store import get_kb
from server.api.schemas import ContractRequest, RunRequest, SearchRequest

router = APIRouter(tags=["harness"])


@router.get("/api/scenarios")
def scenarios() -> List[Dict[str, Any]]:
    return build_scenarios()


@router.post("/api/mvp/run")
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


@router.post("/api/harness/contracts")
def contracts(req: ContractRequest) -> Dict[str, Any]:
    return check_contract(req.snapshot)


@router.get("/api/harness/specs")
def specs() -> List[Dict[str, Any]]:
    return get_agent_specs()


@router.post("/api/harness/evaluate")
def run_evaluation() -> Dict[str, Any]:
    return evaluate()


@router.get("/api/kb/documents")
def kb_documents() -> Dict[str, Any]:
    kb = get_kb()
    return {"total": len(kb.documents()), "documents": kb.documents(),
            "chunks": len(kb.chunks())}


@router.get("/api/kb/search")
def kb_search(q: str = "", top_k: int = 5) -> Dict[str, Any]:
    kb = get_kb()
    hits = kb.search(q, top_k=top_k) if q.strip() else []
    return {"query": q, "total": len(hits), "results": hits}


@router.post("/api/kb/search")
def kb_search_post(req: SearchRequest) -> Dict[str, Any]:
    return kb_search(req.q, req.top_k)
