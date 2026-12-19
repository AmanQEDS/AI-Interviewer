import json
from pathlib import Path

import pytest

from ai_interviewer.preparation import competition_input
from ai_interviewer.preparation.competition_input import (
    CandidateInputError,
    load_candidate,
)


@pytest.fixture
def candidate_dir(tmp_path, monkeypatch):
    root = tmp_path / "candidate"
    root.mkdir()

    (root / "resume.pdf").write_bytes(b"%PDF-test")
    (root / "resume.txt").write_text("Python developer", encoding="utf-8")
    (root / "job.md").write_text("Python and SQL role", encoding="utf-8")

    (root / "repo.bundle").write_bytes(b"test bundle")
    (root / "build.log").write_text("Build successful", encoding="utf-8")
    (root / "run.txt").write_text("Tests passed", encoding="utf-8")

    manifest = {
        "id": "candidate_test",
        "resume": {"pdf": "resume.pdf", "text": "resume.txt"},
        "job_description": "job.md",
        "repos": [
            {
                "name": "sample",
                "url": "https://example.invalid/sample",
                "bundle": "repo.bundle",
            }
        ],
        "build_results": [
            {
                "repo": "sample",
                "status": "success",
                "environment": "Python",
                "build_command": "compile",
                "build_exit_code": 0,
                "build_log": "build.log",
                "run_command": "test",
                "run_exit_code": 0,
                "run_output": "run.txt",
            }
        ],
    }

    (root / "candidate.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    # These tests exercise manifest loading, not Git's bundle implementation.
    monkeypatch.setattr(
        competition_input, "_validate_main_bundle", lambda *args: None
    )

    return root, manifest


def test_loads_valid_candidate(candidate_dir):
    root, _ = candidate_dir

    candidate = load_candidate(root)

    assert candidate.candidate_id == "candidate_test"
    assert candidate.resume_text == "Python developer"
    assert candidate.job_description == "Python and SQL role"
    assert [repo.name for repo in candidate.repositories] == ["sample"]

    result = candidate.build_results[0]
    assert result.build_exit_code == 0
    assert result.run_exit_code == 0
    assert result.build_log == "Build successful"
    assert result.run_output == "Tests passed"


def test_rejects_resume_path_traversal(candidate_dir):
    root, manifest = candidate_dir
    outside = root.parent / "outside.txt"
    outside.write_text("must not be read", encoding="utf-8")

    manifest["resume"]["text"] = "../outside.txt"
    (root / "candidate.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(CandidateInputError, match="outside the candidate directory"):
        load_candidate(root)


def test_rejects_duplicate_repository_names(candidate_dir):
    root, manifest = candidate_dir
    manifest["repos"].append(dict(manifest["repos"][0]))
    (root / "candidate.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(CandidateInputError, match="Duplicate repository"):
        load_candidate(root)


def test_rejects_build_result_for_unknown_repository(candidate_dir):
    root, manifest = candidate_dir
    manifest["build_results"][0]["repo"] = "unknown"
    (root / "candidate.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(CandidateInputError, match="unknown repository"):
        load_candidate(root)

