import subprocess
from pathlib import Path

import pytest

from ai_interviewer.preparation.competition_input import (
    CandidateInput,
    RepositoryInput,
)
from ai_interviewer.repository.repository_importer import (
    RepositoryImportError,
    import_repositories,
)


def run_git(*args, cwd=None):
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def create_bundle(tmp_path: Path, name: str):
    source = tmp_path / f"source-{name}"
    source.mkdir()

    run_git("init", "-b", "main", str(source))
    run_git("config", "user.name", "Test Author", cwd=source)
    run_git("config", "user.email", "test@example.com", cwd=source)

    (source / "main.py").write_text("print('version 1')\n", encoding="utf-8")
    run_git("add", ".", cwd=source)
    run_git("commit", "-m", "first commit", cwd=source)

    (source / "main.py").write_text("print('version 2')\n", encoding="utf-8")
    run_git("commit", "-am", "second commit", cwd=source)

    expected_commit = run_git("rev-parse", "HEAD", cwd=source)
    bundle = tmp_path / f"{name}.bundle"
    run_git("bundle", "create", str(bundle), "--all", cwd=source)

    return bundle, expected_commit


def make_candidate(tmp_path, repositories):
    return CandidateInput(
        candidate_id="candidate_test",
        root=tmp_path,
        resume_pdf_path=tmp_path / "resume.pdf",
        resume_text_path=tmp_path / "resume.txt",
        resume_text="Test candidate",
        job_description_path=tmp_path / "job.md",
        job_description="Test role",
        repositories=tuple(repositories),
        build_results=(),
    )


def test_imports_bundle_and_preserves_source_and_history(tmp_path):
    bundle, expected_commit = create_bundle(tmp_path, "sample")
    candidate = make_candidate(
        tmp_path,
        [RepositoryInput("sample", "", bundle)],
    )

    imported = import_repositories(candidate, tmp_path / "workspace")

    assert len(imported) == 1
    repository = imported[0]

    assert repository.main_commit == expected_commit
    assert (repository.repository_path / "main.py").read_text(
        encoding="utf-8"
    ) == "print('version 2')\n"

    assert run_git(
        "rev-list", "--count", "HEAD", cwd=repository.repository_path
    ) == "2"

    assert run_git(
        "rev-parse", "HEAD", cwd=repository.repository_path
    ) == expected_commit


def test_imports_multiple_repositories_separately(tmp_path):
    first_bundle, _ = create_bundle(tmp_path, "first")
    second_bundle, _ = create_bundle(tmp_path, "second")

    candidate = make_candidate(
        tmp_path,
        [
            RepositoryInput("first", "", first_bundle),
            RepositoryInput("second", "", second_bundle),
        ],
    )

    imported = import_repositories(candidate, tmp_path / "workspace")

    assert [item.name for item in imported] == ["first", "second"]
    assert imported[0].repository_path != imported[1].repository_path
    assert (imported[0].repository_path / "main.py").is_file()
    assert (imported[1].repository_path / "main.py").is_file()


def test_rejects_existing_candidate_workspace(tmp_path):
    bundle, _ = create_bundle(tmp_path, "sample")
    candidate = make_candidate(
        tmp_path,
        [RepositoryInput("sample", "", bundle)],
    )

    workspace = tmp_path / "workspace" / "candidate_test"
    workspace.mkdir(parents=True)
    marker = workspace / "keep.txt"
    marker.write_text("preserve existing data", encoding="utf-8")

    with pytest.raises(RepositoryImportError, match="already exists"):
        import_repositories(candidate, tmp_path / "workspace")

    assert marker.read_text(encoding="utf-8") == "preserve existing data"


def test_rejects_unsafe_repository_name_and_cleans_workspace(tmp_path):
    bundle, _ = create_bundle(tmp_path, "sample")
    candidate = make_candidate(
        tmp_path,
        [RepositoryInput("../escape", "", bundle)],
    )

    workspace_root = tmp_path / "workspace"

    with pytest.raises(RepositoryImportError, match="Unsafe repository name"):
        import_repositories(candidate, workspace_root)

    assert not (workspace_root / "candidate_test").exists()
    assert not (tmp_path / "escape").exists()
