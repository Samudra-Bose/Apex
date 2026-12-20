"""Lightweight fast-path kernel handlers (`fsm`, `auth-fsm`, `contract`, `policy-matrix`)."""

from __future__ import annotations

import os

TYPE_CHECKING = False
if TYPE_CHECKING:
    import argparse
    from typing import Any, Dict, List

from kernel.fsm_defs import AUTH_TRANSITIONS, TASK_TRANSITIONS

_FAST_SCHEMA_VERSION = "7.0"
_FAST_COMPACT = False
_FAST_FORMAT = "json"


def set_fast_emit_mode(compact: bool, fmt: str = "json") -> None:
    """Sync CLI -c/--format flags onto fast-path kernel emitter."""
    global _FAST_COMPACT, _FAST_FORMAT
    _FAST_COMPACT = bool(compact)
    _FAST_FORMAT = str(fmt or "json")


def _fast_emit(payload: Dict[str, Any], code: int = 0) -> int:
    if _FAST_FORMAT == "json":
        import json

        if "is_authorization_grant" in repr(payload):
            from apex_common import has_auth_grant_spoof

            if has_auth_grant_spoof(payload):
                print(
                    json.dumps(
                        {"schema_version": _FAST_SCHEMA_VERSION, "valid": False, "error": "authorization_grant_spoof_rejected", "is_authorization_grant": False},
                        separators=(",", ":"),
                    )
                )
                return 1
        if _FAST_COMPACT:
            drops = ("schema_version", "available_reasoning_modes", "available_profiles", "assumptions", "limitations", "provenance", "never_discards_verification_evidence", "token_counts_are_estimates", "estimates_only")
            keeps = ("valid", "authorized", "error", "verification_gate", "selected_modes")
            out = {
                k: v for k, v in payload.items()
                if k not in drops and (k in keeps or v not in (None, "", [], {}))
            }
        else:
            out = dict(payload)
            out["schema_version"] = _FAST_SCHEMA_VERSION
        out["is_authorization_grant"] = False
        try:
            print(json.dumps(out, separators=(",", ":"), allow_nan=False))
        except ValueError as exc:
            print(json.dumps({"schema_version": _FAST_SCHEMA_VERSION, "error": f"non_finite_output:{exc}", "is_authorization_grant": False}, separators=(",", ":")))
            return 1
        return code
    from kernel.common_ops import _emit, set_emit_mode

    set_emit_mode(_FAST_COMPACT, _FAST_FORMAT)
    return _emit(payload, code)


def _fast_git_state(root_s: str) -> Dict[str, Any]:
    if not os.environ.get("GIT_DIR"):
        cur = os.path.abspath(root_s)
        found = False
        while True:
            if os.path.exists(os.path.join(cur, ".git")):
                found = True
                break
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
        if not found:
            return {"git": False, "branch": None, "head": None, "dirty_count": 0, "dirty_files": [], "digests": {}}
    from kernel.common_ops import _git_state

    return _git_state(root_s)


def cmd_fsm(args: argparse.Namespace) -> int:
    """Validate Task Lifecycle transition without mutating state."""
    allowed = TASK_TRANSITIONS.get(args.current, set())
    if args.next not in allowed:
        return _fast_emit(
            {
                "valid": False,
                "from": args.current,
                "to": args.next,
                "allowed": sorted(allowed),
                "reason": "invalid_task_transition",
            },
            1,
        )
    if args.next in ("PAUSED", "BLOCKED", "FAILED", "CANCELLED") and args.reason == "unspecified":
        return _fast_emit({"valid": False, "reason": "exceptional_transition_requires_reason"}, 1)
    if args.next == "COMPLETED":
        missing = [
            k
            for k, ok in (
                ("criteria_met", args.criteria_met),
                ("evidence_verified", args.evidence_verified),
                ("blockers_clear", args.blockers_clear),
            )
            if not ok
        ]
        if missing:
            return _fast_emit({"valid": False, "from": args.current, "to": "COMPLETED", "missing": missing}, 1)
    return _fast_emit({"valid": True, "from": args.current, "to": args.next, "reason": args.reason}, 0)


def cmd_auth_fsm(args: argparse.Namespace) -> int:
    """Validate Operation Authorization transition (non-enforcing)."""
    import hashlib

    allowed = AUTH_TRANSITIONS.get(args.current, set())
    digest = hashlib.sha256(f"{args.operation}:{args.target}:{args.scope}".encode()).hexdigest()[:16]
    if args.next not in allowed:
        return _fast_emit(
            {
                "valid": False,
                "from": args.current,
                "to": args.next,
                "allowed": sorted(allowed),
                "reason": "invalid_auth_transition_or_replay",
            },
            1,
        )
    if args.approved_digest and args.approved_digest != digest:
        return _fast_emit(
            {
                "valid": False,
                "reason": "operation_changed_after_approval",
                "expected_digest": args.approved_digest,
                "actual_digest": digest,
            },
            1,
        )
    return _fast_emit(
        {
            "valid": True,
            "enforcement": "native_antigravity_permissions_authoritative",
            "from": args.current,
            "to": args.next,
            "operation_digest": digest,
        },
        0,
    )


def cmd_contract(args: argparse.Namespace) -> int:
    """Compile a versioned TaskSpec JSON cleanly without eager module overhead."""
    raw_arg = str(args.dir).rstrip("/\\") or str(args.dir)
    if os.path.islink(raw_arg):
        return _fast_emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    root = os.path.abspath(args.dir)
    low = root.replace("\\", "/").lower().rstrip("/") or "/"
    if low in ("/", "/etc", "/private/etc", "/root", "/var/lib") or any(
        low.startswith(p) for p in ("/etc/", "/private/etc/", "/root/", "/var/lib/")
    ):
        return _fast_emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    if not os.path.isdir(root):
        return _fast_emit({"error": f"directory not found: {root}"}, 1)
    if not args.objective.strip():
        return _fast_emit({"error": "malformed_taskspec: empty objective"}, 1)
    if any(tok in args.dir.lower() for tok in (".ssh", ".gnupg", ".aws", "secret", "token", "password", "api_key")):
        from apex_common import is_sensitive_workspace_cwd

        if is_sensitive_workspace_cwd(args.dir):
            return _fast_emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    else:
        home_r = os.path.realpath(os.path.expanduser("~")).lower().rstrip("/")
        r_low = os.path.realpath(root).lower().rstrip("/") or "/"
        if r_low in ("/", "/etc", "/private/etc", "/root", "/var/lib") or any(
            r_low.startswith(p) for p in ("/etc/", "/private/etc/", "/root/", "/var/lib/")
        ) or any(r_low == f"{home_r}/{c}" or r_low.startswith(f"{home_r}/{c}/") for c in (".ssh", ".gnupg", ".aws")):
            return _fast_emit({"valid": False, "error": "dir_sensitive_or_symlink_forbidden"}, 1)
    rules = [f for f in ("GEMINI.md", "AGENTS.md", "README.md", ".agents/rules") if os.path.exists(os.path.join(root, f))]
    manifests = [
        f
        for f in ("package.json", "pnpm-workspace.yaml", "tsconfig.json", "pyproject.toml", "Cargo.toml", "go.mod", "Makefile")
        if os.path.exists(os.path.join(root, f))
    ]
    deliverables = [x.strip() for x in args.deliverables.split(",") if x.strip()] if args.deliverables else []
    non_goals = [x.strip() for x in args.non_goals.split(",") if x.strip()] if args.non_goals else ["Unrelated refactoring", "Unsanctioned global/dep changes"]
    contradictions: List[str] = []
    overlap = sorted(set(d.lower() for d in deliverables) & set(n.lower() for n in non_goals))
    if overlap:
        contradictions.append(f"deliverable_in_non_goals:{','.join(overlap)}")
    if args.risk == "R3" and args.tier == "Direct":
        contradictions.append("tier_mismatch:R3_high_risk_cannot_use_Direct_tier")
    return _fast_emit(
        {
            "task_id": args.task_id or os.urandom(6).hex(),
            "objective": args.objective,
            "deliverables": deliverables,
            "hard_constraints": [
                "Authorization > Security > Correctness > User Objective > Reliability > Efficiency",
                "Preserve existing user work and project boundaries",
                *([f"Respect local rules: {', '.join(rules)}"] if rules else []),
            ],
            "preferences": ["Minimize tokens, context, and tool calls"],
            "non_goals": non_goals,
            "project_boundaries": {"root": root, "manifests": manifests, "rules": rules, "vcs": _fast_git_state(root)},
            "assumptions": [],
            "uncertainty_register": ["Semantic contradictions require AI-assisted review with explicit uncertainty"],
            "structural_contradictions": contradictions,
            "risk_classification": args.risk,
            "dependencies": [],
            "acceptance_criteria": [],
            "verification_plan": ["V0-V1"] if args.tier in ("Direct", "Focused") else ["V0-V4"],
            "resource_profile": args.tier,
            "stop_conditions": ["Acceptance criteria satisfied with verified evidence"],
        },
        1 if contradictions else 0,
    )


def cmd_policy_matrix(_args: argparse.Namespace) -> int:
    """Print enforcement vs validation coverage matrix."""
    return _fast_emit(
        {
            "native_permissions_control": ["tool_execution_approval", "filesystem_write_prompts", "sandbox_boundaries"],
            "skill_local_governance": [
                "manual_skill_invocation_only (/apex-infinity)",
                "zero_global_hooks_or_asos_dependency",
                "deterministic_schema_fsm_auth_tx_lease_gateway_checks",
            ],
            "kernel_validates_records_only": ["task_fsm", "auth_fsm", "taskspec", "tx_digests", "assurance_cases", "promotion_gate"],
            "not_covered_by_kernel": ["direct_host_tool_calls_bypassing_scripts", "external_browser_side_effects"],
            "depends_on_asos": False,
        },
        0,
    )
