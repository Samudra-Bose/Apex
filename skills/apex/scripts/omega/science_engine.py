"""Scientific Intelligence Engine for APEX INFINITY Ω.

Implements ScientificInvestigation lifecycle:
QUESTION -> HYPOTHESIS -> EVIDENCE -> EXPERIMENT -> OBSERVATION -> ANALYSIS -> REPRODUCIBILITY_REVIEW -> CONCLUSION
while distinguishing published evidence, observed data, theoretical arguments, and model hypotheses.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple


SCIENTIFIC_STAGES = (
    "QUESTION",
    "HYPOTHESIS",
    "EVIDENCE",
    "EXPERIMENT",
    "OBSERVATION",
    "ANALYSIS",
    "REPRODUCIBILITY_REVIEW",
    "CONCLUSION",
)
VALID_EVIDENCE_SOURCES = frozenset({"published_evidence", "observed_data", "theoretical_argument", "model_hypothesis"})


@dataclass
class ScientificInvestigation:
    investigation_id: str
    question: str
    hypothesis: str = ""
    evidence_items: List[Dict[str, str]] = field(default_factory=list)
    experimental_design: str = ""
    observations: List[str] = field(default_factory=list)
    analysis: str = ""
    confounders: List[str] = field(default_factory=list)
    reproducible: bool = False
    conclusion: str = ""
    stage: str = "QUESTION"
    schema_version: str = "1.0"

    def add_evidence(self, source_kind: str, summary: str) -> Tuple[bool, str]:
        if source_kind not in VALID_EVIDENCE_SOURCES:
            return False, f"invalid_evidence_source:{source_kind}"
        self.evidence_items.append({"source_kind": source_kind, "summary": summary})
        return True, "evidence_added"

    def advance_stage(self, next_stage: str) -> Tuple[bool, str]:
        if next_stage not in SCIENTIFIC_STAGES:
            return False, f"unknown_stage:{next_stage}"
        cur_idx = SCIENTIFIC_STAGES.index(self.stage)
        nxt_idx = SCIENTIFIC_STAGES.index(next_stage)
        if nxt_idx != cur_idx + 1:
            return False, f"non_sequential_stage:{self.stage}->{next_stage}"
        if next_stage == "CONCLUSION" and not self.reproducible:
            return False, "conclusion_requires_reproducibility_review"
        self.stage = next_stage
        return True, "stage_advanced"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
