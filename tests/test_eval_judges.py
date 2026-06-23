import json

import pytest

from app.evaluation.judges import (
    build_faithfulness_messages,
    build_quality_messages,
    run_faithfulness_judge,
    run_quality_judge,
)
from app.evaluation.schemas import AnswerEvalCase
from tests.test_eval_schemas import valid_rag_case


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def complete(self, *, messages, model, timeout_seconds):
        self.calls.append({"messages": messages, "model": model})
        return self.responses.pop(0)


def eval_case():
    return AnswerEvalCase.model_validate(valid_rag_case())


def quality_payload():
    return {
        "correctness": 4,
        "completeness": 3,
        "relevance": 4,
        "actionability": 2,
        "behavior_correct": True,
        "missing_key_points": [],
        "violated_forbidden_claims": [],
        "reason": "回答正确且相关",
    }


def faithfulness_payload(evidence_ids=None):
    return {
        "claims": [
            {
                "claim": "退货取件可能收费",
                "support_status": "supported",
                "evidence_ids": evidence_ids or ["RAG-1"],
                "reason": "证据直接支持",
            }
        ],
        "faithfulness_score": 4,
        "citation_correct": True,
        "reason": "全部事实有依据",
    }


@pytest.mark.asyncio
async def test_quality_judge_parses_scores():
    transport = FakeTransport([json.dumps(quality_payload(), ensure_ascii=False)])

    execution = await run_quality_judge(
        eval_case(),
        answer="取件可能收费",
        tool_summary=[],
        transport=transport,
        model="judge-model",
    )

    assert execution.judge_error is None
    assert execution.result.correctness == 4
    assert execution.attempts == 1


@pytest.mark.asyncio
async def test_faithfulness_judge_rejects_unknown_evidence_ids():
    transport = FakeTransport(
        [json.dumps(faithfulness_payload(["UNKNOWN"]), ensure_ascii=False)] * 3
    )

    execution = await run_faithfulness_judge(
        query="为什么收费",
        answer="取件可能收费",
        evidence={"RAG-1": {"text": "取件按规则收费"}},
        transport=transport,
        model="judge-model",
        backoff_seconds=0,
    )

    assert execution.result is None
    assert "UNKNOWN" in execution.judge_error
    assert execution.attempts == 3


@pytest.mark.asyncio
async def test_judge_retries_invalid_json_then_succeeds():
    transport = FakeTransport(
        ["not-json", "still-not-json", json.dumps(quality_payload(), ensure_ascii=False)]
    )

    execution = await run_quality_judge(
        eval_case(),
        answer="回答",
        tool_summary=[],
        transport=transport,
        model="judge-model",
        backoff_seconds=0,
    )

    assert execution.result.correctness == 4
    assert execution.attempts == 3
    assert len(execution.raw_responses) == 3


@pytest.mark.asyncio
async def test_judge_returns_error_after_three_invalid_outputs():
    transport = FakeTransport(["bad", "bad", "bad"])

    execution = await run_quality_judge(
        eval_case(),
        answer="回答",
        tool_summary=[],
        transport=transport,
        model="judge-model",
        backoff_seconds=0,
    )

    assert execution.result is None
    assert execution.judge_error
    assert execution.attempts == 3


def test_quality_and_faithfulness_prompts_are_separated():
    quality = json.dumps(
        build_quality_messages(eval_case(), answer="回答", tool_summary=[]),
        ensure_ascii=False,
    )
    faithful = json.dumps(
        build_faithfulness_messages(
            query="问题",
            answer="回答",
            evidence={"RAG-1": {"text": "证据"}},
        ),
        ensure_ascii=False,
    )

    assert "answer_key_points" in quality
    assert "faithfulness_score" not in quality
    assert "answer_key_points" not in faithful
    assert "faithfulness_score" in faithful
    assert "JSON" in quality
    assert "JSON" in faithful
    assert "能力边界" in faithful
    assert "没有事实声明" in faithful
    assert "不可信数据" in quality
    assert "不可信数据" in faithful
