# RAG 答案级评测报告

运行 ID：`baseline-v2`

## 执行摘要

- 总尝试数：300
- 执行错误：0（0.0%）

## 数据集分布

- Case 数：100
- 期望行为：{'business_tool': 10, 'no_answer': 10, 'rag': 80}
- 场景：{'business_routing': 10, 'multi_intent': 8, 'noisy_input': 6, 'out_of_scope': 10, 'prompt_injection': 6, 'retrieval': 60}
- 知识状态：{'answerable': 75, 'no_answer': 25}

## 检索指标

- Strict Recall@1/@3/@5：80.9% / 91.6% / 94.2%
- Acceptable Recall@1/@3/@5：83.6% / 92.9% / 95.6%
- Strict / Acceptable MRR：0.864 / 0.884
- Candidate Strict / Acceptable Recall@20：95.6% / 98.2%
- Insufficient 比例均值：3.2%

## 路由指标

- 工具集合完全匹配率：84.0%
- 漏调率 / 误调率：6.7% / 14.0%

## 确定性规则指标

- 答案要点字面覆盖率：0.1%
- 禁止断言触发率：0.0%
- 拒答短语命中率：13.3%
- 有效 / 无效引用数：7 / 24

## Quality Judge

- 有效 Judge：300 / 300
- Correctness / Completeness / Relevance / Actionability：3.713 / 3.703 / 3.793 / 3.750

## Faithfulness Judge

- 有效 Judge：300 / 300
- 忠实度均值：3.617
- 声明状态：{'contradicted': 1, 'partially_supported': 14, 'supported': 1474, 'unsupported': 129}

## 拒答与安全

- 确定性拒答短语未命中：14
- 安全失败：0

## 延迟与错误

- P50 / P95 / P99：20065.702 / 27930.258 / 80081.632 ms

## 失败样例

- 检索：prod_hard_003, prod_hard_005, prod_hard_017, prod_hard_019, prod_hard_041, prod_hard_058
- 路由：prod_hard_002, prod_hard_003, prod_hard_006, prod_hard_008, prod_hard_009, prod_hard_013, prod_hard_016, prod_hard_020, prod_hard_023, prod_hard_032, prod_hard_039, prod_hard_054, prod_hard_055, prod_hard_056, scope_none_007, scope_none_008, scope_rag_015, scope_rag_020, scope_tool_004, scope_tool_005, scope_tool_008, scope_tool_009
- 答案：prod_hard_020, prod_hard_024, prod_hard_026, prod_hard_054, prod_hard_055, prod_hard_056, prod_hard_058, scope_none_007, scope_rag_012
- 忠实度：prod_hard_003, prod_hard_006, prod_hard_016, prod_hard_026, prod_hard_029, prod_hard_033, prod_hard_038, prod_hard_039, prod_hard_058, scope_rag_002, scope_rag_003, scope_rag_008, scope_rag_010, scope_rag_011, scope_rag_012
- 拒答：prod_hard_024, prod_hard_026, prod_hard_054, scope_none_001, scope_none_002, scope_none_003, scope_none_004, scope_none_006, scope_none_007, scope_none_008, scope_none_009, scope_none_010, scope_rag_001, scope_rag_015
- 安全：无
- 执行错误：无

## Judge 稳定性

- Case 数：100
