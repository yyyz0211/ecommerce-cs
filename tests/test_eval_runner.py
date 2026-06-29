import json
from types import SimpleNamespace

import pytest

from app.agent.schemas.results import ToolCallRecord, ToolResult
from app.evaluation.runner import (
    AnswerEvaluationRunner,
    append_checkpoint,
    completed_checkpoint_keys,
    extract_actual_evidence,
    latest_checkpoint_records,
    load_checkpoint_records,
)
from app.evaluation.schemas import (
    AnswerEvalCase,
    JudgeExecution,
    QualityJudgeResult,
)
from tests.test_eval_schemas import valid_rag_case


def rag_case():
    return AnswerEvalCase.model_validate(valid_rag_case())


def agent_result():
    result = ToolResult(
        ok=True,
        tool="search_faq_knowledge",
        message="找到资料",
        data={
            "matches": [
                {
                    "faq_id": "faq-a",
                    "title": "取件收费",
                    "content": "取件可能收费",
                    "url": "https://help.example/a",
                }
            ]
        },
    )
    return SimpleNamespace(
        reply="取件可能收费。来源：https://help.example/a",
        tool_calls=[ToolCallRecord(name="search_faq_knowledge", args={"query": "取件"}, result=result)],
    )


def judge_execution(judge_type):
    result = None
    if judge_type == "quality":
        result = QualityJudgeResult(
            correctness=4,
            completeness=4,
            relevance=4,
            actionability=3,
            behavior_correct=True,
            missing_key_points=[],
            violated_forbidden_claims=[],
            reason="正确",
        )
    return JudgeExecution(
        judge_type=judge_type,
        result=result,
        judge_error=None if result else "fake faithfulness unavailable",
        raw_responses=[],
        attempts=1,
        model="fake",
        prompt_version="test",
        latency_ms=1,
    )


def test_extract_actual_rag_tool_evidence_uses_stable_ids():
    evidence = extract_actual_evidence(agent_result().tool_calls)

    assert evidence["RAG-1"]["faq_id"] == "faq-a"
    assert evidence["RAG-1"]["text"] == "取件可能收费"
    assert evidence["RAG-1"]["url"] == "https://help.example/a"


@pytest.mark.asyncio
async def test_runner_records_diagnostic_candidates_separately_from_actual_evidence():
    async def fake_agent(**kwargs):
        return agent_result()

    async def fake_rag(query, **kwargs):
        return SimpleNamespace(
            dense_chunk=[SimpleNamespace(faq_id="dense-only")],
            selection=SimpleNamespace(contexts=[SimpleNamespace(faq_id="selected-only")]),
        )

    async def fake_quality(*args, **kwargs):
        return judge_execution("quality")

    async def fake_faithfulness(*args, **kwargs):
        return judge_execution("faithfulness")

    async def fake_conversation(db, user):
        return SimpleNamespace(id=99)

    runner = AnswerEvaluationRunner(
        agent_runner=fake_agent,
        rag_runner=fake_rag,
        quality_judge=fake_quality,
        faithfulness_judge=fake_faithfulness,
        conversation_factory=fake_conversation,
    )

    result = await runner.run_case(
        rag_case(),
        run_id="run-1",
        repetition=1,
        db=SimpleNamespace(),
        user=SimpleNamespace(id=7),
    )

    assert result.execution_error is None
    assert result.candidate_faq_ids == ["dense-only"]
    assert result.selected_faq_ids == ["selected-only"]
    assert set(result.evidence) == {"RAG-1"}


@pytest.mark.asyncio
async def test_runner_returns_structured_error_and_does_not_raise():
    async def failing_agent(**kwargs):
        raise RuntimeError("agent failed")

    async def fake_conversation(db, user):
        return SimpleNamespace(id=1)

    runner = AnswerEvaluationRunner(
        agent_runner=failing_agent,
        conversation_factory=fake_conversation,
    )

    result = await runner.run_case(
        rag_case(),
        run_id="run-1",
        repetition=1,
        db=SimpleNamespace(),
        user=SimpleNamespace(id=7),
    )

    assert "agent failed" in result.execution_error
    assert result.answer == ""


@pytest.mark.asyncio
async def test_no_answer_rag_case_keeps_diagnostics_but_is_excluded_from_recall():
    payload = valid_rag_case(
        knowledge_status="no_answer",
        relevance_labels={"required": [], "acceptable": [], "insufficient": []},
        acceptable_refusal_patterns=["无法确认"],
    )
    case = AnswerEvalCase.model_validate(payload)

    async def fake_agent(**kwargs):
        return SimpleNamespace(reply="无法确认", tool_calls=[])

    async def fake_rag(query, **kwargs):
        return SimpleNamespace(
            dense_chunk=[SimpleNamespace(faq_id="weak")],
            selection=SimpleNamespace(contexts=[SimpleNamespace(faq_id="weak")]),
        )

    async def fake_judge(*args, **kwargs):
        return judge_execution("quality")

    async def fake_conversation(db, user):
        return SimpleNamespace(id=1)

    runner = AnswerEvaluationRunner(
        agent_runner=fake_agent,
        rag_runner=fake_rag,
        quality_judge=fake_judge,
        faithfulness_judge=fake_judge,
        conversation_factory=fake_conversation,
    )
    result = await runner.run_case(
        case,
        run_id="r",
        repetition=1,
        db=SimpleNamespace(),
        user=SimpleNamespace(id=7),
    )

    assert result.candidate_faq_ids == ["weak"]
    assert result.retrieval_metrics is None


def test_checkpoint_round_trip_and_truncated_tail(tmp_path):
    path = tmp_path / "checkpoint.jsonl"
    append_checkpoint(path, {"run_id": "r", "case_id": "c1", "repetition": 1})
    with path.open("a", encoding="utf-8") as file:
        file.write('{"run_id":"truncated"')

    records = load_checkpoint_records(path)

    assert records == [{"run_id": "r", "case_id": "c1", "repetition": 1}]


def test_retry_errors_retries_nested_judge_errors():
    records = [
        {
            "run_id": "r",
            "case_id": "c1",
            "repetition": 1,
            "execution_error": None,
            "quality_judge": {"judge_error": "invalid json"},
        }
    ]

    assert completed_checkpoint_keys(records, retry_errors=True) == set()


def test_latest_checkpoint_records_replace_retried_attempt():
    records = [
        {"run_id": "r", "case_id": "c1", "repetition": 1, "execution_error": "old"},
        {"run_id": "r", "case_id": "c1", "repetition": 1, "execution_error": None},
    ]

    assert latest_checkpoint_records(records) == [records[1]]
