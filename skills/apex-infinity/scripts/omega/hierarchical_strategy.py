"""V21 Stages 3 & 4 (Planes D & E): HierarchicalWorldProjection & MultiHorizonPlanner."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from .portfolio_team import PortfolioObjective, StrategicPortfolioManager
from .predictive_assurance import PredictiveDigitalTwin


@dataclass(frozen=True)
class HierarchicalWorldProjection:
    """Projects Micro/Meso/Macro world views from existing authorities without duplicating state."""

    micro: Dict[str, Any]   # individual ops, tool reliability, resource cost
    meso: Dict[str, Any]    # task workflow, dependencies, active plan
    macro: Dict[str, Any]   # portfolio priorities, system health, calibration

    @classmethod
    def build(
        cls,
        *,
        twin: PredictiveDigitalTwin,
        task_id: str,
        dependencies: List[str],
        portfolio_summary: Optional[Dict[str, Any]] = None,
    ) -> "HierarchicalWorldProjection":
        return cls(
            micro={
                "tool_reliability": dict(twin.self_world.tool_reliability),
                "capability_count": len(twin.acim.records),
            },
            meso={
                "task_id": task_id,
                "dependencies": list(dependencies),
            },
            macro={
                "calibration": twin.evaluate_calibration(),
                "portfolio": portfolio_summary or {},
            },
        )


@dataclass(frozen=True)
class StrategicDecisionRecord:
    decision_id: str
    chosen_option: str
    alternatives_considered: List[str]
    rejected_options: List[str]
    evidence_refs: List[str]
    assumptions: List[str]
    expected_opportunity_cost: float
    confidence: float
    reevaluation_triggers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class MultiHorizonPlanner:
    """Traces operational tasks to strategic objectives across immediate, near_term & long_term horizons."""

    def __init__(self, portfolio_mgr: Optional[StrategicPortfolioManager] = None) -> None:
        self.portfolio_mgr = portfolio_mgr or StrategicPortfolioManager()

    def plan_horizons(
        self,
        *,
        decision_id: str,
        objectives_by_horizon: Dict[str, List[PortfolioObjective]],
        budgets_by_horizon: Dict[str, float],
        evidence_refs: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        chosen_ids: List[str] = []
        rejected_ids: List[str] = []
        opp_cost = 0.0

        for horizon in ("immediate", "near_term", "long_term"):
            objs = objectives_by_horizon.get(horizon, [])
            budget = budgets_by_horizon.get(horizon, 0.0)
            alloc = self.portfolio_mgr.allocate(objs, total_budget=budget)
            results[horizon] = alloc
            sel = [s["objective_id"] for s in alloc["selected"]]
            rej = [r["objective_id"] for r in alloc["rejected"]]
            chosen_ids.extend(sel)
            rejected_ids.extend(rej)
            obj_val_map = {o.objective_id: o.expected_value for o in objs}
            opp_cost += sum(obj_val_map.get(rid, 0.0) for rid in rej)

        record = StrategicDecisionRecord(
            decision_id=decision_id,
            chosen_option=",".join(chosen_ids) or "none",
            alternatives_considered=chosen_ids + rejected_ids,
            rejected_options=rejected_ids,
            evidence_refs=list(evidence_refs or ["portfolio_constraints"]),
            assumptions=["user_priorities_authoritative"],
            expected_opportunity_cost=round(opp_cost, 6),
            confidence=0.85 if chosen_ids else 0.5,
            reevaluation_triggers=["resource_change", "dependency_change", "deadline_shift", "task_failure"],
        )
        return {"horizons": results, "decision_record": record.to_dict()}
