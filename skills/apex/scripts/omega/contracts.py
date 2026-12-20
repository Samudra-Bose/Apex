"""Typed contracts, TaskPhase FSM, and ExecutionDAG for APEX INFINITY Ω."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


STATE_SCHEMA_VERSION = "2.0"


class ExecutionScope(str, Enum):
    READ_ONLY = "read_only"
    VALIDATION = "validation"
    REVERSIBLE_LOCAL = "reversible_local"
    HIGH_IMPACT = "high_impact"
    DESTRUCTIVE = "destructive"


class TaskPhase(str, Enum):
    CREATED = "CREATED"
    FRAMED = "FRAMED"
    PLANNED = "PLANNED"
    REVIEWED = "REVIEWED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    SETTLED = "SETTLED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    REPLAN_REQUIRED = "REPLAN_REQUIRED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    ROLLBACK_REQUIRED = "ROLLBACK_REQUIRED"
    ROLLED_BACK = "ROLLED_BACK"


LEGACY_PHASE_MAP: Dict[str, str] = {
    "INIT": TaskPhase.CREATED.value,
    "PREFLIGHT": TaskPhase.FRAMED.value,
    "EXECUTING": TaskPhase.RUNNING.value,
    "VERIFIED": TaskPhase.VERIFYING.value,
}

TERMINAL_PHASES = frozenset({TaskPhase.SETTLED, TaskPhase.CANCELLED, TaskPhase.ROLLED_BACK})

ALLOWED_TRANSITIONS: Dict[TaskPhase, frozenset[TaskPhase]] = {
    TaskPhase.CREATED: frozenset({TaskPhase.FRAMED, TaskPhase.CANCELLED, TaskPhase.FAILED}),
    TaskPhase.FRAMED: frozenset({TaskPhase.PLANNED, TaskPhase.CANCELLED, TaskPhase.FAILED, TaskPhase.BLOCKED}),
    TaskPhase.PLANNED: frozenset({TaskPhase.REVIEWED, TaskPhase.CANCELLED, TaskPhase.FAILED, TaskPhase.BLOCKED}),
    TaskPhase.REVIEWED: frozenset(
        {
            TaskPhase.AWAITING_APPROVAL,
            TaskPhase.RUNNING,
            TaskPhase.BLOCKED,
            TaskPhase.CANCELLED,
            TaskPhase.FAILED,
        }
    ),
    TaskPhase.AWAITING_APPROVAL: frozenset({TaskPhase.RUNNING, TaskPhase.BLOCKED, TaskPhase.CANCELLED}),
    TaskPhase.RUNNING: frozenset(
        {
            TaskPhase.VERIFYING,
            TaskPhase.PARTIALLY_COMPLETED,
            TaskPhase.REPLAN_REQUIRED,
            TaskPhase.BLOCKED,
            TaskPhase.FAILED,
            TaskPhase.ROLLBACK_REQUIRED,
            TaskPhase.CANCELLED,
        }
    ),
    TaskPhase.REPLAN_REQUIRED: frozenset({TaskPhase.PLANNED, TaskPhase.REVIEWED, TaskPhase.RUNNING, TaskPhase.CANCELLED, TaskPhase.FAILED}),
    TaskPhase.VERIFYING: frozenset(
        {
            TaskPhase.SETTLED,
            TaskPhase.BLOCKED,
            TaskPhase.FAILED,
            TaskPhase.ROLLBACK_REQUIRED,
            TaskPhase.PARTIALLY_COMPLETED,
        }
    ),
    TaskPhase.BLOCKED: frozenset({TaskPhase.REVIEWED, TaskPhase.AWAITING_APPROVAL, TaskPhase.ROLLBACK_REQUIRED, TaskPhase.CANCELLED, TaskPhase.FAILED}),
    TaskPhase.PARTIALLY_COMPLETED: frozenset({TaskPhase.VERIFYING, TaskPhase.ROLLBACK_REQUIRED, TaskPhase.FAILED}),
    TaskPhase.FAILED: frozenset({TaskPhase.ROLLBACK_REQUIRED, TaskPhase.CANCELLED}),
    TaskPhase.ROLLBACK_REQUIRED: frozenset({TaskPhase.ROLLED_BACK, TaskPhase.FAILED}),
    TaskPhase.SETTLED: frozenset(),
    TaskPhase.CANCELLED: frozenset(),
    TaskPhase.ROLLED_BACK: frozenset(),
}


def migrate_phase_name(raw_phase: str) -> TaskPhase:
    mapped = LEGACY_PHASE_MAP.get(raw_phase, raw_phase)
    return TaskPhase(mapped)


def validate_transition(
    prev: TaskPhase,
    nxt: TaskPhase,
    *,
    risk: str = "R1",
    review_status: str = "APPROVED",
    approved: bool = True,
    verified_passed: bool = False,
) -> Tuple[bool, str]:
    """Central FSM transition validator enforcing preconditions, review, approval, and verification."""
    if prev == nxt:
        return True, "idempotent_same_phase"
    if prev in TERMINAL_PHASES:
        return False, f"terminal_phase_immutable:{prev.value}->{nxt.value}"
    if nxt not in ALLOWED_TRANSITIONS.get(prev, frozenset()):
        return False, f"illegal_transition:{prev.value}->{nxt.value}"

    if nxt == TaskPhase.RUNNING:
        if prev == TaskPhase.REVIEWED:
            if review_status in ("REJECTED", "REVISION_REQUIRED"):
                return False, f"review_blocks_running:{review_status}"
            if risk in ("R2", "R3") and not approved:
                return False, "r2_r3_requires_approval_before_running"
        if prev == TaskPhase.AWAITING_APPROVAL and not approved:
            return False, "approval_required_before_running"

    if nxt == TaskPhase.SETTLED:
        if not verified_passed and risk in ("R2", "R3"):
            return False, "r2_r3_requires_passed_verification_before_settle"
        if prev == TaskPhase.VERIFYING and not verified_passed:
            return False, "verification_not_passed_before_settle"

    return True, "transition_valid"


RECURSIVE_ORCHESTRATORS = frozenset(
    {"apex", "apex-infinity", "asos", "global-tooling-orchestrator", "omega-coordinator"}
)


@dataclass(frozen=True)
class CapabilityEntry:
    capability_id: str
    category: str  # skill | specialist | tool | mcp | adapter
    description: str
    triggers: List[str] = field(default_factory=list)
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    required_permissions: str = "read_only"
    dependencies: List[str] = field(default_factory=list)
    execution_mode: str = "deterministic"  # deterministic | host_model | external_mcp | hybrid
    verification_method: str = "contract_check"
    available: bool = True
    provenance: str = "apex_native"
    health: str = "healthy"
    version_compat: str = "7.0"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DAGNode:
    node_id: str
    task_id: str
    objective: str
    dependencies: List[str] = field(default_factory=list)
    required_capabilities: List[str] = field(default_factory=list)
    input_contract: str = "TaskContext"
    output_contract: str = "VerificationResult"
    risk_class: str = "R1"
    permission_scope: str = "read_only"
    resource_budget: int = 800
    timeout: int = 120
    acceptance_criteria: List[str] = field(default_factory=list)
    verification_requirements: List[str] = field(default_factory=list)
    recovery_strategy: str = "fail_closed"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExecutionDAG:
    plan_id: str
    task_id: str
    nodes: List[DAGNode] = field(default_factory=list)
    schema_version: str = STATE_SCHEMA_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.plan_id or not self.task_id:
            return False, "missing_plan_or_task_id"
        ids = [n.node_id for n in self.nodes]
        if len(ids) != len(set(ids)):
            return False, "duplicate_node_id"
        id_set = set(ids)
        for n in self.nodes:
            for dep in n.dependencies:
                if dep not in id_set:
                    return False, f"missing_dependency:{n.node_id}->{dep}"
                if dep == n.node_id:
                    return False, f"self_dependency:{n.node_id}"
        try:
            self.topological_order()
        except ValueError as exc:
            return False, str(exc)
        return True, "dag_valid"

    def topological_order(self) -> List[DAGNode]:
        node_map = {n.node_id: n for n in self.nodes}
        indeg: Dict[str, int] = {n.node_id: len(n.dependencies) for n in self.nodes}
        children: Dict[str, List[str]] = {n.node_id: [] for n in self.nodes}
        for n in self.nodes:
            for dep in n.dependencies:
                if dep not in node_map:
                    raise ValueError(f"missing_dependency:{n.node_id}->{dep}")
                children[dep].append(n.node_id)

        q = deque(sorted(nid for nid, deg in indeg.items() if deg == 0))
        ordered: List[DAGNode] = []
        while q:
            cur = q.popleft()
            ordered.append(node_map[cur])
            for ch in sorted(children[cur]):
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    q.append(ch)
        if len(ordered) != len(self.nodes):
            raise ValueError("cycle_detected_in_execution_dag")
        return ordered

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "task_id": self.task_id,
            "schema_version": self.schema_version,
            "nodes": [n.to_dict() for n in self.nodes],
        }


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    scope: ExecutionScope
    checks_run: List[str] = field(default_factory=list)
    failure_kind: str = "none"
    next_action: str = "complete"
    evidence: Dict[str, Any] = field(default_factory=dict)
    task_id: str = ""
    execution_id: str = ""
    reviewer_id: str = ""
    artifact_ref: str = ""
    policy_version: str = "7.0"

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["scope"] = self.scope.value
        return data


@dataclass
class TaskLifecycleState:
    task_id: str
    objective: str
    cwd: str
    complexity: str = "moderate"
    risk: str = "R1"
    phase: TaskPhase = TaskPhase.CREATED
    preflight_done: bool = False
    settled: bool = False
    approved: bool = True
    review_status: str = "APPROVED"
    execution_id: str = ""
    executor_id: str = "apex-omega-coordinator"
    selected_profile: str = "STANDARD"
    selected_capabilities: List[str] = field(default_factory=list)
    assigned_specialists: List[str] = field(default_factory=list)
    env_summary: Dict[str, Any] = field(default_factory=dict)
    goal_contract: Optional[Dict[str, Any]] = None
    context_package: Optional[Dict[str, Any]] = None
    execution_dag: Optional[Dict[str, Any]] = None
    plan_review: Optional[Dict[str, Any]] = None
    cognitive_workspace: Optional[Dict[str, Any]] = None
    verification: Optional[VerificationResult] = None
    notes: List[str] = field(default_factory=list)
    state_schema_version: str = STATE_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["phase"] = self.phase.value
        if self.verification is not None:
            data["verification"] = self.verification.to_dict()
        return data
