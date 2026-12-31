---
name: sales-velocity-estimator
owner: 组长（吴君竹）
description: 为销售速度测算 Agent 提供 7 日销量统计、促销日剔除、趋势识别与缺口估算能力。
input: 销售流水
output: 速度指标与趋势
---

# sales-velocity-estimator

## 作用
为 A1 提供确定性计算能力：统计近 7 日有效销量、日均速度、趋势、突增/滞销标记及安全库存与目标库存需求。

## 输入格式
- 无日期数组：`[12, 15, 14, 18, 20, 25, 22]`
- 日期级数组：`[{"date": "2026-12-20", "qty": 25}, ...]`，可按 `promotion_dates` 剔除促销日

## 失败行为
有效天数不足 3 天时返回 `status=needs_review`，不估算需求。
