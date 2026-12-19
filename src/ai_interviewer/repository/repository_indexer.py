from pathlib import Path

from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex
from ai_interviewer.repository.python_parser import (
    PythonRepositoryParser,
    parse_python_file,
    parse_python_file_with_result,
)
from ai_interviewer.repository.tree_sitter_parser import (
    parse_tree_sitter_source,
    parse_tree_sitter_source_with_result,
)


EXCLUDED_DIRECTORIES = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".pytest_cache",
    "dist",
    "build",
}


def discover_python_files(repo_root):
    """Discover Python files while excluding generated directories."""

    root = Path(repo_root).resolve(strict=True)

    if not root.is_dir():
        raise ValueError("Repository root must be a directory.")

    for path in sorted(root.rglob("*.py")):
        relative_path = path.relative_to(root)

        if any(part in EXCLUDED_DIRECTORIES for part in relative_path.parts[:-1]):
            continue

        if path.is_file():
            yield path


def _is_test_file(relative_path):
    """Match the test-file classification used by PythonRepositoryParser."""

    path = Path(relative_path)

    return (
        path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or "tests" in path.parts
        or "test" in path.parts
    )


def index_python_repository(repo_root, repo_name, index=None):
    """Parse a repository and add extracted records to an EvidenceIndex."""

    root = Path(repo_root).resolve(strict=True)

    if index is None:
        index = EvidenceIndex()

    files_scanned = 0
    records_added = 0
    files = []
    errors = []
    call_edges = []

    for file_path in discover_python_files(root):
        files_scanned += 1
        relative_path = file_path.relative_to(root).as_posix()

        try:
            records = parse_python_file(
                repo_root=root,
                repo_name=repo_name,
                file_path=file_path,
            )

            source = file_path.read_text(encoding="utf-8")
            parser = PythonRepositoryParser(repo_name, relative_path)
            parser.parse(source)
            call_edges.extend(parser.call_edges)

            for record in records:
                index.add(record)
                records_added += 1

            files.append({
                "path": relative_path,
                "evidence_type": (
                    "test" if _is_test_file(relative_path) else "source"
                ),
                "language": "python",
            })

        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as exc:
            errors.append({
                "path": relative_path,
                "error": str(exc),
            })

    return {
        "index": index,
        "files_scanned": files_scanned,
        "records_added": records_added,
        "files": files,
        "errors": errors,
        "call_edges": sorted(
            call_edges,
            key=lambda edge: (
                edge["path"], edge["line"], edge["caller"], edge["callee"] or "",
            ),
        ),
    }


# File extensions supported by the multi-language repository indexer.
SOURCE_LANGUAGE_BY_EXTENSION = {
    ".py": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".java": "java",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
}


def discover_source_files(repo_root):
    """Discover supported source files, excluding generated directories."""
    root = Path(repo_root).resolve(strict=True)

    if not root.is_dir():
        raise ValueError("Repository root must be a directory.")

    for path in sorted(root.rglob("*")):
        relative_path = path.relative_to(root)

        if any(
            part in EXCLUDED_DIRECTORIES
            for part in relative_path.parts[:-1]
        ):
            continue

        if path.is_symlink() or path.suffix.lower() not in SOURCE_LANGUAGE_BY_EXTENSION:
            continue

        try:
            resolved_path = path.resolve(strict=True)
        except OSError:
            continue

        # Repositories are untrusted input. Do not follow links to files
        # outside the submitted repository while indexing source text.
        if resolved_path.is_relative_to(root) and resolved_path.is_file():
            yield resolved_path


def _is_multilanguage_test_file(relative_path):
    """Identify common test and specification file naming conventions."""
    path = Path(relative_path.replace("\\", "/"))
    name = path.name.lower()

    return (
        any(
            part.lower() in {"test", "tests", "__tests__", "spec", "specs"}
            for part in path.parts
        )
        or name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def index_repository(repo_root, repo_name, index=None):
    """Index supported Python, JavaScript, Java and C++ source files."""
    root = Path(repo_root).resolve(strict=True)

    if not root.is_dir():
        raise ValueError("Repository root must be a directory.")

    if index is None:
        index = EvidenceIndex()

    files_scanned = 0
    records_added = 0
    files = []
    errors = []
    call_edges = []

    for file_path in discover_source_files(root):
        files_scanned += 1
        relative_path = file_path.relative_to(root).as_posix()
        language = SOURCE_LANGUAGE_BY_EXTENSION[file_path.suffix.lower()]

        try:
            if language == "python":
                parse_result = parse_python_file_with_result(
                    repo_root=root,
                    repo_name=repo_name,
                    file_path=file_path,
                )
                records = parse_result["records"]
                call_edges.extend(parse_result["call_edges"])
            else:
                source = file_path.read_text(encoding="utf-8")
                parse_result = parse_tree_sitter_source_with_result(
                    source=source,
                    repo_name=repo_name,
                    relative_path=relative_path,
                    language=language,
                )
                records = parse_result["records"]
                call_edges.extend(parse_result["call_edges"])

            for record in records:
                index.add(record)
                records_added += 1

            files.append({
                "path": relative_path,
                "evidence_type": (
                    "test"
                    if _is_multilanguage_test_file(relative_path)
                    else "source"
                ),
                "language": language,
            })

        except (OSError, SyntaxError, UnicodeDecodeError, ValueError) as exc:
            errors.append({
                "path": relative_path,
                "error": str(exc),
            })

    return {
        "index": index,
        "files_scanned": files_scanned,
        "records_added": records_added,
        "files": files,
        "errors": errors,
        "call_edges": sorted(
            call_edges,
            key=lambda edge: (
                edge["path"], edge["line"], edge["caller"], edge["callee"] or "",
            ),
        ),
    }


