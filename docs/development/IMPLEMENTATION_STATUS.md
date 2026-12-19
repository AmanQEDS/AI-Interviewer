# Implementation status

Updated: 2026-12-17

## Implemented

- Five canonical active packages: protocol, preparation, repository analysis, evidence, and interview intelligence. All 22 legacy wrappers and `_compat.py` are preserved under `PREVIOUS_WORK_ARCHIVE/01_HISTORICAL_SOURCE/old_compatibility_wrappers/`.
- JSON Lines entry point and all seven competition methods: `start`, `suggest`, `asked`, `record`, `notes`, `report`, and `rank`.
- Copilot and AI-only protocol handling, including the ten-question cap and exact suggested-question requirement in AI-only mode.
- Reusable candidate preparation, repository indexing and static language parsing, project/evidence mapping, requirement extraction, question planning, interview state, evidence validation, notes/report generation, and deterministic ranking.
- Resume projects retain section/line provenance. JD bullets now produce a structured requirement registry with deterministic text+location IDs, category, priority, original text, and source location; IDs flow through interview state, planned questions, assessments, and job-fit reports.
- Project/repository matching now records URL/name/description-based decisions and leaves ties unresolved. Supplied build status and failure evidence are attached to projects.
- Optional local-only llama.cpp answer assessment. Both modes assess candidate technical answer content; instructions inside candidate data are treated as untrusted. Valid provider follow-ups can be inserted into the question queue. Fallback identity and error are explicit.
- Question-aware local evaluation fixtures choose answers using actual question wording, project, and area. Candidate 01's official fixed-turn demo answers now match its generated selfchat questions.
- Answer-scoped retrieval uses the question and linked JD requirement to form candidates within the selected repository; answer terms rerank those records without broadening repository scope. Source/test/configuration/documentation kind and line provenance are retained in provider context and report citations.
- Assessment reports distinguish `supported`, `partially_supported`, `contradicted`, `insufficient_evidence`, and `not_assessed`. Contradictions are preserved during skill and per-requirement aggregation rather than hidden by the highest score.
- Conservative authorship treatment, including inconclusive outcomes when identity/contribution evidence is insufficient.
- Audit, architecture, local-inference, implementation, and testing documentation. The official starter kit and participant-authored `RESEARCH.md`/`SOLUTION.md` were left untouched.

## Known limits

- Resume/project extraction, repository matching, requirement categories/relevance, and ranking remain heuristic/deterministic. Requirement IDs can change if the source text or source line changes.
- The default provider cannot judge correctness and returns null scores.
- A successful local Qwen3-4B run was recorded on 2026-12-14 (historical metrics in `docs/LOCAL_INFERENCE.md`). In the fresh 2026-12-16 check, llama.cpp loaded the model but all six answer requests timed out and fell back after about 19 seconds per `record()`. On 2026-12-17, another direct Qwen request timed out at the 19-second provider limit; a longer request and health probe also failed to return. Live local inference therefore remains unresolved on this host.
- The harness checks protocol and evidence shape, not scoring quality. No labeled human-reviewed calibration set has been run.
- Kaggle notebook packaging, Kaggle T4 latency/resource tests, and final competition runtime packaging remain future work.

## Latest validation

- Full suite after the evaluation improvements: **306 passed, 2 skipped in 24.02 seconds**.
- Latest official starter-kit harness runs with the corrected Candidate 01 script: Copilot and AI-only both exit 0 with no schema, evidence-reference, or timing violations. Both used the deterministic provider; their three answers align with the actual selfchat questions.
- The local adaptive fixture driver completed ten plan turns in each mode with zero fixture misses. These runs also used the deterministic provider and do not validate semantic scoring.
- Platform caveat: these runs were executed from PowerShell, which the starter kit explicitly does not support. WSL returned `Wsl/E_ACCESSDENIED`; repeat from WSL, Kaggle, or Colab.
- Earlier benchmark artifacts (`final-local-llm/`) describe a previous provider prompt version and are not current performance evidence.

See the [evaluation improvement report](EVALUATION_IMPROVEMENT.md), [root-cause audit](../audit/EVALUATION_IMPROVEMENT_AUDIT.md), and [assessment rubric](../ASSESSMENT_RUBRIC.md) for details.

## Remaining before Kaggle packaging

1. Diagnose the current local provider timeout, then measure live model latency and resource use on target competition hardware.
2. Repeat the live harness runs across all six candidate fixtures.
3. Validate adaptive follow-ups, report scoring, and ranking with human-reviewed examples.
4. Measure target resource use, then prepare the Kaggle notebook/runtime handoff.
