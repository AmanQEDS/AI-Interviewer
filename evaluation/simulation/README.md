# Isolated simulated-candidate evaluation

This optional tool lives under `evaluation/simulation/` and does not alter the competition adapter or existing adaptive fixture runner. It statically indexes the candidate's supplied Git bundles; it never builds or executes candidate-submitted code. Interviews use the existing `CompetitionInterviewer` and save a transcript plus final report. Each turn records the interpreted question, retrieval state, ranked evidence, claim checks, timing data, answer provider/fallback reason, and the separate interviewer assessment provider.

From the repository root, with the package installed and Git on `PATH`:

```powershell
python -m evaluation.simulation --candidate vendor/starter-kit/candidates/candidate_01 --mode ai_only --profile strong --out evaluation/results/simulation/candidate_01-ai_only-strong.json
```

Choose `--profile strong`, `partial`, or `weak`; `--mode` is `ai_only` or `copilot`. To use a shared job description, pass `--job-description path/to/job_description.md`. A run is capped at ten questions (or fewer with `--max-questions`).

Without `--local-llm`, answers are deterministic and assembled from retrieved code snippets. With `--local-llm`, the simulator calls only the configured loopback llama.cpp endpoint, at temperature zero and seed zero. If the request fails or the response cannot be tied back to a supplied path or symbol, it uses the deterministic grounded response. This is a development simulation, not a claim about actual candidate skill or authorship.

Interviewer assessment is deterministic by default. To enable only the interviewer assessment provider, pass `--assessment-provider local_llm`; to enable both answer generation and assessment, pass both `--local-llm --assessment-provider local_llm`. The two provider choices are recorded separately. `--local-llm` alone does not change assessment behavior.

Project display names from the resume are mapped to repository names through normalized resume links and manifest URLs; ambiguous names are left unresolved. Each code unit has a stable SHA-256 evidence ID, source hash, repository commit SHA, category, path, symbol and line range. Selected source is re-read and hash checked before it is returned, so stale or invalid ranges are excluded and reported. Index status is `complete`, `partial`, or `failed`, with parser and integrity errors retained. The indexer's call edges are preserved. For implementation, architecture, debugging, design and hypothetical questions, matching call neighbors may be added with `resolved` or `unresolved_name_only` confidence.

Retrieval uses project-scoped concept expansion plus BM25 lexical scoring and evidence-type/intent reranking. Larger source excerpts are loaded only for selected records rather than stored in every profile record. `not_found_in_index` means only that the lexical index had no match; it does not prove that the source lacks the feature. Resume claims, tests, documentation, configuration, build logs and implementation units remain distinct. Resume claims are not treated as proof of implementation or authorship.

Claim checks classify answer sentences as `supported`, `contradicted`, or `unverified` using lexical overlap and polarity checks against retrieved excerpts. This is a heuristic, not semantic entailment. The benchmark reports lexical claim-check rates, but leaves gold unsupported-claim rate unavailable without manual sentence-level annotations.

The interviewer assessment provider is kept deterministic in this tool. Its null levels mean “not scored,” not that the selected answer profile is weak. Local LLM answer generation is reported separately and does not change competition inference settings. Memory tracks checked claims, topics and repeated questions and exposes a deterministic evidence-focused follow-up suggestion. It does not rewrite the interviewer's planned questions.

Run the small manually labelled retrieval benchmark:

```powershell
python -m evaluation.simulation.benchmark
```

The benchmark contains manually checked cases across candidates 01 and 02, and across both of candidate 02's repositories. It covers what/how/why, debugging, architecture, hypothetical, missing-evidence, wrong-project, job-description-aware and ownership questions. It reports precision/recall and proportional evidence coverage against listed relevant records, project/status accuracy, retrieval failures separately from generation fallback, per-stage timings, and lexical claim-check rates. Labels are bounded to the listed cases; gold unsupported-claim rate remains unavailable because every factual sentence is not manually annotated.

Standalone tests:

```powershell
python -m unittest discover -s evaluation/simulation/tests -v
```

Semantic embedding retrieval is not enabled or measured. Current benchmark results cover the deterministic lexical/BM25 path and require no additional model or dependency.
