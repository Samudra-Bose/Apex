"""V13 Phase 5: Collective Intelligence, Structured Argumentation & Coordination Economics."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, has_secret_text, opt_str, req_str, strict_bool
from v12.capability_graph import _load_local_agents
from ._guards import has_forbidden_auth_flag

V13_TEAM_ROLES: Dict[str, Dict[str, str]] = {
    "coordinator": {"mechanism": "host_model", "purpose": "Manage executive flow and single-writer boundaries"},
    "problem_analyst": {"mechanism": "host_model", "purpose": "Frame objectives, ambiguity, and problem representations"},
    "researcher": {"mechanism": "research-specialist", "purpose": "Verify docs, versions, and empirical evidence"},
    "architect": {"mechanism": "repo-architect", "purpose": "Analyze boundaries, dependency graphs, and modularity"},
    "strategist": {"mechanism": "host_model", "purpose": "Compare competing options, risks, and contingencies"},
    "implementer": {"mechanism": "host_model", "purpose": "Apply scoped code or documentation changes"},
    "verifier": {"mechanism": "quality-verifier", "purpose": "Perform independent verification against acceptance checks"},
    "evaluator": {"mechanism": "deterministic", "purpose": "Score ablations, counterfactuals, and empirical benchmarks"},
    "recovery_specialist": {"mechanism": "host_model", "purpose": "Recover and restructure safely on verification failure"},
    "efficiency_governor": {"mechanism": "deterministic", "purpose": "Enforce budgets, complexity bounds, and CETIE limits"},
    "knowledge_curator": {"mechanism": "local_tool", "purpose": "Extract, filter, and track provenance of validated procedures"},
}

VALID_VERIFICATION_STATUS = ("verified", "unverified", "refuted", "disputed")


def _score_claim(claim: Dict[str, Any]) -> Dict[str, Any]:
    """Validate and evidence-score a single structured claim without vote counting."""
    cid = opt_str(claim, "claim_id", "claim_anon")
    author = req_str(claim, "author_role")
    prop = req_str(claim, "proposition")
    if has_secret_text(prop):
        raise ValueError("secret_material_detected_in_claim_proposition")
    ev = claim.get("supporting_evidence", [])
    if not isinstance(ev, list) or not all(isinstance(x, str) for x in ev):
        raise ValueError("supporting_evidence must be a list of strings")
    if any(has_secret_text(x) for x in ev):
        raise ValueError("secret_material_detected_in_claim_evidence")
    method = req_str(claim, "reasoning_method")
    assumptions = claim.get("assumptions", [])
    if not isinstance(assumptions, list) or not all(isinstance(x, str) for x in assumptions):
        raise ValueError("assumptions must be a list of strings")
    limitations = req_str(claim, "confidence_limitations")
    counterargs = claim.get("counterarguments", [])
    if not isinstance(counterargs, list) or not all(isinstance(x, str) for x in counterargs):
        raise ValueError("counterarguments must be a list of strings")
    ver = opt_str(claim, "verification_status", "unverified").lower()
    if ver not in VALID_VERIFICATION_STATUS:
        raise ValueError(f"invalid verification_status {ver!r}")

    ev_unique = list(dict.fromkeys(x.strip() for x in ev if x.strip()))
    ca_unique = list(dict.fromkeys(c.strip() for c in counterargs if c.strip()))
    score = 0.0
    if ver == "verified":
        score += 0.45
    elif ver == "refuted":
        score -= 0.60
    elif ver in ("unverified", "disputed"):
        score -= 0.12
    score += min(0.36, 0.12 * len(ev_unique))
    if any(k in method.lower() for k in ("empirical", "ablation", "deterministic", "test", "proof")):
        score += 0.15
    score -= min(0.24, 0.08 * len(ca_unique))
    return {
        "claim_id": cid,
        "topic": opt_str(claim, "topic", "core_claim"),
        "stance": opt_str(claim, "stance", prop),
        "author_role": author,
        "proposition": prop,
        "supporting_evidence_count": len(ev_unique),
        "reasoning_method": method,
        "assumptions": assumptions,
        "confidence_limitations": limitations,
        "counterarguments": ca_unique,
        "verification_status": ver,
        "evidence_strength": round(score, 4),
    }


def evaluate_collective_coordination(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Coordinate team roles via evidence argumentation and explicit coordination economics."""
    if not isinstance(spec, dict):
        raise ValueError("collective coordination spec must be a JSON object")

    objective = req_str(spec, "objective")
    if has_secret_text(objective):
        return {"valid": False, "error": "secret_material_detected_in_objective", "can_expand_authority": False, "majority_vote_used": False}
    if strict_bool(spec, "can_expand_authority", False) or has_forbidden_auth_flag(spec):
        return {
            "valid": False, "coordination_id": opt_str(spec, "coordination_id", "coord_blocked"),
            "team_capabilities": [], "coordination_overhead": 0.0,
            "majority_vote_used": False, "can_expand_authority": False,
            "error": "authority_escalation_forbidden",
        }

    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = opt_str(spec, "risk", "R1")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")

    local_agents = _load_local_agents()
    claims_raw = spec.get("claims", [])
    if not isinstance(claims_raw, list):
        raise ValueError("claims must be a list")

    multi_workstream = strict_bool(spec, "multi_workstream", False)
    force_multi = strict_bool(spec, "force_multi_agent", False)
    coord_id = opt_str(spec, "coordination_id", f"coord_{hashlib.sha256(objective.encode('utf-8')).hexdigest()[:8]}")

    requested_roles = spec.get("team_capabilities")
    single_agent_default = (
        complexity == "simple" and risk in ("R0", "R1")
        and not multi_workstream and not force_multi and not claims_raw and not requested_roles
    )
    if single_agent_default:
        return {
            "valid": True,
            "coordination_id": coord_id,
            "team_capabilities": ["coordinator", "verifier"],
            "role_mechanisms": {
                "coordinator": "host_model",
                "verifier": "quality-verifier" if "quality-verifier" in local_agents else "deterministic",
            },
            "single_agent_default_used": True,
            "coordination_overhead": 0.05,
            "majority_vote_used": False,
            "can_expand_authority": False,
            "disputed_claims": [],
            "unresolved_disagreement_preserved": False,
            "recommended_resolution": "direct_single_agent_execution",
            "economics": {
                "delegation_overhead": 0.0,
                "communication_cost": 0.02,
                "duplicate_work_penalty": 0.0,
                "conflict_resolution_cost": 0.0,
                "latency_cost": 0.03,
                "verification_benefit": 0.25,
                "expected_quality_gain": 0.20,
                "total_coordination_cost": 0.05,
            },
            "net_coordination_benefit": 0.40,
        }

    # Resolve team capabilities strictly against real host/tool/local-agent mechanisms
    if requested_roles is None:
        roles = ["coordinator", "problem_analyst", "implementer", "verifier"]
        if complexity == "complex" or multi_workstream:
            roles.extend(["architect", "researcher", "evaluator"])
        if risk in ("R2", "R3"):
            roles.append("recovery_specialist")
    else:
        if not isinstance(requested_roles, list) or not all(isinstance(r, str) and r.strip() for r in requested_roles):
            raise ValueError("team_capabilities must be a list of non-empty strings")
        roles = list(dict.fromkeys(r.strip() for r in requested_roles))

    if risk in ("R2", "R3") and "verifier" not in roles:
        return {
            "valid": False,
            "coordination_id": coord_id,
            "team_capabilities": roles,
            "coordination_overhead": 0.0,
            "majority_vote_used": False,
            "can_expand_authority": False,
            "error": "r2_r3_team_requires_verifier",
        }

    role_mechs: Dict[str, str] = {}
    missing_roles: List[str] = []
    for r in roles:
        meta = V13_TEAM_ROLES.get(r)
        if not meta:
            missing_roles.append(r)
            continue
        mech = meta["mechanism"]
        if mech in ("research-specialist", "repo-architect", "quality-verifier") and mech not in local_agents:
            missing_roles.append(f"{r}(missing_agent:{mech})")
            continue
        role_mechs[r] = mech

    if missing_roles:
        return {
            "valid": False,
            "coordination_id": coord_id,
            "team_capabilities": roles,
            "coordination_overhead": 0.0,
            "majority_vote_used": False,
            "can_expand_authority": False,
            "error": f"unavailable_or_unknown_team_roles:{','.join(missing_roles)}",
        }

    # Structured argumentation & non-majority evidence resolution
    scored_claims: List[Dict[str, Any]] = []
    for c in claims_raw:
        if not isinstance(c, dict):
            raise ValueError("each claim must be a JSON object")
        scored_claims.append(_score_claim(c))

    by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for c in scored_claims:
        by_topic.setdefault(c["topic"], []).append(c)

    disputed: List[Dict[str, Any]] = []
    unresolved = False
    ambig_tol = finite_float(spec, "ambiguity_margin", 0.12)
    if ambig_tol < 0.0:
        raise ValueError("ambiguity_margin must be >= 0.0")
    for topic, clist in by_topic.items():
        stances = {c["stance"] for c in clist}
        statuses = {c["verification_status"] for c in clist}
        if len(clist) > 1 and (len(stances) > 1 or "disputed" in statuses):
            # Verified evidence always ranks above unverified/disputed/refuted claims regardless of keyword count
            ranked = sorted(
                clist,
                key=lambda x: (1 if x["verification_status"] == "verified" else 0, x["evidence_strength"]),
                reverse=True,
            )
            top, second = ranked[0], ranked[1]
            margin = round(top["evidence_strength"] - second["evidence_strength"], 4)
            if top["verification_status"] != "verified":
                is_ambiguous = True
            elif second["verification_status"] != "verified":
                is_ambiguous = False
            else:
                is_ambiguous = margin <= ambig_tol
            if is_ambiguous:
                unresolved = True
            disputed.append({
                "topic": topic,
                "claim_count": len(clist),
                "leading_claim_id": None if is_ambiguous else top["claim_id"],
                "leading_evidence_strength": top["evidence_strength"],
                "runner_up_evidence_strength": second["evidence_strength"],
                "evidence_margin": margin,
                "unresolved_preserved": is_ambiguous,
                "majority_vote_ignored": True,
                "distinguishing_action": "acquire_distinguishing_evidence_or_verify" if is_ambiguous else "accept_stronger_verified_evidence",
            })

    # Explicit coordination economics
    n_roles = len(roles)
    delegation_ov = finite_float(spec, "delegation_overhead", round(0.06 * max(0, n_roles - 1), 4))
    comm_cost = finite_float(spec, "communication_cost", round(0.04 * max(0, n_roles - 1), 4))
    dup_pen = finite_float(spec, "duplicate_work_penalty", 0.05 if multi_workstream else 0.02)
    conflict_cost = finite_float(spec, "conflict_resolution_cost", round(0.08 * len(disputed), 4))
    latency_cost = finite_float(spec, "latency_cost", round(0.05 * max(0, n_roles - 1), 4))
    ver_benefit = finite_float(spec, "verification_benefit", 0.30 if "verifier" in roles else 0.0)
    qual_gain = finite_float(spec, "expected_quality_gain", 0.45 if (complexity == "complex" or multi_workstream or risk in ("R2", "R3")) else 0.15)
    for cname, cval in (
        ("delegation_overhead", delegation_ov),
        ("communication_cost", comm_cost),
        ("duplicate_work_penalty", dup_pen),
        ("conflict_resolution_cost", conflict_cost),
        ("latency_cost", latency_cost),
        ("verification_benefit", ver_benefit),
    ):
        if cval < 0.0:
            raise ValueError(f"{cname} must be >= 0.0")
    total_overhead = round(delegation_ov + comm_cost + dup_pen + conflict_cost + latency_cost, 4)
    net_benefit = round(qual_gain + ver_benefit - total_overhead, 4)

    resolution = "resolve_by_verified_evidence"
    if unresolved:
        resolution = "preserve_disagreement_and_acquire_evidence"
    elif net_benefit <= 0.0 and risk in ("R0", "R1"):
        resolution = "collapse_to_single_agent_plus_verifier_excess_overhead"

    return {
        "valid": True,
        "coordination_id": coord_id,
        "team_capabilities": roles,
        "role_mechanisms": role_mechs,
        "single_agent_default_used": False,
        "coordination_overhead": total_overhead,
        "majority_vote_used": False,
        "can_expand_authority": False,
        "claims_evaluated": scored_claims,
        "disputed_claims": disputed,
        "unresolved_disagreement_preserved": unresolved,
        "recommended_resolution": resolution,
        "economics": {
            "delegation_overhead": delegation_ov,
            "communication_cost": comm_cost,
            "duplicate_work_penalty": dup_pen,
            "conflict_resolution_cost": conflict_cost,
            "latency_cost": latency_cost,
            "verification_benefit": ver_benefit,
            "expected_quality_gain": qual_gain,
            "total_coordination_cost": total_overhead,
        },
        "net_coordination_benefit": net_benefit,
    }
