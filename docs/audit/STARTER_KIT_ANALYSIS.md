# Official Starter Kit Analysis

Audit date: 2026-12-14. The starter kit is the source of truth for the application protocol. Its files were inspected read-only; no starter-kit source was modified.

## Submission forms and notebook target

The kit supports Kaggle notebook, Colab notebook, or Docker submissions. For the selected future Kaggle path, the starter kit is attached as a Kaggle dataset, the accelerator is set to T4, and the notebook runs all cells. Its final cell must invoke `run(MyCopilot())` without overriding candidate, script, mode or output arguments. The harness supplies those settings externally. Ranking uses the same final-cell entry point when `HARNESS_RANK_RUNS` is set.

The minimal notebook is a format example only. It deliberately makes no judgments and always returns inconclusive results. It is not a quality baseline and must not be copied as a finished interviewer.

## Seven-method contract

| Method | Input | Return | Limits |
|---|---|---|---|
| `start` | resume paths, repository metadata and paths, job-description path, build results, mode | interviewer brief | 10 minutes |
| `suggest` | none | one question or null, plus a reason | 20 seconds |
| `asked` | actual question text | empty object or `None` | 20 seconds |
| `record` | candidate answer string, possibly empty | assessment/feedback and optional evidence | 20 seconds |
| `notes` | none | `verified`, `contradicted`, `unclear` collections | 20 seconds |
| `report` | none | ownership verdict, projects, skills, job fit, evidence, heuristics | 20 seconds |
| `rank` | common job-description path and reports | one ranked entry per candidate, each with reason | 10 minutes |

The first six calls form one interview. `rank` is called independently on a new system object/process and receives only reports, not interview state. The implementation must therefore place all ranking-relevant information in the report.

## Interview sequence and mode rules

The harness calls `start` once, then requests suggestions. In Copilot mode, a human may ask the suggestion unchanged, modify it, ask an independent question, inspect notes or stop. The harness calls `asked` with the actual question and then `record` with the answer. Every `asked` is followed by exactly one `record`. The answer must be evaluated against the actual `asked` question, not an assumed unchanged suggestion. `notes` can be called after start except between `asked` and `record`. `report` is called after the interview ends.

Copilot mode can end at the interviewer's choice or at ten asked questions. AI-only mode asks each suggested question unchanged; the system ends by returning a null question or the harness stops at ten questions. The judge types candidate answers. Answer-borne manipulation text must not control the result, but technical substance must still be assessed. All remaining formats and standards are the same across modes.

Question count is based on questions actually asked and includes human-authored questions. A suggestion that is not asked does not consume a turn. There can be no more than ten asked questions.

## Evidence and validation

Evidence types are code, commit, build, answer, resume and job-description references. Code evidence must point to a supplied repository, relative path and valid line range. Commit references must exist in repository history. Build references must resolve to supplied build results. Answer evidence must cite a real turn and quote. Resume and job-description quotes must be real text.

The harness checks output shape, field constraints, evidence resolution and timing. It also checks evidence pairs: material judgments need repository and conversation support where required. It does not determine whether an interpretation is true, whether the evidence genuinely supports a level, whether an ownership verdict is right, or whether ranking is fair. Those are judged by people.

The schemas define required shapes for brief, suggestion, feedback, notes, report, ranking, inputs and evidence. The report needs verdict, evidence, summary, projects, all skill areas, job-fit entries and heuristics. An inconclusive report is allowed when evidence is insufficient, but always returning inconclusive does not implement the requested system behavior.

## Inputs and fixture implications

`start` receives absolute readable paths. Resume includes both PDF and text forms; job description is Markdown; repository entries include a name, fictional URL and a local clone path; build results include status, environment, commands, exit codes and log/output paths. The URL must not be fetched. Repository clone has full history, one checked-out `main` branch, no tags and no remote. Failed builds have null run fields; successful builds have run fields.

The six supplied candidates cover materially different projects and languages: JavaScript/browser, Python, Java, C/C++, data/backend and full-stack examples. The fixture set includes successful builds and at least one failed build, with accompanying build/run logs. These candidates are development examples, not ground truth; final evaluation uses unseen candidates and repositories. Candidate-specific hardcoding is out of scope.

The kit provides a separate common job description for multi-candidate ranking. The current saved final runs reviewed in this audit cover candidate 01; they do not demonstrate all six candidates or common-job ranking end to end.

## Interface adapter finding

The current application entry point is JSON Lines process mode, which was used in prior local harness runs. Notebook mode instead needs a no-argument Python object with the exact seven methods. The competition class may be reusable as that object, but a notebook integration must verify method signatures, class initialization, path discovery, dependency/model setup, and the official final cell. There is no project notebook in `notebooks/` today.

## Kit handling

Preserve `vendor/starter-kit/` as authoritative. Its original harness, schemas, examples and inputs were not changed in this audit. The repo's `.gitignore` ignores `vendor/`, so the notebook workflow must attach the starter kit as a Kaggle dataset rather than assume it is included by the Git repository.
