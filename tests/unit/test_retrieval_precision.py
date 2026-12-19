from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever


def add_record(
    index,
    *,
    path,
    symbol,
    symbol_type,
    excerpt,
    evidence_type="source",
):
    index.add(
        EvidenceRecord(
            repo="demo",
            path=path,
            evidence_type=evidence_type,
            start_line=1,
            end_line=6,
            symbol=symbol,
            symbol_type=symbol_type,
            excerpt=excerpt,
        )
    )


def test_python_string_join_is_not_enough_for_sql_join_claim():
    index = EvidenceIndex()

    add_record(
        index,
        path="cli.py",
        symbol="cmd_say",
        symbol_type="function",
        excerpt='return " ".join(args)',
    )

    retriever = EvidenceRetriever(index)

    results = retriever.search(
        "SQL joins and relational database ETL pipelines"
    )

    assert results == []


def test_recovery_method_matches_plural_line_query():
    index = EvidenceIndex()

    add_record(
        index,
        path="store.py",
        symbol="Store._ends_in_the_middle_of_a_line",
        symbol_type="method",
        excerpt="Check whether a file ends with an incomplete line.",
    )

    retriever = EvidenceRetriever(index)

    results = retriever.search(
        "recovery after interrupted writes and broken lines"
    )

    assert results
    assert results[0].record.symbol == (
        "Store._ends_in_the_middle_of_a_line"
    )


def test_short_recovery_query_retrieves_implementation_and_tests():
    index = EvidenceIndex()

    records = [
        {
            "path": "store.py",
            "symbol": "Store._ends_in_the_middle_of_a_line",
            "type": "method",
            "excerpt": (
                "Check whether the file ends without a newline."
            ),
        },
        {
            "path": "store.py",
            "symbol": "Store._append",
            "type": "method",
            "excerpt": (
                "If the last save was cut off, finish the broken line "
                "before appending the next entry."
            ),
        },
        {
            "path": "tests/test_store.py",
            "symbol": (
                "BrokenFileTest.test_note_added_after_a_broken_line_is_not_lost"
            ),
            "type": "test",
            "excerpt": (
                "After a crash, append another note and verify that "
                "both notes remain readable."
            ),
        },
        {
            "path": "tests/test_store.py",
            "symbol": (
                "BrokenFileTest.test_half_written_last_line_is_skipped"
            ),
            "type": "test",
            "excerpt": (
                "A half-written final JSON line is skipped."
            ),
        },
        {
            "path": "tests/test_cli.py",
            "symbol": "CliTest.test_export_prints_or_writes_a_file",
            "type": "test",
            "excerpt": (
                "Export notes to a Markdown file."
            ),
        },
    ]

    for record in records:
        add_record(
            index,
            path=record["path"],
            symbol=record["symbol"],
            symbol_type=record["type"],
            excerpt=record["excerpt"],
        )

    retriever = EvidenceRetriever(index)

    results = retriever.search(
        "interrupted writes recovery",
        limit=5,
    )

    retrieved_symbols = {
        match.record.symbol
        for match in results
    }

    expected = {
        "Store._ends_in_the_middle_of_a_line",
        "Store._append",
        (
            "BrokenFileTest.test_note_added_after_a_broken_line_is_not_lost"
        ),
        "BrokenFileTest.test_half_written_last_line_is_skipped",
    }

    assert expected.issubset(retrieved_symbols)
    assert (
        "CliTest.test_export_prints_or_writes_a_file"
        not in retrieved_symbols
    )


def test_recovery_implementation_ranks_above_generic_export_test():
    index = EvidenceIndex()

    add_record(
        index,
        path="store.py",
        symbol="Store._append",
        symbol_type="method",
        excerpt=(
            "When the previous write was interrupted, "
            "repair the broken line before appending."
        ),
    )

    add_record(
        index,
        path="cli.py",
        symbol="CliTest.test_export_prints_or_writes_a_file",
        symbol_type="test",
        excerpt="Write exported notes to a Markdown file.",
    )

    retriever = EvidenceRetriever(index)

    results = retriever.search(
        "interrupted writes recovery",
        limit=5,
    )

    assert results
    assert results[0].record.symbol == "Store._append"
