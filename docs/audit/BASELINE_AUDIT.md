# Baseline Audit

Audit date: 2026-12-14  
Scope: current workspace, official problem statement, starter-kit contract, existing source, tests, local inference assets, and saved evaluation runs. This is the pre-implementation baseline. No application source was changed during this audit.

## Executive result

The repository has a useful single-process Python foundation: a competition adapter, shared engine, static repository analysis, evidence retrieval, interview state, deterministic fallback, and an optional local llama.cpp answer assessor. It is not yet a complete competition system and is not ready for the Kaggle stage.

The most consequential gaps are:

1. AI-only mode currently bypasses assessment of the candidate answer. The official flow still assesses the technical substance of typed answers; instructions embedded in answers are untrusted and must not manipulate the result.
2. The local model is wired into answer assessment only. It does not generate/adapt interview questions or drive follow-ups and evidence-based stopping.
3. The competition adapter builds its own preparation path instead of using the broader candidate preparation pipeline, leaving duplicated and disconnected logic.
4. The report always returns `Inconclusive`; ranking does not prioritize verified ownership and job fit per the statement.
5. There is no Kaggle notebook, Kaggle/T4 validation, complete resource report, or tracked Git deliverable.

## Baseline checks

| Check | Result | Interpretation |
|---|---|---|
| Full test suite with `.venv` | 264 passed, 2 skipped, 23.93 seconds | Current tests pass. This does not demonstrate scoring quality or full competition coverage. |
| Global `python -m pytest` | Could not run: global Python 3.15 has no pytest | Use the workspace `.venv`; this is an environment-selection issue, not an application test failure. |
| Saved final Copilot harness run | Valid, exit 0, no format/evidence/time violations; `record` mean 0.0187s | Deterministic provider behavior; report levels are null. The saved run did not use the LLM. |
| Saved final AI-only harness run | Valid, exit 0, no format/evidence/time violations; `record` mean 0.0179s | Deterministic/bypassed behavior; report levels are null. The saved run did not use the LLM. |
| Saved grounded local-LLM harness run | Valid, exit 0, no violations; `record` mean 13.364s, max 17.478s | Genuine local inference was previously exercised for three synthetic answers in Copilot mode. It is close to the 20-second per-method limit and is not a quality calibration. |
| Current model checksum | SHA-256 matches pinned value `ab27b9...6b328` | Existing GGUF is intact. |
| Current llama.cpp runtime | Build `b13159`, commit `fad91a8ee`; AMD Radeon Vulkan device detected with about 8 GiB | Confirms current Windows runtime/device availability, not Kaggle compatibility. |
| Git state | Branch `main`, zero tracked files; project files appear untracked and `vendor/` is ignored | There is no ready-to-submit tracked Git repository in the current index. No files were staged or committed. |

The saved local-model run is the only checked artifact that demonstrates the model returning evidence-backed levels. The unit tests for `LocalLlamaCppProvider` mock the HTTP response; they test parsing and evidence validation, not live inference. A fresh real-model integration test through the current app path remains necessary after implementation.

## Current architecture and flow

`src/ai_interviewer/__main__.py` exposes the command-line JSON Lines process. It creates `CompetitionInterviewer`, dispatches the seven named calls, and writes one JSON reply per request. This is the process interface used for the prior harness runs.

`protocol/competition.py` implements the seven methods and owns interview state and report/ranking behavior. It selects `DeterministicProvider` by default and selects `LocalLlamaCppProvider` only when `AI_INTERVIEWER_LOCAL_LLM` is enabled. `protocol/intelligence.py` contains the provider interface, deterministic provider, loopback-only llama.cpp HTTP provider, and shared assessment guards.

`interview/intelligence_engine.py` composes the preparation pipeline, repository analysis, claim evaluation, interview engine, retrieval, and assessment. The active question plan is a deterministic plan built before the interview. The local model is called by `record()` for answer assessment; the returned `follow_up` does not determine the next suggestion.

Repository parsers and indexes live under `repository/`; evidence records, retrieval, mapping and verification live under `evidence_layer/`; candidate extraction and a broader candidate pipeline live under `preparation/`; interview question progression and state live under `interview/`.

## Disconnected and duplicated paths

- `CompetitionInterviewer.start()` reads the harness files and directly performs extraction, requirement parsing, project/repository matching, repository indexing, profile construction and plan creation.
- `CandidatePreparationPipeline.prepare_candidate()` separately loads a candidate fixture, imports bundles, indexes repositories, maps claims and invokes `InterviewPreparationEngine`.
- The competition adapter does not call `prepare_candidate()`. These paths overlap in responsibility but are not currently one shared flow. Consolidate behind one preparation service after architecture approval; do not delete the broader pipeline merely because it is not on the current harness path.
- `project_info.py` is not imported by application source; its visible consumer is its unit test. It is a likely removable metadata helper after confirming no external entry point relies on it.

## Workspace organization findings

| Item | Baseline disposition |
|---|---|
| `src/ai_interviewer/` five canonical packages | Active; retain. |
| `tests/` | Active; retain. |
| `vendor/starter-kit/` harness, schemas, examples and candidate fixtures | Official source of truth; keep intact. It is ignored by Git and must be separately supplied to Kaggle as instructed by the kit. |
| `PREVIOUS_WORK_ARCHIVE/` | Historical preservation; not runtime code. Preserve as requested, but it need not be copied into the notebook runtime dataset. |
| `adapters/competition/`, `configs/` | Empty scaffolding; no active role today. |
| `notebooks/` | Empty but is the intended future Kaggle notebook location; keep for the deferred deployment phase. |
| `models/` | Contains only `.gitkeep`; actual ignored model lives under `.models/`. Naming/layout is confusing. |
| `.venv/`, `.pytest_cache/`, `.pytest-tmp/`, `.coverage`, `runtime_workspaces/` | Local/generated state, not submission source. `.coverage` is not currently ignored. |
| `.models/`, `.local-runtime/` | Needed for Windows development and previous local inference; ignored and not portable to Kaggle Linux/T4. Retain locally, exclude from runtime packaging. |
| `evaluation/results/` and `vendor/starter-kit/runs/` | Generated run artifacts. Keep useful evidence during development; do not bundle all runs into the Kaggle runtime. |
| `project_structure.txt` | Snapshot includes transient machine/runtime folders and is not a reliable active structure guide; refresh or retire after the final layout is approved. |

The old flat wrappers and `_compat.py` have already been removed from active source and preserved in the historical archive. No further source movements are recommended before approval.

## Documentation drift

The documentation is inconsistent with the current source and the official prompt:

- `docs/development/IMPLEMENTATION_STATUS.md` says local inference is not implemented, although the provider exists and a prior live run is saved.
- `README.md` and `docs/LOCAL_INFERENCE.md` say AI-only answer text is excluded. That currently matches the code but conflicts with the assignment's need to evaluate technical answer substance while resisting embedded instructions.
- `docs/submission/README.md` calls the deterministic baseline the current answer model without describing the existing local provider.
- The newer test report describes a local LLM run; the older implementation-status document lists an earlier test count and milestone state.

Reconcile these only after the architecture and behavioral contract are approved.

## Architecture recommendation for approval

Keep a local, single-process, harness-driven application. Do not add a web server, database, hosted model API or microservices. Retain the evidence and parser foundations, but make one shared workflow serve both modes:

```mermaid
flowchart LR
  H[Official harness] --> A[Competition adapter]
  A --> P[Shared preparation service]
  P --> R[Repository analysis and history]
  R --> E[Evidence index and verifier]
  E --> I[Shared interview intelligence]
  I --> Q[Question and follow-up planner]
  I --> S[Answer assessor]
  Q --> T[Interview state and evidence ledger]
  S --> T
  T --> N[Feedback and live notes]
  T --> F[Final report]
  F --> K[Deterministic evidence-led ranking]
  I --> L[Provider interface]
  L --> M[Local llama.cpp backend]
  L --> D[Transparent deterministic fallback]
```

Separate business decisions from provider execution. Extend the provider boundary to support structured question planning/follow-up and answer assessment. Keep evidence retrieval and validation outside the model so the model can only cite supplied records. Record the provider used for each operation; surface failures and fallback use instead of making fallback output look model-generated.

First reconcile the official AI-only contract and test harness lifecycle, then consolidate preparation. After that, implement adaptive planning, answer assessment, notes/report evidence, conservative verdict policy and ranking. Only then update documentation and run full end-to-end/adversarial validation. Kaggle deployment remains deferred as the prompt requests.

## Explicitly not established by this audit

- Accuracy of the local model's skill levels.
- Reliable authorship attribution.
- Correct adaptive questions or evidence-based stopping.
- Full six-candidate end-to-end and common-job ranking behavior.
- Kaggle execution, T4 latency, RAM/VRAM, or offline-after-setup behavior.
- Readiness of `RESEARCH.md` or `SOLUTION.md`; they are absent and must be written by the participant alone.
