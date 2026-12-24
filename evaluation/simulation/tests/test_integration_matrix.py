"""Slow, local-only integration coverage for the six competition fixtures."""

from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from evaluation.simulation.answer_profiles import AnswerStyle
from evaluation.simulation.runner import run_simulation
from ai_interviewer.protocol.intelligence import LocalLlamaCppProvider


ROOT = Path(__file__).resolve().parents[3]
CANDIDATES = ROOT / "vendor" / "starter-kit" / "candidates"
SHARED_JD = ROOT / "vendor" / "starter-kit" / "ranking" / "job_description.md"


class SimulationIntegrationTests(TestCase):
    def test_all_candidates_modes_and_styles_complete_without_llm(self):
        for candidate_number in range(1, 7):
            candidate = CANDIDATES / f"candidate_{candidate_number:02d}"
            for mode in ("ai_only", "copilot"):
                for style in AnswerStyle:
                    with self.subTest(candidate=candidate_number, mode=mode, style=style.value):
                        result = run_simulation(candidate, mode=mode, style=style, max_questions=10)
                        self.assertEqual(result["candidate"], f"candidate_{candidate_number:02d}")
                        self.assertEqual(result["mode"], mode)
                        self.assertEqual(result["answer_style"], style.value)
                        self.assertLessEqual(len(result["turns"]), 10)
                        self.assertTrue(result["turns"])
                        self.assertTrue(all(turn["answer"].strip() for turn in result["turns"]))
                        self.assertTrue(all(turn["claim_checks"] for turn in result["turns"]))
                        self.assertTrue(all("timings_ms" in turn for turn in result["turns"]))
                        self.assertTrue(all(item.get("evidence_id") for turn in result["turns"]
                                            for item in turn["retrieval"]["evidence"]))
                        self.assertTrue(all(item.get("repository_commit") for turn in result["turns"]
                                            for item in turn["retrieval"]["evidence"]))
                        self.assertTrue(all(project["indexing_status"] in {"complete", "partial", "failed"}
                                            for project in result["profile"]["projects"]))
                        self.assertTrue(all(project["commit_sha"] for project in result["profile"]["projects"]))
                        self.assertTrue(all(project["source_hash_count"] > 0 for project in result["profile"]["projects"]))
                        self.assertEqual(result["answer_generation_providers_used"], ["deterministic_simulator"])
                        self.assertEqual(result["interviewer_assessment_providers_used"], ["deterministic"])
                        self.assertIn("not scored", result["evaluation_note"])
                        if candidate_number == 6:
                            self.assertEqual({project["build_status"] for project in result["profile"]["projects"]}, {"failure", "success"})

    def test_candidate_and_shared_job_description_paths_are_reported(self):
        candidate = CANDIDATES / "candidate_01"
        local = run_simulation(candidate, max_questions=1)
        shared = run_simulation(candidate, max_questions=1, job_description_path=SHARED_JD)
        self.assertEqual(local["job_description_source"], "candidate:job_description.md")
        self.assertEqual(shared["job_description_source"], "shared:job_description.md")
        self.assertNotEqual(local["profile"]["job_description_char_count"], shared["profile"]["job_description_char_count"])

    def test_local_assessment_provider_is_selected_independently(self):
        with patch("evaluation.simulation.runner.CompetitionInterviewer") as interviewer_class:
            interviewer_class.return_value.start.return_value = {"summary": "test"}
            interviewer_class.return_value.suggest.return_value = {"question": None}
            interviewer_class.return_value.report.return_value = {}
            result = run_simulation(CANDIDATES / "candidate_01", max_questions=1,
                                    assessment_provider="local_llm", use_local_llm=False)
        provider = interviewer_class.call_args.kwargs["provider"]
        self.assertIsInstance(provider, LocalLlamaCppProvider)
        self.assertEqual(result["assessment_provider_requested"], "local_llm")
        self.assertEqual(result["answer_generation_providers_used"], [])
