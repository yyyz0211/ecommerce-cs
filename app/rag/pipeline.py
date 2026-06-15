"""RAG 主管道：V8a Dense Chunk + 模型重排。"""

from __future__ import annotations

from typing import Optional

from app.rag.indexing.embeddings import embed_query
from app.rag.planning.planner import plan_query
from app.rag.reranking.model import rerank_candidates_with_model
from app.rag.retrieval.dense import retrieve_dense_chunks
from app.rag.schemas import ContextSelection, RetrievalTrace


async def run_rag_pipeline(
    query: str,
    *,
    category: Optional[str] = None,
    top_k: int = 3,
    dense_top_k: int = 20,
    sparse_top_k: int = 20,
    max_context_chars: int = 2400,
) -> RetrievalTrace:
    """执行 V8a：query planning -> Dense Chunk topN -> 模型 rerank。

    sparse_top_k 和 max_context_chars 保留在函数签名中，是为了兼容已有调用方。
    V8a 主链路不再使用 BM25、Fusion、Rule Rerank 或额外 Evidence Selection。
    """
    plan = plan_query(query, category=category)
    query_embedding = await embed_query(plan.primary_query)
    dense_chunk = retrieve_dense_chunks(
        plan,
        query_embedding,
        top_k=dense_top_k,
    )
    reranked = rerank_candidates_with_model(plan.primary_query, dense_chunk)
    selected = reranked[:top_k]
    total_chars = sum(len(candidate.text) for candidate in selected)
    selection = ContextSelection(
        query=query,
        contexts=selected,
        coverage="none" if not selected else "partial",
        total_chars=total_chars,
    )

    return RetrievalTrace(
        query=query,
        analysis=plan,
        dense_faq=[],
        dense_chunk=dense_chunk,
        sparse=[],
        merged=dense_chunk,
        reranked=reranked,
        selection=selection,
    )
