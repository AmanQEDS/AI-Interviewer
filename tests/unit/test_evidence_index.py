import pytest

from ai_interviewer.evidence_layer.evidence_index import (
    EvidenceIndex,
    EvidenceRecord,
)


def make_record(**overrides):
    data = {
        "repo": "selfchat",
        "path": "selfchat/store.py",
        "evidence_type": "source",
        "start_line": 63,
        "end_line": 69,
        "symbol": "Store._append",
        "symbol_type": "method",
        "language": "python",
        "excerpt": "def _append(self, entry):",
        "extraction_method": "python_ast",
    }
    data.update(overrides)
    return EvidenceRecord(**data)


def test_valid_record_creation():
    record = make_record()

    assert record.repo == "selfchat"
    assert record.start_line == 63
    assert record.end_line == 69


def test_record_serialization_round_trip():
    original = make_record()

    restored = EvidenceRecord.from_dict(original.to_dict())

    assert restored == original


def test_record_json_serialization():
    record = make_record()

    assert '"repo": "selfchat"' in record.to_json()


def test_invalid_evidence_type():
    with pytest.raises(ValueError):
        make_record(evidence_type="unknown")


def test_invalid_line_range():
    with pytest.raises(ValueError):
        make_record(start_line=70, end_line=69)


def test_zero_start_line_is_rejected():
    with pytest.raises(ValueError):
        make_record(start_line=0)


def test_boolean_line_number_is_rejected():
    with pytest.raises(ValueError):
        make_record(start_line=True)


@pytest.mark.parametrize(
    "path",
    [
        "../outside.py",
        "/absolute/path.py",
        "folder\\file.py",
    ],
)
def test_unsafe_paths_are_rejected(path):
    with pytest.raises(ValueError):
        make_record(path=path)


def test_index_add_and_deduplicate():
    index = EvidenceIndex()
    record = make_record()

    index.add(record)
    index.add(record)

    assert len(index) == 1


def test_find_by_repository():
    index = EvidenceIndex()
    index.add(make_record())
    index.add(make_record(repo="tlawng-raft", path="src/world.js"))

    assert len(index.find_by_repo("selfchat")) == 1


def test_find_by_path():
    index = EvidenceIndex()
    index.add(make_record())

    results = index.find_by_path("selfchat", "selfchat/store.py")

    assert len(results) == 1
    assert results[0].symbol == "Store._append"


def test_find_by_type():
    index = EvidenceIndex()
    index.add(make_record())
    index.add(
        make_record(
            path="tests/test_store.py",
            evidence_type="test",
            symbol="test_append",
            symbol_type="test",
        )
    )

    assert len(index.find_by_type("test")) == 1


def test_unknown_fields_are_rejected():
    data = make_record().to_dict()
    data["unexpected"] = "value"

    with pytest.raises(ValueError):
        EvidenceRecord.from_dict(data)
