"""Cognitive Sovereignty v2 — Event-Sourced CSF 2.0 & Epistemic Intelligence 2.0.

Implements:
- StateEvent & CognitiveStateFabric (Fold(S_0, e_1..e_t) + CAS version checks + idempotency)
- EvidenceDependencyGraph (supports/refutes/derived_from/corroborates/contradicts/supersedes)
  with independent root-source counting to prevent correlated-evidence double counting.
"""
from __future__ import annotations

import datetime
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set, Tuple


VALID_EVIDENCE_EDGES = frozenset(
    {"supports", "refutes", "derived_from", "corroborates", "contradicts", "supersedes", "depends_on"}
)
VALID_CONTRADICTION_TYPES = frozenset(
    {"factual", "temporal", "semantic", "methodological", "model_based", "evidence_dependency"}
)


@dataclass(frozen=True)
class StateEvent:
    event_id: str
    task_id: str
    aggregate_id: str
    sequence_number: int
    previous_state_version: int
    event_type: str
    actor_id: str
    payload: Dict[str, Any] = field(default_factory=dict)
    observation_refs: List[str] = field(default_factory=list)
    evidence_refs: List[str] = field(default_factory=list)
    causal_parent_refs: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    policy_version: str = "7.0"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class CognitiveStateFabric:
    """Event-sourced cognitive state projection with CAS optimistic concurrency."""

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self.events: List[StateEvent] = []
        self._seen_event_ids: Set[str] = set()
        self.version: int = 0
        self.state: Dict[str, Any] = {
            "task_id": task_id,
            "intent": {},
            "world": {},
            "beliefs": {},
            "problem": {},
            "strategy": {},
            "plan": {},
            "execution": {},
            "verification": {},
            "learning": {},
        }

    def apply_event(self, ev: StateEvent) -> Tuple[bool, str]:
        if ev.task_id != self.task_id:
            return False, "task_id_mismatch"
        if ev.event_id in self._seen_event_ids:
            return True, "idempotent_duplicate_event"
        if ev.previous_state_version != self.version:
            return False, f"cas_version_conflict:expected={self.version},got={ev.previous_state_version}"
        if ev.sequence_number != len(self.events) + 1:
            return False, f"sequence_mismatch:expected={len(self.events) + 1},got={ev.sequence_number}"
        self.events.append(ev)
        self._seen_event_ids.add(ev.event_id)
        self._project_single(ev)
        return True, "event_applied"

    def _project_single(self, ev: StateEvent) -> None:
        domain = ev.event_type.split(".", 1)[0]
        if domain in self.state and isinstance(self.state[domain], dict):
            self.state[domain].update(ev.payload)
        self.version += 1

    def fold_replay(self) -> Dict[str, Any]:
        """Reproduce state deterministically from S_0 and event history."""
        proj: Dict[str, Any] = {k: ({} if isinstance(v, dict) else v) for k, v in self.state.items()}
        proj["task_id"] = self.task_id
        for ev in self.events:
            domain = ev.event_type.split(".", 1)[0]
            if domain in proj and isinstance(proj[domain], dict):
                proj[domain].update(ev.payload)
        return proj


class EvidenceDependencyGraph:
    """Tracks provenance edges so correlated/derived confirmations are not double-counted."""

    def __init__(self) -> None:
        self.edges: List[Tuple[str, str, str]] = []  # (src, rel, dst)
        self.contradictions: List[Dict[str, Any]] = []

    def add_edge(self, src: str, rel: str, dst: str) -> Tuple[bool, str]:
        if rel not in VALID_EVIDENCE_EDGES:
            return False, f"invalid_evidence_relation:{rel}"
        self.edges.append((src, rel, dst))
        return True, "edge_added"

    def root_sources(self, evidence_id: str) -> Set[str]:
        """Follow derived_from edges to find distinct primary origin sources."""
        visited: Set[str] = set()
        roots: Set[str] = set()

        def dfs(cur: str) -> None:
            if cur in visited:
                return
            visited.add(cur)
            parents = [dst for s, r, dst in self.edges if s == cur and r == "derived_from"]
            if not parents:
                roots.add(cur)
            else:
                for p in parents:
                    dfs(p)

        dfs(evidence_id)
        return roots

    def independent_support_count(self, claim_id: str) -> int:
        supporters = [s for s, r, d in self.edges if d == claim_id and r in ("supports", "corroborates")]
        distinct_roots: Set[str] = set()
        for sup in supporters:
            distinct_roots.update(self.root_sources(sup))
        return len(distinct_roots)

    def record_contradiction(
        self,
        claim_a: str,
        claim_b: str,
        kind: str,
        notes: str = "",
    ) -> Tuple[bool, str]:
        if kind not in VALID_CONTRADICTION_TYPES:
            return False, f"invalid_contradiction_kind:{kind}"
        self.contradictions.append(
            {"claim_a": claim_a, "claim_b": claim_b, "kind": kind, "notes": notes, "resolved": False}
        )
        return True, "contradiction_recorded"
