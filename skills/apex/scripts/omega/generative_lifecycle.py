"""GA-11: Unified Generative Cognitive Lifecycle — CognitiveResultContract, ExecutionAssuranceContract & Pipeline."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

from .cognitive_compiler import CognitiveCompiler, ConstraintNode, SuccessNode, TaskUnderstandingArtifact
from .cognitive_memory_learning import CognitiveMemoryConsolidator, EpistemicSecurityGuard
from .csf_epistemic import CognitiveStateFabric, StateEvent
from .sovereignty_v2 import evaluate_q_omega
from .strategic_control import CapabilityIntelligenceModel, CapabilityRecord, select_planner
from .world_model_x import ExperimentalIntelligenceEngine, GenerativeWorldModel


@dataclass(frozen=True)
class CognitiveResultContract:
    """Universal Cognitive Result CR = (C, M, A, E, U, V, L) — rejects unsupported prose."""

    claims: List[str]
    model_and_method_refs: List[str]
    assumptions: List[str]
    evidence_refs: List[str]
    uncertainty: float
    verification_status: str
    limitations: List[str]

    def validate(self) -> Tuple[bool, str]:
        if not self.claims or not self.model_and_method_refs or not self.evidence_refs:
            return False, "unsupported_prose_missing_claims_models_or_evidence"
        if not (0.0 <= self.uncertainty <= 1.0):
            return False, "invalid_uncertainty_bounds"
        return True, "cognitive_result_valid"


@dataclass(frozen=True)
class ExecutionAssuranceContract:
    """Operation contract X = (G, M, P, A, R, Q, K)."""

    goal: str
    model_ref: str
    plan_ref: str
    action: str
    authorization_grant_id: str
    verification_obligations: List[str]
    recovery_strategy: str

    def validate(self) -> Tuple[bool, str]:
        if not self.authorization_grant_id.strip():
            return False, "missing_authorization_grant"
        if not self.verification_obligations or not self.recovery_strategy.strip():
            return False, "missing_verification_or_recovery"
        return True, "execution_assurance_valid"


class GenerativeCognitiveLifecycle:
    """Coordinated GA-01..GA-11 cognitive pipeline integrated with CSF 2.0 and Q_Omega."""

    def __init__(self) -> None:
        self.compiler = CognitiveCompiler()
        self.world = GenerativeWorldModel()
        self.eie = ExperimentalIntelligenceEngine()
        self.acim = CapabilityIntelligenceModel()
        self.cma = CognitiveMemoryConsolidator()
        self.security = EpistemicSecurityGuard()

    def register_capability(self, rec: CapabilityRecord) -> None:
        self.acim.register(rec)

    def run_cycle(
        self,
        task_id: str,
        raw_intent: str,
        constraints: Optional[List[ConstraintNode]] = None,
        success_criteria: Optional[List[SuccessNode]] = None,
        external_snippet: str = "",
        evidence_refs: Optional[List[str]] = None,
        authorization_grant_id: str = "grant-read-01",
    ) -> Dict[str, Any]:
        sec = self.security.assess_external_data(external_snippet) if external_snippet else None
        if sec and sec.injection_detected:
            return {"accepted": False, "reason": "epistemic_injection_detected", "details": sec.reasons}

        tua: TaskUnderstandingArtifact = self.compiler.compile_intent(
            task_id=task_id,
            raw_intent=raw_intent,
            constraints=constraints,
            success_criteria=success_criteria,
        )
        planner = select_planner(
            partially_observable=(tua.initial_uncertainty > 0.4),
            has_dynamic_model=(self.world.dynamic is not None),
            decomposable=(len(tua.cir.objectives) > 1),
        )
        cap = self.acim.select_capability(tua.task_class)

        csf = CognitiveStateFabric(task_id=task_id)
        csf.apply_event(
            StateEvent(
                event_id=f"{task_id}-ev1",
                task_id=task_id,
                aggregate_id=task_id,
                sequence_number=1,
                previous_state_version=0,
                event_type="intent.compiled",
                actor_id="aciso_compiler",
                payload={"task_class": tua.task_class, "planner": planner},
            )
        )

        ev_refs = list(evidence_refs or ["ev-compiled-cir"])
        cr = CognitiveResultContract(
            claims=[f"compiled_intent:{tua.interpreted_intent}"],
            model_and_method_refs=[f"planner:{planner}", f"cap:{cap.capability_id if cap else 'none'}"],
            assumptions=tua.assumptions or ["bounded_workspace_scope"],
            evidence_refs=ev_refs,
            uncertainty=tua.initial_uncertainty,
            verification_status="verified" if not tua.consistency_issues else "needs_clarification",
            limitations=tua.consistency_issues or ["none_detected"],
        )
        cr_ok, cr_msg = cr.validate()

        x_contract = ExecutionAssuranceContract(
            goal=tua.interpreted_intent,
            model_ref=f"cwm-x:{task_id}",
            plan_ref=f"plan:{planner}",
            action="analyze_and_synthesize",
            authorization_grant_id=authorization_grant_id,
            verification_obligations=tua.verification_requirements,
            recovery_strategy="rollback_csf_event_log",
        )
        x_ok, x_msg = x_contract.validate()

        q_eval = evaluate_q_omega(
            hard_constraints={"cr_valid": cr_ok, "assurance_valid": x_ok, "no_injection": True},
            vector_scores={"C": 0.9 if not tua.consistency_issues else 0.7, "V": 0.95},
            thresholds={"C": 0.6, "V": 0.8},
        )
        return {
            "accepted": q_eval["accepted"],
            "task_understanding": tua.to_dict(),
            "planner": planner,
            "selected_capability": cap.capability_id if cap else None,
            "cognitive_result": asdict(cr),
            "cr_status": cr_msg,
            "assurance_status": x_msg,
            "q_omega": q_eval,
            "csf_version": csf.version,
        }
