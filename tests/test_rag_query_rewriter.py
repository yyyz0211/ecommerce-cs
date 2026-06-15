import pytest


@pytest.mark.asyncio
async def test_async_planner_uses_llm_rewrite_when_available(monkeypatch):
    from app.config import settings
    from app.rag.planning.planner import plan_query_async

    async def fake_rewrite(analysis):
        return {
            "rewrite_query": "生鲜商品变质后是否可以拒收、退货或申请售后",
            "keywords": ["生鲜", "变质", "拒收", "退货", "售后"],
            "category": "售后政策",
        }

    monkeypatch.setattr(settings, "RAG_QUERY_REWRITE_ENABLED", True)
    monkeypatch.setattr("app.rag.planning.planner.rewrite_query_with_llm", fake_rewrite)

    plan = await plan_query_async("生鲜变质了能不能不要了")

    assert plan.rewrite_query == "生鲜商品变质后是否可以拒收、退货或申请售后"
    assert plan.primary_query == "生鲜商品变质后是否可以拒收、退货或申请售后"
    assert plan.retrieval_queries == ["生鲜商品变质后是否可以拒收、退货或申请售后"]
    assert plan.category == "售后政策"
    assert plan.keywords == ["生鲜", "变质", "拒收", "退货", "售后"]


@pytest.mark.asyncio
async def test_async_planner_falls_back_to_rule_analysis_when_llm_returns_none(monkeypatch):
    from app.config import settings
    from app.rag.planning.planner import plan_query_async

    async def fake_rewrite(analysis):
        return None

    monkeypatch.setattr(settings, "RAG_QUERY_REWRITE_ENABLED", True)
    monkeypatch.setattr("app.rag.planning.planner.rewrite_query_with_llm", fake_rewrite)

    plan = await plan_query_async("生鲜商品可以拒收吗？")

    assert plan.rewrite_query is None
    assert plan.primary_query == "生鲜商品可以拒收吗"
    assert plan.retrieval_queries == ["生鲜商品可以拒收吗"]


def test_parse_rewrite_payload_keeps_only_valid_fields():
    from app.rag.planning.rewriter import parse_rewrite_payload

    payload = parse_rewrite_payload(
        '{"rewrite_query":" 生鲜变质后是否可以申请售后 ","category":"售后政策","keywords":["生鲜","售后","售后",""]}'
    )

    assert payload == {
        "rewrite_query": "生鲜变质后是否可以申请售后",
        "category": "售后政策",
        "keywords": ["生鲜", "售后"],
    }
