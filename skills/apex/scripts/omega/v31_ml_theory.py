"""V31 Expert Machine Learning & Constrained Mathematical Optimization Engine.

Implements zero-dependency numerical & statistical algorithms:
1. ConstrainedLBFGSOptimizer: Limited-Memory BFGS (Two-Loop Recursion + Strong Curvature
   Guard) paired with Hestenes-Powell-Rockafellar Augmented Lagrangian for general smooth
   equality/inequality constrained optimization and KKT residual verification.
2. SparseSymbolicRegressor: Sequential Thresholded Least Squares (STLSQ / L0-BIC + K-Fold CV)
   symbolic equation discovery over polynomial & trigonometric dictionaries via MathEngine.
3. SplitConformalCalibrator: Distribution-free finite-sample conformal prediction intervals
   (constant and locally normalized adaptive conformal calibration).
4. PageHinkleyDriftMonitor: Sequential distribution-shift detector over residual streams.
"""
from __future__ import annotations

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


class ConstrainedLBFGSOptimizer:
    """Two-Loop L-BFGS + Hestenes-Powell Augmented Lagrangian solver for constrained NLP."""

    @classmethod
    def _lbfgs_unconstrained(
        cls,
        fn: Callable[[List[float]], float],
        x0: Sequence[float],
        *,
        grad_fn: Optional[Callable[[List[float]], Sequence[float]]] = None,
        max_iter: int = 120,
        tol: float = 1e-7,
        history_m: int = 10,
    ) -> Tuple[List[float], float, float, int, int]:
        x = finite_vector(x0, label="x0")
        n = len(x)
        f_evals = 0

        def eval_f(pt: List[float]) -> float:
            nonlocal f_evals
            f_evals += 1
            return float(fn(pt))

        def eval_g(pt: List[float]) -> List[float]:
            if grad_fn is not None:
                return finite_vector(grad_fn(pt), label="grad")
            nonlocal f_evals
            f_evals += 2 * n
            g_out = [0.0] * n
            for i in range(n):
                h = 1e-6 * max(1.0, abs(pt[i]))
                xp = list(pt)
                xm = list(pt)
                xp[i] += h
                xm[i] -= h
                f_hi = finite_float_val(fn(xp), label="fn(xp)")
                f_lo = finite_float_val(fn(xm), label="fn(xm)")
                g_out[i] = finite_float_val((f_hi - f_lo) / (2.0 * h), label="fd_grad")
            return g_out

        fx = finite_float_val(eval_f(x), label="fn(x0)")
        gx = eval_g(x)
        s_hist: List[List[float]] = []
        y_hist: List[List[float]] = []
        rho_hist: List[float] = []

        c1 = 1e-4
        iters = 0
        for iters in range(1, max_iter + 1):
            gnorm = math.sqrt(sum(gi * gi for gi in gx))
            if gnorm <= tol:
                break

            # Two-loop L-BFGS recursion for p = -H_k g_k
            q = list(gx)
            m = len(s_hist)
            alphas = [0.0] * m
            for i in range(m - 1, -1, -1):
                alphas[i] = rho_hist[i] * sum(s_hist[i][j] * q[j] for j in range(n))
                for j in range(n):
                    q[j] -= alphas[i] * y_hist[i][j]

            if m > 0:
                sy = sum(s_hist[-1][j] * y_hist[-1][j] for j in range(n))
                yy = sum(y_hist[-1][j] * y_hist[-1][j] for j in range(n))
                gamma = sy / yy if yy > 1e-18 else 1.0
                gamma = max(1e-6, min(1e6, gamma))
            else:
                gamma = 1.0 / max(1.0, gnorm)

            r = [gamma * q[j] for j in range(n)]
            for i in range(m):
                beta = rho_hist[i] * sum(y_hist[i][j] * r[j] for j in range(n))
                diff = alphas[i] - beta
                for j in range(n):
                    r[j] += s_hist[i][j] * diff

            p = [-r[j] for j in range(n)]
            slope = sum(gx[j] * p[j] for j in range(n))
            if not math.isfinite(slope) or slope >= -1e-14:
                # Reset history and fall back safely to steepest descent
                s_hist.clear()
                y_hist.clear()
                rho_hist.clear()
                p = [-gx[j] for j in range(n)]
                slope = -gnorm * gnorm

            step = 1.0
            accepted_step = False
            x_new = x
            fx_new = fx
            for _ in range(32):
                cand = [x[j] + step * p[j] for j in range(n)]
                if not all(math.isfinite(v) for v in cand):
                    step *= 0.5
                    continue
                fc = eval_f(cand)
                if math.isfinite(fc) and fc <= fx + c1 * step * slope:
                    x_new = cand
                    fx_new = fc
                    accepted_step = True
                    break
                step *= 0.5

            if not accepted_step:
                break

            gx_new = eval_g(x_new)
            s = [x_new[j] - x[j] for j in range(n)]
            y = [gx_new[j] - gx[j] for j in range(n)]
            sy_new = sum(s[j] * y[j] for j in range(n))
            snorm2 = sum(s[j] * s[j] for j in range(n))

            if sy_new > 1e-12 * max(1e-12, snorm2):
                s_hist.append(s)
                y_hist.append(y)
                rho_hist.append(1.0 / sy_new)
                if len(s_hist) > history_m:
                    s_hist.pop(0)
                    y_hist.pop(0)
                    rho_hist.pop(0)

            x = x_new
            fx = fx_new
            gx = gx_new

        final_gnorm = math.sqrt(sum(gi * gi for gi in gx))
        return x, fx, final_gnorm, iters, f_evals

    @classmethod
    def minimize(
        cls,
        fn: Callable[[List[float]], float],
        x0: Sequence[float],
        *,
        grad_fn: Optional[Callable[[List[float]], Sequence[float]]] = None,
        ineq_constraints: Optional[Sequence[Callable[[List[float]], float]]] = None,
        eq_constraints: Optional[Sequence[Callable[[List[float]], float]]] = None,
        max_iter: int = 120,
        outer_iters: int = 12,
        tol: float = 1e-6,
        constraint_tol: float = 1e-4,
    ) -> Dict[str, Any]:
        """Minimize fn(x) s.t. g_i(x) <= 0 and h_j(x) = 0 using L-BFGS + Augmented Lagrangian."""
        t0 = time.perf_counter()
        if not x0:
            return {"status": "INVALID", "reason": "empty_initial_point", "is_authorization_grant": False}

        ineqs = list(ineq_constraints or [])
        eqs = list(eq_constraints or [])
        try:
            x = finite_vector(x0, label="x0")
        except ValueError:
            return {"status": "INVALID", "reason": "non_finite_initial_point", "solution": None, "is_authorization_grant": False}

        if not ineqs and not eqs:
            try:
                x_opt, f_opt, gnorm, iters, f_evals = cls._lbfgs_unconstrained(
                    fn, x, grad_fn=grad_fn, max_iter=max_iter, tol=tol
                )
            except ValueError:
                return {
                    "status": "INVALID",
                    "reason": "non_finite_objective_or_gradient",
                    "solution": None,
                    "objective_value": None,
                    "grad_norm": None,
                    "max_constraint_violation": 0.0,
                    "solver": "lbfgs_two_loop",
                    "is_authorization_grant": False,
                }
            return {
                "status": "SOLVED" if gnorm <= tol else "APPROXIMATE",
                "solution": [round(v, 9) for v in x_opt],
                "objective_value": round(f_opt, 9),
                "grad_norm": round(gnorm, 12),
                "max_constraint_violation": 0.0,
                "iterations": iters,
                "function_evaluations": f_evals,
                "solver": "lbfgs_two_loop",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # Augmented Lagrangian multiplier loop
        lambdas = [0.0] * len(ineqs)
        nus = [0.0] * len(eqs)
        rho = 2.0
        total_evals = 0
        total_iters = 0
        final_gnorm = 0.0
        max_viol = 0.0

        for outer in range(1, max(2, outer_iters) + 1):
            def aug_lagrangian(pt: List[float]) -> float:
                val = finite_float_val(fn(pt), label="fn(pt)")
                for idx, g_fn in enumerate(ineqs):
                    gv = finite_float_val(g_fn(pt), label="ineq")
                    pos = max(0.0, lambdas[idx] + rho * gv)
                    val += 0.5 / rho * (pos * pos - lambdas[idx] * lambdas[idx])
                for idx, h_fn in enumerate(eqs):
                    hv = finite_float_val(h_fn(pt), label="eq")
                    val += nus[idx] * hv + 0.5 * rho * hv * hv
                return val

            inner_cap = max(1, int(max_iter)) if max_iter < 30 else max(30, int(max_iter) // 2)
            try:
                x, _, final_gnorm, inner_it, ev = cls._lbfgs_unconstrained(
                    aug_lagrangian, x, max_iter=inner_cap, tol=max(tol, 1e-6)
                )
            except ValueError:
                return {
                    "status": "INVALID",
                    "reason": "non_finite_augmented_lagrangian",
                    "solution": None,
                    "objective_value": None,
                    "solver": "lbfgs_augmented_lagrangian",
                    "is_authorization_grant": False,
                }
            total_evals += ev
            total_iters += inner_it

            viol_ineq = [max(0.0, finite_float_val(g_fn(x), label="ineq")) for g_fn in ineqs]
            viol_eq = [abs(finite_float_val(h_fn(x), label="eq")) for h_fn in eqs]
            max_viol = max(viol_ineq + viol_eq, default=0.0)

            for idx, g_fn in enumerate(ineqs):
                lambdas[idx] = max(0.0, lambdas[idx] + rho * float(g_fn(x)))
            for idx, h_fn in enumerate(eqs):
                nus[idx] = nus[idx] + rho * float(h_fn(x))

            if max_viol <= constraint_tol and final_gnorm <= max(tol * 10.0, 1e-4):
                break
            rho = min(1e6, rho * 3.0)

        f_val = finite_float_val(fn(x), label="fn(x)")
        feasible = max_viol <= constraint_tol
        stationary = final_gnorm <= max(tol * 20.0, 1e-3)
        if not feasible:
            status = "INFEASIBLE_OR_UNCONVERGED"
        elif stationary:
            status = "SOLVED"
        else:
            status = "APPROXIMATE"
        return {
            "status": status,
            "feasible": feasible,
            "stationary": stationary,
            "solution": [round(v, 9) for v in x],
            "objective_value": round(f_val, 9),
            "lagrangian_grad_norm": round(final_gnorm, 12),
            "max_constraint_violation": round(max_viol, 12),
            "ineq_multipliers": [round(v, 6) for v in lambdas],
            "eq_multipliers": [round(v, 6) for v in nus],
            "iterations": total_iters,
            "function_evaluations": total_evals,
            "solver": "lbfgs_augmented_lagrangian",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class SparseSymbolicRegressor:
    """Discovers parsimonious analytical equations via STLSQ + Cross-Validated BIC."""

    def __init__(self, math_engine: Optional[MathEngine] = None) -> None:
        self.math = math_engine or MathEngine()
        self._active_indices: List[int] = []
        self._weights: List[float] = []
        self._feature_names: List[str] = []
        self._dim: int = 0
        self._max_degree: int = 2
        self._include_trig: bool = True
        self._include_exp: bool = False
        self._x_scale: float = 1.0
        self._fitted: bool = False

    @staticmethod
    def _build_dictionary(
        X: Sequence[Sequence[float]],
        *,
        max_degree: int = 2,
        include_trig: bool = True,
        include_exp: bool = False,
    ) -> Tuple[List[List[float]], List[str]]:
        dim = len(X[0])
        names: List[str] = ["1"]
        for j in range(dim):
            names.append(f"x{j}")
        if max_degree >= 2:
            for i in range(dim):
                for j in range(i, dim):
                    names.append(f"x{i}^2" if i == j else f"x{i}*x{j}")
        if include_trig:
            for j in range(dim):
                names.append(f"sin(x{j})")
                names.append(f"cos(x{j})")
        if include_exp:
            for j in range(dim):
                names.append(f"exp(-x{j}^2)")

        D: List[List[float]] = []
        for row in X:
            feats: List[float] = [1.0]
            feats.extend(float(v) for v in row)
            if max_degree >= 2:
                for i in range(dim):
                    for j in range(i, dim):
                        feats.append(float(row[i]) * float(row[j]))
            if include_trig:
                for j in range(dim):
                    feats.append(math.sin(float(row[j])))
                    feats.append(math.cos(float(row[j])))
            if include_exp:
                for j in range(dim):
                    feats.append(math.exp(-(float(row[j]) ** 2)))
            D.append(feats)
        return D, names

    def _fit_ridge_subset(
        self, D: List[List[float]], y: List[float], active: List[int], l2: float = 1e-8
    ) -> Optional[List[float]]:
        k = len(active)
        if k == 0 or not D:
            return []
        gram = [[0.0] * k for _ in range(k)]
        rhs = [0.0] * k
        for r, row in enumerate(D):
            yr = y[r]
            for a_i, col_i in enumerate(active):
                vi = row[col_i]
                rhs[a_i] += vi * yr
                for a_j in range(a_i, k):
                    col_j = active[a_j]
                    val = vi * row[col_j]
                    gram[a_i][a_j] += val
                    if a_i != a_j:
                        gram[a_j][a_i] += val
        for i in range(k):
            gram[i][i] += l2
        sol = self.math.solve_linear_system(gram, rhs)
        if sol.get("status") not in ("SOLVED", "APPROXIMATE"):
            return None
        return [float(v) for v in sol["solution"]]

    def fit(
        self,
        X: Sequence[Sequence[float]],
        y: Sequence[float],
        *,
        max_degree: int = 2,
        include_trig: bool = True,
        include_exp: bool = False,
        n_folds: int = 5,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(X)
        if n < 4 or n != len(y):
            raise ValueError("SparseSymbolicRegressor requires n >= 4 matched samples.")
        X_f = finite_matrix(X, label="X", require_non_empty=True, require_rect=True)
        y_f = finite_vector(y, label="y")
        self._dim = len(X_f[0])
        self._max_degree = max_degree
        self._include_trig = include_trig
        self._include_exp = include_exp
        x_max = max((abs(v) for row in X_f for v in row), default=0.0)
        self._x_scale = x_max if x_max > 1e60 else 1.0
        X = [[v / self._x_scale for v in row] for row in X_f] if self._x_scale > 1.0 else X_f
        y_mean = sum(y_f) / float(n)
        if max(abs(v - y_mean) for v in y_f) <= 1e-9:
            D_const, names = self._build_dictionary(
                X, max_degree=max_degree, include_trig=include_trig, include_exp=include_exp
            )
            self._active_indices = [0]
            self._weights = [y_mean]
            self._feature_names = names
            self._fitted = True
            return {
                "fitted": True,
                "equation": f"{y_mean:.4f}",
                "active_terms": {"1": round(y_mean, 6)},
                "n_terms": 1,
                "dictionary_size": len(names),
                "cv_mse": 0.0,
                "bic": round(float(n) * math.log(1e-12) + math.log(float(n)), 6),
                "candidates_evaluated": [{"tau": 0.0, "n_terms": 1, "cv_mse": 0.0, "bic": 0.0}],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        y_std = math.sqrt(max(1e-8, sum((v - y_mean) ** 2 for v in y_f) / float(n)))

        D, names = self._build_dictionary(
            X, max_degree=max_degree, include_trig=include_trig, include_exp=include_exp
        )
        m = len(names)
        col_stds = []
        for c in range(m):
            cm = sum(D[r][c] for r in range(n)) / float(n)
            cs = math.sqrt(max(1e-8, sum((D[r][c] - cm) ** 2 for r in range(n)) / float(n)))
            col_stds.append(1.0 if c == 0 else cs)

        thresholds = [0.0, 0.005, 0.02, 0.06, 0.12, 0.25, 0.45]
        folds = min(n_folds, n)

        best_score = float("inf")
        best_active: List[int] = [0]
        best_weights: List[float] = [y_mean]
        best_cv_mse = float("inf")
        best_bic = float("inf")
        evaluated_candidates: List[Dict[str, Any]] = []

        seen_masks: set[Tuple[int, ...]] = set()
        for tau in thresholds:
            active = list(range(m))
            w_sub = self._fit_ridge_subset(D, y_f, active)
            if w_sub is None:
                continue
            for _ in range(8):
                new_active = [
                    col_idx
                    for pos, col_idx in enumerate(active)
                    if abs(w_sub[pos]) * col_stds[col_idx] >= tau * y_std
                ]
                if not new_active:
                    new_active = [max(range(len(active)), key=lambda pos: abs(w_sub[pos]) * col_stds[active[pos]])]
                    new_active = [active[new_active[0]]]
                if new_active == active:
                    break
                active = new_active
                w_sub = self._fit_ridge_subset(D, y_f, active)
                if w_sub is None:
                    break

            if not w_sub:
                continue
            mask = tuple(active)
            if mask in seen_masks:
                continue
            seen_masks.add(mask)

            # Full-train fit & BIC
            train_preds = [sum(w_sub[pos] * D[r][col_idx] for pos, col_idx in enumerate(active)) for r in range(n)]
            train_mse = max(1e-12, sum((train_preds[r] - y_f[r]) ** 2 for r in range(n)) / float(n))
            bic = float(n) * math.log(train_mse) + float(len(active)) * math.log(float(n))

            # K-fold cross-validation MSE on this selected support
            sq_errs: List[float] = []
            for f in range(folds):
                tr_D = [D[r] for r in range(n) if r % folds != f]
                tr_y = [y_f[r] for r in range(n) if r % folds != f]
                te_idx = [r for r in range(n) if r % folds == f]
                wf = self._fit_ridge_subset(tr_D, tr_y, active, l2=1e-6)
                if wf is None:
                    sq_errs.extend(1e6 for _ in te_idx)
                    continue
                for r in te_idx:
                    pred = sum(wf[pos] * D[r][col_idx] for pos, col_idx in enumerate(active))
                    sq_errs.append((pred - y_f[r]) ** 2)
            cv_mse = sum(sq_errs) / max(1, len(sq_errs))
            # Joint selection objective: out-of-sample CV MSE + small sparsity BIC penalty
            score = cv_mse + 1e-4 * float(len(active)) * max(1e-6, y_std ** 2) * math.log(float(n))
            evaluated_candidates.append(
                {
                    "tau": tau,
                    "n_terms": len(active),
                    "cv_mse": round(cv_mse, 9),
                    "bic": round(bic, 6),
                }
            )
            if score < best_score:
                best_score = score
                best_active = list(active)
                best_weights = list(w_sub)
                best_cv_mse = cv_mse
                best_bic = bic

        self._active_indices = best_active
        self._weights = best_weights
        self._feature_names = names
        self._fitted = True

        terms_str = []
        active_dict: Dict[str, float] = {}
        for pos, col_idx in enumerate(best_active):
            wt = best_weights[pos]
            fname = names[col_idx]
            active_dict[fname] = round(wt, 6)
            terms_str.append(f"{wt:.4f}" if fname == "1" else f"{wt:.4f}*{fname}")
        equation = " + ".join(terms_str).replace("+ -", "- ")

        return {
            "fitted": True,
            "equation": equation,
            "active_terms": active_dict,
            "n_terms": len(best_active),
            "dictionary_size": m,
            "cv_mse": round(best_cv_mse, 9),
            "bic": round(best_bic, 6),
            "candidates_evaluated": evaluated_candidates,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def predict(self, X_query: Sequence[Sequence[float]]) -> List[float]:
        if not self._fitted:
            raise RuntimeError("SparseSymbolicRegressor must be fitted before predict().")
        Xq_f = finite_matrix(X_query, label="X_query", require_non_empty=True, require_rect=True)
        Xq_w = [[v / self._x_scale for v in row] for row in Xq_f] if self._x_scale > 1.0 else Xq_f
        D_q, _ = self._build_dictionary(
            Xq_w,
            max_degree=self._max_degree,
            include_trig=self._include_trig,
            include_exp=self._include_exp,
        )
        return [
            round(sum(self._weights[pos] * row[col_idx] for pos, col_idx in enumerate(self._active_indices)), 9)
            for row in D_q
        ]


class SplitConformalCalibrator:
    """Distribution-free split conformal prediction interval calibrator (constant & normalized)."""

    def __init__(self) -> None:
        self._quantile_q: float = 0.0
        self._alpha: float = 0.1
        self._normalized: bool = False
        self._calibrated: bool = False

    def calibrate(
        self,
        y_cal: Sequence[float],
        y_hat_cal: Sequence[float],
        *,
        alpha: float = 0.1,
        scale_cal: Optional[Sequence[float]] = None,
    ) -> Dict[str, Any]:
        n = len(y_cal)
        if n < 2 or n != len(y_hat_cal):
            raise ValueError("SplitConformalCalibrator requires matched calibration arrays of len >= 2.")
        alpha_f = float(alpha)
        if not math.isfinite(alpha_f) or not (0.0 < alpha_f < 1.0):
            raise ValueError("alpha must lie strictly in (0, 1).")

        self._alpha = alpha_f
        self._normalized = scale_cal is not None
        y_vals = [float(y) for y in y_cal]
        yh_vals = [float(yh) for yh in y_hat_cal]
        if any(not math.isfinite(v) for v in y_vals) or any(not math.isfinite(v) for v in yh_vals):
            raise ValueError("SplitConformalCalibrator requires finite y_cal and y_hat_cal.")
        if scale_cal is not None:
            if len(scale_cal) != n:
                raise ValueError("scale_cal length must match y_cal.")
            sc_vals = [float(sc) for sc in scale_cal]
            if any(not math.isfinite(v) for v in sc_vals):
                raise ValueError("SplitConformalCalibrator requires finite scale_cal.")
            scores = sorted(abs(y - yh) / max(1e-6, sc) for y, yh, sc in zip(y_vals, yh_vals, sc_vals))
        else:
            scores = sorted(abs(y - yh) for y, yh in zip(y_vals, yh_vals))

        rank = math.ceil((n + 1) * (1.0 - self._alpha) - 1e-12)
        finite_valid = rank <= n
        self._quantile_q = scores[max(0, rank - 1)] if finite_valid else float("inf")
        self._calibrated = True
        return {
            "calibrated": True,
            "finite_sample_guaranteed": finite_valid,
            "n_cal": n,
            "target_coverage": round(1.0 - self._alpha, 4),
            "conformal_quantile": round(self._quantile_q, 9) if math.isfinite(self._quantile_q) else float("inf"),
            "normalized": self._normalized,
        }

    def predict_intervals(
        self, y_hat: Sequence[float], *, scales: Optional[Sequence[float]] = None
    ) -> List[Dict[str, float]]:
        if not self._calibrated:
            raise RuntimeError("SplitConformalCalibrator must be calibrated first.")
        out: List[Dict[str, float]] = []
        for idx, yh in enumerate(y_hat):
            val = float(yh)
            if not math.isfinite(val):
                raise ValueError("SplitConformalCalibrator.predict_intervals requires finite predictions.")
            if not math.isfinite(self._quantile_q):
                out.append(
                    {
                        "pred": round(val, 9),
                        "lower": float("-inf"),
                        "upper": float("inf"),
                        "half_width": float("inf"),
                    }
                )
                continue
            sc = max(1e-6, float(scales[idx])) if (self._normalized and scales is not None) else 1.0
            rad = self._quantile_q * sc
            out.append(
                {
                    "pred": round(val, 9),
                    "lower": round(val - rad, 9),
                    "upper": round(val + rad, 9),
                    "half_width": round(rad, 9),
                }
            )
        return out


class PageHinkleyDriftMonitor:
    """Sequential change-point detector monitoring model error escalation."""

    def __init__(self, *, delta: float = 0.005, threshold: float = 2.0, min_samples: int = 10) -> None:
        self.delta = float(delta)
        self.threshold = float(threshold)
        if not math.isfinite(self.delta) or not math.isfinite(self.threshold):
            raise ValueError("PageHinkleyDriftMonitor requires finite delta and threshold.")
        self.min_samples = max(2, int(min_samples))
        self._count = 0
        self._mean = 0.0
        self._cum_dev = 0.0
        self._min_cum_dev = 0.0
        self._drifted = False

    def update(self, residual_magnitude: float) -> Dict[str, Any]:
        raw_x = float(residual_magnitude)
        if not math.isfinite(raw_x):
            raise ValueError("non_finite_page_hinkley_residual")
        x = abs(raw_x)
        self._count += 1
        self._mean += (x - self._mean) / float(self._count)
        self._cum_dev += x - self._mean - self.delta
        if self._cum_dev < self._min_cum_dev:
            self._min_cum_dev = self._cum_dev
        stat = self._cum_dev - self._min_cum_dev
        if self._count >= self.min_samples and stat > self.threshold:
            self._drifted = True
        return {
            "count": self._count,
            "running_mean": round(self._mean, 6),
            "ph_statistic": round(stat, 6),
            "drift_detected": self._drifted,
        }

    def reset(self) -> None:
        self._count = 0
        self._mean = 0.0
        self._cum_dev = 0.0
        self._min_cum_dev = 0.0
        self._drifted = False
