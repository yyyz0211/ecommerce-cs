# RAG Answer Evaluation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clean 100 evaluation annotations and build an online evaluator that reports deterministic metrics, Quality Judge scores, and Faithfulness Judge scores separately.

**Architecture:** Add an isolated `app/evaluation/` package for v2 dataset contracts, deterministic metrics, two Judge clients, guarded online execution, checkpointing, and reporting. The runner invokes the current Agent against a dedicated evaluation database, captures retrieval diagnostics separately from the evidence actually returned to the Agent, then evaluates the final answer through rules and two independent Judges.

**Tech Stack:** Python 3.9, Pydantic, SQLAlchemy async, OpenAI-compatible `AsyncOpenAI`, LangGraph, pytest/pytest-asyncio, JSONL, Markdown.

---

## File map

- `app/evaluation/schemas.py`: annotations, execution traces, metrics, Judge results.
- `app/evaluation/dataset.py`: JSONL loading, validation, summaries.
- `app/evaluation/deterministic.py`: pure rule metrics.
- `app/evaluation/judges.py`: independent Quality/Faithfulness prompts and retry logic.
- `app/evaluation/database.py`: evaluation DB guard, engine, deterministic seed.
- `app/evaluation/runner.py`: Agent/RAG execution, evidence extraction, checkpoint/resume.
- `app/evaluation/report.py`: JSON and Markdown aggregation.
- `scripts/migrate_rag_eval_v2.py`: migration scaffold and validation.
- `scripts/rag_answer_eval.py`: online CLI.
- `data/rag_eval/*_v2.jsonl`: reviewed annotations.
- `tests/test_eval_*.py`: focused offline tests.

### Task 1: Define the v2 annotation contract

**Files:** Create `app/evaluation/__init__.py`, `app/evaluation/schemas.py`; test `tests/test_eval_schemas.py`.

- [ ] **Step 1: Write failing tests** for an answerable RAG case, a `no_answer` case containing required evidence, a business-tool case without tools, duplicate FAQ labels, and missing atomic answer key points.

```python
def test_no_answer_rejects_required_evidence():
    payload = valid_rag_case()
    payload["knowledge_status"] = "no_answer"
    with pytest.raises(ValidationError, match="no_answer"):
        AnswerEvalCase.model_validate(payload)


def test_business_tool_requires_expected_tools():
    payload = valid_tool_case()
    payload["expected_tools"] = []
    with pytest.raises(ValidationError, match="expected_tools"):
        AnswerEvalCase.model_validate(payload)
```

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_schemas.py`; expect `ModuleNotFoundError: app.evaluation`.

- [ ] **Step 3: Implement** `EvidenceLabel`, `RelevanceLabels`, and `AnswerEvalCase` using Pydantic. Use literals for `expected_behavior`, `knowledge_status`, and `annotation_version`; use `model_validator` for cross-field invariants.

```python
class RelevanceLabels(BaseModel):
    required: list[EvidenceLabel] = Field(default_factory=list)
    acceptable: list[EvidenceLabel] = Field(default_factory=list)
    insufficient: list[EvidenceLabel] = Field(default_factory=list)

    def strict_ids(self) -> set[str]:
        return {item.faq_id for item in self.required}

    def acceptable_ids(self) -> set[str]:
        return self.strict_ids() | {item.faq_id for item in self.acceptable}
```

- [ ] **Step 4: Verify GREEN.** Run `pytest -q tests/test_eval_schemas.py`; expect all pass.

- [ ] **Step 5: Commit.** Stage only Task 1 files; commit `feat: define answer evaluation contracts`.

### Task 2: Load, validate, and clean all annotations

**Files:** Create `app/evaluation/dataset.py`, `scripts/migrate_rag_eval_v2.py`, `data/rag_eval/production_hard_cases_v2.jsonl`, `data/rag_eval/expanded_scope_cases_v2.jsonl`, `tests/test_eval_dataset.py`; modify `tests/test_rag_eval_datasets.py`.

- [ ] **Step 1: Write failing tests** for duplicate case IDs, unknown FAQ IDs, behavior/relevance distributions, exactly 100 unique cases, required answer fields, and the disputed invoice case.

```python
def test_invoice_title_change_case_is_not_marked_answerable():
    case = cases_by_id["prod_hard_026"]
    assert case.knowledge_status == "no_answer"
    assert "54ac7e855de40340" not in case.relevance_labels.acceptable_ids()
    assert any(x.faq_id == "54ac7e855de40340" for x in case.relevance_labels.insufficient)
```

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_dataset.py tests/test_rag_eval_datasets.py`; expect missing loader/files.

- [ ] **Step 3: Implement** `load_answer_eval_cases(path, faq_path)` so it parses every line, aggregates all schema/unknown-ID errors, rejects duplicate IDs, and validates labels against `jd_faq_clean_keywords.jsonl`. Implement `summarize_annotations()` with sorted behavior, scenario, difficulty, category, knowledge-status, and relevance counters.

- [ ] **Step 4: Implement migration scaffold.** It copies immutable legacy fields into `legacy_expected_*`, emits empty v2 fields, refuses overwrite without `--overwrite`, and offers `--validate-only`. It must not infer relevance automatically.

- [ ] **Step 5: Audit 60 production cases.** Read each referenced FAQ body, classify IDs as `required`, `acceptable`, or `insufficient`, set `no_answer` where the KB lacks support, and write atomic `answer_key_points`, concrete `forbidden_claims`, notes, and v2 version.

- [ ] **Step 6: Audit 40 expanded cases.** Preserve exactly 20 RAG / 10 tool / 10 no-answer behavior cases. Add expected tools, refusal semantics, relevance labels, answer key points, and forbidden claims. A RAG-routing case may use `knowledge_status=no_answer` when the correct behavior is evidence-aware refusal.

- [ ] **Step 7: Verify GREEN.** Run dataset tests and:

```bash
python3 scripts/migrate_rag_eval_v2.py --validate-only \
  data/rag_eval/production_hard_cases_v2.jsonl \
  data/rag_eval/expanded_scope_cases_v2.jsonl
```

Expect 100 unique valid cases and no unknown FAQ IDs.

- [ ] **Step 8: Commit.** Stage only Task 2 files; commit `data: migrate rag evaluation annotations to v2`.

### Task 3: Implement deterministic metrics

**Files:** Modify `app/evaluation/schemas.py`; create `app/evaluation/deterministic.py`, `tests/test_eval_deterministic.py`.

- [ ] **Step 1: Write failing tests** proving strict and acceptable recall differ; insufficient-only evidence is not a hit; Candidate Recall uses Top20; tool metrics expose missing/extra tools; citations must resolve to returned URLs; refusal matching normalizes whitespace/case; forbidden/security matches preserve snippets; execution errors stay in denominators.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_deterministic.py`; expect missing module/functions.

- [ ] **Step 3: Implement pure APIs:**

```python
evaluate_retrieval(case, selected_faq_ids, candidate_faq_ids) -> RetrievalMetrics
evaluate_tools(case, actual_tool_names) -> ToolMetrics
evaluate_answer_rules(case, answer, evidence_urls) -> RuleMetrics
aggregate_deterministic(results) -> DeterministicAggregate
percentile(values, value) -> Optional[float]
```

Return matched/missing IDs, tools, citations, key points, forbidden text, refusal text, and sensitive text with numeric metrics. Do not use semantic matching in this layer.

- [ ] **Step 4: Verify GREEN.** Run `pytest -q tests/test_eval_deterministic.py`; expect all pass.

- [ ] **Step 5: Commit.** Commit Task 3 files as `feat: add deterministic answer evaluation metrics`.

### Task 4: Implement independent dual Judges

**Files:** Modify `app/config.py`, `.env.example`, `app/evaluation/schemas.py`; create `app/evaluation/judges.py`, `tests/test_eval_judges.py`.

- [ ] **Step 1: Write failing tests** with a fake async client: valid 0-4 Quality output; claim-level Faithfulness output; unknown evidence ID rejection; two repair retries; terminal `judge_error`; prompt separation; untrusted-data delimiters.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_judges.py`; expect missing Judge implementation.

- [ ] **Step 3: Add configuration:**

```python
ANSWER_JUDGE_MODEL = os.getenv("ANSWER_JUDGE_MODEL", LLM_MODEL)
ANSWER_JUDGE_API_KEY = os.getenv("ANSWER_JUDGE_API_KEY", OPENAI_API_KEY)
ANSWER_JUDGE_BASE_URL = os.getenv("ANSWER_JUDGE_BASE_URL", OPENAI_BASE_URL)
ANSWER_JUDGE_TIMEOUT_SECONDS = float(os.getenv("ANSWER_JUDGE_TIMEOUT_SECONDS", "60"))
ANSWER_JUDGE_MAX_RETRIES = int(os.getenv("ANSWER_JUDGE_MAX_RETRIES", "2"))
```

- [ ] **Step 4: Implement schemas.** Quality output contains 0-4 `correctness`, `completeness`, `relevance`, `actionability`, `behavior_correct`, missing key points, forbidden-claim violations, and reason. Faithfulness output contains claim text, `supported|partially_supported|unsupported|contradicted`, evidence IDs, 0-4 score, citation correctness, and reason. `JudgeExecution` contains parsed result or error, raw responses, attempts, model, prompt version, and latency.

- [ ] **Step 5: Implement calls.** Each Judge gets an independent system prompt, temperature 0, JSON-only response, Pydantic validation, initial call plus two repair attempts with exponential backoff, raw response retention, and error return instead of an exception. Quality cannot see Faithfulness output. Faithfulness cannot see answer key points. Validate all evidence IDs.

- [ ] **Step 6: Verify GREEN.** Run `pytest -q tests/test_eval_judges.py`; expect no network and all pass.

- [ ] **Step 7: Commit.** Commit Task 4 files as `feat: add dual llm answer judges`.

### Task 5: Guard and seed an isolated evaluation database

**Files:** Modify `app/config.py`, `.env.example`; create `app/evaluation/database.py`, `tests/test_eval_database.py`.

- [ ] **Step 1: Write failing tests** for missing `EVAL_DATABASE_URL`, normalized equality with `DATABASE_URL`, distinct DB acceptance, and deterministic seeded user/orders/logistics.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_database.py`; expect missing guard.

- [ ] **Step 3: Implement** optional `EVAL_DATABASE_URL` with no fallback plus:

```python
validate_eval_database_url(eval_url, application_url) -> None
create_eval_session_factory(eval_url) -> async_sessionmaker[AsyncSession]
reset_and_seed_eval_database(engine) -> EvalSeedIdentity
```

Normalize driver aliases and compare host/port/database without logging credentials. Seed `rag_eval_user`, orders `EVAL20260001`-`EVAL20260004`, four statuses, items, logistics, and one after-sale record.

- [ ] **Step 4: Verify GREEN.** Run `pytest -q tests/test_eval_database.py`; expect all pass.

- [ ] **Step 5: Commit.** Commit Task 5 files as `feat: isolate answer evaluation database`.

### Task 6: Execute the current Agent/RAG and checkpoint results

**Files:** Modify `app/evaluation/schemas.py`; create `app/evaluation/runner.py`, `tests/test_eval_runner.py`.

- [ ] **Step 1: Write failing injected-runner tests** for actual RAG tool evidence extraction, separate Dense Top20 diagnostics, one conversation per case, per-case execution errors, Judge errors without zero scores, repetitions, and resume behavior.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_runner.py`; expect missing runner.

- [ ] **Step 3: Implement evidence extraction.** Convert `search_faq_knowledge` tool `result.data["matches"]` to stable `RAG-1...` evidence. Convert business tool results to `TOOL-1...`. Only these actual tool results go to Faithfulness Judge.

- [ ] **Step 4: Implement separate retrieval diagnostics.** For RAG-routing cases call `run_rag_pipeline(case.query, top_k=5, dense_top_k=20)` and store Dense Top20 and selected IDs. Never substitute this diagnostic trace for evidence actually returned to the Agent.

- [ ] **Step 5: Implement `run_case()`.** Create a fresh evaluation conversation, construct the user message, call current `run_agent()` to retain `AgentResult.tool_calls`, capture timing, run deterministic metrics, then invoke both Judges independently. Do not use `process_agent_message()` because it schedules memory writes and discards tool traces.

- [ ] **Step 6: Implement checkpoint/resume.** Append one fsynced JSONL record per `(run_id, case_id, repetition)`. Resume skips exact completed keys. A truncated final line is recoverable. `--retry-errors` controls whether errored attempts rerun.

- [ ] **Step 7: Verify GREEN.** Run `pytest -q tests/test_eval_runner.py`; expect all pass without real network/DB.

- [ ] **Step 8: Commit.** Commit Task 6 files as `feat: run end-to-end answer evaluation`.

### Task 7: Build multidimensional reports

**Files:** Create `app/evaluation/report.py`, `tests/test_eval_report.py`.

- [ ] **Step 1: Write failing tests** requiring no composite score, visible error denominators, separate strict/acceptable retrieval, independent Quality/Faithfulness summaries, P50/P95/P99, six failure groups, and repetition mean/stddev/agreement.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_eval_report.py`; expect missing report module.

- [ ] **Step 3: Implement `build_result_payload()`.** Retain every attempt, input, evidence, tool trace, raw Judge response, model/prompt version, error, and timing.

- [ ] **Step 4: Implement `build_markdown_report()`.** Render dataset distribution, retrieval, routing, Quality, Faithfulness, refusal/security, latency/errors, grouped failures, and Judge stability. Never emit `overall_score`, `total_score`, or `composite_score`. Exclude Judge errors from score means but report valid count over total and Judge error rate.

- [ ] **Step 5: Verify GREEN.** Run `pytest -q tests/test_eval_report.py`; expect all pass.

- [ ] **Step 6: Commit.** Commit Task 7 files as `feat: report multidimensional answer quality`.

### Task 8: Add CLI and documentation

**Files:** Create `scripts/rag_answer_eval.py`, `tests/test_rag_answer_eval_cli.py`; modify `README.md`.

- [ ] **Step 1: Write failing CLI tests** for both default v2 datasets, early DB guard, `--limit`, `--repetitions`, `--resume`, `--retry-errors`, `--reset-eval-db`, `--judge-model`, and unique run paths.

- [ ] **Step 2: Verify RED.** Run `pytest -q tests/test_rag_answer_eval_cli.py`; expect missing CLI.

- [ ] **Step 3: Implement CLI startup order:** validate datasets → validate evaluation DB isolation → validate credentials → optionally reset/seed evaluation DB → execute → finalize JSON → render Markdown. No LLM call may occur before data and DB validation.

- [ ] **Step 4: Document exact usage:**

```bash
EVAL_DATABASE_URL=mysql+aiomysql://root@localhost:3306/ecommerce_cs_eval \
python3 scripts/rag_answer_eval.py --reset-eval-db --repetitions 3
```

Document output files, prerequisites, resume, metric meanings, and that reset affects only the guarded evaluation DB.

- [ ] **Step 5: Run offline suite.** Run all `tests/test_eval_*.py`, CLI tests, and existing RAG eval tests; expect all pass without network calls.

- [ ] **Step 6: Commit.** Commit Task 8 files as `feat: add online rag answer evaluation cli`.

### Task 9: Run online smoke and baseline evaluation

**Files:** Create `data/rag_eval/answer_runs/<run-id>/results.json`, `report.md`; modify `.gitignore` only if raw artifacts should remain local.

- [ ] **Step 1: Check configuration** without printing API keys or DB passwords; confirm evaluation and application DBs differ.

- [ ] **Step 2: Run one RAG, one tool, and one no-answer case.** Inspect final answer, tool trace, actual evidence, diagnostic retrieval, deterministic metrics, and both Judge outputs.

- [ ] **Step 3: Run the complete baseline:** `python3 scripts/rag_answer_eval.py --reset-eval-db --repetitions 3`. Expect 300 attempt records and no unhandled exception.

- [ ] **Step 4: Reconcile invariants:** 300 attempts; visible execution/Judge errors; resolvable evidence IDs; 20/10/10 expanded distribution; no overall score; P50/P95/P99 and Judge agreement present.

- [ ] **Step 5: Commit safe artifacts.** Commit fixed-fixture results if they contain no sensitive data; otherwise ignore raw results and commit only an anonymized report.

### Task 10: Final verification and review

**Files:** Verify all files from Tasks 1-9.

- [ ] **Step 1: Run full tests:** `pytest -q`; expect all pass.

- [ ] **Step 2: Run syntax/data/diff validation:**

```bash
python3 -m py_compile app/evaluation/*.py scripts/migrate_rag_eval_v2.py scripts/rag_answer_eval.py
python3 scripts/migrate_rag_eval_v2.py --validate-only \
  data/rag_eval/production_hard_cases_v2.jsonl \
  data/rag_eval/expanded_scope_cases_v2.jsonl
git diff --check
```

- [ ] **Step 3: Verify every acceptance criterion** in `docs/superpowers/specs/2026-06-21-rag-evaluation-expansion-design.md`, attaching online-run evidence where required.

- [ ] **Step 4: Invoke `superpowers:requesting-code-review`**, resolve findings, and rerun affected tests.

- [ ] **Step 5: Invoke `superpowers:finishing-a-development-branch`** only after offline tests and the online baseline pass.
