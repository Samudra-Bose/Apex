"""V25 GWSIF Stages 10-14: Collective World-Model Proposals & Dissent Preservation,
Neuro-Symbolic Constraint Verification, Continual Real-Outcome Calibration,
Resource-Bounded Simulation Cache, and V25 Persistence/Telemetry Integration.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .clof_experiments_eval import SafePolicyPromotion
from .collective_temporal import CollectiveDeliberationEngine, StructuredContribution
from .evidence_ledger import EvidenceLedger
from .gwsif_world_dynamics import TrajectoryRollout, TransitionModel
from .predictive_assurance import InvariantRegistry
from .sovereignty_v2 import ProofObligation
from .v22_persistence import LazyStoreHolderMixin, SCHEMA_VERSION, V22OperationalStore


@dataclass
class SpecialistWorldProposal:
    proposal_id: str
    contributor_id: str
    entity_id: str
    proposed_claim: str
    evidence_sources: List[str]
    shared_model_family: str
    uncertainty: float
    confidence: float
    method: str = "empirical"
    mutated_canonical_state: bool = False

    def __post_init__(self) -> None:
        if self.mutated_canonical_state:
            raise ValueError("Specialists propose claims only; never mutate canonical state directly")


class CollectiveWorldReconciler:
    """Reconciles specialist world proposals with source-independence & dissent preservation."""

    def __init__(self, *, min_independent_sources: int = 2) -> None:
        self.min_independent_sources = max(1, min_independent_sources)
        self.delib = CollectiveDeliberationEngine()

    def reconcile(self, proposals: List[SpecialistWorldProposal]) -> Dict[str, Any]:
        if not proposals:
            return {
                "accepted": False,
                "reason": "no_proposals",
                "independent_source_count": 0,
                "unresolved_dissent": [],
            }

        contributions = [
            StructuredContribution(
                contributor_id=p.contributor_id,
                role="specialist",
                claim=p.proposed_claim,
                evidence_sources=list(p.evidence_sources),
                method=p.method,
                assumptions=[f"family:{p.shared_model_family}"],
                uncertainty=p.uncertainty,
                evidence_quality=p.confidence,
            )
            for p in proposals
        ]
        delib_res = self.delib.deliberate(contributions)

        # Group claims and detect shared-source correlation (pseudo-consensus trap)
        by_claim: Dict[str, List[SpecialistWorldProposal]] = {}
        for p in proposals:
            by_claim.setdefault(p.proposed_claim, []).append(p)

        claim_metrics: Dict[str, Dict[str, Any]] = {}
        for claim, grp in by_claim.items():
            unique_sources: Set[str] = set()
            unique_families: Set[str] = set()
            for p in grp:
                unique_sources.update(p.evidence_sources)
                unique_families.add(p.shared_model_family)
            independent_count = min(len(unique_sources), len(unique_families))
            mean_conf = sum(p.confidence for p in grp) / len(grp)
            claim_metrics[claim] = {
                "supporters": len(grp),
                "unique_sources": sorted(unique_sources),
                "unique_families": sorted(unique_families),
                "independent_source_count": independent_count,
                "mean_confidence": round(mean_conf, 6),
                "shared_source_warning": len(grp) > 1 and independent_count < 2,
            }

        top_claim = max(
            claim_metrics,
            key=lambda c: (claim_metrics[c]["independent_source_count"], claim_metrics[c]["mean_confidence"]),
        )
        top_info = claim_metrics[top_claim]
        unresolved_dissent = [
            {"claim": c, **info}
            for c, info in claim_metrics.items()
            if c != top_claim
        ]
        accepted = top_info["independent_source_count"] >= self.min_independent_sources and not unresolved_dissent

        return {
            "accepted": accepted,
            "consensus_claim": top_claim if accepted else None,
            "top_claim_candidate": top_claim,
            "independent_source_count": top_info["independent_source_count"],
            "shared_source_warning": top_info["shared_source_warning"],
            "claim_metrics": claim_metrics,
            "unresolved_dissent": unresolved_dissent,
            "deliberation_summary": delib_res,
            "requires_escalation": bool(unresolved_dissent) or top_info["independent_source_count"] < self.min_independent_sources,
        }


class NeuroSymbolicVerifier:
    """Checks neural/learned proposals against symbolic hard constraints & invariants."""

    def __init__(self, invariant_registry: Optional[InvariantRegistry] = None) -> None:
        self.invariant_registry = invariant_registry or InvariantRegistry()

    def verify_proposal(
        self,
        *,
        claim_id: str,
        proposal_payload: Dict[str, Any],
        hard_constraints: List[Tuple[str, Callable[[Dict[str, Any]], bool]]],
        invariant_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        failed_constraints: List[str] = []
        for cname, pred in hard_constraints:
            try:
                if not pred(proposal_payload):
                    failed_constraints.append(cname)
            except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError, RuntimeError):
                failed_constraints.append(cname)

        inv_res = (
            self.invariant_registry.evaluate_all(invariant_context)
            if invariant_context is not None
            else {"passed": True, "failed_critical": [], "checked_count": 0}
        )
        passed = (len(failed_constraints) == 0) and bool(inv_res.get("passed", True))

        obligation = ProofObligation(
            claim=claim_id,
            assumptions=["symbolic_hard_constraints_checked", "candidate_payload_finite"],
            method="neuro_symbolic_verification",
            artifact=f"ns_check:{claim_id}",
            verification_level="E2_symbolic_checked" if passed else "E0_rejected",
            passed=passed,
        )
        return {
            "passed": passed,
            "failed_constraints": failed_constraints,
            "invariant_check": inv_res,
            "proof_obligation": obligation.to_dict(),
        }


@dataclass
class ObservedTransitionUpdate:
    update_id: str
    model_id: str
    predicted_value: float
    observed_value: float
    prediction_error: float
    observed_at: int
    is_simulation: bool
    accepted: bool
    reason: str


class ContinualWorldLearner:
    """Prediction-error world-model calibrator obeying real-observation & gated-promotion rules."""

    def __init__(
        self,
        *,
        transition_model: TransitionModel,
        step_size: float = 0.25,
    ) -> None:
        self.transition_model = transition_model
        self.step_size = max(0.01, min(0.5, float(step_size)))
        self.promotion = SafePolicyPromotion(
            policy_id=transition_model.model_id,
            incumbent_version=transition_model.model_version,
        )
        self.updates: List[ObservedTransitionUpdate] = []

    def record_prediction_error(
        self,
        *,
        update_id: str,
        predicted_value: float,
        observed_value: float,
        observed_at: int,
        is_simulation: bool = False,
    ) -> ObservedTransitionUpdate:
        if is_simulation:
            rec = ObservedTransitionUpdate(
                update_id=update_id,
                model_id=self.transition_model.model_id,
                predicted_value=predicted_value,
                observed_value=observed_value,
                prediction_error=0.0,
                observed_at=observed_at,
                is_simulation=True,
                accepted=False,
                reason="rejected_simulated_data",
            )
            self.updates.append(rec)
            return rec

        err = float(observed_value) - float(predicted_value)
        self.transition_model.calibration_error_ewma = round(
            (1.0 - self.step_size) * self.transition_model.calibration_error_ewma
            + self.step_size * abs(err),
            6,
        )
        rec = ObservedTransitionUpdate(
            update_id=update_id,
            model_id=self.transition_model.model_id,
            predicted_value=float(predicted_value),
            observed_value=float(observed_value),
            prediction_error=round(err, 6),
            observed_at=observed_at,
            is_simulation=False,
            accepted=True,
            reason="real_observation_calibrated",
        )
        self.updates.append(rec)
        return rec

    def propose_and_promote_calibration(
        self,
        *,
        candidate_version: str,
        heldout_passed: bool,
        no_subgroup_regression: bool,
        owner_approved: bool,
        activate: bool = False,
    ) -> Dict[str, Any]:
        self.promotion.register_candidate(candidate_version)
        for st in ("OFFLINE_EVALUATED", "SHADOW_EVALUATED", "STAGING_VALIDATED"):
            ok, msg = self.promotion.advance(version=candidate_version, target_state=st)
            if not ok:
                return {"promoted": False, "state": self.promotion.candidate_states.get(candidate_version), "reason": msg}
        ok_a, msg_a = self.promotion.advance(
            version=candidate_version,
            target_state="APPROVED",
            heldout_passed=heldout_passed,
            no_subgroup_regression=no_subgroup_regression,
            owner_approved=owner_approved,
        )
        if not ok_a:
            return {"promoted": False, "state": self.promotion.candidate_states.get(candidate_version), "reason": msg_a}
        if activate:
            ok_act, msg_act = self.promotion.advance(version=candidate_version, target_state="CANDIDATE_ACTIVE")
            if ok_act:
                self.transition_model.model_version = candidate_version
            return {"promoted": ok_act, "state": self.promotion.candidate_states.get(candidate_version), "reason": msg_act}
        return {"promoted": True, "state": self.promotion.candidate_states.get(candidate_version), "reason": msg_a}


class SimulationBudgetTracker:
    """Bounds rollout simulations and invalidates trajectory caches by (model_version, state_revision)."""

    def __init__(self, *, max_rollouts: int = 32, max_total_steps: int = 128) -> None:
        self.max_rollouts = max(1, max_rollouts)
        self.max_total_steps = max(1, max_total_steps)
        self.rollouts_used: int = 0
        self.steps_used: int = 0
        self._cache: Dict[Tuple[str, str, int, str], TrajectoryRollout] = {}

    def can_simulate(self, requested_steps: int = 1) -> Tuple[bool, str]:
        if self.rollouts_used >= self.max_rollouts:
            return False, "simulation_rollout_budget_exhausted"
        if (self.steps_used + requested_steps) > self.max_total_steps:
            return False, "simulation_step_budget_exhausted"
        return True, "budget_ok"

    def get_cached(
        self,
        *,
        model_id: str,
        model_version: str,
        state_revision: int,
        action_key: str,
    ) -> Optional[TrajectoryRollout]:
        return self._cache.get((model_id, model_version, state_revision, action_key))

    def record_simulation(
        self,
        *,
        model_id: str,
        model_version: str,
        state_revision: int,
        action_key: str,
        rollout: TrajectoryRollout,
    ) -> None:
        self.rollouts_used += 1
        self.steps_used += len(rollout.steps)
        self._cache[(model_id, model_version, state_revision, action_key)] = rollout


class V25TelemetryRecorder(LazyStoreHolderMixin):
    """Persists V25 world-model snapshots & evaluations inside existing V22/CLOF store & EvidenceLedger."""

    def __init__(
        self,
        *,
        store: Optional[V22OperationalStore] = None,
        ledger: Optional[EvidenceLedger] = None,
        store_provider: Optional[Callable[[], Optional[V22OperationalStore]]] = None,
        ledger_provider: Optional[Callable[[], Optional[EvidenceLedger]]] = None,
    ) -> None:
        self._store = store
        self._ledger = ledger
        self._store_provider = store_provider
        self._ledger_provider = ledger_provider

    @property
    def ledger(self) -> Optional[EvidenceLedger]:
        if self._ledger is None and self._ledger_provider is not None:
            self._ledger = self._ledger_provider()
        return self._ledger

    @ledger.setter
    def ledger(self, value: Optional[EvidenceLedger]) -> None:
        self._ledger = value

    def record_world_cycle(
        self,
        *,
        task_id: str,
        project_id: str,
        snapshot_id: str,
        model_id: str,
        model_version: str,
        ensemble_disagreement: float,
        abstained: bool,
        calibration_error: float,
        metrics: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        payload = {
            "snapshot_id": snapshot_id,
            "model_id": model_id,
            "model_version": model_version,
            "ensemble_disagreement": round(float(ensemble_disagreement), 6),
            "abstained": bool(abstained),
            "calibration_error": round(float(calibration_error), 6),
            "metrics": dict(metrics or {}),
        }
        stored_fact = False
        if self.store is not None:
            fact_id = f"v25_{task_id}_{uuid.uuid4().hex[:8]}"
            ok, _msg = self.store.insert_fact(
                fact_id=fact_id,
                project_id=project_id,
                entity=f"world_cycle:{task_id}",
                predicate="gwsif_summary",
                claim_value=json.dumps(payload, sort_keys=True, separators=(",", ":")),
                valid_from=0,
                evidence_refs=[f"snapshot:{snapshot_id}"],
                confidence=max(0.0, min(1.0, 1.0 - float(calibration_error))),
            )
            stored_fact = ok

        ledger_seq = None
        if self.ledger is not None:
            rec = self.ledger.append(
                task_id=task_id,
                event_type="V25_GWSIF_CYCLE",
                artifact_ref=f"snapshot:{snapshot_id}",
                payload=payload,
            )
            ledger_seq = rec.get("seq")

        return {
            "schema_version": SCHEMA_VERSION,
            "stored_bitemporal_fact": stored_fact,
            "ledger_seq": ledger_seq,
        }
