"""V39 Chernozhukov Double/Debiased Machine Learning (DML), Bregman Mirror Descent & Frank-Wolfe.

Pure stdlib econometrics, non-Euclidean optimization & projection-free convex solvers (`is_authorization_grant = False`):
- DoubleMLCausalEstimator: 2-fold cross-fitted Neyman-orthogonal residualization
  (Y_res = Y - l_hat(X), T_res = T - m_hat(X)) removing regularization bias under
  high-dimensional confounders, with heteroskedasticity-robust SE and 95% CI.
- BregmanMirrorDescentSimplex: Entropic Mirror Descent (Exponentiated Gradient) on
  the probability simplex minimizing f(w) with O(sqrt(ln d / T)) convergence.
- FrankWolfeConditionalGradient: Projection-free conditional gradient solver over
  the simplex with explicit Frank-Wolfe duality gap optimality certificate.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence

from .v35_variational_ml import _solve_linear_system


def _fit_ridge_predict(
    x_train: Sequence[Sequence[float]],
    y_train: Sequence[float],
    x_eval: Sequence[Sequence[float]],
    reg: float = 1e-1,
) -> List[float]:
    n, d = len(x_train), len(x_train[0])
    xtx = [[sum(x_train[k][i] * x_train[k][j] for k in range(n)) for j in range(d)] for i in range(d)]
    for i in range(d):
        xtx[i][i] += reg
    xty = [sum(x_train[k][i] * y_train[k] for k in range(n)) for i in range(d)]
    w = _solve_linear_system(xtx, xty)
    return [sum(row[j] * w[j] for j in range(d)) for row in x_eval]


class DoubleMLCausalEstimator:
    """Chernozhukov 2-fold cross-fitted Double/Debiased ML partially linear ATE estimator."""

    @staticmethod
    def estimate(
        X_confounders: Sequence[Sequence[float]],
        T_treatment: Sequence[float],
        Y_outcome: Sequence[float],
        *,
        ridge_reg: float = 1e-1,
    ) -> Dict[str, Any]:
        n = len(X_confounders)
        if n < 6 or len(T_treatment) != n or len(Y_outcome) != n:
            raise ValueError("dml_requires_at_least_6_aligned_samples")
        d = len(X_confounders[0])
        if d == 0:
            raise ValueError("empty_confounder_dimension")
        if not (math.isfinite(ridge_reg) and float(ridge_reg) >= 0.0):
            raise ValueError("invalid_ridge_reg")

        X = [[float(v) for v in row] for row in X_confounders]
        T = [float(v) for v in T_treatment]
        Y = [float(v) for v in Y_outcome]
        for row, ti, yi in zip(X, T, Y):
            if len(row) != d or not (all(math.isfinite(v) for v in row) and math.isfinite(ti) and math.isfinite(yi)):
                raise ValueError("invalid_dml_input")

        mid = n // 2
        folds = [
            (list(range(0, mid)), list(range(mid, n))),
            (list(range(mid, n)), list(range(0, mid))),
        ]

        t_res = [0.0] * n
        y_res = [0.0] * n
        for train_idx, eval_idx in folds:
            x_tr = [X[i] for i in train_idx]
            x_ev = [X[i] for i in eval_idx]
            y_pred = _fit_ridge_predict(x_tr, [Y[i] for i in train_idx], x_ev, reg=ridge_reg)
            t_pred = _fit_ridge_predict(x_tr, [T[i] for i in train_idx], x_ev, reg=ridge_reg)
            for pos, idx in enumerate(eval_idx):
                y_res[idx] = Y[idx] - y_pred[pos]
                t_res[idx] = T[idx] - t_pred[pos]

        denom = sum(tr * tr for tr in t_res)
        if denom < 1e-12:
            raise ValueError("insufficient_orthogonal_treatment_variation")
        theta = sum(tr * yr for tr, yr in zip(t_res, y_res)) / denom

        # Neyman-orthogonal asymptotic sandwich standard error
        psi = [tr * (yr - theta * tr) for tr, yr in zip(t_res, y_res)]
        j_hat = -denom / float(n)
        var_theta = (sum(p * p for p in psi) / float(n)) / (n * (j_hat * j_hat))
        if not math.isfinite(theta) or not math.isfinite(var_theta) or var_theta < 0.0:
            raise ValueError("non_finite_dml_estimate")
        se = math.sqrt(var_theta)

        return {
            "status": "ESTIMATED",
            "theta_ate": round(theta, 6),
            "std_error": round(se, 6),
            "ci95_low": round(theta - 1.96 * se, 6),
            "ci95_high": round(theta + 1.96 * se, 6),
            "n_samples": n,
            "is_authorization_grant": False,
        }


class BregmanMirrorDescentSimplex:
    """Entropic Mirror Descent minimizing convex objective f(w) over the probability simplex."""

    @staticmethod
    def minimize(
        grad_fn: Callable[[Sequence[float]], Sequence[float]],
        dim: int,
        *,
        eta: float = 0.25,
        steps: int = 120,
        loss_fn: Optional[Callable[[Sequence[float]], float]] = None,
    ) -> Dict[str, Any]:
        d = int(dim)
        if d <= 0:
            raise ValueError("invalid_simplex_dim")
        if not (math.isfinite(eta) and float(eta) > 0.0):
            raise ValueError("invalid_mirror_eta")
        w = [1.0 / float(d)] * d
        avg_w = [0.0] * d
        t_steps = max(1, int(steps))

        for _ in range(t_steps):
            for i in range(d):
                avg_w[i] += w[i] / float(t_steps)
            g = [float(v) for v in grad_fn(w)]
            if len(g) != d or not all(math.isfinite(v) for v in g):
                raise ValueError("invalid_mirror_gradient")
            min_g = min(g)
            # Exponentiated gradient update with log-shift numerical stabilization
            w_new = [w[i] * math.exp(-max(-25.0, min(25.0, eta * (g[i] - min_g)))) for i in range(d)]
            z = sum(w_new) or 1.0
            w = [val / z for val in w_new]

        final_loss = float(loss_fn(avg_w)) if loss_fn is not None else None
        if final_loss is not None and not math.isfinite(final_loss):
            raise ValueError("non_finite_mirror_loss")
        return {
            "status": "CONVERGED",
            "weights": [round(v, 6) for v in avg_w],
            "final_loss": round(final_loss, 6) if final_loss is not None else None,
            "steps": t_steps,
            "is_authorization_grant": False,
        }


class FrankWolfeConditionalGradient:
    """Projection-free Frank-Wolfe optimizer over the probability simplex with duality gap."""

    @staticmethod
    def minimize(
        grad_fn: Callable[[Sequence[float]], Sequence[float]],
        dim: int,
        *,
        steps: int = 80,
        loss_fn: Optional[Callable[[Sequence[float]], float]] = None,
    ) -> Dict[str, Any]:
        d = int(dim)
        if d <= 0:
            raise ValueError("invalid_frank_wolfe_dim")
        x = [1.0 / float(d)] * d
        gap = math.inf

        for t in range(max(1, int(steps))):
            g = [float(v) for v in grad_fn(x)]
            if len(g) != d or not all(math.isfinite(v) for v in g):
                raise ValueError("invalid_frank_wolfe_gradient")
            # Linear minimization oracle over simplex: e_{argmin g_i}
            s_idx = min(range(d), key=lambda i: g[i])
            s_vec = [1.0 if i == s_idx else 0.0 for i in range(d)]
            gap = sum(g[i] * (x[i] - s_vec[i]) for i in range(d))
            if gap < 1e-7:
                break
            gamma = 2.0 / float(t + 2)
            x = [(1.0 - gamma) * x[i] + gamma * s_vec[i] for i in range(d)]

        final_loss = float(loss_fn(x)) if loss_fn is not None else None
        if final_loss is not None and not math.isfinite(final_loss):
            raise ValueError("non_finite_frank_wolfe_loss")
        return {
            "status": "CONVERGED" if gap < 1e-2 else "MAX_ITER_REACHED",
            "solution": [round(v, 6) for v in x],
            "duality_gap": round(max(0.0, gap), 8),
            "final_loss": round(final_loss, 6) if final_loss is not None else None,
            "is_authorization_grant": False,
        }
