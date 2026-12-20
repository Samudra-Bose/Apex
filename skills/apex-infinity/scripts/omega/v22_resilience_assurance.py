"""V22 Stages 8-12: Safe Policy/OPE, Saga/CircuitBreaker Exec, Bitemporal Memory, Shields & Arch Experiments."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


# --- Stage 8: Safe Policy Learning & Off-Policy Evaluation ---

@dataclass(frozen=True)
class LoggedPolicySample:
    action_taken: str
    candidate_action: str
    propensity: float
    reward: float


class OffPolicyEvaluator:
    """Inverse Propensity Scoring (IPS) with support & effective sample size checks."""

    def evaluate_ips(self, samples: List[LoggedPolicySample], min_ess: float = 2.0) -> Dict[str, Any]:
        if not samples:
            return {"valid": False, "reason": "empty_logged_samples"}
        weights: List[float] = []
        weighted_rewards: List[float] = []
        for s in samples:
            if s.propensity <= 0.0 or s.propensity > 1.0:
                return {"valid": False, "reason": "invalid_propensity_support"}
            w = (1.0 / s.propensity) if s.action_taken == s.candidate_action else 0.0
            weights.append(w)
            weighted_rewards.append(w * s.reward)
        sum_w = sum(weights)
        sum_w2 = sum(w * w for w in weights)
        ess = (sum_w * sum_w / sum_w2) if sum_w2 > 0.0 else 0.0
        if ess < min_ess:
            return {"valid": False, "reason": f"insufficient_effective_sample_size:{round(ess, 3)}<{min_ess}", "ess": round(ess, 3)}
        ips_est = sum(weighted_rewards) / len(samples)
        return {"valid": True, "ips_value": round(ips_est, 6), "ess": round(ess, 3)}


class SafePolicyLifecycle:
    """OBSERVE->LEARN->PROPOSE->SHADOW_EVALUATE->COMPARE->APPROVE->ADOPT with anti-forgetting."""

    def can_adopt(
        self,
        *,
        stratified_deltas: Dict[str, float],
        regression_passed: bool,
        owner_approved: bool,
    ) -> Tuple[bool, str]:
        if not regression_passed:
            return False, "regression_suite_failed"
        if not owner_approved:
            return False, "owner_approval_required"
        if any(d < -0.02 for d in stratified_deltas.values()):
            return False, "catastrophic_forgetting_detected_in_stratum"
        return True, "policy_adoption_permitted"


# --- Stage 9: Reliable Execution Fabric (Circuit Breaker & Saga) ---

class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3) -> None:
        self.failure_threshold = failure_threshold
        self.consecutive_failures = 0
        self.open = False

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.open = False

    def record_failure(self) -> None:
        self.consecutive_failures += 1
        if self.consecutive_failures >= self.failure_threshold:
            self.open = True


@dataclass(frozen=True)
class SagaStep:
    step_id: str
    idempotency_key: str
    reversible: bool
    compensation_authorized: bool = False
    completed: bool = False


class ReliableExecutionCoordinator:
    """Idempotency, circuit breaker, and authorized-only Saga compensation."""

    def __init__(self) -> None:
        self.completed_keys: Dict[str, Any] = {}
        self.breakers: Dict[str, CircuitBreaker] = {}

    def check_or_record_idempotent(self, key: str, result: Any) -> Tuple[bool, Any]:
        if key in self.completed_keys:
            return True, self.completed_keys[key]
        self.completed_keys[key] = result
        return False, result

    def plan_compensation(self, steps: List[SagaStep]) -> Dict[str, Any]:
        to_compensate: List[str] = []
        blocked_manual: List[str] = []
        for s in reversed(steps):
            if not s.completed:
                continue
            if s.reversible and s.compensation_authorized:
                to_compensate.append(s.step_id)
            else:
                blocked_manual.append(s.step_id)
        return {"auto_compensate": to_compensate, "requires_manual_or_auth": blocked_manual}


# --- Stage 10: Bitemporal Memory Intelligence ---

@dataclass(frozen=True)
class BitemporalFact:
    fact_id: str
    project_id: str
    proposition: str
    valid_from: int
    valid_to: int
    tx_recorded: int
    evidence_refs: List[str]
    superseded_by: Optional[str] = None


class BitemporalMemoryStore:
    """Tracks valid time vs transaction time for historical reconstruction & project isolation."""

    def __init__(self) -> None:
        self.facts: List[BitemporalFact] = []

    def record(self, fact: BitemporalFact) -> None:
        self.facts.append(fact)

    def query_as_of(self, *, project_id: str, valid_at: int, tx_at: int) -> List[BitemporalFact]:
        return [
            f for f in self.facts
            if f.project_id == project_id
            and f.valid_from <= valid_at <= f.valid_to
            and f.tx_recorded <= tx_at
            and f.superseded_by is None
        ]


# --- Stage 11: Assurance Levels, Runtime Action Shield & Metacognitive Adequacy ---

class AssuranceLevel(str, Enum):
    OBSERVED = "observed"
    INFERRED = "inferred"
    PREDICTED = "predicted"
    SIMULATED = "simulated"
    TESTED = "tested"
    INDEPENDENTLY_VERIFIED = "independently_verified"
    FORMALLY_VERIFIED = "formally_verified"


class RuntimeActionShield:
    """Pre-execution validation interface (never a separate authorization authority)."""

    def validate(
        self,
        *,
        actor_id: str,
        task_id: str,
        capability_id: str,
        authorized: bool,
        within_scope: bool,
        within_budget: bool,
        has_evidence: bool,
    ) -> Tuple[bool, List[str]]:
        reasons: List[str] = []
        if not actor_id or not task_id or not capability_id:
            reasons.append("missing_identity")
        if authorized is not True:
            reasons.append("not_authorized")
        if not within_scope:
            reasons.append("out_of_scope")
        if not within_budget:
            reasons.append("budget_exceeded")
        if not has_evidence:
            reasons.append("missing_evidence")
        return not bool(reasons), reasons


class MetacognitiveAdequacyGate:
    """Assesses whether cognitive decision quality is adequate before accepting a material result."""

    def assess(
        self,
        *,
        situation_complete: bool,
        assumptions_explicit: bool,
        alternatives_considered: int,
        proof_obligations_met: bool,
    ) -> Dict[str, Any]:
        gaps: List[str] = []
        if not situation_complete:
            gaps.append("incomplete_situation_model")
        if not assumptions_explicit:
            gaps.append("implicit_assumptions")
        if alternatives_considered < 1:
            gaps.append("no_alternatives_considered")
        if not proof_obligations_met:
            gaps.append("unmet_proof_obligations")
        return {"adequate": not bool(gaps), "gaps": gaps}


# --- Stage 12: Architectural Evolution Experiments ---

@dataclass(frozen=True)
class ArchitectureExperimentSpec:
    experiment_id: str
    hypothesis: str
    baseline_ref: str
    candidate_scope: str
    expected_benefit: str
    rollback_plan: str
    read_only_proposal: bool = True
    authorized: bool = False
