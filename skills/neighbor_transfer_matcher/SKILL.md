---
name: neighbor-transfer-matcher
owner: 成员 C（雷施佳）
description: 为邻店可调匹配 Agent 提供周边门店富余库存筛选、调拨规则校验与可调清单生成能力。
input: 邻店快照 + 规则
output: 可调清单
---

# neighbor-transfer-matcher

## 作用
为 A4 按 SKU 筛选周边门店富余库存，按可调数量降序输出候选门店，并列出排除原因。

## 失败行为
邻店快照缺失或不可达时返回 `status=needs_review` 与「未查到」，不默认无可调库存。
