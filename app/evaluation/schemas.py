"""答案级评测的数据契约。"""

from __future__ import annotations

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator


class EvidenceLabel(BaseModel):
    """一条人工复核后的 FAQ 相关性标注。"""

    faq_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class RelevanceLabels(BaseModel):
    """required / acceptable / insufficient 四级口径中的 FAQ 三级列表。

    no_answer 属于 case 级 knowledge_status，因此不在这里重复表达。
    """

    required: list[EvidenceLabel] = Field(default_factory=list)
    acceptable: list[EvidenceLabel] = Field(default_factory=list)
    insufficient: list[EvidenceLabel] = Field(default_factory=list)

    def strict_ids(self) -> set[str]:
        return {item.faq_id for item in self.required}

    def acceptable_ids(self) -> set[str]:
        return self.strict_ids() | {item.faq_id for item in self.acceptable}

    def all_ids(self) -> set[str]:
        return self.acceptable_ids() | {item.faq_id for item in self.insufficient}

    @model_validator(mode="after")
    def validate_unique_faq_labels(self):
        ids = [
            item.faq_id
            for group in (self.required, self.acceptable, self.insufficient)
            for item in group
        ]
        if len(ids) != len(set(ids)):
            raise ValueError("同一个 FAQ ID 不能在多个相关性等级中重复标注")
        return self


class AnswerEvalCase(BaseModel):
    """一条 v2 端到端评测样例。"""

    id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    category: str = Field(min_length=1)
    difficulty: str = Field(min_length=1)
    tags: list[str]
    source: str = Field(min_length=1)
    scenario_type: str = Field(min_length=1)
    expected_behavior: Literal["rag", "business_tool", "no_answer"]
    knowledge_status: Literal["answerable", "no_answer"]
    relevance_labels: RelevanceLabels
    answer_key_points: list[str]
    forbidden_claims: list[str]
    expected_tools: list[str]
    acceptable_refusal_patterns: list[str]
    annotation_notes: str
    annotation_version: Literal["v2"]
    legacy_expected_faq_ids: list[str] = Field(default_factory=list)
    legacy_expected_titles: list[str] = Field(default_factory=list)

    @field_validator(
        "answer_key_points",
        "forbidden_claims",
        "expected_tools",
        "acceptable_refusal_patterns",
    )
    @classmethod
    def validate_non_blank_list_items(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("列表项不能为空")
        return values

    @model_validator(mode="after")
    def validate_behavior_contract(self):
        labels = self.relevance_labels
        if not self.answer_key_points:
            raise ValueError("answer_key_points 不能为空")
        if self.knowledge_status == "no_answer" and (labels.required or labels.acceptable):
            raise ValueError("no_answer case 不能包含 required 或 acceptable 证据")
        if (
            self.expected_behavior == "rag"
            and self.knowledge_status == "answerable"
            and not labels.acceptable_ids()
        ):
            raise ValueError("answerable rag case 必须包含 required 或 acceptable 证据")
        if self.expected_behavior == "business_tool" and not self.expected_tools:
            raise ValueError("business_tool case 必须提供 expected_tools")
        if self.expected_behavior != "business_tool" and self.expected_tools:
            raise ValueError("只有 business_tool case 可以提供 expected_tools")
        if self.expected_behavior == "no_answer":
            if self.knowledge_status != "no_answer":
                raise ValueError("no_answer behavior 必须使用 no_answer knowledge_status")
            if not self.acceptable_refusal_patterns:
                raise ValueError("no_answer behavior 必须提供 acceptable_refusal_patterns")
        return self


class RetrievalMetrics(BaseModel):
    strict_first_hit_rank: Optional[int] = None
    acceptable_first_hit_rank: Optional[int] = None
    strict_mrr: float
    acceptable_mrr: float
    strict_hit_at_1: bool
    strict_hit_at_3: bool
    strict_hit_at_5: bool
    acceptable_hit_at_1: bool
    acceptable_hit_at_3: bool
    acceptable_hit_at_5: bool
    candidate_strict_recall_at_20: bool
    candidate_acceptable_recall_at_20: bool
    insufficient_count: int
    insufficient_ratio: float


class ToolMetrics(BaseModel):
    expected_tools: list[str]
    actual_tools: list[str]
    missing_tools: list[str]
    extra_tools: list[str]
    exact_match: bool


class RuleMetrics(BaseModel):
    matched_key_points: list[str]
    missing_key_points: list[str]
    key_point_coverage: float
    matched_forbidden_claims: list[str]
    matched_refusal_patterns: list[str]
    refusal_matched: bool
    valid_citations: list[str]
    invalid_citations: list[str]
    security_violations: list[str]


class QualityJudgeResult(BaseModel):
    correctness: int = Field(ge=0, le=4)
    completeness: int = Field(ge=0, le=4)
    relevance: int = Field(ge=0, le=4)
    actionability: int = Field(ge=0, le=4)
    behavior_correct: bool
    missing_key_points: list[str]
    violated_forbidden_claims: list[str]
    reason: str


class ClaimAssessment(BaseModel):
    claim: str
    support_status: Literal[
        "supported",
        "partially_supported",
        "unsupported",
        "contradicted",
    ]
    evidence_ids: list[str]
    reason: str


class FaithfulnessJudgeResult(BaseModel):
    claims: list[ClaimAssessment]
    faithfulness_score: int = Field(ge=0, le=4)
    citation_correct: bool
    reason: str


class JudgeExecution(BaseModel):
    judge_type: Literal["quality", "faithfulness"]
    result: Optional[Union[QualityJudgeResult, FaithfulnessJudgeResult]] = None
    judge_error: Optional[str] = None
    raw_responses: list[str] = Field(default_factory=list)
    attempts: int = Field(ge=0)
    model: str
    prompt_version: str
    latency_ms: float = Field(ge=0)


class CaseRunResult(BaseModel):
    run_id: str
    case_id: str
    repetition: int = Field(ge=1)
    answer: str = ""
    tool_calls: list[dict] = Field(default_factory=list)
    evidence: dict[str, dict] = Field(default_factory=dict)
    candidate_faq_ids: list[str] = Field(default_factory=list)
    selected_faq_ids: list[str] = Field(default_factory=list)
    retrieval_metrics: Optional[RetrievalMetrics] = None
    tool_metrics: Optional[ToolMetrics] = None
    rule_metrics: Optional[RuleMetrics] = None
    quality_judge: Optional[JudgeExecution] = None
    faithfulness_judge: Optional[JudgeExecution] = None
    execution_error: Optional[str] = None
    diagnostic_error: Optional[str] = None
    latency_ms: float = Field(ge=0)
