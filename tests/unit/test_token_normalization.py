from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever


def test_normalizes_simple_plural_tokens():
    assert EvidenceRetriever._tokenize("lines writes notes") == {
        "line", "write", "note"
    }


def test_normalizes_plural_classes_and_tests():
    assert EvidenceRetriever._tokenize("classes tests") == {
        "class", "test"
    }


def test_preserves_singular_tokens():
    assert EvidenceRetriever._tokenize("line write note") == {
        "line", "write", "note"
    }


def test_removes_single_character_but_preserves_valid_short_tokens():
    assert EvidenceRetriever._tokenize("a as") == {"as"}
