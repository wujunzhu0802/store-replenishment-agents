# 开源项目调研与借鉴清单

调研日期：2027-01-01；渠道：GitHub 仓库检索与源码阅读。原则：**借鉴工程模式与业务模型，不引入重依赖、不复制第三方源码**，保证核心五路 Agent 仍仅依赖 Python 标准库。

| 开源项目 | Stars（调研时） | 许可证 | 借鉴点 | 本项目落地方式 |
|---|---:|---|---|---|
| [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | 46.6k | MIT | `core/config.py` 环境驱动配置与生产密钥告警；`api/routes` 按领域拆分路由；CORS 与组合根 `main.py` | `core/config.py`、`server/api/routes_*.py`、`server/app.py` 组合根 |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | 47.1k | MIT | 有状态工作流、持久化检查点实现可恢复执行、`interrupt/resume` 人工介入边界 | `core/workflow.py` 五阶段状态机、JSONL 检查点与 `awaiting_approval` 中断 |
| [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI) | 62.5k | MIT | 角色化 Agent 声明与读/写权限边界、可发现的能力目录 | `core/registry.py` 的 `AgentSpec` / `SkillSpec` 与 `@agent` / `@skill` 装饰器 |
| [deepset-ai/haystack](https://github.com/deepset-ai/haystack) | 27.4k | Apache-2.0 | 模块化 Pipeline 与显式组件编排思想 | `skills/catalog.py` 声明式 Skill 目录、`registry.discover()` 发现机制 |
| [hynek/structlog](https://github.com/hynek/structlog) | 5.0k | MIT / Apache-2.0 | 绑定上下文（contextvars）与结构化 JSON 事件字典 | `core/observability.py` 的 `bind_context` / `StructuredLogger` / `metrics_snapshot` |
| [wassim249/fastapi-langgraph-agent-production-ready-template](https://github.com/wassim249/fastapi-langgraph-agent-production-ready-template) | 2.8k | MIT | FastAPI + Agent 服务的 `api/core/models/schemas/services` 分层 | `server/api/` 与 `core/` 分层、请求模型与依赖注入 |
| [sumedha-01/inventory-optimization-python](https://github.com/sumedha-01/inventory-optimization-python)、[mdimran-scm/inventory-optimization](https://github.com/mdimran-scm/inventory-optimization) | 小型社区项目 | 开源模型参考 | EOQ、安全库存、再订货点 ROP、ABC/XYZ 分类模型 | `skills/inventory_policy_analyzer/analyzer.py` 纯标准库重写，附 `needs_review` 护栏 |

## 未直接引入的原因

- LangGraph / CrewAI / Haystack 依赖大量 LLM 与异步生态组件，本项目的五路 Agent 定位为**确定性规则测算 + 人工确认闸门**，引入会破坏「核心仅标准库」和离线可演示的约束。
- structlog / pydantic-settings 等功能已用 `contextvars` 与 `dataclass` 轻量实现，避免部署环境新增依赖。
- 开源库存优化项目多为 Notebook/科研脚本，缺少契约与降级护栏，因此只吸收公式模型，并按 R1–R8 规则补齐非法输入拦截。
