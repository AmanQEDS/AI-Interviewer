"""Run the small manually-labelled simulation retrieval benchmark."""

from __future__ import annotations

import json
import os
import tempfile
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from ai_interviewer.preparation.competition_input import load_candidate
from ai_interviewer.repository.repository_importer import import_repositories

from .answer_generator import AnswerGenerator
from .answer_profiles import AnswerStyle
from .memory import InterviewMemory
from .profile_builder import build_profile


@contextmanager
def _windows_long_paths():
    """Temporarily enable Git's long path support for the benchmark process."""
    config_count = int(os.environ.get("GIT_CONFIG_COUNT", "0") or "0")
    index = config_count
    keys = ("GIT_CONFIG_COUNT", f"GIT_CONFIG_KEY_{index}", f"GIT_CONFIG_VALUE_{index}")
    saved = {key: os.environ.get(key) for key in keys}
    os.environ.update({"GIT_CONFIG_COUNT": str(config_count + 1), f"GIT_CONFIG_KEY_{index}": "core.longpaths",
                       f"GIT_CONFIG_VALUE_{index}": "true"})
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def run_benchmark(benchmark_path: str | Path | None = None) -> dict:
    path = Path(benchmark_path) if benchmark_path else Path(__file__).with_name("retrieval_benchmark.json")
    specification = json.loads(path.read_text(encoding="utf-8"))
    root = Path(__file__).resolve().parents[2]
    candidate_dir = root / "vendor" / "starter-kit" / "candidates" / specification["candidate"]
    generator = AnswerGenerator()
    cases = []
    # Windows sandbox temp roots can exceed MAX_PATH for Git pack files.
    with _windows_long_paths(), tempfile.TemporaryDirectory(prefix="sim-") as workspace:
        profiles = {}
        for case in specification["cases"]:
            candidate_id = case.get("candidate", specification["candidate"])
            if candidate_id not in profiles:
                candidate = load_candidate(root / "vendor" / "starter-kit" / "candidates" / candidate_id)
                imported = import_repositories(candidate, Path(workspace) / "repos" / candidate_id)
                profiles[candidate_id] = build_profile(candidate,
                                                        {item.name: item.repository_path for item in imported},
                                                        {item.name: item.main_commit for item in imported})
            profile = profiles[candidate_id]
            project = case.get("project")
            if case.get("job_description_aware"):
                profile = replace(profile, job_description=case.get("job_description_text", profile.job_description))
            started = time.perf_counter()
            generation = generator.generate_result(case["question"], profile, InterviewMemory(), AnswerStyle.STRONG,
                                                   project=project, job_description_aware=case.get("job_description_aware", False))
            retrieval = generation.retrieval
            elapsed_ms = (time.perf_counter() - started) * 1000
            retrieved = {(item["repo"], item["path"], item["symbol"]) for item in retrieval.evidence}
            expected = {tuple(item) for item in case["expected"]}
            relevant = retrieved & expected
            evidence = list(retrieval.evidence)
            case_recall = len(relevant) / len(expected) if expected else None
            project_expected = case.get("expected_project")
            project_checked = "expected_project" in case
            identified = retrieval.interpretation.project == project_expected if project_expected != "__unresolved__" else retrieval.interpretation.project is None
            claim_checks = list(generation.claim_checks)
            jd_baseline_recall = None
            if case.get("job_description_aware") and expected:
                baseline = generator.retrieve(case["question"], profile, project=project,
                                              limit=specification["top_k"], job_description_aware=False)
                baseline_keys = {(item["repo"], item["path"], item["symbol"]) for item in baseline.evidence}
                jd_baseline_recall = len(baseline_keys & expected) / len(expected)
            cases.append({
                "candidate": candidate_id,
                "question": case["question"],
                "intent": retrieval.interpretation.intent,
                "project": project,
                "project_identified": identified if project_checked else None,
                "status": retrieval.status,
                "expected_status": case.get("expected_status"),
                "status_matches_label": retrieval.status == case["expected_status"] if "expected_status" in case else None,
                "precision_at_k": (len(relevant) / min(specification["top_k"], len(retrieved))) if retrieved
                                   else (1.0 if not expected else 0.0),
                "recall_at_k": case_recall,
                "relevant_evidence_coverage": len(relevant) / len(expected) if expected else None,
                "import_only_rate": sum(item["category"] == "import" for item in evidence) / max(1, len(evidence)),
                "claim_checks": claim_checks,
                "lexically_supported_claim_rate": sum(c["status"] == "supported" for c in claim_checks) / max(1, len(claim_checks)),
                "unverified_claim_rate": sum(c["status"] == "unverified" for c in claim_checks) / max(1, len(claim_checks)),
                "contradicted_claim_rate": sum(c["status"] == "contradicted" for c in claim_checks) / max(1, len(claim_checks)),
                "answer_provider": generation.answer_provider,
                "fallback_reason": generation.fallback_reason,
                "job_description_aware": retrieval.job_description_aware,
                "job_description_baseline_recall": jd_baseline_recall,
                "job_description_recall_delta": case_recall - jd_baseline_recall if jd_baseline_recall is not None and case_recall is not None else None,
                "timings_ms": {"interpretation": retrieval.interpretation_ms, "retrieval": retrieval.retrieval_ms,
                               "generation": generation.generation_ms, "verification": generation.verification_ms},
                "elapsed_ms": round(elapsed_ms, 2),
                "expected": sorted(expected),
                "retrieved": sorted(retrieved),
                "label_source": case["label_source"],
            })
    count = len(cases)
    labelled = [item for item in cases if item["recall_at_k"] is not None]
    project_checked = [item for item in cases if item["project_identified"] is not None]
    status_checked = [item for item in cases if item["status_matches_label"] is not None]
    jd_checked = [item for item in cases if item["job_description_recall_delta"] is not None]
    return {
        "candidate": "multiple" if len({item["candidate"] for item in cases}) > 1 else specification["candidate"],
        "top_k": specification["top_k"],
        "case_count": count,
        "mean_precision_at_k": sum(item["precision_at_k"] for item in cases) / count,
        "mean_recall_at_k": sum(item["recall_at_k"] for item in labelled) / max(1, len(labelled)),
        "relevant_evidence_coverage": sum(item["relevant_evidence_coverage"] for item in labelled) / max(1, len(labelled)),
        "project_identification_accuracy": sum(item["project_identified"] for item in project_checked) / max(1, len(project_checked)),
        "labelled_status_accuracy": sum(item["status_matches_label"] for item in status_checked) / max(1, len(status_checked)),
        "mean_job_description_recall_delta": sum(item["job_description_recall_delta"] for item in jd_checked) / max(1, len(jd_checked)) if jd_checked else None,
        "import_only_rate": sum(item["import_only_rate"] for item in cases) / count,
        "lexically_supported_claim_rate": sum(c["lexically_supported_claim_rate"] for c in cases) / count,
        "unverified_claim_rate": sum(c["unverified_claim_rate"] for c in cases) / count,
        "contradicted_claim_rate": sum(c["contradicted_claim_rate"] for c in cases) / count,
        "retrieval_failure_rate": sum(item["status"] in {"retrieval_failed_or_incomplete", "not_found_in_index", "project_unresolved"} for item in cases) / count,
        "generation_fallback_rate": sum(item["answer_provider"] == "deterministic_fallback" for item in cases) / count,
        "mean_retrieval_and_answer_ms": sum(item["elapsed_ms"] for item in cases) / count,
        "unsupported_claim_rate": None,
        "unsupported_claim_rate_note": "Gold unsupported-claim rate is unavailable: labels cover evidence relevance, not human annotations for every factual sentence. Lexical claim checks are reported separately and are not semantic proof.",
        "cases": cases,
    }


def main() -> int:
    result = run_benchmark()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
