"""V33 AION Pillar IV — Execution-Guided Tree-of-Thoughts, Pareto Architecture & PAC-Bayes Generalization.

Reuses V31 CognitiveTreeSearcher (PUCT MCTS), V30 RealOptionsStrategist,
V32 ParetoMultiObjectiveOptimizer & ElasticWeightConsolidationLearner, and
V29 StatisticalAdoptionGate. All outputs strictly set `is_authorization_grant = False`.
"""
from __future__ import annotations

import ast
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .asdvif_knowledge_evolution import StatisticalAdoptionGate
from .v30_strategy_game_pomdp import RealOptionsStrategist
from .v31_cognition_strategy import CognitiveTreeSearcher
from .v32_causal_continual import ElasticWeightConsolidationLearner
from .v32_control_equilibrium import ParetoMultiObjectiveOptimizer


class ExecutionGuidedCodeSearch:
    """Couples PUCT MCTS with executable AST/verification signals and Real Options."""

    @staticmethod
    def search_architecture_plan(
        *,
        candidate_steps: Sequence[Dict[str, Any]],
        simulations: int = 60,
        max_depth: int = 3,
        uncertainty_probs: Optional[Sequence[float]] = None,
        action_payoffs: Optional[Dict[str, Sequence[float]]] = None,
        probe_cost: float = 0.05,
    ) -> Dict[str, Any]:
        """Explore ordered engineering plan steps via PUCT MCTS backed by executable signal evaluators."""
        steps_by_id = {str(s["id"]): s for s in candidate_steps}
        step_ids = [str(s["id"]) for s in candidate_steps]
        if not step_ids:
            return {"status": "EMPTY", "recommended_plan": [], "is_authorization_grant": False}

        def is_terminal(state: Tuple[str, ...]) -> bool:
            return len(state) >= min(int(max_depth), len(step_ids))

        def expand(state: Tuple[str, ...]) -> List[Tuple[str, Tuple[str, ...], float]]:
            used = set(state)
            children: List[Tuple[str, Tuple[str, ...], float]] = []
            for sid in step_ids:
                if sid in used:
                    continue
                prior = max(0.05, float(steps_by_id[sid].get("prior", 0.5)))
                children.append((sid, state + (sid,), prior))
            return children

        def evaluate(state: Tuple[str, ...]) -> float:
            if not state:
                return 0.0
            score = 0.0
            for pos, sid in enumerate(state):
                spec = steps_by_id[sid]
                ast_ok = 1.0
                if spec.get("source_code"):
                    try:
                        ast.parse(str(spec["source_code"]))
                    except SyntaxError:
                        ast_ok = 0.0
                test_rate = max(0.0, min(1.0, float(spec.get("test_pass_rate", 0.8))))
                modularity = max(0.0, min(1.0, float(spec.get("modularity_score", 0.7))))
                reversible_bonus = 0.15 if spec.get("reversible", True) else -0.10
                # Order discount: higher-leverage prerequisite actions earlier score better
                decay = 0.9 ** pos
                score += decay * ast_ok * (0.55 * test_rate + 0.30 * modularity + reversible_bonus)
            return round(score / float(len(state)), 6)

        mcts_res = CognitiveTreeSearcher.search(
            (),
            is_terminal=is_terminal,
            expand=expand,
            evaluate=evaluate,
            simulations=simulations,
            max_depth=max_depth,
        )

        # Evaluate Real Options flexibility when architectural ambiguity is supplied
        real_opt = None
        if uncertainty_probs and action_payoffs:
            real_opt = RealOptionsStrategist.evaluate_deferral_option(
                state_probs=uncertainty_probs,
                action_payoffs=action_payoffs,
                probe_cost=probe_cost,
            )

        best_seq: List[str] = []
        if mcts_res.get("recommended_action"):
            best_seq = [str(mcts_res["recommended_action"])]
            for sid in step_ids:
                if sid not in best_seq and len(best_seq) < min(int(max_depth), len(step_ids)):
                    if float(steps_by_id[sid].get("test_pass_rate", 0.8)) >= 0.5:
                        best_seq.append(sid)

        return {
            "status": "SOLVED",
            "recommended_first_step": mcts_res.get("recommended_action"),
            "recommended_plan": best_seq,
            "expected_value": mcts_res.get("expected_value", 0.0),
            "mcts_visits": mcts_res.get("root_visits", 0),
            "real_options": real_opt,
            "is_authorization_grant": False,
        }


class ParetoArchitectureSelector:
    """Multi-objective Pareto non-dominated frontier + Utopia knee architectural selector."""

    DIMENSIONS: Tuple[str, ...] = (
        "verification_pass_rate",
        "mutation_kill_rate",
        "inverse_complexity",
        "spectral_modularity_delta",
        "diff_minimality",
        "runtime_efficiency",
    )

    @classmethod
    def select(cls, candidates: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        formatted: List[Dict[str, Any]] = []
        for c in candidates:
            if "objectives" in c and len(c["objectives"]) == 6:
                vec = [float(v) for v in c["objectives"]]
            else:
                vec = [float(c.get(dim, 0.0)) for dim in cls.DIMENSIONS]
            if not all(math.isfinite(v) for v in vec):
                raise ValueError(f"non_finite_pareto_objective:{c.get('id')}")
            formatted.append({"id": str(c["id"]), "objectives": vec, "meta": c})

        res = ParetoMultiObjectiveOptimizer.extract_frontier(
            candidates=formatted,
            maximize=(True, True, True, True, True, True),
        )
        return {
            **res,
            "dimensions": list(cls.DIMENSIONS),
            "is_authorization_grant": False,
        }


class PACBayesTransportAuditor:
    """Exact 1D Wasserstein-1 shift detector + McAllester PAC-Bayes + EWC adoption gate."""

    @staticmethod
    def wasserstein_1d(sample_p: Sequence[float], sample_q: Sequence[float]) -> Dict[str, Any]:
        if not sample_p or not sample_q:
            raise ValueError("empty_wasserstein_sample")
        p = sorted(float(x) for x in sample_p)
        q = sorted(float(x) for x in sample_q)
        if not (all(math.isfinite(x) for x in p) and all(math.isfinite(x) for x in q)):
            raise ValueError("non_finite_wasserstein_sample")

        # Exact integral of |F_P(x) - F_Q(x)| dx over union of sorted breakpoints
        pts = sorted(set(p + q))
        if len(pts) <= 1:
            w1 = 0.0
        else:
            m, n = len(p), len(q)
            ip, iq = 0, 0
            w1 = 0.0
            for k in range(len(pts) - 1):
                x_cur = pts[k]
                x_nxt = pts[k + 1]
                while ip < m and p[ip] <= x_cur:
                    ip += 1
                while iq < n and q[iq] <= x_cur:
                    iq += 1
                cdf_p = ip / float(m)
                cdf_q = iq / float(n)
                w1 += abs(cdf_p - cdf_q) * (x_nxt - x_cur)

        return {
            "wasserstein_1": round(w1, 6),
            "ood_caution": bool(w1 > 0.50),
            "is_authorization_grant": False,
        }

    @staticmethod
    def pac_bayes_bound(
        *,
        posterior_probs: Sequence[float],
        prior_probs: Sequence[float],
        empirical_risk: float,
        n_samples: int,
        delta: float = 0.05,
        risk_threshold: float = 0.30,
    ) -> Dict[str, Any]:
        if len(posterior_probs) != len(prior_probs) or not posterior_probs:
            raise ValueError("mismatched_posterior_prior")
        n = int(n_samples)
        r_hat = float(empirical_risk)
        d_val = float(delta)
        if n <= 0 or not (0.0 <= r_hat <= 1.0) or not (0.0 < d_val < 1.0):
            raise ValueError("invalid_pac_bayes_args")

        raw_q = [float(x) for x in posterior_probs]
        raw_p = [float(y) for y in prior_probs]
        if any(not math.isfinite(x) or x < 0.0 for x in raw_q) or any(not math.isfinite(y) or y < 0.0 for y in raw_p):
            raise ValueError("non_finite_or_negative_pac_bayes_probs")
        sq_raw, sp_raw = sum(raw_q), sum(raw_p)
        if sq_raw <= 0.0 or sp_raw <= 0.0:
            raise ValueError("zero_mass_pac_bayes_probs")

        q = [max(1e-12, x) for x in raw_q]
        p = [max(1e-12, y) for y in raw_p]
        sq, sp = sum(q), sum(p)
        q = [x / sq for x in q]
        p = [y / sp for y in p]

        kl_qp = max(0.0, sum(qi * math.log(qi / pi) for qi, pi in zip(q, p)))
        upper = min(1.0, r_hat + math.sqrt(max(0.0, (kl_qp + math.log((2.0 * math.sqrt(n)) / d_val)) / (2.0 * n))))
        return {
            "empirical_risk": round(r_hat, 6),
            "kl_divergence": round(kl_qp, 6),
            "pac_bayes_upper_bound": round(upper, 6),
            "certified": bool(upper <= float(risk_threshold)),
            "n_samples": n,
            "is_authorization_grant": False,
        }

    @classmethod
    def audit_policy_promotion(
        cls,
        *,
        hist_features: Sequence[float],
        target_features: Sequence[float],
        posterior_probs: Sequence[float],
        prior_probs: Sequence[float],
        empirical_risk: float,
        paired_deltas: Sequence[float],
        ewc_X: Optional[Sequence[Sequence[float]]] = None,
        ewc_y: Optional[Sequence[float]] = None,
        risk_threshold: float = 0.30,
        w1_threshold: float = 0.50,
    ) -> Dict[str, Any]:
        w1_res = cls.wasserstein_1d(hist_features, target_features)
        pb_res = cls.pac_bayes_bound(
            posterior_probs=posterior_probs,
            prior_probs=prior_probs,
            empirical_risk=empirical_risk,
            n_samples=max(1, len(paired_deltas)),
            risk_threshold=risk_threshold,
        )
        adopt_res = StatisticalAdoptionGate.evaluate_adoption(
            paired_deltas=list(paired_deltas),
            epsilon=0.02,
            min_samples=10,
        )
        ood_blocked = float(w1_res["wasserstein_1"]) > float(w1_threshold)
        promoted = bool(adopt_res.get("adopt")) and bool(pb_res["certified"]) and not ood_blocked

        ewc_fit = None
        if promoted and ewc_X is not None and ewc_y is not None and len(ewc_X) > 0 and len(ewc_X) == len(ewc_y):
            learner = ElasticWeightConsolidationLearner(len(ewc_X[0]))
            ewc_fit = learner.fit_task(ewc_X, ewc_y)

        return {
            "promoted": promoted,
            "wasserstein": w1_res,
            "pac_bayes": pb_res,
            "adoption_gate": adopt_res,
            "ewc_update": ewc_fit,
            "ood_blocked": ood_blocked,
            "is_authorization_grant": False,
        }
