import ast
from pathlib import Path

from ai_interviewer.evidence_layer.evidence_index import EvidenceRecord


class PythonRepositoryParser(ast.NodeVisitor):
    """Extract structured source evidence from Python files."""

    def __init__(self, repo_name: str, relative_path: str):
        self.repo_name = repo_name
        self.relative_path = relative_path.replace("\\", "/")

        path = Path(self.relative_path)
        self.is_test_file = (
            path.name.startswith("test_")
            or path.name.endswith("_test.py")
            or "tests" in path.parts
            or "test" in path.parts
        )

        self.records = []
        self.call_edges = []
        self.scope_stack = []
        self.source_lines = []

    def _qualified_name(self, name: str) -> str:
        parts = [scope_name for _, scope_name in self.scope_stack]
        parts.append(name)
        return ".".join(parts)

    @staticmethod
    def _signature(node):
        return {
            "arguments": ast.unparse(node.args),
            "return_annotation": (
                ast.unparse(node.returns)
                if node.returns is not None
                else None
            ),
            "async": isinstance(node, ast.AsyncFunctionDef),
        }

    def _extract(self, node, symbol_type, name):
        decorators = getattr(node, "decorator_list", [])

        start_line = min(
            [node.lineno] + [item.lineno for item in decorators]
        )
        end_line = getattr(node, "end_lineno", node.lineno)

        excerpt = "\n".join(
            self.source_lines[start_line - 1:end_line]
        )

        metadata = {
            "docstring": ast.get_docstring(node),
            "decorators": [
                ast.unparse(item) for item in decorators
            ],
        }

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            metadata["signature"] = self._signature(node)

        self.records.append(
            EvidenceRecord(
                repo=self.repo_name,
                path=self.relative_path,
                evidence_type="test" if self.is_test_file else "source",
                symbol=name,
                symbol_type=symbol_type,
                start_line=start_line,
                end_line=end_line,
                language="python",
                excerpt=excerpt,
                extraction_method="python_ast",
                metadata=metadata,
            )
        )

    def _extract_import(self, node, module, imported_name, local_name, level):
        start_line = node.lineno
        end_line = getattr(node, "end_lineno", start_line)

        excerpt = "\n".join(
            self.source_lines[start_line - 1:end_line]
        )

        symbol = (
            f"{module}.{imported_name}"
            if imported_name
            else module
        )

        self.records.append(
            EvidenceRecord(
                repo=self.repo_name,
                path=self.relative_path,
                evidence_type="source",
                symbol=symbol,
                symbol_type="module",
                start_line=start_line,
                end_line=end_line,
                language="python",
                excerpt=excerpt,
                extraction_method="python_ast",
                metadata={
                    "kind": "import",
                    "module": module,
                    "imported_name": imported_name,
                    "local_name": local_name,
                    "level": level,
                },
            )
        )

    def visit_Import(self, node):
        for alias in node.names:
            local_name = alias.asname or alias.name.split(".")[0]

            self._extract_import(
                node=node,
                module=alias.name,
                imported_name=None,
                local_name=local_name,
                level=0,
            )

    def visit_ImportFrom(self, node):
        module = ("." * node.level) + (node.module or "")

        for alias in node.names:
            self._extract_import(
                node=node,
                module=module,
                imported_name=alias.name,
                local_name=alias.asname or alias.name,
                level=node.level,
            )

    def _visit_function(self, node):
        if self.is_test_file and node.name.startswith("test_"):
            symbol_type = "test"
        elif self.scope_stack and self.scope_stack[-1][0] == "class":
            symbol_type = "method"
        else:
            symbol_type = "function"

        qualified_name = self._qualified_name(node.name)
        self._extract(node, symbol_type, qualified_name)

        self.scope_stack.append(("function", node.name))
        try:
            self.generic_visit(node)
        finally:
            self.scope_stack.pop()

    def visit_ClassDef(self, node):
        qualified_name = self._qualified_name(node.name)
        self._extract(node, "class", qualified_name)

        self.scope_stack.append(("class", node.name))
        try:
            self.generic_visit(node)
        finally:
            self.scope_stack.pop()

    def visit_FunctionDef(self, node):
        self._visit_function(node)

    def visit_AsyncFunctionDef(self, node):
        self._visit_function(node)

    def parse(self, source: str):
        self.records = []
        self.call_edges = []
        self.scope_stack = []
        self.source_lines = source.splitlines()

        tree = ast.parse(
            source,
            filename=self.relative_path,
            type_comments=True,
        )

        self.visit(tree)
        self.call_edges = _extract_python_call_edges(
            tree=tree,
            source=source,
            repo_name=self.repo_name,
            relative_path=self.relative_path,
        )
        return list(self.records)


def _extract_python_call_edges(tree, source, repo_name, relative_path):
    """Extract static call edges without executing repository code."""

    class CallVisitor(ast.NodeVisitor):
        def __init__(self):
            self.scope_stack = []
            self.edges = []

        def _visit_outer_expressions(self, node):
            for decorator in getattr(node, "decorator_list", []):
                self.visit(decorator)

            arguments = getattr(node, "args", None)
            if arguments is not None:
                for default in arguments.defaults:
                    self.visit(default)
                for default in arguments.kw_defaults:
                    if default is not None:
                        self.visit(default)

            if getattr(node, "returns", None) is not None:
                self.visit(node.returns)

        def visit_FunctionDef(self, node):
            self._visit_outer_expressions(node)
            self.scope_stack.append(node.name)
            try:
                for statement in node.body:
                    self.visit(statement)
            finally:
                self.scope_stack.pop()

        def visit_AsyncFunctionDef(self, node):
            self.visit_FunctionDef(node)

        def visit_ClassDef(self, node):
            for decorator in node.decorator_list:
                self.visit(decorator)
            for base in node.bases:
                self.visit(base)
            for keyword in node.keywords:
                self.visit(keyword.value)

            self.scope_stack.append(node.name)
            try:
                for statement in node.body:
                    self.visit(statement)
            finally:
                self.scope_stack.pop()

        def visit_Call(self, node):
            caller = ".".join(self.scope_stack) if self.scope_stack else "<module>"
            try:
                callee = ast.unparse(node.func)
            except (ValueError, TypeError):
                callee = None

            expression = ast.get_source_segment(source, node)
            self.edges.append({
                "caller": caller,
                "callee": callee,
                "path": relative_path,
                "line": node.lineno,
                "end_line": getattr(node, "end_lineno", node.lineno),
                "language": "python",
                "expression": expression,
                "resolution": "unresolved",
                "repo": repo_name,
            })
            self.generic_visit(node)

    visitor = CallVisitor()
    visitor.visit(tree)

    return sorted(
        visitor.edges,
        key=lambda edge: (
            edge["path"], edge["line"], edge["caller"], edge["callee"] or "",
        ),
    )


def parse_python_file(repo_root, repo_name, file_path):
    repo_root = Path(repo_root).resolve(strict=True)
    file_path = Path(file_path).resolve(strict=True)

    if not repo_root.is_dir():
        raise ValueError("Repository root must be a directory.")

    if not file_path.is_file():
        raise ValueError("Source path must be a file.")

    if not file_path.is_relative_to(repo_root):
        raise ValueError("File is outside the repository root.")

    if file_path.suffix != ".py":
        raise ValueError("Only Python files are supported.")

    relative_path = file_path.relative_to(repo_root).as_posix()
    source = file_path.read_text(encoding="utf-8")

    parser = PythonRepositoryParser(repo_name, relative_path)
    records = parser.parse(source)
    return records


def parse_python_file_with_result(repo_root, repo_name, file_path):
    """Parse a Python file and return records together with call edges."""

    repo_root = Path(repo_root).resolve(strict=True)
    file_path = Path(file_path).resolve(strict=True)

    if not repo_root.is_dir():
        raise ValueError("Repository root must be a directory.")
    if not file_path.is_file():
        raise ValueError("Source path must be a file.")
    if not file_path.is_relative_to(repo_root):
        raise ValueError("File is outside the repository root.")
    if file_path.suffix != ".py":
        raise ValueError("Only Python files are supported.")

    relative_path = file_path.relative_to(repo_root).as_posix()
    source = file_path.read_text(encoding="utf-8")

    parser = PythonRepositoryParser(repo_name, relative_path)
    records = parser.parse(source)

    return {
        "records": records,
        "call_edges": list(parser.call_edges),
        "errors": [],
        "path": relative_path,
        "language": "python",
    }


