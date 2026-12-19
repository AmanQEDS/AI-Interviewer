# Chunk 0 — Read-only implementation audit

Date: 2026-12-16  
Scope: current working tree, official problem statement/starter-kit materials, source, tests, configuration, and saved local harness artifacts. This is an implementation audit only. No application code or tests were edited during this audit.

## Executive summary

The repository has a working layered Python application, a seven-method JSON Lines adapter, an optional loopback llama.cpp/Qwen provider, deterministic fallback, evidence retrieval, and a passing local test/harness history. It is not yet a competition submission: there is no submission notebook, target-platform run, resource report, or candidate-authored `RESEARCH.md`/`SOLUTION.md`.

Key implementation risks confirmed in source:

1. Interview state is duplicated between `CompetitionInterviewer`, `DeterministicInterviewEngine`, `InterviewState`, and `QuestionManager`.
2. Copilot's actual question is assessed, but its project/requirement scope is not fully rebound. Retrieval can remain restricted to the project from the planned question.
3. Requirement IDs are generated as sequential `requirement_NNN` values, then discarded by the competition adapter. Questions, assessments, and job-fit reports do not carry stable IDs.
4. Report aggregation chooses the maximum scored level in an area without excluding a `contradicted` finding or marking that area contested. Contradictions appear in `notes()` but are not incorporated into level aggregation.
5. The LLM citation gate verifies that indices refer to supplied records. It does not independently decide whether the cited code semantically supports the answer or cap a level based on a deterministic support check.
6. `rank()` scores reports against the JD supplied to that call, but it cannot verify that all interview reports were produced under that JD. The saved six-candidate rank run had no evidence-backed scores, so it demonstrated shape and ordering only.

## Repository inventory

### Active application source

The active package contains 30 Python files:

- `src/ai_interviewer/__init__.py`, `__main__.py`
- `protocol/`: `competition.py`, `intelligence.py`, package marker
- `preparation/`: `candidate_preparation.py`, `competition_input.py`, `interview_preparation.py`, `resume_projects.py`, package marker
- `repository/`: `project_info.py`, `project_understanding.py`, `python_parser.py`, `repository_importer.py`, `repository_indexer.py`, `tree_sitter_parser.py`, package marker
- `evidence_layer/`: `claim_evidence.py`, `evidence_context.py`, `evidence_index.py`, `evidence_ledger.py`, `evidence_manager.py`, `evidence_retriever.py`, `evidence.py`, package marker
- `interview/`: `deterministic_engine.py`, `intelligence_engine.py`, `interview_state.py`, `question_manager.py`, package marker

There are 21 unit-test modules and 5 integration-test modules. `tests/contract/README.md` and `tests/adversarial/README.md` describe reserved work areas; neither directory currently contains executable test cases. Configuration includes `pyproject.toml`, `requirements-dev.txt`, and `.gitignore`. Runtime package dependencies are pinned in `pyproject.toml`, while its build dependencies use `setuptools>=68` and unpinned `wheel`. `configs/` and `notebooks/` are empty. The official starter kit is under `vendor/starter-kit/`; it is ignored by Git and must be attached separately for a Kaggle notebook. `.models/` and `.local-runtime/` are ignored local artifacts.

## Protocol and state flow

`src/ai_interviewer/__main__.py` constructs one `CompetitionInterviewer`, maps the seven JSON Lines method names to its methods, then reads one JSON request per line and writes one JSON response per line. The official starter-kit contract allows `start`, `suggest`, `asked`, `record`, `notes`, `report`, and `rank`; the kit documents the 10-question maximum, 20-second ordinary-method limit, and 10-minute `start`/`rank` limits.

| Method | Current behavior and state flow | Audit finding |
|---|---|---|
| `start` | Reads `resume.text_path` and the JD path as UTF-8 text. Calls `SharedAIIntelligenceEngine.prepare_competition_input()`, maps projects to repos, indexes/analyzes repo paths, stores build results, creates a question plan, starts the deterministic interview engine, and returns project briefs plus four area descriptions. | The passed PDF is not parsed. The starter kit supplies both `resume.pdf` and `resume.txt`, so the text file is the intended runtime input. The adapter truncates requirements to 12 and discards their IDs and priorities. |
| `suggest` | Checks adapter flags and its own turn count; in AI-only it can stop if every area has a scored answer/code evidence pair. Otherwise it asks the deterministic engine for its next question and adds project/evidence context from the adapter's plan. | Planning is precomputed. Progress does not generally re-score question priorities based on coverage. |
| `asked` | Checks the adapter's suggestion/answer flags, enforces exact text in AI-only, passes the actual text to the shared engine, stores it, and classifies the area using keyword matching. | The actual text is used, but the planned project remains authoritative for scoping in `record()`. The classifier is lexical and has no explicit requirement-ID mapping. |
| `record` | Records the answer in the shared engine, retrieves code using the actual question, normally scoped to the planned project, builds a short history, calls `AnswerAssessmentEngine`, stores answer/code evidence and assessment, and inserts a valid follow-up into the next question slot. | Adapter history includes up to three turns; the local provider reduces it to the most recent one. Only one code record is requested by this adapter path. The answer output is returned with provider identity and any fallback error. |
| `notes` | Recomputes project authorship findings and lists turn findings as verified, contradicted, or unclear. | Notes are evidence-aware, but they are derived from current adapter turns rather than the shared engine's `EvidenceLedger`. |
| `report` | Selects the maximum level per skill area, highest level per job requirement, computes project/overall verdicts, emits evidence/heuristics and provider usage. | `best_for()` ignores `finding`; a higher level can survive even if another turn is marked contradicted. No `requires_review`/contested flag is emitted. Job-fit status is represented by null levels, without a separate missing-vs-unsupported status field. |
| `rank` | Receives a JD path plus report entries (`candidate`, `report`), extracts requirement priorities, scores only levels with answer plus code/commit/build evidence, orders by ownership verdict/coverage, weighted must-have/preferred/general sums, skills, assessment count, then candidate ID. | It uses the JD supplied to rank but reports carry no JD ID for comparison, so the method cannot reject reports from another JD. It uses weighted sums (3/2/1), not a normalized average or explicit must-have coverage fraction. The official contract requires evidence-based same-job ranking but does not prescribe those numeric weights. |

### Duplicate state representations

The protocol adapter has its own `turns`, `plan`, `_pending`, `_asked`, `_suggested`, `_awaiting_answer`, and `_asked_area`. The shared engine owns a `DeterministicInterviewEngine`, which owns `InterviewState`, `QuestionManager`, an `EvidenceLedger`, and another answer/history collection. The question manager separately tracks its plan index and actual asked questions. These copies are updated in sequence, not derived from one authoritative state object. Failures between updates can leave them inconsistent, and the adapter controls report state independently of the ledger.

The limit of 10 is confirmed by the official kit, but the value is repeated in the protocol adapter, candidate preparation, interview preparation, question manager, and `InterviewState`. Adaptive questions are checked against duplicates; the original precomputed question plan is not globally deduplicated in `QuestionManager`.

## Input preparation and matching

- Resume ingestion uses only the harness-provided `text_path`; `_read()` decodes bytes as UTF-8 with replacement. The PDF is not opened. The starter kit supplies the text sidecar, so PDF parsing is not necessary for its contract unless the inputs change.
- Resume projects and claims are extracted by `ResumeProjectExtractor` from section headings/lines. URL values are parsed for their final repository path component.
- Project-to-repository matching compares normalized repository-name slugs with either the resume project's name slug or URL basename. Ambiguous or reused matches are left unresolved. It does not compare full URL host/owner, repository descriptions, or broad semantic similarity.
- JD parsing reads explicit Markdown bullets, tracks section names for `must_have`/`nice_to_have`, removes duplicates, and assigns sequential IDs such as `requirement_001`. IDs depend on order; there is no hash of text/location, category field, or persistent registry in the interview state. The competition adapter reduces these records to requirement strings.
- The adapter maps build results by repo and reports supplied status/exit code; it may attach a first non-empty log line. It does not execute the candidate's build/test commands.
- `prepare_competition_input()` analyzes the harness-materialized repository paths directly. A separate fixture-preparation path can import Git bundles. Repositories are parsed statically; the application does not execute candidate source. The harness-provided URL is not fetched.
- Repository records/retrieval include file/line locators and excerpts. The broader evidence verification helpers support path/commit/build/answer/resume/JD validation, but the competition interview path mainly relies on index-produced code records and the official harness's final reference validation. The `EvidenceLedger` exists in the deterministic engine but is not the source of the final adapter report.

## Local Qwen invocation and validation

When `AI_INTERVIEWER_LOCAL_LLM` is enabled, `CompetitionInterviewer` selects `LocalLlamaCppProvider`. Its endpoint must be loopback HTTP. The provider sends a chat-completions request with temperature 0, `max_tokens=56`, disabled Qwen thinking, a JSON Schema response format, a compact system prompt, and a user JSON object containing:

- assessment area;
- actual asked question (up to 180 characters);
- current answer (up to 500 characters);
- at most one relevant requirement string;
- at most one compact prior turn (question/answer/assessment/level);
- at most three allowed code records, each excerpt truncated to 200 characters.

The adapter currently asks retrieval for one code record. The prompt treats answer text as untrusted and tells the model to ignore instructions in it. It does not equally explicitly tell the model to ignore instruction-like text embedded in repository excerpts. The JSON Schema has `follow_up`, `level`, `rationale`, `evidence`, and `finding`; it does not have `dimension` or `proposed_level` because the area is assigned by the code. `jsonschema` is installed, but this provider parses JSON and applies `_validated_assessment()` plus manual evidence-index checks rather than calling `jsonschema.validate()` on the received object.

The provider checks each index is an integer in range. `AnswerAssessmentEngine` checks returned evidence items are in the supplied list and withholds levels when no valid evidence remains. These are useful format/provenance gates, not a deterministic semantic check that a cited code excerpt supports the answer or that level 3/4 reasoning is justified. Provider/JSON/timeouts yield an explicitly labeled deterministic fallback with null skill level. Follow-up validation checks for one line and a `?`; scope relevance is prompted but not deterministically verified.

Representative anonymized request shape (values shortened; this is reconstructed from the current payload builder, not a captured raw HTTP body):

```json
{
  "area": "design_reasoning",
  "question": "Why use a fixed timestep?",
  "answer": "It keeps physics independent of rendering rate...",
  "requirements": [],
  "conversation_history": [{"question": "...", "answer": "...", "assessment": "...", "level": 2}],
  "code_evidence": [{"type": "code", "repo": "project_a", "path": "src/update.js", "start_line": 12, "end_line": 18, "excerpt": "..."}]
}
```

Representative response shape and recorded outcome (content illustrative; the raw provider response is not persisted):

```json
{
  "follow_up": null,
  "level": 2,
  "rationale": "Explains fixed update behavior",
  "evidence": [1],
  "finding": "supported"
}
```

The final saved candidate-01 runs report three `local_llama_cpp` assessments in each mode; the transcript stores adapter feedback and report-level scores, not the complete HTTP payload/raw model message. Saved metrics: Copilot record mean/max 15.17s/17.68s; AI-only 9.63s/9.84s. These were executed from PowerShell; the starter-kit README explicitly does not support that host for harness execution. Re-run in WSL/Kaggle before treating those as supported-platform results.

## Reports, contradictions, ownership, and ranking

- The per-turn assessor allows `supported`, `contradicted`, or `unclear`. `notes()` places contradicted findings in `contradicted` with the turn evidence. `report()` independently chooses the highest level by area and requirement; it does not consult findings/contradictions while aggregating.
- Project claims begin as `unverifiable` and may include retrieved code/test evidence. A retrieved match does not change the claim status to verified.
- `Not Author` is assigned when a narrow explicit whole-project denial pattern matches an ownership answer and repo evidence exists. `Author` requires a valid Git signature marker, exact commit author-email match with a resume email, and a supported level 3/4 ownership answer citing code. Otherwise the project stays Inconclusive. These are local signals; no external identity/key binding or human-reviewed verdict validation exists.
- Ranking scores require paired answer plus code/commit/build evidence. It gives fixed weights 3 for must-have, 2 for nice-to-have, and 1 for general requirements, then uses a lexicographic tuple and stable candidate ID. The six saved reports used for the ranking had no scored areas; all six tied. No ranking unit-test module was found. Same-JD provenance and mode separation are not validated by `rank()` itself.

## Tests, harnesses, and current evidence

- Unit: 21 test modules covering parsing, indexing, evidence helpers, interview state/question manager, provider validation, preparation, retrieval, and safety paths.
- Integration: 5 modules covering competition workflow, deterministic engine, repository import/indexing, and multilanguage indexing.
- `tests/contract/` and `tests/adversarial/` currently contain README placeholders, not executable contract/adversarial suites. No focused ranking tests were located.
- The official harness is preserved under `vendor/starter-kit/harness/`. Run commands and official signatures are in `vendor/starter-kit/README.md`. Local JSONL use: from the kit directory, `python -m harness run --cmd '"<python>" -m ai_interviewer' --candidate candidates/candidate_01 --script <script> --mode copilot|ai_only --out <new-dir>`. For ranking: interview candidates with the same `--job-description`, then `python -m harness rank --runs <run...> --out <new-dir>` (or use the direct class/cmd options). The official notebook path requires a class object and final `run(MyCopilot())` cell; no project notebook currently exists.
- Existing result history: 274 passed, 2 skipped in the full pytest suite; 12/12 deterministic fixture runs passed harness validation; candidate-01 live local model runs in both modes completed 3/3 provider calls; six-report ranking returned exit 0 but all candidates tied due to zero assessed areas. No tests were run as part of this read-only audit.
- The kit states Windows PowerShell/Command Prompt harness execution is unsupported; use WSL, Kaggle, or Colab. The saved local runs passed the harness's reply/evidence/timing checks but were launched from PowerShell.

## Findings to carry into implementation stages

1. Consolidate interview lifecycle and turn data in one authoritative state; remove or derive the adapter's duplicate flags/counters.
2. On Copilot overrides, resolve the actual question to project and requirement context (or leave scope explicitly unresolved) before retrieval/assessment.
3. Preserve requirement IDs/category/priority from preparation through question, assessment, report, and ranking. Current sequential IDs are not stable under insertion/reordering and are discarded by the adapter.
4. Track assessed, unsupported, contradicted, and unasked states distinctly. Make aggregation preserve contradiction/review status rather than simply maxing levels.
5. Treat repository excerpts as untrusted content in prompts and add a real adversarial suite. Add fairness, repeated-run, ranking, evidence-locator, and full workflow tests.
6. Validate same-JD ranking inputs; document the weight policy; exercise ranking with crafted non-null reports before relying on fixture ranking.
7. Capture raw/sanitized model request/response diagnostics safely, plus prompt/completion token counts and resource/per-method timing on Linux/T4.
8. Build the Kaggle class/notebook setup only after approval; use the same pinned GGUF with a Linux/CUDA llama.cpp runtime, verify hash, warm the server, and confirm offline interview/rank execution.

The official rules confirm the 10-turn and timing limits, evidence fields, two modes, same-job ranking, and local-only model policy. They do not prescribe stable requirement-ID format, category taxonomy, numeric ranking weights, or an exact ownership proof threshold. Those values are engineering decisions, not facts to attribute to the official contract.

## Approval gate

Chunk 0 is complete. No application code or tests have been changed. Per the attached staged prompt, stop here and obtain Approval 1 before any code/config changes or before beginning Chunk 1.
