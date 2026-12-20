"""V20 Stage 1: Global Cognitive Workspace (GCW), Cognitive State Estimator, Adaptive Attention & Dual-Loop Routing."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

from .ami import SolverRegistry
from .contracts import TaskLifecycleState
from .csf_epistemic import CognitiveStateFabric, EvidenceDependencyGraph
from .csr_models import BeliefRecord, CognitionMode, CognitiveWorkspace


# --- 5.1 Global Cognitive Workspace (GCW) ---

@dataclass(frozen=True)
class GCWSnapshot:
    """Read-consistent, typed, versioned projection over authoritative Omega state holders."""

    task_id: str
    lifecycle_phase: str
    risk: str
    fabric_version: int
    goals: Dict[str, Any]
    beliefs: Dict[str, Any]
    evidence_summary: Dict[str, Any]
    hypotheses: List[str]
    contradictions: List[Dict[str, Any]]
    unknowns: List[str]
    world_state: Dict[str, Any]
    strategy: Dict[str, Any]
    plan: Dict[str, Any]
    execution: Dict[str, Any]
    verification: Dict[str, Any]
    resource_budget: int
    provenance_sources: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class GlobalCognitiveWorkspace:
    """Authoritative read-consistent projection over TaskLifecycleState, CognitiveWorkspace & CognitiveStateFabric."""

    def project(
        self,
        *,
        task_state: Optional[TaskLifecycleState],
        fabric: Optional[CognitiveStateFabric],
        workspace: Optional[CognitiveWorkspace] = None,
        evidence_graph: Optional[EvidenceDependencyGraph] = None,
        expected_version: Optional[int] = None,
        resource_budget: int = 800,
    ) -> Tuple[bool, Any]:
        if task_state is None or fabric is None:
            return False, "missing_authoritative_state_source"
        if task_state.task_id != fabric.task_id:
            return False, f"task_isolation_mismatch:{task_state.task_id}!={fabric.task_id}"
        if workspace is not None and workspace.task_id != task_state.task_id:
            return False, f"workspace_task_mismatch:{workspace.task_id}!={task_state.task_id}"
        if expected_version is not None and fabric.version != expected_version:
            return False, f"stale_revision:expected={expected_version},actual={fabric.version}"

        contradictions = list(evidence_graph.contradictions) if evidence_graph else []
        hypotheses: List[str] = []
        unknowns: List[str] = []
        if workspace is not None:
            for b in workspace.belief_records:
                if b.get("belief_class") == "hypothesis":
                    hypotheses.append(str(b.get("statement", b.get("belief_id", ""))))
                elif b.get("belief_class") == "unknown":
                    unknowns.append(str(b.get("statement", b.get("belief_id", ""))))
            if isinstance(workspace.problem_model, dict):
                unknowns.extend(str(u) for u in workspace.problem_model.get("unresolved_uncertainties", []))

        snap = GCWSnapshot(
            task_id=task_state.task_id,
            lifecycle_phase=task_state.phase.value,
            risk=task_state.risk,
            fabric_version=fabric.version,
            goals={"objective": task_state.objective, **dict(fabric.state.get("intent", {}))},
            beliefs=dict(fabric.state.get("beliefs", {})),
            evidence_summary={
                "edge_count": len(evidence_graph.edges) if evidence_graph else 0,
                "contradiction_count": len(contradictions),
            },
            hypotheses=hypotheses,
            contradictions=contradictions,
            unknowns=unknowns,
            world_state=dict(fabric.state.get("world", {})),
            strategy=dict(fabric.state.get("strategy", {})),
            plan=dict(fabric.state.get("plan", {})),
            execution=dict(fabric.state.get("execution", {})),
            verification=dict(fabric.state.get("verification", {})),
            resource_budget=resource_budget,
            provenance_sources=("TaskLifecycleState", "CognitiveStateFabric", "CognitiveWorkspace"),
        )
        return True, snap


# --- 5.2 Cognitive State Estimator ---

@dataclass(frozen=True)
class StateEstimate:
    claim_id: str
    posterior_probability: Optional[float]
    entropy_bits: Optional[float]
    independent_support: int
    unresolved_contradictions: int
    stale_belief_count: int
    epistemic_status: str  # supported | contested | stale | insufficient_evidence
    uncertainty_note: str


class CognitiveStateEstimator:
    """Estimates belief states using independent root-source counting, Bayes posterior & entropy."""

    def __init__(self) -> None:
        self._solver = SolverRegistry()

    def estimate_claim(
        self,
        claim_id: str,
        evidence_graph: EvidenceDependencyGraph,
        beliefs: Optional[List[BeliefRecord]] = None,
        prior: Optional[float] = None,
        likelihood_pos: Optional[float] = None,
        false_pos: Optional[float] = None,
    ) -> StateEstimate:
        indep = evidence_graph.independent_support_count(claim_id)
        unresolved = sum(
            1
            for c in evidence_graph.contradictions
            if not c.get("resolved", False) and claim_id in (c.get("claim_a"), c.get("claim_b"))
        )
        stale_count = sum(1 for b in (beliefs or []) if getattr(b, "stale", False))

        if indep == 0 and prior is None:
            return StateEstimate(
                claim_id=claim_id,
                posterior_probability=None,
                entropy_bits=None,
                independent_support=0,
                unresolved_contradictions=unresolved,
                stale_belief_count=stale_count,
                epistemic_status="insufficient_evidence",
                uncertainty_note="no_independent_evidence_or_prior",
            )

        post: Optional[float] = None
        ent: Optional[float] = None
        if prior is not None and likelihood_pos is not None and false_pos is not None:
            bayes_res = self._solver.solve_bayes_posterior(prior, likelihood_pos, false_pos)
            if bayes_res.get("valid"):
                post = float(bayes_res["posterior"])
                ent_res = self._solver.solve_shannon_entropy([post, 1.0 - post])
                if ent_res.get("valid"):
                    ent = float(ent_res["entropy_bits"])

        if unresolved > 0:
            status = "contested"
        elif stale_count > 0:
            status = "stale"
        elif indep > 0:
            status = "supported"
        else:
            status = "insufficient_evidence"

        return StateEstimate(
            claim_id=claim_id,
            posterior_probability=post,
            entropy_bits=ent,
            independent_support=indep,
            unresolved_contradictions=unresolved,
            stale_belief_count=stale_count,
            epistemic_status=status,
            uncertainty_note="correlated_evidence_deduplicated_via_root_sources",
        )


# --- 5.3 Adaptive Attention Controller ---

@dataclass(frozen=True)
class AttentionCandidate:
    action_id: str
    expected_quality_gain: float  # normalized [0, 1]
    resource_cost: float          # normalized [0, 1]
    residual_risk: float          # normalized [0, 1]
    time_cost: float              # normalized [0, 1]
    budget_units: int
    authorized: bool = True
    preserves_verification_floor: bool = True


class AdaptiveAttentionController:
    """Selects cognitive actions maximizing U(a) = E[dQ] - lam*C - mu*R - nu*T under hard constraints."""

    def __init__(self, lam: float = 0.25, mu: float = 0.35, nu: float = 0.15, min_utility: float = 0.05) -> None:
        self.lam = lam
        self.mu = mu
        self.nu = nu
        self.min_utility = min_utility

    def utility(self, cand: AttentionCandidate) -> float:
        return round(
            cand.expected_quality_gain
            - (self.lam * cand.resource_cost)
            - (self.mu * cand.residual_risk)
            - (self.nu * cand.time_cost),
            6,
        )

    def select_next(
        self,
        candidates: List[AttentionCandidate],
        budget_remaining: int,
        risk_limit: float = 0.7,
    ) -> Dict[str, Any]:
        eligible = [
            c
            for c in candidates
            if c.authorized
            and c.preserves_verification_floor
            and c.budget_units <= budget_remaining
            and c.residual_risk <= risk_limit
        ]
        if not eligible:
            return {"action": "STOP_CONSERVATIVE_FALLBACK", "reason": "no_eligible_budget_or_policy_valid_action"}

        scored = [(self.utility(c), c) for c in eligible]
        best_u, best_c = max(scored, key=lambda item: item[0])
        if best_u < self.min_utility:
            return {"action": "STOP_DIMINISHING_RETURNS", "best_utility": best_u, "reason": "below_min_utility_threshold"}
        return {"action": best_c.action_id, "utility": best_u, "budget_units": best_c.budget_units}


# --- 5.4 Dual-Loop Cognitive Architecture ---

@dataclass(frozen=True)
class DualLoopDecision:
    loop: str  # REFLEX | DELIBERATIVE
    cognition_mode: CognitionMode
    requires_identical_governance: bool
    reasons: List[str]


class DualLoopRouter:
    """Routes tasks between REFLEX and DELIBERATIVE loops while preserving identical governance."""

    def route(
        self,
        *,
        complexity: str,
        risk: str,
        uncertainty: float = 0.2,
        novelty: float = 0.1,
        reversible: bool = True,
        conflicting_evidence: bool = False,
    ) -> DualLoopDecision:
        reasons: List[str] = []
        if risk in ("R2", "R3"):
            reasons.append(f"risk:{risk}")
        if not reversible:
            reasons.append("irreversible")
        if conflicting_evidence:
            reasons.append("conflicting_evidence")
        if uncertainty >= 0.4:
            reasons.append(f"uncertainty:{uncertainty}")
        if novelty >= 0.5:
            reasons.append(f"novelty:{novelty}")
        if complexity == "complex":
            reasons.append("complexity:complex")

        mode = CognitionMode.CRITICAL if risk in ("R2", "R3") else (
            CognitionMode.STRATEGIC if (complexity == "complex" or uncertainty >= 0.6) else (
                CognitionMode.ANALYTICAL if (reasons or complexity == "moderate") else CognitionMode.REFLEX
            )
        )
        loop = "DELIBERATIVE" if (reasons or mode != CognitionMode.REFLEX) else "REFLEX"
        return DualLoopDecision(
            loop=loop,
            cognition_mode=mode,
            requires_identical_governance=True,
            reasons=reasons or ["low_risk_familiar_reversible"],
        )


# --- 5.5 Foundational Invariant Catalog (Stage 1) ---

FOUNDATIONAL_INVARIANTS: Tuple[Dict[str, str], ...] = (
    {"id": "INV-AUTH-01", "category": "authorization", "property": "G(Execute -> Authorized)", "enforcer": "ExecutionBroker"},
    {"id": "INV-STATE-01", "category": "state_consistency", "property": "G(StateChanged -> ValidTransition)", "enforcer": "OmegaCoordinator"},
    {"id": "INV-EVID-01", "category": "evidence", "property": "G(ClaimedAsVerified -> HasVerificationEvidence)", "enforcer": "EvidenceLedger"},
    {"id": "INV-AUTHZ-SCOPE-01", "category": "capability_boundary", "property": "G(SubsystemAction -> WithinGrantedAuthority)", "enforcer": "AuthorizationGrant"},
)
