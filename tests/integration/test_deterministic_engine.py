import pytest

from ai_interviewer.interview.deterministic_engine import DeterministicInterviewEngine


@pytest.fixture
def plan():
    return [
        {
            "area": "ownership",
            "question": "Explain your contribution.",
            "reason": "Assess individual ownership.",
        },
        {
            "area": "understanding",
            "question": "How does the main component work?",
            "reason": "Assess technical understanding.",
        },
    ]


def test_engine_starts_successfully(plan):
    engine = DeterministicInterviewEngine()

    assert engine.start("copilot", plan) is True


def test_engine_rejects_invalid_evidence_context(plan):
    engine = DeterministicInterviewEngine()

    assert engine.start("copilot", plan, evidence_context="invalid") is False
    assert engine.state.phase == "not_started"


def test_engine_accepts_none_evidence_context(plan):
    engine = DeterministicInterviewEngine()

    assert engine.start("copilot", plan, evidence_context=None) is True
    assert engine._evidence_context == {}


def test_engine_copies_evidence_context(plan):
    engine = DeterministicInterviewEngine()
    context = {"answers_by_turn": {1: "Original answer"}}

    assert engine.start("copilot", plan, evidence_context=context) is True

    context["answers_by_turn"][1] = "Modified answer"

    assert engine._evidence_context["answers_by_turn"][1] == "Original answer"


def test_engine_verifies_and_stores_resume_evidence(plan, tmp_path):
    resume = tmp_path / "resume.txt"
    resume.write_text(
        "Developed a Python data processing application.",
        encoding="utf-8",
    )

    engine = DeterministicInterviewEngine()

    context = {
        "resume_text_path": str(resume),
        "data_root": str(tmp_path),
    }

    assert engine.start("copilot", plan, evidence_context=context) is True

    evidence = {
        "type": "resume",
        "quote": "Python data processing application",
    }

    assert engine.add_evidence(evidence) is True

    records = engine.get_evidence()

    assert len(records) == 1
    assert records[0]["verified"] is True
    assert records[0]["evidence"] == evidence


def test_engine_cannot_start_twice(plan):
    engine = DeterministicInterviewEngine()

    assert engine.start("copilot", plan) is True
    assert engine.start("copilot", plan) is False


def test_suggestion_returns_planned_question(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)

    suggestion = engine.suggest()

    assert suggestion["question"] == "Explain your contribution."
    assert suggestion["area"] == "ownership"


def test_interview_turn_completes(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)

    suggestion = engine.suggest()

    assert engine.asked(suggestion["question"]) is True
    assert engine.record("I developed the API and database layer.") is True
    assert engine.state.turn_count == 1


def test_copilot_can_ask_its_own_question(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)

    engine.suggest()

    assert engine.asked("Describe the hardest technical decision.") is True
    assert engine.record("I compared two database designs.") is True


def test_ai_only_requires_exact_suggested_question(plan):
    engine = DeterministicInterviewEngine()
    engine.start("ai_only", plan)

    suggestion = engine.suggest()

    assert engine.asked("A different question?") is False
    assert engine.asked(suggestion["question"]) is True


def test_engine_rejects_answer_without_question(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)

    assert engine.record("An answer without a question.") is False


def test_finish_returns_interview_snapshot(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)

    suggestion = engine.suggest()
    engine.asked(suggestion["question"])
    engine.record("I built the backend.")

    result = engine.finish()

    assert result["status"] == "completed"
    assert result["turn_count"] == 1
    assert len(result["turns"]) == 1


def test_cannot_continue_after_finish(plan):
    engine = DeterministicInterviewEngine()
    engine.start("copilot", plan)
    engine.finish()

    assert engine.suggest() is None


def test_ai_only_ends_when_no_questions_remain():
    engine = DeterministicInterviewEngine()
    engine.start("ai_only", [])

    suggestion = engine.suggest()

    assert suggestion["question"] is None
    assert engine.state.interview_ended is True
    assert engine.asked("Any question?") is False


def test_invalid_plan_does_not_start_engine():
    engine = DeterministicInterviewEngine()

    assert engine.start("copilot", "not a plan") is False
    assert engine.state.phase == "not_started"



def test_engine_tracks_answer_evidence_by_turn(plan):
    from ai_interviewer.interview.deterministic_engine import DeterministicInterviewEngine
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    engine = DeterministicInterviewEngine()
    assert engine.start("copilot", plan) is True

    suggestion = engine.suggest()
    assert engine.asked(suggestion["question"]) is True

    answer = "I implemented JWT authentication with refresh tokens."
    assert engine.record(answer) is True

    assert engine._evidence_context["answers_by_turn"] == {1: answer}

    evidence = {
        "type": "answer",
        "turn": 1,
        "quote": "JWT authentication with refresh tokens.",
    }
    assert verify_evidence(evidence, engine._evidence_context) is True


def test_engine_tracks_multiple_answers_using_actual_turn_numbers(plan):
    from ai_interviewer.interview.deterministic_engine import DeterministicInterviewEngine
    from ai_interviewer.evidence_layer.evidence_manager import verify_evidence

    engine = DeterministicInterviewEngine()
    assert engine.start("copilot", plan) is True

    first = engine.suggest()
    assert engine.asked(first["question"]) is True
    assert engine.record("I designed the database schema.") is True

    second = engine.suggest()
    assert second is not None
    assert engine.asked(second["question"]) is True
    assert engine.record("I used indexing to improve query performance.") is True

    answers = engine._evidence_context["answers_by_turn"]
    assert answers == {
        1: "I designed the database schema.",
        2: "I used indexing to improve query performance.",
    }

    evidence = {
        "type": "answer",
        "turn": 2,
        "quote": "indexing to improve query performance",
    }
    assert verify_evidence(evidence, engine._evidence_context) is True


def test_engine_does_not_track_rejected_answer(plan):
    from ai_interviewer.interview.deterministic_engine import DeterministicInterviewEngine

    engine = DeterministicInterviewEngine()
    assert engine.start("copilot", plan) is True

    assert engine.record("This answer has no asked question.") is False
    assert "answers_by_turn" not in engine._evidence_context
    assert engine.state.turn_count == 0
