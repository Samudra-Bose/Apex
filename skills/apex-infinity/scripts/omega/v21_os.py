"""V21 Stages 8, 9 & 10: CognitiveResourceEconomy, ArchitectureSelfModel & V21CognitiveOS."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .agentic_adversarial import AdversarialPlanReviewer, AntiSwarmController, KnowledgeConstructor
from .hierarchical_strategy import HierarchicalWorldProjection, MultiHorizonPlanner
from .metacognition import MetacognitiveController, MetacognitiveTrace
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .situation_epistemic import HypothesisLifecycleManager, HypothesisRecord, SituationItem, SituationModel
from .strategic_control import CapabilityRecord
from .v20_os import V20CognitiveOS


@dataclass
class ResourceBudgetPool:
    tokens: int = 4000
    tool_calls: int = 20
    simulation_budget: int = 500
    agent_concurrency: int = 3
    verification_floor_tokens: int = 200


class CognitiveResourceEconomy:
    """Single unified resource controller preserving a mandatory verification floor."""

    def __init__(self, pool: Optional[ResourceBudgetPool] = None) -> None:
        self.pool = pool or ResourceBudgetPool()

    def allocate(self, *, req_tokens: int, req_tools: int, req_agents: int) -> Tuple[bool, str]:
        usable_tokens = max(0, self.pool.tokens - self.pool.verification_floor_tokens)
        if req_tokens > usable_tokens:
            return False, f"exceeds_usable_token_budget:{req_tokens}>{usable_tokens}"
        if req_tools > self.pool.tool_calls:
            return False, f"exceeds_tool_budget:{req_tools}>{self.pool.tool_calls}"
        if req_agents > self.pool.agent_concurrency:
            return False, f"exceeds_agent_concurrency:{req_agents}>{self.pool.agent_concurrency}"
        self.pool.tokens -= req_tokens
        self.pool.tool_calls -= req_tools
        return True, "budget_allocated"


class ArchitectureSelfModel:
    """Evidence-based read-only self-model of APEX Omega modules & invariants."""

    def __init__(self, v20: V20CognitiveOS) -> None:
        self.v20 = v20

    def inspect_self(self, omega_dir: Path) -> Dict[str, Any]:
        if not self.v20.arch_analyzer:
            return {"valid": False, "error": "arch_analyzer_not_configured"}
        rep = self.v20.arch_analyzer.analyze_package(omega_dir)
        return {
            "valid": rep.get("valid", False),
            "read_only": rep.get("read_only", True),
            "module_count": rep.get("module_count", 0),
            "cycles": rep.get("cycles", []),
            "invariants_registered": len(self.v20.invariants.list_ids()),
            "capabilities_registered": len(self.v20.acim.records),
        }


class V21CognitiveOS:
    """Sovereign Adaptive Cognitive Intelligence System composing V20 + Planes A-O."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(ctx, candidate_root=candidate_root)
        self.ctx.register_layer("v21", self)
        self.v20 = V20CognitiveOS(candidate_root=candidate_root, ctx=self.ctx)
        self.metacog = MetacognitiveController()
        self.multi_horizon = MultiHorizonPlanner(self.v20.portfolio)
        self.anti_swarm = AntiSwarmController()
        self.knowledge = KnowledgeConstructor()
        self.adversarial = AdversarialPlanReviewer()
        self.economy = CognitiveResourceEconomy()
        self.self_model = ArchitectureSelfModel(self.v20)

    def register_capability(self, rec: CapabilityRecord) -> None:
        self.v20.register_capability(rec)

    def run_adaptive_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        structure: str = "engineering",
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        hypotheses: Optional[List[str]] = None,
        plan_nodes: Optional[List[str]] = None,
        plan_edges: Optional[List[Tuple[str, str]]] = None,
        has_fallback: bool = True,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # Plane A & B: SituationModel + Hypothesis Lifecycle
        sit = SituationModel(task_id=task_id, user_intent=objective, desired_outcomes=[objective])
        sit.add_item(SituationItem(f"{task_id}-obs1", "direct_observation", f"complexity={complexity},risk={risk}", "intake"))
        hlm = HypothesisLifecycleManager()
        for idx, prop in enumerate(hypotheses or [], 1):
            hid = f"{task_id}-h{idx}"
            hlm.propose(HypothesisRecord(hid, prop))
            hlm.transition(hid, "EVALUATING")

        # Plane C: Metacognitive strategy selection
        meta = self.metacog.adapt(
            structure=structure,
            uncertainty=uncertainty,
            trace=MetacognitiveTrace(strategy_id="init", attempts=1, consecutive_failures=0, last_info_gain=0.5),
        )

        # Plane N: Unified Resource Economy (task-scoped budget pool)
        task_economy = CognitiveResourceEconomy()
        req_tokens = 150 if complexity == "simple" else 800
        req_tools = 1 if complexity == "simple" else 5
        req_agents = 0 if complexity == "simple" else 1
        bud_ok, bud_msg = task_economy.allocate(req_tokens=req_tokens, req_tools=req_tools, req_agents=req_agents)
        if not bud_ok:
            return {"accepted": False, "reason": bud_msg, "is_authorization_grant": False}

        # Plane I: Adversarial plan review for deliberative / non-trivial plans
        adv_review = None
        if plan_nodes:
            adv_review = self.adversarial.review(
                nodes=plan_nodes,
                edges=list(plan_edges or []),
                fragile_assumptions=[],
                has_fallback=has_fallback,
            )

        # Delegate core execution cycle to V20CognitiveOS (GCW, Attention, Twin, Invariants)
        v20_res = self.v20.run_cognitive_cycle(
            task_id=task_id,
            objective=objective,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
        )
        if not v20_res.get("accepted"):
            return v20_res

        # Plane D: Hierarchical World Projection
        hier = HierarchicalWorldProjection.build(
            twin=self.v20.twin,
            task_id=task_id,
            dependencies=[f"{u}->{v}" for u, v in (plan_edges or [])],
            portfolio_summary=v20_res.get("portfolio"),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        return {
            "accepted": True,
            "task_id": task_id,
            "loop": v20_res["loop"],
            "strategy": meta["next_strategy"],
            "situation_layers": sit.summary_layers(),
            "active_hypotheses": len(hlm.active_competing()),
            "adversarial_review": adv_review,
            "hierarchical_world": {"micro_caps": hier.micro["capability_count"], "meso_deps": len(hier.meso["dependencies"])},
            "invariants": v20_res["invariants"],
            "calibration": v20_res["calibration"],
            "elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
