"""V11 Phase 2: Bounded Task-Scoped Cognitive Situation Graph."""

from __future__ import annotations

import math
from collections import deque
from typing import Any, Dict, List, Set

from ._common import opt_str as _opt_str, req_str as _req_str

MAX_PROJECTION_NODES = 256
SITUATION_NODE_TYPES = (
    "objective", "subgoal", "requirement", "entity", "relationship",
    "fact", "belief", "hypothesis", "evidence", "uncertainty",
    "assumption", "causal_mechanism", "constraint", "resource",
    "action", "dependency", "strategy", "capability", "prediction",
    "outcome", "verification", "learning",
)
SITUATION_EDGE_TYPES = (
    "decomposes_into", "depends_on", "supports", "contradicts",
    "caused_by", "constrained_by", "uses_resource", "executes",
    "predicts", "observed_outcome", "verified_by", "learned_from",
    "modifies", "requires_capability",
)
VALID_VALIDITY = ("valid", "contested", "stale", "refuted", "hypothesized", "unknown")


def evaluate_situation_graph(
    spec: Dict[str, Any],
    operation: str = "project",
    target_id: str = "",
) -> Dict[str, Any]:
    """Validate and query a bounded task-relevant Cognitive Situation Graph projection."""
    if not isinstance(spec, dict):
        raise ValueError("situation graph spec must be a JSON object")
    task_id = _opt_str(spec, "task_id", "task-default")
    nodes_raw = spec.get("nodes", [])
    edges_raw = spec.get("edges", [])
    if not isinstance(nodes_raw, list) or not isinstance(edges_raw, list):
        raise ValueError("nodes and edges must be JSON lists")
    if len(nodes_raw) > MAX_PROJECTION_NODES:
        raise ValueError(f"projection_exceeds_compact_cap:{len(nodes_raw)}>{MAX_PROJECTION_NODES}")

    by_id: Dict[str, Dict[str, Any]] = {}
    dedup_keys: Dict[str, str] = {}
    duplicate_entities: List[str] = []

    for n in nodes_raw:
        if not isinstance(n, dict):
            raise ValueError("each node must be an object")
        nid = _req_str(n, "id")
        ntype = _req_str(n, "type")
        label = _req_str(n, "label")
        prov = _opt_str(n, "provenance", "observed")
        val = _opt_str(n, "validity", "unknown").lower()
        if ntype not in SITUATION_NODE_TYPES:
            raise ValueError(f"invalid node type {ntype!r}")
        if val not in VALID_VALIDITY:
            raise ValueError(f"invalid validity status {val!r}")
        conf = n.get("confidence")
        if conf is not None:
            if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(float(conf)) or not (0.0 <= float(conf) <= 1.0):
                raise ValueError(f"node {nid!r} confidence must be finite in [0, 1]")
        if nid in by_id:
            raise ValueError(f"duplicate_node_id:{nid}")
        dkey = f"{ntype}:{' '.join(label.lower().split())}"
        if dkey in dedup_keys:
            duplicate_entities.append(f"{nid}=={dedup_keys[dkey]}")
        else:
            dedup_keys[dkey] = nid
        by_id[nid] = {
            "id": nid,
            "type": ntype,
            "label": label,
            "provenance": prov,
            "validity": val,
            "timestamp": _opt_str(n, "timestamp", ""),
            "confidence": float(conf) if conf is not None else None,
            "applicability": _opt_str(n, "applicability", ""),
        }

    fwd: Dict[str, List[Dict[str, str]]] = {nid: [] for nid in by_id}
    rev: Dict[str, List[Dict[str, str]]] = {nid: [] for nid in by_id}
    contradictions: List[Dict[str, str]] = []

    for e in edges_raw:
        if not isinstance(e, dict):
            raise ValueError("each edge must be an object")
        src = _req_str(e, "from")
        dst = _req_str(e, "to")
        rel = _req_str(e, "relation")
        if src not in by_id or dst not in by_id:
            raise ValueError(f"dangling_edge:{src}->{dst}")
        if rel not in SITUATION_EDGE_TYPES:
            raise ValueError(f"invalid edge relation {rel!r}")
        rec = {"from": src, "to": dst, "relation": rel}
        fwd[src].append(rec)
        rev[dst].append(rec)
        if rel == "contradicts":
            contradictions.append(rec)

    # Propagate contradictions and stale/refuted states across dependent nodes
    at_risk: Set[str] = set()
    contested_seeds: Set[str] = {
        nid for nid, node in by_id.items() if node["validity"] in ("contested", "refuted", "stale")
    }
    for c in contradictions:
        contested_seeds.add(c["to"])
    q = deque(sorted(contested_seeds))
    while q:
        cur = q.popleft()
        if cur in at_risk:
            continue
        at_risk.add(cur)
        for e in fwd.get(cur, []):
            if e["relation"] in ("supports", "decomposes_into", "caused_by", "predicts"):
                q.append(e["to"])
        for e in rev.get(cur, []):
            if e["relation"] in ("depends_on", "uses_resource", "requires_capability", "constrained_by", "caused_by"):
                q.append(e["from"])

    impact_reachable: List[str] = []
    evidence_trace: List[str] = []
    alt_paths: List[List[str]] = []

    if target_id.strip():
        tid = target_id.strip()
        if tid not in by_id:
            raise ValueError(f"unknown target_id: {tid!r}")
        # Forward/dependent impact BFS
        seen_imp: Set[str] = {tid}
        iq = deque([tid])
        while iq:
            cur = iq.popleft()
            for e in fwd.get(cur, []):
                if e["to"] not in seen_imp:
                    seen_imp.add(e["to"])
                    impact_reachable.append(e["to"])
                    iq.append(e["to"])
            for e in rev.get(cur, []):
                if e["relation"] in ("depends_on", "requires_capability", "constrained_by", "caused_by") and e["from"] not in seen_imp:
                    seen_imp.add(e["from"])
                    impact_reachable.append(e["from"])
                    iq.append(e["from"])
        # Backward evidence trace
        seen_ev: Set[str] = {tid}
        eq = deque([tid])
        while eq:
            cur = eq.popleft()
            for e in rev.get(cur, []):
                if e["from"] not in seen_ev:
                    seen_ev.add(e["from"])
                    if by_id[e["from"]]["type"] in ("evidence", "fact", "verification", "assumption", "hypothesis", "belief", "causal_mechanism"):
                        evidence_trace.append(e["from"])
                    eq.append(e["from"])
        # Alternative strategy/action paths excluding blocked/contested nodes
        for nid, node in by_id.items():
            if node["type"] in ("strategy", "action") and nid != tid and nid not in at_risk:
                alt_paths.append([nid])

    ok = len(duplicate_entities) == 0
    return {
        "valid": ok,
        "task_id": task_id,
        "operation": operation,
        "node_count": len(by_id),
        "edge_count": len(edges_raw),
        "duplicate_entities": duplicate_entities,
        "contradiction_count": len(contradictions),
        "propagated_at_risk_nodes": sorted(at_risk),
        "target_id": target_id.strip() or None,
        "impact_nodes": impact_reachable,
        "evidence_trace": evidence_trace,
        "alternative_nodes": alt_paths,
        "task_scoped_ephemeral": True,
    }
