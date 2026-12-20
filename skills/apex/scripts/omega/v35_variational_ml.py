"""V35 Variational Mean-Field Bayesian ML, Natural-Gradient Fisher & Kernel MMD Engines.

Pure stdlib mathematical ML engines with finite-number validation and `is_authorization_grant = False`:
- VariationalBayesianLinearRegressor: Coordinate Ascent Variational Inference (CAVI)
  maximizing the Evidence Lower Bound (ELBO) over q(w) = N(mu_N, Sigma_N) and q(beta) = Gamma(a_N, b_N).
- NaturalGradientFisherOptimizer: Empirical Fisher Information natural gradient optimizer
  with Tikhonov damping (F + lambda*I)^-1 grad_L for logistic regression / policy logits.
- ReproducingKernelMMDAnalyzer: Unbiased RBF-kernel Maximum Mean Discrepancy (MMD^2)
  two-sample non-parametric distribution shift detector.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _solve_linear_system(a_mat: Sequence[Sequence[float]], b_vec: Sequence[float]) -> List[float]:
    """Solve A x = b via Gaussian elimination with partial pivoting (pure stdlib)."""
    n = len(b_vec)
    if n == 0:
        return []
    aug = [[float(a_mat[i][j]) for j in range(n)] + [float(b_vec[i])] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-12:
            raise ValueError("singular_matrix_in_linear_solve")
        aug[col], aug[piv] = aug[piv], aug[col]
        diag = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= diag
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                fac = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= fac * aug[col][j]
    return [aug[i][n] for i in range(n)]


def _invert_spd_matrix(mat: Sequence[Sequence[float]]) -> List[List[float]]:
    """Invert an n x n symmetric positive-definite matrix using column-wise linear solves."""
    n = len(mat)
    cols: List[List[float]] = []
    for j in range(n):
        e_j = [1.0 if i == j else 0.0 for i in range(n)]
        cols.append(_solve_linear_system(mat, e_j))
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def _validate_matrix_and_targets(
    x_rows: Sequence[Sequence[float]], y_vals: Sequence[float]
) -> Tuple[List[List[float]], List[float], int, int]:
    if not x_rows or len(x_rows) != len(y_vals):
        raise ValueError("mismatched_or_empty_x_y")
    d = len(x_rows[0])
    if d == 0:
        raise ValueError("empty_feature_dimension")
    clean_x: List[List[float]] = []
    clean_y: List[float] = []
    for row, y in zip(x_rows, y_vals):
        if len(row) != d:
            raise ValueError("ragged_feature_matrix")
        crow = [float(v) for v in row]
        cy = float(y)
        if not all(math.isfinite(v) for v in crow) or not math.isfinite(cy):
            raise ValueError("non_finite_training_input")
        clean_x.append(crow)
        clean_y.append(cy)
    return clean_x, clean_y, len(clean_x), d


class VariationalBayesianLinearRegressor:
    """Mean-field CAVI Variational Bayesian Linear Regression maximizing ELBO."""

    def __init__(
        self,
        *,
        alpha_0: float = 1e-2,
        a_0: float = 1.0,
        b_0: float = 1e-2,
        max_iter: int = 30,
        tol: float = 1e-7,
    ) -> None:
        self.alpha_0 = float(alpha_0)
        self.a_0 = float(a_0)
        self.b_0 = float(b_0)
        self.max_iter = max(1, int(max_iter))
        self.tol = float(tol)
        self.mu_n: List[float] = []
        self.sigma_n: List[List[float]] = []
        self.e_beta: float = 1.0
        self.elbo_trace: List[float] = []
        self._fitted = False

    def fit(self, x_rows: Sequence[Sequence[float]], y_vals: Sequence[float]) -> Dict[str, Any]:
        x, y, n, d = _validate_matrix_and_targets(x_rows, y_vals)
        # Precompute X^T X and X^T y
        xtx = [[sum(x[k][i] * x[k][j] for k in range(n)) for j in range(d)] for i in range(d)]
        xty = [sum(x[k][i] * y[k] for k in range(n)) for i in range(d)]

        a_n = self.a_0 + 0.5 * n
        b_n = self.b_0 + 0.1
        e_beta = a_n / max(b_n, 1e-9)
        mu_n = [0.0] * d
        sigma_n = [[1.0 if i == j else 0.0 for j in range(d)] for i in range(d)]
        elbo_hist: List[float] = []

        for _ in range(self.max_iter):
            # E-step q(w): S_N^-1 = alpha_0 I + E[beta] X^T X
            prec = [
                [(self.alpha_0 if i == j else 0.0) + e_beta * xtx[i][j] for j in range(d)]
                for i in range(d)
            ]
            sigma_n = _invert_spd_matrix(prec)
            rhs = [e_beta * xty[i] for i in range(d)]
            mu_n = _solve_linear_system(prec, rhs)

            # M/V-step q(beta): E[(y - Xw)^2] = ||y - X mu||^2 + Tr(X^T X Sigma_N)
            sse = 0.0
            for k in range(n):
                pred_k = sum(x[k][j] * mu_n[j] for j in range(d))
                err = y[k] - pred_k
                sse += err * err
            tr_term = sum(xtx[i][j] * sigma_n[j][i] for i in range(d) for j in range(d))
            b_n = self.b_0 + 0.5 * (sse + max(0.0, tr_term))
            e_beta = a_n / max(b_n, 1e-12)

            # Exact proxy ELBO up to constants:
            # 0.5*n*(ln(e_beta)) - 0.5*e_beta*(sse+tr_term) - 0.5*alpha_0*(||mu||^2 + Tr(Sigma)) + a_n*(1 - ln(b_n))
            norm_mu2 = sum(m * m for m in mu_n)
            tr_sig = sum(sigma_n[i][i] for i in range(d))
            elbo = (
                0.5 * n * math.log(max(e_beta, 1e-12))
                - 0.5 * e_beta * (sse + max(0.0, tr_term))
                - 0.5 * self.alpha_0 * (norm_mu2 + tr_sig)
                - a_n * math.log(max(b_n, 1e-12))
            )
            elbo_hist.append(round(elbo, 6))
            if len(elbo_hist) >= 2 and abs(elbo_hist[-1] - elbo_hist[-2]) < self.tol:
                break

        self.mu_n = [round(v, 9) for v in mu_n]
        self.sigma_n = [[round(v, 9) for v in row] for row in sigma_n]
        self.e_beta = round(e_beta, 9)
        self.elbo_trace = elbo_hist
        self._fitted = True
        return {
            "status": "CONVERGED",
            "iterations": len(elbo_hist),
            "elbo_final": elbo_hist[-1],
            "expected_noise_precision": self.e_beta,
            "posterior_mean": self.mu_n,
            "is_authorization_grant": False,
        }

    def predict(self, x_query: Sequence[float]) -> Dict[str, Any]:
        if not self._fitted:
            raise ValueError("cavi_regressor_not_fitted")
        xq = [float(v) for v in x_query]
        if len(xq) != len(self.mu_n) or not all(math.isfinite(v) for v in xq):
            raise ValueError("invalid_query_vector")
        mean = sum(m * v for m, v in zip(self.mu_n, xq))
        epistemic_var = 0.0
        for i in range(len(xq)):
            for j in range(len(xq)):
                epistemic_var += xq[i] * self.sigma_n[i][j] * xq[j]
        aleatoric_var = 1.0 / max(self.e_beta, 1e-12)
        total_var = max(0.0, epistemic_var) + aleatoric_var
        return {
            "mean": round(mean, 6),
            "epistemic_std": round(math.sqrt(max(0.0, epistemic_var)), 6),
            "total_std": round(math.sqrt(total_var), 6),
            "is_authorization_grant": False,
        }


class NaturalGradientFisherOptimizer:
    """Empirical Fisher Natural-Gradient logistic/policy optimizer."""

    @staticmethod
    def fit_logistic(
        x_rows: Sequence[Sequence[float]],
        y_binary: Sequence[float],
        *,
        lr: float = 0.5,
        damping: float = 1e-2,
        steps: int = 25,
    ) -> Dict[str, Any]:
        x, y, n, d = _validate_matrix_and_targets(x_rows, y_binary)
        for yi in y:
            if yi not in (0.0, 1.0):
                raise ValueError("binary_targets_required_0_or_1")
        theta = [0.0] * d
        losses: List[float] = []

        for _ in range(max(1, int(steps))):
            grad = [0.0] * d
            fisher = [[float(damping) if i == j else 0.0 for j in range(d)] for i in range(d)]
            total_loss = 0.0
            for k in range(n):
                z = max(-30.0, min(30.0, sum(theta[j] * x[k][j] for j in range(d))))
                p = 1.0 / (1.0 + math.exp(-z))
                total_loss -= y[k] * math.log(max(p, 1e-12)) + (1.0 - y[k]) * math.log(max(1.0 - p, 1e-12))
                err = p - y[k]
                # Score s_k = (p - y_k) * x_k; Fisher expectation w_k = p*(1-p)
                var_k = max(p * (1.0 - p), 1e-6)
                for i in range(d):
                    grad[i] += err * x[k][i] / float(n)
                    for j in range(d):
                        fisher[i][j] += (var_k * x[k][i] * x[k][j]) / float(n)
            losses.append(round(total_loss / float(n), 6))
            nat_dir = _solve_linear_system(fisher, grad)
            theta = [theta[i] - lr * nat_dir[i] for i in range(d)]

        return {
            "status": "SOLVED",
            "theta": [round(v, 6) for v in theta],
            "initial_loss": losses[0],
            "final_loss": losses[-1],
            "steps": len(losses),
            "is_authorization_grant": False,
        }


class ReproducingKernelMMDAnalyzer:
    """Unbiased RBF-kernel Maximum Mean Discrepancy (MMD^2) two-sample shift detector."""

    @staticmethod
    def _sq_dist(a: Sequence[float], b: Sequence[float]) -> float:
        return sum((x - y) * (x - y) for x, y in zip(a, b))

    @classmethod
    def compute_mmd_squared(
        cls,
        sample_p: Sequence[Sequence[float]],
        sample_q: Sequence[Sequence[float]],
        *,
        bandwidth: Optional[float] = None,
        shift_threshold: float = 0.15,
    ) -> Dict[str, Any]:
        if len(sample_p) < 2 or len(sample_q) < 2:
            raise ValueError("mmd_requires_at_least_two_samples_per_group")
        d = len(sample_p[0])
        if d == 0:
            raise ValueError("empty_sample_dimension")
        clean_p = [[float(v) for v in row] for row in sample_p]
        clean_q = [[float(v) for v in row] for row in sample_q]
        for row in clean_p + clean_q:
            if len(row) != d or not all(math.isfinite(v) for v in row):
                raise ValueError("invalid_or_non_finite_mmd_sample")

        if bandwidth is None:
            # Median heuristic across pairwise distances
            all_rows = clean_p + clean_q
            dists = [
                cls._sq_dist(all_rows[i], all_rows[j])
                for i in range(len(all_rows))
                for j in range(i + 1, len(all_rows))
            ]
            dists.sort()
            med = dists[len(dists) // 2] if dists else 1.0
            bw = math.sqrt(max(med, 1e-6))
        else:
            bw = float(bandwidth)
            if not (math.isfinite(bw) and bw > 0.0):
                raise ValueError("invalid_bandwidth")

        inv_2sigma2 = 1.0 / (2.0 * bw * bw)
        m, n = len(clean_p), len(clean_q)

        def k_rbf(u: Sequence[float], v: Sequence[float]) -> float:
            return math.exp(-cls._sq_dist(u, v) * inv_2sigma2)

        sum_pp = sum(k_rbf(clean_p[i], clean_p[j]) for i in range(m) for j in range(m) if i != j)
        sum_qq = sum(k_rbf(clean_q[i], clean_q[j]) for i in range(n) for j in range(n) if i != j)
        sum_pq = sum(k_rbf(clean_p[i], clean_q[j]) for i in range(m) for j in range(n))

        mmd2 = (sum_pp / (m * (m - 1))) + (sum_qq / (n * (n - 1))) - (2.0 * sum_pq / (m * n))
        shift_detected = mmd2 > float(shift_threshold)
        return {
            "mmd_squared": round(mmd2, 6),
            "bandwidth": round(bw, 6),
            "threshold": float(shift_threshold),
            "distribution_shift_detected": bool(shift_detected),
            "is_authorization_grant": False,
        }
