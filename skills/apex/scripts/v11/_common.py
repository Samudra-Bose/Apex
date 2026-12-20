"""Shared strict stdlib validators for APEX INFINITY V11+ modules (delegates to apex_common)."""

from __future__ import annotations

from pathlib import Path
import math
import sys
from typing import Any, Dict

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (  # noqa: E402,F401
    any_secret_text,
    finite_float,
    has_secret_text,
    loads_strict_json,
    opt_str,
    req_str,
    strict_bool,
    strict_int,
)

def __getattr__(name: str) -> object:
    if name == "_COMMON_SECRET_PATTERNS":
        import apex_common

        pats = apex_common.COMMON_SECRET_PATTERNS
        globals()["_COMMON_SECRET_PATTERNS"] = pats
        return pats
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

def parse_token_telemetry(
    spec: Dict[str, Any],
    *,
    parse_estimated: bool = True,
) -> tuple[int, int | None, int, bool]:
    """Validate strict byte vs metered actual_tokens vs heuristic estimated_tokens fields."""
    raw_bytes = spec.get("bytes_used", 0)
    if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
        raise ValueError("bytes_used must be a non-negative integer")
    raw_actual = spec.get("actual_tokens")
    if raw_actual is not None and (isinstance(raw_actual, bool) or not isinstance(raw_actual, int) or raw_actual < 0):
        raise ValueError("actual_tokens must be null or a non-negative integer")
    raw_est = spec.get("estimated_tokens") if parse_estimated else None
    if raw_est is not None:
        if isinstance(raw_est, bool) or not isinstance(raw_est, (int, float)):
            raise ValueError("estimated_tokens must be a finite non-negative number")
        try:
            est_f = float(raw_est)
        except OverflowError as exc:
            raise ValueError("estimated_tokens must be finite") from exc
        if not math.isfinite(est_f) or est_f < 0:
            raise ValueError("estimated_tokens must be finite >= 0")
        return raw_bytes, raw_actual, int(est_f), True
    est_tokens = max(0, (raw_bytes + 3) // 4) if raw_bytes > 0 else 0
    return raw_bytes, raw_actual, est_tokens, False


__all__ = [
    "_COMMON_SECRET_PATTERNS",
    "any_secret_text",
    "finite_float",
    "has_secret_text",
    "loads_strict_json",
    "opt_str",
    "parse_token_telemetry",
    "req_str",
    "strict_bool",
    "strict_int",
]
