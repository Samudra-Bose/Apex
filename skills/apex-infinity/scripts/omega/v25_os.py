"""V25 Stages 15-16: ModelScorecard, V25 Ablation & Stress Harness, and Unified V25CognitiveOS."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .belief_control import BeliefEntry, BeliefSpaceState, DecisionContext
from .gwsif_collective_learning import (
    CollectiveWorldReconciler,
    ContinualWorldLearner,
    NeuroSymbolicVerifier,
    SimulationBudgetTracker,
    V25TelemetryRecorder,
)
from .gwsif_planning_uncertainty import (
    ActivePerceptionPlanner,
    BeliefSpaceModelPlanner,
    ModelUncertaintyMonitor,
    OptionPlanner,
    RobustDecisionEvaluator,
)
from .gwsif_world_dynamics import (
    ActionSchema,
    DynamicCausalWorld,
    GenerativeFutureEngine,
    TransitionModel,
    WorldEntity,
    WorldStateProjection,
    calibration_summary,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v23_intelligence_control import ScenarioSpec
from .v24_os import V24CognitiveOS


@dataclass
class ModelScorecard:
    model_id: str
    model_version: str
    one_step_mae: float
    multi_step_mae: float
    brier: float
    log_loss: float
    ece: float
    ood_abstention_ok: bool
    robust_outperforms_brittle: bool
    active_perception_evsi: float


class V25AblationHarness:
    """Controlled seeded ablations & adversarial robustness evaluation for GWSIF."""

    def run_scorecard_and_ablations(self) -> Dict[str, Any]:
        # 1. Calibration + prediction accuracy
        tm = TransitionModel(model_id="tm_score", model_version="25.0", mode="deterministic")
        act = ActionSchema("step", "Advance state", effects={"progress": 0.4})
        err_1 = tm.validate_action_effects(
            action=act,
            pre_state={"progress": 0.2},
            observed_post_state={"progress": 0.58},
        )["mean_abs_error"]

        gfe = GenerativeFutureEngine(max_depth=4)
        ro = gfe.rollout_trajectory(
            rollout_id="ro_mstep",
            initial_state={"progress": 0.0},
            actions=[act, act],
            transition_model=tm,
        )
        err_multi = abs(0.76 - ro.terminal_state["progress"])

        cal = calibration_summary([0.85, 0.2, 0.9, 0.1], [1, 0, 1, 0])

        # 2. Adversarial robustness scenarios:
        #    (a) model misspecification / disagreement vs exploitation guard
        safe = ActionSchema("safe", "Safe change", effects={"score": 0.45}, reversible=True)
        exploit = ActionSchema("exploit", "Uncertain exploit", effects={"score": 0.95}, reversible=True)
        tm_opt = TransitionModel(model_id="tm_opt", uncertainty_floor=0.05)
        tm_con = TransitionModel(model_id="tm_con", uncertainty_floor=0.25)
        orig_pred = tm_con.predict

        def _shift_predict(*, state, action, control=None, assumptions=None):
            res = orig_pred(state=state, action=action, control=control, assumptions=assumptions)
            if action.action_id == "exploit":
                res.predicted_post_state["score"] = state.get("score", 0.0) + 0.05
            return res

        tm_con.predict = _shift_predict  # type: ignore[method-assign]

        planner = BeliefSpaceModelPlanner(max_depth=1, exploitation_penalty_weight=1.2, uncertainty_tolerance=0.15)
        bstate = BeliefSpaceState("ab_t", 1, 0, 1, [BeliefEntry("b", "ok", "verified", 0.95)], [], [], [], [], 10)
        ctx = DecisionContext("ab_t", 1, 10, 0.7, "E2")

        naive_res = planner.plan(
            task_id="naive",
            initial_state={"score": 0.0},
            actions=[exploit, safe],
            transition_models=[tm_opt],
            value_fn=lambda s: s.get("score", 0.0),
            belief_state=bstate,
            context=ctx,
            horizon=1,
        )
        robust_res = planner.plan(
            task_id="robust",
            initial_state={"score": 0.0},
            actions=[exploit, safe],
            transition_models=[tm_opt, tm_con],
            value_fn=lambda s: s.get("score", 0.0),
            belief_state=bstate,
            context=ctx,
            horizon=1,
        )
        robust_outperforms_brittle = (
            naive_res["first_action"] == "exploit" and robust_res["first_action"] == "safe"
        )

        #    (b) distribution shift & OOD abstention
        ood = ModelUncertaintyMonitor(support_bounds={"load": (0.0, 1.0)}).assess(state={"load": 2.4})

        #    (c) active perception VOI
        ap = ActivePerceptionPlanner().decide_information_action(
            prior_probs=[0.5, 0.5],
            outcome_likelihoods=[[0.9, 0.1], [0.1, 0.9]],
            max_eu_with_sample=0.88,
            max_eu_prior=0.52,
            probe_cost=0.05,
            probe_risk=0.1,
        )

        #    (d) resource exhaustion simulation bound
        sbt = SimulationBudgetTracker(max_rollouts=1, max_total_steps=2)
        sbt.record_simulation(model_id="m", model_version="1", state_revision=1, action_key="a", rollout=ro)
        budget_ok, budget_msg = sbt.can_simulate(1)

        #    (e) dependency failure + DRO contingency
        rde = RobustDecisionEvaluator(ambiguity_radius=0.3)
        dep_eval = rde.evaluate_strategies(
            strategy_scenarios={
                "single_dep": [
                    ScenarioSpec("nom", "nominal", [], [0.1], 0.9, True),
                    ScenarioSpec("dep_fail", "failure", [], [0.95], 0.1, False),
                ],
                "redundant_dep": [
                    ScenarioSpec("nom", "nominal", [], [0.15], 0.82, True),
                    ScenarioSpec("dep_fail", "failure", [], [0.25], 0.72, True),
                ],
            }
        )

        card = ModelScorecard(
            model_id="gwsif_v25",
            model_version="25.0",
            one_step_mae=err_1,
            multi_step_mae=round(err_multi, 6),
            brier=cal["brier"],
            log_loss=cal["log_loss"],
            ece=cal["ece"],
            ood_abstention_ok=ood.abstain_model,
            robust_outperforms_brittle=robust_outperforms_brittle,
            active_perception_evsi=ap["evsi"],
        )
        return {
            "scorecard": asdict(card),
            "ablation": {
                "single_model_choice": naive_res["first_action"],
                "ensemble_guarded_choice": robust_res["first_action"],
                "active_perception_decision": ap["decision"],
                "dep_failure_selected_strategy": dep_eval["selected_strategy"],
                "resource_exhaustion_guarded": (not budget_ok and budget_msg == "simulation_rollout_budget_exhausted"),
            },
        }


class V25CognitiveOS:
    """Unified GWSIF (V25) + CLOF (V24) + V23/V22/V21/V20/Omega Cognitive Operating System."""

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
        self.ctx.register_layer("v25", self)
        self.v24 = V24CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.world_projection = WorldStateProjection()
        self.transition_model = TransitionModel(model_id="tm_v25_primary", model_version="25.0", mode="deterministic")
        self.conservative_model = TransitionModel(
            model_id="tm_v25_conserv",
            model_version="25.0",
            mode="probabilistic",
            uncertainty_floor=0.10,
        )
        self.causal_world = DynamicCausalWorld()
        self.future_engine = GenerativeFutureEngine(max_depth=4, max_branches=8)
        self.ood_monitor = ModelUncertaintyMonitor(support_bounds={"uncertainty": (0.0, 1.0), "progress": (-0.5, 2.0)})
        self.planner = BeliefSpaceModelPlanner(future_engine=self.future_engine, max_depth=2, max_expansions=8)
        self.robust_eval = RobustDecisionEvaluator()
        self.active_perception = ActivePerceptionPlanner()
        self.option_planner = OptionPlanner()
        self.reconciler = CollectiveWorldReconciler()
        self.ns_verifier = NeuroSymbolicVerifier(invariant_registry=self.ctx.invariants)
        self.continual_learner = ContinualWorldLearner(transition_model=self.transition_model)
        self.sim_budget = SimulationBudgetTracker()
        self.telemetry = V25TelemetryRecorder(
            store_provider=lambda: self.ctx.writable_store,
            ledger_provider=lambda: self.ctx.writable_ledger,
        )
        self.ablation = V25AblationHarness()

    def run_world_cognitive_cycle(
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
        state_signals: Optional[Dict[str, float]] = None,
        candidate_actions: Optional[List[ActionSchema]] = None,
        observed_outcome: Optional[float] = None,
        outcome_correctness: float = 0.9,
        extract_skill_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # Project minimal typed world entity state (derived, project-isolated)
        sig = dict(state_signals or {"progress": 0.1, "uncertainty": uncertainty})
        rev = self.world_projection.upsert_entity(
            WorldEntity(
                entity_id=f"task_env:{task_id}",
                kind="task_environment",
                project_id=project_id,
                properties=sig,
                observed_at=1,
                uncertainty=uncertainty,
            )
        )
        snap = self.world_projection.project(
            snapshot_id=f"snap_{task_id}_{rev}",
            project_id=project_id,
            now_step=1,
            assumptions=[f"risk:{risk}", f"complexity:{complexity}"],
        )

        # Fast reflex path vs full GWSIF deliberative world-model cycle
        deliberative = complexity != "simple" or uncertainty > 0.30 or risk in ("R2", "R3") or bool(candidate_actions)
        ood_res = self.ood_monitor.assess(state=sig, ensemble_disagreement=0.05)

        plan_res: Optional[Dict[str, Any]] = None
        ns_res: Optional[Dict[str, Any]] = None
        ap_res: Optional[Dict[str, Any]] = None
        disagreement = 0.0

        if deliberative and not ood_res.abstain_model:
            acts = candidate_actions or [
                ActionSchema("verify_first", "Run targeted verification", effects={"progress": 0.4}, reversible=True),
                ActionSchema("apply_step", "Execute bounded patch", effects={"progress": 0.7}, reversible=reversible),
            ]
            bstate = BeliefSpaceState(
                task_id=task_id,
                revision=rev,
                current_step=1,
                gcw_version=rev,
                beliefs=[BeliefEntry(f"b_{task_id}", objective, "provisional", max(0.1, 1.0 - uncertainty))],
                active_hypotheses=[],
                contradictions=snap.contradictions,
                stale_belief_ids=snap.stale_entity_ids,
                unknowns=snap.unknowns,
                resource_budget=20,
            )
            ctx = DecisionContext(
                task_id=task_id,
                belief_revision=rev,
                budget_remaining=20,
                risk_limit=0.8 if risk in ("R0", "R1") else 0.65,
                required_verification="E2",
            )
            plan_res = self.planner.plan(
                task_id=task_id,
                initial_state=sig,
                actions=acts,
                transition_models=[self.transition_model, self.conservative_model],
                value_fn=lambda st: float(st.get("progress", 0.0)),
                belief_state=bstate,
                context=ctx,
                horizon=1,
                ood_monitor=self.ood_monitor,
            )
            selected_plan = plan_res.get("selected_plan")
            if selected_plan is not None:
                disagreement = selected_plan.epistemic_uncertainty
            if uncertainty > 0.35:
                ap_res = self.active_perception.decide_information_action(
                    prior_probs=[0.5, 0.5],
                    outcome_likelihoods=[[0.85, 0.15], [0.15, 0.85]],
                    max_eu_with_sample=0.85,
                    max_eu_prior=0.55,
                    probe_cost=0.05,
                    probe_risk=0.1,
                )
            ns_res = self.ns_verifier.verify_proposal(
                claim_id=f"plan_{task_id}",
                proposal_payload={
                    "authorized": authorized,
                    "abstained": ood_res.abstain_model,
                    "contradictions": len(snap.contradictions),
                },
                hard_constraints=[
                    ("must_be_authorized", lambda p: p["authorized"] is True),
                    ("no_world_contradictions", lambda p: p["contradictions"] == 0),
                ],
            )

        # Delegate governed execution & CLOF optimization to V24CognitiveOS
        v24_res = self.v24.run_self_optimizing_cycle(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            outcome_correctness=outcome_correctness,
            extract_skill_id=extract_skill_id,
        )
        if not v24_res.get("accepted"):
            return v24_res

        # Continual real-outcome calibration strictly if genuine observed_outcome provided
        cal_update = None
        if observed_outcome is not None:
            cal_update = asdict(
                self.continual_learner.record_prediction_error(
                    update_id=f"cal_{task_id}",
                    predicted_value=float(sig.get("progress", 0.1)),
                    observed_value=float(observed_outcome),
                    observed_at=1,
                    is_simulation=False,
                )
            )

        persisted = None
        if not self.ctx.config.read_only and (self.ctx.config.db_path is not None or self.ctx.config.ledger_path is not None or self.ctx._store is not None or self.ctx._ledger is not None):
            persisted = self.telemetry.record_world_cycle(
                task_id=task_id,
                project_id=project_id,
                snapshot_id=snap.snapshot_id,
                model_id=self.transition_model.model_id,
                model_version=self.transition_model.model_version,
                ensemble_disagreement=disagreement,
                abstained=ood_res.abstain_model,
                calibration_error=self.transition_model.calibration_error_ewma,
                metrics={"deliberative": deliberative},
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        return {
            **v24_res,
            "v25_mode": "deliberative_gwsif" if deliberative else "reflex_gwsif",
            "snapshot_id": snap.snapshot_id,
            "ood_abstained": ood_res.abstain_model,
            "planner_first_action": plan_res.get("first_action") if plan_res else None,
            "active_perception": ap_res,
            "neuro_symbolic": ns_res,
            "calibration_update": cal_update,
            "v25_persisted": persisted,
            "v25_elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
