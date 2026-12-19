from ai_interviewer.evidence_layer.evidence_ledger import EvidenceLedger


def test_new_ledger_is_empty():
    ledger = EvidenceLedger()
    assert ledger.count() == 0
    assert ledger.get_all() == []


def test_add_verified_evidence():
    ledger = EvidenceLedger()
    evidence = {"type": "code", "path": "src/main.py"}

    assert ledger.add(evidence, True) is True
    assert ledger.count() == 1
    assert len(ledger.get_verified()) == 1
    assert ledger.get_unverified() == []


def test_add_unverified_evidence():
    ledger = EvidenceLedger()
    evidence = {"type": "commit", "hash": "abc1234"}

    assert ledger.add(evidence, False) is True
    assert ledger.count() == 1
    assert ledger.get_verified() == []
    assert len(ledger.get_unverified()) == 1


def test_reject_invalid_inputs():
    ledger = EvidenceLedger()

    assert ledger.add("invalid", True) is False
    assert ledger.add({"type": "code"}, 1) is False
    assert ledger.count() == 0


def test_duplicate_evidence_is_not_added_twice():
    ledger = EvidenceLedger()
    evidence = {"type": "code", "path": "src/main.py"}

    ledger.add(evidence, True)
    ledger.add(evidence, True)

    assert ledger.count() == 1


def test_original_evidence_mutation_does_not_change_record():
    ledger = EvidenceLedger()
    evidence = {"type": "code", "path": "src/main.py"}

    ledger.add(evidence, True)
    evidence["path"] = "modified.py"

    assert ledger.get_all()[0]["evidence"]["path"] == "src/main.py"


def test_returned_records_cannot_mutate_internal_state():
    ledger = EvidenceLedger()
    ledger.add({"type": "code", "path": "src/main.py"}, True)

    records = ledger.get_all()
    records[0]["evidence"]["path"] = "modified.py"

    assert ledger.get_all()[0]["evidence"]["path"] == "src/main.py"


def test_duplicate_evidence_updates_verification_status():
    ledger = EvidenceLedger()
    evidence = {"type": "code", "path": "src/main.py"}

    ledger.add(evidence, False)
    ledger.add(evidence, True)

    assert ledger.count() == 1
    assert len(ledger.get_verified()) == 1
    assert ledger.get_unverified() == []
