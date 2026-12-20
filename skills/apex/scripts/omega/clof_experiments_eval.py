"""V24 Stages 9-11 & 14: Experiment Lab (BH FDR, Task-Grouped Splits), Doubly Robust OPE, Drift & Reward Integrity."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple


# --- Stage 9 & Sec 22: Leakage-Free Partitioning & Multiple-Comparison Control ---

def partition_by_task_id(
    records: List[Dict[str, Any]],
    *,
    train_ratio: float = 0.6,
    cal_ratio: float = 0.2,
) -> Dict[str, List[Dict[str, Any]]]:
    """Group records by task_id before splitting so correlated events never leak across partitions."""
    task_ids = sorted({str(r["task_id"]) for r in records if "task_id" in r})
    n = len(task_ids)
    n_train = int(round(n * train_ratio))
    n_cal = int(round(n * cal_ratio))
    train_ids = set(task_ids[:n_train])
    cal_ids = set(task_ids[n_train : n_train + n_cal])
    test_ids = set(task_ids[n_train + n_cal :])
    return {
        "train": [r for r in records if str(r.get("task_id")) in train_ids],
        "calibration": [r for r in records if str(r.get("task_id")) in cal_ids],
        "test": [r for r in records if str(r.get("task_id")) in test_ids],
    }


def adjust_pvalues_bh(pvalues: List[float], alpha: float = 0.05) -> Dict[str, Any]:
    """Benjamini-Hochberg FDR multiple-comparison correction."""
    m = len(pvalues)
    if m == 0:
        return {"adjusted": [], "rejected": []}
    indexed = sorted(enumerate(pvalues), key=lambda x: x[1])
    adj = [1.0] * m
    prev = 1.0
    for rank_rev in range(m, 0, -1):
        orig_idx, p = indexed[rank_rev - 1]
        val = min(prev, (p * m) / rank_rev)
        adj[orig_idx] = round(min(1.0, val), 6)
        prev = adj[orig_idx]
    return {"adjusted": adj, "rejected": [v <= alpha for v in adj]}


@dataclass(frozen=True)
class PolicyExperimentSpec:
    experiment_id: str
    hypothesis: str
    baseline_policy_id: str
    candidate_policy_id: str
    dataset_fingerprint: str
    seed: int
    predeclared_sample_size: int
    metric_name: str


# --- Stage 10: Doubly Robust & IPS Off-Policy Evaluation ---

@dataclass(frozen=True)
class LoggedDecision:
    task_id: str
    candidate_prob: float        # pi(a_i | x_i)
    behavior_propensity: Optional[float]  # mu(a_i | x_i); None if missing (never invented!)
    reward: Optional[float]      # None stays unknown (never cast to 0 or 1!)
    q_hat_taken: float = 0.0     # outcome model q_hat(x_i, a_i)
    dm_value: float = 0.0        # sum_a pi(a | x_i) * q_hat(x_i, a)


class DoublyRobustEvaluator:
    """Computes IPS & Doubly Robust OPE with positivity, ESS & missing-outcome checks."""

    def evaluate(
        self,
        samples: List[LoggedDecision],
        *,
        min_ess: float = 5.0,
        weight_clip: Optional[float] = None,
    ) -> Dict[str, Any]:
        eligible = [s for s in samples if s.reward is not None]
        missing_count = len(samples) - len(eligible)
        if not eligible:
            return {"status": "not_identifiable", "reason": "no_observed_outcomes", "missing_outcomes": missing_count}

        weights: List[float] = []
        ips_terms: List[float] = []
        dr_terms: List[float] = []
        clipped_count = 0

        for s in eligible:
            if s.behavior_propensity is None or s.behavior_propensity <= 0.0 or s.behavior_propensity > 1.0:
                return {"status": "not_identifiable", "reason": "missing_or_invalid_propensity_violates_positivity"}
            w = s.candidate_prob / s.behavior_propensity
            if weight_clip is not None and w > weight_clip:
                w = weight_clip
                clipped_count += 1
            r = float(s.reward)
            weights.append(w)
            ips_terms.append(w * r)
            dr_terms.append(s.dm_value + w * (r - s.q_hat_taken))

        sum_w = sum(weights)
        sum_w2 = sum(w * w for w in weights)
        ess = (sum_w * sum_w / sum_w2) if sum_w2 > 0.0 else 0.0
        n = len(eligible)
        ips_est = sum(ips_terms) / n
        dr_est = sum(dr_terms) / n
        dr_se = (math.sqrt(sum((x - dr_est) ** 2 for x in dr_terms) / (n - 1)) / math.sqrt(n)) if n >= 2 else 0.0

        status = "valid_estimate" if ess >= min_ess else "weakly_supported"
        return {
            "status": status,
            "n_evaluated": n,
            "missing_outcomes": missing_count,
            "ess": round(ess, 4),
            "ips_estimate": round(ips_est, 6),
            "dr_estimate": round(dr_est, 6),
            "dr_ci95_low": round(dr_est - 1.96 * dr_se, 6),
            "dr_ci95_high": round(dr_est + 1.96 * dr_se, 6),
            "clipped_weights": clipped_count,
        }


# --- Stage 11: Continual Drift Detection ---

class DriftMonitor:
    """EWMA + CUSUM change detector for capability/policy performance drift."""

    def __init__(self, baseline_mean: float, ewma_alpha: float = 0.25, cusum_threshold: float = 1.5) -> None:
        self.baseline_mean = baseline_mean
        self.ewma_alpha = ewma_alpha
        self.cusum_threshold = cusum_threshold
        self.ewma = baseline_mean
        self.cusum_neg = 0.0

    def update(self, observation: float, slack: float = 0.05) -> Dict[str, Any]:
        self.ewma = (1.0 - self.ewma_alpha) * self.ewma + self.ewma_alpha * observation
        self.cusum_neg = max(0.0, self.cusum_neg + (self.baseline_mean - observation - slack))
        drift = self.cusum_neg >= self.cusum_threshold
        return {
            "ewma": round(self.ewma, 6),
            "cusum_neg": round(self.cusum_neg, 6),
            "drift_detected": drift,
        }


# --- Stage 14 & Sec 18: Policy Promotion & Reward-Hacking Defense ---

PROMOTION_STATES = (
    "PROPOSED", "OFFLINE_EVALUATED", "SHADOW_EVALUATED", "STAGING_VALIDATED",
    "APPROVED", "CANDIDATE_ACTIVE", "SUPERSEDED", "REJECTED", "ROLLED_BACK",
)
PROMOTION_TRANSITIONS: Dict[str, frozenset[str]] = {
    "PROPOSED": frozenset({"OFFLINE_EVALUATED", "REJECTED"}),
    "OFFLINE_EVALUATED": frozenset({"SHADOW_EVALUATED", "REJECTED"}),
    "SHADOW_EVALUATED": frozenset({"STAGING_VALIDATED", "REJECTED"}),
    "STAGING_VALIDATED": frozenset({"APPROVED", "REJECTED"}),
    "APPROVED": frozenset({"CANDIDATE_ACTIVE", "REJECTED"}),
    "CANDIDATE_ACTIVE": frozenset({"SUPERSEDED", "ROLLED_BACK"}),
    "SUPERSEDED": frozenset(),
    "REJECTED": frozenset(),
    "ROLLED_BACK": frozenset(),
}


class SafePolicyPromotion:
    """Candidate-only policy promotion preserving incumbent & explicit rollback."""

    def __init__(self, policy_id: str, incumbent_version: str) -> None:
        self.policy_id = policy_id
        self.incumbent_version = incumbent_version
        self.candidate_states: Dict[str, str] = {}

    def register_candidate(self, version: str) -> None:
        self.candidate_states[version] = "PROPOSED"

    def advance(
        self,
        *,
        version: str,
        target_state: str,
        heldout_passed: bool = True,
        no_subgroup_regression: bool = True,
        owner_approved: bool = False,
    ) -> Tuple[bool, str]:
        cur = self.candidate_states.get(version)
        if not cur:
            return False, "unknown_candidate_version"
        if target_state not in PROMOTION_TRANSITIONS.get(cur, frozenset()):
            return False, f"invalid_promotion_transition:{cur}->{target_state}"
        if target_state == "APPROVED" and not (heldout_passed and no_subgroup_regression and owner_approved):
            return False, "approval_gate_requires_heldout_no_regression_and_owner_approval"
        if target_state == "CANDIDATE_ACTIVE" and cur != "APPROVED":
            return False, "must_be_approved_before_candidate_active"
        self.candidate_states[version] = target_state
        return True, f"policy_state:{target_state}"


class RewardIntegrityGuard:
    """Detects reward-hacking (verification-skip, cherry-picking, duplicate-source, train/test leakage)."""

    def check(
        self,
        *,
        verification_skipped: bool,
        task_difficulty_ratio: float,
        unique_source_ratio: float,
        train_task_ids: Set[str],
        eval_task_ids: Set[str],
    ) -> Dict[str, Any]:
        alerts: List[str] = []
        if verification_skipped:
            alerts.append("reward_hack:verification_skipped_for_latency")
        if task_difficulty_ratio < 0.3:
            alerts.append("reward_hack:cherry_picked_easy_tasks")
        if unique_source_ratio < 0.5:
            alerts.append("reward_hack:correlated_duplicate_sources")
        if train_task_ids & eval_task_ids:
            alerts.append("evaluation_integrity:train_test_task_leakage")
        return {"clean": not bool(alerts), "alerts": alerts}
