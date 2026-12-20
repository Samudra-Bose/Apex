"""V32 Pearl Structural Causal Counterfactuals & Continual EWC Learning Engine.

Implements:
1. StructuralCausalModel: Arbitrary topological DAG structural equation engine executing
   Pearl's 3-Step Counterfactual Ladder (Abduction -> do() Intervention -> Prediction),
   distinguishing individual counterfactuals from population interventional averages.
2. ElasticWeightConsolidationLearner: Continual ridge regression anchored by cumulative
   diagonal Empirical Fisher Information curvature preventing catastrophic forgetting
   across sequential tasks, solved via MathEngine.solve_linear_system.
"""
from __future__ import annotations

import collections
import math
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import finite_float_val, finite_matrix, finite_vector  # noqa: E402
from .gpsdf_problem_math import MathEngine


class StructuralCausalModel:
    """Pearl 3-Step Counterfactual Structural Equation Model (SEM) over topological DAGs."""

    def __init__(self) -> None:
        self._nodes: Dict[str, Tuple[Tuple[str, ...], Callable[[Dict[str, float]], float]]] = {}

    def add_equation(
        self,
        var_name: str,
        parents: Sequence[str],
        structural_fn: Callable[[Dict[str, float]], float],
    ) -> None:
        self._nodes[str(var_name)] = (tuple(str(p) for p in parents), structural_fn)

    def _topological_order(self) -> Optional[List[str]]:
        in_deg: Dict[str, int] = {v: 0 for v in self._nodes}
        children: Dict[str, List[str]] = {v: [] for v in self._nodes}
        for v, (pars, _) in self._nodes.items():
            for p in pars:
                if p not in self._nodes:
                    return None
                in_deg[v] += 1
                children[p].append(v)
        q = collections.deque(sorted(v for v, d in in_deg.items() if d == 0))
        order: List[str] = []
        while q:
            u = q.popleft()
            order.append(u)
            for ch in sorted(children[u]):
                in_deg[ch] -= 1
                if in_deg[ch] == 0:
                    q.append(ch)
        return order if len(order) == len(self._nodes) else None

    def intervene(
        self,
        *,
        interventions: Dict[str, float],
        exogenous_u: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Compute Level-2 population or fixed-U interventional distribution under do(interventions)."""
        order = self._topological_order()
        if order is None:
            return {"status": "INVALID_DAG", "reason": "cycle_or_missing_parent", "is_authorization_grant": False}
        unknown_int = [k for k in interventions if k not in self._nodes]
        if unknown_int:
            return {"status": "INVALID", "reason": f"unknown_intervention_vars:{sorted(unknown_int)}", "is_authorization_grant": False}
        try:
            clean_int = {k: finite_float_val(v, label=f"intervention:{k}") for k, v in interventions.items()}
            u_map = {k: finite_float_val(v, label=f"exogenous_u:{k}") for k, v in (exogenous_u or {}).items()}
        except ValueError:
            return {"status": "INVALID", "reason": "non_finite_intervention_input", "is_authorization_grant": False}
        vals: Dict[str, float] = {}
        for v in order:
            if v in clean_int:
                vals[v] = clean_int[v]
            else:
                pars, fn = self._nodes[v]
                try:
                    vals[v] = finite_float_val(fn(vals), label=f"eq:{v}") + u_map.get(v, 0.0)
                except ValueError:
                    return {"status": "INVALID", "reason": f"non_finite_equation:{v}", "is_authorization_grant": False}
                if not math.isfinite(vals[v]):
                    return {"status": "INVALID", "reason": f"non_finite_state:{v}", "is_authorization_grant": False}
        return {
            "status": "SOLVED",
            "values": {k: round(val, 9) for k, val in vals.items()},
            "is_authorization_grant": False,
        }

    def counterfactual(
        self,
        *,
        observed_evidence: Dict[str, float],
        interventions: Dict[str, float],
        query_var: str,
    ) -> Dict[str, Any]:
        """Execute Pearl's 3-Step Counterfactual Ladder: Abduction -> Action -> Prediction."""
        t0 = time.perf_counter()
        order = self._topological_order()
        if order is None:
            return {"status": "INVALID_DAG", "reason": "cycle_or_missing_parent", "is_authorization_grant": False}
        unknown_int = [k for k in interventions if k not in self._nodes]
        if unknown_int:
            return {"status": "INVALID", "reason": f"unknown_intervention_vars:{sorted(unknown_int)}", "is_authorization_grant": False}
        if query_var not in self._nodes:
            return {"status": "INVALID", "reason": f"unknown_query_var:{query_var}", "is_authorization_grant": False}
        missing = [v for v in order if v not in observed_evidence]
        if missing:
            return {"status": "INVALID", "reason": f"incomplete_evidence_for_abduction:{missing}", "is_authorization_grant": False}

        # Step 1: Abduction — infer unique individual exogenous noise U_v = obs_v - f_v(pa_obs)
        try:
            obs = {k: finite_float_val(v, label=f"obs:{k}") for k, v in observed_evidence.items()}
            clean_int = {k: finite_float_val(v, label=f"intervention:{k}") for k, v in interventions.items()}
        except ValueError:
            return {"status": "INVALID", "reason": "non_finite_counterfactual_input", "is_authorization_grant": False}
        u_abducted: Dict[str, float] = {}
        for v in order:
            pars, fn = self._nodes[v]
            pa_vals = {p: obs[p] for p in pars}
            try:
                u_val = obs[v] - finite_float_val(fn(pa_vals), label=f"eq:{v}")
            except ValueError:
                return {"status": "INVALID", "reason": f"non_finite_abduction:{v}", "is_authorization_grant": False}
            if not math.isfinite(u_val):
                return {"status": "INVALID", "reason": f"non_finite_abduction:{v}", "is_authorization_grant": False}
            u_abducted[v] = u_val

        # Step 2 & 3: Action do(interventions) + Prediction under abducted U
        cf_res = self.intervene(interventions=clean_int, exogenous_u=u_abducted)
        pop_res = self.intervene(interventions=clean_int, exogenous_u=None)
        if cf_res.get("status") != "SOLVED" or pop_res.get("status") != "SOLVED":
            return {"status": "FAILED", "is_authorization_grant": False}

        cf_val = cf_res["values"][query_var]
        pop_val = pop_res["values"][query_var]
        factual_val = round(obs[query_var], 9)
        return {
            "status": "SOLVED",
            "query_var": query_var,
            "factual_value": factual_val,
            "counterfactual_value": cf_val,
            "individual_causal_effect": round(cf_val - factual_val, 9),
            "population_do_value": pop_val,
            "abducted_exogenous_u": {k: round(v, 9) for k, v in u_abducted.items()},
            "counterfactual_world": cf_res["values"],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ElasticWeightConsolidationLearner:
    """Continual ridge regression with diagonal Fisher Information consolidation (EWC)."""

    def __init__(self, feature_dim: int, *, math_engine: Optional[MathEngine] = None) -> None:
        if feature_dim < 1:
            raise ValueError("feature_dim must be >= 1.")
        self.dim = int(feature_dim)
        self.math = math_engine or MathEngine()
        self.weights: List[float] = [0.0] * self.dim
        self.fisher_diag: List[float] = [0.0] * self.dim
        self.tasks_learned: int = 0

    def fit_task(
        self,
        X: Sequence[Sequence[float]],
        y: Sequence[float],
        *,
        ewc_lambda: float = 10.0,
        base_l2: float = 1e-4,
    ) -> Dict[str, Any]:
        n = len(X)
        if n < 1 or n != len(y) or any(len(r) != self.dim for r in X):
            raise ValueError("Invalid X/y shapes for ElasticWeightConsolidationLearner.fit_task.")
        try:
            X_f = finite_matrix(X, label="X")
            y_f = finite_vector(y, label="y")
            ewc_l = finite_float_val(ewc_lambda, label="ewc_lambda")
            b_l2 = finite_float_val(base_l2, label="base_l2")
        except ValueError:
            return {"fitted": False, "reason": "non_finite_ewc_input", "is_authorization_grant": False}

        # Normal equations: (1/n X^T X + base_l2 I + ewc_lambda * diag(F_prev)) theta
        #                  = 1/n X^T y + ewc_lambda * diag(F_prev) * theta_prev
        A = [[0.0] * self.dim for _ in range(self.dim)]
        b = [0.0] * self.dim
        inv_n = 1.0 / float(n)

        for r, yr in zip(X_f, y_f):
            for i in range(self.dim):
                b[i] += inv_n * r[i] * yr
                for j in range(self.dim):
                    A[i][j] += inv_n * r[i] * r[j]

        eff_ewc = ewc_l if self.tasks_learned > 0 else 0.0
        for i in range(self.dim):
            pen = b_l2 + eff_ewc * self.fisher_diag[i]
            A[i][i] += pen
            b[i] += eff_ewc * self.fisher_diag[i] * self.weights[i]

        if any(not math.isfinite(bi) for bi in b) or any(not math.isfinite(aij) for row in A for aij in row):
            return {"fitted": False, "reason": "non_finite_normal_equations", "is_authorization_grant": False}

        sol = self.math.solve_linear_system(A, b)
        if sol.get("status") not in ("SOLVED", "APPROXIMATE"):
            return {"fitted": False, "reason": "linear_solve_failed", "is_authorization_grant": False}

        try:
            new_w = finite_vector(sol["solution"], label="ewc_solution")
        except ValueError:
            return {"fitted": False, "reason": "non_finite_ewc_solution", "is_authorization_grant": False}
        preds = [sum(new_w[j] * r[j] for j in range(self.dim)) for r in X_f]
        res_var = max(0.05, sum((p - yt) ** 2 for p, yt in zip(preds, y_f)) / float(n))
        if not math.isfinite(res_var):
            return {"fitted": False, "reason": "non_finite_ewc_residual", "is_authorization_grant": False}

        # Accumulate diagonal Empirical Fisher F_new += (1/n * sum x_i^2) / res_var
        for j in range(self.dim):
            mean_sq_xj = sum(r[j] * r[j] for r in X_f) * inv_n
            self.fisher_diag[j] += mean_sq_xj / res_var

        self.weights = new_w
        self.tasks_learned += 1
        return {
            "fitted": True,
            "tasks_learned": self.tasks_learned,
            "weights": [round(v, 9) for v in self.weights],
            "fisher_diag": [round(v, 6) for v in self.fisher_diag],
            "train_mse": round(sum((p - yt) ** 2 for p, yt in zip(preds, y_f)) * inv_n, 9),
            "is_authorization_grant": False,
        }

    def predict(self, X_query: Sequence[Sequence[float]]) -> List[float]:
        return [round(sum(self.weights[j] * float(r[j]) for j in range(self.dim)), 9) for r in X_query]

    def evaluate_mse(self, X: Sequence[Sequence[float]], y: Sequence[float]) -> float:
        preds = self.predict(X)
        return round(sum((p - float(yt)) ** 2 for p, yt in zip(preds, y)) / max(1, len(y)), 9)
