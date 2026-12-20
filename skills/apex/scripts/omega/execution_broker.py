"""Stage 4 Unified ExecutionBroker for APEX INFINITY Ω.

Enforces REQUESTED -> AUTHORIZED -> EXECUTED -> VERIFIED with:
- Structured argv only (shell=False always)
- Allowlisted executables
- Canonical working directory validation
- Policy & R2/R3 authorization gates
- Bounded output capture, timeouts, and optional EvidenceLedger recording
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from apex_common import is_sensitive_workspace_cwd  # noqa: E402
from .cognitive_contracts import BrokerPhase, ExecutionBrokerRequest, ExecutionBrokerResult
from .csr_models import AuthorizationGrant
from .evidence_ledger import EvidenceLedger
from .registry import CapabilityRegistry

ALLOWLISTED_EXECUTABLES = frozenset(
    {"python3", "pytest", "node", "npm", "pnpm", "yarn", "bun", "git", "cargo", "go", "bash"}
)
BLOCKED_SUBSTRINGS = ("--force", "reset --hard", "sudo ", "rm -rf /", "shell=True", "shutil.rmtree('/'")
_PERM_RANK: Dict[str, int] = {
    "read_only": 0,
    "workspace_read": 1,
    "validation": 1,
    "workspace_read_and_test": 1,
    "execution": 2,
    "workspace_write": 2,
    "network": 3,
    "admin": 4,
}
_SHELL_EXECUTABLES = frozenset({"bash", "sh", "zsh"})
_INLINE_CODE_FLAGS = frozenset({"-c", "-e", "--eval"})
_TRUSTED_BIN_PREFIXES = ("/usr/bin/", "/bin/", "/usr/local/bin/", "/opt/", "/nix/store/")


def _is_trusted_resolved_exe(exe_name: str, resolved_exe: Path, wd: Path) -> bool:
    sys_py = Path(sys.executable).resolve()
    if resolved_exe == sys_py:
        return True
    resolved_str = str(resolved_exe)
    try:
        if resolved_exe.is_relative_to(wd):
            return False
    except (OSError, ValueError):
        return False
    if resolved_str.startswith(("/tmp/", "/var/tmp/", "/dev/shm/")):
        return False
    which_hit = shutil.which(exe_name)
    if which_hit:
        try:
            which_resolved = Path(which_hit).resolve()
            if resolved_exe == which_resolved and not str(which_resolved).startswith(("/tmp/", "/var/tmp/", "/dev/shm/")):
                return True
        except (OSError, RuntimeError, ValueError):
            pass
    return resolved_str.startswith(_TRUSTED_BIN_PREFIXES)


class ExecutionBroker:
    """Authoritative controlled execution broker."""

    def __init__(
        self,
        registry: Optional[CapabilityRegistry] = None,
        ledger: Optional[EvidenceLedger] = None,
    ) -> None:
        self.registry = registry or CapabilityRegistry()
        self.ledger = ledger

    def execute(
        self,
        req: ExecutionBrokerRequest,
        *,
        task_id: str = "",
        authorized: bool = False,
        grant: Optional[AuthorizationGrant] = None,
    ) -> ExecutionBrokerResult:
        exec_id = f"bexec_{uuid.uuid4().hex[:12]}"
        ok, reason = req.validate()
        if not ok:
            return ExecutionBrokerResult(
                execution_id=exec_id,
                status="blocked",
                exit_code=2,
                error_classification=reason,
                phase=BrokerPhase.REQUESTED,
            )

        def _block(err: str, code: int = 1) -> ExecutionBrokerResult:
            return ExecutionBrokerResult(
                execution_id=exec_id,
                status="blocked",
                exit_code=code,
                error_classification=err,
                phase=BrokerPhase.REQUESTED,
            )

        auth_bool = authorized is True
        if grant is not None:
            g_ok, g_reason = grant.validate_for(
                task_id=task_id,
                capability_id=req.capability_id,
                argv=req.argv,
                risk_class=req.risk_class,
                scope=req.scope,
            )
            if not g_ok:
                return _block(g_reason)
            auth_bool = True
        elif req.risk_class in ("R2", "R3") and not auth_bool:
            return _block("r2_r3_requires_explicit_authorization")

        cap_entry = self.registry.get(req.capability_id) if req.capability_id else None
        if req.capability_id and cap_entry is None:
            return _block(f"unregistered_capability:{req.capability_id}")

        if cap_entry is not None:
            req_rank = _PERM_RANK.get(req.requested_permissions)
            cap_rank = _PERM_RANK.get(cap_entry.required_permissions)
            if req_rank is None or cap_rank is None:
                return _block("unknown_permission_level")
            if req_rank > cap_rank:
                return _block(
                    f"requested_permission_exceeds_capability:{req.requested_permissions}>{cap_entry.required_permissions}"
                )
            if cap_entry.required_permissions in ("workspace_write", "network", "admin"):
                if req_rank < cap_rank:
                    return _block(
                        f"capability_permission_mismatch:{req.requested_permissions}<{cap_entry.required_permissions}"
                    )
                if req.risk_class not in ("R2", "R3") or not auth_bool:
                    return _block("privileged_capability_requires_authorized_r2_r3")

        raw_exe = str(req.argv[0])
        exe = Path(raw_exe).name
        if exe not in ALLOWLISTED_EXECUTABLES:
            return _block(f"executable_not_allowlisted:{exe}")

        has_inline_flag = any(a in _INLINE_CODE_FLAGS for a in req.argv[1:])
        if exe in _SHELL_EXECUTABLES and (has_inline_flag or req.risk_class not in ("R2", "R3") or not auth_bool):
            return _block("shell_execution_requires_authorized_r2_r3")
        if has_inline_flag and req.risk_class == "R0" and not auth_bool:
            return _block("r0_inline_execution_requires_authorization")

        joined = " ".join(req.argv)
        if any(b in joined for b in BLOCKED_SUBSTRINGS):
            return _block("policy_blocked_argument")

        raw_wd = Path(req.working_dir)
        if raw_wd.is_symlink() or is_sensitive_workspace_cwd(raw_wd):
            return _block(f"sensitive_or_symlink_working_dir:{raw_wd}")
        try:
            wd = raw_wd.resolve()
        except (OSError, RuntimeError, ValueError):
            return _block(f"invalid_working_dir:{raw_wd}")
        if not wd.is_dir() or is_sensitive_workspace_cwd(wd):
            return _block(f"invalid_working_dir:{wd}")

        if grant is not None and grant.target_scope.startswith("/"):
            try:
                scope_root = Path(grant.target_scope).resolve()
                if not wd.is_relative_to(scope_root):
                    return _block("grant_working_dir_outside_target_scope")
            except (OSError, RuntimeError, ValueError):
                return _block("grant_target_scope_invalid")

        has_sep = ("/" in raw_exe) or ("\\" in raw_exe) or (os.sep in raw_exe)
        if has_sep:
            exe_path = Path(raw_exe)
            if not exe_path.is_file():
                return ExecutionBrokerResult(
                    execution_id=exec_id,
                    status="failed",
                    exit_code=127,
                    error_classification=f"executable_missing:{req.argv[0]}",
                    phase=BrokerPhase.AUTHORIZED,
                )
            try:
                resolved_exe = exe_path.resolve()
            except (OSError, RuntimeError, ValueError):
                return _block(f"untrusted_executable_path:{raw_exe}")
        else:
            located = shutil.which(raw_exe)
            if not located:
                return ExecutionBrokerResult(
                    execution_id=exec_id,
                    status="failed",
                    exit_code=127,
                    error_classification=f"executable_missing:{req.argv[0]}",
                    phase=BrokerPhase.AUTHORIZED,
                )
            resolved_exe = Path(located).resolve()

        if not _is_trusted_resolved_exe(exe, resolved_exe, wd):
            return _block(f"untrusted_executable_path:{raw_exe}")

        exec_argv: List[str] = [str(resolved_exe)] + list(req.argv[1:])

        try:
            proc = subprocess.run(
                exec_argv,
                cwd=str(wd),
                shell=False,
                capture_output=True,
                text=True,
                timeout=req.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return ExecutionBrokerResult(
                execution_id=exec_id,
                status="failed",
                exit_code=124,
                error_classification="execution_timeout",
                phase=BrokerPhase.EXECUTED,
            )

        if grant is not None:
            grant.executions_used += 1
        tail = (proc.stdout + "\n" + proc.stderr).strip()[-1200:]
        status = "success" if proc.returncode == 0 else "failed"
        res = ExecutionBrokerResult(
            execution_id=exec_id,
            status=status,
            exit_code=proc.returncode,
            output_ref=tail[:200],
            side_effect_summary=req.expected_side_effects,
            error_classification="none" if proc.returncode == 0 else "nonzero_exit",
            audit_ref=f"broker:{req.operation_id}",
            verification_passed=(proc.returncode == 0),
            phase=BrokerPhase.VERIFIED if proc.returncode == 0 else BrokerPhase.EXECUTED,
        )
        if self.ledger and task_id:
            self.ledger.append(
                task_id=task_id,
                event_type="broker_execution",
                execution_id=exec_id,
                artifact_ref=res.audit_ref,
                payload={"capability_id": req.capability_id, "status": status, "exit_code": proc.returncode},
            )
        return res
