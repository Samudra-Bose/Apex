"""V34 Meta-Cognitive Synthesizer, Spectral Graph Analyzer & Conformal Calibrator.

Implements:
- SpectralGraphAnalyzer: builds undirected Laplacian L = D - A for a task/capability
  dependency graph, detects connected components, and estimates the Fiedler algebraic
  connectivity (lambda_2) via shifted power iteration to spot structural bottlenecks.
- ConformalCalibrator: split/online conformal prediction interval calculator providing
  finite-sample distribution-free coverage bounds (1 - alpha).
- AdaptivePipelineSynthesizer: selects the minimal sufficient V20-V34 execution
  profile and active V-layers for a given problem without redundant overhead.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple


class SpectralGraphAnalyzer:
    """Computes Laplacian connectivity and bottleneck metrics for capability/CPG graphs."""

    @staticmethod
    def analyze(nodes: Sequence[str], edges: Sequence[Tuple[str, str]]) -> Dict[str, Any]:
        node_list = list(dict.fromkeys(str(n) for n in nodes))
        n = len(node_list)
        if n == 0:
            return {
                "node_count": 0,
                "edge_count": 0,
                "components": 0,
                "algebraic_connectivity": 0.0,
                "bottleneck_risk": "EMPTY",
                "is_authorization_grant": False,
            }
        idx = {name: i for i, name in enumerate(node_list)}
        adj: List[List[float]] = [[0.0] * n for _ in range(n)]
        edge_count = 0
        for u, v in edges:
            su, sv = str(u), str(v)
            if su in idx and sv in idx and su != sv:
                iu, iv = idx[su], idx[sv]
                if adj[iu][iv] == 0.0:
                    adj[iu][iv] = 1.0
                    adj[iv][iu] = 1.0
                    edge_count += 1

        # Count connected components via BFS
        visited = [False] * n
        components = 0
        for start in range(n):
            if not visited[start]:
                components += 1
                stack = [start]
                visited[start] = True
                while stack:
                    cur = stack.pop()
                    for nxt in range(n):
                        if adj[cur][nxt] > 0.0 and not visited[nxt]:
                            visited[nxt] = True
                            stack.append(nxt)

        if n == 1 or components > 1:
            lambda_2 = 0.0
        else:
            # Laplacian L = D - A; max degree bound <= 2 * max_deg
            deg = [sum(adj[i]) for i in range(n)]
            lap = [[0.0] * n for _ in range(n)]
            for i in range(n):
                lap[i][i] = deg[i]
                for j in range(n):
                    if i != j:
                        lap[i][j] = -adj[i][j]

            # Shifted matrix M = shift * I - L; largest eigenvalue of M orthogonal to 1 is shift - lambda_2
            shift = 2.0 * max(deg) + 1.0
            vec = [float(i + 1) for i in range(n)]
            # Project orthogonal to all-ones vector
            mean_v = sum(vec) / float(n)
            vec = [x - mean_v for x in vec]
            norm_v = math.sqrt(sum(x * x for x in vec)) or 1.0
            vec = [x / norm_v for x in vec]

            rayleigh_m = 0.0
            for _ in range(60):
                nxt_vec = [0.0] * n
                for i in range(n):
                    lx = sum(lap[i][j] * vec[j] for j in range(n))
                    nxt_vec[i] = shift * vec[i] - lx
                mean_nv = sum(nxt_vec) / float(n)
                nxt_vec = [x - mean_nv for x in nxt_vec]
                norm_nv = math.sqrt(sum(x * x for x in nxt_vec))
                if norm_nv < 1e-12:
                    rayleigh_m = shift
                    break
                vec = [x / norm_nv for x in nxt_vec]
                # Rayleigh quotient of M
                m_vec = [
                    shift * vec[i] - sum(lap[i][j] * vec[j] for j in range(n))
                    for i in range(n)
                ]
                rayleigh_m = sum(vec[i] * m_vec[i] for i in range(n))
            lambda_2 = max(0.0, round(shift - rayleigh_m, 6))

        bottleneck = (
            "DISCONNECTED"
            if components > 1
            else ("TIGHT_BOTTLENECK" if lambda_2 < 0.35 and n > 2 else "WELL_CONNECTED")
        )
        return {
            "node_count": n,
            "edge_count": edge_count,
            "components": components,
            "algebraic_connectivity": lambda_2,
            "bottleneck_risk": bottleneck,
            "is_authorization_grant": False,
        }


class ConformalCalibrator:
    """Distribution-free split/online conformal prediction interval calibrator."""

    def __init__(self, alpha: float = 0.10) -> None:
        if not (0.0 < float(alpha) < 1.0):
            raise ValueError("alpha_must_be_in_open_unit_interval")
        self.alpha = float(alpha)
        self._residuals: List[float] = []

    def observe_residual(self, predicted: float, actual: float) -> float:
        p, a = float(predicted), float(actual)
        if not (math.isfinite(p) and math.isfinite(a)):
            raise ValueError("non_finite_conformal_observation")
        r = abs(p - a)
        self._residuals.append(r)
        return round(r, 9)

    def predict_interval(self, point_prediction: float) -> Dict[str, Any]:
        pred = float(point_prediction)
        if not math.isfinite(pred):
            raise ValueError("non_finite_point_prediction")
        n = len(self._residuals)
        if n == 0:
            radius = 0.25
        else:
            sorted_r = sorted(self._residuals)
            # Finite-sample conformal quantile: ceil((n + 1) * (1 - alpha)) / n
            q_idx = min(n - 1, max(0, math.ceil((n + 1) * (1.0 - self.alpha)) - 1))
            radius = sorted_r[q_idx]
        return {
            "point_prediction": round(pred, 6),
            "lower_bound": round(max(0.0, pred - radius), 6),
            "upper_bound": round(min(1.0, pred + radius), 6),
            "interval_radius": round(radius, 6),
            "target_coverage": round(1.0 - self.alpha, 4),
            "calibration_samples": n,
            "is_authorization_grant": False,
        }


class AdaptivePipelineSynthesizer:
    """Selects minimal sufficient V20-V34 execution profile and active V-layers."""

    @staticmethod
    def synthesize(
        *,
        complexity: str,
        risk: str,
        uncertainty: float,
        has_causal_payload: bool,
        has_v33_payload: bool,
        has_graph_payload: bool,
        failure_count: int = 0,
    ) -> Dict[str, Any]:
        if failure_count >= 2:
            profile = "RECOVERY_RESILIENCE"
            active_layers = ["V22_BELIEF", "V23_RECOVERY", "V32_CAUSAL", "V33_METACOG", "V34_CONFORMAL"]
        elif (
            complexity == "simple"
            and risk in ("R0", "R1")
            and uncertainty <= 0.25
            and not has_causal_payload
            and not has_v33_payload
            and not has_graph_payload
        ):
            profile = "REFLEX_FAST_PATH"
            active_layers = ["V20_CORE", "V34_CONFORMAL"]
        elif has_causal_payload or has_graph_payload:
            profile = "CAUSAL_NEURO_SYMBOLIC"
            active_layers = [
                "V20_CORE",
                "V22_BELIEF",
                "V23_CPG",
                "V31_NEURO_SYMBOLIC",
                "V32_CAUSAL",
                "V34_CAUSAL_FUSION",
                "V34_SPECTRAL",
            ]
        elif has_v33_payload or risk in ("R2", "R3") or complexity == "complex" or uncertainty > 0.45:
            profile = "FULL_SOVEREIGN_V34"
            active_layers = [
                "V20_CORE",
                "V22_BELIEF",
                "V23_CPG",
                "V25_WORLD_MODEL",
                "V26_SYNTHESIS",
                "V30_MATH_OPT",
                "V31_NEURO_SYMBOLIC",
                "V32_EQUILIBRIUM",
                "V33_TRANSCENDENT",
                "V34_UNIFIED_FUSION",
            ]
        else:
            profile = "BALANCED_ADAPTIVE"
            active_layers = ["V20_CORE", "V22_BELIEF", "V23_CPG", "V33_METACOG", "V34_CONFORMAL"]

        return {
            "profile": profile,
            "active_layers": active_layers,
            "delegate_to_v33": profile in ("FULL_SOVEREIGN_V34", "RECOVERY_RESILIENCE", "CAUSAL_NEURO_SYMBOLIC"),
            "is_authorization_grant": False,
        }
