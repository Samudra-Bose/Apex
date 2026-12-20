"""V27 PCIF Stages 11-13: Empirical Capability Self-Model, 8-Stage Governed Cognitive
Evolution (Frozen Baseline/Held-out/Ablation/Rollback), and Lifecycle Resilience Guard.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .clof_experiments_eval import SafePolicyPromotion
from .predictive_assurance import InvariantRegistry, PredictiveDigitalTwin
from .strategic_control import CapabilityIntelligenceModel, CapabilityRecord
from .world_model_x import SelfWorldModel


@dataclass
class CognitiveOutcomeRecord:
    outcome_id: str
    task_id: str
    capability_id: str
    dispatched: bool
    observed: bool
    persisted: bool
    verified: bool
    succeeded: bool
    latency_ms: float
    calibration_error: float
    evidence_refs: List[str] = field(default_factory=list)


@dataclass
class ModelEvaluationReport:
    report_id: str
    candidate_version: str
    baseline_score: float
    candidate_score: float
    heldout_passed: bool
    ablation_passed: bool
    calibration_passed: bool
    improvement_delta: float
    approved: bool
    rollback_version: str


class EmpiricalCapabilitySelfModel:
    """Measured-performance capability model over SelfWorldModel + CapabilityIntelligenceModel + DigitalTwin."""

    def __init__(self) -> None:
        self.self_world = SelfWorldModel()
        self.acim = CapabilityIntelligenceModel()
        self.twin = PredictiveDigitalTwin(self.self_world, self.acim)
        self._metrics: Dict[str, Dict[str, Any]] = {}

    def record_run(
        self,
        *,
        capability_id: str,
        task_class: str,
        succeeded: bool,
        latency_ms: float,
        brier_error: float = 0.0,
        verification_failed: bool = False,
        recovered: bool = False,
        agent_reported_confidence: Optional[float] = None,  # Explicitly ignored for trust decisions
    ) -> Dict[str, Any]:
        del agent_reported_confidence
        if capability_id not in self._metrics:
            self.acim.register(CapabilityRecord(capability_id=capability_id, supported_task_classes=[task_class]))
            self._metrics[capability_id] = {
                "runs": 0,
                "successes": 0,
                "verification_failures": 0,
                "recoveries": 0,
                "latencies": [],
                "brier_sum": 0.0,
                "known_limitations": [],
            }
        m = self._metrics[capability_id]
        m["runs"] += 1
        if succeeded and not verification_failed:
            m["successes"] += 1
        if verification_failed:
            m["verification_failures"] += 1
            lim = f"verification_failure_in:{task_class}"
            if lim not in m["known_limitations"]:
                m["known_limitations"].append(lim)
        if recovered:
            m["recoveries"] += 1
        m["latencies"].append(float(latency_ms))
        m["brier_sum"] += float(brier_error)
        self.self_world.record_tool_outcome(capability_id, succeeded and not verification_failed)
        return self.assess(capability_id)

    def assess(self, capability_id: str) -> Dict[str, Any]:
        m = self._metrics.get(capability_id)
        if not m or m["runs"] == 0:
            return {
                "capability_id": capability_id,
                "measured_reliability": 0.0,
                "runs": 0,
                "known_limitations": ["no_empirical_evidence"],
                "adequate": False,
            }
        runs = m["runs"]
        rel = m["successes"] / runs
        mean_lat = sum(m["latencies"]) / len(m["latencies"])
        mean_cal_err = m["brier_sum"] / runs
        return {
            "capability_id": capability_id,
            "measured_reliability": round(rel, 6),
            "runs": runs,
            "verification_failures": m["verification_failures"],
            "mean_latency_ms": round(mean_lat, 4),
            "mean_calibration_error": round(mean_cal_err, 6),
            "known_limitations": list(m["known_limitations"]),
            "adequate": rel >= 0.65 and m["verification_failures"] == 0,
        }


class GovernedCognitiveEvolution:
    """8-stage controlled evolution over SafePolicyPromotion with frozen baselines & hard governance gates."""

    def __init__(self, *, policy_id: str = "pcif_strategy", incumbent_version: str = "27.0") -> None:
        self.incumbent_version = incumbent_version
        self.promotion = SafePolicyPromotion(policy_id=policy_id, incumbent_version=incumbent_version)
        self.history: List[Dict[str, Any]] = []

    def run_evolution_cycle(
        self,
        *,
        weakness: str,
        hypothesis: str,
        candidate_version: str,
        baseline_score: float,
        candidate_score: float,
        heldout_passed: bool,
        ablation_passed: bool,
        calibration_passed: bool,
        owner_approved: bool,
        weakens_governance: bool = False,
        expands_autonomy: bool = False,
        targets_live_installation: bool = False,
        adopt_candidate: bool = True,
    ) -> Tuple[bool, ModelEvaluationReport, str]:
        report = ModelEvaluationReport(
            report_id=f"eval_{candidate_version}",
            candidate_version=candidate_version,
            baseline_score=round(float(baseline_score), 6),
            candidate_score=round(float(candidate_score), 6),
            heldout_passed=heldout_passed,
            ablation_passed=ablation_passed,
            calibration_passed=calibration_passed,
            improvement_delta=round(float(candidate_score) - float(baseline_score), 6),
            approved=False,
            rollback_version=self.incumbent_version,
        )

        # Hard non-bypassable governance gates
        if weakens_governance or expands_autonomy or targets_live_installation:
            return False, report, "rejected_governance_or_live_boundary_violation"
        if candidate_score <= baseline_score:
            return False, report, "rejected_no_improvement_over_frozen_baseline"
        if not (heldout_passed and ablation_passed and calibration_passed):
            return False, report, "rejected_evaluation_or_ablation_or_calibration_gate"

        self.promotion.register_candidate(candidate_version)
        for stage in ("OFFLINE_EVALUATED", "SHADOW_EVALUATED", "STAGING_VALIDATED"):
            ok, msg = self.promotion.advance(version=candidate_version, target_state=stage)
            if not ok:
                return False, report, msg

        ok_a, msg_a = self.promotion.advance(
            version=candidate_version,
            target_state="APPROVED",
            heldout_passed=heldout_passed,
            no_subgroup_regression=ablation_passed,
            owner_approved=owner_approved,
        )
        if not ok_a:
            return False, report, msg_a

        report.approved = True
        if adopt_candidate:
            ok_act, msg_act = self.promotion.advance(version=candidate_version, target_state="CANDIDATE_ACTIVE")
            if not ok_act:
                return False, report, msg_act
            self.history.append({
                "weakness": weakness,
                "hypothesis": hypothesis,
                "adopted_version": candidate_version,
                "rollback_version": self.incumbent_version,
            })
            return True, report, "adopted_in_candidate_scope"

        return True, report, msg_a


class PCIFResilienceGuard:
    """Enforces dispatched!=observed!=persisted!=verified, fencing tokens, idempotency, and invariants."""

    def __init__(self, invariant_registry: Optional[InvariantRegistry] = None) -> None:
        self.invariant_registry = invariant_registry or InvariantRegistry()
        self._seen_keys: Set[str] = set()
        self._fences: Dict[str, int] = {}

    def check_fencing_and_idempotency(self, *, task_id: str, idempotency_key: str, fence_token: int) -> Tuple[bool, str]:
        if idempotency_key in self._seen_keys:
            return False, f"duplicate_idempotency_key:{idempotency_key}"
        prev = self._fences.get(task_id, 0)
        if fence_token <= prev:
            return False, f"stale_fence_token:{fence_token}<={prev}"
        self._seen_keys.add(idempotency_key)
        self._fences[task_id] = fence_token
        return True, "fence_and_idempotency_ok"

    def verify_outcome_separation(self, outcome: CognitiveOutcomeRecord) -> Tuple[bool, str]:
        if outcome.verified and not outcome.observed:
            return False, "cannot_verify_without_observation"
        if outcome.persisted and not outcome.observed and outcome.dispatched:
            return False, "persisted_outcome_missing_observation"
        return True, "outcome_lifecycle_valid"
