"""CLI for isolated simulated-candidate interviews."""

from __future__ import annotations

import argparse
import json

from .answer_profiles import AnswerStyle
from .runner import run_simulation, write_result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--mode", choices=("ai_only", "copilot"), default="ai_only")
    parser.add_argument("--profile", choices=tuple(style.value for style in AnswerStyle), default="strong")
    parser.add_argument("--job-description")
    parser.add_argument("--local-llm", action="store_true", help="Use the explicitly local loopback llama.cpp endpoint for answer generation.")
    parser.add_argument("--assessment-provider", choices=("deterministic", "local_llm"), default="deterministic",
                        help="Choose the interviewer assessment provider independently from candidate-answer generation.")
    parser.add_argument("--max-questions", type=int, default=10)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = run_simulation(args.candidate, mode=args.mode, style=args.profile,
                            job_description_path=args.job_description, use_local_llm=args.local_llm,
                            assessment_provider=args.assessment_provider,
                            max_questions=args.max_questions)
    output = write_result(result, args.out)
    print(json.dumps({"output": str(output), "candidate": result["candidate"], "mode": result["mode"],
                      "profile": result["answer_style"], "turns": len(result["turns"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
