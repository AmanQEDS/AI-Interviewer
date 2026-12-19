from pathlib import Path
from ai_interviewer.repository.repository_indexer import index_python_repository


def test_indexes_python_repository(tmp_path):
    repo = tmp_path / "sample"
    repo.mkdir()

    (repo / "app.py").write_text(
        "class App:\n"
        "    def run(self):\n"
        "        return True\n",
        encoding="utf-8",
    )

    result = index_python_repository(repo, "sample")

    assert result["files_scanned"] == 1
    assert result["records_added"] == 2
    assert len(result["index"]) == 2
    assert result["errors"] == []


def test_excludes_generated_directories(tmp_path):
    repo = tmp_path / "sample"
    repo.mkdir()

    (repo / "app.py").write_text(
        "def main():\n    pass\n",
        encoding="utf-8",
    )

    generated = repo / "__pycache__"
    generated.mkdir()

    (generated / "generated.py").write_text(
        "def ignored():\n    pass\n",
        encoding="utf-8",
    )

    result = index_python_repository(repo, "sample")

    assert result["files_scanned"] == 1
    assert result["records_added"] == 1


def test_reuses_existing_evidence_index(tmp_path):
    from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex

    repo = tmp_path / "sample"
    repo.mkdir()

    (repo / "app.py").write_text(
        "def calculate():\n    return 42\n",
        encoding="utf-8",
    )

    existing_index = EvidenceIndex()

    result = index_python_repository(
        repo,
        "sample",
        index=existing_index,
    )

    assert result["index"] is existing_index
    assert len(existing_index) == 1


def test_repository_inside_excluded_named_parent_is_indexed(tmp_path):
    repo = tmp_path / ".venv" / "workspace" / "sample"
    repo.mkdir(parents=True)

    (repo / "app.py").write_text(
        "def main():\n    return True\n",
        encoding="utf-8",
    )

    result = index_python_repository(repo, "sample")

    assert result["files_scanned"] == 1
    assert result["records_added"] == 1


def test_indexing_continues_after_file_read_error(tmp_path, monkeypatch):
    import ai_interviewer.repository.repository_indexer as indexer

    repo = tmp_path / "sample"
    repo.mkdir()

    (repo / "a_bad.py").write_text("def broken(): pass\n", encoding="utf-8")
    (repo / "b_good.py").write_text("def working(): pass\n", encoding="utf-8")

    original_parser = indexer.parse_python_file

    def parser_with_read_error(repo_root, repo_name, file_path):
        if Path(file_path).name == "a_bad.py":
            raise OSError("Simulated file read failure")

        return original_parser(repo_root, repo_name, file_path)

    monkeypatch.setattr(indexer, "parse_python_file", parser_with_read_error)

    result = indexer.index_python_repository(repo, "sample")

    assert result["files_scanned"] == 2
    assert result["records_added"] == 1
    assert len(result["errors"]) == 1
    assert result["errors"][0]["path"] == "a_bad.py"
    assert "Simulated file read failure" in result["errors"][0]["error"]
