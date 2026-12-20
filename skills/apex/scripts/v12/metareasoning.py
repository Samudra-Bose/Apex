"""V12 Phase 7: Rational Metareasoning, Value-of-Computation & Anytime Control."""

from __future__ import annotations

from typing import Any, Dict

from v11._common import finite_float, opt_str, req_str, strict_bool

VALID_RISKS = ("R0", "R1", "R2", "R3")


def run_metareasoning(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate marginal Value-of-Computation, maintain anytime state, and handle safe interrupts."""
    if not isinstance(spec, dict):
        raise ValueError("metareasoning spec must be a JSON object")
    action = opt_str(spec, "action", "voc").lower()
    op_name = opt_str(spec, "operation", "additional_reasoning")
    risk = req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk: {risk!r}")

    if action == "voc":
        eq_imp = finite_float(spec, "expected_quality_improvement", 0.0)
        er_red = finite_float(spec, "expected_risk_reduction", 0.0)
        cost = finite_float(spec, "additional_resource_cost", 0.1)
        if cost < 0.0:
            raise ValueError("additional_resource_cost must be >= 0")
        mandatory = strict_bool(spec, "mandatory_for_assurance", risk in ("R2", "R3") and "verify" in op_name.lower())
        decision_changes = strict_bool(spec, "could_change_decision", True)
        net_voc = round(eq_imp + er_red - cost, 4)
        should_compute = mandatory or (net_voc > 0.0 and decision_changes)
        return {
            "valid": True,
            "action": "voc",
            "operation": op_name,
            "risk": risk,
            "expected_quality_gain": round(eq_imp, 4),
            "expected_risk_reduction": round(er_red, 4),
            "additional_cost": round(cost, 4),
            "net_voc": net_voc,
            "mandatory_for_assurance": mandatory,
            "should_compute": should_compute,
            "decision": "COMPUTE" if should_compute else "SKIP_LOW_VALUE_COMPUTATION",
            "mandatory_governance_preserved": True,
        }

    if action == "anytime":
        best_ver = spec.get("best_verified_candidate")
        best_unver = spec.get("best_unverified_candidate")
        rem_budget = finite_float(spec, "remaining_budget", 0.0)
        if rem_budget < 0.0:
            raise ValueError("remaining_budget must be >= 0")
        uncertainty = finite_float(spec, "unresolved_uncertainty", 0.3)
        if not (0.0 <= uncertainty <= 1.0):
            raise ValueError("unresolved_uncertainty must be in [0, 1]")
        next_op = opt_str(spec, "next_valuable_computation", "verify_best_unverified")

        has_verified = isinstance(best_ver, dict) and bool(best_ver)
        has_unverified = isinstance(best_unver, dict) and bool(best_unver)
        budget_ended = rem_budget == 0.0 or strict_bool(spec, "budget_exhausted", False)

        if not has_verified and not has_unverified:
            return {
                "valid": False,
                "action": "anytime",
                "operation": op_name,
                "expected_quality_gain": 0.0,
                "expected_risk_reduction": 0.0,
                "additional_cost": 0.0,
                "net_voc": 0.0,
                "should_compute": False,
                "error": "no_anytime_candidate_available",
                "qualified_incomplete": True,
            }

        qualified_incomplete = budget_ended and (not has_verified or uncertainty > 0.25)
        returned = best_ver if has_verified else best_unver
        return {
            "valid": True,
            "action": "anytime",
            "operation": op_name,
            "best_verified_candidate": best_ver,
            "best_unverified_candidate": best_unver,
            "returned_candidate": returned,
            "returned_status": "VERIFIED_PARTIAL_OR_COMPLETE" if has_verified else "UNVERIFIED_ANYTIME_BEST_EFFORT",
            "qualified_incomplete": qualified_incomplete,
            "never_pretends_complete": True,
            "remaining_budget": round(rem_budget, 4),
            "unresolved_uncertainty": round(uncertainty, 4),
            "next_valuable_computation": None if budget_ended else next_op,
            "expected_quality_gain": 0.0,
            "expected_risk_reduction": 0.0,
            "additional_cost": 0.0,
            "net_voc": 0.0,
            "should_compute": not budget_ended,
            "mandatory_governance_preserved": True,
        }

    if action == "interrupt_check":
        budget_end = strict_bool(spec, "budget_reached", False)
        marginal_voc = finite_float(spec, "marginal_voc", 0.05)
        sufficient_ver = strict_bool(spec, "sufficient_verified", False)
        high_risk_int = strict_bool(spec, "higher_priority_risk", False)
        is_mandatory = strict_bool(spec, "is_mandatory_governance_or_verify", False)

        reason = ""
        if high_risk_int:
            reason = "higher_priority_risk_intervention"
        elif budget_end:
            reason = "resource_budget_reached"
        elif sufficient_ver:
            reason = "sufficient_verified_solution"
        elif marginal_voc <= 0.0:
            reason = "negligible_marginal_voc"

        should_suspend = bool(reason) and not is_mandatory
        return {
            "valid": True,
            "action": "interrupt_check",
            "operation": op_name,
            "expected_quality_gain": max(0.0, round(marginal_voc, 4)),
            "expected_risk_reduction": 0.0,
            "additional_cost": 0.0,
            "net_voc": round(marginal_voc, 4),
            "should_compute": not should_suspend,
            "suspend_optional_reasoning": should_suspend,
            "interrupt_reason": "blocked_mandatory_governance_preserved" if (bool(reason) and is_mandatory) else (reason or "continue_computing"),
            "mandatory_governance_preserved": True,
        }

    return {"valid": False, "error": f"unsupported metareasoning action: {action!r}"}
