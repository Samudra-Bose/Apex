"""APEX INFINITY V6 — Cognitive Efficiency & Token Intelligence Engine (CETIE, stdlib only)."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Dict

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (  # noqa: E402
    attach_output_flags,
    compact_payload as _common_compact_payload,
    emit_json,
    finite_float,
    loads_strict_json as loads_strict,
    strict_bool,
)

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"
_COMPACT_DROP_KEYS = frozenset({
    "schema_version", "available_profiles", "token_counts_are_estimates",
    "estimates_only", "never_discards_verification_evidence",
    "avoid_context_repetition", "avoid_fluff_intros",
    "never_drop_caveats_or_requested_content",
})
_COMPACT_KEEP_EMPTY = frozenset({"stop", "profile", "verification_gate", "error", "learning_status"})


def set_compact_mode(enabled: bool) -> None:
    """Toggle token-minimal compact output."""
    global _COMPACT_MODE
    _COMPACT_MODE = bool(enabled)


def set_format_mode(fmt: str) -> None:
    """Toggle output formatting ('json' or 'human')."""
    global _FORMAT_MODE
    _FORMAT_MODE = fmt if fmt in ("json", "human") else "json"


def attach_compact_flag(parser: argparse.ArgumentParser) -> None:
    """Attach -c/--compact and --format recursively across subparsers."""
    attach_output_flags(parser, include_format=True)


def compact_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Compact payload for CETIE output."""
    return _common_compact_payload(payload, drop_keys=_COMPACT_DROP_KEYS, keep_empty=_COMPACT_KEEP_EMPTY)


def emit(payload: Dict[str, Any], code: int = 0) -> int:
    """Emit formatted CETIE JSON/human response."""
    return emit_json(
        payload,
        code,
        schema_version=SCHEMA_VERSION,
        compact_mode=_COMPACT_MODE,
        format_mode=_FORMAT_MODE,
        drop_keys=_COMPACT_DROP_KEYS,
        keep_empty=_COMPACT_KEEP_EMPTY,
    )
