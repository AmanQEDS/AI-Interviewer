"""JSON Lines competition protocol entrypoint: python -m ai_interviewer."""

import json
import sys
import traceback

from ai_interviewer.protocol.competition import CompetitionInterviewer


def main():
    system = CompetitionInterviewer()
    methods = {name: getattr(system, name) for name in (
        "start", "suggest", "asked", "record", "notes", "report", "rank"
    )}
    for raw in sys.stdin:
        try:
            request = json.loads(raw)
            method = methods.get(request.get("method"))
            if method is None or not isinstance(request.get("params", {}), dict):
                raise ValueError("Unknown method or invalid params")
            result = method(**request.get("params", {}))
            print(json.dumps({"result": result}, ensure_ascii=False, separators=(",", ":")), flush=True)
        except Exception as exc:
            print(json.dumps({"error": {"message": str(exc) or type(exc).__name__}}, ensure_ascii=False), flush=True)
            if "AI_INTERVIEWER_DEBUG" in __import__("os").environ:
                traceback.print_exc(file=sys.stderr)


if __name__ == "__main__":
    main()
