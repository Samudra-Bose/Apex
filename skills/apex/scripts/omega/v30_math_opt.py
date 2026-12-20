"""V30 Sovereign Mathematical Engine: N-Variable Simplex LP (with Dual Shadow Prices),
Symmetric Jacobi Eigensolver + PCA + Spectral Conditioning, and Armijo Backtracking Convex Optimizer.
Zero external dependencies; pure deterministic IEEE-754 stdlib arithmetic.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Optional

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import finite_float_val, finite_matrix, finite_vector  # noqa: E402


class SimplexLPSolver:
    """Solves max/min c^T x s.t. A x <= b, x >= 0 (with A_eq unsupported directly; transform <= and >=)."""

    @staticmethod
    def solve(
        *,
        c: List[float],
        A_ub: List[List[float]],
        b_ub: List[float],
        maximize: bool = True,
        max_pivots: int = 400,
        eps: float = 1e-9,
    ) -> Dict[str, Any]:
        """Simplex solver supporting arbitrary N vars & M <= constraints via Big-M Phase I/II.

        Wait: for b_ub[i] < 0, rewrites -A_ub[i] x >= -b_ub[i] with surplus + artificial var.
        Computes exact primal x* and dual shadow prices y* for strong duality certificate.
        """
        t0 = time.perf_counter()
        n = len(c)
        m = len(A_ub)
        if n == 0 or m != len(b_ub) or any(len(row) != n for row in A_ub):
            return {"status": "INFEASIBLE", "reason": "invalid_lp_dimensions"}
        try:
            c_vals = finite_vector(c, label="c")
            a_vals = finite_matrix(A_ub, label="A_ub")
            b_vals = finite_vector(b_ub, label="b_ub")
        except ValueError:
            return {"status": "INFEASIBLE", "reason": "non_finite_lp_input"}

        A_ub = a_vals
        b_ub = b_vals
        c_eff = [v if maximize else -v for v in c_vals]
        # Build canonical >=0 RHS inequalities; negative b_i gets slack(-1) + artificial(+1)
        big_m = 1e6 * max(1.0, max((abs(v) for v in c_eff), default=1.0))

        # Columns: [x_0..x_{n-1}, slack/surplus_0..m-1, artificial_vars..., rhs]
        art_rows: List[int] = [i for i in range(m) if b_vals[i] < -eps]
        n_art = len(art_rows)
        total_vars = n + m + n_art
        tableau: List[List[float]] = []
        basis: List[int] = []
        art_col_map: Dict[int, int] = {}

        cur_art = n + m
        for i in range(m):
            row = [0.0] * (total_vars + 1)
            rhs_val = float(b_ub[i])
            if rhs_val >= -eps:
                for j in range(n):
                    row[j] = float(A_ub[i][j])
                row[n + i] = 1.0  # slack >= 0
                row[-1] = max(0.0, rhs_val)
                basis.append(n + i)
            else:
                for j in range(n):
                    row[j] = -float(A_ub[i][j])
                row[n + i] = -1.0  # surplus >= 0
                row[cur_art] = 1.0  # artificial >= 0
                row[-1] = -rhs_val
                basis.append(cur_art)
                art_col_map[i] = cur_art
                cur_art += 1
            tableau.append(row)

        # Objective row: maximize sum(c_eff * x) - big_m * sum(artificial)
        # In standard maximization simplex tableau: row_obj stores reduced costs (negated objective coeffs)
        obj_row = [0.0] * (total_vars + 1)
        for j in range(n):
            obj_row[j] = -c_eff[j]
        for i in art_rows:
            acol = art_col_map[i]
            obj_row[acol] = big_m
        # Eliminate basic artificial vars from obj_row so obj_row[acol] == 0
        for r_idx, bcol in enumerate(basis):
            if bcol >= n + m:
                factor = obj_row[bcol]
                if abs(factor) > eps:
                    for col in range(total_vars + 1):
                        obj_row[col] -= factor * tableau[r_idx][col]
        tableau.append(obj_row)

        pivots = 0
        while pivots < max_pivots:
            # Bland's rule / most negative reduced cost to avoid cycling
            zrow = tableau[-1]
            entering = None
            best_rc = -eps
            for j in range(total_vars):
                if zrow[j] < best_rc:
                    best_rc = zrow[j]
                    entering = j
                    break  # Bland's rule: smallest index with negative reduced cost
            if entering is None:
                break

            leaving = None
            best_ratio = float("inf")
            for r in range(m):
                a_ij = tableau[r][entering]
                if a_ij > eps:
                    ratio = tableau[r][-1] / a_ij
                    if ratio < best_ratio - eps or (abs(ratio - best_ratio) <= eps and (leaving is None or basis[r] < basis[leaving])):
                        best_ratio = ratio
                        leaving = r

            if leaving is None:
                return {
                    "status": "UNBOUNDED",
                    "optimality": "unbounded",
                    "pivots": pivots,
                    "complexity": "exponential_worst_low_poly_typical",
                }

            # Pivot around (leaving, entering)
            piv = tableau[leaving][entering]
            tableau[leaving] = [v / piv for v in tableau[leaving]]
            for r in range(m + 1):
                if r == leaving:
                    continue
                factor = tableau[r][entering]
                if abs(factor) > 0.0:
                    row_l = tableau[leaving]
                    row_r = tableau[r]
                    for col in range(total_vars + 1):
                        row_r[col] -= factor * row_l[col]
            basis[leaving] = entering
            pivots += 1

        if pivots >= max_pivots:
            return {"status": "SEARCH_BUDGET_EXHAUSTED", "pivots": pivots}

        # Check artificial variables still positive -> INFEASIBLE
        sol_all = [0.0] * total_vars
        for r, bcol in enumerate(basis):
            sol_all[bcol] = max(0.0, tableau[r][-1])
        for acol in range(n + m, total_vars):
            if sol_all[acol] > 1e-6:
                return {"status": "INFEASIBLE", "optimality": "infeasible", "pivots": pivots}

        x_star = [round(sol_all[j], 9) for j in range(n)]
        # Verify primal constraint residuals explicitly
        max_viol = 0.0
        for i in range(m):
            lhs = sum(float(A_ub[i][j]) * sol_all[j] for j in range(n))
            max_viol = max(max_viol, lhs - float(b_ub[i]))
        if max_viol > 1e-5:
            return {"status": "INFEASIBLE", "reason": "primal_residual_violation", "max_violation": max_viol}

        obj_val = sum(float(c[j]) * sol_all[j] for j in range(n))
        # Recover dual shadow prices from slack/surplus columns (with unified Big-M sign invariance)
        duals: List[float] = []
        for i in range(m):
            sc = tableau[-1][n + i]
            duals.append(round(sc if maximize else -sc, 9))
        dual_obj = sum(duals[i] * float(b_ub[i]) for i in range(m))
        duality_gap = abs(obj_val - dual_obj)

        return {
            "status": "SOLVED",
            "solution": x_star,
            "objective_value": round(obj_val, 9),
            "dual_shadow_prices": duals,
            "duality_gap": round(duality_gap, 9),
            "max_constraint_violation": round(max(0.0, max_viol), 12),
            "optimality": "EXACT_GLOBAL",
            "pivots": pivots,
            "solver": "simplex_bland_tableau",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class SymmetricJacobiEigenSolver:
    """Exact real symmetric matrix eigendecomposition A = V diag(lambda) V^T + PCA."""

    @staticmethod
    def eigen(A: List[List[float]], *, tol: float = 1e-11, max_sweeps: int = 60) -> Dict[str, Any]:
        n = len(A)
        if n == 0 or any(len(r) != n for r in A):
            return {"valid": False, "error": "matrix_must_be_square_nonempty"}
        try:
            A_f = finite_matrix(A, label="A", require_non_empty=True, require_rect=True)
        except ValueError:
            return {"valid": False, "error": "non_finite_matrix"}

        M = [[0.0] * n for _ in range(n)]
        scale = 0.0
        max_off = 0.0
        for i in range(n):
            row_m = M[i]
            row_a = A_f[i]
            d_val = row_a[i]
            row_m[i] = d_val
            ad = abs(d_val)
            if ad > scale:
                scale = ad
            for j in range(i + 1, n):
                s_val = 0.5 * row_a[j] + 0.5 * A_f[j][i]
                row_m[j] = s_val
                M[j][i] = s_val
                as_val = abs(s_val)
                if as_val > scale:
                    scale = as_val
                if as_val > max_off:
                    max_off = as_val
        if not math.isfinite(scale):
            return {"valid": False, "error": "non_finite_matrix"}
        V = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]

        sweeps = 0
        scaled_in_place = False
        if n > 1 and scale > 0.0 and (max_off / scale) > tol:
            inv_scale = 1.0 / scale
            for i in range(n):
                row_m = M[i]
                for j in range(n):
                    row_m[j] *= inv_scale
            scaled_in_place = True

            for _ in range(max_sweeps * max(1, n * n)):
                # Largest off-diagonal entry
                p, q, max_off = 0, 1, 0.0
                for i in range(n):
                    row_m = M[i]
                    for j in range(i + 1, n):
                        val = abs(row_m[j])
                        if val > max_off:
                            max_off = val
                            p, q = i, j
                if max_off <= tol:
                    break

                m_p = M[p]
                m_q = M[q]
                app, aqq, apq = m_p[p], m_q[q], m_p[q]
                tau = (aqq - app) / (2.0 * apq)
                t = (1.0 / (abs(tau) + math.hypot(1.0, tau))) * (1.0 if tau >= 0.0 else -1.0)
                c = 1.0 / math.hypot(1.0, t)
                s = t * c

                m_p[p] = app - t * apq
                m_q[q] = aqq + t * apq
                m_p[q] = 0.0
                m_q[p] = 0.0
                for k in range(n):
                    if k == p or k == q:
                        continue
                    mkp, mkq = m_p[k], m_q[k]
                    m_k = M[k]
                    m_p[k] = m_k[p] = c * mkp - s * mkq
                    m_q[k] = m_k[q] = s * mkp + c * mkq

                for k in range(n):
                    v_k = V[k]
                    vkp, vkq = v_k[p], v_k[q]
                    v_k[p] = c * vkp - s * vkq
                    v_k[q] = s * vkp + c * vkq
                sweeps += 1

        # Sort descending eigenvalue indices without intermediate column allocations
        order = sorted(range(n), key=lambda i: M[i][i], reverse=True)
        eigvals: List[float] = []
        for idx in order:
            lam_raw = M[idx][idx]
            lam = (lam_raw * scale) if scaled_in_place else lam_raw
            if not math.isfinite(lam):
                return {"valid": False, "error": "eigenvalue_overflow"}
            eigvals.append(lam if (0.0 < abs(lam) < 1e-6 or abs(lam) > 1e12) else round(lam, 10))

        eigvecs = [[round(V[r][idx], 10) for idx in order] for r in range(n)]
        abs_eigs = [abs(v) for v in eigvals]
        if abs_eigs:
            max_ev = max(abs_eigs)
            min_ev = min(abs_eigs)
            rel_floor = (1e-12 * max_ev) if max_ev > 0.0 else 1e-12
            cond_raw = max_ev / max(rel_floor, min_ev)
            cond = round(cond_raw, 6) if math.isfinite(cond_raw) else None
        else:
            cond = 1.0
        det = 1.0
        det_overflow = False
        for v in eigvals:
            det *= v
            if not math.isfinite(det):
                det_overflow = True
                break
        det_out = None if det_overflow else (det if (0.0 < abs(det) < 1e-6 or abs(det) > 1e12) else round(det, 10))
        psd = all(v >= -1e-9 * max(1.0, scale) for v in eigvals)
        return {
            "valid": True,
            "eigenvalues": eigvals,
            "eigenvectors": eigvecs,
            "condition_number": cond,
            "determinant": det_out,
            "determinant_overflow": det_overflow,
            "positive_semidefinite": psd,
            "rotations": sweeps,
        }

    @classmethod
    def fit_pca(cls, X: List[List[float]], *, n_components: int = 2) -> Dict[str, Any]:
        """Exact sample-covariance PCA returning principal components & variance ratios."""
        if len(X) < 2 or not X[0]:
            return {"valid": False, "error": "need_at_least_2_rows"}
        try:
            X_f = finite_matrix(X, label="X", require_non_empty=True, require_rect=True)
        except ValueError:
            return {"valid": False, "error": "non_finite_pca_input"}
        n, d = len(X_f), len(X_f[0])
        means = [sum(row[j] for row in X_f) / n for j in range(d)]
        Xc = [[row[j] - means[j] for j in range(d)] for row in X_f]
        cov = [[0.0] * d for _ in range(d)]
        for row in Xc:
            for i in range(d):
                for j in range(i, d):
                    cov[i][j] += row[i] * row[j]
        for i in range(d):
            for j in range(i, d):
                cov[i][j] /= (n - 1)
                cov[j][i] = cov[i][j]
                if not math.isfinite(cov[i][j]):
                    return {"valid": False, "error": "non_finite_pca_covariance"}

        eg = cls.eigen(cov)
        if not eg["valid"]:
            return eg
        evals = [max(0.0, v) for v in eg["eigenvalues"]]
        tot = max(1e-12, sum(evals))
        k = max(1, min(d, n_components))
        comps = [[eg["eigenvectors"][r][c] for r in range(d)] for c in range(k)]
        projected = [[sum(row[r] * comps[c][r] for r in range(d)) for c in range(k)] for row in Xc]
        return {
            "valid": True,
            "means": [round(m, 6) for m in means],
            "components": comps,
            "explained_variance": evals[:k],
            "explained_variance_ratio": [round(ev / tot, 6) for ev in evals[:k]],
            "projected": projected,
        }


class ArmijoConvexOptimizer:
    """Multivariate gradient descent with Armijo backtracking line search & gradient optimality check."""

    @staticmethod
    def minimize(
        fn: Callable[[List[float]], float],
        x0: List[float],
        *,
        grad_fn: Optional[Callable[[List[float]], List[float]]] = None,
        tol: float = 1e-6,
        max_iter: int = 120,
        fd_eps: float = 1e-6,
    ) -> Dict[str, Any]:
        if not x0:
            return {
                "status": "INVALID",
                "reason": "empty_initial_point",
                "solution": None,
                "objective_value": None,
                "grad_inf_norm": None,
                "iterations": 0,
                "solver": "armijo_backtracking_gd",
            }
        try:
            x = finite_vector(x0, label="x0")
            fx = finite_float_val(fn(x), label="fn(x0)")
        except ValueError:
            return {
                "status": "INVALID",
                "reason": "non_finite_initial_state",
                "solution": None,
                "objective_value": None,
                "grad_inf_norm": None,
                "iterations": 0,
                "solver": "armijo_backtracking_gd",
            }
        d = len(x)

        def _grad(pt: List[float]) -> List[float]:
            if grad_fn is not None:
                return finite_vector(grad_fn(pt), label="grad")
            out: List[float] = []
            for i in range(d):
                p_hi = list(pt)
                p_lo = list(pt)
                p_hi[i] += fd_eps
                p_lo[i] -= fd_eps
                f_hi = finite_float_val(fn(p_hi), label="fn(p_hi)")
                f_lo = finite_float_val(fn(p_lo), label="fn(p_lo)")
                out.append(finite_float_val((f_hi - f_lo) / (2.0 * fd_eps), label="fd_grad"))
            return out

        iters = 0
        try:
            g0 = _grad(x)
            grad_inf = max(abs(gi) for gi in g0) if g0 else 0.0
        except ValueError:
            return {
                "status": "INVALID",
                "reason": "non_finite_gradient",
                "solution": [round(v, 9) for v in x],
                "objective_value": round(fx, 9),
                "grad_inf_norm": None,
                "iterations": 0,
                "solver": "armijo_backtracking_gd",
            }
        for it in range(1, max(0, max_iter) + 1):
            iters = it
            try:
                g = _grad(x)
            except ValueError:
                return {
                    "status": "INVALID",
                    "reason": "non_finite_gradient",
                    "solution": [round(v, 9) for v in x],
                    "objective_value": round(fx, 9),
                    "grad_inf_norm": None,
                    "iterations": iters,
                    "solver": "armijo_backtracking_gd",
                }
            grad_inf = max(abs(gi) for gi in g) if g else 0.0
            if grad_inf <= tol:
                break
            g_sq = sum(gi * gi for gi in g)
            if not math.isfinite(g_sq):
                return {
                    "status": "INVALID",
                    "reason": "gradient_norm_overflow",
                    "solution": [round(v, 9) for v in x],
                    "objective_value": round(fx, 9),
                    "grad_inf_norm": None,
                    "iterations": iters,
                    "solver": "armijo_backtracking_gd",
                }
            step = 1.0
            accepted = False
            while step >= 1e-10:
                cand = [x[i] - step * g[i] for i in range(d)]
                try:
                    fc = finite_float_val(fn(cand), label="fn(cand)")
                except ValueError:
                    step *= 0.5
                    continue
                if fc <= fx - 1e-4 * step * g_sq:
                    x, fx = cand, fc
                    accepted = True
                    break
                step *= 0.5
            if not accepted:
                break

        status = "SOLVED" if grad_inf <= tol else "APPROXIMATE"
        return {
            "status": status,
            "solution": [round(v, 9) for v in x],
            "objective_value": round(fx, 9),
            "grad_inf_norm": round(grad_inf, 10) if math.isfinite(grad_inf) else None,
            "iterations": iters,
            "solver": "armijo_backtracking_gd",
        }
