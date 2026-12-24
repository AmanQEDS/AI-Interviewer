"""Temporary diagnostics for rejected local-model responses."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def capture_rejected_response(provider: str, reason: str, response: object, request_summary: dict | None = None) -> str | None:
    """Append bounded raw response details to the OS temp directory, outside the repository."""
    if os.getenv("AI_INTERVIEWER_DISABLE_LLM_DIAGNOSTICS", "").casefold() in {"1", "true", "yes"}:
        return None
    path = Path(tempfile.gettempdir()) / "ai-interviewer-llm-diagnostics.jsonl"
    record = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "provider": provider,
              "reason": reason, "response": response, "request_summary": request_summary or {}}
    try:
        rendered = json.dumps(record, ensure_ascii=False, default=str)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(rendered[:100_000] + "\n")
        return str(path)
    except OSError:
        return None
