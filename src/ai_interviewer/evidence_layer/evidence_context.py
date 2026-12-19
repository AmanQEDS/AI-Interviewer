"""Build verified-evidence context from loaded candidate data."""

from pathlib import Path

from ai_interviewer.preparation.competition_input import CandidateInput
from ai_interviewer.repository.repository_importer import ImportedRepository


def build_evidence_context(
    candidate: CandidateInput,
    imported_repositories: tuple[ImportedRepository, ...],
    *,
    answers_by_turn: dict | None = None,
) -> dict:
    """Convert candidate and imported repository data into evidence context."""

    if not isinstance(candidate, CandidateInput):
        raise TypeError("candidate must be a CandidateInput.")

    if not isinstance(imported_repositories, (tuple, list)):
        raise TypeError("imported_repositories must be a tuple or list.")

    if answers_by_turn is None:
        answers_by_turn = {}

    if not isinstance(answers_by_turn, dict):
        raise TypeError("answers_by_turn must be a dictionary.")

    repositories = {}

    for imported in imported_repositories:
        if not isinstance(imported, ImportedRepository):
            raise TypeError("Every imported repository must be an ImportedRepository.")

        if imported.candidate_id != candidate.candidate_id:
            raise ValueError("Imported repository belongs to a different candidate.")

        if imported.name in repositories:
            raise ValueError(f"Duplicate imported repository: {imported.name}")

        repository_path = Path(imported.repository_path).resolve(strict=True)

        if not repository_path.is_dir():
            raise ValueError(f"Repository path is not a directory: {repository_path}")

        repositories[imported.name] = str(repository_path)

    expected_names = {repository.name for repository in candidate.repositories}

    if set(repositories) != expected_names:
        missing = sorted(expected_names - set(repositories))
        unexpected = sorted(set(repositories) - expected_names)
        raise ValueError(
            f"Imported repository mismatch. Missing={missing}, "
            f"unexpected={unexpected}"
        )

    build_results = []

    for result in candidate.build_results:
        build_results.append({
            "repo": result.repo,
            "status": result.status,
            "environment": result.environment,
            "build_command": result.build_command,
            "build_exit_code": result.build_exit_code,
            "build_log_path": str(result.build_log_path.resolve()),
            "run_command": result.run_command,
            "run_exit_code": result.run_exit_code,
            "run_output_path": (
                str(result.run_output_path.resolve())
                if result.run_output_path is not None
                else None
            ),
        })

    return {
        "repositories": repositories,
        "build_results": build_results,
        "data_root": str(candidate.root.resolve()),
        "resume_text_path": str(candidate.resume_text_path.resolve()),
        "job_description_path": str(candidate.job_description_path.resolve()),
        "answers_by_turn": dict(answers_by_turn),
    }


