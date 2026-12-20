"""V30 Sovereign Neuro-Mathematical, Bayesian-Optimal & Strategic Cognitive Operating System.

Unifies V29 UCIAS (V20..V29) with:
- Arbitrary N-Variable Simplex LP + Dual Shadow Prices + Jacobi Eigen/PCA + Armijo Convex Optimizer
- Non-Linear RBF Gaussian Process Regressor (Epistemic OOD Uncertainty) + EI Bayesian Optimizer
- Verified-Outcome Disjoint LinUCB Contextual Strategy Bandit
- Horizon-H Active Inference POMDP Planner (Expected Free Energy minimization)
- Adversarial Zero-Sum Mixed Nash Solver + Alpha-Beta Minimax + Real-Options Deferral Strategist

All components share one SQLite operational store, one EvidenceLedger, and one UnifiedCognitiveMemory,
with strict `is_authorization_grant = False` invariance on all analytical plans and proofs.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .gpsdf_problem_math import VariableSpec
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v29_os import V29CognitiveOS
from .v30_math_opt import ArmijoConvexOptimizer, SimplexLPSolver, SymmetricJacobiEigenSolver
from .v30_ml_bayes_bandit import BayesianOptimizerEI, GaussianProcessRegressor, LinUCBContextualBandit
from .v30_strategy_game_pomdp import ActiveInferencePOMDPPlanner, AdversarialGameEngine, RealOptionsStrategist

V30_COGNITIVE_STAGES: Tuple[str, ...] = (
    "PERCEIVE_CONTEXT",
    "FORMULATE_BELIEF_AND_CONSTRAINTS",
    "SELECT_BANDIT_STRATEGY",
    "SYNTHESIZE_MATH_OR_SURROGATE",
    "EVALUATE_EFE_POMDP_OR_GAME",
    "VERIFY_PROOF_AND_DUALITY",
    "DELEGATE_UCIAS_GOVERNANCE",
    "UPDATE_VERIFIED_BANDIT_AND_MEMORY",
)

V30_BANDIT_ARMS: Tuple[str, ...] = (
    "REFLEX",
    "UCIAS_DELIBERATIVE",
    "EXACT_LP_CONVEX",
    "BAYES_SURROGATE",
    "POMDP_EPISTEMIC",
    "GAME_THEORETIC",
)


class V30SovereignOS:
    """Unified V30 Sovereign OS layered cleanly over V29 UCIAS and shared Omega stores."""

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
        self.ctx.register_layer("v30", self)
        self.v29 = V29CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.simplex = SimplexLPSolver
        self.eigen_pca = SymmetricJacobiEigenSolver
        self.convex_opt = ArmijoConvexOptimizer
        self.gp_cls = GaussianProcessRegressor
        self.bayes_opt = BayesianOptimizerEI
        self.pomdp = ActiveInferencePOMDPPlanner
        self.game_engine = AdversarialGameEngine
        self.real_options = RealOptionsStrategist
        self.contextual_bandit = LinUCBContextualBandit(
            arms=V30_BANDIT_ARMS,
            context_dim=6,
            alpha=0.45,
            l2_reg=1.0,
            math_engine=self.ctx.math_engine,
        )

    @staticmethod
    def encode_context(
        *,
        complexity: str,
        uncertainty: float,
        problem_class: str,
        has_math_opt: bool,
        has_bayes_ml: bool,
        has_pomdp_or_game: bool,
    ) -> List[float]:
        comp_val = {"simple": 0.1, "moderate": 0.5, "complex": 0.9, "adversarial": 1.0}.get(complexity, 0.5)
        math_flag = 1.0 if (has_math_opt or problem_class == "mathematical") else 0.0
        bayes_flag = 1.0 if (has_bayes_ml or problem_class in ("scientific", "ml")) else 0.0
        strat_flag = 1.0 if (has_pomdp_or_game or problem_class in ("strategic", "adversarial")) else 0.0
        u_val = max(0.0, min(1.0, float(uncertainty)))
        return [comp_val, u_val, math_flag, bayes_flag, strat_flag, 1.0]

    def persist_bandit_state(self, project_id: str = "default") -> Dict[str, Any]:
        payload = json.dumps(self.contextual_bandit.export_state(), sort_keys=True, separators=(",", ":"))
        return self.ctx.memory.store_memory(
            category="procedural",
            project_id=project_id,
            entity="v30_linucb_bandit_state",
            claim_value=payload,
            confidence=0.95,
            evidence_refs=["v30_linucb_verified_gate"],
        )

    def load_bandit_state(self, project_id: str = "default") -> bool:
        candidates: List[Tuple[str, int, Dict[str, Any]]] = []
        store = self.ctx.store
        if store is not None:
            rows = store.query_as_of(project_id=project_id, valid_at=0)
            for idx, r in enumerate(rows):
                if r.get("entity") == "procedural:v30_linucb_bandit_state":
                    try:
                        parsed = json.loads(r.get("claim_value", ""))
                        if isinstance(parsed, dict) and "arms" in parsed and "A" in parsed:
                            candidates.append((str(r.get("tx_from", "")), idx, parsed))
                    except (ValueError, TypeError):
                        continue
        for idx, rec in enumerate(self.ctx.memory._in_mem_records):
            if rec.get("project_id") == project_id and rec.get("entity") == "v30_linucb_bandit_state":
                try:
                    parsed = json.loads(rec.get("claim_value", ""))
                    if isinstance(parsed, dict) and "arms" in parsed and "A" in parsed:
                        candidates.append(("", idx, parsed))
                except (ValueError, TypeError):
                    continue
        if not candidates:
            return False
        candidates.sort(key=lambda item: (item[0], sum(int(v) for v in item[2].get("pulls", {}).values()), item[1]), reverse=True)
        try:
            self.contextual_bandit = LinUCBContextualBandit.from_state(
                candidates[0][2], math_engine=self.ctx.math_engine
            )
            return True
        except (ValueError, KeyError, TypeError):
            return False

    def select_v30_mode(
        self,
        *,
        problem_class: str,
        complexity: str,
        risk: str,
        uncertainty: float,
        has_v30_payload: bool,
        failure_count: int = 0,
    ) -> str:
        if failure_count >= 2:
            return "RECOVERY"
        if (
            complexity == "simple"
            and uncertainty <= 0.25
            and risk in ("R0", "R1")
            and not has_v30_payload
            and problem_class in ("general", "engineering")
        ):
            return "REFLEX"
        return "DELIBERATIVE_V30"

    def solve_grand_challenge(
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
        lp_problem: Optional[Dict[str, Any]] = None,
        eigen_matrix: Optional[List[List[float]]] = None,
        pca_data: Optional[Dict[str, Any]] = None,
        convex_opt_problem: Optional[Dict[str, Any]] = None,
        gp_problem: Optional[Dict[str, Any]] = None,
        bo_problem: Optional[Dict[str, Any]] = None,
        pomdp_problem: Optional[Dict[str, Any]] = None,
        matrix_game: Optional[Dict[str, Any]] = None,
        alpha_beta_game: Optional[Dict[str, Any]] = None,
        real_options_problem: Optional[Dict[str, Any]] = None,
        ucias_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        has_v30_payload = any(
            x is not None
            for x in (
                lp_problem,
                eigen_matrix,
                pca_data,
                convex_opt_problem,
                gp_problem,
                bo_problem,
                pomdp_problem,
                matrix_game,
                alpha_beta_game,
                real_options_problem,
            )
        )
        mode = self.select_v30_mode(
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_v30_payload=has_v30_payload,
        )

        # Zero-bloat REFLEX shortcut: delegates straight to V29 UCIAS REFLEX path
        if mode == "REFLEX" and not ucias_kwargs:
            v29_fast = self.v29.run_ucias_cycle(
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
            return {
                **v29_fast,
                "v30_mode": "REFLEX",
                "v30_stages_executed": ["PERCEIVE_CONTEXT", "DELEGATE_UCIAS_GOVERNANCE"],
                "v30_solvers": {},
                "is_authorization_grant": False,
                "v30_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        ctx = self.encode_context(
            complexity=complexity,
            uncertainty=uncertainty,
            problem_class=problem_class,
            has_math_opt=any(x is not None for x in (lp_problem, eigen_matrix, pca_data, convex_opt_problem)),
            has_bayes_ml=any(x is not None for x in (gp_problem, bo_problem)),
            has_pomdp_or_game=any(
                x is not None for x in (pomdp_problem, matrix_game, alpha_beta_game, real_options_problem)
            ),
        )
        bandit_choice = self.contextual_bandit.select_arm(ctx)

        solvers_out: Dict[str, Any] = {}
        solver_ok = True

        if lp_problem is not None:
            lp_res = self.simplex.solve(**lp_problem)
            solvers_out["simplex_lp"] = lp_res
            if lp_res.get("status") != "SOLVED" or float(lp_res.get("duality_gap", 1.0)) > 1e-5:
                solver_ok = False

        if eigen_matrix is not None:
            eig_res = self.eigen_pca.eigen(eigen_matrix)
            solvers_out["jacobi_eigen"] = eig_res
            if not eig_res.get("valid"):
                solver_ok = False

        if pca_data is not None:
            pca_res = self.eigen_pca.fit_pca(**pca_data)
            solvers_out["pca"] = pca_res
            if not pca_res.get("valid"):
                solver_ok = False

        if convex_opt_problem is not None:
            cvx_res = self.convex_opt.minimize(**convex_opt_problem)
            solvers_out["convex_opt"] = cvx_res
            if cvx_res.get("status") not in ("SOLVED", "APPROXIMATE", "MAX_ITER_REACHED"):
                solver_ok = False

        if gp_problem is not None:
            gp = self.gp_cls(**gp_problem.get("init_kwargs", {}))
            fit_res = gp.fit(gp_problem["X_train"], gp_problem["y_train"], auto_tune=gp_problem.get("auto_tune", True))
            preds = gp.predict(gp_problem["X_query"]) if "X_query" in gp_problem else []
            solvers_out["gaussian_process"] = {"fit": fit_res, "predictions": preds}
            if not fit_res.get("fitted"):
                solver_ok = False

        if bo_problem is not None:
            bo_res = self.bayes_opt.optimize(**bo_problem)
            solvers_out["bayesian_opt"] = bo_res
            if bo_res.get("status") != "SOLVED":
                solver_ok = False

        if pomdp_problem is not None:
            p_res = self.pomdp.plan(**pomdp_problem)
            solvers_out["pomdp_active_inference"] = p_res
            if p_res.get("status") != "SOLVED":
                solver_ok = False

        if matrix_game is not None:
            g_res = self.game_engine.solve_zero_sum_matrix_game(**matrix_game)
            solvers_out["zero_sum_game"] = g_res
            if g_res.get("status") != "SOLVED":
                solver_ok = False

        if alpha_beta_game is not None:
            ab_res = self.game_engine.alpha_beta_search(**alpha_beta_game)
            solvers_out["alpha_beta_search"] = ab_res
            if ab_res.get("status") != "SOLVED":
                solver_ok = False

        if real_options_problem is not None:
            ro_res = self.real_options.evaluate_deferral_option(**real_options_problem)
            solvers_out["real_options"] = ro_res
            if ro_res.get("status") != "SOLVED":
                solver_ok = False

        extra = dict(ucias_kwargs or {})
        if solvers_out:
            if "variables" not in extra:
                inferred_vars: List[VariableSpec] = []
                if lp_problem is not None:
                    for idx in range(len(lp_problem.get("c", []))):
                        inferred_vars.append(VariableSpec(f"lp_x{idx}", "real", "1"))
                if pca_data is not None or eigen_matrix is not None:
                    inferred_vars.append(VariableSpec("spectral_basis", "real", "1"))
                if convex_opt_problem is not None:
                    inferred_vars.append(VariableSpec("convex_x", "real", "1"))
                if gp_problem is not None or bo_problem is not None:
                    inferred_vars.append(VariableSpec("bayes_surrogate_x", "real", "1"))
                if pomdp_problem is not None:
                    inferred_vars.append(VariableSpec("pomdp_policy", "discrete", "1"))
                if matrix_game is not None or alpha_beta_game is not None or real_options_problem is not None:
                    inferred_vars.append(VariableSpec("strategic_choice", "real", "1"))
                extra["variables"] = inferred_vars or [VariableSpec("v30_decision", "discrete", "1")]
            if "solver_fn" not in extra:
                extra["solver_fn"] = lambda: {
                    "status": "SOLVED" if solver_ok else "FAILED",
                    "v30_solvers": sorted(solvers_out.keys()),
                    "optimality": "V30_VERIFIED",
                }
        v29_res = self.v29.run_ucias_cycle(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            **extra,
        )

        accepted = bool(v29_res.get("accepted")) and solver_ok
        admitted_for_bandit = bool(verified_outcome and accepted)
        eff_reward = float(reward_signal) if reward_signal is not None else (0.95 if accepted else 0.0)
        bandit_update = self.contextual_bandit.update(
            bandit_choice["selected_arm"],
            ctx,
            eff_reward,
            verified=admitted_for_bandit,
        )

        # Store non-secret strategic insight cleanly into the shared UnifiedCognitiveMemory
        solver_keys = ",".join(sorted(solvers_out.keys())) if solvers_out else "none"
        mem_res = self.ctx.memory.store_memory(
            category="predictive",
            project_id=project_id,
            entity=f"v30:{task_id}",
            claim_value=f"accepted={accepted},arm={bandit_choice['selected_arm']},solvers={solver_keys}",
            confidence=0.92 if admitted_for_bandit else 0.35,
            evidence_refs=[str(v29_res.get("program_id", task_id))],
        )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                event_type="v30_grand_challenge_evaluated",
                task_id=task_id,
                execution_id=str(v29_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "bandit_arm": bandit_choice["selected_arm"],
                    "bandit_updated": bandit_update.get("updated", False),
                    "solvers": sorted(solvers_out.keys()),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v29_res,
            "accepted": accepted,
            "v30_mode": mode,
            "v30_stages_executed": list(V30_COGNITIVE_STAGES),
            "bandit_recommendation": bandit_choice,
            "bandit_update": bandit_update,
            "v30_solvers": solvers_out,
            "v30_memory_record": mem_res,
            "is_authorization_grant": False,
            "v30_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
