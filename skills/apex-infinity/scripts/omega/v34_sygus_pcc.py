"""V34 OMEGA-SYNTHESIS Pillar I: Bounded Syntax-Guided Program Synthesis (SyGuS),
Observational-Equivalence E-Graph Pruning & Proof-Carrying Patch Certificates (PCPC).

Composes directly over V33 `v33_topo_spectral_context`, `v33_causal_shapley_debug`,
`v33_formal_dbm_dpllt`, V29 `ProcessIsolatedSandbox`, and `EvidenceLedger` using pure Python stdlib.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import hmac
import json
import math
import time
import zlib
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .v33_formal_dbm_dpllt import (
    CEGISMetamorphicOracle,
    NeuroSymbolicPatchGate,
)
from .v33_topo_spectral_context import TopoVersionedEGraphEngine, mdl_ncd_distance


DEFAULT_GRAMMAR_FAMILIES: Tuple[str, ...] = (
    "relational_boundary",
    "div_zero_guard",
    "nullability_guard",
    "boolean_logic",
    "finite_clamp",
)


@dataclass(frozen=True)
class SynthesisContract:
    """Typed contract governing bounded counterexample-guided AST repair synthesis."""

    fn_name: str
    grammar_families: Tuple[str, ...] = DEFAULT_GRAMMAR_FAMILIES
    property_kind: str = "non_exception"
    max_candidates: int = 32
    max_cegis_rounds: int = 4
    min_scsc_score: float = 0.75
    min_mutation_score: float = 0.0
    authorized: bool = False
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("SynthesisContract never expands execution authority")


@dataclass(frozen=True)
class RepairCandidate:
    """Ranked SyGuS repair candidate with AST edit-distance & zlib MDL simplicity score."""

    candidate_id: str
    family: str
    rule_tag: str
    patched_source: str
    ast_edit_distance: int
    zlib_delta_bytes: int
    mdl_complexity: float
    eclass_signature: str = ""
    egraph_pruned_duplicates: int = 0
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("RepairCandidate never expands execution authority")


@dataclass(frozen=True)
class ProofCarryingCertificate:
    """Immutable cryptographic SHA-256 Merkle Proof-Carrying Patch Certificate (PCPC)."""

    certificate_version: str
    task_id: str
    fn_name: str
    pre_source_sha256: str
    post_source_sha256: str
    unified_diff_sha256: str
    dbm_proof_sha256: str
    dpllt_cert_sha256: str
    cegis_trace_sha256: str
    mutation_report_sha256: str
    scsc_score: float
    evidence_ledger_head: str
    merkle_leaves: Dict[str, str]
    merkle_root: str
    verified: bool
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ProofCarryingCertificate never expands execution authority")


class SyGuSProgramSynthesizer:
    """Bounded Counterexample-Guided AST Repair Synthesizer ranked by MDL simplicity."""

    SUPPORTED_FAMILIES: Tuple[str, ...] = DEFAULT_GRAMMAR_FAMILIES

    @staticmethod
    def _ast_multiset_tree(tree: ast.AST) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for node in ast.walk(tree):
            name = type(node).__name__
            counts[name] = counts.get(name, 0) + 1
        return counts

    @staticmethod
    def _ast_multiset(source_code: str) -> Dict[str, int]:
        return SyGuSProgramSynthesizer._ast_multiset_tree(ast.parse(source_code))

    @classmethod
    def _compute_mdl_metrics_with_base(
        cls,
        old_source: str,
        new_source: str,
        old_counts: Dict[str, int],
        old_z: int,
        old_lines: List[str],
    ) -> Dict[str, Any]:
        try:
            new_counts = cls._ast_multiset(new_source)
        except SyntaxError:
            return {"valid": False, "ast_edit_distance": 10**6, "zlib_delta_bytes": 10**6, "mdl_complexity": 1e9, "is_authorization_grant": False}

        keys = set(old_counts) | set(new_counts)
        ast_dist = sum(abs(old_counts.get(k, 0) - new_counts.get(k, 0)) for k in keys)
        new_z = len(zlib.compress(new_source.encode("utf-8"), level=9))
        z_delta = max(0, new_z - old_z)
        diff_lines = sum(
            1
            for ln in difflib.unified_diff(old_lines, new_source.splitlines(), lineterm="")
            if (ln.startswith("+") or ln.startswith("-")) and not ln.startswith(("+++", "---"))
        )
        # Differentiate semantic operator edits (e.g., <= to <) even if node counts only change slightly
        eff_ast_dist = max(ast_dist, 1 if diff_lines > 0 else 0)
        ncd = mdl_ncd_distance(old_source, new_source)
        mdl_score = round(float(eff_ast_dist) + 0.05 * float(z_delta) + 0.02 * float(diff_lines) + 0.5 * float(ncd), 6)
        return {
            "valid": True,
            "ast_edit_distance": eff_ast_dist,
            "zlib_delta_bytes": z_delta,
            "diff_churn_lines": diff_lines,
            "ncd": round(ncd, 6),
            "mdl_complexity": mdl_score,
            "is_authorization_grant": False,
        }

    @classmethod
    def compute_mdl_metrics(cls, old_source: str, new_source: str) -> Dict[str, Any]:
        """Compute AST node-multiset edit distance, zlib delta, and scalar MDL complexity."""
        if not isinstance(old_source, str) or not isinstance(new_source, str) or not old_source.strip() or not new_source.strip():
            return {"valid": False, "ast_edit_distance": 10**6, "zlib_delta_bytes": 10**6, "mdl_complexity": 1e9, "is_authorization_grant": False}
        try:
            old_counts = cls._ast_multiset(old_source)
        except SyntaxError:
            return {"valid": False, "ast_edit_distance": 10**6, "zlib_delta_bytes": 10**6, "mdl_complexity": 1e9, "is_authorization_grant": False}
        old_z = len(zlib.compress(old_source.encode("utf-8"), level=9))
        return cls._compute_mdl_metrics_with_base(old_source, new_source, old_counts, old_z, old_source.splitlines())

    @staticmethod
    def _find_target_fn(tree: ast.Module, fn_name: str) -> Optional[ast.FunctionDef | ast.AsyncFunctionDef]:
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_name:
                return node
        return None

    @staticmethod
    def _param_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> List[str]:
        all_a = list(fn.args.posonlyargs) + list(fn.args.args) + list(fn.args.kwonlyargs)
        return [a.arg for a in all_a]

    @staticmethod
    def _default_fallback_expr(fn: ast.FunctionDef | ast.AsyncFunctionDef, property_kind: str) -> ast.AST:
        ret_txt = ast.unparse(fn.returns).lower() if fn.returns is not None else ""
        if property_kind == "strict_positive":
            return ast.Constant(value=1.0 if "float" in ret_txt else 1)
        if "bool" in ret_txt:
            return ast.Constant(value=False)
        if "list" in ret_txt:
            return ast.List(elts=[], ctx=ast.Load())
        if "float" in ret_txt:
            return ast.Constant(value=0.0)
        for node in ast.walk(fn):
            if isinstance(node, ast.Div):
                return ast.Constant(value=0.0)
        return ast.Constant(value=0)

    @classmethod
    def _enumerate_grammar_candidates(
        cls,
        *,
        source_code: str,
        fn_name: str,
        grammar_families: Sequence[str],
        property_kind: str,
        diagnostics: Optional[Dict[str, Any]],
        max_candidates: int,
        source_tree: Optional[ast.Module] = None,
    ) -> List[Dict[str, Any]]:
        """Generate bounded AST mutation/guard repair candidates from typed SyGuS grammar."""
        tree = source_tree if source_tree is not None else ast.parse(source_code)
        target = cls._find_target_fn(tree, fn_name)
        if target is None:
            return []

        families = [f for f in grammar_families if f in cls.SUPPORTED_FAMILIES]
        params = cls._param_names(target)
        param_set = set(params)
        raw_cands: List[Tuple[str, str, str]] = []
        seen_src: set[str] = {ast.unparse(tree)}
        target_nodes = list(ast.walk(target))

        def _emit(fam: str, rule: str, mod_tree: ast.Module) -> None:
            ast.fix_missing_locations(mod_tree)
            txt = ast.unparse(mod_tree) + "\n"
            if txt not in seen_src:
                seen_src.add(txt)
                raw_cands.append((fam, rule, txt))

        # Family 1: relational_boundary (operator swaps, off-by-one +-1 adjustments, subscript guards)
        if "relational_boundary" in families:
            op_swaps: Dict[type, ast.cmpop] = {
                ast.LtE: ast.Lt(),
                ast.Lt: ast.LtE(),
                ast.GtE: ast.Gt(),
                ast.Gt: ast.GtE(),
                ast.Eq: ast.NotEq(),
                ast.NotEq: ast.Eq(),
            }
            comp_idx = 0
            for idx_node, node in enumerate(target_nodes):
                if isinstance(node, ast.Compare):
                    c_idx = comp_idx
                    comp_idx += 1
                    for pos_o, cur_op in enumerate(node.ops):
                        if type(cur_op) in op_swaps:
                            t_clone = ast.parse(source_code)
                            fn_clone = cls._find_target_fn(t_clone, fn_name)
                            assert fn_clone is not None
                            comp_nodes = [n for n in ast.walk(fn_clone) if isinstance(n, ast.Compare)]
                            comp_nodes[c_idx].ops[pos_o] = op_swaps[type(cur_op)]
                            _emit("relational_boundary", f"cmp_swap_{type(cur_op).__name__}_{idx_node}_{pos_o}", t_clone)

            # Subscript bounds guard injection at function entry
            sub_pairs: List[Tuple[str, str]] = []
            for n in target_nodes:
                if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and isinstance(n.slice, ast.Name):
                    sub_pairs.append((n.value.id, n.slice.id))
            for arr_nm, idx_nm in list(dict.fromkeys(sub_pairs)):
                if arr_nm in param_set and idx_nm in param_set:
                    t_clone = ast.parse(source_code)
                    fn_clone = cls._find_target_fn(t_clone, fn_name)
                    assert fn_clone is not None
                    guard = ast.If(
                        test=ast.BoolOp(
                            op=ast.Or(),
                            values=[
                                ast.Compare(left=ast.Name(id=idx_nm, ctx=ast.Load()), ops=[ast.Lt()], comparators=[ast.Constant(value=0)]),
                                ast.Compare(
                                    left=ast.Name(id=idx_nm, ctx=ast.Load()),
                                    ops=[ast.GtE()],
                                    comparators=[ast.Call(func=ast.Name(id="len", ctx=ast.Load()), args=[ast.Name(id=arr_nm, ctx=ast.Load())], keywords=[])],
                                ),
                            ],
                        ),
                        body=[ast.Return(value=cls._default_fallback_expr(fn_clone, property_kind))],
                        orelse=[],
                    )
                    fn_clone.body.insert(0, guard)
                    _emit("relational_boundary", f"subscript_guard_{arr_nm}_{idx_nm}", t_clone)

            # Return negative/zero fix for non_negative / strict_positive properties
            if property_kind in ("non_negative", "strict_positive"):
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                min_ret = 1 if property_kind == "strict_positive" else 0
                changed_ret = False
                for st in ast.walk(fn_clone):
                    if isinstance(st, ast.Return) and st.value is not None:
                        st.value = ast.Call(
                            func=ast.Name(id="max", ctx=ast.Load()),
                            args=[ast.Constant(value=min_ret), st.value],
                            keywords=[],
                        )
                        changed_ret = True
                if changed_ret:
                    _emit("relational_boundary", f"clamp_return_{property_kind}", t_clone)

        # Family 2: div_zero_guard (guard any BinOp Div / FloorDiv / Mod denominator)
        # Emit both signed interval-split wrapper (if d > 0: ... elif d < 0: ... else: return fb) which proves
        # zero_division_risk == 0 under contiguous interval abstract domains, AND simple d == 0 early return.
        if "div_zero_guard" in families:
            denoms: List[str] = []
            for n in ast.walk(target):
                if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                    denoms.append(ast.unparse(n.right))
            for d_expr in list(dict.fromkeys(denoms)):
                try:
                    d_ast = ast.parse(d_expr, mode="eval").body
                except SyntaxError:
                    continue
                d_names = {nm.id for nm in ast.walk(d_ast) if isinstance(nm, ast.Name)}
                if d_names and d_names.issubset(param_set):
                    # Signed interval split (ASTAbstractInterpreter proves rhs.lo > 0 and rhs.hi < 0!)
                    if isinstance(d_ast, ast.Name):
                        t_split = ast.parse(source_code)
                        fn_split = cls._find_target_fn(t_split, fn_name)
                        assert fn_split is not None
                        fb_split = cls._default_fallback_expr(fn_split, property_kind)
                        orig_body_pos = [ast.fix_missing_locations(ast.parse(ast.unparse(s)).body[0]) for s in fn_split.body]
                        orig_body_neg = [ast.fix_missing_locations(ast.parse(ast.unparse(s)).body[0]) for s in fn_split.body]
                        split_if = ast.If(
                            test=ast.Compare(left=ast.Name(id=d_ast.id, ctx=ast.Load()), ops=[ast.Gt()], comparators=[ast.Constant(value=0)]),
                            body=orig_body_pos,
                            orelse=[
                                ast.If(
                                    test=ast.Compare(left=ast.Name(id=d_ast.id, ctx=ast.Load()), ops=[ast.Lt()], comparators=[ast.Constant(value=0)]),
                                    body=orig_body_neg,
                                    orelse=[ast.Return(value=fb_split)],
                                )
                            ],
                        )
                        fn_split.body = [split_if]
                        _emit("div_zero_guard", f"split_nonzero_sign_{d_ast.id}", t_split)

                    t_clone = ast.parse(source_code)
                    fn_clone = cls._find_target_fn(t_clone, fn_name)
                    assert fn_clone is not None
                    fb = cls._default_fallback_expr(fn_clone, property_kind)
                    guard = ast.If(
                        test=ast.Compare(left=d_ast, ops=[ast.Eq()], comparators=[ast.Constant(value=0)]),
                        body=[ast.Return(value=fb)],
                        orelse=[],
                    )
                    fn_clone.body.insert(0, guard)
                    _emit("div_zero_guard", f"guard_denom_{len(raw_cands)}", t_clone)

        # Family 3: nullability_guard (sandbox-safe `== None` guard for parameters)
        if "nullability_guard" in families:
            for pnm in params:
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                fb = cls._default_fallback_expr(fn_clone, property_kind)
                guard = ast.If(
                    test=ast.Compare(left=ast.Name(id=pnm, ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value=None)]),
                    body=[ast.Return(value=fb)],
                    orelse=[],
                )
                fn_clone.body.insert(0, guard)
                _emit("nullability_guard", f"guard_none_{pnm}", t_clone)
            # Multi-param simultaneous None guard
            if len(params) >= 2:
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                guard = ast.If(
                    test=ast.BoolOp(
                        op=ast.Or(),
                        values=[
                            ast.Compare(left=ast.Name(id=pnm, ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value=None)])
                            for pnm in params[:3]
                        ],
                    ),
                    body=[ast.Return(value=cls._default_fallback_expr(fn_clone, property_kind))],
                    orelse=[],
                )
                fn_clone.body.insert(0, guard)
                _emit("nullability_guard", "guard_none_multi", t_clone)

        # Family 4: boolean_logic (And <-> Or swaps, branch guard inversion, missing fail-closed return)
        if "boolean_logic" in families:
            bool_nodes = [n for n in ast.walk(target) if isinstance(n, ast.BoolOp)]
            for b_idx, bn in enumerate(bool_nodes):
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                c_bns = [n for n in ast.walk(fn_clone) if isinstance(n, ast.BoolOp)]
                c_bns[b_idx].op = ast.Or() if isinstance(bn.op, ast.And) else ast.And()
                _emit("boolean_logic", f"boolop_flip_{b_idx}", t_clone)

            # Invert single If test condition (e.g. accidental negated check)
            if_nodes = [n for n in ast.walk(target) if isinstance(n, ast.If)]
            for i_idx, _ifn in enumerate(if_nodes):
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                c_ifs = [n for n in ast.walk(fn_clone) if isinstance(n, ast.If)]
                if isinstance(c_ifs[i_idx].test, ast.UnaryOp) and isinstance(c_ifs[i_idx].test.op, ast.Not):
                    c_ifs[i_idx].test = c_ifs[i_idx].test.operand
                else:
                    c_ifs[i_idx].test = ast.UnaryOp(op=ast.Not(), operand=c_ifs[i_idx].test)
                _emit("boolean_logic", f"invert_if_test_{i_idx}", t_clone)

        # Family 5: finite_clamp (sandbox-safe NaN / inf / -0.0 / empty-seq guards without float("inf") literals)
        if "finite_clamp" in families:
            for pnm in params:
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                fb = cls._default_fallback_expr(fn_clone, property_kind)
                guard = ast.If(
                    test=ast.BoolOp(
                        op=ast.Or(),
                        values=[
                            ast.Compare(left=ast.Name(id=pnm, ctx=ast.Load()), ops=[ast.NotEq()], comparators=[ast.Name(id=pnm, ctx=ast.Load())]),
                            ast.Compare(left=ast.Name(id=pnm, ctx=ast.Load()), ops=[ast.Gt()], comparators=[ast.Constant(value=1e308)]),
                            ast.Compare(left=ast.Name(id=pnm, ctx=ast.Load()), ops=[ast.Lt()], comparators=[ast.Constant(value=-1e308)]),
                        ],
                    ),
                    body=[ast.Return(value=fb)],
                    orelse=[],
                )
                fn_clone.body.insert(0, guard)
                _emit("finite_clamp", f"guard_nonfinite_{pnm}", t_clone)

            # Signed -0.0 normalizer if x == 0.0 -> return 0.0 (kills no_negative_zero)
            if property_kind == "no_negative_zero" and params:
                t_clone = ast.parse(source_code)
                fn_clone = cls._find_target_fn(t_clone, fn_name)
                assert fn_clone is not None
                guard = ast.If(
                    test=ast.Compare(left=ast.Name(id=params[0], ctx=ast.Load()), ops=[ast.Eq()], comparators=[ast.Constant(value=0.0)]),
                    body=[ast.Return(value=ast.Constant(value=0.0))],
                    orelse=[],
                )
                fn_clone.body.insert(0, guard)
                _emit("finite_clamp", "normalize_neg_zero", t_clone)

        ranked: List[Dict[str, Any]] = []
        old_counts = cls._ast_multiset_tree(tree)
        old_z = len(zlib.compress(source_code.encode("utf-8"), level=9))
        old_lines = source_code.splitlines()
        diag_hint = str(diagnostics.get("top_cause", "")) if isinstance(diagnostics, Mapping) else ""
        for idx, (fam, rule, psrc) in enumerate(raw_cands):
            m = cls._compute_mdl_metrics_with_base(source_code, psrc, old_counts, old_z, old_lines)
            if not m["valid"]:
                continue
            ranked.append({
                "candidate_id": f"sygus_{idx}_{fam}",
                "family": fam,
                "rule_tag": rule,
                "patched_source": psrc,
                "ast_edit_distance": int(m["ast_edit_distance"]),
                "zlib_delta_bytes": int(m["zlib_delta_bytes"]),
                "mdl_complexity": float(m["mdl_complexity"]),
                "diagnostics_hint": diag_hint,
            })

        ranked.sort(key=lambda r: (r["mdl_complexity"], r["ast_edit_distance"], r["candidate_id"]))
        return ranked[: max(1, int(max_candidates))]

    @staticmethod
    def _eval_passing_preservation(
        *,
        oracle: CEGISMetamorphicOracle,
        orig_source: str,
        cand_source: str,
        fn_name: str,
        passing_inputs: Sequence[Tuple[Any, ...]],
        authorized: bool,
        orig_eval_cache: Optional[Tuple[bool, Optional[List[Any]], str]] = None,
    ) -> Tuple[bool, str]:
        if not passing_inputs:
            return True, "no_passing_inputs"
        inp_list = list(passing_inputs)
        if orig_eval_cache is not None:
            ok_orig, outs_orig, _err_orig = orig_eval_cache
        else:
            ok_orig, outs_orig, _err_orig = oracle._run_batch(orig_source, fn_name, inp_list, authorized=authorized)
        ok_cand, outs_cand, err_cand = oracle._run_batch(cand_source, fn_name, inp_list, authorized=authorized)
        if not ok_cand or outs_cand is None:
            return False, f"passing_regression_error:{err_cand}"
        if ok_orig and outs_orig is not None:
            if len(outs_orig) != len(outs_cand):
                return False, "passing_output_length_mismatch"
            for exp_v, got_v in zip(outs_orig, outs_cand):
                if (isinstance(exp_v, bool) is not isinstance(got_v, bool)) or exp_v != got_v:
                    return False, f"passing_output_changed:expected={exp_v},got={got_v}"
        return True, "passing_preserved"

    @classmethod
    def synthesize_repair(
        cls,
        *,
        source_code: str,
        fn_name: str,
        failing_inputs: Sequence[Tuple[Any, ...]] = (),
        passing_inputs: Sequence[Tuple[Any, ...]] = (),
        property_kind: str = "non_exception",
        diagnostics: Optional[Dict[str, Any]] = None,
        grammar_families: Sequence[str] = DEFAULT_GRAMMAR_FAMILIES,
        max_candidates: int = 32,
        min_scsc_score: float = 0.75,
        min_mutation_score: float = 0.0,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        authorized: bool = False,
        enable_egraph_pruning: bool = True,
        enable_cegis_refinement: bool = True,
    ) -> Dict[str, Any]:
        """Synthesize minimal AST repair verified sequentially across AST+DBM+DPLL(T)+CEGIS+SCSC."""
        t0 = time.perf_counter()

        def _fail(reason: str, **extra: Any) -> Dict[str, Any]:
            base = {
                "synthesized": False,
                "verified": False,
                "status": reason.upper(),
                "reason": reason,
                "fn_name": str(fn_name or ""),
                "patched_source": None,
                "selected_candidate": None,
                "scsc_score": 0.0,
                "candidates_generated": 0,
                "candidates_evaluated": 0,
                "egraph_pruned_count": 0,
                "cegis_rounds_used": 0,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
            base.update(extra)
            base["is_authorization_grant"] = False
            return base

        if authorized is not True:
            return _fail("unauthorized_synthesis")
        if diagnostics is not None and not isinstance(diagnostics, Mapping):
            return _fail("malformed_diagnostics_spec")
        if (
            not isinstance(source_code, str)
            or not source_code.strip()
            or not isinstance(fn_name, str)
            or not fn_name.strip()
            or not isinstance(grammar_families, (list, tuple, set, frozenset))
        ):
            return _fail("empty_or_malformed_source_fn_grammar")
        if (
            isinstance(failing_inputs, (str, bytes, dict))
            or failing_inputs is None
            or not isinstance(failing_inputs, Sequence)
            or isinstance(passing_inputs, (str, bytes, dict))
            or passing_inputs is None
            or not isinstance(passing_inputs, Sequence)
        ):
            return _fail("malformed_probe_inputs")
        if (
            isinstance(max_candidates, bool)
            or isinstance(min_scsc_score, bool)
            or isinstance(min_mutation_score, bool)
            or not isinstance(enable_egraph_pruning, bool)
            or not isinstance(enable_cegis_refinement, bool)
        ):
            return _fail("invalid_synthesis_hyperparams")
        try:
            if isinstance(max_candidates, float):
                return _fail("invalid_synthesis_hyperparams")
            max_c = int(max_candidates)
            min_scsc = float(min_scsc_score)
            min_mut = float(min_mutation_score)
        except (TypeError, ValueError, OverflowError):
            return _fail("invalid_synthesis_hyperparams")
        if max_c < 1 or not (math.isfinite(min_scsc) and 0.0 <= min_scsc <= 1.0) or not (math.isfinite(min_mut) and 0.0 <= min_mut <= 1.0):
            return _fail("invalid_synthesis_hyperparams")

        try:
            source_tree = ast.parse(source_code)
        except SyntaxError as exc:
            return _fail(f"invalid_input_syntax:{exc.msg}")

        candidates = cls._enumerate_grammar_candidates(
            source_code=source_code,
            fn_name=fn_name,
            grammar_families=grammar_families,
            property_kind=property_kind,
            diagnostics=diagnostics,
            max_candidates=max_c,
            source_tree=source_tree,
        )
        if not candidates:
            return _fail("no_applicable_grammar_candidates")

        generated_cnt = len(candidates)
        pruned_cnt = 0
        pruned_sigs: List[str] = []
        if enable_egraph_pruning and len(candidates) > 1:
            prune_res = EGraphEquivalencePruner.prune_equivalent_candidates(
                candidates,
                probe_inputs=(),
                fn_name=fn_name,
                authorized=True,
                enable_observational=False,
            )
            if prune_res.get("valid"):
                candidates = list(prune_res["kept_candidates"])
                pruned_cnt = int(prune_res["pruned_count"])
                pruned_sigs = list(prune_res.get("pruned_e_class_signatures", []))

        oracle = CEGISMetamorphicOracle()
        all_probes: List[Tuple[Any, ...]] = []
        seen_probes: set[str] = set()
        for raw_p in list(failing_inputs) + list(passing_inputs):
            if not isinstance(raw_p, (list, tuple)):
                return _fail("malformed_probe_inputs")
            tup_p = tuple(raw_p)
            p_key = json.dumps(tup_p, sort_keys=True, default=repr)
            if p_key not in seen_probes:
                seen_probes.add(p_key)
                all_probes.append(tup_p)
        has_explicit_probes = bool(all_probes)
        evaluated_cnt = 0
        rejected_reasons: List[Dict[str, str]] = []
        cegis_rounds = 0
        discovered_cxs: List[List[Any]] = []

        diag_dict = diagnostics if isinstance(diagnostics, dict) else {}
        seq_bounds = diag_dict.get("seq_bounds") if isinstance(diag_dict.get("seq_bounds"), dict) else None
        contract_cnf = diag_dict.get("contract_cnf")
        theory_atoms = diag_dict.get("theory_atoms")

        def _default_mut_probes(arity: int) -> List[Tuple[Any, ...]]:
            vals = (-2, -1, 0, 1, 2, 10)
            if arity <= 0:
                return [()]
            if arity == 1:
                return [(v,) for v in vals]
            return [tuple(vals[(i + k) % len(vals)] for k in range(arity)) for i in range(len(vals))]

        passing_input_list = list(passing_inputs)
        orig_passing_cache: Optional[Tuple[bool, Optional[List[Any]], str]] = None

        for cand in candidates:
            evaluated_cnt += 1
            psrc = cand["patched_source"]

            # Fast CEGIS feedback screen: reject early against previously accumulated ddmin counterexamples
            if enable_cegis_refinement and discovered_cxs and (property_kind != "monotonic" or len(discovered_cxs) >= 2):
                pre_ceg = oracle.falsify(
                    source_code=psrc,
                    fn_name=fn_name,
                    test_inputs=[tuple(c) for c in discovered_cxs],
                    property_kind=property_kind,
                    authorized=True,
                )
                if not pre_ceg.get("verified"):
                    cegis_rounds += 1
                    rejected_reasons.append({
                        "candidate_id": cand["candidate_id"],
                        "reason": f"cached_cegis:{pre_ceg.get('failure_reason')}",
                    })
                    continue

            eff_cegis_inputs = (
                all_probes
                if (has_explicit_probes and (property_kind != "monotonic" or len(all_probes) >= 2))
                else None
            )

            # Gate (1) + (2) + (3) + (4) unified through NeuroSymbolicPatchGate
            gate_res = NeuroSymbolicPatchGate.audit_patch(
                new_source=psrc,
                old_source=source_code,
                contract_cnf=contract_cnf,
                theory_atoms=theory_atoms,
                seq_bounds=seq_bounds,
                fn_name=fn_name,
                cegis_inputs=eff_cegis_inputs,
                property_kind=property_kind,
                authorized=True,
                min_mutation_score=min_mut,
                run_mutation_probe=(min_mut > 0.0 and eff_cegis_inputs is not None),
                old_test_source=old_test_source,
                new_test_source=new_test_source,
                caller_sources=caller_sources,
            )
            if enable_cegis_refinement:
                cegis_rounds += 1
                ceg_blk = gate_res.get("cegis") or {}
                if not gate_res.get("verified") and isinstance(ceg_blk, dict) and ceg_blk.get("minimal_counterexample") is not None:
                    mcx = list(ceg_blk["minimal_counterexample"])
                    mcx_k = json.dumps(mcx, sort_keys=True, default=repr)
                    if mcx_k not in seen_probes:
                        seen_probes.add(mcx_k)
                        all_probes.append(tuple(mcx))
                        discovered_cxs.append(mcx)
            if not gate_res.get("verified") or float(gate_res.get("scsc_score", 0.0)) < min_scsc:
                rejected_reasons.append({
                    "candidate_id": cand["candidate_id"],
                    "reason": ",".join(gate_res.get("block_reasons", ["below_min_scsc"])),
                })
                continue

            fn_arity = 1
            if (min_mut > 0.0 and not gate_res.get("mutation_measured")) or not has_explicit_probes:
                target_t = cls._find_target_fn(ast.parse(psrc), fn_name)
                fn_arity = len(cls._param_names(target_t)) if target_t is not None else 1

            # Ensure min_mutation_score cannot be bypassed when audit_patch used default cegis_inputs=None
            if min_mut > 0.0 and not gate_res.get("mutation_measured"):
                mut_probes = list(all_probes) if all_probes else _default_mut_probes(fn_arity)
                m_det = NeuroSymbolicPatchGate.measure_mutation_details(
                    source_code=psrc,
                    fn_name=fn_name,
                    test_inputs=mut_probes,
                    authorized=True,
                )
                kill_r = float(m_det.get("kill_ratio", 0.0))
                gate_res["mutation_measured"] = True
                gate_res["mutation_score"] = kill_r
                gate_res["surviving_mutants"] = list(m_det.get("surviving_mutants", []))
                if not math.isfinite(kill_r) or kill_r < min_mut:
                    rejected_reasons.append({
                        "candidate_id": cand["candidate_id"],
                        "reason": f"mutation_score_below_min:{kill_r}<{min_mut}",
                    })
                    continue

            # Explicit isolated execution preservation check on passing_inputs (cache orig outputs once)
            if passing_input_list and orig_passing_cache is None:
                orig_passing_cache = oracle._run_batch(source_code, fn_name, passing_input_list, authorized=True)
            pass_ok, pass_msg = cls._eval_passing_preservation(
                oracle=oracle,
                orig_source=source_code,
                cand_source=psrc,
                fn_name=fn_name,
                passing_inputs=passing_input_list,
                authorized=True,
                orig_eval_cache=orig_passing_cache,
            )
            if not pass_ok:
                rejected_reasons.append({"candidate_id": cand["candidate_id"], "reason": pass_msg})
                continue

            # Arity-safe boundary & metamorphic confirmation sweep via ProcessIsolatedSandbox
            if not has_explicit_probes and fn_arity == 1:
                full_ceg = oracle.falsify(
                    source_code=psrc,
                    fn_name=fn_name,
                    test_inputs=None,
                    property_kind=property_kind,
                    authorized=True,
                )
                if not full_ceg.get("verified"):
                    rejected_reasons.append({
                        "candidate_id": cand["candidate_id"],
                        "reason": f"metamorphic_sweep:{full_ceg.get('failure_reason')}",
                    })
                    continue

            diff_text = "".join(
                difflib.unified_diff(
                    source_code.splitlines(keepends=True),
                    psrc.splitlines(keepends=True),
                    fromfile=f"{fn_name}.orig.py",
                    tofile=f"{fn_name}.repaired.py",
                )
            )
            selected = RepairCandidate(
                candidate_id=cand["candidate_id"],
                family=cand["family"],
                rule_tag=cand["rule_tag"],
                patched_source=psrc,
                ast_edit_distance=cand["ast_edit_distance"],
                zlib_delta_bytes=cand["zlib_delta_bytes"],
                mdl_complexity=cand["mdl_complexity"],
                eclass_signature=cand.get("eclass_signature", ""),
                egraph_pruned_duplicates=pruned_cnt,
                is_authorization_grant=False,
            )
            return {
                "synthesized": True,
                "verified": True,
                "status": "SYNTHESIS_VERIFIED",
                "fn_name": fn_name,
                "patched_source": psrc,
                "unified_diff": diff_text,
                "selected_candidate": {
                    "candidate_id": selected.candidate_id,
                    "family": selected.family,
                    "rule_tag": selected.rule_tag,
                    "ast_edit_distance": selected.ast_edit_distance,
                    "zlib_delta_bytes": selected.zlib_delta_bytes,
                    "mdl_complexity": selected.mdl_complexity,
                    "eclass_signature": selected.eclass_signature,
                },
                "scsc_score": float(gate_res["scsc_score"]),
                "verification_report": gate_res,
                "candidates_generated": generated_cnt,
                "candidates_evaluated": evaluated_cnt,
                "egraph_pruned_count": pruned_cnt,
                "pruned_e_class_signatures": pruned_sigs,
                "cegis_rounds_used": cegis_rounds,
                "accumulated_counterexamples": discovered_cxs,
                "passing_preserved": True,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        return _fail(
            "synthesis_exhausted",
            candidates_generated=generated_cnt,
            candidates_evaluated=evaluated_cnt,
            egraph_pruned_count=pruned_cnt,
            pruned_e_class_signatures=pruned_sigs,
            cegis_rounds_used=cegis_rounds,
            accumulated_counterexamples=discovered_cxs,
            rejected_sample=rejected_reasons[:5],
        )


class EGraphEquivalencePruner:
    """Observational-equivalence & Versioned E-Graph pruner for SyGuS expression/AST candidates."""

    @staticmethod
    def _register_stmt_egraph(
        target: ast.FunctionDef | ast.AsyncFunctionDef,
        eg: TopoVersionedEGraphEngine,
    ) -> List[Tuple[str, int]]:
        params = SyGuSProgramSynthesizer._param_names(target)
        alpha_env = {p: f"__arg_{i}" for i, p in enumerate(params)}
        loc_tags: List[Tuple[str, int]] = []

        def _collect(stmts: Sequence[ast.stmt]) -> None:
            for st in stmts:
                if isinstance(st, ast.Return):
                    eid = eg.add_expr(st.value, branch="root", alpha_env=alpha_env) if st.value is not None else -1
                    loc_tags.append(("Ret", eid))
                elif isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                    vnm = st.targets[0].id
                    anm = alpha_env.setdefault(vnm, f"__loc_{len(alpha_env)}")
                    eid = eg.add_expr(st.value, branch="root", alpha_env=alpha_env)
                    loc_tags.append((f"Asn:{anm}", eid))
                elif isinstance(st, ast.If):
                    eid = eg.add_expr(st.test, branch="root", alpha_env=alpha_env)
                    loc_tags.append(("IfT", eid))
                    _collect(st.body)
                    loc_tags.append(("IfElse", -1))
                    _collect(st.orelse)
                    loc_tags.append(("IfEnd", -1))
                elif isinstance(st, ast.Expr):
                    eid = eg.add_expr(st.value, branch="root", alpha_env=alpha_env)
                    loc_tags.append(("Expr", eid))
                elif isinstance(st, ast.AugAssign):
                    tid = eg.add_expr(st.target, branch="root", alpha_env=alpha_env)
                    vid = eg.add_expr(st.value, branch="root", alpha_env=alpha_env)
                    nid = eg.add_enode(f"Aug:{type(st.op).__name__}", (tid, vid), branch="root")
                    loc_tags.append((f"AugAssign:{type(st.op).__name__}", nid))
                elif isinstance(st, ast.Raise):
                    xid = eg.add_expr(st.exc, branch="root", alpha_env=alpha_env) if st.exc is not None else -1
                    cid = eg.add_expr(st.cause, branch="root", alpha_env=alpha_env) if st.cause is not None else -1
                    nid = eg.add_enode("RaiseStmt", (xid, cid), branch="root")
                    loc_tags.append(("Raise", nid))
                elif isinstance(st, ast.Assert):
                    tid = eg.add_expr(st.test, branch="root", alpha_env=alpha_env)
                    loc_tags.append(("Assert", tid))
                elif isinstance(st, ast.While):
                    tid = eg.add_expr(st.test, branch="root", alpha_env=alpha_env)
                    loc_tags.append(("WhileT", tid))
                    _collect(st.body)
                    loc_tags.append(("WhileElse", -1))
                    _collect(st.orelse)
                    loc_tags.append(("WhileEnd", -1))
                elif isinstance(st, ast.For):
                    iid = eg.add_expr(st.iter, branch="root", alpha_env=alpha_env)
                    tid = eg.add_expr(st.target, branch="root", alpha_env=alpha_env)
                    loc_tags.append((f"For:{tid}", iid))
                    _collect(st.body)
                    loc_tags.append(("ForElse", -1))
                    _collect(st.orelse)
                    loc_tags.append(("ForEnd", -1))
                else:
                    nid = eg.add_enode("StmtDigest", (), val=f"{type(st).__name__}:{ast.unparse(st)}", branch="root")
                    loc_tags.append((type(st).__name__, nid))

        _collect(target.body)
        return loc_tags

    @classmethod
    def canonicalize_function_expr(
        cls,
        source_code: str,
        fn_name: str,
        *,
        engine: Optional[TopoVersionedEGraphEngine] = None,
    ) -> str:
        """Canonicalize function AST expressions modulo VersionedEGraphEngine identities and alpha-renaming."""
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return ""
        target = SyGuSProgramSynthesizer._find_target_fn(tree, fn_name)
        if target is None:
            return ""
        eg = engine or TopoVersionedEGraphEngine()
        tags = cls._register_stmt_egraph(target, eg)
        eg.saturate("root", max_iters=6, max_nodes=4096)
        return "|".join(f"{t}:{eg.find(eid, 'root') if eid >= 0 else -1}" for t, eid in tags)

    @classmethod
    def prune_equivalent_candidates(
        cls,
        candidates: Sequence[Dict[str, Any]],
        *,
        probe_inputs: Sequence[Tuple[Any, ...]] = (),
        fn_name: str = "",
        authorized: bool = False,
        enable_observational: bool = True,
    ) -> Dict[str, Any]:
        """Collapse E-Graph & observationally-equivalent SyGuS candidates keeping lowest-MDL canonical items."""
        t0 = time.perf_counter()
        if isinstance(candidates, (str, bytes, dict)):
            return {"valid": False, "reason": "malformed_candidates_container", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
        cand_list: List[Dict[str, Any]] = []
        for c in candidates:
            if not isinstance(c, dict) or not isinstance(c.get("patched_source"), str) or not c["patched_source"].strip():
                return {"valid": False, "reason": "malformed_candidate_entry", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
            raw_mdl = c.get("mdl_complexity", 0.0)
            raw_ed = c.get("ast_edit_distance", 0)
            if isinstance(raw_mdl, bool) or isinstance(raw_ed, bool):
                return {"valid": False, "reason": "boolean_mdl_or_edit_distance", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
            try:
                mdl_f = float(raw_mdl)
                ed_i = int(raw_ed)
            except (TypeError, ValueError):
                return {"valid": False, "reason": "non_numeric_mdl_or_edit_distance", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
            if not math.isfinite(mdl_f):
                return {"valid": False, "reason": "non_finite_mdl_complexity", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
            item = dict(c)
            item["mdl_complexity"] = mdl_f
            item["ast_edit_distance"] = ed_i
            cand_list.append(item)
        if not cand_list:
            return {"valid": False, "reason": "empty_candidates", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}

        ordered = sorted(
            cand_list,
            key=lambda c: (c["mdl_complexity"], c["ast_edit_distance"], str(c.get("candidate_id", ""))),
        )
        shared_eg = TopoVersionedEGraphEngine()
        obs_active = (authorized is True) and bool(enable_observational) and bool(probe_inputs)
        oracle = CEGISMetamorphicOracle() if obs_active else None

        prep: List[Tuple[Dict[str, Any], Optional[List[Tuple[str, int]]], str]] = []
        for c in ordered:
            psrc = c["patched_source"]
            try:
                tree = ast.parse(psrc)
            except SyntaxError as exc:
                return {"valid": False, "reason": f"candidate_syntax_error:{exc.msg}", "kept_candidates": [], "pruned_count": 0, "observational_executed": False, "is_authorization_grant": False}
            target = SyGuSProgramSynthesizer._find_target_fn(tree, fn_name) if fn_name else None
            if target is None:
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        target = node
                        break
            if target is None:
                prep.append((c, None, ""))
                continue
            prep.append((c, cls._register_stmt_egraph(target, shared_eg), target.name))

        sat_res = shared_eg.saturate("root", max_iters=6, max_nodes=4096)

        kept: List[Dict[str, Any]] = []
        seen_struct: Dict[str, Optional[str]] = {}
        seen_obs: set[str] = set()
        pruned_sigs: List[str] = []
        pruned_cnt = 0

        for c, loc_tags, res_fn in prep:
            if loc_tags is None:
                struct_sig = f"raw:{hashlib.sha256(c['patched_source'].encode('utf-8')).hexdigest()[:16]}"
            else:
                struct_sig = "|".join(
                    f"{tag}:{shared_eg.find(eid, 'root') if eid >= 0 else -1}" for tag, eid in loc_tags
                )
            e_hash = hashlib.sha256(struct_sig.encode("utf-8")).hexdigest()[:16]

            obs_sig: Optional[str] = None
            if oracle is not None and res_fn:
                ok_b, outs_b, _err_b = oracle._run_batch(c["patched_source"], res_fn, list(probe_inputs), authorized=True)
                if ok_b and outs_b is not None:
                    obs_sig = hashlib.sha256(json.dumps(outs_b, sort_keys=True, default=repr).encode("utf-8")).hexdigest()[:16]

            if struct_sig in seen_struct:
                prev_obs = seen_struct[struct_sig]
                if not obs_active or obs_sig is None or prev_obs is None or prev_obs == obs_sig:
                    pruned_cnt += 1
                    pruned_sigs.append(e_hash)
                    continue

            if obs_sig is not None and obs_sig in seen_obs:
                pruned_cnt += 1
                pruned_sigs.append(obs_sig)
                continue

            if struct_sig not in seen_struct:
                seen_struct[struct_sig] = obs_sig
            if obs_sig is not None:
                seen_obs.add(obs_sig)
            c["eclass_signature"] = e_hash
            kept.append(c)

        return {
            "valid": True,
            "kept_candidates": kept,
            "pruned_count": pruned_cnt,
            "pruned_e_class_signatures": pruned_sigs,
            "egraph_rewrites_applied": int(sat_res.get("rewrites_applied", 0)),
            "observational_executed": obs_active,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


PCPC_LEAF_KEYS: Tuple[str, ...] = (
    "pre_source_sha256",
    "post_source_sha256",
    "unified_diff_sha256",
    "dbm_proof_sha256",
    "dpllt_cert_sha256",
    "cegis_trace_sha256",
    "mutation_report_sha256",
    "scsc_score_sha256",
    "evidence_ledger_head_sha256",
)


_PCPC_VOLATILE_KEYS: frozenset[str] = frozenset({"elapsed_ms", "duration_ms", "ts_utc", "timestamp", "sandbox_dir"})


def _normalize_canonical_obj(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return {
            str(k): _normalize_canonical_obj(v)
            for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))
            if str(k) not in _PCPC_VOLATILE_KEYS
        }
    if isinstance(obj, (list, tuple)):
        return [_normalize_canonical_obj(x) for x in obj]
    if isinstance(obj, (set, frozenset)):
        normed = [_normalize_canonical_obj(x) for x in obj]
        return sorted(normed, key=lambda x: json.dumps(x, sort_keys=True, default=repr))
    if isinstance(obj, float) and not math.isfinite(obj):
        return "__NON_FINITE_FLOAT__"
    return obj


def pcpc_canonical_json(obj: Any) -> bytes:
    """Deterministic UTF-8 canonical JSON encoding for cryptographic PCPC hashing."""
    return json.dumps(_normalize_canonical_obj(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=repr).encode("utf-8")


def pcpc_sha256_text(text: str) -> str:
    """Compute SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pcpc_compute_merkle_root(leaves: Mapping[str, str]) -> str:
    """Compute domain-separated binary SHA-256 Merkle root over canonical ordered leaves."""
    if not isinstance(leaves, Mapping) or not leaves:
        raise ValueError("merkle_leaves must be a non-empty mapping")
    ordered_keys = sorted(str(k) for k in leaves.keys())
    level: List[bytes] = []
    for k in ordered_keys:
        v = str(leaves[k])
        if len(v) != 64 or any(c not in "0123456789abcdef" for c in v):
            raise ValueError(f"Invalid SHA-256 hex leaf for {k}")
        node_bytes = hashlib.sha256(b"APEX_V34_PCPC_LEAF:" + k.encode("utf-8") + b":" + v.encode("ascii")).digest()
        level.append(node_bytes)
    while len(level) > 1:
        nxt: List[bytes] = []
        for idx in range(0, len(level), 2):
            left = level[idx]
            right = level[idx + 1] if (idx + 1) < len(level) else left
            nxt.append(hashlib.sha256(b"APEX_V34_PCPC_NODE:" + left + right).digest())
        level = nxt
    return level[0].hex()


class ProofCarryingPatchCompiler:
    """SHA-256 Merkle Proof-Carrying Patch Certificate (PCPC) compiler."""

    CERTIFICATE_VERSION: str = "1.0"
    REQUIRED_LEAF_KEYS: Tuple[str, ...] = PCPC_LEAF_KEYS

    @staticmethod
    def _canonical_unified_diff(pre_source: str, post_source: str) -> str:
        return "".join(
            difflib.unified_diff(
                pre_source.splitlines(keepends=True),
                post_source.splitlines(keepends=True),
                fromfile="pre_source.py",
                tofile="post_source.py",
            )
        )

    @classmethod
    def compile_certificate(
        cls,
        *,
        task_id: str,
        pre_source: str,
        post_source: str,
        fn_name: Optional[str] = None,
        verification_report: Dict[str, Any],
        evidence_ledger_head: str = "GENESIS",
    ) -> Dict[str, Any]:
        """Compile an immutable SHA-256 Merkle Proof-Carrying Patch Certificate."""
        t0 = time.perf_counter()

        def _fail(reason: str) -> Dict[str, Any]:
            return {
                "compiled": False,
                "verified": False,
                "status": "COMPILATION_BLOCKED",
                "reason": reason,
                "certificate": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if not isinstance(task_id, str) or not task_id.strip():
            return _fail("invalid_task_id")
        if not isinstance(pre_source, str) or not pre_source.strip():
            return _fail("invalid_pre_source")
        if not isinstance(post_source, str) or not post_source.strip():
            return _fail("invalid_post_source")
        try:
            ast.parse(post_source)
        except SyntaxError:
            return _fail("invalid_post_source_syntax")
        if fn_name is not None and not isinstance(fn_name, str):
            return _fail("invalid_fn_name")
        if not isinstance(evidence_ledger_head, str) or not evidence_ledger_head.strip():
            return _fail("invalid_evidence_ledger_head")
        if not isinstance(verification_report, Mapping):
            return _fail("invalid_verification_report")
        if verification_report.get("is_authorization_grant") is True:
            return _fail("authorization_grant_in_report_forbidden")
        if verification_report.get("verified") is not True:
            return _fail("unverified_patch_cannot_be_certified")
        raw_blocks = verification_report.get("block_reasons")
        if raw_blocks is not None:
            if isinstance(raw_blocks, (list, tuple, set)):
                if len(raw_blocks) > 0:
                    return _fail("verification_has_block_reasons")
            elif isinstance(raw_blocks, str):
                if raw_blocks.strip():
                    return _fail("verification_has_block_reasons")
            elif bool(raw_blocks):
                return _fail("verification_has_block_reasons")
        raw_verdict = verification_report.get("verdict")
        if raw_verdict is not None:
            verdict_norm = str(raw_verdict).strip().upper()
            if verdict_norm not in {"PATCH_ASSURED", "VERIFIED", "ASSURED", "PASSED", "OK"}:
                return _fail(f"verification_verdict_blocked:{verdict_norm}")
        raw_scsc = verification_report.get("scsc_score")
        if isinstance(raw_scsc, bool) or not isinstance(raw_scsc, (int, float)):
            return _fail("missing_or_invalid_scsc_score")
        scsc_f = float(raw_scsc)
        if not math.isfinite(scsc_f) or scsc_f <= 0.0 or scsc_f > 1.0 + 1e-9:
            return _fail("non_finite_or_out_of_range_scsc_score")
        scsc_rounded = round(min(1.0, max(0.0, scsc_f)), 6)
        if scsc_rounded <= 0.0:
            return _fail("non_finite_or_out_of_range_scsc_score")

        fn_norm = fn_name.strip() if isinstance(fn_name, str) and fn_name.strip() else "__module__"
        task_norm = task_id.strip()
        ledger_head = evidence_ledger_head.strip()

        diff_text = cls._canonical_unified_diff(pre_source, post_source)
        scsc_factors = verification_report.get("scsc_factors") if isinstance(verification_report.get("scsc_factors"), Mapping) else {}
        dbm_payload = (
            verification_report.get("relational_analysis")
            if verification_report.get("relational_analysis") is not None
            else verification_report.get("symbolic_verification", {"dbm_safe": scsc_factors.get("dbm_safe")})
        )
        dpllt_payload = (
            verification_report.get("dpllt_result")
            if verification_report.get("dpllt_result") is not None
            else {"dpllt_sat": scsc_factors.get("dpllt_sat")}
        )
        cegis_payload = (
            verification_report.get("cegis")
            if verification_report.get("cegis") is not None
            else {"cegis_pass": scsc_factors.get("cegis_pass")}
        )
        raw_muts = verification_report.get("surviving_mutants", [])
        if raw_muts is None:
            muts_list: List[Any] = []
        elif isinstance(raw_muts, (list, tuple, set)):
            muts_list = list(raw_muts)
        else:
            return _fail("invalid_surviving_mutants")
        mutation_payload = {
            "mutation_measured": bool(verification_report.get("mutation_measured", False)),
            "mutation_score": verification_report.get("mutation_score"),
            "surviving_mutants": muts_list,
            "oracle_integrity": verification_report.get("oracle_integrity"),
        }

        pre_hash = pcpc_sha256_text(pre_source)
        post_hash = pcpc_sha256_text(post_source)
        diff_hash = pcpc_sha256_text(diff_text)
        dbm_hash = hashlib.sha256(pcpc_canonical_json(dbm_payload)).hexdigest()
        dpllt_hash = hashlib.sha256(pcpc_canonical_json(dpllt_payload)).hexdigest()
        cegis_hash = hashlib.sha256(pcpc_canonical_json(cegis_payload)).hexdigest()
        mut_hash = hashlib.sha256(pcpc_canonical_json(mutation_payload)).hexdigest()
        scsc_hash = hashlib.sha256(
            pcpc_canonical_json(
                {
                    "certificate_version": cls.CERTIFICATE_VERSION,
                    "task_id": task_norm,
                    "fn_name": fn_norm,
                    "scsc_score": scsc_rounded,
                }
            )
        ).hexdigest()
        ledger_hash = pcpc_sha256_text(ledger_head)

        leaves: Dict[str, str] = {
            "pre_source_sha256": pre_hash,
            "post_source_sha256": post_hash,
            "unified_diff_sha256": diff_hash,
            "dbm_proof_sha256": dbm_hash,
            "dpllt_cert_sha256": dpllt_hash,
            "cegis_trace_sha256": cegis_hash,
            "mutation_report_sha256": mut_hash,
            "scsc_score_sha256": scsc_hash,
            "evidence_ledger_head_sha256": ledger_hash,
        }
        merkle_root = pcpc_compute_merkle_root(leaves)
        cert = ProofCarryingCertificate(
            certificate_version=cls.CERTIFICATE_VERSION,
            task_id=task_norm,
            fn_name=fn_norm,
            pre_source_sha256=pre_hash,
            post_source_sha256=post_hash,
            unified_diff_sha256=diff_hash,
            dbm_proof_sha256=dbm_hash,
            dpllt_cert_sha256=dpllt_hash,
            cegis_trace_sha256=cegis_hash,
            mutation_report_sha256=mut_hash,
            scsc_score=scsc_rounded,
            evidence_ledger_head=ledger_head,
            merkle_leaves=leaves,
            merkle_root=merkle_root,
            verified=True,
            is_authorization_grant=False,
        )
        cert_dict = asdict(cert)
        return {
            "compiled": True,
            "verified": True,
            "status": "PCPC_COMPILED",
            "merkle_root": merkle_root,
            "leaf_count": len(leaves),
            "certificate": cert_dict,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ProofCarryingPatchVerifier:
    """Offline O(1) Merkle SHA-256 PCPC verifier detecting tamper and base-file drift."""

    STATUS_VERIFIED: str = "VERIFIED"
    STATUS_TAMPER: str = "TAMPER_DETECTED"
    STATUS_BASE_DRIFT: str = "BASE_DRIFT_DETECTED"
    STATUS_POST_DRIFT: str = "POST_DRIFT_DETECTED"
    STATUS_LEDGER_DRIFT: str = "LEDGER_DRIFT_DETECTED"
    STATUS_INVALID_SCHEMA: str = "INVALID_CERTIFICATE_SCHEMA"
    REQUIRED_LEAF_KEYS: Tuple[str, ...] = PCPC_LEAF_KEYS

    @staticmethod
    def _is_sha256_hex(val: Any) -> bool:
        return isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdef" for c in val)

    @classmethod
    def validate_leaf_schema(cls, certificate: Mapping[str, Any]) -> Tuple[bool, str]:
        """Validate required PCPC certificate keys, SHA-256 hex format, and non-authorization flag."""
        if not isinstance(certificate, Mapping):
            return False, "certificate_not_mapping"
        if certificate.get("is_authorization_grant") is not False:
            return False, "authorization_grant_must_be_false"
        if certificate.get("verified") is not True:
            return False, "certificate_not_verified"
        raw_blocks = certificate.get("block_reasons")
        if isinstance(raw_blocks, (list, tuple, set)) and len(raw_blocks) > 0:
            return False, "certificate_has_block_reasons"
        raw_verdict = certificate.get("verdict")
        if raw_verdict is not None and str(raw_verdict).strip().upper() not in {"PATCH_ASSURED", "VERIFIED", "ASSURED", "PASSED", "OK"}:
            return False, f"certificate_verdict_blocked:{raw_verdict}"
        leaves = certificate.get("merkle_leaves")
        if not isinstance(leaves, Mapping) or set(leaves.keys()) != set(cls.REQUIRED_LEAF_KEYS):
            return False, "invalid_or_missing_merkle_leaves"
        for k in cls.REQUIRED_LEAF_KEYS:
            if not cls._is_sha256_hex(leaves.get(k)):
                return False, f"malformed_leaf_hash:{k}"
        if not cls._is_sha256_hex(certificate.get("merkle_root")):
            return False, "malformed_merkle_root"
        return True, "ok"

    @classmethod
    def verify_certificate(
        cls,
        certificate: Dict[str, Any],
        *,
        pre_source: Optional[str] = None,
        post_source: Optional[str] = None,
        expected_ledger_head: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Offline O(1) Merkle SHA-256 PCPC verifier detecting tamper and base-file drift."""
        t0 = time.perf_counter()

        def _reject(status: str, reason: str) -> Dict[str, Any]:
            return {
                "valid": False,
                "verified": False,
                "status": status,
                "reason": reason,
                "merkle_root": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        ok_schema, schema_reason = cls.validate_leaf_schema(certificate)
        if not ok_schema:
            return _reject(cls.STATUS_INVALID_SCHEMA, schema_reason)

        leaves = certificate["merkle_leaves"]
        top_to_leaf = (
            ("pre_source_sha256", "pre_source_sha256"),
            ("post_source_sha256", "post_source_sha256"),
            ("unified_diff_sha256", "unified_diff_sha256"),
            ("dbm_proof_sha256", "dbm_proof_sha256"),
            ("dpllt_cert_sha256", "dpllt_cert_sha256"),
            ("cegis_trace_sha256", "cegis_trace_sha256"),
            ("mutation_report_sha256", "mutation_report_sha256"),
        )
        for top_key, leaf_key in top_to_leaf:
            val = certificate.get(top_key)
            if not cls._is_sha256_hex(val) or not hmac.compare_digest(str(val), str(leaves[leaf_key])):
                return _reject(cls.STATUS_TAMPER, f"field_leaf_mismatch:{top_key}")

        ver = certificate.get("certificate_version")
        task_id = certificate.get("task_id")
        fn_name = certificate.get("fn_name")
        scsc_raw = certificate.get("scsc_score")
        ledger_head = certificate.get("evidence_ledger_head")
        if ver != ProofCarryingPatchCompiler.CERTIFICATE_VERSION:
            return _reject(cls.STATUS_TAMPER, f"unexpected_certificate_version:{ver}")
        if not isinstance(task_id, str) or not task_id.strip():
            return _reject(cls.STATUS_INVALID_SCHEMA, "invalid_task_id")
        if not isinstance(fn_name, str) or not fn_name.strip():
            return _reject(cls.STATUS_INVALID_SCHEMA, "invalid_fn_name")
        if isinstance(scsc_raw, bool) or not isinstance(scsc_raw, (int, float)):
            return _reject(cls.STATUS_INVALID_SCHEMA, "invalid_scsc_score")
        scsc_f = float(scsc_raw)
        if not math.isfinite(scsc_f) or scsc_f <= 0.0 or scsc_f > 1.0 + 1e-9:
            return _reject(cls.STATUS_INVALID_SCHEMA, "out_of_range_scsc_score")
        if scsc_f != round(scsc_f, 6):
            return _reject(cls.STATUS_TAMPER, "subprecision_scsc_score_tamper")
        if not isinstance(ledger_head, str) or not ledger_head.strip():
            return _reject(cls.STATUS_INVALID_SCHEMA, "invalid_evidence_ledger_head")

        expected_scsc_leaf = hashlib.sha256(
            pcpc_canonical_json(
                {
                    "certificate_version": ver,
                    "task_id": task_id,
                    "fn_name": fn_name,
                    "scsc_score": round(scsc_f, 6),
                }
            )
        ).hexdigest()
        if not hmac.compare_digest(expected_scsc_leaf, str(leaves["scsc_score_sha256"])):
            return _reject(cls.STATUS_TAMPER, "metadata_scsc_leaf_mismatch")

        expected_ledger_leaf = pcpc_sha256_text(ledger_head)
        if not hmac.compare_digest(expected_ledger_leaf, str(leaves["evidence_ledger_head_sha256"])):
            return _reject(cls.STATUS_TAMPER, "ledger_head_leaf_mismatch")

        try:
            recomputed_root = pcpc_compute_merkle_root(leaves)
        except (ValueError, TypeError, KeyError) as exc:
            return _reject(cls.STATUS_INVALID_SCHEMA, f"merkle_recompute_error:{exc}")
        if not hmac.compare_digest(recomputed_root, str(certificate["merkle_root"])):
            return _reject(cls.STATUS_TAMPER, "merkle_root_mismatch")

        if pre_source is not None:
            if not isinstance(pre_source, str):
                return _reject(cls.STATUS_BASE_DRIFT, "pre_source_not_str")
            if not hmac.compare_digest(pcpc_sha256_text(pre_source), str(leaves["pre_source_sha256"])):
                return _reject(cls.STATUS_BASE_DRIFT, "pre_source_sha256_mismatch")

        if post_source is not None:
            if not isinstance(post_source, str):
                return _reject(cls.STATUS_POST_DRIFT, "post_source_not_str")
            if not hmac.compare_digest(pcpc_sha256_text(post_source), str(leaves["post_source_sha256"])):
                return _reject(cls.STATUS_POST_DRIFT, "post_source_sha256_mismatch")
            try:
                ast.parse(post_source)
            except SyntaxError:
                return _reject(cls.STATUS_INVALID_SCHEMA, "invalid_post_source_syntax")

        if pre_source is not None and post_source is not None:
            diff_text = ProofCarryingPatchCompiler._canonical_unified_diff(pre_source, post_source)
            if not hmac.compare_digest(pcpc_sha256_text(diff_text), str(leaves["unified_diff_sha256"])):
                return _reject(cls.STATUS_TAMPER, "recomputed_diff_hash_mismatch")

        if expected_ledger_head is not None:
            if not isinstance(expected_ledger_head, str) or not expected_ledger_head.strip():
                return _reject(cls.STATUS_LEDGER_DRIFT, "expected_ledger_head_invalid")
            if not hmac.compare_digest(expected_ledger_head.strip(), ledger_head):
                return _reject(cls.STATUS_LEDGER_DRIFT, "expected_ledger_head_mismatch")

        return {
            "valid": True,
            "verified": True,
            "status": cls.STATUS_VERIFIED,
            "reason": "ok",
            "merkle_root": recomputed_root,
            "task_id": task_id,
            "scsc_score": round(scsc_f, 6),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


__all__ = [
    "DEFAULT_GRAMMAR_FAMILIES",
    "EGraphEquivalencePruner",
    "PCPC_LEAF_KEYS",
    "ProofCarryingCertificate",
    "ProofCarryingPatchCompiler",
    "ProofCarryingPatchVerifier",
    "RepairCandidate",
    "SyGuSProgramSynthesizer",
    "SynthesisContract",
    "pcpc_canonical_json",
    "pcpc_compute_merkle_root",
    "pcpc_sha256_text",
]
