"""V16 Part IV-V: Multi-Objective Decision Intelligence & Decision Economics."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Set

from efficiency import finite_float
from v11._common import any_secret_text, opt_str, req_str, strict_bool

MULTI_OBJECTIVE_METHODS = (
    "pareto",
    "weighted_utility",
    "lexicographic",
    "constraint_satisfaction",
    "minimax_regret",
    "robust_optimization",
    "sensitivity_analysis",
)


def _check_finite_num(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"field {label!r} must be a finite number")
    try:
        fv = float(val)
    except OverflowError as exc:
        raise ValueError(f"field {label!r} overflows finite float") from exc
    if not math.isfinite(fv):
        raise ValueError(f"field {label!r} must be finite")
    return fv


def evaluate_multi_objective_decision(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate competing alternatives preserving hard constraints, preference tiers, Pareto trade-offs, and minimax regret."""
    if not isinstance(spec, dict):
        raise ValueError("multi-objective spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in multi-objective input")

    decision_id = req_str(spec, "decision_id")
    method = opt_str(spec, "method", "pareto").lower()
    if method not in MULTI_OBJECTIVE_METHODS:
        raise ValueError(f"unsupported multi-objective method {method!r}")

    alternatives = spec.get("alternatives", [])
    if not isinstance(alternatives, list) or not alternatives:
        raise ValueError("alternatives must be a non-empty list")

    raw_hc = spec.get("hard_constraints", [])
    if not isinstance(raw_hc, list):
        raise ValueError("hard_constraints must be a list")
    hard_constraints: List[str] = []
    for idx, hc in enumerate(raw_hc):
        if not isinstance(hc, str) or not hc.strip():
            raise ValueError(f"hard_constraints[{idx}] must be a non-empty string")
        hard_constraints.append(hc.strip())

    primary = spec.get("primary_objectives", ["quality"])
    secondary = spec.get("secondary_objectives", [])
    if not isinstance(primary, list) or not isinstance(secondary, list) or not primary:
        raise ValueError("primary_objectives must be a non-empty list and secondary_objectives a list")
    for lbl, obj_l in (("primary_objectives", primary), ("secondary_objectives", secondary)):
        if not all(isinstance(x, str) and x.strip() for x in obj_l):
            raise ValueError(f"{lbl} elements must be non-empty strings")

    weights = spec.get("weights", {})
    norm_weights: Dict[str, float] = {}
    if method == "weighted_utility":
        if not isinstance(weights, dict) or not weights:
            raise ValueError("weighted_utility requires explicit non-empty defensible weights")
        for k, v in weights.items():
            fv = _check_finite_num(v, f"weights.{k}")
            if fv < 0.0:
                raise ValueError(f"invalid negative weight for {k!r}")
            norm_weights[str(k)] = fv

    strong_prefs = spec.get("strong_preferences", [])
    if strong_prefs is not None and not isinstance(strong_prefs, (list, dict, bool)):
        raise ValueError("strong_preferences must be a list, dict, or boolean")

    feasible: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    for idx, alt in enumerate(alternatives):
        if not isinstance(alt, dict):
            raise ValueError(f"alternatives[{idx}] must be an object")
        aid = req_str(alt, "id")
        if aid in seen_ids:
            raise ValueError(f"duplicate alternative id {aid!r}")
        seen_ids.add(aid)

        scores = alt.get("scores", {})
        if not isinstance(scores, dict):
            raise ValueError(f"alternatives[{idx}].scores must be an object")
        norm_scores: Dict[str, float] = {}
        for sk, sv in scores.items():
            norm_scores[str(sk)] = _check_finite_num(sv, f"{aid}.scores.{sk}")

        cm = alt.get("constraints_met")
        if hard_constraints:
            if not isinstance(cm, dict):
                rejected.append({"id": aid, "failed_constraints": list(hard_constraints)})
                continue
            failed_constraints = [c for c in hard_constraints if c not in cm or strict_bool(cm, c, False) is not True]
        else:
            if cm is not None and not isinstance(cm, dict):
                raise ValueError(f"alternatives[{idx}].constraints_met must be an object")
            failed_constraints = []

        if strict_bool(alt, "violates_hard_constraint", False) or failed_constraints:
            rejected.append({"id": aid, "failed_constraints": failed_constraints or ["hard_constraint_violated"]})
            continue
        feasible.append({"id": aid, "scores": norm_scores, "worst_regret": finite_float(alt, "worst_regret", 0.0)})

    if not feasible:
        return {
            "valid": False,
            "decision_id": decision_id,
            "hard_constraints_satisfied": False,
            "rejected_alternatives": rejected,
            "error": "no_alternative_satisfies_hard_constraints",
            "schema_version": "7.0",
        }

    obj_keys = list(dict.fromkeys([str(o).strip() for o in primary + secondary]))
    pareto_ids: List[str] = []
    for a in feasible:
        dominated = False
        for b in feasible:
            if a["id"] == b["id"]:
                continue
            b_ge_all = all(b["scores"].get(k, 0.0) >= a["scores"].get(k, 0.0) for k in obj_keys)
            b_gt_one = any(b["scores"].get(k, 0.0) > a["scores"].get(k, 0.0) for k in obj_keys)
            if b_ge_all and b_gt_one:
                dominated = True
                break
        if not dominated:
            pareto_ids.append(a["id"])

    selected_id = pareto_ids[0] if pareto_ids else feasible[0]["id"]
    if method == "minimax_regret":
        selected_id = min(feasible, key=lambda item: (item["worst_regret"], item["id"]))["id"]
    elif method == "lexicographic":
        selected_id = max(feasible, key=lambda item: tuple(item["scores"].get(str(k), 0.0) for k in primary))["id"]
    elif method == "weighted_utility":
        selected_id = max(
            feasible,
            key=lambda item: sum(norm_weights.get(k, 0.0) * item["scores"].get(str(k), 0.0) for k in obj_keys),
        )["id"]

    pref_clarification = len(pareto_ids) > 1 and method == "pareto" and not bool(strong_prefs)
    return {
        "valid": True,
        "decision_id": decision_id,
        "method": method,
        "hard_constraints_satisfied": True,
        "feasible_count": len(feasible),
        "rejected_alternatives": rejected,
        "pareto_frontier": pareto_ids,
        "selected_alternative": selected_id,
        "minimax_regret_choice": min(feasible, key=lambda item: (item["worst_regret"], item["id"]))["id"],
        "tradeoffs_preserved": len(obj_keys) > 1 or len(pareto_ids) > 1,
        "arbitrary_single_score_blocked": method != "weighted_utility" or bool(norm_weights),
        "preference_clarification_needed": pref_clarification,
        "schema_version": "7.0",
    }


def evaluate_decision_economics(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compute Net VOI, Real-Options Value of Waiting, and 4 separated confidence components."""
    if not isinstance(spec, dict):
        raise ValueError("decision-econ spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-econ input")

    decision_id = req_str(spec, "decision_id")
    exp_imp = finite_float(spec, "expected_decision_improvement", 0.0)
    info_cost = finite_float(spec, "info_cost", 0.0)
    if exp_imp < 0.0 or info_cost < 0.0:
        raise ValueError("expected_decision_improvement and info_cost must be non-negative")

    exp_benefit = finite_float(spec, "expected_benefit", exp_imp)
    exp_cost = finite_float(spec, "expected_cost", info_cost)
    opp_cost = finite_float(spec, "opportunity_cost", 0.0)
    delay_cost = finite_float(spec, "delay_cost", 0.0)
    if exp_benefit < 0.0 or exp_cost < 0.0 or opp_cost < 0.0 or delay_cost < 0.0:
        raise ValueError("cost and benefit inputs must be non-negative")

    conf_in = spec.get("confidence_components")
    if not isinstance(conf_in, dict):
        raise ValueError("confidence_components object (evidence, model, outcome, execution) is required")
    conf_out: Dict[str, float] = {}
    for key in ("evidence", "model", "outcome", "execution"):
        if key not in conf_in:
            raise ValueError(f"confidence_components.{key} is required")
        val = finite_float(conf_in, key, 0.0)
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"confidence_components.{key} must be in [0.0, 1.0]")
        conf_out[key] = round(val, 4)

    net_voi = round(exp_imp - info_cost, 6)
    vow = round(exp_imp - info_cost - delay_cost, 6)
    if not (math.isfinite(net_voi) and math.isfinite(vow)):
        raise ValueError("economic calculation overflows finite bounds")

    evidence_sufficient = strict_bool(spec, "evidence_sufficient", False)
    adverse_checked = strict_bool(spec, "adverse_scenario_checked", False)
    should_research = (not evidence_sufficient) and (net_voi > 0.0)
    stop_reason = (
        "evidence_sufficient_no_extra_research"
        if evidence_sufficient
        else ("positive_expected_decision_improvement" if should_research else "non_positive_net_voi_stop")
    )

    return {
        "valid": True,
        "decision_id": decision_id,
        "expected_decision_improvement": exp_imp,
        "info_cost": info_cost,
        "net_voi": net_voi,
        "expected_benefit": exp_benefit,
        "expected_cost": exp_cost,
        "opportunity_cost": opp_cost,
        "value_of_waiting": vow,
        "confidence_components": conf_out,
        "confidence_separated": True,
        "adverse_scenario_checked": adverse_checked,
        "should_research": should_research,
        "stop_reason": stop_reason,
        "schema_version": "7.0",
    }
