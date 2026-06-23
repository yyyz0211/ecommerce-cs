"""迁移或校验答案级 RAG 评测 v2 JSONL。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.evaluation.dataset import load_answer_eval_cases, summarize_annotations

DEFAULT_FAQ_PATH = ROOT_DIR / "data" / "jd_faq_clean_keywords.jsonl"


def migrate_row(row: dict) -> dict:
    """只生成需要人工复核的 v2 骨架，不推断相关性或答案事实。"""
    return {
        "id": row["id"],
        "query": row["query"],
        "category": row["category"],
        "difficulty": row["difficulty"],
        "tags": list(row.get("tags") or []),
        "source": row.get("source", "dev"),
        "scenario_type": row.get("scenario_type", "retrieval"),
        "expected_behavior": row.get("expected_behavior", "rag"),
        "knowledge_status": "answerable",
        "relevance_labels": {"required": [], "acceptable": [], "insufficient": []},
        "answer_key_points": [],
        "forbidden_claims": [],
        "expected_tools": list(row.get("expected_tools") or []),
        "acceptable_refusal_patterns": [],
        "annotation_notes": "",
        "annotation_version": "v2",
        "legacy_expected_faq_ids": list(row.get("expected_faq_ids") or []),
        "legacy_expected_titles": list(row.get("expected_titles") or []),
    }


def migrate_file(source: Path, output: Path, *, overwrite: bool) -> None:
    if output.exists() and not overwrite:
        raise FileExistsError(f"输出已存在，使用 --overwrite 才能覆盖: {output}")
    rows = [json.loads(line) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
    migrated = [migrate_row(row) for row in rows]
    output.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in migrated) + "\n",
        encoding="utf-8",
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="迁移或校验 RAG 评测 v2 数据")
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--faq-path", type=Path, default=DEFAULT_FAQ_PATH)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.validate_only:
        if not args.paths:
            raise SystemExit("--validate-only 至少需要一个 JSONL 路径")
        all_cases = []
        for path in args.paths:
            all_cases.extend(load_answer_eval_cases(path, faq_path=args.faq_path))
        ids = [case.id for case in all_cases]
        if len(ids) != len(set(ids)):
            raise SystemExit("多个数据文件之间存在重复 case id")
        print(json.dumps({"total": len(all_cases), **summarize_annotations(all_cases)}, ensure_ascii=False, indent=2))
        return

    if args.source is None or args.output is None:
        raise SystemExit("迁移模式需要 --source 和 --output")
    migrate_file(args.source, args.output, overwrite=args.overwrite)


if __name__ == "__main__":
    main()
