"""V12 Phase 4 & 8: Adaptive Strategy Synthesis, Multi-Objective Evaluation & Switching."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from v11._common import finite_float, opt_str, req_str, strict_bool
from .program_synthesis import synthesize_cognitive_program

STRATEGY_ARCHETYPES = (
    "direct",
    "research_first",
    "experiment_first",
    "decomposition_first",
    "optimization",
    "robust_fallback",
    "agent_assisted",
    "hybrid",
)


def _strategy_candidate(
    archetype: str,
    objective: str,
    problem_class: str,
    complexity: str,
    risk: str,
    budget: float,
    allow_research: bool,
) -> Dict[str, Any]:
    prog_cls_map = {
        "direct": "general",
        "research_first": "research",
        "experiment_first": "scientific",
        "decomposition_first": "planning",
        "optimization": "optimization",
        "robust_fallback": "debugging",
        "agent_assisted": "architecture_systems",
        "hybrid": problem_class,
    }
    prog = synthesize_cognitive_program({
        "objective": objective,
        "problem_class": prog_cls_map[archetype],
        "complexity": "simple" if archetype == "direct" else complexity,
        "risk": risk,
        "budget": budget,
        "allow_research": allow_research,
        "include_learning": archetype in ("hybrid", "experiment_first", "robust_fallback"),
    })
    profiles = {
        "direct": (0.72 if complexity == "simple" else 0.58, 0.70, 0.85, 0.25 if risk in ("R0", "R1") else 0.55, 0.88, 0.15, 0.18),
        "research_first": (0.84, 0.88, 0.90, 0.20, 0.85, 0.20, 0.22),
        "experiment_first": (0.86, 0.92, 0.82, 0.22, 0.80, 0.25, 0.28),
        "decomposition_first": (0.85, 0.86, 0.84, 0.22, 0.78, 0.28, 0.25),
        "optimization": (0.87, 0.83, 0.82, 0.24, 0.75, 0.30, 0.26),
        "robust_fallback": (0.82, 0.94, 0.86, 0.14, 0.92, 0.15, 0.25),
        "agent_assisted": (0.88, 0.82, 0.88, 0.22, 0.76, 0.32, 0.34),
        "hybrid": (0.90, 0.89, 0.88, 0.18, 0.82, 0.28, 0.30),
    }
    eq, feas, ev_s, rsk, rev, rec_diff, vcost = profiles[archetype]
    prog_cost = prog.get("total_estimated_cost", 1.0)
    net_res = round(prog_cost + vcost, 4)
    worst_case = round(max(0.0, eq - rsk * 1.4 - (1.0 - rev) * 0.25), 4)
    sid = f"strat_{archetype}_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}"
    return {
        "strategy_id": sid,
        "candidate_approach": archetype,
        "strategic_objective": objective,
        "assumptions": [f"problem_class={problem_class}", f"risk={risk}", f"research_allowed={allow_research}"],
        "preconditions": ["objective_validated", "governance_gate_active"],
        "cognitive_program_ids": [prog["program_id"]] if prog.get("program_id") else [],
        "program_valid": bool(prog.get("valid", False)),
        "execution_order": prog.get("execution_order", []),
        "resource_budget": round(budget, 4),
        "dependencies": ["verification_report"],
        "expected_outcomes": {"expected_quality": eq, "worst_case_quality": worst_case},
        "risks": [f"residual_risk={rsk}"],
        "alternative_paths": [a for a in ("robust_fallback", "decomposition_first") if a != archetype],
        "decision_checkpoints": ["pre_execution_validation", "post_verification_gate"],
        "completion_criteria": ["all_verification_obligations_passed"],
        "verification_obligations": prog.get("verification_obligations", ["schema_check:VerificationContractRecord"]),
        "metrics": {
            "expected_quality": eq,
            "feasibility": feas,
            "evidence_strength": ev_s,
            "resource_consumption": net_res,
            "risk": rsk,
            "reversibility": rev,
            "recovery_difficulty": rec_diff,
            "verification_cost": vcost,
            "worst_case_quality": worst_case,
            "minimax_regret_proxy": round(1.0 - worst_case, 4),
        },
    }


def run_strategy_synthesis(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Synthesize, evaluate (Pareto + Minimax Regret) or adaptively switch strategies."""
    if not isinstance(spec, dict):
        raise ValueError("strategy synthesis spec must be a JSON object")
    action = opt_str(spec, "action", "discover").lower()

    if action == "switch":
        prev = req_str(spec, "previous_strategy")
        trig = req_str(spec, "triggering_observation")
        new_ev = opt_str(spec, "new_evidence", "")
        alt = req_str(spec, "alternative_selected")
        exp_imp = finite_float(spec, "expected_improvement", 0.0)
        failed_raw = spec.get("failed_strategies", [])
        changed_assump = strict_bool(spec, "changed_assumptions", False)
        if not isinstance(failed_raw, list):
            raise ValueError("failed_strategies must be a list")

        if alt == prev:
            return {
                "valid": False,
                "switched": False,
                "error": "cannot_switch_to_identical_strategy",
                "previous_strategy": prev,
                "alternative_selected": alt,
            }
        if alt in failed_raw and not (changed_assump or bool(new_ev)):
            return {
                "valid": False,
                "switched": False,
                "error": "cannot_repeat_failed_strategy_without_changed_assumption_or_new_evidence",
                "previous_strategy": prev,
                "alternative_selected": alt,
            }
        if exp_imp <= 0.0 or (not new_ev and exp_imp < 0.08):
            return {
                "valid": True,
                "switched": False,
                "reason": "marginal_or_nonpositive_improvement_keep_current_strategy",
                "previous_strategy": prev,
                "selected_strategy": prev,
                "prevents_thrashing": True,
            }
        return {
            "valid": True,
            "switched": True,
            "previous_strategy": prev,
            "triggering_observation": trig,
            "new_evidence": new_ev,
            "alternative_selected": alt,
            "expected_improvement": round(exp_imp, 4),
            "actual_outcome": opt_str(spec, "actual_outcome", "pending_execution"),
            "coherence_preserved": True,
        }

    objective = req_str(spec, "objective")
    problem_class = opt_str(spec, "problem_class", "general").lower()
    complexity = opt_str(spec, "complexity", "moderate").lower()
    risk = req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk: {risk!r}")
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity: {complexity!r}")
    unc_high = strict_bool(spec, "uncertainty_high", False)
    budget = finite_float(spec, "budget", 2.2 if complexity == "simple" else 4.0)
    allow_research = strict_bool(spec, "allow_research", True)

    # Ordinary tasks stay direct and skip full multi-strategy search
    if complexity == "simple" and risk in ("R0", "R1") and not unc_high:
        direct = _strategy_candidate("direct", objective, problem_class, complexity, risk, budget, allow_research)
        return {
            "valid": direct["program_valid"],
            "ordinary_bypassed": True,
            "selected_strategy": direct,
            **direct,
            "nondominated_alternatives": [direct["candidate_approach"]],
            "dominated_pruned": [],
            "strategic_coherence": {"advances_authorized_objective": True, "local_undermines_global": False},
        }

    # Generate materially different candidates (bounded)
    pool = ["direct", "decomposition_first", "robust_fallback", "hybrid"]
    if allow_research:
        pool.append("research_first")
    if unc_high or problem_class in ("debugging", "scientific", "causal"):
        pool.append("experiment_first")
    if problem_class in ("optimization", "csp", "multi_objective"):
        pool.append("optimization")
    if risk in ("R2", "R3") or complexity == "complex":
        pool.append("agent_assisted")

    custom = spec.get("custom_candidates", [])
    if not isinstance(custom, list):
        raise ValueError("custom_candidates must be a list")

    candidates = [_strategy_candidate(a, objective, problem_class, complexity, risk, budget, allow_research) for a in dict.fromkeys(pool)]
    valid_cands = [c for c in candidates if c["program_valid"]]
    for item in custom:
        if not isinstance(item, dict):
            raise ValueError("custom strategy item must be an object")
        eq = finite_float(item, "expected_quality", 0.6)
        rsk = finite_float(item, "risk", 0.3)
        res = finite_float(item, "resource_consumption", 0.5)
        rev = finite_float(item, "reversibility", 0.7)
        for lf in ("assumptions", "preconditions", "cognitive_program_ids", "verification_obligations"):
            if lf in item:
                lv = item[lf]
                if not isinstance(lv, list) or not all(isinstance(s, str) and s.strip() for s in lv):
                    raise ValueError(f"custom strategy {lf} must be a list of non-empty strings")
        valid_cands.append({
            "strategy_id": req_str(item, "strategy_id"),
            "candidate_approach": opt_str(item, "candidate_approach", "custom"),
            "strategic_objective": objective,
            "assumptions": item.get("assumptions", ["custom"]),
            "preconditions": item.get("preconditions", ["authorized"]),
            "cognitive_program_ids": item.get("cognitive_program_ids", ["prog_custom"]),
            "program_valid": True,
            "expected_outcomes": {"expected_quality": eq, "worst_case_quality": round(max(0.0, eq - rsk), 4)},
            "risks": [f"residual_risk={rsk}"],
            "verification_obligations": item.get("verification_obligations", ["verify_result"]),
            "metrics": {
                "expected_quality": eq, "feasibility": finite_float(item, "feasibility", 0.8),
                "evidence_strength": finite_float(item, "evidence_strength", 0.7),
                "resource_consumption": res, "risk": rsk, "reversibility": rev,
                "recovery_difficulty": finite_float(item, "recovery_difficulty", 0.2),
                "verification_cost": finite_float(item, "verification_cost", 0.2),
                "worst_case_quality": round(max(0.0, eq - rsk), 4),
            },
        })

    if not valid_cands:
        return {"valid": False, "error": "no_feasible_strategy_within_budget_and_constraints"}

    # Multi-objective Pareto domination: higher expected_quality, evidence_strength, reversibility; lower risk & resource_consumption
    nondominated: List[Dict[str, Any]] = []
    dominated: List[str] = []
    for a in valid_cands:
        ma = a["metrics"]
        is_dom = False
        for b in valid_cands:
            if b is a:
                continue
            mb = b["metrics"]
            ge = (
                mb["expected_quality"] >= ma["expected_quality"]
                and mb["evidence_strength"] >= ma["evidence_strength"]
                and mb["reversibility"] >= ma["reversibility"]
                and mb["risk"] <= ma["risk"]
                and mb["resource_consumption"] <= ma["resource_consumption"]
            )
            strictly = (
                mb["expected_quality"] > ma["expected_quality"]
                or mb["evidence_strength"] > ma["evidence_strength"]
                or mb["reversibility"] > ma["reversibility"]
                or mb["risk"] < ma["risk"]
                or mb["resource_consumption"] < ma["resource_consumption"]
            )
            if ge and strictly:
                is_dom = True
                break
        if is_dom:
            dominated.append(a["candidate_approach"])
        else:
            nondominated.append(a)

    for c in nondominated:
        m = c["metrics"]
        risk_w = 1.1 if risk in ("R2", "R3") else 0.7
        c["composite_score"] = round(
            m["expected_quality"] + 0.4 * m["worst_case_quality"] + 0.3 * m["reversibility"]
            + 0.25 * m["evidence_strength"] - risk_w * m["risk"] - 0.15 * m["resource_consumption"],
            4,
        )
    nondominated.sort(key=lambda x: (-x["composite_score"], x["strategy_id"]))
    best = nondominated[0]
    return {
        "valid": True,
        "ordinary_bypassed": False,
        "selected_strategy": best,
        **best,
        "candidate_count": len(valid_cands),
        "nondominated_alternatives": [x["candidate_approach"] for x in nondominated],
        "dominated_pruned": dominated,
        "strategic_coherence": {
            "advances_authorized_objective": True,
            "operational_tasks_satisfy_tactical": True,
            "local_undermines_global": False,
        },
    }
