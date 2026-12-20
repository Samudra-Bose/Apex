"""V21 Stage 2 (Plane C): MetacognitiveController & CognitiveStrategyRegistry."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class StrategySpec:
    strategy_id: str
    supported_structures: List[str]
    base_cost: float
    min_uncertainty: float = 0.0
    requires_deliberative: bool = False


class CognitiveStrategyRegistry:
    """Selects minimal sufficient reasoning strategies by task structure, uncertainty & cost."""

    def __init__(self) -> None:
        self.strategies: Dict[str, StrategySpec] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        defaults = [
            StrategySpec("deterministic_solve", ["simple", "engineering", "general"], base_cost=0.05),
            StrategySpec("analytical_reasoning", ["moderate", "engineering", "general"], base_cost=0.15, min_uncertainty=0.2),
            StrategySpec("mathematical_derivation", ["mathematical"], base_cost=0.25),
            StrategySpec("scientific_investigation", ["scientific"], base_cost=0.35, min_uncertainty=0.3, requires_deliberative=True),
            StrategySpec("causal_analysis", ["causal", "scientific", "debugging"], base_cost=0.30, min_uncertainty=0.25, requires_deliberative=True),
            StrategySpec("multi_objective_optimization", ["strategic", "portfolio"], base_cost=0.35, requires_deliberative=True),
            StrategySpec("formal_verification", ["critical", "security", "high_impact"], base_cost=0.40, requires_deliberative=True),
        ]
        for s in defaults:
            self.strategies[s.strategy_id] = s

    def select_strategy(self, structure: str, uncertainty: float, budget_cost_limit: float = 1.0) -> Optional[StrategySpec]:
        eligible = [
            s for s in self.strategies.values()
            if (structure in s.supported_structures or "general" in s.supported_structures)
            and uncertainty >= s.min_uncertainty
            and s.base_cost <= budget_cost_limit
        ]
        if not eligible:
            return None
        # Prefer exact structure match, then lowest sufficient cost
        return min(eligible, key=lambda s: (0 if structure in s.supported_structures else 1, s.base_cost))


@dataclass
class MetacognitiveTrace:
    strategy_id: str
    attempts: int = 0
    consecutive_failures: int = 0
    last_info_gain: float = 1.0
    tool_failures: int = 0
    incomplete_verification: bool = False


class MetacognitiveController:
    """Observe -> Estimate -> Select Strategy -> Reason -> Evaluate -> Adapt with failure detection."""

    def __init__(self, registry: Optional[CognitiveStrategyRegistry] = None) -> None:
        self.registry = registry or CognitiveStrategyRegistry()

    def detect_reasoning_failure(self, trace: MetacognitiveTrace, min_ig: float = 0.02) -> Tuple[bool, List[str]]:
        reasons: List[str] = []
        if trace.consecutive_failures >= 2:
            reasons.append("repeated_unsuccessful_attempts")
        if trace.tool_failures >= 3:
            reasons.append("repeated_tool_failures")
        if trace.attempts >= 2 and trace.last_info_gain < min_ig:
            reasons.append("diminishing_information_gain")
        if trace.incomplete_verification:
            reasons.append("incomplete_verification")
        return bool(reasons), reasons

    def adapt(
        self,
        *,
        structure: str,
        uncertainty: float,
        trace: MetacognitiveTrace,
        budget_cost_limit: float = 1.0,
    ) -> Dict[str, Any]:
        failed, reasons = self.detect_reasoning_failure(trace)
        if failed and "diminishing_information_gain" in reasons:
            return {"action": "STOP_UNPRODUCTIVE_ANALYSIS", "reasons": reasons, "next_strategy": None}
        if failed and "repeated_unsuccessful_attempts" in reasons:
            alt = self.registry.select_strategy("causal", uncertainty=max(uncertainty, 0.3), budget_cost_limit=budget_cost_limit)
            return {
                "action": "SWITCH_STRATEGY",
                "reasons": reasons,
                "next_strategy": alt.strategy_id if alt else "deterministic_solve",
            }
        chosen = self.registry.select_strategy(structure, uncertainty=uncertainty, budget_cost_limit=budget_cost_limit)
        return {
            "action": "PROCEED",
            "reasons": reasons,
            "next_strategy": chosen.strategy_id if chosen else "deterministic_solve",
        }
