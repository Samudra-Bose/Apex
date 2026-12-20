"""V24 Stages 1-3 (CLOF Core): CognitiveRunTrace, Outcome Attribution & CognitivePolicy."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .v22_persistence import now_utc_iso


VALID_CLOF_EVENT_TYPES = frozenset({
    "GOAL_ACCEPTED", "SITUATION_ESTIMATED", "STRATEGY_SELECTED", "CPG_CREATED",
    "CPG_NODE_STARTED", "CPG_NODE_COMPLETED", "MODEL_SELECTED", "SPECIALIST_ASSIGNED",
    "EVIDENCE_ACQUIRED", "PREDICTION_RECORDED", "DECISION_CREATED", "AUTHORIZATION_ACCEPTED",
    "EXECUTION_COMPLETED", "VERIFICATION_COMPLETED", "STRATEGY_REVISED",
    "RECOVERY_PERFORMED", "TASK_SETTLED",
})
ATTRIBUTION_BASIS_KINDS = frozenset({
    "direct_observation", "correlation", "predictive_association",
    "controlled_experiment", "causal_estimate",
})


# --- Stage 1: CognitiveRunTrace & Telemetry ---

@dataclass(frozen=True)
class CognitiveProcessEvent:
    event_id: str
    run_id: str
    task_id: str
    event_type: str
    correlation_id: str
    component_id: str
    component_version: str
    evidence_refs: List[str] = field(default_factory=list)
    revision_refs: Dict[str, int] = field(default_factory=dict)
    tokens_used: Optional[int] = None      # Keep missing telemetry explicit as None
    duration_ms: Optional[float] = None
    is_measured: bool = True
    ts_utc: str = field(default_factory=now_utc_iso)


class CognitiveRunTrace:
    """Append-only structured trace of how APEX solved a task (no raw prompts/COT)."""

    def __init__(self, run_id: str, task_id: str, project_id: str, strategy_id: str, graph_id: str, graph_revision: int) -> None:
        self.run_id = run_id
        self.task_id = task_id
        self.project_id = project_id
        self.strategy_id = strategy_id
        self.graph_id = graph_id
        self.graph_revision = graph_revision
        self.events: List[CognitiveProcessEvent] = []

    def append_event(self, ev: CognitiveProcessEvent) -> Tuple[bool, str]:
        if ev.run_id != self.run_id or ev.task_id != self.task_id:
            return False, "trace_identity_mismatch"
        if ev.event_type not in VALID_CLOF_EVENT_TYPES:
            return False, f"invalid_clof_event_type:{ev.event_type}"
        self.events.append(ev)
        return True, "event_appended"

    def telemetry_summary(self) -> Dict[str, Any]:
        measured_tokens = [e.tokens_used for e in self.events if e.tokens_used is not None and e.is_measured]
        measured_ms = [e.duration_ms for e in self.events if e.duration_ms is not None and e.is_measured]
        return {
            "event_count": len(self.events),
            "measured_tokens_total": sum(measured_tokens) if measured_tokens else None,
            "measured_duration_ms_total": round(sum(measured_ms), 4) if measured_ms else None,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "project_id": self.project_id,
            "strategy_id": self.strategy_id,
            "graph_id": self.graph_id,
            "graph_revision": self.graph_revision,
            "events": [asdict(e) for e in self.events],
            "telemetry": self.telemetry_summary(),
        }


# --- Stage 2: OutcomeVector & Outcome Attribution Engine ---

@dataclass(frozen=True)
class OutcomeVector:
    """Multi-dimensional outcome avoiding single-scalar collapse over hard constraints."""

    correctness: float            # [0, 1]
    completeness: float           # [0, 1]
    evidence_quality: float       # [0, 1]
    verification_quality: float   # [0, 1]
    constraint_satisfied: bool
    resource_cost: Optional[float] = None
    latency_ms: Optional[float] = None

    def satisfies_floor(self, min_correctness: float = 0.7, min_evidence: float = 0.6, min_verif: float = 0.7) -> bool:
        return (
            self.constraint_satisfied
            and self.correctness >= min_correctness
            and self.evidence_quality >= min_evidence
            and self.verification_quality >= min_verif
        )


@dataclass(frozen=True)
class AttributionRecord:
    component_id: str
    component_kind: str  # strategy | cpg_node | model | specialist | verification
    contribution_score: Optional[float]  # None when not identifiable
    basis_kind: str                      # ATTRIBUTION_BASIS_KINDS
    evidence_refs: List[str]
    counterfactual_note: str
    confidence: float
    limitations: str


class OutcomeAttributionEngine:
    """Attributes outcomes to components using evidence lineage; rejects participation-only credit."""

    def attribute(
        self,
        *,
        trace: CognitiveRunTrace,
        outcome: OutcomeVector,
        basis_kind: str = "correlation",
        ablation_delta: Optional[float] = None,
    ) -> Tuple[bool, List[AttributionRecord]]:
        if basis_kind not in ATTRIBUTION_BASIS_KINDS:
            return False, []
        if not trace.events:
            return False, []

        # Aggregate measured evidence refs per component; zero evidence -> zero participation credit
        by_comp: Dict[str, List[str]] = {}
        for ev in trace.events:
            by_comp.setdefault(ev.component_id, []).extend(ev.evidence_refs)

        records: List[AttributionRecord] = []
        for cid, refs in sorted(by_comp.items()):
            unique_refs = sorted(set(r for r in refs if r))
            if not unique_refs:
                records.append(
                    AttributionRecord(
                        component_id=cid,
                        component_kind="trace_component",
                        contribution_score=None,
                        basis_kind=basis_kind,
                        evidence_refs=[],
                        counterfactual_note="zero_evidence_participation_does_not_earn_credit",
                        confidence=0.0,
                        limitations="missing_component_evidence_refs",
                    )
                )
                continue
            base_score = outcome.correctness if ablation_delta is None else ablation_delta
            sign = 1.0 if outcome.satisfies_floor() else -1.0
            score = round(sign * abs(base_score), 6) if ablation_delta is None else round(ablation_delta, 6)
            records.append(
                AttributionRecord(
                    component_id=cid,
                    component_kind="trace_component",
                    contribution_score=score,
                    basis_kind=basis_kind,
                    evidence_refs=unique_refs,
                    counterfactual_note="controlled_ablation" if basis_kind == "controlled_experiment" else "observational_only_not_causal",
                    confidence=0.85 if basis_kind == "controlled_experiment" else 0.45,
                    limitations="observational_correlation_cannot_establish_causation" if basis_kind != "controlled_experiment" else "bounded_to_experiment_workload",
                )
            )
        return True, records


# --- Stage 3: CognitivePolicy Representation ---

@dataclass(frozen=True)
class CognitivePolicy:
    """Versioned process-recommendation policy (NEVER a security policy or permission grant)."""

    policy_id: str
    version: str
    applicable_task_classes: Tuple[str, ...]
    strategy_id: str
    model_portfolio_ids: Tuple[str, ...]
    verification_intensity: str  # minimal | standard | strict
    stopping_min_gain: float = 0.05
    is_security_grant: bool = False  # Hard architectural invariant

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
