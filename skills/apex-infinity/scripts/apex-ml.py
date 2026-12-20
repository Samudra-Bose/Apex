#!/usr/bin/env python3
"""APEX INFINITY Machine-Learning Optimization & Shadow-Mode Policy Router (stdlib only).

Thin two-phase lazy CLI frontend backed by `cli_backends/ml_ops.py` (P-19).
"""

from __future__ import annotations

import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

_ML_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _ML_SCRIPTS not in sys.path:
    sys.path.insert(0, _ML_SCRIPTS)

from cli_backends import (  # noqa: E402
    default_state_db,
    emit_fast_json,
    load_facade_backend,
    make_lazy_handler,
    ml_calibrate_empty_payload,
    set_backend_emit_mode,
)
from cli_lazy import add_nested_subparsers, cli_entry, parse_lazy_cli  # noqa: E402

SCHEMA_VERSION = "8.0"
MIN_SAMPLES_FOR_L2 = 5


def _backend() -> Any:
    return load_facade_backend("cli_backends.ml_ops", globals())


def _connect(db_path: Any) -> Any:
    return _backend()._direct_connect(db_path)


def _connect_ro(db_path: Any) -> Any:
    return _backend()._direct_connect_ro(db_path)


_ORIGIN_CONNECT = _connect
_ORIGIN_CONNECT_RO = _connect_ro


def __getattr__(name: str) -> Any:
    return getattr(_backend(), name)


def _build_ml_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    def _h(fn_name: str) -> Callable[[Any], int]:
        return make_lazy_handler("cli_backends.ml_ops", fn_name, globals(), schema_version=SCHEMA_VERSION)

    def _b_record(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", required=True)
        sp.add_argument("--complexity", default="FOCUSED")
        sp.add_argument("--strategy", required=True)
        sp.add_argument("--model-tier", default="flash")
        sp.add_argument("--agent-count", type=int, default=1)
        sp.add_argument("--duration-ms", type=int, default=100)
        sp.add_argument("--verify-passed", action="store_true")
        sp.add_argument("--accepted", action="store_true")
        sp.add_argument("--failure-type", default="none")
        sp.add_argument("--split", default="train", choices=["train", "held_out"])
        sp.set_defaults(func=_h("cmd_record"))

    def _b_recommend(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", required=True)
        sp.add_argument("--complexity", default="FOCUSED")
        sp.add_argument("--baseline-strategy", default="single_agent")
        sp.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
        sp.set_defaults(func=_h("cmd_recommend"))

    def _b_evaluate(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", required=True)
        sp.add_argument("--complexity", default="")
        sp.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
        sp.set_defaults(func=_h("cmd_evaluate"))

    def _b_reg(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", required=True)
        sp.add_argument("--strategy", required=True)
        sp.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
        sp.add_argument("--max-drop", type=float, default=0.15)
        sp.set_defaults(func=_h("cmd_check_regression"))

    def _b_policy(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_policy")

        def _p_prop(p: Any) -> None:
            p.add_argument("--policy-id", required=True)
            p.add_argument("--target", required=True)
            p.add_argument("--baseline", default="v7_default")
            p.add_argument("--description", required=True)
            p.add_argument("--shadow", action="store_true")
            p.set_defaults(func=h)

        def _p_eval(p: Any) -> None:
            p.add_argument("--policy-id", required=True)
            p.add_argument("--matched-n", type=int, required=True)
            p.add_argument("--safety-pass", type=float, required=True)
            p.add_argument("--baseline-quality", type=float, required=True)
            p.add_argument("--candidate-quality", type=float, required=True)
            p.add_argument("--min-improvement", type=float, default=0.02)
            p.add_argument("--non-inferiority-margin", type=float, default=0.02)
            p.set_defaults(func=h)

        def _p_prom(p: Any) -> None:
            p.add_argument("--policy-id", required=True)
            p.add_argument("--to", required=True, choices=["SHADOW", "CANARY", "ACTIVE"])
            p.add_argument("--approve", action="store_true")
            p.add_argument("--approval-ref", default="")
            p.set_defaults(func=h)

        def _p_rb(p: Any) -> None:
            p.add_argument("--policy-id", required=True)
            p.add_argument("--reason", required=True)
            p.set_defaults(func=h)

        def _p_st(p: Any) -> None:
            p.add_argument("--policy-id", required=True)
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="p_cmd",
            sub_hint=sub_hint,
            nested_specs={"propose": ("", _p_prop), "evaluate": ("", _p_eval), "promote": ("", _p_prom), "rollback": ("", _p_rb), "status": ("", _p_st)},
        )

    def _b_calibrate(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_calibrate")

        def _c_rec(p: Any) -> None:
            p.add_argument("--confidence", type=float, required=True)
            p.add_argument("--correct", action="store_true")
            p.add_argument("--abstain", action="store_true")
            p.add_argument("--category", default="general")
            p.add_argument("--reasoning-method", default="Symbolic")
            p.add_argument("--profile", default="STANDARD")
            p.add_argument("--evidence-ref", required=True)
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="cal_cmd",
            sub_hint=sub_hint,
            nested_specs={"record": ("", _c_rec), "evaluate": ("", lambda p: p.set_defaults(func=h))},
        )

    def _b_cfront(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", default="")
        sp.add_argument("--strategy", default="")
        sp.add_argument("--complexity", default="")
        sp.add_argument("--novel-context", action="store_true")
        sp.add_argument("--min-samples", type=int, default=5)
        sp.set_defaults(func=_h("cmd_capability_frontier"))

    def _b_mgov(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--obs-db", default="")
        sp.add_argument("--learn-db", default="")
        sp.set_defaults(func=_h("cmd_meta_govern"))

    def _b_psel(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--category", default="general")
        sp.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
        sp.add_argument("--irreversible", action="store_true")
        sp.add_argument("--exploration", action="store_true")
        sp.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
        sp.set_defaults(func=_h("cmd_policy_select"))

    def _b_pout(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import COGNITIVE_POLICIES

        sp.add_argument("--category", default="general")
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--policy-name", required=True, choices=list(COGNITIVE_POLICIES))
        sp.add_argument("--success", action="store_true")
        sp.add_argument("--verified-quality", type=float, default=0.8)
        sp.add_argument("--resource-cost", type=float, default=0.2)
        sp.add_argument("--baseline-quality", type=float, default=0.7)
        sp.add_argument("--irreversible", action="store_true")
        sp.add_argument("--exploration", action="store_true")
        sp.set_defaults(func=_h("cmd_policy_outcome"))

    def _b_perf(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_perf_model")

        def _pm_rec(p: Any) -> None:
            p.add_argument("--problem-type", required=True)
            p.add_argument("--representation", default="constraint_model")
            p.add_argument("--operators", required=True, help="JSON list or CSV of operator IDs")
            p.add_argument("--program-id", required=True)
            p.add_argument("--strategy", required=True)
            p.add_argument("--agent-config", default="single_agent")
            p.add_argument("--resource-budget", type=float, default=1.0)
            p.add_argument("--verified-quality", type=float, required=True)
            p.add_argument("--baseline-quality", type=float, default=0.7)
            p.add_argument("--failure-category", default="none")
            p.add_argument("--transfer-context", default="default")
            p.add_argument("--recovery-success", action="store_true")
            p.add_argument("--matched-experiment", action="store_true")
            p.set_defaults(func=h)

        def _pm_an(p: Any) -> None:
            p.add_argument("--problem-type", default="")
            p.add_argument("--representation", default="")
            p.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
            p.set_defaults(func=h)

        add_nested_subparsers(sp, dest="pm_cmd", sub_hint=sub_hint, nested_specs={"record": ("", _pm_rec), "analyze": ("", _pm_an)})

    def _b_pmethod(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_predict_method")

        def _pm14_rec(p: Any) -> None:
            p.add_argument("--method-id", required=True)
            p.add_argument("--task-category", default="general")
            p.add_argument("--problem-signature", default="")
            p.add_argument("--predicted-score", type=float, required=True)
            p.add_argument("--actual-score", type=float, required=True)
            p.add_argument("--baseline-score", type=float, default=None)
            p.add_argument("--transfer-context", default="default")
            p.add_argument("--applicability", default="within_tested_domain")
            p.set_defaults(func=h)

        def _pm14_recmd(p: Any) -> None:
            p.add_argument("--task-category", default="general")
            p.add_argument("--transfer-context", default="")
            p.add_argument("--min-samples", type=int, default=MIN_SAMPLES_FOR_L2)
            p.set_defaults(func=h)

        add_nested_subparsers(sp, dest="pm14_cmd", sub_hint=sub_hint, nested_specs={"record": ("", _pm14_rec), "recommend": ("", _pm14_recmd)})

    def _b_spec(fn: str) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--spec", required=True)
            sp.set_defaults(func=_h(fn))
        return _b

    return {
        "record": ("Record non-sensitive structured task outcome", _b_record),
        "recommend": ("Shadow-mode Beta-Binomial Bayesian policy recommendation", _b_recommend),
        "evaluate": ("Held-out Brier calibration & drift evaluation", _b_evaluate),
        "cluster-failures": ("Cluster recurring failure patterns for RCA", lambda sp, _s: sp.set_defaults(func=_h("cmd_cluster_failures"))),
        "check-regression": ("Compare baseline vs recent success rate for rollback check", _b_reg),
        "policy": ("Causal policy evaluation & promotion lifecycle", _b_policy),
        "calibrate": ("Calibration curve, Brier, ECE & selective abstention evaluation", _b_calibrate),
        "method-stats": ("V9 empirical method-selection performance self-model", lambda sp, _s: sp.set_defaults(func=_h("cmd_method_stats"))),
        "capability-frontier": ("V10 Domain 10 Capability Frontier & OOD Self-Model", _b_cfront),
        "meta-govern": ("V10/V11 Meta-Cognitive Governor bounded policy recommendations", _b_mgov),
        "policy-select": ("V11 Contextual Cognitive Policy Selector (UCB1 + safe exploration)", _b_psel),
        "policy-outcome": ("V11 record empirical cognitive policy outcome", _b_pout),
        "perf-model": ("V12 Phase 8 Empirical Cognitive Performance Model", _b_perf),
        "predict-method": ("V14 Domain 7 Predictive Performance Memory & Method Selection", _b_pmethod),
        "model-trust": ("V14 Part III Predictive Model Promotion & Isolation Gate", _b_spec("cmd_model_trust")),
        "meta-science-govern": ("V15 Part III 12-Question Meta-Scientific Governance Auditor", _b_spec("cmd_meta_science_govern")),
        "meta-decision-govern": ("V16 Part XI 12-Question Meta-Decision Governor Auditor", _b_spec("cmd_meta_decision_govern")),
        "meta-assurance-govern": ("V17 Domain 7 Meta-Governor Assurance Consistency Auditor", _b_spec("cmd_meta_assurance_govern")),
    }


def main() -> int:
    def _root_flags(p: Any) -> None:
        p.add_argument("--db", default=default_state_db("journal.db"))

    args = parse_lazy_cli(
        prog="apex-ml.py",
        description="APEX INFINITY Statistical ML, Policy Evaluation & Calibration Engine",
        command_specs=_build_ml_specs(),
        root_flags_fn=_root_flags,
        value_flags=frozenset({"--db", "--format"}),
        include_format=True,
    )
    compact_flag = bool(getattr(args, "compact", False))
    fmt_flag = str(getattr(args, "format", "json"))
    if (
        not compact_flag
        and fmt_flag == "json"
        and _connect_ro is _ORIGIN_CONNECT_RO
        and args.cmd == "calibrate"
        and getattr(args, "cal_cmd", None) == "evaluate"
    ):
        if os.path.islink(args.db):
            return emit_fast_json({"valid": False, "error": f"db_path_symlink_forbidden:{args.db}"}, SCHEMA_VERSION, 1)
        if not os.path.exists(args.db):
            return emit_fast_json(ml_calibrate_empty_payload(), SCHEMA_VERSION, 0)

    ops = _backend()
    set_backend_emit_mode(ops.__dict__, compact_flag, fmt_flag)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version=SCHEMA_VERSION))
