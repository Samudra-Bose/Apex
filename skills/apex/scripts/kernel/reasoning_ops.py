"""Context-pack, HTN, agent contract, cognitive FSM, reasoning, and refinement handlers."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (
    build_compact_protocol as _build_compact_protocol,
    finite_float as _finite_float,
    has_secret_text as _has_secret_text,
    loads_strict_json as _loads_strict,
    req_str as _req_str,
    strict_bool as _strict_bool,
)

from kernel.common_ops import (
    CAPABILITY_STATES,
    CAPABILITY_TRANSITIONS,
    COG_STATES,
    COG_TO_TASK_FSM,
    COG_TRANSITIONS,
    OPPORTUNITY_CATEGORIES,
    PIPELINE_STAGES,
    PROBLEM_CLASSES,
    REASONING_MODES,
    RISK_ORDER,
    SENSITIVITY_RANK,
    TASK_TRANSITIONS,
    V10_EXTENDED_STATE_MAP,
    V3_COGNITIVE_MODES,
    WORLD_STATE_KINDS,
    _emit,
    _pkg_fn,
    _str_list,
)

def cmd_context_pack(args: argparse.Namespace) -> int:
    """Assemble minimal context within byte budget while honoring authority, freshness & sensitivity."""
    tier_budgets = {"Direct": 1500, "Focused": 4000, "Deep": 8000, "Intensive": 12000}
    context_tier_rank = {"TIER_0": 0, "TIER_1": 1, "TIER_2": 2, "TIER_3": 3}
    max_ctier = getattr(args, "max_context_tier", "")
    max_ctier_rank = context_tier_rank[max_ctier] if max_ctier else 3
    if args.budget_bytes < 0:
        return _emit({"error": "budget_bytes must be >= 0"}, 1)
    budget = args.budget_bytes if args.budget_bytes > 0 else tier_budgets[args.task_tier]
    max_sens = SENSITIVITY_RANK[args.max_sensitivity]
    try:
        items = _loads_strict(args.items, "context items JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(items, list):
        return _emit({"error": "items must be a JSON array"}, 1)

    auth_rank = {"user_rule": 4, "project_rule": 3, "reference": 2, "evidence": 1, "note": 0}
    candidates: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    by_topic: Dict[str, Dict[str, Any]] = {}

    try:
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                return _emit({"error": "each context item must be a JSON object"}, 1)
            cid = str(it.get("id", f"item_{idx}"))
            content = str(it.get("content", ""))
            if _has_secret_text(json.dumps(it, sort_keys=True, allow_nan=False)):
                dropped.append({"id": cid, "reason": "secret_rejected"})
                continue
            sens = str(it.get("sensitivity", "internal"))
            if sens not in SENSITIVITY_RANK:
                return _emit({"error": f"invalid sensitivity on {cid!r}: {sens!r}"}, 1)
            if SENSITIVITY_RANK[sens] > max_sens:
                dropped.append({"id": cid, "reason": f"sensitivity_exceeds_cap:{sens}"})
                continue
            stale = _strict_bool(it, "stale", False)
            fresh = _finite_float(it, "fresh", 1.0)
            if stale or fresh <= 0.0:
                dropped.append({"id": cid, "reason": "stale_context_excluded"})
                continue
            raw_ct = str(it.get("context_tier", "TIER_1")).strip().upper()
            if raw_ct in ("0", "1", "2", "3"):
                raw_ct = f"TIER_{raw_ct}"
            if raw_ct not in context_tier_rank:
                return _emit({"error": f"invalid context_tier on {cid!r}: {raw_ct!r}"}, 1)
            if context_tier_rank[raw_ct] > max_ctier_rank:
                dropped.append({"id": cid, "reason": f"context_tier_exceeds_cap:{raw_ct}"})
                continue
            rel = _finite_float(it, "relevance", 0.5)
            mandatory = _strict_bool(it, "mandatory", False)
            auth = str(it.get("authority", "note"))
            arank = auth_rank.get(auth, 0)
            rec = {
                "id": cid,
                "content": content,
                "topic": str(it.get("topic", "")).strip(),
                "authority": auth,
                "auth_rank": arank,
                "context_tier": raw_ct,
                "mandatory": mandatory,
                "relevance": rel,
                "fresh": fresh,
                "bytes": len(content.encode("utf-8")),
                "provenance": str(it.get("provenance", "unspecified")),
            }
            if rec["topic"]:
                prev = by_topic.get(rec["topic"])
                if prev is not None and prev["content"] != rec["content"]:
                    if (rec["auth_rank"], rec["relevance"]) > (prev["auth_rank"], prev["relevance"]):
                        conflicts.append({"topic": rec["topic"], "kept": rec["id"], "overridden": prev["id"], "reason": "higher_authority_or_relevance"})
                        by_topic[rec["topic"]] = rec
                    else:
                        conflicts.append({"topic": rec["topic"], "kept": prev["id"], "overridden": rec["id"], "reason": "lower_authority_or_relevance"})
                    continue
                by_topic[rec["topic"]] = rec
            else:
                candidates.append(rec)
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    candidates.extend(by_topic.values())
    candidates.sort(key=lambda x: (x["mandatory"], x["auth_rank"], x["relevance"], x["fresh"]), reverse=True)

    packed: List[Dict[str, Any]] = []
    tier_counts = {"TIER_0": 0, "TIER_1": 0, "TIER_2": 0, "TIER_3": 0}
    seen_norm: Set[str] = set()
    used = 0
    for c in candidates:
        norm_c = " ".join(c["content"].lower().split())
        if norm_c and norm_c in seen_norm:
            dropped.append({"id": c["id"], "reason": "duplicate_context_excluded"})
            continue
        if used + c["bytes"] <= budget:
            if norm_c:
                seen_norm.add(norm_c)
            packed.append({k: c[k] for k in ("id", "authority", "context_tier", "mandatory", "bytes", "provenance", "content")})
            tier_counts[c["context_tier"]] += 1
            used += c["bytes"]
        elif c["mandatory"]:
            return _emit({"valid": False, "error": "mandatory_context_exceeds_budget", "budget_bytes": budget, "needed_bytes": used + c["bytes"], "item_id": c["id"]}, 1)
        else:
            dropped.append({"id": c["id"], "reason": "budget_limit"})

    return _emit(
        {
            "valid": True,
            "task_tier": args.task_tier,
            "max_context_tier": max_ctier or "unbounded",
            "four_tier_context_summary": tier_counts,
            "budget_bytes": budget,
            "used_bytes": used,
            "utilization_ratio": round(used / budget, 4) if budget else 0.0,
            "included_count": len(packed),
            "included": packed,
            "conflicts_resolved": conflicts,
            "dropped": dropped,
        },
        0,
    )


def cmd_gateway(args: argparse.Namespace) -> int:
    """Governed Tool Gateway: capability lifecycle FSM and non-substituting tool selector."""
    if args.gw_cmd == "transition":
        allowed = CAPABILITY_TRANSITIONS.get(args.current, set())
        if args.next not in allowed:
            return _emit({"valid": False, "from": args.current, "to": args.next, "allowed": sorted(allowed), "reason": "illegal_capability_transition"}, 1)
        if args.next in ("PROBED", "VERIFIED") and not args.probe_ok:
            return _emit({"valid": False, "from": args.current, "to": args.next, "reason": "probe_evidence_required_for_probed_or_verified"}, 1)
        return _emit({"valid": True, "from": args.current, "to": args.next, "capability_state": args.next}, 0)

    try:
        tools = _loads_strict(args.tools, "tools JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(tools, list) or not tools:
        return _emit({"error": "tools must be a non-empty JSON array"}, 1)

    max_sens = SENSITIVITY_RANK[args.max_sensitivity]
    eligible: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for t in tools:
            if not isinstance(t, dict):
                return _emit({"error": "each tool entry must be a JSON object"}, 1)
            tid = str(t.get("id", "unknown"))
            cstate = str(t.get("capability_state", "UNKNOWN"))
            if cstate not in CAPABILITY_STATES:
                return _emit({"error": f"invalid capability_state on {tid!r}: {cstate!r}"}, 1)
            caps = _str_list(t, "capabilities")
            if args.required_cap not in caps:
                rejected.append({"id": tid, "reason": "missing_required_capability"})
                continue
            if not _strict_bool(t, "fallback_equivalence_ok", True):
                rejected.append({"id": tid, "reason": "weaker_fallback_substitution_blocked"})
                continue
            if cstate in ("UNKNOWN", "DISCOVERED", "CONFIGURED", "UNAVAILABLE", "REVOKED", "STALE"):
                rejected.append({"id": tid, "reason": f"capability_state_not_executable:{cstate}"})
                continue
            if cstate == "DEGRADED" and not args.allow_degraded:
                rejected.append({"id": tid, "reason": "degraded_tool_excluded"})
                continue
            sens = str(t.get("sensitivity", "internal"))
            if sens not in SENSITIVITY_RANK or SENSITIVITY_RANK[sens] > max_sens:
                rejected.append({"id": tid, "reason": f"sensitivity_blocked:{sens}"})
                continue
            auth_ok = _strict_bool(t, "authorized", args.task_risk in ("R0", "R1"))
            if not auth_ok:
                rejected.append({"id": tid, "reason": "authorization_required_for_R2_or_R3" if args.task_risk in ("R2", "R3") else "explicitly_unauthorized"})
                continue
            rel = _finite_float(t, "reliability", 0.5)
            lat = _finite_float(t, "latency_ms", 500.0)
            state_rank = 3 if cstate == "VERIFIED" else (2 if cstate == "PROBED" else 1)
            eligible.append({"id": tid, "capability_state": cstate, "state_rank": state_rank, "reliability": rel, "latency_ms": lat, "degraded_warning": cstate == "DEGRADED"})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    if not eligible:
        return _emit({"valid": False, "error": "no_governed_tool_eligible", "required_cap": args.required_cap, "rejected": rejected}, 1)

    eligible.sort(key=lambda x: (x["state_rank"], x["reliability"], -x["latency_ms"]), reverse=True)
    return _emit(
        {
            "valid": True,
            "required_cap": args.required_cap,
            "task_risk": args.task_risk,
            "selected": eligible[0],
            "ranked_eligible": eligible,
            "rejected": rejected,
            "never_silently_substitutes_weaker_source": True,
        },
        0,
    )


def cmd_htn(args: argparse.Namespace) -> int:
    """Hierarchical Task Network decomposition validator & PlanGraph compiler."""
    if not args.goal.strip():
        return _emit({"valid": False, "error": "goal must be non-empty"}, 1)
    try:
        spec = _loads_strict(args.spec, "HTN JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "HTN root must be a JSON object"}, 1)

    goal_risk = RISK_ORDER[args.risk]
    primitives: List[Dict[str, Any]] = []

    def _walk(node: Any, ancestry: Set[str]) -> str | None:
        if not isinstance(node, dict):
            return "each HTN node must be a JSON object"
        nid = _req_str(node, "id")
        ntype = node.get("type", "primitive")
        if not isinstance(ntype, str) or ntype not in ("composite", "primitive"):
            return f"invalid HTN node type on {nid!r}"
        if nid in ancestry:
            return f"htn_cycle_detected:{nid}"
        nrisk = node.get("risk_class", args.risk)
        if not isinstance(nrisk, str) or nrisk not in RISK_ORDER or RISK_ORDER[nrisk] > goal_risk:
            return f"node {nid!r} risk_class {nrisk!r} exceeds goal risk {args.risk!r}"
        if ntype == "composite":
            subs = node.get("subtasks")
            if not isinstance(subs, list) or not subs:
                return f"composite node {nid!r} requires non-empty subtasks"
            nxt = ancestry | {nid}
            for sub in subs:
                err = _walk(sub, nxt)
                if err:
                    return err
            return None
        raw_comp = node.get("compensation", "")
        if RISK_ORDER[nrisk] >= 1 and (not isinstance(raw_comp, str) or not raw_comp.strip()):
            return f"primitive R1+ node {nid!r} requires non-empty string compensation strategy"
        comp_str = raw_comp.strip() if isinstance(raw_comp, str) else ""
        deps = _str_list(node, "deps")
        paths = _str_list(node, "paths")
        req_caps = _str_list(node, "required_capabilities")
        mode = node.get("mode", "read")
        if mode not in ("read", "write"):
            return f"primitive node {nid!r} mode must be 'read' or 'write'"
        ver = node.get("verification_criteria", "")
        if not isinstance(ver, str):
            return f"primitive node {nid!r} verification_criteria must be a string"
        rcost = _finite_float(node, "resource_cost", 1.0)
        if rcost < 0.0:
            return f"primitive node {nid!r} resource_cost must be >= 0"
        primitives.append(
            {
                "id": nid,
                "deps": deps,
                "mode": mode,
                "paths": paths,
                "weight": _finite_float(node, "weight", 1.0),
                "resource_cost": rcost,
                "required_capabilities": req_caps,
                "verification_criteria": ver,
                "compensation": comp_str,
            }
        )
        return None

    try:
        err = _walk(spec, set())
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if err:
        return _emit({"valid": False, "error": err}, 1)

    return _emit({"valid": True, "goal": args.goal, "risk_class": args.risk, "primitive_count": len(primitives), "plan_nodes": primitives}, 0)


def cmd_agent(args: argparse.Namespace) -> int:
    """Validate AgentContract boundaries, select diverse verified agents, compose teams, or resolve disagreements."""
    if args.ag_cmd == "compose":
        try:
            reqs_raw = _loads_strict(args.required_capabilities, "required-capabilities JSON") if args.required_capabilities else []
            reqs = _str_list({"r": reqs_raw}, "r") if args.required_capabilities else []
            agents = _loads_strict(args.agents, "agents JSON")
        except (ValueError, json.JSONDecodeError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)
        if not isinstance(agents, list):
            return _emit({"valid": False, "error": "agents must be a JSON array", "is_authorization_grant": False}, 1)
        seen_names: Set[str] = set()
        team: List[Dict[str, Any]] = []
        missing_caps: List[str] = []
        try:
            for a_idx, a in enumerate(agents):
                if not isinstance(a, dict) or not isinstance(a.get("agent"), str) or not str(a["agent"]).strip():
                    raise ValueError(f"agents[{a_idx}] must be an object with non-empty string 'agent'")
                _ = _str_list(a, "capabilities")
                rel_v = float(a.get("reliability", 0.5))
                if isinstance(a.get("reliability"), bool) or not math.isfinite(rel_v):
                    raise ValueError(f"agents[{a_idx}].reliability must be a finite number")
            for cap in reqs:
                matches = [
                    a for a in agents
                    if cap in _str_list(a, "capabilities") and bool(a.get("capability_verified", False)) and a.get("agent") not in seen_names
                ]
                if not matches:
                    missing_caps.append(cap)
                else:
                    best = max(matches, key=lambda x: float(x.get("reliability", 0.5)))
                    seen_names.add(str(best["agent"]))
                    team.append({"agent": best["agent"], "assigned_capability": cap, "independent": bool(best.get("independent", False))})
            coord_overhead = round(max(0.0, (len(team) - 1) * float(args.coord_cost_per_agent)), 4)
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            return _emit({"valid": False, "error": f"agent_compose_error:{exc}", "is_authorization_grant": False}, 1)
        multi_justified = (not args.independent_tasks and args.risk in ("R2", "R3") and any(t["independent"] for t in team)) or (args.independent_tasks and args.parallel_benefit > coord_overhead and len(team) > 1)
        return _emit(
            {
                "valid": len(missing_caps) == 0,
                "single_agent_default_sufficient": not multi_justified,
                "multi_agent_justified": multi_justified,
                "team": team if multi_justified else (team[:1] if team else []),
                "missing_capabilities": missing_caps,
                "coord_overhead": coord_overhead,
                "cycle_or_duplicate_blocked": True,
                "can_expand_authority": False,
                "is_authorization_grant": False,
            },
            0 if not missing_caps else 1,
        )

    if args.ag_cmd == "resolve-disagreement":
        try:
            positions = _loads_strict(args.positions, "positions JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)
        if not isinstance(positions, list) or len(positions) < 2 or not all(isinstance(p, dict) for p in positions):
            return _emit({"valid": False, "error": "positions must be a list of >= 2 agent report objects", "is_authorization_grant": False}, 1)
        try:
            for p_idx, p in enumerate(positions):
                for fld in ("evidence_score", "reasoning_score"):
                    raw_s = p.get(fld, 0.0)
                    if isinstance(raw_s, bool) or not isinstance(raw_s, (int, float)) or not math.isfinite(float(raw_s)):
                        raise ValueError(f"positions[{p_idx}].{fld} must be a finite number")
            ranked_pos = sorted(positions, key=lambda x: (float(x.get("evidence_score", 0.0)), float(x.get("reasoning_score", 0.0))), reverse=True)
            top, second = ranked_pos[0], ranked_pos[1]
            gap = round(float(top.get("evidence_score", 0.0)) - float(second.get("evidence_score", 0.0)), 4)
            ties_count = sum(1 for p in positions if p.get("claim") == top.get("claim"))
            unresolved = gap < 0.25 and top.get("claim") != second.get("claim")
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            return _emit({"valid": False, "error": f"resolve_disagreement_error:{exc}", "is_authorization_grant": False}, 1)
        return _emit(
            {
                "valid": True,
                "disputed_claims": list({str(p.get("claim", "")) for p in positions}),
                "majority_vote_used": False,
                "evidence_gap": gap,
                "unresolved_disagreement_preserved": unresolved,
                "selected_position": None if unresolved else top.get("agent"),
                "recommended_action": "ACQUIRE_DECISIVE_EVIDENCE" if unresolved else "PROCEED_WITH_HIGHER_EVIDENCE_CLAIM",
                "majority_count_ignored": ties_count,
                "is_authorization_grant": False,
            },
            0,
        )

    if args.ag_cmd == "argue":
        try:
            spec = _loads_strict(args.spec, "argument JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(spec, dict):
            return _emit({"valid": False, "error": "argument must be JSON object"}, 1)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        req = ("agent", "claim", "supporting_evidence", "reasoning", "assumptions", "counterarguments", "confidence_limitations", "verification_requirements")
        missing = [k for k in req if not spec.get(k)]
        if missing:
            return _emit({"valid": False, "error": "incomplete_argument_record", "missing": missing}, 1)
        return _emit(
            {
                "valid": True,
                "agent": spec["agent"],
                "claim": spec["claim"],
                "supporting_evidence": spec["supporting_evidence"],
                "reasoning": spec["reasoning"],
                "assumptions": spec["assumptions"],
                "counterarguments": spec["counterarguments"],
                "confidence_limitations": spec["confidence_limitations"],
                "verification_requirements": spec["verification_requirements"],
                "majority_vote_not_proof": True,
            },
            0,
        )

    if args.ag_cmd == "capabilities":
        req_caps = [x.strip() for x in args.required_capabilities.split(",") if x.strip()]
        if not req_caps:
            return _emit({"valid": False, "error": "required_capabilities must be non-empty"}, 1)
        res = _pkg_fn("v11", "map_capability_roles")(req_caps)
        return _emit(res, 0 if res.get("valid") else 1)

    if args.ag_cmd == "message":
        try:
            spec = _loads_strict(args.spec, "typed agent message JSON")
            if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
                return _emit({"valid": False, "error": "secret_rejected"}, 1)
            res = _pkg_fn("v11", "validate_typed_message")(spec)
            return _emit(res, 0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    if args.ag_cmd == "contract":
        try:
            spec = _loads_strict(args.spec, "agent contract JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(spec, dict):
            return _emit({"valid": False, "error": "agent contract must be a JSON object"}, 1)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        try:
            if _strict_bool(spec, "can_expand_authority", False):
                return _emit({"valid": False, "error": "delegated_agent_cannot_expand_authority"}, 1)
            rc = spec.get("risk_class", "R1")
            if not isinstance(rc, str) or rc not in RISK_ORDER:
                return _emit({"valid": False, "error": f"invalid risk_class:{rc!r}"}, 1)
            if rc in ("R2", "R3") and not _strict_bool(spec, "independent_verification_required", False):
                return _emit({"valid": False, "error": f"{rc}_assignment_requires_independent_verification"}, 1)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        str_reqs = ("agent", "role", "objective", "scope")
        col_reqs = ("prohibited_actions", "evidence_requirements", "resource_budget", "escalation_conditions")
        missing: List[str] = [k for k in str_reqs if not isinstance(spec.get(k), str) or not spec[k].strip()]
        if not isinstance(spec.get("allowed_tools"), list):
            missing.append("allowed_tools")
        for k in col_reqs:
            v = spec.get(k)
            if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v):
                missing.append(k)
        if missing:
            return _emit({"valid": False, "error": "incomplete_agent_contract", "missing": missing}, 1)
        return _emit({"valid": True, "agent": spec["agent"], "role": spec["role"], "risk_class": rc, "authority_expansion_blocked": True}, 0)

    try:
        agents = _loads_strict(args.agents, "agents JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(agents, list) or not agents:
        return _emit({"error": "agents must be a non-empty JSON array"}, 1)

    min_rel = 0.7 if args.risk in ("R2", "R3") else 0.0
    eligible: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for ag in agents:
            if not isinstance(ag, dict):
                return _emit({"error": "each agent entry must be a JSON object"}, 1)
            name = str(ag.get("agent", "unknown"))
            domains = _str_list(ag, "domains")
            if args.domain not in domains:
                rejected.append({"agent": name, "reason": "domain_mismatch"})
                continue
            if not _strict_bool(ag, "capability_verified", False):
                rejected.append({"agent": name, "reason": "capability_not_verified"})
                continue
            if args.exclude_correlated and str(ag.get("family", "")) == args.exclude_correlated:
                rejected.append({"agent": name, "reason": f"correlated_failure_family:{args.exclude_correlated}"})
                continue
            rel = _finite_float(ag, "reliability", 0.5)
            if rel < min_rel:
                rejected.append({"agent": name, "reason": f"reliability_below_{args.risk}_minimum:{rel}<{min_rel}"})
                continue
            cost = _finite_float(ag, "cost", 1.0)
            score = round(rel * 2.0 - 0.25 * cost, 4)
            eligible.append({"agent": name, "role": ag.get("role", "specialist"), "reliability": rel, "cost": cost, "selection_score": score})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    if not eligible:
        return _emit({"valid": False, "error": "no_eligible_agent", "domain": args.domain, "risk": args.risk, "min_reliability": min_rel, "rejected": rejected}, 1)
    eligible.sort(key=lambda x: x["selection_score"], reverse=True)
    return _emit({"valid": True, "domain": args.domain, "risk": args.risk, "min_reliability": min_rel, "selected": eligible[0], "ranked": eligible, "rejected": rejected}, 0)


def cmd_exec_state(args: argparse.Namespace) -> int:
    """Validate ExecutiveState integrated with canonical TASK_TRANSITIONS (no competing FSM)."""
    try:
        spec = _loads_strict(args.spec, "ExecutiveState JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "ExecutiveState must be a JSON object"}, 1)
    if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)

    req_strs = ("active_task", "current_objective", "cognitive_mode", "fsm_state", "current_risk")
    for k in req_strs:
        if not isinstance(spec.get(k), str) or not spec[k].strip():
            return _emit({"valid": False, "error": f"missing or invalid string field: {k}"}, 1)
    if spec["fsm_state"] not in TASK_TRANSITIONS:
        return _emit({"valid": False, "error": f"invalid fsm_state (must match TASK_TRANSITIONS): {spec['fsm_state']!r}"}, 1)
    if spec["cognitive_mode"] not in V3_COGNITIVE_MODES:
        return _emit({"valid": False, "error": f"invalid v3 cognitive_mode: {spec['cognitive_mode']!r}"}, 1)
    if spec["current_risk"] not in RISK_ORDER:
        return _emit({"valid": False, "error": f"invalid current_risk: {spec['current_risk']!r}"}, 1)
    try:
        prio = _finite_float(spec, "priority", 0.0)
        budget = spec.get("resource_budget")
        if isinstance(budget, bool) or not isinstance(budget, (int, float, dict)):
            return _emit({"valid": False, "error": "resource_budget must be a non-negative finite number or object"}, 1)
        if isinstance(budget, dict):
            if not budget:
                return _emit({"valid": False, "error": "resource_budget object must not be empty"}, 1)
            for bk, bv in budget.items():
                if isinstance(bv, bool) or not isinstance(bv, (int, float)) or not math.isfinite(float(bv)) or float(bv) < 0.0:
                    return _emit({"valid": False, "error": f"resource_budget[{bk!r}] must be finite and >= 0"}, 1)
        elif not math.isfinite(float(budget)) or float(budget) < 0.0:
            return _emit({"valid": False, "error": "resource_budget must be finite and >= 0"}, 1)
        stops = _str_list(spec, "stop_conditions")
        comps = _str_list(spec, "completion_requirements")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not stops or not comps:
        return _emit({"valid": False, "error": "stop_conditions and completion_requirements must be non-empty string lists"}, 1)

    return _emit(
        {
            "valid": True,
            "active_task": spec["active_task"],
            "fsm_state": spec["fsm_state"],
            "cognitive_mode": spec["cognitive_mode"],
            "priority": prio,
            "current_risk": spec["current_risk"],
            "single_authoritative_fsm": True,
        },
        0,
    )


def _build_reasoning_trace(mode: str, risk: str) -> Dict[str, Any]:
    return {
        "mode": mode,
        "assumptions": [f"{mode} preconditions verified against available evidence"],
        "evidence_basis": "explicit_cli_inputs_and_state",
        "intermediate_conclusion": f"{mode}_selected_for_{risk}",
        "confidence": "medium" if risk in ("R2", "R3") else "high",
        "limitations": "Deterministic structural routing; domain claims still require primary evidence",
        "alternatives": ["Symbolic", "Empirical"] if mode != "Symbolic" else ["Deductive", "Empirical"],
        "verification_requirements": ["observed_evidence_check"] if risk in ("R0", "R1") else ["observed_evidence_check", "adversarial_disconfirmation"],
    }


def cmd_reason(args: argparse.Namespace) -> int:
    """Unified 18-Form Hybrid Reasoning Coordinator with structured per-operation traces."""
    selected: List[str] = ["Symbolic"]
    if getattr(args, "deductive", False):
        selected.append("Deductive")
    if getattr(args, "inductive", False):
        selected.append("Inductive")
    if getattr(args, "abductive", False) or args.semantic:
        selected.append("Abductive")
    if getattr(args, "bayesian", False):
        selected.append("Bayesian")
    if args.uncertainty_high or args.risk in ("R2", "R3"):
        selected.append("Probabilistic")
    if args.quantitative:
        selected.append("Mathematical")
    if getattr(args, "logical_constraint", False):
        selected.append("LogicalConstraint")
    if args.causal_claim:
        selected.append("Causal")
    if args.relational:
        selected.append("Relational")
    if args.scientific:
        selected.append("Scientific")
    if args.risk == "R3" or args.adversarial:
        selected.append("Adversarial")
    if getattr(args, "counterfactual", False):
        selected.append("Counterfactual")
    if getattr(args, "systems", False):
        selected.append("SystemsThinking")
    if args.strategic or getattr(args, "irreversible", False):
        selected.append("Strategic")
    if args.empirical:
        selected.append("Empirical")
    if getattr(args, "error_consequences", "") == "high":
        selected.extend(["Adversarial", "Probabilistic"])
    if getattr(args, "required_precision", "") == "high":
        selected.extend(["Deductive", "Mathematical"])
    if getattr(args, "irreversible", False):
        selected.extend(["Counterfactual", "Adversarial"])
    if getattr(args, "expected_info_gain", -1.0) >= 0.5:
        selected.extend(["Scientific", "Bayesian"])
    if getattr(args, "evidence_limited", False):
        selected.append("Abductive")

    temporal_issues: List[str] = []
    if args.temporal_events:
        selected.append("Temporal")
        try:
            tev = _loads_strict(args.temporal_events, "temporal events JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(tev, list):
            return _emit({"valid": False, "error": "temporal_events must be a JSON array"}, 1)
        times: Dict[str, float] = {}
        try:
            for item in tev:
                if not isinstance(item, dict):
                    return _emit({"valid": False, "error": "each temporal event must be an object"}, 1)
                eid = _req_str(item, "id")
                ts = _finite_float(item, "ts", 0.0)
                times[eid] = ts
                if "deadline" in item and item["deadline"] is not None:
                    dl = _finite_float(item, "deadline", ts)
                    if ts > dl:
                        temporal_issues.append(f"deadline_missed:{eid}:{ts}>{dl}")
            for item in tev:
                eid = item["id"].strip()
                for after_id in _str_list(item, "after"):
                    if after_id in times and times[eid] < times[after_id]:
                        temporal_issues.append(f"temporal_order_violation:{eid}<{after_id}")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    analogy_check: Dict[str, Any] | None = None
    if args.analogy_spec:
        selected.append("Analogical")
        try:
            an = _loads_strict(args.analogy_spec, "analogy JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(an, dict):
            return _emit({"valid": False, "error": "analogy_spec must be a JSON object"}, 1)
        try:
            src = _req_str(an, "source_domain")
            tgt = _req_str(an, "target_domain")
            breaks = _str_list(an, "failure_boundaries")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not breaks:
            return _emit({"valid": False, "error": "analogical reasoning requires explicit failure_boundaries"}, 1)
        analogy_check = {"source": src, "target": tgt, "failure_boundaries": breaks, "validated": True}

    dedup_selected = list(dict.fromkeys(selected))
    ok = len(temporal_issues) == 0
    payload: Dict[str, Any] = {
        "valid": ok,
        "available_reasoning_modes": list(REASONING_MODES),
        "selected_modes": dedup_selected,
        "skipped_unneeded_count": len(REASONING_MODES) - len(dedup_selected),
        "reasoning_trace": [_build_reasoning_trace(m, args.risk) for m in dedup_selected],
        "temporal_issues": temporal_issues,
        "analogy_check": analogy_check,
        "provenance": "deterministic_18form_reasoning_coordinator",
        "assumptions": ["Only flagged/evidence-justified engines invoked"],
        "limitations": "Coordinates symbolic checks & method routing; does not fabricate semantic proofs",
    }
    obj_arg = getattr(args, "objective", "").strip()
    if getattr(args, "protocol", False) or obj_arg:
        try:
            cons = [c.strip() for c in getattr(args, "constraints", "").split(",") if c.strip()]
            evs = [e.strip() for e in getattr(args, "evidence_refs", "").split(",") if e.strip()]
            payload["compact_reasoning_record"] = _build_compact_protocol(
                obj_arg or "adaptive_reasoning_selection",
                constraints=cons,
                evidence_refs=evs,
                state="PLANNING" if ok else "BLOCKED",
                decision="+".join(dedup_selected),
                next_action="verify_temporal_constraints" if not ok else "execute_selected_reasoning",
                risk=args.risk,
                uncertainty="high" if args.uncertainty_high else "low",
            )
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
    return _emit(payload, 0 if ok else 1)


def cmd_cog_fsm(args: argparse.Namespace) -> int:
    """Validate 16-state Cognitive FSM transitions across V10..V14 extended state mappings & TASK_TRANSITIONS."""
    frm10 = getattr(args, "v10_from", "")
    to10 = getattr(args, "v10_to", "")
    frm11 = getattr(args, "v11_from", "")
    to11 = getattr(args, "v11_to", "")
    frm12 = getattr(args, "v12_from", "")
    to12 = getattr(args, "v12_to", "")
    frm13 = getattr(args, "v13_from", "")
    to13 = getattr(args, "v13_to", "")
    frm14 = getattr(args, "v14_from", "")
    to14 = getattr(args, "v14_to", "")
    frm15 = getattr(args, "v15_from", "")
    to15 = getattr(args, "v15_to", "")
    frm16 = getattr(args, "v16_from", "")
    to16 = getattr(args, "v16_to", "")
    frm17 = getattr(args, "v17_from", "")
    to17 = getattr(args, "v17_to", "")
    if bool(frm10) != bool(to10):
        return _emit({"valid": False, "error": "v10_from_and_v10_to_must_both_be_provided"}, 1)
    if bool(frm11) != bool(to11):
        return _emit({"valid": False, "error": "v11_from_and_v11_to_must_both_be_provided"}, 1)
    if bool(frm12) != bool(to12):
        return _emit({"valid": False, "error": "v12_from_and_v12_to_must_both_be_provided"}, 1)
    if bool(frm13) != bool(to13):
        return _emit({"valid": False, "error": "v13_from_and_v13_to_must_both_be_provided"}, 1)
    if bool(frm14) != bool(to14):
        return _emit({"valid": False, "error": "v14_from_and_v14_to_must_both_be_provided"}, 1)
    if bool(frm15) != bool(to15):
        return _emit({"valid": False, "error": "v15_from_and_v15_to_must_both_be_provided"}, 1)
    if bool(frm16) != bool(to16):
        return _emit({"valid": False, "error": "v16_from_and_v16_to_must_both_be_provided"}, 1)
    if bool(frm17) != bool(to17):
        return _emit({"valid": False, "error": "v17_from_and_v17_to_must_both_be_provided"}, 1)
    active_gens = sum(1 for f in (frm10, frm11, frm12, frm13, frm14, frm15, frm16, frm17, args.from_state or args.to_state) if bool(f))
    if active_gens > 1:
        err = "cannot_mix_v10_and_v11_flags" if (frm10 and frm11 and not frm12 and not frm13 and not frm14 and not frm15 and not frm16 and not frm17 and not args.from_state) else "cannot_mix_canonical_and_extended_state_flags"
        return _emit({"valid": False, "error": err}, 1)
    if frm17:
        v17 = importlib.import_module("v17")
        frm = v17.V17_EXTENDED_STATE_MAP.get(frm17, "")
        to = v17.V17_EXTENDED_STATE_MAP.get(to17, "")
    elif frm16:
        v16 = importlib.import_module("v16")
        frm = v16.V16_EXTENDED_STATE_MAP.get(frm16, "")
        to = v16.V16_EXTENDED_STATE_MAP.get(to16, "")
    elif frm15:
        v15 = importlib.import_module("v15")
        frm = v15.V15_EXTENDED_STATE_MAP.get(frm15, "")
        to = v15.V15_EXTENDED_STATE_MAP.get(to15, "")
    elif frm14:
        v14 = importlib.import_module("v14")
        frm = v14.V14_EXTENDED_STATE_MAP.get(frm14, "")
        to = v14.V14_EXTENDED_STATE_MAP.get(to14, "")
    elif frm13:
        v13 = importlib.import_module("v13")
        frm = v13.V13_EXTENDED_STATE_MAP.get(frm13, "")
        to = v13.V13_EXTENDED_STATE_MAP.get(to13, "")
    elif frm12:
        v12 = importlib.import_module("v12")
        frm = v12.V12_EXTENDED_STATE_MAP.get(frm12, "")
        to = v12.V12_EXTENDED_STATE_MAP.get(to12, "")
    elif frm11:
        v11 = importlib.import_module("v11")
        frm = v11.V11_EXTENDED_STATE_MAP.get(frm11, "")
        to = v11.V11_EXTENDED_STATE_MAP.get(to11, "")
    elif frm10:
        frm = V10_EXTENDED_STATE_MAP.get(frm10, "")
        to = V10_EXTENDED_STATE_MAP.get(to10, "")
    else:
        frm = args.from_state
        to = args.to_state
    if not frm or not to:
        return _emit({"valid": False, "error": "must provide either --from-state/--to-state, --v10-from/--v10-to, --v11-from/--v11-to, --v12-from/--v12-to, --v13-from/--v13-to, --v14-from/--v14-to, --v15-from/--v15-to, --v16-from/--v16-to, or --v17-from/--v17-to"}, 1)
    if frm not in COG_STATES or to not in COG_STATES:
        return _emit({"valid": False, "error": "unknown cognitive state"}, 1)
    intra_v16_ok = False
    if frm16 and to16 and frm == to and frm16 != to16:
        stages16 = _pkg_fn("v16", "V16_LIFECYCLE_STAGES")
        intra_v16_ok = stages16.index(to16) == stages16.index(frm16) + 1
    intra_v17_ok = False
    if frm17 and to17 and frm == to and frm17 != to17:
        stages17 = _pkg_fn("v17", "V17_LIFECYCLE_STAGES")
        intra_v17_ok = stages17.index(to17) == stages17.index(frm17) + 1
    if to not in COG_TRANSITIONS[frm] and not intra_v16_ok and not intra_v17_ok:
        return _emit(
            {
                "valid": False,
                "legal_transition": False,
                "from": frm,
                "to": to,
                "allowed": sorted(COG_TRANSITIONS[frm]),
                "error": f"illegal cognitive transition {frm} -> {to}",
            },
            1,
        )
    if args.retry_count < 0 or args.max_retries < 0 or args.timeout_s <= 0:
        return _emit({"valid": False, "error": "retry_count>=0, max_retries>=0, timeout_s>0 required"}, 1)
    preconditions_met = True
    reasons: List[str] = []
    if to == "EXECUTING" and args.risk in ("R2", "R3") and not args.governance_approved:
        preconditions_met = False
        reasons.append("R2/R3 execution requires governance approval before EXECUTING")
    if to == "EXECUTING" and frm == "UNDERSTANDING" and args.risk in ("R2", "R3"):
        preconditions_met = False
        reasons.append("R2/R3 cannot bypass PLANNING/GOVERNANCE_CHECK directly from UNDERSTANDING")
    if to == "COMPLETED" and not args.verify_passed and not (args.profile == "NANO" and args.risk == "R0"):
        preconditions_met = False
        reasons.append("COMPLETED requires verification gate pass (unless NANO R0 trivial read-only)")
    if to == "RECOVERING" and args.retry_count > args.max_retries:
        preconditions_met = False
        reasons.append(f"retry budget exceeded ({args.retry_count}>{args.max_retries})")
    return _emit(
        {
            "valid": preconditions_met,
            "legal_transition": True,
            "preconditions_met": preconditions_met,
            "reasons": reasons,
            "from": frm,
            "to": to,
            "task_id": args.task_id,
            "profile": args.profile,
            "risk_class": args.risk,
            "retry_count": args.retry_count,
            "timeout_s": args.timeout_s,
            "bound_task_fsm_state": COG_TO_TASK_FSM[to],
            "v10_extended_stage": to10 or to,
            "v11_extended_stage": to11 or to10 or to,
            "total_cognitive_states": len(COG_STATES),
        },
        0 if preconditions_met else 1,
    )


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Unified V7 Executive Pipeline planner with profile-aware stage bypass & verification guarantees."""
    bypassed: List[str] = []
    if args.profile in ("NANO", "LITE") and args.risk in ("R0", "R1") and not args.uncertainty_high and not args.multi_subsystem:
        bypassed = ["CONTEXT_AND_MEMORY_RETRIEVAL", "WORLD_MODELING", "HYPOTHESIS_AND_REASONING", "STRATEGY_AND_PLANNING"]
        if args.profile == "NANO" and args.action_type == "read_only":
            bypassed.extend(["GOVERNANCE_AND_AUTHORIZATION", "LEARNING"])
    elif args.profile == "STANDARD" and args.risk == "R0" and not args.uncertainty_high:
        bypassed = ["WORLD_MODELING", "STRATEGY_AND_PLANNING"]

    active_stages = [s for s in PIPELINE_STAGES if s not in bypassed]
    verification_gate = "lightweight_self_check" if (args.profile == "NANO" and args.action_type == "read_only" and args.risk == "R0") else "mandatory_evidence_verification"
    if args.risk in ("R2", "R3") or args.profile == "MISSION_CRITICAL":
        verification_gate = "independent_adversarial_verification"
    degraded_mode = {
        "on_tool_failure": "fallback_to_read_only_analysis_and_report_gap",
        "on_budget_exhaustion": "freeze_new_research_and_verify_partial_result",
        "on_verification_failure": "enter_RECOVERING_do_not_claim_completion",
    }
    return _emit(
        {
            "valid": True,
            "task_id": args.task_id,
            "profile": args.profile,
            "risk_class": args.risk,
            "action_type": args.action_type,
            "stages": list(PIPELINE_STAGES),
            "active_stages": active_stages,
            "bypassed_stages": bypassed,
            "active_stage": args.current_stage,
            "verification_gate": verification_gate,
            "degraded_mode": degraded_mode,
            "learning_emitted": "LEARNING" in active_stages,
            "provenance": "v7_unified_executive_coordinator",
        },
        0,
    )


def cmd_opportunity(args: argparse.Namespace) -> int:
    """Opportunity Intelligence Engine: rank bottlenecks & simplifications without cutting verification."""
    try:
        sigs = _loads_strict(args.signals, "opportunity signals JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(sigs, list) or not sigs:
        return _emit({"valid": False, "error": "signals must be a non-empty JSON array"}, 1)

    ranked: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for s in sigs:
            if not isinstance(s, dict):
                return _emit({"valid": False, "error": "each opportunity signal must be an object"}, 1)
            oid = _req_str(s, "id")
            cat = s.get("category", "")
            if not isinstance(cat, str) or cat not in OPPORTUNITY_CATEGORIES:
                return _emit({"valid": False, "error": f"invalid opportunity category on {oid!r}: {cat!r}"}, 1)
            if not _strict_bool(s, "preserves_verification", True):
                rejected.append({"id": oid, "reason": "cannot_reduce_verification_for_efficiency"})
                continue
            imp = _finite_float(s, "impact", 1.0)
            urg = _finite_float(s, "urgency", 1.0)
            eff = max(0.5, _finite_float(s, "effort", 1.0))
            lev = round((imp * 1.5 + urg) / eff, 4)
            ranked.append({"opportunity_id": oid, "category": cat, "title": str(s.get("title", oid)), "leverage_score": lev, "effort": eff, "preserves_verification": True})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    ranked.sort(key=lambda x: x["leverage_score"], reverse=True)
    return _emit({"valid": bool(ranked), "ranked_opportunities": ranked, "rejected": rejected}, 0 if ranked else 1)


def cmd_crm(args: argparse.Namespace) -> int:
    """Cognitive Resource Manager: allocate depth, research, parallelism, simulation & verification."""
    deterministic_sufficient = (args.complexity == "DIRECT") and (args.risk in ("R0", "R1")) and not args.uncertainty_high
    need_research = args.uncertainty_high or args.missing_evidence
    need_multi_agent = args.complexity in ("DEEP", "INTENSIVE") or args.multi_subsystem or args.risk == "R3"
    need_parallel = need_multi_agent and args.independent_workstreams
    need_simulation = args.irreversible and (args.uncertainty_high or args.risk in ("R2", "R3"))
    depth = "DEEP" if (args.risk == "R3" or args.complexity in ("DEEP", "INTENSIVE")) else ("FOCUSED" if args.complexity == "FOCUSED" or args.uncertainty_high else "FAST")
    verif_tier = "V4_INDEPENDENT" if (args.risk in ("R2", "R3") or args.irreversible) else ("V2_TARGETED" if depth != "FAST" else "V1_SMOKE")
    return _emit(
        {
            "reasoning_depth": depth,
            "deterministic_sufficient": deterministic_sufficient,
            "research_justified": need_research,
            "multi_agent_justified": need_multi_agent,
            "parallelism_worthwhile": need_parallel,
            "simulation_justified": need_simulation,
            "verification_tier": verif_tier,
            "never_reduces_verification_for_efficiency": True,
        },
        0,
    )


def cmd_eval_reasoning(args: argparse.Namespace) -> int:
    """Cognitive evaluation gate: never rewards reasoning length; checks 7 soundness properties."""
    try:
        spec = _loads_strict(args.spec, "reasoning evaluation JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    criteria = ("correct", "evidence_supported", "consistent", "calibrated", "efficient", "generalizable", "counterexample_checked")
    failed: List[str] = []
    try:
        for k in criteria:
            if not _strict_bool(spec, k, False):
                failed.append(k)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    ok = len(failed) == 0
    return _emit(
        {
            "valid": ok,
            "criteria_checked": list(criteria),
            "failed_criteria": failed,
            "length_rewarded": False,
        },
        0 if ok else 1,
    )


def cmd_exec_decide(args: argparse.Namespace) -> int:
    """V9 Layer 1 Unified Executive Decision & 13-Mode Portfolio Selector."""
    is_trivial = args.complexity == "DIRECT" and args.risk in ("R0", "R1") and not args.uncertainty_high
    modes: List[str] = ["DIRECT"] if is_trivial else ["ANALYTICAL", "EXECUTION"]
    if args.unfamiliar:
        modes.append("EXPLORATORY")
    if args.scientific:
        modes.append("SCIENTIFIC")
    if args.quantitative:
        modes.append("MATHEMATICAL")
    if args.creative:
        modes.append("CREATIVE")
    if args.multi_subsystem:
        modes.append("SYSTEMS")
    if args.strategic:
        modes.append("STRATEGIC")
    if args.risk in ("R2", "R3") or args.adversarial:
        modes.append("ADVERSARIAL")
    if args.predictive:
        modes.append("PREDICTIVE")
    if args.recovering:
        modes.append("RECOVERY")
    if not is_trivial:
        modes.append("METACOGNITIVE")
    dedup_modes = list(dict.fromkeys(modes))
    v_req = "lightweight_self_check" if is_trivial else ("independent_adversarial_verification" if args.risk in ("R2", "R3") else "observed_evidence_verification")
    try:
        alts = _loads_strict(args.alternatives, "alternatives JSON") if args.alternatives else []
        ev = _loads_strict(args.relevant_evidence, "evidence JSON") if args.relevant_evidence else []
        cons = _loads_strict(args.constraints, "constraints JSON") if args.constraints else []
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    return _emit(
        {
            "valid": True,
            "decision": args.decision,
            "alternatives": alts,
            "relevant_evidence": ev,
            "constraints": cons,
            "expected_outcome": args.expected_outcome,
            "risk": args.risk,
            "resource_cost": args.resource_cost,
            "selection_reason": args.selection_reason,
            "verification_requirement": v_req,
            "intelligence_modes": dedup_modes,
            "horizon": args.horizon,
            "trivial_skipped": is_trivial,
            "host_model_disclaimer": "Deterministic executive routing only; semantic reasoning remains host-model responsibility",
        },
        0,
    )


def cmd_problem_model(args: argparse.Namespace) -> int:
    """V9 Layer 3 Problem Representation & Dynamic World-State Engine."""
    try:
        spec = _loads_strict(args.spec, "problem model JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    p_class = spec.get("problem_class", "")
    if p_class not in PROBLEM_CLASSES:
        return _emit({"valid": False, "error": f"invalid problem_class: {p_class!r}", "supported": list(PROBLEM_CLASSES)}, 1)
    req = ("problem_id", "objective", "variables", "constraints", "initial_state", "desired_state", "available_actions")
    missing = [k for k in req if spec.get(k) is None or (isinstance(spec.get(k), str) and not str(spec.get(k)).strip())]
    if missing:
        return _emit({"valid": False, "error": "incomplete_problem_model", "missing": missing}, 1)
    tags = spec.get("state_epistemic_tags", {})
    if tags and (not isinstance(tags, dict) or not all(v in WORLD_STATE_KINDS for v in tags.values())):
        return _emit({"valid": False, "error": f"state_epistemic_tags values must be in {WORLD_STATE_KINDS}"}, 1)
    return _emit(
        {
            "valid": True,
            "problem_id": spec["problem_id"],
            "problem_class": p_class,
            "variable_count": len(spec["variables"]) if isinstance(spec["variables"], (list, dict)) else 1,
            "constraint_count": len(spec["constraints"]) if isinstance(spec["constraints"], list) else 1,
            "action_count": len(spec["available_actions"]) if isinstance(spec["available_actions"], list) else 1,
            "state_epistemic_tags": tags,
            "supported_state_kinds": list(WORLD_STATE_KINDS),
        },
        0,
    )


def cmd_discover_solutions(args: argparse.Namespace) -> int:
    """V9 Layer 4 Bounded Solution Discovery: deduplicate, constraint-filter, prune dominated, beam-select."""
    if not (1 <= args.beam_width <= 5):
        return _emit({"valid": False, "error": "beam_width must be between 1 and 5"}, 1)
    try:
        candidates = _loads_strict(args.candidates, "candidates JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(candidates, list) or not candidates:
        return _emit({"valid": False, "error": "candidates must be non-empty JSON list"}, 1)

    seen_sigs: Set[str] = set()
    dups: List[str] = []
    pruned: List[Dict[str, str]] = []
    feasible: List[Dict[str, Any]] = []
    try:
        for item in candidates:
            if not isinstance(item, dict):
                return _emit({"valid": False, "error": "each candidate must be an object"}, 1)
            cid = str(item.get("name", "unnamed"))
            sig = " ".join(str(item.get("approach", cid)).lower().split())
            if sig in seen_sigs:
                dups.append(cid)
                pruned.append({"name": cid, "reason": "duplicate_approach"})
                continue
            seen_sigs.add(sig)
            if not _strict_bool(item, "constraints_ok", True) or not _strict_bool(item, "feasible", True):
                pruned.append({"name": cid, "reason": "infeasible_or_constraint_violation"})
                continue
            corr = _finite_float(item, "correctness", 0.7)
            evid = _finite_float(item, "evidence", 0.5)
            rev = _finite_float(item, "reversibility", 0.8)
            comp = _finite_float(item, "complexity", 0.5)
            cost = _finite_float(item, "resource_cost", 0.5)
            risk = _finite_float(item, "risk", 0.3)
            vdiff = _finite_float(item, "verify_difficulty", 0.3)
            score = round((1.5 * corr + evid + 0.6 * rev) - (0.5 * comp + 0.5 * cost + 0.8 * risk + 0.3 * vdiff), 4)
            feasible.append({"name": cid, "correctness": corr, "evidence": evid, "reversibility": rev, "resource_cost": cost, "risk": risk, "score": score})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    survivors: List[Dict[str, Any]] = []
    for a in feasible:
        dom = False
        for b in feasible:
            if a is b:
                continue
            if (b["correctness"] >= a["correctness"] and b["evidence"] >= a["evidence"] and b["reversibility"] >= a["reversibility"] and b["resource_cost"] <= a["resource_cost"] and b["risk"] <= a["risk"]) and (b["correctness"] > a["correctness"] or b["evidence"] > a["evidence"] or b["resource_cost"] < a["resource_cost"] or b["risk"] < a["risk"]):
                dom = True
                break
        if dom:
            pruned.append({"name": a["name"], "reason": "pareto_dominated"})
        else:
            survivors.append(a)

    survivors.sort(key=lambda x: x["score"], reverse=True)
    beam = survivors[: args.beam_width]
    if not beam:
        return _emit({"valid": False, "error": "no_feasible_solutions_found", "pruned_candidates": pruned, "duplicates_removed": dups}, 1)
    return _emit(
        {
            "valid": True,
            "problem_id": args.problem_id,
            "search_strategy": f"bounded_beam_branch_and_bound(width={args.beam_width})",
            "candidates_considered": len(candidates),
            "selected_candidate": beam[0]["name"],
            "beam_alternatives": beam,
            "pruned_candidates": pruned,
            "duplicates_removed": dups,
        },
        0,
    )


def cmd_refine(args: argparse.Namespace) -> int:
    """V9 Layer 4 Counterexample-Driven Refinement: block repeating failed paths without new evidence."""
    if not args.failed_assumption.strip() or not args.counterexample.strip() or not args.invalid_step.strip() or not args.revised_hypothesis.strip():
        return _emit({"valid": False, "error": "failed_assumption, counterexample, invalid_step, and revised_hypothesis required"}, 1)
    rev_sig = hashlib.sha256(" ".join(args.revised_hypothesis.lower().split()).encode("utf-8")).hexdigest()[:16]
    prior = [p.strip() for p in args.prior_failed_hashes.split(",") if p.strip()] if args.prior_failed_hashes else []
    if rev_sig in prior and not args.new_evidence.strip():
        return _emit(
            {
                "valid": False,
                "error": "repeated_failed_path_without_new_evidence",
                "hypothesis_hash": rev_sig,
                "action_required": "supply_new_evidence_or_generate_materially_different_hypothesis",
            },
            1,
        )
    return _emit(
        {
            "valid": True,
            "failed_assumption": args.failed_assumption.strip(),
            "counterexample": args.counterexample.strip(),
            "invalid_step": args.invalid_step.strip(),
            "revised_hypothesis": args.revised_hypothesis.strip(),
            "hypothesis_hash": rev_sig,
            "model_updated": True,
        },
        0,
    )


