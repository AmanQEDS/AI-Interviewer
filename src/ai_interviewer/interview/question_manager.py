from copy import deepcopy


class QuestionManager:
    """Select questions from a deterministic interview plan."""

    MAX_QUESTIONS = 10

    VALID_AREAS = {
        "ownership",
        "understanding",
        "design_reasoning",
        "job_fit",
    }

    def __init__(self, question_plan):
        if not isinstance(question_plan, list):
            raise ValueError("Question plan must be a list.")

        if len(question_plan) > self.MAX_QUESTIONS:
            raise ValueError("Question plan cannot exceed 10 questions.")

        self._plan = []

        for item in question_plan:
            if not isinstance(item, dict):
                raise ValueError("Each planned question must be a dictionary.")

            area = item.get("area")
            question = item.get("question")
            reason = item.get("reason")
            requirement_ids = item.get("requirement_ids", [])

            if area not in self.VALID_AREAS:
                raise ValueError(f"Invalid assessment area: {area}")

            if not isinstance(question, str) or not question.strip():
                raise ValueError("Question must be a non-empty string.")

            if "\n" in question or "\r" in question:
                raise ValueError("Question must be a single line.")

            if not isinstance(reason, str) or not reason.strip():
                raise ValueError("Reason must be a non-empty string.")

            if not isinstance(requirement_ids, list) or any(
                not isinstance(value, str) or not value.strip()
                for value in requirement_ids
            ):
                raise ValueError("requirement_ids must be a list of non-empty strings.")
            if len(requirement_ids) != len(set(requirement_ids)):
                raise ValueError("requirement_ids cannot contain duplicates.")

            normalized = deepcopy(item)
            normalized.update({
                "area": area,
                "question": question,
                "reason": reason,
                "requirement_ids": list(requirement_ids),
            })
            self._plan.append(normalized)

        self._next_index = 0
        self._asked_questions = []

    def next_question(self):
        """Return the next planned question, or None if exhausted."""

        if len(self._asked_questions) >= self.MAX_QUESTIONS:
            return None

        if self._next_index >= len(self._plan):
            return None

        question = deepcopy(self._plan[self._next_index])
        self._next_index += 1

        return question

    def insert_next_question(self, item):
        """Insert a validated adaptive question before the remaining plan."""
        if not isinstance(item, dict):
            return False
        area = item.get("area")
        question = item.get("question")
        reason = item.get("reason")
        if area not in self.VALID_AREAS:
            return False
        if not isinstance(question, str) or not question.strip() or "\n" in question or "\r" in question:
            return False
        if not isinstance(reason, str) or not reason.strip() or "\n" in reason or "\r" in reason:
            return False
        requirement_ids = item.get("requirement_ids", [])
        if not isinstance(requirement_ids, list) or any(
            not isinstance(value, str) or not value.strip()
            for value in requirement_ids
        ):
            return False
        if len(requirement_ids) != len(set(requirement_ids)):
            return False
        normalized = " ".join(question.split()).casefold()
        if any(" ".join(existing.split()).casefold() == normalized for existing in self._asked_questions):
            return False
        if any(" ".join(entry["question"].split()).casefold() == normalized for entry in self._plan):
            return False
        if self.asked_count >= self.MAX_QUESTIONS or self._next_index >= self.MAX_QUESTIONS:
            return False

        # Adaptive questions consume the same ten-question budget. If the
        # static plan is full, replace its last not-yet-suggested item.
        if len(self._plan) >= self.MAX_QUESTIONS:
            if self._next_index >= len(self._plan):
                return False
            self._plan.pop()
        normalized_item = deepcopy(item)
        normalized_item.update({
            "area": area,
            "question": " ".join(question.split()),
            "reason": " ".join(reason.split()),
            "requirement_ids": list(requirement_ids),
        })
        self._plan.insert(self._next_index, normalized_item)
        return True

    def record_asked(self, question):
        """Record the actual question asked during the interview."""

        if not isinstance(question, str) or not question.strip():
            return False

        if "\n" in question or "\r" in question:
            return False

        if len(self._asked_questions) >= self.MAX_QUESTIONS:
            return False

        self._asked_questions.append(question)
        return True

    def get_asked_questions(self):
        """Return a defensive copy of the actual questions asked."""

        return deepcopy(self._asked_questions)

    @property
    def planned_count(self):
        return len(self._plan)

    @property
    def suggested_count(self):
        return self._next_index

    @property
    def asked_count(self):
        return len(self._asked_questions)


