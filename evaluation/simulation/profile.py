"""Serializable data structures for evidence-grounded simulated candidates."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ProjectInfo:
    name: str
    repository: str
    language: str
    build_status: str
    aliases: tuple[str, ...] = ()
    description: str = ""
    resume_claims: tuple[dict, ...] = ()
    files: tuple[str, ...] = ()
    code_units: tuple[dict, ...] = ()
    index_errors: tuple[dict, ...] = ()
    build_facts: tuple[str, ...] = ()
    call_edges: tuple[dict, ...] = ()
    commit_sha: str | None = None
    source_hashes: dict[str, str] = field(default_factory=dict)
    indexing_status: str = "complete"
    files_scanned: int = 0
    records_indexed: int = 0


@dataclass(frozen=True)
class CandidateProfile:
    candidate_id: str
    resume_text: str
    job_description: str
    projects: tuple[ProjectInfo, ...]
    build_results: tuple[dict, ...] = ()
    skills: tuple[str, ...] = ()
    job_description_source: str = "candidate"
    repository_paths: dict[str, str] = field(default_factory=dict, repr=False, compare=False)

    def to_dict(self) -> dict:
        """Return compact JSON-compatible metadata without dumping the full code index."""
        return {
            "candidate_id": self.candidate_id,
            "resume_char_count": len(self.resume_text),
            "job_description_char_count": len(self.job_description),
            "job_description_source": self.job_description_source,
            "skills": list(self.skills),
            "build_results": list(self.build_results),
            "projects": [{
                "name": project.name,
                "repository": project.repository,
                "aliases": list(project.aliases),
                "language": project.language,
                "description": project.description,
                "resume_claims": list(project.resume_claims),
                "build_status": project.build_status,
                "build_facts": list(project.build_facts),
                "indexed_file_count": len(project.files),
                "indexed_code_unit_count": len(project.code_units),
                "files_scanned": project.files_scanned,
                "records_indexed": project.records_indexed,
                "index_errors": list(project.index_errors),
                "indexing_status": project.indexing_status,
                "commit_sha": project.commit_sha,
                "call_edge_count": len(project.call_edges),
                "call_edge_resolution_counts": {
                    "resolved": sum(edge.get("resolution") == "resolved" for edge in project.call_edges),
                    "unresolved": sum(edge.get("resolution") != "resolved" for edge in project.call_edges),
                },
                "source_hash_count": len(project.source_hashes),
            } for project in self.projects],
        }


@dataclass(frozen=True)
class QuestionInterpretation:
    question: str
    intent: str
    concepts: tuple[str, ...]
    expanded_concepts: tuple[str, ...]
    project: str | None
    project_resolution: str
    expected_evidence: tuple[str, ...]
