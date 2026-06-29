"""在线运行 Agent/RAG，并执行规则指标与双 LLM Judge。"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Optional

from sqlalchemy import select

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import settings
from app.evaluation.database import (
    create_eval_session_factory,
    reset_and_seed_eval_database,
    validate_eval_database_url,
)
from app.evaluation.dataset import load_answer_eval_cases
from app.evaluation.judges import run_faithfulness_judge, run_quality_judge
from app.evaluation.report import build_markdown_report, build_result_payload
from app.evaluation.runner import (
    AnswerEvaluationRunner,
    append_checkpoint,
    completed_checkpoint_keys,
    latest_checkpoint_records,
    load_checkpoint_records,
)
from app.models.user import User

DEFAULT_CASE_PATHS = [
    ROOT_DIR / "data/rag_eval/production_hard_cases_v2.jsonl",
    ROOT_DIR / "data/rag_eval/expanded_scope_cases_v2.jsonl",
]
DEFAULT_FAQ_PATH = ROOT_DIR / "data/jd_faq_clean_keywords.jsonl"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "data/rag_eval/answer_runs"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行 RAG/Agent 答案级在线评测")
    parser.add_argument("--cases", type=Path, action="append", default=None)
    parser.add_argument("--faq-path", type=Path, default=DEFAULT_FAQ_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--resume", default=None)
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--reset-eval-db", action="store_true")
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--concurrency", type=int, default=1)
    return parser


def resolve_case_paths(args: argparse.Namespace) -> list[Path]:
    return list(args.cases or DEFAULT_CASE_PATHS)


def resolve_run_paths(
    *,
    output_dir: Path,
    requested_run_id: Optional[str],
    resume: Optional[str],
) -> tuple[str, Path, Path, Path, Path]:
    run_id = resume or requested_run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = output_dir / run_id
    return (
        run_id,
        run_dir,
        run_dir / "checkpoint.jsonl",
        run_dir / "results.json",
        run_dir / "report.md",
    )


def validate_startup_config(
    *,
    eval_database_url: Optional[str],
    database_url: str,
    llm_api_key: Optional[str],
    embedding_api_key: Optional[str],
    rerank_api_key: Optional[str],
    judge_api_key: Optional[str],
) -> None:
    validate_eval_database_url(eval_database_url, database_url)
    missing = [
        name
        for name, value in (
            ("OPENAI_API_KEY", llm_api_key),
            ("EMBEDDING_API_KEY", embedding_api_key),
            ("RERANK_API_KEY", rerank_api_key),
            ("ANSWER_JUDGE_API_KEY", judge_api_key),
        )
        if not value
    ]
    if missing:
        raise ValueError("缺少在线评测凭据: " + ", ".join(missing))


def _load_cases(paths: list[Path], faq_path: Path):
    cases = [
        case
        for path in paths
        for case in load_answer_eval_cases(path, faq_path=faq_path)
    ]
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("多个评测数据文件之间存在重复 case id")
    return cases


async def _get_eval_user(session_factory):
    async with session_factory() as session:
        result = await session.execute(select(User).where(User.username == "rag_eval_user"))
        user = result.scalar_one_or_none()
        if user is None:
            raise RuntimeError("评测库没有种子用户，请先使用 --reset-eval-db")
        return user


async def main_async(args: argparse.Namespace) -> None:
    case_paths = resolve_case_paths(args)
    cases = _load_cases(case_paths, args.faq_path)
    if args.limit is not None:
        cases = cases[: args.limit]
    if args.repetitions < 1:
        raise ValueError("--repetitions 必须大于等于 1")
    if args.concurrency < 1:
        raise ValueError("--concurrency 必须大于等于 1")

    validate_startup_config(
        eval_database_url=settings.EVAL_DATABASE_URL,
        database_url=settings.DATABASE_URL,
        llm_api_key=settings.OPENAI_API_KEY,
        embedding_api_key=settings.EMBEDDING_API_KEY,
        rerank_api_key=settings.RERANK_API_KEY,
        judge_api_key=settings.ANSWER_JUDGE_API_KEY,
    )
    assert settings.EVAL_DATABASE_URL is not None
    engine, session_factory = create_eval_session_factory(settings.EVAL_DATABASE_URL)
    try:
        if args.reset_eval_db:
            identity = await reset_and_seed_eval_database(engine, session_factory)
            user_id = identity.user_id
        else:
            user_id = (await _get_eval_user(session_factory)).id

        run_id, run_dir, checkpoint_path, results_path, report_path = resolve_run_paths(
            output_dir=args.output_dir,
            requested_run_id=args.run_id,
            resume=args.resume,
        )
        run_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_records = load_checkpoint_records(checkpoint_path)
        completed = completed_checkpoint_keys(
            checkpoint_records,
            retry_errors=args.retry_errors,
        )

        judge_model = args.judge_model or settings.ANSWER_JUDGE_MODEL
        runner = AnswerEvaluationRunner(
            quality_judge=partial(run_quality_judge, model=judge_model),
            faithfulness_judge=partial(run_faithfulness_judge, model=judge_model),
        )

        semaphore = asyncio.Semaphore(args.concurrency)

        async def run_single(case, repetition):
            async with semaphore:
                key = (run_id, case.id, repetition)
                if key in completed:
                    return
                async with session_factory() as db:
                    user = await db.get(User, user_id)
                    if user is None:
                        raise RuntimeError("评测种子用户不存在")
                    result = await runner.run_case(
                        case,
                        run_id=run_id,
                        repetition=repetition,
                        db=db,
                        user=user,
                    )
                append_checkpoint(checkpoint_path, result.model_dump(mode="json"))
                print(f"[{repetition}/{args.repetitions}] {case.id}", flush=True)

        for repetition in range(1, args.repetitions + 1):
            await asyncio.gather(
                *(run_single(case, repetition) for case in cases)
            )

        final_records = latest_checkpoint_records([
            record
            for record in load_checkpoint_records(checkpoint_path)
            if record.get("run_id") == run_id
        ])
        payload = build_result_payload(
            run_id=run_id,
            cases=cases,
            results=final_records,
            metadata={
                "case_paths": [str(path) for path in case_paths],
                "agent_model": settings.LLM_MODEL,
                "judge_model": judge_model,
                "embedding_model": settings.EMBEDDING_MODEL,
                "rerank_model": settings.RERANK_MODEL,
                "repetitions": args.repetitions,
                "concurrency": args.concurrency,
            },
        )
        results_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        report_path.write_text(build_markdown_report(payload), encoding="utf-8")
        print(f"results={results_path}")
        print(f"report={report_path}")
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(main_async(build_parser().parse_args()))


if __name__ == "__main__":
    main()
