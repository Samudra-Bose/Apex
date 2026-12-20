"""V30 Non-Linear Machine Learning, Bayesian Optimization & Contextual Bandit Engine.

Implements:
1. GaussianProcessRegressor: exact RBF GP posterior predictive mean, calibrated
   epistemic standard deviation (via Cholesky decomposition + MathEngine fallback),
   exact Log Marginal Likelihood (LML), and lightweight LML hyperparameter tuning.
2. BayesianOptimizerEI: Expected Improvement (exact Gaussian CDF via math.erf)
   for black-box sample-efficient optimization with low-discrepancy + local candidates.
3. LinUCBContextualBandit: Disjoint ridge-regularized contextual bandit with
   verified-outcome admission gate (unverified outcomes never corrupt arm posteriors).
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

from apex_common import finite_matrix, finite_vector  # noqa: E402
from .gpsdf_problem_math import MathEngine


def _norm_pdf(z: float) -> float:
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _cholesky(mat: List[List[float]]) -> Optional[List[List[float]]]:
    """Compute lower-triangular Cholesky factor L such that mat = L @ L^T."""
    n = len(mat)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                diag = mat[i][i] - s
                if diag <= 1e-15:
                    return None
                L[i][j] = math.sqrt(diag)
            else:
                if L[j][j] <= 1e-15:
                    return None
                L[i][j] = (mat[i][j] - s) / L[j][j]
    return L


def _solve_lower(L: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    y = [0.0] * n
    for i in range(n):
        s = sum(L[i][k] * y[k] for k in range(i))
        y[i] = (b[i] - s) / L[i][i]
    return y


def _solve_upper_from_lower_T(L: List[List[float]], y: List[float]) -> List[float]:
    n = len(y)
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = sum(L[k][i] * x[k] for k in range(i + 1, n))
        x[i] = (y[i] - s) / L[i][i]
    return x


def _halton_point(index: int, dim: int) -> List[float]:
    """Deterministic low-discrepancy Halton sequence in [0, 1)^dim."""
    primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37]
    pts: List[float] = []
    for d in range(dim):
        base = primes[d % len(primes)]
        f = 1.0
        r = 0.0
        i = index + 1 + d * 7
        while i > 0:
            f /= float(base)
            r += f * float(i % base)
            i //= base
        pts.append(r)
    return pts


class GaussianProcessRegressor:
    """Exact RBF-kernel Gaussian Process with calibrated epistemic uncertainty."""

    def __init__(
        self,
        *,
        length_scale: float = 1.0,
        signal_std: float = 1.0,
        noise_std: float = 1e-3,
        math_engine: Optional[MathEngine] = None,
    ) -> None:
        self.length_scale = max(1e-4, float(length_scale))
        self.signal_std = max(1e-4, float(signal_std))
        self.noise_std = max(1e-6, float(noise_std))
        self.math = math_engine or MathEngine()
        self._X: List[List[float]] = []
        self._y: List[float] = []
        self._y_mean: float = 0.0
        self._L: Optional[List[List[float]]] = None
        self._alpha: List[float] = []
        self._lml: float = float("-inf")
        self._fitted: bool = False

    def _rbf(self, x1: Sequence[float], x2: Sequence[float], length_scale: float, signal_std: float) -> float:
        sq = sum((float(a) - float(b)) ** 2 for a, b in zip(x1, x2))
        return (signal_std ** 2) * math.exp(-0.5 * sq / (length_scale ** 2))

    def _fit_with_params(
        self, X: List[List[float]], y: List[float], length_scale: float, signal_std: float
    ) -> Tuple[Optional[List[List[float]]], List[float], float, float]:
        n = len(X)
        y_mean = sum(y) / float(n)
        y_c = [v - y_mean for v in y]
        K = [[0.0] * n for _ in range(n)]
        jitter = max(1e-9, self.noise_std ** 2)
        for i in range(n):
            K[i][i] = (signal_std ** 2) + jitter
            for j in range(i + 1, n):
                kij = self._rbf(X[i], X[j], length_scale, signal_std)
                K[i][j] = kij
                K[j][i] = kij

        L = _cholesky(K)
        if L is not None:
            v = _solve_lower(L, y_c)
            alpha = _solve_upper_from_lower_T(L, v)
            log_det_half = sum(math.log(max(1e-15, L[i][i])) for i in range(n))
            quad = sum(y_c[i] * alpha[i] for i in range(n))
            lml = -0.5 * quad - log_det_half - 0.5 * n * math.log(2.0 * math.pi)
            return L, alpha, y_mean, lml

        # Fallback via MathEngine partial-pivot Gaussian solver
        sol = self.math.solve_linear_system(K, y_c)
        if sol.get("status") not in ("SOLVED", "APPROXIMATE"):
            return None, [], y_mean, float("-inf")
        alpha = [float(v) for v in sol["solution"]]
        return None, alpha, y_mean, -1e6

    def fit(self, X: Sequence[Sequence[float]], y: Sequence[float], *, auto_tune: bool = True) -> Dict[str, Any]:
        """Fit exact GP posterior; optionally grid-selects (length_scale, signal_std) maximizing LML."""
        n = len(X)
        if n == 0 or n != len(y):
            raise ValueError("GaussianProcessRegressor.fit requires non-empty matched X and y.")
        dim = len(X[0])
        if dim == 0 or any(len(row) != dim for row in X):
            raise ValueError("All feature vectors in X must share identical non-zero dimensionality.")

        X_f = finite_matrix(X, label="X", require_non_empty=True, require_rect=True)
        y_f = finite_vector(y, label="y")

        best_ls = self.length_scale
        best_sf = self.signal_std
        best_res = self._fit_with_params(X_f, y_f, best_ls, best_sf)

        if auto_tune and n >= 4:
            y_mean = sum(y_f) / float(n)
            y_std = math.sqrt(max(1e-6, sum((v - y_mean) ** 2 for v in y_f) / float(n)))
            # Pairwise distance median / span heuristic for length scale grid
            dists: List[float] = []
            for i in range(min(n, 24)):
                for j in range(i + 1, min(n, 24)):
                    d2 = math.sqrt(sum((X_f[i][k] - X_f[j][k]) ** 2 for k in range(dim)))
                    if d2 > 1e-9:
                        dists.append(d2)
            med_d = sorted(dists)[len(dists) // 2] if dists else 1.0
            ls_grid = sorted({max(0.05, self.length_scale), max(0.05, med_d * 0.35), max(0.05, med_d), max(0.05, med_d * 2.5)})
            sf_grid = sorted({max(0.05, self.signal_std), max(0.05, y_std), max(0.05, y_std * 1.5)})

            best_lml = best_res[3]
            for ls in ls_grid:
                for sf in sf_grid:
                    cand = self._fit_with_params(X_f, y_f, ls, sf)
                    if cand[3] > best_lml:
                        best_lml = cand[3]
                        best_ls = ls
                        best_sf = sf
                        best_res = cand

        L, alpha, y_mean, lml = best_res
        self.length_scale = best_ls
        self.signal_std = best_sf
        self._X = X_f
        self._y = y_f
        self._y_mean = y_mean
        self._L = L
        self._alpha = alpha
        self._lml = lml
        self._fitted = bool(alpha)
        return {
            "fitted": self._fitted,
            "n_samples": n,
            "dim": dim,
            "length_scale": round(self.length_scale, 6),
            "signal_std": round(self.signal_std, 6),
            "log_marginal_likelihood": round(lml, 6),
        }

    def predict(self, X_star: Sequence[Sequence[float]]) -> List[Dict[str, float]]:
        """Predict posterior mean, epistemic_std (grows in OOD regions), and total predictive_std."""
        if not self._fitted:
            raise RuntimeError("GaussianProcessRegressor must be fitted before predict().")
        preds: List[Dict[str, float]] = []
        prior_k = self.signal_std ** 2
        for raw_x in X_star:
            x = finite_vector(raw_x, label="X_star")
            if len(x) != len(self._X[0]):
                raise ValueError("GaussianProcessRegressor.predict query dimension mismatch.")
            k_vec = [self._rbf(x, xi, self.length_scale, self.signal_std) for xi in self._X]
            mean = self._y_mean + sum(k_vec[i] * self._alpha[i] for i in range(len(k_vec)))
            if self._L is not None:
                v = _solve_lower(self._L, k_vec)
                epi_var = max(0.0, prior_k - sum(vi * vi for vi in v))
            else:
                # Fallback variance estimate from nearest normalized similarity
                max_k = max(k_vec, default=0.0)
                epi_var = max(0.0, prior_k - (max_k * max_k) / max(1e-9, prior_k + self.noise_std ** 2))
            epi_std = math.sqrt(epi_var)
            pred_std = math.sqrt(epi_var + self.noise_std ** 2)
            preds.append(
                {
                    "mean": round(mean, 9),
                    "epistemic_std": round(epi_std, 9),
                    "predictive_std": round(pred_std, 9),
                }
            )
        return preds


class BayesianOptimizerEI:
    """Black-box Bayesian Optimization using RBF GP + Expected Improvement (EI)."""

    @staticmethod
    def expected_improvement(mean: float, std: float, best_f: float, xi: float = 0.01) -> float:
        if std <= 1e-12:
            return 0.0
        imp = mean - best_f - xi
        z = imp / std
        return max(0.0, imp * _norm_cdf(z) + std * _norm_pdf(z))

    @classmethod
    def optimize(
        cls,
        fn: Callable[[List[float]], float],
        bounds: Sequence[Tuple[float, float]],
        *,
        maximize: bool = True,
        n_init: int = 5,
        budget: int = 20,
        xi: float = 0.01,
        n_candidates: int = 128,
        noise_std: float = 1e-4,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        dim = len(bounds)
        if dim == 0 or budget < 1:
            return {"status": "INVALID", "reason": "invalid_bounds_or_budget"}
        n_init_eff = max(2, min(n_init, budget))

        def scale_unit(u: Sequence[float]) -> List[float]:
            return [float(bounds[d][0]) + u[d] * (float(bounds[d][1]) - float(bounds[d][0])) for d in range(dim)]

        X_obs: List[List[float]] = []
        y_raw: List[float] = []
        y_eff: List[float] = []
        ei_history: List[float] = []

        # Initial low-discrepancy Halton design (including midpoint)
        init_units = [[0.5] * dim] + [_halton_point(i + 1, dim) for i in range(n_init_eff - 1)]
        for u in init_units:
            x = scale_unit(u)
            val = float(fn(x))
            X_obs.append(x)
            y_raw.append(val)
            y_eff.append(val if maximize else -val)

        gp = GaussianProcessRegressor(noise_std=noise_std)
        best_fit: Dict[str, Any] = {}

        for step in range(n_init_eff, budget):
            # Normalize X to [0,1]^d for isotropic GP fitting
            X_unit = [
                [(x[d] - bounds[d][0]) / max(1e-9, bounds[d][1] - bounds[d][0]) for d in range(dim)]
                for x in X_obs
            ]
            best_fit = gp.fit(X_unit, y_eff, auto_tune=True)
            best_idx = max(range(len(y_eff)), key=lambda i: y_eff[i])
            best_f = y_eff[best_idx]
            best_u = X_unit[best_idx]

            # Candidate pool: Halton global exploration + local refinement perturbations around incumbent
            cand_units: List[List[float]] = [_halton_point(step * n_candidates + k, dim) for k in range(n_candidates)]
            for scale in (0.15, 0.05, 0.015):
                for d in range(dim):
                    for sign in (-1.0, 1.0):
                        nu = list(best_u)
                        nu[d] = min(1.0, max(0.0, nu[d] + sign * scale))
                        cand_units.append(nu)

            preds = gp.predict(cand_units)
            best_cand_u = cand_units[0]
            best_ei = -1.0
            for u, p in zip(cand_units, preds):
                # Avoid exact re-sampling of evaluated unit points
                if any(math.sqrt(sum((u[d] - xu[d]) ** 2 for d in range(dim))) < 1e-5 for xu in X_unit):
                    continue
                ei = cls.expected_improvement(p["mean"], p["epistemic_std"], best_f, xi=xi)
                if ei > best_ei:
                    best_ei = ei
                    best_cand_u = u

            next_x = scale_unit(best_cand_u)
            val = float(fn(next_x))
            X_obs.append(next_x)
            y_raw.append(val)
            y_eff.append(val if maximize else -val)
            ei_history.append(round(max(0.0, best_ei), 9))

        best_idx = max(range(len(y_eff)), key=lambda i: y_eff[i])
        return {
            "status": "SOLVED",
            "best_x": [round(v, 9) for v in X_obs[best_idx]],
            "best_value": round(y_raw[best_idx], 9),
            "evaluations": len(X_obs),
            "ei_history": ei_history,
            "gp_fit": best_fit,
            "solver": "gaussian_process_ei",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class LinUCBContextualBandit:
    """Disjoint Ridge Contextual Bandit (LinUCB) gated on verified outcomes only."""

    def __init__(
        self,
        arms: Sequence[str],
        context_dim: int,
        *,
        alpha: float = 1.0,
        l2_reg: float = 1.0,
        math_engine: Optional[MathEngine] = None,
    ) -> None:
        if not arms or context_dim < 1:
            raise ValueError("LinUCBContextualBandit requires non-empty arms and context_dim >= 1.")
        self.arms = list(arms)
        self.context_dim = int(context_dim)
        self.alpha = max(0.0, float(alpha))
        self.l2_reg = max(1e-6, float(l2_reg))
        self.math = math_engine or MathEngine()
        self._A: Dict[str, List[List[float]]] = {
            a: [[self.l2_reg if i == j else 0.0 for j in range(self.context_dim)] for i in range(self.context_dim)]
            for a in self.arms
        }
        self._b: Dict[str, List[float]] = {a: [0.0] * self.context_dim for a in self.arms}
        self._pulls: Dict[str, int] = {a: 0 for a in self.arms}
        self._rejected_updates: int = 0

    def _validate_ctx(self, context: Sequence[float]) -> List[float]:
        if len(context) != self.context_dim:
            raise ValueError(f"Expected context of dim {self.context_dim}, got {len(context)}.")
        return [float(v) for v in context]

    def score_arms(self, context: Sequence[float]) -> List[Dict[str, Any]]:
        x = self._validate_ctx(context)
        scored: List[Dict[str, Any]] = []
        for a in self.arms:
            A = self._A[a]
            b = self._b[a]
            sol_theta = self.math.solve_linear_system(A, b)
            sol_cov = self.math.solve_linear_system(A, x)
            if sol_theta.get("status") not in ("SOLVED", "APPROXIMATE") or sol_cov.get("status") not in (
                "SOLVED",
                "APPROXIMATE",
            ):
                theta = [0.0] * self.context_dim
                var_term = 1.0
            else:
                theta = [float(v) for v in sol_theta["solution"]]
                cov_x = [float(v) for v in sol_cov["solution"]]
                var_term = max(0.0, sum(x[i] * cov_x[i] for i in range(self.context_dim)))
            mean_pred = sum(theta[i] * x[i] for i in range(self.context_dim))
            bonus = self.alpha * math.sqrt(var_term)
            ucb = mean_pred + bonus
            scored.append(
                {
                    "arm": a,
                    "ucb": round(ucb, 9),
                    "mean_pred": round(mean_pred, 9),
                    "exploration_bonus": round(bonus, 9),
                    "pulls": self._pulls[a],
                }
            )
        scored.sort(key=lambda r: r["ucb"], reverse=True)
        return scored

    def select_arm(self, context: Sequence[float]) -> Dict[str, Any]:
        ranked = self.score_arms(context)
        return {
            "selected_arm": ranked[0]["arm"],
            "ucb": ranked[0]["ucb"],
            "rankings": ranked,
            "is_authorization_grant": False,
        }

    def update(self, arm: str, context: Sequence[float], reward: float, *, verified: bool = False) -> Dict[str, Any]:
        """Update ridge posterior ONLY when verified=True and reward is finite."""
        if arm not in self._A:
            return {"updated": False, "reason": "unknown_arm"}
        if not verified:
            self._rejected_updates += 1
            return {"updated": False, "reason": "unverified_outcome_rejected", "rejected_updates": self._rejected_updates}
        if not math.isfinite(float(reward)):
            self._rejected_updates += 1
            return {"updated": False, "reason": "non_finite_reward", "rejected_updates": self._rejected_updates}

        x = self._validate_ctx(context)
        r_f = max(-10.0, min(10.0, float(reward)))
        A = self._A[arm]
        b = self._b[arm]
        for i in range(self.context_dim):
            b[i] += r_f * x[i]
            for j in range(self.context_dim):
                A[i][j] += x[i] * x[j]
        self._pulls[arm] += 1
        return {"updated": True, "arm": arm, "pulls": self._pulls[arm], "reward": round(r_f, 6)}

    def export_state(self) -> Dict[str, Any]:
        return {
            "arms": list(self.arms),
            "context_dim": self.context_dim,
            "alpha": self.alpha,
            "l2_reg": self.l2_reg,
            "A": self._A,
            "b": self._b,
            "pulls": dict(self._pulls),
            "rejected_updates": self._rejected_updates,
        }

    @classmethod
    def from_state(cls, state: Dict[str, Any], *, math_engine: Optional[MathEngine] = None) -> "LinUCBContextualBandit":
        obj = cls(
            arms=state["arms"],
            context_dim=int(state["context_dim"]),
            alpha=float(state.get("alpha", 1.0)),
            l2_reg=float(state.get("l2_reg", 1.0)),
            math_engine=math_engine,
        )
        obj._A = {k: [[float(v) for v in row] for row in mat] for k, mat in state["A"].items()}
        obj._b = {k: [float(v) for v in vec] for k, vec in state["b"].items()}
        obj._pulls = {k: int(v) for k, v in state["pulls"].items()}
        obj._rejected_updates = int(state.get("rejected_updates", 0))
        return obj
