# 系统架构

## 1. 总体结构

```mermaid
flowchart TD
    T[补货任务：门店 + SKU + 快照时间] --> P[编排底座：快照锁定与契约校验]
    P --> A1[A1 销售速度测算]
    P --> A2[A2 本店库存核查]
    P --> A3[A3 在途货追踪]
    P --> A4[A4 邻店可调匹配]
    A1 --> M[汇合与一致性检查]
    A2 --> M
    A3 --> M
    A4 --> M
    M --> F{任一路失败或快照不一致?}
    F -- 是 --> H[降级：人工决策]
    F -- 否 --> A5[A5 补货建议草稿]
    A5 --> R[店长与区域经理确认]
    R --> G[人工执行调拨或补货]
```

## 2. 编排策略

- 并行扇出：A1-A4 互不依赖，同时运行以缩短响应时间。
- 统一快照：所有输入必须携带相同 snapshot_at，否则拒绝汇合。
- 显式部分失败：缺一路就降级为人工决策，不静默补零。
- 单一人工出口：系统只产出草稿，不调用库存写接口或下单接口。

## 3. 建议代码结构

```text
.
├── README.md
├── data/
│   └── sample_snapshot.json
├── docs/
│   ├── ARCHITECTURE.md
│   └── TEAM_PLAN.md
├── orchestrator/          # 组长：扇出、汇合、契约、审计
├── agents/
│   ├── sales_velocity/    # A1
│   ├── onhand_stock/      # A2
│   ├── inbound_transit/   # A3
│   ├── neighbor_transfer/ # A4
│   └── draft_composer/    # A5
├── skills/                # 8 个自研 Skill
└── tests/
    ├── fixtures/
    └── evaluation/
```

## 4. 统一 Agent 输出契约

```json
{
  "agent_id": "A1",
  "task_id": "replenish-0001",
  "snapshot_at": "2026-12-24T09:00:00+08:00",
  "status": "success | needs_review | failed",
  "result": {},
  "evidence_refs": [],
  "failure_reason": null
}
```

## 5. 评估集建议

- 断货场景：近 7 天销量高、现货低、在途晚、邻店有货。
- 压库存场景：销量下滑、现货高、在途多、邻店也富余。
- 促销异常场景：某天销量突增，需验证促销日剔除规则。
- 部分失败场景：随机隐藏一路数据，验证系统输出「人工决策」而非硬算。
- 快照不一致场景：故意混入不同日期数据，验证拒绝汇合。
