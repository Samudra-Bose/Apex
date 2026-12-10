"""V12 Phase 5: Multi-Representation Problem Solving & Counterexample Refinement Engine."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from v11._common import opt_str, req_str, strict_bool

REPRESENTATION_FORMS = (
    "nl_spec",
    "constraint_model",
    "graph",
    "dependency_dag",
    "math_formulation",
    "state_transition",
    "causal_graph",
    "decision_tree",
    "search_space",
    "temporal_sequence",
    "resource_allocation",
)

TRANSFORM_CATALOG: Dict[tuple[str, str], Dict[str, Any]] = {
    ("nl_spec", "constraint_model"): {
        "method": "formal_constraint_extraction",
        "lossy": True,
        "lost": ["informal_prose_nuance"],
        "added": ["formalized_discrete_bounds"],
        "preserves_constraints": True,
        "validation": "bidirectional_requirement_traceability_check",
    },
    ("nl_spec", "dependency_dag"): {
        "method": "entity_and_precedence_projection",
        "lossy": True,
        "lost": ["narrative_examples", "non_structural_context"],
        "added": ["strict_acyclic_ordering_assumption"],
        "preserves_constraints": True,
        "validation": "dag_acyclicity_and_coverage_check",
    },
    ("dependency_dag", "resource_allocation"): {
        "method": "critical_path_to_budget_projection",
        "lossy": True,
        "lost": ["fine_grained_edge_semantics"],
        "added": ["additive_cost_linearity"],
        "preserves_constraints": True,
        "validation": "budget_conservation_check",
    },
    ("constraint_model", "search_space"): {
        "method": "csp_domain_branch_expansion",
        "lossy": False,
        "lost": [],
        "added": ["bounded_search_horizon"],
        "preserves_constraints": True,
        "validation": "invariant_preservation_over_expanded_states",
    },
    ("graph", "dependency_dag"): {
        "method": "scc_condensation_and_topological_projection",
        "lossy": True,
        "lost": ["intra_cycle_backedge_timing"],
        "added": ["acyclic_component_ordering"],
        "preserves_constraints": False,
        "validation": "cycle_disclosure_and_constraint_recheck",
    },
    ("causal_graph", "decision_tree"): {
        "method": "intervention_value_projection",
        "lossy": True,
        "lost": ["unobserved_confounder_latents"],
        "added": ["conditional_independence_assumption"],
        "preserves_constraints": True,
        "validation": "confounder_sensitivity_audit",
    },
    ("state_transition", "temporal_sequence"): {
        "method": "trace_unrolling",
        "lossy": True,
        "lost": ["unvisited_alternative_branches"],
        "added": ["finite_step_trace_assumption"],
        "preserves_constraints": True,
        "validation": "step_precondition_and_ordering_check",
    },
}


def run_representation_engine(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Select problem representations, perform loss-disclosing transforms, and execute CEGAR refinement."""
    if not isinstance(spec, dict):
        raise ValueError("representation spec must be a JSON object")
    action = opt_str(spec, "action", "select").lower()
    pid = opt_str(spec, "problem_id", "prob_default")

    if action == "select":
        hints = spec.get("features", [])
        if not isinstance(hints, list) or not all(isinstance(h, str) for h in hints):
            raise ValueError("features must be a list of strings")
        hset = {h.strip().lower() for h in hints}
        ranked: List[str] = []
        if "dependencies" in hset or "workflow" in hset:
            ranked.append("dependency_dag")
        if "scheduling" in hset or "resource" in hset or "budget" in hset:
            ranked.append("resource_allocation")
        if "optimization" in hset or "constraints" in hset:
            ranked.append("constraint_model")
            ranked.append("math_formulation")
        if "causal" in hset or "root_cause" in hset:
            ranked.append("causal_graph")
        if "uncertain_decisions" in hset or "expected_utility" in hset:
            ranked.append("decision_tree")
        if "debugging" in hset or "state" in hset:
            ranked.append("state_transition")
            ranked.append("dependency_dag")
        if "temporal" in hset or "ordering" in hset:
            ranked.append("temporal_sequence")
        if "search" in hset:
            ranked.append("search_space")
        if not ranked:
            ranked = ["constraint_model", "graph"]
        dedup = list(dict.fromkeys(ranked))
        return {
            "valid": True,
            "problem_id": pid,
            "supported_representations": list(REPRESENTATION_FORMS),
            "selected_representation": dedup[0],
            "alternative_representations": dedup[1:],
            "lost_information": [],
            "added_assumptions": [],
            "constraints_preserved": True,
            "never_conceals_loss": True,
        }

    if action == "transform":
        src = req_str(spec, "source_representation")
        dst = req_str(spec, "destination_representation")
        if src not in REPRESENTATION_FORMS or dst not in REPRESENTATION_FORMS:
            return {"valid": False, "error": f"unsupported_representation:{src}->{dst}"}
        preserve_exact = strict_bool(spec, "preserve_exact_constraints", True)
        if src == dst:
            return {
                "valid": True, "problem_id": pid,
                "source_representation": src, "destination_representation": dst,
                "selected_representation": dst, "transformation_method": "identity",
                "lost_information": [], "added_assumptions": [],
                "constraints_preserved": True, "validation_method": "reflexive_identity",
                "never_conceals_loss": True,
            }
        entry = TRANSFORM_CATALOG.get((src, dst))
        if entry is None:
            return {
                "valid": False,
                "problem_id": pid,
                "source_representation": src,
                "destination_representation": dst,
                "selected_representation": dst,
                "lost_information": ["unverified_semantic_mapping"],
                "added_assumptions": ["unvalidated_structural_equivalence"],
                "constraints_preserved": False,
                "never_conceals_loss": True,
                "error": f"unvalidated_or_unsafe_representation_transform:{src}->{dst}",
            }
        if preserve_exact and not entry["preserves_constraints"]:
            return {
                "valid": False,
                "problem_id": pid,
                "source_representation": src,
                "destination_representation": dst,
                "selected_representation": dst,
                "transformation_method": entry["method"],
                "lost_information": entry["lost"],
                "added_assumptions": entry["added"],
                "constraints_preserved": False,
                "never_conceals_loss": True,
                "error": "semantic_constraint_preservation_violated_on_lossy_transform",
            }
        return {
            "valid": True,
            "problem_id": pid,
            "source_representation": src,
            "destination_representation": dst,
            "selected_representation": dst,
            "transformation_method": entry["method"],
            "lost_information": list(entry["lost"]),
            "added_assumptions": list(entry["added"]),
            "constraints_preserved": entry["preserves_constraints"],
            "validation_method": entry["validation"],
            "never_conceals_loss": True,
        }

    if action == "refine_cegar":
        cur_repr = req_str(spec, "current_representation")
        if cur_repr not in REPRESENTATION_FORMS:
            return {"valid": False, "error": f"invalid representation {cur_repr!r}"}
        ce = req_str(spec, "counterexample")
        missing_con = req_str(spec, "missing_constraint")
        existing_cons = spec.get("existing_constraints", [])
        if not isinstance(existing_cons, list):
            raise ValueError("existing_constraints must be a list")
        if missing_con in existing_cons and not strict_bool(spec, "abstraction_refined", False):
            return {
                "valid": False,
                "problem_id": pid,
                "error": "counterexample_refine_did_not_modify_abstraction_or_constraints",
                "selected_representation": cur_repr,
                "lost_information": [],
                "added_assumptions": [],
                "constraints_preserved": False,
            }
        refined_cons = list(dict.fromkeys([*existing_cons, missing_con]))
        ce_sig = hashlib.sha256(f"{cur_repr}|{ce}|{missing_con}".encode("utf-8")).hexdigest()[:12]
        return {
            "valid": True,
            "problem_id": pid,
            "selected_representation": cur_repr,
            "counterexample_refinement": {
                "counterexample_id": ce_sig,
                "counterexample": ce,
                "added_constraint": missing_con,
                "refined_constraints": refined_cons,
                "rebuild_required": True,
                "abstraction_error_repaired": True,
            },
            "lost_information": spec.get("known_losses", []),
            "added_assumptions": [],
            "constraints_preserved": True,
            "never_conceals_loss": True,
        }

    return {"valid": False, "error": f"unsupported representation action: {action!r}"}
