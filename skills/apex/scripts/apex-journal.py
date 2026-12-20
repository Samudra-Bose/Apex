#!/usr/bin/env python3
"""APEX SINGULARITY Hash-Chained SQLite Event Journal, Projections & Evidence Registry.

Thin two-phase lazy CLI frontend backed by `cli_backends/journal_ops.py` (P-19).
"""

from __future__ import annotations

import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

_JRN_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _JRN_SCRIPTS not in sys.path:
    sys.path.insert(0, _JRN_SCRIPTS)

from cli_backends import (  # noqa: E402
    default_state_db,
    emit_fast_json,
    journal_memory_empty_payload,
    load_facade_backend,
    make_lazy_handler,
    set_backend_emit_mode,
)
from cli_lazy import add_nested_subparsers, bind_required_spec, cli_entry, parse_lazy_cli  # noqa: E402

SCHEMA_VERSION = "7.0"


def _backend() -> Any:
    return load_facade_backend("cli_backends.journal_ops", globals())


def _connect(db_path: Any) -> Any:
    return _backend()._direct_connect(db_path)


def _connect_ro(db_path: Any) -> Any:
    return _backend()._direct_connect_ro(db_path)


_ORIGIN_CONNECT = _connect
_ORIGIN_CONNECT_RO = _connect_ro


def __getattr__(name: str) -> Any:
    return getattr(_backend(), name)


def _build_journal_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    def _h(fn_name: str) -> Callable[[Any], int]:
        return make_lazy_handler("cli_backends.journal_ops", fn_name, globals(), schema_version=SCHEMA_VERSION)

    def _b_append(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import TASK_STATES_SORTED, UNIFIED_EVENT_TYPES

        sp.add_argument("--task-id", required=True)
        sp.add_argument("--attempt-id", default="att-1")
        sp.add_argument("--event-type", default="TASK_LIFECYCLE", choices=list(UNIFIED_EVENT_TYPES))
        sp.add_argument("--to", dest="new_state", required=True, choices=list(TASK_STATES_SORTED))
        sp.add_argument("--actor", default="primary_agent")
        sp.add_argument("--expected-rev", type=int, required=True)
        sp.add_argument("--idempotency-key", required=True)
        sp.add_argument("--evidence-refs", default="[]")
        sp.add_argument("--metadata", default="{}")
        sp.set_defaults(func=_h("cmd_append"))

    def _b_task_only(fn: str) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--task-id", required=True)
            sp.set_defaults(func=_h(fn))
        return _b

    def _b_evidence(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("ev_cmd", choices=["add", "check"])
        sp.add_argument("--task-id", required=True)
        sp.add_argument("--claim", default="")
        sp.add_argument("--type", default="unit")
        sp.add_argument("--source", default="local")
        sp.add_argument("--artifact", default="")
        sp.add_argument("--env", default="local")
        sp.add_argument("--test-cmd", default="")
        sp.add_argument("--result", default="")
        sp.add_argument("--limitations", default="None")
        sp.set_defaults(func=_h("cmd_evidence"))

    def _b_memory(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("mem_cmd", choices=["put", "query", "invalidate", "consolidate", "export", "prune"])
        sp.add_argument("--memory-type", default="", choices=["", "perceptual", "working", "episodic", "semantic", "procedural", "strategic", "environmental", "metacognitive", "predictive"])
        sp.add_argument("--scope", default="project:default")
        sp.add_argument("--key", default="")
        sp.add_argument("--fts", default="", help="Optional SQLite FTS5 query string")
        sp.add_argument("--content", default="")
        sp.add_argument("--provenance", default="observed")
        sp.add_argument("--confidence", default="observed", choices=["observed", "verified", "inferred", "assumed"])
        sp.add_argument("--ttl", type=int, default=None, help="TTL in seconds (working defaults to 3600)")
        sp.add_argument("--supersede", action="store_true")
        sp.add_argument("--approved", action="store_true", help="Required for global strategic memory")
        sp.set_defaults(func=_h("cmd_memory"))

    def _b_kg(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("kg_cmd", choices=["put", "query", "invalidate"])
        sp.add_argument("--scope", default="project:default")
        sp.add_argument("--subject", default="")
        sp.add_argument("--predicate", default="")
        sp.add_argument("--object", default="")
        sp.add_argument("--valid-from", default="")
        sp.add_argument("--valid-to", default="")
        sp.add_argument("--confidence", default="observed", choices=["observed", "verified", "inferred", "assumed"])
        sp.add_argument("--provenance", default="observed")
        sp.set_defaults(func=_h("cmd_kg"))

    def _b_belief(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import BELIEF_STATUSES

        sp.add_argument("b_cmd", choices=["upsert", "query", "history"])
        sp.add_argument("--belief-id", default="")
        sp.add_argument("--scope", default="project:default")
        sp.add_argument("--claim", default="")
        sp.add_argument("--status", default="HYPOTHESIS", choices=list(BELIEF_STATUSES))
        sp.add_argument("--epistemic-class", default="")
        sp.add_argument("--supporting", default="")
        sp.add_argument("--contradicting", default="")
        sp.add_argument("--provenances", default="")
        sp.add_argument("--reliability", default="medium", choices=["high", "medium", "low"])
        sp.add_argument("--valid-until", default="")
        sp.add_argument("--deps", default="[]")
        sp.add_argument("--bayes-justified", action="store_true")
        sp.add_argument("--prior-prob", type=float, default=None)
        sp.add_argument("--likelihood-ratio", type=float, default=None)
        sp.set_defaults(func=_h("cmd_belief"))

    def _b_blackboard(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import BLACKBOARD_TYPES

        sp.add_argument("bb_cmd", choices=["post", "read"])
        sp.add_argument("--task-id", required=True)
        sp.add_argument("--entry-type", default="finding", choices=list(BLACKBOARD_TYPES))
        sp.add_argument("--author", default="primary_agent")
        sp.add_argument("--content", default="")
        sp.add_argument("--ttl", type=int, default=3600)
        sp.set_defaults(func=_h("cmd_blackboard"))

    def _b_forecast(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("f_cmd", choices=["record", "resolve", "summary", "brier"])
        sp.add_argument("--forecast-id", default="")
        sp.add_argument("--scope", default="project:default")
        sp.add_argument("--target", default="duration_ms")
        sp.add_argument("--predicted", type=float, default=0.0)
        sp.add_argument("--actual", type=float, default=0.0)
        sp.add_argument("--threshold", type=float, default=50.0)
        sp.set_defaults(func=_h("cmd_forecast"))

    def _b_experiment(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("exp_cmd", choices=["propose", "evaluate", "list"])
        sp.add_argument("--exp-id", default="")
        sp.add_argument("--hypothesis", default="")
        sp.add_argument("--problem", default="")
        sp.add_argument("--benefit", default="")
        sp.add_argument("--baseline", default="current")
        sp.add_argument("--rollback-ref", default="none")
        sp.add_argument("--lineage", default="", help="Experiment lineage identifier for cumulative iteration cap")
        sp.add_argument("--iteration", type=int, default=1, help="Current recursive improvement iteration (>= 1)")
        sp.add_argument("--max-iterations", type=int, default=3, help="Max allowed recursive improvement iterations (>= 1)")
        sp.add_argument("--eval-status", default="", choices=["", "pass", "fail", "waived"])
        sp.add_argument("--held-out-status", default="", choices=["", "pass", "fail", "waived"])
        sp.add_argument("--security-review", default="", choices=["", "pass", "fail", "waived"])
        sp.set_defaults(func=_h("cmd_experiment"))

    def _b_cap(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import CAPABILITY_STATES

        sp.add_argument("cap_cmd", choices=["put", "query"])
        sp.add_argument("--name", default="")
        sp.add_argument("--kind", default="mcp", choices=["mcp", "cli", "agent", "service"])
        sp.add_argument("--scope", default="global")
        sp.add_argument("--state", default="DISCOVERED", choices=list(CAPABILITY_STATES))
        sp.add_argument("--target", default="")
        sp.add_argument("--probe-evidence", default="")
        sp.add_argument("--latency-ms", type=float, default=None)
        sp.add_argument("--limitations", default="None recorded")
        sp.add_argument("--ttl", type=int, default=3600)
        sp.set_defaults(func=_h("cmd_cap"))

    def _b_lease(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("lease_cmd", choices=["acquire", "renew", "release", "cancel", "list"])
        sp.add_argument("--task-id", required=True)
        sp.add_argument("--lease-id", default="")
        sp.add_argument("--resource-key", default="")
        sp.add_argument("--owner", default="")
        sp.add_argument("--ttl", type=int, default=300)
        sp.set_defaults(func=_h("cmd_lease"))

    def _b_workspace(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import BLACKBOARD_TYPES

        sp.add_argument("ws_cmd", choices=["publish", "select", "prune"])
        sp.add_argument("--task-id", required=True)
        sp.add_argument("--entry-type", default="", choices=["", *BLACKBOARD_TYPES])
        sp.add_argument("--author", default="executive")
        sp.add_argument("--content", default="")
        sp.add_argument("--ttl", type=int, default=3600)
        sp.add_argument("--limit", type=int, default=20)
        sp.add_argument("--max-keep", type=int, default=50)
        sp.set_defaults(func=_h("cmd_workspace"))

    def _b_ledger(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("led_cmd", choices=["record", "resolve", "query"])
        sp.add_argument("--task-id", default="")
        sp.add_argument("--decision-id", default="")
        sp.add_argument("--decision", default="")
        sp.add_argument("--evidence-refs", default="[]")
        sp.add_argument("--predicted", type=float, default=0.0)
        sp.add_argument("--actual", type=float, default=0.0)
        sp.add_argument("--action", default="")
        sp.add_argument("--reasoning-quality", default="sound", choices=["sound", "flawed", "uncertain"])
        sp.add_argument("--outcome-quality", default="", choices=["", "success", "partial", "failure"])
        sp.add_argument("--lesson", default="")
        sp.set_defaults(func=_h("cmd_ledger"))

    def _b_ts14(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_temporal_state")

        def _te(p: Any) -> None:
            p.add_argument("--task-id", required=True)
            p.add_argument("--entity", default="")
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="ts_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "record": ("", lambda p: (p.add_argument("--spec", required=True), p.set_defaults(func=h))),
                "history": ("", _te),
                "reconstruct": ("", _te),
            },
        )

    def _b_pm14(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_predict_model")
        spec_cfg = bind_required_spec(h)

        nested: Dict[str, Any] = {m: ("", spec_cfg) for m in ("register", "promote", "predict", "resolve")}
        nested["status"] = ("", lambda p: p.set_defaults(func=h))
        nested["select"] = ("", lambda p: (p.add_argument("--domain", required=True), p.set_defaults(func=h)))
        add_nested_subparsers(sp, dest="pm_cmd", sub_hint=sub_hint, nested_specs=nested)

    def _make_nested_spec_query(dest: str, fn: str, spec_cmds: Tuple[str, ...], q_builder: Callable[[Any], None]) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, sub_hint: Optional[str]) -> None:
            h = _h(fn)
            spec_cfg = bind_required_spec(h)

            def _q(p: Any) -> None:
                q_builder(p)
                p.set_defaults(func=h)

            nested = {c: ("", spec_cfg) for c in spec_cmds}
            nested["query"] = ("", _q)
            add_nested_subparsers(sp, dest=dest, sub_hint=sub_hint, nested_specs=nested)
        return _b

    return {
        "append": ("", _b_append),
        "verify": ("", _b_task_only("cmd_verify")),
        "rebuild": ("", _b_task_only("cmd_rebuild")),
        "evidence": ("", _b_evidence),
        "export": ("", _b_task_only("cmd_export")),
        "memory": ("Scoped memory fabric (7+ categories)", _b_memory),
        "kg": ("Temporal knowledge graph edges", _b_kg),
        "metacog": ("Derive 3-level recursive metacognitive audit summary", lambda sp, _s: (sp.add_argument("--level", default="all", choices=["all", "task", "strategy", "architecture"]), sp.set_defaults(func=_h("cmd_metacog")))),
        "belief": ("Evidence-backed BeliefRecord & revision history management", _b_belief),
        "blackboard": ("Structured shared agent blackboard", _b_blackboard),
        "consolidate-episodes": ("Consolidate verified episodic summaries to semantic memory", lambda sp, _s: (sp.add_argument("--scope", default="project:default"), sp.set_defaults(func=_h("cmd_consolidate_episodes")))),
        "self-model": ("Derive evidence-based self-model from journal & ML outcomes", lambda sp, _s: sp.set_defaults(func=_h("cmd_self_model"))),
        "forecast": ("Predictive world-model forecast & error feedback loop", _b_forecast),
        "experiment": ("Controlled evolution experiment registry", _b_experiment),
        "telemetry": ("Derive telemetry from existing journal events & evidence", lambda sp, _s: (sp.add_argument("--task-id", default=""), sp.set_defaults(func=_h("cmd_telemetry")))),
        "cap": ("Persistent runtime capability state & probe ledger", _b_cap),
        "lease": ("Transactional agent task lease coordination", _b_lease),
        "workspace": ("Global Cognitive Workspace (dedup, retention & RO select)", _b_workspace),
        "ledger": ("Decision Intelligence Ledger (reasoning vs outcome luck)", _b_ledger),
        "temporal-state": ("V14 Domain 1 Persistent Append-Only Temporal World-State Registry", _b_ts14),
        "predict-model": ("V14 Domain 2 & Part III Predictive Model Registry & Resolution", _b_pm14),
        "knowledge": ("V15 Domain 1 Typed Knowledge Substrate & Relations inside journal.db", _make_nested_spec_query("kn_cmd", "cmd_knowledge", ("record", "relate"), lambda p: (p.add_argument("--domain", default=""), p.add_argument("--knowledge-type", default="")))),
        "decision-state": ("V16 Decision Records & Drift Monitoring inside journal.db", _make_nested_spec_query("ds_cmd", "cmd_decision_state", ("record", "monitor"), lambda p: p.add_argument("--decision-id", default=""))),
        "assurance-event": ("V17 Domain 5 Runtime Invariant & Containment Events inside journal.db", _make_nested_spec_query("ae_cmd", "cmd_assurance_event", ("record",), lambda p: p.add_argument("--boundary", default=""))),
    }


def main() -> int:
    def _root_flags(p: Any) -> None:
        p.add_argument("--db", default=default_state_db("journal.db"))

    args = parse_lazy_cli(
        prog="apex-journal.py",
        description="APEX SINGULARITY Event Journal & Evidence Registry",
        command_specs=_build_journal_specs(),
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
        and args.cmd == "memory"
        and getattr(args, "mem_cmd", None) in ("query", "export")
    ):
        if os.path.islink(args.db):
            return emit_fast_json({"valid": False, "error": f"db_path_symlink_forbidden:{args.db}"}, SCHEMA_VERSION, 1)
        if not os.path.exists(args.db):
            return emit_fast_json(journal_memory_empty_payload(args.scope), SCHEMA_VERSION, 0)

    ops = _backend()
    set_backend_emit_mode(ops.__dict__, compact_flag, fmt_flag)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version=SCHEMA_VERSION))
