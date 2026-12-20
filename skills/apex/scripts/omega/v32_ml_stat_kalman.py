"""V32 Mixed-Integer Linear Programming, Adaptive Kalman Filtering & EM-GMM Engine.

Implements:
1. BranchAndBoundMILPSolver: Exact Mixed-Integer / Binary Linear Program solver
   built on V30 SimplexLPSolver with best-bound branching, integrality verification,
   and exact global optimality / infeasibility certificates.
2. AdaptiveKalmanFilter: Sequential linear-Gaussian state estimator using exact
   MathEngine linear solves, Mahalanobis Normalized Innovation Squared (NIS) anomaly
   detection, and numerically stable Joseph-form PSD covariance updates.
3. ExpectationMaximizationGMM: Log-sum-exp stabilized EM Gaussian Mixture clustering
   with deterministic max-min spread seeding and BIC model selection.
"""
from __future__ import annotations

import heapq
import math
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import finite_matrix, finite_vector  # noqa: E402
from .gpsdf_problem_math import MathEngine
from .v30_math_opt import SimplexLPSolver


class BranchAndBoundMILPSolver:
    """Exact Mixed-Integer Linear Programming solver via Best-Bound Branch & Bound over Simplex LP."""

    @staticmethod
    def solve(
        *,
        c: Sequence[float],
        A_ub: Sequence[Sequence[float]],
        b_ub: Sequence[float],
        integer_vars: Sequence[int] = (),
        binary_vars: Sequence[int] = (),
        maximize: bool = True,
        max_nodes: int = 2500,
        tol: float = 1e-6,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(c)
        if n == 0 or len(A_ub) != len(b_ub) or any(len(r) != n for r in A_ub):
            return {"status": "INVALID", "reason": "invalid_milp_dimensions", "is_authorization_grant": False}

        try:
            c_vec = finite_vector(c, label="c")
            base_A = finite_matrix(A_ub, label="A_ub")
            base_b = finite_vector(b_ub, label="b_ub")
        except ValueError:
            return {"status": "INVALID", "reason": "non_finite_milp_input", "solution": None, "is_authorization_grant": False}

        bin_set = {int(idx) for idx in binary_vars if 0 <= int(idx) < n}
        int_set = bin_set | {int(idx) for idx in integer_vars if 0 <= int(idx) < n}

        # Add implicit binary upper bounds x_j <= 1.0 (x_j >= 0 is native in Simplex)
        for j in sorted(bin_set):
            row = [0.0] * n
            row[j] = 1.0
            base_A.append(row)
            base_b.append(1.0)

        # Solve root LP relaxation first
        root_lp = SimplexLPSolver.solve(c=c_vec, A_ub=base_A, b_ub=base_b, maximize=maximize)
        if root_lp.get("status") == "INFEASIBLE":
            return {
                "status": "INFEASIBLE",
                "solution": None,
                "nodes_explored": 1,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if root_lp.get("status") == "UNBOUNDED":
            if int_set and any(abs(v) > 1e-12 for v in c_vec):
                feas = BranchAndBoundMILPSolver.solve(
                    c=[0.0] * n,
                    A_ub=A_ub,
                    b_ub=b_ub,
                    integer_vars=integer_vars,
                    binary_vars=binary_vars,
                    maximize=True,
                    max_nodes=min(max_nodes, 500),
                    tol=tol,
                )
                if feas.get("status") == "INFEASIBLE":
                    return {
                        "status": "INFEASIBLE",
                        "solution": None,
                        "nodes_explored": 1 + int(feas.get("nodes_explored", 0)),
                        "is_authorization_grant": False,
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                    }
            return {
                "status": "UNBOUNDED",
                "solution": None,
                "nodes_explored": 1,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if root_lp.get("status") != "SOLVED":
            return {
                "status": str(root_lp.get("status", "FAILED")),
                "solution": None,
                "nodes_explored": 1,
                "is_authorization_grant": False,
            }

        root_bound = float(root_lp["objective_value"])

        def find_branch_var(sol: Sequence[float]) -> Optional[int]:
            best_idx = None
            best_frac = tol
            for idx in sorted(int_set):
                frac = abs(float(sol[idx]) - round(float(sol[idx])))
                if frac > best_frac:
                    best_frac = frac
                    best_idx = idx
            return best_idx

        best_sol: Optional[List[float]] = None
        best_obj: float = float("-inf") if maximize else float("inf")
        nodes_explored = 0
        incomplete_subproblem = False

        init_lbs = [0.0] * n
        init_ubs = [1.0 if j in bin_set else float("inf") for j in range(n)]

        # Priority queue key: (-bound if maximize else +bound, tie_id, extra_constraints, lbs, ubs, precomputed_lp)
        tie = 0
        pq: List[
            Tuple[
                float,
                int,
                Tuple[Tuple[int, bool, float], ...],
                Tuple[float, ...],
                Tuple[float, ...],
                Optional[Dict[str, Any]],
            ]
        ] = [(-root_bound if maximize else root_bound, tie, (), tuple(init_lbs), tuple(init_ubs), root_lp)]

        while pq and nodes_explored < max_nodes:
            prio, _, extra_cons, node_lbs, node_ubs, precomputed_lp = heapq.heappop(pq)
            bound = -prio if maximize else prio

            # Prune by bound against incumbent
            if best_sol is not None:
                if maximize and bound <= best_obj + 1e-8:
                    continue
                if not maximize and bound >= best_obj - 1e-8:
                    continue

            if precomputed_lp is not None:
                lp_res = precomputed_lp
            else:
                node_A = list(base_A)
                node_b = list(base_b)
                for var_idx, is_le, rhs in extra_cons:
                    row = [0.0] * n
                    row[var_idx] = 1.0 if is_le else -1.0
                    node_A.append(row)
                    node_b.append(rhs if is_le else -rhs)
                lp_res = SimplexLPSolver.solve(c=c_vec, A_ub=node_A, b_ub=node_b, maximize=maximize)

            nodes_explored += 1
            lp_status = lp_res.get("status")
            if lp_status == "INFEASIBLE":
                continue
            if lp_status != "SOLVED":
                incomplete_subproblem = True
                continue

            sol = [float(v) for v in lp_res["solution"]]
            # Reject false LP feasibility where artificial/Big-M tolerance violated explicit node branching bounds
            if any(sol[j] < node_lbs[j] - 1e-8 or sol[j] > node_ubs[j] + 1e-8 for j in range(n)):
                continue

            node_obj = float(lp_res["objective_value"])
            if best_sol is not None:
                if maximize and node_obj <= best_obj + 1e-8:
                    continue
                if not maximize and node_obj >= best_obj - 1e-8:
                    continue

            bvar = find_branch_var(sol)
            if bvar is None:
                # Candidate integer solution: round integer vars tightly and re-verify primal feasibility
                cand = [round(sol[j]) if j in int_set else sol[j] for j in range(n)]
                max_viol = max(
                    (sum(base_A[i][j] * cand[j] for j in range(n)) - base_b[i] for i in range(len(base_A))),
                    default=0.0,
                )
                if max_viol <= 1e-5 and all(node_lbs[j] - 1e-9 <= cand[j] <= node_ubs[j] + 1e-9 for j in range(n)):
                    cand_obj = sum(c_vec[j] * cand[j] for j in range(n))
                    if best_sol is None or (maximize and cand_obj > best_obj) or ((not maximize) and cand_obj < best_obj):
                        best_obj = cand_obj
                        best_sol = [float(v) for v in cand]
                    continue
                # Rounding near-integer LP solution violated scaled constraints: branch on sub-tol deviation > 1e-12
                bvar = max(
                    (j for j in sorted(int_set) if abs(sol[j] - round(sol[j])) > 1e-12),
                    key=lambda j: abs(sol[j] - round(sol[j])),
                    default=None,
                )
                if bvar is None:
                    continue

            val = sol[bvar]
            r_val = round(val)
            if abs(val - r_val) <= tol:
                if val < r_val:
                    floor_v = float(r_val - 1)
                    ceil_v = float(r_val)
                else:
                    floor_v = float(r_val)
                    ceil_v = float(r_val + 1)
            else:
                floor_v = float(math.floor(val))
                ceil_v = float(math.ceil(val))
                if ceil_v <= floor_v:
                    ceil_v = floor_v + 1.0

            # Branch left: x[bvar] <= floor_v ; Branch right: x[bvar] >= ceil_v (with domain tightening & cycle guard)
            for is_le, rhs in ((True, floor_v), (False, ceil_v)):
                new_lbs = list(node_lbs)
                new_ubs = list(node_ubs)
                if is_le:
                    if rhs >= node_ubs[bvar] - 1e-12:
                        continue
                    new_ubs[bvar] = rhs
                else:
                    if rhs <= node_lbs[bvar] + 1e-12:
                        continue
                    new_lbs[bvar] = rhs
                if new_lbs[bvar] > new_ubs[bvar] + 1e-9:
                    continue
                tie += 1
                heapq.heappush(
                    pq,
                    (-node_obj if maximize else node_obj, tie, extra_cons + ((bvar, is_le, rhs),), tuple(new_lbs), tuple(new_ubs), None),
                )

        if best_sol is None:
            status = "INFEASIBLE" if (not pq and not incomplete_subproblem) else "BUDGET_EXCEEDED"
            return {
                "status": status,
                "solution": None,
                "nodes_explored": nodes_explored,
                "root_lp_bound": round(root_bound, 9),
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        exhausted = bool(pq) or incomplete_subproblem
        final_sol = [int(round(best_sol[j])) if j in int_set else round(best_sol[j], 9) for j in range(n)]
        rel_gap = 0.0 if not exhausted else abs(root_bound - best_obj) / max(1.0, abs(best_obj))
        return {
            "status": "SOLVED" if not exhausted else "APPROXIMATE",
            "solution": final_sol,
            "objective_value": round(best_obj, 9),
            "root_lp_bound": round(root_bound, 9),
            "integrality_gap": round(rel_gap, 9),
            "optimality": "EXACT_GLOBAL_MILP" if not exhausted else "BOUNDED_INCUMBENT",
            "nodes_explored": nodes_explored,
            "solver": "branch_and_bound_simplex",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


def _mat_mul(A: List[List[float]], B: List[List[float]]) -> List[List[float]]:
    r, k, c = len(A), len(A[0]), len(B[0])
    out = [[0.0] * c for _ in range(r)]
    for i in range(r):
        ai = A[i]
        for mid in range(k):
            v = ai[mid]
            if v == 0.0:
                continue
            bm = B[mid]
            for j in range(c):
                out[i][j] += v * bm[j]
    return out


def _mat_T(A: List[List[float]]) -> List[List[float]]:
    r, c = len(A), len(A[0])
    return [[A[i][j] for i in range(r)] for j in range(c)]


def _lu_factor(
    A: Sequence[Sequence[float]],
    eps: float = 1e-11,
) -> Optional[Tuple[List[List[float]], List[int]]]:
    """Factor a square matrix once via Doolittle LU with partial pivoting."""
    n = len(A)
    if n == 0 or any(len(row) != n for row in A):
        return None
    lu = [[float(x) for x in row] for row in A]
    perm = list(range(n))
    for col in range(n):
        piv_row = col
        best = abs(lu[col][col])
        for r in range(col + 1, n):
            v = abs(lu[r][col])
            if v > best:
                best = v
                piv_row = r
        if best <= eps or not math.isfinite(best):
            return None
        if piv_row != col:
            lu[col], lu[piv_row] = lu[piv_row], lu[col]
            perm[col], perm[piv_row] = perm[piv_row], perm[col]
        pv = lu[col][col]
        row_c = lu[col]
        for r in range(col + 1, n):
            row_r = lu[r]
            factor = row_r[col] / pv
            row_r[col] = factor
            for c in range(col + 1, n):
                row_r[c] -= factor * row_c[c]
    return lu, perm


def _lu_solve(
    lu_state: Tuple[List[List[float]], List[int]],
    b: Sequence[float],
) -> List[float]:
    """Solve A x = b from a precomputed LU factorization."""
    lu, perm = lu_state
    n = len(lu)
    x = [float(b[perm[i]]) for i in range(n)]
    for i in range(n):
        row_i = lu[i]
        s = x[i]
        for j in range(i):
            s -= row_i[j] * x[j]
        x[i] = s
    for i in range(n - 1, -1, -1):
        row_i = lu[i]
        s = x[i]
        for j in range(i + 1, n):
            s -= row_i[j] * x[j]
        x[i] = s / row_i[i]
    return x


class AdaptiveKalmanFilter:
    """Linear-Gaussian State Space Kalman Filter with Joseph PSD update & NIS anomaly score."""

    def __init__(
        self,
        *,
        F: Sequence[Sequence[float]],
        H: Sequence[Sequence[float]],
        Q: Sequence[Sequence[float]],
        R: Sequence[Sequence[float]],
        x0: Sequence[float],
        P0: Sequence[Sequence[float]],
        anomaly_nis_threshold: float = 9.0,
        math_engine: Optional[MathEngine] = None,
    ) -> None:
        self.F = finite_matrix(F, label="F", require_non_empty=True, require_rect=True)
        self.H = finite_matrix(H, label="H", require_non_empty=True, require_rect=True)
        self.Q = finite_matrix(Q, label="Q", require_non_empty=True, require_rect=True)
        self.R = finite_matrix(R, label="R", require_non_empty=True, require_rect=True)
        self.x = finite_vector(x0, label="x0")
        self.P = finite_matrix(P0, label="P0", require_non_empty=True, require_rect=True)
        self.d = len(self.x)
        self.m = len(self.H)
        self.anomaly_threshold = float(anomaly_nis_threshold)
        self.math = math_engine or MathEngine()
        self.steps = 0

    def predict(self) -> List[float]:
        # x = F @ x
        x_new = [sum(self.F[i][j] * self.x[j] for j in range(self.d)) for i in range(self.d)]
        # P = F @ P @ F^T + Q
        fp = _mat_mul(self.F, self.P)
        p_new = _mat_mul(fp, _mat_T(self.F))
        for i in range(self.d):
            for j in range(self.d):
                p_new[i][j] += self.Q[i][j]
        self.x = x_new
        self.P = p_new
        return list(self.x)

    def step(
        self,
        observation: Sequence[float],
        *,
        reject_anomalies: bool = False,
    ) -> Dict[str, Any]:
        if len(observation) != self.m:
            raise ValueError(f"Expected observation dim {self.m}, got {len(observation)}.")
        try:
            z = finite_vector(observation, label="observation")
        except ValueError:
            return {
                "step": self.steps,
                "state": [round(v, 9) for v in self.x],
                "cov_trace": round(sum(self.P[i][i] for i in range(self.d)), 9),
                "nis": 0.0,
                "anomaly_detected": True,
                "update_rejected": True,
                "reason": "non_finite_observation",
                "is_authorization_grant": False,
            }

        self.predict()
        self.steps += 1

        # Innovation y = z - H x
        hx = [sum(self.H[i][j] * self.x[j] for j in range(self.d)) for i in range(self.m)]
        y = [z[i] - hx[i] for i in range(self.m)]

        # Innovation covariance S = H P H^T + R
        hp = _mat_mul(self.H, self.P)
        S = _mat_mul(hp, _mat_T(self.H))
        for i in range(self.m):
            for j in range(self.m):
                S[i][j] += self.R[i][j]

        # Factor S once and reuse across NIS and all d rows of Kalman gain K
        y_max = max((abs(v) for v in y), default=0.0)
        lu_state = _lu_factor(S)
        if lu_state is None:
            nis = 1e6
        else:
            if y_max > 1e100:
                y_unit = [v / y_max for v in y]
                s_inv_y_u = _lu_solve(lu_state, y_unit)
                q_u = max(0.0, sum(y_unit[i] * s_inv_y_u[i] for i in range(self.m)))
                nis_raw = q_u * y_max * y_max if (y_max <= 1e150 and math.isfinite(q_u)) else 1e18
            else:
                s_inv_y = _lu_solve(lu_state, y)
                nis_raw = sum(y[i] * s_inv_y[i] for i in range(self.m))
            nis = min(1e18, max(0.0, nis_raw)) if math.isfinite(nis_raw) else 1e18

        is_anomaly = nis > self.anomaly_threshold
        if reject_anomalies and is_anomaly:
            return {
                "step": self.steps,
                "state": [round(v, 9) for v in self.x],
                "cov_trace": round(sum(self.P[i][i] for i in range(self.d)), 9),
                "nis": round(nis, 6),
                "anomaly_detected": True,
                "update_rejected": True,
                "is_authorization_grant": False,
            }

        # Kalman Gain K = P H^T S^{-1} => row i of K solves S * col = (P H^T)[i]
        p_ht = _mat_mul(self.P, _mat_T(self.H))  # d x m
        if lu_state is not None:
            K: List[List[float]] = [_lu_solve(lu_state, p_ht[row_idx]) for row_idx in range(self.d)]
        else:
            K = [[0.0] * self.m for _ in range(self.d)]

        cand_x = [self.x[i] + sum(K[i][j] * y[j] for j in range(self.m)) for i in range(self.d)]
        if not all(math.isfinite(v) for v in cand_x):
            return {
                "step": self.steps,
                "state": [round(v, 9) for v in self.x],
                "cov_trace": round(sum(self.P[i][i] for i in range(self.d)), 9),
                "nis": round(nis, 6),
                "anomaly_detected": True,
                "update_rejected": True,
                "reason": "non_finite_state_update",
                "is_authorization_grant": False,
            }

        # Joseph stabilized covariance update: P = (I - K H) P (I - K H)^T + K R K^T
        kh = _mat_mul(K, self.H)
        ikh = [[(1.0 if i == j else 0.0) - kh[i][j] for j in range(self.d)] for i in range(self.d)]
        term1 = _mat_mul(_mat_mul(ikh, self.P), _mat_T(ikh))
        term2 = _mat_mul(_mat_mul(K, self.R), _mat_T(K))
        cand_P = [[0.5 * ((term1[i][j] + term2[i][j]) + (term1[j][i] + term2[j][i])) for j in range(self.d)] for i in range(self.d)]
        if not all(math.isfinite(v) for row in cand_P for v in row):
            return {
                "step": self.steps,
                "state": [round(v, 9) for v in self.x],
                "cov_trace": round(sum(self.P[i][i] for i in range(self.d)), 9),
                "nis": round(nis, 6),
                "anomaly_detected": True,
                "update_rejected": True,
                "reason": "non_finite_covariance_update",
                "is_authorization_grant": False,
            }
        self.x = cand_x
        self.P = cand_P

        return {
            "step": self.steps,
            "state": [round(v, 9) for v in self.x],
            "cov_trace": round(sum(self.P[i][i] for i in range(self.d)), 9),
            "nis": round(nis, 6),
            "anomaly_detected": is_anomaly,
            "update_rejected": False,
            "is_authorization_grant": False,
        }


class ExpectationMaximizationGMM:
    """Unsupervised diagonal-covariance Gaussian Mixture Clustering with BIC selection."""

    @staticmethod
    def _fit_k(
        X: List[List[float]], k: int, max_iter: int = 40, reg_var: float = 1e-4
    ) -> Dict[str, Any]:
        n = len(X)
        d = len(X[0])
        g_means = [sum(X[i][j] / float(n) for i in range(n)) for j in range(d)]
        centered = [[X[i][j] - g_means[j] for j in range(d)] for i in range(n)]
        max_abs = max((abs(centered[i][j]) for i in range(n) for j in range(d)), default=0.0)
        f_scale = max_abs if (math.isfinite(max_abs) and max_abs > 1e60) else 1.0
        X_w = [[centered[i][j] / f_scale for j in range(d)] for i in range(n)]
        # Deterministic farthest-first seeding for centroids (overflow-safe centered coords)
        centers: List[List[float]] = [list(X_w[0])]
        while len(centers) < k:
            best_pt = X_w[0]
            best_dist = -1.0
            for pt in X_w:
                d_min = min(sum((pt[j] - c[j]) ** 2 for j in range(d)) for c in centers)
                if d_min > best_dist:
                    best_dist = d_min
                    best_pt = pt
            centers.append(list(best_pt))

        w_means = [sum(X_w[i][j] for i in range(n)) / float(n) for j in range(d)]
        g_vars = [max(reg_var, sum((X_w[i][j] - w_means[j]) ** 2 for i in range(n)) / float(n)) for j in range(d)]
        variances: List[List[float]] = [list(g_vars) for _ in range(k)]
        weights: List[float] = [1.0 / float(k)] * k

        prev_ll = float("-inf")
        resp = [[0.0] * k for _ in range(n)]
        ll = float("-inf")

        for _ in range(max_iter):
            # E-step: log-sum-exp stabilized responsibilities
            ll = 0.0
            for i, x in enumerate(X_w):
                log_p = []
                for c_idx in range(k):
                    lp = math.log(max(1e-12, weights[c_idx]))
                    mu = centers[c_idx]
                    var = variances[c_idx]
                    for j in range(d):
                        v = max(reg_var, var[j])
                        lp -= 0.5 * (math.log(2.0 * math.pi * v) + ((x[j] - mu[j]) ** 2) / v)
                    log_p.append(lp)
                m_lp = max(log_p)
                exps = [math.exp(lp - m_lp) for lp in log_p]
                s_exp = sum(exps)
                ll += m_lp + math.log(max(1e-15, s_exp))
                for c_idx in range(k):
                    resp[i][c_idx] = exps[c_idx] / s_exp

            if abs(ll - prev_ll) < 1e-6:
                break
            prev_ll = ll

            # M-step
            for c_idx in range(k):
                nk = sum(resp[i][c_idx] for i in range(n))
                if nk <= 1e-8:
                    weights[c_idx] = 1e-4
                    continue
                weights[c_idx] = nk / float(n)
                new_mu = [sum(resp[i][c_idx] * X_w[i][j] for i in range(n)) / nk for j in range(d)]
                new_var = [
                    max(reg_var, sum(resp[i][c_idx] * ((X_w[i][j] - new_mu[j]) ** 2) for i in range(n)) / nk)
                    for j in range(d)
                ]
                centers[c_idx] = new_mu
                variances[c_idx] = new_var
            tot_w = sum(weights)
            weights = [w / tot_w for w in weights]

        num_params = (k - 1) + 2 * k * d
        bic = -2.0 * ll + float(num_params) * math.log(float(n))
        labels = [max(range(k), key=lambda c_idx: resp[i][c_idx]) for i in range(n)]
        unscaled_means = [[g_means[j] + c[j] * f_scale for j in range(d)] for c in centers]
        unscaled_vars = [
            [(var[j] * f_scale * f_scale) if (f_scale <= 1e150 or math.isfinite(var[j] * f_scale * f_scale)) else float("inf") for j in range(d)]
            for var in variances
        ]
        if any(not math.isfinite(v) for row in unscaled_vars for v in row):
            import sys

            fmax = sys.float_info.max
            unscaled_vars = [[v if math.isfinite(v) else fmax for v in row] for row in unscaled_vars]
        return {
            "k": k,
            "log_likelihood": round(ll, 6),
            "bic": round(bic, 6),
            "weights": [round(w, 6) for w in weights],
            "means": [[round(v, 6) for v in c] for c in unscaled_means],
            "variances": [[round(v, 6) for v in var] for var in unscaled_vars],
            "labels": labels,
        }

    @classmethod
    def fit_auto(
        cls,
        X: Sequence[Sequence[float]],
        *,
        k_min: int = 1,
        k_max: int = 4,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(X)
        if n < 2 or len(X[0]) == 0:
            return {"fitted": False, "reason": "insufficient_samples", "is_authorization_grant": False}
        try:
            X_f = finite_matrix(X, label="X", require_non_empty=True, require_rect=True)
        except ValueError:
            return {"fitted": False, "reason": "non_finite_gmm_input", "is_authorization_grant": False}
        lo_k = max(1, int(k_min))
        hi_k = min(n, max(lo_k, int(k_max)))
        if lo_k > hi_k:
            return {"fitted": False, "reason": "k_min_exceeds_sample_count", "is_authorization_grant": False}
        models = [cls._fit_k(X_f, k) for k in range(lo_k, hi_k + 1)]
        best = min(models, key=lambda m: m["bic"])
        return {
            "fitted": True,
            "best_k": best["k"],
            "best_model": best,
            "bic_by_k": {m["k"]: m["bic"] for m in models},
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
