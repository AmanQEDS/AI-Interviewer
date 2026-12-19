"""Run the real interviewer against question-aware local answer fixtures."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from ai_interviewer.preparation.competition_input import load_candidate
from ai_interviewer.protocol.competition import CompetitionInterviewer
from ai_interviewer.repository.repository_importer import import_repositories

from adaptive_fixtures import select_answer_fixture


def _start_inputs(candidate, imported):
    repositories = [
        {"name": item.name, "url": next(repo.url for repo in candidate.repositories if repo.name == item.name),
         "path": str(item.repository_path)}
        for item in imported
    ]
    builds = [{
        "repo": item.repo,
        "status": item.status,
        "environment": item.environment,
        "build_command": item.build_command,
        "build_exit_code": item.build_exit_code,
        "build_log_path": str(item.build_log_path),
        "run_command": item.run_command,
        "run_exit_code": item.run_exit_code,
        "run_output_path": str(item.run_output_path) if item.run_output_path else None,
    } for item in candidate.build_results]
    return (
        {"pdf_path": str(candidate.resume_pdf_path), "text_path": str(candidate.resume_text_path)},
        repositories,
        {"path": str(candidate.job_description_path)},
        builds,
    )


def run(candidate_dir: Path, mode: str, fixture_path: Path) -> dict:
    candidate = load_candidate(candidate_dir)
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))["fixtures"]
    turns = []
    with tempfile.TemporaryDirectory(prefix="ai-interviewer-adaptive-") as temp:
        imported = import_repositories(candidate, Path(temp) / "repositories")
        resume, repos, job, builds = _start_inputs(candidate, imported)
        interviewer = CompetitionInterviewer()
        brief = interviewer.start(resume, repos, job, builds, mode)
        used: set[str] = set()
        for _ in range(10):
            suggestion = interviewer.suggest()
            question = suggestion.get("question") if isinstance(suggestion, dict) else None
            if not question:
                break
            fixture = select_answer_fixture(suggestion, fixtures, used)
            answer = fixture.get("answer", "") if fixture else ""
            interviewer.asked(question)
            feedback = interviewer.record(answer)
            if fixture:
                used.add(fixture["id"])
            turns.append({
                "turn": len(turns) + 1,
                "question": question,
                "project": suggestion.get("project"),
                "area": suggestion.get("area"),
                "requirement_ids": suggestion.get("requirement_ids", []),
                "fixture_id": fixture.get("id") if fixture else None,
                "answer": answer,
                "provider": feedback.get("provider"),
                "assessment": feedback.get("assessment"),
            })
        report = interviewer.report()
    return {
        "candidate": candidate.candidate_id,
        "mode": mode,
        "start_summary": brief["summary"],
        "turns": turns,
        "report": report,
        "fixture_misses": [turn["turn"] for turn in turns if turn["fixture_id"] is None],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--mode", choices=("copilot", "ai_only"), default="ai_only")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, default=Path(__file__).with_name("answer_fixtures.json"))
    args = parser.parse_args()
    result = run(args.candidate, args.mode, args.fixtures)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps({"out": str(args.out), "turns": len(result["turns"]),
                      "fixture_misses": result["fixture_misses"],
                      "provider_usage": result["report"].get("provider_usage", {})}, indent=2))
    return 1 if result["fixture_misses"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
