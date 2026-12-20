"""V12 Phase 6: Adaptive Abstraction, Structural Analogy & Transfer Validation Engine."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from v11._common import finite_float, opt_str, req_str, strict_bool

UNIVERSAL_OVERCLAIM_RE = re.compile(r"\b(?:always|everywhere|universal|all\s+domains|all\s+problems|100%)\b", re.IGNORECASE)


def run_abstraction_engine(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Run Concrete->Structural->Abstract pipeline, structural analogy checks, or held-out transfer validation."""
    if not isinstance(spec, dict):
        raise ValueError("abstraction spec must be a JSON object")
    action = opt_str(spec, "action", "pipeline").lower()

    if action == "pipeline":
        concrete = req_str(spec, "concrete_case")
        pattern = req_str(spec, "structural_pattern")
        abstraction = req_str(spec, "candidate_abstraction")
        app_conds = spec.get("applicability_conditions", [])
        if not isinstance(app_conds, list) or not app_conds or not all(isinstance(x, str) and x.strip() for x in app_conds):
            return {"valid": False, "error": "applicability_conditions must be a non-empty list of strings", "concrete_case": concrete, "structural_pattern": pattern, "candidate_abstraction": abstraction, "applicability_conditions": [], "validated": False}
        relations = spec.get("structural_relations", [])
        if not isinstance(relations, list) or len(relations) < 1:
            return {"valid": False, "error": "structural_abstraction_requires_relational_or_causal_pattern", "concrete_case": concrete, "structural_pattern": pattern, "candidate_abstraction": abstraction, "applicability_conditions": app_conds, "validated": False}

        held_out_domains = int(finite_float(spec, "held_out_domains_verified", 0))
        claims_universal = bool(UNIVERSAL_OVERCLAIM_RE.search(abstraction)) or any(UNIVERSAL_OVERCLAIM_RE.search(a) for a in app_conds)
        if claims_universal and held_out_domains < 3:
            return {
                "valid": False,
                "rejected_universal_overclaim": True,
                "error": "unsupported_universal_principle_rejected_without_multi_domain_held_out_evidence",
                "concrete_case": concrete,
                "structural_pattern": pattern,
                "candidate_abstraction": abstraction,
                "applicability_conditions": app_conds,
                "validated": False,
            }

        validated = strict_bool(spec, "validated", False)
        return {
            "valid": True,
            "levels": {"concrete": concrete, "structural": pattern, "abstract": abstraction},
            "concrete_case": concrete,
            "structural_pattern": pattern,
            "candidate_abstraction": abstraction,
            "applicability_conditions": app_conds,
            "structural_relations_count": len(relations),
            "held_out_domains_verified": held_out_domains,
            "validated": validated,
            "rejected_universal_overclaim": False,
        }

    if action == "analogy":
        src_domain = req_str(spec, "source_domain")
        tgt_domain = req_str(spec, "target_domain")
        rel_maps = spec.get("structural_mappings", [])
        holds = spec.get("analogy_holds", [])
        breaks = spec.get("analogy_breaks", [])
        if not isinstance(rel_maps, list) or not isinstance(holds, list) or not isinstance(breaks, list):
            raise ValueError("structural_mappings, analogy_holds, and analogy_breaks must be lists")

        # Require structural relational mappings (at least 2 aligned causal/constraint/role mappings) and explicit breaks
        valid_maps = [m for m in rel_maps if isinstance(m, dict) and str(m.get("source_role", "")).strip() and str(m.get("target_role", "")).strip() and str(m.get("relation", "")).strip()]
        if len(valid_maps) < 2:
            return {
                "valid": False,
                "error": "superficial_word_analogy_rejected_requires_structural_relational_mappings",
                "concrete_case": f"{src_domain}->{tgt_domain}",
                "structural_pattern": "insufficient_relational_alignment",
                "candidate_abstraction": "",
                "applicability_conditions": [],
                "validated": False,
            }
        if not breaks or not all(isinstance(b, str) and b.strip() for b in breaks):
            return {
                "valid": False,
                "error": "structural_analogy_requires_explicit_breaking_boundaries",
                "concrete_case": f"{src_domain}->{tgt_domain}",
                "structural_pattern": f"{len(valid_maps)}_relational_mappings",
                "candidate_abstraction": opt_str(spec, "shared_mechanism", ""),
                "applicability_conditions": holds,
                "validated": False,
            }
        shared_mech = opt_str(spec, "shared_mechanism", f"{len(valid_maps)}_aligned_relations")
        return {
            "valid": True,
            "source_domain": src_domain,
            "target_domain": tgt_domain,
            "concrete_case": f"{src_domain} -> {tgt_domain}",
            "structural_pattern": shared_mech,
            "candidate_abstraction": opt_str(spec, "candidate_abstraction", shared_mech),
            "applicability_conditions": holds if holds else [f"valid_within_{len(valid_maps)}_mapped_relations"],
            "structural_mappings_count": len(valid_maps),
            "analogy_holds": holds,
            "analogy_breaks": breaks,
            "validated": True,
            "proof_status": "hypothesis_only_requires_target_verification",
        }

    if action == "transfer_validate":
        abstraction = req_str(spec, "candidate_abstraction")
        source_ctx = req_str(spec, "source_context")
        trials = spec.get("held_out_trials", [])
        if not isinstance(trials, list) or not trials:
            raise ValueError("held_out_trials must be a non-empty list")

        deltas: List[float] = []
        failed_domains: List[str] = []
        passed_domains: List[str] = []
        constraint_failures: List[str] = []

        for t in trials:
            if not isinstance(t, dict):
                raise ValueError("each held_out_trial must be an object")
            dom = req_str(t, "domain")
            base_s = finite_float(t, "baseline_score", 0.5)
            tran_s = finite_float(t, "transfer_score", 0.5)
            c_ok = strict_bool(t, "constraints_preserved", True)
            delta = tran_s - base_s
            deltas.append(delta)
            if not c_ok or delta < 0.0:
                if not c_ok:
                    constraint_failures.append(dom)
                failed_domains.append(dom)
            else:
                passed_domains.append(dom)

        mean_delta = round(sum(deltas) / len(deltas), 4)
        neg_transfer = len(constraint_failures) > 0 or len(failed_domains) > 0 or mean_delta < 0.0
        ok = not neg_transfer and len(passed_domains) > 0
        return {
            "valid": ok,
            "concrete_case": source_ctx,
            "structural_pattern": f"tested_across_{len(trials)}_held_out_contexts",
            "candidate_abstraction": abstraction,
            "applicability_conditions": [f"transferred_to:{d}" for d in passed_domains] or ["none_verified"],
            "validated": ok,
            "transfer_success": ok,
            "mean_performance_delta": mean_delta,
            "passed_domains": passed_domains,
            "failed_domains": failed_domains,
            "constraint_violations": constraint_failures,
            "negative_transfer_detected": neg_transfer,
            "applicability_boundary": {"excludes_domains": failed_domains},
        }

    return {"valid": False, "error": f"unsupported abstraction action: {action!r}"}
