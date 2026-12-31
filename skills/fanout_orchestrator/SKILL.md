---
name: fanout-orchestrator
owner: 组长（吴君竹）
description: 并行扇出四路容量测算并按同一时间快照汇合，处理部分失败与人工降级，输出执行计划与汇合结果。
input: 补货任务与已注册 Agent 清单
output: 执行计划与汇合结果
---

# fanout-orchestrator

## 作用
并行调度 A1-A4 四路测算，按统一快照时间汇合；任何一路失败、`needs_review`、缺失或快照不一致时显式降级为「人工决策」，不静默补零。

## 调用方式
- `fanout(tasks, max_workers=4, task_id="", snapshot_at="", timings=None)`：并发执行独立 Agent，捕获异常并转为 `status=failed` 的 `AgentResult`；异常结果保留 `task_id` 与 `snapshot_at` 便于审计追溯，`timings` 记录各路耗时（毫秒）。
- `merge(results, expected_agent_ids, snapshot_at)`：检查完整性、失败态、`needs_review` 态与快照一致性，输出 `needs_review_agents` 与 `degraded_reasons`。

## 失败行为
返回 `ready_for_draft=False` 与 `degraded_reasons`，禁止继续生成自动补货建议。
