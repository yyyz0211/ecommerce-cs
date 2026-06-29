from pathlib import Path

import pytest

from scripts.rag_answer_eval import (
    build_parser,
    resolve_case_paths,
    resolve_run_paths,
    validate_startup_config,
)


def test_cli_defaults_to_both_v2_datasets():
    args = build_parser().parse_args([])
    paths = resolve_case_paths(args)

    assert [path.name for path in paths] == [
        "production_hard_cases_v2.jsonl",
        "expanded_scope_cases_v2.jsonl",
    ]


def test_cli_requires_distinct_eval_database_before_execution():
    with pytest.raises(ValueError, match="EVAL_DATABASE_URL"):
        validate_startup_config(
            eval_database_url=None,
            database_url="mysql+aiomysql://root@localhost/app",
            llm_api_key="key",
            embedding_api_key="key",
            rerank_api_key="key",
            judge_api_key="key",
        )


def test_cli_supports_execution_and_resume_options():
    args = build_parser().parse_args(
        [
            "--limit",
            "5",
            "--repetitions",
            "3",
            "--resume",
            "run-123",
            "--retry-errors",
            "--reset-eval-db",
            "--judge-model",
            "judge-x",
            "--concurrency",
            "3",
        ]
    )

    assert args.limit == 5
    assert args.repetitions == 3
    assert args.resume == "run-123"
    assert args.retry_errors is True
    assert args.reset_eval_db is True
    assert args.judge_model == "judge-x"
    assert args.concurrency == 3


def test_run_paths_use_resume_id_and_unique_directory(tmp_path):
    run_id, run_dir, checkpoint, results, report = resolve_run_paths(
        output_dir=tmp_path,
        requested_run_id=None,
        resume="existing-run",
    )

    assert run_id == "existing-run"
    assert run_dir == tmp_path / "existing-run"
    assert checkpoint.name == "checkpoint.jsonl"
    assert results.name == "results.json"
    assert report.name == "report.md"
