from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex
from ai_interviewer.repository.repository_indexer import (
    discover_source_files,
    index_repository,
)


def test_discovers_multiple_supported_languages(tmp_path):
    files = [
        "src/main.py",
        "src/main.js",
        "src/App.java",
        "src/portfolio.cpp",
        "include/portfolio.hpp",
        "README.md",
    ]

    for relative_path in files:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("// sample\n", encoding="utf-8")

    discovered = {
        path.relative_to(tmp_path).as_posix()
        for path in discover_source_files(tmp_path)
    }

    assert discovered == {
        "src/main.py",
        "src/main.js",
        "src/App.java",
        "src/portfolio.cpp",
        "include/portfolio.hpp",
    }


def test_excludes_generated_directories_for_all_languages(tmp_path):
    paths = [
        "src/main.js",
        "node_modules/package/index.js",
        ".git/hooks/sample.py",
        "build/generated.cpp",
        "src/.venv/ignored.py",
    ]

    for relative_path in paths:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("// sample\n", encoding="utf-8")

    discovered = {
        path.relative_to(tmp_path).as_posix()
        for path in discover_source_files(tmp_path)
    }

    assert discovered == {"src/main.js"}


def test_indexes_python_and_javascript_into_same_index(tmp_path):
    python_file = tmp_path / "src" / "portfolio.py"
    javascript_file = tmp_path / "src" / "portfolio.js"

    python_file.parent.mkdir(parents=True)
    python_file.write_text(
        "def calculate_returns(prices):\n"
        "    return prices\n",
        encoding="utf-8",
    )

    javascript_file.write_text(
        "function calculateRisk(returns) {\n"
        "    return returns.length;\n"
        "}\n",
        encoding="utf-8",
    )

    result = index_repository(tmp_path, "sample")

    assert result["files_scanned"] == 2
    assert result["records_added"] == 2
    assert result["errors"] == []

    records = result["index"].get_all()

    assert {record.language for record in records} == {
        "python",
        "javascript",
    }

    assert {record.symbol for record in records} == {
        "calculate_returns",
        "calculateRisk",
    }


def test_indexes_java_class_and_cpp_class(tmp_path):
    java_file = tmp_path / "src" / "Portfolio.java"
    cpp_file = tmp_path / "src" / "portfolio.cpp"

    java_file.parent.mkdir(parents=True)

    java_file.write_text(
        "class Portfolio {\n"
        "    public double calculateReturns(double[] prices) {\n"
        "        return prices.length;\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )

    cpp_file.write_text(
        "class Portfolio {\n"
        "public:\n"
        "    double calculateReturns(double prices) {\n"
        "        return prices;\n"
        "    }\n"
        "};\n",
        encoding="utf-8",
    )

    result = index_repository(tmp_path, "sample")

    assert result["files_scanned"] == 2
    assert result["errors"] == []

    records = result["index"].get_all()
    languages = {record.language for record in records}

    assert languages == {"java", "cpp"}
    assert any(record.symbol == "Portfolio.calculateReturns" for record in records)


def test_classifies_javascript_test_files(tmp_path):
    test_file = tmp_path / "tests" / "portfolio.test.js"
    test_file.parent.mkdir(parents=True)

    test_file.write_text(
        "function testCalculateReturns() {\n"
        "    return true;\n"
        "}\n",
        encoding="utf-8",
    )

    result = index_repository(tmp_path, "sample")

    records = result["index"].get_all()

    assert result["files_scanned"] == 1
    assert records
    assert all(record.evidence_type == "test" for record in records)


def test_continues_indexing_after_unreadable_source_file(tmp_path):
    valid_file = tmp_path / "src" / "valid.js"
    invalid_file = tmp_path / "src" / "invalid.js"

    valid_file.parent.mkdir(parents=True)

    valid_file.write_text(
        "function calculateRisk(value) {\n"
        "    return value;\n"
        "}\n",
        encoding="utf-8",
    )

    invalid_file.write_bytes(b"\xff\xfe\xfa")

    result = index_repository(tmp_path, "sample")

    assert result["files_scanned"] == 2
    assert result["records_added"] == 1
    assert len(result["errors"]) == 1
    assert result["errors"][0]["path"] == "src/invalid.js"
    assert any(
        record.symbol == "calculateRisk"
        for record in result["index"].get_all()
    )


def test_index_repository_returns_python_and_javascript_call_edges(tmp_path):
    (tmp_path / "src").mkdir()

    (tmp_path / "src" / "store.py").write_text(
        "def save():\n    validate()\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "app.js").write_text(
        "function start() { run(); }\n",
        encoding="utf-8",
    )

    result = index_repository(tmp_path, "sample")

    edges = result["call_edges"]
    assert any(
        edge["language"] == "python"
        and edge["caller"] == "save"
        and edge["callee"] == "validate"
        for edge in edges
    )
    assert any(
        edge["language"] == "javascript"
        and edge["caller"] == "start"
        and edge["callee"] == "run"
        for edge in edges
    )


def test_empty_repository_returns_empty_index(tmp_path):
    result = index_repository(tmp_path, "empty")

    assert isinstance(result["index"], EvidenceIndex)
    assert result["files_scanned"] == 0
    assert result["records_added"] == 0
    assert result["files"] == []
    assert result["errors"] == []
