from copy import deepcopy

from ai_interviewer.evidence_layer.evidence_ledger import EvidenceLedger
from ai_interviewer.evidence_layer.evidence_manager import verify_evidence
from ai_interviewer.interview.interview_state import InterviewState
from ai_interviewer.interview.question_manager import QuestionManager


class DeterministicInterviewEngine:
    """Coordinate interview state, question selection and evidence."""

    def __init__(self):
        self.state = InterviewState()
        self.question_manager = None
        self.evidence_ledger = EvidenceLedger()
        self._evidence_context = {}
        self._started = False

    def start(self, mode, question_plan, evidence_context=None, requirement_registry=None):
        """Initialise the engine and its interview components."""

        if self._started:
            return False

        if not isinstance(mode, str):
            return False

        if evidence_context is not None and not isinstance(evidence_context, dict):
            return False

        prepared_context = deepcopy(evidence_context or {})
        if (
            "answers_by_turn" in prepared_context
            and not isinstance(prepared_context["answers_by_turn"], dict)
        ):
            return False

        try:
            manager = QuestionManager(question_plan)
        except (TypeError, ValueError):
            return False

        registry = requirement_registry or []
        if not isinstance(registry, list):
            return False

        if not self.state.set_requirement_registry(registry):
            return False
        if not self.state.start(mode):
            return False

        self.question_manager = manager
        self._evidence_context = prepared_context
        self._started = True

        return True

    def suggest(self):
        """Select and register the next planned question."""

        if not self._started or not self.state.can_suggest():
            return None

        planned = self.question_manager.next_question()

        if planned is None:
            self.state.register_suggestion(None)

            return {
                "question": None,
                "reason": "No planned questions remain.",
                "area": None,
            }

        if not self.state.register_suggestion(planned["question"]):
            return None

        return {
            **planned,
            "question": planned["question"],
            "reason": planned["reason"],
            "area": planned["area"],
        }

    def insert_next_question(self, item):
        """Add a provider-generated follow-up to the shared question queue."""
        if not self._started or self.question_manager is None:
            return False
        if self.state.phase != "ready_for_next_turn":
            return False
        return self.question_manager.insert_next_question(item)

    def asked(self, question):
        """Register the actual question asked by the interviewer."""

        if not self._started:
            return False

        if not self.state.register_asked(question):
            return False

        return self.question_manager.record_asked(question)

    def record(self, answer):
        """Record the candidate's answer for the current turn."""

        if not self._started:
            return False

        recorded = self.state.record_answer(answer)

        if not recorded:
            return False

        latest_turn = self.state.get_turns()[-1]
        answers_by_turn = self._evidence_context.setdefault(
            "answers_by_turn", {}
        )
        answers_by_turn[latest_turn["turn"]] = latest_turn["answer"]

        return True

    def add_evidence(self, evidence):
        """Verify evidence against the supplied interview context and store it."""

        if not self._started:
            return False

        verified = verify_evidence(evidence, self._evidence_context)

        return self.evidence_ledger.add(evidence, verified)

    def get_evidence(self):
        """Return all evidence with its verification status."""

        return self.evidence_ledger.get_all()

    def finish(self):
        """Complete the interview and return an internal development snapshot."""

        if not self._started or not self.state.complete():
            return None

        return {
            "status": "completed",
            "mode": self.state.mode,
            "turn_count": self.state.turn_count,
            "turns": self.state.get_turns(),
            "evidence": self.evidence_ledger.get_all(),
        }


