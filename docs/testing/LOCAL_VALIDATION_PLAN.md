# Local Validation Plan

Use the project virtual environment (`.venv`, Python 3.11.6), not whichever `python` appears first on PATH.

```powershell
cd "A:\IICPC AI Hackathon\AI interviewer"
.\.venv\Scripts\python.exe -m pytest tests/ -q -p no:cacheprovider --basetemp "$env:TEMP\aii-pytest"
.\.venv\Scripts\python.exe -m pytest evaluation/simulation/tests/ evaluation/canary/tests/ -q -p no:cacheprovider --basetemp "$env:TEMP\aii-sim"
```

For Windows temporary Git repos, set `core.longpaths=true` only for the test process as in `LOCAL_TEST_RESULTS.md` if the sandbox's temp prefix exceeds the Windows path limit.

## Targeted order

1. Preparation/parsing: candidate input, resume projects, JD requirements, build artifact paths, unsafe paths.
2. Repository/evidence: Python/Tree-sitter extraction, call edges, stable IDs, source hashes, invalid ranges, stale source, missing evidence, import-only ranking, commit provenance.
3. Interview state: `start`, `suggest`, `asked`, `record`, AI-only/Copilot state rules, turn cap, duplicate detection and deterministic follow-up suggestion. Existing interviewer plan remains unchanged by simulator follow-up hints.
4. Assessment: deterministic null score, local mocked protocol valid JSON, malformed/truncated/empty response, evidence index allow-list, contradiction, unsupported score, timeout/server error and fallback. Run live local service only after starting the configured llama.cpp server.
5. Reporting/ranking: report and notes evidence integrity; ranking input gating, missing values, inconclusive authorship, tie-break by candidate ID, repeated-call determinism and evidence-strength distinctions. Existing controlled ranking regression test is in `tests/integration/test_competition_workflow.py`.
6. Simulation: 11-case retrieval benchmark, then targeted one-interview provider checks; full 36-run matrix only for final regression.
7. Canary: schema tests locally; exact model inference only on Kaggle T4.
8. Full project suite and clean-session command check.

## Metrics and non-goals

Record retrieval and generation fallback separately. A lexical claim status is a diagnostic, not a probability of factual correctness. Do not report unsupported-claim gold rate without full human sentence labels. Do not score simulated answer profiles as real candidates. Do not treat model completion or repository membership as authorship evidence. No semantic embedding retrieval is currently enabled.
