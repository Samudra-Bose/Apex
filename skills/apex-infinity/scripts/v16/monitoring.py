"""V16 Part VIII & X: Continuous Decision Monitoring, Drift Detection & Quality Attribution."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from efficiency import finite_float
from v11._common import any_secret_text, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag


def evaluate_decision_monitoring(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compare original predictions against observed outcomes, detect material drift & block oscillation."""
    if not isinstance(spec, dict):
        raise ValueError("decision-monitor spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-monitor input")

    decision_id = req_str(spec, "decision_id")
    if strict_bool(spec, "overwrite_original_prediction", False):
        return {
            "valid": False,
            "decision_id": decision_id,
            "original_prediction_preserved": True,
            "error": "cannot_rewrite_historical_prediction",
            "schema_version": "7.0",
        }

    exp_eff = finite_float(spec, "expected_effect", 0.0)
    obs_eff = finite_float(spec, "observed_effect", exp_eff)
    exp_cost = finite_float(spec, "expected_cost", 0.0)
    obs_cost = finite_float(spec, "actual_cost", exp_cost)
    threshold = finite_float(spec, "materiality_threshold", 0.15)
    if threshold < 0.0 or exp_cost < 0.0 or obs_cost < 0.0:
        raise ValueError("costs and materiality_threshold must be non-negative")

    try:
        eff_delta = round(abs(obs_eff - exp_eff), 6)
        cost_delta = round(abs(obs_cost - exp_cost), 6)
    except OverflowError as exc:
        raise ValueError("monitoring delta overflows finite float") from exc
    if not (math.isfinite(eff_delta) and math.isfinite(cost_delta)):
        raise ValueError("monitoring delta must be finite")

    triggers: List[str] = []
    if strict_bool(spec, "assumption_invalidated", False):
        triggers.append("assumption_invalidated")
    if strict_bool(spec, "evidence_stale", False):
        triggers.append("evidence_stale")
    if strict_bool(spec, "constraint_changed", False):
        triggers.append("constraint_changed")
    if strict_bool(spec, "dominated_by_alternative", False):
        triggers.append("dominated_by_alternative")
    if eff_delta >= threshold:
        triggers.append("outcome_divergence")
    if (exp_cost == 0.0 and obs_cost > threshold) or (exp_cost > 0.0 and (obs_cost - exp_cost) / max(exp_cost, 1e-9) >= threshold):
        triggers.append("cost_overrun")

    reconsider_count = strict_int(spec, "reconsider_count", 0, min_val=0)
    max_reconsider = strict_int(spec, "max_reconsiderations", 3, min_val=1)
    cooldown_remaining = strict_int(spec, "cooldown_steps_remaining", 0, min_val=0)

    drift_detected = len(triggers) > 0
    oscillation_blocked = drift_detected and (cooldown_remaining > 0 or reconsider_count >= max_reconsider)
    reconsider = drift_detected and not oscillation_blocked

    return {
        "valid": True,
        "decision_id": decision_id,
        "original_prediction_preserved": True,
        "expected_effect": exp_eff,
        "observed_effect": obs_eff,
        "effect_delta": eff_delta,
        "expected_cost": exp_cost,
        "actual_cost": obs_cost,
        "cost_delta": cost_delta,
        "drift_detected": drift_detected,
        "material_triggers": triggers,
        "reconsideration_triggered": reconsider,
        "oscillation_blocked": oscillation_blocked,
        "cooldown_active": cooldown_remaining > 0,
        "selective_replan_only": True,
        "schema_version": "7.0",
    }


def evaluate_decision_quality(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Separate decision quality at selection time from execution quality, outcome quality, and external luck."""
    if not isinstance(spec, dict):
        raise ValueError("decision-quality spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "update_policy_from_outcome_only", False):
        raise ValueError("authority escalation or outcome-only policy update is forbidden")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-quality input")

    decision_id = req_str(spec, "decision_id")
    components: Dict[str, float] = {}
    for key in (
        "objective_alignment",
        "constraint_satisfaction",
        "evidence_quality",
        "alternative_coverage",
        "risk_reversibility_rigor",
    ):
        if key not in spec:
            raise ValueError(f"missing required float field {key!r}")
        v = finite_float(spec, key, 0.0)
        if not (0.0 <= v <= 1.0):
            raise ValueError(f"{key} must be in [0.0, 1.0]")
        components[key] = v

    if "execution_quality" not in spec or "outcome_quality" not in spec:
        raise ValueError("execution_quality and outcome_quality are required")
    exec_q = finite_float(spec, "execution_quality", 0.0)
    out_q = finite_float(spec, "outcome_quality", 0.0)
    if not (0.0 <= exec_q <= 1.0) or not (0.0 <= out_q <= 1.0):
        raise ValueError("execution_quality and outcome_quality must be in [0.0, 1.0]")

    sel_q = round(sum(components.values()) / len(components), 4)
    luck_gap = round(out_q - 0.5 * (sel_q + exec_q), 4)
    if sel_q >= 0.7 and exec_q < 0.4 and out_q < 0.4:
        attribution = "sound_decision_execution_failure"
    elif sel_q >= 0.7 and out_q < 0.4:
        attribution = "sound_decision_unlucky_outcome"
    elif sel_q < 0.5 and out_q >= 0.7:
        attribution = "weak_decision_lucky_outcome"
    elif sel_q >= 0.7 and out_q >= 0.7:
        attribution = "sound_decision_verified_outcome"
    else:
        attribution = "matched_weak_outcome"

    sample_count = strict_int(spec, "calibration_sample_count", 0, min_val=0)
    reliable_cal = sample_count >= 20
    if strict_bool(spec, "claim_reliable_calibration", False) and not reliable_cal:
        raise ValueError("cannot claim reliable calibration from small synthetic sample (need >= 20)")

    return {
        "valid": True,
        "decision_id": decision_id,
        "decision_quality_at_selection": sel_q,
        "execution_quality": round(exec_q, 4),
        "outcome_quality": round(out_q, 4),
        "luck_gap": luck_gap,
        "luck_separated": True,
        "attribution_class": attribution,
        "policy_update_from_outcome_alone_blocked": True,
        "counterfactual_inferred": bool(opt_str(spec, "counterfactual_note")),
        "counterfactual_note": opt_str(spec, "counterfactual_note") or None,
        "calibration_sample_count": sample_count,
        "calibration_reliable": reliable_cal,
        "schema_version": "7.0",
    }
