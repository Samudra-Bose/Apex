"""V16 Part II-III: Decision Compiler & Typed Decision Graph with Impact Propagation."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Set, Tuple

from v11._common import any_secret_text, opt_str, req_str, strict_bool
from v13._guards import has_forbidden_auth_flag

DECISION_GRAPH_NODES = (
    "OBJECTIVE",
    "REQUIREMENT",
    "DECISION",
    "ALTERNATIVE",
    "EVIDENCE",
    "ASSUMPTION",
    "RISK",
    "ACTION",
    "DEPENDENCY",
    "PREDICTION",
    "OUTCOME",
    "VERIFICATION",
    "LEARNING",
)

DECISION_GRAPH_EDGES = (
    "SUPPORTS",
    "CONTRADICTS",
    "DEPENDS_ON",
    "ENABLES",
    "BLOCKS",
    "FOLLOWS",
    "IMPLEMENTS",
    "MEASURES",
    "VALIDATES",
    "INVALIDATES",
    "DERIVED_FROM",
)

REVERSIBILITY_CLASSES = (
    "easily_reversible",
    "reversible_with_cost",
    "difficult_to_reverse",
    "irreversible",
)

_SEQ_FORWARD_EDGES = {"BLOCKS", "ENABLES"}
_SEQ_REVERSE_EDGES = {"DEPENDS_ON", "FOLLOWS", "DERIVED_FROM"}
_IMPACT_REVERSE_EDGES = {"DEPENDS_ON", "DERIVED_FROM"}


def compile_decision_requirements(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Compile an objective into structured decision requirements, separating routine ops from consequential decisions."""
    if not isinstance(spec, dict):
        raise ValueError("decision-compile spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation or auto_apply flags are forbidden")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-compile input")

    objective = req_str(spec, "objective")
    comp_id = opt_str(spec, "compilation_id") or f"dcmp_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:10]}"
    routine_only = strict_bool(spec, "routine_only", False)
    risk = opt_str(spec, "risk", "R1").upper()
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk tier {risk!r}")
    reversibility = opt_str(spec, "reversibility", "easily_reversible").lower()
    if reversibility not in REVERSIBILITY_CLASSES:
        raise ValueError(f"invalid reversibility classification {reversibility!r}")

    raw_decisions = spec.get("decisions", [])
    if not isinstance(raw_decisions, list):
        raise ValueError("decisions must be a list")

    raw_constraints = spec.get("constraints", [])
    raw_knowns = spec.get("knowns", [])
    raw_unknowns = spec.get("unknowns", [])
    raw_alternatives = spec.get("alternatives", [])
    raw_evidence = spec.get("evidence_requirements", [])
    raw_verif = spec.get("verification_obligations", [])
    for lbl, val in (
        ("constraints", raw_constraints),
        ("knowns", raw_knowns),
        ("unknowns", raw_unknowns),
        ("alternatives", raw_alternatives),
        ("evidence_requirements", raw_evidence),
        ("verification_obligations", raw_verif),
    ):
        if not isinstance(val, list):
            raise ValueError(f"{lbl} must be a list")

    for idx, v in enumerate(raw_verif):
        if not isinstance(v, str) or not v.strip():
            raise ValueError(f"verification_obligations[{idx}] must be a non-empty string")

    if routine_only and (risk in ("R2", "R3") or reversibility in ("difficult_to_reverse", "irreversible") or len(raw_decisions) > 0):
        raise ValueError("routine_only fast path forbidden for R2/R3, low-reversibility, or multi-decision objectives")

    # Trivial fast-path: do not turn simple low-risk routine operations into heavy decision records
    if routine_only or (not raw_decisions and len(raw_alternatives) <= 1 and risk in ("R0", "R1") and reversibility == "easily_reversible"):
        return {
            "valid": True,
            "compilation_id": comp_id,
            "objective": objective,
            "decisions_identified": [],
            "routine_ops_separated": True,
            "trivial_skipped": True,
            "constraints": raw_constraints,
            "knowns": raw_knowns,
            "unknowns": raw_unknowns,
            "evidence_requirements": raw_evidence,
            "alternatives": raw_alternatives,
            "verification_obligations": raw_verif or ["smoke_check"],
            "pipeline_stage": "FAST_PATH_DIRECT",
            "schema_version": "7.0",
        }

    decisions_out: List[Dict[str, Any]] = []
    if raw_decisions:
        for idx, d in enumerate(raw_decisions):
            if not isinstance(d, dict):
                raise ValueError(f"decisions[{idx}] must be an object")
            did = opt_str(d, "decision_id") or f"dec_{idx + 1}"
            dtitle = req_str(d, "title") if "title" in d else opt_str(d, "decision", did)
            if not dtitle:
                raise ValueError(f"decisions[{idx}] missing title/decision")
            drev = opt_str(d, "reversibility", reversibility).lower()
            if drev not in REVERSIBILITY_CLASSES:
                raise ValueError(f"decisions[{idx}] invalid reversibility {drev!r}")
            decisions_out.append({
                "decision_id": did,
                "title": dtitle,
                "reversibility": drev,
                "required": strict_bool(d, "required", True),
            })
    else:
        decisions_out.append({
            "decision_id": "dec_1",
            "title": objective,
            "reversibility": reversibility,
            "required": True,
        })

    if not raw_verif:
        raise ValueError("verification_obligations required for non-trivial decision compilation")

    return {
        "valid": True,
        "compilation_id": comp_id,
        "objective": objective,
        "decisions_identified": decisions_out,
        "routine_ops_separated": True,
        "trivial_skipped": False,
        "constraints": raw_constraints,
        "knowns": raw_knowns,
        "unknowns": raw_unknowns,
        "evidence_requirements": raw_evidence,
        "alternatives": raw_alternatives,
        "verification_obligations": raw_verif,
        "pipeline_stage": "DECISION_FORMALIZATION",
        "schema_version": "7.0",
    }


def evaluate_decision_graph(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate typed Decision Graph, detect dependency cycles, and propagate assumption invalidations selectively."""
    if not isinstance(spec, dict):
        raise ValueError("decision-graph spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in decision-graph input")

    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("nodes and edges must be lists")
    if len(nodes) > 256:
        raise ValueError("graph exceeds task-scoped projection bound (max 256 nodes)")

    node_map: Dict[str, str] = {}
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict):
            raise ValueError(f"nodes[{idx}] must be an object")
        nid = req_str(n, "id")
        ntype = req_str(n, "type").upper()
        if ntype not in DECISION_GRAPH_NODES:
            raise ValueError(f"invalid decision graph node type {ntype!r}")
        if nid in node_map:
            raise ValueError(f"duplicate node id {nid!r}")
        node_map[nid] = ntype

    adj_seq: Dict[str, List[str]] = {nid: [] for nid in node_map}
    adj_all: Dict[str, List[str]] = {nid: [] for nid in node_map}
    norm_edges: List[Tuple[str, str, str]] = []
    blocked: Set[str] = set()
    for idx, e in enumerate(edges):
        if not isinstance(e, dict):
            raise ValueError(f"edges[{idx}] must be an object")
        src = req_str(e, "source")
        dst = req_str(e, "target")
        etype = req_str(e, "relation").upper()
        if src not in node_map or dst not in node_map:
            raise ValueError(f"edge references unknown node {src!r}->{dst!r}")
        if etype not in DECISION_GRAPH_EDGES:
            raise ValueError(f"invalid decision graph relation {etype!r}")
        norm_edges.append((src, etype, dst))
        adj_all[src].append(dst)
        if etype in _SEQ_REVERSE_EDGES:
            # src DEPENDS_ON/FOLLOWS/DERIVED_FROM dst => dst precedes src (dst -> src)
            adj_seq[dst].append(src)
        elif etype in _SEQ_FORWARD_EDGES:
            adj_seq[src].append(dst)
        if etype == "BLOCKS" and node_map[dst] == "DECISION":
            blocked.add(dst)

    # Iterative cycle detection on sequential dependency subgraph
    state: Dict[str, int] = {}
    cycle_detected = False
    for start in adj_seq:
        if state.get(start, 0) != 0:
            continue
        stack: List[tuple[str, int]] = [(start, 0)]
        state[start] = 1
        while stack:
            cur, pos = stack[-1]
            nbrs = adj_seq[cur]
            if pos < len(nbrs):
                stack[-1] = (cur, pos + 1)
                nxt = nbrs[pos]
                st = state.get(nxt, 0)
                if st == 1:
                    cycle_detected = True
                    break
                if st == 0:
                    state[nxt] = 1
                    stack.append((nxt, 0))
            else:
                state[cur] = 2
                stack.pop()
        if cycle_detected:
            break

    if cycle_detected:
        raise ValueError("mandatory sequential dependency cycle detected in decision graph")

    # Selective impact propagation using normalized edges
    rev_impact: Dict[str, List[str]] = {}
    for src, etype, dst in norm_edges:
        if etype in _IMPACT_REVERSE_EDGES:
            rev_impact.setdefault(dst, []).append(src)
    invalidated = spec.get("invalidated_assumptions", [])
    if not isinstance(invalidated, list):
        raise ValueError("invalidated_assumptions must be a list")
    affected_nodes: Set[str] = set()
    queue: List[str] = [str(x).strip() for x in invalidated if str(x).strip() in node_map]
    for q in queue:
        affected_nodes.add(q)
    head = 0
    while head < len(queue):
        cur = queue[head]
        head += 1
        for nxt in adj_all.get(cur, ()):
            if nxt not in affected_nodes:
                affected_nodes.add(nxt)
                queue.append(nxt)
        for src in rev_impact.get(cur, ()):
            if src not in affected_nodes:
                affected_nodes.add(src)
                queue.append(src)

    all_decisions = [nid for nid, nt in node_map.items() if nt == "DECISION"]
    affected_decisions = sorted(d for d in all_decisions if d in affected_nodes)
    independent_decisions = sorted(d for d in all_decisions if d not in affected_nodes and d not in blocked)
    gid = opt_str(spec, "graph_id") or f"dg_{hashlib.sha256(str(sorted(node_map.items())).encode('utf-8')).hexdigest()[:10]}"

    return {
        "valid": True,
        "graph_id": gid,
        "nodes": len(nodes),
        "edges": len(edges),
        "cycle_detected": False,
        "task_scoped_projection": True,
        "invalidated_assumptions": [str(x).strip() for x in invalidated],
        "affected_decisions": affected_decisions,
        "blocked_decisions": sorted(blocked),
        "independent_decisions": independent_decisions,
        "replan_scope_minimal": len(affected_decisions) < len(all_decisions) if invalidated and all_decisions else True,
        "schema_version": "7.0",
    }
