"""Shared structural & authority security guards for V13 modules."""

from __future__ import annotations

import os
from typing import Any

_FORBIDDEN_AUTH_KEYS = ("can_expand_authority", "auto_apply", "override_security")


def has_forbidden_auth_flag(obj: Any) -> bool:
    """Recursively detect any authority-escalation or silent auto-apply override boolean."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _FORBIDDEN_AUTH_KEYS and v is True:
                return True
            if has_forbidden_auth_flag(v):
                return True
    elif isinstance(obj, list):
        return any(has_forbidden_auth_flag(item) for item in obj)
    return False


def norm_write_path(raw: str) -> str:
    """Normalize file/resource write scope path for strict single-writer conflict detection."""
    cleaned = raw.strip().replace("\\", "/")
    if not cleaned:
        return ""
    while cleaned.startswith("//"):
        cleaned = cleaned[1:]
    normed = os.path.normpath(cleaned).replace("\\", "/")
    if normed.startswith("//"):
        normed = "/" + normed.lstrip("/")
    while normed.startswith("./") and len(normed) > 2:
        normed = normed[2:]
    return normed.rstrip("/") or "/"


def paths_overlap(a: str, b: str) -> bool:
    """Return True if two normalized write paths represent equal, parent/child, or overlapping scopes."""
    if not a or not b:
        return False
    if (
        a == b
        or a in (".", "/", "..")
        or b in (".", "/", "..")
        or a.startswith("../")
        or b.startswith("../")
    ):
        return True
    return b.startswith(a + "/") or a.startswith(b + "/")
