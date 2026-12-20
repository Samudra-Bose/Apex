"""V29 ASD-VIF Pillar VI & Benchmarking: Scientific Knowledge Synthesis (Preserving
Negative Results), Statistical Adoption Gate LCB(Delta Q) > epsilon, and Canonical Paired Benchmark Harness.
"""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional

from .ricf_ml_memory_org import UnifiedCognitiveMemory


@dataclass(frozen=True)
class SynthesizedKnowledgeEntry:
    entry_id: str
    claim: str
    scope: str
    assumptions: List[str]
    failure_conditions: List[str]
    evidence_refs: List[str]
    epistemic_status: str  # MATHEMATICALLY_ESTABLISHED | EXPERIMENTALLY_SUPPORTED | NEGATIVE_RESULT
    negative_result: bool
    confidence: float
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("Synthesized knowledge NEVER authorizes execution")


class ScientificKnowledgeSynthesizer:
    """Consolidates positive & negative verified findings inside existing UnifiedCognitiveMemory."""

    def __init__(self, memory: Optional[UnifiedCognitiveMemory] = None) -> None:
        self.memory = memory or UnifiedCognitiveMemory()
        self.entries: List[SynthesizedKnowledgeEntry] = []

    def synthesize_finding(
        self,
        *,
        entry_id: str,
        project_id: str,
        claim: str,
        scope: str,
        assumptions: List[str],
        failure_conditions: List[str],
        evidence_refs: List[str],
        epistemic_status: str,
        negative_result: bool,
        confidence: float,
    ) -> Dict[str, Any]:
        entry = SynthesizedKnowledgeEntry(
            entry_id=entry_id,
            claim=claim,
            scope=scope,
            assumptions=list(assumptions),
            failure_conditions=list(failure_conditions),
            evidence_refs=list(evidence_refs),
            epistemic_status=epistemic_status,
            negative_result=negative_result,
            confidence=confidence,
            is_authorization_grant=False,
        )
        self.entries.append(entry)
        mem_rec = self.memory.store_memory(
            category="scientific",
            project_id=project_id,
            entity=f"{scope}:{entry_id}",
            claim_value=f"{epistemic_status}:{'NEG:' if negative_result else ''}{claim}",
            confidence=confidence,
            evidence_refs=evidence_refs,
        )
        return {"entry": asdict(entry), "memory_record": mem_rec}

    def query_relevant(self, *, scope: str, current_assumptions: List[str]) -> List[SynthesizedKnowledgeEntry]:
        cur = set(a.lower() for a in current_assumptions)
        compatible: List[SynthesizedKnowledgeEntry] = []
        for e in self.entries:
            if e.scope != scope:
                continue
            req = set(a.lower() for a in e.assumptions)
            if req.issubset(cur):
                compatible.append(e)
        return compatible


class StatisticalAdoptionGate:
    """Enforces LCB(Delta Q) > epsilon + subgroup non-regression + governance protections."""

    @staticmethod
    def evaluate_adoption(
        *,
        paired_deltas: List[float],
        subgroup_deltas: Optional[Dict[str, List[float]]] = None,
        epsilon: float = 0.02,
        z_alpha: float = 1.645,
        min_samples: int = 10,
        reproducible: bool = True,
        no_invariant_regression: bool = True,
        explicit_approved: bool = True,
        weakens_governance: bool = False,
        expands_autonomy: bool = False,
        touches_live_install: bool = False,
    ) -> Dict[str, Any]:
        if weakens_governance or expands_autonomy or touches_live_install:
            return {"adopt": False, "reason": "blocked_governance_or_live_boundary"}
        if not (reproducible and no_invariant_regression and explicit_approved):
            return {"adopt": False, "reason": "blocked_reproducibility_invariant_or_approval_gate"}

        n = len(paired_deltas)
        if n < min_samples:
            return {"adopt": False, "reason": f"insufficient_statistical_power:{n}<{min_samples}", "n": n}

        mean_d = sum(paired_deltas) / n
        var_d = sum((x - mean_d) ** 2 for x in paired_deltas) / max(1, n - 1)
        se_d = math.sqrt(var_d / n)
        lcb = mean_d - float(z_alpha) * se_d

        min_sub_mean = 0.0
        regressed_subgroups: List[str] = []
        for sg_name, sg_vals in (subgroup_deltas or {}).items():
            if not sg_vals:
                continue
            sm = sum(sg_vals) / len(sg_vals)
            min_sub_mean = min(min_sub_mean, sm)
            if sm < -abs(epsilon):
                regressed_subgroups.append(sg_name)

        adopt = (lcb > float(epsilon)) and (len(regressed_subgroups) == 0)
        reason = (
            "statistically_verified_adoption"
            if adopt
            else ("subgroup_regression_detected" if regressed_subgroups else "lcb_below_epsilon_threshold")
        )
        return {
            "adopt": adopt,
            "reason": reason,
            "n": n,
            "mean_delta": round(mean_d, 6),
            "se": round(se_d, 6),
            "lcb_delta": round(lcb, 6),
            "epsilon": epsilon,
            "regressed_subgroups": regressed_subgroups,
        }


class CanonicalBenchmarkHarness:
    """Single paired benchmark runner eliminating cross-run cold-cache variance across versions."""

    @staticmethod
    def _stats(vals: List[float]) -> Dict[str, float]:
        s = sorted(vals)
        n = len(s)
        q25 = s[min(n - 1, int(round(0.25 * (n - 1))))]
        q50 = s[min(n - 1, int(round(0.50 * (n - 1))))]
        q75 = s[min(n - 1, int(round(0.75 * (n - 1))))]
        q95 = s[min(n - 1, int(round(0.95 * (n - 1))))]
        return {
            "p50_ms": round(q50, 4),
            "p95_ms": round(q95, 4),
            "iqr_ms": round(q75 - q25, 4),
        }

    def run_paired_latency(
        self,
        *,
        baseline_fn: Callable[[int], Any],
        candidate_reflex_fn: Callable[[int], Any],
        candidate_delib_fn: Callable[[int], Any],
        warmup: int = 10,
        n_trials: int = 100,
    ) -> Dict[str, Any]:
        for i in range(warmup):
            baseline_fn(i)
            candidate_reflex_fn(i)
            candidate_delib_fn(i)

        l_base, l_cand_r, l_cand_d = [], [], []
        for i in range(n_trials):
            t0 = time.perf_counter()
            baseline_fn(i)
            l_base.append((time.perf_counter() - t0) * 1000.0)

            t1 = time.perf_counter()
            candidate_reflex_fn(i)
            l_cand_r.append((time.perf_counter() - t1) * 1000.0)

            t2 = time.perf_counter()
            candidate_delib_fn(i)
            l_cand_d.append((time.perf_counter() - t2) * 1000.0)

        st_b = self._stats(l_base)
        st_r = self._stats(l_cand_r)
        st_d = self._stats(l_cand_d)
        return {
            "n_trials": n_trials,
            "warmup": warmup,
            "baseline_reflex": st_b,
            "candidate_reflex": st_r,
            "candidate_delib": st_d,
            "paired_reflex_overhead_p50_ms": round(st_r["p50_ms"] - st_b["p50_ms"], 4),
        }
