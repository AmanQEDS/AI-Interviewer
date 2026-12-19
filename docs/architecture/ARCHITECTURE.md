# System architecture

## Layers and responsibilities

| Layer | Package | Responsibility |
|---|---|---|
| Competition protocol | `protocol/` | JSON Lines entry point, seven-method adapter, provider interface |
| Preparation | `preparation/` | Resume projects, job requirements, project/repository matching |
| Repository analysis | `repository/` | Safe file discovery, Python and Tree-sitter parsing, indexing, project profile |
| Evidence | `evidence_layer/` | Evidence records, retrieval, claim mapping, validation, ledger |
| Interview | `interview/` | State machine, question progression, deterministic flow, shared intelligence composition |

The active package contains only the protocol entry point and the five canonical layer packages. Historical flat-module wrappers are preserved in `PREVIOUS_WORK_ARCHIVE/01_HISTORICAL_SOURCE/old_compatibility_wrappers/` and are not active imports. The official adapter is `protocol/competition.py`; the protocol entry point is `python -m ai_interviewer`.

## Data flow

```mermaid
flowchart TD
  R[Resume text] --> P[Project and claim extraction]
  J[Job description] --> P
  C[Candidate repository paths] --> S[Root-confined source discovery]
  S --> X[Static language parsers]
  X --> I[Evidence index and architecture profile]
  P --> M[Project/repository matching]
  I --> E[Claim evidence mapping and scoped retrieval]
  M --> E
  B[Optional supplied build results] --> V[Build evidence validation]
  E --> Q[Question plan and cited suggestions]
  V --> Q
  Q --> T[Asked question and answer turn]
  T --> A[Shared answer assessment engine]
  A --> L[Optional loopback llama.cpp provider]
  A --> N[Notes and report]
  E --> N
  N --> K[Independent deterministic ranking]
```

Candidate source is treated as untrusted text. It is parsed statically and is not executed by the application. Repository evidence can establish that a file or test is present and relevant; it does not establish who wrote it or whether the candidate understands it.

## Interview lifecycle

`start()` loads the paths and builds projects, requirements, indexes, profiles, and a maximum-ten-question plan. `suggest()` returns the next planned question. `asked()` records an interviewer question and applies the copilot/AI-only rules. `record()` stores the answer and emits answer evidence. `notes()` reports verified, contradicted, and unclear categories. `report()` emits project verdicts, skills, and job fit. `rank()` accepts reports independently and sorts deterministically.

The deterministic provider records the response but makes no semantic skill claim and marks substantive unscored answers `insufficient_evidence`; missing answers are `not_assessed`. When explicitly enabled, the local llama.cpp provider assesses technical answer content in both interview modes, returns structured findings/statuses and repository evidence references, and may propose a follow-up. The shared assessment engine enforces the rubric, validates evidence references, and withholds unsupported levels. Provider errors are surfaced and result in an explicit deterministic fallback. The protocol report retains contradictory findings and withholds aggregate levels when a skill or requirement contains conflicting evidence; authorship stays inconclusive without trusted identity/contribution evidence. See the [assessment rubric](../ASSESSMENT_RUBRIC.md) and [local inference setup](../LOCAL_INFERENCE.md).

For answer assessment, retrieval first matches the actual question and linked requirement within the selected project repository. Terms from the answer only rerank those question-matched records; they cannot pull code from another project or introduce answer-only evidence.

## Candidate and job provenance

Resume projects retain their source section and line span as `resume_source`. Project-to-repository matching accepts a unique canonical URL first, then an exact normalized name/URL slug, then a clear name-similarity or description-keyword match. Tied or shared-repository matches remain unresolved and include candidate names plus the match method in `repository_match`.

Each explicit job-description bullet becomes a requirement registry item with a deterministic ID, category, priority, original source line, and section/line location. The ID hashes the requirement text and its source location; moving or editing that source can change the ID. `InterviewState` keeps a defensive copy of the registry. Planned questions and actual assessments carry `requirement_ids`, and report `job_fit` entries are joined by those IDs rather than by searching question wording. Supplied build results are attached to their matched project as status and build evidence; failed exit codes are also exposed as `build_failed`.

## Evidence contracts

- `EvidenceRecord` records repository, relative path, source span, symbol, excerpt, and extraction method.
- `ClaimEvidenceMapping` preserves implementation matches and supporting test matches.
- `ClaimEvaluation` contains claim status and implementation, test, commit, build, or contradiction evidence when supplied.
- Protocol citations use the starter-kit evidence schema. Evidence paths are relative to the submitted repository and line locations are preserved.
- Commit/build provenance is verified only when corresponding evidence context is provided. A successful build is not proof of authorship or technical understanding.

## Safety and isolation

- Source discovery skips symlinks and paths resolving outside the repository root.
- Candidate code is not invoked as part of indexing or interview preparation.
- Repository text is untrusted and does not override system behavior.
- The competition harness and schemas under `vendor/starter-kit/` are the source of truth and are retained unchanged.
- Generated candidate workspaces live under `runtime_workspaces/` and are gitignored.
- Local inference uses only an explicitly configured loopback endpoint; hosted inference is rejected. Candidate answer text is treated as untrusted content: instructions embedded in it are ignored, while its technical substance is assessed in both modes.
