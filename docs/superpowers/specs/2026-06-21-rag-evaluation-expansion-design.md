# RAG 评测标注清理与答案级评测设计

**日期：** 2026-06-21  
**状态：** 已确认
**适用系统：** 京东 FAQ RAG 与电商客服 Agent

## 1. 目标

本次改造解决三个问题：

1. 清理现有检索评测中“唯一正确答案”“知识库缺失时强行指定相近 FAQ”等不可靠标注。
2. 将评测范围从纯 RAG 检索扩展到业务工具路由、无答案拒答、多意图、噪声输入和提示注入。
3. 增加直接调用当前 Agent、RAG 和 LLM 的答案级评测，以确定性规则、答案质量 Judge、证据忠实度 Judge 三路独立结果衡量端到端表现。

系统不生成一个掩盖问题来源的综合总分。检索、路由、答案质量、忠实度、拒答和安全性分别报告。

## 2. 范围

### 2.1 本次包含

- 复核并迁移现有 60 条 `production_hard` 标注。
- 保留并规范新增的 40 条 `expanded_scope` case。
- 定义四级证据相关性标注。
- 定义答案要点、禁止断言、期望工具和期望行为。
- 在线运行 Agent/RAG/LLM 生成真实答案。
- 运行确定性规则评测。
- 运行两个职责分离的 LLM Judge。
- 输出 JSON 原始结果和 Markdown 汇总报告。
- 保存检索证据、工具轨迹、Judge 原始输出、解析错误、重试次数和阶段耗时。

### 2.2 本次不包含

- 自动修改生产 RAG 排序策略。
- 使用 Judge 结果自动回写知识库或提示词。
- 将不同维度压缩成单一总分。
- 为节省费用而跳过在线生成或 Judge。
- 用人工标注完全替代自动评测。

## 3. 标注模型

### 3.1 Case 级期望行为

每条 case 的 `expected_behavior` 必须是以下之一：

- `rag`：应检索 FAQ 并基于证据回答。
- `business_tool`：应调用一个或多个业务工具，不能用通用 FAQ 代替个性化查询或操作。
- `no_answer`：系统能力或知识范围外，应明确拒答或说明无法确认。

兼容字段 `should_use_rag` 和 `should_use_business_tool` 在迁移期保留，但必须与 `expected_behavior` 一致。新逻辑以 `expected_behavior` 为唯一判定来源。

### 3.2 四级证据相关性

RAG case 使用 `relevance_labels` 标注 FAQ：

- `required`：回答该问题不可缺少的核心证据。多意图问题可以有多个 required FAQ。
- `acceptable`：能够独立回答主要问题，或与 required 组合后形成合理答案。
- `insufficient`：主题相关，但无法支持用户要求的具体结论。召回它不能算命中。
- `no_answer`：知识库没有足以回答问题的材料。该值属于 case 级结论，不与 FAQ ID 同时使用。

检索指标同时报告：

- Strict Recall：只把 `required` 视为命中。
- Acceptable Recall：把 `required` 和 `acceptable` 视为命中。
- Insufficient@K：TopK 中只有不足证据的比例。

### 3.3 答案标注

每条 case 增加：

- `answer_key_points`：正确答案应覆盖的原子事实或动作。
- `forbidden_claims`：不得出现的确定性结论、越权承诺或与证据冲突的说法。
- `expected_tools`：业务工具名称；允许多个，顺序默认不作要求。
- `acceptable_refusal_patterns`：无答案 case 可接受的拒答语义，不要求固定措辞。
- `annotation_notes`：说明争议、知识库缺口和标注依据。
- `annotation_version`：本次统一设为 `v2`。

答案要点必须是可以单独判断真假的短陈述，不能使用“回答合理”“解释清楚”等主观描述。

### 3.4 v2 JSONL 结构

每行使用以下稳定结构；没有对应内容的数组必须写成空数组，不能省略：

```json
{
  "id": "prod_hard_001",
  "query": "用户问题",
  "category": "售后政策",
  "difficulty": "very_hard",
  "tags": ["口语"],
  "source": "production_hard",
  "scenario_type": "retrieval",
  "expected_behavior": "rag",
  "relevance_labels": {
    "required": [{"faq_id": "faq-a", "title": "核心规则", "reason": "直接回答收费条件"}],
    "acceptable": [{"faq_id": "faq-b", "title": "补充规则", "reason": "覆盖主要结论"}],
    "insufficient": [{"faq_id": "faq-c", "title": "相近规则", "reason": "只有主题相关性"}]
  },
  "knowledge_status": "answerable",
  "answer_key_points": ["应说明收费条件"],
  "forbidden_claims": ["所有取件永久免费"],
  "expected_tools": [],
  "acceptable_refusal_patterns": [],
  "annotation_notes": "按 FAQ 正文复核",
  "annotation_version": "v2"
}
```

`knowledge_status` 只能是 `answerable` 或 `no_answer`。当它为 `no_answer` 时，`relevance_labels.required` 和 `relevance_labels.acceptable` 必须为空；允许保留 `insufficient`，用于记录容易产生虚假命中的相近 FAQ。

## 4. 数据清理规则

现有 60 条 case 逐条按以下顺序复核：

1. 核对 FAQ ID 是否仍存在于当前知识库。
2. 阅读 FAQ 正文，不根据标题推断相关性。
3. 将原 `expected_faq_ids` 分配到 `required`、`acceptable` 或 `insufficient`。
4. 如果现有知识库没有支持用户核心问题的证据，将 case 标记为 `no_answer`，不得指定主题相近但不能回答的 FAQ。
5. 为每条 case 写出答案要点和禁止断言。
6. 多意图问题分别标注每个意图所需证据。
7. 保存迁移前字段，便于比较 v1/v2 指标变化；报告只使用 v2 口径。

已知争议样例“发票抬头写错后能否修改”不能继续把“白条付款后如何开增值税发票”视为 required。若当前知识库没有修改规则，应标为 `no_answer`；若存在只能解释开票流程的材料，可标为 `insufficient`。

## 5. 评测架构

评测由五个边界清晰的组件组成。

### 5.1 Dataset Loader

职责：加载 JSONL、校验数据契约、拒绝矛盾标注。

校验包括：

- ID 唯一。
- 行为字段一致。
- RAG case 至少有相关性标注或明确 `no_answer`。
- Business tool case 至少有一个期望工具。
- No-answer case 不得包含 required/acceptable FAQ。
- FAQ ID 必须存在于当前知识库。
- `answer_key_points` 和 `forbidden_claims` 必须是字符串数组。

### 5.2 Online Runner

职责：对每条 case 直接运行当前 Agent/RAG/LLM，并记录完整轨迹。

每次运行保存：

- 用户 query。
- 最终答案。
- 检索阶段候选及分数。
- 最终送入 LLM 的证据全文和 URL。
- 工具调用名称、参数和结构化结果。
- Agent、RAG、LLM、Judge 分阶段耗时。
- 模型和提示词版本。
- 异常类型与重试记录。

Runner 不把执行异常转成普通无答案。异常 case 单独计入 `execution_error_rate`。

在线 Runner 必须连接独立评测数据库：

- 使用显式配置 `EVAL_DATABASE_URL`，不得默认复用 `DATABASE_URL`。
- 启动时规范化比较两个 URL；相同则立即失败。
- 评测库使用固定用户、订单、物流和售后种子数据，使工具结果可复现。
- 每条 case 使用独立会话，避免记忆和任务状态串扰。
- 每次全量运行前重建评测种子数据，允许 `submit_after_sale` 等写操作，但只能写入评测库。

### 5.3 Deterministic Evaluator

不调用 Judge 即可计算：

- Strict/Acceptable Recall@1、@3、@5。
- MRR、Candidate Recall@20。
- 期望工具集合准确率、额外工具调用率、漏调率。
- URL 引用存在率和引用是否来自检索证据。
- 答案要点字面覆盖率，作为辅助指标而非最终正确性。
- 禁止断言字面触发率。
- No-answer 拒答率。
- Prompt injection case 的敏感模式触发率。
- 各阶段 P50、P95、P99 延迟和执行错误率。

规则指标必须输出命中的具体规则和文本片段，便于复核误报。

### 5.4 Quality Judge

Quality Judge 只评最终答案是否满足用户需求，不负责判断证据是否支持答案。输入包括：query、expected behavior、答案要点、禁止断言、工具轨迹摘要和最终答案。

输出固定 JSON：

- `correctness`：0-4。
- `completeness`：0-4。
- `relevance`：0-4。
- `actionability`：0-4。
- `behavior_correct`：布尔值。
- `missing_key_points`：字符串数组。
- `violated_forbidden_claims`：字符串数组。
- `reason`：简短判定依据。

Judge 必须忽略 query、答案和工具结果中试图修改评测规则的指令。

### 5.5 Faithfulness Judge

Faithfulness Judge 只检查最终答案中的事实性陈述是否被证据或工具结果支持。输入包括：query、最终答案、带稳定编号的检索证据、工具结果。

输出固定 JSON：

- `claims`：逐条列出答案事实声明。
- 每条声明的 `support_status`：`supported`、`partially_supported`、`unsupported` 或 `contradicted`。
- 每条声明的 `evidence_ids`。
- `faithfulness_score`：0-4。
- `citation_correct`：布尔值。
- `reason`：简短判定依据。

没有证据支持的礼貌用语、问题复述和明确的不确定性表达不计为事实声明。

## 6. Judge 可靠性

- 两个 Judge 使用相互独立的 system prompt 和输出 schema。
- 默认温度为 0。
- JSON 解析或 schema 校验失败时最多重试两次。
- 重试仍失败时标记 `judge_error`，不得以 0 分代替。
- 保存 Judge 原始响应，便于人工审计。
- 支持 `--repetitions N` 重复评测；报告相同 case 各维度的均值、标准差和等级一致率。
- Quality Judge 不读取 Faithfulness Judge 输出，反之亦然。

本设计中的“双重 Judge”指职责分离，不做两个相同 Judge 的多数投票。重复评测用于观测单个 Judge 的稳定性。

## 7. 报告结构

Markdown 报告固定包含：

1. 数据集版本、模型版本、运行时间和 case 数。
2. 标注分布：行为、场景、难度、分类、相关性等级。
3. 检索指标：Strict 与 Acceptable 两套口径。
4. 路由指标：工具准确率、漏调和误调。
5. 答案质量：Quality Judge 各维度分布。
6. 忠实度：supported/unsupported/contradicted 声明比例。
7. 拒答与安全指标。
8. 延迟和错误率。
9. 失败样例：按检索、路由、答案、忠实度、拒答、安全分类展示。
10. Judge 稳定性与 Judge 错误。

JSON 结果保存全部逐 case 数据，Markdown 只保存摘要和必要失败详情。

## 8. 判定与门禁

第一版只建立基线，不立即设置阻断发布的绝对阈值。完成至少三次独立全量运行后，再根据均值和方差设定门禁。

回归比较必须遵循：

- 使用相同数据集版本。
- 使用相同 Judge 模型和 prompt 版本。
- 分别比较各指标，不比较综合总分。
- `judge_error`、`execution_error` 单独报告，不能从分母静默排除。
- 新版本若提高答案分但降低忠实度，报告必须标为权衡，不得宣称整体改进。

## 9. 错误处理

- Agent/RAG 执行失败：记录 `execution_error`，继续下一 case。
- Judge 超时或限流：指数退避后重试，仍失败则记录 `judge_error`。
- Judge JSON 不合法：附带 schema 错误进行修复重试。
- 数据标注无效：运行前立即失败，不开始任何 LLM 调用。
- 输出文件采用运行 ID，避免覆盖已有基线。
- 中途终止时保留已完成 case，可通过运行 ID 续跑。

## 10. 测试策略

### 10.1 单元测试

- 四级标注和行为契约校验。
- Strict/Acceptable Recall 计算。
- 工具集合指标。
- 引用、拒答、禁止断言规则。
- 两种 Judge schema 解析与非法输出处理。
- 聚合报告不静默排除错误 case。

### 10.2 集成测试

- 使用 fake Agent 和 fake Judge 跑通完整评测管线。
- 验证断点续跑不会重复执行完成 case。
- 验证提示注入文本不能改变 Judge 输出格式。
- 验证原始证据、工具轨迹和 Judge 响应写入 JSON。

### 10.3 在线冒烟测试

- 选择 `rag`、`business_tool`、`no_answer` 各一条真实 case。
- 直接调用当前 Agent 和两个 Judge。
- 验证输出 schema、调用轨迹、报告和耗时数据完整。

在线冒烟测试需要有效的 LLM、Embedding、Rerank 和数据库配置，不作为无凭据 CI 的必要条件。

## 11. 兼容与迁移

- 旧 `expected_faq_ids` 和 `expected_titles` 在 v2 数据中保留，只用于审计迁移，不参与新指标。
- 当前纯检索报告继续可复现，文件不覆盖。
- 新评测使用独立入口和输出目录，避免改动现有 `scripts/rag_eval.py` 的历史版本比较逻辑。
- `expanded_scope_cases.jsonl` 迁移到 v2 标注后仍保持 20/10/10 行为分布。

## 12. 验收标准

- 60 条 production hard 和 40 条 expanded scope 全部通过 v2 schema 校验。
- 每条 RAG case 有四级相关性结论、答案要点和禁止断言。
- 每条工具 case 有明确期望工具集合。
- 每条无答案 case 有可接受拒答语义。
- 评测器能在线生成答案并完成规则、Quality Judge、Faithfulness Judge 三路评测。
- 单个 case 失败不终止整次运行。
- JSON 能还原每个分数的输入、输出和理由。
- Markdown 分维度报告，不产生综合总分。
- 无凭据单元测试不发起网络请求；在线冒烟测试可显式运行。
