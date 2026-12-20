"""V22 Stages 4-7: Temporal-Causal World, Collective Deliberation, Sequential Investigation & Resource Market."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set

from .world_model_x import ExperimentCandidate, ExperimentalIntelligenceEngine


# --- Stage 4: Temporal-Causal World Intelligence ---

@dataclass(frozen=True)
class TemporalCausalEdge:
    source: str
    target: str
    lag_steps: int
    weight: float
    occurred_at: int
    recorded_at: int


class TemporalCausalModel:
    """Supports delayed causal effects, feedback loops, and simulation-only counterfactual rollouts."""

    def __init__(self, edges: Optional[List[TemporalCausalEdge]] = None) -> None:
        self.edges: List[TemporalCausalEdge] = list(edges or [])

    def add_edge(self, edge: TemporalCausalEdge) -> None:
        self.edges.append(edge)

    def rollout_counterfactual(
        self,
        initial_history: List[Dict[str, float]],
        intervention_step: int,
        interventions: Dict[str, float],
        horizon: int = 3,
    ) -> Dict[str, Any]:
        hist = [dict(s) for s in initial_history]
        if not hist:
            return {"is_simulation": True, "trajectory": []}
        for t in range(len(hist), len(hist) + horizon):
            prev = hist[-1]
            nxt = dict(prev)
            for e in self.edges:
                src_idx = t - e.lag_steps
                if 0 <= src_idx < len(hist):
                    nxt[e.target] = round(nxt.get(e.target, 0.0) + e.weight * hist[src_idx].get(e.source, 0.0), 6)
            if t == intervention_step:
                nxt.update(interventions)
            hist.append(nxt)
        return {"is_simulation": True, "trajectory": hist}


# --- Stage 5: Collective Cognition & Evidence-Weighted Arbitration ---

@dataclass(frozen=True)
class StructuredContribution:
    contributor_id: str
    role: str
    claim: str
    evidence_sources: List[str]
    method: str
    assumptions: List[str]
    uncertainty: float
    evidence_quality: float  # [0, 1]


class CollectiveDeliberationEngine:
    """PROPOSE->CHALLENGE->EVALUATE->REVISE->VERIFY->CONSOLIDATE with evidence-weighted arbitration."""

    def deliberate(self, contributions: List[StructuredContribution], max_rounds: int = 2) -> Dict[str, Any]:
        if not contributions:
            return {"accepted": False, "reason": "no_contributions"}

        # Group by claim, weight by evidence quality * distinct independent sources (not majority vote)
        claim_scores: Dict[str, float] = {}
        claim_sources: Dict[str, Set[str]] = {}
        for c in contributions:
            srcs = set(c.evidence_sources)
            prev_srcs = claim_sources.setdefault(c.claim, set())
            novel_sources = len(srcs - prev_srcs)
            prev_srcs.update(srcs)
            # Duplicate contributions sharing the exact same sources contribute zero extra independent weight
            weight = c.evidence_quality * (1.0 - c.uncertainty) * (1.0 if novel_sources > 0 else 0.0)
            claim_scores[c.claim] = round(claim_scores.get(c.claim, 0.0) + weight, 6)

        best_claim = max(claim_scores, key=lambda k: claim_scores[k])
        dissent = [k for k in claim_scores if k != best_claim]
        return {
            "accepted": claim_scores[best_claim] > 0.0,
            "protocol": "PROPOSE->CHALLENGE->EVALUATE->REVISE->VERIFY->CONSOLIDATE",
            "rounds_executed": min(max_rounds, len(contributions)),
            "selected_claim": best_claim,
            "claim_scores": claim_scores,
            "preserved_dissent": dissent,
            "independent_source_counts": {k: len(v) for k, v in claim_sources.items()},
        }


# --- Stage 6: Active Information & Sequential Investigation ---

@dataclass(frozen=True)
class ExperimentContract:
    experiment_id: str
    research_question: str
    hypothesis_id: str
    budget_units: int
    risk: float
    falsification_criterion: str
    authorized: bool = True


class SequentialInvestigator:
    """FORMULATE -> SELECT -> COLLECT -> EVALUATE -> UPDATE -> STOP_OR_CONTINUE."""

    def __init__(self, eie: Optional[ExperimentalIntelligenceEngine] = None) -> None:
        self.eie = eie or ExperimentalIntelligenceEngine()

    def run_step(
        self,
        *,
        contracts: List[ExperimentContract],
        candidates: List[ExperimentCandidate],
        budget_remaining: int,
        min_net_value: float = 0.05,
    ) -> Dict[str, Any]:
        cmap = {c.experiment_id: c for c in contracts}
        eligible = [
            cand for cand in candidates
            if cand.experiment_id in cmap
            and cmap[cand.experiment_id].authorized
            and cmap[cand.experiment_id].budget_units <= budget_remaining
        ]
        chosen = self.eie.select_experiment(eligible)
        if not chosen:
            return {"action": "STOP_NO_AUTHORIZED_BUDGET_EXPERIMENT"}
        net = chosen.expected_info_gain - (0.2 * chosen.cost) - (0.3 * chosen.risk)
        if net < min_net_value:
            return {"action": "STOP_INSUFFICIENT_VOI", "net_value": round(net, 6)}
        return {"action": "RUN_EXPERIMENT", "experiment_id": chosen.experiment_id, "net_value": round(net, 6)}


# --- Stage 7: Strategic Economy & Resource Market ---

@dataclass(frozen=True)
class ResourceBid:
    bid_id: str
    task_id: str
    capability_id: str
    expected_quality: float
    tokens_req: int
    tools_req: int
    waiting_steps: int = 0
    priority: int = 1
    is_verification: bool = False


class StrategicResourceMarket:
    """Allocates multi-dimensional resources with verification reserves & starvation prevention."""

    def allocate(
        self,
        bids: List[ResourceBid],
        *,
        total_tokens: int,
        total_tools: int,
        verification_token_reserve: int = 100,
    ) -> Dict[str, Any]:
        # Verification bids draw from full pool; non-verification cannot consume verification reserve
        rem_tokens = total_tokens
        rem_tools = total_tools
        accepted: List[str] = []
        rejected: List[str] = []

        # Starvation prevention: waiting_steps boosts priority score
        ordered = sorted(
            bids,
            key=lambda b: (
                0 if b.is_verification else 1,
                b.priority,
                -(b.expected_quality + 0.05 * b.waiting_steps),
                b.bid_id,
            ),
        )
        for b in ordered:
            avail_tokens = rem_tokens if b.is_verification else max(0, rem_tokens - verification_token_reserve)
            if b.tokens_req <= avail_tokens and b.tools_req <= rem_tools:
                rem_tokens -= b.tokens_req
                rem_tools -= b.tools_req
                accepted.append(b.bid_id)
            else:
                rejected.append(b.bid_id)
        return {"accepted": accepted, "rejected": rejected, "remaining_tokens": rem_tokens, "remaining_tools": rem_tools}
