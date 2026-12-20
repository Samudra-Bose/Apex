"""V29 UACIA Planes 1, 2, 5 & 12: Perception Context Engine (ContextObservation),
Universal ProblemRepresentation, Mixture-of-Reasoners 12-Mode Allocation Router,
Agentic Tool Intelligence (ActionProposal / VerificationCertificate), and 13-Stage Cycle Tracer.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple

SUPPORTED_MODALITIES = frozenset({
    "natural_language",
    "code",
    "structured_data",
    "tool_result",
    "environmental",
    "image_adapter",
    "audio_adapter",
    "video_adapter",
    "web_external",
})

UACIA_12_MODES = frozenset({
    "REFLEX",
    "DELIBERATIVE",
    "MATHEMATICAL",
    "ML_RESEARCH",
    "SCIENTIFIC",
    "CAUSAL",
    "PREDICTIVE",
    "STRATEGIC",
    "COLLECTIVE",
    "ADVERSARIAL",
    "VERIFICATION",
    "RECOVERY",
})

UACIA_13_STAGES = (
    "A_PERCEIVE",
    "B_UNDERSTAND",
    "C_ESTIMATE",
    "D_STRATEGIZE",
    "E_INVESTIGATE",
    "F_REASON",
    "G_PLAN",
    "H_GOVERN",
    "I_EXECUTE",
    "J_VERIFY",
    "K_SYNTHESIZE",
    "L_LEARN",
    "M_IMPROVE",
)

RCISAF_13_STAGES = (
    "PERCEIVE",
    "UNDERSTAND",
    "ESTIMATE",
    "PRIORITIZE",
    "REASON",
    "PLAN",
    "INVESTIGATE",
    "GOVERN",
    "ACT",
    "VERIFY",
    "SYNTHESIZE",
    "LEARN",
    "IMPROVE",
)

RCISAF_GOAL_LEVELS = ("mission", "objective", "strategy", "strategic_goal", "subgoal", "task", "action")
RCISAF_LEVEL_INDEX = {
    "mission": 0,
    "objective": 1,
    "strategy": 2,
    "strategic_goal": 2,
    "subgoal": 3,
    "task": 4,
    "action": 5,
}
UCIAS_13_STAGES = (
    "PERCEIVE",
    "UNDERSTAND",
    "MODEL",
    "PRIORITIZE",
    "SELECT_REASONING",
    "INVESTIGATE",
    "PLAN",
    "GOVERN",
    "ACT",
    "VERIFY",
    "SYNTHESIZE",
    "LEARN",
    "REEVALUATE",
)


@dataclass(frozen=True)
class ContextObservation:
    observation_id: str
    modality: str
    source_uri: str
    provenance: str
    observed_claims: List[str]
    inferred_claims: List[str]
    entities: List[str]
    temporal_marker: int
    relevance_score: float
    reliability_score: float
    contradictions: List[str] = field(default_factory=list)
    provider_available: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.modality not in SUPPORTED_MODALITIES:
            raise ValueError(f"Unsupported modality: {self.modality}")
        if self.is_authorization_grant:
            raise ValueError("ContextObservation NEVER authorizes execution")


class PerceptionContextEngine:
    """Normalizes heterogeneous inputs into ContextObservation, separating observed vs inferred claims."""

    def ingest(
        self,
        *,
        observation_id: str,
        modality: str,
        source_uri: str,
        observed_claims: List[str],
        inferred_claims: Optional[List[str]] = None,
        entities: Optional[List[str]] = None,
        temporal_marker: int = 0,
        relevance_score: float = 0.85,
        reliability_score: float = 0.90,
        provider_configured: bool = True,
    ) -> ContextObservation:
        if modality in ("image_adapter", "audio_adapter", "video_adapter") and not provider_configured:
            # Do not pretend local neural perception exists if no provider is configured
            inferred = ["adapter_unconfigured_no_local_neural_inference"]
            rel = 0.0
        else:
            inferred = list(inferred_claims or [])
            rel = max(0.0, min(1.0, float(reliability_score)))

        # Detect naive direct negation contradictions among observed_claims
        low_obs = {c.strip().lower() for c in observed_claims}
        contradictions: List[str] = []
        for c in low_obs:
            if c.startswith("not ") and c[4:].strip() in low_obs:
                contradictions.append(f"contradiction:{c[4:].strip()} vs {c}")

        return ContextObservation(
            observation_id=observation_id,
            modality=modality,
            source_uri=source_uri,
            provenance=f"{modality}:{source_uri}",
            observed_claims=list(observed_claims),
            inferred_claims=inferred,
            entities=list(entities or []),
            temporal_marker=temporal_marker,
            relevance_score=round(max(0.0, min(1.0, float(relevance_score))), 6),
            reliability_score=round(rel, 6),
            contradictions=contradictions,
            provider_available=provider_configured,
            is_authorization_grant=False,
        )


@dataclass(frozen=True)
class ProblemRepresentation:
    problem_id: str
    objective: str
    desired_outcome: str
    problem_class: str
    state_variables: List[str]
    constraints: List[str]
    assumptions: List[str]
    available_actions: List[str]
    unavailable_actions: List[str]
    uncertainty: float
    dependencies: List[str]
    resource_budget: float
    risk_limit: float
    requires_simple_direct: bool
    verification_requirements: List[str]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ProblemRepresentation NEVER authorizes execution")


@dataclass(frozen=True)
class ReasonerOption:
    reasoner_id: str
    mode: str
    expected_loss: float
    compute_cost: float
    calibrated_risk: float
    source_family: str = "deterministic"

    def __post_init__(self) -> None:
        if self.mode not in UACIA_12_MODES:
            raise ValueError(f"Unsupported mode: {self.mode}")


class MixtureOfReasonersRouter:
    """Selects optimal reasoning allocation minimizing E[L(alpha)] + lam*C(alpha) + mu*R(alpha)."""

    def __init__(self, *, lam: float = 0.25, mu: float = 0.40) -> None:
        self.lam = float(lam)
        self.mu = float(mu)

    def select_allocation(
        self,
        *,
        options: List[ReasonerOption],
        budget_limit: float,
        risk_limit: float,
    ) -> Dict[str, Any]:
        feasible = [
            o for o in options
            if o.compute_cost <= budget_limit and o.calibrated_risk <= risk_limit
        ]
        if not feasible:
            return {"selected": None, "reason": "no_feasible_reasoner_within_budget_or_risk", "ranked": []}

        scored: List[Tuple[float, ReasonerOption]] = []
        for o in feasible:
            obj = float(o.expected_loss) + self.lam * float(o.compute_cost) + self.mu * float(o.calibrated_risk)
            scored.append((round(obj, 6), o))
        scored.sort(key=lambda t: t[0])

        # Enforce distinct source families when recommending top ensemble pair
        top = scored[0][1]
        distinct_partner = next((o for _s, o in scored[1:] if o.source_family != top.source_family), None)
        return {
            "selected": asdict(top),
            "complementary_independent_partner": asdict(distinct_partner) if distinct_partner else None,
            "ranked": [{"objective_value": s, **asdict(o)} for s, o in scored],
        }


@dataclass(frozen=True)
class ToolCandidate:
    tool_id: str
    relevance: float
    trust: float
    expected_value: float
    cost: float
    side_effect_risk: float
    authorized: bool
    failure_probability: float
    recovery_path: str


@dataclass(frozen=True)
class ActionProposal:
    proposal_id: str
    tool_id: str
    rationale: str
    expected_value: float
    side_effect_risk: float
    recovery_path: str
    requires_authorization: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ActionProposal NEVER grants authorization")


@dataclass(frozen=True)
class VerificationCertificate:
    certificate_id: str
    task_id: str
    verified: bool
    evidence_level: str
    evidence_refs: List[str]
    is_authorization_grant: bool = False


class AgenticToolRouter:
    """Plane 12 governed tool selector checking trust, side effects, permissions & recovery path."""

    def select_tool(
        self,
        *,
        proposal_id: str,
        candidates: List[ToolCandidate],
        max_side_effect_risk: float = 0.4,
        min_trust: float = 0.6,
    ) -> Dict[str, Any]:
        rejected: Dict[str, str] = {}
        eligible: List[ToolCandidate] = []
        for c in candidates:
            if not c.authorized:
                rejected[c.tool_id] = "not_authorized"
            elif c.trust < min_trust:
                rejected[c.tool_id] = "trust_below_threshold"
            elif c.side_effect_risk > max_side_effect_risk:
                rejected[c.tool_id] = "side_effect_risk_too_high"
            elif c.side_effect_risk > 0.1 and not c.recovery_path.strip():
                rejected[c.tool_id] = "missing_recovery_path"
            else:
                eligible.append(c)

        if not eligible:
            return {"selected_proposal": None, "rejected": rejected}

        best = max(
            eligible,
            key=lambda c: (c.relevance * c.expected_value * (1.0 - c.failure_probability) - 0.25 * c.cost - 0.35 * c.side_effect_risk),
        )
        prop = ActionProposal(
            proposal_id=proposal_id,
            tool_id=best.tool_id,
            rationale="highest_risk_adjusted_tool_utility",
            expected_value=best.expected_value,
            side_effect_risk=best.side_effect_risk,
            recovery_path=best.recovery_path,
            requires_authorization=True,
            is_authorization_grant=False,
        )
        return {"selected_proposal": asdict(prop), "rejected": rejected}


@dataclass
class RCISAFGoalNode:
    goal_id: str
    level: str  # mission | objective | strategy | subgoal | task | action
    origin: str  # user_authorized | derived_from_authorized | learned_candidate
    description: str
    success_condition: str
    parent_goal_id: Optional[str] = None
    priority: int = 1
    resource_budget: float = 1.0
    deadline_step: int = 100
    authorized: bool = False
    status: str = "active"  # active | revised | abandoned | completed
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.level not in RCISAF_GOAL_LEVELS:
            raise ValueError(f"Unsupported goal level: {self.level}")
        if self.is_authorization_grant:
            raise ValueError("GoalNode NEVER grants execution permission")


class GoalMotivationEngine:
    """6-tier hierarchy (MISSION->OBJECTIVE->STRATEGY->SUBGOAL->TASK->ACTION) with origin & budget governance."""

    def __init__(self) -> None:
        self.nodes: Dict[str, RCISAFGoalNode] = {}

    def register_goal(self, node: RCISAFGoalNode) -> Tuple[bool, str]:
        # Rule: Learning/agents cannot invent unrestricted root missions or un-parented objectives
        if node.origin == "learned_candidate" and not node.parent_goal_id:
            return False, "learned_goal_cannot_originate_root_mission"
        if node.level in ("mission", "objective") and node.origin != "user_authorized" and not node.parent_goal_id:
            return False, "root_mission_or_objective_must_be_user_authorized"
        if node.parent_goal_id is not None:
            parent = self.nodes.get(node.parent_goal_id)
            if parent is None:
                return False, f"unknown_parent_goal:{node.parent_goal_id}"
            if RCISAF_LEVEL_INDEX[node.level] <= RCISAF_LEVEL_INDEX[parent.level]:
                return False, f"invalid_hierarchy_order:{parent.level}->{node.level}"
            if node.resource_budget > parent.resource_budget + 1e-9:
                return False, "child_goal_cannot_expand_parent_budget"
        self.nodes[node.goal_id] = node
        return True, "goal_registered"

    def prioritize(self, *, total_budget: float) -> Dict[str, Any]:
        ranked = sorted(
            self.nodes.values(),
            key=lambda g: (-g.priority, g.deadline_step, RCISAF_LEVEL_INDEX[g.level], g.goal_id),
        )
        admitted: List[str] = []
        deferred: List[str] = []
        spent = 0.0
        for g in ranked:
            if g.status in ("abandoned", "completed"):
                continue
            # Check budget only on leaf actionable items (task/action/subgoal) so parent summary isn't double-counted
            if g.level in ("task", "action"):
                if spent + g.resource_budget <= total_budget:
                    spent += g.resource_budget
                    admitted.append(g.goal_id)
                else:
                    deferred.append(g.goal_id)
            else:
                admitted.append(g.goal_id)
        return {
            "admitted_goal_ids": admitted,
            "deferred_for_budget": deferred,
            "allocated_budget": round(spent, 6),
            "remaining_budget": round(max(0.0, total_budget - spent), 6),
        }

    def revise_goal(self, goal_id: str, *, new_description: str, new_priority: Optional[int] = None) -> Tuple[bool, str]:
        g = self.nodes.get(goal_id)
        if g is None:
            return False, "unknown_goal_id"
        if g.status == "abandoned":
            return False, "cannot_revise_abandoned_goal"
        g.description = new_description
        if new_priority is not None:
            g.priority = int(new_priority)
        g.status = "revised"
        return True, "goal_revised"

    def abandon_goal(self, goal_id: str, *, reason: str = "superseded") -> Tuple[bool, str]:
        g = self.nodes.get(goal_id)
        if g is None:
            return False, "unknown_goal_id"
        g.status = "abandoned"
        g.success_condition = f"abandoned:{reason}"
        return True, "goal_abandoned"


class ResourceBudgetManager:
    """Workload-aware resource allocator across tokens, CPU time, memory, tools, and experiment units."""

    def __init__(
        self,
        *,
        max_tokens: int = 50000,
        max_cpu_ms: float = 5000.0,
        max_memory_mb: float = 512.0,
        max_tool_calls: int = 20,
        max_experiment_units: float = 10.0,
    ) -> None:
        self.limits: Dict[str, float] = {
            "tokens": float(max_tokens),
            "cpu_ms": float(max_cpu_ms),
            "memory_mb": float(max_memory_mb),
            "tool_calls": float(max_tool_calls),
            "experiment_units": float(max_experiment_units),
        }
        self.used: Dict[str, float] = {k: 0.0 for k in self.limits}

    def allocate(self, request: Dict[str, float]) -> Tuple[bool, str]:
        for k, amount in request.items():
            if k not in self.limits:
                return False, f"unknown_resource_dimension:{k}"
            if self.used[k] + float(amount) > self.limits[k]:
                return False, f"resource_budget_exceeded:{k}"
        for k, amount in request.items():
            self.used[k] += float(amount)
        return True, "allocated"

    def utilization(self) -> Dict[str, float]:
        return {k: round(self.used[k] / max(1e-9, self.limits[k]), 6) for k in self.limits}
