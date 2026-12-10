"""Shared strict stdlib validators for APEX INFINITY V11+ modules (delegates to apex_common)."""

from __future__ import annotations

from pathlib import Path
import sys

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (  # noqa: E402,F401
    COMMON_SECRET_PATTERNS as _COMMON_SECRET_PATTERNS,
    any_secret_text,
    finite_float,
    has_secret_text,
    loads_strict_json,
    opt_str,
    req_str,
    strict_bool,
    strict_int,
)

__all__ = [
    "_COMMON_SECRET_PATTERNS",
    "any_secret_text",
    "finite_float",
    "has_secret_text",
    "loads_strict_json",
    "opt_str",
    "req_str",
    "strict_bool",
    "strict_int",
]
