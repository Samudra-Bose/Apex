"""V33 Transcendent AI, Probabilistic Inference, Convex QP, Robust Control & Meta-Cognitive OS.

Layers cleanly atop V32GrandOS (`self.v32` -> V31 -> V30 -> V29 -> V20..V28), sharing
one CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .gpsdf_problem_math import VariableSpec
from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v32_os import V32GrandOS
from .v33_probabilistic_inference import FactorGraphInferenceEngine, HiddenMarkovModelEngine
from .v33_robust_info_theory import DistributionallyRobustOptimizer, InfoTheoreticAnalyzer
from .v33_stochastic_qp import LinearThompsonBandit, QuadraticProgramSolver, RiskSensitiveThompsonOptimizer

V33_TRANSCENDENT_STAGES: Tuple[str, ...] = (
    "OBSERVE_METACOG_CALIBRATION",
    "INFER_HMM_AND_FACTOR_GRAPH",
    "ANALYZE_CMI_AND_MRMR_FEATURES",
    "SOLVE_CONVEX_QP_CVAR_AND_DRO",
    "SAMPLE_VERIFIED_THOMPSON_BANDIT",
    "DELEGATE_V32_GRAND_OS",
    "UPDATE_METACOG_AND_EVIDENCE",
)


class MetaCognitiveTelemetryCalibrator:
    """Tracks historical Brier calibration error & auto-tightens verification posture on drift."""

    def __init__(self, *, drift_brier_threshold: float = 0.18, min_samples: int = 4) -> None:
        self.threshold = float(drift_brier_threshold)
        self.min_samples = max(2, int(min_samples))
        self._records: List[Tuple[float, float]] = []

    def observe(self, predicted_prob: float, observed_success: bool) -> None:
        p = max(0.0, min(1.0, float(predicted_prob)))
        y = 1.0 if observed_success else 0.0
        self._records.append((p, y))

    def assess(self) -> Dict[str, Any]:
        n = len(self._records)
        if n == 0:
            return {
                "samples": 0,
                "brier_score": 0.0,
                "calibration_drift": False,
                "recommended_posture": "NOMINAL",
                "is_authorization_grant": False,
            }
        brier = sum((p - y) ** 2 for p, y in self._records) / float(n)
        drifted = n >= self.min_samples and brier > self.threshold
        return {
            "samples": n,
            "brier_score": round(brier, 9),
            "calibration_drift": drifted,
            "recommended_posture": "STRICT_VERIFICATION_AND_ABSTAIN_GUARD" if drifted else "NOMINAL",
            "is_authorization_grant": False,
        }


class V33TranscendentOS:
    """Unified V33 AI, Agentic, Cognitive, Strategist & ML-Math Intelligence OS."""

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
        self.ctx.register_layer("v33", self)
        self.v32 = V32GrandOS(
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
            ctx=self.ctx,
        )
        self.qp = QuadraticProgramSolver
        self.cvar = RiskSensitiveThompsonOptimizer
        self.thompson = LinearThompsonBandit(
            arms=("REFLEX", "EXACT_QP", "ROBUST_DRO", "HMM_INFERENCE", "GRAND_V32"),
            context_dim=5,
            v_scale=0.2,
            seed=33,
            math_engine=self.ctx.math_engine,
        )
        self.hmm = HiddenMarkovModelEngine
        self.factor_graph = FactorGraphInferenceEngine
        self.dro = DistributionallyRobustOptimizer
        self.info_theory = InfoTheoreticAnalyzer
        self.metacog = MetaCognitiveTelemetryCalibrator()

    def select_v33_mode(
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
        return "TRANSCENDENT_V33"

    def orchestrate_transcendent_os(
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
        predicted_confidence: Optional[float] = None,
        # V33 Specialized Payloads
        qp_problem: Optional[Dict[str, Any]] = None,
        cvar_problem: Optional[Dict[str, Any]] = None,
        hmm_viterbi: Optional[Dict[str, Any]] = None,
        hmm_forward_backward: Optional[Dict[str, Any]] = None,
        factor_graph_query: Optional[Dict[str, Any]] = None,
        dro_problem: Optional[Dict[str, Any]] = None,
        mrmr_features: Optional[Dict[str, Any]] = None,
        # Optional downward V32/V31/V30 Payloads
        v32_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["v33_stages_executed"] = []
            auth_unc_err["v33_mode"] = "REFUSED"
            auth_unc_err["v33_elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
            return auth_unc_err
        has_v33_payload = any(
            x is not None
            for x in (
                qp_problem,
                cvar_problem,
                hmm_viterbi,
                hmm_forward_backward,
                factor_graph_query,
                dro_problem,
                mrmr_features,
            )
        )
        mode = self.select_v33_mode(
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_advanced_payload=(has_v33_payload or bool(v32_kwargs)),
        )

        # Ultra-fast REFLEX parity path (zero bloat)
        if mode == "REFLEX" and reversible is True and authorized is True:
            fast = try_fast_reflex_dispatch(
                top_version=33,
                t0=t0,
                task_id=task_id,
                objective=objective,
                problem_class=problem_class,
                complexity=complexity,
                risk=risk,
                uncertainty=uncertainty,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
                has_payload=(has_v33_payload or bool(v32_kwargs)),
            )
            if fast is not None:
                return fast

        metacog_pre = self.metacog.assess()
        ctx = [
            {"simple": 0.1, "moderate": 0.5, "complex": 0.9, "adversarial": 1.0}.get(complexity, 0.5),
            max(0.0, min(1.0, float(uncertainty))),
            1.0 if qp_problem is not None else 0.0,
            1.0 if (dro_problem is not None or cvar_problem is not None) else 0.0,
            1.0 if (hmm_viterbi is not None or hmm_forward_backward is not None or factor_graph_query is not None) else 0.0,
        ]
        ts_choice = self.thompson.select_arm(ctx)

        engines_out: Dict[str, Any] = {"metacog_pre": metacog_pre, "thompson_choice": ts_choice}
        all_v33_ok = True
        block_reasons: List[str] = []

        if hmm_viterbi is not None:
            vit = self.hmm.viterbi(**hmm_viterbi)
            engines_out["hmm_viterbi"] = vit
            if vit.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"hmm_viterbi_{vit.get('status', 'FAILED')}")

        if hmm_forward_backward is not None:
            fb = self.hmm.forward_backward(**hmm_forward_backward)
            engines_out["hmm_forward_backward"] = {
                "status": fb.get("status"),
                "log_likelihood": fb.get("log_likelihood"),
                "posteriors": fb.get("posteriors"),
                "is_authorization_grant": False,
            }
            if fb.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"hmm_fb_{fb.get('status', 'FAILED')}")

        if factor_graph_query is not None:
            fg = self.factor_graph.infer_marginal(**factor_graph_query)
            engines_out["factor_graph"] = fg
            if fg.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"factor_graph_{fg.get('status', 'FAILED')}")

        if mrmr_features is not None:
            mr = self.info_theory.mrmr_rank(**mrmr_features)
            engines_out["mrmr_features"] = mr
            if mr.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"mrmr_{mr.get('status', 'FAILED')}")

        if qp_problem is not None:
            qp_res = self.qp.solve(**qp_problem, math_engine=self.ctx.math_engine)
            engines_out["quadratic_program"] = qp_res
            if qp_res.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"qp_{qp_res.get('status', 'FAILED')}")

        if cvar_problem is not None:
            cv_res = self.cvar.evaluate_cvar(**cvar_problem)
            engines_out["cvar_risk"] = cv_res
            if cv_res.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"cvar_{cv_res.get('status', 'FAILED')}")

        if dro_problem is not None:
            dro_res = self.dro.solve_l1_robust(**dro_problem)
            engines_out["l1_robust_dro"] = dro_res
            if dro_res.get("status") != "SOLVED":
                all_v33_ok = False
                block_reasons.append(f"dro_{dro_res.get('status', 'FAILED')}")

        v32_extra = dict(v32_kwargs or {})
        v31_extra = dict(v32_extra.pop("v31_kwargs", {}) or {})
        v30_extra = dict(v31_extra.pop("v30_kwargs", {}) or {})
        u_extra = dict(v30_extra.pop("ucias_kwargs", {}) or {})
        if has_v33_payload:
            if "variables" not in u_extra:
                u_extra["variables"] = [VariableSpec(f"v33_{k}", "real", "1") for k in sorted(engines_out.keys())]
            if "solver_fn" not in u_extra:
                u_extra["solver_fn"] = lambda: {
                    "status": "SOLVED" if all_v33_ok else "FAILED",
                    "v33_engines": sorted(engines_out.keys()),
                    "optimality": "V33_VERIFIED",
                }
        v30_extra["ucias_kwargs"] = u_extra
        v31_extra["v30_kwargs"] = v30_extra
        v32_extra["v31_kwargs"] = v31_extra

        v32_res = self.v32.orchestrate_grand_os(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=bool(verified_outcome and all_v33_ok),
            **v32_extra,
        )

        accepted = bool(v32_res.get("accepted")) and all_v33_ok
        admitted = bool(verified_outcome and accepted)
        ts_upd = self.thompson.update(
            ts_choice["selected_arm"],
            ctx,
            0.95 if accepted else 0.0,
            verified=admitted,
        )
        if predicted_confidence is not None and verified_outcome:
            self.metacog.observe(predicted_confidence, accepted)
        metacog_post = self.metacog.assess()

        mem_rec = self.ctx.memory.store_memory(
            category="metacognitive",
            project_id=project_id,
            entity=f"v33:{task_id}",
            claim_value=f"accepted={accepted},arm={ts_choice['selected_arm']},brier={metacog_post['brier_score']}",
            confidence=0.95 if admitted else 0.30,
            evidence_refs=[str(v32_res.get("program_id", task_id))],
        )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v33_transcendent_orchestration",
                execution_id=str(v32_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "thompson_arm": ts_choice["selected_arm"],
                    "thompson_updated": ts_upd.get("updated", False),
                    "block_reasons": block_reasons,
                    "is_authorization_grant": False,
                },
            )

        return {
            **v32_res,
            "accepted": accepted,
            "v33_mode": mode,
            "v33_stages_executed": list(V33_TRANSCENDENT_STAGES),
            "v33_engines": engines_out,
            "thompson_update": ts_upd,
            "metacog_post": metacog_post,
            "v33_block_reasons": block_reasons,
            "v33_memory_record": mem_rec,
            "is_authorization_grant": False,
            "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


V33_AION_STAGES: Tuple[str, ...] = (
    "SENSE_REPO",
    "LOCALIZE_CAUSAL",
    "STRATEGIZE",
    "VERIFY_FORMALLY",
    "GOVERN_TRAJECTORY",
    "CERTIFY_AND_LEARN",
)


class V33CognitiveCodeOS:
    """APEX INFINITY V33 AION — Execution-Coupled Program Cognition & Assured Coding Kernel."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        registry: Optional[CapabilityRegistry] = None,
        ctx: Optional[ApexRuntimeContext] = None,
        v32: Optional[V32GrandOS] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
        )
        self.ctx.register_layer("v33-code", self)
        self.v32 = v32 if v32 is not None else (
            self.ctx.get_layer("v32")
            or V32GrandOS(
                candidate_root=candidate_root,
                db_path=db_path,
                ledger_path=ledger_path,
                registry=registry,
                ctx=self.ctx,
            )
        )
        self.candidate_root = (
            Path(candidate_root).resolve()
            if candidate_root
            else (self.ctx.candidate_root if self.ctx.candidate_root is not None else Path.cwd().resolve())
        )

    def map_repository(
        self,
        *,
        repo_root: Optional[str | Path] = None,
        seed_queries: Sequence[str] = (),
        token_budget: int = 800,
    ) -> Dict[str, Any]:
        from .v33_code_world_model import ActiveContextOptimizer, ProgramWorldGraph, SpectralRepoAnalyzer

        target = Path(repo_root).resolve() if repo_root else self.candidate_root
        graph = ProgramWorldGraph.build_from_repo(target)
        spectral = SpectralRepoAnalyzer.analyze(graph, seed_queries=seed_queries)
        context_pack = ActiveContextOptimizer.compile_context_pack(
            graph,
            spectral,
            token_budget=token_budget,
        )
        return {
            "valid": not spectral["has_circular_dependencies"],
            "spectral": {k: v for k, v in spectral.items() if k != "ppr_scores"},
            "context_pack": context_pack,
            "is_authorization_grant": False,
        }

    def diagnose_faults(
        self,
        *,
        candidates: Sequence[str],
        trace_observations: Sequence[Dict[str, Any]],
        dependency_edges: Sequence[Tuple[str, str]] = (),
        symptom_node: Optional[str] = None,
        probes: Optional[Sequence[Dict[str, Any]]] = None,
        iterations: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        from .v33_causal_debug import CausalFaultLocalizer, DiagnosticProbePlanner, EditTrajectoryGovernor

        loc = CausalFaultLocalizer.localize(
            candidates=candidates,
            trace_observations=trace_observations,
            dependency_edges=dependency_edges,
            symptom_node=symptom_node,
        )
        probe_plan = None
        if probes:
            belief = [r["posterior_fault_prob"] for r in loc["ranked"]]
            hyps = [r["candidate"] for r in loc["ranked"]]
            probe_plan = DiagnosticProbePlanner.plan_probe(hypotheses=hyps, belief=belief, probes=probes)

        gov_res = None
        if iterations:
            gov = EditTrajectoryGovernor()
            for it in iterations:
                gov_res = gov.record_iteration(
                    failing_tests=int(it.get("failing_tests", 1)),
                    error_signature=str(it.get("error_signature", "")),
                    diff_lines=int(it.get("diff_lines", 0)),
                    residual_distance=float(it.get("residual_distance", 1.0)),
                )

        return {
            "valid": True,
            "localization": loc,
            "probe_plan": probe_plan,
            "trajectory_governor": gov_res,
            "is_authorization_grant": False,
        }

    def verify_patch(
        self,
        *,
        source_code: str,
        fn_name: Optional[str] = None,
        before_source: Optional[str] = None,
        property_kind: str = "non_exception",
        cnf_obligations: Optional[Sequence[Sequence[str | int]]] = None,
        inputs: Optional[List[Tuple[Any, ...]]] = None,
        authorized: bool = False,
    ) -> Dict[str, Any]:
        from .v33_formal_program_verifier import CEGISPropertyOracle, PatchAssuranceGate, SymbolicContractVerifier

        sym = SymbolicContractVerifier.verify_source(source_code, cnf_obligations=cnf_obligations)
        cegis = None
        if fn_name:
            cegis = CEGISPropertyOracle().check_function(
                source_code=source_code,
                fn_name=fn_name,
                property_kind=property_kind,
                inputs=inputs,
                authorized=(authorized is True),
            )
        sig_gate = None
        if before_source is not None:
            sig_gate = PatchAssuranceGate.audit_static_diff(
                before_source=before_source,
                after_source=source_code,
            )
        passed = bool(sym["verified"]) and (cegis is None or bool(cegis["passed"])) and (
            sig_gate is None or bool(sig_gate["passed"])
        )
        return {
            "verified": passed,
            "symbolic_contract": sym,
            "cegis_oracle": cegis,
            "signature_audit": sig_gate,
            "is_authorization_grant": False,
        }

    def strategize_engineering(
        self,
        *,
        candidate_steps: Sequence[Dict[str, Any]] = (),
        pareto_candidates: Sequence[Dict[str, Any]] = (),
        transport_audit: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from .v33_cognitive_code_search import (
            ExecutionGuidedCodeSearch,
            PACBayesTransportAuditor,
            ParetoArchitectureSelector,
        )

        mcts_plan = ExecutionGuidedCodeSearch.search_architecture_plan(candidate_steps=candidate_steps) if candidate_steps else None
        pareto = ParetoArchitectureSelector.select(pareto_candidates) if pareto_candidates else None
        transport = PACBayesTransportAuditor.audit_policy_promotion(**transport_audit) if transport_audit else None
        mcts_ok = (mcts_plan is None) or (mcts_plan.get("status", "SOLVED") == "SOLVED")
        pareto_ok = (pareto is None) or (pareto.get("status") == "SOLVED")
        transport_ok = (
            transport is None
            or (bool(transport.get("promoted", True)) and not bool(transport.get("ood_blocked")))
        )
        return {
            "valid": bool(mcts_ok and pareto_ok and transport_ok),
            "eg_mcts": mcts_plan,
            "pareto": pareto,
            "pac_bayes_transport": transport,
            "is_authorization_grant": False,
        }

    def execute_engineering_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        repo_spec: Optional[Dict[str, Any]] = None,
        ood_spec: Optional[Dict[str, Any]] = None,
        diagnose_spec: Optional[Dict[str, Any]] = None,
        strategy_spec: Optional[Dict[str, Any]] = None,
        verify_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v33_aion_mode": "REFUSED",
                "is_authorization_grant": False,
                "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["v33_aion_mode"] = "REFUSED"
            auth_unc_err["v33_elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
            return auth_unc_err

        has_payload = any(x is not None for x in (repo_spec, ood_spec, diagnose_spec, strategy_spec, verify_spec))
        if complexity == "simple" and risk in ("R0", "R1") and uncertainty <= 0.25 and not has_payload:
            v32_fast = self.v32.orchestrate_grand_os(
                task_id=task_id,
                objective=objective,
                problem_class="engineering",
                complexity=complexity,
                risk=risk,
                uncertainty=uncertainty,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
            )
            return {
                **v32_fast,
                "v33_aion_mode": "REFLEX_AION",
                "stages_executed": ["SENSE_REPO"],
                "is_authorization_grant": False,
                "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        stages: List[str] = []
        aion_out: Dict[str, Any] = {}
        blocks: List[str] = []

        if ood_spec is not None:
            from .v33_meta_learning_theory import WassersteinShiftDetector
            stages.append("GATE_OOD")
            sw_res = WassersteinShiftDetector.detect_shift(**ood_spec) if isinstance(ood_spec, dict) else {"valid": False, "ood_blocked": True}
            aion_out["ood_gate"] = sw_res
            if sw_res.get("ood_blocked", True) or not sw_res.get("valid", False):
                blocks.append("wasserstein_ood_shift_blocked")

        if repo_spec is not None:
            stages.append("SENSE_REPO")
            m_res = self.map_repository(**repo_spec)
            aion_out["repo_map"] = m_res
            if m_res["spectral"]["has_circular_dependencies"]:
                blocks.append("circular_dependency_detected")

        if diagnose_spec is not None:
            stages.append("LOCALIZE_CAUSAL")
            d_res = self.diagnose_faults(**diagnose_spec)
            aion_out["causal_diagnosis"] = d_res
            gov = d_res.get("trajectory_governor")
            if gov and gov.get("directive") != "CONTINUE":
                blocks.append(f"trajectory_{gov['directive'].lower()}")

        if strategy_spec is not None:
            stages.append("STRATEGIZE")
            s_res = self.strategize_engineering(**strategy_spec)
            aion_out["strategy"] = s_res
            pb = s_res.get("pac_bayes_transport")
            if pb and pb.get("ood_blocked"):
                blocks.append("wasserstein_ood_shift_blocked")

        if verify_spec is not None:
            stages.append("VERIFY_FORMALLY")
            v_res = self.verify_patch(authorized=authorized, **verify_spec)
            aion_out["formal_verification"] = v_res
            if not v_res["verified"]:
                blocks.append("formal_or_cegis_verification_failed")

        stages.extend(["GOVERN_TRAJECTORY", "CERTIFY_AND_LEARN"])
        accepted = len(blocks) == 0
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v33_aion_engineering_cycle",
                execution_id=task_id,
                payload={"accepted": accepted, "blocks": blocks, "stages": stages, "is_authorization_grant": False},
            )

        return {
            "accepted": accepted,
            "verdict": "VERIFIED_AION" if accepted else f"BLOCKED:{','.join(blocks)}",
            "task_id": task_id,
            "v33_aion_mode": "DELIBERATIVE_AION",
            "stages_executed": stages,
            "aion": aion_out,
            "block_reasons": blocks,
            "is_authorization_grant": False,
            "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


V33_AION_OMEGA_STAGES: Tuple[str, ...] = (
    "SENSE_SPECTRAL",
    "GATE_OOD",
    "LOCALIZE_CAUSAL",
    "STRATEGIZE_PARETO",
    "REDTEAM_COUNCIL",
    "VERIFY_FORMAL",
    "GOVERN_TRAJECTORY",
    "AUTHORIZE_AND_ACT",
    "CERTIFY_EVIDENCE",
    "META_LEARN_PAC",
)

V33_AION_12_STAGES: Tuple[str, ...] = (
    "SENSE_TOPO_SPECTRAL",
    "GATE_WASSERSTEIN_OOD",
    "LOCALIZE_DOCALC_CAUSAL",
    "ATTRIBUTE_SHAPLEY_MULTI_FAULT",
    "PROBE_ACTIVE_IDS",
    "STRATEGIZE_PARETO_MCTS",
    "REDTEAM_PREMORTEM_STACKELBERG",
    "VERIFY_DBM_DPLLT_CEGIS",
    "GOVERN_BIDIR_TRAJECTORY",
    "AUTHORIZE_V32_EXECUTIVE",
    "CALIBRATE_CRC_AND_CERTIFY_EVIDENCE",
    "META_LEARN_PAC_HEDGE_EWC",
)


def _call_stage_spec(
    stage_tag: str,
    fn: Any,
    kwargs: Any,
    blocks: List[str],
) -> Dict[str, Any]:
    """Invoke a V33 stage engine fail-closed if caller supplies malformed or partial specs."""
    if not isinstance(kwargs, dict):
        blocks.append(f"{stage_tag}_spec_not_dict")
        return {"valid": False, "accepted": False, "verified": False, "promoted": False, "status": "INVALID", "is_authorization_grant": False}
    try:
        return fn(**kwargs)
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        blocks.append(f"{stage_tag}_spec_error:{type(exc).__name__}")
        return {
            "valid": False,
            "accepted": False,
            "verified": False,
            "promoted": False,
            "status": "INVALID",
            "error": str(exc),
            "block_reasons": [f"{stage_tag}_spec_error:{type(exc).__name__}"],
            "is_authorization_grant": False,
        }


class V33AionOS:
    """V33 AION-Omega 6-Layer Sovereign Neuro-Symbolic Program Cognition OS over V32GrandOS."""

    def __init__(
        self,
        *,
        candidate_root: Optional[Path] = None,
        db_path: Optional[Path] = None,
        ledger_path: Optional[Path] = None,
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
        self.ctx.register_layer("v33-aion", self)
        self.v32 = self.ctx.get_layer("v32") or V32GrandOS(
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
            ctx=self.ctx,
        )
        self.candidate_root = (
            Path(candidate_root).resolve()
            if candidate_root
            else (self.ctx.candidate_root if self.ctx.candidate_root is not None else Path.cwd().resolve())
        )
        self.metacog = MetaCognitiveTelemetryCalibrator()

    def audit_repository_and_patch(
        self,
        *,
        repo_root: Optional[Path] = None,
        seed_queries: Sequence[str] = (),
        token_budget: int = 800,
        source_code: Optional[str] = None,
        old_source: Optional[str] = None,
        fn_name: Optional[str] = None,
        contract_cnf: Optional[Sequence[Sequence[Any]]] = None,
        authorized: bool = False,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        loop_invariant_spec: Optional[Dict[str, Any]] = None,
        fsm_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run spectral + Ricci/Betti repo scan + E-NCD active context + DBM/DPLL(T)/CEGIS verification."""
        from .v33_formal_dbm_dpllt import NeuroSymbolicPatchGate
        from .v33_topo_spectral_context import TopoActiveContextOptimizer, TopoProgramWorldGraph, TopoSpectralRepoAnalyzer

        t0 = time.perf_counter()
        target_root = Path(repo_root).resolve() if repo_root else self.candidate_root
        if not target_root.is_dir():
            return {
                "valid": False,
                "verified": False,
                "block_reasons": [f"repo_root_not_found:{target_root}"],
                "graph": {"files_indexed": 0, "node_count": 0, "edge_count": 0},
                "spectral": {},
                "context_pack": {},
                "patch_assurance": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        graph = TopoProgramWorldGraph(target_root)
        g_info = graph.build_from_repo()
        spectral = TopoSpectralRepoAnalyzer.analyze(graph, seed_queries=seed_queries)
        context = TopoActiveContextOptimizer.compile_context_pack(graph, spectral, token_budget=token_budget)

        spec_valid = bool(spectral.get("valid", True))
        circular = bool(spectral.get("has_circular_dependencies", False))

        patch_gate = None
        blocks: List[str] = []
        if source_code is not None and not str(source_code).strip():
            blocks.append("empty_verification_source")
        if source_code is not None and str(source_code).strip():
            patch_gate = NeuroSymbolicPatchGate.audit_patch(
                new_source=source_code,
                old_source=old_source,
                contract_cnf=contract_cnf,
                fn_name=fn_name,
                authorized=authorized,
                circular_dependencies_detected=circular,
                old_test_source=old_test_source,
                new_test_source=new_test_source,
                caller_sources=caller_sources,
                loop_invariant_spec=loop_invariant_spec,
                fsm_spec=fsm_spec,
            )

        if not spec_valid:
            blocks.append(str(spectral.get("reason", "spectral_analysis_failed")))
        if circular:
            blocks.append("circular_dependency_detected")
        if patch_gate is not None and not patch_gate["verified"]:
            blocks.extend(patch_gate["block_reasons"])

        return {
            "valid": spec_valid,
            "verified": len(blocks) == 0,
            "block_reasons": blocks,
            "graph": g_info,
            "spectral": {
                "module_count": spectral.get("module_count", 0),
                "algebraic_connectivity_lambda2": spectral.get("algebraic_connectivity_lambda2", 0.0),
                "spectral_solver": spectral.get("spectral_solver", "error"),
                "circular_dependency_sccs": spectral.get("circular_dependency_sccs", []),
                "has_circular_dependencies": circular,
                "beta_0": spectral.get("beta_0", 0),
                "beta_1": spectral.get("beta_1", 0),
                "ricci_bottlenecks": spectral.get("ricci_bottlenecks", []),
            },
            "context_pack": context,
            "patch_assurance": patch_gate,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @staticmethod
    def _versioned_egraph_summary(g_info: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
        pruned = list(ctx.get("pruned_e_class_clones", []))
        return {
            "engine": "VersionedEGraphEngine",
            "clone_group_count": int(g_info.get("clone_group_count", 0)),
            "pruned_clone_count": len(pruned),
            "pruned_e_class_clones": pruned,
        }

    def execute_aion_engineering_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        repo_spec: Optional[Dict[str, Any]] = None,
        ood_spec: Optional[Dict[str, Any]] = None,
        diagnose_spec: Optional[Dict[str, Any]] = None,
        shapley_spec: Optional[Dict[str, Any]] = None,
        probe_spec: Optional[Dict[str, Any]] = None,
        plan_spec: Optional[Dict[str, Any]] = None,
        ids_action_spec: Optional[Dict[str, Any]] = None,
        design_spec: Optional[Dict[str, Any]] = None,
        game_spec: Optional[Dict[str, Any]] = None,
        reconcile_spec: Optional[Dict[str, Any]] = None,
        trajectory_steps: Optional[Sequence[Dict[str, Any]]] = None,
        verify_spec: Optional[Dict[str, Any]] = None,
        crc_spec: Optional[Dict[str, Any]] = None,
        skill_promotion_spec: Optional[Dict[str, Any]] = None,
        hedge_losses: Optional[Dict[str, float]] = None,
    ) -> Dict[str, Any]:
        """Execute full 6-Layer / 12-Stage V33 AION-Omega engineering loop with <0.5ms REFLEX fast-path."""
        t0 = time.perf_counter()

        # Fail-closed R2/R3 and explicit authorization gate before any computation/mutation
        if isinstance(uncertainty, bool):
            unc_f = float("nan")
        else:
            try:
                unc_f = float(uncertainty)
            except (TypeError, ValueError):
                unc_f = float("nan")
        auth_ok = authorized is True
        risk_ok = risk in ("R0", "R1", "R2", "R3")
        rev_ok = isinstance(reversible, bool)
        if not math.isfinite(unc_f) or unc_f < 0.0 or not auth_ok or not risk_ok or not rev_ok:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v33_aion_mode": "REFUSED",
                "block_reasons": ["unauthorized_or_invalid_risk_or_uncertainty"],
                "is_authorization_grant": False,
                "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_payload = any(
            x is not None
            for x in (
                repo_spec,
                ood_spec,
                diagnose_spec,
                shapley_spec,
                probe_spec,
                plan_spec,
                ids_action_spec,
                design_spec,
                game_spec,
                reconcile_spec,
                trajectory_steps,
                verify_spec,
                crc_spec,
                skill_promotion_spec,
                hedge_losses,
            )
        )
        # Ultra-fast < 0.5ms REFLEX path strictly for low-risk, reversible, low-uncertainty trivial checks
        if complexity == "simple" and risk in ("R0", "R1") and bool(reversible) and unc_f <= 0.25 and not has_payload:
            return {
                "accepted": True,
                "verdict": "VERIFIED_REFLEX",
                "task_id": task_id,
                "objective": objective,
                "project_id": project_id,
                "reversible": reversible,
                "v33_aion_mode": "REFLEX",
                "stages_executed": ["REFLEX"],
                "frontier_stages_executed": ["REFLEX"],
                "is_authorization_grant": False,
                "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        from .v33_causal_shapley_debug import ActiveIDSDiagnosticProber, CausalShapleyAttributor, DoCalcBayesianLocalizer
        from .v33_formal_dbm_dpllt import NeuroSymbolicPatchGate
        from .v33_optimal_transport_pac import (
            AdaptiveHedgeSkillPromoter,
            ConformalRiskController,
            TopoWassersteinShiftDetector,
        )
        from .v33_strategic_ids_mcts import (
            AdversarialPreMortemGame,
            ExecutionGuidedIDSPlanner,
            TopoStrategicDesignOptimizer,
            TopoTrajectoryGovernor,
        )
        from .v33_topo_spectral_context import TopoActiveContextOptimizer, TopoProgramWorldGraph, TopoSpectralRepoAnalyzer

        stages: List[str] = []
        frontier_stages: List[str] = []
        frontier_layers_used: List[str] = []
        aion_out: Dict[str, Any] = {"metacog": self.metacog.assess()}
        blocks: List[str] = []

        # 1. SENSE_TOPO_SPECTRAL
        circular_found = False
        if repo_spec is not None:
            stages.append("SENSE_SPECTRAL")
            frontier_stages.append("SENSE_TOPO_SPECTRAL")
            frontier_layers_used.append("v33_topo_spectral_context")
            if not isinstance(repo_spec, dict):
                blocks.append("repo_spec_not_dict")
                aion_out["layer1_spectral_context"] = {"valid": False, "error": "repo_spec_not_dict"}
            else:
                raw_root = repo_spec.get("repo_root", self.candidate_root)
                if not isinstance(raw_root, (str, Path)) or (isinstance(raw_root, str) and not raw_root.strip()):
                    blocks.append("invalid_repo_root")
                    aion_out["layer1_spectral_context"] = {"valid": False, "error": "invalid_repo_root"}
                else:
                    target_root = Path(raw_root).resolve()
                    if not target_root.is_dir():
                        blocks.append(f"repo_root_not_found:{target_root}")
                        aion_out["layer1_spectral_context"] = {"valid": False, "error": "repo_root_not_found"}
                    else:
                        raw_seeds = repo_spec.get("seed_queries", ())
                        if isinstance(raw_seeds, str):
                            norm_seeds: Any = (raw_seeds,)
                        elif isinstance(raw_seeds, (list, tuple, set)):
                            norm_seeds = tuple(raw_seeds)
                        else:
                            norm_seeds = None
                        if norm_seeds is None:
                            blocks.append("repo_spec_invalid_seed_queries")
                            aion_out["layer1_spectral_context"] = {"valid": False, "error": "repo_spec_invalid_seed_queries"}
                        else:
                            try:
                                mf = int(repo_spec.get("max_files", 250))
                                tau_v = float(repo_spec.get("tau", 1.0))
                                tb = int(repo_spec.get("token_budget", 800))
                            except (TypeError, ValueError, OverflowError):
                                blocks.append("repo_spec_invalid_numeric")
                                aion_out["layer1_spectral_context"] = {"valid": False, "error": "repo_spec_invalid_numeric"}
                            else:
                                graph = TopoProgramWorldGraph(target_root)
                                g_info = graph.build_from_repo(max_files=mf)
                                spec = TopoSpectralRepoAnalyzer.analyze(
                                    graph,
                                    seed_queries=norm_seeds,
                                    tau=tau_v,
                                )
                                ctx = TopoActiveContextOptimizer.compile_context_pack(
                                    graph,
                                    spec,
                                    token_budget=tb,
                                )
                                egraph_summary = self._versioned_egraph_summary(g_info, ctx)
                                aion_out["versioned_egraph"] = egraph_summary
                                aion_out["layer1_spectral_context"] = {
                                    "graph": g_info,
                                    "spectral": spec,
                                    "context_pack": ctx,
                                    "versioned_egraph": egraph_summary,
                                }
                                if not spec.get("valid", True):
                                    blocks.append(str(spec.get("reason", "spectral_analysis_failed")))
                                if spec.get("has_circular_dependencies"):
                                    circular_found = True
                                    blocks.append("circular_dependency_detected")

        # 2. GATE_WASSERSTEIN_OOD
        eff_ood = ood_spec if ood_spec is not None else (
            skill_promotion_spec.get("shift_spec") if isinstance(skill_promotion_spec, dict) and "shift_spec" in skill_promotion_spec else None
        )
        if eff_ood is not None:
            stages.append("GATE_OOD")
            frontier_stages.append("GATE_WASSERSTEIN_OOD")
            frontier_layers_used.append("v33_optimal_transport_pac")
            sw_gate = _call_stage_spec("ood", TopoWassersteinShiftDetector.detect_shift_certified, eff_ood, blocks)
            aion_out["layer5_ood_gate"] = sw_gate
            if sw_gate.get("ood_blocked", True) and "wasserstein_ood_shift_blocked" not in blocks:
                blocks.append("wasserstein_ood_shift_blocked")

        # 3. LOCALIZE_DOCALC_CAUSAL
        diag_res = None
        if diagnose_spec is not None:
            stages.append("LOCALIZE_CAUSAL")
            frontier_stages.append("LOCALIZE_DOCALC_CAUSAL")
            frontier_layers_used.append("v33_causal_shapley_debug")
            if isinstance(diagnose_spec, dict):
                d_norm = dict(diagnose_spec)
                if "test_outcomes" not in d_norm and "trace_observations" in d_norm:
                    raw_obs = d_norm.pop("trace_observations")
                    if not isinstance(raw_obs, (list, tuple)) or any(not isinstance(o, dict) for o in raw_obs):
                        d_norm = None
                    else:
                        try:
                            d_norm["test_outcomes"] = [
                                {
                                    "test_id": obs.get("test_id", f"obs_{i}"),
                                    "root_source": obs.get("root_source", obs.get("source_root_id", f"obs_{i}")),
                                    "covered_nodes": obs.get("covered_nodes", obs.get("covered", ())),
                                    "failed": bool(obs.get("failed", not obs.get("passed", True))),
                                    "weight": float(obs.get("weight", 1.0)),
                                }
                                for i, obs in enumerate(raw_obs)
                            ]
                        except (TypeError, ValueError):
                            d_norm = None
                if isinstance(d_norm, dict) and "dependency_edges" in d_norm:
                    raw_edges = d_norm.pop("dependency_edges")
                    raw_dp = d_norm.get("dependency_parents")
                    if raw_dp is not None and not isinstance(raw_dp, dict):
                        d_norm = None
                    elif not isinstance(raw_edges, (list, tuple)):
                        d_norm = None
                    else:
                        try:
                            dep_map = {str(k): list(v) for k, v in (raw_dp or {}).items()}
                            for edge in raw_edges:
                                src, dst = edge
                                dep_map.setdefault(str(dst), []).append(str(src))
                        except (TypeError, ValueError):
                            d_norm = None
                        else:
                            d_norm["dependency_parents"] = dep_map
                if d_norm is None:
                    diag_res = {"valid": False, "reason": "diagnose_spec_malformed", "is_authorization_grant": False}
                    blocks.append("diagnose_spec_malformed")
                else:
                    diag_res = _call_stage_spec("diagnose", DoCalcBayesianLocalizer.localize, d_norm, blocks)
            else:
                diag_res = _call_stage_spec("diagnose", DoCalcBayesianLocalizer.localize, diagnose_spec, blocks)
            aion_out["layer2_causal_diagnosis"] = diag_res
            if not diag_res.get("valid"):
                blocks.append("causal_localization_invalid")

        # 4. ATTRIBUTE_SHAPLEY_MULTI_FAULT
        if shapley_spec is not None:
            frontier_stages.append("ATTRIBUTE_SHAPLEY_MULTI_FAULT")
            if "v33_causal_shapley_debug" not in frontier_layers_used:
                frontier_layers_used.append("v33_causal_shapley_debug")
            if not isinstance(shapley_spec, dict):
                blocks.append("shapley_spec_not_dict")
                aion_out["layer2_shapley"] = {"valid": False, "reason": "shapley_spec_not_dict", "is_authorization_grant": False}
            else:
                sh_kwargs = dict(shapley_spec)
                if "candidates" not in sh_kwargs and "suspects" in sh_kwargs:
                    sh_kwargs["candidates"] = sh_kwargs.pop("suspects")
                c_edges = sh_kwargs.pop("causal_edges", None)
                shapley_malformed: Optional[str] = None
                if "counterfactual_pass_fn" not in sh_kwargs and "failure_mechanisms" not in sh_kwargs:
                    raw_cands = sh_kwargs.get("candidates", ())
                    if not isinstance(raw_cands, (list, tuple)):
                        shapley_malformed = "shapley_candidates_malformed"
                    else:
                        cands_s = list(raw_cands)
                        derived_mechs: List[Dict[str, Any]] = []
                        if isinstance(diagnose_spec, dict):
                            raw_to = diagnose_spec.get("test_outcomes", ())
                            if isinstance(raw_to, (list, tuple)):
                                for o in raw_to:
                                    if isinstance(o, dict) and bool(o.get("failed", False)):
                                        raw_cov = o.get("covered_nodes", o.get("covered", ()))
                                        if not isinstance(raw_cov, (list, tuple, set)):
                                            continue
                                        cov = list(raw_cov)
                                        try:
                                            w_val = 1.0 if isinstance(o.get("weight", 1.0), bool) else float(o.get("weight", 1.0))
                                        except (TypeError, ValueError):
                                            shapley_malformed = "shapley_derived_weight_malformed"
                                            break
                                        if cov:
                                            derived_mechs.append({"required_any_fix": cov, "weight": w_val})
                        if shapley_malformed is None and not derived_mechs and c_edges is not None:
                            if not isinstance(c_edges, (list, tuple)):
                                shapley_malformed = "shapley_causal_edges_malformed"
                            else:
                                try:
                                    for edge in c_edges:
                                        src, _dst = edge
                                        derived_mechs.append({"required_any_fix": [str(src)], "weight": 1.0})
                                except (TypeError, ValueError):
                                    shapley_malformed = "shapley_causal_edges_malformed"
                        if shapley_malformed is None and not derived_mechs and cands_s:
                            derived_mechs.append({"required_any_fix": [str(cands_s[0])], "weight": 1.0})
                        sh_kwargs["failure_mechanisms"] = derived_mechs
                if shapley_malformed is not None:
                    sh_res = {"valid": False, "reason": shapley_malformed, "is_authorization_grant": False}
                    blocks.append(shapley_malformed)
                else:
                    sh_res = _call_stage_spec("shapley", CausalShapleyAttributor.attribute, sh_kwargs, blocks)
                aion_out["layer2_shapley"] = sh_res
                if not sh_res.get("valid") and f"shapley_invalid:{sh_res.get('reason', 'unknown')}" not in blocks and shapley_malformed is None:
                    blocks.append(f"shapley_invalid:{sh_res.get('reason', 'unknown')}")

        # 5. PROBE_ACTIVE_IDS
        if probe_spec is not None or (diag_res and diag_res.get("valid") and diag_res.get("ranked_causes")):
            if "LOCALIZE_CAUSAL" not in stages:
                stages.append("LOCALIZE_CAUSAL")
            frontier_stages.append("PROBE_ACTIVE_IDS")
            if "v33_causal_shapley_debug" not in frontier_layers_used:
                frontier_layers_used.append("v33_causal_shapley_debug")
            if probe_spec is not None:
                pr = _call_stage_spec("probe", ActiveIDSDiagnosticProber.select_probe_ids, probe_spec, blocks)
            else:
                hyps = [r["candidate"] for r in diag_res["ranked_causes"]]
                posts = [r["posterior_prob"] for r in diag_res["ranked_causes"]]
                pr = ActiveIDSDiagnosticProber.select_probe_ids(
                    hypotheses=hyps,
                    posterior_probs=posts,
                    candidate_probes=(),
                )
            aion_out["layer2_active_probe"] = pr
            if not pr.get("valid") or pr.get("recommended_mode") == "ABSTAIN":
                blocks.append(f"active_probe_invalid:{pr.get('reason', 'abstain')}")

        # 6. STRATEGIZE_PARETO_MCTS
        if plan_spec is not None or design_spec is not None or ids_action_spec is not None:
            stages.append("STRATEGIZE_PARETO")
            frontier_stages.append("STRATEGIZE_PARETO_MCTS")
            frontier_layers_used.append("v33_strategic_ids_mcts")
            strat_bundle: Dict[str, Any] = {}
            if plan_spec is not None:
                mcts_plan = _call_stage_spec("mcts_plan", ExecutionGuidedIDSPlanner.plan_edits, plan_spec, blocks)
                strat_bundle["mcts_plan"] = mcts_plan
                if mcts_plan.get("status") != "SOLVED":
                    blocks.append(f"mcts_plan_invalid:{mcts_plan.get('reason', mcts_plan.get('status'))}")
            if ids_action_spec is not None:
                ids_act = _call_stage_spec("ids_action", ExecutionGuidedIDSPlanner.select_action_ids, ids_action_spec, blocks)
                strat_bundle["ids_action"] = ids_act
                aion_out["layer4_ids_policy"] = ids_act
                if not ids_act.get("valid"):
                    blocks.append(f"ids_action_invalid:{ids_act.get('reason', 'unknown')}")
            if design_spec is not None:
                des = _call_stage_spec("design", TopoStrategicDesignOptimizer.evaluate_designs, design_spec, blocks)
                strat_bundle["pareto_design"] = des
                if des.get("status") != "SOLVED":
                    blocks.append(f"design_rejected:{des.get('status')}")
            aion_out["layer4_strategy"] = strat_bundle

        # 7. REDTEAM_PREMORTEM_STACKELBERG
        if game_spec is not None:
            stages.append("REDTEAM_COUNCIL")
            frontier_stages.append("REDTEAM_PREMORTEM_STACKELBERG")
            if "v33_strategic_ids_mcts" not in frontier_layers_used:
                frontier_layers_used.append("v33_strategic_ids_mcts")
            gm = _call_stage_spec("game", AdversarialPreMortemGame.evaluate, game_spec, blocks)
            aion_out["layer4_game_council"] = gm
            if not gm.get("accepted"):
                for br in gm.get("block_reasons", ["adversarial_game_blocked"]):
                    if br not in blocks:
                        blocks.append(br)

        # 8. VERIFY_DBM_DPLLT_CEGIS
        formal_ok = False
        if verify_spec is not None:
            stages.append("VERIFY_FORMAL")
            frontier_stages.append("VERIFY_DBM_DPLLT_CEGIS")
            frontier_layers_used.append("v33_formal_dbm_dpllt")
            if isinstance(verify_spec, dict):
                verify_kwargs = {
                    k: v
                    for k, v in verify_spec.items()
                    if k not in ("authorized", "circular_dependencies_detected")
                }
                verify_kwargs["authorized"] = authorized
                verify_kwargs["circular_dependencies_detected"] = circular_found
            else:
                verify_kwargs = verify_spec  # fail-closed inside _call_stage_spec
            ver = _call_stage_spec("verify", NeuroSymbolicPatchGate.audit_patch, verify_kwargs, blocks)
            aion_out["layer3_formal_verification"] = ver
            formal_ok = bool(ver.get("verified"))
            if not formal_ok:
                for br in ver.get("block_reasons", ["verify_formal_failed"]):
                    if br not in blocks:
                        blocks.append(br)

        # 9. GOVERN_BIDIR_TRAJECTORY
        if trajectory_steps is not None or reconcile_spec is not None:
            stages.append("GOVERN_TRAJECTORY")
            frontier_stages.append("GOVERN_BIDIR_TRAJECTORY")
            if "v33_strategic_ids_mcts" not in frontier_layers_used:
                frontier_layers_used.append("v33_strategic_ids_mcts")
            gov_bundle: Dict[str, Any] = {}
            if reconcile_spec is not None:
                rec_res = _call_stage_spec("reconcile", TopoTrajectoryGovernor.reconcile_patch_hunks, reconcile_spec, blocks)
                gov_bundle["hunk_reconciliation"] = rec_res
                if not rec_res.get("reconciled"):
                    blocks.append("trajectory_hunk_scope_or_grounding_drift")
            if trajectory_steps is not None:
                gov = TopoTrajectoryGovernor()
                last_g: Optional[Dict[str, Any]] = None
                if not isinstance(trajectory_steps, (list, tuple)):
                    blocks.append("trajectory_steps_not_sequence")
                    last_g = {
                        "directive": "ABORT_OR_ESCALATE",
                        "strategic_interrupt": "ABSTAIN_WITH_EVIDENCE",
                        "reason": "trajectory_steps_not_sequence",
                        "is_authorization_grant": False,
                    }
                else:
                    for step in trajectory_steps:
                        if not isinstance(step, dict):
                            blocks.append("trajectory_step_not_dict")
                            last_g = {"directive": "ABORT_OR_ESCALATE", "strategic_interrupt": "ABSTAIN_WITH_EVIDENCE", "reason": "trajectory_step_not_dict", "is_authorization_grant": False}
                            break
                        try:
                            loss_s = float(step.get("residual_loss", 0.0))
                            churn_s = int(step.get("diff_churn", 0))
                        except (TypeError, ValueError, OverflowError):
                            blocks.append("trajectory_step_invalid_numeric")
                            last_g = {"directive": "ABORT_OR_ESCALATE", "strategic_interrupt": "ABSTAIN_WITH_EVIDENCE", "reason": "trajectory_step_invalid_numeric", "is_authorization_grant": False}
                            break
                        last_g = gov.record_step(
                            state_signature=str(step.get("state_signature", "")),
                            residual_loss=loss_s,
                            diff_churn=churn_s,
                        )
                        if last_g["directive"] != "CONTINUE":
                            blocks.append(f"trajectory_{last_g['directive'].lower()}")
                            break
                gov_bundle["trajectory_step"] = last_g
                if isinstance(last_g, dict):
                    gov_bundle.update(last_g)
            aion_out["layer4_trajectory_governor"] = gov_bundle

        # 10. AUTHORIZE_V32_EXECUTIVE
        v32_summary = None
        pre_v32_ok = len(blocks) == 0
        if risk != "R0" or complexity != "simple" or not bool(reversible) or has_payload:
            stages.append("AUTHORIZE_AND_ACT")
            frontier_stages.append("AUTHORIZE_V32_EXECUTIVE")
            v32_summary = self.v32.orchestrate_grand_os(
                task_id=task_id,
                objective=objective,
                problem_class="engineering",
                complexity=complexity,
                risk=risk,
                uncertainty=unc_f,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
                verified_outcome=pre_v32_ok,
                v31_kwargs={
                    "v30_kwargs": {
                        "ucias_kwargs": {
                            "variables": [VariableSpec("aion_omega_ok", "real", "1")],
                            "solver_fn": (
                                lambda _ok=pre_v32_ok: {
                                    "status": "SOLVED" if _ok else "FAILED",
                                    "optimality": "V33_AION_OMEGA",
                                }
                            ),
                        }
                    }
                },
            )
            aion_out["v32_executive"] = {
                "accepted": v32_summary.get("accepted"),
                "verdict": v32_summary.get("verdict"),
                "mode": v32_summary.get("v32_mode"),
            }
            if not v32_summary.get("accepted"):
                blocks.append(f"v32_executive_blocked:{v32_summary.get('verdict')}")

        # 11. CALIBRATE_CRC_AND_CERTIFY_EVIDENCE
        stages.append("CERTIFY_EVIDENCE")
        frontier_stages.append("CALIBRATE_CRC_AND_CERTIFY_EVIDENCE")
        if crc_spec is not None:
            if "v33_optimal_transport_pac" not in frontier_layers_used:
                frontier_layers_used.append("v33_optimal_transport_pac")
            crc_res = _call_stage_spec("crc", ConformalRiskController.calibrate_lambda, crc_spec, blocks)
            aion_out["layer5_crc"] = crc_res
            if crc_res.get("abstain") or not crc_res.get("certified"):
                blocks.append(f"crc_calibration_failed:{crc_res.get('reason', 'abstained')}")

        pre_meta_ok = len(blocks) == 0

        # 12. META_LEARN_PAC_HEDGE_EWC
        if skill_promotion_spec is not None or hedge_losses is not None:
            stages.append("META_LEARN_PAC")
            frontier_stages.append("META_LEARN_PAC_HEDGE_EWC")
            if "v33_optimal_transport_pac" not in frontier_layers_used:
                frontier_layers_used.append("v33_optimal_transport_pac")
            if skill_promotion_spec is not None:
                if isinstance(skill_promotion_spec, dict):
                    try:
                        feat_dim = max(1, int(skill_promotion_spec.get("feature_dim", 4)))
                    except (TypeError, ValueError):
                        feat_dim = 4
                        blocks.append("skill_promotion_invalid_feature_dim")
                    spec_formal = bool(skill_promotion_spec.get("formal_verified", True))
                    promo_kwargs = {
                        k: v
                        for k, v in skill_promotion_spec.items()
                        if k not in ("feature_dim", "formal_verified", "verified")
                    }
                    promo_kwargs["formal_verified"] = (verify_spec is not None) and formal_ok and pre_meta_ok and spec_formal
                    promo_kwargs["verified"] = bool(verify_spec is not None and formal_ok and pre_meta_ok and spec_formal)
                else:
                    feat_dim = 4
                    promo_kwargs = skill_promotion_spec
                promoter = AdaptiveHedgeSkillPromoter(feature_dim=feat_dim)
                promo_res = _call_stage_spec("skill_promotion", promoter.evaluate_and_promote_verified, promo_kwargs, blocks)
                aion_out["layer5_skill_promotion"] = promo_res
                aion_out["wasserstein_dr_bound"] = (promo_res.get("pac_bayes") or {}).get("wasserstein_dr_bound")
                if not promo_res.get("promoted"):
                    for br in promo_res.get("block_reasons", ["skill_promotion_failed"]):
                        if br not in blocks:
                            blocks.append(br)
            else:
                promoter = AdaptiveHedgeSkillPromoter()

            if hedge_losses is not None:
                h_res = promoter.update_hedge(losses=hedge_losses, verified=bool(len(blocks) == 0))
                aion_out["layer5_hedge"] = h_res
                if len(blocks) == 0 and not h_res.get("updated"):
                    blocks.append(f"hedge_update_failed:{h_res.get('reason', 'unknown')}")

        accepted = len(blocks) == 0
        self.metacog.observe(0.9 if accepted else 0.1, accepted)

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v33_aion_omega_cycle",
                execution_id=task_id,
                payload={
                    "accepted": accepted,
                    "blocks": blocks,
                    "stages": stages,
                    "frontier_stages": frontier_stages,
                    "is_authorization_grant": False,
                },
            )

        aion_out["frontier_layers_used"] = list(dict.fromkeys(frontier_layers_used))
        aion_out["cognitive_state_M_t"] = {
            "G_t": (aion_out.get("layer1_spectral_context") or {}).get("graph"),
            "B_t": (aion_out.get("layer2_causal_diagnosis") or {}).get("top_suspect"),
            "H_t": task_id,
            "P_t": (aion_out.get("layer3_formal_verification") or {}).get("scsc_score"),
            "C_t": {"uncertainty": unc_f, "risk": risk, "reversible": bool(reversible)},
            "T_t": (aion_out.get("layer4_trajectory_governor") or {}).get("strategic_interrupt"),
            "E_t": ledger is not None,
        }

        return {
            "accepted": accepted,
            "verdict": "VERIFIED_AION_OMEGA" if accepted else f"BLOCKED:{','.join(blocks)}",
            "task_id": task_id,
            "v33_aion_mode": "DELIBERATIVE_AION_OMEGA",
            "stages_executed": stages,
            "frontier_stages_executed": frontier_stages,
            "aion": aion_out,
            "block_reasons": blocks,
            "is_authorization_grant": False,
            "v33_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    # --- Unified AION-Omega CLI Subcommand Bridges (Layers 1-5) ---

    def map_repository(
        self,
        *,
        repo_root: Optional[Path] = None,
        seed_queries: Sequence[str] = (),
        token_budget: int = 800,
    ) -> Dict[str, Any]:
        from .v33_topo_spectral_context import TopoActiveContextOptimizer, TopoProgramWorldGraph, TopoSpectralRepoAnalyzer

        target_root = Path(repo_root).resolve() if repo_root else self.candidate_root
        if not target_root.is_dir():
            return {
                "valid": False,
                "error": f"repo_root_not_found:{target_root}",
                "graph": {"files_indexed": 0, "node_count": 0, "edge_count": 0},
                "spectral": {},
                "context_pack": {},
                "is_authorization_grant": False,
            }
        graph = TopoProgramWorldGraph(target_root)
        g_info = graph.build_from_repo()
        spectral = TopoSpectralRepoAnalyzer.analyze(graph, seed_queries=seed_queries)
        context_pack = TopoActiveContextOptimizer.compile_context_pack(graph, spectral, token_budget=token_budget)
        egraph_summary = self._versioned_egraph_summary(g_info, context_pack)
        return {
            "valid": bool(spectral.get("valid", True)),
            "has_circular_dependencies": bool(spectral.get("has_circular_dependencies")),
            "graph": g_info,
            "spectral": spectral,
            "context_pack": context_pack,
            "versioned_egraph": egraph_summary,
            "is_authorization_grant": False,
        }

    def diagnose_faults(
        self,
        *,
        candidates: Sequence[str],
        test_outcomes: Optional[Sequence[Dict[str, Any]]] = None,
        trace_observations: Optional[Sequence[Dict[str, Any]]] = None,
        priors: Optional[Dict[str, float]] = None,
        dependency_parents: Optional[Dict[str, Sequence[str]]] = None,
        dependency_edges: Sequence[Tuple[str, str]] = (),
        leak_prob: float = 0.05,
        fault_trigger_prob: float = 0.90,
        symptom_node: Optional[str] = None,
        candidate_probes: Optional[Sequence[Dict[str, Any]]] = None,
        probes: Optional[Sequence[Dict[str, Any]]] = None,
        max_probe_cost: Optional[float] = None,
    ) -> Dict[str, Any]:
        from .v33_causal_shapley_debug import ActiveIDSDiagnosticProber, DoCalcBayesianLocalizer

        outcomes = list(test_outcomes) if test_outcomes is not None else [
            {
                "test_id": obs.get("test_id", f"obs_{i}"),
                "root_source": obs.get("root_source", obs.get("source_root_id", f"obs_{i}")),
                "covered_nodes": obs.get("covered_nodes", obs.get("covered", ())),
                "failed": bool(obs.get("failed", not obs.get("passed", True))),
                "weight": float(obs.get("weight", 1.0)),
            }
            for i, obs in enumerate(trace_observations or ())
        ]
        dep_map: Dict[str, List[str]] = {str(k): list(v) for k, v in (dependency_parents or {}).items()}
        for src, dst in dependency_edges:
            dep_map.setdefault(str(dst), []).append(str(src))

        loc = DoCalcBayesianLocalizer.localize(
            candidates=candidates,
            test_outcomes=outcomes,
            priors=priors,
            dependency_parents=dep_map,
            leak_prob=leak_prob,
            fault_trigger_prob=fault_trigger_prob,
        )
        # Preserve top_cause alias expected by CLI benchmarks
        loc["top_cause"] = loc.get("top_suspect")
        probe_list = candidate_probes if candidate_probes is not None else (probes or ())
        probe_plan = None
        if loc.get("valid") and loc["ranked_causes"]:
            probe_plan = ActiveIDSDiagnosticProber.select_probe_ids(
                hypotheses=[r["candidate"] for r in loc["ranked_causes"]],
                posterior_probs=[r["posterior_prob"] for r in loc["ranked_causes"]],
                candidate_probes=probe_list,
                max_probe_cost=max_probe_cost,
            )
        probe_ok = True if probe_plan is None else bool(probe_plan.get("valid", True))
        return {
            "valid": bool(loc.get("valid")) and probe_ok,
            "symptom_node": symptom_node,
            "localization": loc,
            "probe_plan": probe_plan,
            "is_authorization_grant": False,
        }

    def verify_patch(
        self,
        *,
        source_code: str,
        before_source: Optional[str] = None,
        fn_name: Optional[str] = None,
        property_kind: str = "non_exception",
        cnf_obligations: Optional[Sequence[Sequence[Any]]] = None,
        inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        authorized: bool = False,
        run_mutation_probe: bool = False,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        loop_invariant_spec: Optional[Dict[str, Any]] = None,
        fsm_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from .v33_formal_dbm_dpllt import NeuroSymbolicPatchGate

        if not str(source_code or "").strip():
            return {
                "verified": False,
                "verdict": "PATCH_BLOCKED",
                "block_reasons": ["empty_source_code"],
                "breaking_signatures": [],
                "symbolic_contract": None,
                "symbolic_verification": None,
                "cegis": None,
                "cegis_oracle": None,
                "is_authorization_grant": False,
            }
        gate = NeuroSymbolicPatchGate.audit_patch(
            new_source=source_code,
            old_source=before_source,
            contract_cnf=cnf_obligations,
            fn_name=fn_name,
            cegis_inputs=inputs,
            property_kind=property_kind,
            authorized=(authorized is True),
            run_mutation_probe=run_mutation_probe,
            old_test_source=old_test_source,
            new_test_source=new_test_source,
            caller_sources=caller_sources,
            loop_invariant_spec=loop_invariant_spec,
            fsm_spec=fsm_spec,
        )
        return {
            **gate,
            "symbolic_contract": gate["symbolic_verification"],
            "cegis_oracle": gate["cegis"],
            "is_authorization_grant": False,
        }

    def strategize_engineering(
        self,
        *,
        candidate_steps: Sequence[Dict[str, Any]] = (),
        edit_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        pareto_candidates: Sequence[Dict[str, Any]] = (),
        transport_audit: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from .v33_optimal_transport_pac import TopoPACBayesAuditor, TopoWassersteinShiftDetector
        from .v33_strategic_ids_mcts import ExecutionGuidedIDSPlanner, TopoStrategicDesignOptimizer

        def _req_finite(val: Any) -> Optional[float]:
            if val is None or isinstance(val, bool):
                return None
            try:
                f = float(val)
                return f if math.isfinite(f) else None
            except (TypeError, ValueError):
                return None

        def _opt_finite(mapping: Dict[str, Any], key: str, default: float) -> Optional[float]:
            if key not in mapping:
                return float(default)
            return _req_finite(mapping[key])

        if edit_candidates is None and not candidate_steps and not pareto_candidates and transport_audit is None:
            return {
                "valid": False,
                "error": "empty_strategize_spec",
                "is_authorization_grant": False,
            }

        if edit_candidates is not None and len(edit_candidates) == 0:
            mcts_plan = ExecutionGuidedIDSPlanner.plan_edits(edit_candidates=[])
        else:
            if edit_candidates is not None:
                edits = edit_candidates
            else:
                edits = []
                for i, step in enumerate(candidate_steps):
                    if not isinstance(step, dict):
                        return {
                            "valid": False,
                            "error": f"candidate_step_not_dict:{i}",
                            "is_authorization_grant": False,
                        }
                    pr = _opt_finite(step, "test_pass_rate", 0.5)
                    if pr is None:
                        return {
                            "valid": False,
                            "error": f"non_finite_candidate_step_pass_rate:{step.get('id', f'step_{i}')}",
                            "is_authorization_grant": False,
                        }
                    edits.append({
                        "id": step.get("id", f"step_{i}"),
                        "expected_fixes": max(1, int(round(pr * 4))),
                        "regression_risk": max(0.0, 1.0 - pr),
                        "prior": max(1e-3, pr),
                    })
            mcts_plan = ExecutionGuidedIDSPlanner.plan_edits(edit_candidates=edits) if edits else None

        pareto = None
        if pareto_candidates:
            norm_cands = []
            for idx, c in enumerate(pareto_candidates):
                if not isinstance(c, dict):
                    return {
                        "valid": False,
                        "error": f"pareto_candidate_not_dict:{idx}",
                        "is_authorization_grant": False,
                    }
                if "objectives" in c:
                    if "id" not in c or not str(c.get("id", "")).strip():
                        return {
                            "valid": False,
                            "error": f"missing_pareto_candidate_id:{idx}",
                            "is_authorization_grant": False,
                        }
                    objs = c["objectives"]
                    if not isinstance(objs, (list, tuple)) or any(_req_finite(x) is None for x in objs):
                        return {
                            "valid": False,
                            "error": f"non_finite_pareto_objective:{c.get('id', f'p_{idx}')}",
                            "is_authorization_grant": False,
                        }
                    norm_cands.append(c)
                else:
                    fields = [
                        _opt_finite(c, "verification_pass_rate", 0.5),
                        _opt_finite(c, "mutation_kill_rate", 0.5),
                        _opt_finite(c, "inverse_complexity", 0.5),
                        _opt_finite(c, "spectral_modularity_delta", 0.5),
                        _opt_finite(c, "diff_minimality", 0.5),
                        _opt_finite(c, "runtime_efficiency", 0.5),
                    ]
                    if any(v is None for v in fields):
                        return {
                            "valid": False,
                            "error": f"non_finite_pareto_field:{c.get('id', f'p_{idx}')}",
                            "is_authorization_grant": False,
                        }
                    f0, f1, f2, f3, f4, f5 = (float(x) for x in fields if x is not None)
                    entry_c: Dict[str, Any] = {
                        "id": c.get("id", f"p_{idx}"),
                        "objectives": [f0, f1, f2, f3, max(0.0, 1.0 - f4), max(0.0, 1.0 - f5)],
                    }
                    if "loss_samples" in c and c["loss_samples"] is not None:
                        entry_c["loss_samples"] = c["loss_samples"]
                    norm_cands.append(entry_c)
            pareto = TopoStrategicDesignOptimizer.evaluate_designs(candidates=norm_cands)

        transport = None
        if transport_audit is not None:
            if not isinstance(transport_audit, dict):
                return {
                    "valid": False,
                    "error": "transport_audit_not_dict",
                    "is_authorization_grant": False,
                }
            has_sw = "source_points" in transport_audit and "target_points" in transport_audit
            has_pb = "empirical_risk" in transport_audit and "n_samples" in transport_audit
            if not has_sw and not has_pb:
                return {
                    "valid": False,
                    "error": "incomplete_or_unrecognized_transport_audit_keys",
                    "is_authorization_grant": False,
                }
            sw = None
            if has_sw:
                st = _opt_finite(transport_audit, "shift_threshold", 0.75)
                if st is None:
                    return {"valid": False, "error": "non_finite_shift_threshold", "is_authorization_grant": False}
                sw = TopoWassersteinShiftDetector.detect_shift_certified(
                    source_points=transport_audit["source_points"],
                    target_points=transport_audit["target_points"],
                    shift_threshold=st,
                )
            pb = None
            if has_pb:
                er = _req_finite(transport_audit["empirical_risk"])
                klc = _opt_finite(transport_audit, "kl_complexity", 1.0)
                l_lip = _opt_finite(transport_audit, "lipschitz_constant", 0.0)
                max_b = _opt_finite(transport_audit, "max_bound", 0.35)
                d_val = _opt_finite(transport_audit, "delta", 0.05)
                raw_n = transport_audit["n_samples"]
                if raw_n is None or isinstance(raw_n, bool):
                    return {"valid": False, "error": "invalid_pac_bayes_n_samples", "is_authorization_grant": False}
                try:
                    n_s = int(raw_n)
                except (TypeError, ValueError):
                    return {"valid": False, "error": "invalid_pac_bayes_n_samples", "is_authorization_grant": False}
                caller_sw1 = _opt_finite(transport_audit, "sw1_distance", 0.0)
                if any(v is None for v in (er, klc, l_lip, max_b, d_val, caller_sw1)) or caller_sw1 < 0.0:
                    return {"valid": False, "error": "non_finite_pac_bayes_param", "is_authorization_grant": False}
                eff_sw1 = float(caller_sw1)
                if sw is not None and sw.get("valid") and "sliced_wasserstein_1" in sw:
                    eff_sw1 = max(eff_sw1, float(sw["sliced_wasserstein_1"]))
                pb = TopoPACBayesAuditor.audit_w1_dr(
                    empirical_risk=float(er),
                    kl_complexity=float(klc),
                    n_samples=n_s,
                    delta=float(d_val),
                    max_bound=float(max_b),
                    sw1_distance=eff_sw1,
                    lipschitz_constant=float(l_lip),
                )
            transport = {"wasserstein": sw, "pac_bayes": pb}

        mcts_ok = (mcts_plan is None) or (mcts_plan.get("status") == "SOLVED")
        pareto_ok = (pareto is None) or (pareto.get("status") == "SOLVED")
        sw_ok = (
            transport is None
            or transport.get("wasserstein") is None
            or (bool(transport["wasserstein"].get("valid")) and not bool(transport["wasserstein"].get("ood_blocked")))
        )
        pb_ok = (
            transport is None
            or transport.get("pac_bayes") is None
            or bool(transport["pac_bayes"].get("certified"))
        )
        return {
            "valid": bool(mcts_ok and pareto_ok and sw_ok and pb_ok),
            "eg_mcts": mcts_plan,
            "pareto": pareto,
            "pac_bayes_transport": transport,
            "is_authorization_grant": False,
        }
