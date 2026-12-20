"""V26 Stage 16: V26CognitiveOS — General Problem-Solving & Scientific Discovery Fabric (GPSDF)."""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .clof_trace_attribution import CognitiveProcessEvent, CognitiveRunTrace, OutcomeVector
from .gpsdf_problem_math import (
    AbstractionEngine,
    FormalProblemModel,
    ProblemIntelligenceCompiler,
    SolverPortfolio,
    UnitCheckExpr,
    VariableSpec,
)
from .gpsdf_science_collective import (
    AnalogicalKnowledgeEngine,
    CollectiveScientificReasoner,
    ResourceGovernanceGuard,
    ScientificDiscoveryEngine,
)
from .gpsdf_synthesis_proof import (
    AlgorithmBenchmarkOptimizer,
    IndependentChallengeEngine,
    ProgramSynthesizer,
    TheoremProofEngine,
    VerifiedSkillSynthesizer,
)
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v25_os import V25CognitiveOS

VALID_V26_OUTCOMES = frozenset({
    "SOLVED",
    "VERIFIED",
    "APPROXIMATE",
    "PARTIALLY_VERIFIED",
    "INCONCLUSIVE",
    "INSUFFICIENT_INFORMATION",
    "INFEASIBLE",
    "UNBOUNDED",
    "SEARCH_BUDGET_EXHAUSTED",
    "UNSUPPORTED",
})


class V26CognitiveOS:
    """Unified GPSDF (V26) + GWSIF (V25) + CLOF (V24) + V23/V22/V21/V20/Omega Operating System."""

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
        self.ctx.register_layer("v26", self)
        self.v25 = V25CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        self.compiler = ProblemIntelligenceCompiler()
        self.abstraction = AbstractionEngine()
        self.math = self.ctx.math_engine
        self.portfolio = SolverPortfolio(self.math)
        self.synthesizer = ProgramSynthesizer()
        self.prover = TheoremProofEngine()
        self.bench_opt = AlgorithmBenchmarkOptimizer()
        self.science = ScientificDiscoveryEngine(causal_world=self.v25.causal_world)
        self.analogy = AnalogicalKnowledgeEngine()
        self.collective_science = CollectiveScientificReasoner()
        self.challenger = IndependentChallengeEngine()
        self.skill_synth = VerifiedSkillSynthesizer(library=self.ctx.skills)
        self.guard = ResourceGovernanceGuard()

    def solve_and_verify(
        self,
        *,
        problem_id: str,
        objective_text: str,
        problem_class: str = "engineering",
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        variables: Optional[List[VariableSpec]] = None,
        constraints: Optional[List[str]] = None,
        assumptions: Optional[List[str]] = None,
        unit_checks: Optional[List[UnitCheckExpr]] = None,
        required_inputs: Optional[List[str]] = None,
        math_structure: Optional[str] = None,
        solver_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        chosen_method: str = "deterministic_solver",
        challenge_fn: Optional[Callable[[Any], Any]] = None,
        challenge_property: Optional[Callable[[Any, Any], bool]] = None,
        challenge_cases: Optional[List[Any]] = None,
        max_steps: int = 500,
        admit_skill_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        # Fast path for trivial/simple queries without explicit mathematical/solver payloads
        is_fast_reflex = (
            complexity == "simple"
            and uncertainty <= 0.30
            and risk == "R0"
            and solver_fn is None
            and unit_checks is None
            and required_inputs is None
            and variables is None
        )
        if is_fast_reflex:
            v25_res = self.v25.run_world_cognitive_cycle(
                task_id=problem_id,
                objective=objective_text,
                problem_class=problem_class,
                complexity=complexity,
                risk=risk,
                uncertainty=uncertainty,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
            )
            if not v25_res.get("accepted"):
                return {**v25_res, "outcome_status": "UNSUPPORTED"}
            return {
                **v25_res,
                "v26_mode": "reflex_gpsdf",
                "outcome_status": "VERIFIED",
                "is_authorization_grant": False,
                "v26_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # 1. INTENT -> FORMALIZE -> CLASSIFY
        formal: FormalProblemModel = self.compiler.compile(
            problem_id=problem_id,
            objective_text=objective_text,
            variables=variables,
            constraints=constraints,
            assumptions=assumptions,
            unit_checks=unit_checks,
            required_inputs=required_inputs,
            math_structure=math_structure,
        )
        if not formal.ready_to_solve:
            blocker = formal.resolution_blocker or "INSUFFICIENT_INFORMATION"
            mapped = "UNSUPPORTED" if blocker == "UNIT_INCONSISTENCY" else blocker
            return {
                "accepted": False,
                "problem_id": problem_id,
                "v26_mode": "deliberative_gpsdf",
                "outcome_status": mapped,
                "blocker": blocker,
                "unit_errors": formal.unit_errors,
                "contradictions": formal.contradictions,
                "unknowns": formal.unknowns,
                "is_authorization_grant": False,
                "v26_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # 2. ABSTRACT & ANALOGICAL CHECK
        abstraction = self.abstraction.analyze(formal)
        analogy = self.analogy.match_and_transfer(problem=formal)

        # 3. FORMULATE -> SOLVE
        if solver_fn is not None:
            raw_sol, pcr = self.portfolio.run_and_certify(
                problem_id=problem_id,
                chosen_method=chosen_method,
                solver_fn=solver_fn,
                assumptions=formal.assumptions,
                formal_rep=formal.math_contract.to_dict() if formal.math_contract else None,
            )
            steps_used = int(raw_sol.get("nodes_visited", raw_sol.get("iterations", raw_sol.get("steps", 1))))
            budget_ok, budget_msg = self.guard.check_budget(steps_used=steps_used, max_steps=max_steps)
            if not budget_ok:
                raw_sol = {**raw_sol, "status": budget_msg}
        else:
            raw_sol = {"status": "PARTIALLY_VERIFIED", "solution": abstraction["essential_variables"], "solver": "abstraction_only"}
            pcr = None

        raw_status = str(raw_sol.get("status", "INCONCLUSIVE"))
        if raw_status not in VALID_V26_OUTCOMES:
            raw_status = "PARTIALLY_VERIFIED"

        # 4. CHALLENGE & VERIFY
        challenge_res: Optional[Dict[str, Any]] = None
        if challenge_fn is not None and challenge_property is not None and challenge_cases is not None:
            challenge_res = self.challenger.challenge_function(
                fn=challenge_fn,
                property_fn=challenge_property,
                edge_cases=challenge_cases,
            )
            if not challenge_res["passed"] and raw_status in ("SOLVED", "VERIFIED", "APPROXIMATE"):
                raw_status = "INCONCLUSIVE"

        # 5. Governed V25/V24/V23/Omega Cycle & Persistence
        v25_res = self.v25.run_world_cognitive_cycle(
            task_id=problem_id,
            objective=objective_text,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            outcome_correctness=1.0 if raw_status in ("SOLVED", "VERIFIED") else (0.75 if raw_status == "APPROXIMATE" else 0.3),
        )
        if not v25_res.get("accepted"):
            return {**v25_res, "outcome_status": "UNSUPPORTED", "is_authorization_grant": False}

        # 6. LEARN — optional validated skill admission into existing SkillTemplateLibrary
        skill_admitted = False
        skill_reason: Any = None
        if admit_skill_id and raw_status in ("SOLVED", "VERIFIED"):
            tr = CognitiveRunTrace(f"run_{problem_id}", problem_id, project_id, chosen_method, f"cpg_{problem_id}", 1)
            tr.append_event(
                CognitiveProcessEvent(
                    event_id=f"ev_{problem_id}",
                    run_id=tr.run_id,
                    task_id=problem_id,
                    event_type="VERIFICATION_COMPLETED",
                    correlation_id=problem_id,
                    component_id=chosen_method,
                    component_version="26.0",
                    evidence_refs=[pcr.verification_artifact if pcr else f"gpsdf:{raw_status}"],
                )
            )
            ok_sk, info_sk = self.skill_synth.admit_procedure(
                template_id=admit_skill_id,
                version="1.0",
                task_class=formal.domain_class,
                trace=tr,
                outcome=OutcomeVector(correctness=0.95, completeness=1.0, evidence_quality=0.95, verification_quality=0.95, constraint_satisfied=True, latency_ms=1.0),
                proc_fn=challenge_fn,
                property_fn=challenge_property,
                edge_cases=challenge_cases,
            )
            skill_admitted = bool(ok_sk)
            skill_reason = None if ok_sk else info_sk

        # Persist V26 GPSDF summary into existing V22OperationalStore & EvidenceLedger
        store = self.ctx.writable_store
        ledger = self.ctx.writable_ledger
        stored_fact = False
        if store is not None:
            payload = {
                "problem_id": problem_id,
                "outcome_status": raw_status,
                "math_structure": formal.math_structure,
                "solver": raw_sol.get("solver"),
                "skill_admitted": skill_admitted,
            }
            stored_fact, _ = store.insert_fact(
                fact_id=f"v26_{problem_id}_{uuid.uuid4().hex[:8]}",
                project_id=project_id,
                entity=f"gpsdf:{problem_id}",
                predicate="resolution_summary",
                claim_value=json.dumps(payload, sort_keys=True, separators=(",", ":")),
                valid_from=0,
                evidence_refs=[pcr.verification_artifact if pcr else f"status:{raw_status}"],
                confidence=1.0 if raw_status in ("SOLVED", "VERIFIED") else 0.6,
            )
        if ledger is not None:
            ledger.append(
                task_id=problem_id,
                event_type="V26_GPSDF_RESOLUTION",
                artifact_ref=pcr.verification_artifact if pcr else f"status:{raw_status}",
                payload={"outcome_status": raw_status, "skill_admitted": skill_admitted},
            )

        return {
            **v25_res,
            "v26_mode": "deliberative_gpsdf",
            "outcome_status": raw_status,
            "formal_problem": formal.math_contract.to_dict() if formal.math_contract else None,
            "abstraction": abstraction,
            "analogy": analogy,
            "solver_result": raw_sol,
            "proof_carrying_result": asdict(pcr) if pcr else None,
            "challenge_result": challenge_res,
            "skill_admitted": skill_admitted,
            "skill_rejection_reason": skill_reason,
            "v26_persisted_fact": stored_fact,
            "is_authorization_grant": False,
            "v26_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
