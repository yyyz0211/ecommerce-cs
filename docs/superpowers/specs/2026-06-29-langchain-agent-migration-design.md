# LangChain Agent 全量迁移设计

**日期：** 2026-06-29  
**状态：** 待再次确认  
**适用系统：** 电商客服 Agent、业务工具、FAQ RAG、会话记忆、答案级评测  
**目标分支：** `langchain`  
**用户选择：** 方案 C，激进重构

## 1. 背景

当前 Agent 已经使用 LangGraph 自定义 ReAct 循环，但核心 Agent harness 仍然是项目自研：

- `app/agent/core/graph.py` 手写 `call_llm_node`、OpenAI message 转换、tool schema 转换、tool loop 和工具轮数上限。
- `app/agent/tools/ecommerce.py` 使用 `langchain_core.tools.tool` 声明工具，但工具实际执行由自定义 `execute_tool()` 分发。
- `app/agent/core/runtime.py` 对 service 层暴露稳定 `AgentResult`。
- `app/services/chat_service.py` 负责会话落库、最近消息加载、Agent 调用、回复保存和后台 memory 更新。
- `app/services/memory_service.py` 负责会话摘要、task_state、偏好、事实和 cursor。
- `app/rag/service.py` 和 `app/rag/pipeline.py` 作为 FAQ 知识库工具被 Agent 调用。

用户明确选择激进重构方案 C。本设计因此不再把 LangChain 只作为 Agent loop 替换层，而是把 Agent 主循环、短期记忆、长期记忆、工具上下文和 memory 管理一起迁移到 LangChain/LangGraph 1.x 体系。

## 2. 版本基线

迁移环境使用 Python 3.11：

```text
Python 3.11.15
langchain==1.3.11
langchain-openai==1.3.3
langchain-core==1.4.8
langgraph==1.2.6
openai==2.44.0
```

依赖文件：

- `requirements.txt`：现有主依赖。
- `requirements-langchain.txt`：迁移环境专用依赖锁定文件。

不在 Python 3.9 环境中做本迁移。LangChain 1.x 和 `langchain-openai` 1.x 已要求 Python `>=3.10`；继续停留在 Python 3.9 只能使用旧 Agent API，和“全量迁移到 LangChain Agent”目标冲突。

官方设计依据：

- `create_agent` 支持 `model`、`tools`、`system_prompt`、`middleware`、`state_schema`、`context_schema`、`checkpointer` 和 `store`。
- 短期记忆通过 `checkpointer` 持久化 agent state，并用 `thread_id` 隔离会话。
- 长期记忆通过 LangGraph `store` 保存跨会话 JSON 文档，按 namespace/key 组织。
- 工具通过 `ToolRuntime` 访问 `runtime.context`、`runtime.state`、`runtime.store` 和执行信息。

参考：

- https://docs.langchain.com/oss/python/langchain/agents
- https://docs.langchain.com/oss/python/langchain/tools
- https://docs.langchain.com/oss/python/langchain/short-term-memory
- https://docs.langchain.com/oss/python/langchain/long-term-memory
- https://docs.langchain.com/oss/python/integrations/chat/openai

## 3. 迁移目标

### 3.1 必须达到

1. 主 Agent 使用 `langchain.agents.create_agent`。
2. 主模型使用 `langchain_openai.ChatOpenAI`。
3. 业务工具使用 LangChain 1.x tools，并通过 `ToolRuntime[AgentContext, AgentState]` 获取运行时上下文、短期状态和长期 store。
4. 短期会话记忆迁入 LangGraph checkpointer，使用稳定 `thread_id = conversation_id`。
5. 长期用户记忆迁入 LangGraph store，按 user/conversation/application namespace 管理。
6. 现有 `conversation_memories` 不再作为 Agent 主记忆来源；迁移期只作为 legacy 回滚和数据迁移来源。
7. `messages` 表保留为前端历史、审计转录和评测可读记录，但不再是 Agent 短期记忆的唯一来源。
8. `run_agent(...) -> AgentResult` 对 service/evaluation 层保持稳定。
9. 保留现有 RAG pipeline，不把 RAG 检索算法改写为 LangChain Retriever。
10. 在线 baseline 评测同口径对比，路由和忠实度不能下降。

### 3.2 不做

1. 不把订单、物流、售后业务 service 重写成 chain。
2. 不把 FAQ 知识库索引、embedding、rerank、RAG pipeline 迁入 LangChain retriever。
3. 不引入 Deep Agents、多 agent 或外部 MCP。
4. 不把写操作工具交给自动重试。
5. 不把用户可见 chat history 从 `messages` 表删除。

## 4. 方案选择

### 方案 A：保守 LangChain 化

只把裸 `AsyncOpenAI` 替换成 `ChatOpenAI.bind_tools()`。

结论：不采用。它不满足用户选择的全量迁移目标。

### 方案 B：LangChain Agent harness + 现有 memory

用 `create_agent` 替换自研 loop，但保留现有 `memory_service` 作为主记忆系统。

结论：不采用。它迁移 Agent harness，但没有迁移 memory/checkpointer/store。

### 方案 C：LangChain Agent + checkpointer + store + memory 全量迁移

使用 `create_agent` 作为主 Agent。短期会话状态由 checkpointer 管理，长期记忆由 store 管理，工具通过 `ToolRuntime` 读写 state/store。现有 MySQL 表保留 UI/审计职责，legacy memory 逐步迁移。

结论：采用。

## 5. 目标架构

```mermaid
flowchart TD
  A["POST /api/chat/message"] --> B["chat_service 保存 user message 到 messages 表"]
  B --> C["runtime.run_agent"]
  C --> D["AgentContext(db, user_id, conversation_id)"]
  C --> E["config.thread_id = conversation_id"]
  D --> F["LangChain create_agent"]
  E --> F
  F --> G["ChatOpenAI"]
  F --> H["LangChain tools"]
  F --> I["MySQL Checkpointer: short-term state"]
  F --> J["MySQL Store: long-term memory"]
  H --> K["订单/物流/售后 service"]
  H --> L["FAQ RAG service"]
  H --> J
  F --> M["Agent output messages"]
  M --> N["runtime 解析 AgentResult + TaskState"]
  N --> O["chat_service 保存 agent reply 到 messages 表"]
```

职责边界：

- LangChain checkpoint：Agent 执行状态和短期消息上下文的主来源。
- LangChain store：跨会话用户偏好、事实、长期摘要和可复用记忆的主来源。
- `messages` 表：用户可见转录、前端历史、审计、评测记录。
- `conversation_memories` 表：迁移期 legacy 数据源；迁移完成后不再写入。

## 6. 数据模型设计

当前安装的 `langgraph` 只包含 `InMemorySaver` 和 `InMemoryStore`；没有内置 MySQL saver/store。官方生产示例主要提供 Postgres 扩展包，但项目当前数据库是 MySQL。因此本迁移设计自定义 SQLAlchemy/MySQL-backed checkpointer 和 store。

### 6.1 新增表：`agent_checkpoints`

用途：保存 LangGraph checkpoint 主记录。

字段建议：

- `thread_id: str`，会话 ID 字符串。
- `checkpoint_ns: str`，checkpoint namespace，默认空字符串。
- `checkpoint_id: str`，checkpoint ID。
- `parent_checkpoint_id: str | null`。
- `checkpoint: JSON 或 LONGTEXT`，序列化后的 checkpoint。
- `metadata: JSON 或 LONGTEXT`。
- `created_at`
- `updated_at`

唯一约束：

- `(thread_id, checkpoint_ns, checkpoint_id)`

索引：

- `(thread_id, checkpoint_ns, created_at)`
- `(thread_id, checkpoint_ns, checkpoint_id)`

### 6.2 新增表：`agent_checkpoint_writes`

用途：保存 LangGraph pending writes，用于恢复中间工具步骤。

字段建议：

- `thread_id: str`
- `checkpoint_ns: str`
- `checkpoint_id: str`
- `task_id: str`
- `task_path: str`
- `idx: int`
- `channel: str`
- `value: JSON 或 LONGTEXT`
- `created_at`

唯一约束：

- `(thread_id, checkpoint_ns, checkpoint_id, task_id, idx)`

### 6.3 新增表：`agent_store_items`

用途：实现 LangGraph `BaseStore`，保存长期记忆。

字段建议：

- `namespace: str`，JSON array 字符串或规范化 path。
- `key: str`
- `value: JSON`
- `metadata: JSON | null`
- `created_at`
- `updated_at`

唯一约束：

- `(namespace, key)`

索引：

- `namespace`
- `updated_at`

第一版只实现精确 namespace/key 读写和简单 filter search；不做向量索引。后续若需要语义长期记忆，再接入 embedding index。

### 6.4 旧表职责调整

- `conversations`：仍是会话生命周期主表。
- `messages`：仍保存 user/agent 可见消息；不保存 tool message。
- `conversation_memories`：迁移期只读，用于把旧 summary/preference/fact/task_state 导入 LangGraph store/checkpoint；迁移完成后停止写入。

## 7. Agent State 与 Context

### 7.1 `AgentContext`

新增 `app/agent/schemas/context.py`。

字段：

- `db: AsyncSession`
- `user_id: int`
- `conversation_id: int`

原则：

- `AgentContext` 每次 invoke 传入，不持久化。
- `db` 只放在 context，不进入 checkpoint/store/message。
- 工具通过 `runtime.context` 读取，不暴露给模型 tool schema。

### 7.2 `EcommerceAgentState`

新增 `app/agent/schemas/langchain_state.py`。

基于 LangChain `AgentState` 扩展：

- `user_id: int | None`
- `conversation_id: int | None`
- `task_state: dict | None`
- `memory_summary: str | None`
- `active_order_id: int | None`
- `last_tool_results: list[dict]`

说明：

- `messages` 仍由 LangChain 默认 state 管理。
- `task_state` 用于短期会话连续性，持久化在 checkpoint。
- `memory_summary` 用于长会话压缩，不再依赖 `conversation_memories.summary`。
- 不把 `db` 放入 state。

## 8. Memory 设计

### 8.1 短期记忆

短期记忆指单个 conversation/thread 内的上下文。

来源：

- LangChain Agent state。
- MySQL checkpointer。
- `thread_id = str(conversation_id)`。

包含：

- 最近 messages。
- 工具调用和工具结果。
- 当前 task_state。
- active_order_id。
- 当前会话摘要。

处理长上下文：

- 使用 `SummarizationMiddleware`。
- 触发条件建议第一版使用 `trigger=("messages", 30)` 或 tokens 阈值。
- 保留最近 20 条消息。
- 摘要写入 checkpoint state 的 `memory_summary`。

### 8.2 长期记忆

长期记忆指跨 conversation 复用的用户偏好、事实和稳定业务上下文。

使用 LangGraph store。

namespace 设计：

- `("users", "{user_id}", "preferences")`
- `("users", "{user_id}", "facts")`
- `("users", "{user_id}", "summaries")`
- `("conversations", "{conversation_id}", "facts")`
- `("agent", "procedural")`

key 设计：

- `reply_style`
- `default_address`
- `recent_intent`
- `last_known_task_state`
- 其他稳定事实使用可读 key。

写入策略：

- 用户明确表达偏好或事实时写入 store。
- 工具确认出的事实可以写入 conversation namespace，谨慎写入 user namespace。
- 模型推测不得写入长期记忆。
- 删除或覆盖必须保留 updated_at。

### 8.3 legacy memory 迁移

迁移脚本读取 `conversation_memories`：

- `summary` -> store `("conversations", conversation_id, "summaries")`
- `preference` -> store `("users", user_id, "preferences")`
- `fact` -> store `("users", user_id, "facts")` 或 conversation facts，按内容类型判断。
- `task_state` -> checkpoint state 初始字段或 store `last_known_task_state`。

迁移后：

- `memory_service.save_memory_background()` 停止作为主链路后台写入。
- 保留 legacy 查询/迁移函数一段时间，便于回滚。

## 9. 工具设计

保留工具名：

- `query_orders`
- `query_order_detail`
- `query_logistics`
- `submit_after_sale`
- `search_faq_knowledge`

工具签名使用 LangChain 1.x：

```python
@tool
async def query_order_detail(
    order_id: str,
    runtime: ToolRuntime[AgentContext, EcommerceAgentState],
) -> dict:
    ...
```

工具内部：

- 业务数据从 `runtime.context.db` 和 `runtime.context.user_id` 读取。
- 短期状态从 `runtime.state` 读取。
- 长期记忆通过 `runtime.store` 读取/写入。
- 工具返回结构化 dict，等价于现有 `ToolResult.model_dump()`。

工具返回策略：

- 查询类工具返回 object，供模型读取字段。
- 写操作工具返回 object，并更新 state 中的 task_state/last_tool_results。
- 必要时使用 `Command(update=...)` 同步写入 state 和 ToolMessage。

写操作约束：

- `submit_after_sale` 不自动重试。
- 若后续需要重试，必须先在 service 层增加幂等键。

## 10. Runtime 设计

`run_agent()` 对外接口保持：

```python
async def run_agent(*, db, user, conversation_id, messages) -> AgentResult
```

内部变化：

1. 不再把最近 10 条 DB messages 作为完整 Agent 上下文。
2. 对新会话或无 checkpoint 会话，使用 DB messages 初始化 Agent 输入。
3. 对已有 checkpoint 会话，只传本轮新增 user message，历史由 checkpointer 恢复。
4. 每次 invoke 传：

```python
config = {"configurable": {"thread_id": str(conversation_id)}}
context = AgentContext(db=db, user_id=user.id, conversation_id=conversation_id)
```

5. 调用：

```python
result = await agent.ainvoke(
    {"messages": [HumanMessage(content=user_content)]},
    config=config,
    context=context,
)
```

6. 解析 `result["messages"]` 的最终 AIMessage、tool_calls 和 ToolMessage。
7. 生成现有 `AgentResult`。

为了减少 chat_service 重复职责，实施时需要调整 `process_agent_message()`：

- 当前先保存 user message，再从 DB 取最近 10 条传入 run_agent。
- 迁移后仍保存 user message，但 run_agent 只需要当前 message 和 conversation_id。
- 保留旧参数 `messages` 以兼容测试和评测 runner，内部只使用最后一条 user message。

## 11. System Prompt 与路由修正

迁移时同时收紧 prompt，解决 baseline-v2 暴露的问题：

1. 政策咨询优先 FAQ：
   - 问规则、条件、流程、时效、费用，调用 `search_faq_knowledge`。
   - 只有明确查询“我的订单/我的物流/我的售后状态”时才调用业务工具。
2. 多意图按必要性组合工具：
   - 个人状态 + 规则解释：业务工具 + FAQ。
   - 纯规则问题中出现“订单”不等于必须查订单。
3. out-of-scope 明确拒答：
   - 非电商客服范围不调 RAG。
4. RAG 答案必须基于 evidence：
   - 资料不足时说明未查到明确规则。
   - 不补充证据外流程、承诺或时效。
   - 使用知识库回答时强制附来源链接。

## 12. 评测与验收

### 12.1 单元测试

新增覆盖：

- MySQL checkpointer `aput/aget_tuple/alist/aput_writes/adelete_thread`。
- MySQL store `aput/aget/asearch/adelete/alist_namespaces`。
- `AgentContext` 不进入 tool schema。
- 工具可读取 `runtime.context`、`runtime.state`、`runtime.store`。
- `submit_after_sale` 不被自动重试。
- `run_agent()` 对外 `AgentResult` 兼容。
- 无 checkpoint 时能从当前 user message 启动。
- 有 checkpoint 时能通过 `thread_id` 记住上一轮上下文。
- legacy `conversation_memories` 可迁移到 store/checkpoint。

### 12.2 集成测试

覆盖场景：

- 多轮订单查询：第一轮列订单，第二轮“查第一个物流”能使用短期状态。
- 用户偏好跨会话：第一轮说“回答短一点”，新会话仍能读取长期偏好。
- 默认地址事实：写入长期 store 后后续可读取。
- FAQ 问题不误调订单工具。
- out-of-scope 不调 RAG。
- 售后提交缺少 reason 时不写操作。

### 12.3 回归测试

```bash
.venv-langchain/bin/python -m pytest -q
```

通过标准：

- 全量测试通过。
- 无新增未解释 warning。

### 12.4 在线答案级评测

迁移完成后用 baseline-v2 同口径跑：

```bash
EVAL_DATABASE_URL=mysql+aiomysql://root@localhost:3306/ecommerce_cs_eval \
.venv-langchain/bin/python scripts/rag_answer_eval.py \
  --reset-eval-db \
  --repetitions 3 \
  --concurrency 3 \
  --run-id langchain-agent-v1
```

验收关注：

- 执行错误率：0。
- 工具集合完全匹配率：不低于 baseline-v2 的 84.0%，目标 90%+。
- 误调率：低于 baseline-v2 的 14.0%。
- Quality Judge：不低于 baseline-v2。
- Faithfulness Judge：不低于 baseline-v2。
- latency P50/P95：记录并解释变化。
- checkpointer/store 写入错误：0。

## 13. 分阶段实施

方案 C 范围较大，必须分阶段交付。每一阶段都需要独立测试和提交。

### 阶段 1：依赖与数据模型

- 固定 Python 3.11 和 LangChain 1.x 依赖。
- 新增 checkpoint/store ORM 模型。
- 新增数据库初始化或迁移脚本。
- 实现 MySQL checkpointer 和 MySQL store 的最小 async 接口。

### 阶段 2：LangChain Agent skeleton

- 新增 `AgentContext` 和 `EcommerceAgentState`。
- 新增 `langchain_agent.py`。
- 使用 `InMemorySaver/InMemoryStore` 先跑通无数据库 smoke test。
- 再切到 MySQL checkpointer/store。

### 阶段 3：工具迁移

- 把五个业务工具改成 LangChain 1.x 可执行 tools。
- 工具返回继续兼容 `ToolResult`。
- 工具通过 runtime context/state/store 工作。

### 阶段 4：runtime 切换

- `run_agent()` 调用 `create_agent` 编译出的 agent。
- `chat_service` 调整为 checkpoint 驱动。
- 保留 legacy runtime 开关。

### 阶段 5：memory 迁移

- 实现 `conversation_memories` 到 store/checkpoint 的迁移脚本。
- 停止主链路后台写 `conversation_memories`。
- 通过 store 工具/中间件写长期记忆。

### 阶段 6：评测与调优

- 跑全量测试。
- 跑在线 answer eval。
- 根据路由和 faithfulness 结果调整 prompt/tool descriptions。

## 14. 风险与应对

### 14.1 自定义 MySQL checkpointer 风险

风险：LangGraph 官方生产示例主要是 Postgres；MySQL 需要自定义实现，接口细节容易出错。

应对：

- 先用 `InMemorySaver` 跑通 Agent skeleton。
- 再对照 `BaseCheckpointSaver` async 接口写 MySQL 实现。
- 为 checkpoint/writes/list/delete 建单元测试。
- 不把外部用户输入作为 checkpoint filter key。

### 14.2 双写状态不一致

风险：`messages` 表、checkpoint、store 同时存在，可能产生不一致。

应对：

- 明确主从职责：
  - checkpoint 是 Agent 短期状态主来源。
  - store 是长期记忆主来源。
  - messages 是 UI/审计转录。
- chat_service 只负责 user/agent 可见消息转录。
- 工具消息只进入 checkpoint，不进入 `messages`。

### 14.3 长期记忆污染

风险：模型把推测写入长期记忆，后续持续影响回答。

应对：

- 只允许明确用户偏好、用户事实、工具确认事实写入。
- 写入 store 的工具/中间件必须记录来源和时间。
- 评测加入“错误长期记忆不应被采用”的 case。

### 14.4 写操作重试

风险：`submit_after_sale` 被 middleware 重试导致重复提交。

应对：

- 写操作不配置自动 retry。
- 工具内部返回业务错误，不抛异常触发 retry。
- 后续若要 retry，先实现 service 幂等。

### 14.5 第三方 OpenAI 兼容端点

风险：`ChatOpenAI` 面向官方 OpenAI API 规范，第三方兼容端点可能不完整支持 tool calling。

应对：

- 只依赖标准 message content 和 tool_calls。
- 不依赖 provider-specific 字段。
- 保留 legacy runtime 开关。

## 15. 回滚策略

保留 legacy runtime：

- `AGENT_RUNTIME=langchain|legacy`
- 默认在迁移分支使用 `langchain`
- 生产合并前可按环境变量回滚

回滚条件：

- 在线评测执行错误率明显上升。
- 工具路由指标明显下降。
- checkpointer/store 出现不可恢复写入错误。
- 售后写操作出现重复提交风险。
- 模型端点不兼容 LangChain tool calling。

## 16. 成功标准

迁移完成后必须满足：

- Agent 主循环由 `langchain.agents.create_agent` 承担。
- 短期记忆由 MySQL-backed checkpointer 管理。
- 长期记忆由 MySQL-backed store 管理。
- 工具使用 `ToolRuntime` 访问 context/state/store。
- 现有 API 和 `AgentResult` 契约不破坏。
- RAG pipeline 保持稳定。
- `conversation_memories` 不再作为 Agent 主记忆来源。
- 全量测试通过。
- 新在线评测报告可与 baseline-v2 逐维度对比。
- 路由误调率下降，答案忠实度不下降。

