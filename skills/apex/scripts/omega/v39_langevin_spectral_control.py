"""V39 Unadjusted Langevin MCMC, Adaptive Conformal Control (ACI) & Deflated SVD.

Pure stdlib posterior sampling, non-stationary conformal control, and spectral decomposition (`is_authorization_grant = False`):
- LangevinPosteriorSampler: Euler-Maruyama discretized Langevin dynamics
  x_{t+1} = x_t - eta * grad_U(x_t) + sqrt(2*eta) * Normal(0, I) sampling multi-modal
  or non-Gaussian posteriors with burn-in and posterior mean/std diagnostics.
- AdaptiveConformalController: Gibbs & Candes online Adaptive Conformal Inference (ACI)
  updating alpha_{t+1} = clip(alpha_t + gamma * (alpha_target - err_t)) to guarantee
  long-run empirical coverage even under distribution drift.
- TruncatedSVDSubspaceProjector: Deterministic deflated power-iteration SVD extracting
  top-k singular values sigma_r, right singular basis V_k, and explained variance ratio.
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Dict, List, Sequence


class LangevinPosteriorSampler:
    """Unadjusted Langevin Algorithm (ULA) gradient-based MCMC posterior sampler."""

    @staticmethod
    def sample(
        grad_potential_fn: Callable[[Sequence[float]], Sequence[float]],
        init_x: Sequence[float],
        *,
        step_size: float = 0.05,
        n_steps: int = 400,
        burn_in: int = 100,
        seed: int = 39,
    ) -> Dict[str, Any]:
        x = [float(v) for v in init_x]
        d = len(x)
        if d == 0 or not all(math.isfinite(v) for v in x):
            raise ValueError("invalid_langevin_init")
        eta = float(step_size)
        if not (math.isfinite(eta) and eta > 0.0):
            raise ValueError("invalid_langevin_step_size")

        rng = random.Random(seed)
        noise_scale = math.sqrt(2.0 * eta)
        kept: List[List[float]] = []

        total = max(10, int(n_steps))
        burn = max(0, min(total - 1, int(burn_in)))
        for t in range(total):
            grad = [float(g) for g in grad_potential_fn(x)]
            if len(grad) != d or not all(math.isfinite(g) for g in grad):
                raise ValueError("non_finite_langevin_gradient")
            # Clip gradient step for numerical safety in unbounded potentials
            x = [
                x[i] - eta * max(-20.0, min(20.0, grad[i])) + noise_scale * rng.gauss(0.0, 1.0)
                for i in range(d)
            ]
            if t >= burn:
                kept.append(x[:])

        k_n = len(kept)
        mean = [sum(row[i] for row in kept) / float(k_n) for i in range(d)]
        std = [
            math.sqrt(sum((row[i] - mean[i]) ** 2 for row in kept) / float(k_n))
            for i in range(d)
        ]
        return {
            "status": "SAMPLED",
            "n_kept_samples": k_n,
            "posterior_mean": [round(m, 6) for m in mean],
            "posterior_std": [round(s, 6) for s in std],
            "is_authorization_grant": False,
        }


class AdaptiveConformalController:
    """Gibbs & Candes Adaptive Conformal Inference (ACI) for drifting coverage streams."""

    def __init__(self, *, target_alpha: float = 0.10, gamma: float = 0.05) -> None:
        if not (0.0 < float(target_alpha) < 1.0) or not (0.0 < float(gamma) <= 1.0):
            raise ValueError("invalid_aci_hyperparameters")
        self.target_alpha = float(target_alpha)
        self.gamma = float(gamma)
        self.alpha_t = float(target_alpha)
        self._residuals: List[float] = []
        self._errors: List[int] = []

    def current_radius(self) -> float:
        n = len(self._residuals)
        if n == 0:
            return 0.25
        sorted_r = sorted(self._residuals)
        q = min(1.0, max(0.0, 1.0 - self.alpha_t))
        idx = min(n - 1, max(0, int(math.ceil(q * n)) - 1))
        return float(sorted_r[idx])

    def update(self, predicted: float, actual: float) -> Dict[str, Any]:
        p, a = float(predicted), float(actual)
        if not (math.isfinite(p) and math.isfinite(a)):
            raise ValueError("non_finite_aci_observation")
        rad = self.current_radius()
        err = 1 if abs(p - a) > rad else 0
        self._residuals.append(abs(p - a))
        self._errors.append(err)
        self.alpha_t = max(0.005, min(0.95, self.alpha_t + self.gamma * (self.target_alpha - err)))
        emp_cov = 1.0 - (sum(self._errors) / float(len(self._errors)))
        return {
            "covered": bool(err == 0),
            "interval_radius": round(rad, 6),
            "next_alpha_t": round(self.alpha_t, 6),
            "empirical_coverage": round(emp_cov, 6),
            "target_coverage": round(1.0 - self.target_alpha, 4),
            "is_authorization_grant": False,
        }


class TruncatedSVDSubspaceProjector:
    """Deterministic deflated power-iteration top-k SVD for feature matrices."""

    @staticmethod
    def fit_transform(matrix: Sequence[Sequence[float]], *, rank: int = 2, iters: int = 50) -> Dict[str, Any]:
        if not matrix or not matrix[0]:
            raise ValueError("empty_svd_matrix")
        m, n = len(matrix), len(matrix[0])
        rem = [[float(v) for v in row] for row in matrix]
        for row in rem:
            if len(row) != n or not all(math.isfinite(v) for v in row):
                raise ValueError("invalid_svd_matrix")

        total_energy = sum(v * v for row in rem for v in row)
        k = max(1, min(int(rank), m, n))
        singular_values: List[float] = []
        v_basis: List[List[float]] = []

        for comp in range(k):
            v = [1.0 if j == (comp % n) else 0.1 / math.sqrt(float(n)) for j in range(n)]
            nv = math.sqrt(sum(val * val for val in v)) or 1.0
            v = [val / nv for val in v]

            sigma = 0.0
            u = [0.0] * m
            for _ in range(max(10, int(iters))):
                u = [sum(rem[i][j] * v[j] for j in range(n)) for i in range(m)]
                nu = math.sqrt(sum(val * val for val in u))
                if nu < 1e-12:
                    sigma = 0.0
                    break
                u = [val / nu for val in u]
                v_nxt = [sum(rem[i][j] * u[i] for i in range(m)) for j in range(n)]
                nv = math.sqrt(sum(val * val for val in v_nxt))
                if nv < 1e-12:
                    sigma = 0.0
                    break
                v = [val / nv for val in v_nxt]
                sigma = nv

            singular_values.append(round(sigma, 6))
            v_basis.append([round(val, 6) for val in v])
            if sigma > 1e-12:
                for i in range(m):
                    for j in range(n):
                        rem[i][j] -= sigma * u[i] * v[j]

        captured = sum(s * s for s in singular_values)
        explained = min(1.0, captured / total_energy) if total_energy > 1e-12 else 1.0
        projected = [
            [round(sum(float(matrix[i][j]) * v_basis[comp][j] for j in range(n)), 6) for comp in range(k)]
            for i in range(m)
        ]
        return {
            "status": "DECOMPOSED",
            "singular_values": singular_values,
            "explained_variance_ratio": round(explained, 6),
            "right_basis_V": v_basis,
            "projected": projected,
            "is_authorization_grant": False,
        }
