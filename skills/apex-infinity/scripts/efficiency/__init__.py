"""APEX INFINITY V6 — Cognitive Efficiency & Token Intelligence Engine (CETIE, stdlib only)."""

from __future__ import annotations

import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    import argparse
    from typing import Any, Dict

_SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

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


def finite_float(obj: Dict[str, Any], key: str, default: float) -> float:
    from apex_common import finite_float as _ff

    return _ff(obj, key, default)


def strict_bool(obj: Dict[str, Any], key: str, default: bool) -> bool:
    from apex_common import strict_bool as _sb

    return _sb(obj, key, default)


def loads_strict(raw: str, label: str = "JSON") -> Any:
    from apex_common import loads_strict_json

    return loads_strict_json(raw, label=label)


def attach_compact_flag(parser: argparse.ArgumentParser) -> None:
    """Attach -c/--compact and --format recursively across subparsers."""
    from cli_lazy import attach_output_flags

    attach_output_flags(parser, include_format=True)


def compact_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Compact payload for CETIE output."""
    from apex_common import compact_payload as _common_compact_payload

    return _common_compact_payload(payload, drop_keys=_COMPACT_DROP_KEYS, keep_empty=_COMPACT_KEEP_EMPTY)


def emit(payload: Dict[str, Any], code: int = 0) -> int:
    """Emit formatted CETIE JSON/human response."""
    if not _COMPACT_MODE and _FORMAT_MODE == "json":
        import json

        if "is_authorization_grant" in repr(payload):
            from apex_common import has_auth_grant_spoof

            if has_auth_grant_spoof(payload):
                print(
                    json.dumps(
                        {"schema_version": SCHEMA_VERSION, "valid": False, "error": "authorization_grant_spoof_rejected", "is_authorization_grant": False},
                        separators=(",", ":"),
                    )
                )
                return 1
        out = dict(payload)
        out["schema_version"] = SCHEMA_VERSION
        out["is_authorization_grant"] = False
        try:
            print(json.dumps(out, separators=(",", ":"), allow_nan=False))
        except ValueError as exc:
            print(json.dumps({"schema_version": SCHEMA_VERSION, "error": f"non_finite_output:{exc}", "is_authorization_grant": False}, separators=(",", ":")))
            return 1
        return code
    from apex_common import emit_json

    return emit_json(
        payload,
        code,
        schema_version=SCHEMA_VERSION,
        compact_mode=_COMPACT_MODE,
        format_mode=_FORMAT_MODE,
        drop_keys=_COMPACT_DROP_KEYS,
        keep_empty=_COMPACT_KEEP_EMPTY,
    )
