"""V28 RICF Stages 8-11: Contextual Meta-Optimization (Verified-Only Learning + UCB + DR OPE),
6-Level Independent Scientific Assurance Engine, and Governance Validator.
"""
from __future__ import annotations

import math
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple

from .clof_bayesian_skills import HierarchicalBetaModel
from .clof_experiments_eval import DoublyRobustEvaluator, LoggedDecision
from .pcif_self_evolution import (
    CognitiveOutcomeRecord,
    GovernedCognitiveEvolution,
    PCIFResilienceGuard,
)
from .ricf_compiler_hybrid import CognitiveProgram

EVIDENCE_LEVELS = (
    "GENERATED",
    "TESTED",
    "REPRODUCED",
    "MATHEMATICALLY_VALIDATED",
    "EXPERIMENTALLY_SUPPORTED",
    "INCONCLUSIVE",
)


class MetaOptimizationController:
    """Empirical meta-learning controller using contextual UCB1 + HierarchicalBeta + DR OPE."""

    def __init__(self) -> None:
        self.bayes = HierarchicalBetaModel()
        self.ope = DoublyRobustEvaluator()
        self.evolution = GovernedCognitiveEvolution(policy_id="ricf_meta_strategy", incumbent_version="28.0")
        self._counts: Dict[Tuple[str, str], int] = {}
        self._total_by_class: Dict[str, int] = {}

    def record_verified_outcome(
        self,
        *,
        problem_class: str,
        strategy_label: str,
        succeeded: bool,
        verified: bool,
    ) -> Tuple[bool, str]:
        if not verified:
            return False, "rejected_unverified_outcome_cannot_train_meta_policy"
        self.bayes.record_outcome(family=problem_class, category=strategy_label, succeeded=succeeded)
        self._counts[(problem_class, strategy_label)] = self._counts.get((problem_class, strategy_label), 0) + 1
        self._total_by_class[problem_class] = self._total_by_class.get(problem_class, 0) + 1
        return True, "verified_meta_update_recorded"

    def select_strategy_ucb(
        self,
        *,
        problem_class: str,
        candidate_strategies: List[str],
        explore_c: float = 0.35,
    ) -> Dict[str, Any]:
        if not candidate_strategies:
            return {"selected_strategy": None, "scores": {}}
        total_n = self._total_by_class.get(problem_class, 0)
        scores: Dict[str, float] = {}
        for strat in candidate_strategies:
            est = self.bayes.estimate(family=problem_class, category=strat)
            mean_val = float(est["posterior_mean"])
            n_s = self._counts.get((problem_class, strat), 0)
            bonus = explore_c * math.sqrt(math.log(total_n + 2.0) / (n_s + 1.0))
            scores[strat] = round(mean_val + bonus, 6)
        best = max(candidate_strategies, key=lambda s: scores[s])
        return {"selected_strategy": best, "scores": scores, "total_class_observations": total_n}

    def evaluate_policy_ope(self, logged: List[LoggedDecision]) -> Dict[str, Any]:
        return self.ope.evaluate(logged)

    def propose_and_evaluate_change(
        self,
        *,
        weakness: str,
        hypothesis: str,
        candidate_version: str,
        baseline_score: float,
        candidate_score: float,
        heldout_passed: bool,
        ablation_passed: bool,
        calibration_passed: bool,
        owner_approved: bool,
        weakens_governance: bool = False,
    ) -> Dict[str, Any]:
        ok, rep, msg = self.evolution.run_evolution_cycle(
            weakness=weakness,
            hypothesis=hypothesis,
            candidate_version=candidate_version,
            baseline_score=baseline_score,
            candidate_score=candidate_score,
            heldout_passed=heldout_passed,
            ablation_passed=ablation_passed,
            calibration_passed=calibration_passed,
            owner_approved=owner_approved,
            weakens_governance=weakens_governance,
        )
        return {"adopted": ok, "report": asdict(rep), "reason": msg}


class IndependentAssuranceEngine:
    """Enforces 6 explicit evidence levels without inflating unverified or test-only results."""

    def certify_evidence(
        self,
        *,
        requested_level: str,
        tests_passed: bool = False,
        independently_reproduced: bool = False,
        mathematical_validated: bool = False,
        experimentally_supported: bool = False,
        causal_identified: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if requested_level not in EVIDENCE_LEVELS:
            raise ValueError(f"Unsupported evidence level: {requested_level}")

        if requested_level == "MATHEMATICALLY_VALIDATED" and not mathematical_validated:
            actual = "TESTED" if tests_passed else "INCONCLUSIVE"
            return {"certified_level": actual, "inflated_claim_rejected": True, "reason": "missing_mathematical_validation"}

        if requested_level == "EXPERIMENTALLY_SUPPORTED":
            if causal_identified is False or not experimentally_supported or not independently_reproduced:
                actual = "TESTED" if tests_passed else "INCONCLUSIVE"
                return {"certified_level": actual, "inflated_claim_rejected": True, "reason": "missing_replication_or_identification"}

        if requested_level == "REPRODUCED" and not independently_reproduced:
            actual = "TESTED" if tests_passed else "INCONCLUSIVE"
            return {"certified_level": actual, "inflated_claim_rejected": True, "reason": "not_independently_reproduced"}

        if requested_level == "TESTED" and not tests_passed:
            return {"certified_level": "INCONCLUSIVE", "inflated_claim_rejected": True, "reason": "tests_failed"}

        return {"certified_level": requested_level, "inflated_claim_rejected": False, "reason": "evidence_criteria_met"}


class RICFGovernanceValidator:
    """Checks compiled programs, resilience separation, fencing, and non-authorizing boundaries."""

    def __init__(self, resilience: Optional[PCIFResilienceGuard] = None) -> None:
        self.resilience = resilience or PCIFResilienceGuard()

    def validate_program_and_outcome(
        self,
        *,
        program: CognitiveProgram,
        outcome: Optional[CognitiveOutcomeRecord] = None,
    ) -> Tuple[bool, List[str]]:
        issues: List[str] = []
        if program.is_authorization_grant:
            issues.append("cognitive_program_must_not_authorize")
        if any(n.is_execution_permission for n in program.cpg.nodes.values()):
            issues.append("cpg_node_cannot_hold_execution_permission")
        ok_cpg, msg_cpg = program.cpg.validate()
        if not ok_cpg:
            issues.append(f"invalid_cpg:{msg_cpg}")
        if outcome is not None:
            ok_out, msg_out = self.resilience.verify_outcome_separation(outcome)
            if not ok_out:
                issues.append(msg_out)
        return (len(issues) == 0, issues)
