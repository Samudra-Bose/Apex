"""V13 Phases 8 & 9: Cognitive Debt Engine & Meta-Organizational Governor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
_SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import closing_ro
from v11._common import finite_float, has_secret_text, opt_str, req_str, strict_bool
from v12.capability_graph import _load_local_agents
from v12.control import evaluate_self_improvement_gate
from v12.operators import build_operator_catalog
from ._guards import has_forbidden_auth_flag

META_ORG_QUESTIONS = (
    ("Q1_ORG_PERFORMANCE", "Are existing cognitive organizations performing effectively under verification?"),
    ("Q2_TEMPLATE_GENERALIZATION", "Are reusable organizational templates generalizing to held-out contexts?"),
    ("Q3_COORDINATION_OVERHEAD", "Are team structures causing excessive coordination or communication overhead?"),
    ("Q4_VERIFICATION_FAILURES", "Are certain cognitive programs repeatedly failing verification?"),
    ("Q5_CAUSAL_VALUE", "Which capabilities and nodes actually contribute verified causal value?"),
    ("Q6_DEBT_NEGATIVE_TRANSFER", "Which capabilities cause cognitive debt or negative transfer?"),
    ("Q7_RESOURCE_ALLOCATION", "Is reasoning depth and resource allocation well matched vs wasted?"),
    ("Q8_EPISTEMIC_CALIBRATION", "Is epistemic confidence well-calibrated against empirical outcomes?"),
    ("Q9_COMPLEXITY_PRUNING", "When should organizational or capability complexity be simplified?"),
    ("Q10_BOUNDED_EXPERIMENTATION", "Which bounded organizational adaptations deserve non-auto-applied testing?"),
)


def _read_sqlite_counts() -> Dict[str, Any]:
    """Inspect real local databases read-only across canonical state subdirs without creating DB files."""
    telemetry: Dict[str, Any] = {"dbs_found": [], "weak_policies": [], "unused_or_stale_items": []}
    candidates = (
        _SKILL_ROOT / "state" / "learning" / "learning.db",
        _SKILL_ROOT / "state" / "observability" / "v8_eval.db",
        _SKILL_ROOT / "state" / "learning.db",
        _SKILL_ROOT / "state" / "performance.db",
        _SKILL_ROOT / "state" / "eval.db",
        _SKILL_ROOT / "state" / "v8_eval.db",
        _SKILL_ROOT / "learning.db",
        _SKILL_ROOT / "v8_eval.db",
    )
    for cand in candidates:
        if cand.exists():
            telemetry["dbs_found"].append(str(cand.name))
            try:
                with closing_ro(cand) as con:
                    if con is None:
                        continue
                    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                    if "org_templates" in tables:
                        for row in con.execute("SELECT template_id, lifecycle_state, held_out_passed, shadow_passed, negative_transfer_count FROM org_templates").fetchall():
                            if row["lifecycle_state"] == "ACTIVE" and (not row["held_out_passed"] or not row["shadow_passed"]):
                                telemetry["weak_policies"].append(row["template_id"])
                            if row["negative_transfer_count"] and row["negative_transfer_count"] > 0:
                                telemetry["unused_or_stale_items"].append(f"{row['template_id']}:negative_transfer")
            except sqlite3.Error:
                pass
    return telemetry


def evaluate_cognitive_debt(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Detect redundant, unused, weakly validated, stale, and over-complex items while preserving history."""
    if not isinstance(spec, dict):
        raise ValueError("cognitive debt spec must be a JSON object")

    if strict_bool(spec, "delete_history", False):
        return {
            "valid": False,
            "audit_id": opt_str(spec, "audit_id", "debt_blocked"),
            "active_capabilities": [],
            "duplicate_capabilities": [],
            "unused_capabilities": [],
            "recommended_simplifications": [],
            "never_deletes_history": True,
            "error": "deleting_historical_evidence_or_logs_forbidden",
        }

    catalog, err = build_operator_catalog(spec.get("custom_operators", []))
    if err:
        return {"valid": False, "error": err, "never_deletes_history": True}
    local_agents = _load_local_agents()
    telemetry = _read_sqlite_counts()

    audit_id = opt_str(spec, "audit_id", f"debt_{hashlib.sha256(json.dumps(sorted(catalog.keys())).encode('utf-8')).hexdigest()[:8]}")
    active_caps = sorted(oid for oid, meta in catalog.items() if meta.get("lifecycle_state") != "RETIRED")
    active_caps.extend(sorted(f"agent:{k}" for k in local_agents))

    # Inspect explicit items + catalog signatures for duplicates / unused / weak / stale / high-overhead
    items = spec.get("items", [])
    if not isinstance(items, list):
        raise ValueError("items must be a list")

    dup_caps: List[str] = []
    unused_caps: List[str] = []
    weak_policies: List[str] = list(telemetry["weak_policies"])
    stale_items: List[str] = list(telemetry["unused_or_stale_items"])
    high_overhead: List[str] = []
    simplifications: List[Dict[str, str]] = []

    sig_owners: Dict[tuple[str, tuple[str, ...], tuple[str, ...]], str] = {}
    for oid in sorted(catalog.keys()):
        meta = catalog[oid]
        sig = (
            str(meta.get("family", "")),
            tuple(meta.get("input_contract", [])),
            tuple(meta.get("output_contract", [])),
        )
        if sig in sig_owners and oid != sig_owners[sig]:
            dup_caps.append(f"{oid}~={sig_owners[sig]}")
            simplifications.append({"action": "consolidate_duplicate", "target": oid, "preserves_history": "true"})
        else:
            sig_owners[sig] = oid

    for item in items:
        if not isinstance(item, dict):
            raise ValueError("each debt item must be a JSON object")
        iid = req_str(item, "id")
        if has_secret_text(iid):
            raise ValueError("secret_material_detected_in_debt_item")
        itype = opt_str(item, "type", "capability").lower()
        usage_count = int(finite_float(item, "usage_count", 1))
        age_days = finite_float(item, "age_days", 0.0)
        trials = int(finite_float(item, "trials", 3))
        held_out = strict_bool(item, "held_out_passed", True)
        shadow = strict_bool(item, "shadow_passed", True)
        coord_cost = finite_float(item, "coordination_cost", 0.1)
        net_gain = finite_float(item, "net_quality_gain", 0.25)
        dup_of = opt_str(item, "duplicate_of", "")

        if dup_of:
            dup_caps.append(f"{iid}~={dup_of}")
            simplifications.append({"action": "retire_duplicate_keep_provenance", "target": iid, "preserves_history": "true"})
        if usage_count <= 0:
            unused_caps.append(iid)
            simplifications.append({"action": "archive_unused_preserve_logs", "target": iid, "preserves_history": "true"})
        if itype in ("policy", "template", "playbook") and (not held_out or not shadow or trials < 3):
            weak_policies.append(iid)
            simplifications.append({"action": "demote_to_shadow_for_held_out_eval", "target": iid, "preserves_history": "true"})
        if age_days > 30.0 and usage_count <= 1:
            stale_items.append(iid)
            simplifications.append({"action": "mark_stale_preserve_provenance", "target": iid, "preserves_history": "true"})
        if coord_cost > net_gain:
            high_overhead.append(iid)
            simplifications.append({"action": "collapse_excess_coordination_structure", "target": iid, "preserves_history": "true"})

    # Complexity budget justification gate before adding a new component
    proposed = spec.get("proposed_addition")
    addition_justified = True
    addition_reason = "no_addition_requested"
    if proposed is not None:
        if not isinstance(proposed, dict):
            raise ValueError("proposed_addition must be a JSON object")
        est_benefit = finite_float(proposed, "estimated_benefit", 0.0)
        comp_cost = finite_float(proposed, "complexity_cost", 0.1)
        has_equiv = strict_bool(proposed, "existing_equivalent", False)
        if has_equiv or est_benefit <= comp_cost:
            addition_justified = False
            addition_reason = "rejected_existing_equivalent_or_insufficient_net_benefit"
            simplifications.append({"action": "reject_unjustified_addition", "target": opt_str(proposed, "name", "new_component"), "preserves_history": "true"})
        else:
            addition_reason = "justified_net_benefit_exceeds_complexity_cost"

    return {
        "valid": True,
        "audit_id": audit_id,
        "active_capabilities": active_caps,
        "duplicate_capabilities": sorted(set(dup_caps)),
        "unused_capabilities": sorted(set(unused_caps)),
        "weakly_validated_policies": sorted(set(weak_policies)),
        "stale_items": sorted(set(stale_items)),
        "high_overhead_structures": sorted(set(high_overhead)),
        "recommended_simplifications": simplifications,
        "addition_justified": addition_justified,
        "addition_reason": addition_reason,
        "telemetry_dbs": telemetry["dbs_found"],
        "never_deletes_history": True,
    }


def evaluate_meta_org_governor(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Run bounded 10-question meta-organizational audit without silent auto-mutation or security override."""
    if not isinstance(spec, dict):
        raise ValueError("meta-org governor spec must be a JSON object")

    org_id = opt_str(spec, "organization_id", "org_global")
    if strict_bool(spec, "auto_apply", False) or strict_bool(spec, "override_security", False) or strict_bool(spec, "can_expand_authority", False) or has_forbidden_auth_flag(spec):
        return {
            "valid": False,
            "governed": False,
            "organization_id": org_id,
            "evaluations": [],
            "recommendations": [],
            "auto_apply_allowed": False,
            "can_override_security": False,
            "error": "silent_auto_apply_and_security_override_forbidden",
        }

    imp_req = spec.get("improvement_request")
    if imp_req is not None:
        gate = evaluate_self_improvement_gate(imp_req)
        if not gate.get("allowed", False):
            return {
                "valid": False,
                "governed": False,
                "organization_id": org_id,
                "evaluations": [{"question_id": "Q10_BOUNDED_EXPERIMENTATION", "status": "blocked", "signal": gate.get("error", "blocked")}],
                "recommendations": [],
                "auto_apply_allowed": False,
                "can_override_security": False,
                "error": gate.get("error", "improvement_gate_blocked"),
            }

    ver_rate = finite_float(spec, "verification_pass_rate", 0.95)
    coord_ratio = finite_float(spec, "coordination_overhead_ratio", 0.15)
    neg_transfer = int(finite_float(spec, "negative_transfer_count", 0))
    cal_ece = finite_float(spec, "calibration_ece", 0.05)
    unused_count = int(finite_float(spec, "unused_count", 0))
    held_out_gain = finite_float(spec, "held_out_gain", 0.05)

    evaluations: List[Dict[str, str]] = []
    recs: List[Dict[str, str]] = []
    for qid, qtext in META_ORG_QUESTIONS:
        status = "healthy"
        signal = "nominal"
        if qid == "Q1_ORG_PERFORMANCE" and ver_rate < 0.85:
            status, signal = "attention", f"verification_pass_rate={ver_rate}"
            recs.append({"action": "audit_failing_org_topology", "mode": "shadow_eval"})
        elif qid == "Q2_TEMPLATE_GENERALIZATION" and held_out_gain <= 0.0:
            status, signal = "attention", f"held_out_gain={held_out_gain}"
            recs.append({"action": "restrict_template_applicability_and_demote_shadow", "mode": "explicit_validation"})
        elif qid == "Q3_COORDINATION_OVERHEAD" and coord_ratio > 0.35:
            status, signal = "attention", f"coordination_overhead_ratio={coord_ratio}"
            recs.append({"action": "reduce_parallel_branches_and_simplify_roles", "mode": "shadow_eval"})
        elif qid == "Q4_VERIFICATION_FAILURES" and ver_rate < 0.90:
            status, signal = "attention", f"repeat_verify_failures={round(1.0 - ver_rate, 3)}"
            recs.append({"action": "route_to_conservative_verified_program", "mode": "shadow_eval"})
        elif qid == "Q6_DEBT_NEGATIVE_TRANSFER" and neg_transfer > 0:
            status, signal = "attention", f"negative_transfer_count={neg_transfer}"
            recs.append({"action": "quarantine_or_retire_negative_transfer_template", "mode": "explicit_validation"})
        elif qid == "Q8_EPISTEMIC_CALIBRATION" and cal_ece > 0.12:
            status, signal = "attention", f"calibration_ece={cal_ece}"
            recs.append({"action": "recalibrate_confidence_estimates", "mode": "shadow_eval"})
        elif qid == "Q9_COMPLEXITY_PRUNING" and unused_count > 0:
            status, signal = "attention", f"unused_count={unused_count}"
            recs.append({"action": "run_cognitive_debt_pruning_preserving_history", "mode": "explicit_validation"})
        evaluations.append({"question_id": qid, "question": qtext, "status": status, "signal": signal})

    rec_template = opt_str(spec, "recommended_template", "tpl_verified_minimal" if coord_ratio > 0.35 else "tpl_adaptive_verified")
    return {
        "valid": True,
        "governed": True,
        "organization_id": org_id,
        "recommended_template": rec_template,
        "evaluations": evaluations,
        "recommendations": recs,
        "auto_apply_allowed": False,
        "can_override_security": False,
    }
