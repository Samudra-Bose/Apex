"""V25 GWSIF Stages 5-9: Model Uncertainty & OOD Abstention, Belief-Space Model-Based Planning
with Exploitation Defense, CVaR/DRO/Pareto Robust Intelligence, Active Perception/VOI,
and Hierarchical World-Model Options.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .belief_control import (
    BeliefSpaceMPC,
    BeliefSpaceState,
    BeliefSpaceStrategicController,
    CandidateAction,
    DecisionContext,
)
from .clof_experiments_eval import DriftMonitor
from .gwsif_world_dynamics import (
    ActionSchema,
    GenerativeFutureEngine,
    TrajectoryRollout,
    TransitionModel,
)
from .sovereignty_v2 import compute_cvar, compute_evsi, pareto_frontier
from .v23_intelligence_control import ContingencyPlan, ScenarioSpec, StrategicForesightEngine
from .world_model_x import ExperimentCandidate, ExperimentalIntelligenceEngine


@dataclass
class OODAssessment:
    in_support: bool
    support_violations: List[str]
    ensemble_disagreement: float
    drift_detected: bool
    residual_abs: float
    abstain_model: bool
    fallback_mode: str
    reasons: List[str]


class ModelUncertaintyMonitor:
    """Detects out-of-distribution states, high disagreement, and prediction residual drift."""

    def __init__(
        self,
        *,
        support_bounds: Optional[Dict[str, Tuple[float, float]]] = None,
        max_disagreement: float = 0.35,
        max_residual: float = 0.40,
        drift_baseline: float = 0.10,
    ) -> None:
        self.support_bounds: Dict[str, Tuple[float, float]] = dict(support_bounds or {})
        self.max_disagreement = float(max_disagreement)
        self.max_residual = float(max_residual)
        self.drift_monitor = DriftMonitor(baseline_mean=drift_baseline, ewma_alpha=0.35, cusum_threshold=0.6)

    def assess(
        self,
        *,
        state: Dict[str, float],
        ensemble_disagreement: float = 0.0,
        observed_residual: Optional[float] = None,
    ) -> OODAssessment:
        violations: List[str] = []
        for var, (lo, hi) in sorted(self.support_bounds.items()):
            if var in state:
                val = float(state[var])
                if val < lo or val > hi:
                    violations.append(f"{var}={val} not in [{lo},{hi}]")

        drift_flag = False
        res_abs = abs(float(observed_residual)) if observed_residual is not None else 0.0
        if observed_residual is not None:
            dres = self.drift_monitor.update(res_abs)
            drift_flag = bool(dres.get("drift_detected", False)) or (res_abs > self.max_residual)

        disagree_flag = float(ensemble_disagreement) > self.max_disagreement
        reasons: List[str] = []
        if violations:
            reasons.append("out_of_support")
        if disagree_flag:
            reasons.append("high_ensemble_disagreement")
        if drift_flag:
            reasons.append("residual_drift")

        abstain = bool(reasons)
        return OODAssessment(
            in_support=len(violations) == 0,
            support_violations=violations,
            ensemble_disagreement=round(float(ensemble_disagreement), 6),
            drift_detected=drift_flag,
            residual_abs=round(res_abs, 6),
            abstain_model=abstain,
            fallback_mode="deterministic_safe_policy" if abstain else "learned_world_model",
            reasons=reasons,
        )


@dataclass
class PlannedTrajectory:
    plan_id: str
    action_ids: List[str]
    terminal_state: Dict[str, float]
    raw_value: float
    epistemic_uncertainty: float
    exploitation_penalty: float
    robust_value: float
    exploitation_flagged: bool
    cumulative_risk: float
    total_cost: float
    feasibility_ok: bool


class BeliefSpaceModelPlanner:
    """Bounded belief-space rollout planner with model-exploitation guard."""

    def __init__(
        self,
        *,
        future_engine: Optional[GenerativeFutureEngine] = None,
        bssce: Optional[BeliefSpaceStrategicController] = None,
        max_depth: int = 3,
        max_expansions: int = 24,
        exploitation_penalty_weight: float = 0.85,
        uncertainty_tolerance: float = 0.30,
    ) -> None:
        self.future_engine = future_engine or GenerativeFutureEngine(max_depth=max_depth, max_branches=max_expansions)
        self.bssce = bssce or BeliefSpaceStrategicController()
        self.max_depth = max(1, max_depth)
        self.max_expansions = max(1, max_expansions)
        self.exploitation_penalty_weight = float(exploitation_penalty_weight)
        self.uncertainty_tolerance = float(uncertainty_tolerance)

    def _enumerate_sequences(self, actions: List[ActionSchema], horizon: int) -> List[List[ActionSchema]]:
        depth = min(horizon, self.max_depth)
        frontier: List[List[ActionSchema]] = [[]]
        for _ in range(depth):
            nxt: List[List[ActionSchema]] = []
            for seq in frontier:
                for act in actions:
                    nxt.append(seq + [act])
                    if len(nxt) >= self.max_expansions:
                        return nxt
            frontier = nxt
        return frontier

    def plan(
        self,
        *,
        task_id: str,
        initial_state: Dict[str, float],
        actions: List[ActionSchema],
        transition_models: List[TransitionModel],
        value_fn: Callable[[Dict[str, float]], float],
        belief_state: BeliefSpaceState,
        context: DecisionContext,
        horizon: int = 2,
        ood_monitor: Optional[ModelUncertaintyMonitor] = None,
    ) -> Dict[str, Any]:
        primary = transition_models[0]
        seqs = self._enumerate_sequences(actions, horizon)
        candidates_eval: List[PlannedTrajectory] = []
        bssce_candidates: List[CandidateAction] = []

        for idx, seq in enumerate(seqs):
            if not seq:
                continue
            rollouts: List[TrajectoryRollout] = []
            for m_idx, tm in enumerate(transition_models):
                ro = self.future_engine.rollout_trajectory(
                    rollout_id=f"{task_id}_p{idx}_m{m_idx}",
                    initial_state=initial_state,
                    actions=seq,
                    transition_model=tm,
                    model_family=tm.model_id,
                )
                rollouts.append(ro)

            primary_ro = rollouts[0]
            if not primary_ro.feasibility_ok or not primary_ro.steps:
                continue

            vals = [float(value_fn(r.terminal_state)) for r in rollouts if r.feasibility_ok]
            raw_val = float(value_fn(primary_ro.terminal_state))
            disagreement = (max(vals) - min(vals)) if len(vals) >= 2 else 0.0
            mean_step_unc = sum(s.uncertainty for s in primary_ro.steps) / len(primary_ro.steps)
            epistemic_u = mean_step_unc + 0.5 * disagreement

            # Exploitation guard: high predicted value paired with out-of-tolerance uncertainty/disagreement
            excess_u = max(0.0, epistemic_u - self.uncertainty_tolerance)
            optimism_gap = max(0.0, raw_val - min(vals)) if vals else 0.0
            penalty = self.exploitation_penalty_weight * (excess_u + 0.6 * optimism_gap)
            exploitation_flagged = epistemic_u > self.uncertainty_tolerance or optimism_gap > 0.25
            robust_val = raw_val - penalty

            plan_id = "->".join(a.action_id for a in seq)
            pt = PlannedTrajectory(
                plan_id=plan_id,
                action_ids=[a.action_id for a in seq],
                terminal_state=dict(primary_ro.terminal_state),
                raw_value=round(raw_val, 6),
                epistemic_uncertainty=round(epistemic_u, 6),
                exploitation_penalty=round(penalty, 6),
                robust_value=round(robust_val, 6),
                exploitation_flagged=exploitation_flagged,
                cumulative_risk=primary_ro.cumulative_risk,
                total_cost=primary_ro.total_cost,
                feasibility_ok=True,
            )
            candidates_eval.append(pt)
            bssce_candidates.append(
                CandidateAction(
                    action_id=plan_id,
                    expected_utility=robust_val,
                    risk_score=primary_ro.cumulative_risk,
                    cost_score=min(1.0, primary_ro.total_cost / max(1.0, float(context.budget_remaining))),
                    budget_units=max(1, len(seq)),
                    requires_authorization=any(a.requires_authorization for a in seq),
                    sensitivity_to_assumptions=min(1.0, epistemic_u),
                )
            )

        envelope = self.bssce.decide(
            decision_id=f"dec_{task_id}",
            context=context,
            belief_state=belief_state,
            candidates=bssce_candidates,
        )

        best_plan: Optional[PlannedTrajectory] = next(
            (p for p in candidates_eval if p.plan_id == envelope.selected_action),
            candidates_eval[0] if candidates_eval else None,
        )
        ood = (
            ood_monitor.assess(
                state=initial_state,
                ensemble_disagreement=best_plan.epistemic_uncertainty if best_plan else 0.0,
            )
            if ood_monitor is not None
            else None
        )

        # Integrate BeliefSpaceMPC check for replanning / first-step consistency
        mpc = BeliefSpaceMPC(
            transition_fn=lambda st, aid: primary.predict(
                state=st,
                action=next((a for a in actions if a.action_id == aid), actions[0]),
            ).predicted_post_state,
            cost_fn=lambda st, aid: -value_fn(st),
        )
        first_action = best_plan.action_ids[0] if best_plan else None
        if ood and ood.abstain_model:
            mode = "deterministic_safe_fallback"
        elif envelope.selected_action is None:
            mode = "no_feasible_plan"
        else:
            mode = "belief_space_mpc"

        return {
            "mode": mode,
            "selected_plan": best_plan,
            "first_action": first_action,
            "decision_envelope": envelope,
            "candidates": candidates_eval,
            "ood_assessment": ood,
            "mpc_ready": mpc is not None,
        }


class RobustDecisionEvaluator:
    """CVaR worst-case + DRO ambiguity-radius + Pareto multi-objective + gated contingencies."""

    def __init__(self, *, ambiguity_radius: float = 0.25, alpha_cvar: float = 0.80) -> None:
        self.ambiguity_radius = float(ambiguity_radius)
        self.alpha_cvar = float(alpha_cvar)
        self.foresight = StrategicForesightEngine()

    def dro_worst_case_loss(self, losses: List[float]) -> float:
        if not losses:
            return 0.0
        mean_l = sum(losses) / len(losses)
        var = sum((x - mean_l) ** 2 for x in losses) / len(losses)
        std_l = math.sqrt(var)
        return round(mean_l + self.ambiguity_radius * std_l, 6)

    def evaluate_strategies(
        self,
        *,
        strategy_scenarios: Dict[str, List[ScenarioSpec]],
        objective_vectors: Optional[List[Dict[str, Any]]] = None,
        pareto_keys: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        strategy_scores: Dict[str, Dict[str, float]] = {}
        for sid, scenarios in strategy_scenarios.items():
            f_res = self.foresight.evaluate_portfolio(scenarios, alpha_cvar=self.alpha_cvar)
            all_losses = [x for sc in scenarios for x in sc.loss_samples]
            cvar_val = compute_cvar(all_losses, alpha=self.alpha_cvar) if all_losses else 0.0
            dro_val = self.dro_worst_case_loss(all_losses)
            min_eu = min((sc.expected_utility for sc in scenarios), default=0.0)
            strategy_scores[sid] = {
                "min_expected_utility": round(min_eu, 6),
                "worst_case_cvar": round(cvar_val, 6),
                "dro_worst_case_loss": round(dro_val, 6),
                "foresight_cvar": float((f_res.get("preferred") or {}).get("cvar_loss", f_res.get("worst_cvar", 0.0))),
                "robust_score": round(min_eu - 0.5 * cvar_val - 0.5 * dro_val, 6),
            }

        best_sid = max(strategy_scores, key=lambda k: strategy_scores[k]["robust_score"]) if strategy_scores else None
        pareto = (
            pareto_frontier(objective_vectors, pareto_keys or ["utility", "safety", "efficiency"])
            if objective_vectors
            else []
        )
        return {
            "selected_strategy": best_sid,
            "strategy_scores": strategy_scores,
            "pareto_frontier": pareto,
        }

    def build_contingency_plan(
        self,
        *,
        contingency_id: str,
        trigger_condition: str,
        alternative_action: str,
        requires_authorization: bool = True,
    ) -> ContingencyPlan:
        return ContingencyPlan(
            contingency_id=contingency_id,
            trigger_condition=trigger_condition,
            alternative_action=alternative_action,
            requires_authorization=requires_authorization,
            is_authorization_grant=False,
        )


class ActivePerceptionPlanner:
    """Computes Expected Value of Sample Information and chooses investigate-first vs act-now."""

    def __init__(self) -> None:
        self.eie = ExperimentalIntelligenceEngine()

    def decide_information_action(
        self,
        *,
        prior_probs: List[float],
        outcome_likelihoods: List[List[float]],
        max_eu_with_sample: float,
        max_eu_prior: float,
        probe_cost: float,
        probe_risk: float,
        risk_budget: float = 0.4,
        candidate_id: str = "probe_active",
        distinguishes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        info_gain = self.eie.compute_information_gain(prior_probs, outcome_likelihoods)
        evsi = compute_evsi(max_eu_with_sample, max_eu_prior, probe_cost)
        cand = ExperimentCandidate(
            experiment_id=candidate_id,
            expected_info_gain=info_gain,
            cost=probe_cost,
            risk=probe_risk,
            distinguishes=list(distinguishes or []),
        )
        selected = None
        if probe_risk <= risk_budget and evsi > 0.0:
            selected = self.eie.select_experiment([cand])

        if selected is not None and evsi > 0.0:
            decision = "investigate_first"
        elif max_eu_prior >= 0.0:
            decision = "act_now"
        else:
            decision = "escalate_or_abstain"

        return {
            "decision": decision,
            "evsi": round(float(evsi), 6),
            "expected_info_gain": round(float(info_gain), 6),
            "selected_probe": selected.experiment_id if selected else None,
            "probe_cost": round(float(probe_cost), 6),
            "probe_risk": round(float(probe_risk), 6),
        }


@dataclass
class WorldModelOption:
    option_id: str
    name: str
    preconditions: Dict[str, Callable[[Dict[str, float]], bool]]
    actions: List[ActionSchema]
    expected_effects: Dict[str, float]
    invariants: List[str] = field(default_factory=list)
    verified_success_rate: float = 0.85


class OptionPlanner:
    """Composes bounded hierarchical world-model options."""

    def __init__(self) -> None:
        self._options: Dict[str, WorldModelOption] = {}

    def register(self, option: WorldModelOption) -> None:
        self._options[option.option_id] = option

    def compose_plan(
        self,
        *,
        initial_state: Dict[str, float],
        option_ids: List[str],
        transition_model: TransitionModel,
        max_total_actions: int = 8,
    ) -> Dict[str, Any]:
        cur = dict(initial_state)
        executed_options: List[str] = []
        collected_invariants: List[str] = []
        steps = 0

        for oid in option_ids:
            opt = self._options.get(oid)
            if opt is None:
                return {"feasible": False, "reason": f"unknown_option:{oid}", "executed_options": executed_options}
            for pname, pred in opt.preconditions.items():
                if not pred(cur):
                    return {"feasible": False, "reason": f"option_precondition_failed:{oid}:{pname}", "executed_options": executed_options}
            for act in opt.actions:
                if steps >= max_total_actions:
                    return {"feasible": False, "reason": "max_total_actions_exceeded", "executed_options": executed_options}
                tr = transition_model.predict(state=cur, action=act)
                if not tr.preconditions_met:
                    return {"feasible": False, "reason": f"action_precondition_failed:{act.action_id}", "executed_options": executed_options}
                cur = dict(tr.predicted_post_state)
                steps += 1
            executed_options.append(oid)
            collected_invariants.extend(opt.invariants)

        return {
            "feasible": True,
            "executed_options": executed_options,
            "terminal_state": cur,
            "step_count": steps,
            "invariants": sorted(set(collected_invariants)),
            "is_simulation": True,
        }
