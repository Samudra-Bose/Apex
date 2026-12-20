"""V33 Convex Quadratic Programming, CVaR Tail-Risk & Verified Thompson Sampling Engine.

Implements:
1. QuadraticProgramSolver: Exact Active-Set solver (Nocedal & Wright Alg 16.3) for
   strictly convex QPs (min 1/2 x^T Q x + c^T x s.t. Ax <= b, x >= 0) using
   SimplexLPSolver for Phase-I feasibility and MathEngine KKT linear solves.
2. RiskSensitiveThompsonOptimizer: Rockafellar-Uryasev exact CVaR_alpha tail-risk
   policy selector and LinearThompsonBandit (verified-only posterior updates).
"""
from __future__ import annotations

import math
import random
import time
from typing import Any, Dict, List, Optional, Sequence

from .gpsdf_problem_math import MathEngine
from .v30_math_opt import SimplexLPSolver, SymmetricJacobiEigenSolver
from .v30_ml_bayes_bandit import _cholesky, _solve_upper_from_lower_T


class QuadraticProgramSolver:
    """Exact Primal Active-Set solver for strictly convex Quadratic Programs."""

    @staticmethod
    def solve(
        *,
        Q: Sequence[Sequence[float]],
        c: Sequence[float],
        A_ub: Sequence[Sequence[float]],
        b_ub: Sequence[float],
        max_iter: int = 200,
        tol: float = 1e-8,
        math_engine: Optional[MathEngine] = None,
    ) -> Dict[str, Any]:
        """Solve min 0.5 x^T Q x + c^T x  s.t.  A_ub x <= b_ub, x >= 0."""
        t0 = time.perf_counter()
        n = len(c)
        if n == 0 or len(Q) != n or any(len(r) != n for r in Q) or len(A_ub) != len(b_ub) or any(len(r) != n for r in A_ub):
            return {"status": "INVALID", "reason": "invalid_qp_dimensions", "is_authorization_grant": False}

        me = math_engine or MathEngine()
        # Symmetrize Q and verify positive semi-definiteness (reject non-convex indefinite QPs)
        Qm = [[0.5 * (float(Q[i][j]) + float(Q[j][i])) for j in range(n)] for i in range(n)]
        eig_res = SymmetricJacobiEigenSolver.eigen(Qm)
        if not eig_res.get("valid") or min(eig_res.get("eigenvalues", [-1.0])) < -1e-8:
            return {
                "status": "NON_CONVEX_INDEFINITE_Q",
                "solution": None,
                "min_eigenvalue": min(eig_res.get("eigenvalues", [0.0])) if eig_res.get("valid") else None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        c_vec = [float(v) for v in c]

        # Phase I: Exact Simplex feasible starting point for A_ub x <= b_ub, x >= 0
        lp_feas = SimplexLPSolver.solve(c=[0.0] * n, A_ub=list(A_ub), b_ub=list(b_ub), maximize=True)
        if lp_feas.get("status") != "SOLVED":
            return {
                "status": "INFEASIBLE",
                "solution": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        x = [float(v) for v in lp_feas["solution"]]

        # Unified inequality list: A_ub rows followed by -e_j <= 0 (x_j >= 0)
        A_all: List[List[float]] = [[float(v) for v in row] for row in A_ub]
        b_all: List[float] = [float(v) for v in b_ub]
        for j in range(n):
            row = [0.0] * n
            row[j] = -1.0
            A_all.append(row)
            b_all.append(0.0)
        m_all = len(A_all)

        # Build initial linearly independent working set W from tight constraints at x
        W: List[int] = []
        for idx in range(m_all):
            if len(W) >= n:
                break
            res = sum(A_all[idx][j] * x[j] for j in range(n)) - b_all[idx]
            if abs(res) <= 1e-7:
                # Check linear independence via Gram matrix test or rank check
                cand_W = W + [idx]
                if len(cand_W) == 1:
                    if sum(A_all[idx][j] ** 2 for j in range(n)) > 1e-12:
                        W.append(idx)
                else:
                    gram = [
                        [sum(A_all[r1][j] * A_all[r2][j] for j in range(n)) for r2 in cand_W]
                        for r1 in cand_W
                    ]
                    if _cholesky(gram) is not None:
                        W.append(idx)

        iters = 0
        final_kkt_res = float("inf")
        lam_map: Dict[int, float] = {}

        for iters in range(1, max(2, int(max_iter)) + 1):
            g = [sum(Qm[i][j] * x[j] for j in range(n)) + c_vec[i] for i in range(n)]
            k = len(W)
            # Build KKT system [[Q, A_W^T], [A_W, 0]] [p, lam] = [-g, 0]
            kkt_A = [[0.0] * (n + k) for _ in range(n + k)]
            kkt_b = [0.0] * (n + k)
            for i in range(n):
                kkt_b[i] = -g[i]
                for j in range(n):
                    kkt_A[i][j] = Qm[i][j]
                for w_pos, c_idx in enumerate(W):
                    val = A_all[c_idx][i]
                    kkt_A[i][n + w_pos] = val
                    kkt_A[n + w_pos][i] = val

            sol_kkt = me.solve_linear_system(kkt_A, kkt_b)
            if sol_kkt.get("status") not in ("SOLVED", "APPROXIMATE"):
                # Numerical fallback: drop last constraint from W if KKT became singular
                if W:
                    W.pop()
                    continue
                # Check if Qm has a zero-eigenvalue descent ray that satisfies all constraints
                eigs = eig_res.get("eigenvalues", [])
                vecs = eig_res.get("eigenvectors", [])
                for j_idx, eig_val in enumerate(eigs):
                    if abs(eig_val) <= 1e-10:
                        v_j = [vecs[r][j_idx] for r in range(n)]
                        gv = sum(g[r] * v_j[r] for r in range(n))
                        if abs(gv) > 1e-8:
                            ray = [-v_j[r] if gv > 0.0 else v_j[r] for r in range(n)]
                            if all(sum(A_all[idx][r] * ray[r] for r in range(n)) <= 1e-11 for idx in range(m_all)):
                                return {
                                    "status": "UNBOUNDED",
                                    "solution": None,
                                    "is_authorization_grant": False,
                                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                                }
                break

            kkt_vec = [float(v) for v in sol_kkt["solution"]]
            p = kkt_vec[:n]
            lams = kkt_vec[n:]
            p_norm = math.sqrt(sum(v * v for v in p))

            if p_norm <= 1e-8:
                lam_map = {W[w_pos]: lams[w_pos] for w_pos in range(k)}
                if not W or min(lams) >= -tol:
                    final_kkt_res = math.sqrt(
                        sum((g[i] + sum(A_all[W[w_pos]][i] * lams[w_pos] for w_pos in range(k))) ** 2 for i in range(n))
                    )
                    break
                # Drop working constraint with most negative multiplier
                drop_pos = min(range(k), key=lambda pos: lams[pos])
                W.pop(drop_pos)
                continue

            # Line search: largest alpha in (0, 1] keeping all i not in W feasible
            alpha = 1.0
            blocking: Optional[int] = None
            for idx in range(m_all):
                if idx in W:
                    continue
                ap = sum(A_all[idx][j] * p[j] for j in range(n))
                if ap > 1e-11:
                    dist = max(0.0, b_all[idx] - sum(A_all[idx][j] * x[j] for j in range(n)))
                    step = dist / ap
                    if step < alpha - 1e-12:
                        alpha = max(0.0, step)
                        blocking = idx

            p_q_p = sum(p[i] * sum(Qm[i][j] * p[j] for j in range(n)) for i in range(n))
            g_dot_p = sum(g[i] * p[i] for i in range(n))
            if blocking is None and p_q_p <= 1e-12 and g_dot_p < -1e-8:
                return {
                    "status": "UNBOUNDED",
                    "solution": None,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

            x = [x[j] + alpha * p[j] for j in range(n)]
            if blocking is not None and len(W) < n:
                W.append(blocking)

        # Verify primal feasibility and compute objective
        max_viol = max(
            (sum(A_all[i][j] * x[j] for j in range(n)) - b_all[i] for i in range(m_all)),
            default=0.0,
        )
        obj_val = 0.5 * sum(x[i] * sum(Qm[i][j] * x[j] for j in range(n)) for i in range(n)) + sum(c_vec[i] * x[i] for i in range(n))
        solved = max_viol <= 1e-5 and final_kkt_res <= 1e-4
        return {
            "status": "SOLVED" if solved else "APPROXIMATE",
            "solution": [round(max(0.0, v), 9) for v in x],
            "objective_value": round(obj_val, 9),
            "max_constraint_violation": round(max(0.0, max_viol), 12),
            "kkt_stationarity_residual": round(final_kkt_res, 12) if math.isfinite(final_kkt_res) else None,
            "active_set_indices": list(W),
            "iterations": iters,
            "solver": "active_set_kkt",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class RiskSensitiveThompsonOptimizer:
    """Rockafellar-Uryasev exact CVaR_alpha evaluator + Verified Linear Thompson Sampling."""

    @staticmethod
    def evaluate_cvar(
        *,
        state_probs: Sequence[float],
        action_utilities: Dict[str, Sequence[float]],
        alpha: float = 0.25,
    ) -> Dict[str, Any]:
        """Compute exact CVaR_alpha (expected utility in worst alpha-fraction of scenarios) per action."""
        n_s = len(state_probs)
        if n_s == 0 or not action_utilities or not (0.0 < alpha <= 1.0):
            return {"status": "INVALID", "reason": "invalid_cvar_inputs", "is_authorization_grant": False}
        tot_p = sum(max(0.0, float(p)) for p in state_probs)
        if tot_p <= 1e-12:
            return {"status": "INVALID", "reason": "zero_state_probabilities", "is_authorization_grant": False}
        probs = [max(0.0, float(p)) / tot_p for p in state_probs]

        breakdown: List[Dict[str, Any]] = []
        for act, utils in action_utilities.items():
            if len(utils) != n_s:
                return {"status": "INVALID", "reason": f"action_len_mismatch:{act}", "is_authorization_grant": False}
            ev = sum(probs[s] * float(utils[s]) for s in range(n_s))
            # Sort scenarios ascending by utility (worst tail first)
            pairs = sorted((float(utils[s]), probs[s]) for s in range(n_s))
            rem = float(alpha)
            tail_sum = 0.0
            cum_p = 0.0
            var_thresh = pairs[-1][0]
            var_found = False
            for u_val, p_val in pairs:
                cum_p += p_val
                if not var_found and cum_p >= float(alpha) - 1e-12:
                    var_thresh = u_val
                    var_found = True
                if rem <= 1e-15:
                    continue
                take = min(rem, p_val)
                tail_sum += take * u_val
                rem -= take
            cvar = tail_sum / float(alpha)
            breakdown.append(
                {
                    "action": act,
                    "cvar": round(cvar, 9),
                    "expected_value": round(ev, 9),
                    "var_threshold": round(var_thresh, 9),
                }
            )
        breakdown.sort(key=lambda r: (r["cvar"], r["expected_value"]), reverse=True)
        return {
            "status": "SOLVED",
            "recommended_action": breakdown[0]["action"],
            "best_cvar": breakdown[0]["cvar"],
            "alpha": float(alpha),
            "action_breakdown": breakdown,
            "is_authorization_grant": False,
        }


class LinearThompsonBandit:
    """Linear Thompson Sampling contextual bandit gated strictly on verified=True outcomes."""

    def __init__(
        self,
        arms: Sequence[str],
        context_dim: int,
        *,
        l2_reg: float = 1.0,
        v_scale: float = 0.25,
        seed: int = 42,
        math_engine: Optional[MathEngine] = None,
    ) -> None:
        if not arms or context_dim < 1:
            raise ValueError("LinearThompsonBandit requires non-empty arms and context_dim >= 1.")
        self.arms = list(arms)
        self.dim = int(context_dim)
        self.l2_reg = max(1e-6, float(l2_reg))
        self.v_scale = max(0.0, float(v_scale))
        self.rng = random.Random(seed)
        self.math = math_engine or MathEngine()
        self._A: Dict[str, List[List[float]]] = {
            a: [[self.l2_reg if i == j else 0.0 for j in range(self.dim)] for i in range(self.dim)]
            for a in self.arms
        }
        self._b: Dict[str, List[float]] = {a: [0.0] * self.dim for a in self.arms}
        self._pulls: Dict[str, int] = {a: 0 for a in self.arms}
        self._rejected: int = 0

    def select_arm(self, context: Sequence[float]) -> Dict[str, Any]:
        if len(context) != self.dim:
            raise ValueError(f"Expected context dim {self.dim}, got {len(context)}.")
        x = [float(v) for v in context]
        if any(not math.isfinite(v) for v in x):
            raise ValueError("Context must contain finite numeric entries.")
        scores: List[Dict[str, Any]] = []
        for a in self.arms:
            A = self._A[a]
            b = self._b[a]
            sol = self.math.solve_linear_system(A, b)
            mu = [float(v) for v in sol["solution"]] if sol.get("status") in ("SOLVED", "APPROXIMATE") else [0.0] * self.dim
            L = _cholesky(A)
            if L is not None and self.v_scale > 0.0:
                z = [self.rng.gauss(0.0, 1.0) for _ in range(self.dim)]
                # Solve L^T delta = z => delta ~ N(0, A^{-1})
                delta = _solve_upper_from_lower_T(L, z)
                theta_sample = [mu[i] + self.v_scale * delta[i] for i in range(self.dim)]
            else:
                theta_sample = mu
            val = sum(theta_sample[i] * x[i] for i in range(self.dim))
            scores.append({"arm": a, "sampled_score": round(val, 9), "pulls": self._pulls[a]})
        scores.sort(key=lambda r: r["sampled_score"], reverse=True)
        return {"selected_arm": scores[0]["arm"], "scores": scores, "is_authorization_grant": False}

    def update(self, arm: str, context: Sequence[float], reward: float, *, verified: bool = False) -> Dict[str, Any]:
        if arm not in self._A:
            return {"updated": False, "reason": "unknown_arm"}
        if len(context) != self.dim:
            self._rejected += 1
            return {"updated": False, "reason": "context_dim_mismatch", "rejected": self._rejected}
        if not verified or not math.isfinite(float(reward)) or any(not math.isfinite(float(v)) for v in context):
            self._rejected += 1
            return {"updated": False, "reason": "unverified_or_non_finite_rejected", "rejected": self._rejected}
        x = [float(v) for v in context]
        r_f = max(-10.0, min(10.0, float(reward)))
        A = self._A[arm]
        b = self._b[arm]
        for i in range(self.dim):
            b[i] += r_f * x[i]
            for j in range(self.dim):
                A[i][j] += x[i] * x[j]
        self._pulls[arm] += 1
        return {"updated": True, "arm": arm, "pulls": self._pulls[arm]}
