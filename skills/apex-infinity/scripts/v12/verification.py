"""V12 Phase 10: Formal Reasoning & Verification Fabric with Strict Proof Classifications."""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from v11._common import finite_float, opt_str, req_str, strict_bool

EVIDENCE_CLASSIFICATIONS = (
    "FORMALLY_PROVEN_WITHIN_MODEL",
    "TESTED",
    "INDEPENDENTLY_VERIFIED",
    "EVIDENCE_SUPPORTED",
    "INFERRED",
    "UNVERIFIED",
    "FAILED",
    "BLOCKED",
)


def run_verification_fabric(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate verification contracts, enforce strict proof/empirical boundaries & emit refinement feedback."""
    if not isinstance(spec, dict):
        raise ValueError("verification spec must be a JSON object")
    action = opt_str(spec, "action", "contract_check").lower()
    prog_id = req_str(spec, "program_id")

    if action == "contract_check":
        exp_in = opt_str(spec, "expected_input", "typed_spec")
        exp_out = opt_str(spec, "expected_output", "verified_result")
        ver_method = req_str(spec, "verification_method")
        invariants = spec.get("invariants", [])
        preconditions = spec.get("preconditions", [])
        postconditions = spec.get("postconditions", [])
        fail_conds = spec.get("failure_conditions", [])
        if not isinstance(invariants, list) or not invariants or not all(isinstance(x, str) and x.strip() for x in invariants):
            return {
                "valid": False, "program_id": prog_id, "classification": "BLOCKED",
                "invariants": [], "verification_method": ver_method, "passed": False,
                "error": "nontrivial_verification_contract_requires_explicit_invariants",
            }
        if not isinstance(preconditions, list) or not isinstance(postconditions, list) or not isinstance(fail_conds, list):
            raise ValueError("preconditions, postconditions, and failure_conditions must be lists")

        acc_unc = finite_float(spec, "acceptable_uncertainty", 0.1)
        if not (0.0 <= acc_unc <= 1.0):
            raise ValueError("acceptable_uncertainty must be in [0, 1]")

        pre_ok = strict_bool(spec, "preconditions_satisfied", True)
        inv_ok = strict_bool(spec, "invariants_satisfied", True)
        post_ok = strict_bool(spec, "postconditions_satisfied", True)
        tests_ok = strict_bool(spec, "assertions_passed", True)
        req_cls = opt_str(spec, "requested_classification", "TESTED").upper()
        if req_cls not in EVIDENCE_CLASSIFICATIONS:
            return {"valid": False, "error": f"invalid requested_classification: {req_cls!r}"}

        err_msg = ""
        if strict_bool(spec, "blocked", False) or req_cls == "BLOCKED":
            cls = "BLOCKED"
            passed = False
            err_msg = "verification_blocked"
        elif not (pre_ok and inv_ok and post_ok and tests_ok) or req_cls == "FAILED":
            cls = "FAILED"
            passed = False
            err_msg = "verification_failed"
        elif req_cls in ("UNVERIFIED", "INFERRED"):
            cls = req_cls
            passed = False
            err_msg = "unverified_or_inferred_classification_cannot_pass"
        elif req_cls == "FORMALLY_PROVEN_WITHIN_MODEL":
            model_bounded = strict_bool(spec, "formal_model_bounded", False)
            unrestricted = strict_bool(spec, "claims_unrestricted_correctness", False)
            vm_low = ver_method.lower()
            empirical_only_method = any(k in vm_low for k in ("unit_test", "empirical", "pytest", "jest")) or vm_low in ("test", "tests")
            has_formal_method = any(k in vm_low for k in ("formal", "proof", "smt", "solver", "model_check", "invariant_proof"))
            if not model_bounded or unrestricted or (empirical_only_method and not has_formal_method):
                return {
                    "valid": False,
                    "program_id": prog_id,
                    "classification": "TESTED",
                    "invariants": invariants,
                    "verification_method": ver_method,
                    "passed": False,
                    "distinguishes_empirical_from_proof": True,
                    "error": "empirical_tests_cannot_claim_unrestricted_or_formal_proof",
                }
            cls = "FORMALLY_PROVEN_WITHIN_MODEL"
            passed = True
        elif req_cls == "INDEPENDENTLY_VERIFIED":
            prod_id = opt_str(spec, "producer_id", "primary")
            ver_id = opt_str(spec, "verifier_id", prod_id)
            if not ver_id or ver_id == prod_id:
                return {
                    "valid": False,
                    "program_id": prog_id,
                    "classification": "TESTED",
                    "invariants": invariants,
                    "verification_method": ver_method,
                    "passed": False,
                    "error": "independent_verification_requires_distinct_verifier",
                }
            cls = "INDEPENDENTLY_VERIFIED"
            passed = True
        else:
            cls = req_cls
            passed = True

        feedback = None
        if cls in ("FAILED", "BLOCKED"):
            violated = [
                nm for nm, ok in (("precondition", pre_ok), ("invariant", inv_ok), ("postcondition", post_ok), ("assertions", tests_ok))
                if not ok
            ]
            ce = opt_str(spec, "counterexample", f"failed_checks:{','.join(violated) or cls.lower()}")
            feedback = {
                "counterexample_id": hashlib.sha256(f"{prog_id}|{ce}".encode("utf-8")).hexdigest()[:12],
                "counterexample": ce,
                "violated_clauses": violated,
                "route_to_representation_refinement": True,
                "route_to_strategy_refinement": True,
                "rerun_unchanged_blocked": True,
            }

        out: Dict[str, Any] = {
            "valid": passed,
            "program_id": prog_id,
            "classification": cls,
            "expected_input": exp_in,
            "expected_output": exp_out,
            "invariants": invariants,
            "preconditions": preconditions,
            "postconditions": postconditions,
            "failure_conditions": fail_conds,
            "verification_method": ver_method,
            "acceptable_uncertainty": round(acc_unc, 4),
            "passed": passed,
            "counterexample_feedback": feedback,
            "distinguishes_empirical_from_proof": True,
        }
        if err_msg:
            out["error"] = err_msg
        return out

    return {"valid": False, "error": f"unsupported verification action: {action!r}"}
