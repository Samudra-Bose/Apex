"""V40 Lyapunov Stability Monitor & Autonomous Cross-Engine Problem Router.

Unites V20-V40 capabilities dynamically rather than as isolated version silos (`is_authorization_grant = False`):
- LyapunovStabilityMonitor: Evaluates V(x_t) = 0.5 * ||x_t||_P^2 along a state trajectory
  and verifies contraction / non-divergence (V(x_T) <= V(x_0)).
- CrossEngineProblemRouter: Inspects structural telemetry and composes the optimal set of
  mathematical/cognitive engines across V30-V40 for the current task.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence


class LyapunovStabilityMonitor:
    """Monitors quadratic Lyapunov energy V(x) = 0.5 * x^T P x across trajectory states."""

    @staticmethod
    def verify_trajectory(
        trajectory: Sequence[Sequence[float]],
        *,
        P: Optional[Sequence[Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        if len(trajectory) < 2:
            raise ValueError("lyapunov_requires_at_least_two_states")
        d = len(trajectory[0])
        if d == 0:
            raise ValueError("empty_state_dimension")
        p_mat = (
            [[1.0 if i == j else 0.0 for j in range(d)] for i in range(d)]
            if P is None
            else [[float(v) for v in row] for row in P]
        )

        energies: List[float] = []
        for state in trajectory:
            if len(state) != d:
                raise ValueError("ragged_trajectory_state")
            x = [float(v) for v in state]
            if not all(math.isfinite(v) for v in x):
                raise ValueError("non_finite_trajectory_state")
            v_x = 0.5 * sum(x[i] * p_mat[i][j] * x[j] for i in range(d) for j in range(d))
            energies.append(round(v_x, 8))

        monotone_decreasing = all(energies[k + 1] <= energies[k] + 1e-7 for k in range(len(energies) - 1))
        contractive_end = energies[-1] <= energies[0] + 1e-7
        return {
            "lyapunov_stable": bool(contractive_end),
            "monotone_decreasing": bool(monotone_decreasing),
            "initial_energy": energies[0],
            "final_energy": energies[-1],
            "max_energy": max(energies),
            "is_authorization_grant": False,
        }


class CrossEngineProblemRouter:
    """Dynamically synthesizes a cross-version mathematical & cognitive execution plan across V30-V40."""

    @staticmethod
    def route(
        *,
        complexity: str,
        risk: str,
        uncertainty: float,
        has_sparse_spd: bool = False,
        has_meta_tasks: bool = False,
        has_trajectory: bool = False,
        has_confounders: bool = False,
        has_qubo: bool = False,
        has_causal_graph: bool = False,
    ) -> Dict[str, Any]:
        selected: List[str] = []
        if has_sparse_spd:
            selected.append("V40_KRYLOV_CG")
        if has_meta_tasks:
            selected.append("V40_REPTILE_META_LEARNER")
        if has_trajectory:
            selected.extend(["V40_RK4_INTEGRATOR", "V40_LYAPUNOV_MONITOR"])
        if has_confounders:
            selected.append("V39_DOUBLE_ML_CAUSAL")
        if has_qubo:
            selected.append("V38_QUBO_QUANTUM_ANNEALING")
        if has_causal_graph:
            selected.append("V34_STRUCTURAL_CAUSAL_FUSION")
        if risk in ("R2", "R3") or complexity in ("moderate", "complex") or uncertainty > 0.30:
            selected.extend(["V38_RED_TEAM_CRITIC", "V36_PAC_BAYES_CERTIFIER", "V39_ADAPTIVE_CONFORMAL_ACI"])
        if not selected:
            selected.append("V40_REFLEX_FAST_PATH")

        # Deduplicate while preserving deterministic synthesis order
        ordered = list(dict.fromkeys(selected))
        return {
            "selected_engines": ordered,
            "is_reflex": ordered == ["V40_REFLEX_FAST_PATH"],
            "is_authorization_grant": False,
        }
