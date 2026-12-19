# Test and harness report

Date: 2026-12-14

## Automated tests and entry point

Command:

```powershell
python -m pytest -q --basetemp .pytest-tmp
```

Result: **274 passed, 2 skipped in 20.66 seconds** after the final local inference prompt/output-budget changes.

Entry-point smoke check:

```powershell
'{"method":"unknown","params":{}}' | python -m ai_interviewer
```

The JSON Lines process started and returned the expected JSON error for the intentionally unknown method.

## Official starter-kit harness

The official starter-kit harness and schemas under `vendor/starter-kit/` were not changed. Candidate 01 was run with the grounded three-answer script `evaluation/scripts/local_llm_grounded_demo.json`.

| Mode | Harness | Live model calls | Deterministic fallback calls | Record mean | Record max |
|---|---:|---:|---:|---:|---:|
| Copilot | Exit 0; no protocol, evidence, or timing violations | 3 of 3 | 0 of 3 | 15.17s | 17.68s |
| AI-only | Exit 0; no protocol, evidence, or timing violations | 3 of 3 | 0 of 3 | 9.63s | 9.84s |

Current run artifacts are under `evaluation/results/local-phase/final-compact-copilot/` and `evaluation/results/local-phase/final-compact-ai_only/`. Provider identity and any timeout are stored on each transcript record; `provider_usage` is summarized in each report. Every turn in both runs used the local model, all returned valid structured responses, and all harness evidence references resolved.

**Platform caveat:** the starter-kit README says harness execution directly in PowerShell/Command Prompt is unsupported and directs Windows developers to WSL, Kaggle, or Colab. These runs were launched in PowerShell. Their checks passed, but repeat them in WSL or the target Kaggle runtime for supported-platform validation.

An earlier isolated probe took 18.67 seconds. After compacting the response and context budgets, all six final harness assessments completed within the limit; the slowest was 17.68 seconds. This is within the harness deadline on the current Windows AMD/Vulkan development host, but target-device performance still needs measurement.

## Model and runtime provenance

The pinned Qwen3-4B Q4_K_M model hash and llama.cpp Windows Vulkan archive hash were verified before the run. The server bound to `127.0.0.1`; no hosted inference was used. The previous `final-local-llm/` run (mean 13.36s, max 17.48s) was produced by an earlier provider prompt version and is retained only as historical evidence.

## Limits and next checks

- The harness checks protocol schemas, evidence references, and time limits; it does not evaluate score correctness.
- Calibrate the model with labeled, human-reviewed answer examples.
- Repeat live runs on the intended competition hardware and achieve consistent per-turn margin below 20 seconds.
- Run multi-candidate common-job ranking and the full six-candidate set as a distinct validation.
- Kaggle notebook execution, T4 memory/latency, and packaged offline-runtime validation are deferred.
