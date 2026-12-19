import json
import re
import tomllib
import posixpath
from pathlib import Path, PurePosixPath

from ai_interviewer.repository.repository_indexer import index_repository


class ProjectUnderstandingEngine:
    """Build a deterministic, evidence-backed repository profile."""

    SCHEMA_VERSION = "2.0"

    SOURCE_EXTENSIONS = (
        ".py", ".js", ".mjs", ".cjs",
        ".java", ".cpp", ".cc", ".cxx",
        ".h", ".hh", ".hpp", ".hxx",
    )

    def analyze(
        self,
        repo_root,
        repo_name: str,
        indexed_result: dict | None = None,
    ) -> dict:
        if not isinstance(repo_name, str) or not repo_name.strip():
            raise ValueError("repo_name must be a non-empty string.")

        result = indexed_result
        if result is None:
            result = index_repository(
                repo_root=repo_root,
                repo_name=repo_name,
            )
        elif not isinstance(result, dict) or not {
            "index", "files", "files_scanned",
            "records_added", "errors", "call_edges",
        }.issubset(result):
            raise ValueError("indexed_result is missing required indexing fields.")

        records_by_path = {}
        for record in result["index"].get_all():
            records_by_path.setdefault(record.path, []).append(record)

        modules = []
        dependencies = []
        languages = set()

        indexed_paths = {
            file_info["path"] for file_info in result["files"]
        }

        for file_info in sorted(
            result["files"],
            key=lambda item: item["path"],
        ):
            path = file_info["path"]
            language = file_info["language"]
            languages.add(language)

            module_records = sorted(
                records_by_path.get(path, []),
                key=lambda record: (
                    record.start_line,
                    record.end_line,
                    record.symbol or "",
                    record.symbol_type or "",
                ),
            )

            symbols = []

            for record in module_records:
                metadata = (
                    record.metadata
                    if isinstance(record.metadata, dict)
                    else {}
                )

                symbol = {
                    "name": record.symbol,
                    "type": record.symbol_type,
                    "evidence_type": record.evidence_type,
                    "language": record.language,
                    "start_line": record.start_line,
                    "end_line": record.end_line,
                    "excerpt": record.excerpt,
                    "extraction_method": record.extraction_method,
                    "docstring": (
                        metadata.get("docstring")
                        if isinstance(metadata.get("docstring"), str)
                        else None
                    ),
                    "signature": (
                        metadata.get("signature")
                        if isinstance(metadata.get("signature"), dict)
                        else None
                    ),
                    "metadata": metadata,
                }
                symbols.append(symbol)

                if metadata.get("kind") == "import":
                    dependency = self._build_dependency(
                        importer=path,
                        metadata=metadata,
                        indexed_paths=indexed_paths,
                    )
                    dependencies.append(dependency)

            modules.append({
                "path": path,
                "evidence_type": file_info["evidence_type"],
                "language": language,
                "symbols": symbols,
            })

        dependencies.sort(
            key=lambda item: (
                item["importer"],
                item["module"],
                item["imported_name"] or "",
                item["local_name"] or "",
            )
        )

        # Separate production architecture from test dependencies.
        # Multiple imported names between the same files count as one edge.
        module_paths = sorted(indexed_paths)

        module_evidence_types = {
            item["path"]: item["evidence_type"]
            for item in result["files"]
        }

        internal_dependencies = [
            item for item in dependencies
            if item["status"] == "internal"
            and item["resolved_path"] is not None
        ]

        graph_edges = sorted({
            (item["importer"], item["resolved_path"])
            for item in internal_dependencies
            if module_evidence_types.get(item["importer"]) != "test"
            and module_evidence_types.get(item["resolved_path"]) != "test"
        })

        test_graph_edges = sorted({
            (item["importer"], item["resolved_path"])
            for item in internal_dependencies
            if module_evidence_types.get(item["importer"]) == "test"
        })

        incoming = {module: 0 for module in module_paths}
        outgoing = {module: 0 for module in module_paths}

        for importer, target in graph_edges:
            outgoing[importer] += 1
            incoming[target] += 1

        module_metrics = [
            {
                "path": module,
                "incoming_dependencies": incoming[module],
                "outgoing_dependencies": outgoing[module],
            }
            for module in module_paths
            if module_evidence_types.get(module) != "test"
        ]

        module_metrics.sort(
            key=lambda item: (
                -item["incoming_dependencies"],
                -item["outgoing_dependencies"],
                item["path"],
            )
        )

        external_modules = sorted({
            item["module"]
            for item in dependencies
            if item["status"] == "external"
            and item["module"]
        })

        architecture = {
            "module_count": len(module_paths),
            "unique_internal_edges": len(graph_edges),
            "external_dependency_count": len(external_modules),
            "dependency_edges": [
                {"source": source, "target": target}
                for source, target in graph_edges
            ],
            "test_dependency_edges": [
                {"source": source, "target": target}
                for source, target in test_graph_edges
            ],
            "test_dependency_edge_count": len(test_graph_edges),
            "module_metrics": module_metrics,
            "external_dependencies": external_modules,
        }

        entry_points, operational_commands = self._detect_entry_points(
            repo_root
        )

        language_list = sorted(languages)
        repository_language = (
            language_list[0]
            if len(language_list) == 1
            else "mixed" if language_list else "unknown"
        )

        return {
            "schema_version": self.SCHEMA_VERSION,
            "repository": {
                "name": repo_name,
                "language": repository_language,
                "languages": language_list,
            },
            "analysis": {
                "files_scanned": result["files_scanned"],
                "records_extracted": result["records_added"],
                "modules_analyzed": len(modules),
                "dependencies_extracted": len(dependencies),
                "errors": sorted(
                    result["errors"],
                    key=lambda error: (
                        error.get("path", ""),
                        error.get("error", ""),
                    ),
                ),
            },
            "modules": modules,
            "dependencies": dependencies,
            "architecture": architecture,
            "call_graph": {
                "edges": result["call_edges"],
                "edge_count": len(result["call_edges"]),
            },
            "entry_points": entry_points,
            "operational_commands": operational_commands,
        }

    @staticmethod
    def _detect_entry_points(repo_root):
        root = Path(repo_root).resolve()
        entry_points = []
        operational_commands = []

        def read_file(relative_path):
            path = root / relative_path
            if not path.is_file() or not path.resolve().is_relative_to(root):
                return None
            try:
                return path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                return None

        # Python package entry points declared in pyproject.toml.
        pyproject_text = read_file("pyproject.toml")
        if pyproject_text:
            try:
                project_config = tomllib.loads(pyproject_text)
            except tomllib.TOMLDecodeError:
                project_config = {}

            scripts = (
                project_config.get("project", {}).get("scripts", {})
            )

            for command, target in sorted(scripts.items()):
                if not isinstance(target, str):
                    continue

                entry_points.append({
                    "kind": "console_script",
                    "name": command,
                    "target": target,
                    "source": "pyproject.toml",
                    "evidence": target,
                })
                operational_commands.append({
                    "name": command,
                    "command": command,
                    "source": "pyproject.toml",
                })

        # Python module execution entry point.
        main_module = read_file("selfchat/__main__.py")
        if main_module is None:
            main_candidates = sorted(root.glob("*/__main__.py"))
            if main_candidates:
                relative = main_candidates[0].relative_to(root).as_posix()
                main_module = read_file(relative)
            else:
                relative = None
        else:
            relative = "selfchat/__main__.py"

        if main_module is not None and relative is not None:
            package_path = PurePosixPath(relative).parent
            module_name = package_path.as_posix().replace("/", ".")

            entry_points.append({
                "kind": "python_module",
                "name": module_name or "__main__",
                "target": relative,
                "source": relative,
                "evidence": main_module.strip(),
            })

            if module_name:
                operational_commands.append({
                    "name": "run_module",
                    "command": f"python -m {module_name}",
                    "source": relative,
                })

        # Browser entry point declared by an HTML module script.
        html_files = sorted(root.glob("*.html"))
        for html_path in html_files:
            html_text = read_file(html_path.name)
            if not html_text:
                continue

            for match in re.finditer(
                r'<script\b(?=[^>]*\btype\s*=\s*["\']module["\'])'
                r'[^>]*\bsrc\s*=\s*["\']([^"\']+)["\'][^>]*>',
                html_text,
                flags=re.IGNORECASE,
            ):
                target = match.group(1)
                entry_points.append({
                    "kind": "browser_module",
                    "name": html_path.name,
                    "target": target,
                    "source": html_path.name,
                    "evidence": match.group(0),
                })

        # Package scripts are operational commands, not automatically
        # application startup entry points.
        package_text = read_file("package.json")
        if package_text:
            try:
                package_config = json.loads(package_text)
            except (json.JSONDecodeError, TypeError):
                package_config = {}

            scripts = package_config.get("scripts", {})
            if isinstance(scripts, dict):
                for command, target in sorted(scripts.items()):
                    if isinstance(target, str):
                        operational_commands.append({
                            "name": command,
                            "command": target,
                            "source": "package.json",
                        })

        entry_points.sort(
            key=lambda item: (
                item["kind"],
                item["source"],
                item["target"],
            )
        )

        operational_commands.sort(
            key=lambda item: item["name"]
        )

        return entry_points, operational_commands

    @classmethod
    def _build_dependency(
        cls,
        importer: str,
        metadata: dict,
        indexed_paths: set,
    ) -> dict:
        module = metadata.get("module")
        imported_name = metadata.get("imported_name")
        local_name = metadata.get("local_name")

        resolved_path = None
        status = "unresolved"

        if isinstance(module, str) and module.startswith("."):
            resolved_path = cls._resolve_relative_import(
                importer,
                module,
                indexed_paths,
            )
            status = "internal" if resolved_path else "unresolved"
        elif isinstance(module, str) and module:
            if importer.endswith(".py"):
                resolved_path = cls._resolve_absolute_python_import(
                    module,
                    indexed_paths,
                )
                status = "internal" if resolved_path else "external"
            else:
                status = "external"

        return {
            "importer": importer,
            "module": module,
            "imported_name": imported_name,
            "local_name": local_name,
            "resolved_path": resolved_path,
            "status": status,
        }

    @staticmethod
    def _resolve_absolute_python_import(module, indexed_paths):
        module_path = module.replace(".", "/").strip("/")

        if not module_path:
            return None

        candidates = [
            module_path + ".py",
            posixpath.join(module_path, "__init__.py"),
        ]

        for candidate in candidates:
            if candidate in indexed_paths:
                return candidate

        return None

    @classmethod
    def _resolve_relative_import(
        cls,
        importer: str,
        module: str,
        indexed_paths: set,
    ):
        base = posixpath.normpath(
            posixpath.join(posixpath.dirname(importer), module)
        )

        candidates = [base]

        if not PurePosixPath(base).suffix:
            candidates.extend(
                base + extension
                for extension in cls.SOURCE_EXTENSIONS
            )
            candidates.extend(
                posixpath.join(base, "index" + extension)
                for extension in (".js", ".mjs", ".cjs")
            )

        for candidate in candidates:
            if candidate in indexed_paths:
                return candidate

        return None


