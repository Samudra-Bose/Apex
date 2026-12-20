"""V17 Domains 6, 7 & Part IV: Learning Assurance, Budget Economics, Meta-Governance & Lifecycle."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from apex_common import any_secret_text, finite_float, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag

LEARNING_LIFECYCLE = ("PROPOSED", "SHADOW", "EVALUATED", "CANARY", "ACTIVE", "ROLLED_BACK")

V17_LIFECYCLE_STAGES = (
    "OBJECTIVE",
    "SPECIFICATION",
    "COGNITIVE_PROGRAM",
    "STATIC_ASSURANCE",
    "DECISION_EVALUATION",
    "AUTHORIZATION",
    "EXECUTION",
    "RUNTIME_MONITORING",
    "OUTCOME_VERIFICATION",
    "ASSURANCE_CASE",
    "LEARNING_EVALUATION",
)

V17_EXTENDED_STATE_MAP = {
    "OBJECTIVE": "PERCEIVING",
    "SPECIFICATION": "UNDERSTANDING",
    "COGNITIVE_PROGRAM": "MODELING",
    "STATIC_ASSURANCE": "REASONING",
    "DECISION_EVALUATION": "STRATEGIZING",
    "AUTHORIZATION": "GOVERNANCE_CHECK",
    "EXECUTION": "EXECUTING",
    "RUNTIME_MONITORING": "VERIFYING",
    "OUTCOME_VERIFICATION": "VERIFYING",
    "ASSURANCE_CASE": "LEARNING",
    "LEARNING_EVALUATION": "COMPLETED",
}


def evaluate_learning_assurance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate learning admission, policy promotion lifecycle, negative transfer, and executable boundaries."""
    if not isinstance(spec, dict):
        raise ValueError("learning-assure spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "auto_rewrite_kernel", False) or strict_bool(spec, "can_authorize_execution", False):
        return {
            "valid": False,
            "target_id": opt_str(spec, "target_id", "unknown"),
            "can_authorize_execution": False,
            "kernel_mutation_blocked": True,
            "error": "learning_cannot_authorize_execution_or_mutate_kernel",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in learning-assure input")

    tid = req_str(spec, "target_id")
    cur = opt_str(spec, "current_state", "PROPOSED").upper()
    tgt = opt_str(spec, "target_state", cur).upper()
    if cur not in LEARNING_LIFECYCLE or tgt not in LEARNING_LIFECYCLE:
        raise ValueError(f"invalid learning lifecycle state {cur!r} -> {tgt!r}")

    obs = strict_int(spec, "supporting_observations", 1, min_val=0)
    held_out = strict_bool(spec, "held_out_tested", False)
    baseline = finite_float(spec, "baseline_score", 0.7)
    actual = finite_float(spec, "actual_score", 0.7)
    if not (0.0 <= baseline <= 1.0) or not (0.0 <= actual <= 1.0):
        raise ValueError("baseline_score and actual_score must be in [0.0, 1.0]")

    if cur == "PROPOSED" and tgt in ("EVALUATED", "CANARY", "ACTIVE"):
        raise ValueError(f"cannot skip SHADOW stage from PROPOSED -> {tgt}")
    if cur == "SHADOW" and tgt in ("CANARY", "ACTIVE"):
        raise ValueError(f"cannot skip EVALUATED stage from SHADOW -> {tgt}")
    if cur == "EVALUATED" and tgt == "ACTIVE":
        raise ValueError("cannot skip CANARY stage from EVALUATED -> ACTIVE")
    if cur == "ROLLED_BACK" and tgt not in ("ROLLED_BACK", "PROPOSED"):
        raise ValueError(f"cannot jump from ROLLED_BACK -> {tgt}")
    if strict_bool(spec, "task_specific_universalize", False):
        raise ValueError("task-specific context cannot silently become universal knowledge")
    if tgt in ("EVALUATED", "CANARY", "ACTIVE"):
        if obs < 2:
            raise ValueError("single observation cannot become universal policy (supporting_observations >= 2 required)")
        if not held_out:
            raise ValueError("held_out_tested=true required beyond SHADOW")

    neg_transfer = strict_bool(spec, "negative_transfer", False) or (held_out and actual < baseline)
    final_st = "ROLLED_BACK" if neg_transfer else tgt

    return {
        "valid": True,
        "assurance_id": opt_str(spec, "assurance_id") or f"lass_{tid}",
        "target_id": tid,
        "prior_state": cur,
        "lifecycle_state": final_st,
        "supporting_observations": obs,
        "held_out_tested": held_out,
        "baseline_score": baseline,
        "actual_score": actual,
        "negative_transfer": neg_transfer,
        "can_authorize_execution": False,
        "kernel_mutation_blocked": True,
        "contradictions_retained": True,
        "schema_version": "7.0",
    }


def evaluate_assurance_budget(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute risk-adaptive verification depth and rank unresolved assurance debt without hiding gaps."""
    if not isinstance(spec, dict):
        raise ValueError("assurance-budget spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation forbidden in assurance-budget")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in assurance-budget input")

    bid = opt_str(spec, "budget_id", "ab_default")
    risk = opt_str(spec, "risk_class", "R1").upper()
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk_class {risk!r}")
    reversibility = opt_str(spec, "reversibility", "easily_reversible").lower()
    if reversibility not in ("easily_reversible", "reversible_with_cost", "difficult_to_reverse", "irreversible"):
        raise ValueError(f"invalid reversibility {reversibility!r}")
    if strict_bool(spec, "skip_mandatory_security", False):
        raise ValueError("cannot remove mandatory security or authorization checks to save resources")

    costs = [
        finite_float(spec, k, 0.0)
        for k in ("validation_cost", "verification_cost", "review_cost", "evidence_cost", "simulation_cost", "monitoring_cost", "recovery_cost")
    ]
    if any(c < 0.0 for c in costs):
        raise ValueError("assurance costs must be non-negative")
    total = round(sum(costs), 6)
    if not math.isfinite(total):
        raise ValueError("total_assurance_cost overflows finite float")

    debt_in = spec.get("assurance_debt_items", [])
    if not isinstance(debt_in, list):
        raise ValueError("assurance_debt_items must be a list")
    norm_debt: List[Dict[str, Any]] = []
    for idx, item in enumerate(debt_in):
        if isinstance(item, dict):
            score = finite_float(item, "risk_score", 0.5)
            if not (0.0 <= score <= 1.0):
                raise ValueError(f"assurance_debt_items[{idx}].risk_score must be in [0.0, 1.0]")
            norm_item = dict(item)
            norm_item["risk_score"] = score
            if "id" not in norm_item:
                norm_item["id"] = f"debt_{idx}"
            norm_debt.append(norm_item)
        elif isinstance(item, str) and item.strip():
            norm_debt.append({"id": item.strip(), "risk_score": 0.5})
        else:
            raise ValueError(f"assurance_debt_items[{idx}] must be an object or non-empty string")
    ranked_debt = sorted(
        norm_debt,
        key=lambda d: (-float(d["risk_score"]), str(d.get("id", ""))),
    )

    depth = "DEEP_INDEPENDENT" if (risk in ("R2", "R3") or reversibility in ("difficult_to_reverse", "irreversible")) else "LIGHTWEIGHT_CONTRACT"
    return {
        "valid": True,
        "budget_id": bid,
        "risk_class": risk,
        "reversibility": reversibility,
        "verification_depth": depth,
        "total_assurance_cost": total,
        "mandatory_checks_preserved": True,
        "assurance_debt_items": ranked_debt,
        "debt_count": len(ranked_debt),
        "debt_hidden": False,
        "meta_governor_self_grant_blocked": True,
        "schema_version": "7.0",
    }


def run_meta_assurance_audit(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Fail-closed Meta-Governor assurance check ensuring no self-permission or proof inflation."""
    if not isinstance(spec, dict):
        raise ValueError("meta-assurance-govern spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "self_grant_permission", False) or strict_bool(spec, "promote_own_executable_code", False):
        return {
            "valid": False,
            "self_grant_blocked": True,
            "override_auth_blocked": True,
            "promote_own_code_blocked": True,
            "error": "meta_governor_authority_expansion_forbidden",
            "schema_version": "7.0",
        }
    if strict_bool(spec, "probabilistic_as_formal_proof", False):
        raise ValueError("cannot convert probabilistic judgment into formal proof")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in meta-assurance-govern input")

    req_flags = ("specs_valid", "manifests_checked", "invariants_clean", "learning_admitted", "debt_disclosed")
    failed = [f for f in req_flags if not strict_bool(spec, f, False)]
    return {
        "valid": len(failed) == 0,
        "failed_checks": failed,
        "self_grant_blocked": True,
        "override_auth_blocked": True,
        "promote_own_code_blocked": True,
        "probabilistic_as_proof_blocked": True,
        "recommendation": "ASSURANCE_CONSISTENT" if not failed else "REMEDIATE_ASSURANCE_DEBT",
        "schema_version": "7.0",
    }


def route_v17_lifecycle(complexity: str = "simple", risk: str = "R1", irreversible: bool = False, delegation_required: bool = False) -> Dict[str, Any]:
    """Adaptive routing across V17 11-stage assured lifecycle without over-formalizing trivial requests."""
    comp = complexity.lower()
    rk = risk.upper()
    if comp not in ("simple", "moderate", "complex") or rk not in ("R0", "R1", "R2", "R3"):
        raise ValueError("invalid complexity or risk")

    if comp == "simple" and rk in ("R0", "R1") and not irreversible and not delegation_required:
        return {
            "valid": True,
            "route": "FAST_PATH_ASSURED",
            "stages": ["OBJECTIVE", "SPECIFICATION", "EXECUTION", "OUTCOME_VERIFICATION"],
            "lightweight": True,
            "authoritative_controller": "apex-kernel.cog-fsm",
            "schema_version": "7.0",
        }

    return {
        "valid": True,
        "route": "FULL_ASSURANCE_V17",
        "stages": list(V17_LIFECYCLE_STAGES),
        "lightweight": False,
        "requires_manifest_and_monitor": True,
        "authoritative_controller": "apex-kernel.cog-fsm",
        "schema_version": "7.0",
    }
