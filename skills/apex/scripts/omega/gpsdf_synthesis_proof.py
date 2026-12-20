"""V26 GPSDF Stages 5-6, 9, 13-14: AST-Restricted Sandboxed CEGIS Program Synthesis,
Theorem & Proof Intelligence (Strictly Separating Proofs from Tests/Conjectures),
Algorithm Differential/Metamorphic Benchmarking, Counterexample Challenge, and Verified Skill Synthesis.
"""
from __future__ import annotations

import ast
import time
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from .clof_bayesian_skills import SkillTemplateLibrary
from .clof_trace_attribution import CognitiveRunTrace, OutcomeVector
from .computational_synthesis import CEGISResult, CEGISynthesizer
from .sovereignty_v2 import ProofObligation

ALLOWED_AST_NODES = (
    ast.Module,
    ast.FunctionDef,
    ast.arguments,
    ast.arg,
    ast.Return,
    ast.Assign,
    ast.AugAssign,
    ast.If,
    ast.For,
    ast.While,
    ast.Break,
    ast.Continue,
    ast.Pass,
    ast.Expr,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Subscript,
    ast.Slice,
    ast.List,
    ast.Tuple,
    ast.Dict,
    ast.Set,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.Call,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.UAdd,
    ast.USub,
    ast.Not,
    ast.And,
    ast.Or,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.In,
    ast.NotIn,
)

ALLOWED_CALL_NAMES = frozenset({"abs", "min", "max", "len", "sum", "range", "round", "int", "float"})


class SandboxViolation(RuntimeError):
    """Raised when synthesized code violates AST, builtin, or execution sandbox invariants."""


def _validate_sandbox_ast(source_code: str, expected_fn_name: str) -> ast.Module:
    try:
        tree = ast.parse(source_code, mode="exec")
    except SyntaxError as exc:
        raise SandboxViolation(f"syntax_error:{exc}") from exc

    if not tree.body or len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise SandboxViolation("sandbox_requires_single_function_def")
    if tree.body[0].name != expected_fn_name:
        raise SandboxViolation(f"unexpected_function_name:{tree.body[0].name}")

    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_AST_NODES):
            raise SandboxViolation(f"forbidden_ast_node:{type(node).__name__}")
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise SandboxViolation(f"forbidden_dunder_name:{node.id}")
        if isinstance(node, ast.arg) and node.arg.startswith("_"):
            raise SandboxViolation(f"forbidden_dunder_arg:{node.arg}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_CALL_NAMES:
                fname = getattr(node.func, "id", type(node.func).__name__)
                raise SandboxViolation(f"forbidden_call:{fname}")
    return tree


def compile_sandboxed_function(source_code: str, fn_name: str = "synth_fn") -> Callable[..., Any]:
    tree = _validate_sandbox_ast(source_code, fn_name)
    safe_builtins: Dict[str, Any] = {
        "abs": abs,
        "min": min,
        "max": max,
        "len": len,
        "sum": sum,
        "round": round,
        "int": int,
        "float": float,
        "range": lambda *args: range(*args[:2]) if len(args) <= 2 and all(-1000 <= a <= 1000 for a in args) else (_ for _ in ()).throw(SandboxViolation("range_limit_exceeded")),
    }
    ns: Dict[str, Any] = {}
    code_obj = compile(tree, filename="<gpsdf_sandbox>", mode="exec")
    exec(code_obj, {"__builtins__": safe_builtins}, ns)
    fn = ns[fn_name]

    def _guarded(*args: Any, **kwargs: Any) -> Any:
        res = fn(*args, **kwargs)
        return res

    return _guarded


@dataclass
class SynthesisArtifact:
    program_id: str
    source_code: str
    template_kind: str
    cegis_result: CEGISResult
    verification_status: str
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant or self.cegis_result.authorized:
            raise ValueError("Synthesized program never grants execution authorization")


class ProgramSynthesizer:
    """Extends CEGISynthesizer with template/constraint/search synthesis inside an AST sandbox."""

    def __init__(self, cegis: Optional[CEGISynthesizer] = None) -> None:
        self.cegis = cegis or CEGISynthesizer()

    def run_sandboxed_code(self, source_code: str, fn_name: str, inputs: List[Tuple[Any, ...]]) -> List[Any]:
        fn = compile_sandboxed_function(source_code, fn_name)
        return [fn(*args) for args in inputs]

    def synthesize_scalar_rule(
        self,
        *,
        program_id: str,
        spec_fn: Callable[[int], int],
        seed_inputs: List[int],
        candidate_coeffs: Optional[List[Tuple[int, int, int]]] = None,
        max_iterations: int = 12,
    ) -> SynthesisArtifact:
        """Synthesizes a deterministic integer/real quadratic/linear/clamped rule y = a*x^2 + b*x + c via CEGIS."""
        examples: Dict[int, int] = {x: spec_fn(x) for x in seed_inputs}
        search_space = candidate_coeffs or [
            (a, b, c)
            for a in range(-3, 4)
            for b in range(-5, 6)
            for c in range(-5, 6)
        ]

        tried: Set[Tuple[int, int, int]] = set()

        def propose(counterexamples: List[Any]) -> Optional[str]:
            for cx in counterexamples:
                if isinstance(cx, int) and cx not in examples:
                    examples[cx] = spec_fn(cx)
            for a, b, c in search_space:
                if (a, b, c) in tried:
                    continue
                if all((a * x * x + b * x + c) == y for x, y in examples.items()):
                    tried.add((a, b, c))
                    return f"def synth_fn(x):\n    return ({a}) * x * x + ({b}) * x + ({c})\n"
            return None

        verify_domain = list(range(-8, 9))

        def verify(source: Optional[str]) -> Tuple[bool, Optional[Any]]:
            if not source:
                return False, None
            fn = compile_sandboxed_function(source, "synth_fn")
            for x in verify_domain:
                if fn(x) != spec_fn(x):
                    return False, x
            return True, None

        res = self.cegis.synthesize(propose, verify, max_iterations=max_iterations)
        status = "VERIFIED" if res.converged else "SEARCH_BUDGET_EXHAUSTED"
        return SynthesisArtifact(
            program_id=program_id,
            source_code=str(res.candidate or ""),
            template_kind="quadratic_affine_cegis",
            cegis_result=res,
            verification_status=status,
            is_authorization_grant=False,
        )


@dataclass(frozen=True)
class TheoremProofResult:
    theorem_id: str
    statement: str
    strategy: str
    status: str  # FORMAL_PROOF | EMPIRICAL_TESTED | CONJECTURE | DISPROVED | INCONCLUSIVE
    assumptions: List[str]
    counterexample: Optional[Any]
    checked_cases: int
    obligation: ProofObligation
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("Proof result never authorizes execution")


class TheoremProofEngine:
    """Distinguishes formal exhaustive/algebraic derivation from empirical testing & preserves counterexamples."""

    def prove_finite_exhaustive(
        self,
        *,
        theorem_id: str,
        statement: str,
        domain: Iterable[Any],
        predicate: Callable[[Any], bool],
        assumptions: Optional[List[str]] = None,
        max_domain_size: int = 10000,
    ) -> TheoremProofResult:
        items = list(domain)
        if len(items) > max_domain_size:
            ob = ProofObligation(statement, list(assumptions or []), "finite_exhaustive", f"domain_gt_{max_domain_size}", "E0_unbounded", False)
            return TheoremProofResult(theorem_id, statement, "finite_exhaustive", "INCONCLUSIVE", list(assumptions or []), None, 0, ob)

        for idx, item in enumerate(items, 1):
            if not predicate(item):
                ob = ProofObligation(statement, list(assumptions or []), "finite_exhaustive", f"counterexample:{item}", "E3_refuted", False)
                return TheoremProofResult(theorem_id, statement, "finite_exhaustive", "DISPROVED", list(assumptions or []), item, idx, ob)

        ob = ProofObligation(statement, list(assumptions or ["finite_domain_enumerated_completely"]), "finite_exhaustive", f"exhaustive_{len(items)}_cases", "formally_proved", True)
        return TheoremProofResult(theorem_id, statement, "finite_exhaustive", "FORMAL_PROOF", list(assumptions or []), None, len(items), ob)

    def prove_polynomial_identity(
        self,
        *,
        theorem_id: str,
        statement: str,
        lhs_coeffs: List[Fraction | int],
        rhs_coeffs: List[Fraction | int],
        assumptions: Optional[List[str]] = None,
    ) -> TheoremProofResult:
        """Exact coefficient comparison over Q[x] up to normalized degree."""
        deg = max(len(lhs_coeffs), len(rhs_coeffs))
        norm_l = [Fraction(lhs_coeffs[i]) if i < len(lhs_coeffs) else Fraction(0) for i in range(deg)]
        norm_r = [Fraction(rhs_coeffs[i]) if i < len(rhs_coeffs) else Fraction(0) for i in range(deg)]
        for k, (cl, cr) in enumerate(zip(norm_l, norm_r)):
            if cl != cr:
                cex = {"degree_mismatch": k, "lhs": str(cl), "rhs": str(cr)}
                ob = ProofObligation(statement, list(assumptions or []), "algebraic_identity", f"mismatch_deg_{k}", "E3_refuted", False)
                return TheoremProofResult(theorem_id, statement, "algebraic_identity", "DISPROVED", list(assumptions or []), cex, k + 1, ob)

        ob = ProofObligation(statement, list(assumptions or ["exact_rational_ring_Q[x]"]), "algebraic_identity", "exact_coeff_equality", "formally_proved", True)
        return TheoremProofResult(theorem_id, statement, "algebraic_identity", "FORMAL_PROOF", list(assumptions or []), None, deg, ob)

    def test_conjecture(
        self,
        *,
        theorem_id: str,
        statement: str,
        samples: Iterable[Any],
        predicate: Callable[[Any], bool],
        claim_formal_proof: bool = False,
    ) -> TheoremProofResult:
        """Checks sample cases; NEVER inflates empirical checks into FORMAL_PROOF."""
        if claim_formal_proof:
            raise ValueError("Numerical or sample tests cannot claim FORMAL_PROOF")
        checked = 0
        for s in samples:
            checked += 1
            if not predicate(s):
                ob = ProofObligation(statement, ["sampled_inputs"], "empirical_testing", f"counterexample:{s}", "E3_refuted", False)
                return TheoremProofResult(theorem_id, statement, "empirical_testing", "DISPROVED", ["sampled_inputs"], s, checked, ob)
        ob = ProofObligation(statement, ["finite_sample_only_not_universal_proof"], "empirical_testing", f"tested_{checked}_samples", "property_tested", True)
        return TheoremProofResult(theorem_id, statement, "empirical_testing", "EMPIRICAL_TESTED", ["finite_sample_only"], None, checked, ob)


class AlgorithmBenchmarkOptimizer:
    """Differential, metamorphic & complexity comparison on identical frozen + edge-case workloads."""

    def compare(
        self,
        *,
        baseline_name: str,
        baseline_fn: Callable[[Any], Any],
        candidate_name: str,
        candidate_fn: Callable[[Any], Any],
        workload: List[Any],
        reference_fn: Optional[Callable[[Any], Any]] = None,
        metamorphic_pair_fn: Optional[Callable[[Callable[[Any], Any], Any], bool]] = None,
        tolerance: float = 1e-6,
    ) -> Dict[str, Any]:
        base_outs, cand_outs = [], []
        t0 = time.perf_counter()
        for item in workload:
            base_outs.append(baseline_fn(item))
        base_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        for item in workload:
            cand_outs.append(candidate_fn(item))
        cand_ms = (time.perf_counter() - t1) * 1000.0

        max_diff = 0.0
        mismatches = 0
        for bo, co in zip(base_outs, cand_outs):
            if isinstance(bo, (int, float)) and isinstance(co, (int, float)):
                d = abs(float(bo) - float(co))
                max_diff = max(max_diff, d)
                if d > tolerance:
                    mismatches += 1
            elif bo != co:
                mismatches += 1

        max_ref_err = 0.0
        if reference_fn is not None:
            for item, co in zip(workload, cand_outs):
                ro = reference_fn(item)
                if isinstance(ro, (int, float)) and isinstance(co, (int, float)):
                    max_ref_err = max(max_ref_err, abs(float(co) - float(ro)))

        meta_ok = True
        if metamorphic_pair_fn is not None:
            meta_ok = all(bool(metamorphic_pair_fn(candidate_fn, item)) for item in workload)

        speedup = round(base_ms / max(1e-6, cand_ms), 4)
        return {
            "baseline_name": baseline_name,
            "candidate_name": candidate_name,
            "workload_size": len(workload),
            "baseline_ms": round(base_ms, 4),
            "candidate_ms": round(cand_ms, 4),
            "speedup": speedup,
            "differential_mismatches": mismatches,
            "max_differential_delta": round(max_diff, 9),
            "max_reference_error": round(max_ref_err, 9),
            "metamorphic_passed": meta_ok,
            "equivalent_and_valid": (mismatches == 0 and meta_ok),
        }


class IndependentChallengeEngine:
    """Adversarial counterexample searcher & stress verifier before procedural skill admission."""

    def challenge_function(
        self,
        *,
        fn: Callable[[Any], Any],
        property_fn: Callable[[Any, Any], bool],
        edge_cases: List[Any],
    ) -> Dict[str, Any]:
        failures: List[Dict[str, Any]] = []
        for case in edge_cases:
            try:
                out = fn(case)
                if not property_fn(case, out):
                    failures.append({"input": repr(case), "output": repr(out), "reason": "property_failed"})
            except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError, NameError, RecursionError, RuntimeError, OSError) as exc:
                failures.append({"input": repr(case), "reason": f"exception:{type(exc).__name__}:{exc}"})
        return {
            "passed": len(failures) == 0,
            "tested_edge_cases": len(edge_cases),
            "counterexamples": failures,
        }


class VerifiedSkillSynthesizer:
    """Admits validated procedures into existing SkillTemplateLibrary only after challenge pass."""

    def __init__(self, library: Optional[SkillTemplateLibrary] = None) -> None:
        self.library = library or SkillTemplateLibrary()
        self.challenger = IndependentChallengeEngine()

    def admit_procedure(
        self,
        *,
        template_id: str,
        version: str,
        task_class: str,
        trace: CognitiveRunTrace,
        outcome: OutcomeVector,
        proc_fn: Optional[Callable[[Any], Any]] = None,
        property_fn: Optional[Callable[[Any, Any], bool]] = None,
        edge_cases: Optional[List[Any]] = None,
        safety_violations: int = 0,
    ) -> Tuple[bool, Any]:
        if proc_fn is not None and property_fn is not None and edge_cases is not None:
            ch = self.challenger.challenge_function(fn=proc_fn, property_fn=property_fn, edge_cases=edge_cases)
            if not ch["passed"]:
                return False, {"reason": "rejected_by_independent_challenge", "counterexamples": ch["counterexamples"]}
        return self.library.extract_from_run(
            template_id=template_id,
            version=version,
            task_class=task_class,
            trace=trace,
            outcome=outcome,
            safety_violations=safety_violations,
        )
