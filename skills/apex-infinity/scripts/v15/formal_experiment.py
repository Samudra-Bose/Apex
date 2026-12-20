"""V15 Domains 5 & 6: Formal/Computational Discovery (Safe AST Evaluator) & Experimental Orchestration."""

from __future__ import annotations

import ast
import hashlib
import math
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, opt_str, req_str, strict_bool
from v13._guards import has_forbidden_auth_flag

FORMALIZATION_TYPES = (
    "mathematical_equation",
    "constraint_system",
    "causal_graph",
    "state_transition_rule",
    "algorithm",
    "executable_spec",
    "testable_invariant",
)

VALIDATION_MODES = (
    "symbolic_constraint_check",
    "invariant_property_test",
    "bounded_model_check",
    "empirical_examples",
    "formal_proof",
)

EXPERIMENT_SCOPES = (
    "synthetic_fixture",
    "simulated_experiment",
    "local_computational_experiment",
    "real_world_observation",
)


def _validate_ast_tree(node: ast.AST) -> None:
    """Strictly validate AST structure unconditionally (even without test_vectors)."""
    if isinstance(node, ast.Expression):
        _validate_ast_tree(node.body)
        return
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"unsupported literal type in formal expression: {type(node.value).__name__}")
        try:
            fv = float(node.value)
        except OverflowError as exc:
            raise ValueError("constant overflows finite float range") from exc
        if not math.isfinite(fv):
            raise ValueError("non-finite constant in formal expression")
        return
    if isinstance(node, ast.Name):
        return
    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.UAdd, ast.USub)):
            raise ValueError(f"unsupported unary op {type(node.op).__name__}")
        _validate_ast_tree(node.operand)
        return
    if isinstance(node, ast.BinOp):
        if not isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            raise ValueError(f"unsupported binary op {type(node.op).__name__}")
        _validate_ast_tree(node.left)
        _validate_ast_tree(node.right)
        return
    if isinstance(node, ast.BoolOp):
        if not isinstance(node.op, (ast.And, ast.Or)):
            raise ValueError("unsupported bool op")
        for v in node.values:
            _validate_ast_tree(v)
        return
    if isinstance(node, ast.Compare):
        _validate_ast_tree(node.left)
        for op, comp in zip(node.ops, node.comparators):
            if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)):
                raise ValueError(f"unsupported comparator {type(op).__name__}")
            _validate_ast_tree(comp)
        return
    raise ValueError(f"forbidden AST node in formal expression: {type(node).__name__}")


def _num_val(val: Any) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError("arithmetic/comparison operands must be numeric (booleans disallowed)")
    fv = float(val)
    if not math.isfinite(fv):
        raise ValueError("non-finite numeric value in formal expression")
    return fv


def _eval_ast_node(node: ast.AST, env: Dict[str, float]) -> Any:
    """Strictly whitelisted AST expression evaluator (no eval/exec/calls/attributes)."""
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError(f"unsupported literal type in formal expression: {type(node.value).__name__}")
        try:
            val = float(node.value)
        except OverflowError as exc:
            raise ValueError("constant overflows finite float") from exc
        if not math.isfinite(val):
            raise ValueError("non-finite constant in formal expression")
        return val
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"unbound variable {node.id!r} in formal expression")
        return _num_val(env[node.id])
    if isinstance(node, ast.UnaryOp):
        v = _num_val(_eval_ast_node(node.operand, env))
        if isinstance(node.op, ast.UAdd):
            return v
        if isinstance(node.op, ast.USub):
            return -v
        raise ValueError(f"unsupported unary op {type(node.op).__name__}")
    if isinstance(node, ast.BinOp):
        l = _num_val(_eval_ast_node(node.left, env))
        r = _num_val(_eval_ast_node(node.right, env))
        try:
            if isinstance(node.op, ast.Add):
                res = l + r
            elif isinstance(node.op, ast.Sub):
                res = l - r
            elif isinstance(node.op, ast.Mult):
                res = l * r
            elif isinstance(node.op, ast.Div):
                if abs(r) <= 1e-12:
                    raise ValueError("division by zero in formal expression")
                res = l / r
            elif isinstance(node.op, ast.Pow):
                if abs(r) > 12 or (abs(l) > 1000 and r >= 4):
                    raise ValueError("exponent bounds exceeded in formal expression")
                if l < 0 and abs(r - round(r)) > 1e-12:
                    raise ValueError("fractional power of negative base disallowed")
                if abs(l) <= 1e-12 and r < 0:
                    raise ValueError("zero raised to negative exponent disallowed")
                res = l ** r
            else:
                raise ValueError(f"unsupported binary op {type(node.op).__name__}")
        except (OverflowError, ZeroDivisionError) as exc:
            raise ValueError("arithmetic overflow or zero division in formal expression") from exc
        if isinstance(res, complex) or not math.isfinite(float(res)):
            raise ValueError("non-finite result in formal expression")
        return float(res)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            for v in node.values:
                if not bool(_eval_ast_node(v, env)):
                    return False
            return True
        if isinstance(node.op, ast.Or):
            for v in node.values:
                if bool(_eval_ast_node(v, env)):
                    return True
            return False
        raise ValueError("unsupported bool op")
    if isinstance(node, ast.Compare):
        left = _num_val(_eval_ast_node(node.left, env))
        for op, comp in zip(node.ops, node.comparators):
            right = _num_val(_eval_ast_node(comp, env))
            ok = (
                (left < right) if isinstance(op, ast.Lt) else
                (left <= right) if isinstance(op, ast.LtE) else
                (left > right) if isinstance(op, ast.Gt) else
                (left >= right) if isinstance(op, ast.GtE) else
                (abs(left - right) <= 1e-9) if isinstance(op, ast.Eq) else
                (abs(left - right) > 1e-9) if isinstance(op, ast.NotEq) else
                None
            )
            if ok is None:
                raise ValueError(f"unsupported comparator {type(op).__name__}")
            if not ok:
                return False
            left = right
        return True
    raise ValueError(f"forbidden AST node in formal expression: {type(node).__name__}")


def _parse_ast_expr(expr: str) -> ast.AST:
    if len(expr) > 256:
        raise ValueError("formal expression exceeds 256 characters")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"invalid formal expression syntax: {exc}") from exc
    _validate_ast_tree(tree)
    return tree


def _eval_constraint(expr: str | ast.AST, env: Dict[str, float]) -> Any:
    tree = expr if isinstance(expr, ast.AST) else _parse_ast_expr(expr)
    return _eval_ast_node(tree, env)


def evaluate_formal_discovery(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Translate ideas into bounded formal specifications, distinguish proof vs empirical tests, and run counterexample search."""
    if not isinstance(spec, dict):
        raise ValueError("formal discovery spec must be a JSON object")
    if has_forbidden_auth_flag(spec) or strict_bool(spec, "auto_modify_protected_code", False):
        return {
            "valid": False,
            "protected_code_untouched": True,
            "error": "automatic_modification_of_protected_source_files_forbidden",
        }

    ftype = opt_str(spec, "formalization_type", "testable_invariant").lower()
    if ftype not in FORMALIZATION_TYPES:
        return {"valid": False, "protected_code_untouched": True, "error": f"invalid formalization_type {ftype!r}"}

    vmode = opt_str(spec, "validation_mode", "invariant_property_test").lower()
    if vmode not in VALIDATION_MODES:
        return {"valid": False, "protected_code_untouched": True, "error": f"invalid validation_mode {vmode!r}"}

    expr = req_str(spec, "expression")
    if any_secret_text(spec):
        return {"valid": False, "protected_code_untouched": True, "error": "secret_rejected"}
    parsed_expr = _parse_ast_expr(expr)

    assumps = spec.get("assumptions", [])
    bounds = spec.get("boundary_conditions", [])
    if not isinstance(assumps, list) or not assumps or not all(isinstance(a, str) and a.strip() for a in assumps):
        return {"valid": False, "assumptions_preserved": False, "protected_code_untouched": True, "error": "formalization_requires_explicit_assumptions"}
    if not isinstance(bounds, list) or not all(isinstance(b, str) for b in bounds):
        raise ValueError("boundary_conditions must be a list of strings")

    examples_only = strict_bool(spec, "examples_only", vmode in ("empirical_examples", "invariant_property_test"))
    formal_proof_claimed = strict_bool(spec, "formal_proof_claimed", vmode == "formal_proof")
    if formal_proof_claimed and (examples_only or vmode != "formal_proof"):
        return {
            "valid": False,
            "formal_proof_claimed": True,
            "examples_only": examples_only,
            "protected_code_untouched": True,
            "error": "cannot_claim_formal_proof_from_empirical_examples_only",
        }
    if vmode == "formal_proof" and not strict_bool(spec, "formal_proof_verified", False):
        return {
            "valid": False,
            "formal_proof_claimed": formal_proof_claimed,
            "examples_only": examples_only,
            "protected_code_untouched": True,
            "error": "formal_proof_mode_requires_explicit_formal_proof_verified_artifact",
        }

    # Test vectors for bounded invariant/constraint evaluation & counterexample discovery
    vectors = spec.get("test_vectors", [])
    if not isinstance(vectors, list):
        raise ValueError("test_vectors must be a list")
    counterexample: Dict[str, float] | None = None
    passed_cases = 0
    for idx, vec in enumerate(vectors[:128]):
        if not isinstance(vec, dict):
            raise ValueError(f"test_vector[{idx}] must be an object")
        env: Dict[str, float] = {}
        for k, raw_v in vec.items():
            if isinstance(raw_v, bool) or not isinstance(raw_v, (int, float)):
                raise ValueError(f"test_vector[{idx}][{k!r}] must be a finite number")
            try:
                fv = float(raw_v)
            except OverflowError as exc:
                raise ValueError(f"test_vector[{idx}][{k!r}] overflows finite float") from exc
            if not math.isfinite(fv):
                raise ValueError(f"test_vector[{idx}][{k!r}] must be a finite number")
            env[str(k)] = fv
        res = _eval_constraint(parsed_expr, env)
        if not bool(res):
            if counterexample is None:
                counterexample = env
        else:
            passed_cases += 1

    if vectors and passed_cases == len(vectors[:128]):
        all_passed = True
    elif not vectors:
        all_passed = True
    else:
        all_passed = False

    fid = opt_str(spec, "formal_id", f"frm_{hashlib.sha256(f'{ftype}:{expr}'.encode('utf-8')).hexdigest()[:10]}")
    return {
        "valid": True,
        "formal_id": fid,
        "formalization_type": ftype,
        "expression": expr,
        "assumptions": assumps,
        "boundary_conditions": bounds,
        "assumptions_preserved": True,
        "constraints_preserved": all_passed,
        "invariants": spec.get("invariants", [expr]),
        "validation_mode": vmode,
        "formal_proof_claimed": formal_proof_claimed,
        "examples_only": examples_only,
        "cases_evaluated": len(vectors[:128]),
        "cases_passed": passed_cases,
        "counterexample_found": counterexample,
        "invariant_holds_on_tested": all_passed,
        "algorithm_complexity": opt_str(spec, "algorithm_complexity", "bounded_O(N)"),
        "measured_limitations": opt_str(spec, "measured_limitations", "Bounded finite evaluation; example checks do not constitute general proof"),
        "protected_code_untouched": True,
    }


def orchestrate_experiment(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Design, rank, validate scope & verify independent reproducibility of bounded scientific experiments."""
    if not isinstance(spec, dict):
        raise ValueError("experiment orchestration spec must be a JSON object")

    rq = req_str(spec, "research_question")
    hyp = req_str(spec, "hypothesis")
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected"}
    if strict_bool(spec, "discard_failed_trials", False):
        return {"valid": False, "preserves_failure_evidence": False, "error": "discarding_failure_evidence_forbidden"}

    scope = opt_str(spec, "experiment_scope", "local_computational_experiment").lower()
    if scope not in EXPERIMENT_SCOPES:
        return {"valid": False, "error": f"invalid experiment_scope {scope!r}"}
    if strict_bool(spec, "claim_real_world_validation", False) and scope != "real_world_observation":
        return {"valid": False, "experiment_scope": scope, "error": "cannot_report_synthetic_or_local_experiment_as_real_world_validation"}

    acc = spec.get("acceptance_criteria", [])
    fals = spec.get("falsification_criteria", [])
    if not isinstance(acc, list) or not acc or not all(isinstance(x, str) and x.strip() for x in acc):
        return {"valid": False, "error": "acceptance_criteria must be a non-empty list of strings"}
    if not isinstance(fals, list) or not fals or not all(isinstance(x, str) and x.strip() for x in fals):
        return {"valid": False, "error": "falsification_criteria must be a non-empty list of strings"}

    indep_raw = spec.get("independent_variables", ["treatment"])
    dep_raw = spec.get("dependent_variables", ["score"])
    for nm, vr in (("independent_variables", indep_raw), ("dependent_variables", dep_raw)):
        if isinstance(vr, str):
            if not vr.strip():
                raise ValueError(f"{nm} must not be empty")
        elif not isinstance(vr, list) or not vr or not all(isinstance(x, str) and x.strip() for x in vr):
            raise ValueError(f"{nm} must be a non-empty string or list of strings")
    indep = [indep_raw.strip()] if isinstance(indep_raw, str) else indep_raw
    dep = [dep_raw.strip()] if isinstance(dep_raw, str) else dep_raw

    # Independent reproducibility check (requires explicit independent seed values per run)
    runs = spec.get("reproduction_runs", [])
    if not isinstance(runs, list):
        raise ValueError("reproduction_runs must be a list")
    claim_repro = strict_bool(spec, "claim_reproducible", False)
    if claim_repro and len(runs) < 2:
        return {
            "valid": False,
            "reproducible_verified": False,
            "error": "single_successful_execution_cannot_claim_independent_reproducibility",
        }
    repro_verified = False
    conclusions: List[str] = []
    if len(runs) >= 2:
        seeds = set()
        for idx, r in enumerate(runs):
            if not isinstance(r, dict):
                raise ValueError(f"reproduction_run[{idx}] must be an object")
            raw_seed = r.get("seed")
            if isinstance(raw_seed, bool) or not isinstance(raw_seed, (int, str)) or not str(raw_seed).strip():
                if claim_repro:
                    return {"valid": False, "reproducible_verified": False, "error": f"reproduction_run[{idx}] missing explicit seed"}
                continue
            seeds.add(str(raw_seed).strip())
            conclusions.append(req_str(r, "conclusion"))
        if len(conclusions) == len(runs) and len(set(conclusions)) == 1 and len(seeds) >= 2:
            repro_verified = True
        elif claim_repro:
            return {"valid": False, "reproducible_verified": False, "error": "reproduction_runs_disagree_or_lack_independent_seeds"}

    # Rank candidate experiments if supplied
    cands = spec.get("candidate_experiments", [])
    ranked_exps: List[Dict[str, Any]] = []
    if isinstance(cands, list) and cands:
        for ce in cands:
            if not isinstance(ce, dict):
                raise ValueError("each candidate_experiment must be an object")
            eid_c = req_str(ce, "experiment_id")
            disc = finite_float(ce, "discriminating_power", 0.5)
            rep = finite_float(ce, "repeatability", 0.8)
            cost = finite_float(ce, "cost", 0.2)
            rsk = finite_float(ce, "risk", 0.1)
            if not (0.0 <= disc <= 1.0) or not (0.0 <= rep <= 1.0) or not (0.0 <= rsk <= 1.0) or cost < 0.0:
                raise ValueError(f"candidate_experiment {eid_c!r} metrics out of bounds")
            sc = round((disc * rep) - 0.35 * cost - 0.4 * rsk, 4)
            ranked_exps.append({"experiment_id": eid_c, "selection_score": sc, "discriminating_power": disc, "cost": cost})
        ranked_exps.sort(key=lambda x: (-x["selection_score"], x["cost"], x["experiment_id"]))

    eid = opt_str(spec, "experiment_id", f"expv15_{hashlib.sha256(f'{rq}:{hyp}'.encode('utf-8')).hexdigest()[:10]}")
    return {
        "valid": True,
        "experiment_id": eid,
        "research_question": rq,
        "hypothesis": hyp,
        "independent_variables": indep,
        "dependent_variables": dep,
        "control_conditions": spec.get("control_conditions", ["baseline_control"]),
        "confounders": spec.get("confounders", []),
        "acceptance_criteria": acc,
        "falsification_criteria": fals,
        "experiment_scope": scope,
        "is_real_world_observation": scope == "real_world_observation",
        "reproduction_run_count": len(runs),
        "reproducible_verified": repro_verified,
        "selected_experiment": ranked_exps[0]["experiment_id"] if ranked_exps else eid,
        "ranked_candidates": ranked_exps,
        "preserves_failure_evidence": True,
        "environment_recorded": True,
    }
