"""Skill: snapshot-contract-validator (owner: team lead)."""

from typing import Any, Dict, List

from core.models import Delegation
from core.snapshot import validate_snapshot

REQUIRED_DELEGATION_FIELDS = [
    "target",
    "context",
    "permissions",
    "expected_output",
    "completion_criteria",
    "failure_behavior",
]


class ValidationError(ValueError):
    """Raised when a snapshot or delegation violates the contract."""


def validate_delegation(delegation: Delegation) -> Dict[str, Any]:
    """Check the six mandatory delegation elements and snapshot consistency."""
    data = delegation.to_dict()
    errors: List[str] = []

    for field_name in REQUIRED_DELEGATION_FIELDS:
        value = data.get(field_name)
        if value is None or value == "" or value == [] or value == {}:
            errors.append(f"missing delegation field: {field_name}")

    if not delegation.task_id:
        errors.append("missing task_id")
    if not delegation.snapshot_at:
        errors.append("missing snapshot_at")
    if delegation.snapshot_at and delegation.context.get("snapshot_at") != delegation.snapshot_at:
        errors.append("delegation snapshot_at does not match context snapshot_at")

    permissions = data.get("permissions")
    if permissions is not None:
        if not isinstance(permissions, dict):
            errors.append("permissions must be a dict")
        else:
            if permissions.get("auto_write_external") is True:
                errors.append("forbidden auto_write_external=true in delegation permissions")
            for key in ("read", "write"):
                if key in permissions and not isinstance(permissions[key], list):
                    errors.append(f"permissions.{key} must be a list")
    if "completion_criteria" in data and not isinstance(data["completion_criteria"], list):
        errors.append("completion_criteria must be a list")

    if errors:
        raise ValidationError("; ".join(errors))

    return {"valid": True, "fields": REQUIRED_DELEGATION_FIELDS, "external_write_blocked": True}


def validate_snapshot_contract(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Validate the shared snapshot and report key metadata."""
    try:
        validate_snapshot(snapshot)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return {
        "valid": True,
        "snapshot_at": snapshot["snapshot_at"],
        "target_store": snapshot["target_store"],
        "sku_count": len(snapshot["sku_list"]),
    }
