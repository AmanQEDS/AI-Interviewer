# Requirement Traceability — Baseline

Audit date: 2026-12-14. Status is based on implementation behavior and evidence, not merely method or class existence. `Partial` and `Missing` are not accepted completion states.

| Official requirement | Current implementation | Existing test/evidence | Status |
|---|---|---|---|
| Exact seven methods and external signatures | `protocol/competition.py`; JSONL dispatcher in `__main__.py` | Saved official harness validations; unit and integration tests | Partial: CLI path validated, notebook class path absent |
| Prepare from resume, repos, JD and build results | Competition adapter reads these inputs; deterministic project and requirement parsing; build summary | Candidate preparation, input and repository tests; candidate-01 saved brief | Partial: heuristics and one saved candidate run; all six not end-to-end checked |
| Verify every resume project against an appropriate repo | Resume extraction and unique-name/slug matching; claim mapper retrieves source/tests | Resume, claim mapping, input and preparation unit tests | Partial: lexical matching; verification is not semantic proof and unmatched cases need wider harness validation |
| Project relevance ordering | Word overlap between project name/overview/claims and requirement terms | Source inspection; limited fixture artifacts | Partial: lexical heuristic only, does not establish relevance |
| Plain-language brief claims backed by code/build evidence | Brief includes code and build statements | Harness validates reference resolution; saved candidate-01 brief | Partial: brief evidence is limited; no live human quality assessment |
| Repository structure, supported language parsing and traceable lines | Python AST plus Tree-sitter parser/indexer and project profile | Parser/indexer unit and integration tests; full suite passes | Implemented foundation; language and large-repo coverage still bounded |
| Incorporate full project history and build results | Repository import retains git history; build snippets/status read | Importer and evidence tests; fixture build inputs | Partial: adapter's active interview assessment does not use commit/history evidence; build evidence is shallow |
| One relevant question at a time, maximum ten | Static precomputed plan and question state machine | Question manager/state integration tests; harness artifacts | Partial: cap/state work, but adaptive quality and stopping are missing |
| Suggest based on code, claims, job and previous answers | Static planner uses projects/claims/evidence/requirements before turns | Planner code inspection; tests do not prove adaptive live behavior | Partial: previous answers do not affect later plan |
| Assess against actual question asked | Adapter stores `asked` text and passes it to assessment | State tests and provider tests | Partial: actual question is passed, but history and model-generated follow-up are not integrated; real tests are limited |
| Copilot supports own or modified questions | `asked()` accepts a single-line question after suggestion | State integration tests; protocol harness contract | Partial: accepted, but downstream area/project metadata still comes from planned slot |
| AI-only asks exact suggestion and assesses answer | Exact suggestion enforced; `ignore_answer=True` bypasses assessor | `test_ai_only_assessment_does_not_use_answer_text`; final AI-only artifact has null levels | Incorrect: test encodes behavior that conflicts with the assignment's intended answer assessment |
| AI-only stops when sufficient evidence exists | Static plan ends or ten-question cap reached | State tests only verify no-question end behavior | Missing: no evidence-sufficiency decision |
| Local-only inference; no hosted APIs | Loopback-only llama.cpp endpoint, deterministic fallback | Endpoint unit tests; pinned assets; historical local run | Partial: active local answer scoring works in one Copilot fixture; no local model in final Copilot/AI-only runs |
| Local model assists adaptive questions and follow-ups | Provider only implements `assess_answer`; `follow_up` return isn't used to choose next question | No integration test for model question generation | Missing |
| Explicit provider identity and transparent fallback | Provider selected by environment; errors raise | Provider selection source; some tests | Partial: per-operation provider identity not captured in outputs/logs; fallback distinction needs clear harness-safe observability |
| Prompt-injection resistance in repo, resume, commit and answer | Model prompt says answer is untrusted; static parsers do not execute candidate source | Endpoint/schema tests; some safety tests | Partial: broad adversarial matrix requested by prompt is not present; AI-only bypass avoids rather than safely assesses answers |
| Fairness: no demographic/fluency advantage | No visible demographic scoring; deterministic word count is only fallback text | No comprehensive fairness suite | Partial / unproven |
| Feedback after each answer and relevant follow-up | `record()` returns provider assessment/follow_up | Mock-provider tests; one local demo | Partial: follow_up not connected to future `suggest()` |
| Live verified/contradicted/unclear notes | `notes()` currently returns an empty verified/contradicted list and generic unclear notes | Harness validates shape; existing tests cover evidence primitives, not useful live note behavior | Partial: shape exists, evidence-driven updates are not implemented |
| Conservative Author / Not Author / Inconclusive verdicts | `report()` hardcodes overall and project verdicts to Inconclusive | Harness accepts shape; no verdict behavior tests | Missing: conservative fixed output is not a verdict policy |
| Four areas and concrete job-fit scores | Reports include three skill areas plus each extracted requirement | Report schema and saved local report | Partial: job-fit levels remain null in the local demo; no validated requirement-specific assessment policy |
| Every material report claim cites conversation and code | Local assessment can cite answer and a retrieved code record; reports aggregate evidence | Harness evidence resolver; final local report | Partial: only a small sample; brief/notes/report coverage incomplete |
| Ranking N candidates for same job, deterministic, reasoned | `rank()` sums levels, counts assessed fields, sorts with candidate-id tie-break | Harness validation surface; no saved final common-job ranking located | Partial: does not prioritize verified ownership/job fit as required; reason is generic; ranking tests needed |
| Reproducibility | Temperature zero for local assessment; deterministic planning/ranking | No repeated end-to-end comparison found | Partial: no consistency test for model responses and complete outputs |
| Official timing constraints | Existing local results meet limits; local max record 17.48s | Saved latency JSON | Partial: close to 20s; no T4, RAM/VRAM, full candidate prep/rank report |
| Kaggle notebook packaging | Empty `notebooks/`; no notebook adapter | Starter-kit example inspected; no project notebook | Deferred / missing by current stage |
| Required `RESEARCH.md` and `SOLUTION.md` | Neither file present | Root inspection | Missing; participant-only authorship restriction applies |
| Full unit/integration regression baseline | 264 passed, 2 skipped | Current `.venv` run on 2026-12-14 | Passed baseline; tests do not imply assignment completeness |
| Six fixtures and multi-candidate common-job ranking | Fixtures exist; current saved final run set is candidate-01 oriented | Starter-kit candidate inspection and result folders | Missing end-to-end evidence |

## Priority order after architecture approval

1. Correct AI-only semantics and specify the official protocol in executable tests.
2. Consolidate candidate preparation so the competition adapter and reusable pipeline do not diverge.
3. Add provider operations for question planning/follow-up; wire provider output through validated evidence and a shared interview state.
4. Use prior turns, history, requirements and evidence gaps for adaptive questions and AI-only stopping.
5. Implement evidence-backed notes, report verdict policy and job-fit assessment; preserve Inconclusive where warranted.
6. Replace simple additive ranking with a documented, deterministic policy that prioritizes verified ownership and job fit and explains uncertainty.
7. Add real local-model workflow and adversarial/regression tests; distinguish live inference from fallback.
8. Test all six fixtures, Copilot and AI-only, plus common-job ranking through the actual harness.
9. Reconcile documentation and produce local latency/resource reporting.
10. Defer the Kaggle notebook, T4 measurements and Kaggle runtime setup until the user starts the deployment stage.

`RESEARCH.md` and `SOLUTION.md` are deliberately excluded from AI-authored deliverables.
