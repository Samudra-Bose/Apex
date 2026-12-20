"""GA-05, GA-06, GA-07: Robust Strategic Intelligence (ASI-X), Predictive Control (PCI), and ACIM."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .world_model_x import DynamicWorldModel


# --- GA-05: ASI-X∞ (Distributionally Robust, Real-Options, Adversarial Minimax, Foresight) ---

def distributionally_robust_select(
    ambiguity_losses: Dict[str, List[float]],
) -> Tuple[str, float]:
    """min_a sup_{P in P} E_P[L(a, xi)] over discrete candidate distributions' expected losses."""
    if not ambiguity_losses:
        raise ValueError("empty_ambiguity_losses")
    best_action = ""
    best_worst_loss = float("inf")
    for action, dist_losses in ambiguity_losses.items():
        if not dist_losses:
            continue
        worst_case = max(dist_losses)
        if worst_case < best_worst_loss:
            best_worst_loss = worst_case
            best_action = action
    if not best_action:
        raise ValueError("no_valid_actions")
    return best_action, round(best_worst_loss, 6)


def real_options_value(
    immediate_commit_ev: float,
    staged_wait_ev: float,
    option_cost: float,
) -> Dict[str, Any]:
    net_option_ev = round(staged_wait_ev - option_cost, 6)
    prefer_staged = net_option_ev > immediate_commit_ev
    return {
        "prefer_staged_option": prefer_staged,
        "option_premium": round(net_option_ev - immediate_commit_ev, 6),
        "recommended_ev": max(immediate_commit_ev, net_option_ev),
    }


def adversarial_minimax(payoff_matrix: Dict[str, List[float]]) -> Tuple[str, float]:
    """argmax_pi min_{pi_{-i}} E[U(pi, pi_{-i})] for genuinely competitive scenarios."""
    if not payoff_matrix:
        raise ValueError("empty_payoff_matrix")
    best_pi = ""
    best_floor = float("-inf")
    for pi, opp_payoffs in payoff_matrix.items():
        if not opp_payoffs:
            continue
        floor_val = min(opp_payoffs)
        if floor_val > best_floor:
            best_floor = floor_val
            best_pi = pi
    return best_pi, round(best_floor, 6)


@dataclass(frozen=True)
class StrategicForesightPolicy:
    action_id: str
    expected_future: str
    optimistic_future: str
    pessimistic_future: str
    adversarial_future: str
    model_failure_future: str
    reversible: bool
    reconsideration_conditions: List[str] = field(default_factory=list)


# --- GA-06: Predictive Control Intelligence (PCI) ---

def select_planner(
    partially_observable: bool = False,
    has_dynamic_model: bool = False,
    high_model_uncertainty: bool = False,
    decomposable: bool = False,
) -> str:
    """Choose the simplest sufficient planner rather than forcing maximum complexity."""
    if high_model_uncertainty:
        return "robust_planner"
    if has_dynamic_model:
        return "mpc"
    if partially_observable:
        return "pomdp_belief"
    if decomposable:
        return "hierarchical"
    return "deterministic_dag"


class MPCController:
    """Receding-horizon Model Predictive Control over DynamicWorldModel."""

    def __init__(
        self,
        world_model: DynamicWorldModel,
        stage_cost_fn: Callable[[Dict[str, float], Dict[str, float]], float],
        terminal_cost_fn: Callable[[Dict[str, float]], float],
    ) -> None:
        self.world_model = world_model
        self.stage_cost_fn = stage_cost_fn
        self.terminal_cost_fn = terminal_cost_fn

    def select_first_control(
        self,
        current_state: Dict[str, float],
        candidate_sequences: List[List[Dict[str, float]]],
    ) -> Tuple[Dict[str, float], float]:
        if not candidate_sequences:
            raise ValueError("no_candidate_control_sequences")
        best_seq: Optional[List[Dict[str, float]]] = None
        best_cost = float("inf")
        for seq in candidate_sequences:
            traj = self.world_model.rollout(current_state, seq)
            total = sum(self.stage_cost_fn(traj[k], seq[k]) for k in range(len(seq)))
            total += self.terminal_cost_fn(traj[-1])
            if total < best_cost:
                best_cost = total
                best_seq = seq
        assert best_seq is not None
        return dict(best_seq[0]), round(best_cost, 6)


# --- GA-07: APEX Capability Intelligence Model (ACIM) ---

@dataclass
class CapabilityRecord:
    capability_id: str
    supported_task_classes: List[str]
    version: str = "1.0"
    alpha_success: float = 2.0  # Beta prior alpha
    beta_failure: float = 2.0   # Beta prior beta
    avg_cost: float = 0.1
    median_latency_ms: float = 10.0
    tail_latency_ms: float = 25.0
    failure_categories: Dict[str, int] = field(default_factory=dict)
    authorized: bool = True

    def posterior_mean(self) -> float:
        return round(self.alpha_success / (self.alpha_success + self.beta_failure), 6)

    def uncertainty_width_95(self) -> float:
        n = self.alpha_success + self.beta_failure
        p = self.posterior_mean()
        se = math.sqrt((p * (1.0 - p)) / (n + 1.0))
        return round(2.0 * 1.96 * se, 6)

    def record_outcome(self, succeeded: bool, latency_ms: float, failure_cat: str = "") -> None:
        if succeeded:
            self.alpha_success += 1.0
        else:
            self.beta_failure += 1.0
            if failure_cat:
                self.failure_categories[failure_cat] = self.failure_categories.get(failure_cat, 0) + 1
        self.median_latency_ms = round(0.8 * self.median_latency_ms + 0.2 * latency_ms, 3)
        self.tail_latency_ms = max(self.tail_latency_ms, latency_ms)


class CapabilityIntelligenceModel:
    """Empirical self-model for capability selection and degradation detection."""

    def __init__(self) -> None:
        self.records: Dict[str, CapabilityRecord] = {}

    def register(self, rec: CapabilityRecord) -> None:
        self.records[rec.capability_id] = rec

    def detect_degradation(self, capability_id: str, min_reliability: float = 0.45, max_tail_ms: float = 5000.0) -> Tuple[bool, List[str]]:
        rec = self.records.get(capability_id)
        if not rec:
            return True, ["unknown_capability"]
        reasons: List[str] = []
        if rec.posterior_mean() < min_reliability:
            reasons.append("low_posterior_reliability")
        if rec.tail_latency_ms > max_tail_ms:
            reasons.append("tail_latency_degradation")
        return bool(reasons), reasons

    def select_capability(
        self,
        task_class: str,
        lam_cost: float = 0.2,
        mu_risk: float = 0.3,
    ) -> Optional[CapabilityRecord]:
        eligible = [
            r for r in self.records.values()
            if r.authorized and (task_class in r.supported_task_classes or "general" in r.supported_task_classes)
        ]
        if not eligible:
            return None

        def score(r: CapabilityRecord) -> float:
            q = r.posterior_mean()
            risk = 1.0 - q
            return q - (lam_cost * r.avg_cost) - (mu_risk * risk)

        return max(eligible, key=score)
