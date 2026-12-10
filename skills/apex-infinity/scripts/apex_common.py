"""Canonical zero-dependency stdlib primitives shared across APEX INFINITY modules and CLIs."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
from typing import Any, Callable, Dict, Iterable, Iterator, List, Tuple

COMMON_SECRET_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd|private[_-]?key|credential)[\"']?\s*[:=]\s*[\"']?\S+"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{16,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[bap]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?i)(?:^|[\s/\\\"'(\[:=])(?:\.env(?:\.[A-Za-z0-9_.-]+)?|id_rsa|id_ed25519|\.npmrc|\.pypirc|credentials\.json|/etc/shadow|/etc/passwd)(?=[\s\"',;:\])]|$)"),
)
SENSITIVE_KEY_RE: re.Pattern[str] = re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd|private[_-]?key|credential)")
PATH_LEAK_RE: re.Pattern[str] = re.compile(
    r"(?i)(?:(?:^|[\s\"'(:=])(?:/(?:home|users|tmp|var|etc|opt|srv)/[^\s\"')]+|[a-z]:\\[^\s\"')]+|(?:[\w.-]+/)*(?:src|apps|packages|lib|components|pages|scripts|tests|docs)/)|\b[a-z][a-z0-9_-]*\.(?:tsx?|jsx?|py|go|rs|java|rb|php|sql|ya?ml|toml|json|md|sh|lock)\b)"
)
UUID_RE: re.Pattern[str] = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
TRANSCRIPT_RE: re.Pattern[str] = re.compile(r"(?i)(?:user\s+(?:said|asked|wrote)|assistant\s+replied)\s*:")


def now_iso() -> str:
    """Return current UTC ISO-8601 timestamp rounded to seconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str | None:
    """Return truncated SHA-256 hex digest for an existing file, else None."""
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def has_secret_text(text: str) -> bool:
    """Return True if text matches credential, private-key, or sensitive-file patterns."""
    return any(p.search(text) for p in COMMON_SECRET_PATTERNS)


def any_secret_text(obj: Any) -> bool:
    """Recursively scan nested strings/lists/dicts for secrets or sensitive key/path leaks."""
    if isinstance(obj, str):
        return has_secret_text(obj)
    if isinstance(obj, dict):
        for k, v in obj.items():
            if has_secret_text(str(k)):
                return True
            if isinstance(v, str) and v.strip() and has_secret_text(f"{k}={v}"):
                return True
            if any_secret_text(v):
                return True
        return False
    if isinstance(obj, list):
        return any(any_secret_text(item) for item in obj)
    return False


def validate_payload_texts(*texts: str, max_bytes: int = 4096) -> str | None:
    """Check length and secret/sensitive-path bounds for journal/ML text fields."""
    for t in texts:
        if len(t.encode("utf-8")) > max_bytes:
            return "content_exceeds_size_limit"
        if has_secret_text(t):
            return "secret_rejected"
    return None


def privacy_check(label: str, text: str, project_terms: List[str]) -> str | None:
    """Filter generalized learning artifacts against size, secret, path, UUID, transcript & project-term leaks."""
    if len(text.encode("utf-8")) > 2048:
        return f"{label}:exceeds_size_limit"
    if has_secret_text(text):
        return f"{label}:secret_rejected"
    if PATH_LEAK_RE.search(text):
        return f"{label}:path_or_filename_leak_rejected"
    if UUID_RE.search(text) or TRANSCRIPT_RE.search(text):
        return f"{label}:transcript_or_task_id_leak_rejected"
    low = text.lower()
    for term in project_terms:
        t = term.strip().lower()
        if len(t) >= 3 and t in low:
            return f"{label}:project_term_leak_rejected:{t}"
    return None


def strict_int(obj: Dict[str, Any], key: str, default: int, min_val: int | None = None) -> int:
    """Parse an integer field strictly (rejects bool and non-int values)."""
    if key not in obj:
        return default
    val = obj[key]
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"field {key!r} must be an integer")
    if min_val is not None and val < min_val:
        raise ValueError(f"field {key!r} must be >= {min_val}")
    return val


def loads_strict_json(raw: str, label: str = "JSON") -> Any:
    """Parse JSON while rejecting non-finite constants (NaN/Infinity/-Infinity)."""

    def _reject(val: str) -> Any:
        raise ValueError(f"non-finite JSON constant not allowed: {val}")

    try:
        return json.loads(raw, parse_constant=_reject)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"invalid {label}: {exc}") from exc


def strict_bool(obj: Dict[str, Any], key: str, default: bool) -> bool:
    """Parse a boolean field strictly (rejects truthy/falsy non-bools)."""
    if key not in obj or obj[key] is None:
        return default
    v = obj[key]
    if not isinstance(v, bool):
        raise ValueError(f"field {key!r} must be a boolean")
    return v


def finite_float(obj: Dict[str, Any], key: str, default: float) -> float:
    """Parse a finite floating-point field strictly (rejects bool, NaN, Inf, overflow)."""
    v = obj.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError(f"field {key!r} must be a finite number")
    try:
        fv = float(v)
    except OverflowError as exc:
        raise ValueError(f"field {key!r} must be a finite number") from exc
    if not math.isfinite(fv):
        raise ValueError(f"field {key!r} must be a finite number")
    return fv


def req_str(obj: Dict[str, Any], key: str, allow_empty: bool = False) -> str:
    """Extract and validate a required string field."""
    if key not in obj or obj[key] is None:
        raise ValueError(f"field {key!r} must be a non-empty string")
    v = obj[key]
    if not isinstance(v, str):
        raise ValueError(f"field {key!r} must be a string")
    s = v.strip()
    if not allow_empty and not s:
        raise ValueError(f"field {key!r} must be a non-empty string")
    return s


def opt_str(obj: Dict[str, Any], key: str, default: str = "") -> str:
    """Extract an optional string field (None/whitespace falls back to default; non-str raises ValueError)."""
    if key not in obj or obj[key] is None:
        return default
    v = obj[key]
    if not isinstance(v, str):
        raise ValueError(f"field {key!r} must be a string")
    s = v.strip()
    return s if s else default


def str_list_field(obj: Dict[str, Any], key: str, required: bool = False) -> List[str]:
    """Validate and normalize a list-of-nonempty-strings field."""
    if key not in obj or obj[key] is None:
        if required:
            raise ValueError(f"field {key!r} must be a non-empty list of strings")
        return []
    val = obj[key]
    if not isinstance(val, list):
        raise ValueError(f"field {key!r} must be a list of strings")
    out: List[str] = []
    for idx, item in enumerate(val):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"field {key}[{idx}] must be a non-empty string")
        out.append(item.strip())
    if required and not out:
        raise ValueError(f"field {key!r} must not be empty")
    return out


def _chmod_db_files(db_path: Path) -> None:
    """Ensure SQLite database and optional WAL/SHM sidecars retain 0600 mode."""
    for p in (db_path, Path(f"{db_path}-wal"), Path(f"{db_path}-shm")):
        if p.exists():
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass


def connect_rw(
    db_path: Path,
    schema_sql: str,
    post_init: Callable[[sqlite3.Connection], None] | None = None,
) -> sqlite3.Connection:
    """Open private (0700/0600) WAL SQLite connection and initialize idempotent schema/indexes."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(db_path.parent, 0o700)
    except OSError:
        pass
    conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    _chmod_db_files(db_path)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.executescript(schema_sql)
        if post_init is not None:
            post_init(conn)
    except Exception:
        conn.close()
        raise
    _chmod_db_files(db_path)
    return conn


def connect_ro(db_path: Path) -> sqlite3.Connection | None:
    """Open existing SQLite file strictly read-only without creating missing DB files."""
    if not db_path.exists():
        return None
    conn = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True, timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def load_sibling_module(mod_name: str, filename: str, base_dir: Path | None = None) -> Any:
    """Load a sibling CLI/script module once and cache in sys.modules."""
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    import importlib.util

    root = base_dir or Path(__file__).resolve().parent
    path = root / filename
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def has_table(conn: sqlite3.Connection | None, table: str) -> bool:
    """Return True if SQLite table exists."""
    if conn is None:
        return False
    row = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


@contextmanager
def closing_conn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Ensure SQLite connection closes even on exceptions or early returns."""
    try:
        yield conn
    finally:
        conn.close()


def attach_output_flags(parser: argparse.ArgumentParser, include_format: bool = True) -> None:
    """Attach -c/--compact (and optionally --format json|human) recursively across subparsers."""
    existing = getattr(parser, "_option_string_actions", {})
    if "--compact" not in existing and "-c" not in existing:
        parser.add_argument("-c", "--compact", action="store_true", default=argparse.SUPPRESS, help="Emit token-minimized JSON")
    if include_format and "--format" not in existing:
        parser.add_argument("--format", default=argparse.SUPPRESS, choices=["json", "human"], help="Output format")
    for act in getattr(parser, "_actions", []):
        if isinstance(act, argparse._SubParsersAction):
            for subp in act.choices.values():
                attach_output_flags(subp, include_format=include_format)


def compact_payload(
    payload: Dict[str, Any],
    *,
    drop_keys: Iterable[str],
    keep_empty: Iterable[str],
    drop_stages_with_active: bool = False,
) -> Dict[str, Any]:
    """Strip non-essential metadata/empty fields for token-minimal JSON without hiding errors or evidence."""
    drops = frozenset(drop_keys)
    keeps = frozenset(keep_empty)
    out: Dict[str, Any] = {}
    has_active_stages = drop_stages_with_active and ("active_stages" in payload)
    for k, v in payload.items():
        if k in drops:
            continue
        if drop_stages_with_active and (
            (k == "stages" and has_active_stages)
            or (k == "degraded_mode" and (v == "none" or (isinstance(v, dict) and has_active_stages)))
        ):
            continue
        if k not in keeps and (v is None or v == "" or v == [] or v == {}):
            continue
        if k == "reasoning_trace" and isinstance(v, list):
            out[k] = [{"m": t.get("mode"), "c": t.get("confidence")} if isinstance(t, dict) else t for t in v]
        else:
            out[k] = v
    return out


def emit_json(
    payload: Dict[str, Any],
    code: int = 0,
    *,
    schema_version: str,
    compact_mode: bool = False,
    format_mode: str = "json",
    drop_keys: Iterable[str] = (),
    keep_empty: Iterable[str] = (),
    drop_stages_with_active: bool = False,
) -> int:
    """Serialize payload safely as strict finite JSON or compact human summary."""
    if compact_mode:
        out = compact_payload(
            payload,
            drop_keys=drop_keys,
            keep_empty=keep_empty,
            drop_stages_with_active=drop_stages_with_active,
        )
    else:
        out = dict(payload)
        out["schema_version"] = schema_version
    if format_mode == "human":
        print("\n".join(f"{k}: {json.dumps(v, separators=(',', ':')) if isinstance(v, (dict, list)) else v}" for k, v in out.items()))
        return code
    try:
        print(json.dumps(out, separators=(",", ":"), allow_nan=False))
    except ValueError as exc:
        print(json.dumps({"schema_version": schema_version, "error": f"non_finite_output:{exc}"}, separators=(",", ":")))
        return 1
    return code


def build_compact_protocol(
    objective: str,
    *,
    constraints: List[str] | None = None,
    evidence_refs: List[str] | None = None,
    state: str = "UNDERSTANDING",
    decision: str = "",
    next_action: str = "",
    risk: str = "R1",
    uncertainty: str = "low",
) -> Dict[str, Any]:
    """Build ACISO Section 3.5 compact structured protocol record preserving constraints & evidence."""
    obj = objective.strip()
    if not obj:
        raise ValueError("compact protocol objective must be non-empty")
    rk = risk.strip().upper()
    if rk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk tier {risk!r}")
    unc = uncertainty.strip().lower()
    if unc not in ("low", "medium", "high"):
        raise ValueError(f"invalid uncertainty {uncertainty!r}")
    cons = [str(x).strip() for x in (constraints or []) if str(x).strip()]
    evs = [str(x).strip() for x in (evidence_refs or []) if str(x).strip()]
    st = state.strip() or "UNDERSTANDING"
    dec = decision.strip() or "pending"
    nxt = next_action.strip() or "verify"
    rec: Dict[str, Any] = {
        "objective": obj,
        "constraints": cons,
        "evidence_refs": evs,
        "state": st,
        "decision": dec,
        "next_action": nxt,
        "risk": rk,
        "uncertainty": unc,
        "preserves_security_and_evidence": True,
    }
    if any_secret_text(rec):
        raise ValueError("secret or sensitive path detected in compact protocol payload")
    return rec


def evaluate_validated_cache(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate ACISO Section 3.6 reusable-computation cache entry with explicit freshness, auth & invalidation."""
    if not isinstance(spec, dict):
        raise ValueError("cache-check spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in cache spec")

    key = req_str(spec, "key")
    auth_scope = req_str(spec, "auth_scope")
    caller_scope = opt_str(spec, "caller_scope", auth_scope)
    ttl_s = finite_float(spec, "ttl_s", 0.0)
    age_s = finite_float(spec, "age_s", 0.0)
    if ttl_s <= 0.0:
        raise ValueError("cache entry requires positive ttl_s > 0")
    if age_s < 0.0:
        raise ValueError("cache age_s must be >= 0")

    triggers = str_list_field(spec, "invalidation_triggers", required=True)
    fired = str_list_field(spec, "fired_triggers")
    authorized = strict_bool(spec, "authorized", True)
    scope_match = auth_scope == caller_scope
    fresh = age_s <= ttl_s
    not_invalidated = len(set(triggers) & set(fired)) == 0 and not strict_bool(spec, "invalidation_fired", False)

    if not authorized or not scope_match:
        status = "UNAUTHORIZED"
    elif not not_invalidated:
        status = "INVALIDATED"
    elif not fresh:
        status = "STALE"
    else:
        status = "HIT"

    hit = status == "HIT"
    return {
        "valid": True,
        "key": key,
        "status": status,
        "cache_hit": hit,
        "reusable": hit,
        "fresh": fresh,
        "authorized": authorized and scope_match,
        "invalidated": not not_invalidated,
        "ttl_s": ttl_s,
        "age_s": age_s,
        "auth_scope": auth_scope,
        "invalidation_triggers": triggers,
    }
