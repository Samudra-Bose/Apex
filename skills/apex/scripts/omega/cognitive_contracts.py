"""Stage 2 Typed Cognitive Contracts & Stage 4 ExecutionBroker Interface Contracts.

Provides validated, versioned, JSON-serializable dataclasses for:
- GoalContract
- ContextPackage
- PlanReview
- ExecutionBrokerRequest & ExecutionBrokerResult (CONTRACT_ONLY in Stage 2)
"""
from __future__ import annotations

import datetime
import sys
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import has_sensitive_os_path_or_secret  # noqa: E402

COGNITIVE_CONTRACT_VERSION = "1.0"
VALID_RISKS = frozenset({"R0", "R1", "R2", "R3"})
VALID_REVIEW_STATUSES = frozenset({"APPROVED", "APPROVED_WITH_CONDITIONS", "REVISION_REQUIRED", "REJECTED"})


class BrokerPhase(str, Enum):
    REQUESTED = "REQUESTED"
    AUTHORIZED = "AUTHORIZED"
    EXECUTED = "EXECUTED"
    VERIFIED = "VERIFIED"


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class _ContractModelMixin:
    """Shared dataclass JSON serialization & lenient field reconstruction."""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)  # type: ignore[arg-type]
        for k, v in d.items():
            if isinstance(v, Enum):
                d[k] = v.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Any:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})  # type: ignore[attr-defined]


@dataclass
class GoalContract(_ContractModelMixin):
    goal_id: str
    objective: str
    desired_outcomes: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    explicit_assumptions: List[str] = field(default_factory=list)
    risk_class: str = "R1"
    scope: str = "reversible_local"
    resource_budget: int = 800
    deadline: Optional[str] = None
    approval_requirements: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    schema_version: str = COGNITIVE_CONTRACT_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.goal_id.strip():
            return False, "missing_goal_id"
        if not self.objective.strip():
            return False, "missing_objective"
        if self.risk_class not in VALID_RISKS:
            return False, f"invalid_risk_class:{self.risk_class}"
        if self.resource_budget <= 0:
            return False, "resource_budget_must_be_positive"
        if has_sensitive_os_path_or_secret((self.objective, self.constraints, self.explicit_assumptions)):
            return False, "secret_rejected_in_goal_contract"
        c_low = {c.lower() for c in self.constraints}
        if "read_only" in c_low and "allow_writes" in c_low:
            return False, "conflicting_constraints:read_only_vs_allow_writes"
        return True, "goal_contract_valid"


@dataclass
class ContextPackage(_ContractModelMixin):
    context_id: str
    task_id: str
    project_scope: str
    source_references: List[str] = field(default_factory=list)
    relevant_memory: List[Dict[str, Any]] = field(default_factory=list)
    environment_facts: Dict[str, Any] = field(default_factory=dict)
    dependency_facts: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    known_unknowns: List[str] = field(default_factory=list)
    conflicting_evidence: List[str] = field(default_factory=list)
    provenance: str = "omega_context_assembler"
    freshness: str = field(default_factory=_utc_now)
    confidence: float = 0.8
    external_outputs_untrusted: bool = True
    schema_version: str = COGNITIVE_CONTRACT_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.context_id.strip() or not self.task_id.strip():
            return False, "missing_context_or_task_id"
        if not self.project_scope.strip():
            return False, "missing_project_scope"
        if not (0.0 <= float(self.confidence) <= 1.0):
            return False, "confidence_out_of_bounds"
        if not self.external_outputs_untrusted:
            return False, "external_outputs_must_remain_untrusted"
        return True, "context_package_valid"


@dataclass
class PlanReview(_ContractModelMixin):
    review_id: str
    task_id: str
    plan_id: str
    review_status: str
    assumptions_checked: List[str] = field(default_factory=list)
    constraint_coverage: bool = True
    dependency_validity: bool = True
    risk_assessment: str = "bounded"
    resource_assessment: str = "within_budget"
    alternative_considered: List[str] = field(default_factory=list)
    failure_scenarios: List[str] = field(default_factory=list)
    verification_adequacy: bool = True
    unresolved_concerns: List[str] = field(default_factory=list)
    recommendation: str = "proceed"
    reviewer_identity: str = "aciso-metacog-critic"
    can_authorize: bool = False  # Invariant: review never grants execution authority
    schema_version: str = COGNITIVE_CONTRACT_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.review_id.strip() or not self.task_id.strip() or not self.plan_id.strip():
            return False, "missing_review_identifiers"
        if self.review_status not in VALID_REVIEW_STATUSES:
            return False, f"invalid_review_status:{self.review_status}"
        if self.can_authorize:
            return False, "invariant_violation:plan_review_cannot_authorize"
        if self.review_status == "APPROVED" and not self.verification_adequacy:
            return False, "cannot_approve_without_verification_adequacy"
        return True, "plan_review_valid"


@dataclass
class ExecutionBrokerRequest(_ContractModelMixin):
    """Stage 2 CONTRACT_ONLY interface for future Stage 4 ExecutionBroker."""
    capability_id: str
    operation_id: str
    argv: List[str]
    scope: str
    working_dir: str
    requested_permissions: str
    risk_class: str
    timeout: int = 120
    resource_budget: int = 800
    idempotency_key: str = field(default_factory=lambda: f"idem_{uuid.uuid4().hex[:12]}")
    expected_side_effects: str = "none"
    cancellation_supported: bool = True
    verification_required: bool = True
    phase: BrokerPhase = BrokerPhase.REQUESTED
    schema_version: str = COGNITIVE_CONTRACT_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.capability_id.strip() or not self.operation_id.strip():
            return False, "missing_capability_or_operation_id"
        if not self.argv or not all(isinstance(a, str) for a in self.argv):
            return False, "structured_argv_required"
        if self.risk_class not in VALID_RISKS:
            return False, f"invalid_risk_class:{self.risk_class}"
        if self.timeout <= 0:
            return False, "timeout_must_be_positive"
        return True, "broker_request_valid"


@dataclass
class ExecutionBrokerResult(_ContractModelMixin):
    """Stage 2 CONTRACT_ONLY result contract for future Stage 4 ExecutionBroker."""
    execution_id: str
    status: str  # success | failed | blocked | cancelled
    exit_code: int
    output_ref: str = ""
    side_effect_summary: str = "none"
    error_classification: str = "none"
    audit_ref: str = ""
    verification_passed: bool = False
    phase: BrokerPhase = BrokerPhase.EXECUTED
    schema_version: str = COGNITIVE_CONTRACT_VERSION

    def validate(self) -> Tuple[bool, str]:
        if not self.execution_id.strip():
            return False, "missing_execution_id"
        if self.status not in ("success", "failed", "blocked", "cancelled"):
            return False, f"invalid_broker_status:{self.status}"
        return True, "broker_result_valid"
