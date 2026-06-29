# LangChain Agent 全量迁移设计

**日期：** 2026-06-29  
**状态：** 待确认  
**适用系统：** 电商客服 Agent、业务工具、FAQ RAG、答案级评测  
**目标分支：** `langchain`

## 1. 背景

当前 Agent 已经使用 LangGraph 自定义 ReAct 循环，但模型调用仍然是裸 `AsyncOpenAI`：

- `app/agent/core/graph.py` 手写 `call_llm_node`、OpenAI message 转换、tool schema 转换和 tool loop。
- `app/agent/tools/ecommerce.py` 使用 `langchain_core.tools.tool` 声明工具，但工具实际执行由自定义 `execute_tool()` 分发。
- `app/agent/core/runtime.py` 对 service 层暴露稳定 `AgentResult`。
- `app/services/chat_service.py` 负责会话落库、最近消息加载、Agent 调用、回复保存和后台 memory 更新。
- `app/rag/service.py` 和 `app/rag/pipeline.py` 作为 FAQ 知识库工具被 Agent 调用。

这套架构可控，但“Agent harness”基本是自研的。全量迁移的目标是把主 Agent loop、工具调用、运行时上下文和中间件能力迁移到 LangChain 1.x 的标准 Agent harness，同时保留现有业务 service、RAG pipeline、memory_service 和评测系统。

## 2. 版本基线

本迁移以新建的 Python 3.11 环境为基线：

```text
Python 3.11.15
langchain==1.3.11
langchain-openai==1.3.3
langchain-core==1.4.8
langgraph==1.2.6
openai==2.44.0
```

依赖文件：

- `requirements.txt`：保留现有生产依赖。
- `requirements-langchain.txt`：迁移环境专用依赖锁定文件。

不在 Python 3.9 环境中做全量迁移。原因是 LangChain 1.x 和 `langchain-openai` 1.x 已要求 Python `>=3.10`，继续停留在 Python 3.9 只能选择旧版 Agent API，后续维护成本更高。

参考依据：

- LangChain Agent 由 model、tools、system prompt 和 middleware 组成，`create_agent` 是当前高层 Agent harness。
- LangChain tools 可通过 `ToolRuntime` 读取 `runtime.context`、`runtime.state`、store、stream writer 和执行信息。
- `ChatOpenAI` 属于 `langchain-openai`，支持 `.bind_tools()` 和 OpenAI tool calling；它面向官方 OpenAI API 规范，使用第三方兼容端点时不能依赖非标准响应字段。

官方文档：

- https://docs.langchain.com/oss/python/langchain/agents
- https://docs.langchain.com/oss/python/langchain/tools
- https://docs.langchain.com/oss/python/integrations/chat/openai

## 3. 迁移目标

### 3.1 必须达到

1. 主 Agent 使用 `langchain.agents.create_agent` 构建。
2. 主模型使用 `langchain_openai.ChatOpenAI`，配置继续来自 `app.config.settings`。
3. 业务工具改造成 LangChain 1.x tool，工具通过 `ToolRuntime` 获取 `db`、`user_id` 和 `conversation_id`。
4. service 层接口保持稳定：`run_agent(...) -> AgentResult` 不破坏 `chat_service`、评测 runner 和现有 API。
5. 保留现有 `ToolResult`、`ToolCallRecord`、`TaskState` 数据契约，避免评测和业务层重写。
6. 保留现有 RAG pipeline，不把 RAG 检索逻辑迁入 LangChain retriever。
7. 迁移后完整测试通过，并用 baseline-v2 指标对比：
   - 工具集合完全匹配率不能明显下降。
   - answer quality 和 faithfulness 不能明显下降。
   - 执行错误率保持 0 或有明确可解释原因。

### 3.2 不做

1. 不把订单、物流、售后 service 重写为 LangChain chain。
2. 不把 Chroma/RAG pipeline 改成 LangChain Retriever。
3. 不引入 Deep Agents、subagent、filesystem middleware 或长期 memory store。
4. 不在第一版启用 LangGraph checkpointer 持久化会话历史；现有 MySQL conversation/message 仍是唯一会话持久化来源。
5. 不改变前端 API 响应结构。

## 4. 可选方案

### 方案 A：保守 LangChain 化

保留现有 LangGraph 自定义图，只把 `AsyncOpenAI` 替换成 `ChatOpenAI.bind_tools()`。

优点：

- 改动小。
- 风险低。
- 现有工具执行和 task_state 基本不变。

缺点：

- 不符合“全量 LangChain Agent 迁移”的目标。
- 仍然保留大量自研 Agent loop。
- 中间件、ToolRuntime、标准 Agent harness 用不上。

### 方案 B：推荐方案，LangChain Agent harness + 现有业务边界

使用 `langchain.agents.create_agent` 作为主 Agent loop。工具迁移到 LangChain 1.x tools，通过 `ToolRuntime[AgentContext]` 获取运行时上下文；runtime 层继续把 LangChain 输出转换成现有 `AgentResult`。

优点：

- 符合全量迁移目标。
- 业务 service、RAG pipeline、评测系统可以保留。
- 能使用 `ToolCallLimitMiddleware`、`ModelRetryMiddleware`、`ToolRetryMiddleware` 等标准中间件。
- `db` 和 `user_id` 不进入模型可见参数，降低工具 schema 污染。

缺点：

- 需要重写 tool 声明和 runtime 解析逻辑。
- 需要重新校验 tool call trace 格式。
- 需要处理 LangChain 1.x 和现有 `langchain_core` 0.3.x API 差异。

### 方案 C：激进重构，LangChain + checkpointer + store + memory

把会话历史、短期记忆、长期记忆和工具状态都迁入 LangChain/LangGraph persistence。

优点：

- 更贴近 LangChain 原生能力。
- 后续可扩展流式输出、human-in-the-loop、长期 memory store。

缺点：

- 与当前 MySQL conversation/message/memory 模型重复。
- 迁移范围过大。
- 容易引入双写、状态不一致和评测不可复现问题。

### 推荐

采用方案 B。它是真正的全量 Agent 迁移，但不把业务系统和 RAG 系统一起重写。Agent harness 迁到 LangChain，业务边界保持稳定。

## 5. 目标架构

迁移后的运行链路：

```mermaid
flowchart TD
  A["chat_service.process_agent_message"] --> B["加载最近消息 + 会话 memory"]
  B --> C["runtime.run_agent"]
  C --> D["构造 AgentContext(db, user_id, conversation_id, memory)"]
  D --> E["LangChain create_agent"]
  E --> F["ChatOpenAI"]
  E --> G["LangChain tools"]
  G --> H["业务 service / RAG service"]
  E --> I["返回 messages"]
  I --> J["解析 reply/tool_calls"]
  J --> K["reduce_task_state"]
  K --> L["AgentResult"]
  L --> M["chat_service 保存回复和 memory"]
```

核心变化：

- `app/agent/core/graph.py` 不再承担手写 ReAct loop。
- `app/agent/core/runtime.py` 仍是 service 层入口，但内部调用 LangChain Agent。
- `app/agent/tools/ecommerce.py` 拆分为“工具声明”和“业务执行适配”两层。
- `db/user_id/conversation_id` 通过 `AgentContext` 进入 `ToolRuntime.context`，不暴露给模型。

## 6. 组件设计

### 6.1 `AgentContext`

新增运行时上下文模型，建议放在 `app/agent/schemas/context.py`。

字段：

- `db: AsyncSession`
- `user_id: int`
- `conversation_id: int`
- `memory: dict[str, str]`

设计原则：

- `AgentContext` 是每次 invoke 的运行时上下文，不进入 message history。
- 不启用 checkpointer 时，它不会被持久化。
- 工具只能通过 `runtime.context` 读取它，模型看不到这些字段。
- `db` 不进入 LangChain state，避免序列化和 checkpoint 风险。

### 6.2 LangChain Agent Factory

新增 `app/agent/core/langchain_agent.py`。

职责：

1. 创建 `ChatOpenAI`：
   - `model=settings.LLM_MODEL`
   - `api_key=settings.OPENAI_API_KEY`
   - `base_url=settings.OPENAI_BASE_URL`
2. 创建 LangChain agent：
   - `create_agent(model=model, tools=AGENT_TOOLS, system_prompt=..., context_schema=AgentContext, middleware=[...])`
3. 缓存 agent 实例。

中间件第一版只启用稳定、必要的控制：

- `ModelRetryMiddleware(max_retries=2)`：模型瞬时错误重试。
- `ToolRetryMiddleware(max_retries=0 或 1)`：默认不盲目重试有副作用工具；只对只读工具可配置重试。
- `ToolCallLimitMiddleware(run_limit=4, exit_behavior="continue")`：替代当前 `MAX_TOOL_ITERATIONS=4`。
- `ModelCallLimitMiddleware(run_limit=5, exit_behavior="end")`：防止循环过长。

不启用 PII、human-in-the-loop、store、checkpointer。它们不是本次迁移目标。

### 6.3 System Prompt 和 Memory 注入

当前 `_format_memory_for_prompt()` 继续保留，但位置从 `graph.py` 移到更明确的 prompt 构造模块，例如 `app/agent/prompts.py` 或 `app/agent/core/prompting.py`。

第一版采用静态 `system_prompt` 字符串，每次调用前拼接：

```text
{SYSTEM_PROMPT}

[会话记忆]
...

当前用户 ID：{user_id}。
```

原因：

- 现有 memory_service 已经负责摘要和任务状态持久化。
- service 层每次只传最近 10 条消息，memory 仍由 DB 加载。
- 不需要先引入 LangChain memory/checkpointer。

后续如果需要更原生的动态 prompt，再迁移到 LangChain middleware。

### 6.4 工具迁移

当前工具是“声明函数 + execute_tool 分发”。迁移后改成真正可执行的 LangChain tools。

保留工具名称：

- `query_orders`
- `query_order_detail`
- `query_logistics`
- `submit_after_sale`
- `search_faq_knowledge`

每个工具签名只暴露模型应该填写的业务参数。例如：

```python
@tool
async def query_order_detail(order_id: str, runtime: ToolRuntime[AgentContext]) -> dict:
    ...
```

`runtime` 是保留参数名，LangChain 会注入并从工具 schema 中隐藏。工具内部调用现有 service：

- `runtime.context.db`
- `runtime.context.user_id`
- `runtime.context.conversation_id`

工具返回值采用结构化 dict，内容等价于当前 `ToolResult.model_dump()`：

```json
{
  "ok": true,
  "tool": "query_order_detail",
  "message": "...",
  "data": {...},
  "task_patch": {...}
}
```

这样模型仍能读取 `message/data`，runtime 也能从 ToolMessage 中恢复 `ToolResult`。

### 6.5 工具错误处理

保持现有错误语义：

- 业务错误返回 `ok=false`，不抛出异常。
- `AppError` 转成 `error_code=exc.code`。
- 未知异常转成 `TOOL_EXECUTION_ERROR`。

第一版不让 LangChain middleware 把业务输入错误自动重试。原因：

- `submit_after_sale` 是写操作，重试可能产生重复申请。
- 订单不存在、参数缺失这类错误应交给模型向用户解释，而不是自动换参数。

可以对只读工具增加后续优化：

- `query_orders`
- `query_order_detail`
- `query_logistics`
- `search_faq_knowledge`

这些工具可在明确幂等的前提下启用有限重试。

### 6.6 Runtime 输出解析

`run_agent()` 对外接口保持不变。

迁移后 `run_agent()` 负责：

1. 把 DB messages 转成 LangChain messages。
2. 加载 memory，构造 system prompt。
3. 构造 `AgentContext`。
4. 调用 LangChain agent：

```python
result = await agent.ainvoke(
    {"messages": lc_messages},
    context=agent_context,
)
```

5. 从 `result["messages"]` 提取：
   - 最后一条 AIMessage 作为最终回复。
   - AIMessage.tool_calls 作为工具调用记录。
   - ToolMessage.content 作为工具结果。
6. 调用 `reduce_task_state()` 生成 `TaskState`。
7. 返回现有 `AgentResult`。

`parse_tool_calls_from_messages()` 和 `parse_tool_results_from_messages()` 需要适配 LangChain 1.x 的 ToolMessage 内容格式，但最终数据结构不变。

### 6.7 TaskState

第一版继续使用当前规则状态机：

- `reduce_task_state()`
- `ToolResult.task_patch`
- `TaskStage`
- `TaskIntent`
- `TaskStatus`

不把 task_state 迁入 LangChain structured output。原因：

- 当前 task_state 是后端业务状态，不是给用户看的模型输出。
- 由工具结果和规则生成更稳定。
- 如果让模型直接生成 task_state，会引入额外不确定性。

### 6.8 会话记忆

第一版保留当前 memory_service：

- `get_conversation_memory()`
- `save_task_state()`
- `save_memory_background()`
- LLM summary 压缩
- preference/fact 规则抽取

不启用 LangChain checkpointer 的原因：

- 当前 MySQL 已经保存 message history。
- 当前 service 每次显式传最近 10 条消息，行为可控。
- checkpointer 会引入第二套会话状态，需要额外设计一致性。

后续若要迁入 LangChain memory，必须单独设计：

- MySQL checkpointer 或 LangGraph checkpoint saver。
- 与现有 `Conversation` / `Message` 表的主从关系。
- 旧会话迁移策略。

## 7. 文件边界

### 7.1 新增文件

- `app/agent/schemas/context.py`  
  定义 `AgentContext`。

- `app/agent/core/langchain_agent.py`  
  构建和缓存 LangChain agent，封装 model、tools、middleware。

- `tests/test_langchain_agent_runtime.py`  
  覆盖 runtime 和 LangChain agent 的无外部 LLM 行为，可用 fake model 或 monkeypatch agent。

- `tests/test_langchain_agent_tools.py`  
  覆盖 ToolRuntime context 注入、工具返回 `ToolResult` 兼容格式、写操作不自动重试。

### 7.2 修改文件

- `app/agent/core/runtime.py`  
  从调用 `get_agent_graph().ainvoke()` 改为调用 LangChain agent。

- `app/agent/core/graph.py`  
  第一阶段保留为兼容/回滚入口，最终可删除或标记 deprecated。

- `app/agent/tools/ecommerce.py`  
  从声明型工具改成 LangChain 1.x 可执行工具；保留底层业务执行 helper。

- `app/agent/schemas/results.py`  
  适配 LangChain 1.x ToolMessage 解析。

- `app/agent/prompts.py`  
  收紧工具路由规则和 RAG 引用规则。

- `requirements.txt` / `requirements-langchain.txt`  
  最终如果决定 Python 3.11 成为主线，需把 LangChain 1.x 依赖合并进生产依赖。

### 7.3 不修改

- `app/services/order_service.py`
- `app/services/after_sale_service.py`
- `app/services/memory_service.py`
- `app/rag/pipeline.py`
- `app/rag/service.py`
- `app/evaluation/*`

这些文件只在测试发现兼容问题时做最小修补。

## 8. Prompt 与路由修正

迁移不能只换框架，还要处理 baseline-v2 暴露的路由问题。

当前失败集中在：

- FAQ 政策问题误调订单工具。
- out-of-scope 问题误进 RAG。
- RAG 答案引用不稳定。
- 答案会补充证据中没有的细节。

迁移时 prompt 应做同步收紧：

1. 明确“政策咨询”和“个人数据查询”边界：
   - 用户问规则、条件、流程、时效、费用时优先 `search_faq_knowledge`。
   - 只有用户明确要查“我的订单/我的物流/我的售后状态”时才调业务工具。
2. 多意图问题按必要性调用工具：
   - 个人订单状态 + 规则解释：业务工具 + FAQ。
   - 纯规则问题中提到“订单”不等于必须查订单。
3. 知识库回答必须基于工具返回：
   - 资料不足时说“我暂时没有查到明确规则”。
   - 不补充证据外的承诺、流程或时效。
4. 使用知识库回答时强制附来源链接。

这部分属于迁移内的必要行为修正，因为全量 Agent 迁移会改变 tool calling 行为；不收紧 prompt 会导致评测对比难以解释。

## 9. 测试与验收

### 9.1 单元测试

必须覆盖：

- LangChain 版本和 import smoke test。
- `AgentContext` 不暴露到工具 schema。
- 每个工具在 ToolRuntime context 下能调用原 service helper。
- `ToolResult` JSON 在 ToolMessage 中可 round-trip。
- `run_agent()` 返回的 `AgentResult` 字段兼容现有 service。
- 工具调用上限生效。
- 写操作工具不会被自动重试。

### 9.2 集成测试

必须覆盖：

- 查订单列表。
- 查订单详情。
- 查物流。
- 提交售后缺少参数时不提交。
- FAQ 查询返回 RAG evidence。
- out-of-scope 问题不调业务工具。

### 9.3 回归测试

迁移完成后执行：

```bash
.venv-langchain/bin/python -m pytest -q
```

通过标准：

- 全量测试通过。
- 无新增未解释 warning。

### 9.4 答案级评测

用 baseline-v2 同口径跑一次新 Agent：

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
- 工具集合完全匹配率：不低于 baseline-v2 的 84.0%，目标提升到 90% 以上。
- 误调率：低于 baseline-v2 的 14.0%。
- Quality Judge：不低于 baseline-v2。
- Faithfulness Judge：不低于 baseline-v2，目标减少 unsupported claims。
- P50/P95 延迟：记录变化；允许因 LangChain middleware 有小幅增加，但必须可解释。

## 10. 风险与应对

### 10.1 Python 版本风险

风险：项目原环境是 Python 3.9，LangChain 1.x 要求 Python 3.10+。

应对：

- 迁移环境使用 `.venv-langchain`。
- 文档和依赖明确 Python 3.11。
- 最终合并前决定是否把项目主 Python 基线升级为 3.11。

### 10.2 ToolRuntime 上下文风险

风险：`db` 是运行时对象，不适合序列化或 checkpoint。

应对：

- `db` 只放在 `AgentContext`。
- 第一版不启用 checkpointer。
- 不把 `db` 写入 state、message、ToolMessage 或 LangSmith metadata。

### 10.3 第三方 OpenAI 兼容端点风险

风险：`ChatOpenAI` 面向官方 OpenAI API 规范，第三方端点的非标准字段可能被丢弃。

应对：

- 只依赖标准 chat completion、tool calling、message content。
- 不依赖 provider-specific reasoning 字段。
- 保留可回滚到裸 OpenAI SDK 的边界。

### 10.4 工具 trace 格式变化

风险：LangChain 1.x ToolMessage、AIMessage.tool_calls 格式与当前解析假设不完全一致。

应对：

- 为 `parse_tool_calls_from_messages()` 增加 LangChain 1.x fixture。
- 保持 `ToolCallRecord` 对外契约不变。
- 评测 runner 继续基于 `AgentResult.tool_calls`，不直接读取 LangChain 原始对象。

### 10.5 写操作重试风险

风险：`submit_after_sale` 如果被自动重试，可能重复提交。

应对：

- 写操作不启用自动 retry。
- 工具内部仍按当前逻辑返回业务错误。
- 后续如需幂等，必须先在 service 层增加幂等键。

## 11. 回滚策略

迁移应保留旧 Agent 图一段时间：

- 新 runtime 默认调用 LangChain Agent。
- 保留旧 `get_agent_graph()` 和 `call_llm_node()`，但标记为 legacy。
- 增加配置开关，例如 `AGENT_RUNTIME=langchain|legacy`。

回滚条件：

- 新 Agent 在线评测执行错误率明显高于旧版。
- 工具路由指标明显下降。
- 写操作出现重复提交风险。
- 生产环境模型端点不兼容 `ChatOpenAI` tool calling。

## 12. 实施顺序建议

1. 先加测试，固定现有 `AgentResult` 和 tool trace 契约。
2. 新增 `AgentContext` 和 LangChain tool 版本，但不切 runtime。
3. 新增 `langchain_agent.py`，用 fake model 做 smoke test。
4. 切换 `run_agent()` 到 LangChain Agent。
5. 保留 legacy runtime 开关。
6. 跑全量测试。
7. 跑在线 answer eval，和 baseline-v2 对比。
8. 根据评测结果收紧 prompt 和工具描述。
9. 确认稳定后删除或归档 legacy graph。

## 13. 成功标准

本迁移完成后，系统应满足：

- Agent 主循环由 LangChain 1.x `create_agent` 承担。
- 工具通过 LangChain 1.x `ToolRuntime` 获取运行时上下文。
- service 层和 API 层不需要感知 Agent 框架变化。
- RAG pipeline 和业务 service 保持稳定。
- 现有测试全部通过。
- 新在线评测报告能和 baseline-v2 逐维度对比。
- 路由误调率下降，答案忠实度不下降。

