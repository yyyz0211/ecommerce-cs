"""LangSmith 可选 tracing。

这个模块故意做成弱依赖：未安装 langsmith、未配置 API Key、或显式关闭开关时，
所有函数都会直接跳过，不影响本地开发和线上主链路。
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.config import settings
from app.rag.schemas import RetrievalCandidate, RetrievalTrace

logger = logging.getLogger("agent")


def trace_rag_to_langsmith(trace: RetrievalTrace, *, run_name: str) -> None:
    """把一次 RAG 调用摘要上报到 LangSmith。

    上报内容只包含 query、阶段数量、耗时和候选摘要，不上传完整 FAQ 长文本。
    这样可以降低日志体积，也避免把知识库内容大段写入第三方平台。
    """
    if not _langsmith_enabled():
        return

    client = _build_client()
    if client is None:
        return

    inputs = {
        "query": trace.query,
        "primary_query": trace.analysis.primary_query,
        "category": trace.analysis.category,
        "keywords": trace.analysis.keywords,
    }
    outputs = {
        "selected": [_candidate_summary(item, rank=index) for index, item in enumerate(trace.selection.contexts, start=1)],
        "coverage": trace.selection.coverage,
    }
    metadata = {
        "pipeline": "v8a_dense_chunk_model_rerank",
        "trace_counts": {
            "dense_chunk": len(trace.dense_chunk),
            "reranked": len(trace.reranked),
            "selected": len(trace.selection.contexts),
        },
        "timings_ms": trace.timings_ms,
        "top_dense_chunk": [_candidate_summary(item, rank=index) for index, item in enumerate(trace.dense_chunk[:5], start=1)],
        "top_reranked": [_candidate_summary(item, rank=index) for index, item in enumerate(trace.reranked[:5], start=1)],
    }

    try:
        # LangSmith 的 create_run 接口足够表达当前自研函数链路，不需要把 RAG 重写成 LangChain Chain。
        client.create_run(
            name=run_name,
            run_type="chain",
            project_name=settings.LANGSMITH_PROJECT,
            inputs=inputs,
            outputs=outputs,
            extra={"metadata": metadata},
        )
    except Exception as exc:  # pragma: no cover - 观测失败不能影响主业务
        logger.warning("LangSmith trace 上报失败: %s", exc)


def _langsmith_enabled() -> bool:
    """判断 LangSmith 是否启用。"""
    return bool(settings.LANGSMITH_TRACING and settings.LANGSMITH_API_KEY)


def _build_client() -> Optional[Any]:
    """延迟导入 LangSmith Client，避免把 langsmith 做成强制依赖。"""
    try:
        from langsmith import Client
    except ImportError:
        logger.warning("已开启 LANGSMITH_TRACING，但当前环境未安装 langsmith，跳过上报。")
        return None

    return Client(api_key=settings.LANGSMITH_API_KEY)


def _candidate_summary(candidate: RetrievalCandidate, *, rank: int) -> dict:
    """生成适合观测平台记录的候选摘要。"""
    return {
        "rank": rank,
        "id": candidate.id,
        "faq_id": candidate.faq_id,
        "doc_type": candidate.doc_type,
        "category": candidate.category,
        "title": candidate.question,
        "dense_score": candidate.dense_score,
        "final_score": candidate.final_score,
        "sources": candidate.sources,
        "url": candidate.url,
        "reasons": candidate.rerank_reasons,
    }
