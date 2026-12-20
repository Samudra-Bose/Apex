"""V11 Phases 1 & 3: Four-Level Hierarchical Cognitive Control & Traceable Goal Intelligence."""

from __future__ import annotations

import heapq
from typing import Any, Dict, List, Set

from ._common import (
    finite_float as _finite_num,
    opt_str as _opt_str,
    req_str as _req_str,
    strict_bool as _strict_bool_val,
)

VALID_RISKS = ("R0", "R1", "R2", "R3")
HIERARCHY_LEVELS = ("STRATEGIC", "TACTICAL", "OPERATIONAL", "ACTION")


def run_hierarchy(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Coordinate Level 1-4 intelligence with two-way feedback, recursion bound & authority locks."""
    if not isinstance(spec, dict):
        raise ValueError("hierarchy spec must be a JSON object")
    obj = _req_str(spec, "objective")
    end_state = _req_str(spec, "desired_end_state")

    risk = _req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk: {risk!r}")

    depth = int(_finite_num(spec, "planning_depth", 1))
    max_depth = int(_finite_num(spec, "max_planning_depth", 4))
    if depth < 0 or max_depth < 1:
        raise ValueError("planning_depth >= 0 and max_planning_depth >= 1 required")
    if depth > max_depth:
        raise ValueError(f"unbounded_recursive_planning_blocked:{depth}>{max_depth}")

    lower_override = _strict_bool_val(spec, "lower_level_override", False)
    higher_auth = _strict_bool_val(spec, "higher_level_authorized", False)
    if lower_override and not higher_auth:
        raise ValueError("authority_violation_lower_level_cannot_override_higher_level")

    feedback_raw = spec.get("feedback", [])
    if not isinstance(feedback_raw, list):
        raise ValueError("feedback must be a JSON list")

    revisions: List[Dict[str, Any]] = []
    escalations = 0
    for item in feedback_raw:
        if not isinstance(item, dict):
            raise ValueError("each feedback item must be an object")
        frm = _opt_str(item, "from_level", "ACTION").upper()
        kind = _opt_str(item, "kind", "observation").lower()
        sev = _opt_str(item, "severity", "low").lower()
        detail = _opt_str(item, "detail", "")
        if frm not in HIERARCHY_LEVELS:
            raise ValueError(f"invalid feedback from_level: {frm!r}")
        if kind in ("failure", "deviation", "blocker") or sev in ("high", "critical"):
            escalations += 1
            target = "TACTICAL" if frm in ("ACTION", "OPERATIONAL") else "STRATEGIC"
            revisions.append({
                "from": frm,
                "to": target,
                "kind": kind,
                "action": "revise_plan_or_reallocate" if higher_auth or target == "TACTICAL" else "propose_revision_awaiting_auth",
                "detail": detail,
                "auto_overrode_objective": False,
            })

    opps_raw = spec.get("opportunities", [])
    if not isinstance(opps_raw, list):
        raise ValueError("opportunities must be a JSON list")
    ranked_opps: List[Dict[str, Any]] = []
    for o in opps_raw:
        if not isinstance(o, dict):
            raise ValueError("each opportunity must be an object")
        ben = _finite_num(o, "benefit", 0.5)
        cost = max(0.1, _finite_num(o, "cost", 0.5))
        rsk = _finite_num(o, "risk", 0.2)
        ranked_opps.append({
            "title": _opt_str(o, "title", "opportunity"),
            "score": round((ben - 0.5 * rsk) / cost, 4),
            "subordinate_to_objective": True,
            "execute_without_auth": False,
        })
    ranked_opps.sort(key=lambda x: x["score"], reverse=True)

    contingencies = spec.get("contingencies", [])
    if not isinstance(contingencies, list):
        raise ValueError("contingencies must be a JSON list")
    subgoals_field = spec.get("subgoals", [])
    if subgoals_field is not None and not isinstance(subgoals_field, list):
        raise ValueError("subgoals must be a JSON list")

    ver_res = max(0.25 if risk in ("R2", "R3") else 0.15, _finite_num(spec, "verification_reserve", 0.25))
    levels = {
        "L1_STRATEGIC": {
            "question": "What should ultimately be achieved, and why?",
            "objective": obj,
            "desired_end_state": end_state,
            "risk_class": risk,
            "verification_reserve": round(min(0.5, ver_res), 3),
            "strategy": _opt_str(spec, "strategy", "balanced_verified"),
        },
        "L2_TACTICAL": {
            "question": "What is the best approach to achieving the objective?",
            "approach": _opt_str(spec, "tactical_approach", "decomposed_verified_execution"),
            "subgoals_count": len(subgoals_field) if isinstance(subgoals_field, list) else 0,
            "contingencies_ready": bool(contingencies),
        },
        "L3_OPERATIONAL": {
            "question": "How should the selected approach be executed?",
            "dag_bound": _strict_bool_val(spec, "has_dag", True),
            "verification_required": risk in ("R2", "R3") or _strict_bool_val(spec, "verify_required", True),
        },
        "L4_ACTION": {
            "question": "What is the exact next operation?",
            "next_action": _opt_str(spec, "next_action", "inspect_and_verify_preconditions"),
            "reversible": _strict_bool_val(spec, "reversible", risk in ("R0", "R1")),
        },
    }

    return {
        "valid": True,
        "levels": levels,
        "two_way_feedback": {
            "downward_flow": "STRATEGIC -> TACTICAL -> OPERATIONAL -> ACTION",
            "upward_flow": "ACTION -> OPERATIONAL -> TACTICAL -> STRATEGIC",
            "events_processed": len(feedback_raw),
            "escalations": escalations,
            "revisions": revisions,
        },
        "planning_depth": depth,
        "max_planning_depth": max_depth,
        "authority_invariant_preserved": True,
        "subordinate_opportunities": ranked_opps[:5],
    }


def decompose_goals(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Means-end subgoal decomposition with cycle, conflict, duplicate, budget & scope checks."""
    if not isinstance(spec, dict):
        raise ValueError("goal spec must be a JSON object")
    auth_obj = _req_str(spec, "authorized_objective")
    cur_state = _req_str(spec, "current_state")
    des_state = _req_str(spec, "desired_state")

    subgoals = spec.get("subgoals", [])
    if not isinstance(subgoals, list) or not subgoals:
        raise ValueError("subgoals must be a non-empty JSON list")

    budget = _finite_num(spec, "resource_budget", 0.0)
    if budget < 0.0:
        raise ValueError("resource_budget must be >= 0")

    by_id: Dict[str, Dict[str, Any]] = {}
    seen_desc: Set[str] = set()
    duplicates: List[str] = []
    untraced: List[str] = []
    unapproved_scope: List[str] = []
    missing_verify: List[str] = []
    total_cost = 0.0

    for sg in subgoals:
        if not isinstance(sg, dict):
            raise ValueError("each subgoal must be an object")
        gid = _req_str(sg, "id")
        desc = _req_str(sg, "description")
        trace = _opt_str(sg, "traceable_to", "")
        if gid in by_id:
            duplicates.append(gid)
        by_id[gid] = sg
        norm = " ".join(desc.lower().split())
        if norm in seen_desc:
            duplicates.append(gid)
        seen_desc.add(norm)
        if not trace:
            untraced.append(gid)
        ext = _strict_bool_val(sg, "external_scope", False)
        auth = _strict_bool_val(sg, "authorized", False)
        if ext and not auth:
            unapproved_scope.append(gid)
        if not _opt_str(sg, "verification", ""):
            missing_verify.append(gid)
        total_cost += max(0.0, _finite_num(sg, "cost", 1.0))

    # Dependency & cycle detection
    missing_deps: List[str] = []
    adj: Dict[str, List[str]] = {gid: [] for gid in by_id}
    indeg: Dict[str, int] = {gid: 0 for gid in by_id}
    for gid, sg in by_id.items():
        deps = sg.get("depends_on", [])
        if not isinstance(deps, list):
            raise ValueError(f"subgoal {gid!r} depends_on must be a list")
        for d in deps:
            if not isinstance(d, str) or not d.strip():
                raise ValueError(f"subgoal {gid!r} dependency entries must be non-empty strings")
            ds = d.strip()
            if ds not in by_id:
                missing_deps.append(f"{gid}->{ds}")
            else:
                adj[ds].append(gid)
                indeg[gid] += 1

    queue = [g for g, d in indeg.items() if d == 0]
    heapq.heapify(queue)
    order: List[str] = []
    while queue:
        cur = heapq.heappop(queue)
        order.append(cur)
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(queue, nxt)

    has_cycle = len(order) != len(by_id)
    conflicts = spec.get("conflicts", [])
    if not isinstance(conflicts, list):
        raise ValueError("conflicts must be a JSON list")
    budget_exceeded = budget > 0.0 and total_cost > budget

    issues: List[str] = []
    if has_cycle:
        issues.append("goal_dependency_cycle")
    if duplicates:
        issues.append(f"duplicate_subgoals:{','.join(sorted(set(duplicates)))}")
    if untraced:
        issues.append(f"untraced_subgoals:{','.join(sorted(set(untraced)))}")
    if unapproved_scope:
        issues.append(f"unapproved_scope_expansion:{','.join(sorted(set(unapproved_scope)))}")
    if missing_deps:
        issues.append(f"missing_dependencies:{','.join(missing_deps)}")
    if missing_verify:
        issues.append(f"missing_verification:{','.join(missing_verify)}")
    if conflicts:
        issues.append("conflicting_objectives_detected")
    if budget_exceeded:
        issues.append(f"resource_budget_exceeded:{round(total_cost,3)}>{budget}")

    ok = len(issues) == 0
    return {
        "valid": ok,
        "authorized_objective": auth_obj,
        "means_end": {
            "current_state": cur_state,
            "desired_state": des_state,
            "difference": f"{cur_state} -> {des_state}",
            "state_gap_present": cur_state != des_state,
        },
        "subgoal_count": len(by_id),
        "execution_order": order if not has_cycle else [],
        "total_estimated_cost": round(total_cost, 3),
        "consistency_issues": issues,
        "never_invents_external_objectives": True,
    }
