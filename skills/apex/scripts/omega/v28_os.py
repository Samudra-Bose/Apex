"""V28 Stages 12-13: V28CognitiveOS — Recursive Intelligence & Autonomous Cognitive Architecture (RICF)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .gpsdf_problem_math import UnitCheckExpr, VariableSpec
from .gpsdf_science_collective import ScientificSubmission
from .gwsif_collective_learning import SpecialistWorldProposal
from .ricf_compiler_hybrid import (
    CognitiveArchitectureCompiler,
    HybridReasoningEngine,
    RecursiveStrategySynthesisEngine,
)
from .ricf_meta_assurance import (
    IndependentAssuranceEngine,
    MetaOptimizationController,
    RICFGovernanceValidator,
)
from .ricf_ml_memory_org import DynamicMultiAgentOrg, MLResearchFabric
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v27_os import V27CognitiveOS


class V28CognitiveOS:
    """Unified RICF (V28) + PCIF (V27) + GPSDF (V26) + GWSIF (V25) + CLOF (V24) + V23-V20 OS."""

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
        self.ctx.register_layer("v28", self)
        self.v27 = V27CognitiveOS(candidate_root=candidate_root, db_path=db_path, ledger_path=ledger_path, ctx=self.ctx)
        v26_layer = self.ctx.get_layer("v26")
        self.arch_compiler = CognitiveArchitectureCompiler()
        self.strategy_synth = RecursiveStrategySynthesisEngine(self.arch_compiler)
        self.hybrid_reasoner = HybridReasoningEngine(
            math_engine=self.ctx.math_engine,
            causal_engine=self.v27.causal_engine,
            world_model=self.v27.world_obs_model,
            synthesizer=v26_layer.synthesizer,
            prover=v26_layer.prover,
            simulator=self.v27.simulator,
            science=v26_layer.science,
        )
        self.ml_fabric = MLResearchFabric(self.ctx.math_engine)
        self.memory = self.ctx.memory
        self.org = DynamicMultiAgentOrg()
        self.meta_opt = MetaOptimizationController()
        self.assurance = IndependentAssuranceEngine()
        self.gov_validator = RICFGovernanceValidator(self.v27.resilience)

    def run_ricf_cycle(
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
        features: Optional[Dict[str, Any]] = None,
        hybrid_payloads: Optional[Dict[str, Any]] = None,
        variables: Optional[List[VariableSpec]] = None,
        unit_checks: Optional[List[UnitCheckExpr]] = None,
        solver_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        specialist_proposals: Optional[List[SpecialistWorldProposal]] = None,
        specialist_submissions: Optional[List[ScientificSubmission]] = None,
        requested_assurance_level: str = "TESTED",
        budget_limit: float = 2.5,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        # Adaptive compute shortcut for simple, low-risk tasks
        if (
            complexity == "simple"
            and uncertainty <= 0.30
            and risk == "R0"
            and not hybrid_payloads
            and not solver_fn
            and not variables
            and not specialist_proposals
        ):
            v27_res = self.v27.run_pcif_cycle(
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
                **v27_res,
                "v28_mode": "reflex_ricf",
                "is_authorization_grant": False,
                "v28_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # 1. Recursive Strategy Synthesis -> CognitiveProgram -> Validated CPG
        feat = dict(features or {"uncertainty": uncertainty, "symbolic_constraints": problem_class == "mathematical"})
        synth_res = self.strategy_synth.synthesize_architecture(
            task_id=task_id,
            problem_class=problem_class,
            features=feat,
            budget_limit=budget_limit,
        )
        prog = synth_res["selected_program"]

        ok_gov, gov_issues = self.gov_validator.validate_program_and_outcome(program=prog)
        if not ok_gov:
            return {"accepted": False, "task_id": task_id, "governance_issues": gov_issues, "is_authorization_grant": False}

        # 2. Hybrid Reasoning Execution
        hybrid_res = (
            self.hybrid_reasoner.execute_program(program=prog, payloads=hybrid_payloads)
            if hybrid_payloads
            else {"program_id": prog.program_id, "executed_paradigms": prog.reasoning_methods, "paradigm_outputs": {}}
        )

        # 3. Dynamic Multi-Agent Deliberation (if specialist inputs provided)
        org_roles = self.org.build_org(problem_class=problem_class)
        org_delib = (
            self.org.deliberate_with_guards(
                proposals=specialist_proposals,
                scientific_checks=specialist_submissions,
            )
            if specialist_proposals
            else None
        )

        # 4. Execute Governed V27/V26/V25/V24/V23/Omega Lifecycle
        v27_res = self.v27.run_pcif_cycle(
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
            specialist_submissions=specialist_submissions,
        )

        verified_ok = bool(v27_res.get("accepted")) and v27_res.get("outcome_status") in ("SOLVED", "VERIFIED", "APPROXIMATE", "PARTIALLY_VERIFIED")
        assurance = self.assurance.certify_evidence(
            requested_level=requested_assurance_level,
            tests_passed=verified_ok,
            independently_reproduced=verified_ok and ("scientific" in hybrid_res.get("executed_paradigms", [])),
            mathematical_validated=verified_ok and (
                "mathematical" in hybrid_res.get("executed_paradigms", [])
                or "symbolic" in hybrid_res.get("executed_paradigms", [])
                or v27_res.get("outcome_status") == "SOLVED"
            ),
            experimentally_supported=verified_ok and ("scientific" in hybrid_res.get("executed_paradigms", [])),
        )

        # 5. Verified-Only Meta-Optimization & 6-Layer Memory Capture
        self.meta_opt.record_verified_outcome(
            problem_class=problem_class,
            strategy_label=prog.architecture_label,
            succeeded=verified_ok,
            verified=verified_ok,
        )
        mem_rec = self.memory.store_memory(
            category="metacognitive",
            project_id=project_id,
            entity=f"ricf:{task_id}",
            claim_value=f"arch={prog.architecture_label},level={assurance['certified_level']}",
            confidence=0.9 if verified_ok else 0.3,
            evidence_refs=[prog.program_id],
        )

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="V28_RICF_CYCLE",
                artifact_ref=prog.program_id,
                payload={"architecture": prog.architecture_label, "evidence_level": assurance["certified_level"]},
            )

        return {
            **v27_res,
            "v28_mode": "deliberative_ricf",
            "program_id": prog.program_id,
            "architecture_label": prog.architecture_label,
            "reasoning_methods": prog.reasoning_methods,
            "org_roles": org_roles,
            "org_deliberation": org_delib,
            "hybrid_execution": hybrid_res,
            "evidence_assurance": assurance,
            "memory_record": mem_rec,
            "is_authorization_grant": False,
            "v28_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
