from app.rag.reranking.model import DashScopeRerankClient, rerank_candidates_with_model
from app.rag.schemas import RetrievalCandidate


def candidate(faq_id: str, text: str = "答案"):
    return RetrievalCandidate(
        id=f"chunk:{faq_id}",
        faq_id=faq_id,
        doc_type="chunk",
        category="售后政策",
        question=f"问题 {faq_id}",
        text=text,
        url=f"https://example.com/{faq_id}",
        dense_score=0.7,
        sources=["dense_chunk"],
    )


def test_dashscope_rerank_client_posts_expected_payload():
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "output": {
                    "results": [
                        {"index": 1, "relevance_score": 0.91},
                        {"index": 0, "relevance_score": 0.32},
                    ]
                }
            }

    class FakeHttpClient:
        def post(self, url, *, headers, json, timeout):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            captured["timeout"] = timeout
            return FakeResponse()

    client = DashScopeRerankClient(
        api_key="test-key",
        endpoint="https://dashscope.example/rerank",
        model="gte-rerank-v2",
        http_client=FakeHttpClient(),
    )

    scores = client.rerank("怎么退货", ["退货规则", "发票规则"])

    assert scores == [(1, 0.91), (0, 0.32)]
    assert captured["url"] == "https://dashscope.example/rerank"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"] == {
        "model": "gte-rerank-v2",
        "input": {"query": "怎么退货", "documents": ["退货规则", "发票规则"]},
        "parameters": {"return_documents": False},
    }


def test_model_rerank_reorders_candidates_and_records_scores():
    class FakeClient:
        def rerank(self, query, documents):
            assert query == "怎么退货"
            assert len(documents) == 2
            return [(1, 0.95), (0, 0.2)]

    first = candidate("first", "发票规则")
    second = candidate("second", "退货规则")

    ranked = rerank_candidates_with_model("怎么退货", [first, second], client=FakeClient())

    assert [item.faq_id for item in ranked] == ["second", "first"]
    assert ranked[0].final_score == 0.95
    assert ranked[0].rerank_reasons == ["model_rerank:0.950000"]
