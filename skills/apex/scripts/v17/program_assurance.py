"""V17 Domain 2: Proof-Carrying Cognitive Programs & Static Composition Verification."""

from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List

from apex_common import any_secret_text, finite_float, opt_str, req_str, strict_bool, strict_int
from v13._guards import has_forbidden_auth_flag
from .formal_spec import ASSURANCE_LEVELS


def evaluate_program_manifest(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Generate and statically verify an Assurance Manifest from actual cognitive program structure."""
    if not isinstance(spec, dict):
        raise ValueError("program-manifest spec must be a JSON object")
    if has_forbidden_auth_flag(spec):
        raise ValueError("authority escalation or auto_apply flags are forbidden")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in program-manifest input")

    pid = req_str(spec, "program_id")
    version = strict_int(spec, "version", 1, min_val=1)
    parent_obj = req_str(spec, "parent_objective")
    operators = spec.get("operators", [])
    edges = spec.get("dependency_graph", [])
    if not isinstance(operators, list) or not operators or not isinstance(edges, list):
        raise ValueError("operators must be a non-empty list and dependency_graph a list")

    op_map: Dict[str, Dict[str, Any]] = {}
    total_cost = 0.0
    for idx, op in enumerate(operators):
        if not isinstance(op, dict):
            raise ValueError(f"operators[{idx}] must be an object")
        oid = req_str(op, "id")
        if oid in op_map:
            raise ValueError(f"duplicate operator id {oid!r}")
        in_type = req_str(op, "input_type")
        out_type = req_str(op, "output_type")
        cost = finite_float(op, "cost", 0.1)
        if cost < 0.0:
            raise ValueError(f"operators[{idx}].cost must be non-negative")
        total_cost += cost
        op_map[oid] = {"id": oid, "input_type": in_type, "output_type": out_type, "cost": cost}

    budget = finite_float(spec, "resource_budget", 10.0)
    if not math.isfinite(total_cost) or budget <= 0.0 or total_cost > budget:
        raise ValueError(f"program cost {total_cost:.4f} invalid or exceeds resource_budget {budget:.4f}")

    adj: Dict[str, List[str]] = {oid: [] for oid in op_map}
    for idx, e in enumerate(edges):
        if not isinstance(e, dict):
            raise ValueError(f"dependency_graph[{idx}] must be an object")
        src = req_str(e, "source")
        dst = req_str(e, "target")
        if src not in op_map or dst not in op_map:
            raise ValueError(f"edge references unknown operator {src!r} -> {dst!r}")
        if op_map[src]["output_type"] != op_map[dst]["input_type"]:
            raise ValueError(f"type mismatch on edge {src}({op_map[src]['output_type']}) -> {dst}({op_map[dst]['input_type']})")
        adj[src].append(dst)

    # Iterative cycle detection
    vis: Dict[str, int] = {}
    for start in adj:
        if vis.get(start, 0) != 0:
            continue
        stack: List[tuple[str, int]] = [(start, 0)]
        vis[start] = 1
        while stack:
            cur, pos = stack[-1]
            nbrs = adj[cur]
            if pos < len(nbrs):
                stack[-1] = (cur, pos + 1)
                nxt = nbrs[pos]
                st = vis.get(nxt, 0)
                if st == 1:
                    raise ValueError("circular dependency detected in cognitive program")
                if st == 0:
                    vis[nxt] = 1
                    stack.append((nxt, 0))
            else:
                vis[cur] = 2
                stack.pop()

    verif_obs = spec.get("verification_obligations", [])
    if not isinstance(verif_obs, list) or not verif_obs or not all(isinstance(x, str) and x.strip() for x in verif_obs):
        raise ValueError("verification_obligations must be a non-empty list of strings")

    outstanding = spec.get("outstanding_obligations", [])
    if not isinstance(outstanding, list) or not all(isinstance(x, str) for x in outstanding):
        raise ValueError("outstanding_obligations must be a list of strings")

    alevel = opt_str(spec, "assurance_classification", "STATICALLY_ANALYZED").upper()
    if alevel not in ASSURANCE_LEVELS:
        raise ValueError(f"invalid assurance_classification {alevel!r}")
    if strict_bool(spec, "unrestricted_proof_claimed", False):
        raise ValueError("cannot claim unrestricted proof when only bounded static/model checks were examined")
    if alevel == "FORMALLY_PROVEN_WITHIN_MODEL":
        if not strict_bool(spec, "within_model_only", True):
            raise ValueError("cannot claim FORMALLY_PROVEN_WITHIN_MODEL with within_model_only=False")
        if not strict_bool(spec, "deterministic_model_checked", False):
            raise ValueError("cannot claim FORMALLY_PROVEN_WITHIN_MODEL without deterministic_model_checked=True")

    if outstanding:
        alevel = "UNVERIFIED"

    mid = opt_str(spec, "manifest_id") or f"pmnf_{hashlib.sha256(f'{pid}:{version}:{parent_obj}'.encode('utf-8')).hexdigest()[:10]}"
    return {
        "valid": True,
        "manifest_id": mid,
        "program_id": pid,
        "version": version,
        "parent_objective": parent_obj,
        "operators": [op["id"] for op in op_map.values()],
        "edge_count": len(edges),
        "total_estimated_cost": round(total_cost, 6),
        "resource_budget": budget,
        "static_valid": len(outstanding) == 0,
        "outstanding_obligations": outstanding,
        "verified_program_claim_allowed": len(outstanding) == 0,
        "bounded_analysis_only": True,
        "assurance_classification": alevel,
        "schema_version": "7.0",
    }
