# 京东 FAQ RAG 版本评测报告

生成时间：2026-06-15 16:52:31

## 评测口径

当前报告只评测线上主链路 V9：在 V8 Dense Chunk top20 + 模型 rerank 前增加 LLM query rewrite。

为降低 API 请求次数，同一个 query 文本的 embedding 会在评测脚本内复用。该缓存不改变召回结果，只影响脚本执行耗时。因此报告中的耗时用于观察评测运行成本，不应直接等同于线上端到端延迟。

| 版本 | 定义 |
| --- | --- |
| RAG-V0 Keyword Baseline | 最简单关键词匹配基线：直接用 query 和 FAQ 标题/正文的词重合排序。 |
| RAG-V1 BM25 FAQ | 只在 FAQ 级文档上做中文 BM25 检索。 |
| RAG-V2 Dense Chunk | 只使用 Chunk 级向量召回，并按 dense score 排序。 |
| RAG-V3 Dense FAQ + Dense Chunk | 同时使用 FAQ 级和 Chunk 级向量召回，并按 dense score 排序。 |
| RAG-V4 Dense + BM25 Hybrid | 把 Dense 和 BM25 候选池合并后按原始分数排序。 |
| RAG-V5 Hybrid + Fusion | 使用 Dense + BM25 混合召回，并用 RRF/Fusion 融合排序。 |
| RAG-V6 Hybrid + Fusion + Rule Rerank | 在混合召回和 Fusion 后加入规则重排。 |
| RAG-V7 Planning + Dense/BM25 Light Boost | 加入 query planning，Dense 主排序，BM25 只做轻量同 FAQ boost。 |
| RAG-V8 Dense Chunk + Model Rerank | 使用 Dense Chunk top20 作为候选池，再用模型 rerank 重排。 |
| RAG-V9 LLM Query Rewrite + V8 Rerank | 当前主链路：在 V8 Dense Chunk top20 + 模型 rerank 前增加 LLM query rewrite。 |

## 数据与索引

| 项目 | 数量 |
| --- | --- |
| 评测 suite | production_like |
| 评测 case | 60 |
| 实际入库 FAQ 文档 | 334 |
| Chunk 文档 | 385 |
| Chroma FAQ 向量 | 334 |
| Chroma Chunk 向量 | 385 |
| 应走业务工具 case | 0 |

### 评测集分布

| 分类 | case 数 |
| --- | --- |
| 售后政策 | 15 |
| 支付发票 | 15 |
| 物流配送 | 15 |
| 账户管理 | 15 |

| 难度 | case 数 |
| --- | --- |
| very_hard | 60 |

| 来源 | case 数 |
| --- | --- |
| production_hard | 60 |

## 总体结果

| 版本 | Recall@1 | Recall@3 | Recall@5 | MRR | Category@1 | No Result | Avg Eval Time |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RAG-V0 Keyword Baseline | 46.7% | 60.0% | 71.7% | 0.556 | 81.7% | 0.0% | 619.4 ms |
| RAG-V1 BM25 FAQ | 48.3% | 63.3% | 66.7% | 0.563 | 81.7% | 0.0% | 2.1 ms |
| RAG-V2 Dense Chunk | 70.0% | 86.7% | 90.0% | 0.786 | 96.7% | 0.0% | 25.6 ms |
| RAG-V3 Dense FAQ + Dense Chunk | 70.0% | 83.3% | 86.7% | 0.758 | 96.7% | 0.0% | 32.7 ms |
| RAG-V4 Dense + BM25 Hybrid | 48.3% | 63.3% | 66.7% | 0.541 | 81.7% | 0.0% | 31.6 ms |
| RAG-V5 Hybrid + Fusion | 63.3% | 78.3% | 80.0% | 0.698 | 96.7% | 0.0% | 34.7 ms |
| RAG-V6 Hybrid + Fusion + Rule Rerank | 55.0% | 66.7% | 73.3% | 0.621 | 86.7% | 0.0% | 33.8 ms |
| RAG-V7 Planning + Dense/BM25 Light Boost | 65.0% | 80.0% | 83.3% | 0.728 | 88.3% | 0.0% | 70.7 ms |
| RAG-V8 Dense Chunk + Model Rerank | 81.7% | 90.0% | 95.0% | 0.866 | 100.0% | 0.0% | 1688.2 ms |
| RAG-V9 LLM Query Rewrite + V8 Rerank | 75.0% | 90.0% | 93.3% | 0.829 | 95.0% | 0.0% | 4086.7 ms |

## 相邻版本变化

| 版本 | Recall@1 变化 | Recall@3 变化 | MRR 变化 |
| --- | --- | --- | --- |
| RAG-V0 Keyword Baseline | - | - | - |
| RAG-V1 BM25 FAQ | +1.7 pp | +3.3 pp | +0.007 |
| RAG-V2 Dense Chunk | +21.7 pp | +23.3 pp | +0.223 |
| RAG-V3 Dense FAQ + Dense Chunk | +0.0 pp | -3.3 pp | -0.029 |
| RAG-V4 Dense + BM25 Hybrid | -21.7 pp | -20.0 pp | -0.217 |
| RAG-V5 Hybrid + Fusion | +15.0 pp | +15.0 pp | +0.157 |
| RAG-V6 Hybrid + Fusion + Rule Rerank | -8.3 pp | -11.7 pp | -0.077 |
| RAG-V7 Planning + Dense/BM25 Light Boost | +10.0 pp | +13.3 pp | +0.107 |
| RAG-V8 Dense Chunk + Model Rerank | +16.7 pp | +10.0 pp | +0.139 |
| RAG-V9 LLM Query Rewrite + V8 Rerank | -6.7 pp | +0.0 pp | -0.037 |

## 分分类结果

### RAG-V0 Keyword Baseline

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 46.7% | 60.0% | 0.539 |
| 支付发票 | 15 | 46.7% | 60.0% | 0.572 |
| 物流配送 | 15 | 60.0% | 80.0% | 0.717 |
| 账户管理 | 15 | 33.3% | 40.0% | 0.397 |

### RAG-V1 BM25 FAQ

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 60.0% | 73.3% | 0.667 |
| 支付发票 | 15 | 40.0% | 66.7% | 0.533 |
| 物流配送 | 15 | 66.7% | 73.3% | 0.717 |
| 账户管理 | 15 | 26.7% | 40.0% | 0.336 |

### RAG-V2 Dense Chunk

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 66.7% | 80.0% | 0.733 |
| 支付发票 | 15 | 53.3% | 80.0% | 0.661 |
| 物流配送 | 15 | 93.3% | 100.0% | 0.967 |
| 账户管理 | 15 | 66.7% | 86.7% | 0.783 |

### RAG-V3 Dense FAQ + Dense Chunk

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 66.7% | 80.0% | 0.722 |
| 支付发票 | 15 | 53.3% | 66.7% | 0.619 |
| 物流配送 | 15 | 93.3% | 100.0% | 0.956 |
| 账户管理 | 15 | 66.7% | 86.7% | 0.733 |

### RAG-V4 Dense + BM25 Hybrid

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 60.0% | 73.3% | 0.644 |
| 支付发票 | 15 | 40.0% | 66.7% | 0.506 |
| 物流配送 | 15 | 66.7% | 73.3% | 0.702 |
| 账户管理 | 15 | 26.7% | 40.0% | 0.311 |

### RAG-V5 Hybrid + Fusion

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 73.3% | 80.0% | 0.780 |
| 支付发票 | 15 | 40.0% | 73.3% | 0.533 |
| 物流配送 | 15 | 93.3% | 100.0% | 0.967 |
| 账户管理 | 15 | 46.7% | 60.0% | 0.511 |

### RAG-V6 Hybrid + Fusion + Rule Rerank

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 60.0% | 73.3% | 0.672 |
| 支付发票 | 15 | 33.3% | 53.3% | 0.477 |
| 物流配送 | 15 | 86.7% | 93.3% | 0.900 |
| 账户管理 | 15 | 40.0% | 46.7% | 0.433 |

### RAG-V7 Planning + Dense/BM25 Light Boost

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 53.3% | 80.0% | 0.656 |
| 支付发票 | 15 | 46.7% | 73.3% | 0.622 |
| 物流配送 | 15 | 93.3% | 93.3% | 0.933 |
| 账户管理 | 15 | 66.7% | 73.3% | 0.700 |

### RAG-V8 Dense Chunk + Model Rerank

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 73.3% | 86.7% | 0.800 |
| 支付发票 | 15 | 73.3% | 86.7% | 0.806 |
| 物流配送 | 15 | 100.0% | 100.0% | 1.000 |
| 账户管理 | 15 | 80.0% | 86.7% | 0.860 |

### RAG-V9 LLM Query Rewrite + V8 Rerank

| 分类 | case 数 | Recall@1 | Recall@3 | MRR |
| --- | --- | --- | --- | --- |
| 售后政策 | 15 | 73.3% | 80.0% | 0.767 |
| 支付发票 | 15 | 73.3% | 86.7% | 0.813 |
| 物流配送 | 15 | 86.7% | 100.0% | 0.933 |
| 账户管理 | 15 | 66.7% | 93.3% | 0.802 |

## 当前主链路未命中样例

| case | query | 期望 FAQ | 首条结果 | 首条分类 |
| --- | --- | --- | --- | --- |
| prod_hard_001 | 取件不是都免费吗，为什么退个东西还要我出运费 | 京东自营上门取件收费标准及收费方式；关于京东自营商品售后服务运费说明修订公开意见征集 | 食品、保健品类商品退换货细则（三方） | 售后政策 |
| prod_hard_003 | 售后入口灰了点不了，是不是过时间就完全没办法了 | 我的商品是否可以退换货？为什么我的商品无法退货？；为什么我不能退换货？ | 第三方商品“坏损包退”服务说明 | 售后政策 |
| prod_hard_005 | 不是质量问题，只是不想要了，拆了包装还能七天退吗 | 京东自营商品7天无理由退货标准；7天无理由退货规则说明（自营） | 家具、厨具、家装类商品售后服务细则（自营） | 售后政策 |
| prod_hard_017 | 微信不够钱，剩下的能不能白条或者银行卡补上 | 什么是组合支付？；支持哪些支付方式组合？ | 我的余额/白条怎么查看？ | 账户管理 |
| prod_hard_026 | 发漂写错抬头了，电子票还能改吗 | 使用京东白条付款后，如何开增值税发票？ | 使用支票支付，如何填写抬头？ | 支付发票 |
| prod_hard_058 | 证件快过期了，实名信息要不要重新弄 | 身份证有效期到期怎么办？ | 实名认证目前支持哪些证件？ | 账户管理 |

## 复现命令

```bash
python3 scripts/rag_eval.py --suite production_like
```

机器可读原始结果保存在 `data/rag_eval/production_hard_v9_llm_rewrite_results.json`。
