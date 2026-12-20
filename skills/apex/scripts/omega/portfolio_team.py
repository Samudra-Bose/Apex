"""V20 Stage 3: StrategicPortfolioManager & DynamicTeamFormation."""
from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .strategic_control import CapabilityIntelligenceModel, CapabilityRecord


# --- 7.1 StrategicPortfolioManager ---

@dataclass(frozen=True)
class PortfolioObjective:
    objective_id: str
    description: str
    expected_value: float
    strategic_importance: float = 1.0
    deadline_steps: int = 10
    priority: int = 1  # lower = higher user priority
    dependencies: List[str] = field(default_factory=list)
    resource_demand: float = 1.0
    risk: float = 0.1
    reversible: bool = True
    confidence: float = 0.8


class StrategicPortfolioManager:
    """Constrained multi-objective portfolio selector preserving user priorities & dependencies."""

    def _detect_cycles(self, objs: Dict[str, PortfolioObjective]) -> Optional[str]:
        indeg: Dict[str, int] = {oid: 0 for oid in objs}
        adj: Dict[str, List[str]] = {oid: [] for oid in objs}
        for oid, o in objs.items():
            for dep in o.dependencies:
                if dep in objs:
                    adj[dep].append(oid)
                    indeg[oid] += 1
        q = deque(sorted(oid for oid, d in indeg.items() if d == 0))
        seen = 0
        while q:
            cur = q.popleft()
            seen += 1
            for nxt in sorted(adj[cur]):
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    q.append(nxt)
        if seen != len(objs):
            return "cyclic_objective_dependency"
        return None

    def allocate(
        self,
        objectives: List[PortfolioObjective],
        total_budget: float,
        max_risk: float = 0.75,
        current_step: int = 0,
    ) -> Dict[str, Any]:
        if total_budget < 0:
            return {"feasible": False, "error": "negative_budget", "selected": [], "rejected": []}
        obj_map = {o.objective_id: o for o in objectives}
        cycle_err = self._detect_cycles(obj_map)
        if cycle_err:
            return {"feasible": False, "error": cycle_err, "selected": [], "rejected": list(obj_map.keys())}

        # Sort by user priority ascending, then risk-adjusted value density descending, then ID for determinism
        ordered = sorted(
            objectives,
            key=lambda o: (
                o.priority,
                -((o.expected_value * o.strategic_importance * o.confidence) / max(o.resource_demand, 1e-6)),
                o.objective_id,
            ),
        )
        selected_ids: Set[str] = set()
        selected: List[Dict[str, Any]] = []
        rejected: List[Dict[str, str]] = []
        remaining = total_budget

        for o in ordered:
            if o.deadline_steps <= current_step:
                rejected.append({"objective_id": o.objective_id, "reason": "deadline_expired"})
                continue
            if o.risk > max_risk:
                rejected.append({"objective_id": o.objective_id, "reason": "exceeds_max_risk"})
                continue
            if any(dep not in selected_ids for dep in o.dependencies):
                rejected.append({"objective_id": o.objective_id, "reason": "unmet_dependency"})
                continue
            if o.resource_demand > remaining:
                rejected.append({"objective_id": o.objective_id, "reason": "insufficient_budget"})
                continue
            selected_ids.add(o.objective_id)
            remaining = round(remaining - o.resource_demand, 6)
            selected.append(asdict(o))

        total_val = round(sum(s["expected_value"] * s["strategic_importance"] for s in selected), 6)
        return {
            "feasible": bool(selected) or not objectives,
            "selected": selected,
            "rejected": rejected,
            "remaining_budget": remaining,
            "total_expected_value": total_val,
        }


# --- 7.2 DynamicTeamFormation ---

@dataclass
class DelegationContract:
    assignment_id: str
    parent_task_id: str
    specialist_id: str
    purpose: str
    expected_output: str
    permitted_capabilities: List[str]
    budget_units: int
    timeout_seconds: int
    requires_independent_verifier: bool = True
    released: bool = False


class DynamicTeamFormation:
    """Forms the smallest adequate specialist team maximizing Q(T) = V(T) - C_coord - R - C_res."""

    def __init__(self, acim: CapabilityIntelligenceModel, coord_cost_per_member: float = 0.08) -> None:
        self.acim = acim
        self.coord_cost_per_member = coord_cost_per_member
        self.active_assignments: Dict[str, DelegationContract] = {}

    def score_team(self, members: List[CapabilityRecord]) -> float:
        if not members:
            return float("-inf")
        v_team = 1.0 - self._joint_failure_prob(members)
        c_coord = self.coord_cost_per_member * max(0, len(members) - 1)
        r_team = sum(1.0 - m.posterior_mean() for m in members) / len(members)
        c_res = sum(m.avg_cost for m in members)
        return round(v_team - c_coord - (0.3 * r_team) - (0.2 * c_res), 6)

    @staticmethod
    def _joint_failure_prob(members: List[CapabilityRecord]) -> float:
        p_fail = 1.0
        for m in members:
            p_fail *= (1.0 - m.posterior_mean())
        return p_fail

    def form_team(
        self,
        task_id: str,
        required_task_classes: List[str],
        budget_units: int = 100,
        timeout_seconds: int = 60,
        max_team_size: int = 3,
    ) -> Dict[str, Any]:
        chosen: List[CapabilityRecord] = []
        chosen_ids: Set[str] = set()
        uncovered: List[str] = []

        for tclass in required_task_classes:
            if len(chosen) >= max_team_size:
                uncovered.append(tclass)
                continue
            best = self.acim.select_capability(tclass)
            if best is None:
                uncovered.append(tclass)
                continue
            if best.capability_id not in chosen_ids:
                chosen.append(best)
                chosen_ids.add(best.capability_id)

        if not chosen:
            return {"formed": False, "reason": "no_suitable_specialist", "uncovered": uncovered, "contracts": []}

        q_score = self.score_team(chosen)
        per_budget = max(1, budget_units // len(chosen))
        contracts: List[DelegationContract] = []
        for idx, cap in enumerate(chosen, 1):
            cid = f"{task_id}:assign:{idx}:{cap.capability_id}"
            dc = DelegationContract(
                assignment_id=cid,
                parent_task_id=task_id,
                specialist_id=cap.capability_id,
                purpose=f"Execute bounded specialist role for {task_id}",
                expected_output="structured_verified_artifact",
                permitted_capabilities=[cap.capability_id],
                budget_units=per_budget,
                timeout_seconds=timeout_seconds,
            )
            self.active_assignments[cid] = dc
            contracts.append(dc)

        return {
            "formed": True,
            "team_quality_score": q_score,
            "uncovered": uncovered,
            "contracts": [asdict(c) for c in contracts],
        }

    def release_assignment(self, assignment_id: str) -> Tuple[bool, str]:
        dc = self.active_assignments.get(assignment_id)
        if not dc:
            return False, "unknown_assignment_id"
        dc.released = True
        return True, "assignment_released"
