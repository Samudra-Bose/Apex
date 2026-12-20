"""V33 AION Pillar II — Causal Fault Localization, Bayesian Diagnostics & Anti-Thrashing Governor.

Reuses V29 CorrelatedBayesianEngine, V30 ActiveInferencePOMDPPlanner,
V31 PageHinkleyDriftMonitor, and V32 AdaptiveKalmanFilter & StructuralCausalModel.
All outputs strictly set `is_authorization_grant = False`.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .asdvif_epistemic_experiment import CorrelatedBayesianEngine
from .v30_strategy_game_pomdp import ActiveInferencePOMDPPlanner
from .v31_ml_theory import PageHinkleyDriftMonitor
from .v32_causal_continual import StructuralCausalModel
from .v32_ml_stat_kalman import AdaptiveKalmanFilter


class CausalFaultLocalizer:
    """Bayesian spectrum + DAG upstream causal fault localizer."""

    @staticmethod
    def localize(
        *,
        candidates: Sequence[str],
        trace_observations: Sequence[Dict[str, Any]],
        dependency_edges: Sequence[Tuple[str, str]] = (),
        symptom_node: Optional[str] = None,
    ) -> Dict[str, Any]:
        hyps = list(dict.fromkeys(str(c) for c in candidates))
        if not hyps:
            return {"ranked": [], "top_cause": None, "entropy_bits": 0.0, "is_authorization_grant": False}

        uniform = 1.0 / float(len(hyps))
        priors = {h: uniform for h in hyps}

        # Convert execution traces into correlated-source likelihood observations
        obs_for_bayes: List[Tuple[str, Dict[str, float]]] = []
        for idx, tr in enumerate(trace_observations):
            src_root = str(tr.get("source_root_id") or tr.get("error_hash") or f"trace_{idx}")
            covered = set(str(x) for x in tr.get("covered", ()))
            passed = bool(tr.get("passed", False))
            likes: Dict[str, float] = {}
            for h in hyps:
                if passed:
                    likes[h] = 0.25 if h in covered else 0.90
                else:
                    likes[h] = 0.92 if h in covered else 0.12
            obs_for_bayes.append((src_root, likes))

        bayes_res = CorrelatedBayesianEngine.update_with_dependency_guard(
            priors=priors,
            observations=obs_for_bayes,
        )
        posterior = dict(bayes_res.get("posterior", priors))

        # Upstream causal attribution boost via V32 StructuralCausalModel over acyclic call/dep DAG
        scm = StructuralCausalModel()
        # Break back-edges deterministically via DFS cycle guard so DAG SCM remains active cleanly
        parents_map: Dict[str, List[str]] = {h: [] for h in hyps}
        indeg: Dict[str, int] = {h: 0 for h in hyps}
        hyp_set = set(hyps)
        cycles_broken = 0

        def _would_reach(src: str, dst: str) -> bool:
            stack, seen = [src], set()
            while stack:
                cur = stack.pop()
                if cur == dst:
                    return True
                for p in parents_map[cur]:
                    if p not in seen:
                        seen.add(p)
                        stack.append(p)
            return False

        for u, v in dependency_edges:
            su, sv = str(u), str(v)
            if su in hyp_set and sv in hyp_set and su != sv and su not in parents_map[sv]:
                if _would_reach(su, sv):
                    cycles_broken += 1
                    continue
                parents_map[sv].append(su)
                indeg[sv] += 1

        # Add structural fault propagation equations (only acyclic subgraph links)
        for h in hyps:
            ps = tuple(parents_map[h])
            if not ps:
                scm.add_equation(h, (), lambda _vals: 0.0)
            else:
                def _make_fn(par_names: Tuple[str, ...]):
                    return lambda vals: max([float(vals.get(p, 0.0)) * 0.85 for p in par_names] or [0.0])
                scm.add_equation(h, ps, _make_fn(ps))

        causal_lift: Dict[str, float] = {h: 0.0 for h in hyps}
        upstream_bonus: Dict[str, float] = {h: 0.0 for h in hyps}
        target = symptom_node if symptom_node in hyp_set else (max(hyps, key=lambda x: indeg[x]) if hyps else None)
        topo_order = scm._topological_order()
        if target and topo_order is not None:
            pos_map = {node: idx for idx, node in enumerate(topo_order)}
            target_pos = pos_map.get(target, len(topo_order) - 1)
            base_vals = scm.intervene(interventions={})
            base_sym = float(base_vals.get("values", {}).get(target, 0.0))
            for h in hyps:
                if h == target:
                    continue
                do_res = scm.intervene(interventions={h: 1.0})
                sym_val = float(do_res.get("values", {}).get(target, 0.0))
                lift = max(0.0, sym_val - base_sym)
                causal_lift[h] = lift
                if lift > 0.0:
                    upstream_bonus[h] = 0.5 * max(0, target_pos - pos_map.get(h, target_pos))

        # Combine Bayesian posterior with causal ATE lift + upstream topological distance bonus
        combined: List[Dict[str, Any]] = []
        raw_scores: Dict[str, float] = {}
        for h in hyps:
            p_b = float(posterior.get(h, 0.0))
            lift = float(causal_lift.get(h, 0.0))
            raw_scores[h] = p_b * (1.0 + 1.5 * lift + float(upstream_bonus.get(h, 0.0)))
        z_tot = sum(raw_scores.values()) or 1.0

        for h in hyps:
            norm_p = raw_scores[h] / z_tot
            combined.append(
                {
                    "candidate": h,
                    "posterior_fault_prob": round(norm_p, 6),
                    "trace_posterior": round(float(posterior.get(h, 0.0)), 6),
                    "upstream_causal_lift": round(float(causal_lift.get(h, 0.0)), 6),
                }
            )
        combined.sort(key=lambda r: (-r["posterior_fault_prob"], -r["upstream_causal_lift"], r["candidate"]))
        top_ent = -sum(
            r["posterior_fault_prob"] * math.log2(r["posterior_fault_prob"])
            for r in combined
            if r["posterior_fault_prob"] > 1e-12
        )
        return {
            "ranked": combined,
            "top_cause": combined[0]["candidate"] if combined else None,
            "entropy_bits": round(top_ent, 6),
            "cycles_broken": cycles_broken,
            "effective_independent_sources": int(bayes_res.get("effective_independent_sources", 0)),
            "correlated_duplicates": int(bayes_res.get("correlated_duplicates", 0)),
            "is_authorization_grant": False,
        }


class DiagnosticProbePlanner:
    """Active-Inference POMDP diagnostic probe selector enforcing Diagnose-Before-Patch."""

    @staticmethod
    def plan_probe(
        *,
        hypotheses: Sequence[str],
        belief: Sequence[float],
        probes: Sequence[Dict[str, Any]],
        entropy_threshold_bits: float = 0.65,
    ) -> Dict[str, Any]:
        hyps = [str(h) for h in hypotheses]
        raw_belief = [float(x) for x in belief]
        if any(not math.isfinite(x) or x < 0.0 for x in raw_belief) or not raw_belief:
            raise ValueError("invalid_or_non_finite_belief")
        b = [max(1e-6, x) for x in raw_belief]
        bz = sum(b) or 1.0
        b = [x / bz for x in b]
        entropy_bits = -sum(p * math.log2(p) for p in b if p > 1e-12)

        if not hyps or not probes or len(b) != len(hyps):
            return {
                "rule": "INSUFFICIENT_PROBE_SPEC",
                "recommended_probe": None,
                "diagnose_before_patch": False,
                "entropy_bits": round(entropy_bits, 6),
                "is_authorization_grant": False,
            }

        n_s = len(hyps)
        identity_T = [[1.0 if i == j else 0.0 for j in range(n_s)] for i in range(n_s)]
        actions: List[str] = []
        risk_matrix: Dict[str, List[float]] = {}
        transition_matrix: Dict[str, List[List[float]]] = {}
        observation_matrix: Dict[str, List[List[float]]] = {}
        voi_scores: Dict[str, float] = {}

        for pr in probes:
            aid = str(pr["id"])
            cost = max(0.05, float(pr.get("cost", 1.0)))
            raw_hp = pr.get("hit_probs")
            if raw_hp is None:
                dist_probs = [0.5] * n_s
            else:
                if any(not math.isfinite(float(v)) for v in raw_hp):
                    raise ValueError(f"non_finite_hit_probs:{aid}")
                dist_probs = [max(0.01, min(0.99, float(v))) for v in raw_hp]
            if len(dist_probs) != n_s:
                dist_probs = [0.5] * n_s

            # Expected mutual information I(H; Y_a | b)
            p_hit = sum(b[s] * dist_probs[s] for s in range(n_s))
            p_miss = 1.0 - p_hit
            h_y = -(
                (p_hit * math.log2(max(p_hit, 1e-12))) + (p_miss * math.log2(max(p_miss, 1e-12)))
            )
            h_y_given_h = sum(
                b[s] * (-(dist_probs[s] * math.log2(dist_probs[s]) + (1.0 - dist_probs[s]) * math.log2(1.0 - dist_probs[s])))
                for s in range(n_s)
            )
            info_gain = max(0.0, h_y - h_y_given_h)
            voi_per_cost = info_gain / cost
            voi_scores[aid] = voi_per_cost

            actions.append(aid)
            risk_matrix[aid] = [cost - 2.0 * voi_per_cost for _ in range(n_s)]
            transition_matrix[aid] = identity_T
            observation_matrix[aid] = [[p, 1.0 - p] for p in dist_probs]

        pomdp_out = ActiveInferencePOMDPPlanner.plan(
            states=hyps,
            prior_belief=b,
            actions=actions,
            observations=["hit", "miss"],
            risk_matrix=risk_matrix,
            transition_matrix=transition_matrix,
            observation_matrix=observation_matrix,
            horizon=1,
            epistemic_weight=2.0,
        )
        best_probe = max(actions, key=lambda a: voi_scores[a])
        best_voi = voi_scores[best_probe]
        must_diagnose = entropy_bits > float(entropy_threshold_bits) and best_voi > 0.05

        return {
            "rule": "DIAGNOSE_BEFORE_PATCH" if must_diagnose else "READY_FOR_TARGETED_PATCH",
            "diagnose_before_patch": bool(must_diagnose),
            "recommended_probe": best_probe if must_diagnose else None,
            "best_voi_per_cost": round(best_voi, 6),
            "entropy_bits": round(entropy_bits, 6),
            "pomdp_selected_action": pomdp_out.get("recommended_action"),
            "is_authorization_grant": False,
        }


class EditTrajectoryGovernor:
    """Kalman + Page-Hinkley anti-thrashing controller over sequential patch iterations."""

    def __init__(self, *, oscillation_window: int = 4, stagnation_limit: int = 3) -> None:
        self.kalman = AdaptiveKalmanFilter(
            F=[[1.0, 0.0], [0.0, 1.0]],
            H=[[1.0, 0.0], [0.0, 1.0]],
            Q=[[0.1, 0.0], [0.0, 0.1]],
            R=[[0.25, 0.0], [0.0, 0.25]],
            x0=[1.0, 1.0],
            P0=[[1.0, 0.0], [0.0, 1.0]],
            anomaly_nis_threshold=6.5,
        )
        self.ph = PageHinkleyDriftMonitor(delta=0.02, threshold=1.5, min_samples=3)
        self.osc_window = max(2, int(oscillation_window))
        self.stag_limit = max(2, int(stagnation_limit))
        self._history: List[Dict[str, Any]] = []

    def record_iteration(
        self,
        *,
        failing_tests: int,
        error_signature: str,
        diff_lines: int,
        residual_distance: float = 1.0,
    ) -> Dict[str, Any]:
        sig_hash = hashlib.sha256(error_signature.encode("utf-8", errors="ignore")).hexdigest()[:12]
        n_fail = max(0, int(failing_tests))
        d_lines = max(0, int(diff_lines))
        r_dist = float(residual_distance)
        if not math.isfinite(r_dist):
            raise ValueError("non_finite_residual_distance")

        kf_res = self.kalman.step([float(n_fail), float(d_lines) / 20.0])
        ph_res = self.ph.update(float(n_fail) + r_dist)

        self._history.append(
            {
                "iteration": len(self._history) + 1,
                "failing_tests": n_fail,
                "sig_hash": sig_hash,
                "diff_lines": d_lines,
                "residual_distance": float(residual_distance),
            }
        )

        # Success convergence
        if n_fail == 0:
            return {
                "directive": "CONTINUE",
                "status": "CONVERGED",
                "iteration": len(self._history),
                "oscillation_detected": False,
                "is_authorization_grant": False,
            }

        recent = self._history[-self.osc_window :]
        window_prior_hashes = [h["sig_hash"] for h in self._history[-self.osc_window : -1]]
        oscillating = (
            len(self._history) >= 3
            and sig_hash in window_prior_hashes
            and self._history[-1]["sig_hash"] != self._history[-2]["sig_hash"]
        )
        stagnant = (
            len(recent) >= self.stag_limit
            and min(h["failing_tests"] for h in recent) >= recent[0]["failing_tests"]
            and sum(h["diff_lines"] for h in recent) > 0
        )

        if oscillating:
            directive = "RE_ABDUCT_ROOT_CAUSE"
        elif kf_res.get("is_anomaly") or ph_res.get("drift_detected"):
            directive = "BACKTRACK_TO_CHECKPOINT"
        elif stagnant and len(self._history) >= 4:
            directive = "ESCALATE_TO_COUNCIL"
        elif stagnant:
            directive = "BACKTRACK_TO_CHECKPOINT"
        else:
            directive = "CONTINUE"

        return {
            "directive": directive,
            "status": "THRASHING_DETECTED" if directive != "CONTINUE" else "PROGRESSING",
            "iteration": len(self._history),
            "oscillation_detected": bool(oscillating),
            "stagnant": bool(stagnant),
            "kalman_nis": round(float(kf_res.get("nis", 0.0)), 6),
            "ph_drift": bool(ph_res.get("drift_detected", False)),
            "is_authorization_grant": False,
        }
