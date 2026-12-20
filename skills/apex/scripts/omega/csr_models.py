"""APEX INFINITY Ω — Cognitive Strategic Runtime (CSR) Typed Models & Services.

Implements:
- CognitionMode (REFLEX, ANALYTICAL, STRATEGIC, CRITICAL)
- ProblemModel, StrategyOption, StrategySet, DecisionRecord, StrategicState
- SpecialistAssignment & evidence-based conflict resolution
- AuthorizationGrant (scoped, digest-bound, time-bounded, execution-limited)
- ImprovementProposal & RuntimeHealth
"""
from __future__ import annotations

import datetime
import hashlib
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


CSR_SCHEMA_VERSION = "1.0"
VALID_RISKS = frozenset({"R0", "R1", "R2", "R3"})
VALID_BELIEF_CLASSES = frozenset(
    {"confirmed_fact", "user_statement", "retrieved_claim", "inference", "hypothesis", "unknown"}
)


class CognitionMode(str, Enum):
    REFLEX = "Reflex"
    ANALYTICAL = "Analytical"
    STRATEGIC = "Strategic"
    CRITICAL = "Critical"


def select_cognition_mode(complexity: str, risk: str, uncertainty: float = 0.2) -> CognitionMode:
    if risk in ("R2", "R3"):
        return CognitionMode.CRITICAL
    if complexity == "complex" or uncertainty >= 0.6:
        return CognitionMode.STRATEGIC
    if complexity == "moderate" or uncertainty >= 0.3:
        return CognitionMode.ANALYTICAL
    return CognitionMode.REFLEX


def compute_argv_digest(argv: List[str]) -> str:
    return hashlib.sha256("\0".join(argv).encode("utf-8")).hexdigest()


@dataclass
class ProblemModel:
    model_id: str
    task_id: str
    entities: List[str] = field(default_factory=list)
    components: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    current_state: str = ""
    desired_state: str = ""
    failure_points: List[str] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    unresolved_uncertainties: List[str] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.model_id.strip() or not self.task_id.strip():
            return False, "missing_model_or_task_id"
        if not self.desired_state.strip():
            return False, "missing_desired_state"
        return True, "problem_model_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StrategyOption:
    strategy_id: str
    name: str
    expected_value: float
    cost: float
    risk_score: float
    reversible: bool = True
    violates_hard_constraint: bool = False
    trade_offs: str = ""

    def score(self) -> float:
        rev_bonus = 0.15 if self.reversible else 0.0
        return round(self.expected_value - (0.35 * self.cost) - (0.5 * self.risk_score) + rev_bonus, 4)


@dataclass
class StrategySet:
    task_id: str
    options: List[StrategyOption] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def select_best(self) -> Tuple[Optional[StrategyOption], Dict[str, Any]]:
        viable = [o for o in self.options if not o.violates_hard_constraint]
        if not viable:
            return None, {"valid": False, "error": "no_viable_strategy_without_hard_constraint_violation"}
        ranked = sorted(viable, key=lambda o: o.score(), reverse=True)
        best = ranked[0]
        return best, {
            "valid": True,
            "selected_id": best.strategy_id,
            "selected_score": best.score(),
            "eliminated_count": len(self.options) - len(viable),
            "alternatives_considered": [o.strategy_id for o in ranked],
        }


@dataclass
class DecisionRecord:
    decision_id: str
    task_id: str
    problem_summary: str
    alternatives_considered: List[str]
    evidence_refs: List[str]
    assumptions: List[str]
    selected_approach: str
    trade_offs: str
    uncertainty: float
    outcome: str = "pending"
    schema_version: str = CSR_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.decision_id.strip() or not self.selected_approach.strip():
            return False, "missing_decision_or_approach"
        if not (0.0 <= float(self.uncertainty) <= 1.0):
            return False, "uncertainty_out_of_bounds"
        return True, "decision_record_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StrategicState:
    objectives: List[str] = field(default_factory=list)
    initiatives: List[str] = field(default_factory=list)
    milestones: List[str] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    opportunities: List[str] = field(default_factory=list)
    resource_constraints: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    decision_history_refs: List[str] = field(default_factory=list)
    next_best_actions: List[str] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SpecialistAssignment:
    assignment_id: str
    parent_task_id: str
    specialist_id: str
    objective: str
    scope: str
    allowed_capabilities: List[str] = field(default_factory=list)
    prohibited_operations: List[str] = field(default_factory=lambda: ["global_config_write", "self_settle"])
    resource_budget: int = 600
    timeout: int = 120
    acceptance_criteria: List[str] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.assignment_id.strip() or not self.parent_task_id.strip() or not self.specialist_id.strip():
            return False, "missing_assignment_identifiers"
        if self.resource_budget <= 0 or self.timeout <= 0:
            return False, "invalid_assignment_budget_or_timeout"
        return True, "specialist_assignment_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def resolve_specialist_conflict(
    claim_a: Dict[str, Any],
    claim_b: Dict[str, Any],
) -> Dict[str, Any]:
    """Resolve specialist disagreement by evidence quality & verification status, never majority vote."""
    score_a = (2 if claim_a.get("verified") else 0) + len(claim_a.get("evidence_refs", []))
    score_b = (2 if claim_b.get("verified") else 0) + len(claim_b.get("evidence_refs", []))
    if score_a == score_b:
        return {
            "resolved": False,
            "action": "escalate_to_coordinator_or_investigate",
            "reason": "tied_evidence_quality",
        }
    winner = claim_a if score_a > score_b else claim_b
    return {
        "resolved": True,
        "selected_specialist": winner.get("specialist_id", "unknown"),
        "reason": "higher_verified_evidence_quality",
        "scores": {"a": score_a, "b": score_b},
    }


@dataclass
class AuthorizationGrant:
    grant_id: str
    task_id: str
    plan_id: str
    capability_id: str
    argument_digest: str
    target_scope: str
    risk_class: str
    approval_identity: str
    policy_version: str = "7.0"
    issued_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    expires_at: str = field(
        default_factory=lambda: (
            datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=15)
        ).isoformat()
    )
    execution_limit: int = 1
    executions_used: int = 0

    def validate_for(
        self,
        *,
        task_id: str,
        capability_id: str,
        argv: List[str],
        risk_class: str,
        scope: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if self.task_id != task_id:
            return False, "grant_task_id_mismatch"
        if self.capability_id != capability_id:
            return False, "grant_capability_mismatch"
        if self.risk_class != risk_class or self.risk_class not in VALID_RISKS:
            return False, "grant_risk_mismatch"
        if not self.target_scope.strip():
            return False, "grant_missing_target_scope"
        if scope is not None and not self.target_scope.startswith("/") and self.target_scope != scope:
            return False, "grant_scope_mismatch"
        if self.argument_digest != compute_argv_digest(argv):
            return False, "grant_argument_digest_mismatch"
        if not self.approval_identity.strip():
            return False, "grant_missing_approval_identity"
        if self.executions_used >= self.execution_limit:
            return False, "grant_execution_limit_exhausted"
        now = datetime.datetime.now(datetime.timezone.utc)
        exp = datetime.datetime.fromisoformat(self.expires_at)
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=datetime.timezone.utc)
        if now > exp:
            return False, "grant_expired"
        return True, "grant_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ImprovementProposal:
    proposal_id: str
    observed_deficiency: str
    evidence_refs: List[str]
    root_cause_hypothesis: str
    proposed_change: str
    expected_benefit: str
    risk_analysis: str
    regression_tests: List[str]
    rollback_plan: str
    schema_version: str = CSR_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.proposal_id.strip() or not self.evidence_refs or not self.regression_tests or not self.rollback_plan.strip():
            return False, "proposal_missing_evidence_tests_or_rollback"
        return True, "proposal_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RuntimeHealth:
    coordinator_status: str
    capability_health: List[Dict[str, Any]]
    host_connectivity: str
    memory_status: str
    evidence_integrity: str
    active_tasks: int
    resource_pressure: str
    failure_rates: float
    policy_denials: int
    degraded_services: List[str] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def recommended_action(self) -> str:
        if self.evidence_integrity != "ok":
            return "halt_and_inspect_evidence_ledger"
        if self.degraded_services:
            return "reduce_parallelism_and_disable_degraded"
        return "continue_normally"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["recommended_action"] = self.recommended_action()
        return d


@dataclass
class BeliefRecord:
    proposition: str
    classification: str
    source_refs: List[str] = field(default_factory=list)
    evidence_quality: str = "empirical"
    confidence: Optional[float] = None
    freshness: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    scope: str = "task"
    contradictions: List[str] = field(default_factory=list)
    verification_status: str = "unverified"
    schema_version: str = CSR_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.proposition.strip():
            return False, "missing_proposition"
        if self.classification not in VALID_BELIEF_CLASSES:
            return False, f"invalid_belief_classification:{self.classification}"
        if self.confidence is not None and not (0.0 <= float(self.confidence) <= 1.0):
            return False, "belief_confidence_out_of_bounds"
        return True, "belief_record_valid"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CognitiveWorkspace:
    task_id: str
    revision: int = 1
    owner: str = "apex-omega-coordinator"
    goal_contract: Optional[Dict[str, Any]] = None
    problem_model: Optional[Dict[str, Any]] = None
    belief_records: List[Dict[str, Any]] = field(default_factory=list)
    context_manifest: Optional[Dict[str, Any]] = None
    strategy_set: Optional[Dict[str, Any]] = None
    decision_record: Optional[Dict[str, Any]] = None
    plan_dag: Optional[Dict[str, Any]] = None
    plan_review: Optional[Dict[str, Any]] = None
    execution_observations: List[Dict[str, Any]] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    schema_version: str = CSR_SCHEMA_VERSION

    def bump_revision(self, observation: Optional[Dict[str, Any]] = None, evidence_ref: str = "") -> int:
        self.revision += 1
        if observation is not None:
            self.execution_observations.append(observation)
        if evidence_ref:
            self.evidence_refs.append(evidence_ref)
        return self.revision

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
