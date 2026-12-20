"""Canonical zero-dependency stdlib primitives shared across APEX INFINITY modules and CLIs."""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
import json
import math
import os
import sys
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, Iterator, List, Mapping, Sequence

if TYPE_CHECKING:
    import argparse
    from pathlib import Path
    import sqlite3


@lru_cache(maxsize=1)
def _patterns() -> Dict[str, Any]:
    """Compile privacy and secret detection regular expressions lazily on first use."""
    import re

    common_secret_patterns = (
        re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd|private[_-]?key|credential)\s*[\"']?\s*(?::=|[:=])\s*[\"']?\S+"),
        re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}(?=\s|$|[\"',;:\])\}])"),
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[bap]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})\b"),
        re.compile(r"(?i)(?:^|[\s/\\\"'(\[:=]|:=)(?:\.env(?:\.[A-Za-z0-9_.-]+)?|id_rsa|id_ed25519|\.npmrc|\.pypirc|credentials\.json|/etc/shadow|/etc/passwd)(?=[\s\"',;:\])]|$)"),
    )
    combined_secret_re = re.compile(
        "|".join(
            f"(?i:{p.pattern[4:]})" if p.pattern.startswith("(?i)") else f"(?:{p.pattern})"
            for p in common_secret_patterns
        )
    )
    return {
        "COMMON_SECRET_PATTERNS": common_secret_patterns,
        "_COMBINED_SECRET_RE": combined_secret_re,
        "_ZERO_WIDTH_RE": re.compile(r"[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]"),
        "SENSITIVE_OS_PATH_RE": re.compile(
            r"(?i)(?:^|[\s\"'(:=\[,{]|:=)(?:file://(?:localhost)?/+(?:(?:home|users|etc|root|var/lib|private/etc)/[^\s\"')\],}]+|[a-z]:(?:\\+|/)(?:users|windows|programdata)(?:\\+|/)[^\s\"')\],}]+)|/(?:home|users|etc|root|var/lib|private/etc)/[^\s\"')\],}]+|~(?:/|\\+)[^\s\"')\],}]+|[a-z]:(?:\\+|/)(?:users|windows|programdata)(?:\\+|/)[^\s\"')\],}]+)"
        ),
        "SENSITIVE_KEY_RE": re.compile(r"(?i)(?:api[_-]?key|secret|token|password|passwd|private[_-]?key|credential)"),
        "PATH_LEAK_RE": re.compile(
            r"(?i)(?:(?:^|[\s\"'(:=]|:=)(?:file://(?:localhost)?/+[^\s\"')]+|/(?:home|users|tmp|var|etc|opt|srv|root|private/etc)/[^\s\"')]+|~/[^\s\"')]+|(?:\./|\.\./)[^\s\"')]+|[a-z]:\\[^\s\"')]+|(?:[\w.-]+/)*(?:src|apps|packages|lib|components|pages|scripts|tests|docs|omega)/)|\b[a-z][a-z0-9_-]*\.(?:tsx?|jsx?|py|go|rs|java|rb|php|sql|ya?ml|toml|json|md|sh|lock)\b)"
        ),
        "UUID_RE": re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I),
        "TRANSCRIPT_RE": re.compile(r"(?i)(?:user\s+(?:said|asked|wrote)|assistant\s+replied)\s*:"),
    }


def __getattr__(name: str) -> Any:
    pats = _patterns()
    if name in pats:
        return pats[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def now_iso() -> str:
    """Return current UTC ISO-8601 timestamp rounded to seconds."""
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str | None:
    """Return truncated SHA-256 hex digest for an existing file, else None."""
    if not path.is_file():
        return None
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _strip_zero_width(text: str) -> str:
    if not text or text.isascii():
        return text
    return _patterns()["_ZERO_WIDTH_RE"].sub("", text)


def _scan_sensitive_str(text: str, *, include_os_paths: bool) -> bool:
    if not text:
        return False
    pats = _patterns()
    norm = text if text.isascii() else pats["_ZERO_WIDTH_RE"].sub("", text)
    if pats["_COMBINED_SECRET_RE"].search(norm):
        return True
    if include_os_paths and pats["SENSITIVE_OS_PATH_RE"].search(norm):
        return True
    return False


def _scan_keyed_value(
    ks: str,
    val: Any,
    *,
    include_os_paths: bool,
    _depth: int,
) -> bool:
    if _depth > 32:
        return True
    if isinstance(val, str):
        vs = _strip_zero_width(val).strip()
        if vs and (
            _scan_sensitive_str(f"{ks}={vs}", include_os_paths=include_os_paths)
            or _scan_sensitive_str(f"{ks}:={vs}", include_os_paths=include_os_paths)
        ):
            return True
    elif isinstance(val, (int, float)) and not isinstance(val, bool):
        if _scan_sensitive_str(f"{ks}={val}", include_os_paths=include_os_paths):
            return True
    elif isinstance(val, (list, tuple, set, frozenset)):
        return any(
            _scan_keyed_value(ks, item, include_os_paths=include_os_paths, _depth=_depth + 1)
            for item in val
        )
    return False


def _scan_sensitive_obj(
    obj: Any,
    *,
    include_os_paths: bool,
    _depth: int = 0,
    _json_depth: int = 0,
) -> bool:
    if _depth > 32:
        return True
    if isinstance(obj, str):
        if not obj:
            return False
        if _scan_sensitive_str(obj, include_os_paths=include_os_paths):
            return True
        if _json_depth < 3:
            stripped = (obj if obj.isascii() else _strip_zero_width(obj)).lstrip()
            if stripped.startswith(("{", "[")):
                try:
                    parsed = json.loads(stripped)
                except (json.JSONDecodeError, ValueError, TypeError, RecursionError):
                    parsed = None
                if isinstance(parsed, (dict, list)) and _scan_sensitive_obj(
                    parsed,
                    include_os_paths=include_os_paths,
                    _depth=_depth + 1,
                    _json_depth=_json_depth + 1,
                ):
                    return True
        return False
    if isinstance(obj, Mapping):
        sensitive_key_re = _patterns()["SENSITIVE_KEY_RE"]
        for k, v in obj.items():
            ks_raw = str(k)
            ks = _strip_zero_width(ks_raw).strip()
            if _scan_sensitive_obj(ks_raw, include_os_paths=include_os_paths, _depth=_depth + 1, _json_depth=_json_depth):
                return True
            if ks and sensitive_key_re.search(ks) and _scan_keyed_value(
                ks, v, include_os_paths=include_os_paths, _depth=_depth + 1
            ):
                return True
            if _scan_sensitive_obj(v, include_os_paths=include_os_paths, _depth=_depth + 1, _json_depth=_json_depth):
                return True
        return False
    if isinstance(obj, (list, tuple, set, frozenset)):
        return any(
            _scan_sensitive_obj(item, include_os_paths=include_os_paths, _depth=_depth + 1, _json_depth=_json_depth)
            for item in obj
        )
    return False


def has_secret_text(text: str) -> bool:
    """Return True if text matches credential, private-key, or sensitive-file patterns."""
    if not isinstance(text, str):
        return False
    return _scan_sensitive_obj(text, include_os_paths=False)


def any_secret_text(obj: Any) -> bool:
    """Recursively scan nested strings/lists/tuples/dicts for secrets or sensitive key/path leaks."""
    return _scan_sensitive_obj(obj, include_os_paths=False)


def has_sensitive_os_path_or_secret(obj: Any) -> bool:
    """Return True if obj contains any secret pattern or sensitive home/system OS path leak."""
    return _scan_sensitive_obj(obj, include_os_paths=True)


def reject_durable_secret_or_os_path(
    obj: Any,
    *,
    reason: str = "secret_or_sensitive_path_rejected",
) -> None:
    """Raise ValueError if obj contains any secret or sensitive OS path before durable persistence."""
    if has_sensitive_os_path_or_secret(obj):
        raise ValueError(reason)


def validate_cycle_auth_and_uncertainty(
    authorized: Any,
    uncertainty: Any,
    risk: str,
    *,
    task_id: str = "",
) -> Optional[Dict[str, Any]]:
    """Reject non-boolean authorized flags, unauthorized R2/R3 ops, and non-finite/out-of-range uncertainty."""
    import math

    if not isinstance(authorized, bool):
        return {
            "accepted": False,
            "verdict": "REFUSED_UNAUTHORIZED",
            "reason": "authorized_must_be_bool",
            "task_id": task_id,
            "is_authorization_grant": False,
        }
    if risk in ("R2", "R3") and authorized is not True:
        return {
            "accepted": False,
            "verdict": "REFUSED_UNAUTHORIZED",
            "reason": "r2_r3_requires_explicit_authorization",
            "task_id": task_id,
            "is_authorization_grant": False,
        }
    if isinstance(uncertainty, bool) or not isinstance(uncertainty, (int, float)):
        return {
            "accepted": False,
            "verdict": "INVALID_UNCERTAINTY",
            "reason": "uncertainty_must_be_finite_number",
            "task_id": task_id,
            "is_authorization_grant": False,
        }
    uf = float(uncertainty)
    if not math.isfinite(uf) or uf < 0.0 or uf > 1.0:
        return {
            "accepted": False,
            "verdict": "INVALID_UNCERTAINTY",
            "reason": "uncertainty_out_of_unit_interval",
            "task_id": task_id,
            "is_authorization_grant": False,
        }
    return None


def read_confined_text(raw_path: str | Path, *, cwd: Path, max_bytes: int = 2_097_152) -> str:
    """Read UTF-8 text from a regular file strictly confined inside cwd."""
    from pathlib import Path

    cwd_res = Path(cwd).resolve()
    if not cwd_res.is_dir() or is_sensitive_workspace_cwd(cwd_res):
        raise ValueError("secret_or_sensitive_path_rejected")
    raw_s = str(raw_path)
    if not raw_s.strip():
        raise ValueError("empty_file_path")
    cand = Path(raw_s)
    p_abs = cand if cand.is_absolute() else (cwd_res / cand)
    resolved = p_abs.resolve(strict=True)
    resolved.relative_to(cwd_res)
    if is_sensitive_workspace_cwd(resolved):
        raise ValueError("secret_or_sensitive_path_rejected")
    if not resolved.is_file():
        raise ValueError("not_a_regular_file")
    if resolved.stat().st_size > max_bytes:
        raise ValueError("payload_exceeds_2mb_limit")
    return resolved.read_text(encoding="utf-8")


def is_sensitive_workspace_cwd(cwd: str | Path) -> bool:
    """Return True if a workspace cwd leaks secrets or points into sensitive system/credential dirs."""
    from pathlib import Path

    raw = str(cwd).strip()
    if not raw or any_secret_text(raw):
        return True
    norm = _strip_zero_width(raw).replace("\\", "/")
    low = norm.lower().rstrip("/") or "/"
    if low in ("/", "/etc", "/private/etc", "/root", "/var/lib") or any(
        low.startswith(p) for p in ("/etc/", "/private/etc/", "/root/", "/var/lib/")
    ):
        return True
    if any(low == p or low.startswith(p + "/") for p in ("~/.ssh", "~/.gnupg", "~/.aws")):
        return True
    try:
        r_low = str(Path(raw).expanduser().resolve()).lower().rstrip("/") or "/"
    except (OSError, RuntimeError, ValueError):
        return True
    if r_low in ("/", "/etc", "/private/etc", "/root", "/var/lib") or any(
        r_low.startswith(p) for p in ("/etc/", "/private/etc/", "/root/", "/var/lib/")
    ):
        return True
    home_r = str(Path.home().resolve()).lower().rstrip("/")
    for cred_sub in (".ssh", ".gnupg", ".aws"):
        cred_dir = f"{home_r}/{cred_sub}"
        if r_low == cred_dir or r_low.startswith(cred_dir + "/"):
            return True
    return False


def has_auth_grant_spoof(obj: Any, max_nodes: int = 100000) -> bool:
    """Return True if any nested dict sets truthy 'is_authorization_grant'."""
    stack: List[Any] = [obj]
    visited = 0
    while stack:
        cur = stack.pop()
        visited += 1
        if visited > max_nodes:
            raise ValueError("json_payload_node_limit_exceeded")
        if isinstance(cur, dict):
            if bool(cur.get("is_authorization_grant")):
                return True
            stack.extend(cur.values())
        elif isinstance(cur, (list, tuple)):
            stack.extend(cur)
    return False


def sanitize_text(text: str, replacement: str = "[REDACTED]") -> str:
    """Redact credentials, private keys, Bearer tokens, and path/filename leaks from text."""
    pats = _patterns()
    out = text
    for pat in pats["COMMON_SECRET_PATTERNS"]:
        out = pat.sub(replacement, out)
    out = pats["PATH_LEAK_RE"].sub(replacement, out)
    return out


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
    norm = _strip_zero_width(text)
    if has_secret_text(norm):
        return f"{label}:secret_rejected"
    pats = _patterns()
    if pats["PATH_LEAK_RE"].search(norm) or pats["SENSITIVE_OS_PATH_RE"].search(norm):
        return f"{label}:path_or_filename_leak_rejected"
    if pats["UUID_RE"].search(norm) or pats["TRANSCRIPT_RE"].search(norm):
        return f"{label}:transcript_or_task_id_leak_rejected"
    low = norm.lower()
    for term in project_terms:
        t = _strip_zero_width(term).strip().lower()
        if len(t) >= 3 and t in low:
            return f"{label}:project_term_leak_rejected:{t}"
    return None


def strict_int_val(val: Any, label: str = "value", min_val: int | None = None) -> int:
    """Validate a standalone integer value strictly (rejects bool and non-int values)."""
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{label} must be an integer")
    if min_val is not None and val < min_val:
        raise ValueError(f"{label} must be >= {min_val}")
    return val


def strict_int(obj: Dict[str, Any], key: str, default: int, min_val: int | None = None) -> int:
    """Parse an integer field strictly (rejects bool and non-int values)."""
    if key not in obj:
        return default
    return strict_int_val(obj[key], label=f"field {key!r}", min_val=min_val)


def loads_strict_json(raw: str, label: str = "JSON") -> Any:
    """Parse JSON while rejecting non-finite constants and float overflows (NaN/Infinity/-Infinity/1e309)."""

    def _reject(val: str) -> Any:
        raise ValueError(f"non-finite JSON constant not allowed: {val}")

    def _strict_float(val: str) -> float:
        fv = float(val)
        if not math.isfinite(fv):
            raise ValueError(f"non-finite JSON float overflow not allowed: {val}")
        return fv

    try:
        parsed = json.loads(raw, parse_constant=_reject, parse_float=_strict_float)
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        raise ValueError(f"invalid {label}: {exc}") from exc
    if ("is_authorization_grant" in raw or "\\u" in raw) and has_auth_grant_spoof(parsed):
        raise ValueError("authorization_grant_spoof_rejected")
    return parsed


def strict_bool_val(val: Any, label: str = "value") -> bool:
    """Validate a standalone boolean value strictly (rejects non-bool values)."""
    if not isinstance(val, bool):
        raise ValueError(f"{label} must be a boolean")
    return val


def strict_bool(obj: Dict[str, Any], key: str, default: bool) -> bool:
    """Parse a boolean field strictly (rejects truthy/falsy non-bools)."""
    if key not in obj or obj[key] is None:
        return default
    return strict_bool_val(obj[key], label=f"field {key!r}")


def finite_float_val(val: Any, label: str = "value") -> float:
    """Validate a standalone finite float/int value strictly (rejects bool, NaN, Inf, overflow)."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    try:
        fv = float(val)
    except OverflowError as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(fv):
        raise ValueError(f"{label} must be a finite number")
    return fv


def finite_float(obj: Dict[str, Any], key: str, default: float) -> float:
    """Parse a finite floating-point field strictly (rejects bool, NaN, Inf, overflow)."""
    val = obj[key] if key in obj else default
    return finite_float_val(val, label=f"field {key!r}")


def finite_vector(seq: Sequence[Any], label: str = "vector") -> List[float]:
    """Validate and parse a 1-D sequence of strictly finite floats (rejects bool, NaN, Inf)."""
    if isinstance(seq, (str, bytes, bytearray)):
        raise ValueError(f"{label} must be a sequence of finite numbers")
    return [finite_float_val(v, label=label) for v in seq]


def finite_matrix(
    mat: Sequence[Any],
    label: str = "matrix",
    *,
    require_non_empty: bool = False,
    require_rect: bool = False,
) -> List[List[float]]:
    """Validate and parse a 2-D matrix of strictly finite floats (rejects bool, NaN, Inf)."""
    if isinstance(mat, (str, bytes, bytearray)):
        raise ValueError(f"{label} must be a 2-D sequence of finite numbers")
    rows = [finite_vector(row, label=label) for row in mat]
    if require_non_empty and (not rows or not rows[0]):
        raise ValueError(f"{label} must be non-empty")
    if require_rect and rows:
        width = len(rows[0])
        if any(len(r) != width for r in rows):
            raise ValueError(f"{label} rows must have equal length")
    return rows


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


PLATFORM_CONTRACT_VERSION = "chrysalis-1.0"

STORE_SCHEMA_CONTRACTS: Dict[str, Dict[str, Any]] = {
    "journal": {
        "store": "journal",
        "authority": "apex-journal.py",
        "schema_version": "7.0",
        "user_version": 700,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "required_tables": (
            "events",
            "task_projections",
            "evidence",
            "memory",
            "experiments",
            "kg_edges",
            "beliefs",
            "belief_history",
            "blackboard",
            "forecasts",
            "capabilities",
            "leases",
            "decision_ledger",
            "temporal_states",
            "predictive_models",
            "prediction_records",
            "knowledge_records",
            "knowledge_relations",
            "decision_records_v16",
            "decision_monitoring_v16",
            "assurance_events_v17",
        ),
    },
    "learning": {
        "store": "learning",
        "authority": "apex-learn.py",
        "schema_version": "7.0",
        "user_version": 700,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "required_tables": (
            "learnings",
            "learning_effectiveness",
            "learning_provenance",
            "playbooks",
            "playbook_edges",
            "playbook_meta_v11",
            "playbook_meta_v12",
            "org_templates",
            "knowledge_artifacts",
            "decision_patterns",
            "learning_assurance_v17",
            "invocation_experiences",
        ),
    },
    "ml": {
        "store": "ml",
        "authority": "apex-ml.py",
        "schema_version": "8.0",
        "user_version": 800,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "required_tables": (
            "learning_outcomes",
            "policies",
            "policy_evaluations",
            "calibration_samples",
            "cognitive_policy_stats",
            "cognitive_program_stats",
            "predictive_method_stats",
        ),
    },
    "eval": {
        "store": "eval",
        "authority": "apex-eval.py",
        "schema_version": "8.0",
        "user_version": 800,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "required_tables": (
            "execution_traces",
            "failure_records",
            "experiments_v10",
            "step_attributions",
            "org_attributions",
        ),
    },
    "v22_operational": {
        "store": "v22_operational",
        "authority": "omega/v22_persistence.py",
        "schema_version": "3.0",
        "user_version": 300,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "required_tables": (
            "v22_schema_migrations",
            "bitemporal_facts",
            "decision_envelopes",
            "autonomy_envelopes",
            "cpg_snapshots",
            "cpg_node_states",
            "cpg_checkpoints",
            "clof_traces",
            "clof_skill_templates",
            "clof_policy_evaluations",
        ),
    },
}

_USER_VERSION_SQL: Dict[int, str] = {
    300: "PRAGMA user_version = 300",
    700: "PRAGMA user_version = 700",
    800: "PRAGMA user_version = 800",
}


def stamp_store_schema_meta(conn: sqlite3.Connection, store_name: str) -> None:
    """Idempotently create and stamp apex_store_meta and PRAGMA user_version for a canonical store."""
    spec = STORE_SCHEMA_CONTRACTS.get(store_name)
    if spec is None:
        raise ValueError(f"unknown_store:{store_name!r}")
    expected_uv = int(spec["user_version"])
    expected_sv = str(spec["schema_version"])
    cur_uv = int(conn.execute("PRAGMA user_version").fetchone()[0])
    coexist_multistore = False
    if cur_uv == expected_uv and has_table(conn, "apex_store_meta"):
        mrow = conn.execute(
            "SELECT schema_version, contract_family, user_version FROM apex_store_meta WHERE store_name = ?",
            (store_name,),
        ).fetchone()
        if (
            mrow is not None
            and str(mrow[0]) == expected_sv
            and str(mrow[1]) == PLATFORM_CONTRACT_VERSION
            and int(mrow[2]) == expected_uv
        ):
            return
    elif cur_uv != 0 and cur_uv != expected_uv:
        if cur_uv in _USER_VERSION_SQL and has_table(conn, "apex_store_meta"):
            meta_rows = conn.execute(
                "SELECT store_name, schema_version, contract_family, user_version FROM apex_store_meta"
            ).fetchall()
            other_owns_uv = any(
                str(r["store_name"]) != store_name
                and str(r["store_name"]) in STORE_SCHEMA_CONTRACTS
                and int(r["user_version"]) == cur_uv
                for r in meta_rows
            )
            self_bad = any(
                str(r["store_name"]) == store_name
                and (str(r["schema_version"]) != expected_sv or int(r["user_version"]) != expected_uv)
                for r in meta_rows
            )
            if other_owns_uv and not self_bad:
                coexist_multistore = True
                if any(
                    str(r["store_name"]) == store_name
                    and str(r["schema_version"]) == expected_sv
                    and str(r["contract_family"]) == PLATFORM_CONTRACT_VERSION
                    and int(r["user_version"]) == expected_uv
                    for r in meta_rows
                ):
                    return
        if not coexist_multistore:
            raise ValueError(f"incompatible_user_version:{store_name}:got={cur_uv},expected={expected_uv}")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS apex_store_meta (
            store_name TEXT PRIMARY KEY,
            schema_version TEXT NOT NULL,
            contract_family TEXT NOT NULL,
            user_version INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        INSERT INTO apex_store_meta (store_name, schema_version, contract_family, user_version, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(store_name) DO UPDATE SET
            schema_version=excluded.schema_version,
            contract_family=excluded.contract_family,
            user_version=excluded.user_version,
            updated_at=excluded.updated_at
        """,
        (store_name, expected_sv, PLATFORM_CONTRACT_VERSION, expected_uv, now_iso()),
    )
    if cur_uv == 0 or (cur_uv != expected_uv and not coexist_multistore):
        conn.execute(_USER_VERSION_SQL[expected_uv])


def audit_store_contract(
    store_name: str,
    db_path: str | Path,
    *,
    require_present: bool = False,
) -> Dict[str, Any]:
    """Read-only verification of integrity, foreign keys, required tables, and schema version."""
    from pathlib import Path

    spec = STORE_SCHEMA_CONTRACTS.get(store_name)
    if spec is None:
        return {
            "valid": False,
            "store": store_name,
            "exists": False,
            "integrity_check": "unknown_store",
            "foreign_key_violations": 0,
            "missing_tables": [],
            "errors": [f"unknown_store:{store_name}"],
            "is_authorization_grant": False,
        }
    p = Path(db_path)
    expected_sv = str(spec["schema_version"])
    expected_uv = int(spec["user_version"])
    if not p.exists():
        return {
            "valid": not require_present,
            "store": store_name,
            "path": str(p),
            "exists": False,
            "expected_schema_version": expected_sv,
            "expected_user_version": expected_uv,
            "user_version": None,
            "integrity_check": "missing_db",
            "foreign_key_violations": 0,
            "missing_tables": [],
            "errors": ["missing_db"] if require_present else [],
            "is_authorization_grant": False,
        }
    if not p.is_file():
        return {
            "valid": False,
            "store": store_name,
            "path": str(p),
            "exists": True,
            "expected_schema_version": expected_sv,
            "expected_user_version": expected_uv,
            "user_version": None,
            "integrity_check": "not_regular_file",
            "foreign_key_violations": 0,
            "missing_tables": [],
            "errors": ["db_path_not_regular_file"],
            "is_authorization_grant": False,
        }
    errors: List[str] = []
    missing_tables: List[str] = []
    integrity_status = "error"
    fk_count = 0
    actual_uv: int | None = None
    meta_sv: str | None = None
    import sqlite3

    try:
        with closing_ro(p) as conn:
            if conn is None:
                errors.append("missing_db")
            else:
                integrity_row = conn.execute("PRAGMA integrity_check").fetchone()
                integrity_status = str(integrity_row[0]) if integrity_row is not None else "unknown"
                if integrity_status != "ok":
                    errors.append(f"integrity_check_failed:{integrity_status}")
                fk_rows = conn.execute("PRAGMA foreign_key_check").fetchall()
                fk_count = len(fk_rows)
                if fk_count > 0:
                    errors.append(f"foreign_key_violations:{fk_count}")
                actual_uv = int(conn.execute("PRAGMA user_version").fetchone()[0])
                present = {
                    str(r[0])
                    for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").fetchall()
                }
                missing_tables = [t for t in spec["required_tables"] if t not in present]
                if missing_tables:
                    errors.append(f"missing_tables:{','.join(missing_tables)}")
                coexist_uv_ok = False
                if "apex_store_meta" in present:
                    all_meta = conn.execute(
                        "SELECT store_name, schema_version, user_version FROM apex_store_meta"
                    ).fetchall()
                    mrow = next((r for r in all_meta if str(r["store_name"]) == store_name), None)
                    if mrow is None:
                        errors.append("missing_apex_store_meta_row")
                    else:
                        meta_sv = str(mrow["schema_version"])
                        if meta_sv != expected_sv:
                            errors.append(f"meta_schema_version_mismatch:got={meta_sv},expected={expected_sv}")
                        if int(mrow["user_version"]) != expected_uv:
                            errors.append(
                                f"meta_user_version_mismatch:got={mrow['user_version']},expected={expected_uv}"
                            )
                        elif actual_uv in _USER_VERSION_SQL and any(
                            str(r["store_name"]) != store_name
                            and str(r["store_name"]) in STORE_SCHEMA_CONTRACTS
                            and int(r["user_version"]) == actual_uv
                            for r in all_meta
                        ):
                            coexist_uv_ok = True
                if actual_uv != 0 and actual_uv != expected_uv and not coexist_uv_ok:
                    errors.append(f"user_version_mismatch:got={actual_uv},expected={expected_uv}")
                if store_name == "journal" and "events" in present and {
                    "task_id",
                    "sequence_number",
                    "prev_hash",
                    "event_hash",
                }.issubset({str(r[1]) for r in conn.execute("PRAGMA table_info(events)").fetchall()}):
                    ev_rows = conn.execute(
                        "SELECT task_id, sequence_number, prev_hash, event_hash FROM events ORDER BY task_id ASC, sequence_number ASC"
                    ).fetchall()
                    prev_by_task: Dict[str, str] = {}
                    for er in ev_rows:
                        tid = str(er["task_id"])
                        exp_prev = prev_by_task.get(tid, "GENESIS")
                        if str(er["prev_hash"]) != exp_prev:
                            errors.append(f"journal_chain_break:{tid}:seq={er['sequence_number']}")
                            break
                        prev_by_task[tid] = str(er["event_hash"])
    except (sqlite3.Error, OSError, ValueError) as exc:
        errors.append(f"{type(exc).__name__}:{exc}")
    return {
        "valid": len(errors) == 0,
        "store": store_name,
        "path": str(p),
        "exists": True,
        "authority": spec["authority"],
        "expected_schema_version": expected_sv,
        "expected_user_version": expected_uv,
        "user_version": actual_uv,
        "meta_schema_version": meta_sv,
        "integrity_check": integrity_status,
        "foreign_key_violations": fk_count,
        "missing_tables": missing_tables,
        "errors": errors,
        "is_authorization_grant": False,
    }


def audit_all_stores(
    store_paths: Dict[str, str | Path],
    *,
    ledger_path: str | Path | None = None,
    require_present: bool = False,
) -> Dict[str, Any]:
    """Audit all supplied canonical SQLite stores (and optional JSONL EvidenceLedger) read-only."""
    reports: Dict[str, Any] = {}
    failed: List[str] = []
    for sname, spath in store_paths.items():
        rep = audit_store_contract(sname, spath, require_present=require_present)
        reports[sname] = rep
        if not rep["valid"]:
            failed.append(sname)

    ledger_rep: Dict[str, Any] | None = None
    if ledger_path is not None and str(ledger_path).strip():
        from pathlib import Path

        lp = Path(ledger_path)
        if not lp.exists():
            ledger_rep = {
                "valid": not require_present,
                "exists": False,
                "path": str(lp),
                "message": "missing_ledger",
            }
        else:
            scripts_root = str(Path(__file__).resolve().parent)
            if scripts_root not in sys.path:
                sys.path.insert(0, scripts_root)
            from omega.evidence_ledger import EvidenceLedger

            ok_l, msg_l = EvidenceLedger(lp).verify_integrity()
            ledger_rep = {
                "valid": bool(ok_l),
                "exists": True,
                "path": str(lp),
                "message": msg_l,
            }
        if not ledger_rep["valid"]:
            failed.append("evidence_ledger")

    return {
        "valid": len(failed) == 0,
        "platform_contract_version": PLATFORM_CONTRACT_VERSION,
        "stores_checked": len(reports),
        "failed_stores": failed,
        "stores": reports,
        "ledger": ledger_rep,
        "is_authorization_grant": False,
    }


def ensure_private_dir(path: str | Path) -> Path:
    """Create directory if missing and enforce strict 0700 permissions."""
    from pathlib import Path

    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p, 0o700)
    except OSError:
        pass
    return p


def ensure_private_file(path: str | Path) -> Path:
    """Enforce strict 0600 permissions on an existing file path."""
    from pathlib import Path

    p = Path(path)
    if p.is_symlink():
        raise PermissionError(f"private_file_symlink_forbidden:{p}")
    if p.exists():
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
    return p


def validate_safe_store_path(
    path: str | Path,
    *,
    label: str = "path",
    check_sensitive: bool = True,
) -> Path:
    """Validate a store/file path against empty, secret, symlink, and sensitive directory targets."""
    from pathlib import Path

    raw = str(path).strip()
    if not raw:
        raise ValueError(f"{label}_empty")
    p = Path(raw)
    if p.is_symlink() or p.parent.is_symlink():
        raise ValueError(f"{label}_symlink_forbidden:{p}")
    if check_sensitive and (any_secret_text(raw) or is_sensitive_workspace_cwd(p)):
        raise ValueError(f"{label}_sensitive_path_forbidden")
    return p


def db_exists_or_reject_symlink(db_path: str | Path, *, check_sensitive: bool = False) -> bool:
    """Return True if db_path exists; reject symlinks (including dangling ones) before checking existence."""
    raw = str(db_path)
    if not raw.strip():
        raise ValueError("db_path_empty")
    if os.path.islink(raw):
        raise ValueError(f"db_path_symlink_forbidden:{db_path}")
    if check_sensitive:
        validate_safe_store_path(raw, label="db_path", check_sensitive=True)
    return os.path.exists(raw)


def _chmod_db_files(db_path: Path | str) -> None:
    """Ensure SQLite database and optional WAL/SHM sidecars retain 0600 mode."""
    base = str(db_path)
    for p in (base, f"{base}-wal", f"{base}-shm"):
        if os.path.islink(p):
            raise OSError(f"db_sidecar_symlink_forbidden:{p}")
        if os.path.exists(p):
            try:
                os.chmod(p, 0o600)
            except OSError:
                pass


@lru_cache(maxsize=32)
def _extract_create_only_objects(schema_sql: str) -> frozenset[str] | None:
    """Return expected SQLite object names if schema_sql contains only CREATE IF NOT EXISTS statements."""
    import re

    stmt_re = re.compile(
        r"^\s*CREATE\s+(?:VIRTUAL\s+)?(?:TABLE|UNIQUE\s+INDEX|INDEX)\s+IF\s+NOT\s+EXISTS\s+[\"`]?([A-Za-z_][A-Za-z0-9_]*)[\"`]?\b",
        re.IGNORECASE,
    )
    names: List[str] = []
    for raw_stmt in schema_sql.split(";"):
        cleaned = "\n".join(
            ln for ln in raw_stmt.splitlines() if not ln.lstrip().startswith("--")
        ).strip()
        if not cleaned:
            continue
        m = stmt_re.match(cleaned)
        if not m:
            return None
        names.append(m.group(1))
    return frozenset(names)


def connect_rw(
    db_path: Path,
    schema_sql: str = "",
    post_init: Callable[[sqlite3.Connection], None] | None = None,
    *,
    foreign_keys: bool = True,
) -> sqlite3.Connection:
    """Open private (0700/0600) WAL SQLite connection and initialize idempotent schema/indexes."""
    from pathlib import Path
    import sqlite3

    db_path = Path(db_path)
    if db_path.is_symlink() or os.path.islink(f"{db_path}-wal") or os.path.islink(f"{db_path}-shm"):
        raise sqlite3.DatabaseError(f"db_path_symlink_forbidden:{db_path}")
    db_existed = os.path.exists(str(db_path))
    if db_existed and not os.path.isfile(str(db_path)):
        raise sqlite3.DatabaseError(f"db_path_not_regular_file:{db_path}")
    ensure_private_dir(db_path.parent)
    conn = sqlite3.connect(str(db_path), timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    _chmod_db_files(db_path)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        if not db_existed or str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
            conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON" if foreign_keys else "PRAGMA foreign_keys=OFF")
        if schema_sql:
            skip_ddl = False
            if db_existed:
                expected_objs = _extract_create_only_objects(schema_sql)
                if expected_objs:
                    present_objs = {
                        str(r[0])
                        for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'index')").fetchall()
                    }
                    skip_ddl = expected_objs.issubset(present_objs)
            if not skip_ddl:
                conn.executescript(schema_sql)
        if post_init is not None:
            post_init(conn)
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
    except (sqlite3.Error, OSError, ValueError, RuntimeError):
        conn.close()
        raise
    _chmod_db_files(db_path)
    return conn


def connect_ro(db_path: Path) -> sqlite3.Connection | None:
    """Open existing SQLite file strictly read-only without creating missing DB files or sidecars."""
    if os.path.islink(str(db_path)):
        import sqlite3

        raise sqlite3.DatabaseError(f"db_path_symlink_forbidden:{db_path}")
    if not os.path.exists(str(db_path)):
        return None
    if not os.path.isfile(str(db_path)):
        import sqlite3

        raise sqlite3.DatabaseError(f"db_path_not_regular_file:{db_path}")
    from pathlib import Path
    import sqlite3

    p = Path(db_path)
    wal_p = Path(f"{p}-wal")
    parent_writable = os.access(str(p.parent), os.W_OK)
    wal_empty_or_absent = (not wal_p.exists()) or wal_p.stat().st_size == 0
    uri = f"{p.resolve().as_uri()}?mode=ro&immutable=1" if (not parent_writable and wal_empty_or_absent) else f"{p.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def load_sibling_module(mod_name: str, filename: str, base_dir: Path | None = None) -> Any:
    """Load a sibling CLI/script module once and cache in sys.modules."""
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    import importlib.util
    from pathlib import Path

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
def closing_conn(conn: sqlite3.Connection | None) -> Iterator[sqlite3.Connection | None]:
    """Ensure SQLite connection closes even on exceptions or early returns."""
    try:
        yield conn
    finally:
        if conn is not None:
            conn.close()


@contextmanager
def immediate_tx(conn: Any) -> Iterator[Any]:
    """Execute an atomic BEGIN IMMEDIATE transaction with explicit COMMIT and ROLLBACK on error."""
    import sqlite3

    conn.execute("BEGIN IMMEDIATE")
    committed = False
    try:
        yield conn
        if getattr(conn, "in_transaction", False):
            conn.execute("COMMIT")
        committed = True
    finally:
        if not committed and getattr(conn, "in_transaction", False):
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass


@contextmanager
def closing_rw(
    db_path: Path,
    schema_sql: str = "",
    post_init: Callable[[sqlite3.Connection], None] | None = None,
    *,
    foreign_keys: bool = True,
) -> Iterator[sqlite3.Connection]:
    """Open private WAL 0700/0600 SQLite connection and guarantee close on exit or error."""
    conn = connect_rw(db_path, schema_sql, post_init=post_init, foreign_keys=foreign_keys)
    try:
        yield conn
    finally:
        try:
            _chmod_db_files(db_path)
        finally:
            conn.close()


@contextmanager
def closing_ro(db_path: Path) -> Iterator[sqlite3.Connection | None]:
    """Open existing SQLite file strictly read-only (never creating missing DBs) and guarantee close."""
    conn = connect_ro(db_path)
    if conn is None:
        yield None
        return
    try:
        yield conn
    finally:
        conn.close()


def attach_output_flags(parser: argparse.ArgumentParser, include_format: bool = True) -> None:
    """Attach -c/--compact (and optionally --format json|human) recursively across subparsers."""
    from cli_lazy import attach_output_flags as _attach

    _attach(parser, include_format=include_format)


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


def _emit_spoof_rejected(schema_version: str) -> int:
    print(
        json.dumps(
            {
                "schema_version": schema_version,
                "valid": False,
                "error": "authorization_grant_spoof_rejected",
                "is_authorization_grant": False,
            },
            separators=(",", ":"),
        )
    )
    return 1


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
    if not compact_mode and format_mode == "json" and isinstance(payload, dict):
        if bool(payload.get("is_authorization_grant")):
            return _emit_spoof_rejected(schema_version)
        out = dict(payload)
        out["schema_version"] = schema_version
        out["is_authorization_grant"] = False
        try:
            serialized = json.dumps(out, separators=(",", ":"), allow_nan=False)
        except ValueError as exc:
            print(
                json.dumps(
                    {"schema_version": schema_version, "error": f"non_finite_output:{exc}", "is_authorization_grant": False},
                    separators=(",", ":"),
                )
            )
            return 1
        if '"is_authorization_grant"' in serialized and has_auth_grant_spoof(payload):
            return _emit_spoof_rejected(schema_version)
        print(serialized)
        return code
    if has_auth_grant_spoof(payload):
        return _emit_spoof_rejected(schema_version)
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
    out["is_authorization_grant"] = False
    if format_mode == "human":
        try:
            human_lines: List[str] = []
            for k, v in out.items():
                if isinstance(v, (dict, list, tuple)):
                    human_lines.append(f"{k}: {json.dumps(v, separators=(',', ':'), allow_nan=False)}")
                elif isinstance(v, float) and not math.isfinite(v):
                    raise ValueError(f"Out of range float values are not JSON compliant: {v}")
                else:
                    human_lines.append(f"{k}: {v}")
        except ValueError as exc:
            print(
                json.dumps(
                    {"schema_version": schema_version, "error": f"non_finite_output:{exc}", "is_authorization_grant": False},
                    separators=(",", ":"),
                )
            )
            return 1
        print("\n".join(human_lines))
        return code
    try:
        print(json.dumps(out, separators=(",", ":"), allow_nan=False))
    except ValueError as exc:
        print(
            json.dumps(
                {"schema_version": schema_version, "error": f"non_finite_output:{exc}", "is_authorization_grant": False},
                separators=(",", ":"),
            )
        )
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
