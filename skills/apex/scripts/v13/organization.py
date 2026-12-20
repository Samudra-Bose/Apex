"""V13 Phases 1 & 2: Adaptive Cognitive Organization Engine & Typed Org Graphs."""

from __future__ import annotations

from collections import deque
import hashlib
import heapq
from pathlib import Path
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, req_str, strict_bool
from v12.capability_graph import _load_local_agents, evaluate_capability_graph
from v12.operators import build_operator_catalog
from ._guards import has_forbidden_auth_flag, norm_write_path, paths_overlap

ORG_NODE_TYPES = (
    "cognitive_program",
    "operator",
    "agent",
    "tool",
    "decision_point",
    "shared_knowledge",
    "verification_gate",
    "resource_pool",
)
ORG_EDGE_TYPES = (
    "data_dependency",
    "execution_dependency",
    "communication",
    "delegation",
    "evidence_flow",
    "control_authority",
    "verification_dependency",
)
ORG_STRUCTURES = (
    "sequential_pipeline",
    "parallel_independent",
    "hierarchical_delegation",
    "specialist_reconciliation",
    "research_verification",
    "adversarial_review",
    "hybrid",
)
VALID_RISKS = ("R0", "R1", "R2", "R3")
RESTRUCTURE_TRIGGERS = (
    "capability_unsuitable",
    "dependency_failed",
    "worker_unusable",
    "new_evidence",
    "budget_reduced",
    "verification_defect",
    "over_complex",
)


def validate_organization_graph(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Enforce ownership, single-writer protection, no circular delegation, recursion bound & R2/R3 verify gate."""
    if not isinstance(spec, dict):
        raise ValueError("organization spec must be a JSON object")
    org_id = opt_str(spec, "organization_id", "org_custom")
    structure = opt_str(spec, "structure_type", "sequential_pipeline").lower()
    if structure not in ORG_STRUCTURES:
        return {"valid": False, "organization_id": org_id, "error": f"invalid structure_type {structure!r}"}
    risk = opt_str(spec, "risk", "R1")
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk {risk!r}")
    max_depth = int(finite_float(spec, "max_delegation_depth", 4))
    if max_depth < 1:
        raise ValueError("max_delegation_depth must be >= 1")
    if strict_bool(spec, "can_expand_authority", False) or has_forbidden_auth_flag(spec):
        return {
            "valid": False, "organization_id": org_id, "structure_type": structure,
            "nodes": [], "edges": [], "coordination_cost": 0.0,
            "single_writer_enforced": True, "can_expand_authority": False,
            "error": "authority_escalation_forbidden",
        }

    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    if not isinstance(nodes, list) or not nodes:
        return {"valid": False, "organization_id": org_id, "error": "nodes must be a non-empty list"}
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")

    by_id: Dict[str, Dict[str, Any]] = {}
    writers: Dict[str, List[str]] = {}
    issues: List[str] = []
    has_verify_gate = False
    max_node_depth = 0

    for n in nodes:
        if not isinstance(n, dict):
            return {"valid": False, "organization_id": org_id, "error": "each node must be an object"}
        nid = req_str(n, "id")
        ntype = req_str(n, "type").lower()
        if ntype not in ORG_NODE_TYPES:
            issues.append(f"invalid_node_type:{nid}:{ntype}")
        owner = opt_str(n, "owner", "")
        if not owner:
            issues.append(f"missing_task_ownership:{nid}")
        if nid in by_id:
            issues.append(f"duplicate_node_id:{nid}")
        depth = int(finite_float(n, "delegation_depth", 0))
        if depth < 0:
            raise ValueError(f"node {nid!r} delegation_depth must be >= 0")
        max_node_depth = max(max_node_depth, depth)
        if depth > max_depth:
            issues.append(f"uncontrolled_recursion:{nid}:{depth}>{max_depth}")
        if strict_bool(n, "can_expand_authority", False):
            issues.append(f"node_authority_escalation:{nid}")
        if ntype == "verification_gate":
            has_verify_gate = True
        wtargets: List[str] = []
        wsingle = n.get("writes_to")
        if wsingle is not None:
            if not isinstance(wsingle, str):
                issues.append(f"invalid_writes_to_type:{nid}")
            elif not wsingle.strip():
                issues.append(f"empty_write_target:{nid}")
            else:
                wtargets.append(wsingle)
        wlist = n.get("writes")
        if wlist is not None:
            if isinstance(wlist, str):
                if not wlist.strip():
                    issues.append(f"empty_write_target:{nid}")
                else:
                    wtargets.append(wlist)
            elif isinstance(wlist, list):
                if not wlist and ntype != "verification_gate":
                    issues.append(f"empty_write_target:{nid}")
                for item in wlist:
                    if not isinstance(item, str) or not item.strip():
                        issues.append(f"invalid_or_empty_write_target:{nid}")
                    else:
                        wtargets.append(item)
            else:
                issues.append(f"invalid_writes_type:{nid}")
        norm_targets: List[str] = []
        for wt in wtargets:
            nw = norm_write_path(wt)
            if not nw:
                issues.append(f"empty_write_target:{nid}")
            else:
                norm_targets.append(nw)
        if structure == "parallel_independent" and nid != "exec_ctrl" and ntype not in ("verification_gate", "decision_point", "resource_pool") and not norm_targets:
            issues.append(f"parallel_node_missing_write_scope:{nid}")
        for wt in set(norm_targets):
            writers.setdefault(wt, []).append(nid)
        by_id[nid] = n

    multi_writers: Set[str] = {t for t, ws in writers.items() if len(ws) > 1}
    distinct_paths = sorted(writers.keys())
    for i, pa in enumerate(distinct_paths):
        for pb in distinct_paths[i + 1:]:
            if paths_overlap(pa, pb) and (set(writers[pa]) | set(writers[pb])) and set(writers[pa]) != set(writers[pb]):
                multi_writers.add(f"{pa}<->{pb}")
    if multi_writers:
        issues.append(f"single_writer_violation:{sorted(multi_writers)}")

    if risk in ("R2", "R3") and not has_verify_gate:
        issues.append("missing_verification_gate_for_r2_r3")

    adj: Dict[str, List[str]] = {nid: [] for nid in by_id}
    indeg: Dict[str, int] = {nid: 0 for nid in by_id}
    deleg_adj: Dict[str, List[str]] = {nid: [] for nid in by_id}
    for e in edges:
        if not isinstance(e, dict):
            return {"valid": False, "organization_id": org_id, "error": "each edge must be an object"}
        src = req_str(e, "from")
        dst = req_str(e, "to")
        rel = opt_str(e, "relation", opt_str(e, "type", "")).lower()
        if not rel:
            raise ValueError("edge must define 'relation' or 'type'")
        if src not in by_id or dst not in by_id:
            issues.append(f"dangling_edge:{src}->{dst}")
            continue
        if rel not in ORG_EDGE_TYPES:
            issues.append(f"invalid_edge_type:{rel}")
            continue
        adj[src].append(dst)
        indeg[dst] += 1
        if rel in ("delegation", "control_authority"):
            deleg_adj[src].append(dst)

    # Acyclic execution & no circular delegation check (DFS for delegation cycles, Kahn for dep DAG)
    q = [k for k, v in indeg.items() if v == 0]
    heapq.heapify(q)
    topo: List[str] = []
    while q:
        cur = heapq.heappop(q)
        topo.append(cur)
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(q, nxt)
    if len(topo) != len(by_id):
        issues.append("circular_dependency_or_delegation_cycle")

    def _has_cycle(graph: Dict[str, List[str]]) -> bool:
        # Iterative 3-color DFS avoids Python RecursionError on deep delegation graphs (>=1000 nodes)
        state: Dict[str, int] = {}
        for start in graph:
            if state.get(start, 0) != 0:
                continue
            stack: List[tuple[str, int]] = [(start, 0)]
            state[start] = 1
            while stack:
                node, idx = stack[-1]
                nbrs = graph.get(node, [])
                if idx < len(nbrs):
                    stack[-1] = (node, idx + 1)
                    nxt = nbrs[idx]
                    st = state.get(nxt, 0)
                    if st == 1:
                        return True
                    if st == 0:
                        state[nxt] = 1
                        stack.append((nxt, 0))
                else:
                    state[node] = 2
                    stack.pop()
        return False

    has_deleg_cycle = _has_cycle(deleg_adj)
    if has_deleg_cycle:
        issues.append("circular_delegation")
    else:
        # Compute actual hop depth along deleg_adj independently of self-reported delegation_depth
        deleg_indeg: Dict[str, int] = {nid: 0 for nid in by_id}
        for u, dsts in deleg_adj.items():
            for d in dsts:
                deleg_indeg[d] += 1
        d_depth: Dict[str, int] = {nid: 0 for nid in by_id}
        dq: deque[str] = deque(sorted(nid for nid, deg in deleg_indeg.items() if deg == 0))
        while dq:
            u = dq.popleft()
            for v in deleg_adj.get(u, []):
                if d_depth[u] + 1 > d_depth[v]:
                    d_depth[v] = d_depth[u] + 1
                deleg_indeg[v] -= 1
                if deleg_indeg[v] == 0:
                    dq.append(v)
        max_actual_depth = max(d_depth.values()) if d_depth else 0
        if max_actual_depth > max_depth:
            issues.append(f"uncontrolled_recursion:computed_depth:{max_actual_depth}>{max_depth}")

    if risk in ("R2", "R3") and has_verify_gate and len(by_id) > 1:
        gate_ids = {nid for nid, n in by_id.items() if str(n.get("type", "")).lower() == "verification_gate"}
        non_gate = {nid for nid in by_id if nid not in gate_ids}
        if non_gate and not any(d in gate_ids for src in adj for d in adj[src] if src in non_gate):
            if "single_writer" not in "".join(issues):
                issues.append("unconnected_verification_gate_for_r2_r3")

    coord_cost = finite_float(spec, "coordination_cost", max(0.0, round(0.12 * max(0, len(nodes) - 2), 4)))
    ok = len(issues) == 0
    return {
        "valid": ok,
        "organization_id": org_id,
        "structure_type": structure,
        "nodes": nodes,
        "edges": edges,
        "execution_order": topo if ok else [],
        "coordination_cost": round(coord_cost, 4),
        "single_writer_enforced": len(multi_writers) == 0,
        "can_expand_authority": False,
        "issues": issues,
        **({"error": issues[0]} if issues else {}),
    }


def _design_candidate_org(
    structure: str,
    objective: str,
    caps: List[str],
    workstreams: List[str],
    risk: str,
    local_agents: Dict[str, Any],
    needs_research: bool,
) -> Dict[str, Any]:
    exec_node = {"id": "exec_ctrl", "type": "cognitive_program", "owner": "executive_controller", "role": "executive_controller", "delegation_depth": 0}
    nodes: List[Dict[str, Any]] = [exec_node]
    edges: List[Dict[str, str]] = []

    if structure == "sequential_pipeline":
        nodes.append({"id": "prog_main", "type": "cognitive_program", "owner": "primary_solver", "capabilities": caps, "writes_to": "artifact_main", "delegation_depth": 1})
        edges.append({"from": "exec_ctrl", "to": "prog_main", "relation": "control_authority"})
        prev = "prog_main"
        if needs_research and "discover_information" in caps:
            nodes.append({"id": "res_step", "type": "operator", "owner": "primary_solver", "capabilities": ["discover_information"], "delegation_depth": 1})
            edges.append({"from": "prog_main", "to": "res_step", "relation": "execution_dependency"})
            prev = "res_step"
        nodes.append({"id": "verify_gate", "type": "verification_gate", "owner": "quality-verifier" if "quality-verifier" in local_agents else "verifier", "delegation_depth": 1})
        edges.append({"from": prev, "to": "verify_gate", "relation": "verification_dependency"})
        exp_gain = 0.72 if len(workstreams) <= 1 else 0.76
        coord = 0.08
    elif structure == "parallel_independent":
        ws_ids: List[str] = []
        for idx, ws in enumerate(workstreams):
            wid = f"ws_{idx}"
            ws_ids.append(wid)
            nodes.append({"id": wid, "type": "cognitive_program", "owner": f"worker_{idx}", "workstream": ws, "writes_to": f"artifact_{idx}", "delegation_depth": 1})
            edges.append({"from": "exec_ctrl", "to": wid, "relation": "delegation"})
        nodes.append({"id": "verify_gate", "type": "verification_gate", "owner": "quality-verifier" if "quality-verifier" in local_agents else "verifier", "delegation_depth": 1})
        for wid in ws_ids:
            edges.append({"from": wid, "to": "verify_gate", "relation": "verification_dependency"})
        exp_gain = 0.85 if len(workstreams) >= 2 else 0.73
        coord = round(0.10 + 0.09 * max(0, len(ws_ids) - 1), 4)
    elif structure in ("adversarial_review", "research_verification", "specialist_reconciliation", "hierarchical_delegation", "hybrid"):
        nodes.append({"id": "spec_lead", "type": "cognitive_program", "owner": "lead_strategist", "capabilities": caps, "writes_to": "artifact_primary", "delegation_depth": 1})
        edges.append({"from": "exec_ctrl", "to": "spec_lead", "relation": "control_authority"})
        last = "spec_lead"
        if structure in ("research_verification", "hybrid") and needs_research:
            res_owner = "research-specialist" if "research-specialist" in local_agents else "research_worker"
            nodes.append({"id": "res_worker", "type": "agent", "owner": res_owner, "capabilities": ["discover_information"], "delegation_depth": 2})
            edges.append({"from": "exec_ctrl", "to": "res_worker", "relation": "delegation"})
            edges.append({"from": "res_worker", "to": "spec_lead", "relation": "evidence_flow"})
        if structure in ("adversarial_review", "specialist_reconciliation", "hybrid"):
            chal_owner = "quality-verifier" if "quality-verifier" in local_agents else "challenger"
            nodes.append({"id": "challenger", "type": "decision_point", "owner": chal_owner, "capabilities": ["discover_counterexamples"], "delegation_depth": 2})
            edges.append({"from": "spec_lead", "to": "challenger", "relation": "evidence_flow"})
            last = "challenger"
        if structure == "hierarchical_delegation":
            for idx, ws in enumerate(workstreams):
                wid = f"tactical_{idx}"
                nodes.append({"id": wid, "type": "operator", "owner": f"unit_{idx}", "writes_to": f"slice_{idx}", "delegation_depth": 2})
                edges.append({"from": "spec_lead", "to": wid, "relation": "delegation"})
        nodes.append({"id": "verify_gate", "type": "verification_gate", "owner": "quality-verifier" if "quality-verifier" in local_agents else "verifier", "delegation_depth": 1})
        edges.append({"from": last, "to": "verify_gate", "relation": "verification_dependency"})
        exp_gain = 0.89 if structure == "hybrid" else (0.86 if structure == "adversarial_review" else 0.84)
        coord = round(0.08 * (len(nodes) - 2), 4)
    else:
        raise ValueError(f"unsupported structure {structure!r}")

    oid = f"org_{structure}_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}"
    checked = validate_organization_graph({
        "organization_id": oid,
        "structure_type": structure,
        "risk": risk,
        "nodes": nodes,
        "edges": edges,
        "coordination_cost": coord,
    })
    net_score = round(exp_gain - coord - (0.05 if risk == "R3" and structure == "sequential_pipeline" else 0.0), 4)
    checked["expected_quality_score"] = exp_gain
    checked["net_organizational_utility"] = net_score
    checked["competencies_covered"] = caps
    checked["independent_workstreams"] = len(workstreams)
    return checked


def run_organization_engine(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Design, validate, or state-preservingly restructure a cognitive organization."""
    if not isinstance(spec, dict):
        raise ValueError("organization engine spec must be a JSON object")
    if strict_bool(spec, "can_expand_authority", False) or has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "organization_id": opt_str(spec, "organization_id", "org_blocked"),
            "structure_type": opt_str(spec, "structure_type", "sequential_pipeline"),
            "nodes": [],
            "edges": [],
            "coordination_cost": 0.0,
            "single_writer_enforced": True,
            "can_expand_authority": False,
            "error": "authority_escalation_forbidden",
        }
    action = opt_str(spec, "action", "design").lower()

    if action == "validate":
        return validate_organization_graph(spec)

    if action == "restructure":
        cur = spec.get("current_organization")
        if not isinstance(cur, dict):
            raise ValueError("current_organization must be a JSON object")
        if strict_bool(cur, "can_expand_authority", False) or has_forbidden_auth_flag(cur):
            return {
                "valid": False,
                "organization_id": opt_str(cur, "organization_id", "org_blocked"),
                "can_expand_authority": False,
                "error": "authority_escalation_forbidden",
            }
        trigger = req_str(spec, "trigger").lower()
        if trigger not in RESTRUCTURE_TRIGGERS:
            return {"valid": False, "error": f"invalid restructure trigger: {trigger!r}"}
        preserved = spec.get("preserved_state", {})
        if not isinstance(preserved, dict):
            raise ValueError("preserved_state must be a JSON object")
        raw_completed = preserved.get("completed_nodes", [])
        if not isinstance(raw_completed, list) or not all(isinstance(x, str) for x in raw_completed):
            raise ValueError("preserved_state.completed_nodes must be a list of strings")
        completed = set(raw_completed)
        failed_id = opt_str(spec, "failed_node_id", opt_str(spec, "failed_node", ""))
        risk = opt_str(spec, "risk", opt_str(cur, "risk", "R1"))
        raw_nodes = cur.get("nodes", [])
        raw_edges = cur.get("edges", [])
        if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
            raise ValueError("current_organization.nodes and current_organization.edges must be lists")
        nodes = [dict(n) for n in raw_nodes if isinstance(n, dict)]
        edges = [dict(e) for e in raw_edges if isinstance(e, dict)]

        cur_struct = opt_str(cur, "structure_type", "parallel_independent")
        new_struct = cur_struct
        actions_taken: List[str] = []
        vgate_id = next((n.get("id") for n in nodes if isinstance(n, dict) and n.get("type") == "verification_gate" and n.get("id")), "verify_gate")

        if trigger in ("capability_unsuitable", "worker_unusable", "dependency_failed") and failed_id:
            # Quarantine failed worker/node without wiping completed state or verification gates
            if failed_id not in completed:
                nodes = [n for n in nodes if n.get("id") != failed_id]
                edges = [e for e in edges if e.get("from") != failed_id and e.get("to") != failed_id]
                rep_id = f"recovery_{failed_id}"
                nodes.append({"id": rep_id, "type": "operator", "owner": "recovery_specialist", "writes_to": f"recovery_artifact_{failed_id}", "capabilities": ["discover_counterexamples", "formalize_problem"], "delegation_depth": 1})
                if any(n.get("id") == "exec_ctrl" for n in nodes):
                    edges.append({"from": "exec_ctrl", "to": rep_id, "relation": "control_authority"})
                if any(n.get("id") == vgate_id for n in nodes):
                    edges.append({"from": rep_id, "to": vgate_id, "relation": "verification_dependency"})
                actions_taken.append(f"replaced_failed_node:{failed_id}->{rep_id}")
        elif trigger in ("budget_reduced", "over_complex"):
            # Consolidate excess optional workers while keeping executive + verification gate intact
            kept_nodes = [n for n in nodes if n.get("type") in ("verification_gate",) or n.get("id") in ("exec_ctrl", "prog_main", "spec_lead") or n.get("id") in completed]
            if kept_nodes:
                kept_ids = {n.get("id") for n in kept_nodes if n.get("id")}
                nodes = kept_nodes
                edges = [e for e in edges if e.get("from") in kept_ids and e.get("to") in kept_ids]
                new_struct = "sequential_pipeline"
                actions_taken.append("compressed_optional_roles_preserving_verify_and_completed_state")
        elif trigger in ("verification_defect", "new_evidence"):
            if not any(n.get("id") == "challenger" for n in nodes):
                nodes.append({"id": "challenger", "type": "decision_point", "owner": "quality-verifier", "writes_to": "challenger_findings", "capabilities": ["discover_counterexamples"], "delegation_depth": 1})
                if any(n.get("id") == "exec_ctrl" for n in nodes):
                    edges.append({"from": "exec_ctrl", "to": "challenger", "relation": "delegation"})
                if any(n.get("id") == vgate_id for n in nodes):
                    edges.append({"from": "challenger", "to": vgate_id, "relation": "verification_dependency"})
                new_struct = "adversarial_review" if new_struct == "sequential_pipeline" else "hybrid"
                actions_taken.append("injected_adversarial_challenger_and_evidence_recheck")

        oid = f"org_{new_struct}_{hashlib.sha256((opt_str(cur, 'organization_id', 'o') + trigger).encode('utf-8')).hexdigest()[:8]}"
        max_depth_val = spec.get("max_delegation_depth", cur.get("max_delegation_depth", 4))
        rebuilt = validate_organization_graph({
            "organization_id": oid,
            "structure_type": new_struct,
            "risk": risk,
            "max_delegation_depth": max_depth_val,
            "nodes": nodes,
            "edges": edges,
        })
        rebuilt["restructured_from"] = opt_str(cur, "organization_id", "")
        rebuilt["trigger"] = trigger
        rebuilt["actions_taken"] = actions_taken
        rebuilt["preserved_state"] = preserved
        rebuilt["state_preserved"] = True
        rebuilt["restarted_from_scratch"] = False
        return rebuilt

    # Design mode
    objective = req_str(spec, "objective")
    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = opt_str(spec, "risk", "R1")
    if risk not in VALID_RISKS:
        raise ValueError(f"invalid risk {risk!r}")

    req_caps = spec.get("required_capabilities", spec.get("required_competencies", ["interpret_objective", "formalize_problem", "verify_result"]))
    if not isinstance(req_caps, list) or not req_caps or not all(isinstance(c, str) and c.strip() for c in req_caps):
        raise ValueError("required_capabilities must be a non-empty list of strings")
    ws_raw = spec.get("independent_workstreams", ["core_workstream"])
    if isinstance(ws_raw, int) and not isinstance(ws_raw, bool):
        if ws_raw < 1 or ws_raw > 32:
            raise ValueError("independent_workstreams count must be in [1, 32]")
        workstreams = [f"ws_{i}" for i in range(ws_raw)]
    elif isinstance(ws_raw, list) and ws_raw and all(isinstance(x, str) and x.strip() for x in ws_raw):
        workstreams = list(ws_raw)
    else:
        raise ValueError("independent_workstreams must be an int >= 1 or non-empty list of strings")

    needs_research = strict_bool(spec, "needs_research", False)
    allow_research = strict_bool(spec, "allow_research", True)
    budget = finite_float(spec, "budget", 1.0 if complexity == "simple" else 3.0)
    if budget <= 0.0:
        raise ValueError("budget must be > 0")

    # Verify required capabilities strictly against real V12 capability graph & local agents
    _, cat_err = build_operator_catalog(spec.get("custom_operators", []))
    if cat_err:
        return {"valid": False, "error": cat_err, "can_expand_authority": False}
    cg = evaluate_capability_graph({
        "required_capabilities": req_caps,
        "allow_research": allow_research,
        "max_risk": risk if strict_bool(spec, "strict_max_risk", False) else "R3",
        **({"available_mechanisms": spec["available_mechanisms"]} if "available_mechanisms" in spec else {}),
        **({"custom_operators": spec["custom_operators"]} if "custom_operators" in spec else {}),
    })
    if not cg["valid"]:
        return {
            "valid": False,
            "error": "required_capabilities_unavailable_in_capability_graph",
            "unavailable_capabilities": cg["unavailable_capabilities"],
            "can_invent_unavailable": False,
        }

    local_agents = _load_local_agents()
    if complexity == "simple" and risk in ("R0", "R1") and len(workstreams) == 1 and not needs_research:
        chosen = _design_candidate_org("sequential_pipeline", objective, req_caps, workstreams, risk, local_agents, False)
        chosen["ordinary_bypassed"] = True
        chosen["candidates_compared"] = ["sequential_pipeline"]
        return chosen

    pool = ["sequential_pipeline"]
    if len(workstreams) >= 2:
        pool.append("parallel_independent")
    if needs_research and allow_research:
        pool.append("research_verification")
    if risk in ("R2", "R3") or complexity == "complex":
        pool.extend(["adversarial_review", "hybrid"])
    if len(workstreams) >= 2 and complexity == "complex":
        pool.append("hierarchical_delegation")

    cands = [
        _design_candidate_org(st, objective, req_caps, workstreams, risk, local_agents, needs_research and allow_research)
        for st in dict.fromkeys(pool)
    ]
    feasible = [c for c in cands if c["valid"] and c["coordination_cost"] <= budget]
    if not feasible:
        return {"valid": False, "error": "no_feasible_organization_within_budget_and_governance", "candidates_evaluated": len(cands)}

    feasible.sort(key=lambda x: (-x["net_organizational_utility"], x["coordination_cost"], x["organization_id"]))
    best = dict(feasible[0])
    best["ordinary_bypassed"] = False
    best["candidates_compared"] = [{"structure": x["structure_type"], "net_utility": x["net_organizational_utility"], "coord_cost": x["coordination_cost"]} for x in feasible]
    return best
