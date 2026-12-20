"""V21 Stages 5, 6 & 7 (Planes F, G, H, I): Anti-Swarm Agency, Knowledge Construction, Shadow Policy & Adversarial Review."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Set, Tuple


# --- Stage 5 (Plane F): Anti-Swarm Controls & Structured Agent Communication ---

@dataclass(frozen=True)
class StructuredAgentMessage:
    sender: str
    recipient: str
    task_id: str
    message_type: str  # assign | ack | progress | submit | review | reject | cancel
    payload: Dict[str, Any]
    evidence_refs: List[str]
    permission_scope: str
    correlation_id: str


class AntiSwarmController:
    """Enforces max delegation depth, max active assignments, duplicate detection & cancellation."""

    def __init__(self, max_depth: int = 2, max_active: int = 5) -> None:
        self.max_depth = max_depth
        self.max_active = max_active
        self.active: Dict[str, Dict[str, Any]] = {}
        self.cancelled_tasks: Set[str] = set()

    def request_delegation(
        self,
        *,
        assignment_id: str,
        parent_task_id: str,
        specialist_id: str,
        depth: int,
        purpose_key: str,
    ) -> Tuple[bool, str]:
        if parent_task_id in self.cancelled_tasks:
            return False, "parent_task_cancelled"
        if depth > self.max_depth:
            return False, f"max_delegation_depth_exceeded:{depth}>{self.max_depth}"
        if len(self.active) >= self.max_active:
            return False, f"max_active_assignments_reached:{self.max_active}"
        for existing in self.active.values():
            if existing["parent_task_id"] == parent_task_id and existing["purpose_key"] == purpose_key:
                return False, f"duplicate_task_delegation:{purpose_key}"
        self.active[assignment_id] = {
            "parent_task_id": parent_task_id,
            "specialist_id": specialist_id,
            "depth": depth,
            "purpose_key": purpose_key,
        }
        return True, "delegation_permitted"

    def cancel_task(self, parent_task_id: str) -> int:
        self.cancelled_tasks.add(parent_task_id)
        to_remove = [aid for aid, info in self.active.items() if info["parent_task_id"] == parent_task_id]
        for aid in to_remove:
            del self.active[aid]
        return len(to_remove)


# --- Stage 6 (Planes G & H): Knowledge Construction & Shadow Policy Evaluator ---

@dataclass(frozen=True)
class KnowledgeConcept:
    concept_id: str
    project_id: str
    claim: str
    supporting_evidence_refs: List[str]
    confidence: float
    contradicted: bool = False


class KnowledgeConstructor:
    """Evidence -> Claims -> Concepts -> Knowledge with provenance & cross-project isolation."""

    def __init__(self) -> None:
        self.concepts: Dict[str, KnowledgeConcept] = {}

    def construct(self, concept: KnowledgeConcept) -> Tuple[bool, str]:
        if not concept.supporting_evidence_refs:
            return False, "cannot_construct_knowledge_without_evidence"
        self.concepts[concept.concept_id] = concept
        return True, "knowledge_constructed"

    def query_project(self, project_id: str) -> List[KnowledgeConcept]:
        return [c for c in self.concepts.values() if c.project_id == project_id]


class ShadowPolicyEvaluator:
    """Offline shadow evaluation of candidate policies; never explores via unauthorized live actions."""

    def evaluate_shadow(
        self,
        *,
        policy_id: str,
        incumbent_scores: List[float],
        candidate_scores: List[float],
        regression_passed: bool,
        min_improvement: float = 0.02,
    ) -> Dict[str, Any]:
        if not incumbent_scores or len(incumbent_scores) != len(candidate_scores):
            return {"adopt": False, "reason": "invalid_or_mismatched_shadow_dataset"}
        inc_mean = sum(incumbent_scores) / len(incumbent_scores)
        cand_mean = sum(candidate_scores) / len(candidate_scores)
        delta = round(cand_mean - inc_mean, 6)
        adopt = regression_passed and (delta >= min_improvement)
        return {
            "policy_id": policy_id,
            "adopt": adopt,
            "incumbent_mean": round(inc_mean, 6),
            "candidate_mean": round(cand_mean, 6),
            "delta": delta,
            "regression_passed": regression_passed,
            "requires_owner_approval": True,
        }


# --- Stage 7 (Plane I): Adversarial Plan Review & Risk Propagation ---

class RiskPropagator:
    """Identifies single points of failure & cascading failure paths in dependency DAGs."""

    def analyze_graph(self, nodes: List[str], edges: List[Tuple[str, str]]) -> Dict[str, Any]:
        dependents: Dict[str, List[str]] = {n: [] for n in nodes}
        for u, v in edges:
            if u in dependents:
                dependents[u].append(v)

        def reachable_count(start: str) -> int:
            seen: Set[str] = set()
            stack = list(dependents.get(start, []))
            while stack:
                cur = stack.pop()
                if cur not in seen:
                    seen.add(cur)
                    stack.extend(dependents.get(cur, []))
            return len(seen)

        impact = {n: reachable_count(n) for n in nodes}
        spofs = [n for n, cnt in impact.items() if cnt >= max(1, len(nodes) // 2)]
        return {"downstream_impact": impact, "single_points_of_failure": sorted(spofs)}


class AdversarialPlanReviewer:
    """Challenges plans for fragile assumptions, SPOFs, and invariant violations before authorization."""

    def __init__(self) -> None:
        self.propagator = RiskPropagator()

    def review(
        self,
        *,
        nodes: List[str],
        edges: List[Tuple[str, str]],
        fragile_assumptions: List[str],
        has_fallback: bool,
    ) -> Dict[str, Any]:
        risk_rep = self.propagator.analyze_graph(nodes, edges)
        concerns: List[str] = []
        if risk_rep["single_points_of_failure"]:
            concerns.append(f"single_points_of_failure:{','.join(risk_rep['single_points_of_failure'])}")
        if fragile_assumptions:
            concerns.append(f"fragile_assumptions:{len(fragile_assumptions)}")
        if not has_fallback:
            concerns.append("missing_safe_degradation_fallback")
        return {
            "recommendation": "REVISE" if (not has_fallback or len(concerns) >= 2) else "ACCEPT_WITH_MITIGATIONS" if concerns else "ACCEPT",
            "concerns": concerns,
            "risk_propagation": risk_rep,
            "can_bypass_executive": False,
        }
