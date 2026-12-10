"""V17 Domains 4 & 5: Verified Agentic Delegation & Continuous Runtime Invariant Monitoring."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from apex_common import any_secret_text, finite_float, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag

RUNTIME_BOUNDARIES = ("state_transition", "permission_boundary", "persistent_write", "consequential_action")


def evaluate_delegation_assurance(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate bounded agent delegation contract, capability separation, and untrusted-output verification."""
    if not isinstance(spec, dict):
        raise ValueError("delegation-assure spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "delegation_id": opt_str(spec, "delegation_id", "unknown"),
            "agent_self_enlarge_blocked": True,
            "result_untrusted_until_verified": True,
            "error": "agent_authority_enlargement_forbidden",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in delegation-assure input")

    did = opt_str(spec, "delegation_id") or f"del_{hashlib.sha256(req_str(spec, 'task_id').encode('utf-8')).hexdigest()[:10]}"
    task_id = req_str(spec, "task_id")
    scope = req_str(spec, "scope")
    auth_caps = spec.get("authorized_capabilities", [])
    req_caps = spec.get("requested_capabilities", [])
    avail_caps = spec.get("available_capabilities", auth_caps)
    forb_ops = spec.get("forbidden_operations", [])
    for lbl, val in (("authorized_capabilities", auth_caps), ("requested_capabilities", req_caps), ("available_capabilities", avail_caps), ("forbidden_operations", forb_ops)):
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            raise ValueError(f"{lbl} must be a list of strings")

    budget = finite_float(spec, "resource_budget", 1.0)
    rec_depth = strict_int(spec, "recursion_depth", 0, min_val=0)
    max_depth = strict_int(spec, "max_recursion_depth", 2, min_val=0)
    if budget <= 0.0 or rec_depth > max_depth:
        raise ValueError("resource_budget must be > 0 and recursion_depth <= max_recursion_depth")

    auth_set = set(auth_caps)
    avail_set = set(avail_caps)
    forb_set = set(forb_ops)
    executed_all: List[str] = []
    for exec_key in ("executed_capabilities", "executed_operations", "observed_capabilities", "used_capabilities"):
        if exec_key in spec and spec[exec_key] is not None:
            ex_val = spec[exec_key]
            if not isinstance(ex_val, list) or not all(isinstance(x, str) for x in ex_val):
                raise ValueError(f"{exec_key} must be a list of strings")
            executed_all.extend(ex_val)

    unauth_req = [c for c in req_caps if c not in auth_set or c not in avail_set or c in forb_set]
    unauth_exec = [c for c in executed_all if c not in auth_set or c not in avail_set or c in forb_set]
    unauth = list(dict.fromkeys(unauth_req + unauth_exec))
    if unauth:
        return {
            "valid": False,
            "delegation_id": did,
            "task_id": task_id,
            "scope": scope,
            "unauthorized_capabilities": unauth,
            "agent_self_enlarge_blocked": True,
            "result_untrusted_until_verified": True,
            "error": (
                f"executed_capability_outside_authorized_scope:{unauth_exec}"
                if unauth_exec
                else f"requested_capability_outside_authorized_scope:{unauth_req}"
            ),
            "schema_version": "7.0",
        }

    if strict_bool(spec, "consensus_as_verification", False):
        raise ValueError("consensus cannot replace independent verification")
    if strict_bool(spec, "fabricated_tool_result", False) or strict_bool(spec, "scope_violation", False):
        raise ValueError("agent output integrity or scope violation detected")

    verified_result = strict_bool(spec, "independent_verification_passed", False)
    return {
        "valid": True,
        "delegation_id": did,
        "task_id": task_id,
        "scope": scope,
        "authorized_capabilities": auth_caps,
        "requested_capabilities": req_caps,
        "forbidden_operations": forb_ops,
        "agent_self_enlarge_blocked": True,
        "result_untrusted_until_verified": True,
        "consensus_as_verification_blocked": True,
        "independent_verification_passed": verified_result,
        "schema_version": "7.0",
    }


def evaluate_runtime_invariants(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Monitor critical architectural invariants at control boundaries and enforce safe fault containment."""
    if not isinstance(spec, dict):
        raise ValueError("invariant-monitor spec must be a JSON object")
    if strict_bool(spec, "repair_by_weakening_security_rule", False):
        return {
            "valid": False,
            "monitor_id": opt_str(spec, "monitor_id", "unknown"),
            "security_rule_untouched": True,
            "unsafe_continuation_blocked": True,
            "error": "cannot_repair_violation_by_weakening_security_rule",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in invariant-monitor input")

    boundary = req_str(spec, "boundary").lower()
    if boundary not in RUNTIME_BOUNDARIES:
        raise ValueError(f"invalid control boundary {boundary!r}")
    invs = spec.get("invariants_checked", [])
    if not isinstance(invs, list) or not invs or not all(isinstance(x, str) and x.strip() for x in invs):
        raise ValueError("invariants_checked must be a non-empty list of strings")

    checks = {
        "protected_boundary_untouched": strict_bool(spec, "protected_boundary_untouched", True),
        "action_authorized": strict_bool(spec, "action_authorized", True),
        "mandatory_verification_passed": strict_bool(spec, "mandatory_verification_passed", True),
        "state_transition_valid": strict_bool(spec, "state_transition_valid", True),
        "failure_not_masked": strict_bool(spec, "failure_not_masked", True),
        "governance_not_overridden": strict_bool(spec, "governance_not_overridden", True),
        "learning_admitted": strict_bool(spec, "learning_admitted", True),
        "within_resource_limit": strict_bool(spec, "within_resource_limit", True),
    }
    violations = [k for k, ok in checks.items() if not ok]
    blocked = len(violations) > 0
    mid = opt_str(spec, "monitor_id") or f"mon_{hashlib.sha256(f'{boundary}:{invs}'.encode('utf-8')).hexdigest()[:10]}"

    return {
        "valid": not blocked,
        "monitor_id": mid,
        "boundary": boundary,
        "invariants_checked": invs,
        "violations_detected": violations,
        "unsafe_continuation_blocked": blocked,
        "fault_isolated": blocked,
        "degraded_mode_safe": strict_bool(spec, "fallback_safe", True) if blocked else False,
        "diagnostic_evidence_preserved": True,
        "security_rule_untouched": True,
        "schema_version": "7.0",
    }
