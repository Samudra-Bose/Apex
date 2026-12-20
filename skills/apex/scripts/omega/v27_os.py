"""V27 Stage 14: V27CognitiveOS — Unified Predictive-Causal Intelligence & Governed Self-Evolution."""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .gpsdf_problem_math import UnitCheckExpr, VariableSpec
from .gpsdf_science_collective import ScientificSubmission
from .gwsif_world_dynamics import ActionSchema
from .pcif_self_evolution import (
    CognitiveOutcomeRecord,
    EmpiricalCapabilitySelfModel,
    GovernedCognitiveEvolution,
    PCIFResilienceGuard,
)
from .pcif_sim_control_agents import (
    ActiveVOIRouter,
    AdaptiveCognitiveController,
    DynamicSpecialistCoordinator,
    PCIFStrategicController,
    PredictiveCounterfactualSimulator,
    StrategyCandidate,
)
from .pcif_situation_causal import (
    GenerativeObservationWorldModel,
    PCIFCausalTemporalEngine,
    PCIFUncertaintyEngine,
    UnifiedSituationEngine,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v26_os import V26CognitiveOS


class V27CognitiveOS:
    """Unified PCIF (V27) + GPSDF (V26) + GWSIF (V25) + CLOF (V24) + V23/V22/V21/V20/Omega OS."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
        )
        self.ctx.register_layer("v27", self)
        self.v26 = V26CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        v25_layer = self.ctx.get_layer("v25") or getattr(self.v26, "v25")
        self.situation_engine = UnifiedSituationEngine(
            world_projection=v25_layer.world_projection,
        )
        self.world_obs_model = GenerativeObservationWorldModel(
            transition_model=v25_layer.transition_model,
        )
        self.causal_engine = PCIFCausalTemporalEngine(v25_layer.causal_world)
        self.uncertainty_engine = PCIFUncertaintyEngine(v25_layer.ood_monitor)
        self.simulator = PredictiveCounterfactualSimulator(v25_layer.future_engine)
        self.strategic = PCIFStrategicController(
            planner=v25_layer.planner,
            robust_eval=v25_layer.robust_eval,
        )
        self.voi_router = ActiveVOIRouter()
        self.cognitive_ctrl = AdaptiveCognitiveController()
        self.specialists = DynamicSpecialistCoordinator()
        self.self_model = EmpiricalCapabilitySelfModel()
        self.evolution = GovernedCognitiveEvolution()
        self.resilience = PCIFResilienceGuard(invariant_registry=self.ctx.invariants)

    def run_pcif_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        problem_class: str = "engineering",
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        observed_facts: Optional[List[str]] = None,
        state_signals: Optional[Dict[str, float]] = None,
        action_a: Optional[ActionSchema] = None,
        action_b: Optional[ActionSchema] = None,
        variables: Optional[List[VariableSpec]] = None,
        unit_checks: Optional[List[UnitCheckExpr]] = None,
        solver_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        specialist_submissions: Optional[List[ScientificSubmission]] = None,
        fence_token: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        admit_skill_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        # Optional fencing & idempotency enforcement on guarded operations
        if fence_token is not None or idempotency_key is not None:
            ok_f, msg_f = self.resilience.check_fencing_and_idempotency(
                task_id=task_id,
                idempotency_key=idempotency_key or f"idem_{task_id}",
                fence_token=fence_token or 1,
            )
            if not ok_f:
                return {
                    "accepted": False,
                    "task_id": task_id,
                    "reason": msg_f,
                    "is_authorization_grant": False,
                }

        ctrl = self.cognitive_ctrl.select_mode(
            task_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            needs_specialist_review=bool(specialist_submissions),
        )
        op_mode = ctrl["operating_mode"]

        # Fast REFLEX pathway preserving low overhead on trivial requests
        if op_mode == "REFLEX" and not (action_a or action_b or solver_fn or variables or unit_checks):
            v26_res = self.v26.solve_and_verify(
                problem_id=task_id,
                objective_text=objective,
                problem_class=problem_class,
                complexity=complexity,
                risk=risk,
                uncertainty=uncertainty,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
            )
            elapsed = round((time.perf_counter() - t0) * 1000.0, 4)
            cap_summary = self.self_model.record_run(
                capability_id="pcif_reflex",
                task_class=problem_class,
                succeeded=bool(v26_res.get("accepted")),
                latency_ms=elapsed,
            )
            return {
                **v26_res,
                "pcif_mode": "REFLEX",
                "capability_self_model": cap_summary,
                "is_authorization_grant": False,
                "v27_elapsed_ms": elapsed,
            }

        # 1. UNDERSTAND & ESTIMATE -> Unified Situation Envelope
        obs_list = list(observed_facts or [f"intent:{objective}"])
        sig = dict(state_signals or {"progress": 0.2, "uncertainty": uncertainty})
        sit = self.situation_engine.build_situation(
            task_id=task_id,
            user_intent=objective,
            observed_facts=obs_list,
            inferred_states={"operating_mode": op_mode, "signals": sig},
            project_id=project_id,
        )

        # 2. MODEL & UNCERTAINTY DECOMPOSITION
        unc_report = self.uncertainty_engine.decompose(
            state=sig,
            aleatoric=0.08,
            epistemic=uncertainty,
            measurement=0.05,
            model_disagreement=0.05,
            missing_info_count=len(sit.unknowns),
            conflicting_evidence_count=sit.state_estimate.unresolved_contradictions,
        )

        # 3. SIMULATE & STRATEGIZE (Action A vs Action B + Pareto)
        a_act = action_a or ActionSchema("opt_safe", "Verify and patch safely", effects={"progress": 0.45}, reversible=True)
        b_act = action_b or ActionSchema("opt_fast", "Aggressive direct change", effects={"progress": 0.65}, reversible=reversible)
        sim_eval = self.simulator.compare_actions(
            scenario_id=f"sim_{task_id}",
            initial_state=sig,
            action_a=a_act,
            action_b=b_act,
            transition_model=self.world_obs_model.transition_model,
            value_fn=lambda st: float(st.get("progress", 0.0)),
            horizon=2,
        )
        strat_eval = self.strategic.evaluate_candidates(
            candidates=[
                StrategyCandidate("cand_safe", sim_eval.action_a_value, 0.9 if a_act.reversible else 0.4, 0.8, 1.0),
                StrategyCandidate("cand_fast", sim_eval.action_b_value, 0.85 if b_act.reversible else 0.35, 0.75, 1.0),
            ],
            replan_on_shift=True,
            observed_drift=unc_report["distribution_shift_detected"],
        )

        # 4. ACQUIRE INFO (Active VOI Check)
        voi_action = self.voi_router.evaluate_probe(
            action_id=f"voi_{task_id}",
            kind="design_experiment" if uncertainty > 0.3 else "continue",
            prior_eu_by_decision={"cand_safe": 0.7, "cand_fast": 0.6},
            posterior_outcomes=[
                (0.5, {"cand_safe": 0.45, "cand_fast": 0.90}),
                (0.5, {"cand_safe": 0.85, "cand_fast": 0.20}),
            ],
            cost=0.05,
        )

        # 5. DYNAMIC SPECIALIST TEAM (if needed)
        team = self.specialists.form_team(operating_mode=op_mode)
        team_adj = (
            self.specialists.adjudicate_team(specialist_submissions)
            if specialist_submissions
            else None
        )

        # 6. AUTHORIZE & EXECUTE & OBSERVE & VERIFY via V26/V25/V24/V23/Omega
        v26_res = self.v26.solve_and_verify(
            problem_id=task_id,
            objective_text=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            variables=variables,
            unit_checks=unit_checks,
            solver_fn=solver_fn,
            admit_skill_id=admit_skill_id,
        )

        # 7. UPDATE SELF-MODEL & VERIFY OUTCOME LIFECYCLE SEPARATION
        elapsed = round((time.perf_counter() - t0) * 1000.0, 4)
        succeeded = bool(v26_res.get("accepted")) and v26_res.get("outcome_status") in ("SOLVED", "VERIFIED", "APPROXIMATE", "PARTIALLY_VERIFIED")
        outcome_rec = CognitiveOutcomeRecord(
            outcome_id=f"out_{task_id}",
            task_id=task_id,
            capability_id=f"pcif_{op_mode.lower()}",
            dispatched=True,
            observed=True,
            persisted=bool(self.ctx.writable_store is not None),
            verified=succeeded,
            succeeded=succeeded,
            latency_ms=elapsed,
            calibration_error=0.05 if succeeded else 0.4,
            evidence_refs=[sit.situation_id],
        )
        ok_sep, _msg_sep = self.resilience.verify_outcome_separation(outcome_rec)
        cap_summary = self.self_model.record_run(
            capability_id=f"pcif_{op_mode.lower()}",
            task_class=problem_class,
            succeeded=succeeded and ok_sep,
            latency_ms=elapsed,
            brier_error=outcome_rec.calibration_error,
            verification_failed=not ok_sep,
        )

        # 8. PERSIST COMPACT V27 PCIF RECORD IN EXISTING STORE & LEDGER
        store = self.ctx.writable_store
        ledger = self.ctx.writable_ledger
        stored_v27 = False
        if store is not None:
            payload = {
                "task_id": task_id,
                "pcif_mode": op_mode,
                "situation_id": sit.situation_id,
                "abstain_recommended": unc_report["abstain_recommended"],
                "recommended_alt": sim_eval.recommended_alternative,
                "voi_action": voi_action.kind,
                "outcome_verified": outcome_rec.verified,
            }
            stored_v27, _ = store.insert_fact(
                fact_id=f"v27_{task_id}_{uuid.uuid4().hex[:8]}",
                project_id=project_id,
                entity=f"pcif:{task_id}",
                predicate="pcif_cycle_summary",
                claim_value=json.dumps(payload, sort_keys=True, separators=(",", ":")),
                valid_from=0,
                evidence_refs=[sit.situation_id],
                confidence=sit.state_estimate.posterior_probability or 0.5,
            )
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="V27_PCIF_CYCLE",
                artifact_ref=sit.situation_id,
                payload={"pcif_mode": op_mode, "verified": outcome_rec.verified},
            )

        return {
            **v26_res,
            "pcif_mode": op_mode,
            "situation_id": sit.situation_id,
            "state_estimate": asdict(sit.state_estimate),
            "uncertainty_report": unc_report,
            "scenario_evaluation": asdict(sim_eval),
            "strategic_pareto": strat_eval,
            "active_voi": asdict(voi_action),
            "specialist_team": team,
            "specialist_adjudication": team_adj,
            "outcome_record": asdict(outcome_rec),
            "capability_self_model": cap_summary,
            "v27_persisted_fact": stored_v27,
            "is_authorization_grant": False,
            "v27_elapsed_ms": elapsed,
        }
