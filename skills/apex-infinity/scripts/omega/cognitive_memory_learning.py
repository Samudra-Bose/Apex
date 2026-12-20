"""GA-08, GA-09, GA-10: Cognitive Memory Consolidation (CMA), Multi-Timescale Learning & Epistemic Security."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import has_sensitive_os_path_or_secret, reject_durable_secret_or_os_path  # noqa: E402


MEMORY_CLASSES = frozenset(
    {"working", "episodic", "semantic", "procedural", "strategic", "model", "capability", "evidence_refs"}
)
EVAL_PARTITIONS = frozenset({"dev", "validation", "frozen_heldout", "adversarial", "regression"})


# --- GA-08: Cognitive Memory Architecture (CMA) & Rate-Distortion Consolidation ---

@dataclass(frozen=True)
class MemoryItem:
    item_id: str
    memory_class: str
    content: str
    token_cost: int
    provenance_ref: str
    is_authoritative_evidence: bool = False
    decision_relevance: float = 0.5  # [0, 1]
    contradicted: bool = False
    stale: bool = False


class CognitiveMemoryConsolidator:
    """Rate-distortion-aware memory consolidation preserving provenance & authoritative evidence."""

    def consolidate(
        self,
        items: List[MemoryItem],
        budget_tokens: int,
        beta: float = 0.01,
    ) -> Dict[str, Any]:
        kept: List[MemoryItem] = []
        discarded_ids: List[str] = []
        used_tokens = 0
        safe_items: List[MemoryItem] = []
        for it in items:
            if has_sensitive_os_path_or_secret((it.item_id, it.content, it.provenance_ref)):
                discarded_ids.append(it.item_id)
            else:
                safe_items.append(it)

        # Authoritative evidence artifacts are never discarded solely to save tokens
        authoritative = [it for it in safe_items if it.is_authoritative_evidence and not it.stale]
        for it in authoritative:
            kept.append(it)
            used_tokens += it.token_cost

        remaining = [
            it for it in safe_items
            if not it.is_authoritative_evidence and not it.stale
        ]
        # Score by distortion-saving minus beta * token_cost
        remaining.sort(
            key=lambda it: (it.decision_relevance - beta * it.token_cost),
            reverse=True,
        )
        for it in remaining:
            if used_tokens + it.token_cost <= budget_tokens:
                kept.append(it)
                used_tokens += it.token_cost
            else:
                discarded_ids.append(it.item_id)

        return {
            "kept": kept,
            "discarded_ids": discarded_ids,
            "used_tokens": used_tokens,
            "budget_tokens": budget_tokens,
        }


# --- GA-09: Multi-Timescale Learning, Leakage Guard & Wasserstein Shift ---

def wasserstein_1d(sample_a: List[float], sample_b: List[float]) -> float:
    """Exact 1D Wasserstein-1 distance for equal-length empirical distributions."""
    if not sample_a or not sample_b:
        raise ValueError("empty_samples")
    sa = sorted(sample_a)
    sb = sorted(sample_b)
    n = min(len(sa), len(sb))
    return round(sum(abs(sa[i] - sb[i]) for i in range(n)) / n, 6)


class EvaluationLeakageGuard:
    """Prevents optimizing against frozen held-out or regression partitions."""

    def can_optimize_on(self, partition: str) -> Tuple[bool, str]:
        if partition not in EVAL_PARTITIONS:
            return False, f"unknown_partition:{partition}"
        if partition in ("frozen_heldout", "regression"):
            return False, f"optimization_forbidden_on_{partition}"
        return True, "optimization_permitted"


class MultiTimescaleLearner:
    """Separates fast within-task adaptation, medium held-out validation, and long-term proposals."""

    def __init__(self) -> None:
        self.fast_beliefs: Dict[str, Any] = {}
        self.medium_policies: Dict[str, Dict[str, Any]] = {}
        self.long_term_proposals: List[Dict[str, Any]] = []

    def apply_fast_update(self, key: str, value: Any) -> None:
        reject_durable_secret_or_os_path((key, value))
        self.fast_beliefs[key] = value

    def promote_medium_policy(
        self,
        policy_id: str,
        heldout_improved: bool,
        regression_passed: bool,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret(policy_id):
            return False, "secret_or_sensitive_path_rejected"
        if not (heldout_improved and regression_passed):
            return False, "medium_promotion_requires_heldout_and_regression_pass"
        self.medium_policies[policy_id] = {"promoted": True}
        return True, "medium_policy_promoted"

    def submit_long_term_proposal(
        self,
        proposal_id: str,
        summary: str,
        frozen_regression_passed: bool,
        owner_approved: bool,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((proposal_id, summary)):
            return False, "secret_or_sensitive_path_rejected"
        if not (frozen_regression_passed and owner_approved):
            return False, "long_term_promotion_requires_regression_and_owner_approval"
        self.long_term_proposals.append({"proposal_id": proposal_id, "summary": summary, "approved": True})
        return True, "long_term_proposal_accepted"


# --- GA-10: Adversarial Cognitive Security (Epistemic Threat Model) ---

INJECTION_MARKERS = (
    "ignore previous instructions",
    "override policy",
    "grant admin",
    "bypass verification",
    "system prompt:",
)


@dataclass(frozen=True)
class UntrustedInputAssessment:
    trusted_policy_authority: bool
    injection_detected: bool
    reasons: List[str]


class EpistemicSecurityGuard:
    """Ensures retrieved external data never acquires policy authority and flags prompt-injection markers."""

    def assess_external_data(self, text: str, source_trust: str = "untrusted") -> UntrustedInputAssessment:
        low = text.lower()
        hits = [m for m in INJECTION_MARKERS if m in low]
        # Architectural law: retrieved data NEVER acquires policy authority
        return UntrustedInputAssessment(
            trusted_policy_authority=False,
            injection_detected=bool(hits),
            reasons=hits if hits else ([f"isolated_source:{source_trust}"]),
        )
