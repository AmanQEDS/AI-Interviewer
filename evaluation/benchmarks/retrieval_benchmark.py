import os
from pathlib import Path

from ai_interviewer.repository.repository_indexer import index_python_repository
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever


BENCHMARK = [
    {
        "query": "JSONL persistence",
        "category": "positive",
        "expected": {
            ("selfchat/store.py", "Store._append"),
            ("selfchat/store.py", "Store.all"),
            ("selfchat/store.py", "Store._lines"),
        },
    },
    {
        "query": "interrupted writes recovery",
        "category": "positive",
        "expected": {
            ("selfchat/store.py", "Store._append"),
            ("selfchat/store.py", "Store._ends_in_the_middle_of_a_line"),
            (
                "tests/test_store.py",
                "BrokenFileTest.test_note_added_after_a_broken_line_is_not_lost",
            ),
            (
                "tests/test_store.py",
                "BrokenFileTest.test_half_written_last_line_is_skipped",
            ),
        },
    },
    {
        "query": "broken line regression test",
        "category": "positive",
        "expected": {
            (
                "tests/test_store.py",
                "BrokenFileTest.test_note_added_after_a_broken_line_is_not_lost",
            ),
            (
                "tests/test_store.py",
                "BrokenFileTest.test_half_written_last_line_is_skipped",
            ),
        },
    },
    {
        "query": "keyword search",
        "category": "positive",
        "expected": {
            ("selfchat/search.py", "find"),
            ("selfchat/search.py", "score"),
            ("selfchat/search.py", "words"),
        },
    },
    {
        "query": "SQL joins",
        "category": "negative",
        "expected": set(),
    },
    {
        "query": "ETL CSV transformation",
        "category": "negative",
        "expected": set(),
    },
    {
        "query": "missing values duplicate detection",
        "category": "negative",
        "expected": set(),
    },
]


def record_identity(record):
    return record.path, record.symbol


def evaluate_query(retriever, benchmark_item, k=5):
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError("k must be a positive integer.")

    query = benchmark_item["query"]
    expected = benchmark_item["expected"]
    category = benchmark_item["category"]

    results = retriever.search(
        query,
        repo="selfchat",
        limit=k,
    )

    retrieved = [
        record_identity(match.record)
        for match in results
    ]

    relevant_found = [
        identity
        for identity in retrieved
        if identity in expected
    ]

    unique_relevant_found = set(relevant_found)

    if category == "positive":
        precision = len(unique_relevant_found) / k
        recall = len(unique_relevant_found) / len(expected)

        reciprocal_rank = 0.0

        for rank, identity in enumerate(retrieved, start=1):
            if identity in expected:
                reciprocal_rank = 1 / rank
                break

        return {
            "query": query,
            "category": category,
            "results": results,
            "precision": precision,
            "recall": recall,
            "mrr": reciprocal_rank,
            "false_positives": len(retrieved) - len(unique_relevant_found),
            "rejected": None,
            "expected": expected,
            "found": unique_relevant_found,
        }

    false_positive_count = len(results)

    return {
        "query": query,
        "category": category,
        "results": results,
        "precision": None,
        "recall": None,
        "mrr": None,
        "false_positives": false_positive_count,
        "rejected": false_positive_count == 0,
        "expected": expected,
        "found": unique_relevant_found,
    }


def main():
    root_value = os.environ.get("SELFCHAT_ROOT")

    if not root_value:
        raise SystemExit("SELFCHAT_ROOT environment variable is missing.")

    root = Path(root_value).resolve()

    if not root.is_dir():
        raise SystemExit(f"Repository directory does not exist: {root}")

    result = index_python_repository(root, "selfchat")
    retriever = EvidenceRetriever(result["index"])

    evaluations = [
        evaluate_query(retriever, item)
        for item in BENCHMARK
    ]

    print("\n========== RETRIEVAL BENCHMARK ==========")

    for item in evaluations:
        print(f"\nQUERY: {item['query']}")
        print(f"CATEGORY: {item['category']}")

        if item["category"] == "positive":
            print(f"Precision@5: {item['precision']:.2f}")
            print(f"Recall@5:    {item['recall']:.2f}")
            print(f"MRR:         {item['mrr']:.2f}")
            print(f"False positives: {item['false_positives']}")
        else:
            print(f"Rejected: {'YES' if item['rejected'] else 'NO'}")
            print(f"False positives: {item['false_positives']}")

        print("Retrieved:")

        if not item["results"]:
            print("  No records retrieved.")

        for match in item["results"]:
            print(
                f"  {match.score:3} | "
                f"{match.record.path} | "
                f"{match.record.symbol}"
            )

        if item["category"] == "positive":
            print("Relevant records found:")
            for path, symbol in sorted(item["found"]):
                print(f"  {path} | {symbol}")

    positive = [
        item for item in evaluations
        if item["category"] == "positive"
    ]

    negative = [
        item for item in evaluations
        if item["category"] == "negative"
    ]

    print("\n========== AGGREGATE METRICS ==========")

    if positive:
        count = len(positive)

        print(
            "Mean Precision@5:",
            f"{sum(x['precision'] for x in positive) / count:.3f}",
        )
        print(
            "Mean Recall@5:   ",
            f"{sum(x['recall'] for x in positive) / count:.3f}",
        )
        print(
            "Mean MRR:        ",
            f"{sum(x['mrr'] for x in positive) / count:.3f}",
        )

    if negative:
        rejected_count = sum(
            item["rejected"] for item in negative
        )

        print(
            "Negative rejection rate:",
            f"{rejected_count / len(negative):.3f}",
        )
        print(
            "Negative queries rejected:",
            f"{rejected_count}/{len(negative)}",
        )

    print("\n=======================================")


if __name__ == "__main__":
    main()
