"""把用户问题转换成可执行检索计划。"""

from __future__ import annotations

from typing import Optional

from app.rag.planning.analyzer import analyze_query
from app.rag.planning.rewriter import rewrite_query_with_llm
from app.rag.schemas import RetrievalPlan


def plan_query(query: str, *, category: Optional[str] = None) -> RetrievalPlan:
    """生成纯规则检索计划，保留给同步调用方和单元测试使用。"""
    analysis = analyze_query(query, category=category)
    return _build_plan(analysis)


async def plan_query_async(query: str, *, category: Optional[str] = None) -> RetrievalPlan:
    """生成检索计划；开启配置时优先使用 LLM 改写 query。"""
    analysis = analyze_query(query, category=category)
    rewrite = await rewrite_query_with_llm(analysis)
    if rewrite:
        # LLM 只增强检索表达，不覆盖 raw/normalized，便于 trace 回看原始输入。
        analysis = analysis.model_copy(
            update={
                "rewrite_query": rewrite["rewrite_query"],
                "category": rewrite.get("category") or analysis.category,
                "keywords": rewrite.get("keywords") or analysis.keywords,
            }
        )
    return _build_plan(analysis)


def _build_plan(analysis) -> RetrievalPlan:
    """把 query analysis 转成后续召回阶段使用的稳定计划。"""
    retrieval_query = analysis.rewrite_query or analysis.normalized_query or analysis.raw_query
    filters = {"category": analysis.category} if analysis.category else {}
    return RetrievalPlan(
        **analysis.model_dump(),
        retrieval_queries=[retrieval_query],
        filters=filters,
    )
