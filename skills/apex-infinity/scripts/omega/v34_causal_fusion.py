"""V34 Causal-Neural-Symbolic Fusion & Do-Calculus Graph Engine.

Implements:
- StructuralCausalModel: linear-additive SCM with do(X=x) graph mutilation,
  topological forward propagation, Average Treatment Effect (ATE), and
  counterfactual abduction-action-prediction residuals.
- NeuroSymbolicFusionEngine: fuses Neural hypotheses, Symbolic hard-constraint
  vetoes, Probabilistic posteriors, and Causal ATE signals into a calibrated
  consensus vector. Never expands execution authority (`is_authorization_grant=False`).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


class StructuralCausalModel:
    """Deterministic Structural Causal Model (SCM) supporting do-interventions and counterfactuals."""

    def __init__(
        self,
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
        base_noise: Optional[Mapping[str, float]] = None,
    ) -> None:
        self.nodes: List[str] = list(dict.fromkeys(str(n) for n in nodes))
        node_set = set(self.nodes)
        self.parents: Dict[str, List[Tuple[str, float]]] = {n: [] for n in self.nodes}
        self.children: Dict[str, List[str]] = {n: [] for n in self.nodes}
        for src, dst, weight in edges:
            s, d = str(src), str(dst)
            w = float(weight)
            if s not in node_set or d not in node_set:
                raise ValueError(f"edge_references_unknown_node:{s}->{d}")
            if s == d:
                raise ValueError(f"self_loop_not_allowed:{s}")
            if not math.isfinite(w):
                raise ValueError(f"non_finite_edge_weight:{s}->{d}")
            self.parents[d].append((s, w))
            self.children[s].append(d)
        self.topo_order: List[str] = self._topological_sort()
        self.base_noise: Dict[str, float] = {
            n: float(base_noise.get(n, 0.0)) if base_noise else 0.0 for n in self.nodes
        }

    def _topological_sort(self) -> List[str]:
        indeg = {n: len(self.parents[n]) for n in self.nodes}
        queue = [n for n in self.nodes if indeg[n] == 0]
        order: List[str] = []
        while queue:
            cur = queue.pop(0)
            order.append(cur)
            for ch in self.children[cur]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    queue.append(ch)
        if len(order) != len(self.nodes):
            raise ValueError("scm_cycle_detected")
        return order

    def evaluate(
        self,
        interventions: Optional[Mapping[str, float]] = None,
        noise_override: Optional[Mapping[str, float]] = None,
    ) -> Dict[str, float]:
        """Evaluate SCM under optional do(X=x) interventions (mutilates incoming edges to intervened nodes)."""
        do_map = {str(k): float(v) for k, v in (interventions or {}).items()}
        for k, v in do_map.items():
            if k not in self.parents:
                raise ValueError(f"unknown_intervention_node:{k}")
            if not math.isfinite(v):
                raise ValueError(f"non_finite_intervention:{k}")
        noise = dict(self.base_noise)
        if noise_override:
            for k, v in noise_override.items():
                val = float(v)
                if not math.isfinite(val):
                    raise ValueError(f"non_finite_noise:{k}")
                noise[str(k)] = val

        values: Dict[str, float] = {}
        for node in self.topo_order:
            if node in do_map:
                values[node] = do_map[node]
            else:
                parent_sum = sum(w * values[p] for p, w in self.parents[node])
                values[node] = round(parent_sum + noise.get(node, 0.0), 9)
        return values

    def average_treatment_effect(
        self,
        treatment: str,
        outcome: str,
        *,
        treat_high: float = 1.0,
        treat_low: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute exact interventional ATE = E[Y | do(T=high)] - E[Y | do(T=low)]."""
        if treatment not in self.parents or outcome not in self.parents:
            raise ValueError(f"unknown_node_in_ate:{treatment}->{outcome}")
        high_vals = self.evaluate(interventions={treatment: treat_high})
        low_vals = self.evaluate(interventions={treatment: treat_low})
        ate = round(high_vals[outcome] - low_vals[outcome], 9)
        return {
            "treatment": treatment,
            "outcome": outcome,
            "y_do_high": high_vals[outcome],
            "y_do_low": low_vals[outcome],
            "ate": ate,
            "is_authorization_grant": False,
        }

    def counterfactual(
        self,
        observed: Mapping[str, float],
        interventions: Mapping[str, float],
        target: str,
    ) -> Dict[str, Any]:
        """3-step Pearl counterfactual: Abduction (infer U) -> Action (do) -> Prediction."""
        if target not in self.parents:
            raise ValueError(f"unknown_counterfactual_target:{target}")
        obs_clean = {str(k): float(v) for k, v in observed.items()}
        # Step 1: Abduction — recover exogenous noise U_i = V_i - sum(w_p * V_p)
        abduced_noise: Dict[str, float] = {}
        for node in self.topo_order:
            if node in obs_clean:
                parent_sum = sum(
                    w * obs_clean.get(p, self.base_noise.get(p, 0.0))
                    for p, w in self.parents[node]
                )
                abduced_noise[node] = obs_clean[node] - parent_sum
            else:
                abduced_noise[node] = self.base_noise.get(node, 0.0)
        # Step 2 & 3: Action + Prediction
        cf_vals = self.evaluate(interventions=interventions, noise_override=abduced_noise)
        obs_target = obs_clean.get(target)
        delta = round(cf_vals[target] - obs_target, 9) if obs_target is not None else None
        return {
            "target": target,
            "observed_value": obs_target,
            "counterfactual_value": cf_vals[target],
            "counterfactual_delta": delta,
            "interventions": {str(k): float(v) for k, v in interventions.items()},
            "is_authorization_grant": False,
        }


class NeuroSymbolicFusionEngine:
    """Fuses Neural, Symbolic, Probabilistic, and Causal signals with hard symbolic veto."""

    @staticmethod
    def fuse(
        *,
        neural_score: float,
        probabilistic_score: float,
        causal_ate: float,
        symbolic_constraints_ok: bool,
        weights: Tuple[float, float, float] = (0.35, 0.40, 0.25),
    ) -> Dict[str, Any]:
        for name, val in (
            ("neural_score", neural_score),
            ("probabilistic_score", probabilistic_score),
            ("causal_ate", causal_ate),
        ):
            if not math.isfinite(float(val)):
                raise ValueError(f"non_finite_fusion_input:{name}")
        w_n, w_p, w_c = weights
        w_sum = w_n + w_p + w_c
        if w_sum <= 0.0 or not math.isfinite(w_sum):
            raise ValueError("invalid_fusion_weights")

        n_clamped = max(0.0, min(1.0, float(neural_score)))
        p_clamped = max(0.0, min(1.0, float(probabilistic_score)))
        # Logistic squash of causal ATE into (0, 1) so positive causal lift boosts confidence
        c_bounded = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, float(causal_ate)))))

        raw_fused = (w_n * n_clamped + w_p * p_clamped + w_c * c_bounded) / w_sum
        if not symbolic_constraints_ok:
            return {
                "accepted": False,
                "verdict": "BLOCKED_BY_SYMBOLIC_CONSTRAINTS",
                "fused_confidence": 0.0,
                "components": {
                    "neural": round(n_clamped, 6),
                    "probabilistic": round(p_clamped, 6),
                    "causal_sigmoid": round(c_bounded, 6),
                    "symbolic_ok": False,
                },
                "disagreement_spread": round(max(n_clamped, p_clamped, c_bounded) - min(n_clamped, p_clamped, c_bounded), 6),
                "is_authorization_grant": False,
            }

        spread = max(n_clamped, p_clamped, c_bounded) - min(n_clamped, p_clamped, c_bounded)
        verdict = "HIGH_DISAGREEMENT_REVIEW" if spread > 0.45 else "CONSENSUS_VERIFIED"
        return {
            "accepted": True,
            "verdict": verdict,
            "fused_confidence": round(raw_fused, 6),
            "components": {
                "neural": round(n_clamped, 6),
                "probabilistic": round(p_clamped, 6),
                "causal_sigmoid": round(c_bounded, 6),
                "symbolic_ok": True,
            },
            "disagreement_spread": round(spread, 6),
            "is_authorization_grant": False,
        }
