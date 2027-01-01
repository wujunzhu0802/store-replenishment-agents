# 门店补货与库存调拨多智能体系统

> **一句话功能描述：** 面向连锁门店的补货与库存调拨多智能体系统，并行测算销售速度、现有库存、在途货和邻店可调货，汇合生成经人工确认的补货调拨建议。

## 为什么选这个题

- **适合普通团队**：业务场景是日常零售补货，不需要医疗、法律、金融或工业专业背景。
- **数据好造**：几张 CSV 或 JSON 表就能模拟销售流水、库存、在途货和邻店库存。
- **分工清晰**：5 个人正好对应 5 个子 Agent，每人都有独立输入、输出和验收标准。
- **容易演示**：输入一个门店和 SKU，就能看到四路并行测算、部分失败降级、最终建议草稿。
- **难度适中**：原题难度 2（入门偏进阶），并行扇出 + 汇合规则能体现多智能体协作，但不会陷入复杂领域知识。

## 5 人团队分工

| 成员 | 子 Agent | 主要职责 | 专属 Skill |
|---|---|---|---|
| 组长：吴君竹 | 销售速度测算 Agent | 按近 7 天销量算日均速度和趋势，识别卖爆或滞销 | `sales-velocity-estimator` |
| 成员 A：季茹意 | 本店库存核查 Agent | 核对货架与后仓可用量，区分现货与在途 | `stock-onhand-checker` |
| 成员 B：王星童 | 在途货追踪 Agent | 追踪采购在途、预计到货和延迟风险 | `inbound-transit-tracker` |
| 成员 C：雷施佳 | 邻店可调匹配 Agent | 查周边门店富余库存，筛选可跨店调拨 SKU | `neighbor-transfer-matcher` |
| 成员 D：张诗卉 | 补货建议草稿 Agent | 汇总四路结果，给出「本店补货 / 邻店调拨 / 不动作」草稿 | `replenishment-draft-composer` |

组长另外负责 3 个底座 Skill：`fanout-orchestrator`、`snapshot-contract-validator`、`replenishment-audit-logger`；v2.0 新增策略分析 Skill `inventory-policy-analyzer`（ABC/XYZ、安全库存、ROP、EOQ），共 9 个 Skill。

详细设计见 [团队与 Skill 设计](docs/TEAM_PLAN.md)、[系统架构 v2.0](docs/ARCHITECTURE.md)、[开源借鉴清单](docs/OPEN_SOURCE_REFERENCES.md) 和 [示例数据](data/sample_snapshot.json)。

## 核心治理规则

1. 四路必须使用**同一时间快照**，不允许混用不同日期的数据。
2. 任何一路失败或数据缺失，都显式标注，**不默认够用、不静默当零**；降级为人工决策。
3. 现货与在途分开计算，避免把在途货当成现货。
4. 系统只输出「调拨单草稿」，**不直接改库存、不自动下采购单**；需店长和区域经理确认。

## 可演示 MVP（FastAPI + Harness 工程 + 知识库系统）

核心五路 Agent 仅依赖 Python 3 标准库；演示站与知识库使用 FastAPI + Uvicorn + SQLite：

```bash
pip install -r requirements.txt
PORT=8000 uvicorn server.app:app --host 0.0.0.0 --port $PORT
# 浏览器打开 http://127.0.0.1:8000
```

网页端是**可直接使用的门店补货业务工作台**（不是项目汇报页），包含 5 个业务模块：

| 模块 | 用途 |
|---|---|
| 补货测算 | 录入需求门店、快照时间、补货规则、逐 SKU 近 7 日销量（可标记促销日）、货架/后仓现货、采购在途单、邻店可调库存；生成调拨/补货建议及四路测算依据，支持 JSON 高级编辑 |
| 单据审批 | 对待确认草稿逐 SKU 调整数量、指定审批人并确认，生成正式调拨单（TR）与补货单（PO）；支持驳回、CSV 导出与打印 |
| 任务历史 | 持久化历次测算任务，可查看结果或载入输入快照继续编辑 |
| 基础数据 | 维护门店档案与 SKU 档案（含是否允许跨店调拨） |
| 业务规则 | 检索补货口径、调拨约束与人工确认规则（中文二元 BM25 知识库） |

业务数据保存在 `data/workbench.sqlite3`（首次启动自动初始化门店、SKU 与示例数据）。Harness 契约守卫、知识库证据注入与评估接口仍保留在 `/api/mvp/run`、`/api/harness/*`、`/api/kb/*`。

- 系统开发提示词：[docs/DEVELOPMENT_PROMPT.md](docs/DEVELOPMENT_PROMPT.md)，Word 版：[docs/门店补货与库存调拨_系统开发提示词.docx](docs/门店补货与库存调拨_系统开发提示词.docx)
- 知识库文档位于 `kb/documents/`，启动时自动构建 `kb/kb.sqlite3` 索引。
- Harness 层位于 `harness/`，提供契约守卫、知识证据注入、人工确认闸门与评估集。

## 本地运行（命令行）

```bash
python -m unittest discover -s tests -v
python -c "from harness.evaluation import evaluate; print(evaluate())"
python main.py --snapshot data/sample_snapshot.json
```

实测（2027-01-01）：单元测试 **58 通过 / 0 失败 / 0 跳过**（46 项业务 + 12 项框架）；评估集 **6 通过 / 0 失败**。

运行结果包含每个 SKU 的 Agent 结果、汇合判定、逐路执行耗时 `execution_trace` 与审计摘要；审计日志默认追加到 `logs/audit.jsonl`，支持按 `task_id` / `agent_id` 倒查。

## v2.0 分层框架（重构升级）

在保持五路 Agent 契约与 R1–R8 治理红线不变的前提下，重新梳理为四层：

- `core/`：环境配置（`config.py`）、领域异常（`errors.py`）、结构化日志与指标（`observability.py`）、Agent/Skill 能力注册表（`registry.py`）、状态机与人工确认检查点（`workflow.py`）；仅用 Python 标准库。
- `server/api/`：按领域拆分 `routes_auth / routes_system / routes_harness / routes_workbench`；`server/middleware.py` 提供 `X-Request-ID` 关联、结构化访问日志与错误响应；`server/app.py` 退化为组合根。
- `skills/inventory_policy_analyzer/`：新增可选策略分析，在「补货测算」勾选「库存策略分析」或调用 `POST /api/analysis/inventory-policy`，输出 ABC/XYZ、安全库存、ROP、EOQ；非法销量与参数一律 `needs_review`，绝不静默补零。
- 前端新增「6 系统监控」页，展示注册表、版本配置、请求耗时指标与工作流检查点。

新增可观测接口：`/api/version`、`/api/registry`、`/api/metrics`、`/api/workflow`、`/api/workflow/{task_id}`、`/api/analysis/inventory-policy`。环境变量配置见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)，开源项目借鉴与许可证说明见 [docs/OPEN_SOURCE_REFERENCES.md](docs/OPEN_SOURCE_REFERENCES.md)。

线上演示已同步至 v2.0：`https://store-replenishment-mvp.app.workbuddy.host/?sharecode=IC3WVLXQ6J`（部署启动命令固定 `--port 8000`，沙盒不展开 `$PORT`；`/api/version` 返回 `2.0.0`）。

会话稳定性（v2.0.1）：托管预览代理会把 `Authorization` 头改写为平台令牌，因此演示会话同时以 `HttpOnly Cookie` 与 query 令牌兜底，后端按顺序校验全部候选令牌；会话持久化到 `data/auth_sessions.json`（原子写、跨进程共享、重启保留），`/api/auth/session-info` 可用于诊断令牌来源。

## 仓库状态与提交归属（按实说明）

主线功能按成员负责顺序分 5 次提交落地，但**这 5 次提交均由组长账号 `wujunzhu0802` 统一推送，其他成员暂无本人账号提交记录**；成员姓名与负责模块对应关系见 [docs/COMMIT_OWNERS.md](docs/COMMIT_OWNERS.md)。考核前请各成员以本人账号提交自己模块的测试或文档改进，并准备现场讲解、修改所负责 Agent。

- [x] 组长（吴君竹，9f71e44）：编排底座 3 个 Skill + A1 销售速度测算 Agent 与 Skill + 工作台；迭代 81a8a42（契约与汇合守卫）、bbe14c0（A1 输入校验与审计并发安全）、ab18555（执行追踪与重复 SKU 守卫）、6a13d75（v2.0 分层框架重构与开源借鉴）
- [x] A2 本店库存核查 Agent 与 Skill（3c982b6，季茹意负责，组长代提交）
- [x] A3 在途货追踪 Agent 与 Skill（78d55e6，王星童负责，组长代提交）
- [x] A4 邻店可调匹配 Agent 与 Skill（52a03cb，雷施佳负责，组长代提交）
- [x] A5 补货建议草稿 Agent 与 Skill（012cc4e，张诗卉负责，组长代提交）
