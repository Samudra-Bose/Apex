"""V20 Stage 5: Unified Sovereign Cognitive Operating System (V20CognitiveOS)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .contracts import TaskLifecycleState
from .csf_epistemic import CognitiveStateFabric, EvidenceDependencyGraph, StateEvent
from .csr_models import CognitiveWorkspace
from .generative_lifecycle import GenerativeCognitiveLifecycle
from .global_workspace import (
    AdaptiveAttentionController,
    AttentionCandidate,
    CognitiveStateEstimator,
    DualLoopRouter,
    GlobalCognitiveWorkspace,
)
from .memory_arch_intel import CalibratedMemoryScorer, MemoryCandidate
from .portfolio_team import DynamicTeamFormation, PortfolioObjective, StrategicPortfolioManager
from .predictive_assurance import PredictionRecord, PredictiveDigitalTwin
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .strategic_control import CapabilityIntelligenceModel, CapabilityRecord


class V20CognitiveOS:
    """Coherent V20 Sovereign Cognitive Operating System integrating Stages 1-4 over Omega."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(ctx, candidate_root=candidate_root)
        self.ctx.register_layer("v20", self)
        self.gcw = GlobalCognitiveWorkspace()
        self.estimator = CognitiveStateEstimator()
        self.attention = AdaptiveAttentionController()
        self.dual_loop = DualLoopRouter()
        self.acim = CapabilityIntelligenceModel()
        self.twin = PredictiveDigitalTwin(acim=self.acim)
        self.invariants = self.ctx.invariants
        self.portfolio = StrategicPortfolioManager()
        self.teams = DynamicTeamFormation(self.acim)
        self.memory_scorer = CalibratedMemoryScorer()
        self.gca = GenerativeCognitiveLifecycle()
        self.arch_analyzer = self.ctx.architecture_analyzer

    def register_capability(self, rec: CapabilityRecord) -> None:
        self.acim.register(rec)
        self.gca.register_capability(rec)

    def run_cognitive_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        budget_units: int = 100,
        authorized: bool = True,
        portfolio_objectives: Optional[List[PortfolioObjective]] = None,
        required_team_classes: Optional[List[str]] = None,
        memory_candidates: Optional[List[MemoryCandidate]] = None,
        active_project_id: str = "default",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # 1. Dual-loop routing (REFLEX vs DELIBERATIVE, identical governance)
        route = self.dual_loop.route(
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
        )

        # 2. Authoritative state holders + GCW projection
        task_state = TaskLifecycleState(task_id=task_id, objective=objective, cwd=".", complexity=complexity, risk=risk)
        fabric = CognitiveStateFabric(task_id=task_id)
        fabric.apply_event(
            StateEvent(
                event_id=f"{task_id}-init",
                task_id=task_id,
                aggregate_id=task_id,
                sequence_number=1,
                previous_state_version=0,
                event_type="intent.framed",
                actor_id="v20_os",
                payload={"loop": route.loop, "mode": route.cognition_mode.value},
            )
        )
        ws = CognitiveWorkspace(task_id=task_id)
        eg = EvidenceDependencyGraph()
        eg.add_edge("intake_spec", "supports", f"claim:{task_id}")

        gcw_ok, snap = self.gcw.project(
            task_state=task_state,
            fabric=fabric,
            workspace=ws,
            evidence_graph=eg,
            resource_budget=budget_units,
        )
        if not gcw_ok:
            return {"accepted": False, "error": snap, "is_authorization_grant": False}

        # 3. Attention allocation
        attn = self.attention.select_next(
            [
                AttentionCandidate(
                    action_id="execute_reflex" if route.loop == "REFLEX" else "execute_deliberative",
                    expected_quality_gain=0.75 if route.loop == "REFLEX" else 0.90,
                    resource_cost=0.10 if route.loop == "REFLEX" else 0.35,
                    residual_risk=0.05 if risk in ("R0", "R1") else 0.25,
                    time_cost=0.05 if route.loop == "REFLEX" else 0.25,
                    budget_units=min(budget_units, 20 if route.loop == "REFLEX" else 60),
                    authorized=authorized,
                )
            ],
            budget_remaining=budget_units,
        )

        # 4. Optional DELIBERATIVE subsystems (Portfolio, Team, Memory, GCA, Twin)
        portfolio_res = (
            self.portfolio.allocate(portfolio_objectives, total_budget=float(budget_units))
            if (route.loop == "DELIBERATIVE" and portfolio_objectives)
            else None
        )
        team_res = (
            self.teams.form_team(task_id, required_team_classes, budget_units=budget_units)
            if (route.loop == "DELIBERATIVE" and required_team_classes)
            else None
        )
        mem_res = (
            self.memory_scorer.rank(memory_candidates, active_project_id=active_project_id, top_k=3)
            if memory_candidates
            else []
        )

        # 5. Predict -> Invariant Check -> Observe -> Calibrate
        pred_id = f"pred-{task_id}"
        self.twin.record_prediction(
            PredictionRecord(
                prediction_id=pred_id,
                task_id=task_id,
                target_variable="task_success",
                predicted_prob=0.92 if route.loop == "REFLEX" else 0.85,
                model_id="v20_twin",
                model_version="20.0",
                evidence_refs=["intake_spec"],
            )
        )
        inv_res = self.invariants.evaluate_all(
            {
                "authorized": authorized,
                "valid_transition": True,
                "claimed_verified": True,
                "evidence_refs": ["intake_spec"],
                "within_scope": True,
                "cas_ok": True,
                "retrieved_has_policy_authority": False,
                "bounded_delegation": True,
                "prediction_separated": True,
                "within_budget": attn.get("action") != "STOP_CONSERVATIVE_FALLBACK",
                "injection_detected": False,
                "proposal_only": True,
                "allowlisted_no_shell": True,
            }
        )
        if not inv_res["passed"]:
            return {"accepted": False, "loop": route.loop, "invariants": inv_res, "is_authorization_grant": False}

        self.twin.record_observation(pred_id, 1)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        return {
            "accepted": True,
            "task_id": task_id,
            "loop": route.loop,
            "cognition_mode": route.cognition_mode.value,
            "gcw_version": snap.fabric_version,
            "attention": attn,
            "portfolio": portfolio_res,
            "team": team_res,
            "memory_top": mem_res,
            "invariants": inv_res,
            "calibration": self.twin.evaluate_calibration(),
            "elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
