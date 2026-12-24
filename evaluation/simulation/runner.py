"""Run a simulated candidate through the existing interviewer in isolation."""

from __future__ import annotations

import json
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from ai_interviewer.preparation.competition_input import load_candidate
from ai_interviewer.protocol.competition import CompetitionInterviewer
from ai_interviewer.protocol.intelligence import DeterministicProvider, LocalLlamaCppProvider
from ai_interviewer.repository.repository_importer import import_repositories

from .answer_generator import AnswerGenerator
from .answer_profiles import AnswerStyle
from .memory import InterviewMemory
from .profile_builder import build_profile


def _start_inputs(candidate, imported, job_description_path: Path | None):
    repos = [{"name": item.name, "url": next(repo.url for repo in candidate.repositories if repo.name == item.name), "path": str(item.repository_path)} for item in imported]
    builds = [{"repo": item.repo, "status": item.status, "environment": item.environment, "build_command": item.build_command,
               "build_exit_code": item.build_exit_code, "build_log_path": str(item.build_log_path), "run_command": item.run_command,
               "run_exit_code": item.run_exit_code, "run_output_path": str(item.run_output_path) if item.run_output_path else None}
              for item in candidate.build_results]
    return ({"pdf_path": str(candidate.resume_pdf_path), "text_path": str(candidate.resume_text_path)}, repos,
            {"path": str(job_description_path or candidate.job_description_path)}, builds)


def run_simulation(candidate_dir: str | Path, *, mode: str = "ai_only", style: AnswerStyle | str = AnswerStyle.STRONG,
                   job_description_path: str | Path | None = None, use_local_llm: bool = False,
                   assessment_provider: str = "deterministic", max_questions: int = 10) -> dict:
    """Run one simulated interview and return a JSON-compatible transcript/report."""
    if mode not in {"ai_only", "copilot"}:
        raise ValueError("mode must be 'ai_only' or 'copilot'.")
    if assessment_provider not in {"deterministic", "local_llm"}:
        raise ValueError("assessment_provider must be 'deterministic' or 'local_llm'.")
    if isinstance(max_questions, bool) or not isinstance(max_questions, int) or not 1 <= max_questions <= 10:
        raise ValueError("max_questions must be an integer from 1 through 10.")
    style = AnswerStyle(style)
    candidate = load_candidate(candidate_dir)
    shared_jd = Path(job_description_path).resolve(strict=True) if job_description_path else None
    if shared_jd is not None and not shared_jd.is_file():
        raise ValueError("job description must be a file.")
    if shared_jd is not None:
        candidate = replace(candidate, job_description_path=shared_jd,
                            job_description=shared_jd.read_text(encoding="utf-8-sig"))
    turns = []
    memory = InterviewMemory()
    generator = AnswerGenerator(use_local_llm=use_local_llm)
    with tempfile.TemporaryDirectory(prefix="ai-interviewer-simulation-") as workspace:
        indexing_started = time.perf_counter()
        imported = import_repositories(candidate, Path(workspace) / "repos")
        repository_paths = {item.name: item.repository_path for item in imported}
        repository_commits = {item.name: item.main_commit for item in imported}
        profile = build_profile(candidate, repository_paths, repository_commits)
        indexing_ms = round((time.perf_counter() - indexing_started) * 1000, 3)
        job_source = f"shared:{shared_jd.name}" if shared_jd else f"candidate:{candidate.job_description_path.name}"
        profile = replace(profile, job_description_source=job_source)
        resume, repos, job, builds = _start_inputs(candidate, imported, shared_jd)
        # Keep the system under evaluation independent from optional live inference.
        # `--local-llm` controls only simulated-candidate answer generation.
        interviewer_provider = LocalLlamaCppProvider() if assessment_provider == "local_llm" else DeterministicProvider()
        interviewer = CompetitionInterviewer(provider=interviewer_provider)
        brief = interviewer.start(resume, repos, job, builds, mode)
        for turn_number in range(1, max_questions + 1):
            suggestion = interviewer.suggest()
            question = suggestion.get("question") if isinstance(suggestion, dict) else None
            if not isinstance(question, str) or not question.strip():
                break
            actual_question = question
            repeated_question = memory.repeated_question(actual_question)
            generation = generator.generate_result(actual_question, profile, memory, style, project=suggestion.get("project"))
            answer = generation.answer
            interviewer.asked(actual_question)
            feedback = interviewer.record(answer)
            memory.add(actual_question, answer, suggestion.get("area", ""), list(generation.retrieval.evidence))
            memory.record_claim_checks(generation.claim_checks)
            turns.append({"turn": turn_number, "question": actual_question, "repeat_question_detected": repeated_question,
                          "project": suggestion.get("project"),
                          "area": suggestion.get("area"), "answer": answer,
                          "question_intent": generation.retrieval.interpretation.__dict__,
                          "retrieval": {"status": generation.retrieval.status, "reason": generation.retrieval.reason,
                                        "absence_claim": generation.retrieval.absence_claim,
                                        "evidence": list(generation.retrieval.evidence),
                                        "indexing_errors": list(generation.retrieval.indexing_errors)},
                          "answer_provider": generation.answer_provider,
                          "answer_provider_requested": generation.requested_provider,
                          "answer_fallback_reason": generation.fallback_reason,
                          "answer_reference_check": generation.reference_check,
                          "claim_checks": list(generation.claim_checks),
                          "timings_ms": {"interpretation": generation.retrieval.interpretation_ms,
                                         "retrieval": generation.retrieval.retrieval_ms,
                                         "generation": generation.generation_ms,
                                         "verification": generation.verification_ms},
                          "suggested_follow_up": memory.suggest_follow_up(generation.retrieval.interpretation.concepts),
                          "interviewer_assessment_provider": feedback.get("provider", "unknown"),
                          "assessment": feedback})
        report = interviewer.report()
    answer_providers = sorted({turn["answer_provider"] for turn in turns})
    assessment_providers = sorted({turn["interviewer_assessment_provider"] for turn in turns})
    return {"candidate": candidate.candidate_id, "mode": mode, "answer_style": style.value,
            "job_description_source": job_source,
            "answer_generation_providers_used": answer_providers,
            "interviewer_assessment_providers_used": assessment_providers,
            "indexing_ms": indexing_ms,
            "indexing_status": {project.repository: project.indexing_status for project in profile.projects},
            "assessment_provider_requested": assessment_provider,
            "evaluation_note": ("The interviewer uses DeterministicProvider in this simulator. Its null skill levels mean not scored; they do not classify the simulated candidate as weak."
                                if assessment_provider == "deterministic" else
                                "The interviewer uses the explicitly requested local llama.cpp provider. Provider use is independent from simulated-candidate answer generation."),
            "start_summary": brief.get("summary"), "profile": profile.to_dict(), "turns": turns, "report": report}


def write_result(result: dict, output: str | Path) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path
