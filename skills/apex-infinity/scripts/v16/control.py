"""V16 Part IX, XI, XII: Decision Pattern Learning, Meta-Decision Governor, Economics & Lifecycle."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from efficiency import finite_float
from v11._common import any_secret_text, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag

PATTERN_LIFECYCLE = ("PROPOSED", "SHADOW", "EVALUATED", "CANARY", "ACTIVE", "ROLLED_BACK")

V16_LIFECYCLE_STAGES = (
    "OBJECTIVE",
    "DECISION_IDENTIFICATION",
    "DECISION_FORMALIZATION",
    "EVIDENCE_ACQUISITION",
    "ALTERNATIVE_GENERATION",
    "PREDICTIVE_EVALUATION",
    "STRATEGIC_SELECTION",
    "CAPABILITY_COMPOSITION",
    "COMMITMENT_ASSESSMENT",
    "GOVERNANCE",
    "AUTHORIZED_EXECUTION",
    "OUTCOME_OBSERVATION",
    "DECISION_VERIFICATION",
    "QUALITY_ATTRIBUTION",
    "GENERALIZED_LEARNING",
)

V16_EXTENDED_STATE_MAP = {
    "OBJECTIVE": "PERCEIVING",
    "DECISION_IDENTIFICATION": "UNDERSTANDING",
    "DECISION_FORMALIZATION": "MODELING",
    "EVIDENCE_ACQUISITION": "RETRIEVING",
    "ALTERNATIVE_GENERATION": "REASONING",
    "PREDICTIVE_EVALUATION": "REASONING",
    "STRATEGIC_SELECTION": "STRATEGIZING",
    "CAPABILITY_COMPOSITION": "PLANNING",
    "COMMITMENT_ASSESSMENT": "GOVERNANCE_CHECK",
    "GOVERNANCE": "GOVERNANCE_CHECK",
    "AUTHORIZED_EXECUTION": "EXECUTING",
    "OUTCOME_OBSERVATION": "EXECUTING",
    "DECISION_VERIFICATION": "VERIFYING",
    "QUALITY_ATTRIBUTION": "LEARNING",
    "GENERALIZED_LEARNING": "COMPLETED",
}


def evaluate_decision_pattern(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate decision pattern promotion across PROPOSED->SHADOW->EVALUATED->CANARY->ACTIVE|ROLLED_BACK."""
    if not isinstance(spec, dict):
        raise ValueError("decision-pattern spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "mutate_kernel_security", False):
        return {
            "valid": False,
            "pattern_id": opt_str(spec, "pattern_id", "unknown"),
            "security_mutation_blocked": True,
            "error": "kernel_auth_or_security_mutation_forbidden",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-pattern input")

    pid = req_str(spec, "pattern_id")
    cur = opt_str(spec, "current_state", "PROPOSED").upper()
    tgt = opt_str(spec, "target_state", cur).upper()
    if cur not in PATTERN_LIFECYCLE or tgt not in PATTERN_LIFECYCLE:
        raise ValueError(f"invalid pattern lifecycle state {cur!r} -> {tgt!r}")

    obs_count = strict_int(spec, "supporting_observations", 1, min_val=0)
    version = strict_int(spec, "version", 1, min_val=1)

    baseline_q = finite_float(spec, "baseline_score", 0.7)
    observed_q = finite_float(spec, "actual_score", 0.7)
    if not (0.0 <= baseline_q <= 1.0) or not (0.0 <= observed_q <= 1.0):
        raise ValueError("baseline_score and actual_score must be in [0.0, 1.0]")

    held_out = strict_bool(spec, "held_out_tested", False)
    neg_transfer = strict_bool(spec, "negative_transfer", False) or (held_out and observed_q < baseline_q)
    final_state = tgt

    if cur == "ROLLED_BACK" and tgt not in ("ROLLED_BACK", "PROPOSED"):
        raise ValueError(f"rolled-back pattern cannot jump to {tgt}; re-propose from PROPOSED")
    if cur == "PROPOSED" and tgt in ("EVALUATED", "CANARY", "ACTIVE"):
        raise ValueError(f"cannot skip SHADOW stage from PROPOSED -> {tgt}")
    if cur == "SHADOW" and tgt in ("CANARY", "ACTIVE"):
        raise ValueError(f"cannot skip EVALUATED stage from SHADOW -> {tgt}")
    if cur == "EVALUATED" and tgt == "ACTIVE":
        raise ValueError("cannot skip CANARY stage from EVALUATED -> ACTIVE")
    if tgt in ("EVALUATED", "CANARY", "ACTIVE"):
        if obs_count < 2:
            raise ValueError("cannot universalize single decision outcome (need supporting_observations >= 2)")
        if not held_out:
            raise ValueError("held_out_tested=true required before promotion beyond SHADOW")
    if neg_transfer:
        final_state = "ROLLED_BACK"

    return {
        "valid": True,
        "pattern_id": pid,
        "applicability_conditions": opt_str(spec, "applicability_conditions", "bounded_to_tested_context"),
        "prior_state": cur,
        "lifecycle_state": final_state,
        "version": version,
        "supporting_observations": obs_count,
        "held_out_tested": held_out,
        "negative_transfer": neg_transfer,
        "baseline_score": baseline_q,
        "actual_score": observed_q,
        "security_mutation_blocked": True,
        "schema_version": "7.0",
    }


def run_meta_decision_audit(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Fail-closed 12-question Meta-Decision Governor audit."""
    if not isinstance(spec, dict):
        raise ValueError("meta-decision-govern spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "auto_apply_allowed": False,
            "can_override_security": False,
            "error": "authority_escalation_forbidden",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in meta-decision-govern input")

    questions = (
        "decision_necessary",
        "correctly_formulated",
        "alternatives_identified",
        "evidence_sufficient",
        "research_valuable",
        "organization_appropriate",
        "commitment_proportionate",
        "consequences_anticipated",
        "verification_proportionate",
        "objective_aligned",
        "resource_efficient",
        "improvement_justified",
    )
    answers: Dict[str, bool] = {}
    failed: List[str] = []
    for q in questions:
        if q not in spec:
            failed.append(f"missing:{q}")
            answers[q] = False
        else:
            val = strict_bool(spec, q, False)
            answers[q] = val
            if not val:
                failed.append(q)

    return {
        "valid": len(failed) == 0,
        "questions_checked": len(questions),
        "answers": answers,
        "failed_checks": failed,
        "auto_apply_allowed": False,
        "can_override_security": False,
        "recommendation": "ACCEPT_AND_PROPOSE_POLICY" if not failed else "REVISE_DECISION_PROCESS",
        "schema_version": "7.0",
    }


def evaluate_decision_budget(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute marginal decision-improvement vs analysis/coordination/verification resource cost."""
    if not isinstance(spec, dict):
        raise ValueError("decision-budget spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation or auto_apply flags are forbidden")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-budget input")

    decision_id = req_str(spec, "decision_id")
    exp_imp = finite_float(spec, "expected_decision_improvement", 0.0)
    analysis_cost = finite_float(spec, "analysis_cost", 0.0)
    coord_cost = finite_float(spec, "coordination_cost", 0.0)
    verif_cost = finite_float(spec, "verification_cost", 0.0)
    budget = finite_float(spec, "budget", 1.0)
    if min(exp_imp, analysis_cost, coord_cost, verif_cost, budget) < 0.0:
        raise ValueError("cost and improvement metrics must be non-negative")

    total_cost = round(analysis_cost + coord_cost + verif_cost, 6)
    net_val = round(exp_imp - total_cost, 6)
    if not (math.isfinite(total_cost) and math.isfinite(net_val)):
        raise ValueError("budget calculation overflows finite bounds")

    mandatory_assurance = strict_bool(spec, "mandatory_assurance", True)
    if not mandatory_assurance:
        raise ValueError("mandatory_assurance cannot be disabled")

    evidence_sufficient = strict_bool(spec, "evidence_sufficient", False)
    over_budget = total_cost > budget
    should_stop = evidence_sufficient or over_budget or (net_val <= 0.0)

    return {
        "valid": True,
        "decision_id": decision_id,
        "expected_decision_improvement": exp_imp,
        "total_analysis_cost": total_cost,
        "net_analysis_value": net_val,
        "within_budget": not over_budget,
        "should_stop_optional_analysis": should_stop,
        "mandatory_assurance_preserved": True,
        "stop_reason": (
            "budget_exhausted"
            if over_budget
            else ("evidence_sufficient" if evidence_sufficient else ("non_positive_marginal_value" if net_val <= 0.0 else "continue_bounded_analysis"))
        ),
        "schema_version": "7.0",
    }


def route_v16_lifecycle(
    complexity: str = "simple",
    risk: str = "R1",
    irreversible: bool = False,
    multi_objective: bool = False,
    monitoring_required: bool = False,
) -> Dict[str, Any]:
    """Adaptive routing across V16 15-stage lifecycle without turning trivial requests into heavy pipelines."""
    comp = complexity.lower()
    rk = risk.upper()
    if comp not in ("simple", "moderate", "complex") or rk not in ("R0", "R1", "R2", "R3"):
        raise ValueError("invalid complexity or risk")

    if comp == "simple" and rk in ("R0", "R1") and not irreversible and not multi_objective:
        return {
            "valid": True,
            "route": "FAST_PATH_DIRECT",
            "stages": ["OBJECTIVE", "DECISION_IDENTIFICATION", "AUTHORIZED_EXECUTION", "DECISION_VERIFICATION"],
            "lightweight": True,
            "authoritative_controller": "apex-kernel.cog-fsm",
            "schema_version": "7.0",
        }

    stages = [
        "OBJECTIVE",
        "DECISION_IDENTIFICATION",
        "DECISION_FORMALIZATION",
        "EVIDENCE_ACQUISITION",
        "ALTERNATIVE_GENERATION",
        "PREDICTIVE_EVALUATION",
        "STRATEGIC_SELECTION",
        "CAPABILITY_COMPOSITION",
        "COMMITMENT_ASSESSMENT",
        "GOVERNANCE",
        "AUTHORIZED_EXECUTION",
        "OUTCOME_OBSERVATION",
        "DECISION_VERIFICATION",
    ]
    if monitoring_required or irreversible or comp == "complex" or rk in ("R2", "R3"):
        stages.extend(["QUALITY_ATTRIBUTION", "GENERALIZED_LEARNING"])
    return {
        "valid": True,
        "route": "FULL_DECISION_CENTRIC_V16",
        "stages": stages,
        "lightweight": False,
        "requires_commitment_gate": irreversible or rk in ("R2", "R3"),
        "authoritative_controller": "apex-kernel.cog-fsm",
        "schema_version": "7.0",
    }
