"""V21 Stage 1 (Planes A & B): SituationModel, Hypothesis Lifecycle & Epistemic Uncertainty Decomposition."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


EPISTEMIC_ITEM_CATEGORIES = frozenset(
    {"direct_observation", "retrieved_info", "inference", "prediction", "simulation", "assumption"}
)
HYPOTHESIS_STATES = ("PROPOSED", "EVALUATING", "SUPPORTED", "REFUTED", "INCONCLUSIVE", "SUPERSEDED")
HYPOTHESIS_TRANSITIONS: Dict[str, frozenset[str]] = {
    "PROPOSED": frozenset({"EVALUATING", "SUPERSEDED"}),
    "EVALUATING": frozenset({"SUPPORTED", "REFUTED", "INCONCLUSIVE", "SUPERSEDED"}),
    "SUPPORTED": frozenset({"SUPERSEDED"}),
    "REFUTED": frozenset({"SUPERSEDED"}),
    "INCONCLUSIVE": frozenset({"EVALUATING", "SUPERSEDED"}),
    "SUPERSEDED": frozenset(),
}


@dataclass(frozen=True)
class SituationItem:
    item_id: str
    category: str  # direct_observation | retrieved_info | inference | prediction | simulation | assumption
    content: str
    source_ref: str
    confidence: Optional[float] = None


@dataclass
class SituationModel:
    """Perception -> Comprehension -> Projection representation keeping epistemic categories distinct."""

    task_id: str
    user_intent: str
    desired_outcomes: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    unknown_variables: List[str] = field(default_factory=list)
    items: List[SituationItem] = field(default_factory=list)
    comprehension_summary: str = ""
    projected_risks: List[str] = field(default_factory=list)

    def add_item(self, item: SituationItem) -> Tuple[bool, str]:
        if item.category not in EPISTEMIC_ITEM_CATEGORIES:
            return False, f"invalid_epistemic_category:{item.category}"
        self.items.append(item)
        return True, "situation_item_added"

    def items_by_category(self, category: str) -> List[SituationItem]:
        return [it for it in self.items if it.category == category]

    def summary_layers(self) -> Dict[str, Any]:
        return {
            "perception_counts": {c: len(self.items_by_category(c)) for c in sorted(EPISTEMIC_ITEM_CATEGORIES)},
            "comprehension": self.comprehension_summary or f"intent={self.user_intent}; unknowns={len(self.unknown_variables)}",
            "projection": list(self.projected_risks),
        }


@dataclass
class HypothesisRecord:
    hypothesis_id: str
    proposition: str
    assumptions: List[str] = field(default_factory=list)
    supporting_evidence: List[str] = field(default_factory=list)
    refuting_evidence: List[str] = field(default_factory=list)
    evaluation_method: str = "evidence_comparison"
    confidence: Optional[float] = None
    status: str = "PROPOSED"


class HypothesisLifecycleManager:
    """Manages competing hypotheses without prematurely collapsing uncertainty."""

    def __init__(self) -> None:
        self.hypotheses: Dict[str, HypothesisRecord] = {}

    def propose(self, rec: HypothesisRecord) -> Tuple[bool, str]:
        if rec.status != "PROPOSED":
            return False, "initial_status_must_be_PROPOSED"
        self.hypotheses[rec.hypothesis_id] = rec
        return True, "hypothesis_proposed"

    def transition(self, hypothesis_id: str, target_status: str) -> Tuple[bool, str]:
        rec = self.hypotheses.get(hypothesis_id)
        if not rec:
            return False, "unknown_hypothesis_id"
        if target_status not in HYPOTHESIS_TRANSITIONS.get(rec.status, frozenset()):
            return False, f"invalid_hypothesis_transition:{rec.status}->{target_status}"
        rec.status = target_status
        return True, "hypothesis_transitioned"

    def active_competing(self) -> List[HypothesisRecord]:
        return [h for h in self.hypotheses.values() if h.status in ("PROPOSED", "EVALUATING", "INCONCLUSIVE", "SUPPORTED")]


@dataclass(frozen=True)
class UncertaintyDecomposition:
    aleatoric: Optional[float]
    epistemic: Optional[float]
    missing_information_count: int
    model_disagreement: Optional[float]
    method_supported: bool
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
