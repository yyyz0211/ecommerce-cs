# 电商智能客服系统

一个面向电商售后、物流、支付发票、账户管理场景的智能客服项目。项目后端基于 FastAPI，结合 LangGraph Agent、结构化业务工具和京东 FAQ RAG 知识库，实现对话式客服问答、订单/售后工具调用和知识库检索。

当前 RAG 主链路已经收敛为：

```text
用户问题
  ↓
Query Planning
  ↓
Dense Chunk Top20
  ↓
DashScope gte-rerank-v2 模型重排
  ↓
返回 TopK FAQ 证据
```

## 功能特性

- 用户注册、登录、JWT 鉴权
- 订单查询、物流查询、订单取消
- 售后申请、售后进度查询
- 基于 LangGraph 的客服 Agent
- 会话记忆与任务状态管理
- 京东帮助中心 FAQ 数据爬取、清洗、切分、入库
- Chroma 向量知识库
- DashScope embedding + rerank
- RAG 评测集、评测报告和失败样例 trace

## 技术栈

| 模块 | 技术 |
|---|---|
| Web API | FastAPI |
| ORM | SQLAlchemy 2.0 async |
| 数据库 | MySQL |
| Agent | LangGraph / LangChain Core |
| 向量库 | Chroma |
| 分词/关键词 | jieba |
| Embedding | DashScope OpenAI-compatible API |
| Rerank | DashScope `gte-rerank-v2` |
| 前端 | React + Vite |
| 测试 | pytest |

## 项目结构

```text
.
├── app/
│   ├── main.py                 # FastAPI 入口
│   ├── config.py               # 环境配置
│   ├── routers/                # API 路由
│   ├── services/               # 业务服务
│   ├── models/                 # SQLAlchemy 模型
│   ├── agent/                  # LangGraph Agent
│   └── rag/                    # RAG 主链路
│       ├── pipeline.py         # 当前 V8 主链路
│       ├── retrieval/          # Dense 检索
│       ├── reranking/          # 模型 rerank
│       ├── indexing/           # 数据加载、向量库、关键词
│       └── schemas.py          # RAG 数据结构
├── scripts/
│   ├── crawl_jd_faq.py         # 爬取京东 FAQ
│   ├── clean_jd_faq.py         # 清洗 FAQ
│   ├── build_jd_faq_chroma.py  # 构建 Chroma 向量库
│   ├── rag_eval.py             # RAG 评测
│   └── rag_debug_query.py      # RAG 调试
├── data/
│   └── rag_eval/               # 当前评测集与报告
├── frontend/                   # React 前端
├── tests/                      # 单元测试
└── requirements.txt
```

## 快速开始

### 1. 安装依赖

建议使用 Python 3.9。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 配置环境变量

复制示例配置：

```bash
cp .env.example .env
```

至少需要配置：

```env
DATABASE_URL=mysql+aiomysql://root@localhost:3306/ecommerce_cs

EMBEDDING_API_KEY=你的阿里云DashScope Key
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v3

RERANK_API_KEY=你的阿里云DashScope Key
RERANK_MODEL=gte-rerank-v2
RERANK_ENDPOINT=https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank

LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=my-project-rag
```

如果 `RERANK_API_KEY` 不配置，默认复用 `EMBEDDING_API_KEY`。
`LANGSMITH_TRACING` 默认关闭；开启并配置 API Key 后，会记录 RAG 调用摘要和阶段耗时。

### 3. 启动后端

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

或：

```bash
./run.sh
```

访问：

```text
http://localhost:8000
```

API 文档：

```text
http://localhost:8000/docs
```

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

## 构建 RAG 知识库

如果你需要从零构建京东 FAQ 知识库，可以按下面流程执行。

### 1. 爬取 FAQ

```bash
python3 scripts/crawl_jd_faq.py \
  --per-category-limit 100 \
  --output data/jd_faq.jsonl \
  --csv-output data/jd_faq.csv
```

目标分类：

- 售后政策
- 物流配送
- 支付发票
- 账户管理

### 2. 清洗数据

```bash
python3 scripts/clean_jd_faq.py
```

### 3. 构建关键词数据

```bash
python3 scripts/build_jd_faq_keyword_vocab.py
python3 scripts/annotate_jd_faq_keywords.py
```

### 4. 构建 Chroma 向量库

```bash
python3 scripts/build_jd_faq_chroma.py
```

本地 Chroma 索引目录为：

```text
data/chroma/
```

该目录已在 `.gitignore` 中忽略，可通过脚本重新生成。

## 当前 RAG 主链路

核心实现位于：

```text
app/rag/pipeline.py
```

当前采用 V8：

```text
Query Planning
  ↓
Dense Chunk Top20
  ↓
DashScope gte-rerank-v2
  ↓
TopK Evidence
```

设计取舍：

- 不再把 BM25 放入主排序，避免高频泛词干扰
- 不再召回 FAQ 级向量，避免粗粒度文档干扰 chunk 排序
- 不再使用规则重排，避免分类误判被规则放大
- 使用 Dense Chunk + 模型 rerank 作为检索重排主体
- V9 保留为评测对照版本：在 V8 前增加 LLM query rewrite，但当前效果弱于 V8，不作为主链路开启

## RAG 评测

当前只保留最新一次高难评测数据：

```text
data/rag_eval/production_hard_cases.jsonl
data/rag_eval/production_hard_v9_llm_rewrite_report.md
data/rag_eval/production_hard_v9_llm_rewrite_results.json
data/rag_eval/production_hard_v9_trace.md
```

运行评测：

```bash
python3 scripts/rag_eval.py \
  --cases data/rag_eval/production_hard_cases.jsonl \
  --faq-input data/jd_faq_clean_keywords.jsonl \
  --chunks-input data/jd_faq_chunks_keywords.jsonl \
  --output data/rag_eval/production_hard_v9_llm_rewrite_report.md \
  --json-output data/rag_eval/production_hard_v9_llm_rewrite_results.json \
  --trace-output data/rag_eval/production_hard_v9_trace.md
```

当前高难评测结果：

| 指标 | 数值 |
|---|---:|
| Recall@1 | 81.7% |
| Recall@3 | 90.0% |
| Recall@5 | 95.0% |
| MRR | 0.866 |
| Category@1 | 100.0% |
| 平均评测耗时 | 1671.2 ms |

除 60 条纯检索高难集外，仓库还包含一组独立的端到端范围集：

```text
data/rag_eval/expanded_scope_cases.jsonl
```

该数据集包含 40 条 case：20 条 RAG、10 条业务工具路由、10 条无答案，覆盖多意图、错别字/口语、提示注入、业务路由和范围外请求。它不会并入现有 Recall 趋势，避免把工具路由或拒答问题错误统计为检索失败。`expected_behavior`、`expected_tools` 和 `scenario_type` 字段用于后续 Agent 端到端评测。

### 答案级端到端评测

答案级评测使用清理后的 v2 标注，分别输出确定性规则指标、Quality Judge 和 Faithfulness Judge，不合并为单一总分：

```text
data/rag_eval/production_hard_cases_v2.jsonl
data/rag_eval/expanded_scope_cases_v2.jsonl
```

评测会真实调用 Agent、RAG、Embedding、Rerank 和两个 LLM Judge。业务工具可能产生写操作，因此必须配置独立评测数据库；程序会拒绝与 `DATABASE_URL` 指向相同数据库的配置。

```bash
EVAL_DATABASE_URL=mysql+aiomysql://root@localhost:3306/ecommerce_cs_eval \
python3 scripts/rag_answer_eval.py --reset-eval-db --repetitions 3
```

常用参数：

- `--limit N`：只运行前 N 条。
- `--resume RUN_ID`：从已有 checkpoint 续跑。
- `--retry-errors`：续跑时重新执行失败 case。
- `--judge-model MODEL`：覆盖 Judge 模型。

每次运行输出到 `data/rag_eval/answer_runs/<run-id>/`：

- `checkpoint.jsonl`：逐 case 原子落盘，可用于续跑。
- `results.json`：完整证据、工具轨迹、规则指标和 Judge 原始结果。
- `report.md`：检索、路由、答案质量、忠实度、拒答、安全、延迟和错误摘要。

## RAG 调试

可以使用 CLI 查看单条 query 的检索链路：

```bash
python3 scripts/rag_debug_query.py "登录密码忘了怎么改"
```

也可以使用前端 trace 面板：

```text
http://localhost:5173/rag-debug
```

或直接调用后端接口：

```text
POST /api/rag/debug
```

评测失败样例 trace：

```text
data/rag_eval/production_hard_v9_trace.md
```

trace 用于观察：

- Dense 是否召回正确 FAQ
- rerank 是否把正确 FAQ 排到前面
- 最终 TopK 是否包含期望答案
- 每个阶段的耗时是否异常

## 运行测试

```bash
pytest -q
```

当前测试覆盖：

- RAG pipeline
- Dense 检索
- 模型 rerank
- 评测脚本
- 数据集合法性
- Agent / memory / service 相关逻辑

## API 概览

| 模块 | 路径示例 |
|---|---|
| 认证 | `/api/auth/register`, `/api/auth/login` |
| 用户 | `/api/users/me` |
| 订单 | `/api/orders`, `/api/orders/{id}`, `/api/orders/{id}/logistics` |
| 售后 | `/api/after-sales`, `/api/after-sales/{id}` |
| 对话 | `/api/chat/session`, `/api/chat/message` |
| RAG 调试 | `/api/rag/debug` |

启动后可在 Swagger 中查看完整接口：

```text
http://localhost:8000/docs
```

## 注意事项

- `.env` 包含密钥，不要提交到 GitHub
- `data/chroma/` 是本地向量索引，不提交，可重新构建
- rerank API 是外部服务，真实请求会产生耗时和费用
- 当前项目是学习/作品集项目，生产上线前还需要补充缓存、降级、限流和监控

## 后续优化方向

- rerank 结果缓存
- rerank API 失败降级到 Dense 排序
- 低置信度时才触发 rerank，降低平均延迟
- 扩充无答案和业务工具路由评测集
- 将 trace 数据持久化，形成长期可对比的 RAG 质量看板
