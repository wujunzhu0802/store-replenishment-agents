"""Declarative catalog of all project Skills (8 existing + inventory policy analyzer).

Keeping registration in one place avoids touching member-owned Skill code while
still exposing capability/permission metadata through the component registry.
"""

from __future__ import annotations

from core.registry import skill
from skills.fanout_orchestrator.orchestrator import fanout
from skills.inbound_transit_tracker.tracker import track_transit
from skills.inventory_policy_analyzer.analyzer import analyze_inventory_policy
from skills.neighbor_transfer_matcher.matcher import match_transferable
from skills.replenishment_audit_logger.logger import AuditLogger
from skills.replenishment_draft_composer.composer import compose_draft
from skills.sales_velocity_estimator.estimator import estimate
from skills.snapshot_contract_validator.validator import validate_snapshot_contract
from skills.stock_onhand_checker.checker import check_onhand

__all__ = ["register_builtin_skills"]


@skill(
    "snapshot-contract-validator",
    version="1.2.0",
    description="校验委托契约六要素、auto_write_external 与统一快照一致性",
    owner="吴君竹",
    stage="foundation",
    inputs=["delegation", "snapshot"],
    outputs=["validation_result"],
    tags=["governance", "guard"],
    doc_path="skills/snapshot_contract_validator/SKILL.md",
)
def _snapshot_contract_validator(*args, **kwargs):
    return validate_snapshot_contract(*args, **kwargs)


@skill(
    "fanout-orchestrator",
    version="1.3.0",
    description="并行扇出 A1-A4 并汇合，显式降级 needs_review / failed / 快照不一致",
    owner="吴君竹",
    stage="foundation",
    inputs=["tasks", "expected_agent_ids", "snapshot_at"],
    outputs=["agent_results", "merge_decision"],
    tags=["orchestration", "parallel"],
    doc_path="skills/fanout_orchestrator/SKILL.md",
)
def _fanout_orchestrator(*args, **kwargs):
    return fanout(*args, **kwargs)


@skill(
    "replenishment-audit-logger",
    version="1.2.0",
    description="线程安全追加审计日志并支持按 task_id / agent_id 回放",
    owner="吴君竹",
    stage="foundation",
    inputs=["AgentResult"],
    outputs=["logs/audit.jsonl", "summary"],
    tags=["audit", "replay"],
    doc_path="skills/replenishment_audit_logger/SKILL.md",
)
def _replenishment_audit_logger(*args, **kwargs):
    return AuditLogger(*args, **kwargs)


@skill(
    "sales-velocity-estimator",
    version="1.2.0",
    description="近 7 日销量测算日均速度、趋势、突增与安全/目标需求，拦截非法销量与规则参数",
    owner="吴君竹",
    stage="fanout",
    inputs=["sales_7d", "promotion_dates", "rules"],
    outputs=["velocity_metrics", "needs_review"],
    tags=["A1", "forecast"],
    doc_path="skills/sales_velocity_estimator/SKILL.md",
)
def _sales_velocity_estimator(*args, **kwargs):
    return estimate(*args, **kwargs)


@skill(
    "stock-onhand-checker",
    version="1.0.0",
    description="核查货架与后仓现货可用量，区分现货与在途、标注过期库存",
    owner="季茹意",
    stage="fanout",
    inputs=["onhand_stock", "rules"],
    outputs=["onhand_card"],
    tags=["A2", "inventory"],
    doc_path="skills/stock_onhand_checker/SKILL.md",
)
def _stock_onhand_checker(*args, **kwargs):
    return check_onhand(*args, **kwargs)


@skill(
    "inbound-transit-tracker",
    version="1.0.0",
    description="追踪采购在途与预计到货日，标记延迟与缺失风险",
    owner="王星童",
    stage="fanout",
    inputs=["inbound_transit", "rules"],
    outputs=["transit_card"],
    tags=["A3", "transit"],
    doc_path="skills/inbound_transit_tracker/SKILL.md",
)
def _inbound_transit_tracker(*args, **kwargs):
    return track_transit(*args, **kwargs)


@skill(
    "neighbor-transfer-matcher",
    version="1.0.0",
    description="按调拨组与可跨店标记筛选邻店富余库存并排序",
    owner="雷施佳",
    stage="fanout",
    inputs=["neighbor_stock", "rules"],
    outputs=["transfer_candidates"],
    tags=["A4", "transfer"],
    doc_path="skills/neighbor_transfer_matcher/SKILL.md",
)
def _neighbor_transfer_matcher(*args, **kwargs):
    return match_transferable(*args, **kwargs)


@skill(
    "replenishment-draft-composer",
    version="1.0.0",
    description="汇总四路结果生成补货/调拨/人工决策草稿，禁止自动外部写",
    owner="张诗卉",
    stage="synthesize",
    inputs=["upstream_results", "degraded_reasons"],
    outputs=["draft"],
    tags=["A5", "draft"],
    doc_path="skills/replenishment_draft_composer/SKILL.md",
)
def _replenishment_draft_composer(*args, **kwargs):
    return compose_draft(*args, **kwargs)


@skill(
    "inventory-policy-analyzer",
    version="1.0.0",
    description="ABC/XYZ 分类、安全库存、再订货点 ROP 与经济订货量 EOQ 策略分析（纯标准库）",
    owner="架构组",
    stage="analysis",
    inputs=["snapshot", "policy_parameters"],
    outputs=["sku_policies", "summary"],
    tags=["inventory", "EOQ", "ROP", "ABC-XYZ"],
    doc_path="skills/inventory_policy_analyzer/SKILL.md",
)
def _inventory_policy_analyzer(*args, **kwargs):
    return analyze_inventory_policy(*args, **kwargs)


def register_builtin_skills() -> None:
    """Import side effect hook; decorators above execute on import."""
    return None
