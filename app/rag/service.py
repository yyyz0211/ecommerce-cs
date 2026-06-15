"""RAG 工具的服务层辅助函数。"""

from __future__ import annotations

from typing import Optional

from app.rag.observability.langsmith import trace_rag_to_langsmith
from app.rag.pipeline import run_rag_pipeline
from app.rag.schemas import RetrievalCandidate, RetrievalTrace


def candidate_to_debug_item(candidate: RetrievalCandidate, *, rank: int, preview_chars: int = 180) -> dict:
    """把候选结果压缩成适合调试页面展示的结构。

    注意：这里保留的是 content_preview，不直接返回完整长文本，避免 debug
    接口和 LangSmith 日志过大；需要完整文本时仍然可以通过普通 matches 查看。
    """
    final_score = candidate.final_score
    if final_score is None:
        final_score = candidate.fusion_score
    if final_score is None:
        final_score = candidate.dense_score
    if final_score is None:
        final_score = candidate.sparse_score

    return {
        "rank": rank,
        "id": candidate.id,
        "faq_id": candidate.faq_id,
        "doc_type": candidate.doc_type,
        "chunk_index": candidate.chunk_index,
        "chunk_count": candidate.chunk_count,
        "title": candidate.question,
        "category": candidate.category,
        "url": candidate.url,
        "section_title": candidate.section_title,
        "dense_score": candidate.dense_score,
        "sparse_score": candidate.sparse_score,
        "fusion_score": candidate.fusion_score,
        "final_score": final_score,
        "sources": candidate.sources,
        "keywords": candidate.keywords,
        "matched_keywords": candidate.matched_keywords,
        "reasons": candidate.rerank_reasons,
        "content_preview": _preview(candidate.text, preview_chars),
    }


def trace_to_debug_payload(trace: RetrievalTrace, *, preview_chars: int = 180) -> dict:
    """把完整 RetrievalTrace 转成稳定 JSON，供 API、CLI、LangSmith 复用。"""
    analysis = trace.analysis.model_dump()
    analysis["primary_query"] = trace.analysis.primary_query

    return {
        "query": trace.query,
        "analysis": analysis,
        "trace_counts": {
            "dense_faq": len(trace.dense_faq),
            "dense_chunk": len(trace.dense_chunk),
            "sparse": len(trace.sparse),
            "merged": len(trace.merged),
            "reranked": len(trace.reranked),
            "selected": len(trace.selection.contexts),
        },
        "timings_ms": trace.timings_ms,
        "stages": {
            "dense_chunk": [
                candidate_to_debug_item(item, rank=index, preview_chars=preview_chars)
                for index, item in enumerate(trace.dense_chunk, start=1)
            ],
            "reranked": [
                candidate_to_debug_item(item, rank=index, preview_chars=preview_chars)
                for index, item in enumerate(trace.reranked, start=1)
            ],
            "selected": [
                candidate_to_debug_item(item, rank=index, preview_chars=preview_chars)
                for index, item in enumerate(trace.selection.contexts, start=1)
            ],
        },
        "selection": trace.selection.model_dump(),
    }


async def search_faq_knowledge(
    query: str,
    *,
    category: Optional[str] = None,
    top_k: int = 3,
    min_score: Optional[float] = None,
) -> dict:
    """检索 FAQ 知识库，并返回可 JSON 序列化的数据。"""
    trace = await run_rag_pipeline(query, top_k=top_k, category=category)
    trace_rag_to_langsmith(trace, run_name="rag.search_faq_knowledge")
    contexts = trace.selection.contexts
    if min_score is not None:
        contexts = [item for item in contexts if item.final_score is not None and item.final_score >= min_score]
    return {
        "query": trace.query,
        "analysis": trace.analysis.model_dump(),
        "coverage": trace.selection.coverage,
        "trace_counts": {
            "dense_faq": len(trace.dense_faq),
            "dense_chunk": len(trace.dense_chunk),
            "sparse": len(trace.sparse),
            "merged": len(trace.merged),
            "reranked": len(trace.reranked),
            "selected": len(contexts),
        },
        "matches": [
            {
                "id": item.id,
                "faq_id": item.faq_id,
                "doc_type": item.doc_type,
                "title": item.question,
                "category": item.category,
                "content": item.text,
                "url": item.url,
                "score": item.final_score,
                "sources": item.sources,
                "keywords": item.keywords,
                "matched_keywords": item.matched_keywords,
                "reasons": item.rerank_reasons,
            }
            for item in contexts
        ],
    }


async def debug_faq_knowledge(
    query: str,
    *,
    category: Optional[str] = None,
    top_k: int = 3,
    dense_top_k: int = 20,
    preview_chars: int = 180,
) -> dict:
    """执行一次 RAG 调试检索，返回完整阶段 trace。"""
    trace = await run_rag_pipeline(
        query,
        category=category,
        top_k=top_k,
        dense_top_k=dense_top_k,
    )
    trace_rag_to_langsmith(trace, run_name="rag.debug_faq_knowledge")
    return trace_to_debug_payload(trace, preview_chars=preview_chars)


def _preview(text: str, limit: int) -> str:
    """生成单行文本预览，保证表格展示稳定。"""
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: max(limit - 3, 0)] + "..."
