# 门店补货与库存调拨 · 系统开发提示词（MVP 版）

## 0. 使用说明

本提示词用于从零或在已有 Agent 代码基础上，完成「门店补货与库存调拨」多智能体系统的可运行 MVP。按第 1–10 节顺序实现，并在第 11 节逐条验收；全部完成后执行第 12 节命令，即可得到带可演示网址和交互界面的完整系统。

> **一句话功能描述**：面向连锁门店的补货与库存调拨多智能体系统，并行测算销售速度、现有库存、在途货和邻店可调货，汇合生成经人工确认的补货调拨建议。

---

## 1. 角色、目标与边界

你现在是一名全栈 AI 应用工程师，负责交付一个**可演示、可交互、可部署**的多智能体 MVP。

必须同时具备三层工程能力：

1. **FastAPI 服务层**：提供门户页面、业务 API、知识库检索 API、评估 API 与提示词下载。
2. **Harness 工程层**：契约守卫、并行扇出、结果汇合、部分失败降级、人工确认闸门、评估集与审计日志。
3. **知识库系统层**：文档入库、分块、中文检索索引、BM25 打分与带引用的证据注入。

业务边界（不可违反）：

- 系统只输出「本店补货 / 邻店调拨 / 不动作 / 人工决策」建议草稿。
- 不自动修改库存、不自动下采购单、不自动发起调拨、不自动写外部系统。
- 四路测算必须使用同一时间快照 `snapshot_at`；不一致时直接拒绝执行。
- 任一路失败、数据缺失或契约校验不通过时，必须显式降级为「人工决策」，**禁止静默补零、禁止硬算**。
- 现货与在途严格分离；延迟在途不得计入可用量。

---

## 2. 技术栈与部署约束

| 层次 | 选型 | 约束 |
|---|---|---|
| Web 框架 | FastAPI + Uvicorn | 单进程、单端口；监听 `PORT` 环境变量，绑定 `0.0.0.0` |
| 数据库 | SQLite（标准库 sqlite3） | 仅本地单文件，禁止 MySQL/Redis 等外部依赖 |
| 知识库索引 | 中文字符二元组 + BM25 打分 | 零第三方 NLP 依赖，离线可用 |
| 多智能体 | Python 3.10+ 标准库 | 并行扇出用 `ThreadPoolExecutor` |
| 前端 | 单页 HTML/CSS/JS | 由 FastAPI 静态托管，无构建步骤 |
| 依赖文件 | `requirements.txt` | 仅 `fastapi`、`uvicorn` |

启动命令（部署沙箱与本地一致）：

```bash
pip install -r requirements.txt
PORT=8000 uvicorn server.app:app --host 0.0.0.0 --port $PORT
```

---

## 3. 目标目录结构

```text
.
├── requirements.txt
├── main.py                         # 原命令行入口（保留）
├── data/sample_snapshot.json       # 统一快照样例
├── core/
│   ├── models.py                   # Delegation / AgentResult 数据契约
│   └── snapshot.py                 # 快照加载与不变式校验
├── skills/                         # 8 个 Skill，每个含实现 + SKILL.md
│   ├── fanout_orchestrator/
│   ├── snapshot_contract_validator/
│   ├── replenishment_audit_logger/
│   ├── sales_velocity_estimator/
│   ├── stock_onhand_checker/
│   ├── inbound_transit_tracker/
│   ├── neighbor_transfer_matcher/
│   └── replenishment_draft_composer/
├── agents/                         # 5 个子 Agent
│   ├── sales_velocity/             # A1
│   ├── onhand_stock/               # A2
│   ├── inbound_transit/            # A3
│   ├── neighbor_transfer/          # A4
│   └── draft_composer/             # A5
├── orchestrator/runner.py          # 委托构建、扇出、汇合、审计
├── kb/                             # 知识库系统
│   ├── store.py                    # 入库、分块、二元索引、BM25 检索
│   ├── kb.sqlite3                  # 运行时生成
│   └── documents/*.md              # 6 类知识文档
├── harness/                        # Harness 工程
│   ├── contracts.py                # 契约守卫检查清单
│   ├── runner.py                   # 契约 + 知识库 + 五路 + 人工闸门
│   ├── scenarios.py                # 6 个预设场景
│   └── evaluation.py               # 自动断言评估集
├── server/                         # FastAPI 表现层
│   ├── app.py
│   ├── catalog.json                # 案例库 50 个项目目录
│   └── static/index.html           # 门户 + 交互演示单页
├── docs/
│   ├── TEAM_PLAN.md
│   ├── ARCHITECTURE.md
│   ├── AGENT_SKILL_LIST.md
│   └── DEVELOPMENT_PROMPT.md       # 本文档
├── logs/audit.jsonl                # 审计日志（运行时生成）
└── tests/                          # 单元测试
```

---

## 4. 统一数据契约

### 4.1 委托六要素（Delegation）

每次调用子 Agent 前，编排器必须构造包含下列六项的委托单，缺一不可：

```json
{
  "target": "销售速度测算 Agent / SH-A01 / SKU-1001",
  "context": {"snapshot_at": "2026-12-24T09:00:00+08:00", "store": "SH-A01", "sku": "SKU-1001", "rules": {}},
  "permissions": {"read": ["sales_7d", "promotion_dates", "rules"], "write": ["速度指标"], "auto_write_external": false},
  "expected_output": "日均销量、趋势标签、预测缺口与计算口径",
  "completion_criteria": ["口径写清", "有效天数不足时标记 needs_review"],
  "failure_behavior": "标记 failed 并输出失败原因，汇合阶段降级为人工决策"
}
```

### 4.2 子 Agent 输出（AgentResult）

```json
{
  "agent_id": "A1",
  "task_id": "replenish-20261231-xxxxxx",
  "snapshot_at": "2026-12-24T09:00:00+08:00",
  "status": "success | needs_review | failed",
  "result": {},
  "evidence_refs": ["sales_7d.SH-A01.SKU-1001"],
  "rules_hit": ["sales_velocity_7d", "promotion_day_excluded"],
  "failure_reason": null,
  "delegation": {}
}
```

### 4.3 输入快照（Snapshot）

```json
{
  "snapshot_at": "2026-12-24T09:00:00+08:00",
  "target_store": "SH-A01",
  "sku_list": ["SKU-1001", "SKU-1002"],
  "sales_7d": {"SH-A01": {"SKU-1001": [12, 15, 14, 18, 20, 25, 22], "SKU-1002": [4, 3, 5, 4, 2, 3, 4]}},
  "promotion_dates": ["2026-12-20"],
  "onhand_stock": {"SH-A01": {"SKU-1001": {"shelf": 8, "backroom": 12}, "SKU-1002": {"shelf": 30, "backroom": 45}}},
  "inbound_transit": {"SH-A01": {"SKU-1001": [{"qty": 20, "eta": "2026-12-26", "status": "on_time"}], "SKU-1002": []}},
  "neighbor_stock": {"SH-A02": {"SKU-1001": {"transferable": 15}, "SKU-1002": {"transferable": 0}}},
  "rules": {"safety_days": 3, "target_days": 7, "transferable_only": true, "human_approval_required": true}
}
```

`sales_7d` 同时支持日期级数组 `[{"date": "2026-12-20", "qty": 80}, ...]`，用于真正按 `promotion_dates` 剔除促销日；无日期数组时按完整 7 日区间统计并在 `note` 中说明口径限制。

---

## 5. 知识库系统设计（必须实现）

### 5.1 文档集合

在 `kb/documents/` 提供 6 类 Markdown 知识文档：

1. `01_governance.md`：治理红线、人工确认闸门、快照一致性、部分失败降级、现货与在途分离、可追溯性。
2. `02_rules.md`：A1–A5 全部计算口径与规则条款。
3. `03_store_mapping.md`：门店清单、调拨约束、负责人映射。
4. `04_sku_catalog.md`：SKU-1001 高频快消品、SKU-1002 低速平稳品及参数口径。
5. `05_agent_skill_catalog.md`：按成员划分的 5 个 Agent 与 8 个 Skill 描述（使用「**名称**：职责」格式）。
6. `06_evaluation_cases.md`：6 个验收场景与期望结果。

### 5.2 入库与检索算法

1. 启动时扫描 `kb/documents/*.md`，按 `#` 标题取文档名，按 `##` 切分为 chunk（约 20–30 个 chunk）。
2. 分词：ASCII 词元 `[a-z0-9_-]+` + 中文字符二元组（bigram），过滤标点空白。
3. 建立 SQLite 表：`chunks(chunk_id, doc_id, title, category, section, content)`、`postings(token, chunk_id, tf)`、`meta(key, value)` 保存 IDF。
4. 检索按 BM25 变体打分：对每个查询词元计算 `idf * (tf*(k1+1)) / (tf + k1*(1-b+b*dl/avgdl))`，取 Top-K。
5. 每条命中返回 `citation`（形如 `[02_rules#销售速度口径（A1）]`）、`title`、`section`、`score`、`snippet`。
6. Harness 在每次运行后，按 Agent 类型为每个 Agent 结果附加 `kb_citations`（A1 检索销售速度口径，A2 检索现货口径，A5 检索治理与人工确认条款等），实现「建议可追溯到知识库」。

---

## 6. Harness 工程设计（必须实现）

### 6.1 契约守卫 `harness/contracts.py`

扇出前执行 6 项检查并返回结构化清单：

1. 统一快照契约（不得混用不同 `snapshot_at`）。
2. 快照必需字段与 `rules.safety_days` / `rules.target_days` 正值校验。
3. `rules.human_approval_required == true`。
4. 委托六要素完整性。
5. 禁止自动写操作开关（`auto_write_inventory` / `auto_place_order` / `auto_transfer` 不得为 true）。
6. 任一项不通过即返回 `status=rejected`、`stage=contract_guard`，不启动任何 Agent，不生成草稿。

### 6.2 执行编排

1. 按 `sku_list` 逐一处理，每个 SKU 先并行扇出 A1–A4（`ThreadPoolExecutor`），再汇合。
2. 汇合检查：任一上游 `status != success` 或快照不一致，则 `decision.status=degraded`，`ready_for_draft=false`。
3. 仅当四路全部成功时运行 A5；A5 异常也显式记为 `failed` 并降级为「人工决策」。
4. 每路结果写入 `logs/audit.jsonl`（按路记录数据来源、快照时间、计算输入、建议、失败态与人工改判）。

### 6.3 人工确认闸门

返回统一结构：

```json
{
  "gate": "HUMAN_CONFIRMATION_REQUIRED | BLOCKED | NO_DRAFT",
  "external_write_enabled": false,
  "approvers": ["店长", "区域经理"],
  "drafts": {},
  "message": "系统仅生成建议草稿，不自动修改库存、不自动下采购单、不自动发起调拨。"
}
```

### 6.4 场景集与评估集

`harness/scenarios.py` 提供 6 个场景，由 `data/sample_snapshot.json` 深拷贝后变换：

| 场景 | 变换 | 期望 |
|---|---|---|
| `normal` | 原样 | `status=ready`；SKU-1001 邻店调拨，SKU-1002 不动作 |
| `stockout` | SKU-1001 销量提高、现货降低、在途 delayed | `status=ready`；SKU-1001 邻店调拨，命中 `delayed_transit_risk` |
| `overstock` | 销量下滑、现货与在途充足 | `status=ready`；SKU-1001 不动作 |
| `promotion` | 日期级流水含促销日 80 | `status=ready`；A1 命中 `promotion_day_excluded` |
| `partial_failure` | 删除 SKU-1001 本店现货 | `status=degraded`；SKU-1001 人工决策 |
| `snapshot_mismatch` | 邻店数据注入不同 `snapshot_at` | `status=rejected`；错误信息含 `snapshot time mismatch` |

`harness/evaluation.py` 逐场景断言并输出 `{total, passed, failed, results[]}`，6/6 通过方可验收。

---

## 7. 5 个子 Agent 与 8 个 Skill 规格

### 7.1 组长（编排底座 + A1）

- **销售速度测算 Agent（A1）** / `sales-velocity-estimator`：统计近 7 天销量；按 `promotion_dates` 剔除促销日；有效天数 < 3 标记 `needs_review`；按前后半段均值比判定 `rising(>=1.25)` / `declining(<=0.75)` / `stable`；输出 `daily_avg`、`safety_demand=ceil(avg*safety_days)`、`target_demand=ceil(avg*target_days)`、`trend`、`note`、`rules_hit`。
- **fanout-orchestrator Skill**：并行扇出 A1–A4、按同一快照汇合、部分失败降级。
- **snapshot-contract-validator Skill**：校验快照时间、SKU 编码、单位口径与委托六要素。
- **replenishment-audit-logger Skill**：按路记录输入、输出、规则命中、耗时、失败态，输出 JSONL 与汇总。

### 7.2 成员 A（A2）

- **本店库存核查 Agent** / `stock-onhand-checker`：现货 `onhand_qty = shelf + backroom`；检查字段合法性、快照时间一致性和 `stale`/`as_of`；异常返回 `needs_review` 并 `count_required=true`；缺失返回 `failed`；**绝不把在途计入现货**。

### 7.3 成员 B（A3）

- **在途货追踪 Agent** / `inbound-transit-tracker`：归集在途单，区分 `on_time_qty` 与 `delayed_qty`，输出 `eta` 与延迟风险标记；延迟在途不得并入按期可用量。

### 7.4 成员 C（A4）

- **邻店可调匹配 Agent** / `neighbor-transfer-matcher`：筛出 `transferable > 0` 且符合 `transferable_only` 规则的邻店，按可调量降序输出 `candidates` 与 `total_transferable`；无结果明确标记「未查到」，不得臆造。

### 7.5 成员 D（A5）

- **补货建议草稿 Agent** / `replenishment-draft-composer`：
  - 上游存在 `degraded_reasons` 或非 success 指标 → 输出 `action=人工决策`，`approval_required=true`。
  - 否则计算 `projected = onhand + on_time_transit`、`gap_target = max(0, target_demand - projected)`、`gap_safety = max(0, safety_demand - onhand)`。
  - 若 `gap_target == 0 且 gap_safety == 0` → `不动作`；若邻店可调 > 0 且 `gap_target > 0` → `邻店调拨`（优先调拨，调拨后不足部分 `purchase_qty`）；否则 `本店补货`。
  - 返回 `transfer_plan`、`reason`、`evidence_refs`、`rules_hit`、`approval_required=true`，不执行任何写操作。

---

## 8. FastAPI 接口清单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 返回演示门户单页 |
| GET | `/api/health` | 健康检查 + Agent/Skill/知识库/项目数 |
| GET | `/api/project` | 一句话描述、技术栈、Agent 规格 |
| GET | `/api/catalog?q=&industry=&mode=` | 案例库 50 个综合项目检索 |
| GET | `/api/scenarios` | 6 个预设场景（含快照与期望） |
| POST | `/api/mvp/run` | 入参 `{scenario_key?, snapshot?}`，返回完整五路运行结果 + KB 引用 + 人工闸门 |
| POST | `/api/harness/contracts` | 入参 `{snapshot}`，返回契约校验清单 |
| GET | `/api/harness/specs` | 5 个 Agent 规格 |
| POST | `/api/harness/evaluate` | 运行 6 场景评估集 |
| GET | `/api/kb/documents` | 知识库文档与分块统计 |
| GET | `/api/kb/search?q=&top_k=` | BM25 检索（也支持 POST JSON） |
| GET | `/api/audit?limit=` | 最近审计日志 |
| GET | `/api/prompt` | 开发提示词正文 |
| GET | `/api/prompt/download` | 下载 docx 提示词文档 |

---

## 9. 可演示前端页面要求

在 `server/static/index.html` 实现单页门户（浅色主题、中文、响应式），包含 7 个标签页：

1. **项目总览**：一句话描述、4 个统计卡（5 Agent / 8 Skill / 6 知识库文档 / 50 案例项目）、SVG 执行架构图、治理规则与三层工程底座说明。
2. **交互演示**：6 个场景卡片可点选；可编辑快照 JSON；「运行五路 MVP 推演」按钮；结果区展示每个 SKU 的 5 个 Agent 卡片（指标、命中规则、证据引用、知识库引用）、建议草稿与人工确认闸门。
3. **知识库系统**：搜索框 + 文档快捷入口 + 带 `citation` 与 score 的命中列表。
4. **Harness 与评估**：一键运行 6 场景评估表、契约校验清单、Agent 规格表。
5. **团队分工**：按成员分组，使用「**名称 Agent/Skill**：职责描述」的加粗格式。
6. **开发提示词**：在线预览正文 + 下载 docx 按钮。
7. **项目目录（50）**：全部综合项目卡片，支持搜索与按模式筛选，标记已实现 MVP 的项目。

---

## 10. 示例输出（标准快照验收基线）

运行 `data/sample_snapshot.json` 后应满足：

- `status = ready`，`registered_agents = ["A1","A2","A3","A4","A5"]`。
- `SKU-1001`：A1 日均 18.0、趋势 rising；A2 现货 20；A3 按期在途 20；A4 邻店可调 21（SH-A02 15 + SH-A03 6）；A5 建议「邻店调拨」21，仍需本店补货 65，`approval_required = true`。
- `SKU-1002`：A5 建议「不动作」。
- 删除 SKU-1001 的本店现货后，结果应为 `status = degraded`，A5 输出「人工决策」，不硬算补货量。

---

## 11. 验收清单

- [ ] `python -m unittest discover -s tests -v` 全部通过（不少于 28 个测试）。
- [ ] `POST /api/harness/evaluate` 返回 `passed = 6, failed = 0`。
- [ ] `/api/kb/search?q=促销日剔除` 返回相关命中与 citation。
- [ ] `/api/mvp/run` 对标准快照返回 `status=ready`，对部分失败场景返回 `degraded`，对快照不一致返回 `rejected`。
- [ ] 前端 7 个标签页均可打开，点击「运行五路 MVP 推演」能看到 5 个 Agent 结果与草稿。
- [ ] `GET /api/prompt/download` 可下载 docx 提示词文档。
- [ ] 服务仅依赖 `PORT` 与 `0.0.0.0`，无外部数据库或缓存服务即可启动。

---

## 12. 本地运行与上线部署

```bash
# 本地验证
python -m unittest discover -s tests -v
pip install -r requirements.txt
PORT=8000 uvicorn server.app:app --host 0.0.0.0 --port 8000
# 浏览器打开 http://127.0.0.1:8000

# 上线部署要求
# 1. 上传整个项目目录，语言选择 python
# 2. 安装命令：pip install -r requirements.txt
# 3. 启动命令：uvicorn server.app:app --host 0.0.0.0 --port $PORT
# 4. SQLite 知识库在启动时自动从 kb/documents 构建，无需手工初始化
```
