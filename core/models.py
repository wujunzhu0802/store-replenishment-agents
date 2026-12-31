"""Shared data structures for the multi-agent replenishment system."""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

VALID_AGENT_STATUSES = {"success", "needs_review", "failed"}


@dataclass
class Delegation:
    """Six-element delegation contract required by the orchestrator."""

    target: str
    context: Dict[str, Any]
    permissions: Dict[str, Any]
    expected_output: str
    completion_criteria: List[str]
    failure_behavior: str
    task_id: str = ""
    snapshot_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResult:
    """Unified output contract for every sub-agent."""

    agent_id: str
    task_id: str
    snapshot_at: str
    status: str
    result: Dict[str, Any] = field(default_factory=dict)
    evidence_refs: List[str] = field(default_factory=list)
    rules_hit: List[str] = field(default_factory=list)
    failure_reason: Optional[str] = None
    delegation: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        if self.status not in VALID_AGENT_STATUSES:
            raise ValueError(f"invalid agent status: {self.status}")

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
