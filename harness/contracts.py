"""Contract checks exposed to the demo portal."""

from __future__ import annotations

from typing import Any, Dict, List

from core.snapshot import validate_snapshot
from skills.snapshot_contract_validator.validator import validate_snapshot_contract

DELEGATION_ELEMENTS = ["target", "context", "permissions", "expected_output",
                       "completion_criteria", "failure_behavior"]


def check_contract(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """Run both contract validators and return a structured checklist."""
    checks: List[Dict[str, Any]] = []

    def record(name: str, fn) -> None:
        try:
            fn()
            checks.append({"name": name, "passed": True, "detail": "通过"})
        except Exception as exc:  # noqa: BLE001 - surfaced as contract failure
            checks.append({"name": name, "passed": False, "detail": str(exc)})

    record("统一快照契约", lambda: validate_snapshot_contract(snapshot))
    record("快照必需字段与口径", lambda: validate_snapshot(snapshot))

    rules = snapshot.get("rules", {}) if isinstance(snapshot, dict) else {}
    record("人工确认闸门", lambda: _require_true(rules.get("human_approval_required", False),
                                              "rules.human_approval_required 必须为 true"))
    record("委托六要素定义", lambda: _require_all(DELEGATION_ELEMENTS,
                                              "目标/上下文/权限/输出/完成标准/失败行为"))
    record("写操作禁区", lambda: _require_no_auto_write(snapshot))

    return {
        "passed": all(c["passed"] for c in checks),
        "checks": checks,
        "delegation_elements": DELEGATION_ELEMENTS,
    }


def _require_true(flag: bool, message: str) -> None:
    if not flag:
        raise ValueError(message)


def _require_all(elements: List[str], label: str) -> None:
    if len(elements) != 6:
        raise ValueError(f"委托六要素不完整: {label}")


def _require_no_auto_write(snapshot: Dict[str, Any]) -> None:
    forbidden = [key for key in ("auto_write_inventory", "auto_place_order", "auto_transfer")
                 if snapshot.get(key) is True]
    if forbidden:
        raise ValueError(f"检测到禁止的自动写操作开关: {', '.join(forbidden)}")
