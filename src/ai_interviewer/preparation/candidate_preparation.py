from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

from ai_interviewer.preparation.competition_input import load_candidate
from ai_interviewer.repository.repository_importer import import_repositories
from ai_interviewer.preparation.resume_projects import ResumeProjectExtractor
from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex
from ai_interviewer.repository.repository_indexer import index_repository
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever
from ai_interviewer.evidence_layer.claim_evidence import ClaimEvidenceMapper
from ai_interviewer.preparation.interview_preparation import InterviewPreparationEngine
from ai_interviewer.evidence_layer.evidence_context import build_evidence_context
from ai_interviewer.repository.project_understanding import ProjectUnderstandingEngine


_REQUIREMENT_STOP_WORDS = {
    "the", "and", "with", "for", "from", "that", "this", "your", "their",
    "into", "you", "can", "could", "should", "would", "will", "what", "how",
    "who", "when", "where", "why", "are", "was", "were", "have", "has",
    "had", "able", "been", "being", "use", "using", "used", "write", "wrote",
    "experience", "knowledge", "understanding", "ability", "familiarity",
}


class CandidatePreparationPipeline:
    """Deterministic preparation pipeline for one competition candidate."""

    MAX_QUESTIONS = 10

    def __init__(self):
        self.resume_extractor = ResumeProjectExtractor()

    @staticmethod
    def _slug(value: str) -> str:
        value = value.strip().lower()
        value = re.sub(r"[^a-z0-9]+", "-", value)
        return value.strip("-")

    @staticmethod
    def _value(item, key: str, default=""):
        if isinstance(item, dict):
            return item.get(key, default)
        return getattr(item, key, default)

    @staticmethod
    def _canonical_repository_url(url: str | None) -> str | None:
        if not isinstance(url, str) or not url.strip():
            return None
        value = url.strip().rstrip(".,);]>")
        if value.startswith("git@") and ":" in value:
            host, path = value[4:].split(":", 1)
        else:
            parsed = urlparse(value)
            if parsed.scheme.casefold() not in {"http", "https", "ssh", "git"} or not parsed.hostname:
                return None
            host, path = parsed.hostname, parsed.path
        host = host.casefold().removeprefix("www.")
        path = re.sub(r"\.git$", "", path.rstrip("/"), flags=re.I)
        if not path:
            return None
        return f"{host.casefold()}/{path.strip('/').casefold()}"

    @classmethod
    def _repository_url_slug(cls, url: str | None) -> str | None:
        canonical = cls._canonical_repository_url(url)
        return cls._slug(canonical.rsplit("/", 1)[-1]) if canonical else None

    @classmethod
    def _match_projects(cls, projects, repositories):
        """Return unique project matches and auditable match decisions.

        Exact canonical URLs win. Name/description similarity is only accepted
        above a conservative threshold and when there is a clear winner.
        """
        candidates_by_project = {}
        details = {}

        for index, project in enumerate(projects):
            project_name = cls._value(project, "name")
            project_url_value = cls._value(project, "repo_url")
            project_overview = cls._value(project, "overview") or ""
            project_claims = cls._value(project, "claims", ()) or ()
            project_key = f"{project_name}#{index + 1}"
            project_url = cls._canonical_repository_url(project_url_value)
            project_slug = cls._slug(project_name)
            project_text = " ".join((project_name, project_overview, *project_claims))
            project_tokens = {
                token for token in re.findall(r"[a-z0-9+#.-]+", project_text.casefold())
                if len(token) > 2
            }
            scores = []
            for repo in repositories:
                repo_name = cls._value(repo, "name")
                if not isinstance(repo_name, str) or not repo_name.strip():
                    continue
                repo_url = cls._value(repo, "url") or cls._value(repo, "repo_url")
                canonical_repo_url = cls._canonical_repository_url(repo_url)
                repo_slug = cls._repository_url_slug(repo_url) or cls._slug(repo_name)
                if project_url and canonical_repo_url == project_url:
                    scores.append((repo_name, 1.0, "exact_url"))
                    continue
                if project_slug == cls._slug(repo_name) or project_slug == repo_slug or (
                    cls._repository_url_slug(project_url_value) == cls._slug(repo_name)
                ):
                    scores.append((repo_name, 0.96, "exact_name_or_url_slug"))
                    continue

                name_score = SequenceMatcher(
                    None, project_slug, cls._slug(repo_name)
                ).ratio()
                repo_description = cls._value(repo, "description")
                repo_tokens = {
                    token for token in re.findall(
                        r"[a-z0-9+#.-]+", f"{repo_name} {repo_description}".casefold()
                    ) if len(token) > 2
                }
                overlap = len(project_tokens & repo_tokens) / max(1, len(repo_tokens))
                if name_score >= 0.80:
                    scores.append((repo_name, name_score, "name_similarity"))
                elif overlap >= 0.75 and repo_tokens:
                    scores.append((repo_name, 0.80 + min(overlap, 0.19), "description_keywords"))

            scores.sort(key=lambda item: (-item[1], item[0].casefold()))
            candidates_by_project[project_key] = scores
            details[project_key] = {
                "repository": None,
                "status": "unresolved",
                "method": None,
                "score": None,
                "candidates": [name for name, _, _ in scores],
            }

        proposed = {}
        for project_key, scores in candidates_by_project.items():
            if not scores or scores[0][1] < 0.80:
                continue
            exact_url_matches = [item for item in scores if item[2] == "exact_url"]
            if len(exact_url_matches) == 1:
                proposed[project_key] = exact_url_matches[0]
                continue
            if len(exact_url_matches) > 1:
                details[project_key]["status"] = "ambiguous"
                continue
            if len(scores) > 1 and scores[0][1] - scores[1][1] < 0.08:
                details[project_key]["status"] = "ambiguous"
                continue
            proposed[project_key] = scores[0]

        projects_by_repo = {}
        for project_key, (repo_name, _, _) in proposed.items():
            projects_by_repo.setdefault(repo_name, []).append(project_key)
        for project_key, (repo_name, score, method) in proposed.items():
            if len(projects_by_repo[repo_name]) != 1:
                details[project_key]["status"] = "ambiguous"
                details[project_key]["candidates"] = [repo_name]
                continue
            details[project_key].update({
                "repository": repo_name,
                "status": "matched",
                "method": method,
                "score": round(score, 3),
            })

        # Keep the legacy name-keyed map for callers while exposing the richer
        # per-project decision separately for reports and tests.
        name_counts = {}
        for project in projects:
            name_counts[project.name] = name_counts.get(project.name, 0) + 1
        matches = {}
        public_details = {}
        for index, project in enumerate(projects):
            project_key = f"{project.name}#{index + 1}"
            decision = details[project_key]
            if name_counts[project.name] > 1:
                decision = {**decision, "repository": None, "status": "ambiguous"}
            matches[project.name] = decision["repository"]
            public_details[project.name] = decision
        return matches, public_details

    @classmethod
    def _match_project_repositories(cls, projects, repositories):
        """Match projects to repositories only when the mapping is unique.

        A repository may belong to at most one resume project. Ambiguous
        matches deliberately remain unmatched rather than being guessed.
        """
        return cls._match_projects(projects, repositories)[0]

    @classmethod
    def _requirement_category(cls, text: str) -> str:
        normalized = text.casefold()
        soft_terms = (
            "communicat", "collaborat", "teamwork", "leadership", "mentor",
            "presentation", "interpersonal", "writing", "stakeholder",
        )
        domain_terms = (
            "healthcare", "medical", "finance", "banking", "fintech",
            "education", "retail", "insurance", "manufacturing", "logistics",
        )
        technical_terms = (
            "python", "java", "javascript", "typescript", "sql", "database",
            "programming", "software", "engineering", "algorithm", "testing",
            "api", "cloud", "security", "data", "machine learning", "system",
            "git", "linux", "devops", "frontend", "backend", "framework",
        )
        if any(term in normalized for term in soft_terms):
            return "soft"
        if any(term in normalized for term in domain_terms):
            return "domain"
        if any(term in normalized for term in technical_terms):
            return "technical"
        return "domain"

    @staticmethod
    def _extract_job_requirements(job_description: str) -> list[dict]:
        """Extract explicit JD bullets without inventing requirements."""
        if not isinstance(job_description, str):
            raise ValueError("Job description must be text.")

        requirements = []
        section = "General"
        priority = "general"
        seen = set()

        for line_number, raw_line in enumerate(job_description.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue

            heading = re.sub(r"^#+\s*|\s*#+$", "", line).strip(" *_:`").casefold()
            if heading in {
                "must have", "must-have", "must haves", "required",
                "requirements", "required qualifications", "basic qualifications",
                "minimum qualifications", "minimum requirements", "required skills",
                "qualifications",
            }:
                section = line.strip("# *_:` ")
                priority = "must_have"
                continue
            if heading in {
                "nice to have", "nice-to-have", "preferred",
                "preferred qualifications", "bonus qualifications", "preferred skills",
            }:
                section = line.strip("# *_:` ")
                priority = "preferred"
                continue
            if heading in {"responsibilities", "what you will do", "what you'll do"}:
                section = line.strip("# *_:` ")
                priority = "general"
                continue
            if re.match(r"^(?:[-*?•▪‣]|\d+[.)])\s+", line):
                content = re.sub(r"^(?:[-*?•▪‣]|\d+[.)])\s+", "", line).strip()
            elif line.startswith("#") and heading:
                section = line.strip("# *_:` ")
                if priority not in {"must_have", "preferred"}:
                    priority = "general"
                continue
            else:
                continue
            content = re.sub(r"\s+", " ", content)

            if len(content) < 5:
                continue

            key = (section.casefold(), content.casefold())
            if key in seen:
                continue
            seen.add(key)

            identity = f"{section.casefold()}\n{line_number}\n{content.casefold()}"
            suffix = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:10]
            name_words = [
                word for word in CandidatePreparationPipeline._slug(content).split("-")
                if word not in _REQUIREMENT_STOP_WORDS
            ]
            name_slug = "_".join(name_words[:2]) or "requirement"

            requirements.append({
                "id": f"req_{name_slug}_{suffix}",
                "requirement": content,
                "original_text": line,
                "category": CandidatePreparationPipeline._requirement_category(content),
                "priority": priority,
                "location": {
                    "section": section,
                    "line_start": line_number,
                    "line_end": line_number,
                },
            })

        return requirements

    @staticmethod
    def _project_claim_items(projects):
        items = []
        for project_index, project in enumerate(projects, start=1):
            for claim_index, claim in enumerate(project.claims, start=1):
                if not isinstance(claim, str) or not claim.strip():
                    continue
                items.append({
                    "id": f"project_{project_index:02d}_claim_{claim_index:02d}",
                    "claim": claim.strip(),
                    "project": project.name,
                    "resume_source": project.to_dict()["resume_source"],
                })
        return items

    @staticmethod
    def _related_requirement_ids(text: str, requirements: list[dict]) -> list[str]:
        tokens = {
            token for token in re.findall(r"[a-z0-9+#.-]+", text.casefold())
            if len(token) > 2
        }
        tokens -= _REQUIREMENT_STOP_WORDS
        related = []
        for requirement in requirements:
            requirement_tokens = {
                token for token in re.findall(
                    r"[a-z0-9+#.-]+", requirement["requirement"].casefold()
                ) if len(token) > 2 and token not in _REQUIREMENT_STOP_WORDS
            }
            if tokens & requirement_tokens:
                related.append(requirement["id"])
        return related

    @staticmethod
    def _deduplicate_questions(question_groups):
        """Deduplicate and allocate questions round-robin across projects.

        This prevents the first resume project from consuming the entire
        ten-question budget before later projects receive coverage.
        """
        normalized_groups = []
        seen = set()
        for group in question_groups:
            unique_group = []
            for question in group:
                text = question.get("question") if isinstance(question, dict) else None
                if not isinstance(text, str) or not text.strip():
                    continue
                key = re.sub(r"\s+", " ", text).strip().casefold()
                if key in seen:
                    continue
                seen.add(key)
                unique_group.append(question)
            normalized_groups.append(unique_group)

        result = []
        depth = 0
        while len(result) < CandidatePreparationPipeline.MAX_QUESTIONS:
            added = False
            for group in normalized_groups:
                if depth < len(group):
                    result.append(group[depth])
                    added = True
                    if len(result) >= CandidatePreparationPipeline.MAX_QUESTIONS:
                        break
            if not added:
                break
            depth += 1
        return result

    def prepare_competition_input(self, resume_text: str, repositories: list[dict], job_description: str) -> dict:
        """Prepare the harness-provided paths through the shared pipeline.

        The harness has already materialized read-only repository clones, so
        this path reuses the same project extraction, unique matching,
        requirement parsing, indexing, and project analysis as fixture-based
        preparation without importing or copying the repositories again.
        """
        if not isinstance(resume_text, str) or not isinstance(job_description, str):
            raise ValueError("Resume and job description must be text.")
        if not isinstance(repositories, list):
            raise ValueError("Repositories must be a list.")

        projects = self.resume_extractor.extract(resume_text)
        requirements = self._extract_job_requirements(job_description)
        repo_objects = [SimpleNamespace(**repo) for repo in repositories]
        project_repo_map, project_match_details = self._match_projects(projects, repo_objects)
        repository_analyses = {}
        understanding_engine = ProjectUnderstandingEngine()

        for repo in repositories:
            name = repo["name"]
            index = EvidenceIndex()
            indexed = index_repository(repo_root=repo["path"], repo_name=name, index=index)
            profile = understanding_engine.analyze(repo["path"], name, indexed_result=indexed)
            repository_analyses[name] = {
                "index": index,
                "indexed": indexed,
                "profile": profile,
                "retriever": EvidenceRetriever(index),
                "files": indexed["files"],
            }

        return {
            "projects": projects,
            "requirements": requirements,
            "project_repo_map": project_repo_map,
            "project_match_details": project_match_details,
            "repositories": repository_analyses,
        }

    def prepare_candidate(
        self,
        candidate_directory: str | Path,
        workspace_root: str | Path,
    ) -> dict:
        candidate = load_candidate(candidate_directory)

        imported_repositories = import_repositories(
            candidate=candidate,
            workspace_root=workspace_root,
        )

        projects = self.resume_extractor.extract(candidate.resume_text)
        project_repo_map, project_match_details = self._match_projects(
            projects,
            candidate.repositories,
        )

        evidence_index = EvidenceIndex()
        repository_analyses = {}

        for imported in imported_repositories:
            # Keep repository records isolated during architecture analysis.
            repository_index = EvidenceIndex()

            indexed = index_repository(
                repo_root=imported.repository_path,
                repo_name=imported.name,
                index=repository_index,
            )

            # Merge the records once into the candidate-wide retrieval index.
            for record in repository_index.get_all():
                evidence_index.add(record)

            # Reuse the indexing result; do not parse the repository again.
            understanding = ProjectUnderstandingEngine().analyze(
                imported.repository_path,
                imported.name,
                indexed_result=indexed,
            )

            repository_analyses[imported.name] = {
                "indexing": {
                    "files_scanned": indexed["files_scanned"],
                    "records_added": indexed["records_added"],
                    "errors": indexed["errors"],
                    "call_edge_count": len(indexed["call_edges"]),
                },
                "understanding": understanding,
            }

        evidence_context = build_evidence_context(
            candidate,
            imported_repositories,
        )

        retriever = EvidenceRetriever(evidence_index)
        mapper = ClaimEvidenceMapper(retriever)
        preparation_engine = InterviewPreparationEngine(mapper)

        requirements = self._extract_job_requirements(
            candidate.job_description
        )
        claim_items = self._project_claim_items(projects)
        for item in claim_items:
            item["requirement_ids"] = self._related_requirement_ids(
                item["claim"], requirements
            )

        assessments = []
        question_groups = []
        preparation_runs = []

        claims_by_project = {}
        for item in claim_items:
            claims_by_project.setdefault(item["project"], []).append(item)

        for project in projects:
            repo_name = project_repo_map.get(project.name)
            project_claims = claims_by_project.get(project.name, [])

            if not project_claims:
                continue

            if repo_name is None:
                # Never search the candidate-wide index for an unmatched
                # project: doing so can attribute another project's code to it.
                unmatched_assessments = []
                unmatched_questions = []
                for claim_item in project_claims:
                    unmatched_assessments.append({
                        "claim_id": claim_item["id"],
                        "claim": claim_item["claim"],
                        "evidence_status": "no_matches",
                        "claim_status": "unverifiable",
                        "implementation_evidence": [],
                        "supporting_tests": [],
                        "evidence": [],
                        "commit_evidence": [],
                        "build_evidence": [],
                        "contradiction_evidence": [],
                        "project": project.name,
                        "repo": None,
                        "requirement_ids": claim_item.get("requirement_ids", []),
                        "resume_source": claim_item.get("resume_source"),
                    })
                    unmatched_questions.append({
                        "area": "understanding",
                        "requirement_ids": claim_item.get("requirement_ids", []),
                        "question": (
                            f"Explain your specific work on {claim_item['claim']}, "
                            "and identify the parts you personally implemented."
                        ),
                        "reason": (
                            "No repository could be uniquely matched to this "
                            "resume project; assess the claim without borrowing "
                            "evidence from another project."
                        ),
                    })
                assessments.extend(unmatched_assessments)
                question_groups.append(unmatched_questions)
                preparation_runs.append({
                    "project": project.name,
                    "repo": None,
                    "evidence_gaps": [
                        {
                            "claim_id": item["id"],
                            "claim": item["claim"],
                            "reason": "No repository was uniquely matched to this project.",
                        }
                        for item in project_claims
                    ],
                })
                continue

            result = preparation_engine.prepare(
                job_requirements=requirements,
                candidate_claims=project_claims,
                repo=repo_name,
            )

            for assessment in result["claim_assessments"]:
                assessment = dict(assessment)
                assessment["project"] = project.name
                assessment["repo"] = repo_name
                assessments.append(assessment)

            question_groups.append(result["question_plan"])
            preparation_runs.append({
                "project": project.name,
                "repo": repo_name,
                "evidence_gaps": result["evidence_gaps"],
            })

        question_plan = self._deduplicate_questions(question_groups)

        project_outputs = []
        builds_by_repo = {result.repo: result for result in candidate.build_results}
        for project in projects:
            matched_repo = project_repo_map.get(project.name)
            build_result = builds_by_repo.get(matched_repo)
            build_status = build_result.status if build_result else "unknown"
            project_text = " ".join((project.name, project.overview or "", *project.claims))
            project_outputs.append({
                **project.to_dict(),
                "matched_repository": matched_repo,
                "repository_match": project_match_details.get(project.name),
                "requirement_ids": self._related_requirement_ids(project_text, requirements),
                "build_status": build_status,
                "build_failed": bool(build_result and (
                    build_result.status == "failure"
                    or build_result.build_exit_code not in (None, 0)
                    or build_result.run_exit_code not in (None, 0)
                )),
                "build_evidence": ([{"type": "build", "repo": matched_repo}]
                                   if build_result and matched_repo else []),
            })

        build_results = [
            {
                "repo": result.repo,
                "status": result.status,
                "build_exit_code": result.build_exit_code,
                "run_exit_code": result.run_exit_code,
            }
            for result in candidate.build_results
        ]

        return {
            "candidate_id": candidate.candidate_id,
            "projects": project_outputs,
            "project_match_details": project_match_details,
            "job_requirements": requirements,
            "claim_assessments": assessments,
            "question_plan": question_plan,
            "repository_analyses": repository_analyses,
            "build_results": build_results,
            "preparation_runs": preparation_runs,
            "evidence_context": evidence_context,
            "summary": {
                "projects_extracted": len(projects),
                "repositories_imported": len(imported_repositories),
                "requirements_extracted": len(requirements),
                "claims_evaluated": len(assessments),
                "questions_prepared": len(question_plan),
                "evidence_records": len(evidence_index),
            },
        }


