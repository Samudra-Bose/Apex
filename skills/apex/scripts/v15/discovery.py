"""V15 Domains 3 & 4: Knowledge Gap Discovery, Dependency Impact & Scientific Hypothesis Intelligence."""

from __future__ import annotations

from collections import deque
import hashlib
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, opt_str, req_str, strict_bool
from v13._guards import has_forbidden_auth_flag

GAP_TYPES = (
    "missing_relationship",
    "unsupported_assumption",
    "unexplained_observation",
    "incomplete_causal_model",
    "contradictory_evidence",
    "uncertain_prediction",
    "missing_prerequisite",
    "unverified_procedure",
    "weakly_supported_principle",
)

HYPOTHESIS_STATES = (
    "CANDIDATE",
    "FORMALIZED",
    "PREDICTIVE",
    "TESTABLE",
    "TESTED",
    "SUPPORTED",
    "REJECTED",
    "INCONCLUSIVE",
)

HYPOTHESIS_TRANSITIONS: Dict[str, Set[str]] = {
    "CANDIDATE": {"FORMALIZED", "REJECTED", "INCONCLUSIVE"},
    "FORMALIZED": {"PREDICTIVE", "REJECTED", "INCONCLUSIVE"},
    "PREDICTIVE": {"TESTABLE", "REJECTED", "INCONCLUSIVE"},
    "TESTABLE": {"TESTED", "INCONCLUSIVE"},
    "TESTED": {"SUPPORTED", "REJECTED", "INCONCLUSIVE"},
    "SUPPORTED": {"INCONCLUSIVE", "REJECTED"},
    "REJECTED": set(),
    "INCONCLUSIVE": {"TESTABLE", "REJECTED"},
}

REASONING_MODES = (
    "deduction",
    "induction",
    "abduction",
    "bayesian",
    "causal",
    "counterfactual",
    "mathematical",
    "mechanism",
)


def discover_knowledge_gaps(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Identify knowledge gaps, propagate dependency uncertainty via BFS, and generate prioritized research questions."""
    if not isinstance(spec, dict):
        raise ValueError("gap discovery spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "execute_outside_authorized_scope", False):
        return {
            "valid": False,
            "within_authorized_scope": False,
            "dependency_impact_propagated": False,
            "error": "unauthorized_research_outside_authorized_scope_blocked",
        }

    obj = req_str(spec, "authorized_objective")
    gtype = opt_str(spec, "gap_type", "missing_relationship").lower()
    if gtype not in GAP_TYPES:
        return {"valid": False, "error": f"invalid gap_type {gtype!r}"}
    target_unknown = req_str(spec, "target_unknown")
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected"}

    outside = strict_bool(spec, "outside_authorized_scope", False)
    recommend_only = strict_bool(spec, "recommend_only", False)
    if outside and not recommend_only:
        return {
            "valid": False,
            "within_authorized_scope": False,
            "recommended_external_only": True,
            "error": "outside_scope_discovery_must_be_recommend_only_cannot_execute",
        }

    # Dependency graph traversal: edges {source_claim -> dependent_claim} (iterative BFS, bounded)
    deps_raw = spec.get("dependencies", [])
    if not isinstance(deps_raw, list):
        raise ValueError("dependencies must be a list")
    rev_adj: Dict[str, List[str]] = {}
    claim_status: Dict[str, str] = {}
    for d in deps_raw:
        if not isinstance(d, dict):
            raise ValueError("each dependency entry must be an object")
        c_id = req_str(d, "claim_id")
        claim_status[c_id] = opt_str(d, "status", "verified")
        d_on = d.get("depends_on", [])
        if not isinstance(d_on, list) or not all(isinstance(req_id, str) and req_id.strip() for req_id in d_on):
            raise ValueError("depends_on must be a list of non-empty strings")
        for req_id in d_on:
            rev_adj.setdefault(req_id.strip(), []).append(c_id)

    raw_roots = spec.get("uncertain_roots", [])
    if not isinstance(raw_roots, list) or not all(isinstance(u, str) and u.strip() for u in raw_roots):
        raise ValueError("uncertain_roots must be a list of non-empty strings")
    roots = list(dict.fromkeys(u.strip() for u in raw_roots))
    for k, st in claim_status.items():
        if st in ("uncertain", "contested", "missing", "unverified") and k not in roots:
            roots.append(k)

    impacted: List[str] = []
    visited: Set[str] = set()
    q = deque(roots[:64])
    while q and len(impacted) < 256:
        cur = q.popleft()
        for nxt in rev_adj.get(cur, []):
            if nxt not in visited:
                visited.add(nxt)
                impacted.append(nxt)
                q.append(nxt)

    relevance = finite_float(spec, "relevance", 0.8 if not outside else 0.2)
    info_val = finite_float(spec, "expected_info_value", 0.7)
    dec_impact = finite_float(spec, "expected_decision_impact", 0.75)
    uncertainty = finite_float(spec, "uncertainty", 0.8)
    cost = finite_float(spec, "cost", 0.2)
    risk = finite_float(spec, "risk", 0.1)
    for nm, val in (("relevance", relevance), ("expected_info_value", info_val), ("expected_decision_impact", dec_impact), ("uncertainty", uncertainty), ("risk", risk)):
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"{nm} must be in [0.0, 1.0]")
    if cost < 0.0:
        raise ValueError("cost must be >= 0.0")

    priority = round((0.35 * info_val + 0.35 * dec_impact + 0.2 * uncertainty + 0.1 * relevance) - (0.3 * cost + 0.4 * risk), 4)
    competing = spec.get("competing_explanations", [])
    if not isinstance(competing, list) or not all(isinstance(x, str) for x in competing):
        raise ValueError("competing_explanations must be a list of strings")

    gid = opt_str(spec, "gap_id", f"gap_{hashlib.sha256(f'{gtype}:{target_unknown}'.encode('utf-8')).hexdigest()[:10]}")
    rq_text = opt_str(spec, "research_question", f"What evidence resolves {target_unknown} ({gtype})?")

    return {
        "valid": True,
        "gap_id": gid,
        "gap_type": gtype,
        "target_unknown": target_unknown,
        "research_question": rq_text,
        "why_it_matters": opt_str(spec, "why_it_matters", f"Impacts objective decisions across {len(impacted)} dependent claims"),
        "existing_evidence": spec.get("existing_evidence", []),
        "competing_explanations": competing or ["hypothesis_primary", "alternative_confounder"],
        "expected_decision_impact": dec_impact,
        "investigation_requirements": spec.get("investigation_requirements", ["controlled_evidence_check"]),
        "success_criteria": spec.get("success_criteria", ["distinguish_competing_explanations_with_reproducible_evidence"]),
        "resource_estimate": {"cost": cost, "risk": risk, "reversibility": strict_bool(spec, "reversibility", True)},
        "priority_score": priority,
        "uncertain_dependency_roots": roots,
        "impacted_downstream_claims": impacted,
        "dependency_impact_propagated": True,
        "within_authorized_scope": not outside,
        "recommended_external_only": outside,
        "execution_permitted": (not outside) and priority > 0.0,
    }


_MECH_STOP_WORDS = frozenset({"the", "a", "an", "is", "by", "of", "to", "in", "via", "due", "and", "or", "with"})
_MECH_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MECH_STEM_RE = re.compile(r"(?:ingly|edly|ings|ing|ed|es|s)$")


def _mechanism_tokens(text: str) -> Set[str]:
    out: Set[str] = set()
    for raw in _MECH_TOKEN_RE.findall(text.lower()):
        if raw in _MECH_STOP_WORDS:
            continue
        stem = _MECH_STEM_RE.sub("", raw) if len(raw) > 4 else raw
        out.add(stem or raw)
    return out


def _is_paraphrase_mechanism(sig_a: Set[str], sig_b: Set[str]) -> bool:
    if not sig_a or not sig_b:
        return sig_a == sig_b
    if sig_a == sig_b:
        return True
    union = len(sig_a | sig_b)
    inter = len(sig_a & sig_b)
    return min(len(sig_a), len(sig_b)) >= 3 and (inter / max(1, union)) >= 0.75


def evaluate_scientific_hypothesis(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Manage scientific hypotheses, falsification criteria, active paraphrase rejection & discriminating predictions."""
    if not isinstance(spec, dict):
        raise ValueError("hypothesis spec must be a JSON object")
    if any_secret_text(spec):
        return {"valid": False, "hypothesis_id": opt_str(spec, "hypothesis_id", "hyp_1"), "example_only_proof_blocked": True, "error": "secret_rejected"}

    action = opt_str(spec, "action", "evaluate").lower()
    hid = opt_str(spec, "hypothesis_id", "hyp_1")

    if action == "transition":
        cur = req_str(spec, "current_state").upper()
        nxt = req_str(spec, "target_state").upper()
        if cur not in HYPOTHESIS_STATES or nxt not in HYPOTHESIS_STATES:
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "invalid hypothesis lifecycle state"}
        if nxt != cur and nxt not in HYPOTHESIS_TRANSITIONS[cur]:
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": f"illegal_hypothesis_transition:{cur}->{nxt}"}
        contra_ev = spec.get("contradicting_evidence", [])
        if not isinstance(contra_ev, list) or not all(isinstance(x, str) for x in contra_ev):
            raise ValueError("contradicting_evidence must be a list of strings")
        if nxt == "SUPPORTED" and strict_bool(spec, "single_example_only", False):
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "cannot_mark_hypothesis_supported_from_examples_only_without_falsification_testing"}
        if nxt == "SUPPORTED" and not strict_bool(spec, "actively_tested_against_falsification", False):
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "must_actively_test_falsification_conditions_before_supported"}
        if nxt == "SUPPORTED" and contra_ev:
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "cannot_promote_to_supported_with_unresolved_contradicting_evidence"}
        return {"valid": True, "hypothesis_id": hid, "from_state": cur, "lifecycle_state": nxt, "example_only_proof_blocked": True}

    prop = req_str(spec, "proposition")
    mech = req_str(spec, "mechanism")

    state = opt_str(spec, "lifecycle_state", "TESTABLE").upper()
    if state not in HYPOTHESIS_STATES:
        return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": f"invalid lifecycle_state {state!r}"}
    supp_eval = spec.get("supporting_evidence", [])
    contra_eval = spec.get("contradicting_evidence", [])
    if not isinstance(supp_eval, list) or not all(isinstance(x, str) for x in supp_eval):
        raise ValueError("supporting_evidence must be a list of strings")
    if not isinstance(contra_eval, list) or not all(isinstance(x, str) for x in contra_eval):
        raise ValueError("contradicting_evidence must be a list of strings")
    if state == "SUPPORTED" and (strict_bool(spec, "single_example_only", False) or not strict_bool(spec, "actively_tested_against_falsification", False) or bool(contra_eval)):
        return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "cannot_create_or_mark_supported_without_active_falsification_testing_and_no_contradictions"}

    fals = spec.get("falsification_conditions", [])
    preds = spec.get("predicted_consequences", [])
    assumps = spec.get("assumptions", [])
    if not isinstance(fals, list) or not fals or not all(isinstance(x, str) and x.strip() for x in fals):
        return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "non-empty falsification_conditions required"}
    if not isinstance(preds, list) or not all(isinstance(x, str) for x in preds):
        raise ValueError("predicted_consequences must be a list of strings")
    if not isinstance(assumps, list) or not all(isinstance(x, str) for x in assumps):
        raise ValueError("assumptions must be a list of strings")

    # Enforce defensible uncertainty model before numeric info gain
    ig_raw = spec.get("expected_info_gain")
    ig_val: float | None = None
    if ig_raw is not None:
        if not strict_bool(spec, "has_defensible_uncertainty_model", False):
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": "arbitrary_numeric_info_gain_without_defensible_uncertainty_model"}
        ig_val = finite_float(spec, "expected_info_gain", 0.0)
        if ig_val < 0.0:
            raise ValueError("expected_info_gain must be >= 0.0")

    # Check competing mechanisms are genuinely distinct (reject superficial paraphrases)
    competing = spec.get("competing_hypotheses", [])
    if not isinstance(competing, list):
        raise ValueError("competing_hypotheses must be a list")
    mech_sigs: List[Set[str]] = [_mechanism_tokens(mech)]
    comp_ids: List[str] = []
    comp_preds: List[Dict[str, Any]] = []
    for idx, ch in enumerate(competing):
        if not isinstance(ch, dict):
            raise ValueError(f"competing_hypothesis[{idx}] must be an object")
        cid = opt_str(ch, "hypothesis_id", f"alt_{idx + 1}")
        cmech = req_str(ch, "mechanism")
        sig = _mechanism_tokens(cmech)
        if any(_is_paraphrase_mechanism(prev_sig, sig) for prev_sig in mech_sigs):
            return {"valid": False, "hypothesis_id": hid, "example_only_proof_blocked": True, "error": f"superficial_paraphrase_identical_mechanism_rejected:{cid}"}
        mech_sigs.append(sig)
        comp_ids.append(cid)
        c_out = ch.get("predicted_outcomes", {})
        if isinstance(c_out, dict):
            comp_preds.append({"hypothesis_id": cid, "outcomes": c_out})

    # Compute distinguishing observations where primary predicted_outcomes vs competing predicted_outcomes disagree
    prim_out = spec.get("predicted_outcomes", {})
    distinguishing: List[Dict[str, Any]] = []
    if isinstance(prim_out, dict) and comp_preds:
        for obs_name, p_val in prim_out.items():
            diffs = {cp["hypothesis_id"]: cp["outcomes"].get(obs_name) for cp in comp_preds if obs_name in cp["outcomes"] and cp["outcomes"].get(obs_name) != p_val}
            if diffs:
                distinguishing.append({"observable": obs_name, "primary_prediction": p_val, "competing_predictions": diffs})
    else:
        for idx, pc in enumerate(preds):
            distinguishing.append({"observable": f"pred_{idx + 1}", "primary_prediction": pc, "competing_predictions": {}})

    rmodes = spec.get("reasoning_modes", ["abduction", "causal"])
    if not isinstance(rmodes, list) or any(str(m).lower() not in REASONING_MODES for m in rmodes):
        raise ValueError("invalid reasoning_modes entry")

    return {
        "valid": True,
        "hypothesis_id": hid,
        "proposition": prop,
        "scope": opt_str(spec, "scope", "bounded_investigation_scope"),
        "mechanism": mech,
        "lifecycle_state": state,
        "supporting_evidence": supp_eval,
        "contradicting_evidence": contra_eval,
        "assumptions": assumps,
        "predicted_consequences": preds,
        "distinguishing_observations": distinguishing,
        "competing_hypothesis_ids": comp_ids,
        "falsification_conditions": fals,
        "expected_info_gain": round(ig_val, 4) if ig_val is not None else None,
        "confidence_limitations": opt_str(spec, "confidence_limitations", "Evidence-bounded; requires falsification test"),
        "reasoning_modes": [str(m).lower() for m in rmodes],
        "example_only_proof_blocked": True,
    }
