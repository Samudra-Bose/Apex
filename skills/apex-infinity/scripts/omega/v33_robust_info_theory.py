"""V33 Distributionally Robust Optimization & Conditional Information Theory Engine.

Implements:
1. DistributionallyRobustOptimizer: Exact L1-ball minimax optimizer
   max_{x in Delta_m} min_{||p - p0||_1 <= rho, p in Delta_S} E_p[U(x, s)]
   solved via exact LP duality over V30 SimplexLPSolver.
2. InfoTheoreticAnalyzer: Exact discrete Shannon Entropy, Mutual Information I(X;Y),
   Conditional Mutual Information I(X;Y|Z) for Markov screening detection, and mRMR.
"""
from __future__ import annotations

import collections
import math
import time
from typing import Any, Dict, List, Optional, Sequence

from .v30_math_opt import SimplexLPSolver


class DistributionallyRobustOptimizer:
    """Exact L1-ambiguity-ball Distributionally Robust mixed strategy optimizer."""

    @staticmethod
    def solve_l1_robust(
        *,
        nominal_probs: Sequence[float],
        action_utilities: Dict[str, Sequence[float]],
        rho: float = 0.25,
    ) -> Dict[str, Any]:
        """Solve max_{x in Delta_m} min_{p in Delta_S, ||p - p0||_1 <= rho} p^T U^T x."""
        t0 = time.perf_counter()
        S = len(nominal_probs)
        actions = list(action_utilities.keys())
        m = len(actions)
        if S == 0 or m == 0 or rho < 0.0 or any(len(action_utilities[a]) != S for a in actions):
            return {"status": "INVALID", "reason": "invalid_dro_inputs", "is_authorization_grant": False}

        tot_p = sum(max(0.0, float(v)) for v in nominal_probs)
        if tot_p <= 1e-12:
            return {"status": "INVALID", "reason": "zero_nominal_probs", "is_authorization_grant": False}
        p0 = [max(0.0, float(v)) / tot_p for v in nominal_probs]

        # Shift utilities to be >= 0 so dual free vars stay numerically clean
        all_u = [float(action_utilities[a][s]) for a in actions for s in range(S)]
        u_shift = max(0.0, -min(all_u) + 1.0)
        U_pos = [[float(action_utilities[a][s]) + u_shift for s in range(S)] for a in actions]

        # Variables (all >= 0):
        # 0..m-1: x_a
        # m: mu_pos, m+1: mu_neg, m+2: eta
        # m+3 .. m+3+S-1: y_pos_s
        # m+3+S .. m+3+2S-1: y_neg_s
        idx_mup = m
        idx_mun = m + 1
        idx_eta = m + 2
        idx_yp = m + 3
        idx_yn = m + 3 + S
        n_vars = m + 3 + 2 * S

        c_obj = [0.0] * n_vars
        c_obj[idx_mup] = 1.0
        c_obj[idx_mun] = -1.0
        c_obj[idx_eta] = -float(rho)
        for s in range(S):
            c_obj[idx_yp + s] = p0[s]
            c_obj[idx_yn + s] = -p0[s]

        A_ub: List[List[float]] = []
        b_ub: List[float] = []

        # sum(x) <= 1 and -sum(x) <= -1
        row_s1 = [1.0 if j < m else 0.0 for j in range(n_vars)]
        row_s2 = [-1.0 if j < m else 0.0 for j in range(n_vars)]
        A_ub.extend([row_s1, row_s2])
        b_ub.extend([1.0, -1.0])

        # For each s: mu+ - mu- + y_s+ - y_s- - sum_a U_pos[a][s] * x_a <= 0
        for s in range(S):
            r = [0.0] * n_vars
            for a in range(m):
                r[a] = -U_pos[a][s]
            r[idx_mup] = 1.0
            r[idx_mun] = -1.0
            r[idx_yp + s] = 1.0
            r[idx_yn + s] = -1.0
            A_ub.append(r)
            b_ub.append(0.0)

        # For each s: |y_s| <= eta => y_s+ - y_s- - eta <= 0 AND -y_s+ + y_s- - eta <= 0
        for s in range(S):
            r1 = [0.0] * n_vars
            r1[idx_yp + s] = 1.0
            r1[idx_yn + s] = -1.0
            r1[idx_eta] = -1.0
            r2 = [0.0] * n_vars
            r2[idx_yp + s] = -1.0
            r2[idx_yn + s] = 1.0
            r2[idx_eta] = -1.0
            A_ub.extend([r1, r2])
            b_ub.extend([0.0, 0.0])

        lp = SimplexLPSolver.solve(c=c_obj, A_ub=A_ub, b_ub=b_ub, maximize=True, max_pivots=800)
        if lp.get("status") != "SOLVED":
            return {"status": str(lp.get("status", "FAILED")), "is_authorization_grant": False}

        sol = lp["solution"]
        x_star = [max(0.0, float(sol[a])) for a in range(m)]
        xs = sum(x_star) or 1.0
        x_star = [v / xs for v in x_star]
        worst_case_u = float(lp["objective_value"]) - u_shift
        nominal_u = sum(p0[s] * sum(x_star[a] * float(action_utilities[actions[a]][s]) for a in range(m)) for s in range(S))

        best_act = actions[max(range(m), key=lambda a: x_star[a])]
        return {
            "status": "SOLVED",
            "strategy": {actions[a]: round(x_star[a], 9) for a in range(m)},
            "primary_action": best_act,
            "worst_case_utility": round(worst_case_u, 9),
            "nominal_utility": round(nominal_u, 9),
            "rho": float(rho),
            "solver": "l1_robust_dual_simplex",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class InfoTheoreticAnalyzer:
    """Exact discrete Shannon Entropy, Mutual Information, Conditional MI & mRMR selector."""

    @staticmethod
    def entropy(seq: Sequence[Any]) -> float:
        n = len(seq)
        if n == 0:
            return 0.0
        counts = collections.Counter(seq)
        return -sum((c / float(n)) * math.log2(c / float(n)) for c in counts.values() if c > 0)

    @classmethod
    def joint_entropy(cls, *seqs: Sequence[Any]) -> float:
        if not seqs or not seqs[0]:
            return 0.0
        n = len(seqs[0])
        if any(len(s) != n for s in seqs):
            raise ValueError("All sequences must have identical length.")
        return cls.entropy(list(zip(*seqs)))

    @classmethod
    def mutual_information(cls, X: Sequence[Any], Y: Sequence[Any]) -> float:
        return max(0.0, cls.entropy(X) + cls.entropy(Y) - cls.joint_entropy(X, Y))

    @classmethod
    def conditional_mutual_information(
        cls, X: Sequence[Any], Y: Sequence[Any], Z: Sequence[Any]
    ) -> float:
        """Compute I(X; Y | Z) = H(X, Z) + H(Y, Z) - H(Z) - H(X, Y, Z) in bits."""
        cmi = cls.joint_entropy(X, Z) + cls.joint_entropy(Y, Z) - cls.entropy(Z) - cls.joint_entropy(X, Y, Z)
        return max(0.0, cmi)

    @classmethod
    def mrmr_rank(
        cls,
        *,
        features: Dict[str, Sequence[Any]],
        target: Sequence[Any],
        top_k: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Minimum-Redundancy Maximum-Relevance discrete feature selection."""
        if not features:
            return {"status": "INVALID", "reason": "empty_features", "is_authorization_grant": False}
        f_names = list(features.keys())
        k_lim = min(len(f_names), int(top_k)) if top_k is not None else len(f_names)

        rel = {name: cls.mutual_information(features[name], target) for name in f_names}
        selected: List[str] = []
        remaining = list(f_names)
        scores: List[Dict[str, Any]] = []

        while remaining and len(selected) < k_lim:
            if not selected:
                best = max(remaining, key=lambda name: rel[name])
                sc = rel[best]
            else:
                def mrmr_obj(name: str) -> float:
                    red = sum(cls.mutual_information(features[name], features[s]) for s in selected) / float(len(selected))
                    return rel[name] - red

                best = max(remaining, key=mrmr_obj)
                sc = mrmr_obj(best)
            selected.append(best)
            remaining.remove(best)
            scores.append({"feature": best, "mrmr_score": round(sc, 9), "relevance_mi": round(rel[best], 9)})

        return {
            "status": "SOLVED",
            "selected_order": selected,
            "details": scores,
            "is_authorization_grant": False,
        }
