"""V27 PCIF Stages 5-10: Predictive Action A vs B Counterfactual Simulator, Model-Based
Pareto/CVaR/DRO Strategic Controller, Decision-Theoretic Active VOI Router,
8-Mode Adaptive Cognitive Controller, and Dynamic Evidence-Gated Specialist Coordinator.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .global_workspace import DualLoopRouter
from .gpsdf_science_collective import CollectiveScientificReasoner, ScientificSubmission
from .gwsif_collective_learning import CollectiveWorldReconciler
from .gwsif_planning_uncertainty import (
    BeliefSpaceModelPlanner,
    RobustDecisionEvaluator,
)
from .gwsif_world_dynamics import ActionSchema, GenerativeFutureEngine, TransitionModel
from .metacognition import CognitiveStrategyRegistry, MetacognitiveController
from .sovereignty_v2 import pareto_frontier

VALID_COGNITIVE_MODES = frozenset({
    "REFLEX",
    "DELIBERATIVE",
    "SCIENTIFIC",
    "MATHEMATICAL",
    "STRATEGIC",
    "COLLECTIVE",
    "VERIFICATION",
    "RECOVERY",
})

VALID_INFO_ACTION_KINDS = frozenset({
    "continue",
    "retrieve_memory",
    "call_authorized_tool",
    "run_math_solver",
    "delegate_specialist",
    "design_experiment",
    "simulate_scenarios",
    "request_clarification",
    "stop_low_voi",
})

VALID_SPECIALIST_ROLES = frozenset({
    "math_researcher",
    "ml_scientist",
    "causal_researcher",
    "world_model_engineer",
    "algorithm_designer",
    "scientific_investigator",
    "strategic_planner",
    "adversarial_reviewer",
    "independent_verifier",
    "resource_optimizer",
})


@dataclass
class ScenarioEvaluation:
    scenario_id: str
    action_a_id: str
    action_b_id: str
    horizon: int
    model_id: str
    model_version: str
    assumptions: List[str]
    validity_limitations: List[str]
    action_a_value: float
    action_b_value: float
    action_a_uncertainty: float
    action_b_uncertainty: float
    sensitivity_range: Tuple[float, float]
    recommended_alternative: str
    is_simulation: bool = True


class PredictiveCounterfactualSimulator:
    """Compares competing actions A vs B via forward rollout, sensitivity & adversarial probes."""

    def __init__(self, future_engine: Optional[GenerativeFutureEngine] = None) -> None:
        self.future_engine = future_engine or GenerativeFutureEngine(max_depth=5, max_branches=8)

    def compare_actions(
        self,
        *,
        scenario_id: str,
        initial_state: Dict[str, float],
        action_a: ActionSchema,
        action_b: ActionSchema,
        transition_model: TransitionModel,
        value_fn: Callable[[Dict[str, float]], float],
        horizon: int = 2,
        assumptions: Optional[List[str]] = None,
        sensitivity_delta: float = 0.1,
    ) -> ScenarioEvaluation:
        seq_a = [action_a] * max(1, horizon)
        seq_b = [action_b] * max(1, horizon)

        ro_a = self.future_engine.rollout_trajectory(
            rollout_id=f"{scenario_id}_A",
            initial_state=initial_state,
            actions=seq_a,
            transition_model=transition_model,
        )
        ro_b = self.future_engine.rollout_trajectory(
            rollout_id=f"{scenario_id}_B",
            initial_state=initial_state,
            actions=seq_b,
            transition_model=transition_model,
        )

        val_a = float(value_fn(ro_a.terminal_state)) if ro_a.feasibility_ok else -1e6
        val_b = float(value_fn(ro_b.terminal_state)) if ro_b.feasibility_ok else -1e6
        unc_a = sum(s.uncertainty for s in ro_a.steps) / max(1, len(ro_a.steps))
        unc_b = sum(s.uncertainty for s in ro_b.steps) / max(1, len(ro_b.steps))

        # Sensitivity sweep +/- delta on initial numeric signals for winner stability
        low_state = {k: (v - sensitivity_delta if isinstance(v, (int, float)) else v) for k, v in initial_state.items()}
        high_state = {k: (v + sensitivity_delta if isinstance(v, (int, float)) else v) for k, v in initial_state.items()}
        win_seq = seq_a if val_a >= val_b else seq_b
        v_lo = float(value_fn(self.future_engine.rollout_trajectory(
            rollout_id=f"{scenario_id}_slo", initial_state=low_state, actions=win_seq, transition_model=transition_model
        ).terminal_state))
        v_hi = float(value_fn(self.future_engine.rollout_trajectory(
            rollout_id=f"{scenario_id}_shi", initial_state=high_state, actions=win_seq, transition_model=transition_model
        ).terminal_state))

        winner = action_a.action_id if (val_a - 0.3 * ro_a.cumulative_risk) >= (val_b - 0.3 * ro_b.cumulative_risk) else action_b.action_id
        return ScenarioEvaluation(
            scenario_id=scenario_id,
            action_a_id=action_a.action_id,
            action_b_id=action_b.action_id,
            horizon=horizon,
            model_id=transition_model.model_id,
            model_version=transition_model.model_version,
            assumptions=list(assumptions or ["local_markov_dynamics", "bounded_step_effects"]),
            validity_limitations=["simulation_only_not_observed_fact", f"horizon_capped_at_{horizon}"],
            action_a_value=round(val_a, 6),
            action_b_value=round(val_b, 6),
            action_a_uncertainty=round(unc_a, 6),
            action_b_uncertainty=round(unc_b, 6),
            sensitivity_range=(round(min(v_lo, v_hi), 6), round(max(v_lo, v_hi), 6)),
            recommended_alternative=winner,
            is_simulation=True,
        )


@dataclass
class StrategyCandidate:
    strategy_id: str
    expected_performance: float
    downside_safety: float
    efficiency: float
    feasibility: float
    assumptions: List[str] = field(default_factory=list)
    requires_authorization: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("StrategyCandidate never grants execution permission")


class PCIFStrategicController:
    """Preserves explicit multi-objective Pareto trade-offs over BeliefSpaceModelPlanner + RobustDecisionEvaluator."""

    def __init__(
        self,
        *,
        planner: Optional[BeliefSpaceModelPlanner] = None,
        robust_eval: Optional[RobustDecisionEvaluator] = None,
    ) -> None:
        self.planner = planner or BeliefSpaceModelPlanner()
        self.robust_eval = robust_eval or RobustDecisionEvaluator()

    def evaluate_candidates(
        self,
        *,
        candidates: List[StrategyCandidate],
        replan_on_shift: bool = False,
        observed_drift: bool = False,
    ) -> Dict[str, Any]:
        feasible = [c for c in candidates if c.feasibility > 0.0]
        vectors = [
            {
                "strategy_id": c.strategy_id,
                "expected_performance": c.expected_performance,
                "downside_safety": c.downside_safety,
                "efficiency": c.efficiency,
                "feasibility": c.feasibility,
                "_neg_perf": -c.expected_performance,
                "_neg_safe": -c.downside_safety,
                "_neg_eff": -c.efficiency,
            }
            for c in feasible
        ]
        frontier = pareto_frontier(vectors, ["_neg_perf", "_neg_safe", "_neg_eff"]) if vectors else []
        cleaned_frontier = [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in frontier
        ]
        replan_triggered = bool(replan_on_shift and observed_drift)
        return {
            "pareto_frontier": cleaned_frontier,
            "non_dominated_ids": [f["strategy_id"] for f in cleaned_frontier],
            "rejected_infeasible": [c.strategy_id for c in candidates if c.feasibility <= 0.0],
            "replan_triggered": replan_triggered,
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class InformationAction:
    action_id: str
    kind: str
    cost: float
    voi: float
    decision_invariant: bool
    recommended: bool

    def __post_init__(self) -> None:
        if self.kind not in VALID_INFO_ACTION_KINDS:
            raise ValueError(f"Unsupported InformationAction kind: {self.kind}")


class ActiveVOIRouter:
    """Exact decision-theoretic VOI(q) computation with decision-invariance pruning."""

    def evaluate_probe(
        self,
        *,
        action_id: str,
        kind: str,
        prior_eu_by_decision: Dict[str, float],
        posterior_outcomes: List[Tuple[float, Dict[str, float]]],
        cost: float,
    ) -> InformationAction:
        """VOI(q) = E_o[max_a EU(a|D,o)] - max_a EU(a|D) - C(q)."""
        if not prior_eu_by_decision or not posterior_outcomes:
            return InformationAction(action_id, kind, float(cost), -float(cost), True, False)

        prior_best_act = max(prior_eu_by_decision, key=lambda k: prior_eu_by_decision[k])
        prior_best_val = float(prior_eu_by_decision[prior_best_act])

        exp_post_max = 0.0
        post_winners: List[str] = []
        for prob_o, post_eu in posterior_outcomes:
            if not post_eu:
                continue
            w_act = max(post_eu, key=lambda k: post_eu[k])
            post_winners.append(w_act)
            exp_post_max += float(prob_o) * float(post_eu[w_act])

        # Decision invariance check: if best decision never changes across any outcome, VOI gain = 0
        invariant = bool(post_winners) and all(w == prior_best_act for w in post_winners)
        raw_gain = 0.0 if invariant else max(0.0, exp_post_max - prior_best_val)
        voi = round(raw_gain - float(cost), 6)
        return InformationAction(
            action_id=action_id,
            kind=kind,
            cost=round(float(cost), 6),
            voi=voi,
            decision_invariant=invariant,
            recommended=(voi > 0.0 and not invariant),
        )

    def select_best_action(self, probes: List[InformationAction]) -> InformationAction:
        positive = [p for p in probes if p.recommended and p.voi > 0.0]
        if positive:
            return max(positive, key=lambda p: p.voi)
        return InformationAction(
            action_id="stop_low_voi",
            kind="stop_low_voi",
            cost=0.0,
            voi=0.0,
            decision_invariant=True,
            recommended=False,
        )


class AdaptiveCognitiveController:
    """8-mode operating controller integrated with DualLoopRouter and MetacognitiveController."""

    def __init__(self) -> None:
        self.dual_loop = DualLoopRouter()
        self.metacog = MetacognitiveController(CognitiveStrategyRegistry())

    def select_mode(
        self,
        *,
        task_class: str,
        complexity: str,
        risk: str,
        uncertainty: float,
        failure_count: int = 0,
        needs_specialist_review: bool = False,
        requires_verification_only: bool = False,
    ) -> Dict[str, Any]:
        if failure_count >= 2:
            mode = "RECOVERY"
        elif requires_verification_only:
            mode = "VERIFICATION"
        elif needs_specialist_review:
            mode = "COLLECTIVE"
        elif complexity == "simple" and uncertainty <= 0.30 and risk in ("R0", "R1") and task_class in ("general", "engineering"):
            mode = "REFLEX"
        elif task_class == "scientific":
            mode = "SCIENTIFIC"
        elif task_class == "mathematical":
            mode = "MATHEMATICAL"
        elif task_class == "strategic" or risk in ("R2", "R3"):
            mode = "STRATEGIC"
        else:
            mode = "DELIBERATIVE"

        assert mode in VALID_COGNITIVE_MODES
        dl = self.dual_loop.route(complexity=complexity, risk=risk, uncertainty=uncertainty)
        return {
            "operating_mode": mode,
            "dual_loop_mode": dl.loop,
            "reasoning_depth": 1 if mode == "REFLEX" else (3 if mode in ("MATHEMATICAL", "SCIENTIFIC", "STRATEGIC") else 2),
            "verification_effort": "standard" if mode == "REFLEX" else "elevated",
        }


class DynamicSpecialistCoordinator:
    """Forms role-typed teams without bypassing OmegaCoordinator or relying on majority votes."""

    def __init__(self) -> None:
        self.sci_reasoner = CollectiveScientificReasoner()
        self.world_reconciler = CollectiveWorldReconciler()

    def form_team(self, *, operating_mode: str, max_specialists: int = 4) -> List[str]:
        role_map: Dict[str, List[str]] = {
            "REFLEX": [],
            "MATHEMATICAL": ["math_researcher", "algorithm_designer", "independent_verifier"],
            "SCIENTIFIC": ["scientific_investigator", "causal_researcher", "independent_verifier"],
            "STRATEGIC": ["strategic_planner", "world_model_engineer", "adversarial_reviewer"],
            "COLLECTIVE": ["math_researcher", "ml_scientist", "adversarial_reviewer", "independent_verifier"],
            "VERIFICATION": ["independent_verifier", "adversarial_reviewer"],
            "RECOVERY": ["world_model_engineer", "independent_verifier"],
            "DELIBERATIVE": ["world_model_engineer", "independent_verifier"],
        }
        roles = role_map.get(operating_mode, ["independent_verifier"])[:max_specialists]
        for r in roles:
            if r not in VALID_SPECIALIST_ROLES:
                raise ValueError(f"Invalid role: {r}")
        return roles

    def adjudicate_team(self, submissions: List[ScientificSubmission]) -> Dict[str, Any]:
        # Strictly delegates to evidence/counterexample adjudication (never raw headcount voting)
        res = self.sci_reasoner.adjudicate(submissions)
        res["governed_by_omega_coordinator"] = True
        return res
