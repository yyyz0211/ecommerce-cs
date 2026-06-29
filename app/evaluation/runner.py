"""在线执行 Agent/RAG，并保存可恢复的逐 case 评测结果。"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from time import perf_counter
from typing import Any, Awaitable, Callable, Optional

from app.agent.core.runtime import run_agent
from app.agent.schemas.results import ToolCallRecord
from app.evaluation.deterministic import (
    evaluate_answer_rules,
    evaluate_retrieval,
    evaluate_tools,
)
from app.evaluation.judges import run_faithfulness_judge, run_quality_judge
from app.evaluation.schemas import AnswerEvalCase, CaseRunResult
from app.models.conversation import Conversation, Message
from app.rag.pipeline import run_rag_pipeline


def _model_dump(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return value
    return {"value": str(value)}


def extract_actual_evidence(tool_calls: list[ToolCallRecord]) -> dict[str, dict[str, Any]]:
    """提取真正返回给 Agent 的 RAG 证据和业务工具结果。"""
    evidence: dict[str, dict[str, Any]] = {}
    rag_index = 0
    tool_index = 0
    for call in tool_calls:
        result = call.result
        if result is None:
            continue
        if call.name == "search_faq_knowledge":
            matches = (result.data or {}).get("matches") or []
            for match in matches:
                rag_index += 1
                evidence[f"RAG-{rag_index}"] = {
                    "source_type": "rag",
                    "faq_id": str(match.get("faq_id") or ""),
                    "title": str(match.get("title") or ""),
                    "text": str(match.get("content") or ""),
                    "url": str(match.get("url") or ""),
                }
            continue

        tool_index += 1
        evidence[f"TOOL-{tool_index}"] = {
            "source_type": "business_tool",
            "tool": call.name,
            "text": result.message,
            "data": result.data or {},
            "url": "",
        }
    return evidence


async def _default_conversation_factory(db: Any, user: Any) -> Conversation:
    conversation = Conversation(user_id=user.id, status="active")
    db.add(conversation)
    await db.flush()
    return conversation


class AnswerEvaluationRunner:
    def __init__(
        self,
        *,
        agent_runner: Callable[..., Awaitable[Any]] = run_agent,
        rag_runner: Callable[..., Awaitable[Any]] = run_rag_pipeline,
        quality_judge: Callable[..., Awaitable[Any]] = run_quality_judge,
        faithfulness_judge: Callable[..., Awaitable[Any]] = run_faithfulness_judge,
        conversation_factory: Callable[..., Awaitable[Any]] = _default_conversation_factory,
    ):
        self.agent_runner = agent_runner
        self.rag_runner = rag_runner
        self.quality_judge = quality_judge
        self.faithfulness_judge = faithfulness_judge
        self.conversation_factory = conversation_factory

    async def run_case(
        self,
        case: AnswerEvalCase,
        *,
        run_id: str,
        repetition: int,
        db: Any,
        user: Any,
    ) -> CaseRunResult:
        started = perf_counter()
        try:
            conversation = await self.conversation_factory(db, user)
            message = Message(
                conversation_id=conversation.id,
                role="user",
                content=case.query,
            )
            agent_result = await self.agent_runner(
                db=db,
                user=user,
                conversation_id=conversation.id,
                messages=[message],
            )
        except Exception as exc:
            return CaseRunResult(
                run_id=run_id,
                case_id=case.id,
                repetition=repetition,
                execution_error=f"{type(exc).__name__}: {exc}",
                latency_ms=round((perf_counter() - started) * 1000, 3),
            )

        answer = agent_result.reply
        tool_calls = list(agent_result.tool_calls)
        evidence = extract_actual_evidence(tool_calls)
        candidate_faq_ids: list[str] = []
        selected_faq_ids: list[str] = []
        diagnostic_error: Optional[str] = None

        if case.expected_behavior == "rag":
            try:
                trace = await self.rag_runner(case.query, top_k=5, dense_top_k=20)
                candidate_faq_ids = [item.faq_id for item in trace.dense_chunk]
                selected_faq_ids = [item.faq_id for item in trace.selection.contexts]
            except Exception as exc:
                diagnostic_error = f"{type(exc).__name__}: {exc}"

        tool_names = [call.name for call in tool_calls]
        retrieval_metrics = (
            evaluate_retrieval(case, selected_faq_ids, candidate_faq_ids)
            if case.expected_behavior == "rag" and case.knowledge_status == "answerable"
            else None
        )
        tool_metrics = evaluate_tools(case, tool_names)
        evidence_urls = [item.get("url", "") for item in evidence.values() if item.get("url")]
        rule_metrics = evaluate_answer_rules(case, answer, evidence_urls)
        tool_summary = [_model_dump(call) for call in tool_calls]

        quality_task = self.quality_judge(
            case,
            answer=answer,
            tool_summary=tool_summary,
        )
        faithfulness_task = self.faithfulness_judge(
            query=case.query,
            answer=answer,
            evidence=evidence,
        )
        quality_result, faithfulness_result = await asyncio.gather(
            quality_task,
            faithfulness_task,
        )

        return CaseRunResult(
            run_id=run_id,
            case_id=case.id,
            repetition=repetition,
            answer=answer,
            tool_calls=tool_summary,
            evidence=evidence,
            candidate_faq_ids=candidate_faq_ids,
            selected_faq_ids=selected_faq_ids,
            retrieval_metrics=retrieval_metrics,
            tool_metrics=tool_metrics,
            rule_metrics=rule_metrics,
            quality_judge=quality_result,
            faithfulness_judge=faithfulness_result,
            diagnostic_error=diagnostic_error,
            latency_ms=round((perf_counter() - started) * 1000, 3),
        )


def append_checkpoint(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")
        file.flush()
        os.fsync(file.fileno())


def load_checkpoint_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    records: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            if index == len(lines) - 1:
                break
            raise ValueError(f"checkpoint 第 {index + 1} 行 JSON 无效")
    return records


def completed_checkpoint_keys(
    records: list[dict[str, Any]],
    *,
    retry_errors: bool,
) -> set[tuple[str, str, int]]:
    completed: set[tuple[str, str, int]] = set()
    for record in records:
        quality_error = (record.get("quality_judge") or {}).get("judge_error")
        faithfulness_error = (record.get("faithfulness_judge") or {}).get("judge_error")
        has_error = (
            bool(record.get("execution_error"))
            or bool(quality_error)
            or bool(faithfulness_error)
        )
        if has_error and retry_errors:
            continue
        completed.add(
            (str(record["run_id"]), str(record["case_id"]), int(record["repetition"]))
        )
    return completed


def latest_checkpoint_records(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """同一 case repetition 重试时只保留最后一次结果用于聚合。"""
    latest: dict[tuple[str, str, int], dict[str, Any]] = {}
    for record in records:
        key = (
            str(record["run_id"]),
            str(record["case_id"]),
            int(record["repetition"]),
        )
        latest[key] = record
    return list(latest.values())
