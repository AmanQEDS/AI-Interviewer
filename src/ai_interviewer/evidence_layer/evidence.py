import json
from functools import lru_cache
from jsonschema import Draft202012Validator, ValidationError
import re
import subprocess
from pathlib import Path, PurePosixPath


VALID_EVIDENCE_TYPES = {
    "code", "commit", "build", "answer", "resume", "job_description"
}


def is_valid_evidence_type(evidence_type: str) -> bool:
    if not isinstance(evidence_type, str):
        return False

    return evidence_type in VALID_EVIDENCE_TYPES


def is_valid_code_evidence(evidence: dict) -> bool:
    if not isinstance(evidence, dict):
        return False

    required_fields = {"type", "repo", "path", "start_line", "end_line"}

    if not required_fields.issubset(evidence):
        return False

    if evidence["type"] != "code":
        return False

    if not isinstance(evidence["repo"], str) or not evidence["repo"].strip():
        return False

    if not isinstance(evidence["path"], str) or not evidence["path"].strip():
        return False

    start = evidence["start_line"]
    end = evidence["end_line"]

    if type(start) is not int or type(end) is not int:
        return False

    if start < 1 or end < start:
        return False

    return True


def verify_code_location(repo_root: str, evidence: dict) -> bool:
    """Verify code evidence against a regular file committed on main."""

    if not is_valid_code_evidence(evidence):
        return False

    path = evidence["path"]

    try:
        encoded_path = path.encode("utf-8")

        if len(encoded_path) > 4096 or "\0" in path:
            return False

        if path.startswith("/"):
            return False

        segments = path.split("/")

        if any(segment in {"", ".", ".."} for segment in segments):
            return False

        if "\\" in path:
            return False

        root = Path(repo_root).resolve(strict=True)

        if not root.is_dir():
            return False

        listed = subprocess.run(
            [
                "git", "-C", str(root),
                "--literal-pathspecs",
                "ls-tree", "-z", "main", "--", path,
            ],
            capture_output=True,
            timeout=5,
        )

        if listed.returncode != 0:
            return False

        entries = [
            entry for entry in listed.stdout.split(b"\0") if entry
        ]

        expected_path = path.encode("utf-8")
        matching_entry = None

        for entry in entries:
            metadata, separator, entry_path = entry.partition(b"\t")

            if separator and entry_path == expected_path:
                matching_entry = metadata.split(b" ")

        if matching_entry is None or len(matching_entry) < 2:
            return False

        file_mode = matching_entry[0]

        if file_mode not in {b"100644", b"100755"}:
            return False

        blob = subprocess.run(
            [
                "git", "-C", str(root),
                "cat-file", "blob", "main:" + path,
            ],
            capture_output=True,
            timeout=5,
        )

        if blob.returncode != 0:
            return False

        lines = blob.stdout.split(b"\n")

        if lines and lines[-1] == b"":
            lines.pop()

        total_lines = len(lines)

        return (
            evidence["start_line"] <= total_lines
            and evidence["end_line"] <= total_lines
        )

    except (
        OSError,
        ValueError,
        RuntimeError,
        UnicodeError,
        subprocess.TimeoutExpired,
    ):
        return False


def is_valid_commit_evidence(evidence: dict) -> bool:
    """Validate the structure and format of commit evidence."""

    if not isinstance(evidence, dict):
        return False

    required_fields = {"type", "repo", "commit"}

    if not required_fields.issubset(evidence):
        return False

    if evidence["type"] != "commit":
        return False

    if not isinstance(evidence["repo"], str) or not evidence["repo"].strip():
        return False

    commit = evidence["commit"]

    if not isinstance(commit, str):
        return False

    return re.fullmatch(r"[0-9a-f]{7,40}", commit) is not None


def verify_commit_exists(repo_root: str, evidence: dict) -> bool:
    """Verify that a commit exists and is reachable from main."""

    if not is_valid_commit_evidence(evidence):
        return False

    try:
        root = Path(repo_root).resolve(strict=True)

        if not root.is_dir():
            return False

        commit = evidence["commit"]

        found = subprocess.run(
            [
                "git", "-C", str(root),
                "rev-parse", "--verify", "--quiet",
                commit + "^{commit}",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )

        full_commit = found.stdout.strip()

        if found.returncode != 0 or not full_commit:
            return False

        reachable = subprocess.run(
            [
                "git", "-C", str(root),
                "merge-base", "--is-ancestor",
                full_commit, "main",
            ],
            capture_output=True,
            timeout=5,
        )

        return reachable.returncode == 0

    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.TimeoutExpired,
    ):
        return False


@lru_cache(maxsize=1)
def _load_evidence_schema():
    """Load the official competition evidence schema once."""

    schema_relative_path = Path(
        "vendor", "starter-kit", "schemas", "evidence.schema.json"
    )
    schema_path = next(
        (
            parent / schema_relative_path
            for parent in Path(__file__).resolve().parents
            if (parent / schema_relative_path).is_file()
        ),
        None,
    )
    if schema_path is None:
        raise FileNotFoundError(
            "Could not locate vendor/starter-kit/schemas/evidence.schema.json "
            "in the project or its parent directories."
        )

    with schema_path.open("r", encoding="utf-8") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def _get_evidence_validator():
    """Create and cache the official evidence schema validator."""

    return Draft202012Validator(_load_evidence_schema())


def validate_evidence_schema(evidence: dict) -> bool:
    """Validate one evidence object against the official schema."""

    try:
        _get_evidence_validator().validate([evidence])
        return True
    except ValidationError:
        return False

def verify_build_evidence(
    evidence: dict,
    build_results: list,
    data_root: str,
) -> bool:
    """Verify build evidence against the official build results."""

    if not validate_evidence_schema(evidence):
        return False

    if evidence["type"] != "build" or not isinstance(build_results, list):
        return False

    # Find exactly one build result for the referenced repository.
    matches = [
        result for result in build_results
        if isinstance(result, dict)
        and result.get("repo") == evidence["repo"]
    ]

    if len(matches) != 1:
        return False

    result = matches[0]

    required_fields = {
        "repo", "status", "environment", "build_command",
        "build_exit_code", "build_log_path",
        "run_command", "run_exit_code", "run_output_path",
    }

    if not required_fields.issubset(result):
        return False

    # Validate the basic build-result fields.
    text_fields = ["repo", "environment", "build_command", "build_log_path"]

    if any(
        not isinstance(result[field], str) or not result[field].strip()
        for field in text_fields
    ):
        return False

    exit_code = result["build_exit_code"]

    if type(exit_code) is not int:
        return False

    status = result["status"]

    if status not in {"success", "failure"}:
        return False

    if (status == "success") != (exit_code == 0):
        return False

    # The three run fields must follow the official nullability rules.
    run_fields = [
        result["run_command"],
        result["run_exit_code"],
        result["run_output_path"],
    ]

    if status == "failure":
        if any(value is not None for value in run_fields):
            return False
    else:
        if (
            not isinstance(run_fields[0], str)
            or not run_fields[0].strip()
            or type(run_fields[1]) is not int
            or not isinstance(run_fields[2], str)
            or not run_fields[2].strip()
        ):
            return False

    # Without a quote, the evidence refers to the overall build status.
    quote = evidence.get("quote")

    if quote is None:
        return True

    # A quote must exist in the build log or run output.
    if not isinstance(data_root, str) or not data_root.strip():
        return False

    try:
        root = Path(data_root).resolve(strict=True)

        if not root.is_dir():
            return False

    except (OSError, ValueError, RuntimeError):
        return False

    artifact_paths = [result["build_log_path"]]

    if result["run_output_path"] is not None:
        artifact_paths.append(result["run_output_path"])

    normalized_quote = " ".join(quote.split())

    for artifact_path in artifact_paths:
        artifact = Path(artifact_path)

        if not artifact.is_absolute():
            continue

        try:
            resolved_path = artifact.resolve(strict=True)

            # Prevent reading files outside the supplied data directory.
            resolved_path.relative_to(root)

            if not resolved_path.is_file():
                continue

            content = resolved_path.read_text(
                encoding="utf-8",
                errors="replace",
            )

            if normalized_quote in " ".join(content.split()):
                return True

        except (OSError, ValueError, RuntimeError):
            # Skip this artifact and continue checking the remaining ones.
            continue

    return False

def verify_answer_evidence(evidence: dict, answers_by_turn: dict) -> bool:
    """Verify answer evidence against the candidate's recorded interview answers."""

    if not validate_evidence_schema(evidence):
        return False

    if evidence["type"] != "answer":
        return False

    if not isinstance(answers_by_turn, dict):
        return False

    turn = evidence["turn"]
    answer = answers_by_turn.get(turn)

    if not isinstance(answer, str) or not answer.strip():
        return False

    normalized_quote = " ".join(evidence["quote"].split())
    normalized_answer = " ".join(answer.split())

    return normalized_quote in normalized_answer


def _verify_document_quote(
    evidence: dict,
    document_path: str,
    expected_type: str,
    data_root: str,
) -> bool:
    """Verify a quoted passage against a source document inside data_root."""

    if not validate_evidence_schema(evidence):
        return False

    if evidence["type"] != expected_type:
        return False

    if not isinstance(document_path, str) or not document_path.strip():
        return False

    if not isinstance(data_root, str) or not data_root.strip():
        return False

    try:
        root = Path(data_root).resolve(strict=True)

        if not root.is_dir():
            return False

        supplied_path = Path(document_path)

        if not supplied_path.is_absolute():
            return False

        path = supplied_path.resolve(strict=True)

        # Reject paths outside data_root, including symlinks that escape it.
        if not path.is_relative_to(root):
            return False

        if not path.is_file():
            return False

        content = path.read_text(encoding="utf-8", errors="replace")

        normalized_quote = " ".join(evidence["quote"].split())
        normalized_content = " ".join(content.split())

        return normalized_quote in normalized_content

    except (OSError, ValueError, RuntimeError):
        return False


def verify_resume_evidence(
    evidence: dict,
    resume_text_path: str,
    data_root: str,
) -> bool:
    """Verify resume evidence against the original resume text."""

    return _verify_document_quote(
        evidence,
        resume_text_path,
        "resume",
        data_root,
    )


def verify_job_description_evidence(
    evidence: dict,
    job_description_path: str,
    data_root: str,
) -> bool:
    """Verify job-description evidence against the original job description."""

    return _verify_document_quote(
        evidence,
        job_description_path,
        "job_description",
        data_root,
    )




