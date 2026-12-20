"""V24 Stages 12-13 & 15: V24CognitiveOS — Adaptive Intelligence & Scientific Self-Optimization."""
from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Optional

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .clof_bayesian_skills import (
    HierarchicalBetaModel,
    MetaStrategyPolicy,
    StrategyPerformanceOptimizer,
)
from .clof_experiments_eval import (
    DoublyRobustEvaluator,
    DriftMonitor,
    RewardIntegrityGuard,
)
from .clof_trace_attribution import (
    CognitiveProcessEvent,
    CognitiveRunTrace,
    OutcomeAttributionEngine,
    OutcomeVector,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v23_os import V23CognitiveOS


class V24CognitiveOS:
    """Unified CLOF + V23/V22/V21/V20/Omega Cognitive Operating System."""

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
        self.ctx.register_layer("v24", self)
        self.v23 = V23CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.bayes = HierarchicalBetaModel()
        self.optimizer = StrategyPerformanceOptimizer()
        self.meta_policy = MetaStrategyPolicy()
        self.skills = self.ctx.skills
        self.attribution = OutcomeAttributionEngine()
        self.ope = DoublyRobustEvaluator()
        self.reward_guard = RewardIntegrityGuard()
        self.drift = DriftMonitor(baseline_mean=0.85)

    def run_self_optimizing_cycle(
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
        outcome_correctness: float = 0.9,
        extract_skill_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # 1. Delegate governed V23 cycle (Goals, Strategy, CPG, Envelope, Persistence)
        v23_res = self.v23.run_governed_cognitive_cycle(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
        )
        if not v23_res.get("accepted"):
            return v23_res

        # 2. Construct CognitiveRunTrace (preserve missing token telemetry as None)
        run_id = f"run_{task_id}"
        graph_id = v23_res.get("graph_id", f"cpg_{task_id}")
        strat_id = v23_res["strategy_id"]
        trace = CognitiveRunTrace(run_id, task_id, project_id, strat_id, graph_id, graph_revision=1)
        trace.append_event(
            CognitiveProcessEvent(
                event_id=f"ev_sel_{task_id}",
                run_id=run_id,
                task_id=task_id,
                event_type="STRATEGY_SELECTED",
                correlation_id=task_id,
                component_id=strat_id,
                component_version="24.0",
                evidence_refs=[f"cpg:{graph_id}"],
                duration_ms=v23_res["elapsed_ms"],
            )
        )
        trace.append_event(
            CognitiveProcessEvent(
                event_id=f"ev_ver_{task_id}",
                run_id=run_id,
                task_id=task_id,
                event_type="VERIFICATION_COMPLETED",
                correlation_id=task_id,
                component_id="invariant_registry",
                component_version="24.0",
                evidence_refs=[f"inv:{v23_res['invariants']['checked_count']}"],
            )
        )

        # 3. OutcomeVector & Attribution & Hierarchical Bayes update
        outcome = OutcomeVector(
            correctness=outcome_correctness,
            completeness=1.0,
            evidence_quality=0.9,
            verification_quality=0.95 if v23_res["invariants"]["passed"] else 0.0,
            constraint_satisfied=True,
            latency_ms=v23_res["elapsed_ms"],
        )
        _, attrs = self.attribution.attribute(trace=trace, outcome=outcome, basis_kind="direct_observation")
        self.bayes.record_outcome(family=problem_class, category=strat_id, succeeded=outcome.satisfies_floor())
        bayes_est = self.bayes.estimate(family=problem_class, category=strat_id, min_samples=3)
        drift_stat = self.drift.update(outcome_correctness)

        # 4. Optional CognitiveSkillTemplate extraction (only if outcome meets floor)
        skill_extracted = False
        if extract_skill_id:
            sk_ok, sk_obj = self.skills.extract_from_run(
                template_id=extract_skill_id,
                version="1.0",
                task_class=problem_class,
                trace=trace,
                outcome=outcome,
            )
            skill_extracted = sk_ok
            w_store = self.ctx.writable_store
            if sk_ok and w_store is not None:
                w_store.save_clof_skill_template(
                    template_id=extract_skill_id,
                    version="1.0",
                    project_id=project_id,
                    task_class=problem_class,
                    lifecycle_state=sk_obj.state,
                    template_dict=asdict(sk_obj),
                )

        w_store_trace = self.ctx.writable_store
        if w_store_trace is not None:
            w_store_trace.save_clof_trace(
                run_id=run_id,
                task_id=task_id,
                project_id=project_id,
                strategy_id=strat_id,
                graph_id=graph_id,
                graph_revision=1,
                trace_dict=trace.to_dict(),
                outcome_dict=asdict(outcome),
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "accepted": True,
            "task_id": task_id,
            "run_id": run_id,
            "loop": v23_res["loop"],
            "strategy_id": strat_id,
            "attribution_count": len(attrs),
            "bayes_posterior": bayes_est,
            "drift": drift_stat,
            "skill_extracted": skill_extracted,
            "elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
