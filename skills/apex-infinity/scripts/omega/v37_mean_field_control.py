"""V37 Stochastic HJB Control PDE & Metropolis-Hastings Mean-Field Consensus.

Pure stdlib optimal stochastic control and multi-agent distributed agreement engines (`is_authorization_grant = False`):
- ApproximateHJBPolicyEvaluator: Finite-difference semi-Lagrangian Hamilton-Jacobi-Bellman
  solver over a bounded continuous state grid x in [x_min, x_max] with diffusion noise sigma,
  drift f(x, u) = a*x + b*u, and quadratic cost q*x^2 + r*u^2.
- MeanFieldMultiAgentConsensus: Metropolis-Hastings doubly-stochastic averaging consensus
  x_{t+1} = W x_t guaranteeing exponential convergence of N specialist confidence values.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple


class ApproximateHJBPolicyEvaluator:
    """Semi-Lagrangian discretized HJB Bellman solver with Brownian diffusion."""

    @staticmethod
    def solve_1d(
        *,
        x_min: float = -1.0,
        x_max: float = 1.0,
        grid_n: int = 21,
        actions: Sequence[float] = (-1.0, -0.5, 0.0, 0.5, 1.0),
        drift_a: float = 0.0,
        drift_b: float = 1.0,
        sigma: float = 0.15,
        q_cost: float = 1.0,
        r_cost: float = 0.25,
        dt: float = 0.1,
        discount: float = 0.95,
        iters: int = 60,
    ) -> Dict[str, Any]:
        n = max(5, int(grid_n))
        scalars = (x_min, x_max, drift_a, drift_b, sigma, q_cost, r_cost, dt, discount)
        if any(not math.isfinite(float(s)) for s in scalars):
            raise ValueError("non_finite_hjb_parameters")
        if not actions or any(not math.isfinite(float(a)) for a in actions):
            raise ValueError("invalid_hjb_actions")
        if x_max <= x_min or dt <= 0.0 or not (0.0 < discount < 1.0):
            raise ValueError("invalid_hjb_parameters")
        dx = (x_max - x_min) / float(n - 1)
        grid = [x_min + i * dx for i in range(n)]

        def interp_v(val_vec: Sequence[float], x_q: float) -> float:
            xc = max(x_min, min(x_max, x_q))
            pos = (xc - x_min) / dx
            i0 = min(n - 2, max(0, int(math.floor(pos))))
            w = pos - i0
            return (1.0 - w) * val_vec[i0] + w * val_vec[i0 + 1]

        V = [q_cost * (x * x) for x in grid]
        policy = [0.0] * n
        step_sd = abs(float(sigma)) * math.sqrt(max(1e-6, float(dt)))

        max_diff = 0.0
        for _ in range(max(1, int(iters))):
            v_next = [0.0] * n
            for i, x in enumerate(grid):
                best_val = math.inf
                best_u = float(actions[0])
                for u_raw in actions:
                    u = float(u_raw)
                    stage_cost = (q_cost * x * x + r_cost * u * u) * dt
                    mean_nxt = x + (drift_a * x + drift_b * u) * dt
                    # 3-point Gauss-Hermite expectation over +- sqrt(3) or symmetric binomial (+-step_sd)
                    exp_v = 0.5 * interp_v(V, mean_nxt + step_sd) + 0.5 * interp_v(V, mean_nxt - step_sd)
                    total = stage_cost + discount * exp_v
                    if total < best_val:
                        best_val = total
                        best_u = u
                v_next[i] = best_val
                policy[i] = best_u
            max_diff = max(abs(v_next[i] - V[i]) for i in range(n))
            V = v_next
            if max_diff < 1e-6:
                break

        return {
            "status": "CONVERGED" if max_diff < 1e-4 else "MAX_ITER_REACHED",
            "bellman_residual": round(max_diff, 8),
            "grid": [round(x, 4) for x in grid],
            "value_function": [round(v, 6) for v in V],
            "optimal_policy": [round(u, 4) for u in policy],
            "center_optimal_action": round(policy[n // 2], 4),
            "is_authorization_grant": False,
        }


class MeanFieldMultiAgentConsensus:
    """Metropolis-Hastings doubly-stochastic multi-agent belief consensus dynamics."""

    @staticmethod
    def converge(
        agents: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        initial_beliefs: Dict[str, float],
        *,
        rounds: int = 40,
        tol: float = 1e-6,
    ) -> Dict[str, Any]:
        names = list(dict.fromkeys(str(a) for a in agents))
        n = len(names)
        if n == 0:
            raise ValueError("empty_consensus_network")
        if not (math.isfinite(tol) and float(tol) > 0.0):
            raise ValueError("invalid_consensus_tolerance")
        idx = {name: i for i, name in enumerate(names)}
        neighbors: List[set[int]] = [set() for _ in range(n)]
        for u, v in edges:
            su, sv = str(u), str(v)
            if su in idx and sv in idx and su != sv:
                iu, iv = idx[su], idx[sv]
                neighbors[iu].add(iv)
                neighbors[iv].add(iu)

        # Build doubly stochastic Metropolis-Hastings weight matrix W
        deg = [len(neighbors[i]) for i in range(n)]
        W = [[0.0] * n for _ in range(n)]
        for i in range(n):
            off_sum = 0.0
            for j in neighbors[i]:
                w_ij = 1.0 / (1.0 + max(deg[i], deg[j]))
                W[i][j] = w_ij
                off_sum += w_ij
            W[i][i] = max(0.0, 1.0 - off_sum)

        x = [float(initial_beliefs.get(name, 0.5)) for name in names]
        if not all(math.isfinite(v) for v in x):
            raise ValueError("non_finite_initial_belief")
        target_avg = sum(x) / float(n)

        iters_used = 0
        spread = max(x) - min(x)
        for it in range(1, max(1, int(rounds)) + 1):
            iters_used = it
            x = [sum(W[i][j] * x[j] for j in range(n)) for i in range(n)]
            spread = max(x) - min(x)
            if spread < tol:
                break

        return {
            "converged": bool(spread < 1e-3),
            "iterations": iters_used,
            "final_spread": round(spread, 8),
            "consensus_mean": round(target_avg, 6),
            "agent_beliefs": {name: round(val, 6) for name, val in zip(names, x)},
            "is_authorization_grant": False,
        }
