import subprocess

import pytest

from ai_interviewer.evidence_layer.evidence import (
    is_valid_evidence_type,
    is_valid_code_evidence,
    verify_code_location,
    is_valid_commit_evidence,
    verify_commit_exists,
)


def test_evidence_validator_is_cached():
    from ai_interviewer.evidence_layer.evidence import _get_evidence_validator

    first = _get_evidence_validator()
    second = _get_evidence_validator()

    assert first is second


def test_valid_evidence_type():
    assert is_valid_evidence_type("code")
    assert is_valid_evidence_type("commit")
    assert is_valid_evidence_type("answer")


def test_invalid_evidence_type():
    assert not is_valid_evidence_type("image")
    assert not is_valid_evidence_type("unknown")
    assert not is_valid_evidence_type(None)
    assert not is_valid_evidence_type([])
    assert not is_valid_evidence_type({})
    assert not is_valid_evidence_type(123)


def test_valid_code_evidence():
    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "src/main.py",
        "start_line": 10,
        "end_line": 20,
    }
    assert is_valid_code_evidence(evidence)


def test_code_evidence_missing_field():
    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "src/main.py",
        "start_line": 10,
    }
    assert not is_valid_code_evidence(evidence)


def test_code_evidence_invalid_line_numbers():
    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "src/main.py",
        "start_line": 20,
        "end_line": 10,
    }
    assert not is_valid_code_evidence(evidence)


def test_code_evidence_invalid_type():
    evidence = {
        "type": "commit",
        "repo": "project-a",
        "path": "src/main.py",
        "start_line": 10,
        "end_line": 20,
    }
    assert not is_valid_code_evidence(evidence)


def test_verify_valid_code_location(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "main.py").write_text(
        "line 1\nline 2\nline 3\n",
        encoding="utf-8",
    )
    git_commit(repo, "Add main.py")

    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "main.py",
        "start_line": 1,
        "end_line": 3,
    }

    assert verify_code_location(str(repo), evidence)
def test_verify_missing_file(tmp_path):
    repo = tmp_path / "project-a"
    repo.mkdir()

    evidence = {
        "type": "code", "repo": "project-a", "path": "missing.py",
        "start_line": 1, "end_line": 2,
    }

    assert not verify_code_location(str(repo), evidence)


def test_verify_line_number_out_of_range(tmp_path):
    repo = tmp_path / "project-a"
    repo.mkdir()
    (repo / "main.py").write_text("line 1\nline 2\n", encoding="utf-8")

    evidence = {
        "type": "code", "repo": "project-a", "path": "main.py",
        "start_line": 1, "end_line": 5,
    }

    assert not verify_code_location(str(repo), evidence)


def test_verify_path_traversal(tmp_path):
    repo = tmp_path / "project-a"
    repo.mkdir()

    evidence = {
        "type": "code", "repo": "project-a", "path": "../secret.txt",
        "start_line": 1, "end_line": 1,
    }

    assert not verify_code_location(str(repo), evidence)


def test_valid_commit_evidence():
    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": "a1b2c3d",
    }
    assert is_valid_commit_evidence(evidence)


def test_invalid_commit_hash():
    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": "xyz123!",
    }
    assert not is_valid_commit_evidence(evidence)


def test_verify_existing_commit(tmp_path):
    repo = tmp_path / "project-a"
    repo.mkdir()

    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.name", "Test User"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "test@example.com"],
        check=True,
    )

    source = repo / "main.py"
    source.write_text("print('Hello')\n", encoding="utf-8")

    subprocess.run(["git", "-C", str(repo), "add", "main.py"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", "Initial commit"],
        check=True,
        capture_output=True,
    )

    commit_hash = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": commit_hash,
    }

    assert verify_commit_exists(str(repo), evidence)


def test_verify_missing_commit(tmp_path):
    repo = tmp_path / "project-a"
    repo.mkdir()

    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)

    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": "a1b2c3d",
    }

    assert not verify_commit_exists(str(repo), evidence)

from ai_interviewer.evidence_layer.evidence import validate_evidence_schema


def test_schema_valid_code_evidence():
    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "src/main.py",
        "start_line": 10,
        "end_line": 20,
    }
    assert validate_evidence_schema(evidence)


def test_schema_valid_commit_evidence():
    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": "a1b2c3d",
    }
    assert validate_evidence_schema(evidence)


def test_schema_valid_build_evidence():
    evidence = {
        "type": "build",
        "repo": "project-a",
    }
    assert validate_evidence_schema(evidence)


def test_schema_valid_answer_evidence():
    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "I implemented the database recovery mechanism.",
    }
    assert validate_evidence_schema(evidence)


def test_schema_valid_resume_evidence():
    evidence = {
        "type": "resume",
        "quote": "Developed a Python-based trading system.",
    }
    assert validate_evidence_schema(evidence)


def test_schema_valid_job_description_evidence():
    evidence = {
        "type": "job_description",
        "quote": "Experience with Python and SQL.",
    }
    assert validate_evidence_schema(evidence)


def test_schema_rejects_missing_required_field():
    evidence = {
        "type": "commit",
        "repo": "project-a",
    }
    assert not validate_evidence_schema(evidence)


def test_schema_rejects_unsupported_type():
    evidence = {
        "type": "image",
    }
    assert not validate_evidence_schema(evidence)


def test_schema_rejects_whitespace_only_quote():
    evidence = {
        "type": "resume",
        "quote": "   ",
    }
    assert not validate_evidence_schema(evidence)

from ai_interviewer.evidence_layer.evidence import verify_build_evidence


def create_build_result(repo, log_path, run_path, status="success"):
    if status == "success":
        return {
            "repo": repo,
            "status": "success",
            "environment": "Python 3.11",
            "build_command": "python -m compileall .",
            "build_exit_code": 0,
            "build_log_path": str(log_path),
            "run_command": "python main.py",
            "run_exit_code": 0,
            "run_output_path": str(run_path),
        }

    return {
        "repo": repo,
        "status": "failure",
        "environment": "Python 3.11",
        "build_command": "python -m compileall .",
        "build_exit_code": 1,
        "build_log_path": str(log_path),
        "run_command": None,
        "run_exit_code": None,
        "run_output_path": None,
    }


def test_verify_build_status_without_quote(tmp_path):
    evidence = {"type": "build", "repo": "project-a"}

    result = create_build_result(
        "project-a", tmp_path / "build.log", tmp_path / "run.txt"
    )

    assert verify_build_evidence(evidence, [result], str(tmp_path))


def test_reject_build_quote_with_missing_data_root(tmp_path):
    log = tmp_path / "build.log"
    log.write_text("Build completed successfully", encoding="utf-8")

    run = tmp_path / "run.txt"
    run.write_text("Application started", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Build completed successfully",
    }

    result = create_build_result("project-a", log, run)

    assert verify_build_evidence(evidence, [result], None) is False


def test_verify_build_quote_in_log(tmp_path):
    log = tmp_path / "build.log"
    log.write_text("Build completed successfully\n", encoding="utf-8")

    run = tmp_path / "run.txt"
    run.write_text("Application started\n", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Build completed successfully",
    }

    result = create_build_result("project-a", log, run)

    assert verify_build_evidence(evidence, [result], str(tmp_path))


def test_reject_build_quote_not_found(tmp_path):
    log = tmp_path / "build.log"
    log.write_text("Build completed successfully\n", encoding="utf-8")

    run = tmp_path / "run.txt"
    run.write_text("Application started\n", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Compilation failed",
    }

    result = create_build_result("project-a", log, run)

    assert not verify_build_evidence(evidence, [result], str(tmp_path))


def test_build_quote_found_after_outside_artifact(tmp_path):
    data_root = tmp_path / "data"
    data_root.mkdir()

    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    outside_log = outside_dir / "build.log"
    outside_log.write_text("Target quote\n", encoding="utf-8")

    run = data_root / "run.txt"
    run.write_text("Target quote\n", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Target quote",
    }

    result = create_build_result("project-a", outside_log, run)

    assert verify_build_evidence(evidence, [result], str(data_root))


def test_build_quote_found_after_missing_artifact(tmp_path):
    data_root = tmp_path / "data"
    data_root.mkdir()

    missing_log = data_root / "missing-build.log"

    run = data_root / "run.txt"
    run.write_text("Target quote\n", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Target quote",
    }

    result = create_build_result("project-a", missing_log, run)

    assert verify_build_evidence(evidence, [result], str(data_root))


def test_reject_build_quote_when_all_artifacts_are_invalid(tmp_path):
    data_root = tmp_path / "data"
    data_root.mkdir()

    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()

    outside_log = outside_dir / "build.log"
    outside_log.write_text("Target quote\n", encoding="utf-8")

    missing_run = data_root / "missing-run.txt"

    evidence = {
        "type": "build",
        "repo": "project-a",
        "quote": "Target quote",
    }

    result = create_build_result("project-a", outside_log, missing_run)

    assert not verify_build_evidence(evidence, [result], str(data_root))


def test_reject_missing_build_result(tmp_path):
    evidence = {"type": "build", "repo": "unknown-project"}

    assert not verify_build_evidence(evidence, [], str(tmp_path))


def test_reject_duplicate_build_results(tmp_path):
    evidence = {"type": "build", "repo": "project-a"}

    result = create_build_result(
        "project-a", tmp_path / "build.log", tmp_path / "run.txt"
    )

    assert not verify_build_evidence(
        evidence, [result, result], str(tmp_path)
    )


def test_reject_inconsistent_build_status(tmp_path):
    evidence = {"type": "build", "repo": "project-a"}

    result = create_build_result(
        "project-a", tmp_path / "build.log", tmp_path / "run.txt"
    )

    result["status"] = "failure"

    assert not verify_build_evidence(evidence, [result], str(tmp_path))


def test_accept_failed_build_without_run_fields(tmp_path):
    log = tmp_path / "build.log"
    log.write_text("Compilation failed\n", encoding="utf-8")

    evidence = {"type": "build", "repo": "project-a"}

    result = create_build_result(
        "project-a", log, None, status="failure"
    )

    assert verify_build_evidence(evidence, [result], str(tmp_path))


def test_verify_valid_answer_evidence():
    from ai_interviewer.evidence_layer.evidence import verify_answer_evidence

    answers = {1: "I implemented JWT authentication with refresh tokens."}
    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "JWT authentication with refresh tokens."
    }

    assert verify_answer_evidence(evidence, answers) is True


def test_verify_answer_quote_not_found():
    from ai_interviewer.evidence_layer.evidence import verify_answer_evidence

    answers = {1: "I implemented password-based authentication."}
    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "JWT authentication"
    }

    assert verify_answer_evidence(evidence, answers) is False


def test_verify_answer_missing_turn():
    from ai_interviewer.evidence_layer.evidence import verify_answer_evidence

    answers = {1: "I implemented authentication."}
    evidence = {
        "type": "answer",
        "turn": 2,
        "quote": "I implemented authentication."
    }

    assert verify_answer_evidence(evidence, answers) is False


def test_verify_answer_whitespace_difference():
    from ai_interviewer.evidence_layer.evidence import verify_answer_evidence

    answers = {1: "I implemented JWT authentication with refresh tokens."}
    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "JWT   authentication with\nrefresh tokens."
    }

    assert verify_answer_evidence(evidence, answers) is True


def test_verify_answer_invalid_type():
    from ai_interviewer.evidence_layer.evidence import verify_answer_evidence

    answers = {1: "I implemented authentication."}
    evidence = {
        "type": "code",
        "turn": 1,
        "quote": "I implemented authentication."
    }

    assert verify_answer_evidence(evidence, answers) is False



def test_verify_resume_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence import verify_resume_evidence

    resume = tmp_path / "resume.txt"
    resume.write_text(
        "Built a Python-based data pipeline.",
        encoding="utf-8"
    )

    evidence = {
        "type": "resume",
        "quote": "Python-based data pipeline."
    }

    assert verify_resume_evidence(evidence, str(resume), str(tmp_path)) is True


def test_verify_resume_quote_not_found(tmp_path):
    from ai_interviewer.evidence_layer.evidence import verify_resume_evidence

    resume = tmp_path / "resume.txt"
    resume.write_text("Built a Java application.", encoding="utf-8")

    evidence = {
        "type": "resume",
        "quote": "Python-based data pipeline."
    }

    assert verify_resume_evidence(evidence, str(resume), str(tmp_path)) is False


def test_verify_job_description_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence import verify_job_description_evidence

    job_description = tmp_path / "job.md"
    job_description.write_text(
        "Experience with SQL and relational databases.",
        encoding="utf-8"
    )

    evidence = {
        "type": "job_description",
        "quote": "SQL and relational databases."
    }

    assert verify_job_description_evidence(
        evidence, str(job_description), str(tmp_path)
    ) is True


def test_verify_job_description_quote_not_found(tmp_path):
    from ai_interviewer.evidence_layer.evidence import verify_job_description_evidence

    job_description = tmp_path / "job.md"
    job_description.write_text("Experience with Python.", encoding="utf-8")

    evidence = {
        "type": "job_description",
        "quote": "Experience with SQL."
    }

    assert verify_job_description_evidence(
        evidence, str(job_description), str(tmp_path)
    ) is False


def test_document_evidence_wrong_type(tmp_path):
    from ai_interviewer.evidence_layer.evidence import verify_resume_evidence

    resume = tmp_path / "resume.txt"
    resume.write_text("Experience with Python.", encoding="utf-8")

    evidence = {
        "type": "job_description",
        "quote": "Experience with Python."
    }

    assert verify_resume_evidence(evidence, str(resume), str(tmp_path)) is False


from ai_interviewer.evidence_layer.evidence_manager import verify_evidence


def test_evidence_manager_rejects_invalid_type():
    assert verify_evidence(
        {"type": "unknown"},
        {}
    ) is False


def test_evidence_manager_rejects_invalid_input():
    assert verify_evidence(None, {}) is False
    assert verify_evidence({"type": "answer"}, None) is False


def test_evidence_manager_rejects_missing_repository_context():
    evidence = {
        "type": "code",
        "repo": "project",
        "path": "main.py",
        "start_line": 1,
        "end_line": 2,
    }

    assert verify_evidence(evidence, {}) is False


def test_evidence_manager_rejects_missing_answer_context():
    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "I implemented authentication."
    }

    assert verify_evidence(evidence, {}) is False


def test_evidence_manager_rejects_missing_resume_context():
    evidence = {
        "type": "resume",
        "quote": "Built a Python application."
    }

    assert verify_evidence(evidence, {}) is False


def test_evidence_manager_rejects_missing_job_description_context():
    evidence = {
        "type": "job_description",
        "quote": "Experience with SQL."
    }

    assert verify_evidence(evidence, {}) is False


import subprocess

def test_manager_routes_code_evidence(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "main.py").write_text(
        "print('hello')\n",
        encoding="utf-8",
    )
    git_commit(repo, "Add main.py")

    evidence = {
        "type": "code",
        "repo": "project",
        "path": "main.py",
        "start_line": 1,
        "end_line": 1,
    }

    context = {"repositories": {"project": str(repo)}}

    assert verify_evidence(evidence, context) is True
def test_manager_routes_commit_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    repo = tmp_path / "repo"
    repo.mkdir()

    subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)

    (repo / "main.py").write_text("print('hello')\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial"], check=True)

    commit = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True
    ).stdout.strip()

    evidence = {"type": "commit", "repo": "project", "commit": commit}
    context = {"repositories": {"project": str(repo)}}

    assert verify_evidence(evidence, context) is True


def test_manager_routes_answer_evidence():
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "JWT authentication",
    }

    context = {
        "answers_by_turn": {1: "I implemented JWT authentication."}
    }

    assert verify_evidence(evidence, context) is True


def test_manager_routes_resume_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    resume = tmp_path / "resume.txt"
    resume.write_text("Built a Python application.", encoding="utf-8")

    evidence = {"type": "resume", "quote": "Python application"}
    context = {"resume_text_path": str(resume), "data_root": str(tmp_path)}

    assert verify_evidence(evidence, context) is True


def test_manager_routes_job_description_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    job = tmp_path / "job.md"
    job.write_text("Experience with SQL databases.", encoding="utf-8")

    evidence = {"type": "job_description", "quote": "SQL databases"}
    context = {"job_description_path": str(job), "data_root": str(tmp_path)}

    assert verify_evidence(evidence, context) is True


def test_manager_routes_build_evidence(tmp_path):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    data_root = tmp_path / "data"
    data_root.mkdir()

    log = data_root / "build.log"
    log.write_text("Build completed successfully.", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project",
        "quote": "Build completed successfully.",
    }

    build_results = [{
        "repo": "project",
        "status": "success",
        "environment": "Python",
        "build_command": "python -m compileall .",
        "build_exit_code": 0,
        "build_log_path": str(log),
        "run_command": "python main.py",
        "run_exit_code": 0,
        "run_output_path": str(log),
    }]

    context = {
        "build_results": build_results,
        "data_root": str(data_root),
    }

    assert verify_evidence(evidence, context) is True



@pytest.mark.parametrize(
    "evidence, context",
    [
        (
            {
                "type": "code",
                "repo": "project",
                "path": "main.py",
                "start_line": 1,
                "end_line": 1,
            },
            {"repositories": []},
        ),
        (
            {
                "type": "commit",
                "repo": "project",
                "commit": "a" * 40,
            },
            {"repositories": {"project": 123}},
        ),
        (
            {
                "type": "answer",
                "turn": 1,
                "quote": "Python",
            },
            {"answers_by_turn": None},
        ),
        (
            {"type": "resume", "quote": "Python"},
            {"resume_text_path": None},
        ),
        (
            {"type": "job_description", "quote": "SQL"},
            {"job_description_path": []},
        ),
        (
            {"type": "build", "repo": "project", "quote": "Success"},
            {"build_results": {}},
        ),
    ],
)
def test_manager_rejects_malformed_context(evidence, context):
    assert verify_evidence(evidence, context) is False


@pytest.mark.parametrize("data_root", [None, "", "   ", [], 123])
def test_manager_rejects_malformed_build_data_root(tmp_path, data_root):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    log = data_dir / "build.log"
    log.write_text("Build completed successfully", encoding="utf-8")

    run = data_dir / "run.txt"
    run.write_text("Application started", encoding="utf-8")

    evidence = {
        "type": "build",
        "repo": "project",
        "quote": "Build completed successfully",
    }

    result = create_build_result("project", log, run)
    context = {
        "build_results": [result],
        "data_root": data_root,
    }

    assert verify_evidence(evidence, context) is False

@pytest.mark.parametrize("repo_value", [[], {}, ["project"]])
def test_manager_rejects_unhashable_repository_identifier(repo_value):
    evidence = {
        "type": "code",
        "repo": repo_value,
        "path": "main.py",
        "start_line": 1,
        "end_line": 1,
    }
    context = {
        "repositories": {"project": "unused"},
    }

    assert verify_evidence(evidence, context) is False

# ------------------------------------------------------------------
# Git helpers for testing evidence against the committed main branch
# ------------------------------------------------------------------

def create_git_repo(tmp_path):
    """Create an isolated Git repository with an explicit main branch."""

    repo = tmp_path / "repo"
    repo.mkdir()

    subprocess.run(
        ["git", "init", "--initial-branch=main", str(repo)],
        check=True,
        capture_output=True,
        text=True,
    )

    subprocess.run(
        ["git", "-C", str(repo), "config", "user.name", "Test User"],
        check=True,
    )

    subprocess.run(
        ["git", "-C", str(repo), "config", "user.email", "test@example.com"],
        check=True,
    )

    return repo


def git_commit(repo, message="Test commit"):
    """Stage all changes, create a commit, and return its full hash."""

    subprocess.run(
        ["git", "-C", str(repo), "add", "-A"],
        check=True,
        capture_output=True,
    )

    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", message],
        check=True,
        capture_output=True,
    )

    result = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )

    return result.stdout.strip()

# ------------------------------------------------------------------
# Regression tests: code evidence must reference committed main
# ------------------------------------------------------------------

def test_code_evidence_accepts_file_committed_on_main(tmp_path):
    repo = create_git_repo(tmp_path)

    source = repo / "main.py"
    source.write_text(
        "def calculate():\n"
        "    return 42\n"
        "print(calculate())\n",
        encoding="utf-8",
    )

    git_commit(repo, "Add main.py")

    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "main.py",
        "start_line": 1,
        "end_line": 3,
    }

    assert verify_code_location(str(repo), evidence) is True


def test_code_evidence_rejects_uncommitted_file(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "README.md").write_text("Project", encoding="utf-8")
    git_commit(repo, "Initial commit")

    # This file exists in the working directory but not in main.
    (repo / "main.py").write_text(
        "print('uncommitted')\n",
        encoding="utf-8",
    )

    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "main.py",
        "start_line": 1,
        "end_line": 1,
    }

    assert verify_code_location(str(repo), evidence) is False


def test_code_evidence_rejects_file_only_on_another_branch(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "README.md").write_text("Project", encoding="utf-8")
    git_commit(repo, "Initial commit")

    subprocess.run(
        ["git", "-C", str(repo), "checkout", "-b", "feature"],
        check=True,
        capture_output=True,
    )

    (repo / "feature.py").write_text(
        "def experimental_feature():\n"
        "    return True\n",
        encoding="utf-8",
    )
    git_commit(repo, "Add feature file")

    evidence = {
        "type": "code",
        "repo": "project-a",
        "path": "feature.py",
        "start_line": 1,
        "end_line": 2,
    }

    assert verify_code_location(str(repo), evidence) is False

# ------------------------------------------------------------------
# Regression tests: commit evidence must be reachable from main
# ------------------------------------------------------------------

def test_commit_evidence_accepts_commit_on_main(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "main.py").write_text(
        "print('initial')\n",
        encoding="utf-8",
    )
    commit_hash = git_commit(repo, "Initial commit")

    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": commit_hash,
    }

    assert verify_commit_exists(str(repo), evidence) is True


def test_commit_evidence_rejects_unreachable_commit(tmp_path):
    repo = create_git_repo(tmp_path)

    (repo / "main.py").write_text(
        "print('initial')\n",
        encoding="utf-8",
    )
    git_commit(repo, "Initial commit")

    subprocess.run(
        ["git", "-C", str(repo), "checkout", "-b", "feature"],
        check=True,
        capture_output=True,
    )

    (repo / "feature.py").write_text(
        "print('feature')\n",
        encoding="utf-8",
    )
    feature_commit = git_commit(repo, "Feature commit")

    evidence = {
        "type": "commit",
        "repo": "project-a",
        "commit": feature_commit,
    }

    assert verify_commit_exists(str(repo), evidence) is False

@pytest.mark.parametrize(
    ("evidence_type", "context_key", "filename", "content", "quote"),
    [
        (
            "resume",
            "resume_text_path",
            "resume.txt",
            "Built a Python application.",
            "Python application",
        ),
        (
            "job_description",
            "job_description_path",
            "job.md",
            "Experience with SQL databases.",
            "SQL databases",
        ),
    ],
)
def test_manager_accepts_document_inside_data_root(
    tmp_path, evidence_type, context_key, filename, content, quote
):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    data_root = tmp_path / "data"
    data_root.mkdir()
    document = data_root / filename
    document.write_text(content, encoding="utf-8")

    evidence = {"type": evidence_type, "quote": quote}
    context = {
        "data_root": str(data_root),
        context_key: str(document),
    }

    assert verify_evidence(evidence, context) is True


@pytest.mark.parametrize(
    ("evidence_type", "context_key", "filename", "content", "quote"),
    [
        (
            "resume",
            "resume_text_path",
            "resume.txt",
            "Built a Python application.",
            "Python application",
        ),
        (
            "job_description",
            "job_description_path",
            "job.md",
            "Experience with SQL databases.",
            "SQL databases",
        ),
    ],
)
def test_manager_rejects_document_outside_data_root(
    tmp_path, evidence_type, context_key, filename, content, quote
):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    data_root = tmp_path / "data"
    data_root.mkdir()

    outside = tmp_path / filename
    outside.write_text(content, encoding="utf-8")

    evidence = {"type": evidence_type, "quote": quote}
    context = {
        "data_root": str(data_root),
        context_key: str(outside),
    }

    assert verify_evidence(evidence, context) is False


@pytest.mark.parametrize(
    ("evidence_type", "context_key", "filename", "content", "quote"),
    [
        (
            "resume",
            "resume_text_path",
            "resume.txt",
            "Built a Python application.",
            "Python application",
        ),
        (
            "job_description",
            "job_description_path",
            "job.md",
            "Experience with SQL databases.",
            "SQL databases",
        ),
    ],
)
def test_manager_rejects_document_symlink_escape(
    tmp_path, evidence_type, context_key, filename, content, quote
):
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    data_root = tmp_path / "data"
    data_root.mkdir()

    outside = tmp_path / filename
    outside.write_text(content, encoding="utf-8")

    link = data_root / filename

    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted in this environment.")

    evidence = {"type": evidence_type, "quote": quote}
    context = {
        "data_root": str(data_root),
        context_key: str(link),
    }

    assert verify_evidence(evidence, context) is False

