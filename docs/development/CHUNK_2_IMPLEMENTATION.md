# Chunk 2 — Candidate and Job Parsing

Date: 2026-12-16  
Scope: implement resume/JD parsing and preserve their provenance through project matching, question planning, assessment records, and job-fit reporting. No LLM prompt, answer-assessment rubric, or question-selection order was changed. Ranking keeps its existing weights; its priority lookup now uses stable IDs and recognizes the `preferred` priority value.

## Resume projects

`ResumeProjectExtractor` now recognizes common headings such as `Projects`, `Selected Projects`, `Academic Projects`, `Personal Projects`, and `Project Experience`, including Markdown heading markers. It recognizes common following sections in title case as well as uppercase without mistaking an all-caps project title for a section heading, supports `Project: Name — overview` headings (including URLs on that line), and accepts several common bullet characters.

Every extracted project keeps its section heading and section start line, along with the project's own start/end lines. The serialized project and official `start()` brief include a `resume_source` reference. Resume claims continue to cite their exact quote and also carry the project's source range as supplementary provenance.

## Requirement registry

Each explicit JD bullet is represented with:

```json
{
  "id": "req_python_transform_<sha256-prefix>",
  "requirement": "Python: transform CSV rows and write clean output.",
  "original_text": "- Python: transform CSV rows and write clean output.",
  "category": "technical",
  "priority": "must_have",
  "location": {
    "section": "Required Qualifications",
    "line_start": 8,
    "line_end": 8
  }
}
```

IDs use a readable slug and a SHA-256 prefix derived from the requirement text, source section, and source line. Repeated parsing of the same JD yields identical IDs; editing or moving a requirement can yield a new ID. Categories (`technical`, `soft`, `domain`) are assigned by explicit deterministic keyword rules, not inferred by an LLM. Priority uses `must_have`, `preferred`, or `general` based on recognized JD headings.

`CompetitionInterviewer.requirements` preserves the full structured registry and sends it to the deterministic interview engine, which stores a defensive copy on `InterviewState`. Project-level questions carry IDs for requirements with meaningful lexical overlap; every job-fit question carries its requirement's ID. If a Copilot question differs from its planned wording, the adapter maps the actual question to the registry before recording it. IDs are passed to the assessment provider context, attached to each assessment/turn/feedback, and used to associate report job-fit levels. Ranking now prefers the stable requirement ID, with its prior text-based fallback retained for older reports.

## Matching and build evidence

Project matching now records a decision for each resume project:

1. Unique exact canonical repository URL.
2. Exact normalized project or URL slug.
3. Clear repository-name similarity or description-keyword match.
4. Otherwise `unresolved`; ties, or multiple projects competing for one repository, are `ambiguous`.

No ambiguous repository is guessed. Match details include the selected method, score, and candidate repository names. Harness repository descriptions are used when available; the official kit supplies name and URL, so its common exact-URL/name paths are used there.

Supplied build status remains attached to each matched project. Project preparation reports `build_status`, `build_failed`, and build evidence. The official start brief includes the build statement and its `build` evidence citation; a failed status or nonzero build/run exit code sets `build_failed`.

## Verification

- Full suite: **292 passed, 2 skipped**.
- Official starter-kit harness, Candidate 01 and grounded three-answer script: Copilot **exit 0**, AI-only **exit 0**; both reported no schema, evidence-reference, or method-timing violations.
- Harness result folders: `evaluation/results/chunk2-release-copilot/` and `evaluation/results/chunk2-release-ai_only/`.
- Both harness runs preserved six requirement registry items. Suggestions, feedback, and job-fit entries carried matching stable IDs. The first sampled project (`selfchat`) matched by exact URL, and its resume section/span were included in the brief.

The starter kit does not support running its harness directly in PowerShell. These are development-host protocol checks, not supported-platform validation. Local inference remains independently unresolved: the latest baseline loaded Qwen but timed out on all six assessments and fell back; this chunk did not change inference behavior.

## Files changed

- `src/ai_interviewer/preparation/resume_projects.py`
- `src/ai_interviewer/preparation/candidate_preparation.py`
- `src/ai_interviewer/preparation/interview_preparation.py`
- `src/ai_interviewer/protocol/competition.py`
- `src/ai_interviewer/interview/interview_state.py`
- `src/ai_interviewer/interview/question_manager.py`
- `src/ai_interviewer/interview/deterministic_engine.py`
- `src/ai_interviewer/interview/intelligence_engine.py`
- Focused resume, candidate preparation, question, state, and protocol tests
- `README.md` and `docs/architecture/ARCHITECTURE.md`
