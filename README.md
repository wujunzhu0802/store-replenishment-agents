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
| 组长 | 销售速度测算 Agent | 按近 7 天销量算日均速度和趋势，识别卖爆或滞销 | `sales-velocity-estimator` |
| 成员 A | 本店库存核查 Agent | 核对货架与后仓可用量，区分现货与在途 | `stock-onhand-checker` |
| 成员 B | 在途货追踪 Agent | 追踪采购在途、预计到货和延迟风险 | `inbound-transit-tracker` |
| 成员 C | 邻店可调匹配 Agent | 查周边门店富余库存，筛选可跨店调拨 SKU | `neighbor-transfer-matcher` |
| 成员 D | 补货建议草稿 Agent | 汇总四路结果，给出「本店补货 / 邻店调拨 / 不动作」草稿 | `replenishment-draft-composer` |

组长另外负责 3 个底座 Skill：`fanout-orchestrator`、`snapshot-contract-validator`、`replenishment-audit-logger`。

详细设计见 [团队与 Skill 设计](docs/TEAM_PLAN.md)、[系统架构](docs/ARCHITECTURE.md) 和 [示例数据](data/sample_snapshot.json)。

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

演示站包含 7 个页面：项目总览、交互演示（6 个预设场景 + 可编辑快照 JSON）、知识库检索（中文二元 BM25）、Harness 与评估（6 场景断言）、团队分工、开发提示词预览与下载、案例库 50 个项目目录。

- 系统开发提示词：[docs/DEVELOPMENT_PROMPT.md](docs/DEVELOPMENT_PROMPT.md)，Word 版：[docs/门店补货与库存调拨_系统开发提示词.docx](docs/门店补货与库存调拨_系统开发提示词.docx)
- 知识库文档位于 `kb/documents/`，启动时自动构建 `kb/kb.sqlite3` 索引。
- Harness 层位于 `harness/`，提供契约守卫、知识证据注入、人工确认闸门与评估集。

## 本地运行（命令行）

```bash
python -m unittest discover -s tests -v
python main.py --snapshot data/sample_snapshot.json
```

运行结果包含每个 SKU 的 Agent 结果、汇合判定与审计摘要；审计日志默认追加到 `logs/audit.jsonl`。

## 仓库状态

已按成员顺序分 5 次提交完成全部实现：

- [x] 组长：编排底座 3 个 Skill + A1 销售速度测算 Agent 与 Skill
- [x] 成员 A：本店库存核查 Agent 与 Skill
- [x] 成员 B：在途货追踪 Agent 与 Skill
- [x] 成员 C：邻店可调匹配 Agent 与 Skill
- [x] 成员 D：补货建议草稿 Agent 与 Skill
