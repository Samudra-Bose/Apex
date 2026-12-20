"""Read-only bounded environment & stack sensor for APEX INFINITY Ω.

Adapted from ASOS env-probe concepts with strict allowlists, short timeouts,
zero secret scanning, and zero home-directory traversal.
"""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List


ALLOWLISTED_BINS = ("python3", "node", "npm", "pnpm", "yarn", "bun", "git", "rg", "pytest", "cargo", "go")
LOCKFILES = ("package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod")


def _safe_git(cwd: Path, args: List[str]) -> str:
    try:
        p = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return p.stdout.strip() if p.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def build_probe(cwd: str | Path) -> Dict[str, Any]:
    root = Path(cwd).resolve()
    present_lockfiles = [lf for lf in LOCKFILES if (root / lf).is_file()]
    bins = {b: bool(shutil.which(b)) for b in ALLOWLISTED_BINS}

    stacks: List[str] = []
    if (root / "package.json").is_file():
        stacks.append("node")
        try:
            pkg = json.loads((root / "package.json").read_text(encoding="utf-8"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            if "react" in deps:
                stacks.append("frontend_react")
            if "vue" in deps or "nuxt" in deps:
                stacks.append("frontend_vue")
            if "svelte" in deps:
                stacks.append("frontend_svelte")
            if "tailwindcss" in deps:
                stacks.append("tailwind")
        except (OSError, json.JSONDecodeError):
            pass
    if (root / "pyproject.toml").is_file() or (root / "requirements.txt").is_file() or list(root.glob("*.py")):
        stacks.append("python")
    if (root / "Cargo.toml").is_file():
        stacks.append("rust")
    if (root / "go.mod").is_file():
        stacks.append("go")

    git_branch = _safe_git(root, ["branch", "--show-current"])
    git_dirty = bool(_safe_git(root, ["status", "--porcelain"]))

    return {
        "valid": True,
        "read_only": True,
        "cwd": str(root),
        "os": {"system": platform.system().lower(), "python": platform.python_version()},
        "git": {"is_repo": bool(git_branch or (root / ".git").exists()), "branch": git_branch, "dirty": git_dirty},
        "lockfiles": present_lockfiles,
        "stacks": sorted(set(stacks)),
        "binaries": bins,
    }
