"""Tree-sitter based extraction of structured repository evidence."""

from pathlib import Path

from tree_sitter import Parser
from tree_sitter_language_pack import get_language

from ai_interviewer.evidence_layer.evidence_index import EvidenceRecord


SUPPORTED_LANGUAGES = {
    "javascript": {
        "classes": {"class_declaration"},
        "functions": {
            "function_declaration",
            "generator_function_declaration",
            "arrow_function",
        },
        "methods": {"method_definition"},
    },
    "java": {
        "classes": {"class_declaration", "interface_declaration", "enum_declaration"},
        "functions": {"method_declaration", "constructor_declaration"},
        "methods": {"method_declaration", "constructor_declaration"},
    },
    "cpp": {
        "classes": {"class_specifier", "struct_specifier"},
        "functions": {"function_definition"},
        "methods": {"function_definition"},
    },
}

TEST_PATH_MARKERS = {
    "test",
    "tests",
    "__tests__",
    "spec",
    "specs",
}


def _is_test_file(relative_path):
    path = Path(relative_path.replace("\\", "/"))
    name = path.name.lower()

    return (
        any(part.lower() in TEST_PATH_MARKERS for part in path.parts)
        or name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def _walk(node):
    """Yield a syntax-tree node and all descendants."""
    yield node
    for child in node.children:
        yield from _walk(child)


def _first_identifier(node):
    """Find the first identifier within a declarator subtree."""
    identifier_types = {
        "identifier",
        "field_identifier",
        "type_identifier",
        "property_identifier",
    }

    for candidate in _walk(node):
        if candidate.type in identifier_types and not candidate.children:
            return candidate

    return None


def _symbol_name(node, language):
    """Extract a declaration name, including C++ declarator names."""
    name_node = node.child_by_field_name("name")

    if name_node is not None:
        return name_node.text.decode("utf-8", errors="replace")

    if language == "cpp":
        declarator = node.child_by_field_name("declarator")
        if declarator is not None:
            candidate = _first_identifier(declarator)
            if candidate is not None:
                return candidate.text.decode("utf-8", errors="replace")

    # Grammar fallback: inspect direct children before descending.
    for child in node.children:
        if child.type in {
            "identifier",
            "type_identifier",
            "field_identifier",
            "property_identifier",
        }:
            return child.text.decode("utf-8", errors="replace")

    return None




def _javascript_arrow_context(node):
    """Identify named arrow functions and recognised test callbacks."""
    parent = node.parent

    if parent is None:
        return None, False

    if parent.type == "variable_declarator":
        name_node = parent.child_by_field_name("name")
        if name_node is not None:
            return name_node.text.decode("utf-8", errors="replace"), False

    if parent.type == "pair":
        key_node = parent.child_by_field_name("key")
        if key_node is not None:
            return key_node.text.decode("utf-8", errors="replace"), False

    if parent.type == "arguments":
        call = parent.parent
        if call is not None and call.type == "call_expression":
            function_node = call.child_by_field_name("function")
            function_name = (
                function_node.text.decode("utf-8", errors="replace")
                if function_node is not None else ""
            )
            function_name = function_name.split(".")[-1]

            if function_name in {"test", "it", "specify"}:
                for argument in parent.named_children:
                    if argument.type == "string":
                        description = argument.text.decode(
                            "utf-8", errors="replace"
                        ).strip()

                        if len(description) >= 2 and description[0] in {"'", '"', "`"}:
                            description = description[1:-1].strip()

                        if description:
                            return description, True

    return None, False

def _parameter_text(node):
    """Return the source text for a declaration's parameter list."""
    parameter_types = {
        "formal_parameters",
        "parameters",
        "parameter_list",
    }

    for candidate in _walk(node):
        if candidate.type in parameter_types:
            return candidate.text.decode("utf-8", errors="replace")

    return None


def _line_excerpt(source_lines, start_line, end_line):
    return "\n".join(source_lines[start_line - 1:end_line])


def _extract_tree_sitter_call_edges(tree, source, repo_name, relative_path, language):
    """Extract conservative syntactic calls for JavaScript, Java and C++."""

    rules = SUPPORTED_LANGUAGES[language]
    edges = []

    def visit(node, scopes):
        node_type = node.type

        if node_type in rules["classes"]:
            name = _symbol_name(node, language)
            if name:
                child_scopes = scopes + [name]
            else:
                child_scopes = scopes

            for child in node.children:
                visit(child, child_scopes)
            return

        if node_type in (rules["functions"] | rules["methods"]):
            if language == "javascript" and node_type == "arrow_function":
                name, _ = _javascript_arrow_context(node)
            else:
                name = _symbol_name(node, language)

            child_scopes = scopes + [name] if name else scopes
            for child in node.children:
                visit(child, child_scopes)
            return

        call_types = {
            "javascript": {"call_expression"},
            "java": {"method_invocation"},
            "cpp": {"call_expression"},
        }[language]

        if node_type in call_types:
            function_node = node.child_by_field_name("function")
            if function_node is None:
                function_node = node.child_by_field_name("name")
            if function_node is None:
                function_node = next(iter(node.named_children), None)

            callee = (
                function_node.text.decode("utf-8", errors="replace")
                if function_node is not None
                else None
            )
            expression = node.text.decode("utf-8", errors="replace")
            start_line = node.start_point.row + 1

            edges.append({
                "caller": ".".join(scopes) if scopes else "<module>",
                "callee": callee,
                "path": relative_path,
                "line": start_line,
                "end_line": max(start_line, node.end_point.row + 1),
                "language": language,
                "expression": expression,
                "resolution": "unresolved",
                "repo": repo_name,
                "syntax_error": node.has_error,
            })

        for child in node.children:
            visit(child, scopes)

    visit(tree.root_node, [])
    return sorted(
        edges,
        key=lambda edge: (
            edge["path"], edge["line"], edge["caller"], edge["callee"] or "",
        ),
    )


def parse_tree_sitter_source(
    source,
    repo_name,
    relative_path,
    language,
):
    """Extract classes, functions and methods into EvidenceRecord objects."""
    if not isinstance(source, str):
        raise TypeError("source must be a string")

    if not isinstance(repo_name, str) or not repo_name.strip():
        raise ValueError("repo_name must be a non-empty string")

    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ValueError("relative_path must be a non-empty string")

    language = language.lower().strip()

    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language: {language}")

    normalized_path = relative_path.replace("\\", "/")
    path = Path(normalized_path)

    if path.is_absolute() or ".." in path.parts:
        raise ValueError("relative_path must be a safe relative path")

    grammar = get_language(language)
    parser = Parser(grammar)
    source_bytes = source.encode("utf-8")
    tree = parser.parse(source_bytes)

    source_lines = source.splitlines()
    is_test = _is_test_file(normalized_path)
    rules = SUPPORTED_LANGUAGES[language]
    records = []

    def visit(node, scopes):
        node_type = node.type

        if node_type in rules["classes"]:
            name = _symbol_name(node, language)

            if name:
                qualified_name = ".".join(scopes + [name])
                start_line = node.start_point.row + 1
                end_line = max(start_line, node.end_point.row + 1)

                records.append(
                    EvidenceRecord(
                        repo=repo_name,
                        path=normalized_path,
                        evidence_type="test" if is_test else "source",
                        symbol=qualified_name,
                        symbol_type="class",
                        start_line=start_line,
                        end_line=end_line,
                        language=language,
                        excerpt=_line_excerpt(
                            source_lines, start_line, end_line
                        ),
                        extraction_method="tree_sitter",
                        metadata={
                            "node_type": node_type,
                            "syntax_error": node.has_error,
                        },
                    )
                )

                for child in node.children:
                    visit(child, scopes + [name])
                return

        # JavaScript named imports represent module dependencies.
        if language == "javascript" and node_type == "import_statement":
            module_node = next(
                (child for child in node.named_children if child.type == "string"),
                None,
            )

            if module_node is not None:
                module_name = (
                    module_node.text.decode("utf-8", errors="replace")[1:-1]
                )

                for clause in node.named_children:
                    if clause.type != "import_clause":
                        continue

                    for import_group in clause.named_children:
                        if import_group.type != "named_imports":
                            continue

                        for specifier in import_group.named_children:
                            if specifier.type != "import_specifier":
                                continue

                            identifiers = [
                                child for child in specifier.named_children
                                if child.type == "identifier"
                            ]

                            if not identifiers:
                                continue

                            imported_name = identifiers[0].text.decode(
                                "utf-8", errors="replace"
                            )
                            local_name = (
                                identifiers[-1].text.decode(
                                    "utf-8", errors="replace"
                                )
                                if len(identifiers) > 1
                                else imported_name
                            )

                            start_line = node.start_point.row + 1
                            end_line = max(start_line, node.end_point.row + 1)

                            records.append(
                                EvidenceRecord(
                                    repo=repo_name,
                                    path=normalized_path,
                                    evidence_type="source",
                                    symbol=f"{module_name}.{imported_name}",
                                    symbol_type="module",
                                    start_line=start_line,
                                    end_line=end_line,
                                    language=language,
                                    excerpt=_line_excerpt(
                                        source_lines, start_line, end_line
                                    ),
                                    extraction_method="tree_sitter",
                                    metadata={
                                        "kind": "import",
                                        "module": module_name,
                                        "imported_name": imported_name,
                                        "local_name": local_name,
                                        "syntax_error": node.has_error,
                                    },
                                )
                            )

        # Exported JavaScript constants are configuration evidence.
        # Ordinary local variables are intentionally not indexed here.
        if (
            language == "javascript"
            and node_type == "lexical_declaration"
            and node.parent is not None
            and node.parent.type == "export_statement"
        ):
            for declarator in node.named_children:
                if declarator.type != "variable_declarator":
                    continue

                name_node = declarator.child_by_field_name("name")
                if name_node is None or name_node.type != "identifier":
                    continue

                name = name_node.text.decode("utf-8", errors="replace")
                start_line = declarator.start_point.row + 1
                end_line = max(start_line, declarator.end_point.row + 1)

                records.append(
                    EvidenceRecord(
                        repo=repo_name,
                        path=normalized_path,
                        evidence_type="configuration",
                        symbol=name,
                        symbol_type="module",
                        start_line=start_line,
                        end_line=end_line,
                        language=language,
                        excerpt=_line_excerpt(
                            source_lines, start_line, end_line
                        ),
                        extraction_method="tree_sitter",
                        metadata={
                            "node_type": node_type,
                            "declaration_kind": (
                                node.children[0].type
                                if node.children else None
                            ),
                            "syntax_error": declarator.has_error,
                        },
                    )
                )

        if node_type in (rules["functions"] | rules["methods"]):
            is_arrow = (
                language == "javascript"
                and node_type == "arrow_function"
            )

            if is_arrow:
                name, is_test_callback = _javascript_arrow_context(node)
            else:
                name = _symbol_name(node, language)
                is_test_callback = False

            if name:
                if language == "javascript":
                    is_method = (
                        node_type in rules["methods"] and not is_arrow
                    )
                elif language == "java":
                    is_method = node_type in rules["methods"] and bool(scopes)
                else:
                    # C++ function definitions can be free functions or methods.
                    is_method = bool(scopes)

                symbol_type = "method" if is_method else "function"

                if is_test_callback or (
                    is_test and name.lower().startswith(("test", "should"))
                ):
                    symbol_type = "test"

                qualified_name = ".".join(scopes + [name])
                start_line = node.start_point.row + 1
                end_line = max(start_line, node.end_point.row + 1)

                records.append(
                    EvidenceRecord(
                        repo=repo_name,
                        path=normalized_path,
                        evidence_type="test" if is_test else "source",
                        symbol=qualified_name,
                        symbol_type=symbol_type,
                        start_line=start_line,
                        end_line=end_line,
                        language=language,
                        excerpt=_line_excerpt(
                            source_lines, start_line, end_line
                        ),
                        extraction_method="tree_sitter",
                        metadata={
                            "node_type": node_type,
                            "parameters": _parameter_text(node),
                            "syntax_error": node.has_error,
                        },
                    )
                )

        for child in node.children:
            visit(child, scopes)

    visit(tree.root_node, [])

    # Extract executable statements that run directly at JavaScript
    # module scope. Inspecting root children prevents function-body
    # statements from being classified as module-level execution.
    if language == "javascript" and not is_test:
        execution_node_types = {
            "for_statement",
            "for_in_statement",
            "while_statement",
            "do_statement",
            "if_statement",
            "switch_statement",
            "try_statement",
        }

        for node in tree.root_node.named_children:
            node_type = node.type

            is_control_flow = node_type in execution_node_types

            is_top_level_call = (
                node_type == "expression_statement"
                and bool(node.named_children)
                and node.named_children[0].type == "call_expression"
            )

            if not (is_control_flow or is_top_level_call):
                continue

            start_line = node.start_point.row + 1
            end_line = max(start_line, node.end_point.row + 1)

            records.append(
                EvidenceRecord(
                    repo=repo_name,
                    path=normalized_path,
                    evidence_type="source",
                    symbol=f"module_execution:{node_type}:{start_line}",
                    symbol_type="module",
                    start_line=start_line,
                    end_line=end_line,
                    language=language,
                    excerpt=_line_excerpt(
                        source_lines, start_line, end_line
                    ),
                    extraction_method="tree_sitter",
                    metadata={
                        "kind": "execution",
                        "node_type": node_type,
                        "syntax_error": node.has_error,
                    },
                )
            )

    return records


def parse_tree_sitter_source_with_result(
    source,
    repo_name,
    relative_path,
    language,
):
    """Parse Tree-sitter source and return evidence plus call edges."""

    records = parse_tree_sitter_source(
        source=source,
        repo_name=repo_name,
        relative_path=relative_path,
        language=language,
    )

    normalized_path = relative_path.replace("\\", "/")
    grammar = get_language(language.lower().strip())
    parser = Parser(grammar)
    tree = parser.parse(source.encode("utf-8"))

    return {
        "records": records,
        "call_edges": _extract_tree_sitter_call_edges(
            tree=tree,
            source=source,
            repo_name=repo_name,
            relative_path=normalized_path,
            language=language.lower().strip(),
        ),
        "errors": [],
        "path": normalized_path,
        "language": language.lower().strip(),
        "syntax_error": tree.root_node.has_error,
    }


