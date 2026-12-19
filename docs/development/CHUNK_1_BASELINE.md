# Chunk 1 — Baseline Freeze and Environment Check

Date: 2026-12-16  
Scope: preserve the current working tree, verify the installed environment, and run the existing tests and starter-kit harness. No application logic or tests were edited.

## Frozen baseline

A separate copy of the pre-test working tree is at [`submission_baseline_20261216/`](../../submission_baseline_20261216/). It contains 624 files and is approximately 4.6 MB. The copy was made before the Chunk 1 test artifacts and this report were written. It includes source, tests, documentation, evaluation scripts, the official starter-kit harness, and the historical archive.

The copy excludes `.git`, `.venv`, `.models`, `.local-runtime`, Python and pytest caches, runtime workspaces, temporary folders, generated `evaluation/results`, and the starter-kit `runs` directory. Model weights and runtime binaries remain in the active checkout only. No files were overwritten.

The only configuration change in this chunk is a `.gitignore` rule for `submission_baseline_*/`, so the local frozen copy is not accidentally included in later Git changes. Existing ignore rules already cover model weights, the local runtime, virtual environments, generated harness results, caches, and runtime workspaces. No commits were made.

## Environment

| Component | Observed value |
|---|---|
| OS | Windows 10, build 26300 (`Windows-10-10.0.26300-SP0`) |
| Python used for tests | 3.11.6, `.venv\\Scripts\\python.exe` |
| Runtime package pins | `jsonschema==4.26.0`, `tree-sitter==0.27.0`, `tree-sitter-language-pack==0.13.0` |
| Test package | `pytest==9.2.0` |
| Development dependency lock | `requirements-dev.txt` pins test/runtime dependencies |
| Build backend | `setuptools>=68` and `wheel` are not fully version-locked in `pyproject.toml` |
| Local model | `Qwen3-4B-Q4_K_M.gguf`, 2,497,280,640 bytes; SHA-256 `ab27b9bfa375a178d6cba48f3ad892b94b7739659dcc7aae8058ce0ffed6b328` |
| Local inference runtime | llama.cpp `b13159`, commit `fad91a8ee`; Windows x64 Vulkan runtime responds to `--version` |
| WSL | `wsl.exe` is present, but `wsl --list --quiet` returned `Wsl/E_ACCESSDENIED` |
| Docker | No `docker` executable was found on `PATH` |

The server loaded the pinned model and returned HTTP 200 at `http://127.0.0.1:8080/health`. It was stopped after the checks.

## Checks and results

### Automated suite

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp\chunk1
```

Result: **274 passed, 2 skipped** (276 collected, 21.84 seconds). Existing deterministic-engine tests cover successful `start`, valid `suggest`, repeated start, answer-before-question, AI-only question mismatch, invalid plans, and calls after finish. The full suite was not modified.

### Official starter-kit harness — deterministic default

Candidate 01 and `evaluation/scripts/local_llm_grounded_demo.json` were run once in each mode. Both reported **exit 0**, valid replies, no evidence-reference problems, and no timing violations. Each run recorded 3 deterministic assessments.

| Mode | `start` | `record` mean / max | Provider | Result folder |
|---|---:|---:|---|---|
| Copilot | 2.305 s | 0.019 / 0.022 s | deterministic, 3/3 | `evaluation/results/chunk1-baseline-copilot/` |
| AI-only | 2.241 s | 0.018 / 0.021 s | deterministic, 3/3 | `evaluation/results/chunk1-baseline-ai_only/` |

### Official starter-kit harness — local Qwen enabled

The persistent llama.cpp server loaded Qwen3 and listened on loopback. Both harness runs exited 0 with valid protocol/evidence and no harness timing violations, but **the LLM did not complete any assessment**. All three `record` calls in each mode timed out in the provider and fell back to the deterministic no-score path.

| Mode | `record` mean / max | Provider result | Harness result | Result folder |
|---|---:|---|---|---|
| Copilot | 19.042 / 19.063 s | deterministic fallback, 3/3; URL timeout | Exit 0; no harness violations | `evaluation/results/chunk1-live-copilot/` |
| AI-only | 19.028 / 19.034 s | deterministic fallback, 3/3; URL timeout | Exit 0; no harness violations | `evaluation/results/chunk1-live-ai_only/` |

The `chunk1-live-*` runs are the definitive local-enabled probe. Earlier `chunk1-local-*` attempts were launched with a detached server that exited before requests and produced connection-refused fallbacks; those artifacts are retained to avoid overwriting results, but they are not treated as the final probe.

This distinction matters: the harness validates the interface and time limits. A passing harness run does **not** prove the model completed a response. The previous successful local-inference measurements documented in [`docs/testing/TEST_REPORT.md`](../testing/TEST_REPORT.md) remain historical run evidence; this fresh Chunk 1 check shows the local provider currently needs investigation on this host.

## Platform limitation

The starter-kit README explicitly says direct PowerShell/Command Prompt harness execution is unsupported and recommends Linux, macOS, WSL, Kaggle, or Colab. These Windows runs are useful baseline checks, not supported-platform validation. WSL could not be inspected because of the access-denied error. A supported WSL/Kaggle/Colab run remains outstanding.

## Changes made

- Added `submission_baseline_*/` to `.gitignore`.
- Added this baseline and result record.
- No application, provider, test, evaluation-script, or starter-kit logic was changed.
- No new tests were added, and no Git commit was created.

## Reproduction

Run tests from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp
```

Run the harness from `vendor/starter-kit` (PowerShell needs the executable path quoted inside `--cmd`):

```powershell
$repoRoot = (Resolve-Path "..\..").Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$interviewerCommand = '"' + $python + '" -m ai_interviewer'
python -m harness run --cmd $interviewerCommand --candidate candidates/candidate_01 --script "$repoRoot\evaluation\scripts\local_llm_grounded_demo.json" --mode copilot --out "$repoRoot\evaluation\results\my-copilot-run"
python -m harness run --cmd $interviewerCommand --candidate candidates/candidate_01 --script "$repoRoot\evaluation\scripts\local_llm_grounded_demo.json" --mode ai_only --out "$repoRoot\evaluation\results\my-ai-only-run"
```

For local inference, first start `.local-runtime\\runtime\\llama-server.exe` with `.models\\Qwen3-4B-Q4_K_M.gguf`, then set `AI_INTERVIEWER_LOCAL_LLM=1`, `AI_INTERVIEWER_LOCAL_LLM_URL=http://127.0.0.1:8080/v1/chat/completions`, and `AI_INTERVIEWER_LOCAL_MODEL=local` in the harness process environment. Inspect each saved report's `provider_usage` and transcript `provider_error`; do not infer model success from harness exit code alone.

## Chunk gate

Chunk 1 is complete. Chunk 2 is also complete; see [the Chunk 2 implementation report](CHUNK_2_IMPLEMENTATION.md) for its scope, changes, and final validation. The local provider timeout and supported-platform baseline remain unresolved items for a later approved stage.

