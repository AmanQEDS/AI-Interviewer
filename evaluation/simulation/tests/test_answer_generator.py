from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import hashlib
import json

from evaluation.simulation.answer_generator import AnswerGenerator
from evaluation.simulation.answer_profiles import AnswerStyle
from evaluation.simulation.memory import InterviewMemory
from evaluation.simulation.profile import CandidateProfile, ProjectInfo
from evaluation.simulation.runner import write_result


class AnswerGeneratorTests(TestCase):
    def setUp(self):
        self.profile = CandidateProfile(
            candidate_id="sample",
            resume_text="Python project",
            job_description="Build reliable systems",
            projects=(ProjectInfo(
                name="selfchat", repository="selfchat", language="python", build_status="success",
                aliases=("selfchat",),
                resume_claims=({"text": "Stores notes as JSONL records.", "line": 8},),
                code_units=({"repo": "selfchat", "path": "selfchat/store.py", "symbol": "Store._append",
                             "symbol_type": "method", "start_line": 12, "end_line": 18,
                             "excerpt": "Append one JSONL record to the notes file.", "category": "implementation", "metadata": {}},
                            {"repo": "selfchat", "path": "resume.txt", "symbol": "selfchat", "symbol_type": "resume_claim",
                             "start_line": 8, "end_line": 8, "excerpt": "Stores notes as JSONL records.",
                             "category": "resume_claim", "metadata": {}}),
            ),),
        )

    def test_strong_answer_uses_real_file_and_symbol(self):
        answer = AnswerGenerator().generate("How does the store append records?", self.profile, InterviewMemory(), AnswerStyle.STRONG, project="selfchat")
        self.assertIn("selfchat/store.py", answer)
        self.assertIn("Store._append", answer)

    def test_weak_answer_is_brief_but_evidence_bounded(self):
        answer = AnswerGenerator().generate("How does the store append records?", self.profile, InterviewMemory(), AnswerStyle.WEAK, project="selfchat")
        self.assertIn("hazy", answer)
        self.assertIn("JSONL records", answer)

    def test_unmatched_project_returns_uncertainty(self):
        answer = AnswerGenerator().generate("Explain this", self.profile, InterviewMemory(), AnswerStyle.STRONG, project="missing")
        self.assertIn("which project you mean", answer)

    def test_memory_retains_turns_and_topics(self):
        memory = InterviewMemory()
        memory.add("How?", "From store.py", "understanding")
        self.assertEqual(memory.topics_covered, {"understanding"})
        self.assertEqual(memory.as_context()[0]["answer"], "From store.py")

    def test_profiles_change_knowledge_and_not_only_length(self):
        generator = AnswerGenerator()
        answers = {style: generator.generate("How does selfchat store notes?", self.profile, InterviewMemory(), style, project="selfchat")
                   for style in AnswerStyle}
        self.assertEqual(len(set(answers.values())), 3)
        self.assertIn("Append one JSONL record", answers[AnswerStyle.STRONG])
        self.assertIn("high-level", answers[AnswerStyle.PARTIAL])
        self.assertIn("hazy", answers[AnswerStyle.WEAK])

    def test_local_llm_failure_is_reported_as_fallback(self):
        generator = AnswerGenerator(use_local_llm=True)
        with patch.object(generator, "_local_answer", side_effect=TimeoutError("server timed out")):
            result = generator.generate_result("How does selfchat store notes?", self.profile, InterviewMemory(), AnswerStyle.STRONG, project="selfchat")
        self.assertEqual(result.answer_provider, "deterministic_fallback")
        self.assertEqual(result.requested_provider, "local_llm")
        self.assertIn("TimeoutError", result.fallback_reason)

    def test_local_llm_empty_final_content_does_not_use_reasoning_text(self):
        generator = AnswerGenerator(use_local_llm=True)
        generator.last_raw_response = {"choices": [{"message": {"content": "", "reasoning_content": "Answer-like text"},
                                                     "finish_reason": "stop"}], "usage": {"completion_tokens": 512}}
        with patch.object(generator, "_local_answer", side_effect=ValueError("Local model returned empty final content")):
            result = generator.generate_result("How does selfchat store notes?", self.profile, InterviewMemory(),
                                               AnswerStyle.STRONG, project="selfchat")
        self.assertEqual(result.answer_provider, "deterministic_fallback")
        self.assertIn("raw_response_saved=", result.fallback_reason)

    def test_local_llm_answer_needs_reference_and_excerpt_terms(self):
        generator = AnswerGenerator(use_local_llm=True)
        with patch.object(generator, "_local_answer", return_value="selfchat/store.py proves I implemented a distributed database."):
            result = generator.generate_result("How does selfchat store notes?", self.profile, InterviewMemory(), AnswerStyle.STRONG, project="selfchat")
        self.assertEqual(result.answer_provider, "deterministic_fallback")
        self.assertTrue(result.fallback_reason.startswith("evidence_reference_check_failed"))

    def test_retrieval_is_project_scoped_and_downgrades_imports(self):
        raft = ProjectInfo(name="Tlawng Raft", repository="tlawng-raft", language="javascript", build_status="success",
                           aliases=("tlawngraft",), code_units=(
            {"repo": "tlawng-raft", "path": "src/world.js", "symbol": "updateRaft", "start_line": 20, "end_line": 31,
             "excerpt": "The fixed timestep updates the raft and applies river collisions.", "category": "implementation", "metadata": {}},
            {"repo": "tlawng-raft", "path": "src/main.js", "symbol": "./world.js.updateRaft", "start_line": 1, "end_line": 1,
             "excerpt": "import updateRaft from world.js", "category": "import", "metadata": {"kind": "import"}},
        ))
        unrelated = ProjectInfo(name="selfchat", repository="selfchat", language="python", build_status="success",
                                aliases=("selfchat",), code_units=({"repo": "selfchat", "path": "selfchat/store.py", "symbol": "Store._append",
                                "start_line": 10, "end_line": 20, "excerpt": "Append JSONL records to disk.", "category": "implementation", "metadata": {}},))
        profile = CandidateProfile("multi", "", "", (raft, unrelated))
        retrieval = AnswerGenerator().retrieve("Why did you use a fixed timestep for Tlawng Raft?", profile, project="Tlawng Raft")
        self.assertEqual(retrieval.status, "retrieved")
        self.assertTrue(retrieval.evidence)
        self.assertEqual({item["repo"] for item in retrieval.evidence}, {"tlawng-raft"})
        self.assertNotIn("import", {item["category"] for item in retrieval.evidence})
        self.assertTrue(all(item["retrieval_score"] is not None and item["selection_reason"] for item in retrieval.evidence))

    def test_import_only_matches_are_not_reported_as_implementation(self):
        project = ProjectInfo(name="selfchat", repository="selfchat", language="python", build_status="success",
                              aliases=("selfchat",), code_units=({"repo": "selfchat", "path": "selfchat/cli.py", "symbol": "selfchat.export",
                              "start_line": 1, "end_line": 1, "excerpt": "from selfchat.export import export_notes",
                              "category": "import", "metadata": {"kind": "import"}},))
        result = AnswerGenerator().retrieve("Explain selfchat export", CandidateProfile("x", "", "", (project,)), project="selfchat")
        self.assertEqual(result.status, "supporting_only")
        self.assertEqual(result.absence_claim, "not_established")

    def test_no_match_is_not_claimed_as_semantic_absence(self):
        result = AnswerGenerator().retrieve("Explain SQL joins", self.profile, project="selfchat")
        self.assertEqual(result.status, "not_found_in_index")
        self.assertEqual(result.absence_claim, "not_established")

    def test_memory_is_bounded_and_detects_repeated_questions(self):
        memory = InterviewMemory(max_turns=2)
        memory.add("How does storage work?", "It appends records.", "understanding")
        self.assertTrue(memory.repeated_question("How does storage work?"))
        memory.add("Why JSONL?", "It keeps records line by line.", "design_reasoning")
        memory.add("What is the CLI?", "A command line tool.", "understanding")
        self.assertEqual(len(memory.turns), 2)

    def test_memory_tracks_claim_status_and_suggests_evidence_follow_up(self):
        memory = InterviewMemory()
        memory.add("How does storage work?", "It appends rows.", "understanding")
        memory.record_claim_checks(({"claim": "It appends rows.", "status": "unverified", "evidence_ids": []},))
        self.assertEqual(memory.claims[-1]["status"], "unverified")
        self.assertIn("verify this detail", memory.suggest_follow_up({"append"}))

    def test_local_endpoint_rejects_external_hosts_and_credentials(self):
        with self.assertRaises(ValueError):
            AnswerGenerator(use_local_llm=True, endpoint="https://example.org/v1/chat/completions")
        with self.assertRaises(ValueError):
            AnswerGenerator(use_local_llm=True, endpoint="http://user:pass@127.0.0.1:8080/v1/chat/completions")
        with self.assertRaises(ValueError):
            AnswerGenerator(use_local_llm=True, timeout=float("inf"))

    def test_profile_summary_does_not_dump_resume_or_job_description(self):
        summary = self.profile.to_dict()
        self.assertNotIn("resume_text", summary)
        self.assertNotIn("job_description", summary)

    def test_output_writer_creates_json_and_never_overwrites(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "nested" / "run.json"
            write_result({"ok": True}, target)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"ok": True})
            with self.assertRaises(FileExistsError):
                write_result({"ok": False}, target)

    def test_question_intents_cover_what_how_why_debugging_and_hypothetical(self):
        generator = AnswerGenerator()
        cases = {
            "What does the store do?": "what",
            "How does the store append records?": "how",
            "Why did the store use JSONL?": "design_reasoning",
            "What broke when the append failed?": "debugging",
            "What if the store used SQLite?": "hypothetical",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                self.assertEqual(generator.retrieve(question, self.profile, project="selfchat").interpretation.intent, expected)

    def test_call_edge_adds_related_evidence_and_marks_unresolved_confidence(self):
        project = ProjectInfo(
            name="sample", repository="sample", language="python", build_status="unknown", aliases=("sample",),
            code_units=(
                {"repo": "sample", "path": "app.py", "symbol": "Handler.route", "symbol_type": "method",
                 "start_line": 1, "end_line": 2, "excerpt": "def route(request):\n    dispatch(request)",
                 "category": "implementation", "evidence_id": "route-id", "metadata": {}},
                {"repo": "sample", "path": "store.py", "symbol": "Store.write", "symbol_type": "method",
                 "start_line": 1, "end_line": 2, "excerpt": "def write(event):\n    append(event)",
                 "category": "implementation", "evidence_id": "write-id", "metadata": {}},
            ),
            call_edges=({"path": "app.py", "line": 2, "caller": "Handler.route", "callee": "Store.write",
                         "resolution": "unresolved", "language": "python"},),
        )
        profile = CandidateProfile("x", "", "", (project,))
        result = AnswerGenerator().retrieve("How does Handler route a request?", profile, project="sample", limit=4)
        related = next(item for item in result.evidence if item["symbol"] == "Store.write")
        self.assertEqual(related["relationship"]["confidence"], "unresolved_name_only")
        self.assertEqual(related["relationship"]["kind"], "caller_calls_callee")

    def test_stale_source_is_rejected_instead_of_returned_as_evidence(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "store.py"
            source.write_text("def save_record():\n    return True\n", encoding="utf-8")
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            project = ProjectInfo(
                name="sample", repository="sample", language="python", build_status="unknown", aliases=("sample",),
                code_units=({"repo": "sample", "path": "store.py", "symbol": "save_record", "symbol_type": "function",
                             "start_line": 1, "end_line": 2, "excerpt": "save record", "category": "implementation",
                             "content_hash": digest, "evidence_id": "stable-id", "metadata": {}},),
                source_hashes={"store.py": digest},
            )
            profile = CandidateProfile("x", "", "", (project,), repository_paths={"sample": str(root)})
            source.write_text("def save_record():\n    return False\n", encoding="utf-8")
            result = AnswerGenerator().retrieve("How does save_record save a record?", profile, project="sample")
        self.assertEqual(result.status, "retrieval_failed_or_incomplete")
        self.assertEqual(result.evidence, ())
        self.assertIn("stale_evidence_source_hash_mismatch", {item["error"] for item in result.indexing_errors})

    def test_claim_checks_report_supported_contradicted_and_unverified(self):
        evidence = ({"evidence_id": "source-1", "excerpt": "The feature accepts records and stores them in JSONL."},)
        answer = "The feature accepts JSONL records. The feature does not accept records. PostgreSQL runs every request."
        checks = AnswerGenerator._claim_checks(answer, evidence)
        self.assertEqual([item["status"] for item in checks], ["supported", "contradicted", "unverified"])
        self.assertEqual(checks[0]["evidence_ids"], ["source-1"])
