"""Safe loader for competition candidate inputs.

This module reads candidate metadata and evidence artifacts. It never executes
candidate code or modifies the supplied candidate directory.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class CandidateInputError(ValueError):
    """Raised when competition candidate inputs are invalid or unsafe."""


@dataclass(frozen=True)
class RepositoryInput:
    name: str
    url: str
    bundle_path: Path


@dataclass(frozen=True)
class BuildResultInput:
    repo: str
    status: str
    environment: str
    build_command: str
    build_exit_code: int | None
    build_log_path: Path
    build_log: str
    run_command: str | None
    run_exit_code: int | None
    run_output_path: Path | None
    run_output: str | None


@dataclass(frozen=True)
class CandidateInput:
    candidate_id: str
    root: Path
    resume_pdf_path: Path
    resume_text_path: Path
    resume_text: str
    job_description_path: Path
    job_description: str
    repositories: tuple[RepositoryInput, ...]
    build_results: tuple[BuildResultInput, ...]


def _resolve_file(root: Path, relative_path: Any, field: str) -> Path:
    """Resolve a required file and reject absolute paths and directory escapes."""
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise CandidateInputError(f"{field} must be a non-empty relative path.")

    supplied = Path(relative_path)
    if supplied.is_absolute() or supplied.drive:
        raise CandidateInputError(f"{field} must be relative to the candidate directory.")

    try:
        resolved = (root / supplied).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise CandidateInputError(f"{field} does not resolve to an existing file.") from exc

    if not resolved.is_relative_to(root):
        raise CandidateInputError(f"{field} resolves outside the candidate directory.")

    if not resolved.is_file():
        raise CandidateInputError(f"{field} must point to a file.")

    return resolved


def _read_text(path: Path, field: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise CandidateInputError(f"Could not read {field}: {path.name}") from exc


def _optional_exit_code(value: Any, field: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise CandidateInputError(f"{field} must be an integer or null.")
    return value


def _validate_main_bundle(bundle_path: Path, repo_name: str) -> None:
    """Require a readable Git bundle containing refs/heads/main."""
    try:
        result = subprocess.run(
            ["git", "bundle", "list-heads", str(bundle_path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CandidateInputError(
            f"Could not inspect Git bundle for repository '{repo_name}'."
        ) from exc

    if result.returncode != 0:
        raise CandidateInputError(
            f"Invalid Git bundle for repository '{repo_name}': "
            f"{result.stderr.strip()}"
        )

    refs = {
        line.split()[-1]
        for line in result.stdout.splitlines()
        if len(line.split()) >= 2
    }
    if "refs/heads/main" not in refs:
        raise CandidateInputError(
            f"Repository '{repo_name}' bundle does not contain refs/heads/main."
        )


def load_candidate(candidate_directory: str | Path) -> CandidateInput:
    """Load and validate one candidate directory from the competition dataset."""
    try:
        root = Path(candidate_directory).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise CandidateInputError("Candidate directory does not exist.") from exc

    if not root.is_dir():
        raise CandidateInputError("Candidate path must be a directory.")

    manifest_path = _resolve_file(root, "candidate.json", "manifest")
    try:
        manifest = json.loads(_read_text(manifest_path, "candidate manifest"))
    except json.JSONDecodeError as exc:
        raise CandidateInputError("Candidate manifest contains invalid JSON.") from exc

    if not isinstance(manifest, dict):
        raise CandidateInputError("Candidate manifest must be a JSON object.")

    candidate_id = manifest.get("id")
    if not isinstance(candidate_id, str) or not candidate_id.strip():
        raise CandidateInputError("Manifest field 'id' must be a non-empty string.")

    resume = manifest.get("resume")
    if not isinstance(resume, dict):
        raise CandidateInputError("Manifest field 'resume' must be an object.")

    resume_pdf = _resolve_file(root, resume.get("pdf"), "resume.pdf")
    resume_text_path = _resolve_file(root, resume.get("text"), "resume.text")
    resume_text = _read_text(resume_text_path, "resume text")

    jd_path = _resolve_file(root, manifest.get("job_description"), "job_description")
    job_description = _read_text(jd_path, "job description")

    raw_repositories = manifest.get("repos")
    if not isinstance(raw_repositories, list):
        raise CandidateInputError("Manifest field 'repos' must be a list.")

    repositories: list[RepositoryInput] = []
    repository_names: set[str] = set()

    for index, item in enumerate(raw_repositories):
        field = f"repos[{index}]"
        if not isinstance(item, dict):
            raise CandidateInputError(f"{field} must be an object.")

        name = item.get("name")
        url = item.get("url", "")
        if not isinstance(name, str) or not name.strip():
            raise CandidateInputError(f"{field}.name must be a non-empty string.")
        if name in repository_names:
            raise CandidateInputError(f"Duplicate repository name: {name}")
        if not isinstance(url, str):
            raise CandidateInputError(f"{field}.url must be a string.")

        bundle_path = _resolve_file(root, item.get("bundle"), f"{field}.bundle")
        _validate_main_bundle(bundle_path, name)

        repository_names.add(name)
        repositories.append(RepositoryInput(name, url, bundle_path))

    raw_build_results = manifest.get("build_results", [])
    if not isinstance(raw_build_results, list):
        raise CandidateInputError("Manifest field 'build_results' must be a list.")

    build_results: list[BuildResultInput] = []
    seen_build_repositories: set[str] = set()

    for index, item in enumerate(raw_build_results):
        field = f"build_results[{index}]"
        if not isinstance(item, dict):
            raise CandidateInputError(f"{field} must be an object.")

        repo = item.get("repo")
        if repo not in repository_names:
            raise CandidateInputError(f"{field}.repo references an unknown repository.")
        if repo in seen_build_repositories:
            raise CandidateInputError(f"Duplicate build result for repository: {repo}")

        status = item.get("status")
        if status not in {"success", "failure", "unknown"}:
            raise CandidateInputError(f"{field}.status is invalid.")

        environment = item.get("environment", "")
        build_command = item.get("build_command", "")
        run_command = item.get("run_command")
        run_output_value = item.get("run_output")

        if not isinstance(environment, str):
            raise CandidateInputError(f"{field}.environment must be a string.")
        if not isinstance(build_command, str):
            raise CandidateInputError(f"{field}.build_command must be a string.")
        if run_command is not None and not isinstance(run_command, str):
            raise CandidateInputError(f"{field}.run_command must be a string or null.")

        run_exit_code = _optional_exit_code(
            item.get("run_exit_code"), f"{field}.run_exit_code"
        )

        if run_command is None:
            if run_output_value is not None or run_exit_code is not None:
                raise CandidateInputError(
                    f"{field}: run output and exit code must be null when run was not attempted."
                )
            run_output_path = None
            run_output = None
        else:
            if not isinstance(run_output_value, str):
                raise CandidateInputError(
                    f"{field}.run_output must be a path when run_command is provided."
                )
            run_output_path = _resolve_file(
                root, run_output_value, f"{field}.run_output"
            )
            run_output = _read_text(run_output_path, f"{field} run output")

        build_log_path = _resolve_file(
            root, item.get("build_log"), f"{field}.build_log"
        )

        build_results.append(
            BuildResultInput(
                repo=repo,
                status=status,
                environment=environment,
                build_command=build_command,
                build_exit_code=_optional_exit_code(
                    item.get("build_exit_code"), f"{field}.build_exit_code"
                ),
                build_log_path=build_log_path,
                build_log=_read_text(build_log_path, f"{field} build log"),
                run_command=run_command,
                run_exit_code=run_exit_code,
                run_output_path=run_output_path,
                run_output=run_output,
            )
        )
        seen_build_repositories.add(repo)

    return CandidateInput(
        candidate_id=candidate_id,
        root=root,
        resume_pdf_path=resume_pdf,
        resume_text_path=resume_text_path,
        resume_text=resume_text,
        job_description_path=jd_path,
        job_description=job_description,
        repositories=tuple(repositories),
        build_results=tuple(build_results),
    )


