import re
from dataclasses import dataclass

from ai_interviewer.evidence_layer.evidence_retriever import (
    EvidenceMatch,
    EvidenceRetriever,
)


@dataclass(frozen=True)
class ClaimEvidenceMapping:
    claim_id: str
    claim: str
    implementation_matches: tuple[EvidenceMatch, ...]
    supporting_test_matches: tuple[EvidenceMatch, ...]

    @property
    def matches(self):
        return self.implementation_matches + self.supporting_test_matches

    @property
    def status(self):
        return "matches_found" if self.matches else "no_matches"

    @staticmethod
    def _serialize_match(match):
        record = match.record

        return {
            "repo": record.repo,
            "path": record.path,
            "symbol": record.symbol,
            "symbol_type": record.symbol_type,
            "evidence_type": record.evidence_type,
            "start_line": record.start_line,
            "end_line": record.end_line,
            "score": match.score,
            "matched_terms": list(match.matched_terms),
            "matched_original_terms": list(match.matched_original_terms),
            "matched_expanded_terms": list(match.matched_expanded_terms),
            "field_scores": dict(match.field_scores),
            "excerpt": record.excerpt,
        }

    def to_dict(self):
        implementation = [
            self._serialize_match(match)
            for match in self.implementation_matches
        ]

        tests = [
            self._serialize_match(match)
            for match in self.supporting_test_matches
        ]

        return {
            "claim_id": self.claim_id,
            "claim": self.claim,
            "status": self.status,
            "implementation_evidence": implementation,
            "supporting_tests": tests,
            "evidence": implementation + tests,
        }


@dataclass(frozen=True)
class ClaimEvaluation:
    claim_id: str
    claim: str
    status: str
    implementation_evidence: tuple[dict, ...]
    test_evidence: tuple[dict, ...]
    commit_evidence: tuple[dict, ...]
    build_evidence: tuple[dict, ...]
    contradiction_evidence: tuple[dict, ...]

    @property
    def evidence(self) -> tuple[dict, ...]:
        return (
            self.implementation_evidence
            + self.test_evidence
            + self.commit_evidence
            + self.build_evidence
            + self.contradiction_evidence
        )

    def to_dict(self) -> dict:
        evidence = (
            list(self.implementation_evidence)
            + list(self.test_evidence)
            + list(self.commit_evidence)
            + list(self.build_evidence)
            + list(self.contradiction_evidence)
        )
        return {
            "claim_id": self.claim_id,
            "claim": self.claim,
            "status": self.status,
            "implementation_evidence": list(self.implementation_evidence),
            "test_evidence": list(self.test_evidence),
            "commit_evidence": list(self.commit_evidence),
            "build_evidence": list(self.build_evidence),
            "contradiction_evidence": list(self.contradiction_evidence),
            "evidence": evidence,
        }


class ClaimEvidenceMapper:
    """Separates implementation evidence from supporting test evidence.

    Retrieval does not establish claim truth or candidate authorship.
    """

    def __init__(self, retriever: EvidenceRetriever):
        if not isinstance(retriever, EvidenceRetriever):
            raise TypeError("retriever must be an EvidenceRetriever instance.")

        self.retriever = retriever

    def map_claim(
        self,
        claim_id: str,
        claim: str,
        *,
        repo: str | None = None,
        limit: int = 5,
        min_score: int = 2,
    ) -> ClaimEvidenceMapping:

        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError("claim_id must be non-empty.")

        if not isinstance(claim, str) or not claim.strip():
            raise ValueError("claim must be non-empty.")

        implementation_matches = self.retriever.search(
            claim,
            repo=repo,
            evidence_type="source",
            limit=limit,
            min_score=min_score,
        )

        supporting_test_matches = self.retriever.search(
            claim,
            repo=repo,
            evidence_type="test",
            limit=limit,
            min_score=min_score,
        )

        return ClaimEvidenceMapping(
            claim_id=claim_id,
            claim=claim,
            implementation_matches=tuple(implementation_matches),
            supporting_test_matches=tuple(supporting_test_matches),
        )


class ClaimEvaluationEngine:
    """Convert repository evidence into conservative claim outcomes."""

    VALID_STATUSES = {"verified", "contradicted", "unverifiable"}

    def __init__(self, mapper: ClaimEvidenceMapper):
        if not isinstance(mapper, ClaimEvidenceMapper):
            raise TypeError("mapper must be a ClaimEvidenceMapper instance.")
        self.mapper = mapper

    @staticmethod
    def _code_evidence(match: EvidenceMatch) -> dict:
        record = match.record
        return {
            "type": "code",
            "repo": record.repo,
            "path": record.path,
            "start_line": record.start_line,
            "end_line": record.end_line,
            "symbol": record.symbol,
            "symbol_type": record.symbol_type,
            "evidence_type": record.evidence_type,
            "extraction_method": record.extraction_method,
            "excerpt": record.excerpt,
            "retrieval_score": match.score,
        }

    @staticmethod
    def _validate_evidence_list(value, label: str) -> tuple[dict, ...]:
        if not isinstance(value, (list, tuple)):
            raise ValueError(f"{label} must be a list or tuple.")

        evidence = []
        for item in value:
            if not isinstance(item, dict):
                raise ValueError(f"Each {label} item must be a dictionary.")
            evidence.append(dict(item))
        return tuple(evidence)

    def evaluate_claim(
        self,
        claim_id: str,
        claim: str,
        *,
        repo: str | None = None,
        commit_evidence=None,
        build_evidence=None,
        contradiction_evidence=None,
        evidence_context=None,
        limit: int = 5,
        min_score: int = 2,
    ) -> ClaimEvaluation:
        contradiction_evidence = self._validate_evidence_list(
            [] if contradiction_evidence is None else contradiction_evidence,
            "contradiction_evidence",
        )
        commit_evidence = self._validate_evidence_list(
            [] if commit_evidence is None else commit_evidence,
            "commit_evidence",
        )
        build_evidence = self._validate_evidence_list(
            [] if build_evidence is None else build_evidence,
            "build_evidence",
        )

        if evidence_context is not None:
            if not isinstance(evidence_context, dict):
                raise ValueError("evidence_context must be a dictionary.")

            from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

            commit_evidence = tuple(
                item for item in commit_evidence
                if verify_evidence(item, evidence_context)
            )
            build_evidence = tuple(
                item for item in build_evidence
                if verify_evidence(item, evidence_context)
            )
            contradiction_evidence = tuple(
                item for item in contradiction_evidence
                if verify_evidence(item, evidence_context)
            )

        mapping = self.mapper.map_claim(
            claim_id,
            claim,
            repo=repo,
            limit=limit,
            min_score=min_score,
        )

        implementation = tuple(
            self._code_evidence(match)
            for match in mapping.implementation_matches
        )
        tests = tuple(
            self._code_evidence(match)
            for match in mapping.supporting_test_matches
        )

        if contradiction_evidence:
            status = "contradicted"
        else:
            # Implementation and test matches establish relevance, not
            # authorship or the truth of the candidate's full claim.
            status = "unverifiable"

        return ClaimEvaluation(
            claim_id=claim_id,
            claim=claim,
            status=status,
            implementation_evidence=implementation,
            test_evidence=tests,
            commit_evidence=commit_evidence,
            build_evidence=build_evidence,
            contradiction_evidence=contradiction_evidence,
        )

    def evaluate_claims(
        self,
        claims,
        *,
        repo: str | None = None,
        commit_evidence=None,
        build_evidence=None,
    ) -> list[ClaimEvaluation]:
        if not isinstance(claims, (list, tuple)):
            raise ValueError("claims must be a list or tuple.")

        evaluations = []
        for index, item in enumerate(claims):
            if not isinstance(item, dict):
                raise ValueError(f"claims[{index}] must be a dictionary.")
            claim_id = item.get("id")
            claim = item.get("claim")
            if not isinstance(claim_id, str) or not claim_id.strip():
                raise ValueError(f"claims[{index}].id must be non-empty.")
            if not isinstance(claim, str) or not claim.strip():
                raise ValueError(f"claims[{index}].claim must be non-empty.")

            contradiction = item.get("contradiction_evidence", [])
            evaluations.append(self.evaluate_claim(
                claim_id,
                claim,
                repo=repo,
                commit_evidence=commit_evidence,
                build_evidence=build_evidence,
                contradiction_evidence=contradiction,
            ))
        return evaluations

    @staticmethod
    def extract_resume_claims(resume_text: str) -> list[dict]:
        """Extract deterministic project and skill claims from plain resume text."""
        if not isinstance(resume_text, str):
            raise ValueError("resume_text must be a string.")

        candidates = []
        seen = set()

        for raw_line in resume_text.splitlines():
            line = re.sub(r"\s+", " ", raw_line).strip(" \t-*•")
            if not line:
                continue

            lower = line.lower()
            if lower.startswith(("education", "experience", "projects", "skills", "summary")):
                continue

            bullets = re.split(r"(?<=[.!?])\s+(?=[A-Z])", line)
            for part in bullets:
                part = re.sub(r"^[^A-Za-z0-9]+", "", part).strip()
                if len(part) < 8:
                    continue
                key = part.lower()
                if key in seen:
                    continue
                seen.add(key)
                candidates.append({
                    "id": f"claim_{len(candidates) + 1:03d}",
                    "claim": part,
                })

        return candidates


