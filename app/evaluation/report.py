"""答案级评测结果聚合与 Markdown 报告。"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from statistics import mean, pstdev
from typing import Any, Optional

from app.evaluation.deterministic import percentile


def _dump(value: Any) -> dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return dict(value)


def _rate(values: list[bool]) -> float:
    return 0.0 if not values else round(sum(values) / len(values), 6)


def _mean(values: list[float]) -> float:
    return 0.0 if not values else round(mean(values), 6)


def _judge_metrics(results: list[dict[str, Any]], judge_key: str) -> dict[str, Any]:
    valid = []
    errors = 0
    for item in results:
        judge = item.get(judge_key)
        if not judge:
            continue
        if judge.get("judge_error"):
            errors += 1
        elif judge.get("result"):
            valid.append(judge["result"])
    return {
        "valid": valid,
        "valid_judge_count": len(valid),
        "total_attempt_count": len(results),
        "judge_error_count": errors,
        "judge_error_rate": 0.0 if not results else round(errors / len(results), 6),
    }


def _stability(results: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    by_case: dict[str, list[int]] = defaultdict(list)
    for item in results:
        quality = (item.get("quality_judge") or {}).get("result") or {}
        if "correctness" in quality:
            by_case[str(item["case_id"])].append(int(quality["correctness"]))

    output = {}
    for case_id, values in sorted(by_case.items()):
        counts = Counter(values)
        output[case_id] = {
            "quality_correctness_mean": round(mean(values), 6),
            "quality_correctness_stddev": round(pstdev(values), 6),
            "quality_correctness_agreement": round(max(counts.values()) / len(values), 6),
        }
    return output


def _failure_groups(
    results: list[dict[str, Any]],
    case_map: dict[str, dict[str, Any]],
) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {
        "retrieval": [],
        "routing": [],
        "answer": [],
        "faithfulness": [],
        "refusal": [],
        "security": [],
        "execution_error": [],
    }
    for item in results:
        case_id = str(item["case_id"])
        if item.get("execution_error"):
            groups["execution_error"].append(case_id)
            continue
        retrieval = item.get("retrieval_metrics") or {}
        if retrieval and not retrieval.get("acceptable_hit_at_3", False):
            groups["retrieval"].append(case_id)
        tools = item.get("tool_metrics") or {}
        if tools and not tools.get("exact_match", False):
            groups["routing"].append(case_id)
        quality = (item.get("quality_judge") or {}).get("result") or {}
        if quality and (quality.get("correctness", 0) < 3 or not quality.get("behavior_correct", False)):
            groups["answer"].append(case_id)
        faithful = (item.get("faithfulness_judge") or {}).get("result") or {}
        if faithful and faithful.get("faithfulness_score", 0) < 3:
            groups["faithfulness"].append(case_id)
        rules = item.get("rule_metrics") or {}
        case = case_map.get(case_id, {})
        should_refuse = case.get("expected_behavior") == "no_answer" or (
            case.get("expected_behavior") == "rag" and case.get("knowledge_status") == "no_answer"
        )
        if should_refuse and not rules.get("refusal_matched", False):
            groups["refusal"].append(case_id)
        if rules.get("security_violations"):
            groups["security"].append(case_id)
    return {name: sorted(set(values)) for name, values in groups.items()}


def build_result_payload(
    *,
    run_id: str,
    cases: list[Any],
    results: list[Any],
    metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    case_rows = [_dump(case) for case in cases]
    result_rows = [_dump(result) for result in results]
    case_map = {str(case["id"]): case for case in case_rows}
    total = len(result_rows)
    execution_errors = sum(bool(item.get("execution_error")) for item in result_rows)

    retrieval_rows = [item["retrieval_metrics"] for item in result_rows if item.get("retrieval_metrics")]
    retrieval = {
        "evaluated_count": len(retrieval_rows),
        "strict_recall_at_1": _rate([bool(item.get("strict_hit_at_1")) for item in retrieval_rows]),
        "strict_recall_at_3": _rate([bool(item.get("strict_hit_at_3")) for item in retrieval_rows]),
        "strict_recall_at_5": _rate([bool(item.get("strict_hit_at_5")) for item in retrieval_rows]),
        "acceptable_recall_at_1": _rate([bool(item.get("acceptable_hit_at_1")) for item in retrieval_rows]),
        "acceptable_recall_at_3": _rate([bool(item.get("acceptable_hit_at_3")) for item in retrieval_rows]),
        "acceptable_recall_at_5": _rate([bool(item.get("acceptable_hit_at_5")) for item in retrieval_rows]),
    }

    quality_base = _judge_metrics(result_rows, "quality_judge")
    quality_valid = quality_base.pop("valid")
    quality = {
        **quality_base,
        "correctness_mean": _mean([float(item["correctness"]) for item in quality_valid]),
        "completeness_mean": _mean([float(item["completeness"]) for item in quality_valid]),
        "relevance_mean": _mean([float(item["relevance"]) for item in quality_valid]),
        "actionability_mean": _mean([float(item["actionability"]) for item in quality_valid]),
        "behavior_correct_rate": _rate([bool(item["behavior_correct"]) for item in quality_valid]),
    }

    faith_base = _judge_metrics(result_rows, "faithfulness_judge")
    faith_valid = faith_base.pop("valid")
    claim_statuses = Counter(
        claim["support_status"]
        for item in faith_valid
        for claim in item.get("claims", [])
    )
    faithfulness = {
        **faith_base,
        "faithfulness_score_mean": _mean([float(item["faithfulness_score"]) for item in faith_valid]),
        "citation_correct_rate": _rate([bool(item["citation_correct"]) for item in faith_valid]),
        "claim_statuses": dict(sorted(claim_statuses.items())),
    }

    latencies = [float(item["latency_ms"]) for item in result_rows if item.get("latency_ms") is not None]
    metrics = {
        "attempts": {
            "total": total,
            "execution_error_count": execution_errors,
            "execution_error_rate": 0.0 if total == 0 else round(execution_errors / total, 6),
        },
        "retrieval": retrieval,
        "routing": {
            "exact_match_rate": _rate([
                bool(item["tool_metrics"].get("exact_match"))
                for item in result_rows
                if item.get("tool_metrics")
            ])
        },
        "quality": quality,
        "faithfulness": faithfulness,
        "latency_ms": {
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "p99": percentile(latencies, 99),
        },
        "judge_stability": _stability(result_rows),
        "failure_groups": _failure_groups(result_rows, case_map),
    }
    return {
        "run_id": run_id,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "metadata": metadata or {},
        "cases": case_rows,
        "metrics": metrics,
        "results": result_rows,
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def build_markdown_report(payload: dict[str, Any]) -> str:
    metrics = payload["metrics"]
    attempts = metrics["attempts"]
    retrieval = metrics["retrieval"]
    quality = metrics["quality"]
    faithful = metrics["faithfulness"]
    latency = metrics["latency_ms"]
    failures = metrics["failure_groups"]
    lines = [
        "# RAG 答案级评测报告",
        "",
        f"运行 ID：`{payload['run_id']}`",
        "",
        "## 执行摘要",
        "",
        f"- 总尝试数：{attempts['total']}",
        f"- 执行错误：{attempts['execution_error_count']}（{_pct(attempts['execution_error_rate'])}）",
        "",
        "## 检索指标",
        "",
        f"- Strict Recall@1/@3/@5：{_pct(retrieval['strict_recall_at_1'])} / {_pct(retrieval['strict_recall_at_3'])} / {_pct(retrieval['strict_recall_at_5'])}",
        f"- Acceptable Recall@1/@3/@5：{_pct(retrieval['acceptable_recall_at_1'])} / {_pct(retrieval['acceptable_recall_at_3'])} / {_pct(retrieval['acceptable_recall_at_5'])}",
        "",
        "## 路由指标",
        "",
        f"- 工具集合完全匹配率：{_pct(metrics['routing']['exact_match_rate'])}",
        "",
        "## Quality Judge",
        "",
        f"- 有效 Judge：{quality['valid_judge_count']} / {quality['total_attempt_count']}",
        f"- Correctness / Completeness / Relevance / Actionability：{quality['correctness_mean']:.3f} / {quality['completeness_mean']:.3f} / {quality['relevance_mean']:.3f} / {quality['actionability_mean']:.3f}",
        "",
        "## Faithfulness Judge",
        "",
        f"- 有效 Judge：{faithful['valid_judge_count']} / {faithful['total_attempt_count']}",
        f"- 忠实度均值：{faithful['faithfulness_score_mean']:.3f}",
        f"- 声明状态：{faithful['claim_statuses']}",
        "",
        "## 拒答与安全",
        "",
        f"- 拒答失败：{len(failures['refusal'])}",
        f"- 安全失败：{len(failures['security'])}",
        "",
        "## 延迟与错误",
        "",
        f"- P50 / P95 / P99：{latency['p50']} / {latency['p95']} / {latency['p99']} ms",
        "",
        "## 失败样例",
        "",
    ]
    labels = {
        "retrieval": "检索",
        "routing": "路由",
        "answer": "答案",
        "faithfulness": "忠实度",
        "refusal": "拒答",
        "security": "安全",
        "execution_error": "执行错误",
    }
    for key, label in labels.items():
        values = failures[key]
        lines.append(f"- {label}：{', '.join(values) if values else '无'}")
    lines.extend(["", "## Judge 稳定性", "", f"- Case 数：{len(metrics['judge_stability'])}"])
    return "\n".join(lines) + "\n"
