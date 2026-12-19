from pathlib import Path

import pytest

from ai_interviewer.repository.python_parser import (
    PythonRepositoryParser,
    parse_python_file,
)


def test_extracts_class_and_method():
    source = '''
class Store:
    def save(self, item):
        return item
'''

    parser = PythonRepositoryParser("repo", "store.py")
    records = parser.parse(source)

    assert len(records) == 2
    assert records[0].symbol == "Store"
    assert records[0].symbol_type == "class"
    assert records[1].symbol == "Store.save"
    assert records[1].symbol_type == "method"


def test_extracts_nested_function():
    source = '''
def outer():
    def inner():
        return True
    return inner()
'''

    parser = PythonRepositoryParser("repo", "module.py")
    records = parser.parse(source)

    assert len(records) == 2
    assert records[0].symbol == "outer"
    assert records[1].symbol == "outer.inner"
    assert records[1].symbol_type == "function"


def test_extracts_async_function():
    source = '''
async def fetch_data(url: str) -> dict:
    return {}
'''

    parser = PythonRepositoryParser("repo", "api.py")
    records = parser.parse(source)

    metadata = records[0].metadata

    assert records[0].symbol == "fetch_data"
    assert metadata["signature"]["async"] is True
    assert metadata["signature"]["return_annotation"] == "dict"


def test_extracts_decorator_and_docstring():
    source = '''
@staticmethod
def calculate(value):
    """Calculate a value."""
    return value * 2
'''

    parser = PythonRepositoryParser("repo", "maths.py")
    records = parser.parse(source)

    record = records[0]

    assert record.start_line == 2
    assert record.metadata["decorators"] == ["staticmethod"]
    assert record.metadata["docstring"] == "Calculate a value."


def test_identifies_test_functions():
    source = '''
def helper():
    pass

def test_something():
    assert True
'''

    parser = PythonRepositoryParser("repo", "tests/test_example.py")
    records = parser.parse(source)

    assert records[0].evidence_type == "test"
    assert records[0].symbol_type == "function"

    assert records[1].evidence_type == "test"
    assert records[1].symbol_type == "test"


def test_repeated_parse_does_not_duplicate_records():
    source = '''
def calculate():
    return 10
'''

    parser = PythonRepositoryParser("repo", "maths.py")

    first = parser.parse(source)
    second = parser.parse(source)

    assert len(first) == 1
    assert len(second) == 1


def test_parse_python_file(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    source_file = repo / "example.py"
    source_file.write_text(
        "def hello():\n    return 'world'\n",
        encoding="utf-8",
    )

    records = parse_python_file(repo, "demo", source_file)

    assert len(records) == 1
    assert records[0].repo == "demo"
    assert records[0].path == "example.py"


def test_rejects_file_outside_repository(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    outside_file = tmp_path / "outside.py"
    outside_file.write_text("x = 1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="outside"):
        parse_python_file(repo, "demo", outside_file)


def test_extracts_python_call_edges_with_caller_scope():
    source = '''
outside()

class Store:
    def save(self, item):
        validate(item)
        return helper(item)
'''

    parser = PythonRepositoryParser("repo", "store.py")
    parser.parse(source)

    assert [edge["caller"] for edge in parser.call_edges] == [
        "<module>",
        "Store.save",
        "Store.save",
    ]
    assert [edge["callee"] for edge in parser.call_edges] == [
        "outside",
        "validate",
        "helper",
    ]
    assert all(edge["resolution"] == "unresolved" for edge in parser.call_edges)


def test_rejects_non_python_file(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    text_file = repo / "readme.txt"
    text_file.write_text("hello", encoding="utf-8")

    with pytest.raises(ValueError, match="Only Python"):
        parse_python_file(repo, "demo", text_file)
