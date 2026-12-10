"""V13 Phase 6: Causal Performance Attribution, Interaction Effects & Ablation Checks."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, req_str, strict_bool

ATTRIBUTION_CLASSES = (
    "OBSERVED_CONTRIBUTION",
    "MECHANISTICALLY_SUPPORTED",
    "STATISTICAL_ASSOCIATION",
    "COUNTERFACTUAL_HYPOTHESIS",
    "UNKNOWN",
)

INTERACTION_EFFECTS = ("synergistic", "antagonistic", "additive", "untested")


def evaluate_org_attribution(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Classify organizational & component performance credit using causal evidence without overclaiming."""
    if not isinstance(spec, dict):
        raise ValueError("org attribution spec must be a JSON object")

    org_id = req_str(spec, "organization_id")
    attr_id = opt_str(spec, "attribution_id", f"attr_{hashlib.sha256(org_id.encode('utf-8')).hexdigest()[:8]}")

    ver_passed = strict_bool(spec, "verification_passed", False)
    baseline_score = finite_float(spec, "baseline_score", 0.5)
    treated_score = finite_float(spec, "treated_score", baseline_score)
    ablation_trials = int(finite_float(spec, "ablation_trials", 0))
    if ablation_trials < 0:
        raise ValueError("ablation_trials must be >= 0")

    has_matched_ablation = strict_bool(spec, "has_matched_ablation", False) and ablation_trials >= 1
    has_mechanism_trace = strict_bool(spec, "has_mechanism_trace", False)
    participated_only = strict_bool(spec, "participated_only", False)
    assume_additive = strict_bool(spec, "assume_additive", False)
    claimed_class = opt_str(spec, "claimed_attribution_class", "").upper()
    if claimed_class and claimed_class not in ATTRIBUTION_CLASSES:
        raise ValueError(f"invalid claimed_attribution_class {claimed_class!r}")

    delta = round(treated_score - baseline_score, 4)
    verified_improvement = ver_passed and (not participated_only) and (delta > 0.0) and has_matched_ablation
    effective_proven = ver_passed and (not participated_only)

    if participated_only or not ver_passed:
        inferred_class = "UNKNOWN"
    elif has_matched_ablation and has_mechanism_trace and delta > 0.0:
        inferred_class = "OBSERVED_CONTRIBUTION"
    elif has_mechanism_trace and delta > 0.0:
        inferred_class = "MECHANISTICALLY_SUPPORTED"
    elif ablation_trials >= 2 and delta > 0.0:
        inferred_class = "STATISTICAL_ASSOCIATION"
    elif has_mechanism_trace or delta > 0.0:
        inferred_class = "COUNTERFACTUAL_HYPOTHESIS"
    else:
        inferred_class = "UNKNOWN"

    tier_rank = {c: idx for idx, c in enumerate(ATTRIBUTION_CLASSES)}  # smaller index = stronger
    overclaim_blocked = False
    if participated_only and claimed_class and claimed_class != "UNKNOWN":
        overclaim_blocked = True
    elif claimed_class and tier_rank[claimed_class] < tier_rank[inferred_class]:
        overclaim_blocked = True

    # Component-level interaction assessment
    comps_raw = spec.get("components", [])
    if not isinstance(comps_raw, list):
        raise ValueError("components must be a list")
    contributions: List[Dict[str, Any]] = []
    sum_individual_deltas = 0.0
    all_have_individual = len(comps_raw) >= 2
    for comp in comps_raw:
        if not isinstance(comp, dict):
            raise ValueError("each component must be an object")
        cid = req_str(comp, "component_id")
        indiv_delta = comp.get("individual_delta")
        mech = strict_bool(comp, "mechanism_evidenced", False)
        if indiv_delta is None:
            all_have_individual = False
            c_val = 0.0
        else:
            c_val = finite_float(comp, "individual_delta", 0.0)
            sum_individual_deltas += c_val
        contributions.append({
            "component_id": cid,
            "contribution_delta": round(c_val, 4) if (indiv_delta is not None and effective_proven) else 0.0,
            "mechanism_evidenced": mech and effective_proven,
            "attribution_class": inferred_class if (mech and effective_proven) else "UNKNOWN",
        })

    has_combo_trials = effective_proven and strict_bool(spec, "has_combination_trials", False) and ablation_trials >= 1 and all_have_individual
    if not has_combo_trials:
        interaction_effect = "untested"
        if assume_additive:
            overclaim_blocked = True
    else:
        interaction_gap = round(delta - sum_individual_deltas, 4)
        tol = finite_float(spec, "interaction_tolerance", 0.04)
        if tol < 0.0:
            raise ValueError("interaction_tolerance must be >= 0.0")
        if interaction_gap > tol:
            interaction_effect = "synergistic"
        elif interaction_gap < -tol:
            interaction_effect = "antagonistic"
        else:
            interaction_effect = "additive"

    if participated_only or not ver_passed or (not has_matched_ablation and not has_mechanism_trace):
        overclaim_blocked = True

    return {
        "valid": True,
        "attribution_id": attr_id,
        "organization_id": org_id,
        "attribution_class": inferred_class,
        "interaction_effect": interaction_effect,
        "causal_overclaim_blocked": overclaim_blocked,
        "matched_ablation_delta": delta if (has_matched_ablation and effective_proven) else 0.0,
        "raw_outcome_delta": delta,
        "verified_improvement": verified_improvement,
        "component_contributions": contributions,
        "ablation_trials": ablation_trials,
        "causal_justification": (
            f"matched_ablation={has_matched_ablation}, mechanism={has_mechanism_trace}, "
            f"verified={ver_passed}, participated_only={participated_only}"
        ),
    }
