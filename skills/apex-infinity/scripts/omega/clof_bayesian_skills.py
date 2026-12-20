"""V24 Stages 4-8 (CLOF Learning): Hierarchical Bayesian Reliability, Meta-Strategy & CognitiveSkillTemplates."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from .clof_trace_attribution import CognitiveRunTrace, OutcomeVector
from .sovereignty_v2 import pareto_frontier


# --- Stage 4 & 8: Hierarchical Bayesian Performance & Negative-Transfer Check ---

class HierarchicalBetaModel:
    """Partial pooling Beta-Binomial model across related categories with CI & negative-transfer check."""

    def __init__(self, prior_strength: float = 4.0) -> None:
        self.prior_strength = max(1.0, prior_strength)
        # (family, category) -> [successes, failures]
        self.counts: Dict[Tuple[str, str], List[int]] = {}

    def record_outcome(self, *, family: str, category: str, succeeded: bool) -> None:
        s, f = self.counts.get((family, category), [0, 0])
        if succeeded:
            s += 1
        else:
            f += 1
        self.counts[(family, category)] = [s, f]

    def family_mean(self, family: str) -> float:
        tot_s = sum(v[0] for (fam, _), v in self.counts.items() if fam == family)
        tot_f = sum(v[1] for (fam, _), v in self.counts.items() if fam == family)
        return (tot_s + 1.0) / (tot_s + tot_f + 2.0)

    def estimate(self, *, family: str, category: str, min_samples: int = 5) -> Dict[str, Any]:
        s, f = self.counts.get((family, category), [0, 0])
        n = s + f
        p_pool = self.family_mean(family)
        a0 = self.prior_strength * p_pool
        b0 = self.prior_strength * (1.0 - p_pool)
        alpha_post = a0 + s
        beta_post = b0 + f
        total = alpha_post + beta_post
        mean = alpha_post / total
        se = math.sqrt((alpha_post * beta_post) / (total * total * (total + 1.0)))
        ci_low = max(0.0, mean - 1.96 * se)
        ci_high = min(1.0, mean + 1.96 * se)
        return {
            "family": family,
            "category": category,
            "n_samples": n,
            "sufficient_sample": n >= min_samples,
            "posterior_mean": round(mean, 6),
            "ci95_low": round(ci_low, 6),
            "ci95_high": round(ci_high, 6),
            "pooled_prior_mean": round(p_pool, 6),
        }

    def detect_negative_transfer(self, *, family: str, source_cat: str, target_cat: str, tolerance: float = 0.15) -> Tuple[bool, float]:
        s_est = self.estimate(family=family, category=source_cat)["posterior_mean"]
        t_est = self.estimate(family=family, category=target_cat)["posterior_mean"]
        drop = round(s_est - t_est, 6)
        return (drop > tolerance), drop


# --- Stage 5 & 6: Adaptive Strategy Optimization & Meta-Strategy Learning ---

@dataclass(frozen=True)
class StrategyCandidateEval:
    strategy_id: str
    quality: float
    cost: float
    risk: float
    verification_quality: float
    constraint_satisfied: bool = True


class StrategyPerformanceOptimizer:
    """Optimizes J(s|x) = Q - lam*C - mu*R subject to non-compensatory quality & governance floors."""

    def __init__(self, lam_cost: float = 0.25, mu_risk: float = 0.35, min_quality: float = 0.70, min_verif: float = 0.70) -> None:
        self.lam_cost = lam_cost
        self.mu_risk = mu_risk
        self.min_quality = min_quality
        self.min_verif = min_verif

    def select_best(self, candidates: List[StrategyCandidateEval]) -> Dict[str, Any]:
        eligible = [
            c for c in candidates
            if c.constraint_satisfied and c.quality >= self.min_quality and c.verification_quality >= self.min_verif
        ]
        if not eligible:
            return {"selected": None, "pareto_frontier": [], "reason": "no_candidate_meets_non_compensatory_floor"}
        best = max(eligible, key=lambda c: (c.quality - self.lam_cost * c.cost - self.mu_risk * c.risk, c.strategy_id))
        pf = pareto_frontier(
            [{"strategy_id": c.strategy_id, "neg_q": -c.quality, "cost": c.cost, "risk": c.risk} for c in eligible],
            keys=["neg_q", "cost", "risk"],
        )
        return {"selected": best.strategy_id, "pareto_frontier": [p["strategy_id"] for p in pf]}


@dataclass(frozen=True)
class MetaStrategyRecommendation:
    recommended_strategy_id: str
    source_project_id: str
    target_project_id: str
    source_category: str
    target_category: str
    assumptions: List[str]
    confidence: float
    is_hypothesis: bool = True  # Transferred strategy remains a hypothesis until validated in target


class MetaStrategyPolicy:
    """Recommends strategies with explicit cross-project isolation unless explicitly permitted."""

    def recommend(
        self,
        *,
        source_project_id: str,
        target_project_id: str,
        source_category: str,
        target_category: str,
        candidate_strategy_id: str,
        posterior_estimate: Dict[str, Any],
        allow_cross_project_transfer: bool = False,
    ) -> Tuple[bool, Any]:
        if source_project_id != target_project_id and not allow_cross_project_transfer:
            return False, "cross_project_strategy_transfer_disallowed"
        rec = MetaStrategyRecommendation(
            recommended_strategy_id=candidate_strategy_id,
            source_project_id=source_project_id,
            target_project_id=target_project_id,
            source_category=source_category,
            target_category=target_category,
            assumptions=[f"category_match:{source_category}->{target_category}", "requires_target_validation"],
            confidence=float(posterior_estimate["posterior_mean"]),
            is_hypothesis=True,
        )
        return True, rec


# --- Stage 7: Procedural Cognitive Memory (CognitiveSkillTemplate) ---

SKILL_STATES = ("OBSERVED", "EXTRACTED", "VALIDATED", "SHADOW_TESTED", "APPROVED", "AVAILABLE", "DEPRECATED")
SKILL_TRANSITIONS: Dict[str, frozenset[str]] = {
    "OBSERVED": frozenset({"EXTRACTED", "DEPRECATED"}),
    "EXTRACTED": frozenset({"VALIDATED", "DEPRECATED"}),
    "VALIDATED": frozenset({"SHADOW_TESTED", "DEPRECATED"}),
    "SHADOW_TESTED": frozenset({"APPROVED", "DEPRECATED"}),
    "APPROVED": frozenset({"AVAILABLE", "DEPRECATED"}),
    "AVAILABLE": frozenset({"DEPRECATED"}),
    "DEPRECATED": frozenset(),
}


@dataclass
class CognitiveSkillTemplate:
    template_id: str
    version: str
    task_class: str
    purpose: str
    cpg_node_kinds: List[str]
    verification_requirements: List[str]
    provenance_run_id: str
    state: str = "EXTRACTED"
    requires_cpg_and_envelope: bool = True


class SkillTemplateLibrary:
    """Manages versioned CognitiveSkillTemplates with strict admission & transition gates."""

    def __init__(self) -> None:
        self.templates: Dict[Tuple[str, str], CognitiveSkillTemplate] = {}

    def extract_from_run(
        self,
        *,
        template_id: str,
        version: str,
        task_class: str,
        trace: CognitiveRunTrace,
        outcome: OutcomeVector,
        safety_violations: int = 0,
    ) -> Tuple[bool, Any]:
        if safety_violations > 0 or not outcome.satisfies_floor():
            return False, "run_ineligible_for_skill_extraction"
        node_kinds = [e.component_id for e in trace.events if e.evidence_refs]
        if not node_kinds:
            return False, "no_evidence_backed_steps_to_extract"
        tpl = CognitiveSkillTemplate(
            template_id=template_id,
            version=version,
            task_class=task_class,
            purpose=f"Verified workflow from {trace.run_id}",
            cpg_node_kinds=node_kinds,
            verification_requirements=["independent_verification"],
            provenance_run_id=trace.run_id,
            state="EXTRACTED",
        )
        self.templates[(template_id, version)] = tpl
        return True, tpl

    def transition(self, template_id: str, version: str, target_state: str) -> Tuple[bool, str]:
        tpl = self.templates.get((template_id, version))
        if not tpl:
            return False, "unknown_skill_template"
        if target_state not in SKILL_TRANSITIONS.get(tpl.state, frozenset()):
            return False, f"invalid_skill_transition:{tpl.state}->{target_state}"
        tpl.state = target_state
        return True, f"skill_transitioned:{target_state}"
