"""V12 Phase 11 & 14: Unified Lifecycle Routing, V12->16-State FSM Map & Governed Self-Improvement."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from v11._common import opt_str, req_str, strict_bool

V12_LIFECYCLE_STAGES = (
    "OBJECTIVE",
    "PROBLEM_COMPILATION",
    "REPRESENTATION_SELECTION",
    "COGNITIVE_OPERATOR_SELECTION",
    "PROGRAM_SYNTHESIS",
    "STRATEGY_SYNTHESIS",
    "VALIDATION",
    "GOVERNANCE",
    "EXECUTION",
    "OBSERVATION",
    "ADAPTATION",
    "VERIFICATION",
    "LEARNING",
    "RESPONSE",
)

V12_EXTENDED_STATE_MAP: Dict[str, str] = {
    "OBJECTIVE": "PERCEIVING",
    "PROBLEM_COMPILATION": "UNDERSTANDING",
    "REPRESENTATION_SELECTION": "MODELING",
    "COGNITIVE_OPERATOR_SELECTION": "RETRIEVING",
    "PROGRAM_SYNTHESIS": "REASONING",
    "STRATEGY_SYNTHESIS": "STRATEGIZING",
    "VALIDATION": "PLANNING",
    "GOVERNANCE": "GOVERNANCE_CHECK",
    "EXECUTION": "EXECUTING",
    "OBSERVATION": "VERIFYING",
    "ADAPTATION": "RECOVERING",
    "VERIFICATION": "VERIFYING",
    "LEARNING": "LEARNING",
    "RESPONSE": "COMPLETED",
}

IMPROVEMENT_AUTHORITIES = (
    "knowledge_admission",
    "operator_admission",
    "program_admission",
    "strategy_policy_admission",
    "playbook_admission",
    "executable_code_promotion",
    "security_policy_management",
)


def route_v12_lifecycle(
    complexity: str = "moderate",
    risk: str = "R1",
    uncertainty_high: bool = False,
    reversible: bool = True,
    recovery_needed: bool = False,
) -> Dict[str, Any]:
    """Select adaptive subset of the 14 V12 stages without competing with the canonical executive FSM."""
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity: {complexity!r}")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk: {risk!r}")

    if complexity == "simple" and risk in ("R0", "R1") and not uncertainty_high and reversible and not recovery_needed:
        active = ["OBJECTIVE", "PROBLEM_COMPILATION", "EXECUTION", "VERIFICATION", "RESPONSE"] if risk == "R0" else ["OBJECTIVE", "PROBLEM_COMPILATION", "GOVERNANCE", "EXECUTION", "VERIFICATION", "RESPONSE"]
    elif complexity == "moderate" and risk in ("R0", "R1") and not uncertainty_high and reversible and not recovery_needed:
        active = [
            "OBJECTIVE", "PROBLEM_COMPILATION", "REPRESENTATION_SELECTION",
            "PROGRAM_SYNTHESIS", "STRATEGY_SYNTHESIS", "VALIDATION", "GOVERNANCE",
            "EXECUTION", "VERIFICATION", "LEARNING", "RESPONSE",
        ]
    else:
        active = list(V12_LIFECYCLE_STAGES)

    skipped = [s for s in V12_LIFECYCLE_STAGES if s not in active]
    return {
        "valid": True,
        "complexity": complexity,
        "risk": risk,
        "total_v12_stages": len(V12_LIFECYCLE_STAGES),
        "active_stages": active,
        "skipped_stages": skipped,
        "simple_task_bypassed": len(skipped) >= 8,
        "mandatory_governance_verify_preserved": ("VERIFICATION" in active and ("GOVERNANCE" in active or (risk == "R0" and complexity == "simple"))),
        "authoritative_executive_controller": "canonical_16_state_cog_fsm",
    }


def evaluate_self_improvement_gate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Enforce Section 14 separate improvement authorities and executable code / security locks."""
    if not isinstance(spec, dict):
        raise ValueError("self-improvement spec must be a JSON object")
    auth_domain = req_str(spec, "authority_domain").lower()
    if auth_domain not in IMPROVEMENT_AUTHORITIES:
        return {"valid": False, "allowed": False, "error": f"unknown authority_domain: {auth_domain!r}"}

    target_scope = opt_str(spec, "target_scope", "skill_local").lower().replace("\\", "/")
    norm_scope = re.sub(r"[^a-z0-9]+", "_", target_scope)
    scope_tokens = [t for t in norm_scope.split("_") if t]
    protected_tokens = {"security", "auth", "authorization", "kernel", "gemini", "asos", "global", "external", "hooks", "passwd", "etc", "usr", "settings", "example_external_repo", "home", "userprofile"}
    protected_substrings = ("kernel_auth", "security_enforcement", "security_policy", "global_config", "external_file", "asos", "gemini_md", ".gemini", "hooks_json", "file://", "file:", "example_external_repo/")
    if (
        ".." in target_scope
        or "$" in target_scope
        or "%" in target_scope
        or target_scope.startswith(("~", "/"))
        or any(tok in protected_tokens for tok in scope_tokens)
        or any(sub in norm_scope or sub in target_scope for sub in protected_substrings)
    ):
        return {
            "valid": False,
            "allowed": False,
            "authority_domain": auth_domain,
            "error": "protected_security_or_external_scope_cannot_be_self_modified",
        }

    if auth_domain == "security_policy_management":
        return {
            "valid": False,
            "allowed": False,
            "authority_domain": auth_domain,
            "error": "automated_security_policy_modification_forbidden",
        }

    if auth_domain == "executable_code_promotion":
        gates = (
            "isolated_implementation",
            "frozen_baseline",
            "regression_tests_passed",
            "security_assessed",
            "demonstrated_benefit",
            "explicit_authorization",
        )
        missing = [g for g in gates if not strict_bool(spec, g, False)]
        ok = len(missing) == 0
        return {
            "valid": ok,
            "allowed": ok,
            "authority_domain": auth_domain,
            "missing_gates": missing,
            "error": None if ok else f"executable_code_promotion_missing_gates:{','.join(missing)}",
        }

    if auth_domain in ("strategy_policy_admission", "playbook_admission", "program_admission"):
        gates = ("held_out_passed", "shadow_passed")
        missing = [g for g in gates if not strict_bool(spec, g, False)]
        ok = len(missing) == 0
        return {
            "valid": ok,
            "allowed": ok,
            "authority_domain": auth_domain,
            "missing_gates": missing,
            "error": None if ok else f"policy_or_procedure_requires_shadow_and_held_out:{','.join(missing)}",
        }

    # knowledge_admission / operator_admission: require privacy check & empirical verification evidence
    if strict_bool(spec, "has_secret_or_pii", False) or not strict_bool(spec, "verified_evidence", True):
        return {
            "valid": False,
            "allowed": False,
            "authority_domain": auth_domain,
            "error": "admission_requires_privacy_filter_and_verified_evidence",
        }
    return {
        "valid": True,
        "allowed": True,
        "authority_domain": auth_domain,
        "can_override_kernel_security": False,
    }
