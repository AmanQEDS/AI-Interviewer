import json

from ai_interviewer.repository.project_understanding import (
    ProjectUnderstandingEngine,
)


def test_analyzes_repository_and_groups_symbols_by_module(tmp_path):
    repo = tmp_path / "risk_project"
    models = repo / "models"
    tests = repo / "tests"

    models.mkdir(parents=True)
    tests.mkdir()

    (models / "risk_model.py").write_text(
        '''
class RiskModel:
    """Calculate portfolio risk."""

    def calculate_var(self, returns):
        return min(returns)
''',
        encoding="utf-8",
    )

    (tests / "test_risk_model.py").write_text(
        '''
def test_calculate_var():
    assert True
''',
        encoding="utf-8",
    )

    engine = ProjectUnderstandingEngine()
    profile = engine.analyze(repo, "risk-project")

    assert profile["schema_version"] == "2.0"
    assert profile["repository"]["name"] == "risk-project"
    assert profile["repository"]["language"] == "python"

    assert profile["analysis"]["files_scanned"] == 2
    assert profile["analysis"]["records_extracted"] == 3
    assert profile["analysis"]["modules_analyzed"] == 2

    module_paths = [
        module["path"] for module in profile["modules"]
    ]

    assert module_paths == [
        "models/risk_model.py",
        "tests/test_risk_model.py",
    ]

    risk_module = profile["modules"][0]

    symbols = {
        symbol["name"]: symbol
        for symbol in risk_module["symbols"]
    }

    assert "RiskModel" in symbols
    assert "RiskModel.calculate_var" in symbols
    assert symbols["RiskModel"]["type"] == "class"
    assert symbols["RiskModel"]["docstring"] == "Calculate portfolio risk."


def test_empty_repository_produces_empty_profile(tmp_path):
    repo = tmp_path / "empty_project"
    repo.mkdir()

    engine = ProjectUnderstandingEngine()
    profile = engine.analyze(repo, "empty-project")

    assert profile["analysis"]["files_scanned"] == 0
    assert profile["analysis"]["records_extracted"] == 0
    assert profile["analysis"]["modules_analyzed"] == 0
    assert profile["modules"] == []
    assert profile["analysis"]["errors"] == []


def test_syntax_error_is_reported_without_aborting_analysis(tmp_path):
    repo = tmp_path / "mixed_project"
    repo.mkdir()

    (repo / "broken.py").write_text(
        "def broken(:\n    pass\n",
        encoding="utf-8",
    )

    (repo / "valid.py").write_text(
        "def calculate():\n    return 42\n",
        encoding="utf-8",
    )

    engine = ProjectUnderstandingEngine()
    profile = engine.analyze(repo, "mixed-project")

    assert profile["analysis"]["files_scanned"] == 2
    assert profile["analysis"]["records_extracted"] == 1
    assert profile["analysis"]["modules_analyzed"] == 1

    assert len(profile["analysis"]["errors"]) == 1
    assert profile["analysis"]["errors"][0]["path"] == "broken.py"
    assert profile["modules"][0]["path"] == "valid.py"


def test_profile_is_deterministic_and_does_not_expose_absolute_root(tmp_path):
    repo = tmp_path / "deterministic_project"
    repo.mkdir()

    (repo / "z_module.py").write_text(
        "def second():\n    return 2\n",
        encoding="utf-8",
    )

    (repo / "a_module.py").write_text(
        "def first():\n    return 1\n",
        encoding="utf-8",
    )

    engine = ProjectUnderstandingEngine()

    first = engine.analyze(repo, "demo")
    second = engine.analyze(repo, "demo")

    assert first == second

    module_paths = [
        module["path"] for module in first["modules"]
    ]

    assert module_paths == ["a_module.py", "z_module.py"]

    serialized = json.dumps(first)
    assert str(repo.resolve()) not in serialized

def test_includes_module_with_only_imports_and_constants(tmp_path):
    repo = tmp_path / "imports_project"
    repo.mkdir()

    (repo / "settings.py").write_text(
        "import os\nimport numpy as np\n\nRISK_THRESHOLD = 0.05\n",
        encoding="utf-8",
    )

    engine = ProjectUnderstandingEngine()
    profile = engine.analyze(repo, "imports-project")

    assert profile["analysis"]["files_scanned"] == 1
    assert profile["analysis"]["modules_analyzed"] == 1
    assert len(profile["modules"]) == 1
    assert profile["modules"][0]["path"] == "settings.py"
    assert {symbol["name"] for symbol in profile["modules"][0]["symbols"]} == {
        "os",
        "numpy",
    }


def test_includes_empty_python_module(tmp_path):
    repo = tmp_path / "empty_module_project"
    repo.mkdir()

    (repo / "empty.py").write_text("", encoding="utf-8")

    engine = ProjectUnderstandingEngine()
    profile = engine.analyze(repo, "empty-module-project")

    assert profile["analysis"]["files_scanned"] == 1
    assert profile["analysis"]["modules_analyzed"] == 1
    assert profile["modules"][0]["path"] == "empty.py"
    assert profile["modules"][0]["symbols"] == []
