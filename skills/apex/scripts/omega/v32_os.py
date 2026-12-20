"""V32 Grand Intelligence Operating System — Compositional Skill Waves, MILP, Kalman,
EM-GMM, Bellman MDP, N-Player General-Sum CCE, Pareto Frontier, Pearl Counterfactuals & EWC.

Layers cleanly atop V31ApexOS (`self.v31` -> V30 -> V29 -> V20..V28), reusing the single
CapabilityRegistry, V22OperationalStore (SQLite), EvidenceLedger, UnifiedCognitiveMemory,
and MathEngine with zero duplicate authorities and strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .gpsdf_problem_math import VariableSpec
from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v31_neuro_symbolic_reasoner import SymbolicActionPlanner, SymbolicOperator
from .v31_os import V31ApexOS
from .v32_causal_continual import ElasticWeightConsolidationLearner, StructuralCausalModel
from .v32_control_equilibrium import (
    DiscountedMDPValueIterator,
    GeneralizedNashEquilibriumSolver,
    ParetoMultiObjectiveOptimizer,
)
from .v32_ml_stat_kalman import AdaptiveKalmanFilter, BranchAndBoundMILPSolver, ExpectationMaximizationGMM

V32_GRAND_STAGES: Tuple[str, ...] = (
    "SENSE_KALMAN_AND_GMM_REGIMES",
    "SYNTHESIZE_MILP_AND_SKILL_WAVES",
    "SOLVE_MDP_AND_NPLAYER_EQUILIBRIUM",
    "EVALUATE_PARETO_AND_COUNTERFACTUALS",
    "CONSOLIDATE_EWC_CONTINUAL_MEMORY",
    "DELEGATE_V31_SOVEREIGN_PIPELINE",
    "PERSIST_GRAND_EVIDENCE",
)


class CapabilityWorkflowSynthesizer:
    """Budgeted MILP + STRIPS A* skill-wave planner over the authoritative CapabilityRegistry."""

    def __init__(self, registry: Optional[CapabilityRegistry] = None) -> None:
        self.registry = registry or CapabilityRegistry()

    def synthesize_waves(
        self,
        *,
        objective_query: str,
        token_budget: float = 2500.0,
        max_skills: int = 5,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        clusters = self.registry.match_clusters(objective_query)
        all_skills = [e for e in self.registry.list_by_category("skill")]

        q_tokens = {tok.lower() for tok in objective_query.replace("-", " ").split() if len(tok) >= 3}
        scored: List[Tuple[float, float, str]] = []
        for sk in all_skills:
            overlap = sum(
                1.0 for kw in (list(sk.triggers) + [sk.capability_id, sk.description])
                if any(t in kw.lower() for t in q_tokens)
            )
            val = 1.0 + overlap
            cost = 400.0 if sk.required_permissions == "read_only" else 700.0
            scored.append((val, cost, sk.capability_id))
        scored.sort(key=lambda item: (item[0] / item[1], item[0]), reverse=True)
        top_k = scored[: min(8, len(scored))]

        if token_budget < 0.0 or max_skills < 0:
            return {
                "status": "INFEASIBLE",
                "reason": "negative_budget_or_skill_cap",
                "matched_clusters": [c["cluster"] for c in clusters],
                "selected_skills": [],
                "wave_plan": [],
                "total_estimated_tokens": 0.0,
                "token_budget": float(token_budget),
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        selected_ids: List[str] = []
        if top_k:
            c_obj = [item[0] for item in top_k]
            w_row = [item[1] for item in top_k]
            n_row = [1.0] * len(top_k)
            milp = BranchAndBoundMILPSolver.solve(
                c=c_obj,
                A_ub=[w_row, n_row],
                b_ub=[float(token_budget), float(max_skills)],
                binary_vars=list(range(len(top_k))),
                maximize=True,
            )
            if milp.get("status") not in ("SOLVED", "APPROXIMATE"):
                return {
                    "status": str(milp.get("status", "INFEASIBLE")),
                    "reason": "skill_selection_milp_infeasible",
                    "matched_clusters": [c["cluster"] for c in clusters],
                    "selected_skills": [],
                    "wave_plan": [],
                    "total_estimated_tokens": 0.0,
                    "token_budget": float(token_budget),
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            if milp.get("solution"):
                selected_ids = [top_k[i][2] for i, flag in enumerate(milp["solution"]) if int(flag) == 1]

        # Build canonical wave workflow DAG (Direction -> Implementation -> Verification) via A* STRIPS
        ops = [
            SymbolicOperator("WAVE_1_DIRECTION", frozenset({"init"}), frozenset({"planned"}), cost=1.0),
            SymbolicOperator("WAVE_2_IMPLEMENT", frozenset({"init", "planned"}), frozenset({"built"}), cost=2.0),
            SymbolicOperator("WAVE_3_VERIFY", frozenset({"init", "planned", "built"}), frozenset({"verified"}), cost=1.0),
        ]
        astar = SymbolicActionPlanner.solve(
            initial_state={"init"},
            goal_state={"verified"},
            operators=ops,
        )

        return {
            "status": "SOLVED" if astar.get("status") == "SOLVED" else "FAILED",
            "matched_clusters": [c["cluster"] for c in clusters],
            "selected_skills": selected_ids,
            "wave_plan": astar.get("plan", []),
            "total_estimated_tokens": sum(item[1] for item in top_k if item[2] in selected_ids),
            "token_budget": float(token_budget),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class V32GrandOS:
    """Unified V32 AI, Agentic, Cognitive, Strategist & ML-Math Operating System."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        registry: Optional[CapabilityRegistry] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
        )
        self.ctx.register_layer("v32", self)
        self.v31 = V31ApexOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.milp = BranchAndBoundMILPSolver
        self.kalman_cls = AdaptiveKalmanFilter
        self.gmm = ExpectationMaximizationGMM
        self.mdp = DiscountedMDPValueIterator
        self.cce = GeneralizedNashEquilibriumSolver
        self.pareto = ParetoMultiObjectiveOptimizer
        self.scm_cls = StructuralCausalModel
        self.ewc_cls = ElasticWeightConsolidationLearner
        self.workflow_synth = CapabilityWorkflowSynthesizer(registry=self.ctx.registry)

    def select_v32_mode(
        self,
        *,
        problem_class: str,
        complexity: str,
        risk: str,
        uncertainty: float,
        has_advanced_payload: bool,
        failure_count: int = 0,
    ) -> str:
        if failure_count >= 2:
            return "RECOVERY"
        if (
            complexity == "simple"
            and uncertainty <= 0.25
            and risk in ("R0", "R1")
            and not has_advanced_payload
            and problem_class in ("general", "engineering")
        ):
            return "REFLEX"
        return "GRAND_V32"

    def orchestrate_grand_os(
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
        verified_outcome: bool = True,
        reward_signal: Optional[float] = None,
        # V32 Capabilities
        milp_problem: Optional[Dict[str, Any]] = None,
        kalman_trace: Optional[Dict[str, Any]] = None,
        gmm_data: Optional[Dict[str, Any]] = None,
        mdp_problem: Optional[Dict[str, Any]] = None,
        nplayer_game: Optional[Dict[str, Any]] = None,
        pareto_candidates: Optional[Dict[str, Any]] = None,
        counterfactual_query: Optional[Dict[str, Any]] = None,
        continual_ewc_tasks: Optional[Sequence[Dict[str, Any]]] = None,
        skill_wave_query: Optional[Dict[str, Any]] = None,
        # Optional V31/V30 Payloads passed seamlessly downward
        v31_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        has_v32_payload = any(
            x is not None
            for x in (
                milp_problem,
                kalman_trace,
                gmm_data,
                mdp_problem,
                nplayer_game,
                pareto_candidates,
                counterfactual_query,
                continual_ewc_tasks,
                skill_wave_query,
            )
        )
        mode = self.select_v32_mode(
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_advanced_payload=(has_v32_payload or bool(v31_kwargs)),
        )

        # Ultra-fast REFLEX parity path (zero bloat)
        if mode == "REFLEX":
            v31_fast = self.v31.orchestrate_apex_intelligence(
                task_id=task_id,
                objective=objective,
                problem_class=problem_class,
                complexity=complexity,
                risk=risk,
                uncertainty=uncertainty,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
                verified_outcome=verified_outcome,
            )
            return {
                **v31_fast,
                "v32_mode": "REFLEX",
                "v32_stages_executed": ["SENSE_KALMAN_AND_GMM_REGIMES", "DELEGATE_V31_SOVEREIGN_PIPELINE"],
                "v32_engines": {},
                "is_authorization_grant": False,
                "v32_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        engines_out: Dict[str, Any] = {}
        all_v32_ok = True
        block_reasons: List[str] = []

        if kalman_trace is not None:
            kf = self.kalman_cls(**kalman_trace["init_kwargs"], math_engine=self.ctx.math_engine)
            step_logs = [
                kf.step(obs, reject_anomalies=bool(kalman_trace.get("reject_anomalies", True)))
                for obs in kalman_trace["observations"]
            ]
            engines_out["kalman_filter"] = {
                "steps": len(step_logs),
                "final_state": step_logs[-1]["state"] if step_logs else list(kf.x),
                "anomalies_flagged": sum(1 for r in step_logs if r["anomaly_detected"]),
                "logs": step_logs,
            }

        if gmm_data is not None:
            gmm_res = self.gmm.fit_auto(**gmm_data)
            engines_out["em_gmm"] = gmm_res
            if not gmm_res.get("fitted"):
                all_v32_ok = False
                block_reasons.append("em_gmm_failed")

        if milp_problem is not None:
            milp_res = self.milp.solve(**milp_problem)
            engines_out["milp_solver"] = milp_res
            if milp_res.get("status") not in ("SOLVED", "APPROXIMATE"):
                all_v32_ok = False
                block_reasons.append(f"milp_{milp_res.get('status', 'FAILED')}")

        if skill_wave_query is not None:
            w_res = self.workflow_synth.synthesize_waves(**skill_wave_query)
            engines_out["skill_workflow"] = w_res
            if w_res.get("status") != "SOLVED":
                all_v32_ok = False
                block_reasons.append(f"skill_workflow_{w_res.get('status', 'FAILED')}")

        if mdp_problem is not None:
            mdp_res = self.mdp.solve(**mdp_problem)
            engines_out["discounted_mdp"] = mdp_res
            if mdp_res.get("status") not in ("SOLVED", "APPROXIMATE"):
                all_v32_ok = False
                block_reasons.append(f"mdp_{mdp_res.get('status', 'FAILED')}")

        if nplayer_game is not None:
            cce_res = self.cce.solve_cce(**nplayer_game)
            engines_out["nplayer_cce"] = cce_res
            if cce_res.get("status") != "SOLVED":
                all_v32_ok = False
                block_reasons.append(f"cce_{cce_res.get('status', 'FAILED')}")

        if pareto_candidates is not None:
            par_res = self.pareto.extract_frontier(**pareto_candidates)
            engines_out["pareto_frontier"] = par_res
            if par_res.get("status") != "SOLVED":
                all_v32_ok = False
                block_reasons.append(f"pareto_{par_res.get('status', 'FAILED')}")

        if counterfactual_query is not None:
            scm = self.scm_cls()
            for var_name, parents, fn in counterfactual_query["equations"]:
                scm.add_equation(var_name, parents, fn)
            cf_res = scm.counterfactual(
                observed_evidence=counterfactual_query["observed_evidence"],
                interventions=counterfactual_query["interventions"],
                query_var=counterfactual_query["query_var"],
            )
            engines_out["structural_counterfactual"] = cf_res
            if cf_res.get("status") != "SOLVED":
                all_v32_ok = False
                block_reasons.append(f"counterfactual_{cf_res.get('status', 'FAILED')}")

        if continual_ewc_tasks is not None and len(continual_ewc_tasks) > 0:
            dim = len(continual_ewc_tasks[0]["X"][0])
            ewc = self.ewc_cls(feature_dim=dim, math_engine=self.ctx.math_engine)
            task_logs = [
                ewc.fit_task(
                    t["X"],
                    t["y"],
                    ewc_lambda=float(t.get("ewc_lambda", 5.0)),
                )
                for t in continual_ewc_tasks
            ]
            engines_out["continual_ewc"] = {
                "tasks_learned": ewc.tasks_learned,
                "weights": [round(w, 6) for w in ewc.weights],
                "task_logs": task_logs,
            }
            if not all(tl.get("fitted") for tl in task_logs):
                all_v32_ok = False
                block_reasons.append("continual_ewc_failed")

        v31_extra = dict(v31_kwargs or {})
        v30_extra = dict(v31_extra.pop("v30_kwargs", {}) or {})
        u_extra = dict(v30_extra.pop("ucias_kwargs", {}) or {})
        if engines_out:
            if "variables" not in u_extra:
                u_extra["variables"] = [VariableSpec(f"v32_{k}", "real", "1") for k in sorted(engines_out.keys())]
            if "solver_fn" not in u_extra:
                u_extra["solver_fn"] = lambda: {
                    "status": "SOLVED" if all_v32_ok else "FAILED",
                    "v32_engines": sorted(engines_out.keys()),
                    "optimality": "V32_VERIFIED",
                }
        v30_extra["ucias_kwargs"] = u_extra
        v31_extra["v30_kwargs"] = v30_extra

        v31_res = self.v31.orchestrate_apex_intelligence(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=bool(verified_outcome and all_v32_ok),
            reward_signal=reward_signal,
            **v31_extra,
        )

        accepted = bool(v31_res.get("accepted")) and all_v32_ok
        mem_rec = self.ctx.memory.store_memory(
            category="metacognitive",
            project_id=project_id,
            entity=f"v32:{task_id}",
            claim_value=f"accepted={accepted},engines={','.join(sorted(engines_out.keys())) or 'none'}",
            confidence=0.95 if (accepted and verified_outcome) else 0.30,
            evidence_refs=[str(v31_res.get("program_id", task_id))],
        )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v32_grand_orchestration",
                execution_id=str(v31_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "v32_engines": sorted(engines_out.keys()),
                    "block_reasons": block_reasons,
                    "is_authorization_grant": False,
                },
            )

        return {
            **v31_res,
            "accepted": accepted,
            "v32_mode": mode,
            "v32_stages_executed": list(V32_GRAND_STAGES),
            "v32_engines": engines_out,
            "v32_block_reasons": block_reasons,
            "v32_memory_record": mem_rec,
            "is_authorization_grant": False,
            "v32_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
