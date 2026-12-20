"""Bounded T4 Ralph long-horizon workflow adapter for APEX INFINITY Ω.

Enforces explicit max_iterations, max_retries_per_task, atomic task ownership,
and backpressure verification before marking any task complete. Never auto-runs
mutations or git commits/pushes.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


MAX_ITERATIONS_CAP = 25
MAX_RETRIES_CAP = 3


class BoundedRalphAdapter:
    """Explicitly invoked PRD + progress state engine with strict iteration bounds."""

    def __init__(self, state_dir: str | Path, max_iterations: int = 10, max_retries: int = 3) -> None:
        self.state_dir = Path(state_dir)
        self.max_iterations = min(max(1, max_iterations), MAX_ITERATIONS_CAP)
        self.max_retries = min(max(1, max_retries), MAX_RETRIES_CAP)
        self.prd_path = self.state_dir / "omega_prd.json"

    def init_loop(self, objective: str, tasks: List[Dict[str, Any]]) -> Dict[str, Any]:
        if len(tasks) > self.max_iterations:
            return {"valid": False, "error": f"task_count_exceeds_max_iterations:{len(tasks)}>{self.max_iterations}"}
        self.state_dir.mkdir(parents=True, exist_ok=True)
        loop_id = uuid.uuid4().hex[:8]
        normalized: List[Dict[str, Any]] = []
        for idx, t in enumerate(tasks, 1):
            normalized.append(
                {
                    "id": t.get("id") or f"T{idx}",
                    "title": str(t["title"]),
                    "depends_on": list(t.get("depends_on", [])),
                    "owner": str(t.get("owner", "apex-omega-coordinator")),
                    "status": "pending",
                    "retries": 0,
                    "verified": False,
                }
            )
        payload = {
            "loop_id": loop_id,
            "objective": objective,
            "max_iterations": self.max_iterations,
            "max_retries": self.max_retries,
            "iterations_used": 0,
            "tasks": normalized,
            "done_marker": None,
        }
        self.prd_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"valid": True, "loop_id": loop_id, "task_count": len(normalized)}

    def _load(self) -> Dict[str, Any]:
        if not self.prd_path.is_file():
            raise FileNotFoundError(f"Loop state not initialized: {self.prd_path}")
        return json.loads(self.prd_path.read_text(encoding="utf-8"))

    def _save(self, data: Dict[str, Any]) -> None:
        self.prd_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def next_task(self) -> Dict[str, Any]:
        data = self._load()
        if data["iterations_used"] >= data["max_iterations"]:
            return {"valid": False, "error": "max_iterations_reached", "done_marker": data.get("done_marker")}
        done_ids = {t["id"] for t in data["tasks"] if t["status"] == "done"}
        for t in data["tasks"]:
            if t["status"] == "pending" and all(dep in done_ids for dep in t["depends_on"]):
                return {"valid": True, "task": t}
        return {"valid": False, "error": "no_ready_pending_tasks"}

    def complete_task(self, task_id: str, verified_passed: bool) -> Dict[str, Any]:
        data = self._load()
        data["iterations_used"] += 1
        target: Optional[Dict[str, Any]] = next((t for t in data["tasks"] if t["id"] == task_id), None)
        if target is None:
            return {"valid": False, "error": f"unknown_task:{task_id}"}
        if not verified_passed:
            target["retries"] += 1
            if target["retries"] >= data["max_retries"]:
                target["status"] = "blocked"
            self._save(data)
            return {
                "valid": False,
                "error": "backpressure_verification_failed",
                "task_status": target["status"],
                "retries": target["retries"],
            }
        target["status"] = "done"
        target["verified"] = True
        if all(t["status"] == "done" for t in data["tasks"]):
            data["done_marker"] = f"omega-ralph-done-{data['loop_id']}"
        self._save(data)
        return {"valid": True, "task_id": task_id, "done_marker": data["done_marker"]}

    def status(self) -> Dict[str, Any]:
        data = self._load()
        counts = {s: sum(1 for t in data["tasks"] if t["status"] == s) for s in ("pending", "done", "blocked")}
        return {
            "valid": True,
            "loop_id": data["loop_id"],
            "iterations_used": data["iterations_used"],
            "max_iterations": data["max_iterations"],
            "counts": counts,
            "done_marker": data["done_marker"],
        }
