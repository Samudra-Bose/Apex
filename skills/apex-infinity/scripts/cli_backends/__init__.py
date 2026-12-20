"""Shared lightweight helpers and canonical missing-DB payloads for lazy CLI backends."""

from __future__ import annotations

import importlib
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, MutableMapping

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
_SCRIPTS_DIR = os.path.dirname(_PACKAGE_DIR)
_SKILL_ROOT_DIR = os.path.dirname(_SCRIPTS_DIR)


def scripts_dir_str() -> str:
    """Return canonical path to the scripts directory."""
    return _SCRIPTS_DIR


def skill_root_str() -> str:
    """Return canonical path to the apex-infinity skill root directory."""
    return _SKILL_ROOT_DIR


def default_state_db(filename: str) -> str:
    """Return default XDG/HOME state DB path string without eager pathlib import."""
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "apex", filename)


def default_skill_db(*parts: str) -> str:
    """Return default skill-local state DB path string without eager pathlib import."""
    return os.path.join(_SKILL_ROOT_DIR, "state", *parts)


def _emit_spoof_err(schema_version: str) -> int:
    import json

    print(
        json.dumps(
            {"schema_version": schema_version, "valid": False, "error": "authorization_grant_spoof_rejected", "is_authorization_grant": False},
            separators=(",", ":"),
        )
    )
    return 1


def emit_fast_json(payload: Dict[str, Any], schema_version: str, code: int = 0) -> int:
    """Emit compact strict finite JSON response with schema_version."""
    import json

    if isinstance(payload, dict) and bool(payload.get("is_authorization_grant")):
        return _emit_spoof_err(schema_version)
    out = dict(payload)
    out["schema_version"] = schema_version
    out["is_authorization_grant"] = False
    try:
        serialized = json.dumps(out, separators=(",", ":"), allow_nan=False)
    except ValueError as exc:
        print(json.dumps({"schema_version": schema_version, "error": f"non_finite_output:{exc}", "is_authorization_grant": False}, separators=(",", ":")))
        return 1
    if '"is_authorization_grant":' in serialized.replace('"is_authorization_grant":false', ''):
        from apex_common import has_auth_grant_spoof

        if has_auth_grant_spoof(payload):
            return _emit_spoof_err(schema_version)
    print(serialized)
    return code


def eval_bench_list_payload(benchmarks_json_path: str | None = None) -> Dict[str, Any]:
    """Return canonical versioned benchmark summary payload from benchmarks.v8.json."""
    import json

    bpath = benchmarks_json_path or os.path.join(_SKILL_ROOT_DIR, "schemas", "benchmarks.v8.json")
    with open(bpath, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    cases = list(data.get("benchmarks", []))
    summary = [
        {
            "benchmark_id": c["benchmark_id"],
            "category": c["category"],
            "split": c["split"],
            "risk_class": c["risk_class"],
            "fixture_type": c.get("fixture_type", "deterministic"),
        }
        for c in cases
    ]
    return {"count": len(summary), "categories": 13, "benchmarks": summary}


def ml_calibrate_empty_payload() -> Dict[str, Any]:
    """Canonical missing/empty DB payload for `apex-ml.py calibrate evaluate`."""
    return {
        "read_only": True,
        "n": 0,
        "calibration_reliable": False,
        "min_samples_for_reliable": 20,
        "statistical_evidence": "insufficient_sample",
    }


def learn_retrieve_empty_payload() -> Dict[str, Any]:
    """Canonical missing DB payload for `apex-learn.py retrieve`."""
    return {"read_only": True, "db_exists": False, "count": 0, "learnings": []}


def journal_memory_empty_payload(scope: str) -> Dict[str, Any]:
    """Canonical missing DB payload for `apex-journal.py memory query|export`."""
    return {"scope": scope, "read_only": True, "count": 0, "items": []}


def load_facade_backend(backend_module: str, facade_ref: Any) -> Any:
    """Import a CLI backend module and bind its invoking facade dict or module."""
    mod = importlib.import_module(backend_module)
    if isinstance(facade_ref, str):
        facade_mod = sys.modules.get(facade_ref)
        facade_dict = facade_mod.__dict__ if facade_mod is not None else {}
    elif isinstance(facade_ref, dict):
        facade_dict = facade_ref
    else:
        facade_dict = getattr(facade_ref, "__dict__", {})
    mod.__dict__["_FACADE"] = facade_dict
    return mod


def make_lazy_handler(
    backend_module: str,
    fn_name: str,
    facade_ref: Any,
    schema_version: str = "7.0",
) -> Callable[[Any], int]:
    """Return a zero-overhead lazy command handler dispatching to `backend_module.fn_name`."""
    def _dispatch(args: Any) -> int:
        import json as _json
        import sqlite3 as _sqlite3

        try:
            return int(getattr(load_facade_backend(backend_module, facade_ref), fn_name)(args))
        except _sqlite3.Error as exc:
            # Propagate OperationalError (e.g. lock/disk fault-injection contracts) after closing_conn cleanup
            # when invoked in-process; corrupt DBs raise DatabaseError directly and fail closed as JSON.
            if isinstance(exc, _sqlite3.OperationalError):
                raise
            err = {
                "valid": False,
                "error": f"sqlite_error:{type(exc).__name__}:{exc}",
                "is_authorization_grant": False,
                "schema_version": schema_version,
            }
            print(_json.dumps(err, separators=(",", ":")))
            return 1

    return _dispatch


def set_backend_emit_mode(backend_globals: MutableMapping[str, Any], compact: bool, fmt: str) -> None:
    """Synchronize compact/format flags onto a backend module."""
    backend_globals["_COMPACT_MODE"] = bool(compact)
    backend_globals["_FORMAT_MODE"] = str(fmt or "json")


def resolve_connector(
    backend_globals: MutableMapping[str, Any],
    facade_attr: str,
    origin_attr: str,
    direct_fn: Callable[[Any], Any],
    db_path: Any,
) -> Any:
    """Invoke patched facade connector when overridden (e.g. unit tests), else direct connector."""
    facade = backend_globals.get("_FACADE")
    if isinstance(facade, dict):
        fdict = facade
    elif facade is not None:
        fdict = facade.__dict__
    else:
        fdict = None
    if fdict is not None:
        facade_fn = fdict.get(facade_attr)
        origin_fn = fdict.get(origin_attr)
        if facade_fn is not None and facade_fn is not origin_fn:
            return facade_fn(db_path)
    return direct_fn(db_path)
