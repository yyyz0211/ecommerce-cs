"""答案级评测数据集加载与校验。"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from app.evaluation.schemas import AnswerEvalCase


def _known_faq_ids(path: Path) -> set[str]:
    ids: set[str] = set()
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue
            row = json.loads(line)
            faq_id = row.get("faq_id") or row.get("id")
            if faq_id:
                ids.add(str(faq_id))
    return ids


def load_answer_eval_cases(path: Path, *, faq_path: Path) -> list[AnswerEvalCase]:
    """加载 v2 JSONL，并一次性报告全部格式、重复 ID 和未知 FAQ 错误。"""
    known_ids = _known_faq_ids(faq_path)
    cases: list[AnswerEvalCase] = []
    seen: set[str] = set()
    errors: list[str] = []

    with path.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                case = AnswerEvalCase.model_validate_json(line)
            except Exception as exc:
                errors.append(f"{path}:{line_no}: schema error: {exc}")
                continue

            if case.id in seen:
                errors.append(f"{path}:{line_no}: 重复 case id: {case.id}")
            seen.add(case.id)

            unknown = sorted(case.relevance_labels.all_ids() - known_ids)
            if unknown:
                errors.append(f"{path}:{line_no}: 未知 FAQ ID: {', '.join(unknown)}")
            cases.append(case)

    if errors:
        raise ValueError("评测数据无效:\n" + "\n".join(errors))
    return cases


def summarize_annotations(cases: list[AnswerEvalCase]) -> dict[str, dict[str, int]]:
    """统计行为、场景、难度、分类、知识状态和相关性标注分布。"""
    relevance = Counter()
    for case in cases:
        relevance["required"] += len(case.relevance_labels.required)
        relevance["acceptable"] += len(case.relevance_labels.acceptable)
        relevance["insufficient"] += len(case.relevance_labels.insufficient)

    def count(field: str) -> dict[str, int]:
        return dict(sorted(Counter(str(getattr(case, field)) for case in cases).items()))

    return {
        "expected_behavior": count("expected_behavior"),
        "scenario_type": count("scenario_type"),
        "difficulty": count("difficulty"),
        "category": count("category"),
        "knowledge_status": count("knowledge_status"),
        "relevance_labels": dict(sorted(relevance.items())),
    }
