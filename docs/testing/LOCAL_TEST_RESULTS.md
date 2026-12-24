# Local Test Results

Date of this run: 2026-12-20 (workspace client date). Python for commands: `.venv\Scripts\python.exe` 3.11.6.

## Baseline observed before canary/provider hardening

The first full test run after continuing the simulator work was `302 passed, 2 skipped, 4 failed`; all four failures were temporary Git repository tests rejected by Windows “Filename too long” under the sandbox-generated temp path. With `core.longpaths=true` appended to Git config for the pytest process and cache plugin disabled: **306 passed, 2 skipped**. This is not a pristine pre-edit baseline because the task arrived mid-implementation.

## Latest tests

- Combined final application, simulator and canary suite: **344 passed, 2 skipped, 47 subtests passed** in 242.30 seconds, with `core.longpaths=true` appended to Git config for this test process. The simulation matrix includes 36 interviews across six candidate fixtures, both modes and three answer styles.
- Final simulator plus canary portion was previously run independently: **27 passed, 47 subtests passed** in 243.94 seconds.
- Targeted shared LLM/intelligence, simulator-answer and canary run: **38 passed, 5 parametrized subtests passed** before adding independent provider-selection coverage; the full simulator suite above includes it.
- Canary schema tests: **2 passed**. Canary inference was not run.

## Benchmark

Eleven manually reviewed retrieval cases: two candidate fixtures, both candidate-02 repositories, what/how/why, architecture, debugging, hypothetical, missing evidence, wrong project, ownership and JD-aware retrieval.

Latest benchmark observed after final scoring adjustment:

- Precision@4: **1.0**
- Recall@4: **1.0**
- Proportional relevant evidence coverage: **1.0**
- Project identification accuracy: **1.0**
- Labelled retrieval-status accuracy: **1.0**
- JD-aware recall delta: **+0.5** on one labelled case versus no JD terms
- Mean retrieval plus answer time: approximately **49.8 ms** in this local run
- Local answer provider fallback: **0** of 11; no live LLM requested
- Lexically supported sentence share: approximately **0.09**; unverified share approximately **0.58**. These are heuristic status proportions, not gold factuality metrics.

Scores are limited to these 11 labels and should not be generalized to arbitrary questions or candidates.

## Application and ranking smoke checks

- `python -m ai_interviewer` accepted a deliberately unknown protocol method and returned the expected JSON error response.
- Controlled ranking regression tests passed: evidence-backed levels rank strong/moderate/weak ahead of insufficient evidence, a contradictory numeric level is ignored, repeated runs are deterministic, and ties resolve by candidate ID.
- Six real-candidate ranked reports with a common JD and live assessment were not produced because no local model endpoint was available. Ranking quality across real assessed candidates therefore remains for Kaggle validation.
- The official starter-kit harness was not rerun in this task: its README says direct PowerShell/CMD execution is unsupported. Existing prior harness artifacts are historical and predate this final change set; repeat in WSL/Kaggle using the handoff commands.
- Read-only AST syntax parse covered 18 simulator/canary/provider/test Python files. `compileall` could not write bytecode caches because this environment denies writes to existing cache directories; the test runs imported/executed the affected modules successfully.

## Blocked/unrun

- Direct llama.cpp/Qwen3 generation and interviewer assessment: **not run**; no local server/model endpoint was active. Historical 358-empty/2-rejected results could not be reproduced because raw old responses were unavailable. Rejected-response diagnostics and fail-closed handling are unit tested.
- Official Qwen2.5-1.5B canary inference: **blocked locally**; local venv has no torch/transformers and CUDA is unavailable. Only fixture/schema tests ran. Kaggle T4 execution remains required.
- Six-candidate live-LLM ranking: **not run**. Existing deterministic reports contain null assessment levels and are not valid evidence of ranking quality. Existing controlled ranking tests cover deterministic ordering and evidence-gated levels.
