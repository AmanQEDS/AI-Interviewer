from types import SimpleNamespace

from ai_interviewer.preparation.candidate_preparation import CandidatePreparationPipeline


def project(name, url=None):
    return SimpleNamespace(name=name, repo_url=url)


def repository(name):
    return SimpleNamespace(name=name)


def test_repository_matching_is_one_to_one():
    projects = [
        project("Alpha", "https://example.test/org/shared.git"),
        project("Shared", "https://example.test/org/shared.git"),
    ]
    repositories = [repository("shared")]

    result = CandidatePreparationPipeline._match_project_repositories(
        projects, repositories
    )

    assert result == {"Alpha": None, "Shared": None}


def test_repository_matching_keeps_unique_exact_matches():
    projects = [
        project("Alpha", "https://example.test/org/alpha.git"),
        project("Beta", "https://example.test/org/beta.git"),
    ]
    repositories = [repository("alpha"), repository("beta")]

    result = CandidatePreparationPipeline._match_project_repositories(
        projects, repositories
    )

    assert result == {"Alpha": "alpha", "Beta": "beta"}


def test_question_allocation_is_round_robin_across_projects():
    groups = [
        [{"question": f"A{i}", "area": "understanding", "reason": "A"}
         for i in range(8)],
        [{"question": f"B{i}", "area": "ownership", "reason": "B"}
         for i in range(8)],
    ]

    result = CandidatePreparationPipeline._deduplicate_questions(groups)

    assert [item["question"] for item in result] == [
        "A0", "B0", "A1", "B1", "A2", "B2", "A3", "B3", "A4", "B4"
    ]


def test_question_allocation_deduplicates_across_projects():
    groups = [
        [{"question": "Explain caching", "area": "understanding", "reason": "A"}],
        [{"question": "  Explain   caching ", "area": "ownership", "reason": "B"}],
    ]

    result = CandidatePreparationPipeline._deduplicate_questions(groups)

    assert len(result) == 1
