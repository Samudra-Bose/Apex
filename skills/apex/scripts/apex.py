#!/usr/bin/env python3
"""APEX INFINITY Single-Entrypoint Coding-Agent CLI Facade (`scripts/apex.py`).

Provides one ergonomic CLI (`auto | map | diagnose | strategize | verify | repair | pack | health | bench`)
with two-phase lazy subcommand dispatch, `-c/--compact` and `--format json|human` parity,
zero-DB-creation read-only behavior, and `is_authorization_grant = False` invariance.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Sequence, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from cli_lazy import attach_output_flags, parse_lazy_cli  # noqa: E402

_FACADE_COMMANDS: Tuple[str, ...] = (
    "auto",
    "map",
    "diagnose",
    "strategize",
    "verify",
    "repair",
    "pack",
    "health",
    "bench",
)

_READ_ONLY_CMDS = frozenset({"map", "diagnose", "strategize", "pack", "health", "bench"})
_ALLOWED_SPEC_KEYS: Dict[str, frozenset[str]] = {
    "auto": frozenset({
        "source_code", "before_source", "objective", "task_id", "complexity", "risk",
        "reversible", "uncertainty_high", "authorized", "fn_name", "failing_inputs", "token_budget",
    }),
    "map": frozenset({"seed_queries", "token_budget"}),
    "diagnose": frozenset({"candidates", "test_outcomes", "trace_observations", "priors", "dependency_edges", "symptom_node", "probes"}),
    "strategize": frozenset({"candidate_steps", "edit_candidates", "pareto_candidates", "transport_audit"}),
    "verify": frozenset({
        "source_code", "before_source", "fn_name", "property_kind", "inputs", "authorized",
        "run_mutation_probe", "old_test_source", "new_test_source", "caller_sources", "contract_name", "contract_payload",
    }),
    "repair": frozenset({"task_id", "source_code", "fn_name", "failing_inputs", "passing_inputs", "property_kind", "authorized"}),
    "pack": frozenset({"files_by_path", "pinned_symbols", "required_symbols", "pinned_items", "token_budget", "prior_prefix_hash"}),
    "health": frozenset(),
    "bench": frozenset({"suite", "runs", "episodes"}),
}
_COMPACT_DROP_KEYS = frozenset(
    {
        "nodes",
        "edges",
        "node_rankings",
        "selected_items",
        "details",
        "per_challenge",
        "candidate_diffs",
        "rendered_text",
        "cognitive_workspace",
        "execution_dag",
        "spectral_laplacian",
        "heat_kernel_scores",
        "ppr_scores",
        "ollivier_ricci",
        "simplicial_homology",
        "fiedler_vector",
        "selected_symbols",
        "selected_units",
        "edge_types_supported",
        "edge_type_counts",
        "node_kind_counts",
        "ricci_bottlenecks",
        "ricci_bottleneck_warnings",
        "ml_report",
        "conformal_summary",
        "attribution_counts",
        "log_strengths",
        "raw_p_values",
        "plan",
        "elapsed_ms",
        "syntax_error_files",
        "unreadable_files",
        "pruned_e_class_clones",
        "pruned_ncd_clones",
        "versioned_egraph",
    }
)
_COMPACT_KEEP_EMPTY = frozenset(
    {
        "valid",
        "ok",
        "error",
        "is_authorization_grant",
        "contracts",
        "skill_md_bytes",
        "tarjan_cycles",
        "count",
        "pin_count",
        "retained_count",
        "selected_ids",
        "has_circular_dependencies",
        "verified",
        "synthesized",
        "pcpc_verified",
        "accepted",
        "passed",
        "blocked",
        "safe",
        "clean",
    }
)


def _compact_facade_obj(obj: Any, *, depth: int = 0) -> Any:
    if isinstance(obj, dict):
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            if k in _COMPACT_DROP_KEYS and depth >= 1:
                continue
            if k in _COMPACT_DROP_KEYS and depth == 0 and k not in ("rendered_text", "selected_items", "details"):
                continue
            if k in ("rendered_text", "selected_items", "details") and depth == 0:
                if isinstance(v, str):
                    out[f"{k}_chars"] = len(v)
                    continue
                if isinstance(v, list):
                    out[f"{k}_count"] = len(v)
                    continue
            cv = _compact_facade_obj(v, depth=depth + 1)
            if k not in _COMPACT_KEEP_EMPTY and (cv is None or cv == "" or cv == [] or cv == {}):
                continue
            out[k] = cv
        if depth == 0 and "is_authorization_grant" in obj:
            out["is_authorization_grant"] = False
        return out
    if isinstance(obj, list):
        items = [_compact_facade_obj(x, depth=depth + 1) for x in (obj[:8] if len(obj) > 8 else obj)]
        return [x for x in items if x is not None and x != "" and x != {} and x != []]
    return obj


def _format_human(res: Dict[str, Any]) -> str:
    cmd = res.get("command", "apex")
    lines = [
        f"APEX {cmd}: valid={res.get('valid')} ok={res.get('ok')} auth_grant={res.get('is_authorization_grant', False)}"
    ]
    if res.get("route"):
        lines.append(f"  route: {res['route']}")
    if res.get("error"):
        lines.append(f"  error: {res['error']}")
    for k in ("contracts", "skill_md_bytes", "tarjan_cycles", "verdict", "synthesized", "verified", "pcpc_verified", "token_reduction_ratio", "elapsed_ms"):
        if k in res and res[k] is not None:
            lines.append(f"  {k}: {res[k]}")
    if isinstance(res.get("graph"), dict):
        g = res["graph"]
        lines.append(f"  graph: files={g.get('files_indexed')} nodes={g.get('node_count')} edges={g.get('edge_count')}")
    return "\n".join(lines)


def _add_auto_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--objective", default="inspect repository")
    p.add_argument("--task-id", default="apex-auto")
    p.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex", "deep"])
    p.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    p.add_argument("--reversible", action="store_true", help="Mark action reversible (default unless --irreversible)")
    p.add_argument("--irreversible", action="store_true", help="Mark action irreversible (requires --authorized)")
    p.add_argument("--uncertainty-high", action="store_true")
    p.add_argument("--authorized", action="store_true")
    p.add_argument("--source")
    p.add_argument("--source-file")
    p.add_argument("--before-source")
    p.add_argument("--before-file")
    p.add_argument("--fn-name")
    p.add_argument("--budget-tokens", type=int, default=1200)


def _add_map_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--query", action="append", default=[])
    p.add_argument("--budget-tokens", type=int, default=800)


def _add_diagnose_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--candidates", nargs="*", default=[])
    p.add_argument("--symptom-node")


def _add_strategize_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--objective", default="")


def _add_verify_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--source")
    p.add_argument("--source-file")
    p.add_argument("--before-source")
    p.add_argument("--before-file")
    p.add_argument("--fn-name")
    p.add_argument("--property-kind", default="non_exception")
    p.add_argument("--authorized", action="store_true")
    p.add_argument("--run-mutation-probe", action="store_true")
    p.add_argument("--contract")


def _add_repair_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--task-id", default="apex-repair")
    p.add_argument("--source")
    p.add_argument("--source-file")
    p.add_argument("--fn-name")
    p.add_argument("--property-kind", default="non_exception")
    p.add_argument("--authorized", action="store_true")


def _add_pack_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--pin-symbol", action="append", default=[])
    p.add_argument("--require-symbol", action="append", default=[])
    p.add_argument("--budget-tokens", type=int, default=1200)
    p.add_argument("--prior-prefix-hash")


def _add_health_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--check-cycles", action="store_true")


def _add_bench_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--suite", default="reflex", choices=["reflex", "calibration", "arena", "all"])
    p.add_argument("--runs", type=int, default=40)


_SUBCMD_SPECS: Dict[str, Tuple[str, Callable[[argparse.ArgumentParser], None]]] = {
    "auto": ("Adaptive multi-layer routing (REFLEX | verify | repair | bridged cycle)", _add_auto_args),
    "map": ("Topological & spectral repository map (V33 Layer 1)", _add_map_args),
    "diagnose": ("Causal & IDS fault localization (V33 Layer 2)", _add_diagnose_args),
    "strategize": ("CVaR-Pareto engineering strategy selection (V33 Layer 4)", _add_strategize_args),
    "verify": ("Formal DBM + DPLL(T) + isolated CEGIS + mutation gate", _add_verify_args),
    "repair": ("Bounded SyGuS repair + PCPC certificate compiler (V34)", _add_repair_args),
    "pack": ("Cache-aware Information-Bottleneck context compression (V35)", _add_pack_args),
    "health": ("Zero-DB-create system contracts, SKILL.md, cycle & DB health", _add_health_args),
    "bench": ("Deterministic reflex / calibration / arena benchmark", _add_bench_args),
}


def _read_opt_text(inline_val: Optional[str], file_path: Optional[str], *, cwd: Path) -> Optional[str]:
    if file_path:
        from apex_common import read_confined_text

        return read_confined_text(file_path, cwd=cwd)
    return inline_val


def _tuples_from_spec(raw: Any) -> Tuple[Tuple[Any, ...], ...]:
    if not raw:
        return ()
    return tuple(tuple(x) if isinstance(x, (list, tuple)) else (x,) for x in raw)


def _bound_int(spec: Dict[str, Any], key: str, default: Any, *, min_val: int = 1, max_val: int = 1_000_000) -> int:
    from apex_common import strict_int, strict_int_val

    val = strict_int(spec, key, strict_int_val(default, label=key, min_val=min_val), min_val=min_val)
    if val > max_val:
        raise ValueError(f"{key} must be <= {max_val}")
    return val


def _dispatch(args: argparse.Namespace, spec: Dict[str, Any], *, cwd: Path) -> Dict[str, Any]:
    from apex_common import strict_bool, validate_safe_store_path
    from omega.apex_facade import ApexSovereignFacade, compute_facade_health

    cmd = str(args.command)
    allowed_keys = _ALLOWED_SPEC_KEYS.get(cmd, frozenset())
    if spec:
        extra_keys = sorted(k for k in spec if k not in allowed_keys)
        if extra_keys:
            raise ValueError(f"unexpected_spec_keys:{','.join(extra_keys)}")
    if not cwd.is_dir():
        raise ValueError("cwd_not_directory")
    db_path = validate_safe_store_path(args.db, label="db_path", check_sensitive=True) if args.db else None
    if cmd == "health":
        return compute_facade_health(db_path=db_path, check_cycles=bool(args.check_cycles))
    is_ro = bool(args.read_only or (cmd in _READ_ONLY_CMDS) or db_path is None)
    facade = ApexSovereignFacade(candidate_root=cwd, db_path=db_path, read_only=is_ro)

    if cmd == "auto":
        src = _read_opt_text(spec.get("source_code", args.source), args.source_file, cwd=cwd)
        before_src = _read_opt_text(spec.get("before_source", args.before_source), args.before_file, cwd=cwd)
        default_rev = False if getattr(args, "irreversible", False) else True
        tok_budget = _bound_int(spec, "token_budget", args.budget_tokens)
        rev_flag = strict_bool(spec, "reversible", default_rev)
        unc_flag = strict_bool(spec, "uncertainty_high", bool(args.uncertainty_high))
        auth_flag = strict_bool(spec, "authorized", bool(args.authorized))
        return facade.auto(
            objective=str(spec.get("objective", args.objective)),
            task_id=str(spec.get("task_id", args.task_id)),
            complexity=str(spec.get("complexity", args.complexity)),
            risk=str(spec.get("risk", args.risk)),
            reversible=rev_flag,
            uncertainty_high=unc_flag,
            authorized=auth_flag,
            source_code=src,
            before_source=before_src,
            fn_name=spec.get("fn_name", args.fn_name),
            failing_inputs=_tuples_from_spec(spec.get("failing_inputs")),
            token_budget=tok_budget,
        )
    if cmd == "map":
        tok_budget = _bound_int(spec, "token_budget", args.budget_tokens)
        return facade.map_repo(
            repo_root=cwd,
            seed_queries=spec.get("seed_queries", args.query),
            token_budget=tok_budget,
        )
    if cmd == "diagnose":
        cands = spec.get("candidates", args.candidates)
        return facade.diagnose(
            candidates=list(cands),
            test_outcomes=spec.get("test_outcomes"),
            trace_observations=spec.get("trace_observations"),
            priors=spec.get("priors"),
            dependency_edges=[tuple(e) for e in spec.get("dependency_edges", ())],
            symptom_node=spec.get("symptom_node", args.symptom_node),
            probes=spec.get("probes"),
        )
    if cmd == "strategize":
        return facade.strategize(
            candidate_steps=spec.get("candidate_steps", ()),
            edit_candidates=spec.get("edit_candidates"),
            pareto_candidates=spec.get("pareto_candidates", ()),
            transport_audit=spec.get("transport_audit"),
        )
    if cmd == "verify":
        src = _read_opt_text(spec.get("source_code", args.source), args.source_file, cwd=cwd) or ""
        before_src = _read_opt_text(spec.get("before_source", args.before_source), args.before_file, cwd=cwd)
        auth_flag = strict_bool(spec, "authorized", bool(args.authorized))
        mut_flag = strict_bool(spec, "run_mutation_probe", bool(args.run_mutation_probe))
        return facade.verify(
            source_code=src,
            before_source=before_src,
            fn_name=spec.get("fn_name", args.fn_name),
            property_kind=str(spec.get("property_kind", args.property_kind)),
            inputs=_tuples_from_spec(spec.get("inputs")) if "inputs" in spec else None,
            authorized=auth_flag,
            run_mutation_probe=mut_flag,
            old_test_source=spec.get("old_test_source"),
            new_test_source=spec.get("new_test_source"),
            caller_sources=spec.get("caller_sources"),
            contract_name=spec.get("contract_name", args.contract),
            contract_payload=spec.get("contract_payload"),
        )
    if cmd == "repair":
        src = _read_opt_text(spec.get("source_code", args.source), args.source_file, cwd=cwd) or ""
        auth_flag = strict_bool(spec, "authorized", bool(args.authorized))
        return facade.repair(
            task_id=str(spec.get("task_id", args.task_id)),
            source_code=src,
            fn_name=str(spec.get("fn_name", args.fn_name or "")),
            failing_inputs=_tuples_from_spec(spec.get("failing_inputs")),
            passing_inputs=_tuples_from_spec(spec.get("passing_inputs")),
            property_kind=str(spec.get("property_kind", args.property_kind)),
            authorized=auth_flag,
        )
    if cmd == "pack":
        tok_budget = _bound_int(spec, "token_budget", args.budget_tokens)
        return facade.pack(
            files_by_path=spec.get("files_by_path"),
            repo_root=cwd,
            pinned_symbols=spec.get("pinned_symbols", args.pin_symbol),
            required_symbols=spec.get("required_symbols", args.require_symbol),
            pinned_items=spec.get("pinned_items", ()),
            token_budget=tok_budget,
            prior_prefix_hash=spec.get("prior_prefix_hash", args.prior_prefix_hash),
        )
    runs_val = _bound_int(spec, "runs", args.runs, min_val=5, max_val=500)
    return facade.bench(
        suite=str(spec.get("suite", args.suite)),
        runs=runs_val,
        episodes=spec.get("episodes"),
    )


def _attach_shared_flags(p: argparse.ArgumentParser, *, is_root: bool) -> None:
    attach_output_flags(p)
    dflt = None if is_root else argparse.SUPPRESS
    p.add_argument("--cwd", default=dflt, help="Workspace root directory")
    p.add_argument("--db", default=dflt, help="Optional SQLite DB path")
    p.add_argument(
        "--read-only",
        action="store_true",
        default=False if is_root else argparse.SUPPRESS,
        help="Strict read-only mode (zero DB creation)",
    )
    p.add_argument(
        "--pretty",
        action="store_true",
        default=False if is_root else argparse.SUPPRESS,
        help="Pretty-print JSON output (indent=2)",
    )
    p.add_argument("--spec", default=dflt, help="Optional JSON spec string or @path")


def _build_lazy_specs() -> Dict[str, Tuple[str, Callable[[argparse.ArgumentParser, Optional[str]], None]]]:
    specs: Dict[str, Tuple[str, Callable[[argparse.ArgumentParser, Optional[str]], None]]] = {}
    for name, (help_txt, add_fn) in _SUBCMD_SPECS.items():
        def _builder(sp: argparse.ArgumentParser, _sub_hint: Optional[str], _fn: Callable[[argparse.ArgumentParser], None] = add_fn) -> None:
            _attach_shared_flags(sp, is_root=False)
            _fn(sp)
        specs[name] = (help_txt, _builder)
    return specs


def main(argv: Optional[Sequence[str]] = None) -> int:
    import json
    import sqlite3

    args_list = list(argv) if argv is not None else sys.argv[1:]
    args = parse_lazy_cli(
        prog="apex.py",
        description="APEX INFINITY Unified Coding-Agent CLI",
        command_specs=_build_lazy_specs(),
        root_flags_fn=lambda p: _attach_shared_flags(p, is_root=True),
        value_flags=frozenset({"--cwd", "--db", "--spec", "--format"}),
        include_format=True,
        argv=args_list,
    )
    args.command = args.cmd

    try:
        from apex_common import is_sensitive_workspace_cwd

        raw_cwd = getattr(args, "cwd", None)
        if raw_cwd is not None and is_sensitive_workspace_cwd(raw_cwd):
            raise ValueError("secret_or_sensitive_path_rejected")
        spec_cwd = Path(raw_cwd).resolve() if raw_cwd else Path.cwd().resolve()
        if is_sensitive_workspace_cwd(spec_cwd):
            raise ValueError("secret_or_sensitive_path_rejected")
        raw_spec = getattr(args, "spec", None)
        if raw_spec:
            from apex_common import has_auth_grant_spoof, has_sensitive_os_path_or_secret
            from omega.apex_facade import load_json_spec_arg

            spec = load_json_spec_arg(raw_spec, cwd=spec_cwd)
            if has_auth_grant_spoof(spec):
                raise ValueError("authorization_grant_spoof_rejected")
            if has_sensitive_os_path_or_secret(spec):
                raise ValueError("secret_or_sensitive_path_rejected")
        else:
            spec = {}
        res = _dispatch(args, spec, cwd=spec_cwd)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, sqlite3.Error, OSError) as exc:
        from apex_common import has_secret_text

        err_msg = "secret_or_sensitive_path_rejected" if has_secret_text(str(exc)) else str(exc)
        err_out = {
            "valid": False,
            "ok": False,
            "command": str(getattr(args, "command", "")),
            "error": err_msg,
            "is_authorization_grant": False,
        }
        print(json.dumps(err_out, separators=(",", ":")))
        return 1

    compact = bool(getattr(args, "compact", False))
    pretty = bool(getattr(args, "pretty", False))
    fmt = str(getattr(args, "format", "json"))
    out_obj = _compact_facade_obj(res) if compact else res
    out_obj["is_authorization_grant"] = False
    if fmt == "human":
        print(_format_human(out_obj))
    elif pretty and not compact:
        print(json.dumps(out_obj, indent=2, default=str))
    else:
        print(json.dumps(out_obj, separators=(",", ":"), default=str))
    return 0 if out_obj.get("ok", out_obj.get("valid", False)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
