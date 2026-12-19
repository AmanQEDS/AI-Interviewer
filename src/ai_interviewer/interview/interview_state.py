from copy import deepcopy


class InterviewState:
    """Manage interview lifecycle and enforce protocol transitions."""

    MAX_QUESTIONS = 10
    VALID_MODES = {"copilot", "ai_only"}

    def __init__(self):
        self._started = False
        self._completed = False
        self._interview_ended = False

        self._mode = None
        self._phase = "not_started"

        self._turns = []
        self._pending_suggestion = None
        self._pending_question = None
        self._requirement_registry = []

    def set_requirement_registry(self, requirements) -> bool:
        """Store the immutable interview-time requirement snapshot."""
        if not isinstance(requirements, list):
            return False
        seen = set()
        for item in requirements:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                return False
            if not item["id"].strip() or item["id"] in seen:
                return False
            seen.add(item["id"])
        self._requirement_registry = deepcopy(requirements)
        return True

    @property
    def requirement_registry(self):
        return deepcopy(self._requirement_registry)

    def start(self, mode: str) -> bool:
        """Initialise an interview exactly once."""

        if self._started:
            return False

        if mode not in self.VALID_MODES:
            return False

        self._mode = mode
        self._started = True
        self._phase = "ready_to_suggest"

        return True

    def can_suggest(self) -> bool:
        """Check whether another question suggestion is permitted."""

        return (
            self._started
            and not self._completed
            and not self._interview_ended
            and len(self._turns) < self.MAX_QUESTIONS
            and self._phase in {"ready_to_suggest", "ready_for_next_turn"}
        )

    def register_suggestion(self, question: str | None) -> bool:
        """Register a suggestion for the current interview turn."""

        if not self.can_suggest():
            return False

        if question is not None:
            if not isinstance(question, str) or not question.strip():
                return False

            if "\n" in question or "\r" in question:
                return False

        self._pending_suggestion = question
        self._phase = "suggested"

        if self._mode == "ai_only" and question is None:
            self._interview_ended = True
            self._phase = "ended"

        return True

    def register_asked(self, question: str) -> bool:
        """Register the actual question asked by the interviewer."""

        if not self._started or self._completed:
            return False

        if self._phase != "suggested":
            return False

        if not isinstance(question, str) or not question.strip():
            return False

        if "\n" in question or "\r" in question:
            return False

        if self._mode == "ai_only":
            if question != self._pending_suggestion:
                return False

        if len(self._turns) >= self.MAX_QUESTIONS:
            return False

        self._pending_question = question
        self._phase = "awaiting_answer"

        return True

    def record_answer(self, answer: str) -> bool:
        """Record the candidate's answer and complete the current turn."""

        if not self._started or self._completed:
            return False

        if self._phase != "awaiting_answer":
            return False

        if not isinstance(answer, str):
            return False

        turn = {
            "turn": len(self._turns) + 1,
            "suggested_question": self._pending_suggestion,
            "question": self._pending_question,
            "answer": answer,
        }

        self._turns.append(turn)

        self._pending_suggestion = None
        self._pending_question = None

        if len(self._turns) >= self.MAX_QUESTIONS:
            self._interview_ended = True
            self._phase = "ended"
        else:
            self._phase = "ready_for_next_turn"

        return True

    def can_notes(self) -> bool:
        """Check whether live notes can be requested."""

        return (
            self._started
            and not self._completed
            and self._phase != "awaiting_answer"
        )

    def complete(self) -> bool:
        """Mark the interview as reported."""

        if not self._started or self._completed:
            return False

        if self._phase == "awaiting_answer":
            return False

        self._completed = True
        self._phase = "completed"

        return True

    def get_turns(self) -> list:
        """Return a defensive copy of all completed interview turns."""

        return deepcopy(self._turns)

    @property
    def mode(self):
        return self._mode

    @property
    def turn_count(self):
        return len(self._turns)

    @property
    def phase(self):
        return self._phase

    @property
    def is_completed(self):
        return self._completed

    @property
    def interview_ended(self):
        return self._interview_ended


