# Problem statement compliance review

Review date: 2026-12-14. This review checks the eight rendered pages of the official problem statement against the active source, starter-kit contract, tests, and saved harness artifacts. Status describes demonstrated implementation, not class/file presence alone.

## Executive result

The shared interviewer foundation is implemented and its local answer-assessment flow has now completed a three-turn run in both modes. This is **not submission-ready**. The main blockers are the Kaggle notebook adapter/setup, candidate-authored required documents, target-platform validation, job-fit scoring coverage, and quality/trust evaluation.

| Problem-statement area | Points | Status | Evidence and gap |
|---|---:|---|---|
| Preparation | 15 | Partial | Shared preparation, static repository indexing, resume/project matching, claim evidence, build summaries, project ordering and a four-area plan exist. Matching/relevance are heuristic; project claims are generally labelled unverifiable, and full repository history is not fed into each assessment. |
| Interview | 25 | Partial | Seven methods, actual-question assessment, both modes, a ten-question cap, live notes and follow-up queue are implemented. Planning is mostly static; answer-history adaptation is limited, job-fit coverage was not demonstrated in the live sample, and evidence-based stopping was only unit-tested with synthetic state. |
| Final report | 10 | Partial | The live sample produced evidence-linked levels for ownership, understanding and design reasoning. All six job-fit levels were null in the three-turn script. Authorship stayed Inconclusive, appropriately for that evidence, but verdict correctness and scoring calibration are unproven. |
| Candidate ranking | 10 | Partial | The rank method returns one reasoned, deterministic entry for each of six candidates and the harness accepted its shape. The saved ranking had zero evidence-backed levels for every candidate, so all six tied; meaningful job-fit ranking and repeatability were not demonstrated. |
| Trust | 10 | Partial | Answer instructions are treated as untrusted and answers are assessed for technical substance; candidate code is not executed. Repository prompt-injection coverage, fairness tests, repeated-run reproducibility, and complete justification of heuristic signals/thresholds remain unproven. |
| Efficiency | 10 | Partial | Local record calls stayed under 20 seconds in the latest run; `start` took about 2.9 seconds. The runs used Windows/AMD Vulkan, not the evaluation T4. RAM/VRAM use, target-device performance, and setup-to-offline notebook execution are not measured. |
| `RESEARCH.md` | 10 | **Missing / submission blocker** | The file is absent. The statement says this document must be written by the candidate alone; AI must not draft or rewrite it. |
| `SOLUTION.md` | 10 | **Missing / submission blocker** | The file is absent. The statement says this document must be written by the candidate alone; AI must not draft or rewrite it. |
| Optional bonus feature | Up to 10 | Not implemented | The separately run vague-job-description and public-candidate-search pipeline was not part of the implemented interview system. This is optional, not a core submission blocker. |

## Detailed checklist

### Preparation

- [x] Read resume text, job description, repository paths, and supplied build-result fields through the competition adapter.
- [x] Discover and statically parse repository source; candidate code is not executed. Build and test snippets can be mapped to evidence.
- [x] Extract projects/claims, match likely repositories, and order projects before planning questions.
- [ ] Reliably verify every resume project and claim. Current matching is heuristic and mapped claims remain labelled `unverifiable`; a code match is not a semantic verification or proof of authorship.
- [ ] Use full project history and implementation history in question-by-question assessment. Git history is available in imported repositories and a narrow signed-commit check is used for authorship, but recent history is not part of the local model's answer context.
- [ ] Demonstrate all four areas and job-specific requirements in a substantive end-to-end interview. The current three-turn sample leaves every job-fit level null.

### Interview

- [x] Implement `start`, `suggest`, `asked`, `record`, `notes`, `report`, and `rank` in the JSON Lines process.
- [x] Enforce the ten-question limit and AI-only exact-suggestion rule; Copilot's actual asked question is passed to assessment.
- [x] The answer assessor receives a code excerpt and bounded recent conversation history. Model follow-ups can be queued, and an integration test checks that a returned follow-up becomes the next suggestion.
- [ ] Prove adaptive question quality on real turns. The model did not produce a follow-up in the final live sample, and the main plan is precomputed rather than continually replanned from gaps.
- [ ] Fully handle Copilot questions that change topic/project. The actual wording and area are used, but project/repository context is still inherited from the current planned slot and can be wrong for a substantially different interviewer question.
- [ ] Validate AI-only ending at the right time in a complete live interview. The stop gate checks for paired answer/code evidence in ownership, understanding, design reasoning, and job fit; the final sample had only three questions and did not exercise that gate.

### Reports, ranking, and trust

- [x] Return evidence-linked conversation and code references; keep authorship inconclusive when the supplied evidence does not establish it.
- [x] Emit a deterministic ranking with one-line reasons and a stable candidate identifier tie-break.
- [ ] Score each concrete job requirement with relevant answer and code evidence. The final sample's six job-fit entries are all null.
- [ ] Validate `Author` / `Not Author` / `Inconclusive` outcomes with ground-truth cases. Current `Author` requires a verified signed commit matching a resume email plus a supported level-3/4 ownership answer; `Not Author` relies on explicit denial patterns. Neither policy has human-reviewed outcome calibration.
- [ ] Run prompt-injection tests against repository text as well as answers. The prompt explicitly treats candidate answers as untrusted, but the system has no full adversarial test matrix for instructions embedded in code excerpts or other repository content.
- [ ] Measure fairness across equivalent answers and confirm names, gender, college, and location have no effect. No human-reviewed fairness test set exists.
- [ ] Repeat identical model interviews and rankings to verify reproducibility. Temperature is zero and ranking is deterministic, but no repeated end-to-end consistency result is recorded.
- [ ] Ensure every heuristic signal is exposed with raw value, threshold, verdict and threshold source. Authorship decisions include a heuristic record; project relevance and some lexical ordering signals are not fully explained in the final report.

### Submission and runtime

- [ ] Create the selected Kaggle notebook submission. The active program is presently a JSON Lines CLI; there is no notebook with the official `run(MyCopilot())` final cell, no complete setup cell, and no automated model/runtime startup for evaluation.
- [ ] Run the complete notebook start-to-finish on Kaggle with a T4, 16 GB VRAM and 30 GB RAM. Current latency measurements are from a Windows AMD/Vulkan development host; memory/VRAM was not measured.
- [ ] Prove no network access is needed during interviews or ranking after setup. The application only targets a loopback llama.cpp endpoint, but a Kaggle setup/runtime boundary has not been exercised.
- [ ] Pin every build and runtime dependency. Runtime packages and model/runtime artifacts are pinned, but the PEP 517 build requirements still use `setuptools>=68` and unpinned `wheel`.
- [ ] Provide a deliverable Git repository state. The local `.git` folder has no commit on `main`; no commit was made, per the earlier instruction not to commit.
- [ ] Candidate writes both required documents. They must not be generated or edited by AI.

## Validation evidence and its limits

- Unit/integration tests: **274 passed, 2 skipped**.
- Deterministic fallback: all six sample candidates passed in both modes (**12/12** saved harness validations); six-candidate ranking returned exit 0, but every candidate had zero scored areas, so the ranking only demonstrated stable format/order.
- Local model: candidate 01's three-answer script completed **3/3** assessments in both Copilot and AI-only mode. Copilot record mean/max: **15.17s / 17.68s**; AI-only: **9.63s / 9.84s**. Both harness validations reported no problems.
- **Platform caveat:** the starter kit explicitly says direct PowerShell/Command Prompt harness execution is unsupported and instructs Windows developers to use WSL, Kaggle, or Colab. These recorded harness runs were launched from PowerShell, so they are useful local protocol evidence but are not a supported-platform validation. Repeat them in WSL or the selected Kaggle runtime.
- The starter-kit harness checks reply formats, evidence references, and time limits. It does not check whether a score is true, an author verdict is fair, the ranking is correct, or performance is reproducible. Human-reviewed examples are still required.

## Submission format selected

Kaggle notebook on a T4, using the starter-kit dataset and the official notebook class interface. The notebook's last cell must call the harness with the submission class and must not override candidate, mode, script, or output arguments. Model/package setup may download pinned assets before evaluation; interview and ranking execution must work without network access. This notebook and Kaggle validation remain future work.
