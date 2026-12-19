import pytest

from ai_interviewer.evidence_layer.claim_evidence import ClaimEvidenceMapper
from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever
from ai_interviewer.preparation.interview_preparation import InterviewPreparationEngine
from ai_interviewer.interview.question_manager import QuestionManager


@pytest.fixture
def engine():
    index = EvidenceIndex()

    index.add(EvidenceRecord(
        repo="selfchat",
        path="selfchat/models/garch.py",
        evidence_type="source",
        start_line=10,
        end_line=20,
        symbol="GARCHModel.fit",
        symbol_type="method",
        language="python",
        excerpt="def fit(self, returns):\n    calculate_volatility(returns)",
        metadata={"docstring": "Fit a GARCH volatility model."},
    ))

    index.add(EvidenceRecord(
        repo="selfchat",
        path="tests/test_garch.py",
        evidence_type="test",
        start_line=5,
        end_line=12,
        symbol="test_garch_volatility",
        symbol_type="test",
        language="python",
        excerpt="def test_garch_volatility(): pass",
    ))

    mapper = ClaimEvidenceMapper(EvidenceRetriever(index))
    return InterviewPreparationEngine(mapper)


@pytest.fixture
def requirements():
    return [
        {
            "id": "req_001",
            "requirement": "Experience with time series volatility modelling.",
        },
        {
            "id": "req_002",
            "requirement": "Knowledge of machine learning.",
        },
    ]


@pytest.fixture
def claims():
    return [
        {
            "id": "claim_001",
            "claim": "GARCH volatility modelling",
        },
        {
            "id": "claim_002",
            "claim": "Distributed CUDA GPU training",
        },
    ]


def test_maps_candidate_claims_to_repository_evidence(
    engine, requirements, claims
):
    result = engine.prepare(requirements, claims, repo="selfchat")

    assessments = {
        item["claim_id"]: item
        for item in result["claim_assessments"]
    }

    assert assessments["claim_001"]["evidence_status"] == "matches_found"
    assert assessments["claim_001"]["claim_status"] == "unverifiable"
    assert assessments["claim_002"]["evidence_status"] == "no_matches"
    assert assessments["claim_002"]["claim_status"] == "unverifiable"


def test_identifies_claims_without_repository_evidence(
    engine, requirements, claims
):
    result = engine.prepare(requirements, claims, repo="selfchat")

    gaps = result["evidence_gaps"]

    assert any(
        gap["claim_id"] == "claim_002"
        for gap in gaps
    )


def test_generates_question_plan_compatible_with_question_manager(
    engine, requirements, claims
):
    result = engine.prepare(requirements, claims, repo="selfchat")

    plan = result["question_plan"]

    assert 0 < len(plan) <= 10
    assert all(
        item["area"] in QuestionManager.VALID_AREAS
        for item in plan
    )

    manager = QuestionManager(plan)
    assert manager.planned_count == len(plan)


def test_generates_deterministic_preparation_output(
    engine, requirements, claims
):
    first = engine.prepare(requirements, claims, repo="selfchat")
    second = engine.prepare(requirements, claims, repo="selfchat")

    assert first == second


def test_requirement_ids_are_attached_to_related_claim_assessments_and_questions(engine):
    requirement = {
        "id": "req_python_testing_abc123",
        "requirement": "Python programming and unit testing",
        "category": "technical",
        "priority": "must_have",
    }
    claims = [{
        "id": "claim_python",
        "claim": "Built a Python testing tool",
        "requirement_ids": [requirement["id"]],
    }]

    result = engine.prepare([requirement], claims, repo="selfchat")

    assert result["claim_assessments"][0]["requirement_ids"] == [requirement["id"]]
    assert all(
        requirement["id"] in question["requirement_ids"]
        for question in result["question_plan"]
    )
    job_fit_question = next(
        question for question in result["question_plan"]
        if question["area"] == "job_fit"
    )
    assert job_fit_question["requirement_ids"] == [requirement["id"]]


def test_rejects_invalid_preparation_inputs(engine):
    with pytest.raises(ValueError):
        engine.prepare("invalid", [], repo="selfchat")

    with pytest.raises(ValueError):
        engine.prepare([], "invalid", repo="selfchat")


def test_never_claims_authorship_from_retrieved_evidence(
    engine, requirements, claims
):
    result = engine.prepare(requirements, claims, repo="selfchat")

    for assessment in result["claim_assessments"]:
        assert "ownership_verdict" not in assessment
        assert "authorship" not in assessment

def test_preserves_contradiction_evidence_in_claim_assessment(engine, requirements):
    evidence = [{
        "type": "code",
        "repo": "selfchat",
        "path": "README.md",
        "start_line": 1,
        "end_line": 2,
    }]
    claims = [{
        "id": "claim_003",
        "claim": "GARCH volatility modelling",
        "contradiction_evidence": evidence,
    }]

    result = engine.prepare(requirements, claims, repo="selfchat")
    assessment = result["claim_assessments"][0]

    assert assessment["claim_status"] == "contradicted"
    assert assessment["contradiction_evidence"] == evidence


def test_empty_contradiction_evidence_does_not_mark_claim_contradicted(
    engine, requirements
):
    claims = [{
        "id": "claim_004",
        "claim": "GARCH volatility modelling",
        "contradiction_evidence": [],
    }]

    result = engine.prepare(requirements, claims, repo="selfchat")
    assessment = result["claim_assessments"][0]

    assert assessment["claim_status"] == "unverifiable"
    assert assessment["contradiction_evidence"] == []


def test_rejects_invalid_contradiction_evidence(engine, requirements):
    claims = [{
        "id": "claim_005",
        "claim": "GARCH volatility modelling",
        "contradiction_evidence": "not-an-evidence-list",
    }]

    with pytest.raises(ValueError, match="contradiction_evidence"):
        engine.prepare(requirements, claims, repo="selfchat")

