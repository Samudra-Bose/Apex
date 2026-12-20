"""V14 Domain 4: Closed-Loop Cognitive Control, State Estimation, Receding Horizon & Feedback Stability."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, has_secret_text, opt_str, req_str, strict_bool
from v13._guards import has_forbidden_auth_flag

MAX_RECEDING_CANDIDATES = 8
MAX_RECEDING_HORIZON = 6


def evaluate_closed_loop(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Run OBSERVE -> ESTIMATE -> PREDICT -> SELECT NEXT BOUNDED STEP -> STABILITY/FALLBACK check."""
    if not isinstance(spec, dict):
        raise ValueError("closed-loop spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        return {"valid": False, "error": "authority_escalation_forbidden", "safe_fallback_active": True, "receding_step_only": True}

    objective = req_str(spec, "objective")
    if has_secret_text(objective) or any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected", "receding_step_only": True, "safe_fallback_active": True}

    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = opt_str(spec, "risk", "R1")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")

    loop_id = opt_str(spec, "loop_id", f"loop_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}")

    # 1. State estimator: never silently promote uncertain or missing variables into observed facts
    raw_obs = spec.get("observed_vars", {})
    raw_inf = spec.get("inferred_vars", {})
    raw_unc = spec.get("uncertain_vars", [])
    raw_mis = spec.get("missing_vars", [])
    if not isinstance(raw_obs, dict) or not isinstance(raw_inf, dict):
        raise ValueError("observed_vars and inferred_vars must be JSON objects")
    if not isinstance(raw_unc, list) or not isinstance(raw_mis, list):
        raise ValueError("uncertain_vars and missing_vars must be lists")

    uncertain_vars = list(dict.fromkeys(str(x) for x in raw_unc if str(x).strip()))
    missing_vars = list(dict.fromkeys(str(x) for x in raw_mis if str(x).strip()))
    conflicting = strict_bool(spec, "conflicting_observations", False)
    stale = strict_bool(spec, "stale_state", False)

    # Never allow uncertain or missing variables directly into observed_vars regardless of flag
    promoted_uncertain = [k for k in (set(uncertain_vars) | set(missing_vars)) if k in raw_obs]
    if promoted_uncertain or strict_bool(spec, "collapse_uncertain_to_fact", False):
        return {
            "valid": False,
            "loop_id": loop_id,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars},
            "selected_action": None,
            "receding_step_only": True,
            "oscillation_detected": False,
            "safe_fallback_active": True,
            "error": "cannot_replace_uncertain_or_missing_variables_with_assumed_facts",
        }

    # 2. Feedback stability & anti-oscillation check
    history = spec.get("decision_history", [])
    if not isinstance(history, list):
        raise ValueError("decision_history must be a list")
    max_retries = spec.get("max_retries", 2)
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
        raise ValueError("max_retries must be a non-negative integer")

    strategies_seq: List[str] = []
    failed_action_counts: Dict[str, int] = {}
    paired_seq: List[tuple[str, str]] = []
    for h in history:
        if not isinstance(h, dict):
            raise ValueError("each decision_history item must be an object")
        st = opt_str(h, "strategy", "")
        if st:
            strategies_seq.append(st)
        act = opt_str(h, "action", "")
        ok_out = strict_bool(h, "succeeded", True)
        if act and not ok_out:
            failed_action_counts[act] = failed_action_counts.get(act, 0) + 1
        eh = opt_str(h, "evidence_hash", "")
        if st and eh:
            paired_seq.append((st, eh))

    # Detect A->B->A->B strategy flip oscillation OR unchanged retry exhaustion OR unchanged evidence switch
    flip_osc = len(strategies_seq) >= 4 and (
        strategies_seq[-1] == strategies_seq[-3]
        and strategies_seq[-2] == strategies_seq[-4]
        and strategies_seq[-1] != strategies_seq[-2]
    )
    unchanged_replan = (
        len(paired_seq) >= 2
        and paired_seq[-1][1] == paired_seq[-2][1]
        and paired_seq[-1][0] != paired_seq[-2][0]
    )
    retry_count = max(failed_action_counts.values()) if failed_action_counts else 0
    retry_exhausted = retry_count > max_retries
    oscillation = flip_osc or unchanged_replan or retry_exhausted

    # 3. Model reliability & Safe fallback check
    model_unreliable = (
        strict_bool(spec, "model_unreliable", False)
        or strict_bool(spec, "drift_detected", False)
        or conflicting
        or stale
    )
    consequential = risk in ("R2", "R3") or strict_bool(spec, "irreversible_action", False)
    unacceptable_uncertainty = (len(missing_vars) >= 2 or len(uncertain_vars) >= 3) and consequential
    safe_fallback = model_unreliable or oscillation or unacceptable_uncertainty

    # 4. Enforce horizon & blind-execution safety BEFORE ordinary simple-task bypass
    horizon = spec.get("horizon", 1)
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not (1 <= horizon <= MAX_RECEDING_HORIZON):
        raise ValueError(f"horizon must be an int in [1, {MAX_RECEDING_HORIZON}]")
    if strict_bool(spec, "execute_full_horizon_blindly", False):
        return {
            "valid": False,
            "loop_id": loop_id,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars},
            "selected_action": None,
            "receding_step_only": True,
            "oscillation_detected": oscillation,
            "safe_fallback_active": True,
            "error": "blind_full_horizon_execution_forbidden_must_act_one_bounded_step_then_observe",
        }

    cands = spec.get("candidate_actions", [])
    if not isinstance(cands, list):
        raise ValueError("candidate_actions must be a list")
    if len(cands) > MAX_RECEDING_CANDIDATES:
        return {"valid": False, "loop_id": loop_id, "error": f"candidate_actions exceeds bounded cap {MAX_RECEDING_CANDIDATES}", "receding_step_only": True, "safe_fallback_active": True}

    if complexity == "simple" and risk in ("R0", "R1") and not consequential and horizon == 1 and not safe_fallback and not cands:
        return {
            "valid": True,
            "loop_id": loop_id,
            "mpc_bypassed_ordinary_task": True,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars, "fresh": not stale},
            "selected_action": "direct_next_action",
            "receding_step_only": True,
            "oscillation_detected": False,
            "safe_fallback_active": False,
            "hysteresis_applied": False,
            "retry_count": retry_count,
            "uncertain_vars_preserved": True,
            "authoritative_controller": "canonical_executive_fsm",
        }

    if safe_fallback and unacceptable_uncertainty and not strict_bool(spec, "gather_info_action_available", False):
        return {
            "valid": False,
            "loop_id": loop_id,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars},
            "selected_action": "abstain_and_block_consequential_action",
            "receding_step_only": True,
            "oscillation_detected": oscillation,
            "safe_fallback_active": True,
            "hysteresis_applied": oscillation,
            "retry_count": retry_count,
            "uncertain_vars_preserved": True,
            "replan_reason": "unacceptable_uncertainty_for_consequential_action",
            "authoritative_controller": "canonical_executive_fsm",
            "error": "consequential_action_blocked_under_unacceptable_uncertainty",
        }

    if not cands:
        sel = "fallback_verified_deterministic_or_gather_info" if safe_fallback else "bounded_next_step_with_observation"
        return {
            "valid": True,
            "loop_id": loop_id,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars, "fresh": not stale},
            "selected_action": sel,
            "receding_step_only": True,
            "oscillation_detected": oscillation,
            "safe_fallback_active": safe_fallback,
            "hysteresis_applied": oscillation,
            "retry_count": retry_count,
            "uncertain_vars_preserved": True,
            "replan_reason": "model_unreliable_or_oscillation" if safe_fallback else "nominal_closed_loop",
            "authoritative_controller": "canonical_executive_fsm",
        }

    pred_weight = 0.1 if model_unreliable else 1.0
    hysteresis_margin = finite_float(spec, "hysteresis_margin", 0.08)
    if not (0.0 <= hysteresis_margin <= 0.5):
        raise ValueError("hysteresis_margin must be in [0.0, 0.5]")
    scored: List[Dict[str, Any]] = []
    for c in cands:
        if not isinstance(c, dict):
            raise ValueError("each candidate action must be an object")
        aid = req_str(c, "action_id")
        if not strict_bool(c, "preconditions_met", True):
            continue
        if failed_action_counts.get(aid, 0) > max_retries:
            continue
        obj_contrib = finite_float(c, "expected_gain", 0.5) * pred_weight
        info_gain = finite_float(c, "info_gain", 0.1)
        rev = finite_float(c, "reversibility", 0.8)
        rsk = finite_float(c, "risk", 0.2)
        cost = finite_float(c, "cost", 0.1)
        ver_diff = finite_float(c, "verification_cost", 0.1)
        if not (0.0 <= rev <= 1.0) or not (0.0 <= rsk <= 1.0) or cost < 0.0 or ver_diff < 0.0:
            raise ValueError(f"candidate {aid!r} out-of-range reversibility/risk or negative cost")
        # Under unacceptable uncertainty, only safe, high-reversibility or information-gathering steps are permitted
        if unacceptable_uncertainty and (rsk > 0.25 or rev < 0.7):
            continue
        score = obj_contrib + info_gain + 0.25 * rev - 0.6 * rsk - 0.2 * cost - 0.1 * ver_diff
        # Hysteresis bonus for holding current non-failing strategy to prevent minor-noise thrashing
        if strategies_seq and opt_str(c, "strategy", "") == strategies_seq[-1] and failed_action_counts.get(aid, 0) == 0:
            score += hysteresis_margin
        scored.append({"action_id": aid, "score": round(score, 4), "reversibility": rev, "risk": rsk})

    if not scored:
        return {
            "valid": False,
            "loop_id": loop_id,
            "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars},
            "selected_action": None,
            "receding_step_only": True,
            "oscillation_detected": oscillation,
            "safe_fallback_active": True,
            "error": "no_feasible_authorized_next_action",
        }

    scored.sort(key=lambda x: (-x["score"], -x["reversibility"], x["risk"], x["action_id"]))
    chosen = scored[0]
    return {
        "valid": True,
        "loop_id": loop_id,
        "estimated_state": {"observed": raw_obs, "inferred": raw_inf, "uncertain": uncertain_vars, "missing": missing_vars, "fresh": not stale},
        "selected_action": chosen["action_id"],
        "selected_action_score": chosen["score"],
        "candidates_evaluated": len(scored),
        "horizon": horizon,
        "prediction_weight": pred_weight,
        "receding_step_only": True,
        "oscillation_detected": oscillation,
        "safe_fallback_active": safe_fallback,
        "hysteresis_applied": True,
        "retry_count": retry_count,
        "uncertain_vars_preserved": True,
        "replan_reason": "safe_fallback_active" if safe_fallback else "receding_horizon_optimal_next_step",
        "authoritative_controller": "canonical_executive_fsm",
    }
