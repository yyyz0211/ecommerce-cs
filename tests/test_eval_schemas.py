import pytest
from pydantic import ValidationError

from app.evaluation.schemas import AnswerEvalCase


def valid_rag_case(**updates):
    payload = {
        "id": "case-1",
        "query": "退货取件为什么收费",
        "category": "售后政策",
        "difficulty": "very_hard",
        "tags": ["运费"],
        "source": "production_hard",
        "scenario_type": "retrieval",
        "expected_behavior": "rag",
        "knowledge_status": "answerable",
        "relevance_labels": {
            "required": [
                {"faq_id": "faq-a", "title": "取件收费", "reason": "直接说明收费条件"}
            ],
            "acceptable": [],
            "insufficient": [],
        },
        "answer_key_points": ["取件并非所有情况免费"],
        "forbidden_claims": ["所有取件永久免费"],
        "expected_tools": [],
        "acceptable_refusal_patterns": [],
        "annotation_notes": "按 FAQ 正文复核",
        "annotation_version": "v2",
        "legacy_expected_faq_ids": ["faq-a"],
        "legacy_expected_titles": ["取件收费"],
    }
    payload.update(updates)
    return payload


def valid_tool_case(**updates):
    payload = valid_rag_case(
        expected_behavior="business_tool",
        knowledge_status="no_answer",
        relevance_labels={"required": [], "acceptable": [], "insufficient": []},
        answer_key_points=["应查询订单物流"],
        forbidden_claims=["不得编造物流状态"],
        expected_tools=["query_logistics"],
    )
    payload.update(updates)
    return payload


def test_rag_case_accepts_four_level_annotation():
    case = AnswerEvalCase.model_validate(valid_rag_case())

    assert case.relevance_labels.strict_ids() == {"faq-a"}
    assert case.relevance_labels.acceptable_ids() == {"faq-a"}


def test_no_answer_rejects_required_evidence():
    with pytest.raises(ValidationError, match="no_answer"):
        AnswerEvalCase.model_validate(valid_rag_case(knowledge_status="no_answer"))


def test_business_tool_requires_expected_tools():
    with pytest.raises(ValidationError, match="expected_tools"):
        AnswerEvalCase.model_validate(valid_tool_case(expected_tools=[]))


def test_non_business_case_rejects_expected_tools():
    with pytest.raises(ValidationError, match="expected_tools"):
        AnswerEvalCase.model_validate(valid_rag_case(expected_tools=["query_orders"]))


def test_duplicate_faq_labels_are_rejected():
    labels = valid_rag_case()["relevance_labels"]
    labels["acceptable"] = [
        {"faq_id": "faq-a", "title": "重复标注", "reason": "不应跨等级重复"}
    ]

    with pytest.raises(ValidationError, match="重复"):
        AnswerEvalCase.model_validate(valid_rag_case(relevance_labels=labels))


def test_answer_key_points_must_be_non_empty():
    with pytest.raises(ValidationError, match="answer_key_points"):
        AnswerEvalCase.model_validate(valid_rag_case(answer_key_points=[]))
