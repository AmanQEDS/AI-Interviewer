# Evaluation Audit and Targeted Improvement Plan

Date: 2026-12-17

## Confirmed causes and defects

| Finding | Root cause | Affected code/data | Planned correction | Regression coverage |
|---|---|---|---|---|
| Candidate 01 answers were about the wrong project | `local_llm_grounded_demo.json` sets every question to `null`, so the starter harness asks the generated question, but it always selects the answer at the same turn index. Its three answers described Tlawng Raft while the recorded questions were all about `selfchat`. | `evaluation/scripts/local_llm_grounded_demo.json`; `vendor/starter-kit/harness/interview.py::ScriptedInterviewer.choose/answer` | Correct the fixture answers and add a separate project/area/question-aware fixture selector and runner. Leave the official starter kit untouched. | Selector tests cover correct match, wrong project, stale/earlier question, empty answer, unrelated question, and adaptive follow-up. Run official modes and the adaptive runner. |
| Null skill and job-fit scores were misread as a report defect | The selected provider was deterministic (`provider_usage: {deterministic: 3}`); it intentionally records answers and returns no score because it cannot establish correctness or authorship. | `protocol/intelligence.py::DeterministicProvider`; report output | Preserve null as “insufficient evidence”; add explicit assessment status in reports and document the rubric/evidence gates. Do not fabricate scores. | Deterministic assessment and report tests; inspect provider usage in both modes. |
| Contradicted evidence could be hidden by a positive score | Skill aggregation selected only the highest scored turn. Job-fit aggregation did the same and excluded null-score contradictions. | `protocol/competition.py::CompetitionInterviewer.report` | Aggregate all linked turn outcomes. If support and contradiction coexist, withhold the aggregate level and expose both outcomes and their turn/evidence references. Assess each requirement independently. | Mixed support/contradiction tests for skill and job-fit aggregation; null/not-assessed tests. |

## Traced execution path

1. `CompetitionInterviewer.start()` prepares resume projects, repository indexes, JD requirements, and a deterministic question plan.
2. `suggest()` returns the next planned item, including question, area, project, and requirement IDs.
3. `asked()` validates and stores the actual question. AI-only requires exact suggested wording; Copilot may use its own question and the adapter classifies that wording.
4. `record()` binds the answer to that stored question, filters code retrieval to the planned project's repository, passes question/requirements/evidence/history to the assessment provider, and records provider identity and fallback errors.
5. `notes()` groups turn findings; `report()` aggregates skills and each JD requirement; `rank()` deterministically orders reports.
6. The official starter harness's scripted mode calls `suggest()`, but `ScriptedInterviewer.answer(turn)` selects `turns[turn-1].answer`; it does not inspect the suggestion before selecting the answer. The mismatched answers therefore came from fixture design, not from question/answer state association in the adapter.

## Evidence retrieval and inference findings

- `CompetitionInterviewer.record()` passes the actual asked question to `SharedAIIntelligenceEngine.retrieve_code_context()` and passes the selected project repository as a hard filter. Repository retrieval is isolated; a question for one planned project does not search other project repositories.
- `EvidenceRetriever` scores symbols, paths, docstrings, excerpts, and decorators using deterministic lexical overlap and returns source records with line provenance. It is lexical retrieval, not semantic relevance or proof of authorship/correctness.
- The answer is not currently part of the retrieval query. The local provider receives the answer separately alongside question-scoped evidence and must identify unsupported/mismatched claims; evidence references are checked against the supplied context.
- The deterministic provider is the default and returns a null level. Local inference is opt-in; health checks do not prove inference succeeded. Recent local timeouts/fallback remain a separate known limitation.

## Scope and regression risks

- Do not change question planning, the seven-method protocol, the ten-question limit, candidate repository execution policy, or provider selection as part of this correction.
- The new adaptive fixture driver is a development/evaluation tool; the official starter kit and its fixed-turn script format remain untouched.
- Report output gains explicit status/turn details. Keep existing keys and null-level behavior for protocol compatibility.
- Deterministic lexical matching cannot resolve arbitrary paraphrases. No model-generated assessment is treated as validated solely because code exists or keywords overlap.

## Follow-up not claimed complete by this audit

The target-platform Qwen inference test, all-six-candidate evaluation, broader ranking fixture coverage/common-JD run, human-reviewed score calibration, and a fully measured Kaggle runtime remain outstanding. A basic deterministic evidence-backed ranking stability regression now passes. Do not treat deterministic harness success as model success.
