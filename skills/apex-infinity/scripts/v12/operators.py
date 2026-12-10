"""V12 Phases 1 & 9: Typed Cognitive Operator System & Versioned Registry."""

from __future__ import annotations

import copy
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, req_str, strict_bool

OPERATOR_FAMILIES = (
    "Perception",
    "Representation",
    "Reasoning",
    "Discovery",
    "Strategic",
    "Execution",
    "Learning",
)
EXECUTION_MODES = ("deterministic", "host_model_reasoning", "hybrid_deterministic_plus_host")
OPERATOR_LIFECYCLE = ("ACTIVE", "DEPRECATED", "RETIRED")
VALID_RISKS = ("R0", "R1", "R2", "R3")

REQUIRED_OP_FIELDS = (
    "operator_id", "version", "family", "purpose", "execution_mode",
    "input_contract", "output_contract", "preconditions", "postconditions",
    "required_evidence", "risk_classification", "resource_requirements",
    "expected_cost", "failure_modes", "recovery_behavior",
    "verification_method", "applicable_categories", "limitations",
)

def _op(
    oid: str, family: str, purpose: str, mode: str,
    inp: List[str], out: List[str], pre: List[str], post: List[str],
    req_ev: List[str], risk: str, cost: float, fail: List[str], rec: str,
    ver: str, cats: List[str], lim: str, mechanism: str = "deterministic",
) -> Dict[str, Any]:
    return {
        "operator_id": oid,
        "version": "1.0.0",
        "family": family,
        "purpose": purpose,
        "execution_mode": mode,
        "default_mechanism": mechanism,
        "input_contract": inp,
        "output_contract": out,
        "preconditions": pre,
        "postconditions": post,
        "required_evidence": req_ev,
        "risk_classification": risk,
        "resource_requirements": {"tokens_est": int(round(cost * 1000)), "tools": []},
        "expected_cost": round(cost, 3),
        "failure_modes": fail,
        "recovery_behavior": rec,
        "verification_method": ver,
        "applicable_categories": cats,
        "limitations": lim,
        "lifecycle_state": "ACTIVE",
        "backend_reuse": "apex-kernel.py / scripts/v11 / host_llm",
    }


BUILTIN_OPERATORS: Dict[str, Dict[str, Any]] = {
    "interpret_objective": _op(
        "interpret_objective", "Perception",
        "Parse objective, deliverables, constraints, and ambiguity level via compile-objective contract.",
        "hybrid_deterministic_plus_host", ["raw_objective"], ["objective_spec", "requirements"],
        ["non_empty_objective"], ["objective_traceability_defined"], ["user_prompt"], "R0", 0.15,
        ["ambiguous_objective", "conflicting_requirements"], "clarify_ambiguity_or_defer",
        "schema_check:CompiledObjectiveRecord", ["general", "planning", "debugging", "architecture"],
        "Natural language intent disambiguation relies on host model.", "host_model",
    ),
    "extract_context": _op(
        "extract_context", "Perception",
        "Gather bounded task context honoring sensitivity and authority precedence.",
        "deterministic", ["raw_objective"], ["context_bundle"],
        ["path_or_context_available"], ["budget_bounded_context"], ["observed_files"], "R0", 0.12,
        ["stale_context", "secret_exposure"], "drop_restricted_and_refresh",
        "context_pack_sensitivity_and_budget_check", ["general", "debugging", "architecture"],
        "Bounded by explicit byte budget and local files.", "local_tool",
    ),
    "identify_constraints": _op(
        "identify_constraints", "Perception",
        "Extract invariants, dependencies, safety gates, and risk bounds.",
        "hybrid_deterministic_plus_host", ["objective_spec"], ["constraint_set", "assumptions"],
        ["objective_spec_valid"], ["constraints_enumerated"], ["explicit_requirements"], "R0", 0.15,
        ["hidden_constraint_missed"], "refine_constraints_on_counterexample",
        "constraint_non_empty_check", ["optimization", "planning", "architecture", "security"],
        "Implicit domain constraints require host/specialist verification.", "host_model",
    ),
    "formalize_problem": _op(
        "formalize_problem", "Representation",
        "Construct typed problem representation and select structure-revealing model.",
        "deterministic", ["objective_spec", "constraint_set"], ["problem_model", "representation_spec"],
        ["objective_and_constraints_present"], ["typed_problem_representation"], ["explicit_requirements"], "R0", 0.18,
        ["lossy_abstraction", "missing_state_var"], "transform_representation_with_loss_audit",
        "schema_check:ProblemModelRecord", ["optimization", "csp", "graph", "debugging", "architecture"],
        "Does not guarantee NP-hard completeness outside bounded checks.", "deterministic",
    ),
    "construct_situation_graph": _op(
        "construct_situation_graph", "Representation",
        "Build bounded 256-node task situation graph propagating contradictions and impact.",
        "deterministic", ["problem_model"], ["situation_graph"],
        ["valid_nodes_and_edges"], ["at_risk_nodes_identified"], ["observed_or_inferred_nodes"], "R0", 0.20,
        ["dangling_edge", "projection_cap_exceeded"], "prune_low_relevance_nodes",
        "schema_check:SituationGraphRecord", ["debugging", "architecture", "causal", "planning"],
        "Ephemeral projection <= 256 nodes.", "deterministic",
    ),
    "deductive_check": _op(
        "deductive_check", "Reasoning",
        "Check logical/constraint consistency and precondition invariants.",
        "deterministic", ["problem_model", "constraint_set"], ["reasoning_findings", "verified_claims"],
        ["constraints_valid"], ["contradictions_detected"], ["formal_rules"], "R0", 0.14,
        ["unsatisfiable_constraints"], "report_conflict_and_trigger_refinement",
        "deterministic_constraint_and_fsm_check", ["optimization", "csp", "security", "architecture"],
        "Symbolic within declared constraint set.", "deterministic",
    ),
    "bayesian_update": _op(
        "bayesian_update", "Reasoning",
        "Update belief confidence from prior and likelihood ratio with finite checks.",
        "deterministic", ["assumptions", "evidence_bundle"], ["belief_state"],
        ["valid_prior_and_lr"], ["posterior_calibrated"], ["empirical_likelihood_ratio"], "R1", 0.15,
        ["non_finite_input", "base_rate_neglect"], "reject_non_finite_and_abstain",
        "schema_check:BeliefPropositionRecord", ["debugging", "research", "scientific", "uncertainty"],
        "Single-hypothesis LR update; multi-hypothesis needs active discrimination.", "deterministic",
    ),
    "causal_model": _op(
        "causal_model", "Reasoning",
        "Distinguish correlation from mechanism and counterfactual causal hypotheses.",
        "hybrid_deterministic_plus_host", ["problem_model", "evidence_bundle"], ["causal_graph", "hypotheses", "reasoning_findings"],
        ["temporal_precedence_checked"], ["mechanisms_and_confounders_explicit"], ["observation_or_experiment"], "R1", 0.28,
        ["correlation_claimed_as_causation"], "downgrade_claim_to_hypothesis",
        "causal_mechanism_and_confounder_gate", ["debugging", "causal", "scientific", "postmortem"],
        "Observational inference remains tentative without experiment.", "host_model",
    ),
    "analogical_map": _op(
        "analogical_map", "Reasoning",
        "Map structural relations across domains while explicitly documenting breaking boundaries.",
        "hybrid_deterministic_plus_host", ["problem_model", "retrieved_principles"], ["structural_analogy", "failure_boundaries"],
        ["explicit_failure_boundaries"], ["structural_mapping_verified"], ["structural_similarity_evidence"], "R1", 0.22,
        ["superficial_lexical_analogy"], "reject_analogy_lacking_relational_map",
        "structural_analogy_boundary_gate", ["general", "architecture", "unfamiliar"],
        "Analogies guide hypothesis generation, never standalone proof.", "host_model",
    ),
    "discover_information": _op(
        "discover_information", "Discovery",
        "Retrieve missing evidence under VOI stopping rules and entropy estimation.",
        "hybrid_deterministic_plus_host", ["context_bundle", "assumptions"], ["evidence_bundle", "retrieved_principles"],
        ["voi_positive_or_mandatory"], ["uncertainty_reduced"], ["source_provenance"], "R0", 0.30,
        ["tool_unavailable", "stale_source"], "enter_honest_degraded_mode",
        "voi_and_provenance_audit", ["research", "debugging", "unfamiliar"],
        "Research requires external tool/source access; degrades honestly otherwise.", "research_op",
    ),
    "generate_hypotheses": _op(
        "generate_hypotheses", "Discovery",
        "Propose falsifiable competing hypotheses for diagnosis or unfamiliar structure.",
        "hybrid_deterministic_plus_host", ["problem_model", "evidence_bundle"], ["hypotheses"],
        ["minimum_problem_context"], ["discriminating_predictions_listed"], ["observed_symptoms"], "R0", 0.25,
        ["single_hypothesis_tunnel_vision"], "force_competing_alternative_hypothesis",
        "hypothesis_falsifiability_check", ["debugging", "scientific", "unfamiliar"],
        "Hypothesis quality depends on host reasoning and evidence diversity.", "host_model",
    ),
    "discover_counterexamples": _op(
        "discover_counterexamples", "Discovery",
        "Seek counterexamples violating candidate solutions or abstract assumptions.",
        "deterministic", ["candidate_solutions", "constraint_set"], ["counterexamples", "refinement_triggers"],
        ["candidate_and_constraints_present"], ["edge_case_flaws_exposed"], ["test_or_invariant_spec"], "R1", 0.22,
        ["repeated_failed_path"], "block_repeat_and_trigger_cegar_refine",
        "counterexample_non_repeat_gate", ["debugging", "optimization", "security", "csp"],
        "Exhaustive only over bounded test/constraint space.", "deterministic",
    ),
    "discover_alternatives": _op(
        "discover_alternatives", "Discovery",
        "Generate and Pareto-prune bounded distinct candidate solutions.",
        "deterministic", ["problem_model", "reasoning_findings"], ["candidate_solutions"],
        ["constraints_and_actions_present"], ["nondominated_beam_ready"], ["model_scores"], "R0", 0.24,
        ["infeasible_candidates", "dominated_bloat"], "prune_infeasible_and_dominated",
        "schema_check:SolutionDiscoveryRecord", ["optimization", "architecture", "planning", "general"],
        "Heuristic scoring inside declared model.", "deterministic",
    ),
    "evaluate_strategy": _op(
        "evaluate_strategy", "Strategic",
        "Compare strategies across quality, worst-case regret, reversibility, and risk.",
        "deterministic", ["candidate_solutions", "constraint_set"], ["strategy_spec"],
        ["at_least_one_candidate"], ["nondominated_strategy_selected"], ["risk_and_cost_estimates"], "R1", 0.22,
        ["missing_worst_case", "low_reversibility_unapproved"], "switch_to_contingent_or_verify_first",
        "schema_check:SynthesizedStrategyRecord", ["planning", "architecture", "strategic", "general"],
        "Contingent estimates are bounded heuristic models.", "deterministic",
    ),
    "allocate_resources": _op(
        "allocate_resources", "Strategic",
        "Apply CETIE hierarchical allocation and rational Value-of-Computation stopping.",
        "deterministic", ["strategy_spec", "objective_spec"], ["resource_plan"],
        ["finite_budget"], ["verification_reserve_preserved"], ["profile_and_risk"], "R0", 0.10,
        ["diminishing_returns", "budget_exhausted"], "interrupt_optional_keep_verify",
        "verification_floor_and_voc_check", ["general", "optimization", "strategic"],
        "Token counts derived by byte/4 estimation heuristic.", "deterministic",
    ),
    "plan_execution": _op(
        "plan_execution", "Execution",
        "Compile multi-horizon DAG execution plan with checkpoints, governance gates, and recovery.",
        "deterministic", ["strategy_spec", "resource_plan"], ["execution_plan"],
        ["authorized_strategy"], ["acyclic_dag_and_recovery_ready"], ["dependency_checks"], "R1", 0.20,
        ["goal_cycle", "missing_dependency"], "reject_cycle_and_replan",
        "schema_check:PlanGraph", ["planning", "architecture", "debugging", "general"],
        "Requires runtime execution/monitoring for real-world effects.", "deterministic",
    ),
    "verify_result": _op(
        "verify_result", "Execution",
        "Verify candidate output against contracts, assertions, invariants, and evidence level.",
        "hybrid_deterministic_plus_host", ["execution_plan", "candidate_solutions"], ["verification_report"],
        ["verification_criteria_defined"], ["classified_evidence_result"], ["executed_tests_or_checks"], "R2", 0.30,
        ["verification_failed", "false_proof_claim"], "emit_counterexample_to_refinement",
        "schema_check:VerificationContractRecord", ["general", "debugging", "security", "architecture"],
        "Empirically tests finite cases; independent review needed for R2/R3.", "independent_verifier",
    ),
    "diagnose_and_learn": _op(
        "diagnose_and_learn", "Learning",
        "Attribute outcome errors, abstract structural lessons, and validate held-out transfer.",
        "deterministic", ["verification_report", "execution_plan"], ["abstracted_procedure", "performance_record"],
        ["outcome_observed"], ["privacy_checked_procedure_candidate"], ["verification_report"], "R0", 0.16,
        ["negative_transfer", "causal_overclaim", "secret_leak"], "block_secret_and_demote_harmful",
        "schema_check:OutcomeAttributionRecord", ["general", "debugging", "optimization", "planning"],
        "Never auto-modifies executable code or bypasses held-out validation.", "deterministic",
    ),
}


def validate_operator_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate an operator contract for completeness, finite costs, risk & execution mode honesty."""
    if not isinstance(spec, dict):
        raise ValueError("operator spec must be a JSON object")
    missing = [f for f in REQUIRED_OP_FIELDS if f not in spec or spec[f] is None]
    if missing:
        return {"valid": False, "error": f"missing_operator_fields:{','.join(missing)}"}

    oid = req_str(spec, "operator_id")
    ver = req_str(spec, "version")
    fam = req_str(spec, "family")
    if fam not in OPERATOR_FAMILIES:
        return {"valid": False, "error": f"invalid family {fam!r}"}
    mode = req_str(spec, "execution_mode")
    if mode not in EXECUTION_MODES:
        return {"valid": False, "error": f"invalid execution_mode {mode!r}"}
    risk = req_str(spec, "risk_classification")
    if risk not in VALID_RISKS:
        return {"valid": False, "error": f"invalid risk_classification {risk!r}"}
    lstate = opt_str(spec, "lifecycle_state", "ACTIVE").upper()
    if lstate not in OPERATOR_LIFECYCLE:
        return {"valid": False, "error": f"invalid lifecycle_state {lstate!r}"}
    cost = finite_float(spec, "expected_cost", 0.1)
    if cost < 0.0:
        return {"valid": False, "error": "expected_cost must be >= 0"}

    for lf in ("input_contract", "output_contract", "preconditions", "postconditions", "required_evidence", "failure_modes", "applicable_categories"):
        if not isinstance(spec[lf], list) or not spec[lf] or not all(isinstance(x, str) and x.strip() for x in spec[lf]):
            return {"valid": False, "error": f"{lf} must be a non-empty list of strings"}
    if not isinstance(spec["resource_requirements"], dict):
        return {"valid": False, "error": "resource_requirements must be an object"}
    for sf in ("purpose", "recovery_behavior", "verification_method", "limitations"):
        req_str(spec, sf)

    # Anti-pretense rule: natural-language interpretation/analogy/hypothesis claims cannot masquerade as purely deterministic unless constrained
    if oid in ("interpret_objective", "generate_hypotheses", "analogical_map") and mode == "deterministic":
        return {"valid": False, "error": "nl_semantic_operator_cannot_claim_pure_deterministic_mode"}

    norm_op = dict(spec)
    norm_op["operator_id"] = oid
    norm_op["version"] = ver
    norm_op["family"] = fam
    norm_op["execution_mode"] = mode
    norm_op["risk_classification"] = risk
    norm_op["lifecycle_state"] = lstate
    return {
        "valid": True,
        "operator_id": oid,
        "version": ver,
        "family": fam,
        "lifecycle_state": lstate,
        "execution_mode": mode,
        "normalized_operator": norm_op,
    }


def build_operator_catalog(custom_ops: Any) -> tuple[Dict[str, Dict[str, Any]], str | None]:
    """Build normalized catalog from built-ins + validated custom_operators without shadowing/duplication."""
    if not isinstance(custom_ops, list):
        raise ValueError("custom_operators must be a list")
    catalog: Dict[str, Dict[str, Any]] = copy.deepcopy(BUILTIN_OPERATORS)
    for cop in custom_ops:
        v = validate_operator_spec(cop)
        if not v["valid"]:
            return catalog, str(v["error"])
        norm = v["normalized_operator"]
        oid = norm["operator_id"]
        if oid in BUILTIN_OPERATORS:
            return catalog, f"cannot_overwrite_builtin_operator:{oid}"
        if oid in catalog:
            return catalog, f"duplicate_custom_operator:{oid}"
        catalog[oid] = norm
    return catalog, None


def run_operator_registry(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Unified stateless operator registry actions: list|inspect|validate|register|compatibility|rank|lifecycle."""
    if not isinstance(spec, dict):
        raise ValueError("operator command spec must be a JSON object")
    op = opt_str(spec, "action", "list").lower()
    registry, err = build_operator_catalog(spec.get("custom_operators", []))
    if err:
        return {"valid": False, "error": err}

    if op == "list":
        fam_f = opt_str(spec, "family", "")
        items = [v for v in registry.values() if (not fam_f or v["family"] == fam_f)]
        return {
            "valid": True,
            "action": "list",
            "families": list(OPERATOR_FAMILIES),
            "count": len(items),
            "operators": [{"operator_id": i["operator_id"], "family": i["family"], "execution_mode": i["execution_mode"], "risk": i["risk_classification"], "cost": i["expected_cost"], "lifecycle_state": i["lifecycle_state"]} for i in items],
        }

    if op == "inspect":
        oid = req_str(spec, "operator_id")
        if oid not in registry:
            return {"valid": False, "error": f"unknown operator: {oid!r}"}
        return {"valid": True, "action": "inspect", "operator": registry[oid]}

    if op == "validate":
        cand = spec.get("operator")
        v = validate_operator_spec(cand)
        return v

    if op == "register":
        cand = spec.get("operator")
        v = validate_operator_spec(cand)
        if not v["valid"]:
            return v
        norm = v["normalized_operator"]
        oid = norm["operator_id"]
        if oid in BUILTIN_OPERATORS:
            return {"valid": False, "error": f"cannot_overwrite_builtin_operator:{oid}", "duplicates_existing": True}
        if oid in registry:
            return {"valid": False, "error": f"duplicate_operator:{oid}", "duplicates_existing": True}
        return {"valid": True, "action": "register", "operator": norm, "registered": True, "duplicates_existing": False}

    if op == "compatibility":
        seq = spec.get("sequence", [])
        if not isinstance(seq, list) or len(seq) < 2:
            return {"valid": False, "error": "sequence must be a list of >= 2 operator_ids"}
        missing_ops = [s for s in seq if not isinstance(s, str) or s not in registry]
        if missing_ops:
            return {"valid": False, "error": f"unknown_operators:{missing_ops}"}
        retired = [s for s in seq if registry[s]["lifecycle_state"] == "RETIRED"]
        if retired:
            return {"valid": False, "compatible": False, "error": f"retired_operator_blocked:{retired}"}
        init_raw = spec.get("initial_tokens", ["raw_objective"])
        if not isinstance(init_raw, list) or not all(isinstance(x, str) and x.strip() for x in init_raw):
            raise ValueError("initial_tokens must be a list of non-empty strings")
        available_tokens = set(init_raw)
        mismatches: List[str] = []
        for s in seq:
            node = registry[s]
            req_in = set(node["input_contract"])
            miss_in = sorted(req_in - available_tokens)
            if miss_in:
                mismatches.append(f"{s}_missing_inputs:{','.join(miss_in)}")
            available_tokens.update(node["output_contract"])
        ok = len(mismatches) == 0
        return {"valid": ok, "compatible": ok, "sequence": seq, "mismatches": mismatches, "produced_tokens": sorted(available_tokens)}

    if op == "rank":
        cat = opt_str(spec, "category", "general").lower()
        fam_f = opt_str(spec, "family", "")
        max_cost = finite_float(spec, "max_cost", 1.0)
        scored: List[Dict[str, Any]] = []
        for o in registry.values():
            if o["lifecycle_state"] == "RETIRED":
                continue
            if fam_f and o["family"] != fam_f:
                continue
            if o["expected_cost"] > max_cost:
                continue
            cats = [c.lower() for c in o["applicable_categories"]]
            match_score = 1.0 if cat in cats else (0.6 if "general" in cats else 0.2)
            dep_bonus = -0.15 if o["lifecycle_state"] == "DEPRECATED" else 0.0
            rank_score = round(match_score - 0.4 * o["expected_cost"] + dep_bonus, 4)
            scored.append({"operator_id": o["operator_id"], "family": o["family"], "score": rank_score, "expected_cost": o["expected_cost"], "lifecycle_state": o["lifecycle_state"]})
        scored.sort(key=lambda x: (-x["score"], x["operator_id"]))
        return {"valid": True, "action": "rank", "category": cat, "ranked": scored}

    if op == "lifecycle":
        oid = req_str(spec, "operator_id")
        target_state = req_str(spec, "to_state").upper()
        if oid not in registry:
            return {"valid": False, "error": f"unknown operator: {oid!r}"}
        if target_state not in OPERATOR_LIFECYCLE:
            return {"valid": False, "error": f"invalid lifecycle state: {target_state!r}"}
        cur = registry[oid]["lifecycle_state"]
        allowed = {"ACTIVE": {"DEPRECATED", "RETIRED"}, "DEPRECATED": {"ACTIVE", "RETIRED"}, "RETIRED": set()}
        if target_state not in allowed[cur]:
            return {"valid": False, "error": f"illegal_operator_transition:{cur}->{target_state}"}
        updated = dict(registry[oid])
        updated["lifecycle_state"] = target_state
        return {"valid": True, "action": "lifecycle", "operator_id": oid, "previous_state": cur, "lifecycle_state": target_state, "usable_for_synthesis": target_state != "RETIRED"}

    return {"valid": False, "error": f"unsupported operator action: {op!r}"}
