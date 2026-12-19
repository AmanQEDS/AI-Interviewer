# Evidence-Grounded Assessment Rubric

This rubric separates **assessment status** from **skill level**. A null level means no defensible level was assigned; it is not level 0. The deterministic provider is a record-only fallback and leaves answer quality unscored. The local provider may propose a level, but the shared assessment boundary accepts a score only when citations refer to supplied project evidence.

## Status outcomes

| Status | Meaning | Level |
|---|---|---|
| `supported` | The answer's relevant technical explanation is consistent with directly cited implementation evidence. | 1–4 when evidence is sufficient |
| `partially_supported` | Some answer claims are supported, but a material gap or conflicting turn remains. | 1–4 per turn; aggregate level is withheld when a contradiction is present |
| `contradicted` | A specific answer claim conflicts with cited implementation or test evidence. | Null by default; a lower skill score must not replace the contradiction |
| `insufficient_evidence` | The answer is substantive, but supplied evidence cannot establish correctness or a rubric level. | Null |
| `not_assessed` | No substantive answer was available or the area/requirement was never assessed. | Null |

The legacy `finding` values (`supported`, `contradicted`, `unclear`) remain for compatibility. `assessment_status` carries the explicit outcome. A valid evidence ID establishes provenance only; it does not by itself establish semantic support.

## Skill dimensions

- **Ownership:** personal contribution, specific implementation knowledge, decisions, and verifiable details. Repository presence, commit authorship alone, or first-person wording do not establish ownership.
- **Technical understanding:** conceptual correctness, data flow, implementation details, relevant functions/components, and edge cases.
- **Design reasoning:** alternatives, trade-offs, and reliability, performance, or maintainability implications.
- **Job fit:** one JD requirement at a time, linked to the actual answer and directly relevant implementation/test evidence. Build evidence may establish that a command passed, not that the candidate authored or understands the code.

## Level anchors

1. Identifies what the implementation does, with limited or incomplete detail.
2. Explains how it works and gives at least one question-relevant implementation detail.
3. Explains why the design was chosen and gives a defensible trade-off or alternative.
4. Applies or extends the design, explains edge cases, and justifies the implications.

These levels describe demonstrated answer depth, not candidate worth. Do not score based on answer length, keyword overlap, project build success, or repository presence. A level requires a substantive answer and at least one directly relevant source citation; tests are needed when the answer claims behavior demonstrated only by tests. Evidence must be scoped to the project in the actual question.

## Aggregation

Each requirement is aggregated independently from turns carrying its stable requirement ID. Missing turns are `not_assessed`; substantive turns without an accepted level are `insufficient_evidence`. If supported and contradicted turns coexist, preserve both statuses and their turn/evidence references and withhold the aggregate numeric level. Never let `max(level)` erase a contradiction. Project authorship verdicts remain separate and require identity/contribution evidence.
