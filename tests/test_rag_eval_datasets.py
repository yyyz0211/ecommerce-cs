import json
from pathlib import Path

from scripts.rag_eval import load_eval_cases


ROOT_DIR = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT_DIR / "data" / "rag_eval"


def read_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def test_production_hard_cases_are_valid_retrieval_cases():
    cases = load_eval_cases(DATASET_DIR / "production_hard_cases.jsonl")

    assert len(cases) >= 60
    assert all(case.source == "production_hard" for case in cases)
    assert all(case.should_use_rag for case in cases)
    assert all(not case.should_use_business_tool for case in cases)
    assert all(case.expected_faq_ids for case in cases)
    assert all(case.expected_titles for case in cases)


def test_production_hard_expected_faq_ids_exist_in_knowledge_base():
    faq_rows = read_jsonl(ROOT_DIR / "data" / "jd_faq_clean_keywords.jsonl")
    known_faq_ids = {row.get("faq_id") or row.get("id") for row in faq_rows}

    cases = load_eval_cases(DATASET_DIR / "production_hard_cases.jsonl")
    missing = {
        faq_id
        for case in cases
        for faq_id in case.expected_faq_ids
        if faq_id not in known_faq_ids
    }

    assert missing == set()
