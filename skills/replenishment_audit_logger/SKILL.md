---
name: replenishment-audit-logger
owner: 组长（吴君竹）
description: 按路记录数据来源、快照时间、计算输入、建议结论与人工改判，支持全程追溯。
input: 执行轨迹
output: 审计记录
---

# replenishment-audit-logger

## 作用
以 JSONL 追加方式记录每个 Agent 的输入摘要、输出、证据引用、命中规则、失败原因和人工改判，便于事后倒查。

## 调用方式
- `AuditLogger(path="logs/audit.jsonl")` 初始化；`path=None` 时仅内存记录，适合测试。
- `log(agent_result)` 记录单次 Agent 执行；`log_human_override(task_id, decision, approver)` 记录人工改判。
- `read_records(task_id=None, agent_id=None)` 按任务或 Agent 倒查审计记录；有文件路径时从磁盘 JSONL 回放。
- 写入加线程锁，保证并行扇出场景下 JSONL 每行完整、不交错。
