# 系统架构（v2.0 分层重构版）

## 1. 总体结构

```mermaid
flowchart TD
    T[补货任务：门店 + SKU + 快照时间] --> C[core/config 统一配置与契约校验]
    C --> W[core/workflow 状态机与检查点]
    W --> A1[A1 销售速度测算]
    W --> A2[A2 本店库存核查]
    W --> A3[A3 在途货追踪]
    W --> A4[A4 邻店可调匹配]
    A1 --> M[汇合与一致性检查]
    A2 --> M
    A3 --> M
    A4 --> M
    M --> F{任一路失败或快照不一致?}
    F -- 是 --> H[降级：人工决策]
    F -- 否 --> A5[A5 补货建议草稿]
    A5 --> I[interrupt：awaiting_approval 持久化检查点]
    I --> R[店长与区域经理确认]
    R --> G[人工执行调拨或补货]
    C --> O[core/observability 结构化日志与指标]
    W --> O
    A1 --> O
    A2 --> O
    A3 --> O
    A4 --> O
    A5 --> O
```

## 2. 分层目录

```text
.
├── core/                       # 与业务无关的运行底座（仅 Python 标准库）
│   ├── config.py               # 环境变量 + .env 配置，类型校验与生产告警
│   ├── models.py               # Delegation / AgentResult 统一契约
│   ├── snapshot.py             # 统一快照校验
│   ├── errors.py               # 领域异常与稳定错误码
│   ├── observability.py        # structlog 风格 JSON 日志、contextvars 关联 ID、指标
│   ├── registry.py             # Agent/Skill 能力描述符与发现机制
│   └── workflow.py             # 有状态工作流、JSONL 检查点、HITL interrupt/resume
├── agents/                     # 5 个子 Agent（A1-A5，成员分工）
├── skills/                     # 8 个项目 Skill + 1 个策略分析 Skill
│   ├── catalog.py              # 声明式 Skill 目录（不改成员源码）
│   └── inventory_policy_analyzer/  # ABC/XYZ、安全库存、ROP、EOQ 策略分析
├── orchestrator/runner.py      # 委托构建、扇出、汇合、审计接入
├── harness/                    # 契约守卫、知识证据注入、人工确认闸门、评估集
├── kb/                         # 中文二元 BM25 知识库（SQLite）
├── server/                     # FastAPI 应用层
│   ├── app.py                  # 组合根：中间件、路由装配、静态挂载
│   ├── middleware.py           # 请求关联 ID、结构化访问日志、领域错误处理
│   ├── auth.py                 # 演示鉴权、加盐哈希、密保找回、锁定策略
│   ├── workbench.py            # 业务工作台持久化
│   └── api/                    # 按领域拆分的路由
│       ├── schemas.py          # Pydantic 请求模型
│       ├── deps.py             # 依赖注入
│       ├── routes_auth.py
│       ├── routes_system.py
│       ├── routes_harness.py
│       └── routes_workbench.py
├── data/                       # 示例快照、工作台数据库、工作流检查点
├── docs/                       # 架构、团队计划、提交归属、开源借鉴清单
└── tests/                      # 46 项业务测试 + 12 项框架测试
```

## 3. 编排策略（保持 R1–R8 治理红线）

- **并行扇出**：A1–A4 互不依赖，`fanout_orchestrator` 使用线程池并行调度，异常结果保留 `task_id` 与 `snapshot_at`。
- **统一快照**：所有输入共享 `snapshot_at`，`snapshot_contract_validator` 拦截不一致与 `auto_write_external=true`。
- **显式降级**：`failed`、`needs_review`、缺失结果与快照不一致一律降级为「人工决策」，输出 `needs_review_agents` 与 `degraded_reasons`，禁止静默补零。
- **单一人工出口**：系统只产出草稿；`core/workflow.py` 的 `interrupt/resume` 与 `harness` 审批闸门共同保证未经人工确认不得外部写。

## 4. 有状态工作流与人工介入

`ReplenishmentWorkflow` 参考 LangGraph 的状态机与持久化检查点思想：

1. `snapshot_locked`：锁定快照与任务 ID；
2. `fanout_merged`：四路并行完成并汇合；
3. `synthesis_done`：A5 生成建议草稿或降级结论；
4. `awaiting_approval`（`interrupt`）：写入 `data/workflow_checkpoints.jsonl`，**暂停执行，不触发任何外部写**；
5. `approved` / `rejected`（`resume`）：人工确认或驳回后恢复，记录审批人、备注与正式单据。

检查点只追加写入、线程安全，支持按 `task_id` 回放完整阶段历史；`/api/workflow` 与 `/api/workflow/{task_id}` 提供查询。

## 5. 可观测性

- `core/observability.py` 使用 `contextvars` 绑定 `request_id / task_id / agent_id`，输出单行 JSON 到 `logs/app.jsonl`（可通过 `APP_LOG_PATH` 配置）。
- `RequestContextMiddleware` 为每个 HTTP 请求生成或透传 `X-Request-ID`，记录结构化访问日志与耗时，并计数 `http.<method>.<status>`。
- `/api/metrics` 暴露进程uptime、计数器与请求耗时（avg / p95 / max）；`/api/registry` 暴露 Agent/Skill 能力、权限与负责人；`/api/version` 暴露生效配置。

## 6. 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `ENVIRONMENT` | `development` | development / testing / production |
| `SESSION_TTL_HOURS` | `12` | 登录会话有效期 |
| `MAX_FAILED_LOGINS` | `5` | 连续错误锁定阈值 |
| `LOCKOUT_SECONDS` | `30` | 锁定时长 |
| `FANOUT_MAX_WORKERS` | `4` | 并行扇出线程数 |
| `AUDIT_PATH` | `logs/audit.jsonl` | 业务审计日志路径（可设 `None` 禁用） |
| `APP_LOG_PATH` | `logs/app.jsonl` | 结构化运行日志路径 |
| `LOG_LEVEL` | `INFO` | DEBUG / INFO / WARNING / ERROR |
| `LOG_TO_STDOUT` | `false` | 是否同时输出到标准输出 |
| `CORS_ORIGINS` | 空 | 逗号分隔的允许来源 |
| `CHECKPOINT_PATH` | `data/workflow_checkpoints.jsonl` | 工作流检查点路径 |

## 7. 统一 Agent 输出契约

```json
{
  "agent_id": "A1",
  "task_id": "replenish-0001",
  "snapshot_at": "2026-12-24T09:00:00+08:00",
  "status": "success | needs_review | failed",
  "result": {},
  "evidence_refs": [],
  "rules_hit": [],
  "failure_reason": null
}
```

## 8. 评估集

- 断货场景：近 7 天销量高、现货低、在途晚、邻店有货。
- 压库存场景：销量下滑、现货高、在途多、邻店也富余。
- 促销异常场景：某天销量突增，验证促销日剔除规则。
- 部分失败场景：随机隐藏一路数据，验证系统输出「人工决策」而非硬算。
- 快照不一致场景：故意混入不同日期数据，验证拒绝汇合。
- 策略分析场景：ABC/XYZ、安全库存、ROP、EOQ 与非法销量拦截。

## 9. 开源借鉴与致谢

详见 [docs/OPEN_SOURCE_REFERENCES.md](OPEN_SOURCE_REFERENCES.md)：本项目借鉴了 FastAPI 官方模板、LangGraph、CrewAI、Haystack、structlog 与开源库存优化项目的架构思想，全部以 Python 标准库重写，未复制第三方源码。
