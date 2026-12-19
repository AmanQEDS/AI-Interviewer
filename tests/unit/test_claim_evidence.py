import pytest

from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever
from ai_interviewer.evidence_layer.claim_evidence import (
    ClaimEvaluationEngine,
    ClaimEvidenceMapper,
)


@pytest.fixture
def mapper():
    index = EvidenceIndex()

    index.add(EvidenceRecord(
        repo="selfchat",
        path="selfchat/store.py",
        evidence_type="source",
        start_line=63,
        end_line=69,
        symbol="Store._append",
        symbol_type="method",
        language="python",
        excerpt="def _append(self, entry):\n    json.dumps(entry)",
    ))

    index.add(EvidenceRecord(
        repo="selfchat",
        path="tests/test_store.py",
        evidence_type="test",
        start_line=20,
        end_line=30,
        symbol="BrokenFileTest.test_note_added_after_a_broken_line_is_not_lost",
        symbol_type="test",
        language="python",
        excerpt="def test_note_added_after_a_broken_line_is_not_lost(): pass",
    ))

    return ClaimEvidenceMapper(EvidenceRetriever(index))


def test_maps_claim_to_implementation_and_test(mapper):
    result = mapper.map_claim(
        "claim_001",
        "interrupted writes recovery",
        repo="selfchat",
    )

    assert result.status == "matches_found"
    assert result.implementation_matches
    assert result.supporting_test_matches


def test_returns_no_matches_for_unrelated_claim(mapper):
    result = mapper.map_claim(
        "claim_002",
        "distributed GPU training with CUDA",
        repo="selfchat",
    )

    assert result.status == "no_matches"
    assert result.matches == ()


def test_mapping_preserves_source_location(mapper):
    result = mapper.map_claim(
        "claim_003",
        "append JSONL",
        repo="selfchat",
    )

    evidence = result.to_dict()["implementation_evidence"]

    assert any(
        item["path"] == "selfchat/store.py"
        and item["start_line"] == 63
        and item["end_line"] == 69
        for item in evidence
    )


def test_implementation_and_tests_are_separate(mapper):
    result = mapper.map_claim(
        "claim_004",
        "interrupted writes recovery",
        repo="selfchat",
    )

    assert all(
        match.record.evidence_type == "source"
        for match in result.implementation_matches
    )

    assert all(
        match.record.evidence_type == "test"
        for match in result.supporting_test_matches
    )


def test_mapping_does_not_claim_authorship(mapper):
    result = mapper.map_claim(
        "claim_005",
        "append JSONL",
        repo="selfchat",
    )

    output = result.to_dict()

    assert "authorship" not in output
    assert "ownership_verdict" not in output


def test_rejects_empty_claim_id(mapper):
    with pytest.raises(ValueError):
        mapper.map_claim("", "JSONL recovery")


def test_evaluates_claim_as_unverifiable_with_implementation_evidence(mapper):
    engine = ClaimEvaluationEngine(mapper)

    evaluation = engine.evaluate_claim(
        "claim_001",
        "interrupted writes recovery",
        repo="selfchat",
    )

    assert evaluation.status == "unverifiable"
    assert evaluation.implementation_evidence


def test_evaluates_claim_as_unverifiable_without_evidence(mapper):
    engine = ClaimEvaluationEngine(mapper)

    evaluation = engine.evaluate_claim(
        "claim_002",
        "distributed GPU training",
        repo="selfchat",
    )

    assert evaluation.status == "unverifiable"
    assert evaluation.implementation_evidence == ()


def test_evaluates_explicit_contradiction_as_contradicted(mapper):
    engine = ClaimEvaluationEngine(mapper)

    evaluation = engine.evaluate_claim(
        "claim_003",
        "GARCH volatility modelling",
        repo="selfchat",
        contradiction_evidence=[{
            "type": "code",
            "repo": "selfchat",
            "path": "README.md",
            "start_line": 1,
            "end_line": 1,
        }],
    )

    assert evaluation.status == "contradicted"
    assert evaluation.contradiction_evidence


def test_extract_resume_claims_is_deterministic_and_deduplicated():
    resume = """
Summary
Built an interrupted JSONL recovery system.
Projects
* Implemented append-only persistence with replay support.
* Implemented append-only persistence with replay support.
"""

    engine = ClaimEvaluationEngine
    first = engine.extract_resume_claims(resume)
    second = engine.extract_resume_claims(resume)

    assert first == second
    assert len(first) == 2
    assert all(item["claim"] for item in first)


def test_rejects_empty_claim(mapper):
    with pytest.raises(ValueError):
        mapper.map_claim("claim_006", "   ")
