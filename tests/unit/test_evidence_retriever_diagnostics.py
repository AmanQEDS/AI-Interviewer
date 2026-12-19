from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever


def test_field_scores_explain_total_score():
    index = EvidenceIndex()

    index.add(
        EvidenceRecord(
            repo="demo",
            path="store.py",
            evidence_type="source",
            start_line=1,
            end_line=5,
            symbol="append_jsonl",
            symbol_type="function",
            excerpt="append JSONL event to storage",
            metadata={"docstring": "Append event to log"},
        )
    )

    retriever = EvidenceRetriever(index)
    results = retriever.search("append JSONL storage")

    assert len(results) == 1

    match = results[0]

    assert match.score == sum(
        score for _, score in match.field_scores
    )

    assert match.score_for("symbol") > 0
    assert match.score_for("excerpt") > 0
    assert match.score_for("docstring") > 0


def test_field_scores_are_zero_when_field_has_no_match():
    index = EvidenceIndex()

    index.add(
        EvidenceRecord(
            repo="demo",
            path="store.py",
            evidence_type="source",
            start_line=1,
            end_line=5,
            symbol="append_jsonl",
            symbol_type="function",
            excerpt="append JSONL event",
        )
    )

    retriever = EvidenceRetriever(index)
    match = retriever.search("append JSONL")[0]

    assert match.score_for("path") == 0
    assert match.score_for("decorators") == 0


def test_field_scores_preserve_existing_total_scoring():
    index = EvidenceIndex()

    index.add(
        EvidenceRecord(
            repo="demo",
            path="store.py",
            evidence_type="source",
            start_line=1,
            end_line=5,
            symbol="append_jsonl",
            symbol_type="function",
            excerpt="append JSONL event",
        )
    )

    retriever = EvidenceRetriever(index)
    match = retriever.search("append JSONL")[0]

    # append and jsonl are original query terms.
    # Each contributes 3 * 6 = 18 through the symbol field.
    assert match.score_for("symbol") == 36
