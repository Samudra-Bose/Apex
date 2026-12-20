#!/usr/bin/env python3
"""APEX INFINITY V4 — Persistent Cross-Conversation Meta-Learning Engine (stdlib + SQLite FTS5).

Thin two-phase lazy CLI frontend backed by `cli_backends/learn_ops.py` (P-19).
"""

from __future__ import annotations

import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

_LEARN_SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if _LEARN_SCRIPTS not in sys.path:
    sys.path.insert(0, _LEARN_SCRIPTS)

from cli_backends import (  # noqa: E402
    default_skill_db,
    emit_fast_json,
    learn_retrieve_empty_payload,
    load_facade_backend,
    make_lazy_handler,
    set_backend_emit_mode,
)
from cli_lazy import add_nested_subparsers, bind_required_spec, cli_entry, parse_lazy_cli  # noqa: E402

SCHEMA_VERSION = "7.0"


def _backend() -> Any:
    return load_facade_backend("cli_backends.learn_ops", globals())


def _connect(db_path: Any) -> Any:
    return _backend()._direct_connect(db_path)


def _connect_ro(db_path: Any) -> Any:
    return _backend()._direct_connect_ro(db_path)


_ORIGIN_CONNECT = _connect
_ORIGIN_CONNECT_RO = _connect_ro


def __getattr__(name: str) -> Any:
    return getattr(_backend(), name)


def _build_learn_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    def _h(fn_name: str) -> Callable[[Any], int]:
        return make_lazy_handler("cli_backends.learn_ops", fn_name, globals(), schema_version=SCHEMA_VERSION)

    def _b_after_action(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import LEARNING_CATEGORIES, OUTCOME_TYPES

        sp.add_argument("--outcome", required=True, choices=list(OUTCOME_TYPES))
        sp.add_argument("--category", default="procedural_methodological", choices=list(LEARNING_CATEGORIES))
        sp.add_argument("--principle", default="")
        sp.add_argument("--applicability", default="")
        sp.add_argument("--evidence-summary", default="")
        sp.add_argument("--limitations", default="")
        sp.add_argument("--project-terms", default="", help="Comma-separated project/repo identifiers that must never leak")
        sp.add_argument("--contradicts", default="", help="Optional learn_id contradicted by this observation")
        sp.add_argument("--no-lesson", action="store_true", help="Explicitly skip without inventing a lesson")
        sp.set_defaults(func=_h("cmd_after_action"))

    def _b_retrieve(sp: Any, _s: Optional[str]) -> None:
        from cli_backends.consts import LEARNING_CATEGORIES

        sp.add_argument("--query", default="")
        sp.add_argument("--category", default="", choices=["", *LEARNING_CATEGORIES])
        sp.add_argument("--include-candidates", action="store_true")
        sp.add_argument("--limit", type=int, default=10)
        sp.add_argument("--min-confidence", type=float, default=0.0)
        sp.add_argument("--token-budget", type=int, default=0)
        sp.add_argument("--ultra-compact", action="store_true")
        sp.add_argument("--context", default="", help="Current applicability context keywords for relevance ranking")
        sp.set_defaults(func=_h("cmd_retrieve"))

    def _b_evaluate(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--learn-id", required=True)
        sp.add_argument("--baseline-rate", type=float, required=True)
        sp.add_argument("--applied-rate", type=float, required=True)
        sp.set_defaults(func=_h("cmd_evaluate"))

    def _b_id_only(fn: str) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--learn-id", required=True)
            sp.set_defaults(func=_h(fn))
        return _b

    def _b_reval(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--learn-id", required=True)
        sp.add_argument("--verdict", required=True, choices=["relevant", "applicable", "correct", "redundant", "stale", "contradictory", "harmful"])
        sp.add_argument("--context-tag", default="")
        sp.add_argument("--project-terms", default="", help="Comma-separated project/repo identifiers that must never leak")
        sp.add_argument("--applied-success", action="store_true")
        sp.add_argument("--applied-fail", action="store_true")
        sp.set_defaults(func=_h("cmd_retrieval_eval"))

    def _b_playbook(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_playbook")

        def _pb_disc(p: Any) -> None:
            p.add_argument("--playbook-id", default="")
            p.add_argument("--category", required=True)
            p.add_argument("--applicability", required=True)
            p.add_argument("--inputs", default="[]")
            p.add_argument("--required-caps", default="[]")
            p.add_argument("--steps", required=True, help="Pipe-separated step list")
            p.add_argument("--expected-output", default="verified outcome")
            p.add_argument("--verification", required=True)
            p.add_argument("--resource-profile", default="STANDARD")
            p.add_argument("--failure-conditions", default="")
            p.add_argument("--limitations", default="")
            p.add_argument("--preconditions", default="[]")
            p.add_argument("--branches", default="[]")
            p.add_argument("--recovery-methods", default="[]")
            p.add_argument("--problem-signature", default="")
            p.add_argument("--operator-composition", default="[]")
            p.add_argument("--abstracted", action="store_true")
            p.add_argument("--candidate", action="store_true")
            p.add_argument("--project-terms", default="", help="Comma-separated project/repo identifiers that must never leak")
            p.set_defaults(func=h)

        def _pb_val(p: Any) -> None:
            p.add_argument("--playbook-id", required=True)
            p.add_argument("--passed", action="store_true")
            p.add_argument("--benchmark-ref", default="")
            p.add_argument("--stage", default="", choices=["", "abstracted", "isolated", "held_out", "shadow"])
            p.add_argument("--context-tag", default="")
            p.add_argument("--negative-transfer-clear", action="store_true")
            p.add_argument("--project-terms", default="", help="Comma-separated project/repo identifiers that must never leak")
            p.set_defaults(func=h)

        def _pb_prom(p: Any) -> None:
            p.add_argument("--playbook-id", required=True)
            p.add_argument("--approve", action="store_true")
            p.add_argument("--require-staged-gates", action="store_true")
            p.set_defaults(func=h)

        def _pb_ret(p: Any) -> None:
            p.add_argument("--playbook-id", required=True)
            p.set_defaults(func=h)

        def _pb_match(p: Any) -> None:
            p.add_argument("--category", default="")
            p.add_argument("--include-candidates", action="store_true")
            p.set_defaults(func=h)

        def _pb_comp(p: Any) -> None:
            p.add_argument("--playbook-id", default="")
            p.add_argument("--parents", required=True, help="Comma-separated parent playbook IDs")
            p.add_argument("--category", default="procedural_methodological")
            p.add_argument("--applicability", required=True)
            p.add_argument("--verification", default="Verify all composed sub-playbook gates in sequence")
            p.add_argument("--resource-profile", default="STANDARD")
            p.add_argument("--allow-candidates", action="store_true")
            p.add_argument("--project-terms", default="", help="Comma-separated project/repo identifiers that must never leak")
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="pb_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "discover": ("", _pb_disc),
                "validate": ("", _pb_val),
                "promote": ("", _pb_prom),
                "retire": ("", _pb_ret),
                "match": ("", _pb_match),
                "compose": ("V10 Domain 11 compose validated/active playbooks with cycle detection", _pb_comp),
            },
        )

    def _b_org_template(sp: Any, sub_hint: Optional[str]) -> None:
        h = _h("cmd_org_template")

        def _ot_disc(p: Any) -> None:
            p.add_argument("--template-id", default="")
            p.add_argument("--problem-signature", required=True)
            p.add_argument("--required-capabilities", required=True)
            p.add_argument("--structure-type", required=True)
            p.add_argument("--limitations", default="")
            p.add_argument("--project-terms", default="")
            p.add_argument("--abstracted", action="store_true")
            p.add_argument("--candidate", action="store_true")
            p.set_defaults(func=h)

        def _ot_val(p: Any) -> None:
            p.add_argument("--template-id", required=True)
            p.add_argument("--passed", action="store_true")
            p.add_argument("--stage", default="", choices=["", "abstracted", "isolated", "held_out", "shadow"])
            p.add_argument("--context-tag", default="")
            p.add_argument("--project-terms", default="")
            p.add_argument("--negative-transfer-clear", action="store_true")
            p.set_defaults(func=h)

        def _ot_prom(p: Any) -> None:
            p.add_argument("--template-id", required=True)
            p.add_argument("--approve", action="store_true")
            p.set_defaults(func=h)

        def _ot_rev(p: Any) -> None:
            p.add_argument("--template-id", required=True)
            p.add_argument("--limitations", default="")
            p.add_argument("--structure-type", default="")
            p.add_argument("--project-terms", default="")
            p.set_defaults(func=h)

        def _ot_ret(p: Any) -> None:
            p.add_argument("--template-id", required=True)
            p.set_defaults(func=h)

        def _ot_match(p: Any) -> None:
            p.add_argument("--problem-signature", default="")
            p.add_argument("--capabilities", default="")
            p.add_argument("--context-tag", default="")
            p.add_argument("--min-similarity", type=float, default=0.2)
            p.add_argument("--include-candidates", action="store_true")
            p.set_defaults(func=h)

        def _ot_tr(p: Any) -> None:
            p.add_argument("--template-id", required=True)
            p.add_argument("--target-signature", required=True)
            p.add_argument("--target-capabilities", default="")
            p.add_argument("--context-tag", required=True)
            p.add_argument("--baseline-rate", type=float, required=True)
            p.add_argument("--applied-rate", type=float, required=True)
            p.add_argument("--min-similarity", type=float, default=0.3)
            p.add_argument("--project-terms", default="")
            p.set_defaults(func=h)

        add_nested_subparsers(
            sp,
            dest="ot_cmd",
            sub_hint=sub_hint,
            nested_specs={
                "discover": ("", _ot_disc),
                "validate": ("", _ot_val),
                "promote": ("", _ot_prom),
                "revise": ("", _ot_rev),
                "retire": ("", _ot_ret),
                "match": ("", _ot_match),
                "transfer": ("", _ot_tr),
            },
        )

    def _make_spec_group(dest: str, fn: str, write_cmds: Tuple[str, ...], q_builder: Callable[[Any], None]) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, sub_hint: Optional[str]) -> None:
            h = _h(fn)
            w_cfg = bind_required_spec(h, with_project_terms=True)

            def _q(p: Any) -> None:
                q_builder(p)
                p.set_defaults(func=h)

            nested = {c: ("", w_cfg) for c in write_cmds}
            nested["query"] = ("", _q)
            add_nested_subparsers(sp, dest=dest, sub_hint=sub_hint, nested_specs=nested)
        return _b

    return {
        "after-action": ("Run 12-stage privacy-filtered after-action learning cycle", _b_after_action),
        "retrieve": ("Read-only cross-conversation principle retrieval", _b_retrieve),
        "evaluate": ("Evaluate learned principle against baseline & check negative transfer", _b_evaluate),
        "retire": ("Explicitly retire/revert a learned principle", _b_id_only("cmd_retire")),
        "retrieval-eval": ("V8 track retrieval utility, application outcome & transfer contexts", _b_reval),
        "provenance": ("Audit full historical provenance including retired principles", _b_id_only("cmd_provenance")),
        "playbook": ("V9 Cognitive Playbook Library lifecycle", _b_playbook),
        "org-template": ("V13 Continual Organizational Template Evolution in learning.db", _b_org_template),
        "knowledge-admit": ("V15 Domain 8 Validated Knowledge Artifacts inside learning.db", _make_spec_group("ka_cmd", "cmd_knowledge_admit", ("discover", "advance", "utility"), lambda p: (p.add_argument("--knowledge-type", default=""), p.add_argument("--include-candidates", action="store_true")))),
        "decision-pattern": ("V16 Part IX Generalized Decision Patterns inside learning.db", _make_spec_group("dp_cmd", "cmd_decision_pattern", ("discover", "advance"), lambda p: p.add_argument("--include-proposed", action="store_true"))),
        "learning-assure": ("V17 Domain 6 Learning & Policy Assurance inside learning.db", _make_spec_group("la_cmd", "cmd_learning_assure", ("admit", "promote"), lambda p: p.add_argument("--include-proposed", action="store_true"))),
        "experience": ("V18 Plane E Invocation Experience & Cross-Context Transfer Lifecycle", _make_spec_group("exp_cmd", "cmd_experience", ("record", "transfer-eval"), lambda p: (p.add_argument("--category", default=""), p.add_argument("--transfer-only", action="store_true")))),
    }


def main() -> int:
    def _root_flags(p: Any) -> None:
        p.add_argument("--db", default=default_skill_db("learning", "learning.db"))

    args = parse_lazy_cli(
        prog="apex-learn.py",
        description="APEX INFINITY V4 Privacy-Filtered Cross-Conversation Meta-Learning",
        command_specs=_build_learn_specs(),
        root_flags_fn=_root_flags,
        value_flags=frozenset({"--db", "--format"}),
        include_format=True,
    )
    fmt_flag = str(getattr(args, "format", "json"))
    raw_compact = bool(getattr(args, "compact", False))
    if (
        not raw_compact
        and fmt_flag == "json"
        and _connect_ro is _ORIGIN_CONNECT_RO
        and args.cmd == "retrieve"
        and 0.0 <= float(getattr(args, "min_confidence", 0.0)) <= 1.0
        and int(getattr(args, "token_budget", 0)) >= 0
    ):
        if os.path.islink(args.db):
            return emit_fast_json({"valid": False, "error": f"db_path_symlink_forbidden:{args.db}"}, SCHEMA_VERSION, 1)
        if not os.path.exists(args.db):
            return emit_fast_json(learn_retrieve_empty_payload(), SCHEMA_VERSION, 0)

    ops = _backend()
    set_backend_emit_mode(ops.__dict__, raw_compact, fmt_flag)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version=SCHEMA_VERSION))
