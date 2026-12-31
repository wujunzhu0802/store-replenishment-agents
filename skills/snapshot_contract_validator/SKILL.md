---
name: snapshot-contract-validator
owner: 组长（吴君竹）
description: 校验快照时间、SKU 编码、单位口径及委托六要素，阻止不同时间快照混算。
input: 委托单与快照元数据
output: 校验结果
---

# snapshot-contract-validator

## 作用
在执行任何 Agent 前校验共享快照与委托契约，确保每份委托单都写全目标、上下文、权限、预期输出、完成标准和失败行为六项。

## 校验规则
- 快照必须包含 `snapshot_at`、`target_store`、`sku_list`、`rules`。
- 任何数据源自带的 `snapshot_at` 必须与根快照一致。
- 委托单必须包含六个必填要素，且 `snapshot_at` 与 `context.snapshot_at` 一致。
- `permissions.auto_write_external` 不得为 `true`；`permissions.read` / `permissions.write` / `completion_criteria` 类型必须为列表（治理红线：禁止 Agent 自动写外部系统）。

## 失败行为
抛出 `ValidationError`，编排底座终止该任务并记录审计日志。
