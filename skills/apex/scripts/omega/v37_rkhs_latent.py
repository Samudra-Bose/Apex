"""V37 Reproducing Kernel Hilbert Space (RKHS) Regression & Latent ALS Factorization.

Pure stdlib mathematical machine learning engines (`is_authorization_grant = False`):
- KernelRidgeRKHSRegressor: Exact dual solution (K + lambda*I) alpha = y in an RBF
  Reproducing Kernel Hilbert Space H_k for non-linear function approximation.
- OrthogonalAlternatingFactorizer: Regularized Alternating Least Squares (ALS) matrix
  factorization min_{U,V} ||M - UV^T||_Omega^2 + reg*(||U||_F^2 + ||V||_F^2) recovering
  low-rank latent task x capability embeddings from partially observed affinity matrices.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .v35_variational_ml import _solve_linear_system, _validate_matrix_and_targets


class KernelRidgeRKHSRegressor:
    """Exact dual RBF Kernel Ridge Regression solver in RKHS H_k."""

    def __init__(self, *, reg_lambda: float = 1e-2, gamma: float = 0.5) -> None:
        lam = float(reg_lambda)
        gam = float(gamma)
        if not (math.isfinite(lam) and lam > 0.0 and math.isfinite(gam) and gam > 0.0):
            raise ValueError("invalid_rkhs_hyperparameters")
        self.reg_lambda = lam
        self.gamma = gam
        self._x_train: List[List[float]] = []
        self._alpha: List[float] = []
        self._fitted = False

    def _rbf(self, u: Sequence[float], v: Sequence[float]) -> float:
        d2 = sum((a - b) * (a - b) for a, b in zip(u, v))
        return math.exp(-self.gamma * d2)

    def fit(self, x_rows: Sequence[Sequence[float]], y_vals: Sequence[float]) -> Dict[str, Any]:
        x, y, n, _ = _validate_matrix_and_targets(x_rows, y_vals)
        k_reg = [
            [self._rbf(x[i], x[j]) + (self.reg_lambda if i == j else 0.0) for j in range(n)]
            for i in range(n)
        ]
        alpha = _solve_linear_system(k_reg, y)
        self._x_train = x
        self._alpha = alpha
        self._fitted = True

        # Training MSE + RKHS norm ||f||_H^2 = alpha^T K alpha
        sse = 0.0
        rkhs_norm2 = 0.0
        for i in range(n):
            f_i = sum(alpha[j] * self._rbf(x[i], x[j]) for j in range(n))
            sse += (y[i] - f_i) ** 2
            rkhs_norm2 += alpha[i] * f_i
        return {
            "status": "SOLVED",
            "train_mse": round(sse / float(n), 9),
            "rkhs_norm_squared": round(max(0.0, rkhs_norm2), 6),
            "n_support": n,
            "is_authorization_grant": False,
        }

    def predict(self, x_query: Sequence[float]) -> Dict[str, Any]:
        if not self._fitted:
            raise ValueError("rkhs_regressor_not_fitted")
        xq = [float(v) for v in x_query]
        if len(xq) != len(self._x_train[0]) or not all(math.isfinite(v) for v in xq):
            raise ValueError("invalid_rkhs_query")
        pred = sum(a * self._rbf(xi, xq) for a, xi in zip(self._alpha, self._x_train))
        return {
            "prediction": round(pred, 6),
            "is_authorization_grant": False,
        }


class OrthogonalAlternatingFactorizer:
    """Alternating Least Squares (ALS) low-rank latent embedding discovery over masked entries."""

    @staticmethod
    def factorize(
        observed_matrix: Sequence[Sequence[Optional[float]]],
        *,
        rank: int = 2,
        reg: float = 0.05,
        iters: int = 25,
    ) -> Dict[str, Any]:
        if not observed_matrix or not observed_matrix[0]:
            raise ValueError("empty_matrix")
        m = len(observed_matrix)
        n = len(observed_matrix[0])
        r = max(1, min(int(rank), m, n))
        lam = max(1e-6, float(reg))

        obs_u: List[List[Tuple[int, float]]] = [[] for _ in range(m)]
        obs_v: List[List[Tuple[int, float]]] = [[] for _ in range(n)]
        total_obs = 0
        for i, row in enumerate(observed_matrix):
            if len(row) != n:
                raise ValueError("ragged_observed_matrix")
            for j, val in enumerate(row):
                if val is not None:
                    fv = float(val)
                    if not math.isfinite(fv):
                        raise ValueError("non_finite_matrix_entry")
                    obs_u[i].append((j, fv))
                    obs_v[j].append((i, fv))
                    total_obs += 1
        if total_obs == 0:
            raise ValueError("no_observed_entries_for_als")

        # Deterministic asymmetry-breaking initialization
        U = [[0.1 + 0.07 * ((i + 1) * (f + 1) % 7) for f in range(r)] for i in range(m)]
        V = [[0.1 + 0.05 * ((j + 2) * (f + 1) % 5) for f in range(r)] for j in range(n)]

        for _ in range(max(1, int(iters))):
            for i in range(m):
                if not obs_u[i]:
                    continue
                a_mat = [[lam if a == b else 0.0 for b in range(r)] for a in range(r)]
                b_vec = [0.0] * r
                for j, val in obs_u[i]:
                    for a in range(r):
                        b_vec[a] += val * V[j][a]
                        for b in range(r):
                            a_mat[a][b] += V[j][a] * V[j][b]
                U[i] = _solve_linear_system(a_mat, b_vec)

            for j in range(n):
                if not obs_v[j]:
                    continue
                a_mat = [[lam if a == b else 0.0 for b in range(r)] for a in range(r)]
                b_vec = [0.0] * r
                for i, val in obs_v[j]:
                    for a in range(r):
                        b_vec[a] += val * U[i][a]
                        for b in range(r):
                            a_mat[a][b] += U[i][a] * U[i][b]
                V[j] = _solve_linear_system(a_mat, b_vec)

        recon = [[sum(U[i][f] * V[j][f] for f in range(r)) for j in range(n)] for i in range(m)]
        sse = sum(
            (val - recon[i][j]) ** 2
            for i in range(m)
            for j, val in obs_u[i]
        )
        return {
            "status": "CONVERGED",
            "rank": r,
            "observed_rmse": round(math.sqrt(sse / float(total_obs)), 6),
            "U": [[round(x, 6) for x in row] for row in U],
            "V": [[round(x, 6) for x in row] for row in V],
            "reconstructed": [[round(x, 6) for x in row] for row in recon],
            "is_authorization_grant": False,
        }
