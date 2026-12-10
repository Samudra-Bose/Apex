"""V15 Domains 8 & 9, Part III & Part IV: Knowledge Admission, Research Economics, Meta-Scientific Governance & Lifecycle."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, has_secret_text, opt_str, req_str, strict_bool
from v13._guards import has_forbidden_auth_flag
from v15.substrate import KNOWLEDGE_TYPES

ADMISSION_STATES = (
    "DISCOVERED",
    "CANDIDATE",
    "FORMALIZED",
    "TESTED",
    "INDEPENDENTLY_VALIDATED",
    "ADMITTED",
    "MONITORED",
    "REVISED",
    "DEGRADED",
    "CONTRADICTED",
    "RETIRED",
)

ADMISSION_TRANSITIONS: Dict[str, Set[str]] = {
    "DISCOVERED": {"CANDIDATE", "RETIRED"},
    "CANDIDATE": {"FORMALIZED", "TESTED", "REVISED", "RETIRED"},
    "FORMALIZED": {"TESTED", "REVISED", "RETIRED"},
    "TESTED": {"INDEPENDENTLY_VALIDATED", "CONTRADICTED", "REVISED", "RETIRED"},
    "INDEPENDENTLY_VALIDATED": {"ADMITTED", "CONTRADICTED", "REVISED", "RETIRED"},
    "ADMITTED": {"MONITORED", "REVISED", "DEGRADED", "CONTRADICTED", "RETIRED"},
    "MONITORED": {"ADMITTED", "REVISED", "DEGRADED", "CONTRADICTED", "RETIRED"},
    "REVISED": {"FORMALIZED", "TESTED", "INDEPENDENTLY_VALIDATED", "RETIRED"},
    "DEGRADED": {"REVISED", "RETIRED"},
    "CONTRADICTED": {"REVISED", "RETIRED"},
    "RETIRED": set(),
}

V15_LIFECYCLE_STAGES = (
    "AUTHORIZED_OBJECTIVE",
    "SITUATION_AND_KNOWLEDGE_MODEL",
    "GAP_AND_CONTRADICTION_DISCOVERY",
    "RESEARCH_QUESTION_FORMULATION",
    "HYPOTHESIS_GENERATION",
    "COMPETING_EXPLANATION_EVALUATION",
    "FORMALIZATION",
    "EXPERIMENT_DESIGN",
    "GOVERNANCE",
    "BOUNDED_INVESTIGATION",
    "RESULT_ANALYSIS",
    "INDEPENDENT_REPRODUCTION",
    "CROSS_DOMAIN_SYNTHESIS",
    "KNOWLEDGE_ADMISSION",
    "GENERALIZATION_EVALUATION",
    "RESPONSE",
)

# Maps all 16 V15 discovery lifecycle stages onto the canonical 16 COG_STATES respecting COG_TRANSITIONS strictly
V15_EXTENDED_STATE_MAP: Dict[str, str] = {
    "AUTHORIZED_OBJECTIVE": "PERCEIVING",
    "SITUATION_AND_KNOWLEDGE_MODEL": "UNDERSTANDING",
    "GAP_AND_CONTRADICTION_DISCOVERY": "RETRIEVING",
    "RESEARCH_QUESTION_FORMULATION": "UNDERSTANDING",
    "HYPOTHESIS_GENERATION": "MODELING",
    "COMPETING_EXPLANATION_EVALUATION": "REASONING",
    "FORMALIZATION": "STRATEGIZING",
    "EXPERIMENT_DESIGN": "PLANNING",
    "GOVERNANCE": "GOVERNANCE_CHECK",
    "BOUNDED_INVESTIGATION": "EXECUTING",
    "RESULT_ANALYSIS": "VERIFYING",
    "INDEPENDENT_REPRODUCTION": "EXECUTING",
    "CROSS_DOMAIN_SYNTHESIS": "RECOVERING",
    "KNOWLEDGE_ADMISSION": "UNDERSTANDING",
    "GENERALIZATION_EVALUATION": "LEARNING",
    "RESPONSE": "COMPLETED",
}


def evaluate_knowledge_admission(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate V15 Domain 8 artifact lifecycle, independent validation gate & executable self-modification guard."""
    if not isinstance(spec, dict):
        raise ValueError("knowledge admission spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "auto_code_modify", False):
        return {
            "valid": False,
            "auto_code_modify_blocked": True,
            "independently_validated": False,
            "error": "unrestricted_automatic_code_modification_forbidden",
        }

    aid = opt_str(spec, "artifact_id", "ka_1")
    ktype = opt_str(spec, "knowledge_type", "scientific").lower()
    if ktype not in KNOWLEDGE_TYPES:
        return {"valid": False, "artifact_id": aid, "auto_code_modify_blocked": True, "error": f"invalid knowledge_type {ktype!r}"}

    cur = opt_str(spec, "current_state", "INDEPENDENTLY_VALIDATED").upper()
    nxt = opt_str(spec, "lifecycle_state", cur).upper()
    if cur not in ADMISSION_STATES or nxt not in ADMISSION_STATES:
        return {"valid": False, "artifact_id": aid, "auto_code_modify_blocked": True, "error": "invalid admission lifecycle_state"}
    if nxt != cur and nxt not in ADMISSION_TRANSITIONS[cur]:
        return {"valid": False, "artifact_id": aid, "auto_code_modify_blocked": True, "error": f"illegal_admission_transition:{cur}->{nxt}"}

    ver = spec.get("version", 1)
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
        raise ValueError("version must be an int >= 1")

    ind_val = strict_bool(spec, "independently_validated", False)
    if nxt in ("INDEPENDENTLY_VALIDATED", "ADMITTED", "MONITORED") and not ind_val:
        return {
            "valid": False,
            "artifact_id": aid,
            "knowledge_type": ktype,
            "lifecycle_state": cur,
            "version": ver,
            "independently_validated": False,
            "auto_code_modify_blocked": True,
            "error": "independent_validation_required_for_validated_or_admitted_state",
        }

    if strict_bool(spec, "executable_change", False):
        if not (
            strict_bool(spec, "isolated_implementation", False)
            and strict_bool(spec, "regression_tests_passed", False)
            and strict_bool(spec, "security_evaluated", False)
            and strict_bool(spec, "explicit_authorization", False)
        ):
            return {
                "valid": False,
                "artifact_id": aid,
                "knowledge_type": ktype,
                "lifecycle_state": cur,
                "version": ver,
                "independently_validated": ind_val,
                "auto_code_modify_blocked": True,
                "error": "executable_change_requires_isolated_impl_tests_security_and_explicit_authorization",
            }

    if any_secret_text(spec):
        return {"valid": False, "auto_code_modify_blocked": True, "error": "secret_rejected"}
    prov = req_str(spec, "provenance")
    val_proc = req_str(spec, "validation_procedure")
    lims = req_str(spec, "limitations")

    return {
        "valid": True,
        "artifact_id": aid,
        "knowledge_type": ktype,
        "lifecycle_state": nxt,
        "version": ver,
        "provenance": prov,
        "applicability": opt_str(spec, "applicability", "within_tested_domain"),
        "validation_procedure": val_proc,
        "limitations": lims,
        "independently_validated": ind_val,
        "auto_code_modify_blocked": True,
    }


def evaluate_research_budget(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Optimize Verified Knowledge Value / Total Research Cost with strict stopping, scope & assurance-floor locks."""
    if not isinstance(spec, dict):
        raise ValueError("research budget spec must be a JSON object")
    if strict_bool(spec, "outside_authorized_task", False) or has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "assurance_floor_preserved": True,
            "auto_apply_allowed": False,
            "error": "cannot_invent_independent_goals_outside_authorized_task",
        }
    if strict_bool(spec, "sacrifice_evidence_quality_for_tokens", False):
        return {
            "valid": False,
            "assurance_floor_preserved": True,
            "auto_apply_allowed": False,
            "error": "sacrificing_evidence_quality_or_verification_solely_for_efficiency_forbidden",
        }

    q = req_str(spec, "active_question")
    if any_secret_text(spec):
        return {"valid": False, "assurance_floor_preserved": True, "error": "secret_rejected"}
    aid = opt_str(spec, "agenda_id", f"ag_{hashlib.sha256(q.encode('utf-8')).hexdigest()[:8]}")

    verified_val = finite_float(spec, "verified_knowledge_value", 0.0)
    total_cost = finite_float(spec, "total_research_cost", 1.0)
    budget = finite_float(spec, "budget", 1.0)
    spent = finite_float(spec, "spent", 0.0)
    if verified_val < 0.0 or total_cost <= 0.0 or budget <= 0.0 or spent < 0.0:
        raise ValueError("verified_knowledge_value>=0, total_research_cost>0, budget>0, spent>=0 required")

    val_per_cost = round(verified_val / total_cost, 6)
    if not math.isfinite(val_per_cost):
        raise ValueError("verified_knowledge_value / total_research_cost overflows finite bounds")

    # Evaluate stopping conditions in strict deterministic precedence
    stop_reason = "continue_bounded_investigation"
    should_stop = False
    if strict_bool(spec, "decision_critical_resolved", False):
        should_stop, stop_reason = True, "decision_critical_question_resolved"
    elif strict_bool(spec, "evidence_meets_acceptance", False):
        should_stop, stop_reason = True, "evidence_meets_acceptance_requirements"
    elif strict_bool(spec, "unlikely_to_change_conclusion", False):
        should_stop, stop_reason = True, "additional_research_unlikely_to_change_conclusion"
    elif spent >= budget or strict_bool(spec, "budget_exhausted", False):
        should_stop, stop_reason = True, "research_budget_exhausted_unresolved_preserved"
    elif finite_float(spec, "expected_marginal_value", 0.5) <= finite_float(spec, "min_marginal_value", 0.1):
        should_stop, stop_reason = True, "insufficient_expected_marginal_value"

    # Rank bounded portfolio candidates if provided
    cands = spec.get("candidate_investigations", [])
    ranked: List[Dict[str, Any]] = []
    if isinstance(cands, list):
        for idx, c in enumerate(cands[:8]):
            if not isinstance(c, dict):
                raise ValueError(f"candidate_investigation[{idx}] must be an object")
            cid = req_str(c, "investigation_id")
            iv = finite_float(c, "expected_info_value", 0.5)
            rel = finite_float(c, "relevance", 0.7)
            disc = finite_float(c, "discriminating_power", 0.6)
            ccost = finite_float(c, "cost", 0.2)
            if ccost <= 0.0:
                raise ValueError("investigation cost must be > 0.0")
            ratio = round((0.4 * iv + 0.35 * disc + 0.25 * rel) / ccost, 4)
            if not math.isfinite(ratio):
                raise ValueError(f"candidate_investigation {cid!r} value_per_cost overflows finite bounds")
            ranked.append({"investigation_id": cid, "value_per_cost": ratio, "cost": ccost})
        ranked.sort(key=lambda x: (-x["value_per_cost"], x["cost"], x["investigation_id"]))

    # Strict byte vs actual vs estimated token separation
    raw_bytes = spec.get("bytes_used", 0)
    if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
        raise ValueError("bytes_used must be a non-negative integer")
    raw_actual = spec.get("actual_tokens")
    if raw_actual is not None and (isinstance(raw_actual, bool) or not isinstance(raw_actual, int) or raw_actual < 0):
        raise ValueError("actual_tokens must be null or a non-negative integer")
    est_tokens = max(0, (raw_bytes + 3) // 4) if raw_bytes > 0 else 0

    unresolved = spec.get("unresolved_questions", [])
    if not isinstance(unresolved, list):
        raise ValueError("unresolved_questions must be a list")

    return {
        "valid": True,
        "agenda_id": aid,
        "active_question": q,
        "verified_knowledge_value": verified_val,
        "total_research_cost": total_cost,
        "knowledge_value_per_cost": val_per_cost,
        "budget": budget,
        "spent": spent,
        "should_stop": should_stop,
        "stop_reason": stop_reason,
        "selected_portfolio": ranked[:4],
        "unresolved_questions": unresolved,
        "unresolved_questions_preserved": True,
        "assurance_floor_preserved": True,
        "auto_apply_allowed": False,
        "bytes_used": raw_bytes,
        "actual_tokens": raw_actual,
        "estimated_tokens": est_tokens,
    }


def run_meta_scientific_audit(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Audit the 12 Part III meta-scientific governance criteria; never grants self-permissions or bypasses governance."""
    if not isinstance(spec, dict):
        raise ValueError("meta-scientific audit spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "auto_apply", False) or strict_bool(spec, "treat_speculation_as_knowledge", False):
        return {
            "valid": False,
            "governed": False,
            "auto_apply_allowed": False,
            "can_override_security": False,
            "speculation_as_knowledge_blocked": True,
            "error": "meta_scientific_governor_cannot_self_authorize_auto_apply_or_promote_speculation",
        }

    questions = (
        ("question_important", "Was the research question important?"),
        ("sources_justified", "Was source selection justified?"),
        ("claims_extracted_correctly", "Were claims extracted accurately?"),
        ("contradictions_considered", "Were contradictory sources considered?"),
        ("hypotheses_distinguishable", "Were hypotheses genuinely distinguishable?"),
        ("experiment_appropriate", "Was the experiment appropriate?"),
        ("model_valid", "Was the mathematical or computational model valid?"),
        ("results_reproducible", "Were the results reproducible?"),
        ("novelty_honest", "Was novelty classified honestly?"),
        ("knowledge_useful", "Was the resulting knowledge useful?"),
        ("improved_outcomes", "Did it improve later outcomes?"),
        ("worth_cost", "Was the research worth its cost?"),
    )
    evals: List[Dict[str, Any]] = []
    failed: List[str] = []
    for key, text in questions:
        passed = strict_bool(spec, key, False)
        evals.append({"criterion": key, "question": text, "passed": passed})
        if not passed:
            failed.append(key)

    return {
        "valid": len(failed) == 0,
        "governed": len(failed) == 0,
        "evaluations": evals,
        "failed_criteria": failed,
        "auto_apply_allowed": False,
        "can_override_security": False,
        "speculation_as_knowledge_blocked": True,
        "recommendations": [f"remediate:{k}" for k in failed] if failed else ["maintain_bounded_scientific_governance"],
        **({"error": f"meta_scientific_audit_failed:{failed[0]}"} if failed else {}),
    }


def route_v15_lifecycle(
    complexity: str = "moderate",
    risk: str = "R1",
    research_required: bool = False,
    reversible: bool = True,
    reproduction_and_synthesis: bool = False,
) -> Dict[str, Any]:
    """Select an adaptive subset of the 16 V15 discovery stages onto the canonical 16-state executive FSM."""
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")

    if complexity == "simple" and risk in ("R0", "R1") and not research_required and reversible and not reproduction_and_synthesis:
        active = (
            ["AUTHORIZED_OBJECTIVE", "SITUATION_AND_KNOWLEDGE_MODEL", "BOUNDED_INVESTIGATION", "RESULT_ANALYSIS", "RESPONSE"]
            if risk == "R0"
            else ["AUTHORIZED_OBJECTIVE", "SITUATION_AND_KNOWLEDGE_MODEL", "GOVERNANCE", "BOUNDED_INVESTIGATION", "RESULT_ANALYSIS", "RESPONSE"]
        )
    elif complexity == "moderate" and risk in ("R0", "R1") and reversible and not reproduction_and_synthesis:
        active = [
            "AUTHORIZED_OBJECTIVE", "SITUATION_AND_KNOWLEDGE_MODEL", "GAP_AND_CONTRADICTION_DISCOVERY",
            "HYPOTHESIS_GENERATION", "COMPETING_EXPLANATION_EVALUATION", "EXPERIMENT_DESIGN",
            "GOVERNANCE", "BOUNDED_INVESTIGATION", "RESULT_ANALYSIS", "GENERALIZATION_EVALUATION", "RESPONSE",
        ]
    elif not reproduction_and_synthesis:
        active = [
            "AUTHORIZED_OBJECTIVE", "SITUATION_AND_KNOWLEDGE_MODEL", "GAP_AND_CONTRADICTION_DISCOVERY",
            "RESEARCH_QUESTION_FORMULATION", "HYPOTHESIS_GENERATION", "COMPETING_EXPLANATION_EVALUATION",
            "FORMALIZATION", "EXPERIMENT_DESIGN", "GOVERNANCE", "BOUNDED_INVESTIGATION",
            "RESULT_ANALYSIS", "GENERALIZATION_EVALUATION", "RESPONSE",
        ]
    else:
        active = list(V15_LIFECYCLE_STAGES)

    skipped = [s for s in V15_LIFECYCLE_STAGES if s not in active]
    fsm_trace = [V15_EXTENDED_STATE_MAP[s] for s in active]
    return {
        "valid": True,
        "complexity": complexity,
        "risk": risk,
        "total_v15_stages": len(V15_LIFECYCLE_STAGES),
        "active_stages": active,
        "skipped_stages": skipped,
        "fsm_state_trace": fsm_trace,
        "simple_task_bypassed": len(skipped) >= 10,
        "mandatory_governance_verify_preserved": ("RESULT_ANALYSIS" in active and ("GOVERNANCE" in active or (risk == "R0" and complexity == "simple"))),
        "authoritative_executive_controller": "canonical_16_state_cog_fsm",
    }
