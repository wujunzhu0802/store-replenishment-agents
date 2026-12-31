---
name: inbound-transit-tracker
owner: 成员 B（王星童）
description: 为在途货追踪 Agent 提供在途单归集、预计到货日推算与延迟风险标记能力。
input: 在途数据
output: 在途清单与风险
---

# inbound-transit-tracker

## 作用
为 A3 提供确定性在途核算：汇总在途数量、按期/延迟数量、最早到货日，并标记延迟风险。

## 边界
在途货永远单独列示，`included_in_onhand=False`，不并入 A2 的现货可用量。

## 失败行为
- 在途字段缺失（None）时返回 `status=needs_review`，标「待采集」，不默认无在途。
- 空数组 `[]` 代表已确认无在途货，返回 `status=success` 且数量为 0。
