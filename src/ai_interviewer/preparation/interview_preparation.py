from copy import deepcopy

from ai_interviewer.evidence_layer.claim_evidence import ClaimEvidenceMapper


class InterviewPreparationEngine:
    """Prepare evidence-grounded interview plans deterministically."""

    MAX_QUESTIONS = 10

    def __init__(self, claim_mapper: ClaimEvidenceMapper):
        if not isinstance(claim_mapper, ClaimEvidenceMapper):
            raise TypeError("claim_mapper must be a ClaimEvidenceMapper.")

        self.claim_mapper = claim_mapper

    @staticmethod
    def _validate_items(items, label, text_field):
        if not isinstance(items, list):
            raise ValueError(f"{label} must be a list.")

        validated = []
        seen_ids = set()

        for item in items:
            if not isinstance(item, dict):
                raise ValueError(f"Each {label} item must be a dictionary.")

            item_id = item.get("id")
            content = item.get(text_field)

            if not isinstance(item_id, str) or not item_id.strip():
                raise ValueError(f"Each {label} item needs a non-empty id.")

            if item_id in seen_ids:
                raise ValueError(f"Duplicate {label} id: {item_id}")

            if not isinstance(content, str) or not content.strip():
                raise ValueError(
                    f"Each {label} item needs non-empty {text_field}."
                )

            seen_ids.add(item_id)
            validated_item = {
                "id": item_id,
                text_field: content.strip(),
            }

            for field in (
                "category", "priority", "original_text", "location",
                "requirement_ids", "resume_source", "project",
            ):
                if field in item:
                    validated_item[field] = deepcopy(item[field])

            if "contradiction_evidence" in item:
                contradiction_evidence = item["contradiction_evidence"]
                if not isinstance(contradiction_evidence, (list, tuple)):
                    raise ValueError(
                        "contradiction_evidence must be a list or tuple."
                    )
                if any(not isinstance(evidence, dict) for evidence in contradiction_evidence):
                    raise ValueError(
                        "Each contradiction evidence item must be a dictionary."
                    )
                validated_item["contradiction_evidence"] = deepcopy(
                    list(contradiction_evidence)
                )

            validated.append(validated_item)

        return validated

    @staticmethod
    def _add_question(plan, area, question, reason, requirement_ids=None):
        if len(plan) >= InterviewPreparationEngine.MAX_QUESTIONS:
            return

        plan.append({
            "area": area,
            "question": question,
            "reason": reason,
            "requirement_ids": list(requirement_ids or []),
        })

    @staticmethod
    def _related_requirement_ids(claim: str, requirements: list[dict]) -> list[str]:
        tokens = set(claim.casefold().replace("-", " ").split())
        stop_words = {"the", "and", "with", "for", "from", "that", "this", "your", "their", "into"}
        tokens = {token.strip(".,:;()") for token in tokens if len(token) > 2} - stop_words
        related = []
        for item in requirements:
            requirement_tokens = {
                token.strip(".,:;()")
                for token in item["requirement"].casefold().replace("-", " ").split()
                if len(token) > 2
            } - stop_words
            if tokens & requirement_tokens:
                related.append(item["id"])
        return related

    def prepare(
        self,
        job_requirements,
        candidate_claims,
        *,
        repo=None,
        commit_evidence=None,
        build_evidence=None,
    ):
        """Map candidate claims and create a prioritised interview plan."""

        requirements = self._validate_items(
            job_requirements,
            "job_requirements",
            "requirement",
        )

        claims = self._validate_items(
            candidate_claims,
            "candidate_claims",
            "claim",
        )

        if repo is not None and (
            not isinstance(repo, str) or not repo.strip()
        ):
            raise ValueError("repo must be a non-empty string or None.")

        assessments = []
        evidence_gaps = []
        question_plan = []

        # Assess candidate claims against implementation and test evidence.
        for claim_item in claims:
            mapping = self.claim_mapper.map_claim(
                claim_item["id"],
                claim_item["claim"],
                repo=repo,
            )

            assessment = mapping.to_dict()
            assessment["requirement_ids"] = list(
                claim_item.get("requirement_ids")
                or self._related_requirement_ids(claim_item["claim"], requirements)
            )
            if claim_item.get("resume_source") is not None:
                assessment["resume_source"] = deepcopy(claim_item["resume_source"])
            assessment["evidence_status"] = mapping.status
            if claim_item.get("contradiction_evidence"):
                assessment["claim_status"] = "contradicted"
            else:
                # Code similarity is supporting evidence, not proof that
                # the resume claim is true or that the candidate authored it.
                assessment["claim_status"] = "unverifiable"
            assessment["commit_evidence"] = deepcopy(commit_evidence or [])
            assessment["build_evidence"] = deepcopy(build_evidence or [])
            assessment["contradiction_evidence"] = deepcopy(
                claim_item.get("contradiction_evidence", [])
            )
            assessments.append(assessment)

            if mapping.status == "no_matches":
                evidence_gaps.append({
                    "claim_id": claim_item["id"],
                    "claim": claim_item["claim"],
                    "reason": (
                        "No matching implementation or supporting test "
                        "evidence was found in the indexed repository."
                    ),
                })

        # Prioritise claims with no matching evidence for verification.
        for assessment in assessments:
            if assessment["evidence_status"] == "no_matches":
                self._add_question(
                    question_plan,
                    "understanding",
                    (
                        "Can you explain and demonstrate your experience "
                        f"with {assessment['claim']}?"
                    ),
                    (
                        "No matching repository evidence was found. "
                        "Validate the candidate's experience through "
                        "technical discussion or additional evidence."
                    ),
                    assessment.get("requirement_ids", []),
                )

        # Probe individual contributions where implementation evidence exists.
        for assessment in assessments:
            if assessment["evidence_status"] == "matches_found":
                self._add_question(
                    question_plan,
                    "ownership",
                    (
                        "Walk me through your specific contribution to "
                        f"{assessment['claim']}."
                    ),
                    (
                        "Related implementation evidence was found, "
                        "but it does not establish authorship. "
                        "Ask the candidate to explain their contribution."
                    ),
                    assessment.get("requirement_ids", []),
                )

                self._add_question(
                    question_plan,
                    "understanding",
                    (
                        "Explain the technical approach behind "
                        f"{assessment['claim']}."
                    ),
                    (
                        "Assess the candidate's technical understanding "
                        "of the claimed implementation."
                    ),
                    assessment.get("requirement_ids", []),
                )

                self._add_question(
                    question_plan,
                    "design_reasoning",
                    (
                        "What was the most important design trade-off in "
                        f"implementing {assessment['claim']}, and what "
                        "alternative did you consider?"
                    ),
                    (
                        "Assess whether the candidate can justify a design "
                        "decision rather than only describe the implementation."
                    ),
                    assessment.get("requirement_ids", []),
                )

        # Connect the candidate's experience to job requirements.
        for requirement in requirements:
            self._add_question(
                question_plan,
                "job_fit",
                (
                    "How would you apply your technical experience to "
                    f"{requirement['requirement']}?"
                ),
                (
                    "Assess the relevance of the candidate's experience "
                    "to this job requirement."
                ),
                [requirement["id"]],
            )

        return {
            "schema_version": "1.0",
            "claim_assessments": assessments,
            "evidence_gaps": evidence_gaps,
            "question_plan": deepcopy(question_plan),
        }


