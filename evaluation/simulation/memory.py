"""Small interview memory used only by the simulator."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class InterviewMemory:
    turns: list[dict] = field(default_factory=list)
    topics_covered: set[str] = field(default_factory=set)
    max_turns: int = 10
    claims: list[dict] = field(default_factory=list)

    def add(self, question: str, answer: str, area: str, evidence: list[dict] | None = None) -> None:
        self.turns.append({"question": question, "answer": answer, "area": area, "evidence": evidence or []})
        if len(self.turns) > self.max_turns:
            self.turns[:] = self.turns[-self.max_turns:]
        if area:
            self.topics_covered.add(area)

    def record_claim_checks(self, checks: list[dict] | tuple[dict, ...]) -> None:
        """Remember claim status and cited evidence IDs without upgrading uncertainty."""
        if not self.turns:
            return
        self.turns[-1]["claim_checks"] = list(checks)
        for check in checks:
            claim = {"text": check.get("claim", ""), "status": check.get("status", "unverified"),
                     "evidence_ids": list(check.get("evidence_ids", [])),
                     "question": self.turns[-1]["question"]}
            self.claims.append(claim)
        if len(self.claims) > self.max_turns * 8:
            self.claims[:] = self.claims[-self.max_turns * 8:]

    def as_context(self, limit: int = 4) -> list[dict]:
        return [{k: turn[k] for k in ("question", "answer", "area")} for turn in self.turns[-limit:]]

    def repeated_question(self, question: str) -> bool:
        normalize = lambda value: " ".join(value.casefold().split()).rstrip("?.! ")
        target = normalize(question)
        return any(normalize(turn["question"]) == target for turn in self.turns)

    def prior_answers_for(self, concepts: set[str]) -> list[dict]:
        """Return bounded prior turns sharing a concrete concept with this turn."""
        if not concepts:
            return self.as_context(limit=2)
        selected = []
        for turn in reversed(self.turns):
            text = (turn["question"] + " " + turn["answer"]).casefold()
            if any(concept in text for concept in concepts):
                selected.append({key: turn[key] for key in ("question", "answer", "area")})
            if len(selected) == 2:
                break
        return list(reversed(selected))

    def suggest_follow_up(self, concepts: tuple[str, ...] | set[str] = ()) -> str | None:
        """Suggest a deterministic evidence-focused follow-up on unresolved detail."""
        normalized = set(concepts)
        for claim in reversed(self.claims):
            if claim["status"] != "unverified":
                continue
            text = claim["text"]
            if not normalized or any(term.casefold() in text.casefold() for term in normalized):
                return f"Can you point to the code or test that would verify this detail: {text}"
        if self.turns:
            latest = self.turns[-1]
            return f"Could you walk through one concrete example related to {latest['area'] or 'that implementation'}?"
        return None
