# Skill: inventory-policy-analyzer

- **版本**：1.0.0
- **归属**：架构组（组长迭代新增，借鉴开源库存优化实践）
- **阶段**：analysis（可选增强，不参与 R1–R8 五路 Agent 契约）

## 触发与调用方式

在「补货测算」页勾选「库存策略分析」，或调用 `POST /api/analysis/inventory-policy`；也可直接调用 `analyze_inventory_policy(snapshot, ...)`。

## 输入输出

输入：统一快照 `snapshot` 与策略参数 `z`（服务水平系数，默认 1.65）、`order_cost`（单次订货成本，默认 50）、`holding_cost_rate`（年持有成本率，默认 0.25）、`default_lead_time_days`（默认提前期 3 天）。

输出：每个 SKU 的 ABC/XYZ 分类、需求标准差与变异系数 CV、安全库存 `ceil(z·σ·√L)`、再订货点 ROP `ceil(日均需求·L + 安全库存)`、经济订货量 EOQ `ceil(√(2·年需求·订货成本 / (单价·持有成本率)))`、现货覆盖天数，以及汇总统计。

## 与 Agent 分工

本 Skill 是**独立策略参考**，只读统一快照，不写库存、不下采购单，也不修改 A1–A5 的任何输出契约。销量不足 3 天、负数/非数值销量或策略参数非法时返回 `needs_review` 并附原因，禁止静默补零。

## 开源借鉴与许可证说明

参考了开源库存优化项目中广泛使用的 ABC/XYZ、EOQ、安全库存与再订货点模型（如 [sumedha-01/inventory-optimization-python](https://github.com/sumedha-01/inventory-optimization-python)、[mdimran-scm/inventory-optimization](https://github.com/mdimran-scm/inventory-optimization)），本实现为纯 Python 标准库重写，未复制原仓库代码。
