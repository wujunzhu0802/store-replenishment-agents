"""Skill: replenishment-audit-logger (owner: team lead)."""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.models import AgentResult


class AuditLogger:
    """Append-only, thread-safe audit trail for agent executions and human overrides."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = Path(path) if path else None
        self.records: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def _append(self, record: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self.records.append(record)
            if self.path:
                with self.path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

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
        return self._append(record)

    def log_human_override(self, task_id: str, decision: str, approver: str) -> Dict[str, Any]:
        record = {
            "logged_at": datetime.now(timezone.utc).isoformat(),
            "event": "human_override",
            "task_id": task_id,
            "decision": decision,
            "approver": approver,
        }
        return self._append(record)

    def read_records(
        self,
        task_id: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Filter audit records in memory, or replay persisted JSONL from disk."""
        with self._lock:
            source = list(self.records)
            path = self.path
        if path and path.exists():
            with path.open("r", encoding="utf-8") as fh:
                source = [json.loads(line) for line in fh if line.strip()]
        return [
            r
            for r in source
            if (task_id is None or r.get("task_id") == task_id)
            and (agent_id is None or r.get("agent_id") == agent_id)
        ]

    def summary(self) -> Dict[str, Any]:
        by_status: Dict[str, int] = {}
        with self._lock:
            records = list(self.records)
        for record in records:
            status = record.get("status", "event")
            by_status[status] = by_status.get(status, 0) + 1
        return {"total": len(records), "by_status": by_status}
