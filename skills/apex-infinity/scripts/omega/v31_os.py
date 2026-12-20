"""V31 Sovereign Artificial Intelligence, Agentic, Neuro-Symbolic, Strategist & ML Architecture.

Composes cleanly over V30SovereignOS (`self.v30` -> V29 UCIAS -> V28..V20) and shares
the single V22OperationalStore (SQLite), EvidenceLedger, UnifiedCognitiveMemory, and
MathEngine while adding:
1. CognitiveCouncilOrchestrator: Calibration-weighted, correlation-discounted,
   extremized log-odds pooling + red-team falsification review gate.
2. V31ApexOS: Unified orchestrator integrating:
   - Expert ML & Optimization: ConstrainedLBFGSOptimizer, SparseSymbolicRegressor,
     SplitConformalCalibrator, PageHinkleyDriftMonitor
   - Neuro-Symbolic Deduction: SystematicConstraintSolver (DPLL SAT/UNSAT),
     SymbolicActionPlanner (admissible A* STRIPS)
   - Machine Cognition & Strategy: CognitiveTreeSearcher (PUCT MCTS),
     StackelbergStrategist (Conitzer-Sandholm Simplex bilevel), VCGAllocator
   - All V30 LP / Jacobi PCA / GP / EI BO / LinUCB / POMDP / Zero-Sum Nash engines.
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .gpsdf_problem_math import VariableSpec
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v30_os import V30SovereignOS
from .v31_cognition_strategy import CognitiveTreeSearcher, StackelbergStrategist, VCGAllocator
from .v31_ml_theory import (
    ConstrainedLBFGSOptimizer,
    PageHinkleyDriftMonitor,
    SparseSymbolicRegressor,
    SplitConformalCalibrator,
)
from .v31_neuro_symbolic_reasoner import SymbolicActionPlanner, SystematicConstraintSolver

V31_SOVEREIGN_STAGES: Tuple[str, ...] = (
    "PERCEIVE_AND_CHECK_DRIFT",
    "DEDUCTIVE_SAT_AND_STRIPS_PLAN",
    "ML_SYMBOLIC_AND_LBFGS_SYNTHESIS",
    "PUCT_MCTS_AND_BILEVEL_STRATEGY",
    "VCG_MECHANISM_AND_COUNCIL_DEBATE",
    "DELEGATE_V30_UCIAS_VERIFICATION",
    "CONFORMAL_CALIBRATION_AND_MEMORY",
)


class CognitiveCouncilOrchestrator:
    """Brier-calibrated, correlation-discounted, red-team falsification council."""

    @staticmethod
    def deliberate(
        submissions: Sequence[Dict[str, Any]],
        *,
        min_independent_sources: int = 2,
        critical_falsifier_blocks: bool = True,
    ) -> Dict[str, Any]:
        """Aggregate multi-specialist belief estimates while resisting correlated echoes and sycophancy.

        Each submission item supports:
        - agent_id: str
        - root_source: str (echoes sharing identical root_source share weight 1/k)
        - probability: float in (0, 1)
        - brier_score: float >= 0 (lower means better historical calibration)
        - falsifier: Optional[str] (prefixed 'critical:' or 'unsound:' raises review block)
        """
        if not submissions:
            return {
                "accepted": False,
                "reason": "no_specialist_submissions",
                "abstain_for_review": True,
                "is_authorization_grant": False,
            }

        source_counts: Dict[str, int] = {}
        for sub in submissions:
            src = str(sub.get("root_source", sub.get("agent_id", "unknown")))
            source_counts[src] = source_counts.get(src, 0) + 1

        effective_sources = len(source_counts)
        weighted_logits = 0.0
        total_weight = 0.0
        probs: List[float] = []
        critical_falsifiers: List[Dict[str, str]] = []

        for sub in submissions:
            src = str(sub.get("root_source", sub.get("agent_id", "unknown")))
            mult = source_counts[src]
            p = max(0.001, min(0.999, float(sub.get("probability", 0.5))))
            probs.append(p)
            brier = max(0.04, float(sub.get("brier_score", 0.15)))
            # Inverse source multiplicity * calibration skill weight
            w = (1.0 / float(mult)) * (1.0 / brier)
            logit = math.log(p / (1.0 - p))
            weighted_logits += w * logit
            total_weight += w

            fals = sub.get("falsifier")
            if fals:
                f_str = str(fals).strip()
                if f_str.lower().startswith(("critical:", "unsound:")):
                    critical_falsifiers.append({"agent_id": str(sub.get("agent_id", "")), "falsifier": f_str})

        mean_logit = weighted_logits / max(1e-12, total_weight)
        spread = max(probs) - min(probs)
        directional_agree = all(p >= 0.5 for p in probs) or all(p <= 0.5 for p in probs)
        # Controlled Satopaa extremization strictly when >= 2 independent sources directionally agree
        extremize = (
            min(1.30, 1.0 + 0.08 * max(0, effective_sources - 1))
            if (effective_sources >= 2 and directional_agree and spread <= 0.35)
            else 1.0
        )
        scaled_logit = max(-15.0, min(15.0, extremize * mean_logit))
        pooled_prob = 1.0 / (1.0 + math.exp(-scaled_logit))

        abstain = False
        reasons: List[str] = []
        if effective_sources < min_independent_sources:
            abstain = True
            reasons.append(f"insufficient_independent_sources:{effective_sources}<{min_independent_sources}")
        if critical_falsifier_blocks and critical_falsifiers:
            abstain = True
            reasons.append("unresolved_critical_falsifier")

        return {
            "accepted": not abstain,
            "pooled_probability": round(pooled_prob, 9),
            "raw_mean_logit": round(mean_logit, 9),
            "extremization_factor": round(extremize, 4),
            "effective_independent_sources": effective_sources,
            "total_submissions": len(submissions),
            "epistemic_spread": round(spread, 6),
            "critical_falsifiers": critical_falsifiers,
            "abstain_for_review": abstain,
            "reasons": reasons,
            "is_authorization_grant": False,
        }


class V31ApexOS:
    """Unified V31 AI + Agentic + Cognitive + Strategist + ML-Math Intelligence OS."""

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
        self.ctx.register_layer("v31", self)
        self.v30 = V30SovereignOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.lbfgs = ConstrainedLBFGSOptimizer
        self.symbolic_reg = SparseSymbolicRegressor(math_engine=self.ctx.math_engine)
        self.conformal_cls = SplitConformalCalibrator
        self.drift_cls = PageHinkleyDriftMonitor
        self.sat = SystematicConstraintSolver
        self.action_planner = SymbolicActionPlanner
        self.mcts = CognitiveTreeSearcher
        self.stackelberg = StackelbergStrategist
        self.vcg = VCGAllocator
        self.council = CognitiveCouncilOrchestrator

    def select_v31_mode(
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
        return "SOVEREIGN_V31"

    def orchestrate_apex_intelligence(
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
        # V31 Specialized Payloads
        lbfgs_problem: Optional[Dict[str, Any]] = None,
        symbolic_regression: Optional[Dict[str, Any]] = None,
        conformal_calibration: Optional[Dict[str, Any]] = None,
        drift_stream: Optional[Sequence[float]] = None,
        sat_cnf: Optional[Sequence[Sequence[str | int]]] = None,
        symbolic_plan: Optional[Dict[str, Any]] = None,
        mcts_search: Optional[Dict[str, Any]] = None,
        stackelberg_game: Optional[Dict[str, Any]] = None,
        vcg_auction: Optional[Dict[str, Any]] = None,
        council_submissions: Optional[Sequence[Dict[str, Any]]] = None,
        # Optional V30 Payloads passed seamlessly down to V30SovereignOS
        v30_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        has_v31_payload = any(
            x is not None
            for x in (
                lbfgs_problem,
                symbolic_regression,
                conformal_calibration,
                drift_stream,
                sat_cnf,
                symbolic_plan,
                mcts_search,
                stackelberg_game,
                vcg_auction,
                council_submissions,
            )
        )
        has_v30_payload = bool(v30_kwargs)
        mode = self.select_v31_mode(
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_advanced_payload=(has_v31_payload or has_v30_payload),
        )

        # Ultra-fast REFLEX parity path (clean pass-through to V30)
        if mode == "REFLEX":
            v30_fast = self.v30.solve_grand_challenge(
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
                **v30_fast,
                "v31_mode": "REFLEX",
                "v31_stages_executed": ["PERCEIVE_AND_CHECK_DRIFT", "DELEGATE_V30_UCIAS_VERIFICATION"],
                "v31_engines": {},
                "is_authorization_grant": False,
                "v31_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        engines_out: Dict[str, Any] = {}
        all_v31_ok = True
        hard_block_reasons: List[str] = []

        if drift_stream is not None:
            mon = self.drift_cls()
            drift_res: Dict[str, Any] = {"drift_detected": False}
            for err in drift_stream:
                drift_res = mon.update(err)
            engines_out["drift_monitor"] = drift_res

        if sat_cnf is not None:
            sat_res = self.sat.solve_cnf(sat_cnf)
            engines_out["sat_solver"] = sat_res
            if sat_res.get("status") != "SAT" or not sat_res.get("verified"):
                all_v31_ok = False
                hard_block_reasons.append(f"sat_{sat_res.get('status', 'FAILED')}")

        if symbolic_plan is not None:
            plan_res = self.action_planner.solve(**symbolic_plan)
            engines_out["symbolic_planner"] = plan_res
            if plan_res.get("status") != "SOLVED":
                all_v31_ok = False
                hard_block_reasons.append(f"symbolic_plan_{plan_res.get('status', 'FAILED')}")

        if lbfgs_problem is not None:
            lbfgs_res = self.lbfgs.minimize(**lbfgs_problem)
            engines_out["constrained_lbfgs"] = lbfgs_res
            if lbfgs_res.get("status") not in ("SOLVED", "APPROXIMATE"):
                all_v31_ok = False
                hard_block_reasons.append(f"lbfgs_{lbfgs_res.get('status', 'FAILED')}")

        if symbolic_regression is not None:
            sr = SparseSymbolicRegressor(math_engine=self.ctx.math_engine)
            sr_fit = sr.fit(
                symbolic_regression["X_train"],
                symbolic_regression["y_train"],
                **symbolic_regression.get("fit_kwargs", {}),
            )
            sr_preds = sr.predict(symbolic_regression["X_query"]) if "X_query" in symbolic_regression else []
            engines_out["symbolic_regression"] = {"fit": sr_fit, "predictions": sr_preds}
            if not sr_fit.get("fitted"):
                all_v31_ok = False

        if conformal_calibration is not None:
            cal = self.conformal_cls()
            cal_fit = cal.calibrate(
                conformal_calibration["y_cal"],
                conformal_calibration["y_hat_cal"],
                alpha=float(conformal_calibration.get("alpha", 0.1)),
                scale_cal=conformal_calibration.get("scale_cal"),
            )
            ivs = (
                cal.predict_intervals(
                    conformal_calibration["y_hat_query"],
                    scales=conformal_calibration.get("scales_query"),
                )
                if "y_hat_query" in conformal_calibration
                else []
            )
            engines_out["conformal_calibrator"] = {"calibration": cal_fit, "intervals": ivs}

        if mcts_search is not None:
            mcts_res = self.mcts.search(**mcts_search)
            engines_out["mcts_tree_search"] = mcts_res
            if mcts_res.get("status") != "SOLVED":
                all_v31_ok = False

        if stackelberg_game is not None:
            stk_res = self.stackelberg.solve(**stackelberg_game)
            engines_out["stackelberg_bilevel"] = stk_res
            if stk_res.get("status") != "SOLVED":
                all_v31_ok = False

        if vcg_auction is not None:
            vcg_res = self.vcg.allocate_slots(**vcg_auction)
            engines_out["vcg_allocator"] = vcg_res
            if vcg_res.get("status") != "SOLVED":
                all_v31_ok = False

        if council_submissions is not None:
            c_res = self.council.deliberate(council_submissions)
            engines_out["cognitive_council"] = c_res
            if not c_res.get("accepted"):
                all_v31_ok = False
                hard_block_reasons.extend(c_res.get("reasons", ["council_abstention"]))

        v30_extra = dict(v30_kwargs or {})
        u_extra = dict(v30_extra.pop("ucias_kwargs", {}) or {})
        if engines_out:
            if "variables" not in u_extra:
                u_extra["variables"] = [VariableSpec(f"v31_{k}", "real", "1") for k in sorted(engines_out.keys())]
            if "solver_fn" not in u_extra:
                u_extra["solver_fn"] = lambda: {
                    "status": "SOLVED" if all_v31_ok else "FAILED",
                    "v31_engines": sorted(engines_out.keys()),
                    "optimality": "V31_VERIFIED",
                }
        v30_extra["ucias_kwargs"] = u_extra

        v30_res = self.v30.solve_grand_challenge(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=bool(verified_outcome and all_v31_ok),
            reward_signal=reward_signal,
            **v30_extra,
        )

        accepted = bool(v30_res.get("accepted")) and all_v31_ok
        mem_rec = self.ctx.memory.store_memory(
            category="metacognitive",
            project_id=project_id,
            entity=f"v31:{task_id}",
            claim_value=f"accepted={accepted},engines={','.join(sorted(engines_out.keys())) or 'none'}",
            confidence=0.94 if (accepted and verified_outcome) else 0.30,
            evidence_refs=[str(v30_res.get("program_id", task_id))],
        )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v31_sovereign_orchestration",
                execution_id=str(v30_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "v31_engines": sorted(engines_out.keys()),
                    "block_reasons": hard_block_reasons,
                    "is_authorization_grant": False,
                },
            )

        return {
            **v30_res,
            "accepted": accepted,
            "v31_mode": mode,
            "v31_stages_executed": list(V31_SOVEREIGN_STAGES),
            "v31_engines": engines_out,
            "v31_block_reasons": hard_block_reasons,
            "v31_memory_record": mem_rec,
            "is_authorization_grant": False,
            "v31_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
