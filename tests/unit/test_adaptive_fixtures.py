from evaluation.adaptive_fixtures import select_answer_fixture


FIXTURES = [
    {"id": "understanding", "project": "alpha", "area": "understanding",
     "question_patterns": ["walk me through"], "answer": "A"},
    {"id": "ownership", "project": "alpha", "area": "ownership",
     "question_patterns": ["personally implement"], "answer": "B"},
    {"id": "followup", "project": "alpha", "area": "understanding",
     "question_patterns": ["which input case"], "answer": "C"},
    {"id": "empty", "project": "alpha", "area": "design_reasoning",
     "question_patterns": ["trade-off"], "answer": ""},
]


def test_selects_fixture_for_actual_question_project_and_area():
    selected = select_answer_fixture({
        "question": "Walk me through the application?", "project": "alpha", "area": "understanding"
    }, FIXTURES)
    assert selected["id"] == "understanding"


def test_does_not_use_answer_fixture_from_wrong_project():
    assert select_answer_fixture({
        "question": "Walk me through the application?", "project": "beta", "area": "understanding"
    }, FIXTURES) is None


def test_does_not_reuse_fixture_for_an_earlier_question():
    selected = select_answer_fixture({
        "question": "Which input case does the parser test?", "project": "alpha", "area": "understanding"
    }, FIXTURES, {"understanding"})
    assert selected["id"] == "followup"


def test_preserves_an_explicit_empty_answer_fixture():
    selected = select_answer_fixture({
        "question": "What trade-off shaped this design?", "project": "alpha", "area": "design_reasoning"
    }, FIXTURES)
    assert selected["id"] == "empty"
    assert selected["answer"] == ""


def test_unrelated_question_has_no_turn_position_fallback():
    assert select_answer_fixture({
        "question": "Explain your favorite food?", "project": "alpha", "area": "understanding"
    }, FIXTURES) is None


def test_selects_adaptive_follow_up_for_its_actual_question():
    selected = select_answer_fixture({
        "question": "Which input case does the parser test?", "project": "alpha", "area": "understanding"
    }, FIXTURES)
    assert selected["id"] == "followup"
