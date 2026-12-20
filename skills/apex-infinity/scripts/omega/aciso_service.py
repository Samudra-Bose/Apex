"""Unified ACISO Cognitive Service Facade inside APEX INFINITY Ω.

Wraps existing apex-cetie.py / efficiency/* / apex-kernel.py capabilities behind
one idempotent per-task GoalContract -> ContextPackage -> Preflight -> PlanReview -> Settle lifecycle.
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .cognitive_contracts import ContextPackage, GoalContract, PlanReview
from .contracts import ExecutionDAG
from .csr_models import CognitionMode, ProblemModel, StrategyOption, StrategySet, select_cognition_mode
from .memory_api import run_json as _run_json

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
CETIE_PY = SCRIPTS_DIR / "apex-cetie.py"
KERNEL_PY = SCRIPTS_DIR / "apex-kernel.py"


class ACISOService:
    """Authoritative ACISO cognitive service interface."""

    def __init__(self) -> None:
        self._active_preflights: Dict[str, Dict[str, Any]] = {}
        self._settled_tasks: set[str] = set()

    def select_mode(self, complexity: str, risk: str, uncertainty: float = 0.2) -> CognitionMode:
        return select_cognition_mode(complexity=complexity, risk=risk, uncertainty=uncertainty)

    def build_problem_model(
        self,
        task_id: str,
        objective: str,
        env_facts: Optional[Dict[str, Any]] = None,
        constraints: Optional[List[str]] = None,
    ) -> ProblemModel:
        pm = ProblemModel(
            model_id=f"pm_{task_id}",
            task_id=task_id,
            components=list((env_facts or {}).get("stacks", [])),
            dependencies=list((env_facts or {}).get("lockfiles", [])),
            constraints=list(constraints or []),
            current_state="observed_workspace",
            desired_state=objective,
            evidence_refs=["env_probe"] if env_facts else [],
        )
        ok, reason = pm.validate()
        if not ok:
            raise ValueError(f"Invalid ProblemModel: {reason}")
        return pm

    def evaluate_strategies(self, task_id: str, options: List[StrategyOption]) -> tuple[Optional[StrategyOption], Dict[str, Any]]:
        return StrategySet(task_id=task_id, options=options).select_best()

    def build_goal_contract(
        self,
        task_id: str,
        objective: str,
        risk: str = "R1",
        scope: str = "reversible_local",
        constraints: Optional[List[str]] = None,
        assumptions: Optional[List[str]] = None,
        resource_budget: int = 800,
    ) -> GoalContract:
        gc = GoalContract(
            goal_id=f"goal_{task_id}",
            objective=objective,
            desired_outcomes=[f"Satisfy objective: {objective}"],
            acceptance_criteria=["Verification gate passes" if risk in ("R2", "R3") else "Scoped check passes"],
            constraints=list(constraints or []),
            explicit_assumptions=list(assumptions or []),
            risk_class=risk,
            scope=scope,
            resource_budget=resource_budget,
            approval_requirements=["independent_verification"] if risk in ("R2", "R3") else [],
        )
        ok, reason = gc.validate()
        if not ok:
            raise ValueError(f"Invalid GoalContract: {reason}")
        return gc

    def assemble_context_package(
        self,
        task_id: str,
        project_scope: str,
        env_facts: Optional[Dict[str, Any]] = None,
        memory_hits: Optional[List[Dict[str, Any]]] = None,
        constraints: Optional[List[str]] = None,
    ) -> ContextPackage:
        cp = ContextPackage(
            context_id=f"ctx_{task_id}",
            task_id=task_id,
            project_scope=project_scope,
            source_references=["env_probe"] + (["learning_db"] if memory_hits else []),
            relevant_memory=list(memory_hits or [])[:3],
            environment_facts=dict(env_facts or {}),
            dependency_facts=list((env_facts or {}).get("lockfiles", [])),
            constraints=list(constraints or []),
            known_unknowns=["live_host_ui_unverified"],
            confidence=0.85 if env_facts else 0.7,
        )
        ok, reason = cp.validate()
        if not ok:
            raise ValueError(f"Invalid ContextPackage: {reason}")
        return cp

    def review_plan(
        self,
        task_id: str,
        goal: GoalContract,
        context: ContextPackage,
        dag: ExecutionDAG,
    ) -> PlanReview:
        dag_ok, dag_reason = dag.validate()
        has_verify = any(n.verification_requirements or "verify" in n.node_id for n in dag.nodes)
        concerns: List[str] = []
        if not dag_ok:
            concerns.append(dag_reason)
        if goal.risk_class in ("R2", "R3") and not has_verify:
            concerns.append("missing_verification_node_for_high_risk")
        status = "REJECTED" if concerns else ("APPROVED_WITH_CONDITIONS" if goal.risk_class in ("R2", "R3") else "APPROVED")
        pr = PlanReview(
            review_id=f"rev_{uuid.uuid4().hex[:10]}",
            task_id=task_id,
            plan_id=dag.plan_id,
            review_status=status,
            assumptions_checked=list(goal.explicit_assumptions),
            constraint_coverage=True,
            dependency_validity=dag_ok,
            risk_assessment=f"risk={goal.risk_class}",
            resource_assessment=f"budget={goal.resource_budget}",
            alternative_considered=["single_agent_direct", "multi_wave_delegation"],
            failure_scenarios=["verification_failure", "stale_context"],
            verification_adequacy=has_verify,
            unresolved_concerns=concerns,
            recommendation="require_approval_and_independent_verify" if goal.risk_class in ("R2", "R3") else "proceed",
        )
        ok, reason = pr.validate()
        if not ok:
            raise ValueError(f"Invalid PlanReview: {reason}")
        return pr

    def preflight(
        self,
        task_id: str,
        cwd: str,
        complexity: str = "moderate",
        risk: str = "R1",
        query: str = "",
        discover_skills: bool = False,
    ) -> Dict[str, Any]:
        if task_id in self._active_preflights:
            cached = dict(self._active_preflights[task_id])
            cached["deduplicated"] = True
            return cached

        cmd = [
            sys.executable,
            "-B",
            str(CETIE_PY),
            "-c",
            "preflight",
            "--cwd",
            cwd,
            "--complexity",
            complexity,
            "--risk",
            risk,
        ]
        if query:
            cmd.extend(["--query", query])
        if discover_skills:
            cmd.append("--discover-skills")
        result = _run_json(cmd)
        result["deduplicated"] = False
        self._active_preflights[task_id] = result
        return result

    def budget(self, profile: str = "STANDARD", aciso: bool = True) -> Dict[str, Any]:
        cmd = [sys.executable, "-B", str(CETIE_PY), "-c", "budget", "--profile", profile]
        if aciso:
            cmd.append("--aciso")
        return _run_json(cmd)

    def metacog(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        cmd = [
            sys.executable,
            "-B",
            str(CETIE_PY),
            "-c",
            "aciso-metacog",
            "--spec",
            json.dumps(spec),
        ]
        return _run_json(cmd)

    def settle(
        self,
        task_id: str,
        profile: str = "STANDARD",
        risk: str = "R1",
        est_tokens: int = 800,
        verified_passed: bool = True,
        skills_used: Optional[List[str]] = None,
        learn_db: Optional[str] = None,
        ml_db: Optional[str] = None,
        record_experience: bool = True,
    ) -> Dict[str, Any]:
        if task_id in self._settled_tasks:
            return {
                "valid": True,
                "deduplicated": True,
                "task_id": task_id,
                "reason": "already_settled",
            }
        cmd = [
            sys.executable,
            "-B",
            str(CETIE_PY),
            "-c",
            "settle",
            "--profile",
            profile,
            "--risk",
            risk,
            "--est-tokens",
            str(est_tokens),
            "--no-lesson",
        ]
        if verified_passed:
            cmd.append("--verified-passed")
        if record_experience:
            cmd.append("--record-experience")
        if skills_used:
            cmd.extend(["--skills-used", ",".join(skills_used)])
        if learn_db:
            cmd.extend(["--learn-db", learn_db])
        if ml_db:
            cmd.extend(["--ml-db", ml_db])
        result = _run_json(cmd)
        if result.get("valid", True):
            self._settled_tasks.add(task_id)
        result["deduplicated"] = False
        return result
