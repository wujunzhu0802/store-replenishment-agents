# 任务提交与成员姓名备注

按提交顺序标注各成员负责的任务。**如实说明：截至 `0d631eb`，仓库 17 次提交全部由组长账号 `wujunzhu0802` 推送；下表「成员」列仅表示分工归属，不等于该成员的本人提交证据。** 文档中标注成员姓名不能代替提交记录，其他成员需以本人账号补交（见文末待补清单）。

| 提交 | 分工归属成员 | 实际提交账号 | 任务内容 | 对应子 Agent / Skill |
|---|---|---|---|---|
| `9f71e44` | 吴君竹（组长） | `wujunzhu0802` | 编排底座 3 个 Skill + 销售速度测算 Agent 与 Skill | A1；`fanout-orchestrator`、`snapshot-contract-validator`、`replenishment-audit-logger`、`sales-velocity-estimator` |
| `3c982b6` | 季茹意（成员 A） | `wujunzhu0802` | 本店库存核查 Agent 与 Skill | A2；`stock-onhand-checker` |
| `78d55e6` | 王星童（成员 B） | `wujunzhu0802` | 在途货追踪 Agent 与 Skill | A3；`inbound-transit-tracker` |
| `52a03cb` | 雷施佳（成员 C） | `wujunzhu0802` | 邻店可调匹配 Agent 与 Skill | A4；`neighbor-transfer-matcher` |
| `012cc4e` | 张诗卉（成员 D） | `wujunzhu0802` | 补货建议草稿 Agent 与 Skill，接通五路链路 | A5；`replenishment-draft-composer` |
| `9160f24` | 吴君竹（组长） | `wujunzhu0802` | 更新 README 完成状态 | 文档 |
| `78520e8` | 吴君竹（组长） | `wujunzhu0802` | FastAPI 门户、Harness 工程、知识库与开发提示词 | MVP 工程底座 |
| `54b3b3e` | 吴君竹（组长） | `wujunzhu0802` | 门店补货业务工作台与单据审批持久化 | MVP 工作台 |
| `4ebf3c4` | 吴君竹（组长） | `wujunzhu0802` | 标注成员姓名与分工对应关系 | 文档 |
| `0d631eb` | 吴君竹（组长） | `wujunzhu0802` | 找回密码、修改密码与登录加固 | 登录模块 |
| `81a8a42` | 吴君竹（组长） | `wujunzhu0802` | 契约守卫与 `needs_review` 汇合降级加固 | 组长迭代 1 |
| `bbe14c0` | 吴君竹（组长） | `wujunzhu0802` | A1 输入校验与审计日志并发安全 | 组长迭代 2 |
| `ab18555` | 吴君竹（组长） | `wujunzhu0802` | 执行追踪、重复 SKU 守卫与降级传播 | 组长迭代 3 |

## 成员账号对应与本人提交待补清单

| 成员 | 学号 | GitHub 账号 | 本人提交状态 | 建议的本人最小增量提交 |
|---|---|---|---|---|
| 吴君竹（组长） | f25011313 | `wujunzhu0802` | 已有多笔本人提交 | — |
| 季茹意 | f25016506 | `yurriii34` | 暂无 | 完善 `tests/test_member_a.py` 或 `skills/stock_onhand_checker/SKILL.md` |
| 王星童 | f25011237 | `black363` | 暂无（登记表账号需补） | 完善 `tests/test_member_b.py` 或 `skills/inbound_transit_tracker/SKILL.md` |
| 雷施佳 | f25011506 | `Leishijia` | 暂无（登记表账号需补） | 完善 `tests/test_member_c.py` 或 `skills/neighbor_transfer_matcher/SKILL.md` |
| 张诗卉 | f25015116 | `ItsHui961` | 暂无 | 完善 `tests/test_member_d.py` 或 `skills/replenishment_draft_composer/SKILL.md` |

成员 Agent 与 Skill 的详细表述见 [AGENT_SKILL_LIST.md](AGENT_SKILL_LIST.md)。
