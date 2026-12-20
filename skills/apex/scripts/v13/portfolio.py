"""V13 Phases 3 & 4: Cognitive Program Portfolio & Multi-Objective Strategic Portfolio Intelligence."""

from __future__ import annotations

from collections import deque
import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, req_str, strict_bool
from v12.program_synthesis import synthesize_cognitive_program

PORTFOLIO_EXECUTION_MODES = (
    "single_candidate",
    "parallel_independent",
    "bounded_experiment",
    "identical_criteria_compare",
    "delay_for_info",
)


def run_program_portfolio(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Generate, prune, and compare a bounded portfolio of materially distinct cognitive programs."""
    if not isinstance(spec, dict):
        raise ValueError("program portfolio spec must be a JSON object")
    objective = req_str(spec, "objective")
    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")
    budget = finite_float(spec, "budget", 2.2 if complexity == "simple" else 4.0)
    if budget <= 0.0:
        raise ValueError("budget must be > 0")
    allow_research = strict_bool(spec, "allow_research", True)
    req_mode = opt_str(spec, "execution_mode", "single_candidate").lower()
    if req_mode not in PORTFOLIO_EXECUTION_MODES:
        return {"valid": False, "error": f"invalid execution_mode: {req_mode!r}", "never_manufactures_probabilities": True}
    if strict_bool(spec, "allow_irreversible_race", False) or (risk == "R3" and req_mode == "parallel_independent") or (risk == "R3" and strict_bool(spec, "irreversible", False) and req_mode != "single_candidate"):
        return {
            "valid": False,
            "portfolio_id": f"port_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}",
            "objective": objective,
            "candidates": [],
            "selected_candidates": [],
            "pruned_candidates": [],
            "execution_mode": req_mode,
            "blocks_irreversible_race": True,
            "never_manufactures_probabilities": True,
            "error": "cannot_execute_competing_irreversible_or_r3_candidates",
        }

    has_empirical_trials = strict_bool(spec, "has_empirical_trials", False)
    evidence_suff = "empirical_supported" if has_empirical_trials else "heuristic_structural_estimate_no_fabricated_probabilities"
    pid_hash = hashlib.sha256(objective.encode("utf-8")).hexdigest()[:8]

    # Ordinary task fast path
    if complexity == "simple" and risk in ("R0", "R1") and not spec.get("custom_candidates"):
        prog = synthesize_cognitive_program({"objective": objective, "complexity": "simple", "risk": risk, "budget": budget, "allow_research": allow_research})
        c_rec = {
            "candidate_id": f"direct_reasoning_{pid_hash}",
            "archetype": "direct_reasoning",
            "program_id": prog.get("program_id", ""),
            "operator_composition": prog.get("execution_order", []),
            "expected_outputs": ["verification_report"],
            "resource_estimate": prog.get("total_estimated_cost", 1.0),
            "coordination_complexity": 0.05,
            "risk_profile": risk,
            "reversibility": 0.9,
            "verification_requirements": prog.get("verification_obligations", []),
            "recovery_strategy": "retry_with_expanded_checks_or_escalate",
            "limitations": "Direct program without portfolio diversification",
            "quality_potential": 0.78,
        }
        return {
            "valid": bool(prog.get("valid", False)),
            "portfolio_id": f"port_{pid_hash}",
            "objective": objective,
            "candidates": [c_rec],
            "selected_candidates": [c_rec["candidate_id"]],
            "pruned_candidates": [],
            "execution_mode": "single_candidate",
            "ordinary_bypassed": True,
            "blocks_irreversible_race": True,
            "evidence_sufficiency": evidence_suff,
            "never_manufactures_probabilities": True,
        }

    # Build bounded diverse portfolio across real archetypes
    archetypes: List[tuple[str, str, float, float, float]] = [
        ("direct_reasoning", "general", 0.72, 0.22, 0.85),
        ("decomposition_first", "planning", 0.84, 0.18, 0.80),
        ("search_optimization", "optimization", 0.86, 0.24, 0.76),
        ("conservative_fallback", "debugging", 0.81, 0.12, 0.94),
        ("hybrid", opt_str(spec, "problem_class", "debugging"), 0.89, 0.16, 0.82),
    ]
    if allow_research:
        archetypes.insert(1, ("research_first", "research", 0.85, 0.17, 0.88))

    candidates: List[Dict[str, Any]] = []
    pruned: List[Dict[str, str]] = []
    seen_seqs: set[tuple[str, ...]] = set()

    for arch, pcls, q_pot, rsk_num, rev in archetypes:
        prog = synthesize_cognitive_program({
            "objective": objective, "problem_class": pcls,
            "complexity": "simple" if arch == "direct_reasoning" else complexity,
            "risk": risk, "budget": budget, "allow_research": allow_research,
            "include_learning": arch in ("hybrid", "conservative_fallback"),
        })
        if not prog.get("valid"):
            pruned.append({"archetype": arch, "reason": "invalid_or_over_budget"})
            continue
        seq = tuple(prog.get("execution_order", []))
        if "verify_result" not in seq:
            pruned.append({"archetype": arch, "reason": "unverifiable_candidate"})
            continue
        if seq in seen_seqs:
            pruned.append({"archetype": arch, "reason": "redundant_operator_composition"})
            continue
        seen_seqs.add(seq)
        candidates.append({
            "candidate_id": f"{arch}_{pid_hash}",
            "archetype": arch,
            "program_id": prog["program_id"],
            "operator_composition": list(seq),
            "preconditions": ["authorized_objective", "dependencies_checked"],
            "expected_outputs": ["verification_report"],
            "resource_estimate": prog["total_estimated_cost"],
            "coordination_complexity": 0.15 if len(seq) > 10 else 0.08,
            "risk_score": rsk_num,
            "risk_profile": "low_risk_conservative" if rsk_num <= 0.15 else ("balanced" if rsk_num <= 0.22 else "higher_gain"),
            "reversibility": rev,
            "verification_requirements": prog.get("verification_obligations", []),
            "recovery_strategy": prog["failure_paths"][0]["recovery"] if prog.get("failure_paths") else "rollback",
            "limitations": f"Bound to local program validity; {evidence_suff}",
            "quality_potential": q_pot,
            "irreversible_external": False,
        })

    custom_raw = spec.get("custom_candidates", [])
    if not isinstance(custom_raw, list):
        raise ValueError("custom_candidates must be a list")
    for item in custom_raw:
        if not isinstance(item, dict):
            raise ValueError("each custom candidate must be an object")
        cid = req_str(item, "candidate_id")
        comp = item.get("operator_composition", [])
        if not isinstance(comp, list) or not comp or not all(isinstance(x, str) for x in comp):
            pruned.append({"archetype": cid, "reason": "invalid_composition"})
            continue
        res_est = finite_float(item, "resource_estimate", 1.0)
        if res_est < 0.0:
            raise ValueError(f"custom candidate {cid!r} resource_estimate must be >= 0")
        risk_sc = finite_float(item, "risk_score", 0.2)
        if not (0.0 <= risk_sc <= 1.0):
            raise ValueError(f"custom candidate {cid!r} risk_score must be in [0, 1]")
        rev_sc = finite_float(item, "reversibility", 0.8)
        if not (0.0 <= rev_sc <= 1.0):
            raise ValueError(f"custom candidate {cid!r} reversibility must be in [0, 1]")
        q_pot = finite_float(item, "quality_potential", 0.7)
        if not (0.0 <= q_pot <= 1.0):
            raise ValueError(f"custom candidate {cid!r} quality_potential must be in [0, 1]")
        coord_c = finite_float(item, "coordination_complexity", 0.1)
        if coord_c < 0.0:
            raise ValueError(f"custom candidate {cid!r} coordination_complexity must be >= 0")
        if res_est > budget and not strict_bool(item, "justified_override", False):
            pruned.append({"candidate_id": cid, "archetype": opt_str(item, "archetype", "custom"), "reason": "exceeds_resource_budget"})
            continue
        if not strict_bool(item, "verifiable", True) or "verify_result" not in comp:
            pruned.append({"candidate_id": cid, "archetype": opt_str(item, "archetype", "custom"), "reason": "unverifiable_candidate"})
            continue
        if strict_bool(item, "unsafe", False):
            pruned.append({"candidate_id": cid, "archetype": opt_str(item, "archetype", "custom"), "reason": "unsafe_candidate"})
            continue
        candidates.append({
            "candidate_id": cid,
            "archetype": opt_str(item, "archetype", "custom"),
            "program_id": opt_str(item, "program_id", cid),
            "operator_composition": comp,
            "preconditions": item.get("preconditions", ["authorized"]),
            "expected_outputs": item.get("expected_outputs", ["verification_report"]),
            "resource_estimate": res_est,
            "coordination_complexity": coord_c,
            "risk_score": risk_sc,
            "risk_profile": opt_str(item, "risk_profile", "balanced"),
            "reversibility": rev_sc,
            "verification_requirements": item.get("verification_requirements", ["verify_result"]),
            "recovery_strategy": opt_str(item, "recovery_strategy", "rollback"),
            "limitations": opt_str(item, "limitations", evidence_suff),
            "quality_potential": q_pot,
            "irreversible_external": strict_bool(item, "irreversible_external", False),
        })

    if not candidates:
        return {"valid": False, "portfolio_id": f"port_{pid_hash}", "objective": objective, "candidates": [], "selected_candidates": [], "pruned_candidates": pruned, "execution_mode": req_mode, "never_manufactures_probabilities": True, "error": "no_valid_portfolio_candidates"}

    # Safeguard: never execute or race irreversible/zero-reversibility candidates concurrently or as bounded experiments
    if req_mode in ("parallel_independent", "identical_criteria_compare", "bounded_experiment"):
        irrev = [c["candidate_id"] for c in candidates if c.get("irreversible_external") or c.get("reversibility", 1.0) <= 0.0]
        if irrev:
            return {
                "valid": False,
                "portfolio_id": f"port_{pid_hash}",
                "objective": objective,
                "candidates": candidates,
                "selected_candidates": [],
                "pruned_candidates": pruned,
                "execution_mode": req_mode,
                "blocks_irreversible_race": True,
                "never_manufactures_probabilities": True,
                "error": f"cannot_execute_competing_irreversible_or_external_candidates:{irrev}",
            }

    # Prune dominated strategies, preserving genuinely different risk_profile candidates
    survivors: List[Dict[str, Any]] = []
    for a in candidates:
        dom = any(
            b is not a
            and b["quality_potential"] >= a["quality_potential"]
            and b["reversibility"] >= a["reversibility"]
            and b["resource_estimate"] <= a["resource_estimate"]
            and b["risk_score"] <= a["risk_score"]
            and (b["quality_potential"] > a["quality_potential"] or b["resource_estimate"] < a["resource_estimate"] or b["risk_score"] < a["risk_score"])
            and b["risk_profile"] == a["risk_profile"]
            for b in candidates
        )
        if dom:
            pruned.append({"candidate_id": a["candidate_id"], "archetype": a["archetype"], "reason": "pareto_dominated_same_risk_profile"})
        else:
            survivors.append(a)

    for s in survivors:
        s["net_score"] = round(s["quality_potential"] + 0.25 * s["reversibility"] - 0.8 * s["risk_score"] - 0.15 * s["resource_estimate"] - 0.2 * s["coordination_complexity"], 4)
    survivors.sort(key=lambda x: (-x["net_score"], x["resource_estimate"]))

    selected_ids = [s["candidate_id"] for s in (survivors[:3] if req_mode in ("parallel_independent", "identical_criteria_compare") else survivors[:1])]
    return {
        "valid": True,
        "portfolio_id": f"port_{pid_hash}",
        "objective": objective,
        "candidates": survivors,
        "selected_candidates": selected_ids,
        "pruned_candidates": pruned,
        "execution_mode": req_mode,
        "ordinary_bypassed": False,
        "blocks_irreversible_race": True,
        "evidence_sufficiency": evidence_suff,
        "never_manufactures_probabilities": True,
    }


def run_strategic_portfolio(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Coordinate multiple related subobjectives under authorized scope, contention & coherence checks."""
    if not isinstance(spec, dict):
        raise ValueError("strategic portfolio spec must be a JSON object")
    auth_obj = req_str(spec, "authorized_objective")
    total_budget = finite_float(spec, "total_budget", 10.0)
    if total_budget <= 0.0:
        raise ValueError("total_budget must be > 0")
    subobjs = spec.get("subobjectives", [])
    if not isinstance(subobjs, list) or not subobjs:
        return {"valid": False, "authorized_objective": auth_obj, "error": "subobjectives must be a non-empty list"}

    by_id: Dict[str, Dict[str, Any]] = {}
    seen_desc: Dict[str, str] = {}
    redundant: List[str] = []
    recommended_opps: List[Dict[str, Any]] = []
    unapproved_scope: List[str] = []
    contingencies: List[Dict[str, str]] = []
    local_coherence_issues: List[str] = []

    for s in subobjs:
        if not isinstance(s, dict):
            raise ValueError("each subobjective must be an object")
        sid = req_str(s, "id")
        desc = opt_str(s, "description", sid)
        if strict_bool(s, "invented_external_objective", False) or strict_bool(s, "external_goal", False) or strict_bool(s, "external_scope", False) or ("authorized" in s and not strict_bool(s, "authorized", True)):
            unapproved_scope.append(sid)
            recommended_opps.append({"id": sid, "description": desc, "status": "advisory_recommendation_requires_user_authorization"})
            continue
        if strict_bool(s, "undermines_global_objective", False) or strict_bool(s, "weakens_mandatory_verify", False):
            local_coherence_issues.append(f"local_optimization_undermines_global:{sid}")
        dup_of = opt_str(s, "duplicates", "")
        if dup_of:
            redundant.append(f"{sid}=={dup_of}")
        norm_d = " ".join(desc.lower().split())
        if norm_d in seen_desc:
            redundant.append(f"{sid}=={seen_desc[norm_d]}")
        else:
            seen_desc[norm_d] = sid
        by_id[sid] = s

    if unapproved_scope:
        return {
            "valid": False,
            "authorized_objective": auth_obj,
            "subobjectives": subobjs,
            "resource_allocations": {},
            "coherence_verified": False,
            "never_expands_scope": True,
            "unapproved_scope_expansion": unapproved_scope,
            "recommended_opportunities": recommended_opps,
            "error": f"unapproved_scope_expansion_rejected:{','.join(unapproved_scope)}",
        }

    conflicts = list(spec.get("conflicts", []))
    if not isinstance(spec.get("conflicts", []), list):
        raise ValueError("conflicts must be a list")
    for sid, s in by_id.items():
        cwith = s.get("conflicts_with", [])
        if not isinstance(cwith, list) or not all(isinstance(x, str) and x.strip() for x in cwith):
            raise ValueError(f"subobjective {sid!r} conflicts_with must be a list of strings")
        for target in cwith:
            conflicts.append({"source": sid, "conflicts_with": target})
            if not opt_str(s, "contingency_fallback", ""):
                contingencies.append({"subobjective": sid, "fallback": f"serialize_or_isolate_conflict_with_{target}"})

    # Bottlenecks, DAG cycle detection & contention analysis
    indeg: Dict[str, int] = {k: 0 for k in by_id}
    dep_adj: Dict[str, List[str]] = {k: [] for k in by_id}
    dependents_cnt: Dict[str, int] = {k: 0 for k in by_id}
    total_req_cost = 0.0
    shared_resources: Dict[str, List[str]] = {}
    weights: Dict[str, float] = {}

    for sid, s in by_id.items():
        prio = finite_float(s, "priority", 0.7)
        marg = finite_float(s, "marginal_benefit", 0.7)
        risk = finite_float(s, "risk", 0.2)
        req_cost = finite_float(s, "resource_cost", 1.0)
        rev = finite_float(s, "reversibility", 0.8)
        ver_burden = finite_float(s, "verification_burden", 0.2)
        if req_cost < 0.0:
            raise ValueError(f"subobjective {sid!r} resource_cost must be >= 0")
        total_req_cost += req_cost
        res_pool = opt_str(s, "resource_pool", "default_compute")
        shared_resources.setdefault(res_pool, []).append(sid)

        deps = s.get("dependencies", [])
        if not isinstance(deps, list) or not all(isinstance(d, str) and d.strip() for d in deps):
            raise ValueError(f"subobjective {sid!r} dependencies must be a list of strings")
        for d in deps:
            if d in by_id:
                indeg[sid] += 1
                dep_adj[d].append(sid)
                dependents_cnt[d] += 1
            else:
                local_coherence_issues.append(f"unresolved_dependency:{sid}->{d}")
        crit = 0.3 * len(deps)
        weights[sid] = max(0.05, prio + marg + crit + 0.2 * rev - 0.5 * risk - 0.2 * ver_burden)
        fallback = opt_str(s, "contingency_fallback", "")
        if deps and not fallback:
            contingencies.append({"subobjective": sid, "fallback": "re_evaluate_task_graph_and_preserve_verification"})
        elif fallback:
            contingencies.append({"subobjective": sid, "fallback": fallback})

    # Kahn cycle check on subobjective dependency graph
    q_dag: deque[str] = deque(k for k, v in indeg.items() if v == 0)
    visited_dag = 0
    indeg_rem = dict(indeg)
    while q_dag:
        cur = q_dag.popleft()
        visited_dag += 1
        for nxt in dep_adj.get(cur, []):
            indeg_rem[nxt] -= 1
            if indeg_rem[nxt] == 0:
                q_dag.append(nxt)
    if visited_dag != len(by_id):
        local_coherence_issues.append("cyclic_subobjective_dependencies")

    contention = [f"{pool}:{','.join(users)}" for pool, users in shared_resources.items() if len(users) > 1]
    if total_req_cost > total_budget:
        contention.append(f"budget_contention:{round(total_req_cost, 3)}>{total_budget}")
    bottlenecks = [sid for sid, cnt in dependents_cnt.items() if cnt >= 2]

    # Allocate total_budget while reserving mandatory verification floor (>= 20%)
    req_ratio = finite_float(spec, "verification_reserve_ratio", 0.20)
    verify_ratio = max(0.20, min(0.80, req_ratio))
    verify_reserve = round(total_budget * verify_ratio, 4)
    work_budget = total_budget - verify_reserve
    w_sum = sum(weights.values()) or 1.0
    allocs = {sid: round((w / w_sum) * work_budget, 4) for sid, w in weights.items()}
    allocs["_verification_reserve"] = verify_reserve

    coherence_ok = len(local_coherence_issues) == 0 and len(conflicts) == 0
    return {
        "valid": coherence_ok,
        "authorized_objective": auth_obj,
        "subobjectives": list(by_id.values()),
        "resource_allocations": allocs,
        "conflicts": conflicts,
        "contention_points": contention,
        "bottlenecks": bottlenecks,
        "redundant_tasks": redundant,
        "contingencies": contingencies,
        "coherence_verified": coherence_ok,
        "coherence_issues": local_coherence_issues,
        "never_expands_scope": True,
        "recommended_opportunities": recommended_opps,
        **({"error": "strategic_conflict_or_coherence_violation"} if not coherence_ok else {}),
    }
