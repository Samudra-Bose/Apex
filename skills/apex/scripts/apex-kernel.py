#!/usr/bin/env python3
"""APEX SINGULARITY Pure Read-Only Policy & Validation Kernel (stdlib only).

Thin CLI entrypoint & two-phase lazy dispatcher backed by zero-cycle `kernel/*` submodules (P-14, P-19).
"""

from __future__ import annotations

import importlib
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict

_KERN_DIR = os.path.dirname(os.path.abspath(__file__))
if _KERN_DIR not in sys.path:
    sys.path.insert(0, _KERN_DIR)

from cli_lazy import cli_entry, parse_lazy_cli, peek_command_tokens  # noqa: E402
from kernel.cli_fast import FAST_KERNEL_CMDS  # noqa: E402

_COMMON_OP_EXPORTS = (
    "AUTH_TRANSITIONS",
    "CANONICAL_CONTRACTS",
    "CAPABILITY_STATES",
    "CAUSAL_LEVELS",
    "COG_STATES",
    "CONTROL_MODES",
    "PIPELINE_STAGES",
    "PROBLEM_CLASSES",
    "RISK_ORDER",
    "SCHEMA_VERSION",
    "SENSITIVITY_LEVELS",
    "STRATEGIC_HORIZONS",
    "TASK_TRANSITIONS",
    "V10_EXTENDED_STATE_MAP",
    "_V11_KEYS",
    "_V12_KEYS",
    "_V13_KEYS",
    "_V14_KEYS",
    "_V15_KEYS",
    "_V16_KEYS",
    "_V17_KEYS",
    "set_emit_mode",
)

_EXPORT_MODULES: Dict[str, str] = {
    "_DESIGN_SUPPRESS_ON_BUGFIX_AUDIT": "routing_ops",
    "_RECURSIVE_ORCHESTRATORS": "routing_ops",
    "_SKILL_AFFINITY_MAP": "routing_ops",
    "_SKILL_OVERLAPS": "routing_ops",
    "_SKILL_WAVE1": "routing_ops",
    "_SKILL_WAVE3": "routing_ops",
    "_build_reasoning_trace": "reasoning_ops",
    "_detect_skill_intent": "routing_ops",
    "_nodes_conflict": "core_ops",
    "_paths_overlap": "core_ops",
    "_query_skill_outcomes": "routing_ops",
    "_run_pkg_spec": "version_ops",
    "_scan_skills_dir": "routing_ops",
    "_sense_project_stack": "routing_ops",
    "cmd_abstract": "version_ops",
    "cmd_active_discover": "routing_ops",
    "cmd_agent": "reasoning_ops",
    "cmd_arbitrate": "core_ops",
    "cmd_assurance": "core_ops",
    "cmd_assurance_case_v17": "version_ops",
    "cmd_assurance_graph": "version_ops",
    "cmd_attention": "core_ops",
    "cmd_auth_fsm": "fast_ops",
    "cmd_autonomy_check": "version_ops",
    "cmd_cap_graph": "version_ops",
    "cmd_capability": "core_ops",
    "cmd_causal": "core_ops",
    "cmd_causal_dynamics": "version_ops",
    "cmd_closed_loop": "version_ops",
    "cmd_cog_debt": "version_ops",
    "cmd_cog_fsm": "reasoning_ops",
    "cmd_cognition": "core_ops",
    "cmd_collective": "version_ops",
    "cmd_commitment_gate": "version_ops",
    "cmd_compile_objective": "routing_ops",
    "cmd_context_pack": "reasoning_ops",
    "cmd_contingent_strategy": "routing_ops",
    "cmd_contract": "fast_ops",
    "cmd_cpg": "core_ops",
    "cmd_crm": "reasoning_ops",
    "cmd_cross_synthesis": "version_ops",
    "cmd_cycle_route": "version_ops",
    "cmd_dag": "core_ops",
    "cmd_decision_compile": "version_ops",
    "cmd_decision_econ": "version_ops",
    "cmd_decision_graph": "version_ops",
    "cmd_decision_monitor": "version_ops",
    "cmd_decision_quality": "version_ops",
    "cmd_decision_route_caps": "version_ops",
    "cmd_delegation_assure": "version_ops",
    "cmd_discover_solutions": "reasoning_ops",
    "cmd_distribution_shift": "routing_ops",
    "cmd_eval_reasoning": "reasoning_ops",
    "cmd_exec_decide": "reasoning_ops",
    "cmd_exec_state": "reasoning_ops",
    "cmd_executive": "core_ops",
    "cmd_experiment_orchestrate": "version_ops",
    "cmd_formal_discover": "version_ops",
    "cmd_formal_spec": "version_ops",
    "cmd_fsm": "fast_ops",
    "cmd_gap_discover": "version_ops",
    "cmd_gateway": "reasoning_ops",
    "cmd_goal_manage": "version_ops",
    "cmd_hierarchy": "version_ops",
    "cmd_htn": "reasoning_ops",
    "cmd_hypothesis_engine": "version_ops",
    "cmd_invariant_monitor": "version_ops",
    "cmd_knowledge_compile": "version_ops",
    "cmd_knowledge_substrate": "version_ops",
    "cmd_meta_org_govern": "version_ops",
    "cmd_meta_route": "core_ops",
    "cmd_mpc_step": "core_ops",
    "cmd_multi_objective": "version_ops",
    "cmd_omega_route": "version_ops",
    "cmd_operator": "version_ops",
    "cmd_opportunity": "reasoning_ops",
    "cmd_org_design": "version_ops",
    "cmd_pipeline": "reasoning_ops",
    "cmd_plan_horizon": "version_ops",
    "cmd_policy_matrix": "fast_ops",
    "cmd_predict_engine": "version_ops",
    "cmd_problem_model": "reasoning_ops",
    "cmd_prog_portfolio": "version_ops",
    "cmd_program_manifest": "version_ops",
    "cmd_promote": "core_ops",
    "cmd_reason": "reasoning_ops",
    "cmd_refine": "reasoning_ops",
    "cmd_replan_check": "routing_ops",
    "cmd_repr_engine": "version_ops",
    "cmd_resilience_plan": "version_ops",
    "cmd_runtime_monitor": "routing_ops",
    "cmd_scenario_eval": "version_ops",
    "cmd_schema_check": "core_ops",
    "cmd_select_algorithm": "routing_ops",
    "cmd_self_improve": "version_ops",
    "cmd_simulate": "core_ops",
    "cmd_sit_graph": "version_ops",
    "cmd_skill_audit": "routing_ops",
    "cmd_skill_route": "routing_ops",
    "cmd_strat_portfolio": "version_ops",
    "cmd_strategy": "core_ops",
    "cmd_synth_strategy": "version_ops",
    "cmd_synthesize_program": "version_ops",
    "cmd_temporal_world": "version_ops",
    "cmd_tournament": "core_ops",
    "cmd_tx": "core_ops",
    "cmd_v12_route": "version_ops",
    "cmd_v13_route": "version_ops",
    "cmd_v14_route": "version_ops",
    "cmd_v15_route": "version_ops",
    "cmd_v16_route": "version_ops",
    "cmd_v17_route": "version_ops",
    "cmd_verify_fabric": "version_ops",
    "cmd_voi": "core_ops",
    "cmd_world_snapshot": "core_ops",
    "route_skills": "routing_ops",
}



def __getattr__(name: str) -> Any:
    if name in _COMMON_OP_EXPORTS:
        return getattr(importlib.import_module("kernel.common_ops"), name)
    mod_name = _EXPORT_MODULES.get(name)
    if mod_name is not None:
        return getattr(importlib.import_module(f"kernel.{mod_name}"), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def main() -> int:
    raw_argv = sys.argv[1:]
    cmd_tok, _sub_tok, top_help = peek_command_tokens(raw_argv, value_flags=frozenset({"--format"}))
    if not top_help and cmd_tok in FAST_KERNEL_CMDS:
        from kernel.cli_fast import build_fast_kernel_specs

        command_specs = build_fast_kernel_specs()
    else:
        from kernel.cli_specs import build_kernel_command_specs

        command_specs = build_kernel_command_specs()

    args = parse_lazy_cli(
        prog="apex-kernel.py",
        description="APEX SINGULARITY Read-Only Policy & Validation Kernel",
        command_specs=command_specs,
        value_flags=frozenset({"--format"}),
        include_format=True,
        argv=raw_argv,
    )
    compact_flag = bool(getattr(args, "compact", False))
    fmt_flag = str(getattr(args, "format", "json"))
    if compact_flag or fmt_flag != "json":
        if not top_help and cmd_tok in FAST_KERNEL_CMDS:
            importlib.import_module("kernel.fast_ops").set_fast_emit_mode(compact_flag, fmt_flag)
        else:
            importlib.import_module("kernel.common_ops").set_emit_mode(compact_flag, fmt_flag)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version="7.0"))
