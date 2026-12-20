"""Lazy V11-V17 package specification & lifecycle router kernel wrappers + Omega bridge."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (
    has_secret_text as _has_secret_text,
    is_sensitive_workspace_cwd,
    loads_strict_json as _loads_strict,
)

from kernel.common_ops import (
    _emit,
    _pkg_fn,
)

def _run_pkg_spec(pkg_name: str, fn_name: str, raw_spec: str, label: str, **kwargs: Any) -> int:
    try:
        spec = _loads_strict(raw_spec, label)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        res = _pkg_fn(pkg_name, fn_name)(spec, **kwargs)
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def cmd_hierarchy(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "run_hierarchy", args.spec, "hierarchy spec JSON")


def cmd_sit_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_situation_graph", args.spec, "situation graph JSON", operation=args.operation, target_id=args.target_id)


def cmd_goal_manage(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "decompose_goals", args.spec, "goal decomposition JSON")


def cmd_plan_horizon(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_horizon_plan", args.spec, "horizon plan JSON")


def cmd_scenario_eval(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_scenario_whatif", args.spec, "scenario what-if JSON")


def cmd_autonomy_check(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_autonomy_envelope", args.spec, "autonomy envelope JSON")


def cmd_cycle_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v11", "route_v11_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.recovery_needed)
    return _emit(res, 0)


def cmd_operator(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_operator_registry", args.spec, "operator JSON")


def cmd_cap_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "evaluate_capability_graph", args.spec, "capability graph JSON")


def cmd_synthesize_program(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "synthesize_cognitive_program", args.spec, "program synthesis JSON")


def cmd_synth_strategy(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_strategy_synthesis", args.spec, "strategy synthesis JSON")


def cmd_repr_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_representation_engine", args.spec, "representation engine JSON")


def cmd_abstract(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_abstraction_engine", args.spec, "abstraction JSON")


def cmd_verify_fabric(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_verification_fabric", args.spec, "verification fabric JSON")


def cmd_self_improve(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "evaluate_self_improvement_gate", args.spec, "self-improvement gate JSON")


def cmd_v12_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v12", "route_v12_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.recovery_needed)
    return _emit(res, 0)


def cmd_org_design(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_organization_engine", args.spec, "org-design JSON")


def cmd_prog_portfolio(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_program_portfolio", args.spec, "prog-portfolio JSON")


def cmd_strat_portfolio(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_strategic_portfolio", args.spec, "strat-portfolio JSON")


def cmd_collective(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_collective_coordination", args.spec, "collective JSON")


def cmd_cog_debt(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_cognitive_debt", args.spec, "cog-debt JSON")


def cmd_meta_org_govern(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_meta_org_governor", args.spec, "meta-org-govern JSON")


def cmd_v13_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v13", "route_v13_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.restructure_needed)
    return _emit(res, 0)


def cmd_temporal_world(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_temporal_world_state", args.spec, "temporal-world JSON")


def cmd_predict_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "run_prediction_engine", args.spec, "predict-engine JSON")


def cmd_causal_dynamics(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_causal_dynamics", args.spec, "causal-dynamics JSON")


def cmd_closed_loop(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_closed_loop", args.spec, "closed-loop JSON")


def cmd_resilience_plan(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_resilience_plan", args.spec, "resilience-plan JSON")


def cmd_v14_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v14", "route_v14_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.adaptation_needed)
    return _emit(res, 0)


def cmd_knowledge_substrate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_knowledge_record", args.spec, "knowledge-substrate JSON")


def cmd_knowledge_compile(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "compile_epistemic_knowledge", args.spec, "knowledge-compile JSON")


def cmd_gap_discover(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "discover_knowledge_gaps", args.spec, "gap-discover JSON")


def cmd_hypothesis_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_scientific_hypothesis", args.spec, "hypothesis-engine JSON")


def cmd_formal_discover(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_formal_discovery", args.spec, "formal-discover JSON")


def cmd_experiment_orchestrate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "orchestrate_experiment", args.spec, "experiment-orchestrate JSON")


def cmd_cross_synthesis(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_cross_domain_synthesis", args.spec, "cross-synthesis JSON")


def cmd_v15_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v15", "route_v15_lifecycle")(args.complexity, args.risk, args.research_required, not args.irreversible, args.reproduction_and_synthesis)
    return _emit(res, 0)


def cmd_decision_compile(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "compile_decision_requirements", args.spec, "decision-compile JSON")


def cmd_decision_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_graph", args.spec, "decision-graph JSON")


def cmd_multi_objective(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_multi_objective_decision", args.spec, "multi-objective JSON")


def cmd_decision_econ(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_economics", args.spec, "decision-econ JSON")


def cmd_commitment_gate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_commitment_gate", args.spec, "commitment-gate JSON")


def cmd_decision_route_caps(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "route_decision_capabilities", args.spec, "decision-route-caps JSON")


def cmd_decision_monitor(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_monitoring", args.spec, "decision-monitor JSON")


def cmd_decision_quality(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_quality", args.spec, "decision-quality JSON")


def cmd_formal_spec(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_formal_specification", args.spec, "formal-spec JSON")


def cmd_program_manifest(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_program_manifest", args.spec, "program-manifest JSON")


def cmd_assurance_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_assurance_graph", args.spec, "assurance-graph JSON")


def cmd_delegation_assure(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_delegation_assurance", args.spec, "delegation-assure JSON")


def cmd_invariant_monitor(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_runtime_invariants", args.spec, "invariant-monitor JSON")


def cmd_assurance_case_v17(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_assurance_case", args.spec, "assurance-case JSON")


def cmd_v17_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v17", "route_v17_lifecycle")(args.complexity, args.risk, args.irreversible, args.delegation_required)
    return _emit(res, 0)


def cmd_v16_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v16", "route_v16_lifecycle")(args.complexity, args.risk, args.irreversible, args.multi_objective, args.monitoring_required)
    return _emit(res, 0)





def cmd_omega_route(ns: argparse.Namespace) -> int:
    """Bridge V1-V18 kernel to unified V20-V40 Omega pipeline lazily."""
    try:
        from omega.v40_os import V40ApexOmniOS

        raw_cwd = Path(ns.cwd)
        if raw_cwd.is_symlink() or is_sensitive_workspace_cwd(raw_cwd):
            return _emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden", "is_authorization_grant": False}, 1)
        cwd_path = raw_cwd.resolve()
        if not cwd_path.is_dir():
            return _emit({"valid": False, "error": f"cwd_not_directory:{cwd_path}", "is_authorization_grant": False}, 1)
        sys_v40 = V40ApexOmniOS(candidate_root=cwd_path)
        if ns.inspect_layer:
            layer_obj = sys_v40.get_layer(ns.inspect_layer)
            return _emit(
                {
                    "valid": True,
                    "layer": ns.inspect_layer,
                    "class_name": type(layer_obj).__name__,
                    "is_authorization_grant": False,
                }
            )
        res = sys_v40.orchestrate_v40(
            task_id=ns.task_id,
            objective=ns.objective,
            complexity=ns.complexity,
            risk=ns.risk,
            uncertainty=ns.uncertainty,
            authorized=bool(ns.authorized),
        )
        res["valid"] = bool(res.get("accepted"))
        res["is_authorization_grant"] = False
        return _emit(res, 0 if res.get("accepted") else 1)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, ImportError) as exc:
        return _emit({"valid": False, "error": f"omega_route_error:{type(exc).__name__}:{exc}", "is_authorization_grant": False}, 1)
