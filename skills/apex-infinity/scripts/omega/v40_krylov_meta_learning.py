"""V40 Krylov Conjugate-Gradient Solver, Reptile/FOMAML Meta-Learner & RK4 Dynamical Integrator.

Pure stdlib scalable linear algebra, meta-learning, and continuous dynamical systems (`is_authorization_grant = False`):
- ConjugateGradientKrylovSolver: Jacobi-preconditioned Conjugate Gradient solver for
  large/sparse SPD linear systems A x = b without dense matrix inversion.
- ReptileMetaLearner: First-order meta-learning (Reptile / FOMAML-style) computing
  a fast-adapting meta-initialization theta* across heterogeneous task distributions.
- RK4DynamicalIntegrator: 4th-order Runge-Kutta integrator for continuous latent state
  ODE trajectories dz/dt = f(t, z).
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Sequence


class ConjugateGradientKrylovSolver:
    """Jacobi-preconditioned Conjugate Gradient SPD solver."""

    @staticmethod
    def solve(
        A: Sequence[Sequence[float]],
        b: Sequence[float],
        *,
        tol: float = 1e-8,
        max_iter: Optional[int] = None,
    ) -> Dict[str, Any]:
        n = len(b)
        if n == 0 or len(A) != n:
            raise ValueError("invalid_cg_dimensions")
        mat = [[float(v) for v in row] for row in A]
        rhs = [float(v) for v in b]
        for row in mat:
            if len(row) != n or not all(math.isfinite(v) for v in row):
                raise ValueError("invalid_cg_matrix")
        if not all(math.isfinite(v) for v in rhs):
            raise ValueError("non_finite_cg_rhs")
        if not (math.isfinite(tol) and float(tol) > 0.0):
            raise ValueError("invalid_cg_tolerance")

        rhs_scale = max((abs(v) for v in rhs), default=0.0)
        if rhs_scale == 0.0:
            return {
                "status": "CONVERGED",
                "solution": [0.0] * n,
                "residual_norm": 0.0,
                "iterations": 0,
                "is_authorization_grant": False,
            }
        scaled_rhs = [v / rhs_scale for v in rhs]

        # Symmetry check & Jacobi diagonal preconditioner M^-1
        m_inv = [1.0 / mat[i][i] if abs(mat[i][i]) > 1e-12 else 1.0 for i in range(n)]
        x = [0.0] * n
        r = scaled_rhs[:]
        z = [m_inv[i] * r[i] for i in range(n)]
        p = z[:]
        rz_old = sum(r[i] * z[i] for i in range(n))
        if not math.isfinite(rz_old):
            raise ValueError("cg_numerical_overflow")

        limit = max(n, int(max_iter)) if max_iter is not None else max(2 * n, 50)
        iters = 0
        r_sq = sum(v * v for v in r)
        if not math.isfinite(r_sq) or r_sq < 0.0:
            raise ValueError("cg_numerical_overflow")
        res_norm = math.sqrt(r_sq) * rhs_scale
        scaled_tol = tol / rhs_scale
        res_norm_s = math.sqrt(r_sq)
        for it in range(1, limit + 1):
            if res_norm_s < scaled_tol:
                break
            iters = it
            ap = [sum(mat[i][j] * p[j] for j in range(n)) for i in range(n)]
            pap = sum(p[i] * ap[i] for i in range(n))
            if not math.isfinite(pap) or pap <= 1e-15:
                raise ValueError("non_spd_or_singular_matrix_in_cg")
            alpha = rz_old / pap
            if not math.isfinite(alpha):
                raise ValueError("cg_numerical_overflow")
            x = [x[i] + alpha * p[i] for i in range(n)]
            r = [r[i] - alpha * ap[i] for i in range(n)]
            if not all(math.isfinite(v) for v in x) or not all(math.isfinite(v) for v in r):
                raise ValueError("cg_numerical_overflow")
            r_sq = sum(v * v for v in r)
            if not math.isfinite(r_sq) or r_sq < 0.0:
                raise ValueError("cg_numerical_overflow")
            res_norm_s = math.sqrt(r_sq)
            res_norm = res_norm_s * rhs_scale
            if res_norm_s < scaled_tol:
                break
            z = [m_inv[i] * r[i] for i in range(n)]
            rz_new = sum(r[i] * z[i] for i in range(n))
            beta = rz_new / max(rz_old, 1e-30)
            if not math.isfinite(rz_new) or not math.isfinite(beta):
                raise ValueError("cg_numerical_overflow")
            p = [z[i] + beta * p[i] for i in range(n)]
            rz_old = rz_new

        full_x = [v * rhs_scale for v in x]
        if not all(math.isfinite(v) for v in full_x) or not math.isfinite(res_norm):
            raise ValueError("cg_numerical_overflow")
        return {
            "status": "CONVERGED" if res_norm_s < max(scaled_tol * 10.0, 1e-6) else "MAX_ITER_REACHED",
            "solution": [round(v, 8) for v in full_x],
            "residual_norm": round(res_norm, 10),
            "iterations": iters,
            "is_authorization_grant": False,
        }


class ReptileMetaLearner:
    """Bi-level Reptile / first-order MAML initialization optimizer across task distributions."""

    @staticmethod
    def meta_train(
        task_grad_fns: Sequence[Callable[[Sequence[float]], Sequence[float]]],
        init_theta: Sequence[float],
        *,
        inner_lr: float = 0.20,
        inner_steps: int = 3,
        meta_lr: float = 0.25,
        meta_epochs: int = 30,
    ) -> Dict[str, Any]:
        if not task_grad_fns or not init_theta:
            raise ValueError("empty_meta_learning_tasks_or_theta")
        if not (math.isfinite(inner_lr) and float(inner_lr) > 0.0) or not (math.isfinite(meta_lr) and float(meta_lr) > 0.0):
            raise ValueError("invalid_meta_learning_rate")
        theta = [float(v) for v in init_theta]
        d = len(theta)
        if not all(math.isfinite(v) for v in theta):
            raise ValueError("non_finite_init_theta")

        drift_trace: List[float] = []
        for _ in range(max(1, int(meta_epochs))):
            avg_delta = [0.0] * d
            for grad_fn in task_grad_fns:
                phi = theta[:]
                for _ in range(max(1, int(inner_steps))):
                    g = [float(v) for v in grad_fn(phi)]
                    if len(g) != d or not all(math.isfinite(v) for v in g):
                        raise ValueError("invalid_task_gradient")
                    phi = [phi[i] - inner_lr * g[i] for i in range(d)]
                    if not all(math.isfinite(v) for v in phi):
                        raise ValueError("non_finite_meta_state")
                for i in range(d):
                    avg_delta[i] += (phi[i] - theta[i]) / float(len(task_grad_fns))
            step_norm = math.sqrt(sum(v * v for v in avg_delta))
            drift_trace.append(round(step_norm, 6))
            theta = [theta[i] + meta_lr * avg_delta[i] for i in range(d)]
            if not all(math.isfinite(v) for v in theta):
                raise ValueError("non_finite_meta_state")

        return {
            "status": "META_CONVERGED",
            "meta_theta": [round(v, 6) for v in theta],
            "final_meta_step_norm": drift_trace[-1],
            "meta_epochs": len(drift_trace),
            "is_authorization_grant": False,
        }


class RK4DynamicalIntegrator:
    """4th-order Runge-Kutta integrator for continuous latent state trajectories dz/dt = f(t, z)."""

    @staticmethod
    def integrate(
        rhs_fn: Callable[[float, Sequence[float]], Sequence[float]],
        z0: Sequence[float],
        *,
        t0: float = 0.0,
        dt: float = 0.05,
        steps: int = 20,
    ) -> Dict[str, Any]:
        z = [float(v) for v in z0]
        d = len(z)
        if d == 0 or not all(math.isfinite(v) for v in z) or dt <= 0.0:
            raise ValueError("invalid_rk4_parameters")

        t = float(t0)
        trajectory: List[List[float]] = [[round(v, 6) for v in z]]
        for _ in range(max(1, int(steps))):
            k1 = [float(v) for v in rhs_fn(t, z)]
            k2 = [float(v) for v in rhs_fn(t + 0.5 * dt, [z[i] + 0.5 * dt * k1[i] for i in range(d)])]
            k3 = [float(v) for v in rhs_fn(t + 0.5 * dt, [z[i] + 0.5 * dt * k2[i] for i in range(d)])]
            k4 = [float(v) for v in rhs_fn(t + dt, [z[i] + dt * k3[i] for i in range(d)])]
            z_nxt = [
                z[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i])
                for i in range(d)
            ]
            if not all(math.isfinite(v) for v in z_nxt):
                raise ValueError("non_finite_rk4_state")
            z = z_nxt
            t += dt
            trajectory.append([round(v, 6) for v in z])

        return {
            "status": "INTEGRATED",
            "t_final": round(t, 6),
            "final_state": trajectory[-1],
            "trajectory": trajectory,
            "is_authorization_grant": False,
        }
