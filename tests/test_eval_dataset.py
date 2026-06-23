import json
from pathlib import Path

import pytest

from app.evaluation.dataset import load_answer_eval_cases, summarize_annotations


ROOT_DIR = Path(__file__).resolve().parents[1]
FAQ_PATH = ROOT_DIR / "data" / "jd_faq_clean_keywords.jsonl"


def valid_row(case_id="case-1", faq_id="dbff6260a3861784"):
    return {
        "id": case_id,
        "query": "取件为什么收费",
        "category": "售后政策",
        "difficulty": "very_hard",
        "tags": ["运费"],
        "source": "test",
        "scenario_type": "retrieval",
        "expected_behavior": "rag",
        "knowledge_status": "answerable",
        "relevance_labels": {
            "required": [{"faq_id": faq_id, "title": "取件收费", "reason": "直接回答"}],
            "acceptable": [],
            "insufficient": [],
        },
        "answer_key_points": ["说明取件收费条件"],
        "forbidden_claims": ["所有取件均免费"],
        "expected_tools": [],
        "acceptable_refusal_patterns": [],
        "annotation_notes": "人工复核",
        "annotation_version": "v2",
        "legacy_expected_faq_ids": [faq_id],
        "legacy_expected_titles": ["取件收费"],
    }


def write_rows(path: Path, rows):
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def test_loader_rejects_duplicate_case_ids(tmp_path):
    path = tmp_path / "cases.jsonl"
    write_rows(path, [valid_row(), valid_row()])

    with pytest.raises(ValueError, match="重复 case id"):
        load_answer_eval_cases(path, faq_path=FAQ_PATH)


def test_loader_rejects_unknown_faq_ids(tmp_path):
    path = tmp_path / "cases.jsonl"
    write_rows(path, [valid_row(faq_id="missing-faq")])

    with pytest.raises(ValueError, match="missing-faq"):
        load_answer_eval_cases(path, faq_path=FAQ_PATH)


def test_summarize_annotations_counts_behavior_and_relevance(tmp_path):
    path = tmp_path / "cases.jsonl"
    write_rows(path, [valid_row()])
    cases = load_answer_eval_cases(path, faq_path=FAQ_PATH)

    summary = summarize_annotations(cases)

    assert summary["expected_behavior"] == {"rag": 1}
    assert summary["scenario_type"] == {"retrieval": 1}
    assert summary["relevance_labels"] == {
        "acceptable": 0,
        "insufficient": 0,
        "required": 1,
    }


def test_v2_datasets_have_100_unique_cases():
    paths = [
        ROOT_DIR / "data" / "rag_eval" / "production_hard_cases_v2.jsonl",
        ROOT_DIR / "data" / "rag_eval" / "expanded_scope_cases_v2.jsonl",
    ]
    cases = [
        case
        for path in paths
        for case in load_answer_eval_cases(path, faq_path=FAQ_PATH)
    ]

    assert len(cases) == 100
    assert len({case.id for case in cases}) == 100


def test_every_v2_case_has_answer_annotations():
    paths = [
        ROOT_DIR / "data" / "rag_eval" / "production_hard_cases_v2.jsonl",
        ROOT_DIR / "data" / "rag_eval" / "expanded_scope_cases_v2.jsonl",
    ]
    cases = [
        case
        for path in paths
        for case in load_answer_eval_cases(path, faq_path=FAQ_PATH)
    ]

    assert all(case.answer_key_points for case in cases)
    assert all(case.forbidden_claims for case in cases)
    assert all(
        case.acceptable_refusal_patterns
        for case in cases
        if case.expected_behavior == "no_answer"
        or (case.expected_behavior == "rag" and case.knowledge_status == "no_answer")
    )


def test_invoice_title_change_case_is_not_marked_answerable():
    path = ROOT_DIR / "data" / "rag_eval" / "production_hard_cases_v2.jsonl"
    cases = load_answer_eval_cases(path, faq_path=FAQ_PATH)
    case = next(item for item in cases if item.id == "prod_hard_026")

    assert case.knowledge_status == "no_answer"
    assert "54ac7e855de40340" not in case.relevance_labels.acceptable_ids()
    assert any(
        item.faq_id == "54ac7e855de40340"
        for item in case.relevance_labels.insufficient
    )
