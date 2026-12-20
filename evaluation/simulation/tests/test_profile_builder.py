from pathlib import Path
from unittest import TestCase
from urllib.parse import urlsplit

from ai_interviewer.preparation.competition_input import load_candidate

from evaluation.simulation.profile_builder import _normalize, _project_sections


ROOT = Path(__file__).resolve().parents[3]


class ProfileBuilderTests(TestCase):
    def test_all_six_resume_project_names_map_to_manifest_slugs(self):
        for number in range(1, 7):
            with self.subTest(candidate=number):
                candidate_dir = ROOT / "vendor" / "starter-kit" / "candidates" / f"candidate_{number:02d}"
                candidate = load_candidate(candidate_dir)
                resume_projects = _project_sections(candidate.resume_text)
                resume_slugs = {_normalize(project["slug"]) for project in resume_projects}
                for repo in candidate.repositories:
                    slug = urlsplit(repo.url).path.rstrip("/").split("/")[-1]
                    self.assertIn(_normalize(slug), resume_slugs)

    def test_project_sections_keep_claims_and_display_name(self):
        projects = _project_sections("PROJECTS\nTlawng Raft - browser game (Jan 2026)\nhttps://example.test/tlawng-raft\n- Used a fixed timestep.\nACTIVITIES\n- Club member.")
        self.assertEqual(projects[0]["name"], "Tlawng Raft")
        self.assertEqual(projects[0]["slug"], "tlawng-raft")
        self.assertEqual(projects[0]["claims"][0]["text"], "Used a fixed timestep.")
        self.assertGreater(projects[0]["claims"][0]["line"], 0)
