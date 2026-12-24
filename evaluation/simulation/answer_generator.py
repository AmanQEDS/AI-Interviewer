"""Generate constrained simulator answers from retrieved repository evidence."""

from __future__ import annotations

import json
import hashlib
import math
import os
import re
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .answer_profiles import AnswerStyle, STYLE_GUIDANCE
from .memory import InterviewMemory
from .profile import CandidateProfile, ProjectInfo, QuestionInterpretation
from ai_interviewer.protocol.llm_diagnostics import capture_rejected_response


_STOPWORDS = {
    "about", "after", "also", "and", "are", "can", "could", "did", "does", "explain", "for", "from",
    "give", "how", "into", "its", "me", "my", "the", "their", "them", "then", "there", "this", "through",
    "what", "when", "where", "which", "who", "why", "with", "would", "you", "your", "use", "using",
    "repository", "repositories", "repo", "source", "project", "implementation", "feature",
}
_INTENT_CUES = {
    "debugging": ("debug", "bug", "error", "failure", "fails", "failed", "failing", "break", "broke", "broken", "wrong output", "troubleshoot"),
    "hypothetical": ("what if", "suppose", "how would you change", "how would this change", "if the system"),
    "design_reasoning": ("why", "trade-off", "tradeoff", "alternative", "design decision", "choose", "chosen"),
    "test": ("test", "regression", "validate", "verify", "coverage"),
    "architecture": ("architecture", "component boundary", "how do components", "execution flow", "call flow"),
    "ownership": ("personally", "your contribution", "authored", "your part", "what did you implement"),
    "job_fit": ("requirement", "role", "experience prepare", "job"),
    "how": ("how", "walk me through", "explain", "what happens", "data flow"),
    "what": ("what", "which", "where", "who"),
}
_CONCEPT_EXPANSIONS = {
    "timestep": {"step", "dt", "delta", "accumulator", "frame"},
    "random": {"rng", "randomness"},
    "randomness": {"random", "rng"},
    "seeded": {"seed", "deterministic", "reproducible"},
    "generator": {"rng", "random"},
    "repeatable": {"reproducible", "deterministic"},
    "replication": {"replicate", "replicated", "leader", "follower", "consensus"},
    "recovery": {"replay", "restore", "rebuild"},
    "append": {"write", "persist", "store"},
    "export": {"serialize", "format", "markdown"},
}


@dataclass(frozen=True)
class RetrievalResult:
    interpretation: QuestionInterpretation
    status: str
    evidence: tuple[dict, ...] = ()
    reason: str = ""
    indexing_errors: tuple[dict, ...] = ()
    absence_claim: str = "not_established"
    interpretation_ms: float = 0.0
    retrieval_ms: float = 0.0
    job_description_aware: bool = False


@dataclass(frozen=True)
class AnswerGeneration:
    answer: str
    answer_provider: str
    requested_provider: str
    fallback_reason: str | None
    retrieval: RetrievalResult
    reference_check: str
    generation_ms: float = 0.0
    verification_ms: float = 0.0
    claim_checks: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {
            "answer": self.answer,
            "answer_provider": self.answer_provider,
            "requested_provider": self.requested_provider,
            "fallback_reason": self.fallback_reason,
            "reference_check": self.reference_check,
            "timings_ms": {"interpretation": self.retrieval.interpretation_ms,
                           "retrieval": self.retrieval.retrieval_ms,
                           "generation": self.generation_ms,
                           "verification": self.verification_ms},
            "claim_checks": list(self.claim_checks),
            "retrieval": {
                "status": self.retrieval.status,
                "reason": self.retrieval.reason,
                "absence_claim": self.retrieval.absence_claim,
                "question_intent": asdict(self.retrieval.interpretation),
                "evidence": list(self.retrieval.evidence),
                "indexing_errors": list(self.retrieval.indexing_errors),
            },
        }


def _plain_text(value: str) -> str:
    value = re.sub(r"```.*?```", " ", value, flags=re.S)
    value = re.sub(r"`([^`]*)`", r"\1", value)
    return " ".join(value.split()).strip()


def _tokens(value: str) -> set[str]:
    split_camel = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    tokens = set()
    for raw in re.findall(r"[A-Za-z0-9]+", split_camel):
        word = raw.casefold()
        if word.endswith("ies") and len(word) > 4:
            word = word[:-3] + "y"
        elif word.endswith("ing") and len(word) > 5:
            word = word[:-3]
        elif word.endswith("ed") and len(word) > 4:
            word = word[:-2]
        elif word.endswith("s") and len(word) > 4 and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        if len(word) > 2 and word not in _STOPWORDS:
            tokens.add(word)
    return tokens


def _normalize_project(value: str) -> str:
    return "".join(re.findall(r"[a-z0-9]+", value.casefold()))


def interpret_question(question: str, projects: tuple[ProjectInfo, ...], explicit_project: str | None = None) -> QuestionInterpretation:
    """Interpret project, intent, concepts, and evidence expectations deterministically."""
    folded = question.casefold()
    matches: list[tuple[int, ProjectInfo, str]] = []
    for project in projects:
        aliases = set(project.aliases) | {_normalize_project(project.name), _normalize_project(project.repository)}
        for alias in aliases:
            if alias and (alias in _normalize_project(question) or alias in folded.replace(" ", "")):
                matches.append((len(alias), project, alias))
    selected: ProjectInfo | None = None
    resolution = "unresolved"
    target = explicit_project.strip() if isinstance(explicit_project, str) and explicit_project.strip() else None
    if target:
        normalized_target = _normalize_project(target)
        exact = [p for p in projects if normalized_target in (set(p.aliases) | {_normalize_project(p.name), _normalize_project(p.repository)})]
        if len(exact) == 1:
            selected, resolution = exact[0], "explicit_alias"
        else:
            resolution = "explicit_project_not_found" if not exact else "explicit_project_ambiguous"
    elif matches:
        max_len = max(item[0] for item in matches)
        best = {item[1].repository: item[1] for item in matches if item[0] == max_len}
        if len(best) == 1:
            selected, resolution = next(iter(best.values())), "question_alias"
        else:
            resolution = "ambiguous_project"
    elif len(projects) == 1:
        selected, resolution = projects[0], "only_candidate_project"
    concept_terms = _tokens(question)
    if selected is not None:
        project_terms = _tokens(" ".join((selected.name, selected.repository, *selected.aliases)))
        concept_terms.difference_update(project_terms)
    expanded = set().union(*(_CONCEPT_EXPANSIONS.get(term, set()) for term in concept_terms)) if concept_terms else set()
    concepts = tuple(sorted(concept_terms))
    intent = next((kind for kind, cues in _INTENT_CUES.items() if any(cue in folded for cue in cues)), "understanding")
    expected = {
        "debugging": ("implementation", "test", "documentation", "build"),
        "test": ("implementation", "test", "documentation"),
        "design_reasoning": ("implementation", "documentation", "test"),
        "architecture": ("implementation", "documentation", "test"),
        "hypothetical": ("implementation", "documentation"),
        "ownership": ("implementation", "resume"),
        "job_fit": ("implementation", "documentation", "resume"),
        "how": ("implementation", "documentation", "test"),
        "what": ("implementation", "documentation", "test"),
        "understanding": ("implementation", "documentation", "test"),
    }[intent]
    return QuestionInterpretation(question, intent, concepts, tuple(sorted(expanded)),
                                  selected.repository if selected else None, resolution, expected)


class AnswerGenerator:
    def __init__(self, *, use_local_llm: bool = False, endpoint: str | None = None, timeout: float = 18.0):
        self.use_local_llm = use_local_llm
        self.endpoint = endpoint or os.getenv("AI_INTERVIEWER_LOCAL_LLM_URL", "http://127.0.0.1:8080/v1/chat/completions")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a positive number of seconds.")
        self.timeout = timeout
        self.last_raw_response: dict | None = None
        parsed = urlsplit(self.endpoint)
        if use_local_llm and (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                              or parsed.username or parsed.password):
            raise ValueError("Simulator inference endpoint must be loopback HTTP.")

    def retrieve(self, question: str, profile: CandidateProfile, *, project: str | None = None, limit: int = 4,
                 job_description_aware: bool | None = None) -> RetrievalResult:
        started = time.perf_counter()
        folded_question = question.casefold()
        aware = any(cue in folded_question for cue in ("requirement", "job", "role", "position"))
        if job_description_aware is not None:
            aware = bool(job_description_aware)
        result = self._retrieve(question, profile, project=project, limit=limit, job_description_aware=aware)
        return replace(result, retrieval_ms=round((time.perf_counter() - started) * 1000 - result.interpretation_ms, 3),
                       job_description_aware=aware)

    @staticmethod
    def _validated_unit(unit: dict, item: ProjectInfo, profile: CandidateProfile, errors: list[dict],
                        source_cache: dict | None = None) -> dict | None:
        unit = dict(unit)
        if not isinstance(unit.get("path"), str) or not isinstance(unit.get("excerpt", ""), str):
            errors.append({"repo": item.repository, "path": str(unit.get("path", "")), "error": "invalid evidence metadata"})
            return None
        start_line, end_line = unit.get("start_line", 1), unit.get("end_line", 1)
        if not isinstance(start_line, int) or not isinstance(end_line, int) or start_line < 1 or end_line < start_line:
            errors.append({"repo": item.repository, "path": unit["path"], "error": "invalid evidence line range"})
            return None
        expected_hash = unit.get("content_hash")
        source_root = profile.repository_paths.get(item.repository)
        if expected_hash and source_root:
            source_cache = source_cache if source_cache is not None else {}
            cache_key = (item.repository, unit["path"])
            cached = source_cache.get(cache_key)
            source_path = Path(source_root) / unit["path"]
            if cached is None:
                try:
                    resolved = source_path.resolve(strict=True)
                    if not resolved.is_relative_to(Path(source_root).resolve(strict=True)):
                        raise ValueError("source path escaped repository root")
                    raw = resolved.read_bytes()
                    digest = hashlib.sha256(raw).hexdigest()
                    lines = raw.decode("utf-8", errors="replace").splitlines()
                except (OSError, ValueError):
                    digest, lines = "", None
                cached = (digest, lines)
                source_cache[cache_key] = cached
            digest, lines = cached
            if digest != expected_hash:
                errors.append({"repo": item.repository, "path": unit["path"], "error": "stale_evidence_source_hash_mismatch"})
                return None
            if lines is not None:
                try:
                    if end_line > len(lines):
                        raise ValueError("indexed line range exceeds current source")
                    unit["excerpt"] = "\n".join(lines[start_line - 1:end_line])[:12000]
                except (OSError, ValueError) as exc:
                    errors.append({"repo": item.repository, "path": unit["path"], "error": f"invalid evidence excerpt: {exc}"})
                    return None
        return unit

    def _retrieve(self, question: str, profile: CandidateProfile, *, project: str | None = None, limit: int = 4,
                  job_description_aware: bool = False) -> RetrievalResult:
        interpretation_started = time.perf_counter()
        interpretation = interpret_question(question, profile.projects, explicit_project=project)
        interpretation_ms = round((time.perf_counter() - interpretation_started) * 1000, 3)
        if interpretation.project_resolution in {"explicit_project_not_found", "explicit_project_ambiguous", "ambiguous_project"}:
            return RetrievalResult(interpretation, "project_unresolved", reason="The question's project could not be mapped to exactly one supplied repository.",
                                  interpretation_ms=interpretation_ms)
        target = next((p for p in profile.projects if p.repository == interpretation.project), None)
        projects = [target] if target else list(profile.projects)
        query_terms = set(interpretation.concepts) | set(interpretation.expanded_concepts)
        if job_description_aware:
            query_terms |= _tokens(profile.job_description)
        original_terms = set(interpretation.concepts)
        topic_anchors = {term for term in original_terms if term in _CONCEPT_EXPANSIONS} | set(interpretation.expanded_concepts)
        ranked: list[dict] = []
        errors: list[dict] = []
        source_cache = {}
        lexical_docs = []
        for project_info in projects:
            for indexed_unit in project_info.code_units:
                lexical_docs.append((indexed_unit, _tokens(" ".join((str(indexed_unit.get("symbol", "")),
                                   str(indexed_unit.get("path", "")), str(indexed_unit.get("excerpt", "")))))))
        doc_count = len(lexical_docs)
        avg_length = sum(len(tokens) for _, tokens in lexical_docs) / max(1, doc_count)
        document_frequency = {term: sum(term in tokens for _, tokens in lexical_docs) for term in query_terms}
        bm25_by_id = {}
        for raw_unit, doc_tokens in lexical_docs:
            length = len(doc_tokens)
            score = 0.0
            for term in query_terms & doc_tokens:
                df = document_frequency.get(term, 0)
                idf = math.log(1 + (doc_count - df + 0.5) / (df + 0.5))
                tf = 1
                score += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * length / max(1.0, avg_length)))
            bm25_by_id[raw_unit.get("evidence_id", id(raw_unit))] = score
        for item in projects:
            errors.extend({"repo": item.repository, **error} for error in item.index_errors)
            for unit in item.code_units:
                category = unit.get("category", "source")
                fields = {
                    "symbol": str(unit.get("symbol", "")),
                    "path": str(unit.get("path", "")),
                    "excerpt": str(unit.get("excerpt", "")),
                }
                overlaps = {field: query_terms & _tokens(value) for field, value in fields.items()}
                symbol_hits, path_hits, excerpt_hits = (overlaps["symbol"], overlaps["path"], overlaps["excerpt"])
                def weighted(hits: set[str], weight: int) -> int:
                    return weight * sum(3 if term in original_terms else 1 for term in hits)
                score = weighted(symbol_hits, 7) + weighted(path_hits, 4) + weighted(excerpt_hits, 2)
                reasons = []
                bm25_score = bm25_by_id.get(unit.get("evidence_id", id(unit)), 0.0)
                if bm25_score:
                    score += round(bm25_score * 8, 2)
                    reasons.append(f"BM25 lexical relevance={bm25_score:.3f}")
                if symbol_hits: reasons.append("question terms match symbol")
                leaf_symbol = fields["symbol"].split(".")[-1].casefold()
                if any(term in original_terms and leaf_symbol.endswith(term) for term in original_terms):
                    score += 14
                    reasons.append("symbol name ends with a requested operation")
                if path_hits: reasons.append("question terms match path")
                if excerpt_hits: reasons.append("question terms match excerpt")
                if category == "implementation":
                    symbol_parts = str(unit.get("symbol", "")).split(".")
                    is_constructor = (unit.get("symbol_type") == "method" and len(symbol_parts) > 1
                                      and symbol_parts[-1] == symbol_parts[-2])
                    if is_constructor:
                        score -= 14
                        reasons.append("constructor is lower priority than operation methods")
                    elif unit.get("symbol_type") in {"function", "method"}:
                        score += 12
                        reasons.append("focused syntax-extracted function/method")
                    elif unit.get("symbol_type") == "class":
                        score += 2
                        reasons.append("class-level supporting implementation")
                    else:
                        score += 4
                        reasons.append("syntax-extracted implementation unit")
                elif category == "import":
                    score -= 12
                    reasons.append("import-only evidence downgraded")
                elif category == "test":
                    score += 3 if interpretation.intent == "test" else -3
                    reasons.append("test evidence is supporting context")
                elif category in {"documentation", "configuration"}:
                    score += 2
                    reasons.append(f"{category} evidence")
                elif category == "build":
                    score += 5 if interpretation.intent == "test" else -1
                    reasons.append("supplied build/run evidence")
                elif category == "resume_claim":
                    score += 2
                    reasons.append("candidate resume claim; not repository verification")
                if category in interpretation.expected_evidence:
                    score += 3
                    reasons.append("category matches question intent")
                topic_hits = (symbol_hits | path_hits | excerpt_hits) & topic_anchors
                if topic_anchors:
                    if topic_hits:
                        score += 6 * len(topic_hits)
                        reasons.append("matches a question's technical topic anchor")
                    else:
                        score -= 12
                        reasons.append("context-only overlap; no technical topic anchor")
                if unit.get("metadata", {}).get("kind") == "import":
                    category = "import"
                if not reasons or not (symbol_hits or path_hits or excerpt_hits):
                    continue
                ranked.append({**unit, "category": category, "retrieval_score": score,
                               "selection_reason": "; ".join(reasons),
                               "matched_concepts": sorted(symbol_hits | path_hits | excerpt_hits),
                               "matched_topic_anchors": sorted(topic_hits),
                               "matched_original_concepts": sorted((symbol_hits | path_hits | excerpt_hits) & original_terms),
                               "matched_expanded_concepts": sorted((symbol_hits | path_hits | excerpt_hits) - original_terms)})
        ranked.sort(key=lambda unit: (-unit["retrieval_score"],
                                      {"implementation": 0, "documentation": 1, "test": 2, "configuration": 3, "source": 4, "import": 5}.get(unit["category"], 6),
                                      unit["repo"], unit["path"], unit["start_line"], unit["symbol"]))
        implementation = [unit for unit in ranked if unit["category"] == "implementation"]
        tests = [unit for unit in ranked if unit["category"] == "test"]
        # Keep tests/docs as supporting material; never let imports become the answer's only evidence.
        supporting = [u for u in ranked if u["category"] in {"documentation", "test", "configuration", "source", "build", "resume_claim"}]
        project_by_repo = {item.repository: item for item in projects}
        chosen = []
        chosen_ids = set()
        candidate_order = tests + implementation + supporting if interpretation.intent in {"test", "debugging"} else implementation + supporting
        for candidate_unit in candidate_order:
            evidence_id = candidate_unit.get("evidence_id")
            if evidence_id in chosen_ids:
                continue
            valid = self._validated_unit(candidate_unit, project_by_repo[candidate_unit["repo"]], profile, errors, source_cache)
            if valid is not None:
                chosen.append({**candidate_unit, **valid})
                if evidence_id:
                    chosen_ids.add(evidence_id)
            if len(chosen) >= limit:
                break
        if interpretation.intent in {"understanding", "architecture", "how", "what", "debugging", "design_reasoning", "hypothetical"} and chosen:
            chosen_ids = {unit.get("evidence_id") for unit in chosen}
            for item in projects:
                by_symbol = {}
                for unit in item.code_units:
                    by_symbol.setdefault(str(unit.get("symbol", "")).split(".")[-1], []).append(unit)
                additions = []
                for edge in item.call_edges:
                    if edge.get("resolution") == "resolved":
                        confidence = "resolved"
                    else:
                        confidence = "unresolved_name_only"
                    for anchor in list(chosen):
                        if anchor.get("repo") != item.repository:
                            continue
                        caller_name = str(edge.get("caller", "")).split(".")[-1]
                        callee_name = str(edge.get("callee", "")).split(".")[-1]
                        anchor_symbol = str(anchor.get("symbol", "")).split(".")[-1]
                        neighbor_names = []
                        if anchor_symbol == caller_name and callee_name:
                            neighbor_names.append((callee_name, "caller_calls_callee"))
                        if anchor_symbol == callee_name and caller_name:
                            neighbor_names.append((caller_name, "callee_called_by_caller"))
                        for name, relation in neighbor_names:
                            for neighbor in by_symbol.get(name, ()):
                                neighbor = self._validated_unit(neighbor, item, profile, errors, source_cache)
                                if neighbor is None:
                                    continue
                                evidence_id = neighbor.get("evidence_id")
                                if not evidence_id or evidence_id in chosen_ids or neighbor.get("category") != "implementation":
                                    continue
                                related = dict(neighbor)
                                related.update({"retrieval_score": anchor["retrieval_score"] - 1,
                                                "selection_reason": f"structural call neighbor: {relation}; resolution={confidence}",
                                                "relationship": {"kind": relation, "confidence": confidence,
                                                                  "edge_path": edge.get("path"), "edge_line": edge.get("line"),
                                                                  "caller": edge.get("caller"), "callee": edge.get("callee")}})
                                additions.append(related)
                                chosen_ids.add(evidence_id)
                chosen.extend(additions[:max(0, limit - len(chosen))])
                if len(chosen) >= limit:
                    break
        if chosen:
            status = "retrieved"
            reason = f"Retrieved {len(chosen)} question-matched units from {len(projects)} project scope(s)."
            absence = "not_applicable"
        elif errors:
            status = "retrieval_failed_or_incomplete"
            reason = "Evidence was incomplete or failed integrity checks; absence cannot be concluded."
            absence = "not_established"
        elif ranked:
            status = "supporting_only"
            reason = "Only imports or supporting test references matched; no implementation unit directly matched the question."
            absence = "not_established"
        else:
            status = "not_found_in_index"
            reason = "No indexed unit matched the question concepts; this lexical result does not prove semantic absence from the repository."
            absence = "not_established"
        return RetrievalResult(interpretation, status, tuple(chosen), reason, tuple(errors), absence,
                               interpretation_ms=interpretation_ms)

    @staticmethod
    def _humanized_answer(question: str, retrieval: RetrievalResult, style: AnswerStyle, memory: InterviewMemory) -> str:
        evidence = retrieval.evidence
        if retrieval.status != "retrieved":
            if retrieval.status == "project_unresolved":
                return "I may be mixing up the project names. Could you clarify which project you mean? I don't want to point you to the wrong code."
            if retrieval.status == "retrieval_failed_or_incomplete":
                return "I can't give you a reliable code-level answer yet. Some repository files could not be indexed, so I may be missing the relevant implementation."
            if retrieval.status == "supporting_only":
                return "I found references around this topic, but only in imports or supporting material—not the implementation itself. I can't answer the code-level part reliably from those references."
            return "I couldn't find a matching implementation in the indexed files I was given. That may be a gap in the repository or in retrieval, so I don't want to guess."
        primary = evidence[0]
        project_name = primary["repo"]
        path = primary["path"]
        symbol = primary.get("symbol") or path
        excerpt = " ".join(primary.get("excerpt", "").split())
        followup = memory.repeated_question(question)
        repeat_note = " We have touched on this already; I can build on that earlier explanation." if followup else ""
        resume_claim = next((unit for unit in evidence if unit["category"] == "resume_claim"), None)
        if primary["category"] == "resume_claim":
            claim = _plain_text(excerpt)
            if style is AnswerStyle.STRONG:
                return f"My resume describes it this way: {claim} I can explain what I claimed, but I would want to inspect the implementation before giving you a code-level account."
            if style is AnswerStyle.PARTIAL:
                return f"At a high level, I described it as {claim} I remember the broad idea, but I can't confidently walk through the implementation from this evidence alone."
            return f"I remember mentioning this in my resume: {claim} I don't recall enough implementation detail to explain it properly."
        if primary["category"] == "build":
            if style is AnswerStyle.WEAK:
                return f"I can see the supplied {primary['symbol']} for `{project_name}`, but I don't remember all the run details."
            return f"The supplied `{primary['symbol']}` for `{project_name}` shows: {excerpt[:300]} I can report that evidence, though it doesn't by itself explain the design."
        if style is AnswerStyle.WEAK:
            if resume_claim:
                claim = _plain_text(resume_claim["excerpt"])
                return f"I remember describing it as {claim} I'm hazy on how that connects to the code, though."
            return f"I can point to `{path}`, particularly `{symbol}`, but I can't walk through all the details confidently.{repeat_note} I would need to look more closely before explaining the full behavior."
        if style is AnswerStyle.PARTIAL:
            if resume_claim:
                claim = _plain_text(resume_claim["excerpt"])
                return f"My high-level understanding is {claim} The code points me to `{symbol}` in `{path}`, but I can't confidently explain the deeper trade-off.{repeat_note}"
            return f"My high-level read is that `{symbol}` in `{path}` is the relevant part. I can see where the behavior lives, but I'm less sure about the design trade-off behind it.{repeat_note}"
        implementation_units = [item for item in evidence if item.get("category") == "implementation"]
        concrete_steps = []
        for item in implementation_units[:3]:
            for line in item.get("excerpt", "").splitlines():
                clean = line.strip()
                declaration = re.match(r"^(?:public|private|protected|static|async|def|class|function)\b.*\($", clean)
                if (clean and not declaration and not clean.startswith(("#", "//", "/*", "*", "def ", "class ", "function ", "import ", "from "))
                        and any(marker in clean for marker in ("=", "return", "if ", "for ", "await ", "yield ", "(", "throw ", "raise "))):
                    concrete_steps.append((item, clean[:180]))
                    if len(concrete_steps) >= 3:
                        break
            if len(concrete_steps) >= 3:
                break
        if resume_claim:
            claim = _plain_text(resume_claim["excerpt"])
            code_detail = _plain_text(excerpt)[:240]
            answer = f"The resume describes it this way: {claim} In the repository, `{symbol}` in `{path}` is where I would trace the mechanics. The code excerpt says: {code_detail}"
        elif concrete_steps:
            steps = " → ".join(f"`{item['symbol']}` in `{item['path']}`: `{line}`" for item, line in concrete_steps)
            answer = f"I traced this through the implementation. The concrete steps I can verify are: {steps}."
        else:
            answer = f"The code I would start with is `{symbol}` in `{path}`. It is the closest implementation unit I found for this question."
        if retrieval.interpretation.intent == "design_reasoning":
            answer += " I can describe what the code does, but I don't see an explicit rationale here, so I shouldn't invent why that choice was made."
        elif retrieval.interpretation.intent == "ownership":
            answer += " The repository shows the implementation, but that alone doesn't prove who wrote it."
        else:
            answer += " That's the part of the implementation I can point to directly."
        return answer + repeat_note

    @staticmethod
    def _reference_check(answer: str, evidence: tuple[dict, ...]) -> bool:
        folded = answer.casefold()
        answer_tokens = _tokens(answer)
        for item in evidence:
            excerpt_tokens = _tokens(item.get("excerpt", ""))
            distinctive = {token for token in excerpt_tokens if len(token) >= 5}
            reference_match = str(item.get("path", "")).casefold() in folded or str(item.get("symbol", "")).casefold() in folded
            concept_match = len(distinctive & answer_tokens) >= 2
            if reference_match and concept_match:
                return True
        return False

    @staticmethod
    def _claim_checks(answer: str, evidence: tuple[dict, ...]) -> tuple[dict, ...]:
        """Conservatively compare sentence claims with supplied source excerpts.

        This is transparent lexical verification, not semantic entailment. Claims
        without clear text overlap remain unverified.
        """
        opposites = ({"enable", "disable"}, {"accept", "reject"}, {"allow", "deny"},
                     {"include", "exclude"}, {"persist", "discard"}, {"increase", "decrease"})
        checks = []
        evidence_token_map = {item.get("evidence_id"): _tokens(item.get("excerpt", "")) for item in evidence}
        combined_tokens = set().union(*evidence_token_map.values()) if evidence_token_map else set()
        for sentence in (part.strip() for part in re.split(r"(?<=[.!?])\s+", answer) if part.strip()):
            claim_tokens = _tokens(sentence)
            combined_overlap = claim_tokens & combined_tokens
            support_ids = []
            contradiction_ids = []
            for item in evidence:
                evidence_tokens = _tokens(item.get("excerpt", ""))
                overlap = claim_tokens & evidence_tokens
                if len(overlap) >= 2 and len(overlap) / max(1, len(claim_tokens)) >= 0.35:
                    support_ids.append(item.get("evidence_id"))
                claim_negated = bool(claim_tokens & {"not", "never", "cannot", "without"})
                evidence_negated = bool(evidence_tokens & {"not", "never", "cannot", "without"})
                opposite_match = any((pair & claim_tokens) and (pair & evidence_tokens)
                                     and (pair & claim_tokens) != (pair & evidence_tokens) for pair in opposites)
                explicit_polarity_conflict = (claim_negated != evidence_negated and len(overlap) >= 2)
                if len(overlap) >= 2 and (opposite_match or explicit_polarity_conflict):
                    contradiction_ids.append(item.get("evidence_id"))
            if not contradiction_ids and len(combined_overlap) >= 2 and len(combined_overlap) / max(1, len(claim_tokens)) >= 0.25:
                support_ids.extend(item.get("evidence_id") for item in evidence
                                   if len(claim_tokens & evidence_token_map.get(item.get("evidence_id"), set())) >= 2)
            status = "contradicted" if contradiction_ids else "supported" if support_ids else "unverified"
            ids = contradiction_ids if contradiction_ids else support_ids
            checks.append({"claim": sentence, "status": status,
                           "evidence_ids": sorted({item for item in ids if item})})
        return tuple(checks)

    def generate_result(self, question: str, profile: CandidateProfile, memory: InterviewMemory, style: AnswerStyle | str,
                        *, project: str | None = None, job_description_aware: bool | None = None) -> AnswerGeneration:
        selected_style = AnswerStyle(style)
        retrieval = self.retrieve(question, profile, project=project, job_description_aware=job_description_aware)
        generation_started = time.perf_counter()
        deterministic = self._humanized_answer(question, retrieval, selected_style, memory)
        deterministic_ms = (time.perf_counter() - generation_started) * 1000
        verification_started = time.perf_counter()
        deterministic_checks = self._claim_checks(deterministic, retrieval.evidence)
        verification_ms = (time.perf_counter() - verification_started) * 1000
        if retrieval.status != "retrieved":
            return AnswerGeneration(deterministic, "deterministic_simulator", "local_llm" if self.use_local_llm else "deterministic_simulator", None,
                                    retrieval, "not_applicable", deterministic_ms, verification_ms, deterministic_checks)
        if not self.use_local_llm:
            return AnswerGeneration(deterministic, "deterministic_simulator", "deterministic_simulator", None, retrieval,
                                    "claim_checks_attached_not_semantic_proof", deterministic_ms, verification_ms, deterministic_checks)
        provider_started = time.perf_counter()
        self.last_raw_response = None
        try:
            answer = self._local_answer(question, retrieval, memory, selected_style)
        except Exception as exc:
            reason = f"{type(exc).__name__}: {str(exc)[:180]}"
            diagnostic = capture_rejected_response("candidate_answer", reason,
                                                   self.last_raw_response or {"exception": reason},
                                                   {"question": question[:300], "provider": "local_llm"})
            if diagnostic:
                reason += f"; raw_response_saved={diagnostic}"
            return AnswerGeneration(deterministic, "deterministic_fallback", "local_llm", reason, retrieval,
                                    "claim_checks_attached_not_semantic_proof", (time.perf_counter() - provider_started) * 1000,
                                    verification_ms, deterministic_checks)
        if not answer:
            diagnostic = capture_rejected_response("candidate_answer", "empty_final_content", self.last_raw_response or {},
                                                   {"question": question[:300], "provider": "local_llm"})
            reason = f"empty_response; raw_response_saved={diagnostic}" if diagnostic else "empty_response"
            return AnswerGeneration(deterministic, "deterministic_fallback", "local_llm", reason, retrieval,
                                    "claim_checks_attached_not_semantic_proof", (time.perf_counter() - provider_started) * 1000,
                                    verification_ms, deterministic_checks)
        check_started = time.perf_counter()
        checks = self._claim_checks(answer, retrieval.evidence)
        has_unverified = any(item["status"] == "unverified" for item in checks)
        reference_ok = self._reference_check(answer, retrieval.evidence)
        elapsed_verification = (time.perf_counter() - check_started) * 1000
        if not reference_ok or has_unverified:
            reason = "claim_support_check_failed" if reference_ok else "evidence_reference_check_failed"
            diagnostic = capture_rejected_response("candidate_answer", reason, self.last_raw_response or {"content": answer},
                                                   {"question": question[:300], "provider": "local_llm"})
            if diagnostic:
                reason += f"; raw_response_saved={diagnostic}"
            return AnswerGeneration(deterministic, "deterministic_fallback", "local_llm", reason, retrieval,
                                    "failed_reference_or_claim_support_check", (time.perf_counter() - provider_started) * 1000,
                                    verification_ms + elapsed_verification, deterministic_checks)
        return AnswerGeneration(answer, "local_llm", "local_llm", None, retrieval,
                                "all_claims_lexically_supported_not_semantic_proof", (time.perf_counter() - provider_started) * 1000,
                                verification_ms + elapsed_verification, checks)

    def generate(self, question: str, profile: CandidateProfile, memory: InterviewMemory, style: AnswerStyle | str,
                 *, project: str | None = None) -> str:
        """Compatibility helper for callers that only need answer text."""
        return self.generate_result(question, profile, memory, style, project=project).answer

    def _local_answer(self, question: str, retrieval: RetrievalResult, memory: InterviewMemory, style: AnswerStyle) -> str:
        prompt = {
            "question": question[:500],
            "interpretation": asdict(retrieval.interpretation),
            "style": STYLE_GUIDANCE[style],
            "evidence": list(retrieval.evidence),
            "prior_related_answers": memory.prior_answers_for(set(retrieval.interpretation.concepts)),
            "rules": ["Use only supplied evidence and resume claims.", "Do not claim authorship from repository presence.",
                      "State when a rationale is not documented.", "Do not imply evidence is absent merely because retrieval is incomplete.",
                      "Return a natural first-person plain text response, no markdown fences."],
        }
        payload = {"model": os.getenv("AI_INTERVIEWER_LOCAL_MODEL", "local"), "temperature": 0, "seed": 0, "max_tokens": 512,
                   "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "system", "content": "You are simulating a candidate, not evaluating one. Answer conversationally and do not invent facts."},
                                {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}]}
        request = Request(self.endpoint, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=self.timeout) as response:
            raw_body = response.read()
        try:
            result = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self.last_raw_response = {"raw_body": raw_body[:50_000].decode("utf-8", errors="replace")}
            raise ValueError(f"Local model response was not valid JSON: {exc}") from exc
        self.last_raw_response = {"choices": result.get("choices"), "usage": result.get("usage"),
                                  "model": result.get("model"), "id": result.get("id")}
        choices = result.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ValueError("Local model response has no completion choice")
        choice = choices[0]
        message = choice.get("message")
        if not isinstance(message, dict):
            raise ValueError("Local model response has no assistant message")
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        if choice.get("finish_reason") in {"length", "max_tokens"}:
            raise ValueError("Local model answer was truncated by its token limit")
        if not isinstance(content, str) or not content.strip():
            # reasoning_content is deliberately diagnostic-only and is never
            # mistaken for the candidate's final answer.
            raise ValueError("Local model returned empty final content")
        return _plain_text(content)
