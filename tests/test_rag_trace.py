from app.rag.schemas import ContextSelection, RetrievalCandidate, RetrievalPlan, RetrievalTrace


def make_candidate(**updates):
    data = {
        "id": "chunk-1",
        "faq_id": "faq-1",
        "doc_type": "chunk",
        "chunk_index": 0,
        "chunk_count": 2,
        "category": "物流配送",
        "question": "生鲜商品可以拒收吗？",
        "text": "生鲜商品签收前需要检查商品状态，部分生鲜商品不支持无理由拒收。",
        "url": "https://example.com/faq-1",
        "dense_score": 0.82,
        "final_score": 0.91,
        "sources": ["dense_chunk"],
        "rerank_reasons": ["model_rerank:0.910000"],
    }
    data.update(updates)
    return RetrievalCandidate(**data)


def make_trace():
    plan = RetrievalPlan(
        raw_query="生鲜商品可以拒收吗？",
        normalized_query="生鲜商品可以拒收吗",
        category="物流配送",
        keywords=["生鲜", "拒收"],
        retrieval_queries=["生鲜商品可以拒收吗"],
        filters={"category": "物流配送"},
    )
    dense = make_candidate()
    selected = make_candidate(id="chunk-1", final_score=0.91)
    return RetrievalTrace(
        query="生鲜商品可以拒收吗？",
        analysis=plan,
        dense_chunk=[dense],
        merged=[dense],
        reranked=[selected],
        selection=ContextSelection(
            query="生鲜商品可以拒收吗？",
            contexts=[selected],
            coverage="partial",
            total_chars=len(selected.text),
        ),
        timings_ms={"planning": 1.0, "embedding": 2.0, "dense_chunk": 3.0, "model_rerank": 4.0, "total": 10.0},
    )


def test_trace_to_debug_payload_exposes_stage_tables():
    from app.rag.service import trace_to_debug_payload

    payload = trace_to_debug_payload(make_trace(), preview_chars=24)

    assert payload["query"] == "生鲜商品可以拒收吗？"
    assert payload["analysis"]["primary_query"] == "生鲜商品可以拒收吗"
    assert payload["trace_counts"] == {
        "dense_faq": 0,
        "dense_chunk": 1,
        "sparse": 0,
        "merged": 1,
        "reranked": 1,
        "selected": 1,
    }
    assert payload["timings_ms"]["model_rerank"] == 4.0
    assert payload["stages"]["dense_chunk"][0]["rank"] == 1
    assert payload["stages"]["dense_chunk"][0]["dense_score"] == 0.82
    assert payload["stages"]["reranked"][0]["final_score"] == 0.91
    assert payload["stages"]["selected"][0]["reasons"] == ["model_rerank:0.910000"]
    assert len(payload["stages"]["selected"][0]["content_preview"]) <= 24


def test_langsmith_tracing_skips_when_disabled(monkeypatch):
    from app.config import settings
    from app.rag.observability.langsmith import trace_rag_to_langsmith

    monkeypatch.setattr(settings, "LANGSMITH_TRACING", False)
    monkeypatch.setattr(settings, "LANGSMITH_API_KEY", None)

    trace_rag_to_langsmith(make_trace(), run_name="test.disabled")
