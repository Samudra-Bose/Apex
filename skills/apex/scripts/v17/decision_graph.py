"""V17 Domain 3: Decision & Evidence Assurance Graph with Targeted Impact Propagation."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Set, Tuple

from apex_common import any_secret_text, opt_str, req_str, strict_bool
from .formal_spec import ASSURANCE_LEVELS

ASSURANCE_GRAPH_NODES = (
    "OBJECTIVE",
    "REQUIREMENT",
    "ASSUMPTION",
    "CLAIM",
    "EVIDENCE",
    "DECISION",
    "ALTERNATIVE",
    "RISK",
    "AUTHORIZATION",
    "ACTION",
    "INVARIANT",
    "VERIFICATION",
    "OUTCOME",
    "LEARNING",
)

ASSURANCE_GRAPH_EDGES = (
    "SUPPORTS",
    "CONTRADICTS",
    "DERIVED_FROM",
    "DEPENDS_ON",
    "AUTHORIZES",
    "IMPLEMENTS",
    "REQUIRES",
    "VALIDATES",
    "INVALIDATES",
    "VIOLATES",
    "RECOVERED_BY",
)


def evaluate_assurance_graph(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate typed Assurance Graph, block untrusted claims as authority/evidence & propagate invalidations."""
    if not isinstance(spec, dict):
        raise ValueError("assurance-graph spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in assurance-graph input")

    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("nodes and edges must be lists")
    if len(nodes) > 256:
        raise ValueError("assurance graph exceeds task-scoped projection limit (256)")

    node_map: Dict[str, Dict[str, Any]] = {}
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict):
            raise ValueError(f"nodes[{idx}] must be an object")
        nid = req_str(n, "id")
        ntype = req_str(n, "type").upper()
        if ntype not in ASSURANCE_GRAPH_NODES:
            raise ValueError(f"invalid assurance graph node type {ntype!r}")
        if nid in node_map:
            raise ValueError(f"duplicate node id {nid!r}")
        node_map[nid] = {"id": nid, "type": ntype, "untrusted": strict_bool(n, "untrusted", False)}

    adj_fwd: Dict[str, List[str]] = {nid: [] for nid in node_map}
    norm_edges: List[Tuple[str, str, str]] = []
    contradictions: List[str] = []
    for idx, e in enumerate(edges):
        if not isinstance(e, dict):
            raise ValueError(f"edges[{idx}] must be an object")
        src = req_str(e, "source")
        dst = req_str(e, "target")
        rel = req_str(e, "relation").upper()
        if src not in node_map or dst not in node_map:
            raise ValueError(f"edge references unknown node {src!r}->{dst!r}")
        if rel not in ASSURANCE_GRAPH_EDGES:
            raise ValueError(f"invalid assurance relation {rel!r}")
        # Retrieved claims / empirical inputs / unverified assumptions can never AUTHORIZE execution
        if rel == "AUTHORIZES" and (node_map[src]["type"] != "AUTHORIZATION" or node_map[src]["untrusted"]):
            raise ValueError(f"non-authorization or untrusted node {src!r} ({node_map[src]['type']}) cannot AUTHORIZE action/decision")
        if rel == "CONTRADICTS":
            contradictions.append(f"{src}->{dst}")
        norm_edges.append((src, rel, dst))
        adj_fwd[src].append(dst)

    if strict_bool(spec, "rationale_only_no_evidence", False):
        raise ValueError("eloquent LLM rationale cannot substitute for verifiable evidence")

    invalidated = spec.get("invalidated_nodes", [])
    if not isinstance(invalidated, list):
        raise ValueError("invalidated_nodes must be a list")
    affected: Set[str] = {str(x).strip() for x in invalidated if str(x).strip() in node_map}
    queue = list(affected)
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for src, rel, dst in norm_edges:
            if rel in ("INVALIDATES", "VIOLATES", "SUPPORTS", "VALIDATES", "AUTHORIZES") and src == cur and dst not in affected:
                affected.add(dst)
                queue.append(dst)
            if rel in ("DEPENDS_ON", "DERIVED_FROM", "REQUIRES", "IMPLEMENTS") and dst == cur and src not in affected:
                affected.add(src)
                queue.append(src)

    affected_claims = sorted(nid for nid in affected if node_map[nid]["type"] == "CLAIM")
    affected_decisions = sorted(nid for nid in affected if node_map[nid]["type"] == "DECISION")
    all_decisions = [nid for nid, info in node_map.items() if info["type"] == "DECISION"]

    alevel = opt_str(spec, "assurance_classification", "INVARIANT_CHECKED").upper()
    if alevel not in ASSURANCE_LEVELS:
        raise ValueError(f"invalid assurance_classification {alevel!r}")

    gid = opt_str(spec, "graph_id") or f"ag_{hashlib.sha256(str(sorted(node_map.keys())).encode('utf-8')).hexdigest()[:10]}"
    return {
        "valid": True,
        "graph_id": gid,
        "nodes": len(nodes),
        "edges": len(edges),
        "contradictory_evidence": contradictions,
        "affected_claims": affected_claims,
        "affected_decisions": affected_decisions,
        "replan_scope_minimal": len(affected_decisions) < len(all_decisions) if invalidated and all_decisions else True,
        "llm_rationale_not_evidence": True,
        "untrusted_claim_blocked": True,
        "assurance_classification": alevel,
        "schema_version": "7.0",
    }
