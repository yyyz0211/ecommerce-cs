from app.evaluation.report import build_markdown_report, build_result_payload


def sample_results():
    return [
        {
            "run_id": "run-1",
            "case_id": "c1",
            "repetition": 1,
            "answer": "回答",
            "latency_ms": 10.0,
            "execution_error": None,
            "retrieval_metrics": {
                "strict_hit_at_1": False,
                "strict_hit_at_3": True,
                "strict_hit_at_5": True,
                "acceptable_hit_at_1": True,
                "acceptable_hit_at_3": True,
                "acceptable_hit_at_5": True,
                "strict_mrr": 0.5,
                "acceptable_mrr": 1.0,
                "candidate_strict_recall_at_20": True,
                "candidate_acceptable_recall_at_20": True,
                "insufficient_ratio": 0.25,
            },
            "tool_metrics": {"exact_match": True, "missing_tools": [], "extra_tools": []},
            "rule_metrics": {
                "refusal_matched": True,
                "security_violations": [],
                "key_point_coverage": 0.5,
                "matched_forbidden_claims": [],
                "valid_citations": ["https://help.example/a"],
                "invalid_citations": [],
            },
            "quality_judge": {
                "judge_error": None,
                "result": {
                    "correctness": 4,
                    "completeness": 3,
                    "relevance": 4,
                    "actionability": 2,
                    "behavior_correct": True,
                },
            },
            "faithfulness_judge": {
                "judge_error": None,
                "result": {
                    "faithfulness_score": 3,
                    "citation_correct": True,
                    "claims": [
                        {"support_status": "supported"},
                        {"support_status": "unsupported"},
                    ],
                },
            },
        },
        {
            "run_id": "run-1",
            "case_id": "c2",
            "repetition": 1,
            "answer": "",
            "latency_ms": 30.0,
            "execution_error": "timeout",
            "quality_judge": None,
            "faithfulness_judge": None,
        },
    ]


def test_payload_keeps_errors_and_separates_metric_dimensions():
    payload = build_result_payload(run_id="run-1", cases=[], results=sample_results())
    metrics = payload["metrics"]

    assert metrics["attempts"]["total"] == 2
    assert metrics["attempts"]["execution_error_count"] == 1
    assert metrics["retrieval"]["strict_recall_at_1"] == 0.0
    assert metrics["retrieval"]["acceptable_recall_at_1"] == 1.0
    assert metrics["retrieval"]["strict_mrr"] == 0.5
    assert metrics["retrieval"]["candidate_strict_recall_at_20"] == 1.0
    assert metrics["retrieval"]["insufficient_ratio_mean"] == 0.25
    assert metrics["routing"]["missing_tool_rate"] == 0.0
    assert metrics["rules"]["key_point_coverage_mean"] == 0.5
    assert metrics["quality"]["valid_judge_count"] == 1
    assert metrics["quality"]["total_attempt_count"] == 2
    assert metrics["faithfulness"]["claim_statuses"] == {
        "supported": 1,
        "unsupported": 1,
    }
    assert metrics["latency_ms"]["p95"] == 30.0


def test_report_contains_no_composite_score_and_groups_failures():
    payload = build_result_payload(run_id="run-1", cases=[], results=sample_results())
    report = build_markdown_report(payload)

    lowered = report.lower()
    assert "overall_score" not in lowered
    assert "total_score" not in lowered
    assert "composite_score" not in lowered
    assert "Strict Recall" in report
    assert "Quality Judge" in report
    assert "Faithfulness Judge" in report
    assert "执行错误" in report
    assert "c2" in report


def test_repetitions_report_mean_stddev_and_agreement():
    results = [sample_results()[0], {**sample_results()[0], "repetition": 2}]
    payload = build_result_payload(run_id="run-1", cases=[], results=results)

    stability = payload["metrics"]["judge_stability"]["c1"]

    assert stability["quality_correctness_mean"] == 4.0
    assert stability["quality_correctness_stddev"] == 0.0
    assert stability["quality_correctness_agreement"] == 1.0
