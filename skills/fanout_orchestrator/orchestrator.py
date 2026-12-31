"""Skill: fanout-orchestrator (owner: team lead)."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, Iterable, List, Tuple

from core.models import AgentResult


def fanout(
    tasks: Iterable[Tuple[str, Callable[[], AgentResult]]],
    max_workers: int = 4,
) -> List[AgentResult]:
    """Run independent agent callables in parallel and preserve failures."""
    task_list = list(tasks)
    results: List[AgentResult] = []
    if not task_list:
        return results

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(fn): agent_id for agent_id, fn in task_list}
        for future in as_completed(futures):
            agent_id = futures[future]
            try:
                results.append(future.result())
            except Exception as exc:  # noqa: BLE001 - surface any agent failure explicitly
                results.append(
                    AgentResult(
                        agent_id=agent_id,
                        task_id="",
                        snapshot_at="",
                        status="failed",
                        failure_reason=f"{type(exc).__name__}: {exc}",
                    )
                )

    return sorted(results, key=lambda item: item.agent_id)


def merge(
    results: List[AgentResult],
    expected_agent_ids: List[str],
    snapshot_at: str,
) -> Dict[str, Any]:
    """Merge fan-out results without silently treating a failure as zero."""
    by_id = {item.agent_id: item for item in results}
    reasons: List[str] = []

    for agent_id in expected_agent_ids:
        item = by_id.get(agent_id)
        if item is None:
            reasons.append(f"missing agent result: {agent_id}")
        elif item.status == "failed":
            reasons.append(f"{agent_id} failed: {item.failure_reason}")
        elif item.snapshot_at != snapshot_at:
            reasons.append(
                f"{agent_id} snapshot mismatch: {item.snapshot_at} != {snapshot_at}"
            )

    if reasons:
        return {
            "status": "degraded",
            "ready_for_draft": False,
            "degraded_reasons": reasons,
            "action": "人工决策",
        }
    return {
        "status": "ready",
        "ready_for_draft": True,
        "degraded_reasons": [],
        "action": None,
    }
