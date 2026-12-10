"""V15 Domain 7: Cross-Domain Structural Synthesis & Honest Novelty Classification (Reusing V12 Abstraction)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, has_secret_text, opt_str, req_str, strict_bool
from v12.abstraction import run_abstraction_engine

NOVELTY_CLASSES = (
    "NEW_TO_APEX",
    "DERIVED_FROM_EXISTING_KNOWLEDGE",
    "CROSS_DOMAIN_TRANSFER_CANDIDATE",
    "INDEPENDENTLY_REPRODUCED",
    "PREVIOUSLY_KNOWN_EXTERNALLY",
    "POTENTIALLY_NOVEL_EXTERNALLY",
    "UNVERIFIED",
)


def evaluate_cross_domain_synthesis(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Perform structural cross-domain mapping (reusing V12 abstraction) + empirical transfer & novelty grading."""
    if not isinstance(spec, dict):
        raise ValueError("cross-domain synthesis spec must be a JSON object")

    src = req_str(spec, "source_domain")
    tgt = req_str(spec, "target_domain")
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected"}

    # Reuse V12 abstraction structural analogy validator rather than duplicating relational mapping checks
    analogy_res = run_abstraction_engine({
        "action": "analogy",
        "source_domain": src,
        "target_domain": tgt,
        "structural_mappings": spec.get("structural_mappings", []),
        "analogy_holds": spec.get("analogy_holds", []),
        "analogy_breaks": spec.get("analogy_breaks", []),
        "shared_mechanism": opt_str(spec, "shared_mechanism", "aligned_causal_structure"),
    })
    if not analogy_res.get("valid", False):
        return {
            "valid": False,
            "source_domain": src,
            "target_domain": tgt,
            "novelty_classification": "UNVERIFIED",
            "local_vs_global_distinguished": True,
            "negative_transfer_detected": False,
            "error": analogy_res.get("error", "structural_analogy_rejected"),
        }

    # Evaluate transfer against baseline & held-out contexts if metrics provided
    base_rate = spec.get("baseline_score")
    trans_rate = spec.get("transfer_score")
    neg_transfer = False
    b = None
    t = None
    if base_rate is not None:
        b = finite_float(spec, "baseline_score", 0.5)
        if not (0.0 <= b <= 1.0):
            raise ValueError("baseline_score must be in [0.0, 1.0]")
    if trans_rate is not None:
        t = finite_float(spec, "transfer_score", 0.5)
        if not (0.0 <= t <= 1.0):
            raise ValueError("transfer_score must be in [0.0, 1.0]")
    if b is not None and t is not None:
        neg_transfer = t < b

    held_out_ctxs = spec.get("held_out_contexts", [])
    if not isinstance(held_out_ctxs, list) or not all(isinstance(x, str) for x in held_out_ctxs):
        raise ValueError("held_out_contexts must be a list of strings")

    # Novelty honesty gate: never equate NEW_TO_APEX (local memory novelty) with POTENTIALLY_NOVEL_EXTERNALLY
    nov = opt_str(spec, "novelty_classification", "CROSS_DOMAIN_TRANSFER_CANDIDATE").upper()
    if nov not in NOVELTY_CLASSES:
        return {"valid": False, "error": f"invalid novelty_classification {nov!r}"}
    if strict_bool(spec, "equate_local_novelty_with_global", False):
        return {
            "valid": False,
            "novelty_classification": nov,
            "local_vs_global_distinguished": False,
            "negative_transfer_detected": neg_transfer,
            "error": "local_memory_novelty_cannot_be_claimed_as_global_human_novelty",
        }
    if nov == "INDEPENDENTLY_REPRODUCED" and not strict_bool(spec, "independently_reproduced", False):
        return {
            "valid": False,
            "novelty_classification": nov,
            "local_vs_global_distinguished": True,
            "negative_transfer_detected": neg_transfer,
            "error": "independently_reproduced_classification_requires_independently_reproduced_flag",
        }
    if nov == "POTENTIALLY_NOVEL_EXTERNALLY":
        ext_checked = strict_bool(spec, "external_novelty_checked", False)
        known_ext = strict_bool(spec, "previously_known_in_literature", False)
        repro = strict_bool(spec, "independently_reproduced", False)
        if known_ext or not (ext_checked and repro):
            return {
                "valid": False,
                "novelty_classification": nov,
                "local_vs_global_distinguished": True,
                "negative_transfer_detected": neg_transfer,
                "error": "external_novelty_claim_requires_prior_art_check_not_known_and_independent_reproduction",
            }
    if neg_transfer:
        nov = "UNVERIFIED"

    sid = opt_str(spec, "synthesis_id", f"syn_{hashlib.sha256(f'{src}->{tgt}'.encode('utf-8')).hexdigest()[:10]}")
    return {
        "valid": True,
        "synthesis_id": sid,
        "source_domain": src,
        "target_domain": tgt,
        "structural_pattern": analogy_res["structural_pattern"],
        "structural_mappings": spec.get("structural_mappings", []),
        "analogy_holds": analogy_res["analogy_holds"],
        "analogy_breaks": analogy_res["analogy_breaks"],
        "testable_implication": opt_str(spec, "testable_implication", "Compare transferred mechanism against target baseline"),
        "baseline_comparison": {"baseline_score": base_rate, "transfer_score": trans_rate} if (base_rate is not None and trans_rate is not None) else None,
        "held_out_contexts": held_out_ctxs,
        "applicability_boundaries": analogy_res["analogy_breaks"],
        "novelty_classification": nov,
        "local_vs_global_distinguished": True,
        "negative_transfer_detected": neg_transfer,
    }
