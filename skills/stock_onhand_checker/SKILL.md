---
name: stock-onhand-checker
owner: 成员 A（季茹意）
description: 为本店库存核查 Agent 提供货架与后仓库存合并、现货可用量计算及过期数据检测能力。
input: 库存快照
output: 可用量与盘点提示
---

# stock-onhand-checker

## 作用
为 A2 提供确定性现货计算：合并货架与后仓数量，明确排除在途库存，识别过期或时间不一致数据并标记「需盘点」。

## 失败行为
- 库存记录缺失时返回 `status=failed`。
- 字段非法、快照时间不一致或数据过期时返回 `status=needs_review` 与 `count_required=True`。
