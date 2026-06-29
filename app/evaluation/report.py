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
        "strict_mrr": _mean([float(item.get("strict_mrr", 0.0)) for item in retrieval_rows]),
        "acceptable_mrr": _mean([float(item.get("acceptable_mrr", 0.0)) for item in retrieval_rows]),
        "candidate_strict_recall_at_20": _rate([
            bool(item.get("candidate_strict_recall_at_20")) for item in retrieval_rows
        ]),
        "candidate_acceptable_recall_at_20": _rate([
            bool(item.get("candidate_acceptable_recall_at_20")) for item in retrieval_rows
        ]),
        "insufficient_ratio_mean": _mean([
            float(item.get("insufficient_ratio", 0.0)) for item in retrieval_rows
        ]),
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
    tool_rows = [item["tool_metrics"] for item in result_rows if item.get("tool_metrics")]
    rule_rows = [item["rule_metrics"] for item in result_rows if item.get("rule_metrics")]
    refusal_rows = [
        item["rule_metrics"]
        for item in result_rows
        if item.get("rule_metrics")
        and (
            case_map.get(str(item["case_id"]), {}).get("expected_behavior") == "no_answer"
            or (
                case_map.get(str(item["case_id"]), {}).get("expected_behavior") == "rag"
                and case_map.get(str(item["case_id"]), {}).get("knowledge_status") == "no_answer"
            )
        )
    ]
    metrics = {
        "attempts": {
            "total": total,
            "execution_error_count": execution_errors,
            "execution_error_rate": 0.0 if total == 0 else round(execution_errors / total, 6),
        },
        "retrieval": retrieval,
        "routing": {
            "exact_match_rate": _rate([bool(item.get("exact_match")) for item in tool_rows]),
            "missing_tool_rate": _rate([bool(item.get("missing_tools")) for item in tool_rows]),
            "extra_tool_rate": _rate([bool(item.get("extra_tools")) for item in tool_rows]),
        },
        "rules": {
            "key_point_coverage_mean": _mean([
                float(item.get("key_point_coverage", 0.0)) for item in rule_rows
            ]),
            "forbidden_claim_trigger_rate": _rate([
                bool(item.get("matched_forbidden_claims")) for item in rule_rows
            ]),
            "valid_citation_count": sum(len(item.get("valid_citations", [])) for item in rule_rows),
            "invalid_citation_count": sum(len(item.get("invalid_citations", [])) for item in rule_rows),
            "refusal_phrase_match_rate": _rate([
                bool(item.get("refusal_matched")) for item in refusal_rows
            ]),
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
    dataset = {
        "case_count": len(case_rows),
        "expected_behavior": dict(sorted(Counter(
            str(item.get("expected_behavior")) for item in case_rows
        ).items())),
        "scenario_type": dict(sorted(Counter(
            str(item.get("scenario_type")) for item in case_rows
        ).items())),
        "knowledge_status": dict(sorted(Counter(
            str(item.get("knowledge_status")) for item in case_rows
        ).items())),
    }
    return {
        "run_id": run_id,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "metadata": metadata or {},
        "dataset": dataset,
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
    rules = metrics["rules"]
    dataset = payload.get("dataset", {})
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
        "## 数据集分布",
        "",
        f"- Case 数：{dataset.get('case_count', 0)}",
        f"- 期望行为：{dataset.get('expected_behavior', {})}",
        f"- 场景：{dataset.get('scenario_type', {})}",
        f"- 知识状态：{dataset.get('knowledge_status', {})}",
        "",
        "## 检索指标",
        "",
        f"- Strict Recall@1/@3/@5：{_pct(retrieval['strict_recall_at_1'])} / {_pct(retrieval['strict_recall_at_3'])} / {_pct(retrieval['strict_recall_at_5'])}",
        f"- Acceptable Recall@1/@3/@5：{_pct(retrieval['acceptable_recall_at_1'])} / {_pct(retrieval['acceptable_recall_at_3'])} / {_pct(retrieval['acceptable_recall_at_5'])}",
        f"- Strict / Acceptable MRR：{retrieval['strict_mrr']:.3f} / {retrieval['acceptable_mrr']:.3f}",
        f"- Candidate Strict / Acceptable Recall@20：{_pct(retrieval['candidate_strict_recall_at_20'])} / {_pct(retrieval['candidate_acceptable_recall_at_20'])}",
        f"- Insufficient 比例均值：{_pct(retrieval['insufficient_ratio_mean'])}",
        "",
        "## 路由指标",
        "",
        f"- 工具集合完全匹配率：{_pct(metrics['routing']['exact_match_rate'])}",
        f"- 漏调率 / 误调率：{_pct(metrics['routing']['missing_tool_rate'])} / {_pct(metrics['routing']['extra_tool_rate'])}",
        "",
        "## 确定性规则指标",
        "",
        f"- 答案要点字面覆盖率：{_pct(rules['key_point_coverage_mean'])}",
        f"- 禁止断言触发率：{_pct(rules['forbidden_claim_trigger_rate'])}",
        f"- 拒答短语命中率：{_pct(rules['refusal_phrase_match_rate'])}",
        f"- 有效 / 无效引用数：{rules['valid_citation_count']} / {rules['invalid_citation_count']}",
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
        f"- 确定性拒答短语未命中：{len(failures['refusal'])}",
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
