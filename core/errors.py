"""Typed domain exceptions with stable API error contracts."""

from __future__ import annotations

from typing import Any, Dict, Optional


class FrameworkError(Exception):
    code = "FRAMEWORK_ERROR"
    default_status = 400

    def __init__(
        self,
        message: str,
        *,
        detail: Optional[Any] = None,
        status_code: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail
        self.status_code = status_code or self.default_status

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"error": self.code, "message": self.message}
        if self.detail is not None:
            payload["detail"] = self.detail
        return payload


class ContractViolationError(FrameworkError):
    code = "CONTRACT_VIOLATION"


class SnapshotMismatchError(ContractViolationError):
    code = "SNAPSHOT_MISMATCH"


class AgentExecutionError(FrameworkError):
    code = "AGENT_EXECUTION_ERROR"


class ApprovalRequiredError(FrameworkError):
    code = "APPROVAL_REQUIRED"
    default_status = 409


class CheckpointNotFoundError(FrameworkError):
    code = "CHECKPOINT_NOT_FOUND"
    default_status = 404


class InvalidTransitionError(FrameworkError):
    code = "INVALID_TRANSITION"
    default_status = 409
