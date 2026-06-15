import argparse

from app.rag.schemas import RetrievalCandidate
from scripts.rag_eval import (
    EVAL_VERSIONS,
    EvalCase,
    apply_suite_defaults,
    build_trace_report,
    compute_case_metrics,
    keyword_overlap_score,
    load_eval_cases,
)


def candidate(faq_id: str, *, dense_score=None, sparse_score=None, category="物流配送"):
    return RetrievalCandidate(
        id=f"faq:{faq_id}",
        faq_id=faq_id,
        doc_type="faq",
        category=category,
        question=f"问题 {faq_id}",
        text=f"答案 {faq_id}",
        url=f"https://example.com/{faq_id}",
        dense_score=dense_score,
        sparse_score=sparse_score,
        sources=[],
    )


def test_eval_versions_are_ordered_from_baseline_to_current():
    assert [version.key for version in EVAL_VERSIONS] == [
        "rag_v0_keyword",
        "rag_v1_bm25_faq",
        "rag_v2_dense_chunk",
        "rag_v3_dense_faq_chunk",
        "rag_v4_dense_bm25_hybrid",
        "rag_v5_hybrid_fusion",
        "rag_v6_hybrid_fusion_rule_rerank",
        "rag_v7_current",
        "rag_v8_dense_chunk_model_rerank",
        "rag_v9_llm_rewrite_v8_rerank",
    ]


def test_compute_case_metrics_records_recall_mrr_and_category():
    metrics = compute_case_metrics(
        expected_faq_ids={"target"},
        expected_category="物流配送",
        candidates=[
            candidate("other", category="物流配送"),
            candidate("target", category="售后政策"),
        ],
    )

    assert metrics.hit_at_1 == 0
    assert metrics.hit_at_3 == 1
    assert metrics.hit_at_5 == 1
    assert metrics.mrr == 0.5
    assert metrics.category_hit_at_1 == 1
    assert metrics.first_hit_rank == 2


def test_keyword_overlap_score_rewards_query_terms_in_question_and_text():
    good = candidate("good")
    good = good.model_copy(update={"question": "生鲜商品可以拒收吗", "text": "生鲜暂不支持拒收"})
    weak = candidate("weak")
    weak = weak.model_copy(update={"question": "如何开发票", "text": "发票开具规则"})

    assert keyword_overlap_score("生鲜商品拒收", good) > keyword_overlap_score("生鲜商品拒收", weak)


def test_production_like_suite_uses_independent_default_paths():
    args = argparse.Namespace(
        suite="production_like",
        cases=None,
        output=None,
        json_output=None,
    )

    apply_suite_defaults(args)

    assert args.cases.name == "production_hard_cases.jsonl"
    assert args.output.name == "production_hard_v9_llm_rewrite_report.md"
    assert args.json_output.name == "production_hard_v9_llm_rewrite_results.json"


def test_explicit_paths_override_suite_defaults(tmp_path):
    args = argparse.Namespace(
        suite="production_like",
        cases=tmp_path / "custom_cases.jsonl",
        output=tmp_path / "custom_report.md",
        json_output=tmp_path / "custom_results.json",
    )

    apply_suite_defaults(args)

    assert args.cases == tmp_path / "custom_cases.jsonl"
    assert args.output == tmp_path / "custom_report.md"
    assert args.json_output == tmp_path / "custom_results.json"


def test_load_eval_cases_accepts_production_like_metadata(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text(
        '{"id":"p1","query":"钱啥时候退回来","category":"支付发票","expected_faq_ids":["x"],'
        '"expected_titles":["退款的时效是多久？"],"difficulty":"hard","tags":["口语化"],'
        '"source":"synthetic_production_like","should_use_rag":true,"should_use_business_tool":false}\n',
        encoding="utf-8",
    )

    cases = load_eval_cases(path)

    assert cases[0].source == "synthetic_production_like"
    assert cases[0].should_use_rag is True
    assert cases[0].should_use_business_tool is False


def test_build_trace_report_includes_each_rag_stage():
    case = EvalCase(
        id="case-1",
        query="登录密码忘了",
        category="账户管理",
        expected_faq_ids=["login-password"],
        expected_titles=["如何修改登陆密码？"],
        difficulty="hard",
        tags=["账户"],
    )
    trace = {
        "case_id": "case-1",
        "query": "登录密码忘了",
        "expected_titles": ["如何修改登陆密码？"],
        "plan": {
            "primary_query": "登录密码忘了",
            "category": "账户管理",
            "keywords": ["登录密码"],
        },
        "dense_top5": [{"rank": 1, "faq_id": "login-password", "title": "如何修改登陆密码？"}],
        "model_rerank_top5": [{"rank": 1, "faq_id": "pay-password", "title": "如何找回支付密码？"}],
        "selection_top5": [{"rank": 1, "faq_id": "pay-password", "title": "如何找回支付密码？"}],
    }

    report = build_trace_report(cases=[case], traces=[trace], generated_at="2026-06-15 10:00:00")

    assert "case-1" in report
    assert "Planning" in report
    assert "Dense Top5" in report
    assert "Model Rerank Top5" in report
    assert "Selection Top5" in report
