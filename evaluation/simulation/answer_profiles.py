"""Answer-style controls for simulated candidates."""

from __future__ import annotations

from enum import Enum


class AnswerStyle(str, Enum):
    STRONG = "strong"
    PARTIAL = "partial"
    WEAK = "weak"


STYLE_GUIDANCE = {
    AnswerStyle.STRONG: "Explain the behavior and implementation details that the supplied evidence supports. For a why/trade-off question, reason only from an explicit design rationale in the evidence; otherwise say the rationale is not recorded. Do not claim authorship.",
    AnswerStyle.PARTIAL: "Show a correct high-level understanding and one supported implementation detail. Leave out deeper trade-offs unless the evidence states them. Sound naturally uncertain about details you cannot establish.",
    AnswerStyle.WEAK: "Give one relevant, basic observation from the evidence, but show difficulty tracing how the parts work together. Admit that limitation. Stay coherent and do not invent a defect or feature.",
}
