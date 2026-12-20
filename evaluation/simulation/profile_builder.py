"""Build simulator profiles from competition inputs without running candidate code."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

from ai_interviewer.preparation.competition_input import CandidateInput, load_candidate
from ai_interviewer.repository.repository_indexer import index_repository

from .profile import CandidateProfile, ProjectInfo


_SECTION = re.compile(r"^[A-Z][A-Z /&-]{2,}$")
_PROJECT_SEPARATOR = re.compile(r"\s+(?:-|\|)\s+")
_DOC_CONFIG_NAMES = {"readme", "pyproject.toml", "package.json", "makefile", "cargo.toml", "pom.xml", "build.gradle", "dockerfile", "requirements.txt", "go.mod"}


def _normalize(value: str) -> str:
    return "".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _project_sections(resume: str) -> list[dict]:
    """Read project headings, links, and bullets without assuming a candidate name."""
    lines = resume.splitlines()
    in_projects = False
    projects: list[dict] = []
    current: dict | None = None
    pending_heading: str | None = None
    for line_number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        if _SECTION.fullmatch(stripped):
            if stripped == "PROJECTS":
                in_projects = True
                continue
            if in_projects:
                break
        if not in_projects:
            continue
        if stripped.startswith(("- ", "* ")):
            if current:
                current["claims"].append({"text": stripped[2:].strip(), "line": line_number})
            continue
        if stripped.startswith(("http://", "https://")):
            heading = pending_heading or (current.get("heading", "") if current else "")
            parsed = urlsplit(stripped)
            slug = parsed.path.rstrip("/").split("/")[-1] if parsed.path else ""
            if heading:
                current = {"heading": heading, "url": stripped, "slug": slug, "claims": []}
                projects.append(current)
            pending_heading = None
            continue
        pending_heading = stripped
        if current is not None and current["url"]:
            current = None
    for project in projects:
        separator = _PROJECT_SEPARATOR.search(project["heading"])
        project["name"] = project["heading"][:separator.start()].strip() if separator else project["heading"].strip()
        project["description"] = project["heading"][separator.end():].strip() if separator else ""
    return projects


def _language_summary(indexed: dict) -> str:
    languages = tuple(dict.fromkeys(item["language"] for item in indexed["files"]))
    return ", ".join(languages) if languages else "unknown"


def _record_category(record) -> str:
    if record.metadata.get("kind") == "import":
        return "import"
    parts = Path(record.path).parts
    if any(part.casefold() in {"test", "tests", "spec", "specs", "__tests__"} for part in parts):
        return "test"
    if Path(record.path).name.casefold().startswith("test_") or ".test." in Path(record.path).name.casefold():
        return "test"
    if record.evidence_type == "test" or record.symbol_type == "test":
        return "test"
    if record.symbol_type in {"function", "method", "class"}:
        return "implementation"
    return "source"


def _record_to_unit(record) -> dict:
    return {
        "repo": record.repo,
        "path": record.path,
        "symbol": record.symbol or "",
        "symbol_type": record.symbol_type or "module",
        "start_line": record.start_line,
        "end_line": record.end_line,
        # A bounded index excerpt keeps profile construction light. The source
        # lines are re-read and hash-checked only after a record is selected.
        "excerpt": record.excerpt[:1800],
        "category": _record_category(record),
        "language": record.language or "unknown",
        "metadata": record.metadata,
    }


def _auxiliary_units(root: Path, repo_name: str) -> list[dict]:
    units = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root)
        if any(part in {".git", "node_modules", ".venv", "build", "dist"} for part in relative.parts):
            continue
        name = path.name.casefold()
        stem = path.stem.casefold()
        if name not in _DOC_CONFIG_NAMES and stem != "readme" and path.suffix.casefold() not in {".md", ".toml", ".json", ".yml", ".yaml", ".ini", ".cfg", ".xml"}:
            continue
        try:
            if path.stat().st_size > 32_000:
                continue
            excerpt = path.read_text(encoding="utf-8", errors="replace")[:1800]
        except OSError:
            continue
        category = "documentation" if stem == "readme" or path.suffix.casefold() == ".md" else "configuration"
        units.append({"repo": repo_name, "path": relative.as_posix(), "symbol": path.name,
                      "symbol_type": category, "start_line": 1, "end_line": max(1, len(excerpt.splitlines())),
                      "excerpt": excerpt, "category": category, "language": "text", "metadata": {}})
    return units


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(128 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stable_unit_id(repo: str, commit_sha: str | None, unit: dict) -> str:
    identity = "\0".join((repo, commit_sha or "working-tree", unit["path"], unit.get("symbol", ""),
                           str(unit.get("start_line", 0)), str(unit.get("end_line", 0)),
                           unit.get("category", "source"), unit.get("content_hash", "")))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def build_profile(candidate: CandidateInput, repository_paths: dict[str, str | Path],
                  repository_commits: dict[str, str] | None = None) -> CandidateProfile:
    """Extract resume-linked projects and preserve full syntax-indexed evidence for turn retrieval."""
    resume_projects = _project_sections(candidate.resume_text)
    skills_match = re.search(r"(?ms)^SKILLS\s*\n(.*?)(?=^[A-Z][A-Z /&-]{2,}$|\Z)", candidate.resume_text)
    skills = tuple(line.strip(" -*\t") for line in skills_match.group(1).splitlines() if line.strip()) if skills_match else ()
    projects = []
    repository_commits = repository_commits or {}
    for repo in candidate.repositories:
        root = Path(repository_paths[repo.name]).resolve(strict=True)
        indexed = index_repository(root, repo.name)
        manifest_slug = urlsplit(repo.url).path.rstrip("/").split("/")[-1] if repo.url else repo.name
        aliases = {_normalize(repo.name), _normalize(manifest_slug)}
        aliases.discard("")
        matches = [item for item in resume_projects if _normalize(item["slug"]) in aliases or _normalize(item["name"]) in aliases]
        resume_project = matches[0] if len(matches) == 1 else None
        if resume_project:
            aliases.update({_normalize(resume_project["name"]), _normalize(resume_project["heading"])})
        build = next((item for item in candidate.build_results if item.repo == repo.name), None)
        units = [_record_to_unit(record) for record in indexed["index"].get_all()]
        units.extend(_auxiliary_units(root, repo.name))
        if resume_project:
            units.extend({"repo": repo.name, "path": "resume.txt", "symbol": resume_project["name"],
                          "symbol_type": "resume_claim", "start_line": claim["line"], "end_line": claim["line"],
                          "excerpt": claim["text"], "category": "resume_claim", "language": "text", "metadata": {}}
                         for claim in resume_project["claims"])
        if build:
            for label, path, text in (("build log", build.build_log_path, build.build_log),
                                      ("run output", build.run_output_path, build.run_output)):
                if path and text:
                    excerpt = "\n".join(text.splitlines()[:16])[:1800]
                    units.append({"repo": repo.name, "path": path.relative_to(candidate.root).as_posix(),
                                  "symbol": label, "symbol_type": "build", "start_line": 1,
                                  "end_line": max(1, len(excerpt.splitlines())), "excerpt": excerpt,
                                  "category": "build", "language": "text", "metadata": {"status": build.status}})
        build_facts = tuple(filter(None, [
            f"Build status: {build.status}; exit code: {build.build_exit_code}." if build else None,
            f"Run exit code: {build.run_exit_code}." if build and build.run_exit_code is not None else None,
        ]))
        source_hashes = {}
        for file_info in indexed["files"]:
            source_path = root / file_info["path"]
            try:
                source_hashes[file_info["path"]] = _hash_file(source_path)
            except OSError as exc:
                indexed["errors"].append({"path": file_info["path"], "error": f"hash failed: {exc}"})
        # Hash selected documentation/configuration units too. Build/resume
        # inputs live outside the imported repository and are labelled apart.
        for unit in units:
            if unit["path"] in source_hashes or unit["category"] in {"build", "resume_claim"}:
                continue
            source_path = (root / unit["path"]).resolve()
            try:
                if source_path.is_relative_to(root) and source_path.is_file():
                    source_hashes[unit["path"]] = _hash_file(source_path)
            except OSError as exc:
                indexed["errors"].append({"path": unit["path"], "error": f"hash failed: {exc}"})
        unique_units = {}
        for unit in units:
            if unit["path"] in source_hashes:
                unit["content_hash"] = source_hashes[unit["path"]]
            unit["repository_commit"] = repository_commits.get(repo.name)
            unit["evidence_id"] = _stable_unit_id(repo.name, repository_commits.get(repo.name), unit)
            if unit.get("category") in {"documentation", "configuration"} and unit["path"] in source_hashes:
                unit["content_hash"] = source_hashes[unit["path"]]
                unit["evidence_id"] = _stable_unit_id(repo.name, repository_commits.get(repo.name), unit)
            unique_units.setdefault(unit["evidence_id"], unit)
        indexing_status = ("failed" if not indexed["files"] and indexed["errors"]
                           else "partial" if indexed["errors"] else "complete")
        projects.append(ProjectInfo(
            name=resume_project["name"] if resume_project else repo.name,
            repository=repo.name,
            language=_language_summary(indexed),
            build_status=build.status if build else "unknown",
            aliases=tuple(sorted(aliases)),
            description=resume_project["description"] if resume_project else "",
            resume_claims=tuple(resume_project["claims"]) if resume_project else (),
            files=tuple(item["path"] for item in indexed["files"]),
            code_units=tuple(unique_units.values()),
            index_errors=tuple(indexed["errors"]),
            build_facts=build_facts,
            call_edges=tuple(indexed["call_edges"]),
            commit_sha=repository_commits.get(repo.name),
            source_hashes=source_hashes,
            indexing_status=indexing_status,
            files_scanned=indexed["files_scanned"],
            records_indexed=indexed["records_added"],
        ))
    return CandidateProfile(
        candidate_id=candidate.candidate_id,
        resume_text=candidate.resume_text,
        job_description=candidate.job_description,
        projects=tuple(projects),
        build_results=tuple({"repo": item.repo, "status": item.status, "build_exit_code": item.build_exit_code, "run_exit_code": item.run_exit_code} for item in candidate.build_results),
        skills=skills,
        repository_paths={name: str(Path(path).resolve()) for name, path in repository_paths.items()},
    )


def load_profile(candidate_dir: str | Path, repository_paths: dict[str, str | Path]) -> CandidateProfile:
    return build_profile(load_candidate(candidate_dir), repository_paths)
