"""V15 Domains 1 & 2: Unified Typed Knowledge Substrate & Epistemic Knowledge Compiler."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, has_secret_text, opt_str, req_str, strict_bool

KNOWLEDGE_TYPES = ("factual", "scientific", "mathematical", "computational", "procedural", "strategic")
KNOWLEDGE_RELATIONS = (
    "SUPPORTS",
    "CONTRADICTS",
    "DERIVED_FROM",
    "DEPENDS_ON",
    "GENERALIZES",
    "SPECIALIZES",
    "EXPLAINS",
    "PREDICTS",
    "VALIDATED_BY",
    "REPRODUCED_BY",
    "REPLACED_BY",
)
KNOWLEDGE_QUALITY_CLASSES = (
    "raw_information",
    "extracted_claim",
    "evidence_supported_claim",
    "independently_verified_knowledge",
    "formally_established_result",
    "validated_procedure",
    "unverified_candidate",
)
CLAIM_KINDS = ("factual", "inferential", "predictive", "hypothetical")


def evaluate_knowledge_record(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate typed structured knowledge record with relations, provenance & quality classification."""
    if not isinstance(spec, dict):
        raise ValueError("knowledge record spec must be a JSON object")

    prop = req_str(spec, "proposition")
    domain = req_str(spec, "domain")
    prov = req_str(spec, "provenance")
    source = opt_str(spec, "source", prov)
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected"}

    ktype = opt_str(spec, "knowledge_type", "factual").lower()
    if ktype not in KNOWLEDGE_TYPES:
        return {"valid": False, "error": f"invalid knowledge_type {ktype!r}"}

    vclass = opt_str(spec, "verification_classification", "extracted_claim").lower()
    if vclass not in KNOWLEDGE_QUALITY_CLASSES:
        return {"valid": False, "error": f"invalid verification_classification {vclass!r}"}

    # Authoritative source alone never constitutes proof; verified/formal classes always require explicit backing
    auth_only = strict_bool(spec, "authoritative_source_proves_claim", False)
    ind_ver = strict_bool(spec, "independent_verification", False)
    formal_proof = strict_bool(spec, "formal_proof_verified", False)
    if auth_only or strict_bool(spec, "source_is_authoritative", False) and not (ind_ver or formal_proof) and vclass in ("independently_verified_knowledge", "formally_established_result"):
        return {
            "valid": False,
            "authoritative_not_automatic_proof": True,
            "error": "authoritative_source_alone_does_not_establish_verified_or_formal_knowledge",
        }
    if vclass == "independently_verified_knowledge" and not ind_ver:
        return {
            "valid": False,
            "authoritative_not_automatic_proof": True,
            "error": "independently_verified_knowledge_requires_independent_verification",
        }
    if vclass == "formally_established_result" and not formal_proof:
        return {
            "valid": False,
            "authoritative_not_automatic_proof": True,
            "error": "formally_established_result_requires_formal_proof_verified",
        }

    ver = spec.get("version", 1)
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
        raise ValueError("version must be an int >= 1")

    conf_raw = spec.get("confidence")
    conf: float | None = None
    if conf_raw is not None:
        conf = finite_float(spec, "confidence", 0.5)
        if not (0.0 <= conf <= 1.0):
            raise ValueError("confidence must be in [0.0, 1.0]")

    supp = spec.get("supporting_evidence", [])
    contra = spec.get("contradicting_evidence", [])
    assumptions = spec.get("assumptions", [])
    app_conds = spec.get("applicability_conditions", [])
    for nm, val in (
        ("supporting_evidence", supp),
        ("contradicting_evidence", contra),
        ("assumptions", assumptions),
        ("applicability_conditions", app_conds),
    ):
        if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
            raise ValueError(f"{nm} must be a list of strings")
    if any(has_secret_text(x) for x in supp + contra + assumptions + app_conds):
        return {"valid": False, "error": "secret_rejected"}

    raw_rels = spec.get("relations", [])
    if not isinstance(raw_rels, list):
        raise ValueError("relations must be a list")
    relations: List[Dict[str, str]] = []
    for r in raw_rels:
        if not isinstance(r, dict):
            raise ValueError("each knowledge relation must be an object")
        rtype = req_str(r, "relation_type").upper()
        if rtype not in KNOWLEDGE_RELATIONS:
            return {"valid": False, "error": f"invalid knowledge relation {rtype!r}"}
        tgt = req_str(r, "target_id")
        if has_secret_text(tgt):
            return {"valid": False, "error": "secret_rejected"}
        relations.append({"relation_type": rtype, "target_id": tgt})

    rid = opt_str(spec, "record_id", f"kn_{hashlib.sha256(f'{ktype}:{domain}:{prop}'.encode('utf-8')).hexdigest()[:10]}")
    req_rev = opt_str(spec, "review_status", "provisional")
    if req_rev == "validated" and (contra or (not supp and not ind_ver and not formal_proof)):
        return {"valid": False, "error": "cannot_mark_review_status_validated_with_contradictions_or_zero_evidence"}
    rev_status = "contested" if contra else req_rev
    if rev_status not in ("provisional", "under_review", "contested", "validated", "deprecated", "retired"):
        raise ValueError(f"invalid review_status {rev_status!r}")

    return {
        "valid": True,
        "record_id": rid,
        "knowledge_type": ktype,
        "proposition": prop,
        "domain": domain,
        "source": source,
        "provenance": prov,
        "supporting_evidence": supp,
        "contradicting_evidence": contra,
        "assumptions": assumptions,
        "applicability_conditions": app_conds,
        "validity_period": opt_str(spec, "validity_period", "unbounded_unless_shifted"),
        "confidence": round(conf, 4) if conf is not None else None,
        "verification_classification": vclass,
        "version": ver,
        "review_status": rev_status,
        "limitations": opt_str(spec, "limitations", "Bounded to recorded provenance and applicability conditions"),
        "relations": relations,
        "authoritative_not_automatic_proof": True,
        "provenance_preserved": True,
    }


def compile_epistemic_knowledge(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Run SOURCE -> EXTRACTION -> CLAIM ID -> NORMALIZATION -> PROVENANCE -> EVIDENCE -> CONTRADICTION -> ADMISSION."""
    if not isinstance(spec, dict):
        raise ValueError("knowledge compilation spec must be a JSON object")

    src = req_str(spec, "source")
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected"}
    if not strict_bool(spec, "source_accessible", True):
        return {"valid": False, "preserves_uncertainty": True, "preserves_competing_claims": True, "error": "cannot_invent_access_to_unavailable_source"}
    if strict_bool(spec, "drop_uncertainty_on_normalize", False):
        return {"valid": False, "preserves_uncertainty": False, "preserves_competing_claims": True, "error": "removing_uncertainty_during_normalization_forbidden"}
    if strict_bool(spec, "delete_contradicting_claims", False):
        return {"valid": False, "preserves_uncertainty": True, "preserves_competing_claims": False, "error": "silently_deleting_contradicting_claims_forbidden"}

    raw_claims = spec.get("raw_claims", [])
    if not isinstance(raw_claims, list) or not raw_claims:
        raise ValueError("raw_claims must be a non-empty list of claim objects")

    extracted: List[Dict[str, Any]] = []
    # Group by (normalized_key, applicability_signature, claim_kind) so provenance merges preserve condition distinctions
    norm_groups: Dict[tuple[str, str, str], Dict[str, Any]] = {}
    polarity_index: Dict[tuple[str, str], List[Dict[str, Any]]] = {}

    for idx, rc in enumerate(raw_claims):
        if not isinstance(rc, dict):
            raise ValueError(f"raw_claim[{idx}] must be an object")
        meaning = req_str(rc, "meaning")
        if has_secret_text(meaning):
            return {"valid": False, "error": "secret_rejected"}
        ckind = opt_str(rc, "claim_type", "factual").lower()
        if ckind not in CLAIM_KINDS:
            raise ValueError(f"invalid claim_type {ckind!r}")
        prov = opt_str(rc, "provenance", f"{src}#item_{idx + 1}")
        loc = opt_str(rc, "source_location", f"line:{idx + 1}")
        ts_rel = opt_str(rc, "time_relevance", "current")
        cond = opt_str(rc, "condition", "general")
        unc = opt_str(rc, "uncertainty", "")
        polarity = opt_str(rc, "polarity", "asserted").lower()
        if polarity not in ("asserted", "negated"):
            raise ValueError(f"invalid polarity {polarity!r}")
        assumps = rc.get("assumptions", [])
        if not isinstance(assumps, list) or not all(isinstance(a, str) for a in assumps):
            raise ValueError("claim assumptions must be a list of strings")

        canonical_key = opt_str(rc, "canonical_key", " ".join(meaning.lower().split()))
        item = {
            "claim_id": opt_str(rc, "claim_id", f"clm_{idx + 1}"),
            "canonical_key": canonical_key,
            "meaning": meaning,
            "claim_type": ckind,
            "provenance": prov,
            "source_location": loc,
            "time_relevance": ts_rel,
            "condition": cond,
            "polarity": polarity,
            "assumptions": assumps,
            "uncertainty": unc or ("unverified_inference" if ckind != "factual" else "bounded_to_source"),
            "independent_evidence": strict_bool(rc, "independent_evidence", False),
        }
        extracted.append(item)

        grp_key = (canonical_key, cond.lower(), polarity)
        if grp_key not in norm_groups:
            norm_groups[grp_key] = {
                "canonical_key": canonical_key,
                "representative_meaning": meaning,
                "condition": cond,
                "polarity": polarity,
                "claim_types": [ckind],
                "provenances": [prov],
                "source_locations": [loc],
                "time_relevances": [ts_rel],
                "uncertainties": [item["uncertainty"]],
                "uncertainty_preserved": item["uncertainty"],
                "assumptions": list(assumps),
            }
        else:
            g = norm_groups[grp_key]
            if prov not in g["provenances"]:
                g["provenances"].append(prov)
            if loc not in g["source_locations"]:
                g["source_locations"].append(loc)
            if ckind not in g["claim_types"]:
                g["claim_types"].append(ckind)
            if ts_rel not in g["time_relevances"]:
                g["time_relevances"].append(ts_rel)
            if item["uncertainty"] not in g["uncertainties"]:
                g["uncertainties"].append(item["uncertainty"])
                g["uncertainty_preserved"] = "; ".join(g["uncertainties"])
            for a in assumps:
                if a not in g["assumptions"]:
                    g["assumptions"].append(a)

        polarity_index.setdefault((canonical_key, cond.lower()), []).append(item)

    contradictions: List[Dict[str, Any]] = []
    for (ckey, ccond), items in polarity_index.items():
        pols = {x["polarity"] for x in items}
        if len(pols) > 1:
            contradictions.append({
                "canonical_key": ckey,
                "condition": ccond,
                "contradiction_type": "genuine_overlapping_condition_conflict",
                "competing_claims": [{"claim_id": x["claim_id"], "polarity": x["polarity"], "provenance": x["provenance"], "time_relevance": x["time_relevance"]} for x in items],
                "resolution_status": "unresolved_competing_claims_preserved",
            })

    # Detect apparent contradictions (same canonical_key across different conditions)
    by_topic: Dict[str, List[Dict[str, Any]]] = {}
    for x in extracted:
        by_topic.setdefault(x["canonical_key"], []).append(x)
    for ckey, items in by_topic.items():
        conds = {x["condition"].lower() for x in items}
        pols = {x["polarity"] for x in items}
        if len(pols) > 1 and len(conds) > 1 and not any(c["canonical_key"] == ckey for c in contradictions):
            contradictions.append({
                "canonical_key": ckey,
                "condition": "distinct_conditions",
                "contradiction_type": "apparent_condition_dependent_difference",
                "competing_claims": [{"claim_id": x["claim_id"], "polarity": x["polarity"], "condition": x["condition"], "provenance": x["provenance"]} for x in items],
                "resolution_status": "contextualized_by_condition",
            })

    has_unresolved = any(c["contradiction_type"] == "genuine_overlapping_condition_conflict" for c in contradictions)
    ind_cnt = sum(1 for x in extracted if x["independent_evidence"])
    admission = "contested_hold_competing" if has_unresolved else ("admitted_provisional" if ind_cnt >= 1 else "candidate_extracted_unverified")

    cid = opt_str(spec, "compilation_id", f"cmp_{hashlib.sha256(src.encode('utf-8')).hexdigest()[:10]}")
    return {
        "valid": True,
        "compilation_id": cid,
        "source": src,
        "pipeline_stages": [
            "SOURCE", "EXTRACTION", "CLAIM_IDENTIFICATION", "NORMALIZATION",
            "PROVENANCE", "EVIDENCE_ASSESSMENT", "CONTRADICTION_ANALYSIS", "KNOWLEDGE_ADMISSION",
        ],
        "extracted_claims": extracted,
        "normalized_claims": list(norm_groups.values()),
        "conflicts_detected": contradictions,
        "unresolved_contradictions": [c for c in contradictions if c["contradiction_type"] == "genuine_overlapping_condition_conflict"],
        "preserves_uncertainty": True,
        "preserves_competing_claims": True,
        "provenance_preserved": True,
        "authoritative_not_automatic_proof": True,
        "admission_status": admission,
    }
