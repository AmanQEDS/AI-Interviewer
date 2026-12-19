from ai_interviewer.preparation.candidate_preparation import CandidatePreparationPipeline
from ai_interviewer.preparation.resume_projects import ResumeProjectExtractor


def test_harness_input_preparation_uses_shared_extraction_matching_and_indexing(tmp_path):
    repository = tmp_path / "tiny-app"
    repository.mkdir()
    source = repository / "app.py"
    source.write_text("def parse_rows(rows):\n    return [row.strip() for row in rows]\n", encoding="utf-8")
    resume = """PROJECTS
Tiny App - CSV cleanup command line tool
https://gitforge.example/demo/tiny-app
- Implemented CSV row cleanup.

EXPERIENCE
Student developer
"""
    job = """# Data Intern
## Requirements
- Python: transform CSV rows and write clean output.
"""

    result = CandidatePreparationPipeline().prepare_competition_input(
        resume,
        [{"name": "tiny-app", "url": "https://gitforge.example/demo/tiny-app", "path": str(repository)}],
        job,
    )

    assert [project.name for project in result["projects"]] == ["Tiny App"]
    assert result["project_repo_map"] == {"Tiny App": "tiny-app"}
    assert result["requirements"][0]["priority"] == "must_have"
    assert result["requirements"][0]["category"] == "technical"
    assert result["requirements"][0]["id"].startswith("req_python_transform_")
    assert result["project_match_details"]["Tiny App"]["method"] == "exact_url"
    assert result["repositories"]["tiny-app"]["indexed"]["records_added"] >= 1


def test_requirement_registry_has_stable_ids_categories_priority_and_source():
    job = """# Role
## Required Qualifications
- Python programming and unit testing.
## Preferred Qualifications
- Communicate clearly with cross-functional teams.
"""
    pipeline = CandidatePreparationPipeline()

    first = pipeline._extract_job_requirements(job)
    second = pipeline._extract_job_requirements(job)

    assert [item["id"] for item in first] == [item["id"] for item in second]
    assert first[0]["id"].startswith("req_python_programming_")
    assert first[0]["category"] == "technical"
    assert first[0]["priority"] == "must_have"
    assert first[0]["original_text"] == "- Python programming and unit testing."
    assert first[0]["location"] == {
        "section": "Required Qualifications", "line_start": 3, "line_end": 3,
    }
    assert first[1]["category"] == "soft"
    assert first[1]["priority"] == "preferred"


def test_project_matching_uses_repository_description_when_url_and_name_do_not_match():
    project = ResumeProjectExtractor().extract("""Projects
Campus Eats - canteen ordering system
- Built campus order management.
""")

    matches, details = CandidatePreparationPipeline._match_projects(
        project,
        [{"name": "order-app", "description": "campus eats canteen ordering system"}],
    )

    assert matches == {"Campus Eats": "order-app"}
    assert details["Campus Eats"]["method"] == "description_keywords"


def test_project_matching_leaves_tied_repository_candidates_unresolved():
    project = ResumeProjectExtractor().extract("""Projects
Campus Portal
""")

    matches, details = CandidatePreparationPipeline._match_projects(
        project,
        [{"name": "campus-portal"}, {"name": "campus_portal"}],
    )

    assert matches == {"Campus Portal": None}
    assert details["Campus Portal"]["status"] == "ambiguous"


def test_project_matching_uses_exact_url_when_resume_project_is_renamed():
    project = ResumeProjectExtractor().extract("""Projects
Personal Budgeting Dashboard
https://github.com/acme/ledger-core.git
""")

    matches, details = CandidatePreparationPipeline._match_projects(
        project,
        [
            {"name": "ledger-core", "url": "https://github.com/other/ledger-core"},
            {"name": "renamed-repository", "url": "https://github.com/acme/ledger-core/"},
        ],
    )

    assert matches == {"Personal Budgeting Dashboard": "renamed-repository"}
    assert details["Personal Budgeting Dashboard"]["method"] == "exact_url"


def test_project_matching_uses_exact_name_when_urls_are_missing():
    project = ResumeProjectExtractor().extract("""Projects
Campus Portal
""")

    matches, details = CandidatePreparationPipeline._match_projects(
        project, [{"name": "campus-portal"}],
    )

    assert matches == {"Campus Portal": "campus-portal"}
    assert details["Campus Portal"]["method"] == "exact_name_or_url_slug"


def test_project_matching_accepts_clear_name_similarity():
    project = ResumeProjectExtractor().extract("""Projects
Inventory Manager
""")

    matches, details = CandidatePreparationPipeline._match_projects(
        project, [{"name": "inventory-management"}],
    )

    assert matches == {"Inventory Manager": "inventory-management"}
    assert details["Inventory Manager"]["method"] == "name_similarity"
