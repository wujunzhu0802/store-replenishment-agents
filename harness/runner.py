"""Execution harness: contract guard + knowledge retrieval + pipeline + approval gate."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from core.models import AgentResult
from harness.contracts import check_contract
from kb.store import KnowledgeBase, get_kb
from orchestrator import runner as pipeline
from skills.fanout_orchestrator.orchestrator import fanout, merge
from skills.replenishment_audit_logger.logger import AuditLogger


def _attach_kb_citations(
    report: Dict[str, Any],
    kb: KnowledgeBase,
    store: str,
) -> Dict[str, Any]:
    """Attach knowledge-base retrieval evidence to every agent result."""
    for sku, sku_report in report["sku_reports"].items():
        for item in sku_report["agent_results"]:
            hits = kb.retrieve_for_agent(item["agent_id"], sku=sku, store=store, top_k=2)
            item["kb_citations"] = [
                {"citation": h["citation"], "title": h["title"], "section": h["section"],
                 "score": h["score"], "snippet": h["content"][:140]}
                for h in hits
            ]
    return report


def _approval_gate(report: Dict[str, Any]) -> Dict[str, Any]:
    drafts = {
        sku: {"action": r["draft"].get("action"), "transfer_qty": r["draft"].get("transfer_qty", 0),
              "purchase_qty": r["draft"].get("purchase_qty", 0),
              "approval_required": r["draft"].get("approval_required", True)}
        for sku, r in report["sku_reports"].items() if r.get("draft")
    }
    all_approved_required = all(d["approval_required"] for d in drafts.values()) and bool(drafts)
    return {
        "gate": "HUMAN_CONFIRMATION_REQUIRED" if all_approved_required else "NO_DRAFT",
        "external_write_enabled": False,
        "approvers": ["店长", "区域经理"],
        "drafts": drafts,
        "message": "系统仅生成建议草稿，不自动修改库存、不自动下采购单、不自动发起调拨。",
    }


def run(
    snapshot: Dict[str, Any],
    kb: Optional[KnowledgeBase] = None,
    audit_path: Optional[str] = "logs/audit.jsonl",
) -> Dict[str, Any]:
    """Run full harness around the existing five-agent pipeline."""
    kb = kb or get_kb()
    started = time.perf_counter()
    contract = check_contract(snapshot)
    if not contract["passed"]:
        return {
            "status": "rejected",
            "stage": "contract_guard",
            "contract": contract,
            "error": "；".join(c["detail"] for c in contract["checks"] if not c["passed"]),
            "approval_gate": {"gate": "BLOCKED", "external_write_enabled": False,
                              "message": "契约校验未通过，未启动任何 Agent，未产生建议草稿。"},
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }

    report = pipeline.run(snapshot, audit_path=audit_path)
    _attach_kb_citations(report, kb, snapshot["target_store"])
    report["contract"] = contract
    report["approval_gate"] = _approval_gate(report)
    report["kb_stats"] = {
        "documents": len(kb.documents()),
        "chunks": len(kb.chunks()),
        "index": "SQLite + CJK bigram BM25",
    }
    report["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
    report["stage"] = "completed"
    return report


def get_contract_report(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    return check_contract(snapshot)


def get_agent_specs() -> List[Dict[str, Any]]:
    return [
        {"agent_id": aid, **spec}
        for aid, spec in sorted(pipeline.AGENT_SPECS.items())
    ]
