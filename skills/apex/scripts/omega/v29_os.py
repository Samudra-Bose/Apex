"""V29 Stage 16: V29CognitiveOS — Autonomous Scientific Discovery & Verified Intelligence Fabric."""
from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .asdvif_causal_math_world import (
    CausalDiscoveryAssuranceEngine,
    MathematicalDiscoveryVerifier,
    PredictiveScientificWorldEngine,
    ProcessIsolatedSandbox,
)
from .asdvif_epistemic_experiment import (
    ActiveExperimentEngine,
    CorrelatedBayesianEngine,
    HypothesisDiscoveryEngine,
    assess_epistemic_abstention,
)
from .asdvif_knowledge_evolution import (
    CanonicalBenchmarkHarness,
    ScientificKnowledgeSynthesizer,
    StatisticalAdoptionGate,
)
from .gpsdf_problem_math import UnitCheckExpr, VariableSpec
from .uacia_fabric import (
    AgenticToolRouter,
    GoalMotivationEngine,
    MixtureOfReasonersRouter,
    PerceptionContextEngine,
    ProblemRepresentation,
    RCISAFGoalNode,
    RCISAF_13_STAGES,
    ReasonerOption,
    ResourceBudgetManager,
    ToolCandidate,
    UACIA_13_STAGES,
    UCIAS_13_STAGES,
    VerificationCertificate,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v28_os import V28CognitiveOS

V29_OPERATING_MODES = frozenset({
    "REFLEX",
    "DELIBERATIVE",
    "SCIENTIFIC",
    "MATHEMATICAL",
    "CAUSAL",
    "EXPERIMENTAL",
    "STRATEGIC",
    "COLLECTIVE",
    "VERIFICATION",
    "RECOVERY",
})


def compute_voc(expected_quality_after: float, current_quality: float, compute_cost: float) -> float:
    """Value of Computation: VOC(c) = E[Q_after_c] - Q_current - C(c)."""
    return round(float(expected_quality_after) - float(current_quality) - float(compute_cost), 6)


class V29CognitiveOS:
    """Unified ASD-VIF (V29) + RICF (V28) + PCIF (V27) + GPSDF (V26) + GWSIF (V25) + CLOF (V24) + V23-V20 OS."""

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
        self.ctx.register_layer("v29", self)
        self.v28 = V28CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        v27_layer = self.ctx.get_layer("v27") or getattr(self.v28, "v27")
        v26_layer = self.ctx.get_layer("v26")
        self.bayes = CorrelatedBayesianEngine()
        self.hypotheses = HypothesisDiscoveryEngine()
        self.experiments = ActiveExperimentEngine()
        self.causal = CausalDiscoveryAssuranceEngine(v27_layer.causal_engine)
        self.math_verifier = MathematicalDiscoveryVerifier(v26_layer.prover)
        self.sandbox = ProcessIsolatedSandbox()
        self.world_eval = PredictiveScientificWorldEngine()
        self.knowledge = ScientificKnowledgeSynthesizer(self.ctx.memory)
        self.adoption_gate = StatisticalAdoptionGate()
        self.benchmark = CanonicalBenchmarkHarness()
        self.perception = PerceptionContextEngine()
        self.mixture_router = MixtureOfReasonersRouter()
        self.tool_router = AgenticToolRouter()
        self.goals = GoalMotivationEngine()
        self.resource_manager = ResourceBudgetManager()

    def select_v29_mode(
        self,
        *,
        problem_class: str,
        complexity: str,
        risk: str,
        uncertainty: float,
        causal_question: bool = False,
        experiment_requested: bool = False,
        failure_count: int = 0,
    ) -> str:
        if failure_count >= 2:
            return "RECOVERY"
        if complexity == "simple" and uncertainty <= 0.30 and risk in ("R0", "R1") and problem_class in ("general", "engineering"):
            return "REFLEX"
        if causal_question or problem_class == "causal":
            return "CAUSAL"
        if experiment_requested:
            return "EXPERIMENTAL"
        if problem_class == "scientific":
            return "SCIENTIFIC"
        if problem_class == "mathematical":
            return "MATHEMATICAL"
        if problem_class == "strategic" or risk in ("R2", "R3"):
            return "STRATEGIC"
        return "DELIBERATIVE"

    def investigate_and_solve(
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
        causal_question: bool = False,
        experiment_requested: bool = False,
        expected_q_after: float = 0.90,
        current_q: float = 0.70,
        compute_cost: float = 0.05,
        variables: Optional[List[VariableSpec]] = None,
        unit_checks: Optional[List[UnitCheckExpr]] = None,
        solver_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        bayes_observations: Optional[List[Tuple[str, Dict[str, float]]]] = None,
        requested_assurance_level: str = "TESTED",
        synthesize_claim: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        mode = self.select_v29_mode(
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            causal_question=causal_question,
            experiment_requested=experiment_requested,
        )

        # Lightweight fast REFLEX shortcut on simple low-uncertainty tasks
        if mode == "REFLEX" and not (variables or unit_checks or solver_fn or bayes_observations or synthesize_claim):
            v28_res = self.v28.run_ricf_cycle(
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
                **v28_res,
                "v29_mode": "REFLEX",
                "is_authorization_grant": False,
                "v29_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        voc = compute_voc(expected_q_after, current_q, compute_cost)
        bayes_res = (
            self.bayes.update_with_dependency_guard(
                priors={"H1": 0.5, "H2": 0.5},
                observations=bayes_observations,
            )
            if bayes_observations
            else None
        )
        indep_sources = bayes_res["effective_independent_sources"] if bayes_res else 1
        abst = assess_epistemic_abstention(
            independent_sources=indep_sources,
            ood_detected=uncertainty > 0.85,
            causal_identified=(not causal_question) or authorized,
        )

        # Delegate governed execution & verification to V28CognitiveOS
        v28_res = self.v28.run_ricf_cycle(
            task_id=task_id,
            objective=objective,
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
            requested_assurance_level=requested_assurance_level,
        )

        verified_ok = bool(v28_res.get("accepted")) and v28_res.get("outcome_status") in ("SOLVED", "VERIFIED", "APPROXIMATE", "PARTIALLY_VERIFIED")
        synth_out = None
        if synthesize_claim and verified_ok:
            synth_out = self.knowledge.synthesize_finding(
                entry_id=f"kn_{task_id}",
                project_id=project_id,
                claim=synthesize_claim,
                scope=problem_class,
                assumptions=[f"risk:{risk}"],
                failure_conditions=["ood_shift"],
                evidence_refs=[str(v28_res.get("program_id", task_id))],
                epistemic_status="EXPERIMENTALLY_SUPPORTED" if problem_class == "scientific" else "MATHEMATICALLY_ESTABLISHED",
                negative_result=False,
                confidence=0.9,
            )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="V29_ASDVIF_CYCLE",
                artifact_ref=str(v28_res.get("program_id", task_id)),
                payload={"v29_mode": mode, "voc": voc, "abstain": abst["abstain"]},
            )

        return {
            **v28_res,
            "v29_mode": mode,
            "voc": voc,
            "correlated_bayes": bayes_res,
            "epistemic_abstention": abst,
            "synthesized_knowledge": synth_out,
            "is_authorization_grant": False,
            "v29_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def run_uacia_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        modality: str = "natural_language",
        source_uri: str = "user_prompt",
        observed_claims: Optional[List[str]] = None,
        problem_class: str = "engineering",
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        reasoner_options: Optional[List[ReasonerOption]] = None,
        tool_candidates: Optional[List[ToolCandidate]] = None,
        solver_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        variables: Optional[List[VariableSpec]] = None,
        paired_improvement_deltas: Optional[List[float]] = None,
    ) -> Dict[str, Any]:
        """Executes UACIA Stage A (PERCEIVE) -> Stage M (IMPROVE) cleanly over V29CognitiveOS."""
        t0 = time.perf_counter()

        # Stage A: PERCEIVE
        obs = self.perception.ingest(
            observation_id=f"obs_{task_id}",
            modality=modality,
            source_uri=source_uri,
            observed_claims=list(observed_claims or [objective]),
        )

        # Stage B: UNDERSTAND
        prob_rep = ProblemRepresentation(
            problem_id=task_id,
            objective=objective,
            desired_outcome=f"Verified resolution for {objective}",
            problem_class=problem_class,
            state_variables=[v.name for v in (variables or ())],
            constraints=[],
            assumptions=["governed_candidate_workspace"],
            available_actions=[c.tool_id for c in (tool_candidates or ()) if c.authorized],
            unavailable_actions=[c.tool_id for c in (tool_candidates or ()) if not c.authorized],
            uncertainty=uncertainty,
            dependencies=[],
            resource_budget=2.5,
            risk_limit=0.8 if risk in ("R0", "R1") else 0.5,
            requires_simple_direct=(complexity == "simple" and uncertainty <= 0.30 and risk == "R0"),
            verification_requirements=["independent_verification"],
            is_authorization_grant=False,
        )

        # Fast path check when simple direct applies cleanly
        if prob_rep.requires_simple_direct and not (reasoner_options or tool_candidates or solver_fn):
            base = self.investigate_and_solve(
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
                **base,
                "uacia_stages_executed": ["A_PERCEIVE", "B_UNDERSTAND", "I_EXECUTE", "J_VERIFY"],
                "context_observation": asdict(obs),
                "problem_representation": asdict(prob_rep),
                "is_authorization_grant": False,
                "uacia_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # Stage D: STRATEGIZE (Mixture-of-Reasoners Allocation)
        mix_res = (
            self.mixture_router.select_allocation(
                options=reasoner_options,
                budget_limit=prob_rep.resource_budget,
                risk_limit=prob_rep.risk_limit,
            )
            if reasoner_options
            else None
        )

        # Stage G-H: PLAN & GOVERN Tool Selection
        tool_res = (
            self.tool_router.select_tool(
                proposal_id=f"tool_{task_id}",
                candidates=tool_candidates,
            )
            if tool_candidates
            else None
        )

        # Stages C, E, F, I, J, K, L via investigate_and_solve
        core = self.investigate_and_solve(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            variables=variables,
            solver_fn=solver_fn,
            requested_assurance_level="MATHEMATICALLY_VALIDATED" if solver_fn else "TESTED",
        )

        verified_ok = bool(core.get("accepted"))
        cert = VerificationCertificate(
            certificate_id=f"cert_{task_id}",
            task_id=task_id,
            verified=verified_ok,
            evidence_level=str(core.get("evidence_assurance", {}).get("certified_level", "TESTED" if verified_ok else "INCONCLUSIVE")),
            evidence_refs=[obs.observation_id, str(core.get("program_id", task_id))],
            is_authorization_grant=False,
        )

        # Store mathematical/predictive insight cleanly across unified 9-category taxonomy
        self.v28.memory.store_memory(
            category="predictive",
            project_id=project_id,
            entity=f"uacia:{task_id}",
            claim_value=f"verified={verified_ok},mode={core.get('v29_mode')}",
            confidence=0.9 if verified_ok else 0.3,
            evidence_refs=cert.evidence_refs,
        )

        # Stage M: IMPROVE (if paired improvement deltas provided)
        improve_res = (
            self.adoption_gate.evaluate_adoption(paired_deltas=paired_improvement_deltas, epsilon=0.02)
            if paired_improvement_deltas is not None
            else None
        )

        return {
            **core,
            "uacia_stages_executed": list(UACIA_13_STAGES),
            "context_observation": asdict(obs),
            "problem_representation": asdict(prob_rep),
            "mixture_allocation": mix_res,
            "tool_proposal": tool_res,
            "verification_certificate": asdict(cert),
            "stage_m_improvement": improve_res,
            "is_authorization_grant": False,
            "uacia_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def run_rcisaf_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        goal_nodes: Optional[List[RCISAFGoalNode]] = None,
        total_budget: float = 5.0,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Executes RCISAF 13-stage cycle (PERCEIVE..IMPROVE) adding hierarchical PRIORITIZE governance."""
        t0 = time.perf_counter()
        prio_summary: Optional[Dict[str, Any]] = None
        if goal_nodes:
            gm = GoalMotivationEngine()
            for gn in goal_nodes:
                ok_g, msg_g = gm.register_goal(gn)
                if not ok_g:
                    return {
                        "accepted": False,
                        "task_id": task_id,
                        "reason": msg_g,
                        "is_authorization_grant": False,
                    }
            prio_summary = gm.prioritize(total_budget=total_budget)

        uacia_res = self.run_uacia_cycle(task_id=task_id, objective=objective, **kwargs)
        return {
            **uacia_res,
            "rcisaf_stages_executed": list(RCISAF_13_STAGES) if uacia_res.get("v29_mode") != "REFLEX" else ["PERCEIVE", "UNDERSTAND", "PRIORITIZE", "ACT", "VERIFY"],
            "goal_prioritization": prio_summary,
            "is_authorization_grant": False,
            "rcisaf_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def run_ucias_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        resource_request: Optional[Dict[str, float]] = None,
        prospective_commitment: Optional[str] = None,
        project_id: str = "default",
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Executes UCIAS 13-stage loop (PERCEIVE..REEVALUATE) with workload-aware budgets & prospective memory."""
        t0 = time.perf_counter()
        if resource_request:
            ok_r, msg_r = self.resource_manager.allocate(resource_request)
            if not ok_r:
                return {"accepted": False, "task_id": task_id, "reason": msg_r, "is_authorization_grant": False}

        rc_res = self.run_rcisaf_cycle(task_id=task_id, objective=objective, project_id=project_id, **kwargs)
        if prospective_commitment and rc_res.get("accepted"):
            self.v28.memory.store_memory(
                category="prospective",
                project_id=project_id,
                entity=f"commitment:{task_id}",
                claim_value=prospective_commitment,
                confidence=0.9,
                evidence_refs=[str(rc_res.get("program_id", task_id))],
            )
        return {
            **rc_res,
            "ucias_stages_executed": list(UCIAS_13_STAGES) if rc_res.get("v29_mode") != "REFLEX" else ["PERCEIVE", "UNDERSTAND", "ACT", "VERIFY"],
            "resource_utilization": self.resource_manager.utilization(),
            "is_authorization_grant": False,
            "ucias_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
