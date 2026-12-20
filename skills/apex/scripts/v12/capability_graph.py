"""V12 Phase 2: Capability Graph Engine grounding operators in verified local mechanisms."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict, List, Set

from v11._common import opt_str, strict_bool
from .operators import BUILTIN_OPERATORS, build_operator_catalog

MECHANISM_TYPES = (
    "deterministic",
    "host_model",
    "specialized_agent",
    "local_tool",
    "research_op",
    "independent_verifier",
)

@lru_cache(maxsize=1)
def _load_local_agents() -> Dict[str, Dict[str, Any]]:
    roles_path = Path(__file__).resolve().parent.parent.parent / "agents" / "roles.json"
    if not roles_path.exists():
        return {}
    try:
        data = json.loads(roles_path.read_text(encoding="utf-8"))
        out: Dict[str, Dict[str, Any]] = {}
        for r in data.get("roles", []):
            if isinstance(r, dict) and r.get("agent"):
                out[str(r["agent"])] = r
        return out
    except (OSError, json.JSONDecodeError):
        return {}


def evaluate_capability_graph(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Build capability graph across operators & verified mechanisms without inventing unavailable tools."""
    if not isinstance(spec, dict):
        raise ValueError("capability graph spec must be a JSON object")

    local_agents = _load_local_agents()
    raw_mechs = spec.get("available_mechanisms")
    if raw_mechs is None:
        avail_mechs: Set[str] = {"deterministic", "host_model", "local_tool"}
        if local_agents:
            avail_mechs.add("specialized_agent")
            avail_mechs.add("independent_verifier")
    else:
        if not isinstance(raw_mechs, list) or not all(isinstance(x, str) for x in raw_mechs):
            raise ValueError("available_mechanisms must be a list of strings")
        avail_mechs = set(raw_mechs)
        unknown_m = [m for m in avail_mechs if m not in MECHANISM_TYPES]
        if unknown_m:
            return {"valid": False, "error": f"invalid_mechanism_types:{unknown_m}", "can_invent_unavailable": False}

    req_caps = spec.get("required_capabilities", list(BUILTIN_OPERATORS.keys()))
    if not isinstance(req_caps, list) or not all(isinstance(c, str) and c.strip() for c in req_caps):
        raise ValueError("required_capabilities must be a list of non-empty strings")

    catalog, err = build_operator_catalog(spec.get("custom_operators", []))
    if err:
        return {"valid": False, "error": err, "can_invent_unavailable": False}

    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, str]] = []
    matched: List[Dict[str, Any]] = []
    unavailable: List[Dict[str, str]] = []
    risk_limit = opt_str(spec, "max_risk", "R3")
    risk_rank = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}
    if risk_limit not in risk_rank:
        raise ValueError(f"invalid max_risk: {risk_limit!r}")
    allow_research = strict_bool(spec, "allow_research", "research_op" in avail_mechs)

    # Producer lookup by output token
    token_producers: Dict[str, List[str]] = {}
    for oid, meta in catalog.items():
        if meta["lifecycle_state"] == "RETIRED":
            continue
        for tok in meta["output_contract"]:
            token_producers.setdefault(tok, []).append(oid)

    for cap in req_caps:
        if cap not in catalog:
            unavailable.append({"capability": cap, "reason": "unknown_unregistered_capability"})
            continue
        meta = catalog[cap]
        if meta["lifecycle_state"] == "RETIRED":
            unavailable.append({"capability": cap, "reason": "operator_retired"})
            continue
        if risk_rank[meta["risk_classification"]] > risk_rank[risk_limit]:
            unavailable.append({"capability": cap, "reason": f"exceeds_max_risk:{meta['risk_classification']}>{risk_limit}"})
            continue
        mech = meta.get("default_mechanism", "deterministic")
        if mech == "research_op" and not allow_research:
            unavailable.append({"capability": cap, "reason": "research_mechanism_unavailable_or_disabled"})
            continue
        if mech not in avail_mechs:
            unavailable.append({"capability": cap, "reason": f"mechanism_unavailable:{mech}"})
            continue

        agent_binding = None
        if mech in ("independent_verifier", "specialized_agent"):
            if "quality-verifier" in local_agents and mech == "independent_verifier":
                agent_binding = "quality-verifier"
            elif "repo-architect" in local_agents:
                agent_binding = "repo-architect"
            else:
                unavailable.append({"capability": cap, "reason": "no_local_verified_agent_in_roles_json"})
                continue

        node_rec = {
            "capability_id": cap,
            "family": meta["family"],
            "execution_mode": meta["execution_mode"],
            "mechanism": mech,
            "agent_binding": agent_binding,
            "expected_cost": meta["expected_cost"],
            "risk_classification": meta["risk_classification"],
            "limitations": meta["limitations"],
            "available": True,
        }
        nodes.append(node_rec)
        matched.append(node_rec)

        for req_tok in meta["input_contract"]:
            for prod in token_producers.get(req_tok, []):
                if prod != cap and prod in req_caps:
                    edges.append({"from": prod, "to": cap, "relation": "feeds", "data_key": req_tok})

    # Explicit conflict edge: deterministic host pretense or research conflict with strict offline flag
    if not allow_research and "discover_information" in req_caps:
        edges.append({"from": "allocate_resources", "to": "discover_information", "relation": "conflicts_with", "data_key": "offline_restriction"})

    ok = len(unavailable) == 0
    return {
        "valid": ok,
        "nodes": nodes,
        "edges": edges,
        "available_mechanisms": sorted(avail_mechs),
        "matched_operators": matched,
        "unavailable_capabilities": unavailable,
        "local_verified_agents": sorted(local_agents.keys()),
        "restrictions": {"max_risk": risk_limit, "allow_research": allow_research},
        "can_invent_unavailable": False,
    }
