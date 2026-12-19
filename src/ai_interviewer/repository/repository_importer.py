"""Safely import competition Git bundles into isolated workspaces."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from shutil import rmtree

from ai_interviewer.preparation.competition_input import CandidateInput


class RepositoryImportError(RuntimeError):
    """Raised when a candidate repository cannot be safely imported."""


@dataclass(frozen=True)
class ImportedRepository:
    candidate_id: str
    name: str
    repository_path: Path
    bundle_path: Path
    main_commit: str


_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _validate_name(value: str, field: str) -> None:
    if not isinstance(value, str) or not _SAFE_NAME.fullmatch(value):
        raise RepositoryImportError(
            f"Unsafe {field}: expected 1-128 letters, numbers, dots, "
            "underscores or hyphens, beginning with a letter or number."
        )


def _run_git(
    arguments: list[str],
    *,
    environment: dict[str, str],
    timeout: int = 60,
) -> str:
    try:
        result = subprocess.run(
            ["git", *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
            env=environment,
        )
    except subprocess.TimeoutExpired as exc:
        raise RepositoryImportError(
            f"Git operation timed out: {' '.join(arguments[:3])}"
        ) from exc
    except OSError as exc:
        raise RepositoryImportError("Could not execute Git.") from exc

    if result.returncode != 0:
        detail = result.stderr.strip()[-2000:]
        raise RepositoryImportError(
            f"Git operation failed ({result.returncode}): {detail}"
        )

    return result.stdout.strip()


def import_repositories(
    candidate: CandidateInput,
    workspace_root: str | Path,
    *,
    timeout: int = 120,
) -> tuple[ImportedRepository, ...]:
    """Import every candidate bundle under workspace_root/candidate_id.

    Existing candidate workspaces are never overwritten. Candidate code is
    checked out as data; no build, test, or application command is executed.
    """
    _validate_name(candidate.candidate_id, "candidate ID")

    try:
        root = Path(workspace_root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise RepositoryImportError("Workspace root must be a directory.")

        candidate_workspace = root / candidate.candidate_id
        if candidate_workspace.exists():
            raise RepositoryImportError(
                f"Candidate workspace already exists: {candidate_workspace}"
            )

        candidate_workspace.mkdir()
    except RepositoryImportError:
        raise
    except OSError as exc:
        raise RepositoryImportError("Could not create candidate workspace.") from exc

    imported: list[ImportedRepository] = []

    try:
        with tempfile.TemporaryDirectory(prefix="ai-interviewer-git-") as config_dir:
            config_path = Path(config_dir) / "empty.gitconfig"
            config_path.write_text("", encoding="utf-8")
            hooks_path = Path(config_dir) / "disabled-hooks"
            hooks_path.mkdir()

            environment = os.environ.copy()
            environment.update(
                {
                    "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": str(config_path),
                    "GIT_TERMINAL_PROMPT": "0",
                    "GIT_LFS_SKIP_SMUDGE": "1",
                    "GIT_ATTR_NOSYSTEM": "1",
                }
            )

            for repository in candidate.repositories:
                _validate_name(repository.name, "repository name")

                destination = candidate_workspace / repository.name
                if destination.exists():
                    raise RepositoryImportError(
                        f"Repository destination already exists: {destination}"
                    )

                destination.mkdir()

                try:
                    _run_git(
                        ["init", "--quiet", str(destination)],
                        environment=environment,
                        timeout=timeout,
                    )

                    _run_git(
                        [
                            "-C", str(destination),
                            "fetch", "--no-tags", str(repository.bundle_path),
                            "refs/heads/main:refs/heads/main",
                        ],
                        environment=environment,
                        timeout=timeout,
                    )

                    _run_git(
                        [
                            "-C", str(destination),
                            "-c", f"core.hooksPath={hooks_path}",
                            "-c", "core.autocrlf=false",
                            "checkout", "--quiet", "--force", "--detach",
                            "refs/heads/main",
                        ],
                        environment=environment,
                        timeout=timeout,
                    )

                    commit = _run_git(
                        [
                            "-C", str(destination),
                            "rev-parse", "--verify", "HEAD",
                        ],
                        environment=environment,
                        timeout=timeout,
                    )

                    imported.append(
                        ImportedRepository(
                            candidate_id=candidate.candidate_id,
                            name=repository.name,
                            repository_path=destination.resolve(),
                            bundle_path=repository.bundle_path,
                            main_commit=commit,
                        )
                    )
                except Exception:
                    raise

        return tuple(imported)

    except Exception as exc:
        # Do not leave a partially imported candidate workspace behind.
        rmtree(candidate_workspace, ignore_errors=True)
        if isinstance(exc, RepositoryImportError):
            raise
        raise RepositoryImportError(
            f"Failed to import repositories for {candidate.candidate_id}."
        ) from exc



