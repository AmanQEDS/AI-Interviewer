"""Competition protocol adapter over the shared interviewer foundation."""

from __future__ import annotations

import re
import os
import unicodedata
import subprocess
from pathlib import Path

from ai_interviewer.protocol.intelligence import DeterministicProvider, IntelligenceProvider, LocalLlamaCppProvider
from ai_interviewer.interview.intelligence_engine import SharedAIIntelligenceEngine


QUESTION_LIMIT = 10
def _read(path: str | Path) -> str:
    return Path(path).read_bytes().decode("utf-8", "replace")


def _quote(text: str) -> str:
    return " ".join(text.split())[:120]


def _record_evidence(record) -> dict:
    return {
        "type": "code", "repo": record.repo, "path": record.path,
        "start_line": record.start_line, "end_line": record.end_line,
        "evidence_kind": record.evidence_type,
    }


def _protocol_citation(item: dict) -> dict:
    """Strip private prompt context and keep only report citation fields."""
    keys = ("type", "repo", "path", "start_line", "end_line", "evidence_kind", "turn", "quote")
    return {key: item[key] for key in keys if key in item}


class CompetitionInterviewer:
    """Implements start/suggest/asked/record/notes/report/rank."""

    def __init__(self, provider: IntelligenceProvider | None = None):
        selected_provider = provider
        if selected_provider is None and os.getenv("AI_INTERVIEWER_LOCAL_LLM", "").casefold() in {"1", "true", "yes"}:
            selected_provider = LocalLlamaCppProvider()
        self.provider = selected_provider or DeterministicProvider()
        self.intelligence = SharedAIIntelligenceEngine(self.provider)
        self.mode = "copilot"
        self.projects: list[dict] = []
        self.plan: list[dict] = []
        self.turns: list[dict] = []
        self.requirements: list[dict] = []
        self._pending: dict | None = None
        self._asked: str | None = None
        self._suggested = False
        self._awaiting_answer = False
        self._resume = ""
        self._jd = ""
        self._builds: dict[str, dict] = {}
        self._repository_data: dict[str, dict] = {}
        self._asked_area: str | None = None
        self._providers_used: list[str] = []
        self._resume_emails: set[str] = set()
        self._signed_commits: dict[str, str | None] = {}
        self._active_requirement_ids: list[str] = []

    def start(self, resume, repos, job_description, build_results, mode):
        self.mode = mode
        self._resume = _read(resume["text_path"])
        self._resume_emails = {value.casefold() for value in re.findall(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", self._resume, re.I)}
        self._jd = _read(job_description["path"])
        prepared = self.intelligence.prepare_competition_input(self._resume, repos, self._jd)
        self.requirements = prepared["requirements"]
        self._builds = {item["repo"]: item for item in build_results}
        extracted = prepared["projects"]
        matches = prepared["project_repo_map"]
        match_details = prepared.get("project_match_details", {})
        repo_by_name = {r["name"]: r for r in repos}
        self._repository_data = prepared["repositories"]
        self.projects = []
        for project in extracted:
            repo_name = matches.get(project.name)
            repo = repo_by_name.get(repo_name) if repo_name else None
            internal_project = self._project(project, repo)
            internal_project["repository_match"] = match_details.get(project.name, {
                "repository": repo_name, "status": "matched" if repo_name else "unresolved",
                "method": None, "score": None, "candidates": [],
            })
            internal_project["requirement_ids"] = self.intelligence.preparation._related_requirement_ids(
                " ".join((project.name, project.overview or "", *project.claims)),
                self.requirements,
            )
            internal_project["brief"]["repository_match"] = internal_project["repository_match"]
            self.projects.append(internal_project)
        if not self.projects:
            for repo in repos:
                self.projects.append(self._repo_only_project(repo))
        self.projects.sort(key=lambda p: (-p["relevance_score"], p["resume_order"]))
        self._signed_commits = {
            project["repo"]: self._signed_resume_identity_commit(project.get("root"))
            for project in self.projects if project.get("repo")
        }
        self.plan = self._make_plan()
        if not self.intelligence.start_interview(
            self.mode,
            self.plan,
            requirement_registry=self.requirements,
        ):
            raise RuntimeError("Shared interview engine could not start the planned interview")
        self.turns, self._pending, self._asked = [], None, None
        self._suggested, self._awaiting_answer = False, False
        self._asked_area = None
        self._active_requirement_ids = []
        self._providers_used = []
        return {
            "summary": (
                f"Prepared {len(self.projects)} resume project(s) and "
                f"{len(self.requirements)} explicit job requirement(s) across "
                f"{sum(v['profile']['analysis']['records_extracted'] for v in self._repository_data.values())} indexed source records. "
                "Repository evidence supports questioning but does not establish authorship."
            ),
            "projects": [p["brief"] for p in self.projects],
            "requirement_registry": self.requirements,
            "plan": [{"area": a, "focus": f} for a, f in (
                ("ownership", "Ask what the candidate personally contributed; repository content alone does not establish authorship."),
                ("understanding", "Ask the candidate to explain a specific implementation and its data flow."),
                ("design_reasoning", "Probe trade-offs and alternatives for an evidenced implementation."),
                ("job_fit", "Connect demonstrated technical understanding to explicit job requirements."),
            )],
        }

    def _project(self, project, repo):
        repo_name = repo["name"] if repo else None
        data = self._repository_data.get(repo_name) if repo_name else None
        files = data["files"] if data else []
        profile = data["profile"] if data else None
        records = data["index"].get_all() if data else []
        evidence = [_record_evidence(r) for r in records[:5]]
        resume_source = project.to_dict().get("resume_source")
        claims = [{"claim": c, "status": "unverifiable",
                   "evidence": [{"type": "resume", "quote": c,
                                 **(resume_source or {})}]} for c in project.claims]
        mapper = self.intelligence.map_claims(data["retriever"]) if data else None
        for claim in claims:
            if mapper:
                result = self.intelligence.evaluate_claim(mapper, "brief-claim", claim["claim"], repo=repo_name)
                claim["evidence"].extend(result.evidence[:4])
        build = self._builds.get(repo_name)
        language = profile["repository"]["language"] if profile else "unknown"
        architecture = profile["architecture"] if profile else {}
        overview = project.overview or (
            f"{language.capitalize()} project with {len(files)} indexed source files, "
            f"{architecture.get('module_count', 0)} modules, and "
            f"{architecture.get('external_dependency_count', 0)} detected external dependencies."
            if repo else "Resume project; no unique repository match was established."
        )
        relevance_matches = self._relevance_matches(project.name, project.overview or "", project.claims)
        relevance = (
            "Shared terms with job requirements: " + "; ".join(relevance_matches[:3]) + "."
            if relevance_matches else "No direct term overlap with the listed job requirements; interview answers should establish relevance."
        )
        statements = []
        if repo and evidence:
            statements.append({
                "text": f"Repository analysis found {len(files)} source files, {architecture.get('module_count', 0)} modules, and {profile['call_graph']['edge_count']} call relationships.",
                "evidence": evidence[:5],
            })
        if build:
            build_ev = {"type": "build", "repo": repo_name}
            for path_key in ("build_log_path", "run_output_path"):
                path = build.get(path_key)
                if path:
                    try:
                        lines = [line.strip() for line in _read(path).splitlines() if line.strip()]
                    except OSError:
                        lines = []
                    if lines:
                        build_ev["quote"] = lines[0][:120]
                        break
            statements.append({
                "text": f"The supplied build command exited with {build['build_exit_code']} and has status {build['status']}.",
                "evidence": [build_ev],
            })
        brief = {"name": project.name, "repo": repo_name, "overview": overview,
                 "relevance": relevance,
                 "build_status": build["status"] if build else "unknown", "claims": claims,
                 "statements": statements,
                 "resume_source": resume_source,
                 "build_failed": bool(build and (build.get("status") == "failure"
                     or build.get("build_exit_code") not in (None, 0)
                     or build.get("run_exit_code") not in (None, 0)))}
        score = len(relevance_matches)
        return {"name": project.name, "repo": repo_name, "root": repo["path"] if repo else None,
                "files": files, "evidence": evidence, "claims": claims, "brief": brief,
                "profile": profile, "relevance_score": score, "resume_order": project.start_line,
                "resume_source": resume_source,
                "build_status": build["status"] if build else "unknown"}

    def _repo_only_project(self, repo):
        data = self._repository_data.get(repo["name"], {})
        files = data.get("files", [])
        profile = data.get("profile")
        evidence = [_record_evidence(r) for r in data.get("index").get_all()[:5]] if data.get("index") else []
        build = self._builds.get(repo["name"])
        module_count = profile["architecture"]["module_count"] if profile else 0
        brief = {"name": repo["name"], "repo": repo["name"],
                 "overview": f"Submitted repository with {len(files)} indexed source files and {module_count} modules.",
                 "relevance": "No project-to-resume link was established; assess through interview.",
                 "build_status": build["status"] if build else "unknown", "claims": [],
                 "statements": ([{"text": f"Repository analysis found {len(files)} source files and {module_count} modules.", "evidence": evidence}] if evidence else [])}
        return {"name": repo["name"], "repo": repo["name"], "root": repo["path"], "files": files,
                "evidence": evidence, "claims": [], "brief": brief, "profile": profile,
                "relevance_score": 0, "resume_order": len(self.projects)}

    def _signed_resume_identity_commit(self, repo_root: str | None) -> str | None:
        """Find a cryptographically verified commit matching the resume email.

        A matching display name or commit count is never used as authorship
        proof. Without a valid signature and an exact contact-email match the
        result remains inconclusive.
        """
        if not repo_root or not self._resume_emails:
            return None
        try:
            result = subprocess.run(
                ["git", "-c", "safe.directory=*", "-C", str(repo_root), "log", "--all", "-n", "50",
                 "--format=%H%x09%ae%x09%G?"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        for line in result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) == 3 and fields[2] == "G" and fields[1].casefold() in self._resume_emails:
                return fields[0] if re.fullmatch(r"[0-9a-f]{40}", fields[0]) else None
        return None

    @staticmethod
    def _explicit_authorship_denial(answer: str) -> bool:
        text = " ".join(answer.casefold().split())
        patterns = (
            r"\b(?:i|we)\s+(?:did not|didn't|never)\s+(?:write|author|build|create|develop|contribute to)\s+(?:(?:the|this)\s+)?project\b",
            r"\bnot\s+(?:the|an?)\s+author\s+of\s+(?:the|this)\s+project\b",
            r"\b(?:i|we)\s+copied\s+(?:the\s+whole\s+)?(?:project|repository)\b",
            r"\b(?:i|we)\s+forked\s+(?:it|the\s+repository)\s+and\s+made\s+no\s+changes\b",
        )
        return any(re.search(pattern, text) for pattern in patterns)

    def _project_authorship(self, project_index: int, project: dict) -> tuple[str, list[dict], list[dict]]:
        ownership_turns = [turn for turn in self.turns
                           if turn.get("project") == project_index and turn.get("area") == "ownership"]
        denied = next((turn for turn in ownership_turns if self._explicit_authorship_denial(turn["answer"])), None)
        repo_evidence = list(project.get("evidence", []))
        if denied and repo_evidence:
            evidence = [*denied["evidence"], repo_evidence[0]]
            return "Not Author", evidence, [{
                "name": "explicit_ownership_disclosure",
                "raw_value": "candidate explicitly denied authoring this project",
                "threshold": "unambiguous whole-project denial in an ownership answer",
                "verdict": "Not Author",
                "source": f"turn {denied['turn']} answer and repository code evidence",
            }]

        signed_commit = self._signed_commits.get(project.get("repo"))
        demonstrated = next((turn for turn in ownership_turns
                             if turn["assessment"].get("level") in (3, 4)
                             and turn["assessment"].get("finding") == "supported"
                             and any(item.get("type") == "code" for item in turn["assessment"].get("evidence", []))), None)
        if signed_commit and demonstrated:
            commit_evidence = {"type": "commit", "repo": project["repo"], "commit": signed_commit}
            evidence = [*demonstrated["assessment"]["evidence"], commit_evidence]
            return "Author", evidence, [{
                "name": "signed_commit_and_demonstrated_ownership",
                "raw_value": "valid signed commit matches resume contact; ownership answer is evidence-backed",
                "threshold": "valid Git signature + exact resume-email match + ownership level 3 or 4",
                "verdict": "Author",
                "source": f"commit {signed_commit[:12]} and turn {demonstrated['turn']} answer/code evidence",
            }]
        return "Inconclusive", repo_evidence, []

    def _relevance_matches(self, name, overview, claims):
        corpus = " ".join([name, overview, *claims]).casefold()
        related_ids = set(
            self.intelligence.preparation._related_requirement_ids(
                corpus, self.requirements
            )
        )
        return [item["requirement"] for item in self.requirements
                if item["id"] in related_ids]

    @staticmethod
    def _requirement_tokens(text: str) -> set[str]:
        stop_words = {
            "the", "and", "with", "for", "from", "that", "this", "your",
            "their", "into", "you", "can", "have", "has", "are", "experience",
            "ability", "knowledge", "understanding", "familiarity",
        }
        return {
            token for token in re.findall(r"[a-z0-9+#.-]+", text.casefold())
            if len(token) > 2 and token not in stop_words
        }

    def _match_question_requirement_ids(self, question: str) -> list[str]:
        normalized = " ".join(question.casefold().split())
        question_tokens = self._requirement_tokens(question)
        matches = []
        for requirement in self.requirements:
            text = requirement["requirement"]
            if text.casefold() in normalized or normalized in text.casefold():
                matches.append(requirement["id"])
                continue
            tokens = self._requirement_tokens(text)
            overlap = question_tokens & tokens
            if overlap and (
                len(overlap) >= 2
                or len(overlap) / max(1, min(4, len(tokens))) >= 0.25
            ):
                matches.append(requirement["id"])
        return matches

    def _make_plan(self):
        return self.intelligence.plan_questions(self.projects, self.requirements, QUESTION_LIMIT)

    def suggest(self):
        if self._awaiting_answer:
            return {"question": None, "reason": "Record the pending answer before requesting another suggestion."}
        if len(self.turns) >= QUESTION_LIMIT:
            self._pending = None
            self._suggested = True
            return {"question": None, "reason": "The prepared question plan is complete or the interview question limit has been reached."}
        if self.mode == "ai_only" and self._has_sufficient_evidence():
            self._pending = None
            self._suggested = True
            return {"question": None, "reason": "Evidence covers all four assessment areas; the interview can conclude."}
        if self._pending is not None:
            self._suggested = True
            result = {
                "question": self._pending["question"],
                "reason": self._pending["reason"],
                "area": self._pending["area"],
                "requirement_ids": list(self._pending.get("requirement_ids", [])),
            }
            project_index = self._pending.get("project")
            if project_index is not None:
                project = self.projects[project_index]
                result.update(project=project["name"], evidence=project["evidence"])
            return result
        idx = len(self.turns)
        if idx >= len(self.plan):
            self._pending = None
            self._suggested = True
            return {"question": None, "reason": "No planned questions remain."}
        suggestion = self.intelligence.suggest_question()
        if not suggestion or suggestion.get("question") is None:
            self._pending = None
            self._suggested = True
            return {"question": None, "reason": "No planned questions remain."}
        self._pending = self.plan[idx]
        self._suggested = True
        result = dict(suggestion)
        result["requirement_ids"] = list(self._pending.get("requirement_ids", []))
        p = self._pending.get("project")
        if p is not None:
            result.update(project=self.projects[p]["name"], evidence=self.projects[p]["evidence"])
        return result

    def asked(self, question):
        if not self._suggested or self._awaiting_answer or not isinstance(question, str) or not question.strip() or "\n" in question or "\r" in question:
            raise ValueError("asked requires a single-line question after suggest and before record")
        if self.mode == "ai_only" and (self._pending is None or question != self._pending["question"]):
            raise ValueError("AI-only mode requires asking the suggested question")
        if not self.intelligence.register_asked_question(question):
            raise ValueError("Shared interview engine rejected the asked question")
        self._asked = question
        planned_area = self._pending.get("area", "understanding") if self._pending else "understanding"
        self._asked_area = self._classify_question_area(question, planned_area)
        planned_question = self._pending.get("question") if self._pending else None
        self._active_requirement_ids = (
            list(self._pending.get("requirement_ids", []))
            if question == planned_question
            else self._match_question_requirement_ids(question)
        )
        self._awaiting_answer = True
        return {}

    @staticmethod
    def _classify_question_area(question: str, default: str) -> str:
        """Use the actual asked wording to classify Copilot's own questions."""
        text = unicodedata.normalize("NFKC", question).casefold()
        terms = {
            "ownership": ("personally", "contributed", "contribution", "authored", "ownership", "my part", "your part", "implemented"),
            "understanding": ("explain", "how does", "how do", "walk me through", "what does", "works", "data flow"),
            "design_reasoning": ("why", "trade-off", "tradeoff", "alternative", "design decision", "scale", "constraint"),
            "job_fit": ("job requirement", "requirement", "role", "job fit", "must-have", "preferred skill"),
        }
        scores = {area: sum(term in text for term in values) for area, values in terms.items()}
        selected = max(scores, key=scores.get)
        return selected if scores[selected] else default

    def _has_sufficient_evidence(self) -> bool:
        scored = {
            turn["area"]
            for turn in self.turns
            if turn["assessment"].get("level") in (1, 2, 3, 4)
            and any(item.get("type") == "answer" for item in turn["assessment"].get("evidence", []))
            and any(item.get("type") == "code" for item in turn["assessment"].get("evidence", []))
        }
        return {"ownership", "understanding", "design_reasoning", "job_fit"}.issubset(scored)

    def record(self, candidate_answer):
        if not self._awaiting_answer or not isinstance(candidate_answer, str):
            raise ValueError("record requires a pending asked question and a string answer")
        if not self.intelligence.record_interview_answer(candidate_answer):
            raise ValueError("Shared interview engine could not record the answer")
        turn = len(self.turns) + 1
        plan = self._pending or {"area": self._asked_area or "understanding", "project": None}
        answer_evidence = ([{"type": "answer", "turn": turn, "quote": _quote(candidate_answer)}]
                           if candidate_answer.strip() else [])
        ev = list(answer_evidence)
        project_index = plan.get("project")
        project = self.projects[project_index] if project_index is not None and project_index < len(self.projects) else None
        relevant_requirements = [
            req for req in self.requirements
            if req["id"] in self._active_requirement_ids
        ]
        code_context = self.intelligence.retrieve_code_context(
            self._asked or "", self._repository_data,
            repo=project.get("repo") if project else None,
            limit=3,
            answer=candidate_answer,
            requirements=[item["requirement"] for item in relevant_requirements],
        )
        history = [{
            "question": item["question"], "answer": _quote(item["answer"]),
            "assessment": item["assessment"].get("assessment", ""),
            "level": item["assessment"].get("level"),
        } for item in self.turns[-3:]]
        context = {
            "requirements": [item["requirement"] for item in relevant_requirements],
            "requirement_ids": list(self._active_requirement_ids),
            "requirement_registry": relevant_requirements,
            "code_evidence": code_context,
            "conversation_history": history,
        }
        assessment = self.intelligence.assess_answer(
            self._asked or "", candidate_answer, self._asked_area or plan["area"], context=context,
        )
        assessment["requirement_ids"] = list(self._active_requirement_ids)
        self._providers_used.append(assessment.get("provider", "unknown"))
        if assessment.get("evidence"):
            for item in assessment["evidence"]:
                citation = _protocol_citation(item)
                if citation and citation not in ev:
                    ev.append(citation)
        # Every scored turn carries both the exact conversation evidence and
        # the code lines the local evaluator was allowed to cite.
        has_supported_finding = assessment.get("finding") == "contradicted"
        assessment["evidence"] = list(ev) if assessment.get("level") is not None or has_supported_finding else []
        self.turns.append({"turn": turn, "question": self._asked or "", "answer": candidate_answer,
                           "area": self._asked_area or plan["area"], "project": plan.get("project"), "evidence": ev,
                           "requirement_ids": list(self._active_requirement_ids),
                           "assessment": assessment})
        follow_up = assessment.get("follow_up")
        if follow_up and len(self.turns) < QUESTION_LIMIT:
            adaptive_item = {
                "area": self._asked_area or plan["area"],
                "project": plan.get("project"),
                "question": follow_up,
                "reason": "Follow-up targets an unresolved point from the previous answer and retrieved project evidence.",
                "requirement_ids": list(self._active_requirement_ids),
            }
            if self.intelligence.queue_follow_up(adaptive_item):
                next_index = len(self.turns)
                if len(self.plan) >= QUESTION_LIMIT:
                    self.plan.pop()
                self.plan.insert(next_index, adaptive_item)
        self._pending, self._asked = None, None
        self._asked_area = None
        result = {"assessment": assessment["assessment"], "follow_up": assessment["follow_up"],
                  "provider": assessment.get("provider", "unknown"),
                  "requirement_ids": list(self._active_requirement_ids)}
        if assessment.get("provider_error"):
            result["provider_error"] = assessment["provider_error"]
        if ev:
            result["evidence"] = ev
        self._active_requirement_ids = []
        self._suggested, self._awaiting_answer = False, False
        return result

    def notes(self):
        if self._awaiting_answer:
            return {"verified": [], "contradicted": [], "unclear": []}
        verified, contradicted, unclear = [], [], []
        for index, project in enumerate(self.projects):
            verdict, evidence, _ = self._project_authorship(index, project)
            if verdict == "Author":
                verified.append({"text": f"Authorship of {project['name']} has signed commit and interview support.",
                                 "evidence": evidence})
            elif verdict == "Not Author":
                contradicted.append({"text": f"The candidate explicitly denied authoring {project['name']}.",
                                     "evidence": evidence})
            else:
                unclear.append({"text": f"Authorship of {project['name']} is not established by repository presence alone.",
                                "evidence": project["evidence"]})
        for turn in self.turns:
            assessment = turn["assessment"]
            status = assessment.get("assessment_status")
            if status not in {"supported", "partially_supported", "contradicted", "insufficient_evidence", "not_assessed"}:
                status = (
                    "contradicted" if assessment.get("finding") == "contradicted"
                    else "supported" if assessment.get("finding") == "supported" and assessment.get("level") in (1, 2, 3, 4)
                    else "insufficient_evidence"
                )
            if status == "supported" and assessment.get("level") in (1, 2, 3, 4):
                verified.append({"text": f"Turn {turn['turn']}: the technical explanation is supported by the cited implementation.",
                                 "evidence": assessment.get("evidence", [])})
            elif status == "contradicted":
                contradicted.append({"text": f"Turn {turn['turn']}: a technical claim conflicts with the cited implementation.",
                                     "evidence": assessment.get("evidence", [])})
            else:
                message = (
                    f"Turn {turn['turn']}: the answer is partially supported, with unresolved limitations."
                    if status == "partially_supported"
                    else f"Turn {turn['turn']}: the answer does not have enough validated evidence for a conclusion."
                )
                unclear.append({"text": message, "evidence": turn["evidence"]})
        return {"verified": verified, "contradicted": contradicted, "unclear": unclear}

    def report(self):
        if self._awaiting_answer:
            return {"verdict": "Inconclusive", "evidence": [],
                    "summary": "A question is still awaiting an answer, so the interview report is incomplete.",
                    "projects": [{"name": p["name"], "repo": p["repo"], "verdict": "Inconclusive", "evidence": p["evidence"]} for p in self.projects],
                    "skills": {a: {"level": None, "assessment_status": "not_assessed",
                                   "assessment_statuses": [], "assessment_turns": [],
                                   "evidence": [], "requirement_ids": []}
                               for a in ("ownership", "understanding", "design_reasoning")},
                    "job_fit": [], "heuristics": []}
        answer_evidence = [ev for t in self.turns for ev in t["evidence"]]
        def aggregate_assessments(area_turns, requirement_ids=None):
            """Keep every linked finding visible; conflicts cannot be max-scored away."""
            assessments = [turn["assessment"] for turn in area_turns]
            statuses = [
                item.get("assessment_status")
                or ("contradicted" if item.get("finding") == "contradicted"
                    else "supported" if item.get("finding") == "supported" and item.get("level") in (1, 2, 3, 4)
                    else "insufficient_evidence")
                for item in assessments
            ]
            has_contradiction = "contradicted" in statuses
            has_support = any(status in {"supported", "partially_supported"} for status in statuses)
            valid_levels = [
                item["level"] for item in assessments
                if item.get("level") in (1, 2, 3, 4)
            ]
            if has_contradiction and has_support:
                aggregate_status = "partially_supported"
                level = None
            elif has_contradiction:
                aggregate_status = "contradicted"
                level = None
            elif valid_levels:
                aggregate_status = (
                    "partially_supported"
                    if any(status != "supported" for status in statuses)
                    else "supported"
                )
                level = max(valid_levels)
            elif not area_turns:
                aggregate_status = "not_assessed"
                level = None
            elif all(status == "not_assessed" for status in statuses):
                aggregate_status = "not_assessed"
                level = None
            else:
                aggregate_status = "insufficient_evidence"
                level = None
            findings = sorted(set(statuses))
            evidence = []
            for item in assessments:
                if item.get("assessment_status") in {"supported", "partially_supported", "contradicted"} or item.get("finding") in {"supported", "contradicted"}:
                    for entry in item.get("evidence", []):
                        if entry not in evidence:
                            evidence.append(entry)
            linked_ids = requirement_ids
            if linked_ids is None:
                linked_ids = sorted({
                    req_id for turn in area_turns
                    for req_id in turn.get("requirement_ids", [])
                })
            return {
                "level": level,
                "assessment_status": aggregate_status,
                "assessment_statuses": findings,
                "evidence": evidence,
                "requirement_ids": list(linked_ids),
                "assessment_turns": [
                    {"turn": turn["turn"], "status": status,
                     "level": turn["assessment"].get("level"),
                     "evidence": turn["assessment"].get("evidence", [])}
                    for turn, status in zip(area_turns, statuses)
                ],
            }

        def best_for(area):
            return aggregate_assessments([t for t in self.turns if t["area"] == area])
        project_reports = []
        heuristics = []
        for index, project in enumerate(self.projects):
            verdict, evidence, decisions = self._project_authorship(index, project)
            project_reports.append({"name": project["name"], "repo": project["repo"],
                                    "verdict": verdict, "evidence": evidence})
            heuristics.extend(decisions)
        job_fit = []
        for requirement in self.requirements:
            matches = [
                t for t in self.turns
                if t["area"] == "job_fit"
                and requirement["id"] in t.get("requirement_ids", [])
            ]
            aggregate = aggregate_assessments(matches, [requirement["id"]])
            job_fit.append({
                "requirement_id": requirement["id"],
                "requirement_ids": [requirement["id"]],
                "category": requirement["category"],
                "priority": requirement["priority"],
                "original_text": requirement["original_text"],
                "requirement": requirement["requirement"],
                "level": aggregate["level"],
                "assessment_status": aggregate["assessment_status"],
                "assessment_statuses": aggregate["assessment_statuses"],
                "assessment_turns": aggregate["assessment_turns"],
                "evidence": aggregate["evidence"],
            })
        verdicts = [item["verdict"] for item in project_reports]
        overall_verdict = verdicts[0] if verdicts and all(value == verdicts[0] for value in verdicts) else "Inconclusive"
        overall_evidence = [item for report in project_reports if report["verdict"] == overall_verdict
                            for item in report["evidence"]] if overall_verdict != "Inconclusive" else answer_evidence
        assessed_areas = any(best_for(area)["level"] is not None for area in ("ownership", "understanding", "design_reasoning"))
        summary = ""
        if assessed_areas:
            summary = "Some skill levels are evidence-backed. Authorship conclusions use signed identity evidence or an explicit ownership disclosure; otherwise they remain Inconclusive."
        else:
            summary = "The interview was recorded, but no evidence-backed rubric levels were available; null levels mean the area could not be assessed."
        if overall_verdict == "Inconclusive":
            summary += " Overall authorship remains inconclusive because the available evidence does not establish a consistent project-level verdict."
        return {"verdict": overall_verdict, "evidence": overall_evidence,
                "summary": summary,
                "projects": project_reports,
                "skills": {a: best_for(a) for a in ("ownership", "understanding", "design_reasoning")},
                "job_fit": job_fit,
                "heuristics": heuristics,
                "provider_usage": {name: self._providers_used.count(name) for name in sorted(set(self._providers_used))}}

    def rank(self, job_description, reports):
        requirements = self.intelligence.preparation._extract_job_requirements(_read(job_description["path"]))
        priority_by_id = {item["id"]: item["priority"] for item in requirements}
        priority_by_requirement = {item["requirement"].casefold(): item["priority"] for item in requirements}

        def has_paired_evidence(evidence):
            types = {entry.get("type") for entry in evidence if isinstance(entry, dict)}
            return "answer" in types and ("code" in types or "commit" in types or "build" in types)

        def score(item):
            report = item["report"]
            skill_levels = report.get("skills", {})
            def usable_level(entry):
                if not isinstance(entry, dict):
                    return 0
                # Defensive ranking gate: a contradictory/explicitly unassessed
                # result cannot contribute points even if an upstream producer
                # incorrectly leaves a numeric level populated.
                status = entry.get("assessment_status")
                if status in {"contradicted", "insufficient_evidence", "not_assessed"} or entry.get("finding") == "contradicted":
                    return 0
                level = entry.get("level")
                return level if isinstance(level, int) and not isinstance(level, bool) and level in (1, 2, 3, 4) and has_paired_evidence(entry.get("evidence", [])) else 0
            skills = {key: usable_level(skill_levels.get(key, {})) for key in ("ownership", "understanding", "design_reasoning")}
            fit = report.get("job_fit", [])
            must_have = sum(3 * usable_level(entry) for entry in fit
                            if priority_by_id.get(entry.get("requirement_id"), priority_by_requirement.get(str(entry.get("requirement", "")).casefold())) == "must_have")
            preferred = sum(2 * usable_level(entry) for entry in fit
                            if priority_by_id.get(entry.get("requirement_id"), priority_by_requirement.get(str(entry.get("requirement", "")).casefold())) in {"preferred", "nice_to_have"})
            general = sum(usable_level(entry) for entry in fit
                          if priority_by_id.get(entry.get("requirement_id"), priority_by_requirement.get(str(entry.get("requirement", "")).casefold(), "general")) == "general")
            ownership_verdict = {"Author": 2, "Inconclusive": 1, "Not Author": 0}.get(report.get("verdict"), 0)
            ownership_coverage = sum(1 for project in report.get("projects", []) if project.get("verdict") == "Author")
            assessed = sum(value > 0 for value in [*skills.values(), *(usable_level(entry) for entry in fit)])
            return (ownership_verdict, ownership_coverage, must_have, preferred, general,
                    skills["ownership"], skills["understanding"] + skills["design_reasoning"], assessed)
        ordered = sorted(reports, key=lambda item: tuple(-v for v in score(item)) + (item["candidate"],))
        ranking = []
        for item in ordered:
            s = score(item)
            ownership = item["report"].get("verdict", "Inconclusive")
            reason = (f"Ownership: {ownership}; weighted job-fit points {s[2] + s[3] + s[4]} "
                      f"(must-have {s[2]}, preferred {s[3]}, other {s[4]}); "
                      f"evidence-backed levels in {s[7]} area(s).")
            if ownership == "Inconclusive":
                reason += " Unverified authorship remains uncertain, not a Not Author finding."
            ranking.append({"candidate": item["candidate"], "reason": reason})
        return {"ranking": ranking}


