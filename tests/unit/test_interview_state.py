import pytest

from ai_interviewer.interview.interview_state import InterviewState


def test_initial_state():
    state = InterviewState()

    assert state.phase == "not_started"
    assert state.turn_count == 0
    assert state.mode is None
    assert not state.is_completed


def test_start_interview_once():
    state = InterviewState()

    assert state.start("copilot") is True
    assert state.mode == "copilot"
    assert state.phase == "ready_to_suggest"
    assert state.start("ai_only") is False


def test_requirement_registry_is_validated_and_returned_as_a_copy():
    state = InterviewState()
    requirements = [{"id": "req_python_abc123", "requirement": "Python"}]

    assert state.set_requirement_registry(requirements)
    returned = state.requirement_registry
    returned[0]["requirement"] = "changed"
    assert state.requirement_registry == requirements
    assert state.set_requirement_registry([{"id": "", "requirement": "bad"}]) is False
    assert state.set_requirement_registry([
        {"id": "same", "requirement": "one"},
        {"id": "same", "requirement": "two"},
    ]) is False


def test_reject_invalid_mode():
    state = InterviewState()

    assert state.start("invalid") is False
    assert state.start(123) is False


def test_copilot_accepts_modified_question():
    state = InterviewState()

    assert state.start("copilot")
    assert state.register_suggestion("Explain the project.")
    assert state.register_asked("Explain your architecture instead.")
    assert state.record_answer("The system uses a modular architecture.")

    turns = state.get_turns()

    assert turns[0]["suggested_question"] == "Explain the project."
    assert turns[0]["question"] == "Explain your architecture instead."
    assert state.turn_count == 1
    assert state.phase == "ready_for_next_turn"


def test_question_must_be_followed_by_answer():
    state = InterviewState()
    state.start("copilot")
    state.register_suggestion("Explain the project.")

    assert state.register_asked("Explain the project.")
    assert state.register_asked("Explain the architecture.") is False
    assert state.register_suggestion("Another question.") is False

    assert state.record_answer("It is a web application.")
    assert state.record_answer("Another answer.") is False


def test_empty_answer_is_allowed():
    state = InterviewState()
    state.start("copilot")
    state.register_suggestion("Explain the project.")
    state.register_asked("Explain the project.")

    assert state.record_answer("") is True
    assert state.turn_count == 1
    assert state.get_turns()[0]["answer"] == ""


def test_notes_are_not_allowed_between_question_and_answer():
    state = InterviewState()
    state.start("copilot")

    assert state.can_notes()

    state.register_suggestion("Explain the project.")
    assert state.can_notes()

    state.register_asked("Explain the project.")
    assert not state.can_notes()

    state.record_answer("It is a web application.")
    assert state.can_notes()


def test_ai_only_requires_exact_suggested_question():
    state = InterviewState()
    state.start("ai_only")

    state.register_suggestion("Explain the project.")

    assert state.register_asked("Explain the architecture.") is False
    assert state.register_asked("Explain the project.") is True


def test_null_suggestion_ends_ai_only_interview():
    state = InterviewState()
    state.start("ai_only")

    assert state.register_suggestion(None)
    assert state.interview_ended
    assert state.phase == "ended"
    assert not state.can_suggest()
    assert state.complete()


def test_copilot_can_ask_own_question_after_null_suggestion():
    state = InterviewState()
    state.start("copilot")

    assert state.register_suggestion(None)
    assert not state.interview_ended
    assert state.register_asked("Tell me about your implementation.")
    assert state.record_answer("I used Python.")
    assert state.turn_count == 1


def test_report_allowed_without_questions():
    state = InterviewState()
    state.start("copilot")

    assert state.complete()
    assert state.is_completed
    assert state.phase == "completed"
    assert state.turn_count == 0
    assert not state.can_suggest()
    assert not state.complete()


def test_ten_question_limit():
    state = InterviewState()
    state.start("copilot")

    for number in range(1, 11):
        assert state.register_suggestion(f"Question {number}?")
        assert state.register_asked(f"Question {number}?")
        assert state.record_answer(f"Answer {number}.")

    assert state.turn_count == 10
    assert state.interview_ended
    assert not state.can_suggest()

    assert state.register_suggestion("Question 11?") is False


def test_turn_records_are_defensive_copies():
    state = InterviewState()
    state.start("copilot")
    state.register_suggestion("Explain the project.")
    state.register_asked("Explain the project.")
    state.record_answer("It is a web application.")

    turns = state.get_turns()
    turns[0]["answer"] = "Modified externally."

    assert state.get_turns()[0]["answer"] == "It is a web application."
