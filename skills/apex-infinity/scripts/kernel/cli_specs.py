"""Lazy CLI subparser builders for all 112 apex-kernel.py subcommands."""

from __future__ import annotations

import importlib

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

from cli_lazy import add_nested_subparsers, bind_required_spec
from kernel.cli_fast import build_fast_kernel_specs


def _lazy(mod_name: str, fn_name: str) -> Any:
    """Return a zero-overhead lazy command handler wrapper for `kernel.<mod_name>`."""

    def _dispatch(args: Any) -> int:
        mod = importlib.import_module(f"kernel.{mod_name}")
        return int(getattr(mod, fn_name)(args))

    return _dispatch


def _common_consts() -> Any:
    return importlib.import_module("cli_backends.consts")


def build_kernel_command_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    """Construct lazy subparser builders mapping each kernel CLI command to its minimal builder."""

    def _b_dag(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--spec", required=True, help="JSON list of nodes or @path/to/dag.json")
        sp.add_argument("--dir", default="", help="Optional workspace root for symlink-aware path checks")
        sp.add_argument("--completed", default="", help="Comma-separated completed node IDs")
        sp.add_argument("--failed", default="", help="Comma-separated failed node IDs for failure propagation")
        sp.add_argument("--max-parallel", type=int, default=0, help="Optional max concurrent nodes per wave (0=unlimited)")
        sp.add_argument("--resource-budget", type=float, default=0.0, help="Optional per-wave resource budget (0=unlimited)")
        sp.add_argument("--conditions", default="", help="Optional JSON object of conditional branch flags")
        sp.set_defaults(func=_lazy("core_ops", "cmd_dag"))

    def _b_world_snapshot(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--dir", default=".")
        sp.add_argument("--baseline", default="", help="Prior world-snapshot JSON for freshness/diff check")
        sp.set_defaults(func=_lazy("core_ops", "cmd_world_snapshot"))

    def _b_cognition(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--complexity", default="FOCUSED")
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--high-stakes", action="store_true")
        sp.add_argument("--external-research", action="store_true")
        sp.add_argument("--parallel-independent", action="store_true")
        sp.add_argument("--uncertainty-high", action="store_true")
        sp.add_argument("--strict-verify", action="store_true")
        sp.add_argument("--claims", default="", help="Optional JSON array of {id,status,provenance}")
        sp.set_defaults(func=_lazy("core_ops", "cmd_cognition"))

    def _b_strategy(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--options", required=True, help="JSON array of candidate strategies")
        sp.add_argument("--horizon", default="short_term", choices=list(c.STRATEGIC_HORIZONS))
        sp.add_argument("--premortem", default="")
        sp.set_defaults(func=_lazy("core_ops", "cmd_strategy"))

    def _b_meta_route(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--reversible", action="store_true", default=False)
        sp.add_argument("--uncertainty-high", action="store_true")
        sp.add_argument("--unexpected-failure", action="store_true")
        sp.add_argument("--multi-subsystem", action="store_true")
        sp.add_argument("--analytical", action="store_true")
        sp.add_argument("--predictive", action="store_true")
        sp.add_argument("--reflective", action="store_true")
        sp.add_argument("--strategic", action="store_true")
        sp.set_defaults(func=_lazy("core_ops", "cmd_meta_route"))

    def _b_cpg(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--mode", default="ANALYTICAL", choices=list(c.CONTROL_MODES))
        sp.set_defaults(func=_lazy("core_ops", "cmd_cpg"))

    def _b_mpc_step(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--action", required=True)
        sp.add_argument("--scope", required=True)
        sp.add_argument("--timeout-s", type=int, default=30)
        sp.add_argument("--postcondition", required=True)
        sp.add_argument("--compensation", required=True)
        sp.add_argument("--preconditions-met", action="store_true")
        sp.add_argument("--authorized", action="store_true")
        sp.set_defaults(func=_lazy("core_ops", "cmd_mpc_step"))

    def _b_attention(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--items", required=True, help="JSON array of context objects")
        sp.set_defaults(func=_lazy("core_ops", "cmd_attention"))

    def _b_causal(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--cause", required=True)
        sp.add_argument("--effect", required=True)
        sp.add_argument("--level", required=True, choices=list(c.CAUSAL_LEVELS))
        sp.add_argument("--confounders", default="", help="Optional JSON list of {name,controlled}")
        sp.add_argument("--counterfactual", default="")
        sp.add_argument("--mechanism", default="")
        sp.add_argument("--alternatives", default="")
        sp.set_defaults(func=_lazy("core_ops", "cmd_causal"))

    def _b_voi(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--unknown", required=True)
        sp.add_argument("--expected-value", type=float, default=1.0)
        sp.add_argument("--info-cost", type=float, default=0.5)
        sp.add_argument("--importance", type=float, default=1.0)
        sp.add_argument("--uncertainty-reduction", type=float, default=1.0)
        sp.add_argument("--can-change-decision", action="store_true")
        sp.add_argument("--criteria-supported", action="store_true")
        sp.add_argument("--hard-blocker-needs-auth", action="store_true")
        sp.add_argument("--external-tools-unavailable", action="store_true")
        sp.add_argument("--mandatory-external-verify", action="store_true")
        sp.set_defaults(func=_lazy("core_ops", "cmd_voi"))

    def _b_tx(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("action", choices=["precheck", "validate"])
        sp.add_argument("--dir", default=".")
        sp.add_argument("--baseline-digests", default="")
        sp.add_argument("--agent-files", nargs="*", default=[])
        sp.set_defaults(func=_lazy("core_ops", "cmd_tx"))

    def _b_assurance(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--dir", default=".")
        sp.add_argument("--claim", "--objective", dest="claim", required=True)
        sp.add_argument("--scope", default="local", choices=["static", "unit", "integration", "browser", "local", "mocked", "staging", "production"])
        sp.add_argument("--tests", required=True)
        sp.add_argument("--result", required=True)
        sp.add_argument("--warrant", default="Observed checks directly validate the claim")
        sp.add_argument("--limitation", default="None recorded")
        sp.set_defaults(func=_lazy("core_ops", "cmd_assurance"))

    def _b_promote(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--candidate", required=True)
        sp.add_argument("--scope", default="universal", choices=["universal", "project", "session"])
        sp.set_defaults(func=_lazy("core_ops", "cmd_promote"))

    def _b_executive(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--initiatives", required=True, help="JSON array of portfolio initiatives")
        sp.add_argument("--verify-reserve", type=float, default=0.30, help="Fraction of budget reserved for verification (0.20-0.50)")
        sp.set_defaults(func=_lazy("core_ops", "cmd_executive"))

    def _b_schema_check(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--contract", default="")
        sp.add_argument("--payload", default="{}")
        sp.add_argument("--list", action="store_true")
        sp.set_defaults(func=_lazy("core_ops", "cmd_schema_check"))

    def _b_simulate(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--spec", required=True, help="JSON simulation specification")
        sp.add_argument("--trials", type=int, default=200)
        sp.add_argument("--seed", type=int, default=42)
        sp.set_defaults(func=_lazy("core_ops", "cmd_simulate"))

    def _b_context_pack(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--items", required=True, help="JSON array of context candidate items")
        sp.add_argument("--budget-bytes", type=int, default=0, help="Explicit byte cap (0 = tier default)")
        sp.add_argument("--task-tier", default="Focused", choices=["Direct", "Focused", "Deep", "Intensive"])
        sp.add_argument("--max-context-tier", default="", choices=["", "TIER_0", "TIER_1", "TIER_2", "TIER_3"], help="ACISO 4-tier context cap (TIER_0..TIER_3)")
        sp.add_argument("--max-sensitivity", default="internal", choices=list(c.SENSITIVITY_LEVELS))
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_context_pack"))

    def _b_gateway(sp: Any, sub_hint: Optional[str]) -> None:
        def _gw_tr(p: Any) -> None:
            c = _common_consts()
            p.add_argument("--from", dest="current", required=True, choices=list(c.CAPABILITY_STATES))
            p.add_argument("--to", dest="next", required=True, choices=list(c.CAPABILITY_STATES))
            p.add_argument("--probe-ok", action="store_true")
            p.set_defaults(func=_lazy("reasoning_ops", "cmd_gateway"))

        def _gw_sel(p: Any) -> None:
            c = _common_consts()
            p.add_argument("--required-cap", required=True)
            p.add_argument("--task-risk", default="R1", choices=list(c.RISK_ORDER.keys()))
            p.add_argument("--max-sensitivity", default="internal", choices=list(c.SENSITIVITY_LEVELS))
            p.add_argument("--allow-degraded", action="store_true")
            p.add_argument("--tools", required=True)
            p.set_defaults(func=_lazy("reasoning_ops", "cmd_gateway"))

        add_nested_subparsers(
            sp,
            dest="gw_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "transition": ("Validate capability lifecycle transition", _gw_tr),
                "select": ("Select governed tool without weaker silent fallback", _gw_sel),
            },
        )

    def _b_htn(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--goal", required=True)
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--spec", required=True)
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_htn"))

    def _b_agent(sp: Any, sub_hint: Optional[str]) -> None:
        handler = _lazy("reasoning_ops", "cmd_agent")
        ag_spec_cfg = bind_required_spec(handler)

        def _ag_sel(p: Any) -> None:
            c = _common_consts()
            p.add_argument("--domain", required=True)
            p.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
            p.add_argument("--exclude-correlated", default="")
            p.add_argument("--agents", required=True)
            p.set_defaults(func=handler)

        def _ag_comp(p: Any) -> None:
            c = _common_consts()
            p.add_argument("--required-capabilities", required=True)
            p.add_argument("--agents", required=True)
            p.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
            p.add_argument("--independent-tasks", action="store_true")
            p.add_argument("--parallel-benefit", type=float, default=1.0)
            p.add_argument("--coord-cost-per-agent", type=float, default=0.4)
            p.set_defaults(func=handler)

        def _ag_rd(p: Any) -> None:
            p.add_argument("--positions", required=True)
            p.set_defaults(func=handler)

        def _ag_cap(p: Any) -> None:
            p.add_argument("--required-capabilities", required=True)
            p.set_defaults(func=handler)

        add_nested_subparsers(
            sp,
            dest="ag_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "contract": ("Validate delegated AgentContract", ag_spec_cfg),
                "select": ("Select verified, non-correlated agent", _ag_sel),
                "compose": ("Dynamic capability team composer (overhead vs benefit)", _ag_comp),
                "resolve-disagreement": ("Evidence-based agent disagreement resolution (no naive vote)", _ag_rd),
                "argue": ("Validate V10 ArgumentRecord (evidence, assumptions, counterarguments)", ag_spec_cfg),
                "message": ("Validate V11 typed inter-agent communication & provenance", ag_spec_cfg),
                "capabilities": ("Map V11 conceptual capability roles onto skill-local agents", _ag_cap),
            },
        )

    def _b_reason(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        for flag in (
            "--semantic", "--deductive", "--inductive", "--abductive", "--bayesian",
            "--logical-constraint", "--counterfactual", "--systems", "--uncertainty-high",
            "--causal-claim", "--relational", "--adversarial", "--quantitative",
            "--scientific", "--strategic", "--empirical",
        ):
            sp.add_argument(flag, action="store_true")
        sp.add_argument("--temporal-events", default="")
        sp.add_argument("--analogy-spec", default="")
        sp.add_argument("--objective", default="")
        sp.add_argument("--constraints", default="")
        sp.add_argument("--evidence-refs", default="")
        sp.add_argument("--error-consequences", default="", choices=["", "low", "medium", "high"])
        sp.add_argument("--required-precision", default="", choices=["", "low", "medium", "high"])
        sp.add_argument("--irreversible", action="store_true")
        sp.add_argument("--expected-info-gain", type=float, default=-1.0)
        sp.add_argument("--evidence-limited", action="store_true")
        sp.add_argument("--protocol", action="store_true")
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_reason"))

    def _b_cog_fsm(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--from-state", default="", choices=["", *list(c.COG_STATES)])
        sp.add_argument("--to-state", default="", choices=["", *list(c.COG_STATES)])
        sp.add_argument("--task-id", default="task-default")
        sp.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--governance-approved", action="store_true")
        sp.add_argument("--verify-passed", action="store_true")
        sp.add_argument("--retry-count", type=int, default=0)
        sp.add_argument("--max-retries", type=int, default=2)
        sp.add_argument("--timeout-s", type=int, default=300)
        sp.add_argument("--v10-from", default="", choices=["", *list(c.V10_EXTENDED_STATE_MAP.keys())])
        sp.add_argument("--v10-to", default="", choices=["", *list(c.V10_EXTENDED_STATE_MAP.keys())])
        for ver, key_tuple in (
            ("v11", c._V11_KEYS), ("v12", c._V12_KEYS), ("v13", c._V13_KEYS), ("v14", c._V14_KEYS),
            ("v15", c._V15_KEYS), ("v16", c._V16_KEYS), ("v17", c._V17_KEYS),
        ):
            sp.add_argument(f"--{ver}-from", default="", choices=["", *key_tuple])
            sp.add_argument(f"--{ver}-to", default="", choices=["", *key_tuple])
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_cog_fsm"))

    def _b_pipeline(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--task-id", default="task-default")
        sp.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--action-type", default="edit", choices=["read_only", "edit", "deploy", "irrev"])
        sp.add_argument("--current-stage", default="INPUT", choices=list(c.PIPELINE_STAGES))
        sp.add_argument("--uncertainty-high", action="store_true")
        sp.add_argument("--multi-subsystem", action="store_true")
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_pipeline"))

    def _b_crm(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--complexity", default="FOCUSED", choices=["DIRECT", "FOCUSED", "DEEP", "INTENSIVE"])
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--uncertainty-high", action="store_true")
        sp.add_argument("--missing-evidence", action="store_true")
        sp.add_argument("--multi-subsystem", action="store_true")
        sp.add_argument("--independent-workstreams", action="store_true")
        sp.add_argument("--irreversible", action="store_true")
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_crm"))

    def _b_exec_decide(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--decision", required=True)
        sp.add_argument("--expected-outcome", required=True)
        sp.add_argument("--selection-reason", required=True)
        sp.add_argument("--alternatives", default="[]")
        sp.add_argument("--relevant-evidence", default="[]")
        sp.add_argument("--constraints", default="[]")
        sp.add_argument("--complexity", default="FOCUSED", choices=["DIRECT", "FOCUSED", "DEEP", "INTENSIVE"])
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--horizon", default="short_term", choices=list(c.STRATEGIC_HORIZONS))
        sp.add_argument("--resource-cost", default="low")
        for flag in (
            "--unfamiliar", "--scientific", "--quantitative", "--creative", "--multi-subsystem",
            "--strategic", "--adversarial", "--predictive", "--recovering", "--uncertainty-high",
        ):
            sp.add_argument(flag, action="store_true")
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_exec_decide"))

    def _b_discover(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--problem-id", default="prob-1")
        sp.add_argument("--candidates", required=True)
        sp.add_argument("--beam-width", type=int, default=3)
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_discover_solutions"))

    def _b_refine(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--failed-assumption", required=True)
        sp.add_argument("--counterexample", required=True)
        sp.add_argument("--invalid-step", required=True)
        sp.add_argument("--revised-hypothesis", required=True)
        sp.add_argument("--prior-failed-hashes", default="")
        sp.add_argument("--new-evidence", default="")
        sp.set_defaults(func=_lazy("reasoning_ops", "cmd_refine"))

    def _b_replan_check(sp: Any, _s: Optional[str]) -> None:
        for flag in (
            "--preconditions-invalid", "--dependency-failed", "--budget-exceeded",
            "--objective-changed", "--prediction-contradiction",
        ):
            sp.add_argument(flag, action="store_true")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_replan_check"))

    def _b_skill_route(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--query", required=True)
        sp.add_argument("--stack", default="")
        sp.add_argument("--cwd", default="")
        sp.add_argument("--ml-db", default="")
        sp.add_argument("--skills-dir", default="")
        sp.add_argument("--catalog", default="")
        sp.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--max-skills", type=int, default=0)
        sp.add_argument("--token-budget", type=int, default=0)
        sp.add_argument("--force", action="store_true")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_skill_route"))

    def _b_skill_audit(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--selected", required=True)
        sp.add_argument("--read", default="")
        sp.add_argument("--applied", default="")
        sp.add_argument("--skipped", default="")
        sp.add_argument("--skip-reason", default="")
        sp.add_argument("--execution-order", default="")
        sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--allow-verify-waiver", action="store_true")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_skill_audit"))

    def _b_active_discover(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--actions", required=True)
        sp.add_argument("--probs", default="")
        sp.add_argument("--criteria-satisfied", action="store_true")
        sp.add_argument("--budget-exhausted", action="store_true")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_active_discover"))

    def _b_contingent(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--branches", required=True)
        sp.add_argument("--uncertainty-excessive", action="store_true")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_contingent_strategy"))

    def _b_select_algo(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--problem-class", required=True, choices=list(c.PROBLEM_CLASSES))
        sp.add_argument("--space-small", action="store_true")
        sp.add_argument("--admissible-heuristic", action="store_true")
        sp.add_argument("--linear", action="store_true")
        sp.add_argument("--prefer-simple", action="store_true")
        sp.add_argument("--stagnated", action="store_true")
        sp.add_argument("--requested-algorithm", default="")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_select_algorithm"))

    def _b_runtime_monitor(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--expected-state", required=True)
        sp.add_argument("--observed-state", required=True)
        sp.add_argument("--verify-passed", action="store_true")
        sp.add_argument("--authorized", action="store_true")
        sp.add_argument("--constraint-violated", action="store_true")
        sp.add_argument("--budget-exceeded", action="store_true")
        sp.add_argument("--idempotency-key", default="")
        sp.add_argument("--compensation", default="rollback_or_replan")
        sp.set_defaults(func=_lazy("routing_ops", "cmd_runtime_monitor"))

    def _b_sit_graph(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--spec", required=True)
        sp.add_argument("--operation", default="project", choices=["project", "traverse_dependencies", "impact_analysis", "contradiction_propagation", "trace_evidence", "alternative_paths"])
        sp.add_argument("--target-id", default="")
        sp.set_defaults(func=_lazy("version_ops", "cmd_sit_graph"))

    def _b_omega_route(sp: Any, _s: Optional[str]) -> None:
        c = _common_consts()
        sp.add_argument("--cwd", default=".")
        sp.add_argument("--task-id", default="kernel_omega_bridge")
        sp.add_argument("--objective", default="Unified V20-V40 cognitive routing")
        sp.add_argument("--complexity", default="simple", choices=["simple", "moderate", "complex"])
        sp.add_argument("--risk", default="R0", choices=list(c.RISK_ORDER.keys()))
        sp.add_argument("--uncertainty", type=float, default=0.15)
        sp.add_argument("--authorized", action="store_true", default=False)
        sp.add_argument("--inspect-layer", default="", help="Optional V-layer (v20..v40) to inspect without execution")
        sp.set_defaults(func=_lazy("version_ops", "cmd_omega_route"))

    def _noarg_builder(mod: str, fn: str) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.set_defaults(func=_lazy(mod, fn))
        return _b

    def _arg_builder(mod: str, fn: str, arg_name: str, extra: Dict[str, Any] | None = None) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            kwargs: Dict[str, Any] = dict(extra or {"required": True})
            sp.add_argument(arg_name, **kwargs)
            sp.set_defaults(func=_lazy(mod, fn))
        return _b

    def _route_builder(fn: str, flag_defs: Tuple[Tuple[str, bool], ...]) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            c = _common_consts()
            sp.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
            sp.add_argument("--risk", default="R1", choices=list(c.RISK_ORDER.keys()))
            for flag, _unused in flag_defs:
                sp.add_argument(flag, action="store_true")
            sp.set_defaults(func=_lazy("version_ops", fn))
        return _b

    specs: Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]] = build_fast_kernel_specs()
    specs.update({
        "dag": ("Validate DAG, detect cycles/writer-conflicts, compute critical path", _b_dag),
        "world-snapshot": ("Capture partial timestamped world-model snapshot", _b_world_snapshot),
        "cognition": ("Select cognitive depth & validate epistemic claim provenance", _b_cognition),
        "strategy": ("Evaluate strategies (Pareto frontier, Minimax Regret, hard constraints)", _b_strategy),
        "meta-route": ("Dual-speed Cognitive Meta-Controller (9 operating modes)", _b_meta_route),
        "cpg": ("Emit typed Cognitive Processing Graph schema", _b_cpg),
        "mpc-step": ("Validate receding-horizon predictive execution step", _b_mpc_step),
        "attention": ("Classify and rank context items for selective retrieval", _b_attention),
        "causal": ("Validate causal vs correlation evidence, mechanism & alternatives", _b_causal),
        "voi": ("Value-of-Information stopping rule for active research", _b_voi),
        "capability": ("Inspect secret-safe capability registry", _noarg_builder("core_ops", "cmd_capability")),
        "tx": ("Run logical Change-Set Governance check", _b_tx),
        "assurance": ("Generate an Assurance Case JSON", _b_assurance),
        "proof": ("Generate an Assurance Case JSON", _b_assurance),
        "promote": ("Evaluate controlled learning gate", _b_promote),
        "executive": ("Executive portfolio optimization, verification reserve & interruption check", _b_executive),
        "arbitrate": ("Arbitrate disagreements across Neural/Symbolic/Probabilistic/Empirical engines", _arg_builder("core_ops", "cmd_arbitrate", "--engines", {"required": True, "help": "JSON object keyed by engine name"})),
        "tournament": ("6-perspective adversarial decision tournament", _arg_builder("core_ops", "cmd_tournament", "--candidates", {"required": True, "help": "JSON array of strategy candidates"})),
        "simulate": ("Bounded seeded Monte Carlo or qualitative scenario simulation", _b_simulate),
        "schema-check": ("Validate canonical data contract v7.0", _b_schema_check),
        "context-pack": ("Assemble minimal context under budget, authority & sensitivity caps", _b_context_pack),
        "gateway": ("Governed Tool Gateway: capability lifecycle & tool routing", _b_gateway),
        "htn": ("Validate HTN tree and compile primitive PlanGraph nodes", _b_htn),
        "agent": ("AgentContract boundary checks & verified selection", _b_agent),
        "exec-state": ("Validate ExecutiveState bound to canonical TASK_TRANSITIONS", _arg_builder("reasoning_ops", "cmd_exec_state", "--spec")),
        "reason": ("Coordinate 18-form hybrid reasoning modes + Temporal & Analogical checks", _b_reason),
        "cog-fsm": ("Validate 16-state Cognitive FSM transitions & preconditions", _b_cog_fsm),
        "pipeline": ("Unified V7 Executive Pipeline stage & verification planner", _b_pipeline),
        "opportunity": ("Rank bottlenecks & simplifications without reducing verification", _arg_builder("reasoning_ops", "cmd_opportunity", "--signals")),
        "crm": ("Cognitive Resource Manager allocation decision", _b_crm),
        "eval-reasoning": ("Evaluate reasoning soundness without rewarding length", _arg_builder("reasoning_ops", "cmd_eval_reasoning", "--spec")),
        "exec-decide": ("V9 ExecutiveDecisionRecord & 13-mode portfolio selector", _b_exec_decide),
        "problem-model": ("V9 General Problem Representation & Dynamic World-State validator", _arg_builder("reasoning_ops", "cmd_problem_model", "--spec")),
        "discover-solutions": ("V9 Bounded beam/branch-and-bound candidate solution discovery", _b_discover),
        "refine": ("V9 Counterexample-driven refinement gate", _b_refine),
        "replan-check": ("V9 Adaptive operational replanning gate", _b_replan_check),
        "skill-route": ("Evolved V10.1 multi-skill project sensing, intent triage, empirical weighting & wave DAG", _b_skill_route),
        "skill-audit": ("V10.1 verify read-before-apply, wave barrier order & R2/R3 compliance", _b_skill_audit),
        "compile-objective": ("V10 Cognitive Compiler: NL objective -> traceability & verification plan", _arg_builder("routing_ops", "cmd_compile_objective", "--spec")),
        "distribution-shift": ("V10 Domain 2.3 out-of-distribution & domain shift detector", _arg_builder("routing_ops", "cmd_distribution_shift", "--spec")),
        "active-discover": ("V10 Domain 3 Active Discovery & Info Acquisition decision engine", _b_active_discover),
        "contingent-strategy": ("V10 Domain 6 Belief-Space Contingent Strategy Planner", _b_contingent),
        "select-algorithm": ("V10 Domain 7 Problem-Solving Algorithm Portfolio Selector", _b_select_algo),
        "runtime-monitor": ("V10 Domain 9 Cognitive Execution Runtime Monitor", _b_runtime_monitor),
        "hierarchy": ("V11 4-level Hierarchical Cognitive Controller (Strategic->Tactical->Operational->Action)", _arg_builder("version_ops", "cmd_hierarchy", "--spec")),
        "sit-graph": ("V11 Unified Task-Scoped Cognitive Situation Graph", _b_sit_graph),
        "goal-manage": ("V11 Means-End Subgoal Decomposition & Consistency Checker", _arg_builder("version_ops", "cmd_goal_manage", "--spec")),
        "plan-horizon": ("V11 Multi-Time-Scale Adaptive Planner (Immediate/Short/Medium/Long)", _arg_builder("version_ops", "cmd_plan_horizon", "--spec")),
        "scenario-eval": ("V11 Adaptive World-Model What-If Scenario Simulator", _arg_builder("version_ops", "cmd_scenario_eval", "--spec")),
        "autonomy-check": ("V11 Level A-F Governed Autonomy Envelope Verifier", _arg_builder("version_ops", "cmd_autonomy_check", "--spec")),
        "cycle-route": ("V11 Adaptive 19-Stage Lifecycle Router", _route_builder("cmd_cycle_route", (("--uncertainty-high", True), ("--irreversible", True), ("--recovery-needed", True)))),
    })

    for cmd_name, cmd_help, fn_name in (
        ("operator", "V12 Typed Cognitive Operator Registry", "cmd_operator"),
        ("cap-graph", "V12 Grounded Capability Graph Builder", "cmd_cap_graph"),
        ("synthesize-program", "V12 Bounded Cognitive Program Synthesis Engine", "cmd_synthesize_program"),
        ("synth-strategy", "V12 Adaptive Strategy Synthesis & Switching Engine", "cmd_synth_strategy"),
        ("repr-engine", "V12 Multi-Representation & CEGAR Engine", "cmd_repr_engine"),
        ("abstract", "V12 Adaptive Abstraction, Analogy & Transfer Engine", "cmd_abstract"),
        ("verify-fabric", "V12 Formal & Empirical Verification Fabric", "cmd_verify_fabric"),
        ("self-improve", "V12 Governed Self-Improvement Authority Gate", "cmd_self_improve"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v12-route"] = ("V12 Adaptive 14-Stage Compositional Lifecycle Router", _route_builder("cmd_v12_route", (("--uncertainty-high", True), ("--irreversible", True), ("--recovery-needed", True))))

    for cmd_name, cmd_help, fn_name in (
        ("org-design", "V13 Adaptive Cognitive Organization Engine", "cmd_org_design"),
        ("prog-portfolio", "V13 Diverse Cognitive Program Portfolio", "cmd_prog_portfolio"),
        ("strat-portfolio", "V13 Multi-Objective Strategic Portfolio Intelligence", "cmd_strat_portfolio"),
        ("collective", "V13 Collective Argumentation & Coordination Economics", "cmd_collective"),
        ("cog-debt", "V13 Cognitive Debt & Complexity Budget Auditor", "cmd_cog_debt"),
        ("meta-org-govern", "V13 Meta-Organizational Governor", "cmd_meta_org_govern"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v13-route"] = ("V13 Adaptive 14-Stage Cognitive Organization Lifecycle Router", _route_builder("cmd_v13_route", (("--uncertainty-high", True), ("--irreversible", True), ("--restructure-needed", True))))

    for cmd_name, cmd_help, fn_name in (
        ("temporal-world", "V14 Domain 1 Temporal World-State Intelligence", "cmd_temporal_world"),
        ("predict-engine", "V14 Domain 2 Predictive Model Registry & Evaluator", "cmd_predict_engine"),
        ("causal-dynamics", "V14 Domain 3 Causal Dynamics & System Identification", "cmd_causal_dynamics"),
        ("closed-loop", "V14 Domain 4 Closed-Loop Receding-Horizon Controller", "cmd_closed_loop"),
        ("resilience-plan", "V14 Domains 5-6 Multi-Horizon Resilience & Fault Planner", "cmd_resilience_plan"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v14-route"] = ("V14 Adaptive 17-Stage Closed-Loop Model-Based Lifecycle Router", _route_builder("cmd_v14_route", (("--uncertainty-high", True), ("--irreversible", True), ("--adaptation-needed", True))))

    for cmd_name, cmd_help, fn_name in (
        ("knowledge-substrate", "V15 Domain 1 Typed Knowledge Substrate Validator", "cmd_knowledge_substrate"),
        ("knowledge-compile", "V15 Domain 2 Epistemic Knowledge Compiler & Contradiction Analyzer", "cmd_knowledge_compile"),
        ("gap-discover", "V15 Domain 3 Knowledge Gap & Dependency Uncertainty Discovery", "cmd_gap_discover"),
        ("hypothesis-engine", "V15 Domain 4 Scientific Hypothesis & Falsification Intelligence", "cmd_hypothesis_engine"),
        ("formal-discover", "V15 Domain 5 Formal & Computational Counterexample Discovery", "cmd_formal_discover"),
        ("experiment-orchestrate", "V15 Domain 6 Experiment Orchestration & Independent Reproducibility", "cmd_experiment_orchestrate"),
        ("cross-synthesis", "V15 Domain 7 Cross-Domain Structural Synthesis & Novelty Classifier", "cmd_cross_synthesis"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v15-route"] = ("V15 Adaptive 16-Stage Knowledge Discovery Lifecycle Router", _route_builder("cmd_v15_route", (("--research-required", True), ("--irreversible", True), ("--reproduction-and-synthesis", True))))

    for cmd_name, cmd_help, fn_name in (
        ("decision-compile", "V16 Part II Decision Compiler & Routine/Consequential Separator", "cmd_decision_compile"),
        ("decision-graph", "V16 Part III Typed Decision Graph & Impact Propagation", "cmd_decision_graph"),
        ("multi-objective", "V16 Part IV Multi-Objective & Preference Trade-Off Evaluator", "cmd_multi_objective"),
        ("decision-econ", "V16 Part V Decision Economics, Value of Waiting & Separated Confidence", "cmd_decision_econ"),
        ("commitment-gate", "V16 Part VI Reversibility & Commitment Stage Gate", "cmd_commitment_gate"),
        ("decision-route-caps", "V16 Part VII Decision-Driven Capability Routing & Disagreement Resolver", "cmd_decision_route_caps"),
        ("decision-monitor", "V16 Part VIII Continuous Decision Drift & Reconsideration Guard", "cmd_decision_monitor"),
        ("decision-quality", "V16 Part X Decision Quality vs Execution & Luck Attribution", "cmd_decision_quality"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v16-route"] = ("V16 Adaptive 15-Stage Decision-Centric Lifecycle Router", _route_builder("cmd_v16_route", (("--irreversible", True), ("--multi-objective", True), ("--monitoring-required", True))))

    for cmd_name, cmd_help, fn_name in (
        ("formal-spec", "V17 Domain 1 Formal Cognitive Specification Engine", "cmd_formal_spec"),
        ("program-manifest", "V17 Domain 2 Proof-Carrying Cognitive Program Manifest Validator", "cmd_program_manifest"),
        ("assurance-graph", "V17 Domain 3 Decision & Evidence Assurance Graph", "cmd_assurance_graph"),
        ("delegation-assure", "V17 Domain 4 Bounded Agent Delegation Assurance", "cmd_delegation_assure"),
        ("invariant-monitor", "V17 Domain 5 Runtime Invariant & Fault Containment Monitor", "cmd_invariant_monitor"),
        ("assurance-case", "V17 Part III Explicit Evidence Assurance Case Validator", "cmd_assurance_case_v17"),
    ):
        specs[cmd_name] = (cmd_help, _arg_builder("version_ops", fn_name, "--spec"))

    specs["v17-route"] = ("V17 Adaptive 11-Stage Assured Lifecycle Router", _route_builder("cmd_v17_route", (("--irreversible", True), ("--delegation-required", True))))
    specs["omega-route"] = ("Bridge V1-V18 kernel to unified V20-V40 Omega pipeline", _b_omega_route)
    return specs

