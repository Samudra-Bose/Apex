"""Core policy, contract, DAG, cognition, strategy, executive, and schema kernel handlers."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (
    finite_float as _finite_float,
    has_secret_text as _has_secret_text,
    is_sensitive_workspace_cwd,
    loads_strict_json as _loads_strict,
    now_iso as _now_iso,
    req_str as _req_str,
    sha256_file as _sha256_file,
    strict_bool as _strict_bool,
)

from kernel.common_ops import (  # noqa: F401
    CANONICAL_CONTRACTS,
    CAPABILITY_STATES,
    CAUSAL_LEVELS,
    COGNITIVE_MODES,
    COG_STATES,
    CONTROL_MODES,
    EPISTEMIC_STATES,
    PIPELINE_STAGES,
    RISK_ORDER,
    SENSITIVITY_LEVELS,
    SKILL_ROOT,
    _emit,
    _git_state,
    _run,
    _str_list,
)
from kernel.fast_ops import (  # noqa: F401
    cmd_auth_fsm,
    cmd_contract,
    cmd_fsm,
    cmd_policy_matrix,
)


def _paths_overlap(p1: str, p2: str, root: Path | None = None) -> bool:
    if root is not None:
        rp1 = Path(os.path.realpath(root / p1))
        rp2 = Path(os.path.realpath(root / p2))
        if not (rp1.is_relative_to(root) and rp2.is_relative_to(root)):
            return True
        r1, r2 = str(rp1).rstrip("/"), str(rp2).rstrip("/")
        return r1 == r2 or r1.startswith(r2 + "/") or r2.startswith(r1 + "/")
    import posixpath

    n1 = posixpath.normpath(p1).strip("/")
    n2 = posixpath.normpath(p2).strip("/")
    if not n1 or not n2 or n1 == "." or n2 == ".":
        return True
    return n1 == n2 or n1.startswith(n2 + "/") or n2.startswith(n1 + "/")


def _nodes_conflict(a: Dict[str, Any], b: Dict[str, Any], root: Path | None = None) -> bool:
    if a.get("mode", "read") != "write" and b.get("mode", "read") != "write":
        return False
    pa = a.get("paths") or []
    pb = b.get("paths") or []
    if not isinstance(pa, list) or not isinstance(pb, list) or not pa or not pb:
        return True
    return any(_paths_overlap(x, y, root=root) for x in pa for y in pb)


def cmd_dag(args: argparse.Namespace) -> int:
    raw = args.spec
    if raw.startswith("@"):
        spec_path = Path(raw[1:])
        if not spec_path.is_file():
            return _emit({"error": f"spec file not found: {spec_path}"}, 1)
        raw = spec_path.read_text(encoding="utf-8")
    try:
        nodes_in = _loads_strict(raw, "DAG JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(nodes_in, list) or not nodes_in:
        return _emit({"error": "DAG spec must be a non-empty JSON list of nodes"}, 1)

    conditions: Dict[str, Any] = {}
    if args.conditions:
        try:
            cond_raw = _loads_strict(args.conditions, "conditions JSON")
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)
        if not isinstance(cond_raw, dict):
            return _emit({"error": "conditions must be a JSON object"}, 1)
        conditions = cond_raw

    try:
        res_budget = float(args.resource_budget)
    except (TypeError, ValueError):
        return _emit({"error": "resource_budget must be a finite number"}, 1)
    if not math.isfinite(res_budget) or res_budget < 0.0:
        return _emit({"error": "resource_budget must be finite and >= 0"}, 1)

    root_path = Path(args.dir).resolve() if args.dir else None
    nodes: Dict[str, Dict[str, Any]] = {}
    for n in nodes_in:
        if not isinstance(n, dict):
            return _emit({"error": "each DAG node must be a JSON object"}, 1)
        try:
            nid = _req_str(n, "id")
            if nid in nodes:
                return _emit({"error": f"invalid or duplicate node id: {nid!r}"}, 1)
            deps = _str_list(n, "deps")
            if any(not d.strip() for d in deps):
                return _emit({"error": f"node {nid!r} deps must contain non-empty strings"}, 1)
            n["deps"] = deps
            n["paths"] = _str_list(n, "paths")
            _strict_bool(n, "completed", False)
            cost_val = _finite_float(n, "resource_cost", 0.0)
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)
        if cost_val < 0.0:
            return _emit({"error": f"node {nid!r} resource_cost must be >= 0"}, 1)
        nodes[nid] = n

    completed_set = {x.strip() for x in args.completed.split(",") if x.strip()}
    failed_seed = {x.strip() for x in args.failed.split(",") if x.strip()}
    for nid, n in nodes.items():
        if _strict_bool(n, "completed", False):
            completed_set.add(nid)
        for dep in n.get("deps", []):
            if dep == nid:
                return _emit({"valid": False, "error": f"self_dependency:{nid}"}, 1)
            if dep not in nodes:
                return _emit({"valid": False, "error": f"missing_dependency:{nid}->{dep}"}, 1)

    # Prune conditional branches whose declared condition evaluates False
    skipped_by_condition: Set[str] = set()
    changed = True
    while changed:
        changed = False
        for nid, n in nodes.items():
            if nid in skipped_by_condition:
                continue
            cond_key = n.get("condition")
            cond_false = isinstance(cond_key, str) and cond_key in conditions and conditions[cond_key] is False
            dep_skipped = any(d in skipped_by_condition for d in n.get("deps", []))
            if cond_false or dep_skipped:
                skipped_by_condition.add(nid)
                changed = True

    # Propagate failures transitively to downstream dependents
    blocked_by_failure: Set[str] = set()
    changed = True
    bad_roots = set(failed_seed)
    while changed:
        changed = False
        for nid, n in nodes.items():
            if nid not in bad_roots and nid not in blocked_by_failure and nid not in skipped_by_condition:
                if any(d in bad_roots or d in blocked_by_failure for d in n.get("deps", [])):
                    blocked_by_failure.add(nid)
                    changed = True

    # Kahn's algorithm for cycle detection & topological waves on remaining runnable nodes
    remaining = {nid for nid in nodes if nid not in completed_set and nid not in bad_roots and nid not in blocked_by_failure and nid not in skipped_by_condition}
    indeg: Dict[str, int] = {nid: 0 for nid in remaining}
    children: Dict[str, List[str]] = {nid: [] for nid in remaining}
    for nid in remaining:
        for dep in nodes[nid].get("deps", []):
            if dep in remaining:
                indeg[nid] += 1
                children[dep].append(nid)

    from collections import deque

    q = deque(sorted(nid for nid, d in indeg.items() if d == 0))
    topo_order: List[str] = []
    raw_waves: List[List[str]] = []
    while q:
        wave = sorted(q)
        q.clear()
        raw_waves.append(wave)
        for u in wave:
            topo_order.append(u)
            for v in children[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

    if len(topo_order) != len(remaining):
        return _emit({"valid": False, "error": "cycle_detected", "processed": topo_order}, 1)

    # Weighted critical-path & longest-chain analysis
    dist: Dict[str, float] = {}
    depth: Dict[str, int] = {}
    prev_cp: Dict[str, str | None] = {}
    for u in topo_order:
        try:
            w = _finite_float(nodes[u], "weight", 1.0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        preds = [d for d in nodes[u].get("deps", []) if d in remaining]
        if not preds:
            dist[u] = w
            depth[u] = 1
            prev_cp[u] = None
        else:
            best_p = max(preds, key=lambda p: dist[p])
            dist[u] = dist[best_p] + w
            depth[u] = max(depth[p] for p in preds) + 1
            prev_cp[u] = best_p

    crit_path: List[str] = []
    crit_weight = 0.0
    longest_chain = max(depth.values()) if depth else 0
    if dist:
        end_node = max(dist, key=lambda k: dist[k])
        crit_weight = dist[end_node]
        cur: str | None = end_node
        while cur is not None:
            crit_path.append(cur)
            cur = prev_cp[cur]
        crit_path.reverse()

    # Path-aware (and symlink-aware when --dir given) single-writer conflict detection
    writer_conflicts: List[Tuple[str, str]] = []
    execution_waves: List[List[str]] = []
    max_par = max(1, args.max_parallel) if args.max_parallel else 0

    if res_budget > 0.0:
        for nid in remaining:
            if float(nodes[nid].get("resource_cost", 0.0)) > res_budget:
                return _emit({"valid": False, "error": f"node_exceeds_resource_budget:{nid}", "resource_budget": res_budget}, 1)

    for wave in raw_waves:
        pending = list(wave)
        while pending:
            batch: List[str] = []
            batch_cost = 0.0
            deferred: List[str] = []
            for nid in pending:
                ncost = float(nodes[nid].get("resource_cost", 0.0))
                if max_par and len(batch) >= max_par:
                    deferred.append(nid)
                    continue
                if res_budget > 0.0 and batch and (batch_cost + ncost) > res_budget:
                    deferred.append(nid)
                    continue
                conflict = False
                for existing in batch:
                    if _nodes_conflict(nodes[nid], nodes[existing], root=root_path):
                        writer_conflicts.append((existing, nid))
                        conflict = True
                        break
                if conflict:
                    deferred.append(nid)
                else:
                    batch.append(nid)
                    batch_cost += ncost
            execution_waves.append(batch)
            pending = deferred

    return _emit(
        {
            "valid": True,
            "completed_preserved": sorted(completed_set),
            "skipped_by_condition": sorted(skipped_by_condition),
            "blocked_by_failure": sorted(blocked_by_failure),
            "remaining_count": len(remaining),
            "execution_waves": execution_waves,
            "writer_conflicts_serialized": [list(pair) for pair in writer_conflicts],
            "critical_path": crit_path,
            "critical_weight": crit_weight,
            "longest_chain": longest_chain,
            "resource_budget": res_budget if res_budget > 0.0 else None,
        },
        0,
    )


def cmd_cognition(args: argparse.Namespace) -> int:
    # Deterministic cognitive depth & epistemic claim-provenance validator
    mode = "FAST"
    if args.risk == "R3" or args.high_stakes:
        mode = "ADVERSARIAL"
    elif args.external_research:
        mode = "RESEARCH"
    elif args.parallel_independent:
        mode = "MULTI-AGENT"
    elif args.complexity in ("DEEP", "Coordinated", "Intensive") or args.uncertainty_high:
        mode = "DEEP"
    elif args.strict_verify:
        mode = "VERIFIED"
    elif args.complexity in ("FOCUSED", "Focused"):
        mode = "FOCUSED"

    claims_analysis: Dict[str, Any] = {"checked": 0, "non_independent_clusters": [], "contested_or_stale": []}
    if args.claims:
        try:
            claims = _loads_strict(args.claims, "claims JSON")
        except ValueError as exc:
            return _emit({"error": f"invalid claims JSON: {exc}"}, 1)
        if not isinstance(claims, list) or not all(isinstance(c, dict) for c in claims):
            return _emit({"error": "claims must be a JSON array of objects"}, 1)
        prov_map: Dict[str, List[str]] = {}
        for c in claims:
            cid = str(c.get("id", "unknown"))
            st = str(c.get("status", "Assumed"))
            if st not in EPISTEMIC_STATES:
                return _emit({"error": f"invalid_epistemic_state:{st}"}, 1)
            prov = str(c.get("provenance", "")).strip()
            if prov:
                prov_map.setdefault(prov, []).append(cid)
            if st in ("Contested", "Refuted", "Stale"):
                claims_analysis["contested_or_stale"].append({"id": cid, "status": st})
        claims_analysis["checked"] = len(claims)
        claims_analysis["non_independent_clusters"] = [
            {"provenance": p, "claim_ids": ids, "note": "Repeated citations share provenance; not independent evidence"}
            for p, ids in prov_map.items()
            if len(ids) > 1
        ]
    return _emit(
        {
            "recommended_depth": mode,
            "available_modes": list(COGNITIVE_MODES),
            "epistemic_states": list(EPISTEMIC_STATES),
            "claims_analysis": claims_analysis,
        },
        0,
    )


def cmd_strategy(args: argparse.Namespace) -> int:
    # Decision science engine: lexicographic hard-constraint filter, Pareto dominance,
    # Minimax Regret across scenarios, and sensitivity margin.
    try:
        options = _loads_strict(args.options, "options JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(options, list) or not options:
        return _emit({"error": "options must be a non-empty JSON list"}, 1)

    compliant: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for opt in options:
            if not isinstance(opt, dict):
                return _emit({"error": "each option must be a JSON object"}, 1)
            name = str(opt.get("name", "unnamed"))
            if not _strict_bool(opt, "constraints_ok", True):
                rejected.append({"name": name, "reason": "violates_hard_constraint"})
            else:
                compliant.append(opt)

        if not compliant:
            return _emit({"valid": False, "error": "no_constraint_compliant_strategy", "rejected": rejected}, 1)

        # Pareto frontier: maximize value & reversibility, minimize cost & risk
        pareto: List[str] = []
        for a in compliant:
            dominated = False
            va, ca, ra, reva = (
                _finite_float(a, "value", 1.0),
                _finite_float(a, "cost", 1.0),
                _finite_float(a, "risk", 1.0),
                _finite_float(a, "reversibility", 1.0),
            )
            for b in compliant:
                if a is b:
                    continue
                vb, cb, rb, revb = (
                    _finite_float(b, "value", 1.0),
                    _finite_float(b, "cost", 1.0),
                    _finite_float(b, "risk", 1.0),
                    _finite_float(b, "reversibility", 1.0),
                )
                if (vb >= va and revb >= reva and cb <= ca and rb <= ra) and (vb > va or revb > reva or cb < ca or rb < ra):
                    dominated = True
                    break
            if not dominated:
                pareto.append(str(a.get("name", "unnamed")))

        # Minimax Regret & worst-case robustness if scenarios dict {"s1": payoff, ...} is supplied
        has_scenarios = all(isinstance(o.get("scenarios"), dict) and o.get("scenarios") for o in compliant)
        scored: List[Tuple[str, float]] = []
        worst_cases: Dict[str, float] = {}
        if has_scenarios:
            all_s = sorted({s for o in compliant for s in o["scenarios"].keys()})
            best_per_s = {s: max(_finite_float(o["scenarios"], s, 0.0) for o in compliant) for s in all_s}
            for o in compliant:
                vals = [_finite_float(o["scenarios"], s, 0.0) for s in all_s]
                max_regret = max(best_per_s[s] - _finite_float(o["scenarios"], s, 0.0) for s in all_s)
                name = str(o.get("name", "unnamed"))
                worst_cases[name] = min(vals)
                scored.append((name, -max_regret))
            method = "minimax_regret"
        else:
            for o in compliant:
                val = _finite_float(o, "value", 1.0)
                rev = _finite_float(o, "reversibility", 1.0)
                cost = _finite_float(o, "cost", 1.0)
                risk = _finite_float(o, "risk", 1.0)
                score = val + 0.5 * rev - 0.5 * cost - risk
                name = str(o.get("name", "unnamed"))
                worst_cases[name] = round(score - risk, 4)
                scored.append((name, round(score, 4)))
            method = "risk_adjusted_utility"
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    scored.sort(key=lambda x: x[1], reverse=True)
    rec = scored[0][0]
    margin = round(scored[0][1] - scored[1][1], 4) if len(scored) > 1 else None
    most_robust = max(worst_cases, key=lambda k: worst_cases[k])
    compact_card = {
        "decision": rec,
        "alternatives": [n for n, _ in scored[1:4]],
        "evidence": f"method={method};compliant={len(compliant)};pareto={len(pareto)}",
        "assumptions": ["Hard constraints and scenario payoffs evaluated as supplied"],
        "risks": [r["name"] for r in rejected] or [f"worst_case={worst_cases[rec]}"],
        "confidence": "medium" if (margin is None or margin < 0.5) else "high",
        "reversibility": f"most_robust={most_robust}",
        "verification": "verify_constraints_and_post_execution_outcome",
    }
    return _emit(
        {
            "valid": True,
            "method": method,
            "horizon": getattr(args, "horizon", "short_term"),
            "premortem_note": getattr(args, "premortem", "") or "Check failure modes & rollback trigger prior to irreversible action",
            "lexicographic_priority": "AUTHORIZATION > SECURITY > CORRECTNESS > USER_OBJECTIVE > RELIABILITY > EFFICIENCY",
            "rejected_hard_constraints": rejected,
            "pareto_frontier": pareto,
            "ranked_options": [{"name": n, "score": s, "worst_case": worst_cases[n]} for n, s in scored],
            "most_robust_under_wrong_assumptions": most_robust,
            "sensitivity_margin": margin,
            "compact_decision_record": compact_card,
            "RECOMMENDATION": rec,
        },
        0,
    )


def cmd_meta_route(args: argparse.Namespace) -> int:
    # Dual-Speed Cognitive Meta-Controller + 9 UCIF operating modes
    escalate_reasons: List[str] = []
    if not args.reversible:
        escalate_reasons.append("irreversible_operation")
    if args.risk in ("R2", "R3"):
        escalate_reasons.append(f"risk_{args.risk}")
    if args.uncertainty_high:
        escalate_reasons.append("high_uncertainty")
    if args.unexpected_failure:
        escalate_reasons.append("unexpected_failure_escalation")
    if args.multi_subsystem:
        escalate_reasons.append("multi_subsystem_impact")
    if args.strategic:
        escalate_reasons.append("strategic_horizon")

    loop = "SLOW_LOOP" if escalate_reasons else "FAST_LOOP"
    timescale = "STRATEGIC_LOOP" if args.strategic else ("DELIBERATIVE_LOOP" if loop == "SLOW_LOOP" else "FAST_LOOP")
    if args.unexpected_failure:
        ctrl_mode = "RECOVERY"
    elif args.predictive:
        ctrl_mode = "PREDICTIVE"
    elif args.reflective:
        ctrl_mode = "REFLECTIVE"
    elif args.risk == "R3":
        ctrl_mode = "ADVERSARIAL"
    elif args.multi_subsystem:
        ctrl_mode = "COLLABORATIVE"
    elif args.uncertainty_high:
        ctrl_mode = "INVESTIGATIVE"
    elif args.analytical:
        ctrl_mode = "ANALYTICAL"
    elif loop == "SLOW_LOOP":
        ctrl_mode = "DELIBERATIVE"
    else:
        ctrl_mode = "REACTIVE"

    pipeline = (
        ["INPUT", "CLASSIFICATION", "CONTEXT_LOOKUP", "POLICY_CHECK", "ACTION", "POSTCONDITION_CHECK"]
        if loop == "FAST_LOOP"
        else ["UNDERSTAND", "RETRIEVE", "HYPOTHESIZE", "INVESTIGATE", "REASON", "SIMULATE", "STRATEGIZE", "PLAN", "AUTHORIZE", "EXECUTE", "VERIFY", "REFLECT"]
    )
    engine_routing = {
        "semantic_ambiguity_or_hypotheses": "neural_intelligence",
        "fsm_dag_policy_constraints_math": "symbolic_intelligence",
        "historical_outcomes_and_calibration": "empirical_intelligence",
    }
    return _emit(
        {
            "loop": loop,
            "timescale": timescale,
            "control_mode": ctrl_mode,
            "available_control_modes": list(CONTROL_MODES),
            "pipeline": pipeline,
            "escalation_reasons": escalate_reasons,
            "engine_routing": engine_routing,
        },
        0,
    )


def cmd_cpg(args: argparse.Namespace) -> int:
    # Typed, inspectable Cognitive Processing Graph (supports conditional branches & recovery)
    mode = args.mode
    nodes = [
        {"id": "PERCEPTION", "in": "raw_request", "out": "signals", "next": ["ATTENTION"], "on_fail": "RECOVERY"},
        {"id": "ATTENTION", "in": "signals", "out": "prioritized_context", "next": ["INTENT_COMPILATION"], "on_fail": "RECOVERY"},
        {"id": "INTENT_COMPILATION", "in": "prioritized_context", "out": "TaskSpec", "next": ["CONTEXT_CONSTRUCTION"], "on_fail": "RECOVERY"},
        {"id": "CONTEXT_CONSTRUCTION", "in": "TaskSpec", "out": "WorldModelSnapshot", "next": ["BELIEF_FORMATION"], "on_fail": "RECOVERY"},
        {"id": "BELIEF_FORMATION", "in": "WorldModelSnapshot", "out": "BeliefState", "next": ["HYPOTHESIS_GENERATION", "REASONING"], "on_fail": "RECOVERY"},
        {"id": "HYPOTHESIS_GENERATION", "in": "BeliefState", "out": "Hypotheses", "next": ["EVIDENCE_ACQUISITION"], "on_fail": "RECOVERY"},
        {"id": "EVIDENCE_ACQUISITION", "in": "Hypotheses", "out": "EvidenceRecords", "next": ["REASONING"], "on_fail": "RECOVERY"},
        {"id": "REASONING", "in": "EvidenceRecords", "out": "RankedConclusions", "next": ["STRATEGIC_EVALUATION"], "on_fail": "RECOVERY"},
        {"id": "STRATEGIC_EVALUATION", "in": "RankedConclusions", "out": "StrategyRecord", "next": ["PLANNING"], "on_fail": "RECOVERY"},
        {"id": "PLANNING", "in": "StrategyRecord", "out": "PlanGraph", "next": ["AUTHORIZATION"], "on_fail": "RECOVERY"},
        {"id": "AUTHORIZATION", "in": "PlanGraph", "out": "AuthDecision", "next": ["EXECUTION"], "on_fail": "BLOCKED"},
        {"id": "EXECUTION", "in": "AuthDecision", "out": "Artifacts", "next": ["VERIFICATION"], "on_fail": "RECOVERY"},
        {"id": "VERIFICATION", "in": "Artifacts", "out": "AssuranceCase", "next": ["LEARNING"], "on_fail": "RECOVERY"},
        {"id": "LEARNING", "in": "AssuranceCase", "out": "OutcomeRecord", "next": ["MEMORY_CONSOLIDATION"], "on_fail": "REFLECTIVE"},
        {"id": "MEMORY_CONSOLIDATION", "in": "OutcomeRecord", "out": "ConsolidatedMemory", "next": [], "on_fail": "REFLECTIVE"},
    ]
    return _emit(
        {
            "control_mode": mode,
            "stage_count": len(nodes),
            "supports_branches_and_recovery": True,
            "nodes": nodes,
        },
        0,
    )


def cmd_mpc_step(args: argparse.Namespace) -> int:
    # Receding-horizon Model Predictive Execution boundary check (no formal control guarantees claimed)
    missing: List[str] = []
    if not args.action.strip():
        missing.append("action")
    if not args.scope.strip():
        missing.append("scope")
    if not args.preconditions_met:
        missing.append("preconditions_met")
    if not args.authorized:
        missing.append("authorized")
    if not args.compensation.strip():
        missing.append("compensation_strategy")
    if not args.postcondition.strip():
        missing.append("postcondition_contract")
    if args.timeout_s <= 0:
        missing.append("positive_timeout_s")
    eligible = len(missing) == 0
    return _emit(
        {
            "eligible": eligible,
            "action": args.action,
            "scope": args.scope,
            "timeout_s": args.timeout_s,
            "postcondition": args.postcondition,
            "compensation": args.compensation,
            "missing": missing,
            "replan_after_observation": True,
            "note": "Receding-horizon execution boundary check; not a formal control-theoretic proof",
        },
        0 if eligible else 1,
    )


def cmd_attention(args: argparse.Namespace) -> int:
    # Selective perception & attention prioritizer (documents inputs; not an arbitrary intelligence score)
    try:
        items = _loads_strict(args.items, "items JSON")
    except ValueError as exc:
        return _emit({"error": f"invalid items JSON: {exc}"}, 1)
    if not isinstance(items, list):
        return _emit({"error": "items must be a JSON array"}, 1)

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "CURRENT_OBJECTIVE": [],
        "RELEVANT_CONTEXT": [],
        "BACKGROUND_INFORMATION": [],
        "IRRELEVANT_INFORMATION": [],
        "CONFLICTING_INFORMATION": [],
        "MISSING_INFORMATION": [],
    }
    for it in items:
        bucket = str(it.get("category", "")).upper()
        if bucket in buckets:
            buckets[bucket].append(it)
            continue
        rel = float(it.get("relevance", 0.5))
        imp = float(it.get("impact", 0.5))
        unc = float(it.get("uncertainty", 0.0))
        fresh = float(it.get("fresh", 1.0))
        if it.get("conflicting"):
            buckets["CONFLICTING_INFORMATION"].append(it)
        elif it.get("missing"):
            buckets["MISSING_INFORMATION"].append(it)
        elif rel < 0.25 or fresh <= 0.0:
            buckets["IRRELEVANT_INFORMATION"].append(it)
        elif rel >= 0.6 or imp >= 0.7 or unc >= 0.7:
            score = round((rel + imp + unc + fresh) / 4.0, 3)
            buckets["RELEVANT_CONTEXT"].append({**it, "attention_priority": score})
        else:
            buckets["BACKGROUND_INFORMATION"].append(it)

    buckets["RELEVANT_CONTEXT"].sort(key=lambda x: x.get("attention_priority", 0.0), reverse=True)
    return _emit(
        {
            "buckets": buckets,
            "formula_inputs": ["relevance", "impact", "uncertainty", "fresh"],
            "limitation": "Heuristic ordering only; not an objective intelligence metric",
        },
        0,
    )


def cmd_causal(args: argparse.Namespace) -> int:
    # Causal & counterfactual check: prevents claiming causality from correlation alone
    if args.level not in CAUSAL_LEVELS:
        return _emit({"error": f"invalid causal level: {args.level}"}, 1)
    try:
        confounders = _loads_strict(args.confounders, "confounders JSON") if args.confounders else []
    except ValueError as exc:
        return _emit({"error": f"invalid confounders JSON: {exc}"}, 1)
    if not isinstance(confounders, list):
        return _emit({"error": "confounders must be a JSON array"}, 1)

    uncontrolled = [c for c in confounders if not c.get("controlled", False)]
    causal_claim_allowed = args.level in ("SUPPORTED_CAUSAL_RELATIONSHIP", "EXPERIMENTALLY_TESTED_RELATIONSHIP") and not uncontrolled
    needed = [] if args.level == "EXPERIMENTALLY_TESTED_RELATIONSHIP" and not uncontrolled else ["controlled_intervention_or_counterfactual_ablation", "confounder_stratification"]
    alts = [a.strip() for a in args.alternatives.split("|") if a.strip()] if getattr(args, "alternatives", "") else ["shared_common_cause", "reverse_causality", "measurement_artifact"]
    return _emit(
        {
            "cause": args.cause,
            "effect": args.effect,
            "evidence_level": args.level,
            "proposed_mechanism": getattr(args, "mechanism", "") or "unspecified_mechanism_requires_evidence",
            "alternative_explanations": alts,
            "uncontrolled_confounders": uncontrolled,
            "counterfactual_query": args.counterfactual or f"If {args.cause} had not occurred, would {args.effect} still occur?",
            "counterfactual_epistemic_status": "inferred_or_simulated_not_observed",
            "evidence_needed_for_stronger_id": needed,
            "causal_claim_valid": causal_claim_allowed,
            "warning": "Correlation alone does not establish causality" if not causal_claim_allowed else None,
        },
        0 if (causal_claim_allowed or args.level in ("OBSERVED_CORRELATION", "CAUSAL_HYPOTHESIS")) else 1,
    )


def cmd_voi(args: argparse.Namespace) -> int:
    # V9 Active Information Acquisition: Expected VOI - Research Cost + Degraded Mode Disclosure
    imp = max(0.0, float(getattr(args, "importance", 1.0)))
    unc = max(0.0, float(getattr(args, "uncertainty_reduction", 1.0)))
    net_voi = round((args.expected_value * imp * unc) - args.info_cost, 4)
    ext_unavail = bool(getattr(args, "external_tools_unavailable", False))
    degraded = "local_evidence_only_external_verification_unperformed" if ext_unavail else "none"
    if args.hard_blocker_needs_auth:
        action, reason = "STOP_REQUEST_AUTHORIZATION", "hard_blocker_requires_user_authorization"
    elif ext_unavail and getattr(args, "mandatory_external_verify", False):
        action, reason = "DEGRADED_ABSTAIN_OR_DISCLOSE", "external_verification_tools_unavailable_do_not_fabricate"
    elif args.criteria_supported:
        action, reason = "STOP_CRITERIA_SUPPORTED", "acceptance_criteria_adequately_supported"
    elif not args.can_change_decision:
        action, reason = "STOP_LOW_LEVERAGE", "information_unlikely_to_change_decision"
    elif net_voi < 0.0:
        action, reason = "STOP_COST_EXCEEDS_VALUE", "acquisition_cost_exceeds_expected_value"
    else:
        action, reason = "INVESTIGATE", "resolves_decision_critical_uncertainty"
    return _emit(
        {
            "decision": action,
            "reason": reason,
            "unknown": args.unknown,
            "net_voi": net_voi,
            "degraded_mode": degraded,
            "external_verification_claimed": False if ext_unavail else None,
        },
        0,
    )


def cmd_executive(args: argparse.Namespace) -> int:
    # Executive Intelligence Controller: Portfolio ranking, budget reservation (reasoning vs verification),
    # and strategic interruption when execution diverges from intended outcome.
    try:
        initiatives = _loads_strict(args.initiatives, "initiatives JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(initiatives, list) or not initiatives:
        return _emit({"error": "initiatives must be a non-empty JSON array"}, 1)

    if isinstance(args.verify_reserve, bool) or not math.isfinite(args.verify_reserve) or not (0.20 <= args.verify_reserve <= 0.50):
        return _emit({"error": "verify_reserve must be a finite float within [0.20, 0.50]"}, 1)
    verify_reserve = round(float(args.verify_reserve), 4)
    reasoning_cap = round(1.0 - verify_reserve, 4)
    ranked: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    try:
        for init in initiatives:
            if not isinstance(init, dict):
                return _emit({"error": "each initiative must be an object"}, 1)
            name = str(init.get("name", "unnamed"))
            if not _strict_bool(init, "user_approved_goal", True):
                rejected.append({"name": name, "reason": "unapproved_invented_goal"})
                continue
            if not _strict_bool(init, "constraints_ok", True):
                rejected.append({"name": name, "reason": "violates_hard_constraint"})
                continue
            if _strict_bool(init, "diverging", False):
                ranked.append({"name": name, "priority_score": -1.0, "portfolio_action": "RECONSIDER", "strategic_interruption": True})
                continue
            imp = _finite_float(init, "importance", 1.0)
            urg = _finite_float(init, "urgency", 1.0)
            ben = _finite_float(init, "benefit", 1.0)
            rev = _finite_float(init, "reversibility", 1.0)
            risk = _finite_float(init, "risk", 1.0)
            cost = _finite_float(init, "cost", 1.0)
            active = _strict_bool(init, "active", False)
            score = round((imp * 1.5 + urg + ben + 0.5 * rev) - (risk + 0.5 * cost), 4)
            if active and risk > 7.0:
                action = "SIMPLIFY"
            elif active and score >= 3.0:
                action = "ACCELERATE"
            elif active and score >= 1.0:
                action = "CONTINUE"
            elif score >= 1.5:
                action = "START"
            elif score >= 0.0:
                action = "DEFER"
            else:
                action = "STOP"
            ranked.append({"name": name, "priority_score": score, "portfolio_action": action, "strategic_interruption": False})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    ranked.sort(key=lambda x: (not x["strategic_interruption"], x["priority_score"]), reverse=True)
    interrupts = [r["name"] for r in ranked if r["strategic_interruption"]]
    return _emit(
        {
            "executive_authority": "recommend_only_native_permissions_authoritative",
            "budget_allocation": {"verification_reserved_ratio": verify_reserve, "reasoning_max_ratio": reasoning_cap},
            "strategic_interruptions": interrupts,
            "rejected": rejected,
            "portfolio": ranked,
        },
        0 if ranked else 1,
    )


def cmd_arbitrate(args: argparse.Namespace) -> int:
    # Multi-Engine Arbitration Protocol: Neural, Symbolic, Probabilistic, Empirical
    try:
        inputs = _loads_strict(args.engines, "engines JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(inputs, dict) or not inputs:
        return _emit({"error": "engines must be a non-empty JSON object"}, 1)

    for k in ("symbolic", "neural", "probabilistic", "empirical"):
        if k in inputs and not isinstance(inputs[k], dict):
            return _emit({"error": f"engine {k!r} must be a JSON object"}, 1)

    sym = inputs.get("symbolic", {})
    neu = inputs.get("neural", {})
    prob = inputs.get("probabilistic", {})
    emp = inputs.get("empirical", {})

    disagreements: List[Dict[str, Any]] = []
    recs: Dict[str, Any] = {}
    canonical_recs: Set[str] = set()
    for k, v in (("symbolic", sym), ("neural", neu), ("probabilistic", prob), ("empirical", emp)):
        if "recommendation" in v and v["recommendation"] is not None:
            recs[k] = v["recommendation"]
            canonical_recs.add(json.dumps(v["recommendation"], sort_keys=True, allow_nan=False))
    if len(canonical_recs) > 1:
        disagreements.append({"type": "cross_engine_recommendation_divergence", "positions": recs})

    try:
        sym_valid = _strict_bool(sym, "constraints_ok", True)
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not sym_valid:
        return _emit(
            {
                "arbitration_result": "BLOCKED_BY_SYMBOLIC_CONSTRAINTS",
                "authoritative_engine": "symbolic",
                "disagreements": disagreements,
                "preserves_uncertainty": True,
                "reason": sym.get("reason", "symbolic_hard_constraint_failed"),
            },
            1,
        )

    return _emit(
        {
            "arbitration_result": "CONSISTENT" if not disagreements else "UNRESOLVED_DISAGREEMENT_PRESERVED",
            "fact_vs_estimate_separation": {
                "deterministic_facts": sym,
                "probabilistic_estimates": prob,
                "empirical_history": emp,
                "semantic_judgments": neu,
            },
            "disagreements": disagreements,
            "artificial_consensus_forced": False,
        },
        0,
    )


def cmd_tournament(args: argparse.Namespace) -> int:
    # Strategic Adversarial Decision Tournament: Proposer, Critic, Red Team, Alternative, Evidence, Arbiter
    try:
        candidates = _loads_strict(args.candidates, "candidates JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(candidates, list) or not candidates:
        return _emit({"error": "candidates must be a non-empty JSON array"}, 1)

    survivors: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    evidence_keys = ("evidence_score", "evidence_count", "evidence_refs")
    has_evidence = False
    try:
        for c in candidates:
            if not isinstance(c, dict):
                return _emit({"error": "each candidate must be a JSON object"}, 1)
            name = str(c.get("name", "unnamed"))
            red_fatal = _strict_bool(c, "red_team_fatal", False)
            constraints_ok = _strict_bool(c, "constraints_ok", True)
            if not constraints_ok or red_fatal:
                rejected.append({"name": name, "reason": "red_team_fatal_failure" if red_fatal else "hard_constraint_violation"})
                continue
            worst = _finite_float(c, "worst_case", 0.0)
            expected = _finite_float(c, "expected_value", 1.0)
            rev = _finite_float(c, "reversibility", 1.0)
            critic_weak = _finite_float(c, "critic_weaknesses", 0.0)
            if critic_weak < 0:
                return _emit({"error": "critic_weaknesses must be >= 0"}, 1)
            critic_pen = critic_weak * 0.5
            ev_bonus = 0.0
            if any(k in c for k in evidence_keys):
                has_evidence = True
                if "evidence_score" in c:
                    ev_bonus = 0.25 * _finite_float(c, "evidence_score", 0.0)
                elif "evidence_count" in c:
                    ev_count = _finite_float(c, "evidence_count", 0.0)
                    if ev_count < 0:
                        return _emit({"error": "evidence_count must be >= 0"}, 1)
                    ev_bonus = 0.1 * min(ev_count, 10.0)
                elif isinstance(c.get("evidence_refs"), list):
                    ev_bonus = 0.1 * min(len(c["evidence_refs"]), 10)
            robust_score = round(expected + 0.5 * worst + 0.4 * rev + ev_bonus - critic_pen, 4)
            survivors.append({"name": name, "robust_score": robust_score, "worst_case": worst, "reversibility": rev})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    has_alternatives = len(candidates) >= 2
    perspectives_applied = ["Proposer", "Critic", "RedTeam"]
    if has_alternatives:
        perspectives_applied.append("AlternativeStrategist")
    if has_evidence:
        perspectives_applied.append("EvidenceAnalyst")
    perspectives_applied.append("Arbiter")
    perspectives_omitted = [p for p in ("AlternativeStrategist", "EvidenceAnalyst") if p not in perspectives_applied]

    if not survivors:
        return _emit(
            {
                "valid": False,
                "error": "all_candidates_rejected_in_tournament",
                "perspectives_applied": perspectives_applied,
                "perspectives_not_applicable": perspectives_omitted,
                "rejected": rejected,
            },
            1,
        )

    survivors.sort(key=lambda x: x["robust_score"], reverse=True)
    winner = survivors[0]
    tied_winners = [s["name"] for s in survivors if s["robust_score"] == winner["robust_score"]]
    for loser in survivors[1:]:
        if loser["robust_score"] == winner["robust_score"]:
            reason = f"tied_robust_score:{loser['robust_score']}=={winner['robust_score']}"
        else:
            reason = f"lower_robust_score:{loser['robust_score']}<{winner['robust_score']}"
        rejected.append({"name": loser["name"], "reason": reason})
    return _emit(
        {
            "valid": True,
            "perspectives_applied": perspectives_applied,
            "perspectives_not_applicable": perspectives_omitted,
            "winner": winner["name"],
            "winner_score": winner["robust_score"],
            "tied_winners": tied_winners,
            "rejected_with_reasons": rejected,
            "consensus_not_assumed_correct": True,
        },
        0,
    )


def cmd_simulate(args: argparse.Namespace) -> int:
    # Bounded Scenario & Seeded Monte Carlo Simulation (qualitative fallback when distributions absent)
    try:
        spec = _loads_strict(args.spec, "simulation spec JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"error": "simulation spec must be a JSON object"}, 1)

    vars_spec = spec.get("variables")
    if vars_spec is not None and not isinstance(vars_spec, list):
        return _emit({"error": "simulation variables must be a JSON array"}, 1)

    if isinstance(vars_spec, list) and vars_spec:
        if args.trials < 10 or args.trials > 2000:
            return _emit({"error": "trials must be within [10, 2000] when variables are provided"}, 1)
        try:
            parsed_vars: List[Tuple[float, float, float | None]] = []
            for v in vars_spec:
                if not isinstance(v, dict):
                    return _emit({"error": "each simulation variable must be a JSON object"}, 1)
                lo = _finite_float(v, "min", 0.0)
                hi = _finite_float(v, "max", 1.0)
                if hi < lo:
                    return _emit({"error": f"simulation variable min ({lo}) must be <= max ({hi})"}, 1)
                mode_val = None
                if "mode" in v and v["mode"] is not None:
                    mode_val = _finite_float(v, "mode", lo)
                    if not (lo <= mode_val <= hi):
                        return _emit({"error": f"simulation variable mode ({mode_val}) must be within [{lo}, {hi}]"}, 1)
                parsed_vars.append((lo, hi, mode_val))
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)

        import random

        rng = random.Random(args.seed)
        trials = int(args.trials)
        totals: List[float] = []
        for _ in range(trials):
            s = 0.0
            for lo, hi, mode_val in parsed_vars:
                if lo == hi:
                    s += lo
                elif mode_val is not None:
                    s += rng.triangular(lo, hi, mode_val)
                else:
                    s += rng.uniform(lo, hi)
            totals.append(s)
        totals.sort()
        p10 = round(totals[int(0.10 * (trials - 1))], 4)
        p50 = round(totals[int(0.50 * (trials - 1))], 4)
        p90 = round(totals[int(0.90 * (trials - 1))], 4)
        return _emit(
            {
                "mode": "seeded_monte_carlo",
                "seed": args.seed,
                "trials": trials,
                "p10_best_or_low": p10,
                "p50_median": p50,
                "p90_worst_or_high": p90,
                "assumptions": spec.get("assumptions", ["Bounded uniform/triangular intervals"]),
                "warning": "Generated forecast from assumed intervals; not a guaranteed outcome",
            },
            0,
        )

    return _emit(
        {
            "mode": "qualitative_scenario_analysis",
            "scenarios": {
                "best_case": spec.get("best_case", "Fast clean pass"),
                "expected": spec.get("expected", "Normal execution with minor verification fixes"),
                "worst_case": spec.get("worst_case", "Blocked dependency or regression requiring rollback"),
                "dependency_failure": spec.get("dependency_failure", "Degraded fallback / partial continuation"),
            },
            "assumptions": spec.get("assumptions", []),
            "warning": "Qualitative scenario forecast; not a guaranteed outcome",
        },
        0,
    )


def cmd_world_snapshot(args: argparse.Namespace) -> int:
    raw_d = Path(args.dir)
    if raw_d.is_symlink() or is_sensitive_workspace_cwd(raw_d):
        return _emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    root = raw_d.resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    rules = [f for f in ("GEMINI.md", "AGENTS.md", "README.md", ".agents/rules") if (root / f).exists()]
    manifests = [
        f
        for f in ("package.json", "pnpm-workspace.yaml", "tsconfig.json", "pyproject.toml", "Cargo.toml", "go.mod", "Makefile", "Dockerfile")
        if (root / f).exists()
    ]
    vcs = _git_state(root)
    snap_str = json.dumps({"manifests": manifests, "rules": rules, "head": vcs.get("head"), "dirty": vcs.get("dirty_count")}, sort_keys=True)
    snap_hash = hashlib.sha256(snap_str.encode()).hexdigest()[:16]
    diff_info: Dict[str, Any] = {}
    if args.baseline:
        try:
            prev = _loads_strict(args.baseline, "baseline JSON")
            if not isinstance(prev, dict):
                raise ValueError("baseline must be JSON object")
            prev_vcs = prev.get("vcs")
            vcs_dict = prev_vcs if isinstance(prev_vcs, dict) else {}
            prev_dirty = vcs_dict.get("dirty_count", 0)
            if isinstance(prev_dirty, bool) or not isinstance(prev_dirty, int):
                prev_dirty = 0
            diff_info = {
                "stale": prev.get("snapshot_hash") != snap_hash,
                "head_changed": vcs_dict.get("head") != vcs.get("head"),
                "dirty_delta": vcs.get("dirty_count", 0) - prev_dirty,
            }
        except (ValueError, TypeError, AttributeError):
            diff_info = {"stale": True, "reason": "invalid_baseline"}
    return _emit(
        {
            "partial_world_model": True,
            "timestamp": _now_iso(),
            "root": str(root),
            "os": sys.platform,
            "python": sys.version.split()[0],
            "manifests": manifests,
            "rules": rules,
            "vcs": vcs,
            "snapshot_hash": snap_hash,
            "diff_from_baseline": diff_info,
        },
        0,
    )


def cmd_capability(_args: argparse.Namespace) -> int:
    skill_root = SKILL_ROOT
    skill_md = skill_root / "SKILL.md"
    schema_file = skill_root / "schemas" / "contracts.v7.json"
    roles_file = skill_root / "agents" / "roles.json"
    agents_dir = skill_root / "agents"
    scripts_dir = skill_root / "scripts"
    refs_dir = skill_root / "references"
    tests_dir = skill_root / "tests"

    agent_names = sorted(p.stem for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []
    specialists = [
        {"identity": a, "type": "agent", "source": str(agents_dir / f"{a}.md"), "evidence_level": "CONFIGURED"}
        for a in agent_names
        if a in ("repo-architect", "research-specialist", "quality-verifier")
    ]
    scripts_cnt = sum(1 for p in scripts_dir.iterdir() if p.is_file() and p.suffix in (".py", ".sh")) if scripts_dir.is_dir() else 0
    refs_cnt = sum(1 for p in refs_dir.glob("*.md")) if refs_dir.is_dir() else 0
    tests_cnt = sum(1 for p in tests_dir.glob("*.sh")) if tests_dir.is_dir() else 0
    fp = hashlib.sha256(f"{_sha256_file(skill_md)}:{_sha256_file(schema_file)}:{_sha256_file(roles_file)}".encode()).hexdigest()[:16]
    return _emit(
        {
            "timestamp": _now_iso(),
            "skill_root": str(skill_root),
            "config_fingerprint": fp,
            "core_skill_bytes": skill_md.stat().st_size if skill_md.is_file() else 0,
            "schemas_present": schema_file.is_file(),
            "roles_manifest_present": roles_file.is_file(),
            "scripts_count": scripts_cnt,
            "references_count": refs_cnt,
            "tests_count": tests_cnt,
            "skill_agents": specialists,
            "self_contained": True,
            "depends_on_asos": False,
            "always_on_global_hooks": False,
        },
        0,
    )


def cmd_tx(args: argparse.Namespace) -> int:
    raw_d = Path(args.dir)
    if raw_d.is_symlink() or is_sensitive_workspace_cwd(raw_d):
        return _emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    root = raw_d.resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    state = _git_state(root)
    if args.action == "precheck":
        return _emit(
            {
                "phase": "PRECONDITION_CHECK",
                "semantics": "logical_change_control_not_atomic_fs_tx",
                "root": str(root),
                "state": state,
                "recovery_eligible": True,
            },
            0,
        )
    diff_stat = _run(["git", "--no-optional-locks", "diff", "--stat"], str(root)).stdout.strip() if state["git"] else ""
    concurrent_changes: List[str] = []
    if args.baseline_digests:
        try:
            baseline = _loads_strict(args.baseline_digests, "baseline-digests JSON")
            if not isinstance(baseline, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in baseline.items()):
                return _emit({"valid": False, "error": "baseline-digests must be a string map", "is_authorization_grant": False}, 1)
            for rel, old_digest in baseline.items():
                cur_digest = _sha256_file(root / rel)
                if cur_digest != old_digest and rel not in set(args.agent_files):
                    concurrent_changes.append(rel)
        except (ValueError, TypeError, OSError) as exc:
            return _emit({"valid": False, "error": f"invalid baseline-digests JSON: {exc}", "is_authorization_grant": False}, 1)
    recovery_ok = len(concurrent_changes) == 0
    return _emit(
        {
            "phase": "POSTCONDITION_CHECK",
            "semantics": "logical_change_control_not_atomic_fs_tx",
            "root": str(root),
            "state": state,
            "diff_stat": diff_stat,
            "concurrent_modification_detected": not recovery_ok,
            "concurrent_files": concurrent_changes,
            "recovery_eligible": recovery_ok,
        },
        0 if recovery_ok else 2,
    )


def cmd_assurance(args: argparse.Namespace) -> int:
    raw_d = Path(args.dir)
    if raw_d.is_symlink() or is_sensitive_workspace_cwd(raw_d):
        return _emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    root = raw_d.resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    state = _git_state(root)
    diff_stat = _run(["git", "--no-optional-locks", "diff", "--stat"], str(root)).stdout.strip() if state["git"] else ""
    if not args.tests or args.tests == "none" or args.result == "unverified":
        return _emit({"error": "Assurance case requires real executed tests and observed result"}, 1)
    return _emit(
        {
            "CLAIM": args.claim,
            "EVIDENCE": {
                "type": args.scope,
                "tests": args.tests,
                "result": args.result,
                "diff_summary": diff_stat,
                "artifacts": state.get("digests", {}),
                "timestamp": _now_iso(),
            },
            "WARRANT": args.warrant,
            "LIMITATION": args.limitation,
            "recovery": "git checkout -- <file> or restore from /tmp backup" if state["git"] else "Restore from backup",
        },
        0,
    )


# cmd_policy_matrix re-exported from kernel.fast_ops


def cmd_promote(args: argparse.Namespace) -> int:
    return _emit(
        {
            "candidate": args.candidate,
            "scope": args.scope,
            "auto_apply": False,
            "pipeline": ["OBSERVE", "IDENTIFY_PATTERN", "PROPOSE", "EVALUATE", "HELD_OUT_TEST", "SECURITY_REVIEW", "USER_APPROVAL_REQUIRED", "ADOPT"],
            "status": "BLOCKED_ON_USER_APPROVAL" if args.scope == "universal" else "PROJECT_LOCAL_ONLY",
        },
        0,
    )


def cmd_schema_check(args: argparse.Namespace) -> int:
    """Validate canonical APEX data contracts against v7.0 required fields and enums."""
    if args.list:
        return _emit({"contracts": sorted(CANONICAL_CONTRACTS.keys()), "count": len(CANONICAL_CONTRACTS)}, 0)
    if not args.contract or args.contract not in CANONICAL_CONTRACTS:
        return _emit({"valid": False, "error": f"unknown contract: {args.contract!r}", "available": sorted(CANONICAL_CONTRACTS.keys())}, 1)
    try:
        obj = _loads_strict(args.payload, "contract payload JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(obj, dict):
        return _emit({"valid": False, "error": "contract payload must be a JSON object"}, 1)

    raw_text = json.dumps(obj, sort_keys=True, allow_nan=False)
    if _has_secret_text(raw_text):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)

    spec = CANONICAL_CONTRACTS[args.contract]
    missing: List[str] = []
    for k in spec["required"]:
        v = obj.get(k)
        if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v and k not in ("allowed_tools", "prohibited_actions", "deliverables", "consistency_issues", "propagated_at_risk_nodes", "critical_decisions", "edges", "lost_information", "added_assumptions", "conflicts", "disputed_claims", "duplicate_capabilities", "unused_capabilities", "recommended_simplifications", "recommendations", "evaluations", "transfer_contexts", "feedback_loops", "disturbances_detected", "conflicts_detected", "distinguishing_observations", "decisions_identified", "agent_roles", "preconditions", "postconditions", "invariants", "forbidden_operations", "violations_detected", "assurance_debt_items")):
            missing.append(k)
    invalid: List[str] = []
    ver_allowed = set(EPISTEMIC_STATES) | {"observed_fact", "verified_fact", "source_reported", "inference", "hypothesis", "assumption", "prediction", "unknown", "contradicted"}
    ep_cls_allowed = ver_allowed | {"DIRECT_OBSERVATION", "INDEPENDENTLY_VERIFIED", "SUPPORTED_CLAIM", "INFERENCE", "ASSUMPTION", "HYPOTHESIS", "PREDICTION", "SIMULATION", "UNKNOWN", "CONTESTED", "STALE", "REFUTED"}
    if args.contract == "TemporalWorldStateRecord":
        from v14 import EPISTEMIC_STATE_KINDS

        ep_cls_for_contract: Any = EPISTEMIC_STATE_KINDS
    else:
        ep_cls_for_contract = ep_cls_allowed
    amb_allowed = ("nonessential", "material", "safety_critical")

    def _contract_enums_for(contract: str) -> tuple[tuple[str, Any], ...]:
        if contract == "OutcomeAttributionRecord":
            return (
                ("attribution_class", ("DIRECTLY_OBSERVED_CONTRIBUTION", "MECHANISTICALLY_SUPPORTED", "STATISTICAL_ASSOCIATION", "COUNTERFACTUAL_HYPOTHESIS", "UNKNOWN")),
                ("error_origin", ("none", "incorrect_objective", "incorrect_problem_model", "wrong_cognitive_policy", "poor_info_acquisition", "incorrect_assumptions", "bad_strategy", "planning_defect", "execution_defect", "tool_failure", "verification_defect", "inappropriate_resource_allocation")),
            )
        if contract == "CognitivePolicySelectionRecord":
            return (
                ("selected_policy", ("DirectResponse", "RetrievalFirst", "AnalyticalReasoning", "ScientificInvestigation", "CausalAnalysis", "SearchOptimization", "StrategicPlanning", "AgentAssistedExecution", "AdversarialVerification", "RecoveryOrientedReasoning")),
                ("selection_mode", ("CONSERVATIVE_CONTEXT_FALLBACK", "CONTEXTUAL_EMPIRICAL_UCB1")),
            )
        if contract == "SkillCompositionRecord":
            return (("selection_mode", ("NANO_BYPASS", "SINGLE_SKILL_DIRECT", "MULTI_SKILL_WAVE_DAG")),)
        if contract == "AutonomyEnvelopeRecord":
            return (("risk", RISK_ORDER),)
        if contract == "CognitiveOperatorRecord":
            from v12 import OPERATOR_FAMILIES

            return (
                ("family", OPERATOR_FAMILIES),
                ("execution_mode", ("deterministic", "host_model_reasoning", "hybrid_deterministic_plus_host")),
                ("risk_classification", RISK_ORDER),
                ("lifecycle_state", ("ACTIVE", "DEPRECATED", "RETIRED")),
            )
        if contract == "VerificationContractRecord":
            from v12 import EVIDENCE_CLASSIFICATIONS

            return (("classification", EVIDENCE_CLASSIFICATIONS),)
        if contract == "RepresentationTransformRecord":
            from v12 import REPRESENTATION_FORMS

            return (
                ("selected_representation", REPRESENTATION_FORMS),
                ("source_representation", REPRESENTATION_FORMS),
                ("destination_representation", REPRESENTATION_FORMS),
            )
        if contract == "CognitiveOrganizationRecord":
            from v13 import ORG_STRUCTURES

            return (("structure_type", ORG_STRUCTURES),)
        if contract == "ProgramPortfolioRecord":
            from v13 import PORTFOLIO_EXECUTION_MODES

            return (("execution_mode", PORTFOLIO_EXECUTION_MODES),)
        if contract == "OrgAttributionRecord":
            from v13 import ATTRIBUTION_CLASSES as V13_ATTRIBUTION_CLASSES, INTERACTION_EFFECTS

            return (
                ("attribution_class", V13_ATTRIBUTION_CLASSES),
                ("interaction_effect", INTERACTION_EFFECTS),
            )
        if contract == "OrgTemplateRecord":
            from v13 import ORG_STRUCTURES

            return (
                ("structure_type", ORG_STRUCTURES),
                ("lifecycle_state", ("DISCOVERED", "CANDIDATE", "ABSTRACTED", "TESTED", "HELD_OUT_VALIDATED", "SHADOW", "ACTIVE", "REVISED", "RETIRED")),
            )
        if contract == "TemporalWorldStateRecord":
            return (("epistemic_class", ep_cls_for_contract),)
        if contract == "PredictiveModelRecord":
            from v14 import MODEL_LIFECYCLE_STATES, MODEL_TYPES

            return (
                ("model_type", MODEL_TYPES),
                ("lifecycle_state", MODEL_LIFECYCLE_STATES),
            )
        if contract == "ResiliencePlanRecord":
            return (("horizon", ("immediate", "short_term", "medium_term", "long_term")),)
        if contract == "KnowledgeRecordContract":
            from v15 import KNOWLEDGE_QUALITY_CLASSES, KNOWLEDGE_TYPES

            return (
                ("knowledge_type", KNOWLEDGE_TYPES),
                ("verification_classification", KNOWLEDGE_QUALITY_CLASSES),
            )
        if contract == "KnowledgeGapRecord":
            from v15 import GAP_TYPES

            return (("gap_type", GAP_TYPES),)
        if contract == "ScientificHypothesisRecord":
            from v15 import HYPOTHESIS_STATES

            return (("lifecycle_state", HYPOTHESIS_STATES),)
        if contract == "FormalDiscoveryRecord":
            from v15 import FORMALIZATION_TYPES
            from v15.formal_experiment import VALIDATION_MODES

            return (
                ("formalization_type", FORMALIZATION_TYPES),
                ("validation_mode", VALIDATION_MODES),
            )
        if contract == "ExperimentOrchestrationRecord":
            from v15 import EXPERIMENT_SCOPES

            return (("experiment_scope", EXPERIMENT_SCOPES),)
        if contract == "CrossDomainSynthesisRecord":
            from v15 import NOVELTY_CLASSES

            return (("novelty_classification", NOVELTY_CLASSES),)
        if contract == "KnowledgeAdmissionRecord":
            from v15 import ADMISSION_STATES, KNOWLEDGE_TYPES

            return (
                ("knowledge_type", KNOWLEDGE_TYPES),
                ("lifecycle_state", ADMISSION_STATES),
            )
        if contract == "PredictiveLearningRecord":
            return (("drift_status", ("ACTIVE", "CAUTIOUS_LOW_N", "DEGRADED", "INSUFFICIENT_DATA", "FALLBACK_ALL_BLOCKED")),)
        return ()

    if "requested_level" in obj:
        from v11 import AUTONOMY_LEVELS

        rval = obj["requested_level"]
        if not isinstance(rval, str) or rval not in AUTONOMY_LEVELS:
            invalid.append(f"requested_level:{rval!r}")
    for field, allowed in (
        ("sensitivity", SENSITIVITY_LEVELS),
        ("risk_classification", RISK_ORDER),
        ("risk_class", RISK_ORDER),
        ("capability_state", CAPABILITY_STATES),
        ("verification_status", ver_allowed),
        ("epistemic_class", ep_cls_for_contract),
        ("ambiguity_level", amb_allowed),
        ("current_state", COG_STATES),
        ("previous_state", COG_STATES),
        ("active_stage", PIPELINE_STAGES),
        ("profile", ("NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL")),
    ) + _contract_enums_for(args.contract):
        if field in obj:
            val = obj[field]
            if not isinstance(val, str) or val not in allowed:
                invalid.append(f"{field}:{val!r}")
    for bfield in (
        "legal_transition",
        "allowed",
        "auto_self_modify",
        "authority_invariant_preserved",
        "task_scoped_ephemeral",
        "fallback_used",
        "causal_overclaim_blocked",
        "never_invents_external_objectives",
        "safe_exploration_allowed",
        "can_invent_unavailable",
        "valid",
        "constraints_preserved",
        "validated",
        "should_compute",
        "passed",
        "single_writer_enforced",
        "can_expand_authority",
        "never_manufactures_probabilities",
        "coherence_verified",
        "never_expands_scope",
        "majority_vote_used",
        "auto_apply_allowed",
        "can_override_security",
        "mandatory_assurance_preserved",
        "should_stop_optional",
        "governed",
        "state_preserved",
        "unresolved_disagreement_preserved",
        "single_agent_default_used",
        "verified_improvement",
        "negative_transfer_tested",
        "auto_activated",
        "never_deletes_history",
        "ordinary_bypassed",
        "blocks_irreversible_race",
        "history_preserved",
        "fresh",
        "predictions_not_observations",
        "baseline_compared",
        "simpler_baseline_preferred",
        "is_observation",
        "historical_preserved",
        "drift_detected",
        "external_irrev_experiment_blocked",
        "hypotheses_unverified",
        "receding_step_only",
        "oscillation_detected",
        "safe_fallback_active",
        "hysteresis_applied",
        "uncertain_vars_preserved",
        "schedule_uncertainty_disclosed",
        "partial_failure_hidden",
        "transfer_validated",
        "negative_transfer_detected",
        "downgraded_or_retired",
        "within_budget",
        "preserves_uncertainty",
        "preserves_competing_claims",
        "provenance_preserved",
        "authoritative_not_automatic_proof",
        "dependency_impact_propagated",
        "within_authorized_scope",
        "recommended_external_only",
        "example_only_proof_blocked",
        "assumptions_preserved",
        "formal_proof_claimed",
        "examples_only",
        "protected_code_untouched",
        "reproducible_verified",
        "preserves_failure_evidence",
        "local_vs_global_distinguished",
        "independently_validated",
        "auto_code_modify_blocked",
        "should_stop",
        "assurance_floor_preserved",
        "unresolved_questions_preserved",
    ):
        if bfield in obj and not isinstance(obj[bfield], bool):
            invalid.append(f"{bfield}:{obj[bfield]!r}")
    contract_ints: Dict[str, tuple[str, ...]] = {
        "CognitiveOrganizationRecord": ("independent_workstreams",),
        "OrgTemplateRecord": ("version",),
        "OrgEconomicsRecord": ("bytes_used",),
        "TemporalWorldStateRecord": ("version",),
        "PredictiveModelRecord": ("version", "horizon"),
        "PredictionEvaluationRecord": ("model_version", "horizon"),
        "ClosedLoopControlRecord": ("retry_count",),
        "SimulationBudgetRecord": ("bytes_used", "candidate_sequences", "prediction_horizon", "max_scenarios", "max_retries"),
        "KnowledgeRecordContract": ("version",),
        "KnowledgeAdmissionRecord": ("version",),
        "ResearchEconomicsRecord": ("bytes_used",),
    }
    contract_lists: Dict[str, tuple[str, ...]] = {
        "PredictiveModelRecord": ("assumptions", "limitations"),
    }
    for lfield in (
        "nodes", "edges", "candidates", "selected_candidates", "subobjectives",
        "team_capabilities", "required_capabilities", "active_capabilities",
        "duplicate_capabilities", "unused_capabilities", "recommended_simplifications",
        "evaluations", "recommendations", "conflicts", "disputed_claims",
        "transfer_contexts", "competencies_covered", "pruned_candidates",
        "contingencies", "recommended_opportunities", "component_contributions",
        "state_variables", "feedback_loops", "disturbances_detected",
        "consistency_issues", "contingent_branches", "recovery_candidates",
        "applicability_conditions",
        "extracted_claims", "conflicts_detected", "falsification_conditions",
        "distinguishing_observations", "invariants", "acceptance_criteria",
        "falsification_criteria", "reproduction_runs", "structural_mappings", "analogy_breaks",
    ) + contract_lists.get(args.contract, ()):
        if args.contract in ("DecisionGraphRecord", "AssuranceGraphRecord") and lfield in ("nodes", "edges"):
            val_dg = obj.get(lfield)
            if val_dg is not None and not (isinstance(val_dg, list) or (isinstance(val_dg, int) and not isinstance(val_dg, bool) and val_dg >= 0)):
                invalid.append(f"{lfield}:{val_dg!r}")
        elif lfield in obj and obj[lfield] is not None and not isinstance(obj[lfield], list):
            invalid.append(f"{lfield}:{obj[lfield]!r}")
    for dfield in ("resource_allocations", "estimated_state"):
        if dfield in obj and obj[dfield] is not None and not isinstance(obj[dfield], dict):
            invalid.append(f"{dfield}:{obj[dfield]!r}")
    for ifield in ("planning_depth", "node_count", "edge_count", "subgoal_count", "sample_size") + contract_ints.get(args.contract, ()):
        if ifield in obj and (isinstance(obj[ifield], bool) or not isinstance(obj[ifield], int) or obj[ifield] < 0):
            invalid.append(f"{ifield}:{obj[ifield]!r}")
    for tok_f in ("actual_tokens", "estimated_tokens"):
        if tok_f in obj and obj[tok_f] is not None and (isinstance(obj[tok_f], bool) or not isinstance(obj[tok_f], int) or obj[tok_f] < 0):
            invalid.append(f"{tok_f}:{obj[tok_f]!r}")
    contract_floats: Dict[str, tuple[tuple[str, float | None, float | None], ...]] = {
        "CognitiveOrganizationRecord": (("coordination_cost", 0.0, None),),
        "CollectiveCoordinationRecord": (("coordination_overhead", 0.0, None), ("net_coordination_benefit", None, None)),
        "OrgAttributionRecord": (("matched_ablation_delta", None, None),),
        "OrgEconomicsRecord": (
            ("coordination_cost", 0.0, None),
            ("verified_quality_score", 0.0, 1.0),
            ("risk_penalty", 0.0, None),
            ("resource_cost", 0.0, None),
            ("net_utility", None, None),
        ),
        "TemporalWorldStateRecord": (("source_reliability", 0.0, 1.0),),
        "PredictionEvaluationRecord": (
            ("abs_error", 0.0, None),
            ("rel_error", 0.0, None),
            ("brier_score", 0.0, 1.0),
            ("interval_coverage", 0.0, 1.0),
            ("log_loss", 0.0, None),
        ),
        "PredictiveLearningRecord": (
            ("predicted_score", 0.0, 1.0),
            ("actual_score", 0.0, 1.0),
            ("calibration_gap", 0.0, 1.0),
        ),
        "SimulationBudgetRecord": (("expected_decision_improvement", 0.0, None),),
        "KnowledgeRecordContract": (("confidence", 0.0, 1.0),),
        "KnowledgeGapRecord": (("expected_decision_impact", 0.0, 1.0), ("priority_score", None, None)),
        "ScientificHypothesisRecord": (("expected_info_gain", 0.0, None),),
        "ResearchEconomicsRecord": (("knowledge_value_per_cost", 0.0, None), ("budget", 0.0, None)),
    }
    for ffield, min_v, max_v in (
        ("total_estimated_cost", 0.0, None),
        ("expected_cost", 0.0, None),
        ("additional_cost", 0.0, None),
        ("expected_quality_gain", None, None),
        ("expected_risk_reduction", None, None),
        ("net_voc", None, None),
        ("matched_baseline_delta", None, None),
        ("verification_quality", 0.0, 1.0),
        ("acceptable_uncertainty", 0.0, 1.0),
    ) + contract_floats.get(args.contract, ()):
        if ffield in obj and obj[ffield] is not None:
            fv = obj[ffield]
            if isinstance(fv, bool) or not isinstance(fv, (int, float)):
                invalid.append(f"{ffield}:{fv!r}")
            else:
                try:
                    fval = float(fv)
                except OverflowError:
                    fval = float("inf")
                if not math.isfinite(fval):
                    invalid.append(f"{ffield}:{fv!r}")
                elif (min_v is not None and fval < min_v) or (max_v is not None and fval > max_v):
                    invalid.append(f"{ffield}:out_of_range:{fv!r}")
    if args.contract == "ExecutionPipelineRecord" and "stages" in obj:
        if not isinstance(obj["stages"], list) or not all(isinstance(s, str) and s in PIPELINE_STAGES for s in obj["stages"]):
            invalid.append("stages:invalid_pipeline_stage")
    if args.contract == "PredictionEvaluationRecord" and obj.get("is_observation") is not False:
        invalid.append("is_observation:must_be_false")
    if args.contract == "PredictiveModelRecord" and obj.get("predictions_not_observations") is not True:
        invalid.append("predictions_not_observations:must_be_true")
    if args.contract == "CausalDynamicsRecord" and obj.get("external_irrev_experiment_blocked") is not True:
        invalid.append("external_irrev_experiment_blocked:must_be_true")
    if args.contract == "ResiliencePlanRecord":
        if obj.get("mandatory_assurance_preserved") is not True:
            invalid.append("mandatory_assurance_preserved:must_be_true")
        if obj.get("partial_failure_hidden") is True:
            invalid.append("partial_failure_hidden:must_be_false")
    if args.contract == "SimulationBudgetRecord" and obj.get("mandatory_assurance_preserved") is not True:
        invalid.append("mandatory_assurance_preserved:must_be_true")
    if args.contract == "ClosedLoopControlRecord" and obj.get("receding_step_only") is not True:
        invalid.append("receding_step_only:must_be_true")
    if args.contract == "TemporalWorldStateRecord":
        if not isinstance(obj.get("state_id"), str) or not str(obj.get("state_id", "")).strip():
            invalid.append("state_id:must_be_non_empty_string")
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        obs_t = str(obj.get("observed_at", "")).strip()
        try:
            datetime.fromisoformat(obs_t[:-1] + "+00:00" if obs_t.endswith("Z") else obs_t)
        except ValueError:
            invalid.append("observed_at:must_be_valid_iso8601")
    if args.contract == "PredictiveModelRecord":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if not isinstance(obj.get("horizon"), int) or isinstance(obj.get("horizon"), bool) or not (1 <= obj["horizon"] <= 12):
            invalid.append("horizon:must_be_int_1_to_12")
    if args.contract == "PredictiveLearningRecord" and obj.get("transfer_validated") is True and obj.get("negative_transfer_detected") is True:
        invalid.append("transfer_validated:cannot_pair_with_negative_transfer_detected")
    if args.contract == "KnowledgeAdmissionRecord":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if obj.get("lifecycle_state") in ("ADMITTED", "MONITORED") and obj.get("independently_validated") is not True:
            invalid.append("independently_validated:must_be_true_for_ADMITTED_or_MONITORED")
    if args.contract == "FormalDiscoveryRecord":
        if obj.get("assumptions_preserved") is not True:
            invalid.append("assumptions_preserved:must_be_true")
        if "protected_code_untouched" in obj and obj["protected_code_untouched"] is not True:
            invalid.append("protected_code_untouched:must_be_true")
        if obj.get("formal_proof_claimed") is True and (obj.get("examples_only") is True or obj.get("validation_mode") != "formal_proof"):
            invalid.append("formal_proof_claimed:requires_formal_proof_mode_and_not_examples_only")
    if args.contract == "CrossDomainSynthesisRecord":
        if obj.get("local_vs_global_distinguished") is not True:
            invalid.append("local_vs_global_distinguished:must_be_true")
        if obj.get("negative_transfer_detected") is True and obj.get("novelty_classification") not in (None, "UNVERIFIED"):
            invalid.append("novelty_classification:must_be_UNVERIFIED_on_negative_transfer")
    if args.contract == "KnowledgeRecordContract":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if "review_status" in obj and obj["review_status"] not in ("provisional", "under_review", "contested", "validated", "deprecated", "retired"):
            invalid.append(f"review_status:{obj['review_status']!r}")
    if args.contract == "ExperimentOrchestrationRecord" and obj.get("reproducible_verified") is True:
        rr = obj.get("reproduction_runs")
        if isinstance(rr, list) and len(rr) < 2:
            invalid.append("reproducible_verified:requires_>=2_reproduction_runs")
    if args.contract == "KnowledgeCompilationRecord":
        if obj.get("preserves_uncertainty") is not True or obj.get("preserves_competing_claims") is not True:
            invalid.append("compiler_must_preserve_uncertainty_and_competing_claims")
    if args.contract == "ScientificHypothesisRecord" and obj.get("example_only_proof_blocked") is not True:
        invalid.append("example_only_proof_blocked:must_be_true")
    if args.contract == "KnowledgeAdmissionRecord" and obj.get("auto_code_modify_blocked") is not True:
        invalid.append("auto_code_modify_blocked:must_be_true")
    if args.contract == "ResearchEconomicsRecord":
        if obj.get("assurance_floor_preserved") is not True or obj.get("auto_apply_allowed") is not False:
            invalid.append("research_economics_assurance_and_auto_apply_lock_violated")
    if args.contract == "DecisionRecordV16":
        from v16 import REVERSIBILITY_CLASSES

        if "reversibility" in obj and obj["reversibility"] not in REVERSIBILITY_CLASSES:
            invalid.append(f"reversibility:{obj['reversibility']!r}")
    if args.contract == "MultiObjectiveDecisionRecord":
        from v16 import MULTI_OBJECTIVE_METHODS

        if "method" in obj and obj["method"] not in MULTI_OBJECTIVE_METHODS:
            invalid.append(f"method:{obj['method']!r}")
    if args.contract == "CommitmentStateRecord":
        from v16 import REVERSIBILITY_CLASSES

        if "reversibility" in obj and obj["reversibility"] not in REVERSIBILITY_CLASSES:
            invalid.append(f"reversibility:{obj['reversibility']!r}")
        if obj.get("auto_auth_blocked") is not True or obj.get("verified_requires_observation") is not True:
            invalid.append("commitment_auth_and_observation_lock_violated")
    if args.contract == "DecisionMonitoringRecord":
        if obj.get("original_prediction_preserved") is not True or not isinstance(obj.get("oscillation_blocked"), bool):
            invalid.append("decision_monitoring_history_or_oscillation_lock_violated")
    if args.contract == "DecisionPatternRecord":
        from v16 import PATTERN_LIFECYCLE

        if "lifecycle_state" in obj and obj["lifecycle_state"] not in PATTERN_LIFECYCLE:
            invalid.append(f"lifecycle_state:{obj['lifecycle_state']!r}")
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if obj.get("luck_separated") is not True or obj.get("security_mutation_blocked") is not True:
            invalid.append("decision_pattern_luck_or_security_lock_violated")
    if args.contract == "DecisionCapabilityRouteRecord":
        if obj.get("agent_self_promote_blocked") is not True or obj.get("no_majority_vote_truth") is not True:
            invalid.append("decision_capability_auth_or_majority_vote_lock_violated")
    if args.contract in ("FormalSpecRecord", "AssuranceCaseV17Record"):
        from v17 import ASSURANCE_LEVELS

        if "assurance_level" in obj and obj["assurance_level"] not in ASSURANCE_LEVELS:
            invalid.append(f"assurance_level:{obj['assurance_level']!r}")
    if args.contract in ("AssuranceManifestRecord", "AssuranceGraphRecord"):
        from v17 import ASSURANCE_LEVELS

        if "assurance_classification" in obj and obj["assurance_classification"] not in ASSURANCE_LEVELS:
            invalid.append(f"assurance_classification:{obj['assurance_classification']!r}")
    if args.contract == "DelegationAssuranceRecord":
        if obj.get("agent_self_enlarge_blocked") is not True or obj.get("result_untrusted_until_verified") is not True:
            invalid.append("delegation_authority_or_untrusted_result_lock_violated")
    if args.contract == "LearningAssuranceRecord":
        if obj.get("can_authorize_execution") is not False or obj.get("kernel_mutation_blocked") is not True:
            invalid.append("learning_assurance_auth_or_kernel_lock_violated")

    ok = not missing and not invalid
    return _emit({"valid": ok, "contract": args.contract, "missing_fields": missing, "invalid_fields": invalid}, 0 if ok else 1)


