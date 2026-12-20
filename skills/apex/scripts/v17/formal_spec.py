"""V17 Domain 1 & Part III: Formal Cognitive Specification Engine & Assurance Cases."""

from __future__ import annotations

import hashlib
from typing import Any, Dict

from apex_common import any_secret_text, opt_str, req_str, str_list_field, strict_bool
from v13._guards import has_forbidden_auth_flag

ASSURANCE_LEVELS = (
    "SCHEMA_VALIDATED",
    "CONTRACT_VALIDATED",
    "STATICALLY_ANALYZED",
    "INVARIANT_CHECKED",
    "BOUNDED_MODEL_CHECKED",
    "PROPERTY_TESTED",
    "UNIT_TESTED",
    "INTEGRATION_TESTED",
    "END_TO_END_TESTED",
    "INDEPENDENTLY_REVIEWED",
    "EMPIRICALLY_VALIDATED_WITHIN_SCOPE",
    "FORMALLY_PROVEN_WITHIN_MODEL",
    "UNVERIFIED",
    "FAILED",
    "BLOCKED",
)
_NON_FORMAL_SOURCE_TYPES = frozenset({
    "lm_judgment",
    "llm_judgment",
    "llm_rationale",
    "llm_output",
    "language_model",
    "schema_only",
    "examples_only",
    "text_only",
})


def evaluate_formal_specification(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compile objective into typed verifiable specification with pre/postconditions, invariants & traceability."""
    if not isinstance(spec, dict):
        raise ValueError("formal-spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation or auto_apply flags are forbidden")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in formal-spec input")

    objective = req_str(spec, "objective")
    spec_id = opt_str(spec, "spec_id") or f"fspec_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:10]}"
    risk = opt_str(spec, "risk", "R1").upper()
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk tier {risk!r}")
    reversibility = opt_str(spec, "reversibility", "easily_reversible").lower()
    if reversibility not in ("easily_reversible", "reversible_with_cost", "difficult_to_reverse", "irreversible"):
        raise ValueError(f"invalid reversibility {reversibility!r}")

    minimal_spec = strict_bool(spec, "minimal_spec", False)
    if minimal_spec and (risk in ("R2", "R3") or reversibility in ("difficult_to_reverse", "irreversible")):
        raise ValueError("minimal_spec bypass forbidden for R2/R3 or low-reversibility objectives")

    reqs = str_list_field(spec, "requirements", required=True)
    constraints = str_list_field(spec, "constraints")
    preconds = str_list_field(spec, "preconditions", required=not minimal_spec)
    postconds = str_list_field(spec, "postconditions", required=not minimal_spec)
    invariants = str_list_field(spec, "invariants", required=not minimal_spec)
    verif_obs = str_list_field(spec, "verification_obligations", required=True)
    auth_ops = str_list_field(spec, "authorized_operations")
    forb_ops = str_list_field(spec, "forbidden_operations")

    overlap = sorted(set(auth_ops) & set(forb_ops))
    if overlap:
        raise ValueError(f"conflicting authorized and forbidden operations: {overlap}")

    if strict_bool(spec, "preconditions_met", True) is False:
        raise ValueError("preconditions_not_satisfied_before_execution")
    if strict_bool(spec, "scope_expanded", False):
        raise ValueError("unjustified scope expansion rejected by formal specification")
    if strict_bool(spec, "contradictory_acceptance_criteria", False):
        raise ValueError("contradictory acceptance criteria detected")

    alevel = opt_str(spec, "assurance_level", "CONTRACT_VALIDATED").upper()
    if alevel not in ASSURANCE_LEVELS:
        raise ValueError(f"invalid assurance_level {alevel!r}")
    within_model_only = strict_bool(spec, "within_model_only", True)
    if strict_bool(spec, "llm_judgment_as_formal_proof", False) or (alevel == "FORMALLY_PROVEN_WITHIN_MODEL" and (not strict_bool(spec, "deterministic_model_checked", False) or not within_model_only)):
        raise ValueError("cannot claim FORMALLY_PROVEN_WITHIN_MODEL without bounded deterministic model verification")

    return {
        "valid": True,
        "spec_id": spec_id,
        "objective": objective,
        "risk": risk,
        "reversibility": reversibility,
        "minimal_spec": minimal_spec,
        "requirements": reqs,
        "constraints": constraints,
        "preconditions": preconds,
        "postconditions": postconds,
        "invariants": invariants,
        "authorized_operations": auth_ops,
        "forbidden_operations": forb_ops,
        "verification_obligations": verif_obs,
        "assurance_level": alevel,
        "traceability_chain": ["USER_REQUIREMENT", "FORMAL_SPEC", "PLAN", "OPERATION", "EVIDENCE", "VERIFICATION"],
        "schema_version": "7.0",
    }


def evaluate_assurance_case(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate CLAIM -> ARGUMENT -> ASSUMPTIONS -> EVIDENCE -> LIMITATIONS structure and verification vocabulary."""
    if not isinstance(spec, dict):
        raise ValueError("assurance-case spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in assurance-case input")

    claim = req_str(spec, "claim")
    case_id = opt_str(spec, "case_id") or f"acase_{hashlib.sha256(claim.encode('utf-8')).hexdigest()[:10]}"
    argument = req_str(spec, "argument")
    assumptions = str_list_field(spec, "assumptions", required=True)
    evidence = str_list_field(spec, "evidence")
    limitations = str_list_field(spec, "limitations", required=True)
    contradictory = str_list_field(spec, "contradictory_evidence")
    alevel = opt_str(spec, "assurance_level", "UNVERIFIED").upper()
    if alevel not in ASSURANCE_LEVELS:
        raise ValueError(f"invalid assurance_level {alevel!r}")

    source_type = opt_str(spec, "source_type", "deterministic_check").lower()
    within_model_only = strict_bool(spec, "within_model_only", True)
    if strict_bool(spec, "llm_judgment_as_formal_proof", False):
        raise ValueError("cannot claim LM/LLM judgment as formal proof")
    if alevel in ("FORMALLY_PROVEN_WITHIN_MODEL", "EMPIRICALLY_VALIDATED_WITHIN_SCOPE", "INDEPENDENTLY_REVIEWED"):
        if source_type in _NON_FORMAL_SOURCE_TYPES:
            raise ValueError(f"cannot label {source_type!r} as {alevel}")
    if alevel == "FORMALLY_PROVEN_WITHIN_MODEL" and not within_model_only:
        raise ValueError("cannot claim FORMALLY_PROVEN_WITHIN_MODEL with within_model_only=False")

    if not evidence:
        alevel = "UNVERIFIED"
    elif contradictory and alevel in ("FORMALLY_PROVEN_WITHIN_MODEL", "EMPIRICALLY_VALIDATED_WITHIN_SCOPE", "INDEPENDENTLY_REVIEWED"):
        alevel = "UNVERIFIED"

    return {
        "valid": True,
        "case_id": case_id,
        "claim": claim,
        "argument": argument,
        "assumptions": assumptions,
        "evidence": evidence,
        "contradictory_evidence": contradictory,
        "limitations": limitations,
        "assurance_level": alevel,
        "within_model_only": within_model_only,
        "contradictory_evidence_preserved": True,
        "schema_version": "7.0",
    }
