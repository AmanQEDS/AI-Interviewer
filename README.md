# Evidence-Grounded AI Interviewer

A local-first technical interview baseline that links resume statements, submitted repositories, job requirements, and interview answers to inspectable evidence. It is designed to help an interviewer ask focused questions and report what was and was not established. Repository contents can guide questions; repository presence alone does not establish authorship or skill.

## Problem and objectives

The system prepares project-specific interviews from a resume, job description, candidate repositories, and optional build results. It indexes source statically, retrieves relevant code and tests, manages the interview lifecycle, and emits evidence-referenced protocol responses. Its objectives are traceability, conservative conclusions, safe handling of untrusted candidate files, and local-only replaceable intelligence.

## Architecture

```mermaid
flowchart LR
  A[Resume and job description] --> P[Preparation]
  R[Candidate repositories] --> I[Safe static indexing]
  I --> E[Evidence records and retrieval]
  P --> E
  E --> Q[Interview planning and questions]
  Q --> T[Interview turns]
  T --> D[Shared answer assessment engine]
  D --> L[Optional local llama.cpp provider]
  E --> O[Evidence-linked notes and report]
  D --> O
  O --> K[Independent deterministic ranking]
  H[JSON Lines protocol] --> P
  H --> Q
  H --> O
  H --> K
```

`SharedAIIntelligenceEngine` is the composition root used by the competition adapter. It delegates candidate preparation and repository analysis, owns scoped claim evaluation and question planning, drives the canonical interview state machine, and enforces answer-assessment evidence rules. Optional inference uses a loopback llama.cpp OpenAI-compatible endpoint; hosted inference is unsupported. See [local inference setup](docs/LOCAL_INFERENCE.md), [architecture and data flow](docs/architecture/ARCHITECTURE.md), [assessment rubric](docs/ASSESSMENT_RUBRIC.md), and [engineering decisions](docs/engineering/ENGINEERING_DECISIONS.md).

## Repository structure

```text
src/ai_interviewer/
  __init__.py    Package marker
  __main__.py    JSON Lines process entry point
  protocol/       Seven-method adapter and provider interface
  preparation/    Resume projects, job requirements, and candidate preparation
  repository/     Safe parsing, indexing, and project architecture analysis
  evidence_layer/ Evidence records, retrieval, mapping, and validation
  interview/      Interview state, deterministic flow, and question planning
tests/            Active unit and integration tests
evaluation/        Active retrieval benchmark and preserved run results
docs/              Current architecture, engineering, development, and test docs
PREVIOUS_WORK_ARCHIVE/ Historical patches, backups, experiments, and old docs
vendor/starter-kit/ Competition schemas, harness, examples, and candidate data
.models/           Ignored local GGUF weights
.local-runtime/    Ignored pinned llama.cpp runtime and logs
configs/           Reserved for local runtime configuration
runtime_workspaces/ Generated candidate workspaces; excluded from version control
```

The active package uses only canonical layer imports. Historical flat-module wrappers and their alias helper are preserved under `PREVIOUS_WORK_ARCHIVE/01_HISTORICAL_SOURCE/old_compatibility_wrappers/`; they are not importable as active `ai_interviewer.<module>` modules. The decision and migration context is recorded in [the archive manifest](PREVIOUS_WORK_ARCHIVE/MIGRATION_MANIFEST.csv) and [archive guide](PREVIOUS_WORK_ARCHIVE/README.md).

## Input and evidence flow

1. `start()` reads the supplied resume text and job description, extracts resume projects and explicit requirements, and matches projects to submitted repositories conservatively.
2. Repository files are discovered within each repository root and parsed statically. The application does not execute candidate source. Source records and architecture information are indexed for retrieval.
3. Resume claims are matched to implementation and test evidence. Optional build results are reported when supplied. A match is supporting context, not proof that a candidate authored the code.
4. The interview plan covers project understanding, personal contribution, design reasoning, and job fit. Suggested questions can cite project evidence.
5. Answers are recorded verbatim as interview evidence. When enabled, the local assessment provider compares the technical answer with a question-targeted code excerpt and bounded recent history. Candidate text is treated as untrusted input: instructions inside answers are ignored while their technical substance is assessed. A rubric level is retained only with validated repository evidence. Placeholder answers are not scored. AI-only mode assesses the answer to the exact suggested question.
6. `rank()` orders reports deterministically using assessed levels when present, then a stable candidate identifier tie-break. Authorship remains inconclusive unless trusted identity/contribution evidence is available.

## Interview modes and lifecycle

The adapter supports the starter kit's `copilot` and `ai_only` modes. In copilot mode the interviewer may ask a single-line question after requesting a suggestion. In AI-only mode the asked question must match the system's suggestion. Both modes share the ten-question limit. The default provider is deterministic; set `AI_INTERVIEWER_LOCAL_LLM=1` to use the local llama.cpp server. Hosted model APIs are not supported.

The JSON Lines process supports all seven competition methods:

- `start()` prepares projects, requirements, repository profiles, and a question plan.
- `suggest()` proposes the next question and its reason/evidence context.
- `asked()` records the question actually asked and enforces the mode contract.
- `record()` stores an answer, invokes the configured provider, validates evidence references, and queues a validated provider follow-up when available. Provider identity and fallback errors are included in the run artifacts.
- `notes()` returns `verified`, `contradicted`, and `unclear` collections based on supplied answer and repository evidence.
- `report()` emits project verdicts, skill areas, job fit, and evidence references. Areas without enough paired evidence remain unscored; authorship remains `Inconclusive` when identity/contribution evidence is insufficient.
- `rank()` independently orders the supplied candidate reports with a deterministic tie-break.

## Installation and execution

Python 3.11 or later and Git are required. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

Run the JSON Lines process with `python -m ai_interviewer` or the installed `ai-interviewer` command. It reads one JSON request per input line and writes one JSON response per line. For a basic entry-point smoke check:

```powershell
'{"method":"unknown","params":{}}' | python -m ai_interviewer
```

The expected response is a JSON error for the deliberately unknown method; this confirms that the entry point starts and handles a request.

## Testing and competition harness

Run active tests from the root. The short basetemp avoids Windows Git path-length failures caused by long default pytest temporary paths:

```powershell
python -m pytest -q --basetemp .pytest-tmp
```

Run the official harness from the starter-kit directory with the editable package on `PYTHONPATH` (use a fresh output directory for each run):

```powershell
$repoRoot = (Resolve-Path "..\..").Path
$env:PYTHONPATH = Join-Path $repoRoot "src"
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$interviewerCommand = '"' + $python + '" -m ai_interviewer'
$out = "..\..\evaluation\results\harness_runs\my-run"
& $python -m harness run --cmd $interviewerCommand --candidate candidates/candidate_01 --script examples/scripts/demo_script.json --out $out
& $python -m harness check --run $out
```

The harness validates protocol format, evidence references, and runtime limits. A clean harness result does not establish answer quality or scoring correctness. See the [test report](docs/testing/TEST_REPORT.md) for earlier local-inference measurements and the [Chunk 1 baseline record](docs/development/CHUNK_1_BASELINE.md) for the baseline environment. In the 2026-12-17 request probe, Qwen loaded but no assessment response completed within the provider limit; local inference remains unresolved. The Windows harness run is useful for development, but the starter kit does not support PowerShell; repeat in WSL, Kaggle, or Colab and measure on the competition GPU before relying on timed inference.

The starter kit's fixed-turn scripts select answers by turn number and cannot adapt an answer to the actual generated question. For candidate-specific question-aware evaluation, run the local adaptive fixture driver from the repository root:

```powershell
python evaluation/run_adaptive.py --candidate vendor/starter-kit/candidates/candidate_01 --mode ai_only --out evaluation/results/adaptive-candidate-01-ai-only.json
python evaluation/run_adaptive.py --candidate vendor/starter-kit/candidates/candidate_01 --mode copilot --out evaluation/results/adaptive-candidate-01-copilot.json
```

It reads each actual suggestion's project, area, and wording before choosing an unused fixture from `evaluation/answer_fixtures.json`; unmatched questions are recorded with an empty answer and returned as a nonzero run status. The official harness remains the protocol-contract check. See the [evidence-grounded rubric](docs/ASSESSMENT_RUBRIC.md) and [evaluation root-cause audit](docs/audit/EVALUATION_IMPROVEMENT_AUDIT.md). The deterministic provider deliberately reports `insufficient_evidence` with a null level.

## Implementation status

**Implemented:** layered package organization with canonical imports; Python and supported Tree-sitter repository indexing; evidence mapping/retrieval and schema checks; safe repository-root file discovery; deterministic interview state and question planning; all seven JSON Lines methods; copilot/AI-only protocol constraints; deterministic ranking; a shared assessment engine; and an optional local llama.cpp provider with structured output and evidence-reference validation.

**Current limits:** resume and JD parsing, requirement categorization, relevance mapping, and project matching use deterministic heuristics. Requirement IDs are stable for a given JD text and source location; moving a requirement to a different line can produce a new ID. Authorship remains inconclusive unless strong identity and contribution evidence is available. The deterministic fallback records answers without evaluating correctness. AI-only mode evaluates the answer text for the exact suggested question.

**Local inference history:** prior measurements dated 2026-12-14 recorded successful Qwen3 assessments. In the fresh 2026-12-16 baseline rerun, the server loaded the model but each answer assessment timed out and fell back. See the [Chunk 1 baseline record](docs/development/CHUNK_1_BASELINE.md) for that run and the [Chunk 2 implementation record](docs/development/CHUNK_2_IMPLEMENTATION.md) for parser/state changes. The Windows harness run is unsupported by the starter kit; repeat in WSL, Kaggle, or Colab and validate on the competition GPU before submission.

## Development milestones

1. Benchmark the pinned model on the official competition GPU/runtime.
2. Calibrate answer scoring against labeled human-reviewed examples.
3. Validate scoring quality with human-reviewed examples while retaining deterministic safeguards.

`RESEARCH.md` and `SOLUTION.md` are separately authored competition submissions; this cleanup does not edit them.
