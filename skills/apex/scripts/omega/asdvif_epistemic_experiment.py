"""V29 ASD-VIF Pillars I & II: Unified Epistemic Representation, Hypothesis Lifecycle,
Correlated-Source Discounted Bayesian Inference, 7-State Epistemic Abstention,
and Active Experiment Contracts.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .pcif_sim_control_agents import ActiveVOIRouter
from .world_model_x import ExperimentalIntelligenceEngine

ABSTENTION_STATES = frozenset({
    "INSUFFICIENT_EVIDENCE",
    "INCONCLUSIVE",
    "COMPETING_EXPLANATIONS_UNRESOLVED",
    "OUT_OF_DISTRIBUTION",
    "MODEL_DISAGREEMENT",
    "UNIDENTIFIABLE_CAUSAL_EFFECT",
    "UNSUPPORTED_CONCLUSION",
})


@dataclass
class EpistemicBeliefRecord:
    belief_id: str
    scope: str
    epistemic_layer: str  # observed | inferred | prediction | hypothesis
    supporting_evidence: List[str]
    contradicting_evidence: List[str]
    provenance_sources: List[str]
    model_or_source_id: str
    valid_until_step: int
    confidence: Optional[float]
    uncertainty: float
    known_limitations: List[str] = field(default_factory=list)


@dataclass
class DiscoveredHypothesis:
    hypothesis_id: str
    proposition: str
    assumptions: List[str]
    predictions: List[str]
    falsification_conditions: List[str]
    supporting_evidence: List[str] = field(default_factory=list)
    contradicting_evidence: List[str] = field(default_factory=list)
    prior_prob: float = 0.5
    posterior_prob: float = 0.5
    status: str = "PROPOSED"  # PROPOSED | ACTIVE | SUPPORTED | REFUTED | RETIRED | UNRESOLVED
    assessment: str = "pending_evidence"


class CorrelatedBayesianEngine:
    """Sequential Bayesian updater preventing likelihood inflation from shared/correlated sources."""

    @staticmethod
    def update_with_dependency_guard(
        *,
        priors: Dict[str, float],
        observations: List[Tuple[str, Dict[str, float]]],  # [(source_root_id, {hyp_id: likelihood})]
    ) -> Dict[str, Any]:
        if not priors:
            return {"posterior": {}, "effective_independent_sources": 0, "correlated_duplicates": 0}

        log_scores: Dict[str, float] = {h: math.log(max(1e-9, float(p))) for h, p in priors.items()}
        root_counts: Dict[str, int] = {}
        for root_id, _ in observations:
            root_counts[root_id] = root_counts.get(root_id, 0) + 1

        # Raise shared-root likelihoods by 1/count(root_id) so N duplicate echoes contribute weight 1.0 total!
        for root_id, likes in observations:
            w = 1.0 / float(root_counts[root_id])
            for h in log_scores:
                lk = max(1e-9, float(likes.get(h, 1.0)))
                log_scores[h] += w * math.log(lk)

        max_ls = max(log_scores.values())
        unnorm = {h: math.exp(v - max_ls) for h, v in log_scores.items()}
        z = sum(unnorm.values())
        post = {h: round(v / z, 6) for h, v in unnorm.items()}
        ent = -sum(p * math.log2(p) for p in post.values() if p > 1e-12)
        return {
            "posterior": post,
            "entropy_bits": round(ent, 6),
            "effective_independent_sources": len(root_counts),
            "total_observations": len(observations),
            "correlated_duplicates": max(0, len(observations) - len(root_counts)),
        }


class HypothesisDiscoveryEngine:
    """Manages competing hypotheses, falsification conditions, revision, and unresolved preservation."""

    def __init__(self) -> None:
        self.hypotheses: Dict[str, DiscoveredHypothesis] = {}
        self.bayes = CorrelatedBayesianEngine()

    def register(self, hyp: DiscoveredHypothesis) -> None:
        self.hypotheses[hyp.hypothesis_id] = hyp

    def evaluate_competing(
        self,
        *,
        hypothesis_ids: List[str],
        observations: List[Tuple[str, Dict[str, float]]],
        falsified_ids: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        priors = {hid: self.hypotheses[hid].prior_prob for hid in hypothesis_ids if hid in self.hypotheses}
        res = self.bayes.update_with_dependency_guard(priors=priors, observations=observations)
        post = res["posterior"]
        f_set = set(falsified_ids or set())

        unresolved: List[str] = []
        for hid in priors:
            h = self.hypotheses[hid]
            h.posterior_prob = float(post.get(hid, 0.0))
            if hid in f_set:
                h.status = "REFUTED"
                h.assessment = "falsification_condition_triggered"
            elif h.posterior_prob >= 0.80:
                h.status = "SUPPORTED"
                h.assessment = "high_posterior_support"
            else:
                h.status = "UNRESOLVED"
                h.assessment = "competing_hypotheses_active"
                unresolved.append(hid)

        return {
            **res,
            "refuted": sorted(f_set & set(priors.keys())),
            "unresolved": unresolved,
            "top_hypothesis": max(post, key=lambda k: post[k]) if post else None,
        }


def assess_epistemic_abstention(
    *,
    independent_sources: int,
    ood_detected: bool = False,
    model_disagreement: float = 0.0,
    disagreement_limit: float = 0.35,
    causal_identified: bool = True,
    competing_unresolved: bool = False,
    has_evidence_backing: bool = True,
) -> Dict[str, Any]:
    """Explicit epistemic abstention gate; never manufactures certainty."""
    reasons: List[str] = []
    if ood_detected:
        reasons.append("OUT_OF_DISTRIBUTION")
    if model_disagreement > disagreement_limit:
        reasons.append("MODEL_DISAGREEMENT")
    if not causal_identified:
        reasons.append("UNIDENTIFIABLE_CAUSAL_EFFECT")
    if independent_sources < 1:
        reasons.append("INSUFFICIENT_EVIDENCE")
    if competing_unresolved:
        reasons.append("COMPETING_EXPLANATIONS_UNRESOLVED")
    if not has_evidence_backing:
        reasons.append("UNSUPPORTED_CONCLUSION")

    abstain = bool(reasons)
    primary = reasons[0] if reasons else "EVIDENCE_SUFFICIENT"
    if primary != "EVIDENCE_SUFFICIENT" and primary not in ABSTENTION_STATES:
        primary = "INCONCLUSIVE"
    return {
        "abstain": abstain,
        "primary_state": primary,
        "all_reasons": reasons,
    }


@dataclass(frozen=True)
class ExperimentContract:
    experiment_id: str
    objective: str
    hypothesis_id: str
    independent_vars: List[str]
    dependent_vars: List[str]
    controlled_vars: List[str]
    data_requirements: str
    measurement_procedure: str
    sample_size_rationale: str
    statistical_analysis: str
    stopping_conditions: str
    resource_budget: float
    risk_score: float
    reproducibility_seed: int
    requires_authorization: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ExperimentContract NEVER self-authorizes execution")


class ActiveExperimentEngine:
    """Designs & executes Bayesian E[IG]-cost-risk + EVSI experiments preserving negative findings."""

    def __init__(self) -> None:
        self.eie = ExperimentalIntelligenceEngine()
        self.voi = ActiveVOIRouter()
        self.preserved_results: List[Dict[str, Any]] = []

    def score_experiment_utility(
        self,
        *,
        prior_probs: List[float],
        outcome_likelihoods: List[List[float]],
        prior_eu: Dict[str, float],
        posterior_eu_outcomes: List[Tuple[float, Dict[str, float]]],
        cost: float,
        risk: float,
        lam: float = 0.25,
        mu: float = 0.35,
    ) -> Dict[str, Any]:
        eig = self.eie.compute_information_gain(prior_probs, outcome_likelihoods)
        voi_act = self.voi.evaluate_probe(
            action_id="exp_probe",
            kind="design_experiment",
            prior_eu_by_decision=prior_eu,
            posterior_outcomes=posterior_eu_outcomes,
            cost=cost,
        )
        score = round(float(eig) - float(lam) * float(cost) - float(mu) * float(risk), 6)
        should_run = score > 0.0 and voi_act.recommended and not voi_act.decision_invariant
        return {
            "expected_info_gain": round(float(eig), 6),
            "net_experimental_utility": score,
            "voi": voi_act.voi,
            "decision_invariant": voi_act.decision_invariant,
            "recommended": should_run,
        }

    def record_outcome(
        self,
        *,
        contract: ExperimentContract,
        hypothesis_supported: bool,
        is_simulation: bool,
        observed_summary: Dict[str, Any],
        authorized: bool = True,
    ) -> Dict[str, Any]:
        if contract.risk_score > 0.3 and not authorized:
            return {"accepted": False, "reason": "experiment_requires_explicit_authorization"}
        rec = {
            "experiment_id": contract.experiment_id,
            "hypothesis_id": contract.hypothesis_id,
            "evidence_kind": "SIMULATED" if is_simulation else "EMPIRICAL",
            "hypothesis_supported": hypothesis_supported,
            "result_classification": "CONFIRMED" if hypothesis_supported else "NEGATIVE_RESULT",
            "seed": contract.reproducibility_seed,
            "summary": dict(observed_summary),
        }
        self.preserved_results.append(rec)
        return {"accepted": True, **rec}
