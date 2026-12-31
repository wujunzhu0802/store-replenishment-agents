---
name: replenishment-draft-composer
owner: 成员 D（张诗卉）
description: 为补货建议草稿 Agent 提供四路结果汇合、三选一建议生成、证据引用与失败降级输出能力。
input: 分诊结果
output: 补货调拨草稿
---

# replenishment-draft-composer

## 作用
为 A5 汇合 A1-A4 结果，输出「本店补货 / 邻店调拨 / 不动作」草稿、调拨来源分配、证据引用与人工确认标记。

## 计算口径
- 现货仅取 A2；按期在途仅取 A3 的 `on_time_qty`；延迟在途不计入可用量。
- 目标需求取 A1 的 `target_demand`，邻店可调取 A4 的 `total_transferable`。
- 邻店可调不足时，在建议中列明仍需本店补货的数量。

## 失败行为
任一路失败、快照不一致或上游为 `needs_review` 时，只输出「人工决策」，不硬算。
