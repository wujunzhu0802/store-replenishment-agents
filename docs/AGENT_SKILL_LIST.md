# 按成员划分的子 Agent 与 Skill

## 组长（编排底座 + 子 Agent 1）

**销售速度测算 Agent**：按近 7 天销量计算日均销售速度与变化趋势，剔除促销日异常波动，识别突然卖爆或滞销的 SKU，只输出速度指标与计算口径说明。

**fanout-orchestrator Skill**：并行扇出四路容量测算并按同一时间快照汇合，处理部分失败与人工降级，输出执行计划与汇合结果。

**snapshot-contract-validator Skill**：校验快照时间、SKU 编码、单位口径及委托六要素，阻止不同时间快照混算。

**replenishment-audit-logger Skill**：按路记录数据来源、快照时间、计算输入、建议结论与人工改判，支持全程追溯。

**sales-velocity-estimator Skill**：为销售速度测算 Agent 提供 7 日销量统计、促销日剔除、趋势识别与缺口估算能力。

## 成员 A（子 Agent 2）

**本店库存核查 Agent**：核对货架与后仓现货数量，计算本店当前可用量，严格区分现货与在途库存，库存数据过期时标记「需盘点」。

**stock-onhand-checker Skill**：为本店库存核查 Agent 提供货架与后仓库存合并、现货可用量计算及过期数据检测能力。

## 成员 B（子 Agent 3）

**在途货追踪 Agent**：追踪采购在途数量、预计到货日与物流状态，识别延期到货风险，在途货单独列示且不并入现货可用量。

**inbound-transit-tracker Skill**：为在途货追踪 Agent 提供在途单归集、预计到货日推算与延迟风险标记能力。

## 成员 C（子 Agent 4）

**邻店可调匹配 Agent**：查询周边门店富余库存与可跨店调拨规则，筛选可调 SKU 及可调数量，邻店数据不可达时明确标记「未查到」。

**neighbor-transfer-matcher Skill**：为邻店可调匹配 Agent 提供周边门店富余库存筛选、调拨规则校验与可调清单生成能力。

## 成员 D（子 Agent 5）

**补货建议草稿 Agent**：汇总销售速度、本店现货、在途货与邻店可调四路结论，给出「本店补货 / 邻店调拨 / 不动作」建议草稿，任一路失败时降级为人工决策。

**replenishment-draft-composer Skill**：为补货建议草稿 Agent 提供四路结果汇合、三选一建议生成、证据引用与失败降级输出能力。
