# Evaluation Audit and Targeted Improvements

Updated: 2026-12-17

## Root causes

The Candidate 01 AI-only run recorded three questions about `selfchat`, but `evaluation/scripts/local_llm_grounded_demo.json` supplied three answers about Tlawng Raft in fixed turn order. The official starter kit's `ScriptedInterviewer` calls `suggest()` but then selects `turns[turn-1].answer`; it does not examine the generated question before selecting an answer. This was a fixture defect, not a question/answer association defect in `CompetitionInterviewer`.

The null skill and job-fit scores were consistent with `provider_usage: {"deterministic": 3}`. The deterministic provider deliberately does not judge technical correctness or authorship. This is safe behavior, but the report did not distinguish an unasked area from an answered area with insufficient evidence.

There was also a report aggregation defect: `report()` selected the highest scored turn for an area and omitted contradictory turns; job-fit requirements were aggregated only from scored turns.

## Corrections

- Replaced the three game-specific answers in the official local demo script with answers addressing the actual Candidate 01 `selfchat` questions. The starter-kit files were not modified.
- Added `evaluation/adaptive_fixtures.py::select_answer_fixture()` and `evaluation/run_adaptive.py`. The driver reads the live suggestion's question, project, and area, selects an unused matching local fixture, asks the actual question, and records the paired answer. It has no turn-index fallback: an unmatched question is recorded with an empty answer and causes a nonzero exit. Ten Candidate 01 plan items matched in both modes.
- Added `answer_relevance_score` as a secondary retrieval signal. `SharedAIIntelligenceEngine.retrieve_code_context()` first retrieves candidates from the actual question plus its linked requirements, filtered to the selected repository. Answer terms can only rerank those candidates; they cannot introduce answer-only or other-project code. The adapter supplies the actual answer and linked requirement text and requests up to three records, preserving relative paths, line spans, and source/test/configuration/documentation kind in provider context and report citations.
- Added explicit `assessment_status` outcomes: `supported`, `partially_supported`, `contradicted`, `insufficient_evidence`, and `not_assessed`. The deterministic fallback reports `insufficient_evidence` with a null level; empty/placeholder responses report `not_assessed`. Local provider schema and prompt now carry the rubric status, and the assessment boundary withholds unsupported status/levels when citations are absent or invalid.
- Added the documented dimension and level rubric in `docs/ASSESSMENT_RUBRIC.md`.
- Updated skill and per-requirement report aggregation to retain every linked turn. Mixed support and contradiction is labeled `partially_supported`, includes both statuses and turn/evidence references, and receives no aggregate numeric level. `notes()` now keeps partially supported turns out of the verified bucket. Unasked requirements remain `not_assessed` rather than being assigned zero.
- Added tests for correct/wrong-project/earlier/unrelated/empty/adaptive fixture selection, answer-scoped retrieval, citation-status gates, null vs not-assessed, contradicted skill/job-fit aggregation, and stable evidence-backed ranking.

## Before and after

| Area | Before | After |
|---|---|---|
| Candidate 01 fixture | Selfchat questions paired with game-physics answers | Fixture answers address selfchat CLI, ownership, and `demo.py` trade-offs |
| Adaptive evaluation | Fixed answer by turn index | Local driver selects by actual wording, project, and area; unused fixture IDs prevent reuse |
| Retrieval context | Question only, one result requested by adapter | Question and linked requirement define candidates; answer overlap reranks only those candidates; project repo remains a hard filter; up to three provenance-bearing records |
| Missing assessment | Null level without an explicit reason | `insufficient_evidence` for substantive answers and `not_assessed` for missing/empty/unasked cases |
| Mixed report findings | Highest positive score could hide contradiction | Both findings remain visible and aggregate numeric level is withheld |

## Changed files

- `evaluation/adaptive_fixtures.py` — deterministic fixture selection by live suggestion metadata and question pattern.
- `evaluation/answer_fixtures.json` — Candidate 01 answer fixtures for project/area/requirement and follow-up patterns.
- `evaluation/run_adaptive.py` — imports fixture repositories as data, calls the real interviewer methods, saves the matched conversation, and exits nonzero on misses.
- `evaluation/scripts/local_llm_grounded_demo.json` — corrected three fixed-turn answers.
- `src/ai_interviewer/interview/intelligence_engine.py` — question/requirement-first retrieval with answer-based reranking.
- `src/ai_interviewer/protocol/competition.py` — supplies answer and requirement retrieval context; exposes non-masking per-area/per-requirement aggregation.
- `src/ai_interviewer/protocol/intelligence.py` — status schema, rubric prompt, deterministic status, and evidence/status validation.
- `tests/unit/test_adaptive_fixtures.py`, `tests/unit/test_answer_scoped_context.py`, `tests/unit/test_shared_intelligence.py`, `tests/integration/test_competition_workflow.py` — added regression coverage.
- `docs/ASSESSMENT_RUBRIC.md`, `docs/audit/EVALUATION_IMPROVEMENT_AUDIT.md`, `README.md`, `docs/architecture/ARCHITECTURE.md`, and `docs/development/IMPLEMENTATION_STATUS.md` — audit, rubric, usage, and current results.

## Verification

- Full test suite: **306 passed, 2 skipped in 24.02s**.
- Official starter-kit harness, Candidate 01 and corrected three-turn script: Copilot **exit 0**, AI-only **exit 0**. Both returned valid protocol/evidence and no latency violations after the final report change. Local inference was disabled for this contract check; both report `provider_usage: {"deterministic": 3}`.
- Adaptive fixture driver, Candidate 01: both Copilot and AI-only completed ten planned turns with **zero fixture misses** and `provider_usage: {"deterministic": 10}`.
- These harness runs were invoked from PowerShell for workspace testing; the starter kit documents PowerShell as unsupported. They are not supported-platform certification.
- Focused provider tests use a fake llama.cpp HTTP response to validate JSON response parsing and evidence-index checks. A real local request did **not** complete: the server logged that the Qwen model loaded and listened on loopback, but the default 19-second provider request timed out; a subsequent longer-timeout attempt and health probe also failed to return. No real model assessment is claimed.

## Remaining work

1. Diagnose local Qwen server/request hang and reproduce a valid assessment within the harness's method limit.
2. Re-run both modes on a supported Linux/WSL/Kaggle/Colab runtime and on all six candidates.
3. Human-review assessment calibration, especially contradictions and unsupported authorship claims; do not treat this deterministic harness as a quality score.
4. Verify report/ranking behavior across all candidate reports with a common JD, then continue target Kaggle runtime packaging.
