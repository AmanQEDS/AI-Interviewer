"""Choose deterministic answer fixtures from the actual suggested question."""

from __future__ import annotations

import re
from collections.abc import Iterable


def select_answer_fixture(
    suggestion: dict,
    fixtures: Iterable[dict],
    used_fixture_ids: set[str] | None = None,
) -> dict | None:
    """Select one unused fixture matching the actual project, area and wording.

    Fixtures without a question pattern are deliberately not eligible: silently
    falling back to a turn-index answer recreates the mismatch this helper avoids.
    """
    if not isinstance(suggestion, dict):
        return None
    question = suggestion.get("question")
    area = suggestion.get("area")
    project = suggestion.get("project")
    if not all(isinstance(value, str) and value.strip() for value in (question, area)):
        return None
    used = used_fixture_ids or set()
    for fixture in fixtures:
        if not isinstance(fixture, dict):
            continue
        fixture_id = fixture.get("id")
        if not isinstance(fixture_id, str) or not fixture_id or fixture_id in used:
            continue
        if fixture.get("area") != area or fixture.get("project") != project:
            continue
        patterns = fixture.get("question_patterns")
        if not isinstance(patterns, list) or not patterns:
            continue
        try:
            if any(isinstance(pattern, str) and re.search(pattern, question, re.I) for pattern in patterns):
                return fixture
        except re.error:
            continue
    return None
