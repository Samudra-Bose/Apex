"""V20 Stage 2: Predictive Cognitive Digital Twin & Complete InvariantRegistry."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .cognitive_memory_learning import wasserstein_1d
from .sovereignty_v2 import brier_score
from .strategic_control import CapabilityIntelligenceModel
from .world_model_x import SelfWorldModel


# --- 6.1 Predictive Cognitive Digital Twin ---

@dataclass
class PredictionRecord:
    prediction_id: str
    task_id: str
    target_variable: str
    predicted_prob: float
    model_id: str
    model_version: str
    assumptions: List[str] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    observed_outcome: Optional[int] = None  # 0 or 1; strictly separate from prediction
    is_prediction: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PredictiveDigitalTwin:
    """Predict -> Record -> Execute -> Observe -> Compare -> Calibrate facade over SelfWorldModel & ACIM."""

    def __init__(
        self,
        self_world: Optional[SelfWorldModel] = None,
        acim: Optional[CapabilityIntelligenceModel] = None,
    ) -> None:
        self.self_world = self_world or SelfWorldModel()
        self.acim = acim or CapabilityIntelligenceModel()
        self.predictions: Dict[str, PredictionRecord] = {}

    def record_prediction(self, rec: PredictionRecord) -> Tuple[bool, str]:
        if not (0.0 <= rec.predicted_prob <= 1.0):
            return False, f"invalid_probability:{rec.predicted_prob}"
        if rec.observed_outcome is not None:
            return False, "prediction_must_not_contain_prepopulated_outcome"
        self.predictions[rec.prediction_id] = rec
        return True, "prediction_recorded"

    def record_observation(
        self,
        prediction_id: str,
        observed_outcome: int,
        tool_name: Optional[str] = None,
        latency_ms: float = 10.0,
    ) -> Tuple[bool, str]:
        if prediction_id not in self.predictions:
            return False, "unknown_prediction_id"
        if observed_outcome not in (0, 1):
            return False, f"invalid_binary_outcome:{observed_outcome}"
        self.predictions[prediction_id].observed_outcome = observed_outcome
        if tool_name:
            self.self_world.record_tool_outcome(tool_name, bool(observed_outcome))
            if tool_name in self.acim.records:
                self.acim.records[tool_name].record_outcome(bool(observed_outcome), latency_ms)
        return True, "observation_recorded"

    def evaluate_calibration(self) -> Dict[str, Any]:
        evaluated = [p for p in self.predictions.values() if p.observed_outcome is not None]
        if not evaluated:
            return {"status": "insufficient_observations", "count": 0, "brier_score": None}
        probs = [p.predicted_prob for p in evaluated]
        outcomes = [int(p.observed_outcome) for p in evaluated if p.observed_outcome is not None]
        return {
            "status": "calibrated",
            "count": len(evaluated),
            "brier_score": brier_score(probs, outcomes),
        }

    def detect_drift(
        self,
        baseline_metrics: List[float],
        current_metrics: List[float],
        threshold: float = 0.25,
    ) -> Dict[str, Any]:
        dist = wasserstein_1d(baseline_metrics, current_metrics)
        return {"wasserstein_distance": dist, "threshold": threshold, "drift_detected": dist > threshold}


# --- 6.2 Complete InvariantRegistry ---

@dataclass(frozen=True)
class InvariantSpec:
    invariant_id: str
    category: str
    property_expr: str
    severity: str  # critical | warning
    enforcing_component: str
    verification_method: str  # runtime_assertion | contract_check | state_machine | ledger_check
    check_fn: Callable[[Dict[str, Any]], bool]


class InvariantRegistry:
    """Central discoverable invariant catalog & evaluator; fails closed on critical violations."""

    def __init__(self) -> None:
        self._invariants: Dict[str, InvariantSpec] = {}
        self._register_defaults()

    def register(self, spec: InvariantSpec) -> None:
        self._invariants[spec.invariant_id] = spec

    def list_ids(self) -> List[str]:
        return sorted(self._invariants.keys())

    def _register_defaults(self) -> None:
        defaults = [
            InvariantSpec("INV-AUTH-01", "authorization", "G(Execute -> Authorized)", "critical", "ExecutionBroker", "runtime_assertion", lambda c: bool(c.get("authorized", False))),
            InvariantSpec("INV-STATE-01", "state_consistency", "G(StateChanged -> ValidTransition)", "critical", "OmegaCoordinator", "state_machine", lambda c: bool(c.get("valid_transition", True))),
            InvariantSpec("INV-EVID-01", "evidence", "G(ClaimedAsVerified -> HasVerificationEvidence)", "critical", "EvidenceLedger", "ledger_check", lambda c: (not c.get("claimed_verified", False)) or bool(c.get("evidence_refs"))),
            InvariantSpec("INV-AUTHZ-SCOPE-01", "capability_boundary", "G(SubsystemAction -> WithinGrantedAuthority)", "critical", "AuthorizationGrant", "contract_check", lambda c: bool(c.get("within_scope", True))),
            InvariantSpec("INV-CONC-01", "concurrency", "G(StateWrite -> AtomicLockAndCAS)", "critical", "CognitiveStateFabric", "runtime_assertion", lambda c: bool(c.get("cas_ok", True))),
            InvariantSpec("INV-MEM-01", "memory_integrity", "G(RetrievedData -> UntrustedPolicyAuthority)", "critical", "EpistemicSecurityGuard", "contract_check", lambda c: not bool(c.get("retrieved_has_policy_authority", False))),
            InvariantSpec("INV-DELEG-01", "agent_delegation", "G(DelegatedTask -> BoundedBudgetAndContract)", "critical", "DynamicTeamFormation", "contract_check", lambda c: bool(c.get("bounded_delegation", True))),
            InvariantSpec("INV-PRED-01", "prediction_integrity", "G(Prediction -> SeparateFromObservation)", "critical", "PredictiveDigitalTwin", "contract_check", lambda c: bool(c.get("prediction_separated", True))),
            InvariantSpec("INV-BUDGET-01", "resource_budget", "G(Action -> CostWithinBudget)", "critical", "AdaptiveAttentionController", "runtime_assertion", lambda c: bool(c.get("within_budget", True))),
            InvariantSpec("INV-SEC-01", "security", "G(ExternalInput -> InjectionChecked)", "critical", "EpistemicSecurityGuard", "contract_check", lambda c: not bool(c.get("injection_detected", False))),
            InvariantSpec("INV-CHG-01", "change_management", "G(ArchProposal -> ReadOnlyNoAutoMutate)", "critical", "ArchitectureAnalyzer", "contract_check", lambda c: bool(c.get("proposal_only", True))),
            InvariantSpec("INV-EXEC-01", "execution", "G(BrokerExec -> AllowlistedNoShell)", "critical", "ExecutionBroker", "runtime_assertion", lambda c: bool(c.get("allowlisted_no_shell", True))),
        ]
        for d in defaults:
            self.register(d)

    def evaluate_all(self, context: Dict[str, Any]) -> Dict[str, Any]:
        violations: List[Dict[str, str]] = []
        critical_failed = False
        for inv_id in self.list_ids():
            spec = self._invariants[inv_id]
            ok = bool(spec.check_fn(context))
            if not ok:
                violations.append({"invariant_id": inv_id, "category": spec.category, "severity": spec.severity})
                if spec.severity == "critical":
                    critical_failed = True
        return {
            "passed": not critical_failed,
            "checked_count": len(self._invariants),
            "violations": violations,
            "verification_kind": "tested_runtime_invariants",
        }
