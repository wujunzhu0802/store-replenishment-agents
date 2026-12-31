"""Snapshot loading and invariant checks."""

import json
from pathlib import Path
from typing import Any, Dict


def load_snapshot(path: str) -> Dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def validate_snapshot(snapshot: Dict[str, Any]) -> None:
    """Validate fields that every agent relies on.

    A source block may carry its own ``snapshot_at``. If present, it must match
    the root snapshot time; otherwise it inherits the root time.
    """
    required = ["snapshot_at", "target_store", "sku_list", "rules"]
    missing = [key for key in required if key not in snapshot]
    if missing:
        raise ValueError(f"snapshot missing required fields: {', '.join(missing)}")

    snapshot_at = snapshot["snapshot_at"]
    if not isinstance(snapshot_at, str) or not snapshot_at.strip():
        raise ValueError("snapshot_at must be a non-empty string")

    sku_list = snapshot["sku_list"]
    if not isinstance(sku_list, list) or not sku_list:
        raise ValueError("sku_list must be a non-empty list")

    rules = snapshot["rules"]
    if not isinstance(rules, dict):
        raise ValueError("rules must be a dict")
    for key in ["safety_days", "target_days"]:
        if key not in rules or not isinstance(rules[key], (int, float)) or rules[key] <= 0:
            raise ValueError(f"rules.{key} must be a positive number")

    source_keys = ["sales_7d", "onhand_stock", "inbound_transit", "neighbor_stock"]
    for key in source_keys:
        block = snapshot.get(key)
        if isinstance(block, dict) and "snapshot_at" in block:
            if block["snapshot_at"] != snapshot_at:
                raise ValueError(
                    f"snapshot time mismatch in {key}: "
                    f"{block['snapshot_at']} != {snapshot_at}"
                )
