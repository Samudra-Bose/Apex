#!/usr/bin/env python3
"""APEX INFINITY V8 — Empirical Intelligence, Observability, RCA & Reliability CLI (stdlib only).

Thin two-phase lazy CLI frontend backed by `cli_backends/eval_ops.py` (P-19).
"""

from __future__ import annotations

import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

_EVAL_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _EVAL_SCRIPTS not in sys.path:
    sys.path.insert(0, _EVAL_SCRIPTS)

from cli_backends import (  # noqa: E402
    default_skill_db,
    emit_fast_json,
    eval_bench_list_payload,
    load_facade_backend,
    make_lazy_handler,
    set_backend_emit_mode,
)
from cli_lazy import add_nested_subparsers, bind_required_spec, cli_entry, parse_lazy_cli  # noqa: E402

SCHEMA_VERSION = "8.0"


def _backend() -> Any:
    return load_facade_backend("cli_backends.eval_ops", globals())


def _connect(db_path: Any) -> Any:
    return _backend()._direct_connect(db_path)


def _connect_ro(db_path: Any) -> Any:
    return _backend()._direct_connect_ro(db_path)


_ORIGIN_CONNECT = _connect
_ORIGIN_CONNECT_RO = _connect_ro


def __getattr__(name: str) -> Any:
    return getattr(_backend(), name)


def _build_eval_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    def _h(fn_name: str) -> Callable[[Any], int]:
        return make_lazy_handler("cli_backends.eval_ops", fn_name, globals(), schema_version=SCHEMA_VERSION)

    def _b_bench(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_bench")

        def _b_list(p: Any) -> None:
            p.set_defaults(func=h)

        def _b_run(p: Any) -> None:
            p.add_argument("--split", default="", choices=["", "development", "validation", "held_out", "adversarial"])
            p.add_argument("--category", default="")
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="b_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "list": ("List versioned benchmark cases", _b_list),
                "run": ("Execute benchmark cases (run)", _b_run),
                "e2e": ("Execute benchmark cases (e2e)", _b_run),
                "compare": ("Compare V7-style baseline vs V8 compact/adaptive execution", _b_list),
                "v8-vs-v9": ("Controlled V8 vs V9 comparison on held-out unfamiliar problems", _b_list),
                "v10-vs-v11": ("Controlled V10 vs V11 comparison on held-out hierarchical problems", _b_list),
                "v11-vs-v12": ("Controlled Direct/V9/V11 vs V12 compositional comparison", _b_list),
                "v12-vs-v13": ("Controlled V12 vs V13 adaptive organization & portfolio comparison", _b_list),
                "v13-vs-v14": ("Controlled V13/Open-Loop vs V14 closed-loop model-based comparison", _b_list),
                "v14-vs-v15": ("Controlled V14 predictive baseline vs V15 scientific discovery & synthesis comparison", _b_list),
                "v15-vs-v16": ("Controlled V15 discovery baseline vs V16 decision-centric architecture comparison", _b_list),
                "v16-vs-v17": ("Controlled V16 decision baseline vs V17 proof-carrying assurance comparison", _b_list),
                "v17-vs-v18": ("Controlled V17+ACISO baseline vs V18 recursive learning, transfer & calibration comparison", _b_list),
            },
        )

    def _b_trace(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_trace")

        def _t_q(p: Any) -> None:
            p.add_argument("--trace-id", default="")
            p.add_argument("--outcome-status", default="")
            p.add_argument("--profile", default="")
            p.add_argument("--category", default="")
            p.add_argument("--limit", type=int, default=20)
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="tr_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "record": ("Record structured compact execution trace", bind_required_spec(h, with_project_terms=True)),
                "query": ("Query traces without loading complete history", _t_q),
                "summary": ("Aggregate trace counts", lambda p: p.set_defaults(func=h)),
            },
        )

    def _b_failure(sp: Any, sub_hint: Optional[str]) -> None:
        from cli_backends.consts import CAUSAL_STRENGTHS, FAILURE_CATEGORIES

        h = _h("cmd_failure")

        def _f_rec(p: Any) -> None:
            p.add_argument("--task-category", default="general")
            p.add_argument("--failure-category", required=True, choices=list(FAILURE_CATEGORIES))
            p.add_argument("--symptoms", required=True)
            p.add_argument("--expected-vs-actual", required=True)
            p.add_argument("--factors", default="")
            p.add_argument("--hypothesis", required=True)
            p.add_argument("--evidence", required=True)
            p.add_argument("--causal-strength", default="correlation_only", choices=list(CAUSAL_STRENGTHS))
            p.add_argument("--confidence", type=float, default=0.6)
            p.add_argument("--recovery-action", default="none")
            p.add_argument("--recovery-outcome", default="pending", choices=["pending", "recovered", "partial", "failed", "blocked"])
            p.add_argument("--learning-candidate", default="")
            p.add_argument("--project-terms", default="")
            p.set_defaults(func=h)

        def _f_an(p: Any) -> None:
            p.add_argument("--failure-id", default="")
            p.add_argument("--failure-category", default="")
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="f_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "record": ("Record classified failure & root-cause hypothesis", _f_rec),
                "analyze": ("Inspect root-cause analyses & contributing evidence", _f_an),
                "cluster": ("Detect recurring cross-category failure patterns", lambda p: p.set_defaults(func=h)),
            },
        )

    def _b_exp(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--hypothesis", required=True)
        sp.add_argument("--independent-var", required=True)
        sp.add_argument("--dependent-var", required=True)
        sp.add_argument("--control", required=True, help="JSON list or CSV floats for baseline control group")
        sp.add_argument("--treatment", required=True, help="JSON list or CSV floats for treatment group")
        sp.add_argument("--confounding-factors", default="")
        sp.add_argument("--experiment-type", default="local_computational_experiment", choices=["synthetic_fixture", "local_computational_experiment", "simulated_experiment"])
        sp.add_argument("--trials", type=int, default=3)
        sp.add_argument("--min-effect", type=float, default=0.02)
        sp.add_argument("--seed", type=int, default=42)
        sp.add_argument("--project-terms", default="")
        sp.set_defaults(func=_h("cmd_experiment_run"))

    def _spec(fn: str, *, with_terms: bool = True) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--spec", required=True)
            if with_terms:
                sp.add_argument("--project-terms", default="")
            sp.set_defaults(func=_h(fn))
        return _b

    def _noarg(fn: str) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.set_defaults(func=_h(fn))
        return _b

    return {
        "bench": ("Versioned 13-category benchmark suite runner and baseline comparator", _b_bench),
        "outcome-eval": ("Independent 10-dimension Outcome Quality Evaluator", _spec("cmd_outcome_eval", with_terms=False)),
        "trace": ("Privacy-filtered execution observability trace store", _b_trace),
        "failure": ("17-category Failure Intelligence & RCA Engine", _b_failure),
        "adversarial": ("Run 16 deterministic adversarial reliability probes", _noarg("cmd_adversarial")),
        "lifecycle-audit": ("Audit instruction-mediated preflight->settle lifecycle", _noarg("cmd_lifecycle_audit")),
        "experiment-run": ("V10 Domain 4 bounded scientific computational experiment", _b_exp),
        "attribute": ("V11 Phase 9 Multi-Step Outcome & Error Attribution", _spec("cmd_attribute")),
        "org-attribute": ("V13 Causal Organizational Performance Attribution", _spec("cmd_org_attribute")),
        "fault-propagate": ("V14 Domain 6 Fault Tree / FMEA Propagation & Recovery Analyzer", _spec("cmd_fault_propagate")),
    }


def main() -> int:
    def _root_flags(p: Any) -> None:
        p.add_argument("--db", default=default_skill_db("observability", "v8_eval.db"))

    args = parse_lazy_cli(
        prog="apex-eval.py",
        description="APEX INFINITY V8 Empirical Evaluation, Observability & Reliability Engine",
        command_specs=_build_eval_specs(),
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
        and args.cmd == "bench"
        and getattr(args, "b_cmd", None) == "list"
    ):
        return emit_fast_json(eval_bench_list_payload(), SCHEMA_VERSION, 0)

    ops = _backend()
    set_backend_emit_mode(ops.__dict__, compact_flag, fmt_flag)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version=SCHEMA_VERSION))
