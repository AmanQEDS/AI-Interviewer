"""Shared intelligence composition used by protocol adapters.

It centralizes rubric assessment while the established preparation, repository,
evidence and interview engines remain the canonical domain implementations.
"""

from __future__ import annotations

from ai_interviewer.evidence_layer.claim_evidence import ClaimEvidenceMapper, ClaimEvaluationEngine
from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex
from ai_interviewer.evidence_layer.evidence_retriever import EvidenceRetriever
from ai_interviewer.interview.deterministic_engine import DeterministicInterviewEngine
from ai_interviewer.preparation.candidate_preparation import CandidatePreparationPipeline
from ai_interviewer.protocol.intelligence import AnswerAssessmentEngine, IntelligenceProvider
from ai_interviewer.repository.project_understanding import ProjectUnderstandingEngine
from ai_interviewer.repository.repository_indexer import index_repository


class SharedAIIntelligenceEngine:
    """Composition root for candidate preparation and interview reasoning."""

    def __init__(self, provider: IntelligenceProvider | None = None):
        self.preparation = CandidatePreparationPipeline()
        self.repository_understanding = ProjectUnderstandingEngine()
        self.interview = DeterministicInterviewEngine()
        self.assessment = AnswerAssessmentEngine(provider)
        self.claim_evaluation = ClaimEvaluationEngine

    def start_interview(
        self,
        mode: str,
        question_plan: list[dict],
        *,
        requirement_registry: list[dict] | None = None,
    ) -> bool:
        self.interview = DeterministicInterviewEngine()
        return self.interview.start(
            mode,
            question_plan,
            requirement_registry=requirement_registry,
        )

    def suggest_question(self):
        return self.interview.suggest()

    def queue_follow_up(self, item: dict) -> bool:
        return self.interview.insert_next_question(item)

    def register_asked_question(self, question: str) -> bool:
        return self.interview.asked(question)

    def record_interview_answer(self, answer: str) -> bool:
        return self.interview.record(answer)

    def prepare_competition_input(self, resume_text: str, repositories: list[dict], job_description: str) -> dict:
        """Delegate harness input preparation to the shared preparation layer."""
        return self.preparation.prepare_competition_input(resume_text, repositories, job_description)

    @staticmethod
    def plan_questions(projects: list[dict], requirements: list[dict] | list[str], limit: int = 10) -> list[dict]:
        """Build a balanced interview plan from project and job evidence."""
        groups, understanding, ownership, design = [], [], [], []
        for i, project in enumerate(projects):
            claims = project.get("claims", [])
            primary_claim = claims[0].get("claim") if claims else None
            claim_context = f" your resume claim that {primary_claim}" if primary_claim else " the project"
            project_requirement_ids = list(project.get("requirement_ids", []))
            understanding.append({"area": "understanding", "project": i,
                "question": f"Walk me through how {project['name']} works, especially{claim_context}.",
                "requirement_ids": project_requirement_ids,
                "reason": "Tests the candidate's explanation against a named project and resume claim."})
            ownership.append({"area": "ownership", "project": i,
                "question": (f"For the claim that {primary_claim}, what did you personally implement, and how did you validate it?" if primary_claim else f"Which part of {project['name']} did you personally implement, and how did you validate it?"),
                "requirement_ids": project_requirement_ids,
                "reason": "Repository presence does not establish personal contribution."})
            if project.get("evidence"):
                path = project["evidence"][0]["path"]
                design.append({"area": "design_reasoning", "project": i,
                    "question": f"What trade-off shaped the implementation in {path} for {project['name']}, and what alternative did you consider?",
                    "requirement_ids": project_requirement_ids,
                    "reason": "Probes reasoning about an implementation found in the submitted repository."})
        normalized_requirements = [
            item if isinstance(item, dict) else {"id": "", "requirement": str(item)}
            for item in requirements
        ]
        job_fit = [{"area": "job_fit", "project": None,
            "requirement_ids": [item["id"]] if item.get("id") else [],
            "question": f"How does your experience prepare you to meet this requirement: {item['requirement']}",
            "reason": "Connects candidate evidence to an explicit job requirement."} for item in normalized_requirements]
        groups.extend([understanding, ownership, design, job_fit])
        plan, depth = [], 0
        while len(plan) < limit:
            added = False
            for group in groups:
                if depth < len(group):
                    plan.append(group[depth])
                    added = True
                    if len(plan) >= limit:
                        break
            if not added:
                break
            depth += 1
        return plan

    def assess_answer(self, question: str, answer: str, area: str, *, context=None, ignore_answer=False) -> dict:
        return self.assessment.assess(question, answer, area, context=context, ignore_answer=ignore_answer)

    @staticmethod
    def index_repository(path, name, index=None):
        return index_repository(path, name, index=index)

    @staticmethod
    def map_claims(retriever: EvidenceRetriever) -> ClaimEvidenceMapper:
        return ClaimEvidenceMapper(retriever)

    def evaluate_claim(self, mapper: ClaimEvidenceMapper, claim_id: str, claim: str, *, repo: str):
        return self.claim_evaluation(mapper).evaluate_claim(claim_id, claim, repo=repo)

    def analyze_repository(self, path, name):
        index = EvidenceIndex()
        indexed = self.index_repository(path, name, index=index)
        profile = self.repository_understanding.analyze(path, name, indexed_result=indexed)
        return {"index": index, "indexed": indexed, "profile": profile,
                "retriever": EvidenceRetriever(index), "files": indexed["files"]}

    @staticmethod
    def retrieve_code_context(
        question: str,
        repositories: dict,
        *,
        repo: str | None = None,
        limit: int = 3,
        answer: str = "",
        requirements: list[str] | None = None,
    ) -> list[dict]:
        """Retrieve question-scoped code; answer terms only rerank those matches."""
        if not isinstance(question, str) or not question.strip():
            return []
        requirement_text = " ".join(
            value for value in (requirements or [])
            if isinstance(value, str) and value.strip()
        )
        primary_query = " ".join(part for part in (question, requirement_text) if part)
        matches = []
        for name, data in repositories.items():
            if repo is not None and name != repo:
                continue
            try:
                question_matches = data["retriever"].search(
                    primary_query, repo=name, limit=limit * 4, min_score=2
                )
            except ValueError:
                continue
            answer_scores = {}
            if isinstance(answer, str) and answer.strip():
                try:
                    answer_matches = data["retriever"].search(
                        answer, repo=name, limit=limit * 4, min_score=2
                    )
                    answer_scores = {
                        (item.record.repo, item.record.path, item.record.start_line, item.record.end_line): item.score
                        for item in answer_matches
                    }
                except ValueError:
                    pass
            for match in question_matches:
                identity = (match.record.repo, match.record.path, match.record.start_line, match.record.end_line)
                matches.append((match, answer_scores.get(identity, 0)))
        matches.sort(key=lambda item: (
            -(item[0].score * 4 + min(item[1], 12)),
            item[0].record.repo, item[0].record.path,
            item[0].record.start_line, item[0].record.symbol or "",
        ))
        context, seen = [], set()
        for match, answer_score in matches:
            record = match.record
            identity = (record.repo, record.path, record.start_line, record.end_line)
            if identity in seen:
                continue
            seen.add(identity)
            context.append({"type": "code", "repo": record.repo, "path": record.path,
                "start_line": record.start_line, "end_line": record.end_line,
                "excerpt": record.excerpt[:200],
                "evidence_kind": record.evidence_type,
                "retrieval_score": match.score,
                "answer_relevance_score": answer_score})
            if len(context) >= limit:
                break
        return context
