"""Stateful workflow with durable checkpoints and human-in-the-loop interrupt.

Pattern adapted from langchain-ai/langgraph (MIT): explicit state transitions,
persisted checkpoints for durable execution, and an interrupt/resume boundary
that never performs external writes without human confirmation.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from core.config import get_settings
from core.errors import CheckpointNotFoundError, InvalidTransitionError
from core.observability import counter, get_logger, timed

logger = get_logger("workflow")

STAGES = (
    "snapshot_locked",
    "fanout_merged",
    "synthesis_done",
    "awaiting_approval",
    "approved",
    "rejected",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass
class WorkflowState:
    task_id: str
    status: str
    stage: str
    snapshot_at: str = ""
    target_store: str = ""
    snapshot: Dict[str, Any] = field(default_factory=dict)
    report: Dict[str, Any] = field(default_factory=dict)
    human_decision: Optional[Dict[str, Any]] = None
    checkpoints: List[Dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def to_dict(self, *, include_payload: bool = True) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "task_id": self.task_id,
            "status": self.status,
            "stage": self.stage,
            "snapshot_at": self.snapshot_at,
            "target_store": self.target_store,
            "human_decision": self.human_decision,
            "checkpoints": self.checkpoints,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if include_payload:
            out["snapshot"] = self.snapshot
            out["report"] = self.report
        return out


class CheckpointStore:
    """Append-only JSONL checkpoint store with thread-safe writes."""

    def __init__(self, path: Optional[str] = None) -> None:
        self._path_override = path
        self._lock = threading.Lock()

    @property
    def path(self):
        path = self._path_override or get_settings().checkpoint_path
        return get_settings().path(path)

    def append(self, state: WorkflowState) -> None:
        path = self.path
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(state.to_dict(), ensure_ascii=False, default=str)
        with self._lock:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def history(self, task_id: str) -> List[Dict[str, Any]]:
        path = self.path
        if not path.exists():
            return []
        with self._lock:
            lines = path.read_text(encoding="utf-8").splitlines()
        found = []
        for raw in lines:
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if item.get("task_id") == task_id:
                found.append(item)
        return found

    def get(self, task_id: str) -> Optional[WorkflowState]:
        history = self.history(task_id)
        if not history:
            return None
        latest = history[-1]
        return WorkflowState(
            task_id=latest["task_id"],
            status=latest["status"],
            stage=latest["stage"],
            snapshot_at=latest.get("snapshot_at", ""),
            target_store=latest.get("target_store", ""),
            snapshot=latest.get("snapshot", {}),
            report=latest.get("report", {}),
            human_decision=latest.get("human_decision"),
            checkpoints=latest.get("checkpoints", []),
            created_at=latest.get("created_at", _now()),
            updated_at=latest.get("updated_at", _now()),
        )

    def list(self, limit: int = 30) -> List[Dict[str, Any]]:
        path = self.path
        if not path.exists():
            return []
        with self._lock:
            lines = path.read_text(encoding="utf-8").splitlines()
        latest: Dict[str, Dict[str, Any]] = {}
        for raw in lines:
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                continue
            latest[item["task_id"]] = item
        ordered = sorted(latest.values(), key=lambda x: x.get("updated_at", ""), reverse=True)
        return [
            {k: v for k, v in item.items() if k not in ("snapshot", "report")}
            for item in ordered[:limit]
        ]


class ReplenishmentWorkflow:
    """Five-stage replenishment workflow with an explicit HITL interrupt."""

    def __init__(self, store: Optional[CheckpointStore] = None, run_fn: Optional[Callable] = None) -> None:
        self.store = store or CheckpointStore()
        self.run_fn = run_fn

    def _checkpoint(self, state: WorkflowState, stage: str, status: str, **marks: Any) -> WorkflowState:
        state.stage = stage
        state.status = status
        state.updated_at = _now()
        state.checkpoints.append({"stage": stage, "status": status, "at": state.updated_at, **marks})
        self.store.append(state)
        counter(f"workflow.stage.{stage}")
        logger.info("workflow.checkpoint", task_id=state.task_id, stage=stage, status=status)
        return state

    def start(
        self,
        snapshot: Dict[str, Any],
        *,
        task_id: str,
        run_fn: Optional[Callable] = None,
    ) -> WorkflowState:
        """Execute snapshot lock -> fanout/merge -> synthesis -> human interrupt."""
        runner = run_fn or self.run_fn
        if runner is None:
            from harness.runner import run as default_runner

            runner = default_runner
        state = WorkflowState(
            task_id=task_id,
            status="running",
            stage="snapshot_locked",
            snapshot_at=snapshot.get("snapshot_at", ""),
            target_store=snapshot.get("target_store", ""),
            snapshot=dict(snapshot),
        )
        self._checkpoint(state, "snapshot_locked", "running")
        with timed("workflow.execute"):
            report = runner(snapshot)
        state.report = report
        if report.get("status") == "rejected":
            return self._checkpoint(state, "rejected", "rejected", reason=report.get("error"))
        self._checkpoint(state, "fanout_merged", "running")
        self._checkpoint(state, "synthesis_done", "running", result_status=report.get("status"))
        # Interrupt: state is durable, but no external write is permitted.
        return self.interrupt(state, report=report)

    def interrupt(self, state: WorkflowState, *, report: Optional[Dict[str, Any]] = None) -> WorkflowState:
        if report is not None:
            state.report = report
        if state.report.get("approval_gate", {}).get("external_write_enabled", False):
            raise InvalidTransitionError("审批闸门禁止外部写，无法进入人工确认节点")
        return self._checkpoint(state, "awaiting_approval", "awaiting_approval")

    def resume(
        self,
        task_id: str,
        decision: str,
        *,
        approver: str = "",
        note: str = "",
        orders: Optional[List[Dict[str, Any]]] = None,
    ) -> WorkflowState:
        """Resume an interrupted task after a human approves or rejects a draft."""
        state = self.store.get(task_id)
        if state is None:
            raise CheckpointNotFoundError(f"任务不存在: {task_id}")
        if state.stage != "awaiting_approval":
            raise InvalidTransitionError(
                f"当前阶段 {state.stage} 不可人工恢复，仅 awaiting_approval 允许 resume"
            )
        if decision not in {"approved", "rejected"}:
            raise InvalidTransitionError("decision 必须为 approved 或 rejected")
        state.human_decision = {
            "decision": decision,
            "approver": approver,
            "note": note,
            "orders": orders or [],
            "at": _now(),
        }
        return self._checkpoint(state, decision, decision, approver=approver)

    def record_plan(self, task_id: str, snapshot: Dict[str, Any], report: Dict[str, Any]) -> WorkflowState:
        """Persist a checkpoint for a plan already executed by the workbench."""
        existing = self.store.get(task_id)
        if existing is not None and existing.stage in {"approved", "rejected", "awaiting_approval"}:
            return existing
        state = WorkflowState(
            task_id=task_id,
            status="running",
            stage="snapshot_locked",
            snapshot_at=snapshot.get("snapshot_at", ""),
            target_store=snapshot.get("target_store", ""),
            snapshot=dict(snapshot),
            report=report,
        )
        self._checkpoint(state, "snapshot_locked", "running")
        if report.get("status") == "rejected":
            return self._checkpoint(state, "rejected", "rejected", reason=report.get("error"))
        self._checkpoint(state, "fanout_merged", "running")
        self._checkpoint(state, "synthesis_done", "running", result_status=report.get("status"))
        return self.interrupt(state, report=report)

    def record_decision(
        self,
        task_id: str,
        decision: str,
        *,
        approver: str = "",
        note: str = "",
        orders: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[WorkflowState]:
        """Best-effort checkpoint update for a human decision made in workbench."""
        state = self.store.get(task_id)
        if state is None:
            return None
        if state.stage == "awaiting_approval":
            return self.resume(task_id, decision, approver=approver, note=note, orders=orders)
        state.human_decision = {
            "decision": decision, "approver": approver, "note": note,
            "orders": orders or [], "at": _now(),
        }
        return self._checkpoint(state, decision, decision, approver=approver)
