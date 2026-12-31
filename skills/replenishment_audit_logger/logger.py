"""Skill: replenishment-audit-logger (owner: team lead)."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.models import AgentResult


class AuditLogger:
    """Append-only audit trail for agent executions and human overrides."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = Path(path) if path else None
        self.records: List[Dict[str, Any]] = []
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, result: AgentResult) -> Dict[str, Any]:
        record = {
            "logged_at": datetime.now(timezone.utc).isoformat(),
            "agent_id": result.agent_id,
            "task_id": result.task_id,
            "snapshot_at": result.snapshot_at,
            "status": result.status,
            "result": result.result,
            "evidence_refs": result.evidence_refs,
            "rules_hit": result.rules_hit,
            "failure_reason": result.failure_reason,
        }
        self.records.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def log_human_override(self, task_id: str, decision: str, approver: str) -> Dict[str, Any]:
        record = {
            "logged_at": datetime.now(timezone.utc).isoformat(),
            "event": "human_override",
            "task_id": task_id,
            "decision": decision,
            "approver": approver,
        }
        self.records.append(record)
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def summary(self) -> Dict[str, Any]:
        by_status: Dict[str, int] = {}
        for record in self.records:
            status = record.get("status", "event")
            by_status[status] = by_status.get(status, 0) + 1
        return {"total": len(self.records), "by_status": by_status}
