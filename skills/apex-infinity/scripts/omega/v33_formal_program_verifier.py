"""V33 AION Pillar III — Formal CEGIS Contract Verification, Adversarial Mutation & Invariant Gate.

Reuses V31 SystematicConstraintSolver (DPLL SAT/UNSAT), V29 ProcessIsolatedSandbox
(python3 -I -S OS-rlimited subprocess), and Pillar I Tarjan SCC cycle detection.
All outputs strictly set `is_authorization_grant = False`.
"""
from __future__ import annotations

import ast
import copy
import json
import math
import subprocess
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .asdvif_causal_math_world import ProcessIsolatedSandbox
from .gpsdf_synthesis_proof import SandboxViolation, _validate_sandbox_ast
from .v31_neuro_symbolic_reasoner import SystematicConstraintSolver
from .v33_code_world_model import SpectralRepoAnalyzer


class SymbolicContractVerifier:
    """AST static invariant analyzer + DPLL CNF contract verifier."""

    @staticmethod
    def verify_source(
        source_code: str,
        *,
        cnf_obligations: Optional[Sequence[Sequence[str | int]]] = None,
    ) -> Dict[str, Any]:
        dead_branches: List[Dict[str, Any]] = []
        contradictory_guards: List[Dict[str, Any]] = []
        missing_fail_closed: List[str] = []

        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            return {
                "verified": False,
                "status": "SYNTAX_ERROR",
                "error": str(exc),
                "is_authorization_grant": False,
            }

        for node in ast.walk(tree):
            # Detect dead code statements after unconditional return/raise inside blocks
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.If, ast.While, ast.For)):
                body = getattr(node, "body", [])
                terminated = False
                for stmt in body:
                    if terminated:
                        dead_branches.append({"kind": "post_terminator", "line": int(stmt.lineno)})
                        break
                    if isinstance(stmt, (ast.Return, ast.Raise)):
                        terminated = True

            # Detect constant False / literal x and not x guards
            if isinstance(node, ast.If):
                if isinstance(node.test, ast.Constant) and node.test.value is False:
                    dead_branches.append({"kind": "if_false_guard", "line": int(node.lineno)})
                if isinstance(node.test, ast.BoolOp) and isinstance(node.test.op, ast.And):
                    pos: set[str] = set()
                    neg: set[str] = set()
                    for val in node.test.values:
                        if isinstance(val, ast.Name):
                            pos.add(val.id)
                        elif isinstance(val, ast.UnaryOp) and isinstance(val.op, ast.Not) and isinstance(val.operand, ast.Name):
                            neg.add(val.operand.id)
                    both = sorted(pos & neg)
                    if both:
                        contradictory_guards.append({"vars": both, "line": int(node.lineno)})

            # Check bare except pass (non-fail-closed exception swallowing)
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    missing_fail_closed.append(f"silent_except_pass:line_{node.lineno}")

        sat_res = SystematicConstraintSolver.solve_cnf(cnf_obligations or ())
        cnf_ok = sat_res.get("status") == "SAT"
        passed = cnf_ok and not dead_branches and not contradictory_guards and not missing_fail_closed
        return {
            "verified": bool(passed),
            "status": "VERIFIED" if passed else ("CONTRACT_UNSAT" if not cnf_ok else "STATIC_INVARIANT_VIOLATION"),
            "cnf_result": sat_res,
            "dead_branches": dead_branches,
            "contradictory_guards": contradictory_guards,
            "missing_fail_closed": missing_fail_closed,
            "is_authorization_grant": False,
        }


class CEGISPropertyOracle:
    """Process-isolated CEGIS oracle with automatic delta-shrunk counterexamples."""

    def __init__(self, *, timeout_s: float = 2.0) -> None:
        self.sandbox = ProcessIsolatedSandbox(timeout_s=timeout_s)

    @staticmethod
    def _default_scalar_adversaries() -> List[Tuple[Any, ...]]:
        return [(0,), (1,), (-1,), (2,), (-10,), (1000000,), (-1000000,)]

    def check_function(
        self,
        *,
        source_code: str,
        fn_name: str,
        property_kind: str = "non_exception",
        inputs: Optional[List[Tuple[Any, ...]]] = None,
        authorized: bool = False,
    ) -> Dict[str, Any]:
        if authorized is not True:
            return {
                "passed": False,
                "status": "REFUSED_UNAUTHORIZED",
                "is_authorization_grant": False,
            }

        if inputs is None:
            probes = self._default_scalar_adversaries()
        else:
            # Augment caller inputs with synthesized adversarial scalar boundaries when single-scalar ints appear
            probes = list(inputs)
            if probes and len(probes[0]) == 1 and isinstance(probes[0][0], (int, float)):
                seen = set(probes)
                for adv in self._default_scalar_adversaries():
                    if adv not in seen:
                        probes.append(adv)
                        seen.add(adv)
        # Run each probe individually via isolated sandbox to isolate exact failing counterexample
        failing_input: Optional[Tuple[Any, ...]] = None
        violation_reason = ""
        outputs: List[Tuple[Tuple[Any, ...], Any]] = []

        for inp in probes:
            try:
                res = self.sandbox.execute(
                    source_code=source_code,
                    fn_name=fn_name,
                    inputs=[inp],
                    authorized=True,
                )
                out_val = res["outputs"][0]
                outputs.append((inp, out_val))
                if isinstance(out_val, (int, float)) and not isinstance(out_val, bool) and not math.isfinite(float(out_val)):
                    failing_input = inp
                    violation_reason = f"non_finite_output:{out_val}"
                    break
                if property_kind == "non_negative" and isinstance(out_val, (int, float)) and out_val < 0:
                    failing_input = inp
                    violation_reason = f"negative_output:{out_val}"
                    break
                if property_kind == "idempotent":
                    res2 = self.sandbox.execute(
                        source_code=source_code,
                        fn_name=fn_name,
                        inputs=[(out_val,)],
                        authorized=True,
                    )
                    if res2["outputs"][0] != out_val:
                        failing_input = inp
                        violation_reason = f"not_idempotent:f({inp})={out_val},f({out_val})={res2['outputs'][0]}"
                        break
            except (RuntimeError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
                failing_input = inp
                violation_reason = f"sandbox_exception:{exc}"
                break

        if failing_input is None and property_kind == "monotonic_non_decreasing":
            scalar_pairs = [
                (inp[0], out) for inp, out in outputs
                if len(inp) == 1 and isinstance(inp[0], (int, float)) and isinstance(out, (int, float))
                and math.isfinite(float(inp[0])) and math.isfinite(float(out))
            ]
            scalar_pairs.sort(key=lambda pair: pair[0])
            for idx in range(len(scalar_pairs) - 1):
                x1, y1 = scalar_pairs[idx]
                x2, y2 = scalar_pairs[idx + 1]
                if x2 > x1 and y2 < y1:
                    failing_input = (x2,)
                    violation_reason = f"monotonicity_violated:f({x1})={y1}>f({x2})={y2}"
                    break

        if failing_input is None:
            return {
                "passed": True,
                "status": "CEGIS_PROPERTIES_VERIFIED",
                "probes_checked": len(outputs),
                "counterexample_certificate": None,
                "is_authorization_grant": False,
            }

        # Deterministic delta-shrinking on integer single-argument counterexamples
        shrunk = failing_input
        if len(failing_input) == 1 and isinstance(failing_input[0], int) and property_kind in ("non_exception", "non_negative", "idempotent"):
            val = failing_input[0]
            if val != 0:
                step_candidates = [0, 1 if val > 0 else -1, val // 2]
                for cand_x in step_candidates:
                    try:
                        r_test = self.sandbox.execute(
                            source_code=source_code,
                            fn_name=fn_name,
                            inputs=[(cand_x,)],
                            authorized=True,
                        )
                        out_c = r_test["outputs"][0]
                        if property_kind == "non_negative" and isinstance(out_c, (int, float)) and (not math.isfinite(float(out_c)) or out_c < 0):
                            shrunk = (cand_x,)
                            break
                        if property_kind == "idempotent":
                            r_test2 = self.sandbox.execute(
                                source_code=source_code,
                                fn_name=fn_name,
                                inputs=[(out_c,)],
                                authorized=True,
                            )
                            if r_test2["outputs"][0] != out_c:
                                shrunk = (cand_x,)
                                break
                    except (RuntimeError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, OSError, subprocess.SubprocessError, json.JSONDecodeError):
                        shrunk = (cand_x,)
                        break

        return {
            "passed": False,
            "status": "COUNTEREXAMPLE_FOUND",
            "probes_checked": len(outputs),
            "counterexample_certificate": {
                "original_input": list(failing_input),
                "minimized_input": list(shrunk),
                "violated_property": property_kind,
                "detail": violation_reason,
            },
            "is_authorization_grant": False,
        }


class _ASTOperatorMutator(ast.NodeTransformer):
    """Mutates exactly the Nth eligible comparison/boolean/arithmetic operator."""

    def __init__(self, target_index: int) -> None:
        self.target_index = target_index
        self.count = 0
        self.mutated_desc = ""

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        if node.ops:
            op = node.ops[0]
            swap = {
                ast.Eq: ast.NotEq,
                ast.NotEq: ast.Eq,
                ast.Lt: ast.LtE,
                ast.LtE: ast.Lt,
                ast.Gt: ast.GtE,
                ast.GtE: ast.Gt,
            }.get(type(op))
            if swap is not None:
                if self.count == self.target_index:
                    self.mutated_desc = f"compare:{type(op).__name__}->{swap.__name__}:line_{node.lineno}"
                    node.ops[0] = swap()
                self.count += 1
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        swap = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv}.get(type(node.op))
        if swap is not None:
            if self.count == self.target_index:
                self.mutated_desc = f"binop:{type(node.op).__name__}->{swap.__name__}:line_{node.lineno}"
                node.op = swap()
            self.count += 1
        return node


class PatchAssuranceGate:
    """Verifies candidate patches for import cycles, API compatibility & AST mutation kill score."""

    @staticmethod
    def _public_signatures(source_code: str) -> Dict[str, Tuple[str, ...]]:
        sigs: Dict[str, Tuple[str, ...]] = {}
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return {"__syntax_error__": ()}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                sigs[node.name] = tuple(a.arg for a in node.args.args)
            elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                sigs[f"class:{node.name}"] = ()
        return sigs

    @classmethod
    def audit_static_diff(
        cls,
        *,
        before_source: str,
        after_source: str,
        module_edges: Optional[Sequence[Tuple[str, str]]] = None,
        module_nodes: Optional[Sequence[str]] = None,
        allow_signature_changes: bool = False,
    ) -> Dict[str, Any]:
        """Pure-static signature compatibility and circular import check without code execution."""
        sig_before = cls._public_signatures(before_source)
        sig_after = cls._public_signatures(after_source)
        breaking_changes: List[str] = []
        if "__syntax_error__" in sig_after:
            breaking_changes.append("syntax_error_in_after_source")
        elif not allow_signature_changes:
            for name, params in sig_before.items():
                if name not in sig_after:
                    breaking_changes.append(f"removed_public_symbol:{name}")
                elif sig_after[name] != params:
                    breaking_changes.append(f"changed_signature:{name}:{params}->{sig_after[name]}")
        cycles: List[List[str]] = []
        if module_edges and module_nodes:
            cycles = SpectralRepoAnalyzer.tarjan_scc(list(module_nodes), list(module_edges))
        return {
            "passed": not breaking_changes and not cycles,
            "breaking_signature_changes": breaking_changes,
            "circular_dependencies": cycles,
            "is_authorization_grant": False,
        }

    @classmethod
    def audit_patch(
        cls,
        *,
        before_source: str,
        after_source: str,
        fn_name: str,
        test_suite: Callable[[Callable[..., Any]], bool],
        module_edges: Optional[Sequence[Tuple[str, str]]] = None,
        module_nodes: Optional[Sequence[str]] = None,
        allow_signature_changes: bool = False,
        min_mutation_score: float = 0.60,
        max_mutants: int = 12,
        authorized: bool = False,
        sandbox_timeout_s: float = 1.5,
    ) -> Dict[str, Any]:
        if authorized is not True:
            return {
                "passed": False,
                "status": "REFUSED_UNAUTHORIZED",
                "base_tests_passed": False,
                "breaking_signature_changes": [],
                "circular_dependencies": [],
                "mutants_tested": 0,
                "mutants_killed": 0,
                "mutation_score": 0.0,
                "survived_mutants": [],
                "is_authorization_grant": False,
            }

        static_res = cls.audit_static_diff(
            before_source=before_source,
            after_source=after_source,
            module_edges=module_edges,
            module_nodes=module_nodes,
            allow_signature_changes=allow_signature_changes,
        )
        breaking_changes = static_res["breaking_signature_changes"]
        cycles = static_res["circular_dependencies"]

        try:
            _validate_sandbox_ast(after_source, fn_name)
            base_tree = ast.parse(after_source)
        except (SandboxViolation, SyntaxError, ValueError, TypeError) as exc:
            return {
                "passed": False,
                "status": f"STATIC_AST_BLOCKED:{exc}",
                "base_tests_passed": False,
                "breaking_signature_changes": breaking_changes,
                "circular_dependencies": cycles,
                "mutants_tested": 0,
                "mutants_killed": 0,
                "mutation_score": 0.0,
                "survived_mutants": [],
                "is_authorization_grant": False,
            }

        probe_mutator = _ASTOperatorMutator(target_index=-1)
        probe_mutator.visit(copy.deepcopy(base_tree))
        total_eligible = min(int(max_mutants), probe_mutator.count)

        killed = 0
        survived: List[str] = []
        sandbox = ProcessIsolatedSandbox(cpu_limit_s=1, as_limit_mb=256, timeout_s=max(0.25, float(sandbox_timeout_s)))

        base_passes = False
        sandbox_status = ""
        try:
            with sandbox.open_callable(
                source_code=after_source,
                fn_name=fn_name,
                authorized=authorized,
                extended_builtins=True,
            ) as base_fn:
                base_passes = bool(test_suite(base_fn))
        except SandboxViolation as exc:
            base_passes = False
            sandbox_status = f"SANDBOX_ISOLATION_BLOCKED:{exc}"
        except (ArithmeticError, LookupError, TypeError, ValueError, RuntimeError, AttributeError, NameError, RecursionError, SyntaxError, OSError, json.JSONDecodeError, subprocess.SubprocessError):
            base_passes = False

        if base_passes and total_eligible > 0:
            for m_idx in range(total_eligible):
                mut_tree = copy.deepcopy(base_tree)
                mutator = _ASTOperatorMutator(target_index=m_idx)
                mut_tree = mutator.visit(mut_tree)
                ast.fix_missing_locations(mut_tree)
                mut_source = ast.unparse(mut_tree)
                still_passes = False
                try:
                    with sandbox.open_callable(
                        source_code=mut_source,
                        fn_name=fn_name,
                        authorized=authorized,
                        extended_builtins=True,
                    ) as mut_fn:
                        still_passes = bool(test_suite(mut_fn))
                except (SandboxViolation, ArithmeticError, LookupError, TypeError, ValueError, RuntimeError, AttributeError, NameError, RecursionError, SyntaxError, OSError, json.JSONDecodeError, subprocess.SubprocessError):
                    still_passes = False
                if not still_passes:
                    killed += 1
                else:
                    survived.append(mutator.mutated_desc or f"mutant_{m_idx}")

        mut_score = (killed / float(total_eligible)) if total_eligible > 0 else (1.0 if base_passes else 0.0)
        passed = (
            base_passes
            and not breaking_changes
            and not cycles
            and mut_score >= float(min_mutation_score)
        )
        out_res: Dict[str, Any] = {
            "passed": bool(passed),
            "base_tests_passed": bool(base_passes),
            "breaking_signature_changes": breaking_changes,
            "circular_dependencies": cycles,
            "mutants_tested": total_eligible,
            "mutants_killed": killed,
            "mutation_score": round(mut_score, 4),
            "survived_mutants": survived,
            "process_isolated": True,
            "is_authorization_grant": False,
        }
        if sandbox_status:
            out_res["status"] = sandbox_status
        return out_res
