"""V23 Stage 14: V23CognitiveOS — Cognitive Strategy Fabric & Governed Autonomy System."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .strategy_fabric import (
    GoalNode,
    HierarchicalGoalManager,
    StrategyPlan,
    StrategySynthesizer,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v22_os import V22CognitiveOS
from .v23_autonomy_execution import (
    AutonomyEnvelope,
    AutonomyLevel,
    DecisionReconstructor,
    compile_cpg_to_execution_dag,
)
from .v23_intelligence_control import (
    ModelPortfolioRegistry,
    ScenarioSpec,
    StrategicForesightEngine,
    select_collective_topology,
)


class V23CognitiveOS:
    """Unified V23 Cognitive Strategy Fabric & Governed Autonomy System over V22/V21/V20/Omega."""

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
        self.ctx.register_layer("v23", self)
        self.v22 = V22CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.synthesizer = StrategySynthesizer()
        self.models = ModelPortfolioRegistry()
        self.foresight = StrategicForesightEngine()
        self.autonomy = self.ctx.governor
        self.reconstructor = DecisionReconstructor()

    def run_governed_cognitive_cycle(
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
        strategy_candidates: Optional[List[StrategyPlan]] = None,
        model_outputs: Optional[List[Tuple[str, str, float]]] = None,
        scenarios: Optional[List[ScenarioSpec]] = None,
        envelope: Optional[AutonomyEnvelope] = None,
        requested_action_class: str = "read_only_analysis",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # 1. Hierarchical Goals (preserve user primary intent)
        goals = HierarchicalGoalManager()
        goals.add_goal(GoalNode(f"g_{task_id}", "task", "user_specified", objective, "verified_completion"))

        # 2. Adaptive Strategy Synthesis -> Cognitive Process Graph
        cands = list(strategy_candidates or [
            StrategyPlan(
                strategy_id="strat_light" if complexity == "simple" else "strat_delib",
                problem_class=problem_class,
                processes=("perception", "planning", "verification") if complexity == "simple" else ("perception", "situation_modeling", "belief_estimation", "causal_analysis", "adversarial_review", "verification"),
                expected_quality=0.80 if complexity == "simple" else 0.92,
                resource_cost=0.10 if complexity == "simple" else 0.35,
                risk_score=0.05 if risk in ("R0", "R1") else 0.25,
                reversible=reversible,
            )
        ])
        strat, cpg = self.synthesizer.synthesize_and_select(
            task_id=task_id,
            problem_class=problem_class,
            candidates=cands,
            budget_limit=0.8,
            risk_limit=0.7,
        )
        if not strat:
            return {"accepted": False, "reason": "no_feasible_strategy", "is_authorization_grant": False}

        # 3. Compile CPG -> ExecutionDAG
        dag_ok, dag_or_err = compile_cpg_to_execution_dag(cpg, risk_class=risk)
        if not dag_ok:
            return {"accepted": False, "reason": dag_or_err, "is_authorization_grant": False}

        # 4. Model Portfolio ensemble + explicit Abstention check
        model_eval = None
        if model_outputs is not None:
            model_eval = self.models.ensemble_evaluate(model_outputs, min_independent_sources=1)
            if model_eval.get("abstain"):
                return {"accepted": False, "reason": "model_portfolio_abstained", "model_eval": model_eval, "is_authorization_grant": False}

        # 5. Strategic Foresight (deliberative / when scenarios provided)
        foresight_res = self.foresight.evaluate_portfolio(scenarios) if scenarios else None

        # 6. Collective Topology selection
        topology = select_collective_topology(
            complexity=complexity,
            risk=risk,
            needs_independent_review=(risk in ("R2", "R3")),
            deterministic_sufficient=(complexity == "simple"),
        )

        # 7. Governed Autonomy Envelope validation
        eff_env = envelope or AutonomyEnvelope(
            envelope_id=f"env_{task_id}",
            task_id=task_id,
            level=AutonomyLevel.LEVEL_A_RECOMMEND if complexity == "simple" else AutonomyLevel.LEVEL_C_BOUNDED_EXEC,
            allowed_capabilities=("default_exec",),
            max_delegation_depth=2,
            reversible_only=reversible,
            permitted_workspace=".",
            expiry_step=100,
        )
        auth_ok, auth_msg = self.autonomy.authorize_proposal(
            envelope=eff_env,
            capability_id="default_exec",
            action_class=requested_action_class,
            reversible=reversible,
            workspace_path=".",
            current_step=1,
        )
        if not auth_ok:
            return {"accepted": False, "reason": f"autonomy_envelope_blocked:{auth_msg}", "is_authorization_grant": False}

        # 8. Delegate belief-space cycle + persistence + shields to V22CognitiveOS
        v22_res = self.v22.run_belief_space_cycle(
            task_id=task_id,
            objective=objective,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            authorized=authorized,
            project_id=project_id,
        )
        if not v22_res.get("accepted"):
            return v22_res

        # 9. Persist AutonomyEnvelope + CPG snapshot + checkpoint if operational store configured
        graph_id = f"cpg_{task_id}"
        persisted_v23 = False
        st = self.ctx.writable_store
        if st is not None:
            e_ok, e_msg = st.save_autonomy_envelope(
                envelope_id=eff_env.envelope_id,
                task_id=task_id,
                project_id=project_id,
                autonomy_level=eff_env.level.value,
                allowed_capabilities=list(eff_env.allowed_capabilities),
                max_delegation_depth=eff_env.max_delegation_depth,
                reversible_only=eff_env.reversible_only,
                permitted_workspace=eff_env.permitted_workspace,
                expires_at_step=eff_env.expiry_step,
                explicit_approval_grant=eff_env.explicit_approval_grant,
                lifecycle_state="DRAFT",
            )
            if not e_ok:
                return {"accepted": False, "reason": f"envelope_persist_failed:{e_msg}"}
            st.transition_autonomy_envelope(envelope_id=eff_env.envelope_id, project_id=project_id, new_state="VALIDATED", expected_revision=1)
            st.transition_autonomy_envelope(envelope_id=eff_env.envelope_id, project_id=project_id, new_state="ACTIVE", expected_revision=2)

            c_ok, c_msg = st.save_cpg_snapshot(
                graph_id=graph_id,
                graph_revision=1,
                task_id=task_id,
                project_id=project_id,
                strategy_id=strat.strategy_id,
                goal_ids=[f"g_{task_id}"],
                nodes=[{"node_id": nid, "kind": n.kind, "purpose": n.purpose} for nid, n in cpg.nodes.items()],
                edges=[{"src": e.src, "relation": e.relation, "dst": e.dst} for e in cpg.edges],
                loops=[{"loop_id": lid, "entry": lp.entry_node, "feedback_src": lp.feedback_src, "max_iterations": lp.max_iterations} for lid, lp in cpg.loops.items()],
                envelope_id=eff_env.envelope_id,
            )
            if not c_ok:
                return {"accepted": False, "reason": f"cpg_persist_failed:{c_msg}"}
            st.save_cpg_checkpoint(
                checkpoint_id=f"ckpt_init_{graph_id}_r1",
                graph_id=graph_id,
                graph_revision=1,
                evidence_refs=[f"v23_init_{task_id}"],
                revision=1,
            )
            persisted_v23 = True

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "accepted": True,
            "task_id": task_id,
            "graph_id": graph_id,
            "envelope_id": eff_env.envelope_id,
            "persisted": persisted_v23,
            "loop": v22_res["loop"],
            "strategy_id": strat.strategy_id,
            "cpg_nodes": len(cpg.nodes),
            "execution_dag_nodes": len(dag_or_err.nodes),
            "topology": topology,
            "autonomy_level": eff_env.level.value,
            "model_eval": model_eval,
            "foresight": foresight_res,
            "invariants": v22_res["invariants"],
            "elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
