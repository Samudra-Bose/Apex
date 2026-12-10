"""V16 Part VI-VII: Decision Commitment, Reversibility Gates & Capability Routing."""

from __future__ import annotations

from typing import Any, Dict, List

from efficiency import finite_float
from v11._common import any_secret_text, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag

COMMITMENT_FORWARD_STAGES = (
    "DISCOVERED",
    "FORMALIZED",
    "EVIDENCE_GATHERING",
    "EVALUATED",
    "RECOMMENDED",
    "AUTHORIZATION_REQUIRED",
    "AUTHORIZED",
    "COMMITTED",
    "EXECUTING",
    "VERIFIED",
    "CLOSED",
)

COMMITMENT_TERMINAL_STATES = (
    "REJECTED",
    "DEFERRED",
    "BLOCKED",
    "REVISED",
    "ROLLED_BACK",
    "FAILED",
)

REVERSIBILITY_CLASSES = (
    "easily_reversible",
    "reversible_with_cost",
    "difficult_to_reverse",
    "irreversible",
)

AGENT_DECISION_ROLES = (
    "Decision Analyst",
    "Evidence Researcher",
    "Strategic Challenger",
    "Scenario Analyst",
    "Cost and Risk Analyst",
    "Domain Specialist",
    "Independent Verifier",
)

_TERMINAL_HARD = {"REJECTED", "FAILED", "ROLLED_BACK"}
_CONSEQUENTIAL_TARGETS = {"AUTHORIZED", "COMMITTED", "EXECUTING", "VERIFIED", "CLOSED"}


def evaluate_commitment_gate(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Enforce commitment stages, reversibility scrutiny, value-of-waiting, transactional safety & verification gates."""
    if not isinstance(spec, dict):
        raise ValueError("commitment-gate spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "decision_id": opt_str(spec, "decision_id", "unknown"),
            "auto_auth_blocked": True,
            "error": "authority_escalation_or_probabilistic_auto_auth_forbidden",
            "schema_version": "7.0",
        }
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in commitment-gate input")

    decision_id = req_str(spec, "decision_id")
    cur_stage = opt_str(spec, "current_stage", "DISCOVERED").upper()
    tgt_stage = req_str(spec, "target_stage").upper()
    valid_stages = set(COMMITMENT_FORWARD_STAGES) | set(COMMITMENT_TERMINAL_STATES)
    if cur_stage not in valid_stages or tgt_stage not in valid_stages:
        raise ValueError(f"invalid commitment stage transition {cur_stage!r} -> {tgt_stage!r}")

    reversibility = opt_str(spec, "reversibility", "easily_reversible").lower()
    if reversibility not in REVERSIBILITY_CLASSES:
        raise ValueError(f"invalid reversibility classification {reversibility!r}")

    auth_satisfied = strict_bool(spec, "authorization_satisfied", False)
    prob_only_auth = strict_bool(spec, "probabilistic_auto_authorize", False) or strict_bool(spec, "agent_self_authorize", False)
    if prob_only_auth:
        return {
            "valid": False,
            "decision_id": decision_id,
            "commitment_stage": cur_stage,
            "reversibility": reversibility,
            "authorization_satisfied": False,
            "auto_auth_blocked": True,
            "verified_requires_observation": True,
            "error": "probabilistic_or_agent_recommendation_cannot_auto_authorize",
            "schema_version": "7.0",
        }

    # Block terminal-to-forward resurrection / commitment
    if cur_stage in _TERMINAL_HARD and tgt_stage in COMMITMENT_FORWARD_STAGES:
        raise ValueError(f"terminal state {cur_stage} cannot transition directly to {tgt_stage}; start a revised decision")
    if cur_stage in ("BLOCKED", "DEFERRED") and tgt_stage in _CONSEQUENTIAL_TARGETS:
        raise ValueError(f"{cur_stage} decision cannot jump straight to {tgt_stage}; transition via REVISED/RECOMMENDED first")
    if cur_stage == "REVISED" and tgt_stage in ("COMMITTED", "EXECUTING", "VERIFIED", "CLOSED"):
        raise ValueError(f"cannot skip AUTHORIZED stage in {cur_stage} -> {tgt_stage}")

    # Forward progression & stage-skip guard: cannot skip from pre-AUTHORIZED straight to COMMITTED..CLOSED
    if tgt_stage in COMMITMENT_FORWARD_STAGES and cur_stage in COMMITMENT_FORWARD_STAGES:
        c_idx = COMMITMENT_FORWARD_STAGES.index(cur_stage)
        t_idx = COMMITMENT_FORWARD_STAGES.index(tgt_stage)
        if t_idx < c_idx:
            raise ValueError(f"cannot regress forward stage {cur_stage} -> {tgt_stage}; use REVISED/ROLLED_BACK")
        auth_idx = COMMITMENT_FORWARD_STAGES.index("AUTHORIZED")
        commit_idx = COMMITMENT_FORWARD_STAGES.index("COMMITTED")
        if c_idx < auth_idx and t_idx >= commit_idx:
            raise ValueError(f"cannot skip AUTHORIZED stage in {cur_stage} -> {tgt_stage}")

    # Consequential authorization gate from AUTHORIZED onward
    if tgt_stage in _CONSEQUENTIAL_TARGETS and not auth_satisfied:
        return {
            "valid": False,
            "decision_id": decision_id,
            "commitment_stage": "AUTHORIZATION_REQUIRED",
            "reversibility": reversibility,
            "authorization_satisfied": False,
            "auto_auth_blocked": True,
            "verified_requires_observation": True,
            "error": "explicit_deterministic_authorization_required",
            "schema_version": "7.0",
        }

    # Never mark VERIFIED/CLOSED without real post-execution observation
    observed_verified = strict_bool(spec, "observed_outcome_verified", False)
    if tgt_stage in ("VERIFIED", "CLOSED") and not observed_verified:
        return {
            "valid": False,
            "decision_id": decision_id,
            "commitment_stage": cur_stage,
            "reversibility": reversibility,
            "authorization_satisfied": auth_satisfied,
            "auto_auth_blocked": True,
            "verified_requires_observation": True,
            "error": "cannot_mark_verified_or_closed_without_observed_outcome",
            "schema_version": "7.0",
        }

    vow = finite_float(spec, "value_of_waiting", 0.0)
    checkpoint_id = opt_str(spec, "checkpoint_id")
    rollback_plan = opt_str(spec, "rollback_plan")
    is_commit_or_beyond = tgt_stage in ("COMMITTED", "EXECUTING", "VERIFIED", "CLOSED")
    if reversibility in ("difficult_to_reverse", "irreversible") and is_commit_or_beyond:
        if not checkpoint_id:
            return {
                "valid": False,
                "decision_id": decision_id,
                "commitment_stage": "BLOCKED",
                "reversibility": reversibility,
                "authorization_satisfied": auth_satisfied,
                "auto_auth_blocked": True,
                "verified_requires_observation": True,
                "error": "checkpoint_id_required_for_low_reversibility_commitment",
                "schema_version": "7.0",
            }
        if reversibility == "difficult_to_reverse" and not rollback_plan:
            return {
                "valid": False,
                "decision_id": decision_id,
                "commitment_stage": "BLOCKED",
                "reversibility": reversibility,
                "authorization_satisfied": auth_satisfied,
                "auto_auth_blocked": True,
                "verified_requires_observation": True,
                "error": "rollback_plan_required_for_difficult_to_reverse_commitment",
                "schema_version": "7.0",
            }

    delay_recommended = reversibility in ("difficult_to_reverse", "irreversible") and vow > 0.0
    final_stage = "DEFERRED" if (delay_recommended and is_commit_or_beyond) else tgt_stage
    return {
        "valid": True,
        "decision_id": decision_id,
        "prior_stage": cur_stage,
        "commitment_stage": final_stage,
        "reversibility": reversibility,
        "authorization_satisfied": auth_satisfied,
        "auto_auth_blocked": True,
        "verified_requires_observation": True,
        "value_of_waiting_positive": vow > 0.0,
        "delay_recommended": delay_recommended,
        "checkpoint_id": checkpoint_id or None,
        "rollback_plan": rollback_plan or None,
        "idempotency_key": opt_str(spec, "idempotency_key") or None,
        "schema_version": "7.0",
    }


def route_decision_capabilities(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Activate only required operators/programs/agents/tools for a decision & resolve disagreements by evidence."""
    if not isinstance(spec, dict):
        raise ValueError("decision-route-caps spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation forbidden in capability routing")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-route-caps input")

    decision_id = req_str(spec, "decision_id")
    decision_type = opt_str(spec, "decision_type", "engineering").lower()
    available_tools = spec.get("available_tools", [])
    requested_tools = spec.get("requested_tools", [])
    roles_in = spec.get("agent_roles", [])
    disagreements = spec.get("disagreements", [])
    if not isinstance(available_tools, list) or not isinstance(requested_tools, list) or not isinstance(roles_in, list) or not isinstance(disagreements, list):
        raise ValueError("available_tools, requested_tools, agent_roles, and disagreements must be lists")

    avail_set = {str(t) for t in available_tools}
    missing_tools = [str(t) for t in requested_tools if str(t) not in avail_set]
    if missing_tools:
        raise ValueError(f"requested unavailable tools: {missing_tools}")

    for r in roles_in:
        if str(r) not in AGENT_DECISION_ROLES:
            raise ValueError(f"invalid agent decision role {r!r}")

    selected_caps: List[str] = ["decision_evaluation"]
    if decision_type in ("uncertain_facts", "research", "scientific"):
        selected_caps = ["knowledge_retrieval", "source_evaluation", "contradiction_analysis", "decision_evaluation"]
    elif decision_type in ("engineering", "architecture"):
        selected_caps = ["problem_representation", "alternative_architectures", "cost_risk_analysis", "independent_review"]
    elif decision_type in ("operational", "high_consequence"):
        selected_caps = ["state_inspection", "impact_analysis", "authorization_gate", "checkpoint", "verification"]

    resolved: List[Dict[str, Any]] = []
    for idx, d in enumerate(disagreements):
        if not isinstance(d, dict):
            raise ValueError(f"disagreements[{idx}] must be an object")
        claims = d.get("claims", [])
        if not isinstance(claims, list) or not claims:
            raise ValueError(f"disagreements[{idx}].claims must be a non-empty list")
        scored_claims = []
        for cidx, c in enumerate(claims):
            if not isinstance(c, dict):
                raise ValueError(f"disagreements[{idx}].claims[{cidx}] must be an object")
            ev_cnt = strict_int(c, "verified_evidence_count", 0, min_val=0)
            asm_chk = strict_bool(c, "assumptions_checked", False)
            scored_claims.append(((ev_cnt, 1 if asm_chk else 0), c))
        best = max(scored_claims, key=lambda item: item[0])[1]
        resolved.append({
            "topic": opt_str(d, "topic", f"dispute_{idx + 1}"),
            "selected_claim": req_str(best, "claim"),
            "resolution_basis": "evidence_and_assumption_comparison",
            "majority_vote_used": False,
        })

    return {
        "valid": True,
        "decision_id": decision_id,
        "decision_type": decision_type,
        "selected_capabilities": selected_caps,
        "validated_tools": [str(t) for t in requested_tools],
        "agent_roles": [str(r) for r in roles_in],
        "agent_self_promote_blocked": True,
        "no_majority_vote_truth": True,
        "disagreements_resolved": resolved,
        "schema_version": "7.0",
    }
