import pytest

from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever


@pytest.fixture
def sample_index():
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
        metadata={"docstring": "Append an entry to JSONL storage."},
    ))

    index.add(EvidenceRecord(
        repo="selfchat",
        path="tests/test_store.py",
        evidence_type="test",
        start_line=20,
        end_line=30,
        symbol="StoreTest.test_append",
        symbol_type="test",
        language="python",
        excerpt="def test_append(self):\n    assert True",
    ))

    index.add(EvidenceRecord(
        repo="other",
        path="app.py",
        evidence_type="source",
        start_line=1,
        end_line=3,
        symbol="calculate",
        symbol_type="function",
        language="python",
        excerpt="def calculate():\n    return 42",
    ))

    return index


def test_search_finds_relevant_symbol(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append")

    assert results
    assert results[0].record.symbol == "Store._append"


def test_search_supports_repository_filter(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append", repo="selfchat")

    assert results
    assert all(item.record.repo == "selfchat" for item in results)


def test_search_supports_evidence_type_filter(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append", evidence_type="test")

    assert results
    assert all(item.record.evidence_type == "test" for item in results)


def test_search_supports_symbol_type_filter(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append", symbol_type="method")

    assert results
    assert all(item.record.symbol_type == "method" for item in results)


def test_search_respects_limit(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append", limit=1)

    assert len(results) <= 1


def test_search_rejects_empty_query(sample_index):
    retriever = EvidenceRetriever(sample_index)

    with pytest.raises(ValueError):
        retriever.search("   ")


def test_search_rejects_invalid_limit(sample_index):
    retriever = EvidenceRetriever(sample_index)

    with pytest.raises(ValueError):
        retriever.search("append", limit=0)


def test_search_is_deterministic(sample_index):
    retriever = EvidenceRetriever(sample_index)

    first = retriever.search("append")
    second = retriever.search("append")

    first_order = [
        (item.record.path, item.record.symbol, item.score)
        for item in first
    ]
    second_order = [
        (item.record.path, item.record.symbol, item.score)
        for item in second
    ]

    assert first_order == second_order

def test_expands_interrupted_write_query(sample_index):
    retriever = EvidenceRetriever(sample_index)

    terms = retriever._expand_query("interrupted writes recovery")

    assert "truncated" in terms
    assert "incomplete" in terms
    assert "append" in terms


def test_expands_persistence_query(sample_index):
    retriever = EvidenceRetriever(sample_index)

    terms = retriever._expand_query("JSONL persistence")

    assert "storage" in terms
    assert "append" in terms


def test_rejects_negative_min_score(sample_index):
    retriever = EvidenceRetriever(sample_index)

    with pytest.raises(ValueError):
        retriever.search("append", min_score=-1)
def test_search_distinguishes_original_and_expanded_terms(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("interrupted writes recovery")

    assert results

    match = results[0]

    assert "append" in match.matched_expanded_terms
    assert "append" not in match.matched_original_terms
    assert set(match.matched_terms) == (
        set(match.matched_original_terms)
        | set(match.matched_expanded_terms)
    )


def test_search_preserves_direct_query_matches(sample_index):
    retriever = EvidenceRetriever(sample_index)

    results = retriever.search("append JSONL")

    assert results

    match = results[0]

    assert "append" in match.matched_original_terms
    assert "jsonl" in match.matched_original_terms

def test_query_expansion_normalizes_expanded_terms():
    index = EvidenceIndex()

    index.add(EvidenceRecord(
        repo="demo",
        path="text/word_counter.py",
        evidence_type="source",
        start_line=1,
        end_line=5,
        symbol="count_words",
        symbol_type="function",
        excerpt="Count the words in a document.",
    ))

    retriever = EvidenceRetriever(index)
    results = retriever.search("keyword")

    assert results
    assert results[0].record.symbol == "count_words"
    assert "word" in results[0].matched_expanded_terms


def test_malformed_decorator_metadata_does_not_crash_search():
    index = EvidenceIndex()

    index.add(EvidenceRecord(
        repo="demo",
        path="store.py",
        evidence_type="source",
        start_line=1,
        end_line=5,
        symbol="append_entry",
        symbol_type="function",
        excerpt="Append an entry to storage.",
        metadata={"decorators": None},
    ))

    retriever = EvidenceRetriever(index)
    results = retriever.search("append")

    assert results
    assert results[0].record.symbol == "append_entry"
