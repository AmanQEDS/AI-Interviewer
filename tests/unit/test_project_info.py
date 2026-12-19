from ai_interviewer.repository.project_info import (
    get_project_name,
    get_project_version,
)


def test_project_name():
    assert get_project_name() == "Evidence-Grounded AI Interviewer"


def test_project_version():
    assert get_project_version() == "0.1.0"
