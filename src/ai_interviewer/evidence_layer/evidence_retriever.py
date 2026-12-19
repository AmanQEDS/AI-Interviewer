import re
from dataclasses import dataclass

from ai_interviewer.evidence_layer.evidence_index import EvidenceIndex, EvidenceRecord


QUERY_EXPANSIONS = {
    "interrupted": {
        "truncated", "incomplete", "broken", "partial",
        "half", "cut", "middle", "line",
    },
    "write": {"append", "save", "persist"},
    "writes": {"append", "save", "persist"},
    "recovery": {
        "repair", "broken", "incomplete", "newline",
        "line", "half", "truncated",
    },
    "persistence": {"storage", "jsonl", "append", "replay", "event"},
    "jsonl": {"json", "line", "lines", "log", "event"},
    "regression": {"test", "broken"},
    "search": {"find", "query", "keyword"},
    "keyword": {"words", "token", "tokens", "term", "query"},
}

STOPWORDS = {
    "a", "an", "the", "is", "in", "on", "of", "to",
    "for", "and", "or", "with", "how", "what", "does",
}

# Generic operations are useful clues, but weak evidence on their own.
GENERIC_QUERY_TERMS = {"write", "save"}


@dataclass(frozen=True)
class EvidenceMatch:
    record: EvidenceRecord
    score: int
    matched_terms: tuple[str, ...]
    matched_original_terms: tuple[str, ...] = ()
    matched_expanded_terms: tuple[str, ...] = ()
    field_scores: tuple[tuple[str, int], ...] = ()

    def score_for(self, field: str) -> int:
        return dict(self.field_scores).get(field, 0)


class EvidenceRetriever:

    FIELD_WEIGHTS = {
        "symbol": 6,
        "path": 3,
        "docstring": 4,
        "excerpt": 1,
        "decorators": 1,
    }

    def __init__(self, index: EvidenceIndex):
        if not isinstance(index, EvidenceIndex):
            raise TypeError("index must be an EvidenceIndex instance.")

        self.index = index

    @staticmethod
    def _normalize_token(token: str) -> str:
        """Apply conservative English plural normalization."""

        token = token.lower()

        if len(token) > 4 and token.endswith("ies"):
            return token[:-3] + "y"

        if (
            len(token) > 4
            and token.endswith("es")
            and token[:-2].endswith(("s", "x", "z", "ch", "sh"))
        ):
            return token[:-2]

        if (
            len(token) > 3
            and token.endswith("s")
            and not token.endswith(("ss", "us", "is"))
        ):
            return token[:-1]

        return token

    @classmethod
    def _tokenize(cls, text: str) -> set[str]:
        tokens = re.findall(r"[A-Za-z0-9]+", text)

        return {
            cls._normalize_token(token)
            for token in tokens
            if len(token) > 1
            and cls._normalize_token(token) not in STOPWORDS
        }

    @classmethod
    def _expand_query(cls, query: str) -> set[str]:
        original_terms = cls._tokenize(query)
        expanded_terms = set(original_terms)

        for term in original_terms:
            expanded_terms.update(QUERY_EXPANSIONS.get(term, set()))

        return expanded_terms

    @classmethod
    def _query_weights(cls, query: str) -> dict[str, int]:
        original_terms = cls._tokenize(query)

        weights = {
            term: 1 if term in GENERIC_QUERY_TERMS else 3
            for term in original_terms
        }

        for term in original_terms:
            for expanded_term in QUERY_EXPANSIONS.get(term, set()):
                normalized_term = cls._normalize_token(expanded_term)
                weights.setdefault(normalized_term, 1)

        return weights

    @staticmethod
    def _record_fields(record: EvidenceRecord) -> dict:
        metadata = (
            record.metadata
            if isinstance(record.metadata, dict)
            else {}
        )

        decorators = metadata.get("decorators", [])
        if isinstance(decorators, (list, tuple)):
            decorator_text = " ".join(
                item for item in decorators
                if isinstance(item, str)
            )
        else:
            decorator_text = ""

        def safe_text(value):
            return value if isinstance(value, str) else ""

        return {
            "symbol": safe_text(record.symbol),
            "path": safe_text(record.path),
            "docstring": safe_text(metadata.get("docstring")),
            "excerpt": safe_text(record.excerpt),
            "decorators": decorator_text,
        }

    def search(
        self,
        query: str,
        *,
        repo: str | None = None,
        evidence_type: str | None = None,
        symbol_type: str | None = None,
        limit: int = 10,
        min_score: int = 2,
    ) -> list[EvidenceMatch]:

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string.")

        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer.")

        if not isinstance(min_score, int) or isinstance(min_score, bool) or min_score < 0:
            raise ValueError("min_score must be a non-negative integer.")

        original_terms = self._tokenize(query)
        query_weights = self._query_weights(query)

        if not query_weights:
            raise ValueError("Query must contain searchable terms.")

        expanded_terms = set(query_weights).difference(original_terms)
        matches = []

        for record in self.index.get_all():

            if repo is not None and record.repo != repo:
                continue

            if evidence_type is not None and record.evidence_type != evidence_type:
                continue

            if symbol_type is not None and record.symbol_type != symbol_type:
                continue

            fields = self._record_fields(record)
            matched_terms = set()
            matched_original_terms = set()
            matched_expanded_terms = set()
            strong_field_match = False
            field_scores = {}

            for field, value in fields.items():
                field_tokens = self._tokenize(value)
                overlap = set(query_weights).intersection(field_tokens)
                original_overlap = original_terms.intersection(field_tokens)

                contribution = sum(
                    query_weights[term] * self.FIELD_WEIGHTS[field]
                    for term in overlap
                )

                field_scores[field] = contribution

                if overlap:
                    matched_terms.update(overlap)
                    matched_expanded_terms.update(
                        overlap.intersection(expanded_terms)
                    )

                matched_original_terms.update(original_overlap)

                strong_field_terms = overlap.difference(GENERIC_QUERY_TERMS)
                if (
                    field in {"symbol", "path", "docstring"}
                    and strong_field_terms
                ):
                    strong_field_match = True

            score = sum(field_scores.values())

            # Distinguish original query terms from expanded terms.
            specific_original_terms = (
                matched_original_terms.difference(GENERIC_QUERY_TERMS)
            )
            specific_matched_terms = (
                matched_terms.difference(GENERIC_QUERY_TERMS)
            )
            matched_expansion_terms = (
                specific_matched_terms.intersection(expanded_terms)
            )

            # Exact single-term searches should remain useful.
            # Multi-term queries need stronger contextual overlap.
            relevant_match = (
                len(specific_original_terms) >= 2
                or (
                    strong_field_match
                    and (
                        (
                            len(original_terms) == 1
                            and bool(specific_original_terms)
                        )
                        or bool(matched_expansion_terms)
                        or len(specific_matched_terms) >= 2
                    )
                )
            )

            if score >= min_score and relevant_match:
                matches.append(
                    EvidenceMatch(
                        record=record,
                        score=score,
                        matched_terms=tuple(sorted(matched_terms)),
                        matched_original_terms=tuple(
                            sorted(matched_original_terms)
                        ),
                        matched_expanded_terms=tuple(
                            sorted(matched_expanded_terms)
                        ),
                        field_scores=tuple(field_scores.items()),
                    )
                )

        matches.sort(
            key=lambda match: (
                -match.score,
                match.record.repo,
                match.record.path,
                match.record.start_line,
                match.record.symbol or "",
            )
        )

        return matches[:limit]


