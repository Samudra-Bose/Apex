"""V22 Stages 1-3: BeliefSpaceState, Belief-Space Strategic Control Engine (BSSCE) & BS-MPC."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .global_workspace import GCWSnapshot
from .situation_epistemic import HypothesisLifecycleManager, SituationModel


# --- Stage 1: Belief-Space Cognitive State ---

EPISTEMIC_LABELS = frozenset(
    {"known_evidence", "believed", "inferred", "predicted", "simulated", "assumed", "unknown", "contradicted"}
)


@dataclass(frozen=True)
class BeliefEntry:
    belief_id: str
    proposition: str
    epistemic_label: str
    confidence: Optional[float]  # None when unknown / not probabilistically quantified
    supporting_evidence: List[str] = field(default_factory=list)
    refuting_evidence: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    observed_at_step: int = 0
    valid_until_step: int = 100
    revision: int = 1

    def is_stale(self, current_step: int) -> bool:
        return current_step > self.valid_until_step


@dataclass(frozen=True)
class BeliefSpaceState:
    """Derived, version-aware projection over GCWSnapshot, SituationModel & HypothesisLifecycleManager."""

    task_id: str
    revision: int
    current_step: int
    gcw_version: int
    beliefs: List[BeliefEntry]
    active_hypotheses: List[str]
    contradictions: List[Dict[str, Any]]
    stale_belief_ids: List[str]
    unknowns: List[str]
    resource_budget: int

    @classmethod
    def project(
        cls,
        *,
        gcw_snap: GCWSnapshot,
        situation: SituationModel,
        hypotheses: HypothesisLifecycleManager,
        beliefs: List[BeliefEntry],
        current_step: int = 0,
    ) -> "BeliefSpaceState":
        stale_ids = [b.belief_id for b in beliefs if b.is_stale(current_step)]
        return cls(
            task_id=gcw_snap.task_id,
            revision=gcw_snap.fabric_version,
            current_step=current_step,
            gcw_version=gcw_snap.fabric_version,
            beliefs=list(beliefs),
            active_hypotheses=[h.hypothesis_id for h in hypotheses.active_competing()],
            contradictions=list(gcw_snap.contradictions),
            stale_belief_ids=stale_ids,
            unknowns=list(situation.unknown_variables),
            resource_budget=gcw_snap.resource_budget,
        )


# --- Stage 2: Belief-Space Strategic Control Engine (BSSCE) ---

@dataclass(frozen=True)
class CandidateAction:
    action_id: str
    expected_utility: float  # normalized [0, 1]
    risk_score: float        # normalized [0, 1]
    cost_score: float        # normalized [0, 1]
    budget_units: int
    violates_hard_constraint: bool = False
    requires_authorization: bool = True
    sensitivity_to_assumptions: float = 0.1  # [0, 1]


@dataclass(frozen=True)
class DecisionContext:
    task_id: str
    belief_revision: int
    budget_remaining: int
    risk_limit: float
    required_verification: str


@dataclass(frozen=True)
class DecisionEnvelope:
    """Auditable decision artifact (NEVER an authorization grant)."""

    decision_id: str
    task_id: str
    selected_action: Optional[str]
    feasible_actions: List[str]
    rejected_actions: Dict[str, str]
    expected_utility: float
    risk_score: float
    cost_score: float
    assumptions: List[str]
    sensitivity_flag: bool
    reevaluation_conditions: List[str]
    is_authorization_grant: bool = False  # Hard architectural law

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BeliefSpaceStrategicController:
    """BSSCE: filters hard constraints, ranks feasible actions, checks sensitivity, emits DecisionEnvelope."""

    def __init__(self, lam_risk: float = 0.35, mu_cost: float = 0.25, sensitivity_thresh: float = 0.6) -> None:
        self.lam_risk = lam_risk
        self.mu_cost = mu_cost
        self.sensitivity_thresh = sensitivity_thresh

    def decide(
        self,
        *,
        decision_id: str,
        context: DecisionContext,
        belief_state: BeliefSpaceState,
        candidates: List[CandidateAction],
    ) -> DecisionEnvelope:
        feasible: List[CandidateAction] = []
        rejected: Dict[str, str] = {}
        for c in candidates:
            if c.violates_hard_constraint:
                rejected[c.action_id] = "violates_hard_constraint"
            elif c.budget_units > context.budget_remaining:
                rejected[c.action_id] = "exceeds_budget"
            elif c.risk_score > context.risk_limit:
                rejected[c.action_id] = "exceeds_risk_limit"
            else:
                feasible.append(c)

        if not feasible:
            return DecisionEnvelope(
                decision_id=decision_id,
                task_id=context.task_id,
                selected_action=None,
                feasible_actions=[],
                rejected_actions=rejected,
                expected_utility=0.0,
                risk_score=1.0,
                cost_score=0.0,
                assumptions=[f"stale_beliefs={len(belief_state.stale_belief_ids)}"],
                sensitivity_flag=True,
                reevaluation_conditions=["no_feasible_action"],
                is_authorization_grant=False,
            )

        def score(a: CandidateAction) -> float:
            return a.expected_utility - (self.lam_risk * a.risk_score) - (self.mu_cost * a.cost_score)

        best = max(feasible, key=lambda a: (score(a), -a.risk_score, a.action_id))
        return DecisionEnvelope(
            decision_id=decision_id,
            task_id=context.task_id,
            selected_action=best.action_id,
            feasible_actions=[a.action_id for a in feasible],
            rejected_actions=rejected,
            expected_utility=best.expected_utility,
            risk_score=best.risk_score,
            cost_score=best.cost_score,
            assumptions=[f"belief_rev={belief_state.revision}"],
            sensitivity_flag=(best.sensitivity_to_assumptions >= self.sensitivity_thresh),
            reevaluation_conditions=["prediction_error", "new_contradiction", "budget_change"],
            is_authorization_grant=False,
        )


# --- Stage 3: Belief-Space Model Predictive Control (BS-MPC) ---

class BeliefSpaceMPC:
    """Receding-horizon belief-space planner; recommends next action only (never executes directly)."""

    def __init__(
        self,
        transition_fn: Callable[[Dict[str, float], str], Dict[str, float]],
        cost_fn: Callable[[Dict[str, float], str], float],
    ) -> None:
        self.transition_fn = transition_fn
        self.cost_fn = cost_fn

    def plan_next(
        self,
        *,
        state: Dict[str, float],
        action_sequences: List[List[str]],
    ) -> Tuple[Optional[str], float]:
        if not action_sequences:
            return None, float("inf")
        best_seq: Optional[List[str]] = None
        best_cost = float("inf")
        for seq in action_sequences:
            cur = dict(state)
            total = 0.0
            for act in seq:
                total += self.cost_fn(cur, act)
                cur = self.transition_fn(cur, act)
            if total < best_cost:
                best_cost = total
                best_seq = seq
        return (best_seq[0] if best_seq else None), round(best_cost, 6)

    @staticmethod
    def should_replan(
        *,
        prediction_error: float,
        error_threshold: float = 0.25,
        new_contradictions: int = 0,
        dependency_failed: bool = False,
        budget_exhausted: bool = False,
    ) -> Tuple[bool, List[str]]:
        triggers: List[str] = []
        if prediction_error > error_threshold:
            triggers.append("prediction_error_exceeded")
        if new_contradictions > 0:
            triggers.append("new_contradictions")
        if dependency_failed:
            triggers.append("dependency_failed")
        if budget_exhausted:
            triggers.append("budget_exhausted")
        return bool(triggers), triggers
