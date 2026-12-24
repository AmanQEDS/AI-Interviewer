# Local Repository Audit

## Scope and state

Audit performed against the already-connected local repository. Current branch: `main`; starting HEAD observed: `8453d273e52b1c15e448571884f282bca4b58511`. No reset, remote change, commit or push was performed. At the initial status check, the prior `evaluation/simulation/` work was untracked. Current status includes new local simulator, canary, diagnostics and audit files; inspect `git status --short` before manual staging.

The machine has multiple Python installations. `python --version` resolved to host Python 3.15.2 in this shell, while the project virtual environment is Python 3.11.6. Use `\.venv\Scripts\python.exe` consistently. The venv contains pytest 9.2.1, jsonschema 4.26.0, tree-sitter 0.27.0 and tree-sitter-language-pack 0.13.0. PyTorch and Transformers are not installed in this local venv, and CUDA is unavailable here; no model was downloaded.

## Architecture map

```text
Competition/Harness input
  └─ protocol/competition.py: CompetitionInterviewer.start
      ├─ preparation/competition_input.py and candidate_preparation.py
      ├─ repository/repository_importer.py (safe Git bundle checkout; no candidate code execution)
      ├─ repository/repository_indexer.py and language parsers
      ├─ evidence_layer: records, retrieval, claim/build/commit validation
      └─ interview/: deterministic state, planning, asking, recording
          ├─ protocol/intelligence.py: deterministic or local assessment provider
          ├─ notes() / report() evidence-backed output
          └─ rank(job_description, reports): current evidence-gated ranking

Optional evaluation/simulation:
  candidate bundles → project profile → lexical/BM25 retrieval → simulated answer
  → existing CompetitionInterviewer (deterministic assessment by default)

Optional evaluation/canary:
  exact Qwen2.5-1.5B oracle prompt IDs → four greedy tokens → exact ID comparison
```

The public interview interface is implemented in `src/ai_interviewer/protocol/competition.py`: `start`, `suggest`, `asked`, `record`, `notes`, `report`, and `rank`. Candidate assets and harness contracts are under `vendor/starter-kit/`; they were not changed. The shared parser/indexer and application contract were left unchanged in this task.

## Data and evidence flow

Candidate input validation reads resume text, project URLs, repository bundles, job description and build artifacts. Bundles are checked out as data only. The repository indexer emits syntax records and call edges. Preparation keeps resume claims, repository implementation, tests, documentation/configuration, build output and job requirements as distinct evidence. Interview turns associate answers with evidence and provider decisions; reports preserve null/inconclusive outcomes when support is unavailable. Ranking accepts only valid 1–4 levels paired with answer plus code/commit/build evidence, and uses JD requirement priority with stable candidate-name tie-breaking.

Simulation profiles retain commit SHA, per-source SHA-256, stable evidence IDs, line ranges, parser errors, index state and call edges. Retrieval validates selected records against source hashes, loads larger excerpts only for selected records, and labels unresolved call relationships without claiming resolution. Answer claim checks are lexical heuristics, not semantic entailment. Candidate answer generation and interviewer assessment are separate provider paths.

## Baseline and validation caveat

This prompt arrived during existing authorized simulator work, so the first run after receiving it was not a pristine pre-edit baseline. The first complete suite run in this task reported 302 passed and 4 Windows Git temporary-path failures; enabling `core.longpaths` for the test process produced 306 passed, 2 skipped. This established the current project baseline before canary/provider changes. Later full-suite results are recorded in `LOCAL_TEST_RESULTS.md`.

## Dependencies and runtime assets

Core installation dependencies are declared in `pyproject.toml`. Optional local llama.cpp service/model files are runtime assets configured by environment variables and are not required for deterministic tests. The application’s Qwen3 GGUF is not the public canary model. Canary inference imports Kaggle-provided PyTorch and Transformers lazily and uses no new core package dependency. The exact canary fixture is a copy of the supplied oracle values.

## Findings and remaining scope

- The simulator previously discarded indexer call edges and importer commit SHAs; those are now retained.
- The simulator previously had no source hash verification or stable evidence IDs; those are now attached to indexed records and checked on selection.
- Prior historical experiment results reported 358 empty candidate answers and two reference failures across 360 attempts, but raw responses were not preserved. That historical count was not reproduced against a live local model in this environment. Empty final content is now distinct from reasoning text, truncation is rejected, thinking is disabled for Qwen3 candidate generation, and rejected responses are captured outside the repository in the OS temp directory.
- Assessment parsing now rejects empty/truncated final content and records rejected raw responses outside the repository. Existing strict structured output and evidence-gating behavior remains.
- The simulation runner now allows explicit independent interviewer assessment provider selection; deterministic remains default. No live llama.cpp endpoint was available, so inference and assessment acceptance/fallback rates were not measured.
- The public Qwen2.5 canary schema is implemented and tested, but T4 inference is blocked locally because PyTorch/Transformers/CUDA are unavailable.
- Full repository rearrangement was not attempted; changing established import/fixture paths would exceed the isolated simulator/canary scope without stronger evidence of a structural defect.
- The retrieval benchmark has 11 manually labelled cases across candidates 01 and 02. It is intentionally a small regression benchmark, not broad quality proof. No semantic embedding layer or model was added.
