"""CLI entry point for the replenishment multi-agent system."""

import argparse
import json
from pathlib import Path

from core.snapshot import load_snapshot
from orchestrator import runner


def main() -> None:
    parser = argparse.ArgumentParser(description="门店补货与库存调拨多智能体系统")
    parser.add_argument(
        "--snapshot",
        default="data/sample_snapshot.json",
        help="Path to snapshot JSON file",
    )
    parser.add_argument(
        "--audit-log",
        default="logs/audit.jsonl",
        help="Path to audit JSONL file",
    )
    args = parser.parse_args()

    snapshot = load_snapshot(args.snapshot)
    report = runner.run(snapshot, audit_path=args.audit_log)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
