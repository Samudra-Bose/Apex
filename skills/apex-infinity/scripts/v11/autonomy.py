"""V11 Phases 7, 14 & Part III: Governed Autonomy Envelope, Roles, Typed Messages & 19-Stage Cycle."""

from __future__ import annotations

from typing import Any, Dict, List

from ._common import opt_str as _opt_str, req_str as _req_str, strict_bool as _strict_bool

AUTONOMY_LEVELS = (
    "LEVEL_A_OBSERVE",
    "LEVEL_B_REASON",
    "LEVEL_C_PROPOSE",
    "LEVEL_D_CONTROLLED_LOCAL_EXECUTION",
    "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION",
    "LEVEL_F_SELF_MODIFICATION",
)
AUTHORITATIVE_SOURCES = frozenset({
    "user_authorized", "kernel_enforced", "host_permission",
})
VALID_RISKS = ("R0", "R1", "R2", "R3")
V11_TYPED_MESSAGES = (
    "CLAIM", "EVIDENCE", "HYPOTHESIS", "QUESTION", "PLAN",
    "RESULT", "DISAGREEMENT", "WARNING", "VERIFICATION", "BLOCKER",
)
V11_EXTENDED_STATE_MAP = {
    "INITIALIZATION": "PERCEIVING",
    "OBJECTIVE_UNDERSTANDING": "UNDERSTANDING",
    "PROBLEM_COMPILATION": "UNDERSTANDING",
    "SITUATION_MODELING": "MODELING",
    "EPISTEMIC_ASSESSMENT": "RETRIEVING",
    "STRATEGY_SELECTION": "STRATEGIZING",
    "TACTICAL_DECOMPOSITION": "PLANNING",
    "PLANNING": "PLANNING",
    "GOVERNANCE": "GOVERNANCE_CHECK",
    "EXECUTION": "EXECUTING",
    "OBSERVATION": "VERIFYING",
    "REEVALUATION": "REASONING",
    "RECOVERY": "RECOVERING",
    "VERIFICATION": "VERIFYING",
    "LEARNING": "LEARNING",
    "COMPLETION": "COMPLETED",
    "BLOCKED": "BLOCKED",
    "FAILED": "FAILED",
}
V11_LIFECYCLE_STAGES = (
    "PERCEIVE", "FORMALIZE_OBJECTIVE", "BUILD_SITUATION_MODEL",
    "ESTABLISH_BELIEFS_AND_UNCERTAINTY", "SELECT_COGNITIVE_POLICY",
    "DISCOVER_INFORMATION", "GENERATE_ALTERNATIVES", "SELECT_STRATEGY",
    "DECOMPOSE_GOALS", "COMPOSE_CAPABILITIES", "PLAN", "AUTHORIZE",
    "EXECUTE", "OBSERVE", "REEVALUATE", "VERIFY", "ATTRIBUTE_OUTCOME",
    "LEARN", "RESPOND",
)
V11_CAPABILITY_ROLES: Dict[str, Dict[str, Any]] = {
    "problem_architect": {"host_agent": "repo-architect", "authority": "read_only", "tier": "STRATEGIC"},
    "research_specialist": {"host_agent": "research-specialist", "authority": "read_only", "tier": "TACTICAL"},
    "systems_analyst": {"host_agent": "repo-architect", "authority": "read_only", "tier": "TACTICAL"},
    "mathematical_analyst": {"host_agent": "host_llm_or_kernel", "authority": "reasoning_only", "tier": "TACTICAL"},
    "scientific_analyst": {"host_agent": "host_llm_or_eval", "authority": "bounded_local", "tier": "TACTICAL"},
    "causal_analyst": {"host_agent": "host_llm_or_kernel", "authority": "reasoning_only", "tier": "TACTICAL"},
    "strategist": {"host_agent": "host_llm_or_kernel", "authority": "proposal_only", "tier": "STRATEGIC"},
    "engineer": {"host_agent": "host_llm", "authority": "governed_local", "tier": "OPERATIONAL"},
    "security_reviewer": {"host_agent": "quality-verifier", "authority": "read_only_audit", "tier": "GOVERNANCE"},
    "adversarial_challenger": {"host_agent": "quality-verifier", "authority": "read_only_challenge", "tier": "ASSURANCE"},
    "independent_verifier": {"host_agent": "quality-verifier", "authority": "read_only_verify", "tier": "ASSURANCE"},
    "recovery_specialist": {"host_agent": "host_llm_or_kernel", "authority": "bounded_recovery", "tier": "OPERATIONAL"},
    "learning_analyst": {"host_agent": "host_llm_or_learn", "authority": "privacy_filtered_proposal", "tier": "META"},
}


def evaluate_autonomy_envelope(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Enforce Level A-F autonomy policy and forbid self-granted authority."""
    if not isinstance(spec, dict):
        raise ValueError("autonomy spec must be a JSON object")
    req_level = _req_str(spec, "requested_level")
    if req_level not in AUTONOMY_LEVELS:
        raise ValueError(f"invalid requested_level: {req_level!r}")
    source = _opt_str(spec, "source", "unspecified")
    if "risk" in spec:
        risk = _req_str(spec, "risk")
    else:
        risk = "R1"
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk: {risk!r}")

    if source not in AUTHORITATIVE_SOURCES and req_level in (
        "LEVEL_D_CONTROLLED_LOCAL_EXECUTION",
        "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION",
        "LEVEL_F_SELF_MODIFICATION",
    ):
        return {
            "valid": False,
            "allowed": False,
            "requested_level": req_level,
            "max_permitted_for_source": "LEVEL_C_PROPOSE",
            "error": "non_authoritative_source_cannot_self_grant_execution_or_self_modification",
            "source": source,
            "risk": risk,
        }

    approval_ref = _opt_str(spec, "approval_ref", "")
    if req_level == "LEVEL_D_CONTROLLED_LOCAL_EXECUTION":
        ok = _strict_bool(spec, "authorized", False) and _strict_bool(spec, "bounded", True) and _strict_bool(spec, "reversible", True)
        if risk in ("R2", "R3") and not bool(approval_ref):
            ok = False
        err = "" if ok else "level_d_requires_authorized_bounded_reversible_local_scope"
    elif req_level == "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION":
        ok = _strict_bool(spec, "authorized", False) and bool(approval_ref)
        err = "" if ok else "level_e_requires_explicit_authorization_and_approval_ref"
    elif req_level == "LEVEL_F_SELF_MODIFICATION":
        gates = ("isolated_test_passed", "baseline_compared", "security_evaluated", "explicit_authorized")
        missing = [g for g in gates if not _strict_bool(spec, g, False)]
        ok = len(missing) == 0
        err = "" if ok else f"level_f_missing_gates:{','.join(missing)}"
    else:
        ok = True
        err = ""

    return {
        "valid": ok,
        "allowed": ok,
        "requested_level": req_level,
        "source": source,
        "risk": risk,
        "auto_self_modify": False,
        "error": err or None,
    }


def validate_typed_message(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate V11 typed multi-agent communication contract & provenance."""
    if not isinstance(spec, dict):
        raise ValueError("message spec must be a JSON object")
    mtype = _req_str(spec, "type").upper()
    if mtype not in V11_TYPED_MESSAGES:
        raise ValueError(f"invalid typed message: {mtype!r}")
    sender = _req_str(spec, "sender")
    prov = _req_str(spec, "provenance")
    content = _req_str(spec, "content")
    is_challenger = mtype == "DISAGREEMENT"
    independent_test = _strict_bool(spec, "independent_assumption_test", False)
    if is_challenger:
        _req_str(spec, "evidence_ref")
    return {
        "valid": True,
        "type": mtype,
        "sender": sender,
        "provenance": prov,
        "consensus_is_proof": False,
        "independent_assumption_test": independent_test,
    }


def map_capability_roles(required_caps: List[str]) -> Dict[str, Any]:
    """Map V11 conceptual worker specialties onto skill-local installed Antigravity agents."""
    mapped: List[Dict[str, Any]] = []
    unknown: List[str] = []
    for c in required_caps:
        key = c.strip().lower().replace("-", "_").replace(" ", "_")
        if key in V11_CAPABILITY_ROLES:
            info = dict(V11_CAPABILITY_ROLES[key])
            info["conceptual_role"] = key
            mapped.append(info)
        else:
            unknown.append(c)
    return {
        "valid": len(unknown) == 0,
        "mapped_roles": mapped,
        "unknown_roles": unknown,
        "can_expand_authority": False,
    }


def route_v11_lifecycle(
    complexity: str = "moderate",
    risk: str = "R1",
    uncertainty_high: bool = False,
    reversible: bool = True,
    recovery_needed: bool = False,
) -> Dict[str, Any]:
    """Return adaptive active subset of the 19-stage V11 lifecycle (simple bypasses heavy stages)."""
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk: {risk!r}")
    if complexity == "simple" and risk in ("R0", "R1") and not uncertainty_high and reversible and not recovery_needed:
        active = ["PERCEIVE", "EXECUTE", "VERIFY", "RESPOND"] if risk == "R0" else ["PERCEIVE", "AUTHORIZE", "EXECUTE", "VERIFY", "RESPOND"]
    elif complexity == "moderate" and risk in ("R0", "R1") and not uncertainty_high and reversible and not recovery_needed:
        active = [
            "PERCEIVE", "FORMALIZE_OBJECTIVE", "SELECT_COGNITIVE_POLICY",
            "PLAN", "AUTHORIZE", "EXECUTE", "OBSERVE", "VERIFY", "LEARN", "RESPOND",
        ]
    else:
        active = list(V11_LIFECYCLE_STAGES)
    skipped = [s for s in V11_LIFECYCLE_STAGES if s not in active]
    return {
        "valid": True,
        "complexity": complexity,
        "risk": risk,
        "total_v11_stages": len(V11_LIFECYCLE_STAGES),
        "active_stages": active,
        "skipped_stages": skipped,
        "simple_task_bypassed": len(skipped) > 10,
        "mandatory_auth_verify_preserved": ("AUTHORIZE" in active and "VERIFY" in active) or (risk == "R0" and complexity == "simple"),
    }
