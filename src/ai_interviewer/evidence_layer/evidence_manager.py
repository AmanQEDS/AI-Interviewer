from ai_interviewer.evidence_layer.evidence import (
    is_valid_evidence_type,
    verify_code_location,
    verify_commit_exists,
    verify_build_evidence,
    verify_answer_evidence,
    verify_resume_evidence,
    verify_job_description_evidence,
)


def verify_evidence(evidence: dict, context: dict) -> bool:
    """Route evidence to its appropriate verification function."""

    if not isinstance(evidence, dict) or not isinstance(context, dict):
        return False

    evidence_type = evidence.get("type")

    if not is_valid_evidence_type(evidence_type):
        return False

    if evidence_type in {"code", "commit"}:
        repositories = context.get("repositories")

        if not isinstance(repositories, dict):
            return False

        repo_key = evidence.get("repo")

        if not isinstance(repo_key, str) or not repo_key.strip():
            return False

        repo_root = repositories.get(repo_key)

        if not isinstance(repo_root, str):
            return False

        if evidence_type == "code":
            return verify_code_location(repo_root, evidence)

        return verify_commit_exists(repo_root, evidence)

    if evidence_type == "build":
        return verify_build_evidence(
            evidence,
            context.get("build_results"),
            context.get("data_root"),
        )

    if evidence_type == "answer":
        return verify_answer_evidence(
            evidence,
            context.get("answers_by_turn"),
        )

    if evidence_type == "resume":
        return verify_resume_evidence(
            evidence,
            context.get("resume_text_path"),
            context.get("data_root"),
        )

    if evidence_type == "job_description":
        return verify_job_description_evidence(
            evidence,
            context.get("job_description_path"),
            context.get("data_root"),
        )

    return False


