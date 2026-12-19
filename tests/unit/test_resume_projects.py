import pytest

from ai_interviewer.preparation.resume_projects import ResumeProjectExtractor


def test_extracts_project_name_overview_url_and_claims():
    resume = """\
EDUCATION
B.Tech

PROJECTS
Tlawng Raft - browser game (Jan 2026 - Mar 2026)
https://gitforge.example/user/tlawng-raft
- Built a 2D canvas game in plain JavaScript.
- Wrote 30 unit tests.

ACTIVITIES
- Member of coding club.
"""
    projects = ResumeProjectExtractor().extract(resume)

    assert len(projects) == 1
    project = projects[0]
    assert project.name == "Tlawng Raft"
    assert project.overview == "browser game"
    assert project.repo_url.endswith("/tlawng-raft")
    assert project.claims == (
        "Built a 2D canvas game in plain JavaScript.",
        "Wrote 30 unit tests.",
    )
    assert "Built a 2D canvas game" in project.source_text


def test_extracts_multiple_projects_without_mixing_claims():
    resume = """\
PROJECTS
Campus Eats - canteen food ordering backend (Java) | Feb 2026 - Mar 2026
https://gitforge.example/user/campus-eats
- Built the backend.
- Added wallet payments.

Splitkar - trip expense splitter (Java, command line) | Jun 2026
https://gitforge.example/user/splitkar
- Reads shared expenses from CSV.
- Calculates settlement payments.

ACHIEVEMENTS
- Coding contest finalist.
"""
    projects = ResumeProjectExtractor().extract(resume)

    assert [item.name for item in projects] == ["Campus Eats", "Splitkar"]
    assert projects[0].overview == "canteen food ordering backend (Java)"
    assert projects[1].overview == "trip expense splitter (Java, command line)"
    assert len(projects[0].claims) == 2
    assert len(projects[1].claims) == 2
    assert "wallet payments" not in projects[1].source_text


def test_preserves_original_source_line_locations():
    resume = """\
EDUCATION
B.Tech

PROJECTS
Project Alpha - a sample application
https://example.com/alpha
- Implemented a parser.

SKILLS
Python
"""
    project = ResumeProjectExtractor().extract(resume)[0]

    assert project.start_line == 5
    assert project.end_line == 7
    assert "Project Alpha - a sample application" in project.source_text


def test_project_without_url_or_description_is_not_enriched():
    resume = """\
PROJECTS
Project Beta
- Implemented a small tool.

EXPERIENCE
Intern
"""
    project = ResumeProjectExtractor().extract(resume)[0]

    assert project.name == "Project Beta"
    assert project.overview is None
    assert project.repo_url is None
    assert project.claims == ("Implemented a small tool.",)


def test_returns_empty_list_when_projects_section_is_missing():
    resume = """\
EDUCATION
B.Tech
SKILLS
Python
"""
    assert ResumeProjectExtractor().extract(resume) == []


def test_extracts_repository_url_from_project_heading_line():
    resume = """PROJECTS
Project: Log Viewer — searchable desktop tool | https://github.com/example/log-viewer.git
- Added filters and saved searches.

EDUCATION
Computer Science
"""

    project = ResumeProjectExtractor().extract(resume)[0]

    assert project.name == "Log Viewer"
    assert project.overview == "searchable desktop tool"
    assert project.repo_url == "https://github.com/example/log-viewer.git"
    assert project.claims == ("Added filters and saved searches.",)


def test_uppercase_project_title_is_not_mistaken_for_a_resume_section():
    resume = """PROJECT EXPERIENCE
RIVER RAFT
- Built a fixed-step canvas game.

Technical Skills
Python, JavaScript
"""

    project = ResumeProjectExtractor().extract(resume)[0]

    assert project.name == "RIVER RAFT"
    assert project.claims == ("Built a fixed-step canvas game.",)


def test_rejects_non_string_resume():
    import pytest

    with pytest.raises(ValueError):
        ResumeProjectExtractor().extract(None)


def test_extraction_is_deterministic():
    resume = """\
PROJECTS
Project Gamma - sample tool (Jan 2026)
- Added deterministic processing.
"""
    extractor = ResumeProjectExtractor()

    assert extractor.extract_dicts(resume) == extractor.extract_dicts(resume)


def test_removes_full_month_date_from_project_overview():
    resume = """\
PROJECTS
Parcel Tracker - REST API for tracking parcels (February 2026 - April 2026)
https://example.com/parcel-tracker
- Built a REST API.

EXPERIENCE
Student volunteer
"""
    project = ResumeProjectExtractor().extract(resume)[0]

    assert project.name == "Parcel Tracker"
    assert project.overview == "REST API for tracking parcels"


@pytest.mark.parametrize(
    "heading",
    ["Selected Projects", "Academic Projects", "Project Experience", "## Personal Projects", "Engineering Projects"],
)
def test_accepts_common_project_section_heading_variants(heading):
    resume = f"""SUMMARY
Student developer

{heading}
Project: Habit Helper — task planning tool
https://github.com/example/habit-helper.git
• Built a reminder scheduler.

Work Experience
Teaching assistant
"""

    project = ResumeProjectExtractor().extract(resume)[0]
    source = project.to_dict()["resume_source"]

    assert project.name == "Habit Helper"
    assert project.overview == "task planning tool"
    assert project.repo_url == "https://github.com/example/habit-helper.git"
    assert project.claims == ("Built a reminder scheduler.",)
    assert source["section"] == heading.strip("# ")
    assert source["section_start_line"] == 4
    assert source["start_line"] == 5
    assert source["end_line"] == 7
