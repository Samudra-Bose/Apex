"""Cognitive Sovereignty v2 — Causal 2.0, DIE (CVaR/Pareto/EVSI), Simulation 2.0, Metareasoning & Q_Omega."""
from __future__ import annotations

import math
import random
import statistics
from collections import deque
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple


# --- Ω-D: Causal Intelligence 2.0 & Proof Obligations ---

@dataclass(frozen=True)
class ProofObligation:
    claim: str
    assumptions: List[str]
    method: str
    artifact: str
    verification_level: str  # reasoned | numerically_validated | symbolically_checked | property_tested | formally_proved
    passed: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CausalModel:
    """Structural Causal Model M=(V, E, F) with acyclicity validation, confounders, do(), and counterfactuals."""

    def __init__(
        self,
        variables: List[str],
        edges: List[Tuple[str, str]],
        equations: Optional[Dict[str, Callable[[Dict[str, float]], float]]] = None,
    ) -> None:
        self.variables = list(variables)
        self.edges = list(edges)
        self.equations = equations or {}
        self._topo_cache: Optional[Tuple[Tuple[Tuple[str, ...], Tuple[Tuple[str, str], ...]], bool, str, List[str]]] = None

    def _compute_topo_order(self) -> Tuple[bool, str, List[str]]:
        """Validate DAG acyclicity and compute deterministic topological order in one cached pass."""
        key = (tuple(self.variables), tuple(self.edges))
        if self._topo_cache is not None and self._topo_cache[0] == key:
            return self._topo_cache[1], self._topo_cache[2], self._topo_cache[3]
        indeg: Dict[str, int] = {v: 0 for v in self.variables}
        adj: Dict[str, List[str]] = {v: [] for v in self.variables}
        for u, v in self.edges:
            if u not in indeg or v not in indeg:
                res = (False, f"unknown_causal_variable:{u}->{v}", [])
                self._topo_cache = (key, *res)
                return res
            adj[u].append(v)
            indeg[v] += 1
        q = deque(sorted(v for v, d in indeg.items() if d == 0))
        order: List[str] = []
        while q:
            c = q.popleft()
            order.append(c)
            for n in sorted(adj[c]):
                indeg[n] -= 1
                if indeg[n] == 0:
                    q.append(n)
        if len(order) != len(self.variables):
            res = (False, "cycle_detected_in_static_causal_dag", [])
        else:
            res = (True, "causal_dag_valid", order)
        self._topo_cache = (key, *res)
        return res

    def validate_acyclic(self) -> Tuple[bool, str]:
        ok, reason, _ = self._compute_topo_order()
        return ok, reason

    def parents_of(self, var: str) -> Set[str]:
        return {u for u, v in self.edges if v == var}

    def find_confounders(self, treatment: str, outcome: str) -> Set[str]:
        return self.parents_of(treatment) & self.parents_of(outcome)

    def _topo_order(self) -> List[str]:
        _, _, order = self._compute_topo_order()
        return list(order)

    def intervene(self, do_values: Dict[str, float], base_exogenous: Dict[str, float]) -> Dict[str, float]:
        ok, reason, order = self._compute_topo_order()
        if not ok:
            raise ValueError(reason)
        vals = dict(base_exogenous)
        for var in order:
            if var in do_values:
                vals[var] = do_values[var]
            elif var in self.equations:
                vals[var] = self.equations[var](vals)
        return vals

    def counterfactual(
        self,
        observed: Dict[str, float],
        do_var: str,
        new_val: float,
    ) -> Dict[str, float]:
        """3-step counterfactual: Abduction (keep observed exogenous) -> Action (do) -> Prediction."""
        return self.intervene({do_var: new_val}, observed)


# --- Ω-E: Decision Intelligence Engine (CVaR, Pareto, EVSI) ---

def compute_cvar(losses: List[float], alpha: float = 0.95) -> float:
    if not losses or not (0.0 < alpha < 1.0):
        raise ValueError("Invalid losses or alpha")
    sorted_l = sorted(losses)
    idx = min(len(sorted_l) - 1, max(0, int(math.ceil(alpha * len(sorted_l))) - 1))
    tail = sorted_l[idx:]
    return round(sum(tail) / len(tail), 6)


def pareto_frontier(candidates: List[Dict[str, Any]], keys: List[str]) -> List[Dict[str, Any]]:
    """Return non-dominated candidates minimizing all specified numeric keys."""
    frontier: List[Dict[str, Any]] = []
    for c in candidates:
        dominated = False
        for other in candidates:
            if other is c:
                continue
            if all(other[k] <= c[k] for k in keys) and any(other[k] < c[k] for k in keys):
                dominated = True
                break
        if not dominated:
            frontier.append(c)
    return frontier


def compute_evsi(max_eu_with_sample: float, max_eu_prior: float, info_cost: float) -> float:
    return round((max_eu_with_sample - max_eu_prior) - info_cost, 6)


# --- Ω-F: Counterfactual Simulation 2.0 ---

class CounterfactualSimulator:
    """Seeded bounded Monte Carlo simulator explicitly marked simulation-only."""

    def __init__(self, seed: int = 42, trial_limit: int = 500) -> None:
        self.seed = seed
        self.trial_limit = max(1, min(trial_limit, 10000))

    def run_monte_carlo(self, fn: Callable[[random.Random], float], trials: int = 200) -> Dict[str, Any]:
        n = max(2, min(trials, self.trial_limit))
        rng = random.Random(self.seed)
        samples = [fn(rng) for _ in range(n)]
        mean = statistics.fmean(samples)
        sd = statistics.stdev(samples)
        se = sd / math.sqrt(n)
        ci95 = 1.96 * se
        return {
            "is_simulation": True,
            "seed": self.seed,
            "trials": n,
            "mean": round(mean, 6),
            "stdev": round(sd, 6),
            "ci95_low": round(mean - ci95, 6),
            "ci95_high": round(mean + ci95, 6),
        }


# --- Ω-G / Ω-I / Ω-J: Metareasoning EVC, Brier Score & Non-Compensatory Q_Omega ---

def compute_evc(expected_best_after: float, current_best: float, compute_cost: float) -> float:
    return round((expected_best_after - current_best) - compute_cost, 6)


def brier_score(probs: List[float], outcomes: List[int]) -> float:
    if not probs or len(probs) != len(outcomes):
        raise ValueError("Mismatched probs and outcomes")
    return round(sum((p - o) ** 2 for p, o in zip(probs, outcomes)) / len(probs), 6)


def evaluate_q_omega(
    hard_constraints: Dict[str, bool],
    vector_scores: Dict[str, float],
    thresholds: Dict[str, float],
) -> Dict[str, Any]:
    """Non-compensatory quality evaluation: hard constraints and thresholds cannot be traded off."""
    failed_hard = [k for k, ok in hard_constraints.items() if not ok]
    failed_thresh = [k for k, min_v in thresholds.items() if vector_scores.get(k, 0.0) < min_v]
    accepted = (not failed_hard) and (not failed_thresh)
    return {
        "accepted": accepted,
        "failed_hard_constraints": failed_hard,
        "failed_thresholds": failed_thresh,
        "vector": dict(vector_scores),
    }
