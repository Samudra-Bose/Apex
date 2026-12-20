"""Stack-aware deterministic verification adapter for APEX INFINITY Ω.

Supports dry-run planning by default and bounded execution with failure_kind
classification and next_action recovery hints.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

from .contracts import ExecutionScope, VerificationResult


def _node_pm(root: Path) -> str:
    for lf, pm in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun"), ("bun.lock", "bun")):
        if (root / lf).is_file() and shutil.which(pm):
            return pm
    return "npm"


def plan_verification(cwd: str | Path) -> List[Dict[str, Any]]:
    root = Path(cwd).resolve()
    commands: List[Dict[str, Any]] = []

    if (root / "package.json").is_file() and shutil.which("npm"):
        try:
            pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
            scripts = pkg.get("scripts", {})
            pm = _node_pm(root)
            for key in ("typecheck", "lint", "test", "build"):
                if key in scripts:
                    commands.append({"name": f"node_{key}", "cmd": [pm, "run", key], "timeout_s": 120})
        except (OSError, json.JSONDecodeError):
            pass

    if (root / "pyproject.toml").is_file() or (root / "tests").is_dir() or list(root.glob("test_*.py")):
        if shutil.which("pytest"):
            commands.append({"name": "python_pytest", "cmd": ["pytest", "-q"], "timeout_s": 120})

    if (root / "Cargo.toml").is_file() and shutil.which("cargo"):
        commands.append({"name": "rust_cargo_test", "cmd": ["cargo", "test", "--quiet"], "timeout_s": 180})

    if (root / "go.mod").is_file() and shutil.which("go"):
        commands.append({"name": "go_test", "cmd": ["go", "test", "./..."], "timeout_s": 120})

    return commands


def classify_failure(name: str, output: str) -> tuple[str, str]:
    low = output.lower()
    if "modulenotfounderror" in low or "cannot find module" in low:
        return "missing_dependency", "Inspect lockfile and missing module import before retrying."
    if "syntaxerror" in low or "tsc" in low or "typeerror" in low:
        return "type_or_syntax_error", "Fix reported type/syntax error at the cited file and line."
    if "assert" in low or "failed" in low:
        return "test_assertion_failure", "Inspect failing assertion and fix root cause."
    return f"{name}_failed", "Inspect bounded command output and address root cause."


def run_verification(cwd: str | Path, execute: bool = False) -> VerificationResult:
    root = Path(cwd).resolve()
    planned = plan_verification(root)
    if not execute:
        return VerificationResult(
            passed=True,
            scope=ExecutionScope.READ_ONLY,
            checks_run=[c["name"] for c in planned],
            failure_kind="none",
            next_action="dry_run_plan_only",
            evidence={"planned_commands": planned, "executed": False},
        )

    ran: List[str] = []
    for item in planned:
        ran.append(item["name"])
        try:
            proc = subprocess.run(
                item["cmd"],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=item["timeout_s"],
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return VerificationResult(
                passed=False,
                scope=ExecutionScope.VALIDATION,
                checks_run=ran,
                failure_kind="execution_timeout_or_error",
                next_action=f"Check command availability/timeout: {exc}",
                evidence={"command": item["cmd"]},
            )
        if proc.returncode != 0:
            combined = (proc.stdout + "\n" + proc.stderr)[-1200:]
            fk, na = classify_failure(item["name"], combined)
            return VerificationResult(
                passed=False,
                scope=ExecutionScope.VALIDATION,
                checks_run=ran,
                failure_kind=fk,
                next_action=na,
                evidence={"command": item["cmd"], "returncode": proc.returncode, "tail": combined},
            )

    return VerificationResult(
        passed=True,
        scope=ExecutionScope.VALIDATION,
        checks_run=ran,
        failure_kind="none",
        next_action="complete",
        evidence={"executed": True, "count": len(ran)},
    )
