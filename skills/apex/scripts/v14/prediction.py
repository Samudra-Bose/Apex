"""V14 Domain 2 & Part III: Predictive Model Registry, Prediction Engine, Error Comparison & Drift."""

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
from v13._guards import has_forbidden_auth_flag

MODEL_TYPES = (
    "deterministic_transition",
    "statistical_forecast",
    "probabilistic",
    "causal",
    "resource_consumption",
    "dependency_failure",
    "planning_outcome",
    "task_completion",
)

MODEL_LIFECYCLE_STATES = (
    "PROPOSED",
    "VALIDATED",
    "ACTIVE",
    "MONITORED",
    "DEGRADED",
    "RECALIBRATION",
    "RETIRED",
)

VALID_MODEL_TRANSITIONS = {
    "PROPOSED": {"VALIDATED", "RETIRED"},
    "VALIDATED": {"ACTIVE", "RECALIBRATION", "RETIRED"},
    "ACTIVE": {"MONITORED", "DEGRADED", "RETIRED"},
    "MONITORED": {"ACTIVE", "DEGRADED", "RETIRED"},
    "DEGRADED": {"RECALIBRATION", "RETIRED"},
    "RECALIBRATION": {"VALIDATED", "ACTIVE", "RETIRED"},
    "RETIRED": set(),
}


def run_prediction_engine(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Register, predict, compare against actual outcomes, select by baseline simplicity, or detect drift."""
    if not isinstance(spec, dict):
        raise ValueError("prediction engine spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "self_promote", False) or strict_bool(spec, "modify_protected_files", False):
        return {
            "valid": False,
            "predictions_not_observations": True,
            "is_observation": False,
            "error": "model_isolation_violation_forbidden",
        }

    if any_secret_text(spec):
        return {"valid": False, "predictions_not_observations": True, "is_observation": False, "error": "secret_rejected"}
    action = opt_str(spec, "action", "predict").lower()

    if action == "register":
        mid = req_str(spec, "model_id")
        mtype = req_str(spec, "model_type").lower()
        if mtype not in MODEL_TYPES:
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": f"invalid model_type {mtype!r}"}
        domain = req_str(spec, "domain")
        ver = spec.get("version", 1)
        if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
            raise ValueError("version must be an int >= 1")
        horizon = spec.get("horizon", 1)
        if isinstance(horizon, bool) or not isinstance(horizon, int) or not (1 <= horizon <= 12):
            raise ValueError("horizon must be an int in [1, 12]")
        cur_state = opt_str(spec, "lifecycle_state", "PROPOSED").upper()
        req_state = opt_str(spec, "target_lifecycle_state", cur_state).upper()
        if cur_state not in MODEL_LIFECYCLE_STATES or req_state not in MODEL_LIFECYCLE_STATES:
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": "invalid lifecycle_state"}
        is_initial_reg = strict_bool(spec, "initial_registration", False)
        if is_initial_reg and cur_state != "PROPOSED":
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": "initial_registration_must_start_in_PROPOSED"}
        if (cur_state == "PROPOSED" or is_initial_reg) and req_state == "ACTIVE":
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": "cannot_promote_proposed_directly_to_active_requires_validation_and_held_out_baseline"}
        if req_state != cur_state and req_state not in VALID_MODEL_TRANSITIONS[cur_state]:
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": f"illegal_model_transition:{cur_state}->{req_state}"}
        if req_state in ("ACTIVE", "VALIDATED"):
            if not (strict_bool(spec, "has_validation_data", False) and strict_bool(spec, "held_out_compared", False) and strict_bool(spec, "baseline_compared", False)):
                return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": "promotion_requires_validation_data_held_out_and_baseline_comparison"}

        assumptions = spec.get("assumptions", [])
        lims = spec.get("limitations", [])
        if not isinstance(assumptions, list) or not isinstance(lims, list) or not lims:
            return {"valid": False, "model_id": mid, "predictions_not_observations": True, "error": "explicit non-empty limitations required"}
        return {
            "valid": True,
            "model_id": mid,
            "model_type": mtype,
            "domain": domain,
            "version": ver,
            "lifecycle_state": req_state,
            "horizon": horizon,
            "input_contract": spec.get("input_contract", ["state", "action"]),
            "output_contract": spec.get("output_contract", ["expected_state", "uncertainty"]),
            "assumptions": assumptions,
            "limitations": lims,
            "baseline_compared": strict_bool(spec, "baseline_compared", False),
            "simpler_baseline_preferred": False,
            "predictions_not_observations": True,
            "is_observation": False,
        }

    if action == "predict":
        mid = req_str(spec, "model_id")
        mver = spec.get("model_version", 1)
        if isinstance(mver, bool) or not isinstance(mver, int) or mver < 1:
            raise ValueError("model_version must be an int >= 1")
        if strict_bool(spec, "treat_as_observation", False):
            return {"valid": False, "predictions_not_observations": True, "is_observation": False, "error": "prediction_cannot_be_treated_as_observation"}
        horizon = spec.get("horizon", 1)
        if isinstance(horizon, bool) or not isinstance(horizon, int) or not (1 <= horizon <= 12):
            raise ValueError("horizon must be an int in [1, 12]")
        init_state = spec.get("initial_state", {})
        if not isinstance(init_state, dict):
            raise ValueError("initial_state must be a JSON object")
        action_name = req_str(spec, "proposed_action")
        mtype = opt_str(spec, "model_type", "deterministic_transition").lower()
        if mtype not in MODEL_TYPES:
            return {"valid": False, "error": f"invalid model_type {mtype!r}", "is_observation": False}

        # Apply deterministic/bounded transition deltas rather than inventing arbitrary probabilities
        deltas = spec.get("transition_deltas", {})
        if not isinstance(deltas, dict):
            raise ValueError("transition_deltas must be a JSON object")
        expected_state = dict(init_state)
        for k, dv in deltas.items():
            if isinstance(dv, bool) or not isinstance(dv, (int, float)):
                expected_state[k] = dv
            else:
                try:
                    f_dv = float(dv)
                except OverflowError as exc:
                    raise ValueError(f"transition_deltas[{k!r}] overflows finite float") from exc
                if not math.isfinite(f_dv):
                    raise ValueError(f"transition_deltas[{k!r}] must be finite")
                cur_v = init_state.get(k, 0.0)
                if isinstance(cur_v, (int, float)) and not isinstance(cur_v, bool):
                    try:
                        nv = float(cur_v) + f_dv * horizon
                    except OverflowError as exc:
                        raise ValueError("predicted state overflowed finite bounds") from exc
                    if not math.isfinite(nv):
                        raise ValueError("predicted state non-finite")
                    expected_state[k] = round(nv, 6)
                else:
                    expected_state[k] = dv

        force_prob = spec.get("probability")
        if force_prob is not None:
            if mtype != "probabilistic" and not strict_bool(spec, "probability_justified", False):
                return {"valid": False, "is_observation": False, "error": "unjustified_numeric_probability_on_non_probabilistic_model"}
            pv = finite_float(spec, "probability", 0.5)
            if not (0.0 <= pv <= 1.0):
                raise ValueError("probability must be in [0.0, 1.0]")
        pid = opt_str(spec, "prediction_id", f"pred_{hashlib.sha256(f'{mid}:{mver}:{action_name}'.encode('utf-8')).hexdigest()[:10]}")
        return {
            "valid": True,
            "prediction_id": pid,
            "model_id": mid,
            "model_version": mver,
            "model_type": mtype,
            "proposed_action": action_name,
            "horizon": horizon,
            "initial_state": init_state,
            "expected_state": expected_state,
            "uncertainty": spec.get("uncertainty", {"mode": "interval_or_qualitative", "horizon_decay_note": f"Uncertainty grows over {horizon} steps"}),
            "assumptions": spec.get("assumptions", ["stationary_transition_within_horizon"]),
            "validation_status": "UNRESOLVED_FORECAST",
            "is_observation": False,
            "predictions_not_observations": True,
            "historical_preserved": True,
        }

    if action == "compare":
        mid = req_str(spec, "model_id")
        mver = spec.get("model_version", 1)
        if isinstance(mver, bool) or not isinstance(mver, int) or mver < 1:
            raise ValueError("model_version must be an int >= 1")
        pairs = spec.get("observations", [])
        if not isinstance(pairs, list) or not pairs:
            raise ValueError("observations must be a non-empty list of {predicted, actual} objects")
        abs_errs: List[float] = []
        rel_errs: List[float] = []
        brier_terms: List[float] = []
        log_loss_terms: List[float] = []
        covered = 0
        interval_n = 0
        is_prob_model = strict_bool(spec, "probabilistic_predictions", False)

        for idx, p in enumerate(pairs):
            if not isinstance(p, dict):
                raise ValueError(f"observation[{idx}] must be an object")
            pred = finite_float(p, "predicted", 0.0)
            actual = finite_float(p, "actual", 0.0)
            ae = abs(actual - pred)
            if not math.isfinite(ae):
                raise ValueError("absolute prediction error overflows finite bounds")
            abs_errs.append(ae)
            if abs(actual) > 1e-9:
                re_val = ae / abs(actual)
                if not math.isfinite(re_val):
                    raise ValueError("relative prediction error overflows finite bounds")
                rel_errs.append(re_val)
            if "interval_lo" in p and "interval_hi" in p:
                lo = finite_float(p, "interval_lo", pred)
                hi = finite_float(p, "interval_hi", pred)
                if hi < lo:
                    raise ValueError(f"observation[{idx}] interval_hi < interval_lo")
                interval_n += 1
                if lo <= actual <= hi:
                    covered += 1
            if is_prob_model:
                if not (0.0 <= pred <= 1.0) or actual not in (0.0, 1.0):
                    raise ValueError("probabilistic evaluation requires predicted in [0,1] and actual in {0,1}")
                brier_terms.append((pred - actual) ** 2)
                cp = min(1.0 - 1e-12, max(1e-12, pred))
                log_loss_terms.append(-(actual * math.log(cp) + (1.0 - actual) * math.log(1.0 - cp)))

        sum_abs = sum(abs_errs)
        sum_rel = sum(rel_errs) if rel_errs else 0.0
        if not (math.isfinite(sum_abs) and math.isfinite(sum_rel)):
            raise ValueError("prediction error sum overflows finite bounds")
        mae = round(sum_abs / len(abs_errs), 6)
        mre = round(sum_rel / len(rel_errs), 6) if rel_errs else None
        if not math.isfinite(mae) or (mre is not None and not math.isfinite(mre)):
            raise ValueError("mae/mre overflows finite bounds")
        brier = round(sum(brier_terms) / len(brier_terms), 6) if brier_terms else None
        logloss = round(sum(log_loss_terms) / len(log_loss_terms), 6) if log_loss_terms else None
        cov = round(covered / interval_n, 4) if interval_n > 0 else None

        base_mae = finite_float(spec, "baseline_mae", mae)
        drift_ratio = finite_float(spec, "drift_ratio_threshold", 1.5)
        if base_mae < 0.0 or drift_ratio <= 1.0:
            raise ValueError("baseline_mae must be >= 0 and drift_ratio_threshold > 1.0")
        err_floor = finite_float(spec, "drift_abs_threshold", 0.25)
        drift_detected = (mae > max(err_floor, base_mae * drift_ratio)) or (brier is not None and brier > finite_float(spec, "max_brier_threshold", 0.25))

        hz_cmp = spec.get("horizon", 1)
        if isinstance(hz_cmp, bool) or not isinstance(hz_cmp, int) or hz_cmp < 1:
            raise ValueError("horizon must be an int >= 1")
        return {
            "valid": True,
            "prediction_id": opt_str(spec, "prediction_id", f"cmp_{mid}"),
            "model_id": mid,
            "model_version": mver,
            "horizon": hz_cmp,
            "expected_state": pairs[-1].get("predicted"),
            "actual_outcome": pairs[-1].get("actual"),
            "sample_count": len(pairs),
            "abs_error": mae,
            "rel_error": mre,
            "brier_score": brier,
            "log_loss": logloss,
            "interval_coverage": cov,
            "drift_detected": drift_detected,
            "recommended_lifecycle_state": "DEGRADED" if drift_detected else "MONITORED",
            "is_observation": False,
            "predictions_not_observations": True,
            "historical_preserved": True,
        }

    if action == "select":
        candidates = spec.get("candidates", [])
        if not isinstance(candidates, list) or not candidates:
            raise ValueError("candidates must be a non-empty list")
        domain = req_str(spec, "domain")
        eq_margin = finite_float(spec, "equivalence_margin", 0.02)
        if eq_margin < 0.0:
            raise ValueError("equivalence_margin must be >= 0.0")
        compatible: List[Dict[str, Any]] = []
        rejected: List[Dict[str, str]] = []
        for c in candidates:
            if not isinstance(c, dict):
                raise ValueError("each candidate model must be an object")
            cid = req_str(c, "model_id")
            if opt_str(c, "domain", domain) != domain:
                rejected.append({"model_id": cid, "reason": "domain_mismatch"})
                continue
            if not strict_bool(c, "input_compatible", True) or not strict_bool(c, "fresh", True):
                rejected.append({"model_id": cid, "reason": "incompatible_inputs_or_stale"})
                continue
            if opt_str(c, "lifecycle_state", "ACTIVE").upper() in ("DEGRADED", "RETIRED"):
                rejected.append({"model_id": cid, "reason": "degraded_or_retired_model"})
                continue
            verr = finite_float(c, "validation_error", 0.5)
            cost = finite_float(c, "compute_cost", 0.1)
            comp = c.get("complexity_rank", 1)
            if verr < 0.0 or cost < 0.0 or isinstance(comp, bool) or not isinstance(comp, int) or comp < 1:
                raise ValueError(f"candidate {cid!r} validation_error/compute_cost must be >= 0 and complexity_rank int >= 1")
            compatible.append({"model_id": cid, "validation_error": verr, "compute_cost": cost, "complexity_rank": comp})

        if not compatible:
            return {"valid": False, "selected_model": None, "rejected": rejected, "error": "no_compatible_fresh_model"}
        # Prefer lower error; if within equivalence_margin of best, prefer simpler (lower complexity_rank, lower cost)
        best_err = min(c["validation_error"] for c in compatible)
        near_best = [c for c in compatible if (c["validation_error"] - best_err) <= eq_margin]
        near_best.sort(key=lambda x: (x["complexity_rank"], x["compute_cost"], x["validation_error"], x["model_id"]))
        chosen = near_best[0]
        simpler_chosen = chosen["complexity_rank"] == min(c["complexity_rank"] for c in compatible)
        return {
            "valid": True,
            "domain": domain,
            "selected_model": chosen["model_id"],
            "simpler_baseline_preferred": simpler_chosen and len(compatible) > 1,
            "near_equivalent_count": len(near_best),
            "rejected": rejected,
            "predictions_not_observations": True,
        }

    if action == "drift":
        mid = req_str(spec, "model_id")
        base_errs = spec.get("baseline_errors", [])
        rec_errs = spec.get("recent_errors", [])
        if not isinstance(base_errs, list) or not base_errs or not isinstance(rec_errs, list) or not rec_errs:
            raise ValueError("baseline_errors and recent_errors must be non-empty numeric lists")
        b_vals: List[float] = []
        r_vals: List[float] = []
        for grp, out in ((base_errs, b_vals), (rec_errs, r_vals)):
            for x in grp:
                if isinstance(x, bool) or not isinstance(x, (int, float)):
                    raise ValueError("all baseline_errors and recent_errors must be non-negative finite numbers")
                try:
                    fx = float(x)
                except OverflowError as exc:
                    raise ValueError("error series overflows finite bounds") from exc
                if not math.isfinite(fx) or fx < 0.0:
                    raise ValueError("all baseline_errors and recent_errors must be non-negative finite numbers")
                out.append(fx)
        b_sum = sum(b_vals)
        r_sum = sum(r_vals)
        if not (math.isfinite(b_sum) and math.isfinite(r_sum)):
            raise ValueError("error sums overflow finite bounds")
        b_mean = b_sum / len(b_vals)
        r_mean = r_sum / len(r_vals)
        shift_sig = strict_bool(spec, "input_distribution_shifted", False) or strict_bool(spec, "dependency_changed", False)
        ratio = r_mean / max(1e-6, b_mean)
        if not (math.isfinite(b_mean) and math.isfinite(r_mean) and math.isfinite(ratio)):
            raise ValueError("drift ratio overflows finite bounds")
        drift = (ratio >= 1.5 and (r_mean - b_mean) >= 0.05) or (shift_sig and r_mean > b_mean)
        next_state = "RETIRED" if (drift and r_mean >= 0.6) else ("DEGRADED" if drift else "ACTIVE")
        return {
            "valid": True,
            "model_id": mid,
            "baseline_mae": round(b_mean, 6),
            "recent_mae": round(r_mean, 6),
            "degradation_ratio": round(ratio, 4),
            "drift_detected": drift,
            "recommended_lifecycle_state": next_state,
            "safe_fallback_recommended": drift,
            "predictions_not_observations": True,
        }

    raise ValueError(f"unknown prediction engine action {action!r}")
