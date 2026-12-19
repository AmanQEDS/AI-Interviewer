import pytest

from ai_interviewer.interview.question_manager import QuestionManager


@pytest.fixture
def question_plan():
    return [
        {
            "area": "ownership",
            "question": "Explain your contribution to this project.",
            "reason": "Evaluate individual ownership.",
        },
        {
            "area": "understanding",
            "question": "Explain how the main component works.",
            "reason": "Evaluate technical understanding.",
        },
    ]


def test_questions_are_returned_in_order(question_plan):
    manager = QuestionManager(question_plan)

    first = manager.next_question()
    second = manager.next_question()

    assert first["area"] == "ownership"
    assert second["area"] == "understanding"


def test_returns_none_when_plan_is_exhausted(question_plan):
    manager = QuestionManager(question_plan)

    manager.next_question()
    manager.next_question()

    assert manager.next_question() is None


def test_rejects_invalid_plan():
    with pytest.raises(ValueError):
        QuestionManager("invalid")


def test_rejects_invalid_area():
    plan = [{
        "area": "invalid",
        "question": "Test question?",
        "reason": "Test reason.",
    }]

    with pytest.raises(ValueError):
        QuestionManager(plan)


def test_rejects_empty_question():
    plan = [{
        "area": "ownership",
        "question": " ",
        "reason": "Test reason.",
    }]

    with pytest.raises(ValueError):
        QuestionManager(plan)


def test_records_actual_questions():
    manager = QuestionManager([])

    assert manager.record_asked("Explain your implementation?")
    assert manager.asked_count == 1


def test_rejects_invalid_recorded_question():
    manager = QuestionManager([])

    assert manager.record_asked("") is False
    assert manager.record_asked(None) is False


def test_enforces_ten_question_limit():
    manager = QuestionManager([])

    for i in range(10):
        assert manager.record_asked(f"Question {i + 1}?")

    assert manager.record_asked("Question 11?") is False
    assert manager.asked_count == 10


def test_returned_question_is_defensive_copy(question_plan):
    manager = QuestionManager(question_plan)

    question = manager.next_question()
    question["question"] = "Modified externally"

    assert manager._plan[0]["question"] != "Modified externally"


def test_adaptive_question_is_inserted_before_remaining_plan(question_plan):
    manager = QuestionManager(question_plan)
    first = manager.next_question()
    assert first["area"] == "ownership"
    follow_up = {
        "area": "ownership",
        "question": "Which test verifies the contribution you described?",
        "reason": "The previous answer left its validation unclear.",
    }

    assert manager.insert_next_question(follow_up) is True
    assert manager.next_question()["question"] == follow_up["question"]
    assert manager.next_question()["area"] == "understanding"


def test_adaptive_question_rejects_duplicates(question_plan):
    manager = QuestionManager(question_plan)
    assert manager.insert_next_question(question_plan[0]) is False
