"""V23 Stages 1-3: Cognitive Process Graph (CSF), Hierarchical Goal Intelligence & Strategy Synthesis."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple


# --- Stage 1: Cognitive Strategy Fabric & Cognitive Process Graph (CPG) ---

VALID_CPG_NODE_KINDS = frozenset({
    "perception", "situation_modeling", "evidence_acquisition", "belief_estimation",
    "hypothesis_generation", "math_solving", "causal_analysis", "strategy_selection",
    "world_model_eval", "counterfactual_sim", "planning", "specialist_delegation",
    "adversarial_review", "decision_eval", "auth_requirement", "execution",
    "verification", "learning_capture",
})
VALID_CPG_RELATIONS = frozenset({
    "depends_on", "supports", "refutes", "requires", "produces",
    "evaluates", "supersedes", "triggers", "blocks", "verifies",
})


@dataclass(frozen=True)
class CPGNode:
    node_id: str
    parent_task_id: str
    kind: str
    purpose: str
    input_contract: str
    output_contract: str
    required_capabilities: List[str] = field(default_factory=list)
    expected_cost: float = 0.1
    risk_score: float = 0.1
    verification_required: str = "contract_check"
    max_retries: int = 1
    is_execution_permission: bool = False  # CPG nodes NEVER grant execution authority


@dataclass(frozen=True)
class CPGEdge:
    src: str
    relation: str
    dst: str


@dataclass(frozen=True)
class BoundedLoopContract:
    """Explicit bounded feedback loop contract for CPG validation & finite unrolling."""

    loop_id: str
    entry_node: str
    feedback_src: str
    exit_condition: str
    max_iterations: int
    resource_budget: float
    timeout_s: int = 30
    carried_state_keys: List[str] = field(default_factory=list)
    failure_policy: str = "fail_closed"

    def validate(self) -> Tuple[bool, str]:
        if self.max_iterations < 1 or self.max_iterations > 16:
            return False, f"invalid_max_iterations:{self.max_iterations}"
        if not self.exit_condition.strip():
            return False, "missing_loop_exit_condition"
        if self.resource_budget <= 0.0:
            return False, "invalid_loop_resource_budget"
        return True, "loop_contract_valid"


class CognitiveProcessGraph:
    """Task-scoped Cognitive Process Graph describing cognitive organization (not execution auth)."""

    def __init__(self, task_id: str, max_loop_iterations: int = 3) -> None:
        self.task_id = task_id
        self.max_loop_iterations = max(1, max_loop_iterations)
        self.nodes: Dict[str, CPGNode] = {}
        self.edges: List[CPGEdge] = []
        self.loops: Dict[str, BoundedLoopContract] = {}

    def add_node(self, node: CPGNode) -> Tuple[bool, str]:
        if node.parent_task_id != self.task_id:
            return False, "node_task_id_mismatch"
        if node.kind not in VALID_CPG_NODE_KINDS:
            return False, f"invalid_cpg_node_kind:{node.kind}"
        if node.is_execution_permission:
            return False, "cpg_node_cannot_be_execution_permission"
        self.nodes[node.node_id] = node
        return True, "cpg_node_added"

    def add_edge(self, src: str, relation: str, dst: str) -> Tuple[bool, str]:
        if relation not in VALID_CPG_RELATIONS:
            return False, f"invalid_cpg_relation:{relation}"
        if src not in self.nodes or dst not in self.nodes:
            return False, "unknown_cpg_endpoint"
        self.edges.append(CPGEdge(src, relation, dst))
        return True, "cpg_edge_added"

    def add_loop(self, loop: BoundedLoopContract, available_budget: float = 10.0) -> Tuple[bool, str]:
        ok, msg = loop.validate()
        if not ok:
            return False, msg
        if loop.entry_node not in self.nodes or loop.feedback_src not in self.nodes:
            return False, "unknown_loop_endpoint"
        if loop.resource_budget > available_budget:
            return False, "loop_exceeds_resource_budget"
        # Reject overlapping / nested loop endpoints on the same feedback pair
        for existing in self.loops.values():
            if existing.entry_node == loop.entry_node or existing.feedback_src == loop.feedback_src:
                return False, f"unbounded_or_overlapping_nested_loop:{loop.loop_id}"
        if not any(e.src == loop.feedback_src and e.dst == loop.entry_node for e in self.edges):
            return False, "missing_declared_feedback_edge"
        self.loops[loop.loop_id] = loop
        return True, "loop_registered"

    def validate(self, allow_bounded_loops: bool = False) -> Tuple[bool, str]:
        if not self.nodes:
            return False, "empty_cpg"
        declared_feedback_edges: Set[Tuple[str, str]] = set()
        if allow_bounded_loops:
            for lp in self.loops.values():
                l_ok, l_msg = lp.validate()
                if not l_ok:
                    return False, l_msg
                declared_feedback_edges.add((lp.feedback_src, lp.entry_node))

        # Validate remaining dependency graph as strictly acyclic DAG (never disable cycle checking)
        indeg: Dict[str, int] = {nid: 0 for nid in self.nodes}
        adj: Dict[str, List[str]] = {nid: [] for nid in self.nodes}
        for e in self.edges:
            if e.relation in ("depends_on", "requires", "triggers"):
                if (e.src, e.dst) in declared_feedback_edges:
                    continue
                adj[e.src].append(e.dst)
                indeg[e.dst] += 1
        q = deque(sorted(n for n, d in indeg.items() if d == 0))
        seen = 0
        while q:
            cur = q.popleft()
            seen += 1
            for nxt in sorted(adj[cur]):
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    q.append(nxt)
        if seen != len(self.nodes):
            return False, "unbounded_cycle_in_cpg"
        return True, "cpg_valid"


# --- Stage 2: Hierarchical Goal & Intent Intelligence ---

GOAL_LEVELS = ("strategic", "project", "operational", "task", "execution")
GOAL_ORIGINS = frozenset({"user_specified", "system_derived", "recommended", "hypothetical", "experimental"})
GOAL_TERMINAL_STATES = frozenset({"completed", "partially_completed", "blocked", "failed", "inconclusive", "abandoned", "superseded"})


@dataclass
class GoalNode:
    goal_id: str
    level: str
    origin: str
    description: str
    success_condition: str
    parent_goal_id: Optional[str] = None
    priority: int = 1
    resource_demand: float = 1.0
    deadline_step: int = 100
    hard_constraints: List[str] = field(default_factory=list)
    status: str = "active"


class HierarchicalGoalManager:
    """Manages multi-level goals preserving user primary intent and detecting conflicts."""

    def __init__(self, max_depth: int = 5) -> None:
        self.max_depth = max_depth
        self.goals: Dict[str, GoalNode] = {}

    def add_goal(self, goal: GoalNode) -> Tuple[bool, str]:
        if goal.level not in GOAL_LEVELS:
            return False, f"invalid_goal_level:{goal.level}"
        if goal.origin not in GOAL_ORIGINS:
            return False, f"invalid_goal_origin:{goal.origin}"
        if goal.parent_goal_id and goal.parent_goal_id not in self.goals:
            return False, f"unknown_parent_goal:{goal.parent_goal_id}"
        depth = self._depth_of(goal.parent_goal_id) + 1
        if depth > self.max_depth:
            return False, f"max_goal_depth_exceeded:{depth}>{self.max_depth}"
        self.goals[goal.goal_id] = goal
        return True, "goal_added"

    def _depth_of(self, gid: Optional[str]) -> int:
        d = 0
        cur = gid
        while cur and cur in self.goals and d <= self.max_depth:
            d += 1
            cur = self.goals[cur].parent_goal_id
        return d

    def detect_conflicts(self, total_resource_budget: float) -> List[Dict[str, Any]]:
        conflicts: List[Dict[str, Any]] = []
        active = [g for g in self.goals.values() if g.status == "active"]
        total_req = sum(g.resource_demand for g in active)
        if total_req > total_resource_budget:
            conflicts.append({"kind": "resource_conflict", "required": total_req, "budget": total_resource_budget})
        hc_set = {c.lower() for g in active for c in g.hard_constraints}
        for c in sorted(hc_set):
            if f"not {c}" in hc_set:
                conflicts.append({"kind": "incompatible_constraints", "constraint": c})
        return conflicts

    def set_status(self, goal_id: str, status: str) -> Tuple[bool, str]:
        if status not in GOAL_TERMINAL_STATES:
            return False, f"invalid_goal_terminal_state:{status}"
        if goal_id not in self.goals:
            return False, "unknown_goal_id"
        self.goals[goal_id].status = status
        return True, "goal_status_updated"


# --- Stage 3: Adaptive Strategy Synthesis Engine ---

@dataclass(frozen=True)
class StrategyPlan:
    strategy_id: str
    problem_class: str
    processes: Tuple[str, ...]
    expected_quality: float
    resource_cost: float
    risk_score: float
    reversible: bool = True
    violates_hard_constraint: bool = False
    verification_method: str = "independent_verification"


class StrategySynthesizer:
    """Composes & compares multi-step cognitive strategies while preserving selection history."""

    def __init__(self) -> None:
        self.decision_history: List[Dict[str, Any]] = []

    def synthesize_and_select(
        self,
        *,
        task_id: str,
        problem_class: str,
        candidates: List[StrategyPlan],
        budget_limit: float,
        risk_limit: float,
    ) -> Tuple[Optional[StrategyPlan], CognitiveProcessGraph]:
        feasible = [
            s for s in candidates
            if not s.violates_hard_constraint and s.resource_cost <= budget_limit and s.risk_score <= risk_limit
        ]
        if not feasible:
            cpg = CognitiveProcessGraph(task_id)
            return None, cpg

        chosen = max(
            feasible,
            key=lambda s: (s.expected_quality - 0.3 * s.resource_cost - 0.4 * s.risk_score, 1 if s.reversible else 0, s.strategy_id),
        )
        self.decision_history.append({"task_id": task_id, "chosen_strategy_id": chosen.strategy_id, "problem_class": problem_class})

        cpg = CognitiveProcessGraph(task_id)
        prev_id: Optional[str] = None
        for idx, proc in enumerate(chosen.processes, 1):
            nid = f"{task_id}:n{idx}:{proc}"
            kind = proc if proc in VALID_CPG_NODE_KINDS else "planning"
            cpg.add_node(
                CPGNode(
                    node_id=nid,
                    parent_task_id=task_id,
                    kind=kind,
                    purpose=f"Execute {proc} in {chosen.strategy_id}",
                    input_contract="belief_space",
                    output_contract=f"{proc}_artifact",
                    expected_cost=round(chosen.resource_cost / max(1, len(chosen.processes)), 4),
                    risk_score=chosen.risk_score,
                    verification_required=chosen.verification_method,
                )
            )
            if prev_id is not None:
                cpg.add_edge(prev_id, "depends_on", nid)
            prev_id = nid
        return chosen, cpg
