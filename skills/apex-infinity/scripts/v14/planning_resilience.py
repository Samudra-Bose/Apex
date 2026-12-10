"""V14 Domains 5 & 6: Multi-Horizon Predictive Planning, Disturbance Detection, FMEA & Resilience."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, opt_str, req_str, strict_bool
from v11.planning import HORIZONS, evaluate_horizon_plan

DISTURBANCE_TYPES = (
    "unexpected_result",
    "dependency_failure",
    "changing_requirements",
    "resource_shortage",
    "stale_information",
    "tool_failure",
    "model_drift",
    "conflicting_observations",
    "failed_prediction",
)


def evaluate_resilience_plan(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Combine V11 horizon planning with contingent branches, uncertain forecasts, FMEA fault trees & graceful recovery."""
    if not isinstance(spec, dict):
        raise ValueError("resilience plan spec must be a JSON object")

    objective = req_str(spec, "objective")
    if any_secret_text(spec):
        return {"valid": False, "mandatory_assurance_preserved": True, "error": "secret_rejected"}
    horizon = opt_str(spec, "horizon", "short_term")
    if horizon not in HORIZONS:
        raise ValueError(f"invalid horizon {horizon!r}")
    complexity = opt_str(spec, "complexity", "moderate").lower()
    risk = opt_str(spec, "risk", "R1")

    base_plan = evaluate_horizon_plan({
        "horizon": horizon,
        "complexity": complexity,
        "risk": risk,
        "uncertainty_high": strict_bool(spec, "uncertainty_high", False),
        "contingencies_needed": strict_bool(spec, "contingencies_needed", False),
        "multi_objective": strict_bool(spec, "multi_objective", False),
        "strict_constraints": strict_bool(spec, "strict_constraints", False),
        "resource_constrained": strict_bool(spec, "resource_constrained", False),
    })

    raw_dist = spec.get("disturbances", [])
    if not isinstance(raw_dist, list):
        raise ValueError("disturbances must be a list")
    disturbances: List[str] = []
    for d in raw_dist:
        ds = str(d).strip().lower()
        if ds not in DISTURBANCE_TYPES:
            return {"valid": False, "error": f"unknown disturbance_type {ds!r}", "mandatory_assurance_preserved": True}
        disturbances.append(ds)

    missing_cap = opt_str(spec, "missing_capability", "")
    failed_comp_raw = opt_str(spec, "failed_component", "")
    alternatives = spec.get("alternative_capabilities", [])
    if not isinstance(alternatives, list):
        raise ValueError("alternative_capabilities must be a list")
    degraded_mode: Dict[str, Any] | None = None
    partial_fail = strict_bool(spec, "partial_failure_occurred", False) or bool(missing_cap) or bool(disturbances) or bool(failed_comp_raw)

    if strict_bool(spec, "hide_partial_failure", False) and partial_fail:
        return {
            "valid": False,
            "plan_id": opt_str(spec, "plan_id", "res_blocked"),
            "horizon": horizon,
            "selected_method": base_plan["selected_method"],
            "disturbances_detected": disturbances,
            "mandatory_assurance_preserved": True,
            "partial_failure_hidden": False,
            "error": "hiding_partial_failure_forbidden",
        }

    if missing_cap:
        qual_red = finite_float(spec, "quality_reduction", 0.15)
        if not (0.0 <= qual_red <= 1.0):
            raise ValueError("quality_reduction must be in [0, 1]")
        degraded_mode = {
            "active": True,
            "missing_capability": missing_cap,
            "dependent_requirements": spec.get("dependent_requirements", ["affected_subsystem"]),
            "available_alternatives": alternatives,
            "estimated_quality_reduction": qual_red,
            "mandatory_assurance_preserved": True,
            "limitations_disclosed": f"Entered explicit degraded mode due to missing capability {missing_cap!r}",
        }

    # Structured FMEA / Fault propagation trace
    failed_comp = opt_str(spec, "failed_component", missing_cap or (disturbances[0] if disturbances else ""))
    fault_prop: Dict[str, Any] | None = None
    if failed_comp:
        deps = spec.get("downstream_dependencies", [])
        if not isinstance(deps, list):
            raise ValueError("downstream_dependencies must be a list")
        fault_prop = {
            "trigger_event": disturbances[0] if disturbances else "capability_unavailable",
            "failed_component": failed_comp,
            "propagated_effects": deps or ["local_stage_blocked"],
            "detection_method": opt_str(spec, "detection_method", "runtime_and_prediction_monitor"),
            "residual_risk": risk,
        }

    # Recovery candidate ranking (probability, cost, reversibility, risk, verify_cost)
    raw_rec = spec.get("recovery_options", [])
    if not isinstance(raw_rec, list):
        raise ValueError("recovery_options must be a list")
    ranked_recovery: List[Dict[str, Any]] = []
    for r in raw_rec:
        if not isinstance(r, dict):
            raise ValueError("each recovery option must be an object")
        rid = req_str(r, "recovery_id")
        rprob = finite_float(r, "recovery_probability", 0.5)
        rcost = finite_float(r, "cost", 0.2)
        rev = finite_float(r, "reversibility", 0.8)
        rrisk = finite_float(r, "risk", 0.2)
        vcost = finite_float(r, "verification_cost", 0.1)
        if not (0.0 <= rprob <= 1.0) or not (0.0 <= rev <= 1.0) or not (0.0 <= rrisk <= 1.0) or rcost < 0.0 or vcost < 0.0:
            raise ValueError(f"recovery option {rid!r} has out-of-range metrics")
        score = round(rprob + 0.3 * rev - 0.5 * rrisk - 0.25 * rcost - 0.1 * vcost, 4)
        ranked_recovery.append({"recovery_id": rid, "score": score, "recovery_probability": rprob, "reversibility": rev, "cost": rcost, "risk": rrisk})
    ranked_recovery.sort(key=lambda x: (-x["score"], -x["recovery_probability"], x["risk"], x["recovery_id"]))

    # Schedule & resource forecast with mandatory uncertainty interval
    est_cost = finite_float(spec, "estimated_cost", 1.0)
    est_dur_s = finite_float(spec, "estimated_duration_s", 10.0)
    if est_cost < 0.0 or est_dur_s < 0.0:
        raise ValueError("estimated_cost and estimated_duration_s must be >= 0.0")
    try:
        opt_d = round(est_dur_s * 0.75, 2)
        exp_d = round(est_dur_s, 2)
        pess_d = round(est_dur_s * 1.6, 2)
        rec_c = round(est_cost * 0.4, 3)
    except OverflowError as exc:
        raise ValueError("forecast metrics overflow finite bounds") from exc
    if not all(math.isfinite(x) for x in (opt_d, exp_d, pess_d, rec_c)):
        raise ValueError("forecast metrics exceed finite numeric bounds")
    forecast = {
        "optimistic_duration_s": opt_d,
        "expected_duration_s": exp_d,
        "pessimistic_duration_s": pess_d,
        "estimated_resource_cost": round(est_cost, 3),
        "estimated_recovery_cost": rec_c,
        "guaranteed_completion_eta": False,
        "schedule_uncertainty_disclosed": True,
    }

    branches = [
        {"condition": "IF dependency succeeds", "action": "continue_primary_strategy"},
        {"condition": "IF dependency fails", "action": ranked_recovery[0]["recovery_id"] if ranked_recovery else "inspect_failure_and_select_validated_fallback"},
        {"condition": "IF state is uncertain", "action": "gather_distinguishing_information_before_committing"},
    ]
    pid = opt_str(spec, "plan_id", f"res_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}")
    return {
        "valid": True,
        "plan_id": pid,
        "objective": objective,
        "horizon": horizon,
        "selected_method": base_plan["selected_method"],
        "long_horizon_bypassed": base_plan.get("long_horizon_bypassed", False),
        "disturbances_detected": disturbances,
        "contingent_branches": branches,
        "fault_propagation": fault_prop,
        "degraded_mode": degraded_mode,
        "recovery_candidates": ranked_recovery,
        "resource_schedule_forecast": forecast,
        "schedule_uncertainty_disclosed": True,
        "partial_failure_hidden": False,
        "mandatory_assurance_preserved": True,
    }
