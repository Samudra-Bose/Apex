"""V11 Phases 5 & 6: Multi-Time-Scale Planning & What-If Scenario Simulator."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from ._common import (
    finite_float as _finite,
    opt_str as _opt_str,
    req_str as _req_str,
    strict_bool as _strict_bool,
)

VALID_COMPLEXITIES = ("simple", "moderate", "complex")
VALID_RISKS = ("R0", "R1", "R2", "R3")

HORIZONS = ("immediate", "short_term", "medium_term", "long_term")
PLANNING_METHODS = (
    "DirectNextAction",
    "HierarchicalTaskNetwork",
    "DirectedAcyclicGraph",
    "DependencyScheduling",
    "ContingentPlanning",
    "ConstraintBasedPlanning",
    "ResourceConstrainedScheduling",
    "BoundedGraphSearch",
    "MultiObjectiveOptimization",
)


def evaluate_horizon_plan(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Select simplest valid planning method for horizon; bypass heavy planning on ordinary tasks."""
    if not isinstance(spec, dict):
        raise ValueError("horizon plan spec must be a JSON object")
    horizon = _opt_str(spec, "horizon", "short_term")
    if horizon not in HORIZONS:
        raise ValueError(f"invalid horizon {horizon!r}")
    complexity = _opt_str(spec, "complexity", "moderate").lower()
    if complexity not in VALID_COMPLEXITIES:
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = _req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk {risk!r}")
    unc_high = _strict_bool(spec, "uncertainty_high", False)
    contingent = _strict_bool(spec, "contingencies_needed", False) or unc_high
    multi_obj = _strict_bool(spec, "multi_objective", False)
    strict_con = _strict_bool(spec, "strict_constraints", False)
    res_tight = _strict_bool(spec, "resource_constrained", False)
    search_space = _strict_bool(spec, "graph_search_needed", False)
    has_htn = _strict_bool(spec, "hierarchical", False)

    if complexity == "simple" and risk in ("R0", "R1") and not (
        contingent or multi_obj or strict_con or res_tight or search_space or has_htn
    ):
        return {
            "valid": True,
            "horizon": horizon,
            "long_horizon_bypassed": True,
            "selected_method": "DirectNextAction",
            "reason": "ordinary_task_uses_simplest_immediate_action",
            "checks": ["local_preconditions", "expected_state_delta"],
        }

    if contingent:
        method = "ContingentPlanning"
    elif res_tight:
        method = "ResourceConstrainedScheduling"
    elif strict_con:
        method = "ConstraintBasedPlanning"
    elif multi_obj:
        method = "MultiObjectiveOptimization"
    elif search_space:
        method = "BoundedGraphSearch"
    elif has_htn or horizon in ("medium_term", "long_term"):
        method = "HierarchicalTaskNetwork"
    else:
        method = "DirectedAcyclicGraph"

    steps_by_horizon = {
        "immediate": ["check_prerequisites", "execute_bounded_op", "confirm_state_delta"],
        "short_term": ["resolve_task_deps", "manage_local_budget", "verify_milestones"],
        "medium_term": ["coordinate_related_objectives", "prevent_cross_milestone_conflicts", "allocate_capabilities"],
        "long_term": ["evaluate_strategic_horizon", "identify_capability_gaps", "prepare_contingent_options"],
    }
    return {
        "valid": True,
        "horizon": horizon,
        "long_horizon_bypassed": False,
        "selected_method": method,
        "planning_focus": steps_by_horizon[horizon],
        "belief_state_update_loop": ["construct_belief_state", "estimate_effects", "choose_action", "observe_result", "replan_if_justified"] if contingent else ["execute", "verify"],
        "simulation_not_observed_fact": True,
    }


def evaluate_scenario_whatif(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Run bounded what-if perturbation analysis across dependency, assumption, constraint & resource scenarios."""
    if not isinstance(spec, dict):
        raise ValueError("scenario spec must be a JSON object")
    scenarios = spec.get("scenarios", [])
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("scenarios must be a non-empty JSON list")
    assumptions = spec.get("assumptions", [])
    if not isinstance(assumptions, list):
        raise ValueError("assumptions must be a JSON list")
    results: List[Dict[str, Any]] = []
    worst_utility = float("inf")
    weighted_sum = 0.0
    prob_sum = 0.0

    for sc in scenarios:
        if not isinstance(sc, dict):
            raise ValueError("each scenario must be an object")
        name = _opt_str(sc, "name", "scenario")
        kind = _opt_str(sc, "perturbation", "dependency_failure")
        prob = _finite(sc, "probability", 1.0 / len(scenarios))
        util = _finite(sc, "utility", 0.5)
        rsk = _finite(sc, "risk", 0.3)
        if not (0.0 <= prob <= 1.0):
            raise ValueError(f"scenario {name!r} probability out of [0,1]")
        net = round(util - 0.5 * rsk, 4)
        worst_utility = min(worst_utility, net)
        weighted_sum += prob * net
        prob_sum += prob
        results.append({
            "name": name,
            "perturbation": kind,
            "probability": round(prob, 4),
            "net_utility": net,
            "robust_pass": net >= 0.0,
        })

    exp_net = round(weighted_sum / prob_sum, 4) if prob_sum > 0 else 0.0
    return {
        "valid": True,
        "strategy": _opt_str(spec, "strategy", "candidate"),
        "scenario_count": len(results),
        "expected_net_utility": exp_net,
        "worst_case_net_utility": round(worst_utility, 4),
        "robust_across_all_scenarios": all(r["robust_pass"] for r in results),
        "assumptions": assumptions,
        "model_fidelity": _opt_str(spec, "model_fidelity", "partial_heuristic_approximation"),
        "limitations": _opt_str(spec, "limitations", "Partial bounded scenarios only; not a full digital twin"),
        "simulation_is_not_real_observation": True,
        "partial_model_not_digital_twin": True,
        "scenarios": results,
    }
