"""APEX INFINITY V33 AION-Omega Layer 1: Spectral Repository World Model & Active Submodular Context."""

from __future__ import annotations

import ast
import copy
import heapq
import hashlib
import json
import math
import re
import time
from collections import deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .v30_math_opt import SymmetricJacobiEigenSolver
from .v32_ml_stat_kalman import BranchAndBoundMILPSolver

_SKIP_DIRS = frozenset({
    "__pycache__",
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    "node_modules",
    ".apex-omega",
})

_GRAPH_EDGE_TYPES = (
    "IMPORTS",
    "CALLS",
    "INHERITS",
    "DEF_USE_SYMBOL",
    "EXCEPTION_FLOW",
    "TESTS",
    "EXECUTION_FAILURE",
)


def _canonical_abi_hash(node: ast.AST) -> str:
    """Compute canonical ABI signature hash from function/class signature & annotations."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        args_desc = []
        for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
            ann = ast.unparse(a.annotation) if a.annotation is not None else "Any"
            args_desc.append(f"{a.arg}:{ann}")
        if node.args.vararg is not None:
            ann = ast.unparse(node.args.vararg.annotation) if node.args.vararg.annotation else "Any"
            args_desc.append(f"*{node.args.vararg.arg}:{ann}")
        if node.args.kwarg is not None:
            ann = ast.unparse(node.args.kwarg.annotation) if node.args.kwarg.annotation else "Any"
            args_desc.append(f"**{node.args.kwarg.arg}:{ann}")
        ret = ast.unparse(node.returns) if node.returns is not None else "Any"
        kind = "async_fn" if isinstance(node, ast.AsyncFunctionDef) else "fn"
        sig = f"{kind}:{node.name}({','.join(args_desc)})->{ret}"
    elif isinstance(node, ast.ClassDef):
        bases = [ast.unparse(b) for b in node.bases]
        methods = sorted(
            n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        )
        sig = f"class:{node.name}({','.join(bases)})[{','.join(methods)}]"
    else:
        sig = "module"
    return hashlib.sha256(sig.encode("utf-8")).hexdigest()[:16]


def _extract_calls_def_use_exceptions(
    tree_or_body: Sequence[ast.stmt],
) -> Tuple[List[str], List[str], List[str], List[str], List[str]]:
    """Extract call names, defined symbols, referenced symbols, raised exceptions, caught exceptions."""
    calls: List[str] = []
    defs: List[str] = []
    uses: List[str] = []
    raises: List[str] = []
    catches: List[str] = []

    class _Visitor(ast.NodeVisitor):
        def visit_Call(self, node: ast.Call) -> Any:
            if isinstance(node.func, ast.Name):
                calls.append(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                calls.append(node.func.attr)
            self.generic_visit(node)

        def visit_Name(self, node: ast.Name) -> Any:
            if isinstance(node.ctx, ast.Store):
                defs.append(node.id)
            elif isinstance(node.ctx, ast.Load):
                uses.append(node.id)

        def visit_Raise(self, node: ast.Raise) -> Any:
            if node.exc is not None:
                if isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name):
                    raises.append(node.exc.func.id)
                elif isinstance(node.exc, ast.Name):
                    raises.append(node.exc.id)
                else:
                    raises.append(ast.unparse(node.exc).split("(", 1)[0])
            self.generic_visit(node)

        def visit_ExceptHandler(self, node: ast.ExceptHandler) -> Any:
            if node.type is None:
                catches.append("BaseException")
            elif isinstance(node.type, ast.Tuple):
                for elt in node.type.elts:
                    catches.append(ast.unparse(elt))
            else:
                catches.append(ast.unparse(node.type))
            self.generic_visit(node)

    visitor = _Visitor()
    for stmt in tree_or_body:
        visitor.visit(stmt)
    return (
        sorted(set(calls)),
        sorted(set(defs)),
        sorted(set(uses)),
        sorted(set(raises)),
        sorted(set(catches)),
    )


def _node_metrics(tree_or_body: Sequence[ast.stmt]) -> Tuple[int, int]:
    """Compute cyclomatic complexity and AST mutation sensitivity count."""
    branch_nodes = (
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.ExceptHandler,
        ast.With,
        ast.AsyncWith,
        ast.Assert,
        ast.BoolOp,
        ast.IfExp,
    )
    mut_nodes = (ast.Compare, ast.BinOp, ast.BoolOp, ast.UnaryOp)
    cc = 1
    muts = 0
    for stmt in tree_or_body:
        for sub in ast.walk(stmt):
            if isinstance(sub, branch_nodes):
                cc += 1
            if isinstance(sub, mut_nodes):
                muts += 1
    return cc, muts


class ASTEGraphCanonicalizer:
    """Alpha-equivalence & commutative/associative AST e-graph canonicalizer for structural clone congruence."""

    _COMMUTATIVE_BINOPS = (ast.Add, ast.Mult, ast.BitOr, ast.BitAnd, ast.BitXor)
    _ASSOCIATIVE_BINOPS = (ast.Add, ast.Mult, ast.BitOr, ast.BitAnd, ast.BitXor)
    _FLIP_CMP = {
        ast.Lt: ast.Gt,
        ast.LtE: ast.GtE,
        ast.Gt: ast.Lt,
        ast.GtE: ast.LtE,
        ast.Eq: ast.Eq,
        ast.NotEq: ast.NotEq,
    }

    @classmethod
    def _collect_local_bindings(cls, stmts: Sequence[ast.stmt]) -> List[str]:
        bound: List[str] = []
        seen: Set[str] = set()

        class _OrderVisitor(ast.NodeVisitor):
            def visit_Name(self, node: ast.Name) -> Any:
                if isinstance(node.ctx, ast.Store) and node.id not in seen:
                    seen.add(node.id)
                    bound.append(node.id)
                self.generic_visit(node)

            def visit_comprehension(self, node: ast.comprehension) -> Any:
                if isinstance(node.target, ast.Name) and node.target.id not in seen:
                    seen.add(node.target.id)
                    bound.append(node.target.id)
                self.generic_visit(node)

        ov = _OrderVisitor()
        for st in stmts:
            ov.visit(st)
        return bound

    @classmethod
    def _canon_expr(cls, expr: ast.AST, env: Dict[str, str]) -> str:
        if isinstance(expr, ast.Constant):
            return f"C({type(expr.value).__name__}:{repr(expr.value)})"
        if isinstance(expr, ast.Name):
            return f"N({env.get(expr.id, expr.id)})"
        if isinstance(expr, ast.UnaryOp):
            return f"U({type(expr.op).__name__},{cls._canon_expr(expr.operand, env)})"
        if isinstance(expr, ast.BinOp):
            op_t = type(expr.op)
            if op_t in cls._ASSOCIATIVE_BINOPS:
                terms: List[ast.AST] = []
                stack = [expr.left, expr.right]
                while stack:
                    cur = stack.pop()
                    if isinstance(cur, ast.BinOp) and isinstance(cur.op, op_t):
                        stack.append(cur.left)
                        stack.append(cur.right)
                    else:
                        terms.append(cur)
                rendered = [cls._canon_expr(t, env) for t in terms]
                if op_t in cls._COMMUTATIVE_BINOPS:
                    rendered.sort()
                return f"B({op_t.__name__},{','.join(rendered)})"
            return f"B({op_t.__name__},{cls._canon_expr(expr.left, env)},{cls._canon_expr(expr.right, env)})"
        if isinstance(expr, ast.BoolOp):
            op_t = type(expr.op)
            terms = [cls._canon_expr(v, env) for v in expr.values]
            terms.sort()
            return f"Bool({op_t.__name__},{','.join(terms)})"
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
            l_s = cls._canon_expr(expr.left, env)
            r_s = cls._canon_expr(expr.comparators[0], env)
            op_t = type(expr.ops[0])
            if op_t in cls._FLIP_CMP:
                flip_t = cls._FLIP_CMP[op_t]
                c1 = f"Cmp({op_t.__name__},{l_s},{r_s})"
                c2 = f"Cmp({flip_t.__name__},{r_s},{l_s})"
                return min(c1, c2)
            return f"Cmp({op_t.__name__},{l_s},{r_s})"
        if isinstance(expr, ast.Call):
            fn_s = cls._canon_expr(expr.func, env)
            args_s = [cls._canon_expr(a, env) for a in expr.args]
            kws_s = sorted(f"{kw.arg}={cls._canon_expr(kw.value, env)}" for kw in expr.keywords if kw.arg)
            return f"Call({fn_s};args=[{','.join(args_s)}];kw=[{','.join(kws_s)}])"
        if isinstance(expr, ast.IfExp):
            return f"IfExp({cls._canon_expr(expr.test, env)},{cls._canon_expr(expr.body, env)},{cls._canon_expr(expr.orelse, env)})"
        if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
            elts = [cls._canon_expr(e, env) for e in expr.elts]
            if isinstance(expr, ast.Set):
                elts.sort()
            return f"{type(expr).__name__}({','.join(elts)})"
        if isinstance(expr, ast.Subscript):
            return f"Sub({cls._canon_expr(expr.value, env)},{cls._canon_expr(expr.slice, env)})"
        if isinstance(expr, ast.Attribute):
            return f"Attr({cls._canon_expr(expr.value, env)},{expr.attr})"
        return ast.unparse(expr)

    @classmethod
    def _canon_stmts(cls, stmts: Sequence[ast.stmt], env: Dict[str, str]) -> List[str]:
        out: List[str] = []
        for idx, st in enumerate(stmts):
            if idx == 0 and isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str):
                continue
            if isinstance(st, ast.Return):
                out.append(f"Ret({cls._canon_expr(st.value, env) if st.value is not None else 'None'})")
            elif isinstance(st, ast.Assign):
                tgts = [cls._canon_expr(t, env) for t in st.targets]
                out.append(f"Asg({','.join(tgts)}={cls._canon_expr(st.value, env)})")
            elif isinstance(st, ast.AnnAssign) and st.value is not None:
                out.append(f"Asg({cls._canon_expr(st.target, env)}={cls._canon_expr(st.value, env)})")
            elif isinstance(st, ast.AugAssign):
                out.append(f"Aug({type(st.op).__name__},{cls._canon_expr(st.target, env)},{cls._canon_expr(st.value, env)})")
            elif isinstance(st, ast.If):
                b = ";".join(cls._canon_stmts(st.body, env))
                e = ";".join(cls._canon_stmts(st.orelse, env))
                out.append(f"If({cls._canon_expr(st.test, env)}|T:[{b}]|F:[{e}])")
            elif isinstance(st, ast.While):
                b = ";".join(cls._canon_stmts(st.body, env))
                out.append(f"While({cls._canon_expr(st.test, env)}|[{b}])")
            elif isinstance(st, ast.For):
                b = ";".join(cls._canon_stmts(st.body, env))
                out.append(f"For({cls._canon_expr(st.target, env)} in {cls._canon_expr(st.iter, env)}|[{b}])")
            elif isinstance(st, ast.Expr):
                out.append(f"Expr({cls._canon_expr(st.value, env)})")
            else:
                out.append(type(st).__name__)
        return out

    @classmethod
    def canonicalize_ast(cls, node: ast.AST) -> str:
        """Normalize alpha-bound names + commutative/associative algebra into a canonical string."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            env: Dict[str, str] = {}
            counter = 0
            for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs):
                env[a.arg] = f"a{counter}"
                counter += 1
            if node.args.vararg is not None:
                env[node.args.vararg.arg] = f"va{counter}"
                counter += 1
            if node.args.kwarg is not None:
                env[node.args.kwarg.arg] = f"kwa{counter}"
                counter += 1
            for name in cls._collect_local_bindings(node.body):
                if name not in env:
                    env[name] = f"v{counter}"
                    counter += 1
            # Simplify algebraic/Boolean single-return bodies modulo VersionedEGraphEngine identities
            stmts = [
                st for idx, st in enumerate(node.body)
                if not (idx == 0 and isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str))
            ]
            if len(stmts) == 1 and isinstance(stmts[0], ast.Return) and stmts[0].value is not None:
                eg = VersionedEGraphEngine()
                eid = eg.add_expr(stmts[0].value, alpha_env=env)
                eg.saturate(max_iters=6)
                min_ast = eg.extract_min_ast(eid, fallback=stmts[0].value)
                simp_s = cls._canon_expr(min_ast, env)
                kind = "AsyncFn" if isinstance(node, ast.AsyncFunctionDef) else "Fn"
                return f"{kind}(arity={len(node.args.posonlyargs) + len(node.args.args)}+{len(node.args.kwonlyargs)};body=[Ret({simp_s})])"
            kind = "AsyncFn" if isinstance(node, ast.AsyncFunctionDef) else "Fn"
            body_s = ";".join(cls._canon_stmts(node.body, env))
            return f"{kind}(arity={len(node.args.posonlyargs) + len(node.args.args)}+{len(node.args.kwonlyargs)};body=[{body_s}])"
        if isinstance(node, ast.Module):
            return "Mod(" + ";".join(cls.canonicalize_ast(st) for st in node.body if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef))) + ")"
        if isinstance(node, ast.expr):
            return cls._canon_expr(node, {})
        if isinstance(node, ast.stmt):
            return ";".join(cls._canon_stmts([node], {}))
        return ast.dump(node, include_attributes=False)

    @classmethod
    def e_class_id(cls, node: ast.AST) -> str:
        """Compute canonical SHA-256[:16] e-class fingerprint for AST node equivalence."""
        return hashlib.sha256(cls.canonicalize_ast(node).encode("utf-8")).hexdigest()[:16]

    @classmethod
    def group_e_classes(cls, nodes: Dict[str, ast.AST]) -> Dict[str, List[str]]:
        """Group mapping ids by identical e_class_id cleanly."""
        groups: Dict[str, List[str]] = {}
        for nid in sorted(nodes):
            ec = cls.e_class_id(nodes[nid])
            groups.setdefault(ec, []).append(nid)
        return groups


class VersionedEGraphEngine:
    """Branch-aware Versioned Union-Find & E-Graph Equality Saturation Modulo Theories."""

    _COMMUTATIVE_OPS = frozenset({"Add", "Mult", "BitAnd", "BitOr", "BitXor", "And", "Or", "Eq", "NotEq"})

    def __init__(self) -> None:
        self._next_id = 0
        self._opaque_asts: Dict[str, ast.AST] = {}
        self._branches: Dict[str, Dict[str, Any]] = {
            "root": {
                "parent": {},
                "eclasses": {},  # rep_id -> Set[Tuple[str, Tuple[int, ...], Any]]
                "hashcons": {},  # enode_tuple -> eclass_id
                "depth": 0,
                "parent_branch": None,
            }
        }

    def _get_branch(self, branch: str) -> Dict[str, Any]:
        if branch not in self._branches:
            raise ValueError(f"Unknown e-graph branch: {branch}")
        return self._branches[branch]

    def fork_branch(self, name: str, parent_branch: str = "root") -> str:
        """Create isolated copy-on-write equality context branching from parent_branch."""
        if not name or name == "root":
            raise ValueError(f"Invalid branch name: {name}")
        par = self._get_branch(parent_branch)
        self._branches[name] = {
            "parent": dict(par["parent"]),
            "eclasses": {k: set(v) for k, v in par["eclasses"].items()},
            "hashcons": dict(par["hashcons"]),
            "depth": int(par["depth"]) + 1,
            "parent_branch": parent_branch,
        }
        return name

    def branch_names(self) -> List[str]:
        return sorted(self._branches.keys())

    def find(self, eid: int, branch: str = "root") -> int:
        b = self._get_branch(branch)
        par = b["parent"]
        cur = int(eid)
        while par.get(cur, cur) != cur:
            gp = par.get(par[cur], par[cur])
            par[cur] = gp
            cur = gp
        return cur

    def _canonical_enode(
        self, op: str, children: Tuple[int, ...], val: Any, branch: str
    ) -> Tuple[str, Tuple[int, ...], Any]:
        norm_c = tuple(self.find(c, branch) for c in children)
        if op in self._COMMUTATIVE_OPS and len(norm_c) == 2 and norm_c[0] > norm_c[1]:
            norm_c = (norm_c[1], norm_c[0])
        return (op, norm_c, val)

    def add_enode(
        self, op: str, children: Sequence[int] = (), *, val: Any = None, branch: str = "root"
    ) -> int:
        b = self._get_branch(branch)
        en = self._canonical_enode(op, tuple(int(c) for c in children), val, branch)
        if en in b["hashcons"]:
            return self.find(b["hashcons"][en], branch)
        eid = self._next_id
        self._next_id += 1
        b["parent"][eid] = eid
        b["eclasses"][eid] = {en}
        b["hashcons"][en] = eid
        return eid

    def union(self, id1: int, id2: int, branch: str = "root") -> int:
        """Merge two e-classes in `branch` with full recursive congruence closure."""
        b = self._get_branch(branch)
        worklist: List[Tuple[int, int]] = [(id1, id2)]
        last_rep = self.find(id1, branch)
        while worklist:
            u, v = worklist.pop()
            r1 = self.find(u, branch)
            r2 = self.find(v, branch)
            if r1 == r2:
                last_rep = r1
                continue
            if r1 > r2:
                r1, r2 = r2, r1
            b["parent"][r2] = r1
            merged_nodes = b["eclasses"].get(r1, set()) | b["eclasses"].pop(r2, set())
            b["eclasses"][r1] = merged_nodes
            last_rep = r1
            # Rebuild hashcons entries referencing r2 -> r1 and queue congruent merges
            updates: List[Tuple[Tuple[str, Tuple[int, ...], Any], int]] = []
            for old_en, target_id in list(b["hashcons"].items()):
                op, ch, val = old_en
                new_en = self._canonical_enode(op, ch, val, branch)
                new_t = self.find(target_id, branch)
                if new_en != old_en or new_t != target_id:
                    updates.append((old_en, new_t))
                    b["hashcons"].pop(old_en, None)
                    b["eclasses"][new_t].discard(old_en)
                    b["eclasses"][new_t].add(new_en)
            for old_en, new_t in updates:
                op, ch, val = old_en
                new_en = self._canonical_enode(op, ch, val, branch)
                prev = b["hashcons"].get(new_en)
                if prev is not None and self.find(prev, branch) != self.find(new_t, branch):
                    worklist.append((prev, new_t))
                else:
                    b["hashcons"][new_en] = self.find(new_t, branch)
        return last_rep

    def add_expr(
        self, expr: ast.AST, *, branch: str = "root", alpha_env: Optional[Dict[str, str]] = None
    ) -> int:
        env = alpha_env or {}
        if isinstance(expr, ast.Constant):
            return self.add_enode("Const", (), val=(type(expr.value).__name__, expr.value), branch=branch)
        if isinstance(expr, ast.Name):
            return self.add_enode("Var", (), val=env.get(expr.id, expr.id), branch=branch)
        if isinstance(expr, ast.UnaryOp):
            c = self.add_expr(expr.operand, branch=branch, alpha_env=env)
            return self.add_enode(type(expr.op).__name__, (c,), branch=branch)
        if isinstance(expr, ast.BinOp):
            l_id = self.add_expr(expr.left, branch=branch, alpha_env=env)
            r_id = self.add_expr(expr.right, branch=branch, alpha_env=env)
            return self.add_enode(type(expr.op).__name__, (l_id, r_id), branch=branch)
        if isinstance(expr, ast.BoolOp):
            if not expr.values:
                return self.add_enode("Const", (), val=("bool", isinstance(expr.op, ast.And)), branch=branch)
            acc = self.add_expr(expr.values[0], branch=branch, alpha_env=env)
            op_name = type(expr.op).__name__
            for nxt in expr.values[1:]:
                nxt_id = self.add_expr(nxt, branch=branch, alpha_env=env)
                acc = self.add_enode(op_name, (acc, nxt_id), branch=branch)
            return acc
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
            l_id = self.add_expr(expr.left, branch=branch, alpha_env=env)
            r_id = self.add_expr(expr.comparators[0], branch=branch, alpha_env=env)
            return self.add_enode(type(expr.ops[0]).__name__, (l_id, r_id), branch=branch)
        if isinstance(expr, ast.Call):
            fn_id = self.add_expr(expr.func, branch=branch, alpha_env=env)
            arg_ids = [self.add_expr(a, branch=branch, alpha_env=env) for a in expr.args]
            if not expr.keywords:
                return self.add_enode("Call", tuple([fn_id] + arg_ids), branch=branch)
            kw_names = tuple(k.arg if k.arg is not None else "**" for k in expr.keywords)
            kw_vals = [self.add_expr(k.value, branch=branch, alpha_env=env) for k in expr.keywords]
            return self.add_enode("CallKW", tuple([fn_id] + arg_ids + kw_vals), val=(len(arg_ids), kw_names), branch=branch)
        canon_opaque = ASTEGraphCanonicalizer._canon_expr(expr, env)
        self._opaque_asts[canon_opaque] = copy.deepcopy(expr)
        return self.add_enode("Opaque", (), val=canon_opaque, branch=branch)

    def _const_matches(self, eid: int, expected: Any, branch: str, *, allow_float: bool = True) -> bool:
        rep = self.find(eid, branch)
        for op, _ch, val in self._branches[branch]["eclasses"].get(rep, ()):
            if op == "Const" and isinstance(val, tuple) and len(val) == 2:
                tp_name, raw = val
                if isinstance(expected, bool) and tp_name == "bool" and raw is expected:
                    return True
                allowed_num_types = ("int", "float") if allow_float else ("int",)
                if isinstance(expected, (int, float)) and not isinstance(expected, bool) and tp_name in allowed_num_types and raw == expected:
                    return True
        return False

    def saturate(self, branch: str = "root", *, max_iters: int = 6, max_nodes: int = 2048) -> Dict[str, Any]:
        """Run bounded equality saturation with algebraic & Boolean identities."""
        b = self._get_branch(branch)
        rewrites = 0
        iters_used = 0
        for _ in range(max(1, int(max_iters))):
            iters_used += 1
            merges: List[Tuple[int, int]] = []
            for eid in list(b["eclasses"].keys()):
                if len(b["hashcons"]) >= max_nodes:
                    break
                rep = self.find(eid, branch)
                for op, ch, _val in list(b["eclasses"].get(rep, ())):
                    if op == "Add" and len(ch) == 2:
                        if self._const_matches(ch[0], 0, branch):
                            merges.append((rep, ch[1]))
                        elif self._const_matches(ch[1], 0, branch):
                            merges.append((rep, ch[0]))
                    elif op == "Sub" and len(ch) == 2:
                        if self._const_matches(ch[1], 0, branch):
                            merges.append((rep, ch[0]))
                        elif self.find(ch[0], branch) == self.find(ch[1], branch):
                            z_id = self.add_enode("Const", (), val=("int", 0), branch=branch)
                            merges.append((rep, z_id))
                    elif op == "Mult" and len(ch) == 2:
                        if self._const_matches(ch[0], 1, branch):
                            merges.append((rep, ch[1]))
                        elif self._const_matches(ch[1], 1, branch):
                            merges.append((rep, ch[0]))
                        elif self._const_matches(ch[0], 0, branch, allow_float=False) or self._const_matches(ch[1], 0, branch, allow_float=False):
                            z_id = self.add_enode("Const", (), val=("int", 0), branch=branch)
                            merges.append((rep, z_id))
                    elif op in ("Not", "USub") and len(ch) == 1:
                        c_rep = self.find(ch[0], branch)
                        for sub_op, sub_ch, _ in list(b["eclasses"].get(c_rep, ())):
                            if sub_op == op and len(sub_ch) == 1:
                                merges.append((rep, sub_ch[0]))
                            elif op == "Not" and sub_op in ("And", "Or") and len(sub_ch) == 2:
                                dual = "Or" if sub_op == "And" else "And"
                                na = self.add_enode("Not", (sub_ch[0],), branch=branch)
                                nb = self.add_enode("Not", (sub_ch[1],), branch=branch)
                                dm = self.add_enode(dual, (na, nb), branch=branch)
                                merges.append((rep, dm))
                    elif op in ("And", "Or") and len(ch) == 2:
                        c0, c1 = self.find(ch[0], branch), self.find(ch[1], branch)
                        id_val = True if op == "And" else False
                        abs_val = not id_val
                        if c0 == c1:
                            merges.append((rep, c0))
                        elif self._const_matches(c0, id_val, branch):
                            merges.append((rep, c1))
                        elif self._const_matches(c1, id_val, branch):
                            merges.append((rep, c0))
                        elif self._const_matches(c0, abs_val, branch) or self._const_matches(c1, abs_val, branch):
                            k_id = self.add_enode("Const", (), val=("bool", abs_val), branch=branch)
                            merges.append((rep, k_id))
                        else:
                            dual = "Or" if op == "And" else "And"
                            for side, other in ((c0, c1), (c1, c0)):
                                for sop, sch, _ in list(b["eclasses"].get(side, ())):
                                    if sop == dual and len(sch) == 2 and other in (self.find(sch[0], branch), self.find(sch[1], branch)):
                                        merges.append((rep, other))
            did_merge = False
            for u, v in merges:
                if self.find(u, branch) != self.find(v, branch):
                    self.union(u, v, branch=branch)
                    rewrites += 1
                    did_merge = True
            if not did_merge or len(b["hashcons"]) >= max_nodes:
                break
        return {
            "branch": branch,
            "iterations": iters_used,
            "rewrites": rewrites,
            "enode_count": len(b["hashcons"]),
            "eclass_count": len(b["eclasses"]),
            "saturated": not did_merge,
        }

    def equivalent(
        self, expr1: ast.AST, expr2: ast.AST, *, branch: str = "root", max_iters: int = 6
    ) -> bool:
        e1 = self.add_expr(expr1, branch=branch)
        e2 = self.add_expr(expr2, branch=branch)
        self.saturate(branch=branch, max_iters=max_iters)
        return self.find(e1, branch) == self.find(e2, branch)

    def extract_min_ast(self, eid: int, *, branch: str = "root", fallback: Optional[ast.AST] = None) -> ast.AST:
        """Bottom-up minimum-AST-size extraction avoiding cyclic self-loops cleanly."""
        b = self._get_branch(branch)
        costs: Dict[int, Tuple[int, ast.AST]] = {}
        op_map: Dict[str, Any] = {
            "Add": ast.Add, "Sub": ast.Sub, "Mult": ast.Mult, "Div": ast.Div,
            "FloorDiv": ast.FloorDiv, "Mod": ast.Mod, "Pow": ast.Pow,
            "BitAnd": ast.BitAnd, "BitOr": ast.BitOr, "BitXor": ast.BitXor,
            "LShift": ast.LShift, "RShift": ast.RShift,
            "UAdd": ast.UAdd, "Invert": ast.Invert,
            "And": ast.And, "Or": ast.Or,
            "Lt": ast.Lt, "LtE": ast.LtE, "Gt": ast.Gt, "GtE": ast.GtE,
            "Eq": ast.Eq, "NotEq": ast.NotEq, "Is": ast.Is, "IsNot": ast.IsNot,
            "In": ast.In, "NotIn": ast.NotIn,
        }
        for _ in range(max(4, len(b["eclasses"]) + 2)):
            changed = False
            for cur_eid in sorted(b["eclasses"].keys()):
                rep = self.find(cur_eid, branch)
                for op, ch, val in sorted(b["eclasses"].get(rep, ()), key=lambda t: (len(t[1]), t[0])):
                    ch_reps = [self.find(c, branch) for c in ch]
                    if any(cr not in costs for cr in ch_reps):
                        continue
                    cost = 1 + sum(costs[cr][0] for cr in ch_reps)
                    if rep in costs and cost >= costs[rep][0]:
                        continue
                    built: Optional[ast.AST] = None
                    if op == "Const":
                        built = ast.Constant(value=val[1])
                    elif op == "Var":
                        built = ast.Name(id=str(val), ctx=ast.Load())
                    elif op == "Not" and len(ch_reps) == 1:
                        built = ast.UnaryOp(op=ast.Not(), operand=costs[ch_reps[0]][1])
                    elif op == "USub" and len(ch_reps) == 1:
                        built = ast.UnaryOp(op=ast.USub(), operand=costs[ch_reps[0]][1])
                    elif op in ("UAdd", "Invert") and len(ch_reps) == 1:
                        built = ast.UnaryOp(op=op_map[op](), operand=costs[ch_reps[0]][1])
                    elif op in (
                        "Add", "Sub", "Mult", "Div", "FloorDiv", "Mod", "Pow",
                        "BitAnd", "BitOr", "BitXor", "LShift", "RShift",
                    ) and len(ch_reps) == 2:
                        built = ast.BinOp(left=costs[ch_reps[0]][1], op=op_map[op](), right=costs[ch_reps[1]][1])
                    elif op in ("And", "Or") and len(ch_reps) == 2:
                        built = ast.BoolOp(op=op_map[op](), values=[costs[ch_reps[0]][1], costs[ch_reps[1]][1]])
                    elif op in ("Lt", "LtE", "Gt", "GtE", "Eq", "NotEq", "Is", "IsNot", "In", "NotIn") and len(ch_reps) == 2:
                        built = ast.Compare(left=costs[ch_reps[0]][1], ops=[op_map[op]()], comparators=[costs[ch_reps[1]][1]])
                    elif op == "Call" and len(ch_reps) >= 1:
                        built = ast.Call(func=costs[ch_reps[0]][1], args=[costs[cr][1] for cr in ch_reps[1:]], keywords=[])
                    elif op == "CallKW" and isinstance(val, tuple) and len(val) == 2:
                        n_pos_args, kw_names = val
                        if len(ch_reps) == 1 + int(n_pos_args) + len(kw_names):
                            p_args = [costs[cr][1] for cr in ch_reps[1 : 1 + int(n_pos_args)]]
                            k_args = [
                                ast.keyword(arg=(None if kn == "**" else str(kn)), value=costs[ch_reps[1 + int(n_pos_args) + i]][1])
                                for i, kn in enumerate(kw_names)
                            ]
                            built = ast.Call(func=costs[ch_reps[0]][1], args=p_args, keywords=k_args)
                    elif op == "Opaque" and not ch_reps and isinstance(val, str) and val in self._opaque_asts:
                        built = copy.deepcopy(self._opaque_asts[val])
                    if built is not None:
                        costs[rep] = (cost, built)
                        changed = True
            if not changed:
                break
        rep_target = self.find(eid, branch)
        if rep_target in costs:
            return costs[rep_target][1]
        return copy.deepcopy(fallback) if fallback is not None else ast.Constant(value=True)


_EXT_FALLBACKS = frozenset({".js", ".jsx", ".ts", ".tsx", ".cpp", ".cc", ".h", ".hpp", ".json", ".md"})
_JS_IMPORT_RE = re.compile(r"""(?:import\s+.*?\s+from\s+|require\()\s*['"]([^'"]+)['"]""")
_JS_FN_RE = re.compile(r"""(?:function\s+([A-Za-z_]\w*)|class\s+([A-Za-z_]\w*)|export\s+(?:async\s+)?function\s+([A-Za-z_]\w*))""")
_CPP_INC_RE = re.compile(r"""#include\s+[<"]([^>"]+)[>"]""")
_CPP_FN_RE = re.compile(r"""(?:class|struct)\s+([A-Za-z_]\w*)|^[A-Za-z_][\w:<>\*&\s]+\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*\{""", re.MULTILINE)
_MD_HDR_RE = re.compile(r"""^#{1,3}\s+(.+)$""", re.MULTILINE)


class ProgramWorldGraph:
    """AST-derived repository graph capturing imports, calls, inheritance, def-use, exception flow & tests."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self._module_index: Dict[str, str] = {}
        self._symbol_defs: Dict[str, List[str]] = {}
        self._exception_catchers: Dict[str, List[str]] = {}
        self._syntax_error_files: List[str] = []
        self._unreadable_files: List[str] = []
        self.e_classes: Dict[str, List[str]] = {}

    def add_failure_evidence(self, node_id: str, *, weight: float = 1.0, trace: str = "") -> None:
        """Attach runtime execution failure evidence as an explicit EXECUTION_FAILURE edge."""
        if node_id not in self.nodes:
            return
        w = max(0.0, float(weight)) if math.isfinite(float(weight)) else 1.0
        fail_id = f"fail:{node_id}"
        if fail_id not in self.nodes:
            self.nodes[fail_id] = {
                "node_id": fail_id,
                "kind": "failure",
                "name": f"failure@{self.nodes[node_id]['name']}",
                "path": self.nodes[node_id]["path"],
                "tokens": max(1, len(trace) // 4) if trace else 8,
                "signature": trace[:160],
                "abi_hash": hashlib.sha256(trace.encode("utf-8")).hexdigest()[:16],
                "raises": [],
                "catches": [],
                "defs": [],
                "uses": [],
            }
        self.edges.append({"src": fail_id, "dst": node_id, "type": "EXECUTION_FAILURE", "weight": w})

    def _resolve_module(self, dotted: str) -> Optional[str]:
        if dotted in self._module_index:
            return self._module_index[dotted]
        parts = dotted.split(".")
        for i in range(len(parts), 0, -1):
            cand = ".".join(parts[:i])
            if cand in self._module_index:
                return self._module_index[cand]
        last = parts[-1]
        for mod_name, nid in self._module_index.items():
            if mod_name == last or mod_name.endswith(f".{last}"):
                return nid
        return None

    def _safe_read_repo_file(self, path: Path) -> Optional[Tuple[Path, str, str]]:
        """Resolve, verify in-root confinement, and read a regular file safely."""
        try:
            resolved_p = path.resolve(strict=True)
            rel = resolved_p.relative_to(self.root).as_posix()
            if not resolved_p.is_file():
                return None
            raw = resolved_p.read_bytes()
            if b"\x00" in raw:
                self._unreadable_files.append(rel)
                return None
            src = raw.decode("utf-8", errors="ignore")
            return resolved_p, rel, src
        except (OSError, RuntimeError, ValueError):
            self._unreadable_files.append(path.name)
            return None

    def build_from_repo(self, *, max_files: int = 250) -> Dict[str, Any]:
        """Scan Python files under self.root and populate nodes and typed multi-layer edges."""
        self.nodes.clear()
        self.edges.clear()
        self._module_index.clear()
        self._symbol_defs.clear()
        self._exception_catchers.clear()
        self._syntax_error_files.clear()
        self._unreadable_files.clear()
        self.e_classes.clear()

        py_files: List[Path] = []
        if self.root.is_dir():
            for p in sorted(self.root.rglob("*.py")):
                try:
                    rel_parts = p.relative_to(self.root).parts
                except ValueError:
                    rel_parts = p.parts
                if any(part in _SKIP_DIRS for part in rel_parts):
                    continue
                py_files.append(p)
                if len(py_files) >= max(1, int(max_files)):
                    break

        parsed_cache: List[Tuple[Path, str, str, str, ast.Module]] = []
        for path in py_files:
            loaded = self._safe_read_repo_file(path)
            if loaded is None:
                continue
            resolved_p, rel, src = loaded
            mod_name = rel[:-3].replace("/", ".")
            if mod_name.endswith(".__init__"):
                mod_name = mod_name[:-9]
            try:
                tree = ast.parse(src, filename=rel)
            except SyntaxError:
                self._syntax_error_files.append(rel)
                continue

            is_test = path.name.startswith("test_") or "/tests/" in f"/{rel}"
            mod_id = f"mod:{rel}"
            calls_m, defs_m, uses_m, raises_m, catches_m = _extract_calls_def_use_exceptions(tree.body)
            cc_m, mut_m = _node_metrics(tree.body)
            n_lines = max(1, len(src.splitlines()))
            self.nodes[mod_id] = {
                "node_id": mod_id,
                "kind": "test" if is_test else "module",
                "name": mod_name or path.stem,
                "path": rel,
                "line_start": 1,
                "line_end": n_lines,
                "tokens": max(1, len(src) // 4),
                "signature": f"module:{mod_name or path.stem}",
                "abi_hash": _canonical_abi_hash(tree),
                "cyclomatic_complexity": cc_m,
                "mutation_sensitivity": mut_m,
                "fan_in": 0,
                "fan_out": 0,
                "calls": calls_m,
                "raises": raises_m,
                "catches": catches_m,
                "defs": defs_m,
                "uses": uses_m,
            }
            if mod_name:
                self._module_index[mod_name] = mod_id
            self._module_index[path.stem] = self._module_index.get(path.stem, mod_id)
            for c_exc in catches_m:
                self._exception_catchers.setdefault(c_exc, []).append(mod_id)

            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    cid = f"cls:{rel}:{node.name}"
                    c_src = ast.get_source_segment(src, node) or node.name
                    calls_c, defs_c, uses_c, raises_c, catches_c = _extract_calls_def_use_exceptions(node.body)
                    cc_c, mut_c = _node_metrics(node.body)
                    self.nodes[cid] = {
                        "node_id": cid,
                        "kind": "class",
                        "name": node.name,
                        "path": rel,
                        "line_start": int(getattr(node, "lineno", 1)),
                        "line_end": int(getattr(node, "end_lineno", getattr(node, "lineno", 1)) or 1),
                        "tokens": max(1, len(c_src) // 4),
                        "signature": f"class:{node.name}",
                        "abi_hash": _canonical_abi_hash(node),
                        "cyclomatic_complexity": cc_c,
                        "mutation_sensitivity": mut_c,
                        "fan_in": 0,
                        "fan_out": 0,
                        "calls": calls_c,
                        "raises": raises_c,
                        "catches": catches_c,
                        "defs": defs_c,
                        "uses": uses_c,
                    }
                    self._symbol_defs.setdefault(node.name, []).append(cid)
                    self.edges.append({"src": mod_id, "dst": cid, "type": "DEF_USE_SYMBOL", "weight": 0.8})
                    for c_exc in catches_c:
                        self._exception_catchers.setdefault(c_exc, []).append(cid)
                    for m in node.body:
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            fid = f"fn:{rel}:{node.name}.{m.name}"
                            m_src = ast.get_source_segment(src, m) or m.name
                            calls_f, defs_f, uses_f, raises_f, catches_f = _extract_calls_def_use_exceptions(m.body)
                            cc_f, mut_f = _node_metrics(m.body)
                            self.nodes[fid] = {
                                "node_id": fid,
                                "kind": "function",
                                "name": f"{node.name}.{m.name}",
                                "path": rel,
                                "line_start": int(getattr(m, "lineno", 1)),
                                "line_end": int(getattr(m, "end_lineno", getattr(m, "lineno", 1)) or 1),
                                "tokens": max(1, len(m_src) // 4),
                                "signature": f"method:{node.name}.{m.name}",
                                "abi_hash": _canonical_abi_hash(m),
                                "e_class_id": ASTEGraphCanonicalizer.e_class_id(m),
                                "cyclomatic_complexity": cc_f,
                                "mutation_sensitivity": mut_f,
                                "fan_in": 0,
                                "fan_out": 0,
                                "calls": calls_f,
                                "raises": raises_f,
                                "catches": catches_f,
                                "defs": defs_f,
                                "uses": uses_f,
                            }
                            self.e_classes.setdefault(self.nodes[fid]["e_class_id"], []).append(fid)
                            self._symbol_defs.setdefault(m.name, []).append(fid)
                            self.edges.append({"src": cid, "dst": fid, "type": "DEF_USE_SYMBOL", "weight": 0.9})
                            for c_exc in catches_f:
                                self._exception_catchers.setdefault(c_exc, []).append(fid)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fid = f"fn:{rel}:{node.name}"
                    f_src = ast.get_source_segment(src, node) or node.name
                    calls_f, defs_f, uses_f, raises_f, catches_f = _extract_calls_def_use_exceptions(node.body)
                    cc_f, mut_f = _node_metrics(node.body)
                    self.nodes[fid] = {
                        "node_id": fid,
                        "kind": "function",
                        "name": node.name,
                        "path": rel,
                        "line_start": int(getattr(node, "lineno", 1)),
                        "line_end": int(getattr(node, "end_lineno", getattr(node, "lineno", 1)) or 1),
                        "tokens": max(1, len(f_src) // 4),
                        "signature": f"fn:{node.name}",
                        "abi_hash": _canonical_abi_hash(node),
                        "e_class_id": ASTEGraphCanonicalizer.e_class_id(node),
                        "cyclomatic_complexity": cc_f,
                        "mutation_sensitivity": mut_f,
                        "fan_in": 0,
                        "fan_out": 0,
                        "calls": calls_f,
                        "raises": raises_f,
                        "catches": catches_f,
                        "defs": defs_f,
                        "uses": uses_f,
                    }
                    self.e_classes.setdefault(self.nodes[fid]["e_class_id"], []).append(fid)
                    self._symbol_defs.setdefault(node.name, []).append(fid)
                    self.edges.append({"src": mod_id, "dst": fid, "type": "DEF_USE_SYMBOL", "weight": 0.9})
                    for c_exc in catches_f:
                        self._exception_catchers.setdefault(c_exc, []).append(fid)

            parsed_cache.append((path, rel, mod_id, "test" if is_test else "module", tree))

        # Second pass: resolve cross-module & cross-symbol edges cleanly
        seen_edges: Set[Tuple[str, str, str]] = {(e["src"], e["dst"], e["type"]) for e in self.edges}

        def add_edge(src_id: str, dst_id: str, etype: str, weight: float) -> None:
            if src_id == dst_id or src_id not in self.nodes or dst_id not in self.nodes:
                return
            key = (src_id, dst_id, etype)
            if key not in seen_edges:
                seen_edges.add(key)
                self.edges.append({"src": src_id, "dst": dst_id, "type": etype, "weight": weight})

        for _path, rel, mod_id, mod_kind, tree in parsed_cache:
            for stmt in ast.walk(tree):
                if isinstance(stmt, ast.Import):
                    for alias in stmt.names:
                        tgt = self._resolve_module(alias.name)
                        if tgt:
                            add_edge(mod_id, tgt, "IMPORTS", 1.0)
                            if mod_kind == "test":
                                add_edge(mod_id, tgt, "TESTS", 1.0)
                elif isinstance(stmt, ast.ImportFrom):
                    mod_str = stmt.module or ""
                    if stmt.level > 0:
                        rel_parts = rel.split("/")[:-1]
                        up = max(0, stmt.level - 1)
                        base_parts = rel_parts[: max(0, len(rel_parts) - up)]
                        base_str = ".".join(base_parts + ([mod_str] if mod_str else []))
                    else:
                        base_str = mod_str

                    targets: List[str] = []
                    for alias in stmt.names:
                        if alias.name != "*":
                            sub_mod = f"{base_str}.{alias.name}" if base_str else alias.name
                            exact_sub = self._module_index.get(sub_mod)
                            if exact_sub:
                                targets.append(exact_sub)
                    if not targets:
                        tgt = self._resolve_module(base_str) or (self._resolve_module(mod_str) if mod_str else None)
                        if tgt:
                            targets.append(tgt)
                    for tgt in dict.fromkeys(targets):
                        add_edge(mod_id, tgt, "IMPORTS", 1.0)
                        if mod_kind == "test":
                            add_edge(mod_id, tgt, "TESTS", 1.0)
                elif isinstance(stmt, ast.ClassDef):
                    cid = f"cls:{rel}:{stmt.name}"
                    for b in stmt.bases:
                        b_name = ast.unparse(b).split(".")[-1]
                        for tgt_cid in self._symbol_defs.get(b_name, []):
                            if tgt_cid.startswith("cls:"):
                                add_edge(cid, tgt_cid, "INHERITS", 1.0)

        # Call, Def-Use & Exception Flow edges for functions/classes/modules
        for nid, data in list(self.nodes.items()):
            owner_path = data["path"]
            for callee in data.get("calls", ()):
                for tgt_id in self._symbol_defs.get(callee, ()):
                    add_edge(nid, tgt_id, "CALLS", 0.85)
                    if data["kind"] == "test":
                        add_edge(nid, tgt_id, "TESTS", 0.9)
            for used in data.get("uses", ()):
                for tgt_id in self._symbol_defs.get(used, ()):
                    if self.nodes[tgt_id]["path"] != owner_path:
                        add_edge(nid, tgt_id, "DEF_USE_SYMBOL", 0.65)
            for exc_name in data.get("raises", ()):
                for catcher_id in self._exception_catchers.get(exc_name, ()):
                    add_edge(nid, catcher_id, "EXCEPTION_FLOW", 0.75)

        # Lightweight structural extractors for JS/TS/C++/JSON/Markdown files
        non_py_count = 0
        rem_budget = max(0, int(max_files) - len(parsed_cache))
        if self.root.is_dir() and rem_budget > 0:
            for path in sorted(self.root.rglob("*")):
                if non_py_count >= rem_budget:
                    break
                if path.suffix.lower() not in _EXT_FALLBACKS:
                    continue
                try:
                    rel_parts = path.relative_to(self.root).parts
                except ValueError:
                    rel_parts = path.parts
                if any(part in _SKIP_DIRS for part in rel_parts):
                    continue
                loaded = self._safe_read_repo_file(path)
                if loaded is None:
                    continue
                _resolved_p, rel, text = loaded
                ext = path.suffix.lower()
                mod_id = f"res:{rel}"
                syms: List[str] = []
                if ext in (".js", ".jsx", ".ts", ".tsx"):
                    for m in _JS_FN_RE.finditer(text):
                        name = next((g for g in m.groups() if g), None)
                        if name:
                            syms.append(name)
                elif ext in (".cpp", ".cc", ".h", ".hpp"):
                    for m in _CPP_FN_RE.finditer(text):
                        name = next((g for g in m.groups() if g), None)
                        if name:
                            syms.append(name)
                elif ext == ".json":
                    try:
                        parsed_j = json.loads(text)
                        if isinstance(parsed_j, dict):
                            syms.extend(str(k) for k in list(parsed_j.keys())[:25])
                    except json.JSONDecodeError:
                        pass
                elif ext == ".md":
                    syms.extend(h.strip()[:64] for h in _MD_HDR_RE.findall(text)[:20])

                self.nodes[mod_id] = {
                    "node_id": mod_id,
                    "kind": "resource",
                    "name": path.stem,
                    "path": rel,
                    "line_start": 1,
                    "line_end": max(1, len(text.splitlines())),
                    "tokens": max(1, len(text) // 4),
                    "signature": f"resource:{ext}:{','.join(syms[:6])}",
                    "abi_hash": hashlib.sha256(",".join(sorted(syms)).encode("utf-8")).hexdigest()[:16],
                    "cyclomatic_complexity": (
                        1 + text.count("if ") + text.count("for ") + text.count("while ")
                        if ext in (".js", ".jsx", ".ts", ".tsx", ".cpp", ".cc", ".h", ".hpp")
                        else 1
                    ),
                    "mutation_sensitivity": 0,
                    "fan_in": 0,
                    "fan_out": 0,
                    "raises": [],
                    "catches": [],
                    "defs": sorted(set(syms)),
                    "uses": [],
                }
                for s_name in set(syms):
                    self._symbol_defs.setdefault(s_name, []).append(mod_id)
                non_py_count += 1

        # Compute fan_in / fan_out centrality across all nodes
        for e in self.edges:
            if e["src"] in self.nodes:
                self.nodes[e["src"]]["fan_out"] = self.nodes[e["src"]].get("fan_out", 0) + 1
            if e["dst"] in self.nodes:
                self.nodes[e["dst"]]["fan_in"] = self.nodes[e["dst"]].get("fan_in", 0) + 1

        clone_groups = {ec: ids for ec, ids in self.e_classes.items() if len(ids) >= 2}
        return {
            "files_indexed": len(parsed_cache) + non_py_count,
            "python_files_indexed": len(parsed_cache),
            "resource_files_indexed": non_py_count,
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "e_class_count": len(self.e_classes),
            "clone_group_count": len(clone_groups),
            "syntax_error_files": list(self._syntax_error_files),
            "unreadable_files": list(self._unreadable_files),
            "edge_types_supported": list(_GRAPH_EDGE_TYPES),
        }

    def blast_radius(self, seed_ids: Sequence[str], *, max_hops: int = 2) -> Dict[str, Any]:
        """Compute directed/reverse hop-distance blast radius from changed seeds."""
        adj: Dict[str, List[str]] = {}
        for e in self.edges:
            adj.setdefault(e["src"], []).append(e["dst"])
            adj.setdefault(e["dst"], []).append(e["src"])

        dists: Dict[str, int] = {}
        q: deque[Tuple[str, int]] = deque()
        for sid in seed_ids:
            if sid in self.nodes and sid not in dists:
                dists[sid] = 0
                q.append((sid, 0))

        limit = max(0, int(max_hops))
        while q:
            u, d = q.popleft()
            if d >= limit:
                continue
            for v in sorted(adj.get(u, ())):
                if v not in dists:
                    dists[v] = d + 1
                    q.append((v, d + 1))

        return {
            "seed_ids": [s for s in seed_ids if s in self.nodes],
            "impacted_nodes": sorted(dists.keys()),
            "distances": dict(sorted(dists.items())),
            "blast_size": len(dists),
        }


class SpectralRepoAnalyzer:
    """Tarjan SCC circularity, Normalized Laplacian lambda_2, Heat-Kernel diffusion & PPR."""

    @staticmethod
    def tarjan_scc(node_ids: Sequence[str], directed_edges: Sequence[Tuple[str, str]]) -> List[List[str]]:
        """Iterative Tarjan SCC returning cycles (size >= 2 or explicit self-loop)."""
        adj: Dict[str, List[str]] = {n: [] for n in node_ids}
        self_loops: Set[str] = set()
        for u, v in directed_edges:
            if u in adj and v in adj:
                if u == v:
                    self_loops.add(u)
                else:
                    adj[u].append(v)

        index_counter = 0
        indices: Dict[str, int] = {}
        lowlink: Dict[str, int] = {}
        on_stack: Set[str] = set()
        stack: List[str] = []
        sccs: List[List[str]] = []

        for root in sorted(node_ids):
            if root in indices:
                continue
            call_stack: List[Tuple[str, int]] = [(root, 0)]
            while call_stack:
                v, pos = call_stack[-1]
                if pos == 0:
                    indices[v] = index_counter
                    lowlink[v] = index_counter
                    index_counter += 1
                    stack.append(v)
                    on_stack.add(v)
                nbrs = adj[v]
                if pos < len(nbrs):
                    call_stack[-1] = (v, pos + 1)
                    w = nbrs[pos]
                    if w not in indices:
                        call_stack.append((w, 0))
                    elif w in on_stack:
                        lowlink[v] = min(lowlink[v], indices[w])
                else:
                    call_stack.pop()
                    if call_stack:
                        parent = call_stack[-1][0]
                        lowlink[parent] = min(lowlink[parent], lowlink[v])
                    if lowlink[v] == indices[v]:
                        comp: List[str] = []
                        while True:
                            w = stack.pop()
                            on_stack.remove(w)
                            comp.append(w)
                            if w == v:
                                break
                        comp.sort()
                        if len(comp) >= 2 or (len(comp) == 1 and comp[0] in self_loops):
                            sccs.append(comp)
        return sorted(sccs)

    @staticmethod
    def normalized_laplacian(node_ids: Sequence[str], edges: Sequence[Tuple[str, str, float]]) -> Tuple[List[List[float]], List[float]]:
        """Build undirected weighted normalized Laplacian L_sym = I - D^{-1/2} W D^{-1/2}."""
        n = len(node_ids)
        idx = {nid: i for i, nid in enumerate(node_ids)}
        adj = [[0.0] * n for _ in range(n)]
        for u, v, w in edges:
            if u in idx and v in idx and u != v:
                iu, iv = idx[u], idx[v]
                val = max(0.0, float(w)) if math.isfinite(float(w)) else 1.0
                if val > adj[iu][iv]:
                    adj[iu][iv] = adj[iv][iu] = val
        deg = [sum(adj[i]) for i in range(n)]
        l_sym = [[0.0] * n for _ in range(n)]
        for i in range(n):
            l_sym[i][i] = 1.0 if deg[i] > 0.0 else 0.0
            if deg[i] <= 0.0:
                continue
            for j in range(n):
                if i != j and adj[i][j] > 0.0 and deg[j] > 0.0:
                    l_sym[i][j] = -adj[i][j] / math.sqrt(deg[i] * deg[j])
        return l_sym, deg

    @staticmethod
    def _matvec(M: List[List[float]], x: List[float]) -> List[float]:
        return [sum(row[j] * x[j] for j in range(len(x))) for row in M]

    @classmethod
    def _power_fiedler_fallback(cls, l_sym: List[List[float]], deg: List[float]) -> Tuple[float, List[float]]:
        """Estimate smallest nonzero eigenvalue lambda_2 of L_sym via component check + reorthogonalized Lanczos + CG polish."""
        n = len(l_sym)
        if n <= 1:
            return 0.0, []
        if n == 2:
            # 2-node graph: lambda_2 is exact trace minus 0 when connected, else 0
            if l_sym[0][1] == 0.0:
                return 0.0, [round(1.0 / math.sqrt(2.0), 10), round(-1.0 / math.sqrt(2.0), 10)]
            val2 = max(0.0, min(2.0, l_sym[0][0] + l_sym[1][1]))
            return round(val2, 10), [round(1.0 / math.sqrt(2.0), 10), round(-1.0 / math.sqrt(2.0), 10)]

        # Check graph connectivity: >=2 components implies exact lambda_2 == 0.0
        adj_nz = [[j for j in range(n) if i != j and l_sym[i][j] != 0.0] for i in range(n)]
        comp0: Set[int] = {0}
        bfs = deque([0])
        while bfs:
            cur = bfs.popleft()
            for nb in adj_nz[cur]:
                if nb not in comp0:
                    comp0.add(nb)
                    bfs.append(nb)
        if len(comp0) < n:
            if deg[0] <= 0.0 and any(deg[i] > 0.0 for i in range(n)):
                vec_c = [0.0] * n
                vec_c[0] = 1.0
                return 0.0, vec_c
            u_iso = [i for i in range(n) if i not in comp0 and deg[i] <= 0.0]
            if u_iso:
                vec_c = [0.0] * n
                vec_c[u_iso[0]] = 1.0
                return 0.0, vec_c
            # D^{1/2}-orthogonal null vector across components (degree sums ensure vec_c^T sqrt(deg) == 0)
            d1 = sum(deg[i] for i in comp0 if deg[i] > 0.0) or 1.0
            d2 = sum(deg[i] for i in range(n) if i not in comp0 and deg[i] > 0.0) or 1.0
            vec_c = [(math.sqrt(deg[i]) / d1 if i in comp0 else -math.sqrt(deg[i]) / d2) for i in range(n)]
            nrm = math.sqrt(sum(x * x for x in vec_c)) or 1.0
            return 0.0, [round(x / nrm, 10) for x in vec_c]

        # Connected graph: sparse matvec helper orthogonalized against u0 proportional to sqrt(deg)
        u0 = [math.sqrt(d) if d > 0.0 else 1.0 for d in deg]
        norm0 = math.sqrt(sum(v * v for v in u0)) or 1.0
        u0 = [v / norm0 for v in u0]

        def _sp_matvec(x: List[float]) -> List[float]:
            y = [0.0] * n
            for i in range(n):
                acc = l_sym[i][i] * x[i]
                for j in adj_nz[i]:
                    acc += l_sym[i][j] * x[j]
                y[i] = acc
            return y

        def _deflate_u0(vec: List[float]) -> List[float]:
            dot0 = sum(vec[i] * u0[i] for i in range(n))
            return [vec[i] - dot0 * u0[i] for i in range(n)]

        # Reorthogonalized Lanczos tridiagonalization projected onto u0^perp
        q_start = _deflate_u0([math.sin(1.7 * (i + 1)) for i in range(n)])
        q_norm = math.sqrt(sum(x * x for x in q_start)) or 1.0
        q_basis: List[List[float]] = [[x / q_norm for x in q_start]]
        m_max = min(n - 1, 56)
        alphas: List[float] = []
        betas: List[float] = []

        for k in range(m_max):
            qk = q_basis[-1]
            z = _deflate_u0(_sp_matvec(qk))
            if betas:
                b_prev = betas[-1]
                q_prev = q_basis[-2]
                z = [z[i] - b_prev * q_prev[i] for i in range(n)]
            alpha = sum(qk[i] * z[i] for i in range(n))
            alphas.append(alpha)
            z = [z[i] - alpha * qk[i] for i in range(n)]
            # Full double Gram-Schmidt against q_basis + u0 prevents ghost Ritz values
            for qj in q_basis:
                dotj = sum(z[i] * qj[i] for i in range(n))
                z = [z[i] - dotj * qj[i] for i in range(n)]
            z = _deflate_u0(z)
            beta = math.sqrt(sum(x * x for x in z))
            if beta <= 1e-12 or k + 1 >= m_max:
                break
            betas.append(beta)
            q_basis.append([x / beta for x in z])

        k_dim = len(alphas)
        t_mat = [[0.0] * k_dim for _ in range(k_dim)]
        for i in range(k_dim):
            t_mat[i][i] = alphas[i]
            if i + 1 < k_dim and i < len(betas):
                t_mat[i][i + 1] = t_mat[i + 1][i] = betas[i]
        if k_dim == 1:
            v = q_basis[0]
            lam = max(0.0, min(2.0, alphas[0]))
        else:
            eig_t = SymmetricJacobiEigenSolver.eigen(t_mat)
            vals_t = eig_t["eigenvalues"]
            vecs_t = eig_t["eigenvectors"]
            col_min = k_dim - 1
            lam = max(0.0, min(2.0, float(vals_t[col_min])))
            v = [
                sum(float(vecs_t[j][col_min]) * q_basis[j][i] for j in range(k_dim))
                for i in range(n)
            ]
            v = _deflate_u0(v)
            nv = math.sqrt(sum(x * x for x in v)) or 1.0
            v = [x / nv for x in v]

        # Inverse-iteration Conjugate Gradient polish around Rayleigh shift to crush residual < 1e-9
        lv_init = _sp_matvec(v)
        best_lam = max(0.0, min(2.0, sum(v[i] * lv_init[i] for i in range(n))))
        best_res = math.sqrt(sum((lv_init[i] - best_lam * v[i]) ** 2 for i in range(n)))
        best_v = list(v)
        for _ in range(8):
            lv_cur = _sp_matvec(best_v)
            ray_cur = max(0.0, min(2.0, sum(best_v[i] * lv_cur[i] for i in range(n))))
            res_cur = math.sqrt(sum((lv_cur[i] - ray_cur * best_v[i]) ** 2 for i in range(n)))
            if res_cur <= 1e-11:
                best_lam = ray_cur
                break
            shift = max(1e-8, ray_cur - 1e-5)
            def _op_mv(x: List[float], _sh: float = shift) -> List[float]:
                lx = _deflate_u0(_sp_matvec(_deflate_u0(x)))
                return [lx[i] - _sh * x[i] for i in range(n)]
            rhs = list(best_v)
            x_cg = list(best_v)
            r_cg = [rhs[i] - _op_mv(x_cg)[i] for i in range(n)]
            p_cg = list(r_cg)
            rz_old = sum(r_cg[i] * r_cg[i] for i in range(n))
            for _cg in range(min(80, n)):
                if rz_old <= 1e-22:
                    break
                ap = _op_mv(p_cg)
                denom = sum(p_cg[i] * ap[i] for i in range(n))
                if abs(denom) <= 1e-18:
                    break
                step = rz_old / denom
                x_cg = [x_cg[i] + step * p_cg[i] for i in range(n)]
                r_cg = [r_cg[i] - step * ap[i] for i in range(n)]
                rz_new = sum(r_cg[i] * r_cg[i] for i in range(n))
                beta_cg = rz_new / rz_old
                p_cg = [r_cg[i] + beta_cg * p_cg[i] for i in range(n)]
                rz_old = rz_new
            x_cg = _deflate_u0(x_cg)
            nx = math.sqrt(sum(x * x for x in x_cg)) or 1.0
            cand_v = [x / nx for x in x_cg]
            lv_cand = _sp_matvec(cand_v)
            cand_lam = max(0.0, min(2.0, sum(cand_v[i] * lv_cand[i] for i in range(n))))
            cand_res = math.sqrt(sum((lv_cand[i] - cand_lam * cand_v[i]) ** 2 for i in range(n)))
            if cand_lam <= best_lam + 1e-10 and cand_res < best_res:
                best_v, best_lam, best_res = cand_v, cand_lam, cand_res
            else:
                break

        return round(best_lam, 10), [round(x, 10) for x in best_v]

    @classmethod
    def heat_kernel_diffusion(
        cls,
        node_ids: Sequence[str],
        l_sym: List[List[float]],
        seed_ids: Sequence[str],
        *,
        tau: float = 1.0,
        eig_vals: Optional[Sequence[float]] = None,
        eig_vecs: Optional[Sequence[Sequence[float]]] = None,
    ) -> Dict[str, float]:
        """Compute exp(-tau * L_sym) s via exact spectral decomposition or explicit Euler diffusion."""
        n = len(node_ids)
        if n == 0:
            return {}
        t_raw = float(tau)
        if not math.isfinite(t_raw) or t_raw <= 0.0:
            raise ValueError(f"heat_kernel_diffusion requires finite positive tau, got {tau}")
        t = min(100.0, max(0.01, t_raw))
        seed_set = set(seed_ids)
        s = [1.0 if nid in seed_set else 0.0 for nid in node_ids]
        s_sum = sum(s)
        if s_sum <= 0.0:
            s = [1.0 / float(n)] * n
        else:
            s = [v / s_sum for v in s]

        if eig_vals is not None and eig_vecs is not None and len(eig_vals) == n and len(eig_vecs) == n:
            # H_tau s = sum_k exp(-tau * lambda_k) (v_k^T s) v_k
            h = [0.0] * n
            for k in range(n):
                lam = max(0.0, float(eig_vals[k]))
                coeff = math.exp(-t * lam) * sum(float(eig_vecs[r][k]) * s[r] for r in range(n))
                for r in range(n):
                    h[r] += coeff * float(eig_vecs[r][k])
        else:
            # Explicit stability-bounded diffusion (||L_sym|| <= 2 -> step dt <= 0.25)
            steps = max(12, int(math.ceil(t / 0.15)))
            dt = t / float(steps)
            h = list(s)
            for _ in range(steps):
                lh = cls._matvec(l_sym, h)
                h = [h[i] - dt * lh[i] for i in range(n)]

        pos = [max(0.0, v) for v in h]
        tot = sum(pos)
        if tot > 1e-15:
            pos = [v / tot for v in pos]
        return {node_ids[i]: round(pos[i], 8) for i in range(n)}

    @staticmethod
    def personalized_pagerank(
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        seed_ids: Sequence[str],
        *,
        alpha: float = 0.85,
        max_iter: int = 50,
    ) -> Dict[str, float]:
        """Power-iteration Personalized PageRank over directed + dampened reverse graph edges."""
        n = len(node_ids)
        if n == 0:
            return {}
        idx = {nid: i for i, nid in enumerate(node_ids)}
        out_edges: List[List[Tuple[int, float]]] = [[] for _ in range(n)]
        for u, v in edges:
            if u in idx and v in idx and u != v:
                iu, iv = idx[u], idx[v]
                out_edges[iu].append((iv, 1.0))
                out_edges[iv].append((iu, 0.4))

        out_sum = [sum(w for _, w in out_edges[i]) for i in range(n)]
        seed_set = {s for s in seed_ids if s in idx}
        if seed_set:
            s_vec = [1.0 / len(seed_set) if node_ids[i] in seed_set else 0.0 for i in range(n)]
        else:
            s_vec = [1.0 / float(n)] * n

        alpha_f = float(alpha)
        if not math.isfinite(alpha_f) or not (0.0 < alpha_f < 1.0):
            raise ValueError(f"alpha must be finite in (0, 1): {alpha}")
        x = list(s_vec)
        d = max(0.05, min(0.95, alpha_f))
        for _ in range(max_iter):
            nxt = [(1.0 - d) * s_vec[i] for i in range(n)]
            dangling = 0.0
            for i in range(n):
                if out_sum[i] <= 0.0:
                    dangling += x[i]
                else:
                    scale = d * x[i] / out_sum[i]
                    for j, w in out_edges[i]:
                        nxt[j] += scale * w
            if dangling > 0.0:
                for i in range(n):
                    nxt[i] += d * dangling * s_vec[i]
            if sum(abs(nxt[i] - x[i]) for i in range(n)) < 1e-8:
                x = nxt
                break
            x = nxt

        tot = sum(x) or 1.0
        return {node_ids[i]: round(x[i] / tot, 8) for i in range(n)}

    @classmethod
    def analyze(
        cls,
        graph: ProgramWorldGraph,
        *,
        seed_queries: Sequence[str] = (),
        tau: float = 1.0,
    ) -> Dict[str, Any]:
        """Run full Tarjan cycle detection, L_sym eigensolve, Heat-Kernel diffusion & PPR."""
        t0 = time.perf_counter()
        if not math.isfinite(float(tau)) or float(tau) <= 0.0:
            return {
                "valid": False,
                "reason": "non_finite_or_non_positive_tau",
                "has_circular_dependencies": False,
                "is_authorization_grant": False,
            }
        module_ids = sorted(
            nid for nid, data in graph.nodes.items() if data["kind"] in ("module", "test")
        )
        import_edges = [
            (e["src"], e["dst"], float(e.get("weight", 1.0)))
            for e in graph.edges
            if e["type"] in ("IMPORTS", "import") and e["src"] in module_ids and e["dst"] in module_ids
        ]
        cycles = cls.tarjan_scc(module_ids, [(u, v) for u, v, _ in import_edges])

        if isinstance(seed_queries, str):
            seed_iter: Sequence[str] = (seed_queries,)
        elif isinstance(seed_queries, (list, tuple, set)):
            seed_iter = tuple(seed_queries)
        else:
            return {
                "valid": False,
                "reason": "seed_queries_must_be_sequence",
                "module_count": len(module_ids),
                "has_circular_dependencies": len(cycles) > 0,
                "scc_cycles": cycles,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        q_lower = [str(q).lower() for q in seed_iter if q]
        matched_seeds: List[str] = []
        if q_lower:
            for nid, data in graph.nodes.items():
                hay = f"{data['name']} {data['path']} {data['signature']}".lower()
                if any(q in hay for q in q_lower):
                    matched_seeds.append(nid)

        n = len(module_ids)
        lambda_2 = 0.0
        fiedler_vector: List[float] = []
        spectral_solver = "trivial"
        mod_heat: Dict[str, float] = {}

        if n > 1:
            l_sym, deg = cls.normalized_laplacian(module_ids, import_edges)
            mod_seeds = [
                f"mod:{graph.nodes[sid]['path']}" if f"mod:{graph.nodes[sid]['path']}" in module_ids else sid
                for sid in matched_seeds
            ]
            if n <= 128:
                eig = SymmetricJacobiEigenSolver.eigen(l_sym)
                vals = eig.get("eigenvalues", [])
                vecs = eig.get("eigenvectors", [])
                if len(vals) >= 2 and len(vecs) == n:
                    col_idx = len(vals) - 2
                    lambda_2 = max(0.0, round(float(vals[col_idx]), 8))
                    fiedler_vector = [round(float(vecs[r][col_idx]), 8) for r in range(n)]
                    spectral_solver = "jacobi_exact"
                    mod_heat = cls.heat_kernel_diffusion(
                        module_ids, l_sym, mod_seeds, tau=tau, eig_vals=vals, eig_vecs=vecs
                    )
                else:
                    lambda_2, fiedler_vector = cls._power_fiedler_fallback(l_sym, deg)
                    spectral_solver = "lanczos_power_euler"
                    mod_heat = cls.heat_kernel_diffusion(module_ids, l_sym, mod_seeds, tau=tau)
            else:
                lambda_2, fiedler_vector = cls._power_fiedler_fallback(l_sym, deg)
                spectral_solver = "lanczos_power_euler"
                mod_heat = cls.heat_kernel_diffusion(module_ids, l_sym, mod_seeds, tau=tau)
        elif n == 1:
            mod_heat = {module_ids[0]: 1.0}

        all_ids = sorted(graph.nodes.keys())
        all_edges = [(e["src"], e["dst"]) for e in graph.edges]
        ppr = cls.personalized_pagerank(all_ids, all_edges, matched_seeds)

        # Combine node PPR with module heat-kernel diffusion score
        heat_scores: Dict[str, float] = {}
        for nid in all_ids:
            mod_key = f"mod:{graph.nodes[nid]['path']}"
            heat_scores[nid] = round(0.5 * ppr.get(nid, 0.0) + 0.5 * mod_heat.get(mod_key, 0.0), 8)

        return {
            "valid": True,
            "node_count": len(graph.nodes),
            "module_count": n,
            "edge_count": len(graph.edges),
            "circular_dependency_sccs": cycles,
            "has_circular_dependencies": bool(cycles),
            "algebraic_connectivity_lambda2": lambda_2,
            "fiedler_vector": fiedler_vector,
            "spectral_solver": spectral_solver,
            "heat_kernel_scores": heat_scores,
            "ppr_scores": ppr,
            "matched_seeds": matched_seeds[:15],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ActiveContextOptimizer:
    """CELF lazy-greedy + singleton comparison + MILP exact budgeted submodular context selector."""

    @staticmethod
    def _build_similarity_map(
        graph: ProgramWorldGraph,
        candidates: Sequence[str],
        weights: Dict[str, float],
    ) -> Dict[str, Dict[str, float]]:
        cand_set = set(candidates)
        sim: Dict[str, Dict[str, float]] = {}
        for c in candidates:
            d_c: Dict[str, float] = {c: 1.0}
            c_kind = graph.nodes[c]["kind"]
            c_path = graph.nodes[c]["path"]
            c_ec = graph.nodes[c].get("e_class_id")
            for other in candidates:
                if other == c:
                    continue
                o_kind = graph.nodes[other]["kind"]
                o_ec = graph.nodes[other].get("e_class_id")
                if c_ec and c_ec == o_ec:
                    # Semantic/structural clones are true content duplicates
                    d_c[other] = 0.99
                elif graph.nodes[other]["path"] == c_path:
                    # Module/test container moderately overlaps its nested symbols; distinct non-clone functions stay complementary
                    if (c_kind in ("module", "test")) != (o_kind in ("module", "test")):
                        d_c[other] = 0.25
                    else:
                        d_c[other] = 0.05
            sim[c] = d_c
        return sim

    @staticmethod
    def _eval_noisy_or_coverage(
        selected: Sequence[str],
        candidates: Sequence[str],
        weights: Dict[str, float],
        sim: Dict[str, Dict[str, float]],
        redundancy_gamma: float = 0.15,
    ) -> float:
        if not selected:
            return 0.0
        cov = 0.0
        for u in candidates:
            uncovered = 1.0
            for s in selected:
                p_su = min(0.99, max(0.0, sim.get(s, {}).get(u, 0.0)))
                uncovered *= 1.0 - p_su
            cov += weights[u] * (1.0 - uncovered)
        gamma = float(redundancy_gamma)
        if not math.isfinite(gamma) or gamma < 0.0:
            raise ValueError(f"redundancy_gamma must be finite and non-negative, got {redundancy_gamma}")
        red = 0.0
        if gamma > 0.0 and len(selected) > 1:
            for i in range(len(selected)):
                si = selected[i]
                for j in range(i + 1, len(selected)):
                    sj = selected[j]
                    pair_sim = max(sim.get(si, {}).get(sj, 0.0), sim.get(sj, {}).get(si, 0.0))
                    red += min(weights[si], weights[sj]) * pair_sim
        return cov - gamma * red

    @classmethod
    def compile_context_pack(
        cls,
        graph: ProgramWorldGraph,
        spectral: Dict[str, Any],
        *,
        token_budget: int = 800,
        redundancy_gamma: float = 0.15,
        use_milp_if_small: bool = True,
        max_candidates: int = 120,
    ) -> Dict[str, Any]:
        """Select optimal context units under token_budget using CELF + singleton + Branch-and-Bound MILP."""
        t0 = time.perf_counter()
        budget = max(0, int(token_budget))
        gamma = float(redundancy_gamma)
        if not math.isfinite(gamma) or gamma < 0.0:
            return {
                "valid": False,
                "selected_units": [],
                "selected_ids": [],
                "tokens_used": 0,
                "token_budget": budget,
                "budget_insufficient": False,
                "reason": "non_finite_or_negative_redundancy_gamma",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        heat = spectral.get("heat_kernel_scores", {})
        ppr = spectral.get("ppr_scores", {})

        all_units = sorted(
            [nid for nid in graph.nodes if graph.nodes[nid]["kind"] in ("function", "class", "test", "module")],
            key=lambda x: (-0.5 * (float(heat.get(x, 0.0)) + float(ppr.get(x, 0.0))), x),
        )
        total_repo_tokens = sum(
            int(graph.nodes[nid]["tokens"])
            for nid in graph.nodes
            if graph.nodes[nid]["kind"] in ("module", "test")
        )

        cap = max(1, int(max_candidates))
        candidates = all_units[:cap]
        candidate_pool_truncated = len(all_units) > cap
        if budget <= 0 or not candidates:
            return {
                "selected_units": [],
                "selected_ids": [],
                "pruned_e_class_clones": [],
                "tokens_used": 0,
                "token_budget": budget,
                "budget_insufficient": budget <= 0 and bool(candidates),
                "total_repo_tokens": total_repo_tokens,
                "candidate_pool_truncated": candidate_pool_truncated,
                "saved_ratio": 1.0,
                "compression_ratio": 0.0,
                "spectral_modularity_lambda2": float(spectral.get("algebraic_connectivity_lambda2", 0.0)),
                "submodular_utility": 0.0,
                "optimizer": "budget_zero" if budget <= 0 else "empty",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        matched_set = set(spectral.get("matched_seeds", ()))
        weights = {
            c: max(
                1e-4,
                0.5 * float(heat.get(c, 0.0))
                + 0.5 * float(ppr.get(c, 0.0))
                + (0.15 if c in matched_set else 0.002),
            )
            for c in candidates
        }
        costs = {c: max(1, int(graph.nodes[c]["tokens"])) for c in candidates}
        # Deduplicate each e_class_id by retaining its highest-relevance canonical representative
        best_rep_by_ec: Dict[str, str] = {}
        pruned_clones: List[str] = []
        for c in candidates:
            ec = graph.nodes[c].get("e_class_id")
            if ec:
                prev_rep = best_rep_by_ec.get(ec)
                if prev_rep is None:
                    best_rep_by_ec[ec] = c
                else:
                    if (costs[c] <= budget, weights[c], -costs[c], prev_rep) > (
                        costs[prev_rep] <= budget,
                        weights[prev_rep],
                        -costs[prev_rep],
                        c,
                    ):
                        pruned_clones.append(prev_rep)
                        best_rep_by_ec[ec] = c
                    else:
                        pruned_clones.append(c)
        pruned_set = set(pruned_clones)
        candidates = [c for c in candidates if c not in pruned_set]
        sim = cls._build_similarity_map(graph, candidates, weights)

        # 1. CELF lazy greedy over Noisy-OR submodular coverage minus redundancy penalty
        uncov = {u: 1.0 for u in candidates}
        heap: List[Tuple[float, int, str]] = []
        for idx_c, c in enumerate(candidates):
            init_gain = sum(weights[u] * min(0.99, sim[c].get(u, 0.0)) for u in candidates)
            density = init_gain / float(costs[c])
            heapq.heappush(heap, (-density, idx_c, c))

        celf_selected: List[str] = []
        used_tokens = 0
        celf_set: Set[str] = set()
        selected_eclasses: Set[str] = set()

        while heap:
            _neg_dens, _ord_i, c = heapq.heappop(heap)
            ec_c = graph.nodes[c].get("e_class_id")
            if ec_c and ec_c in selected_eclasses:
                if c not in pruned_clones:
                    pruned_clones.append(c)
                continue
            if c in celf_set or used_tokens + costs[c] > budget:
                continue
            cov_gain = 0.0
            for u, s_cu in sim[c].items():
                p_cu = min(0.99, max(0.0, s_cu))
                cov_gain += weights[u] * uncov[u] * p_cu
            red_pen = gamma * sum(
                min(weights[c], weights[s]) * max(sim[c].get(s, 0.0), sim[s].get(c, 0.0))
                for s in celf_selected
            )
            marginal = cov_gain - red_pen
            new_dens = marginal / float(costs[c])
            if not heap or new_dens >= -heap[0][0] - 1e-12:
                if marginal > 0.0:
                    celf_selected.append(c)
                    celf_set.add(c)
                    if ec_c:
                        selected_eclasses.add(ec_c)
                    used_tokens += costs[c]
                    for u, s_cu in sim[c].items():
                        p_cu = min(0.99, max(0.0, s_cu))
                        uncov[u] *= 1.0 - p_cu
            else:
                heapq.heappush(heap, (-new_dens, _ord_i, c))

        # Khuller-Moss-Naor best feasible singleton comparison
        best_single_id: Optional[str] = None
        best_single_val = -1.0
        for c in candidates:
            if costs[c] <= budget:
                val = cls._eval_noisy_or_coverage([c], candidates, weights, sim, redundancy_gamma=gamma)
                if val > best_single_val:
                    best_single_val = val
                    best_single_id = c

        best_sel = celf_selected
        best_val = cls._eval_noisy_or_coverage(best_sel, candidates, weights, sim, redundancy_gamma=gamma)
        optimizer_name = "celf_lazy_greedy"

        if best_single_id is not None and best_single_val > best_val + 1e-12:
            best_sel = [best_single_id]
            best_val = best_single_val
            optimizer_name = "celf_singleton_dominant"

        # 2. Exact Branch-and-Bound MILP refinement when candidate pool <= 24
        small_pool = candidates[:24]
        if use_milp_if_small and len(small_pool) > 0:
            n_m = len(small_pool)
            # Linearized relevance + redundancy proxy for MILP knapsack refinement
            c_obj = [
                max(
                    1e-5,
                    weights[u] * (1.0 - gamma * (0.15 if graph.nodes[u]["kind"] == "module" else 0.0)),
                )
                for u in small_pool
            ]
            A_ub: List[List[float]] = [[float(costs[u]) for u in small_pool]]
            b_ub: List[float] = [float(budget)]
            for i in range(n_m):
                row = [0.0] * n_m
                row[i] = 1.0
                A_ub.append(row)
                b_ub.append(1.0)
            # Matroid e-class partition constraint: select at most 1 clone per canonical e-class
            ec_groups: Dict[str, List[int]] = {}
            for i, u in enumerate(small_pool):
                ec_u = graph.nodes[u].get("e_class_id")
                if ec_u:
                    ec_groups.setdefault(ec_u, []).append(i)
            for idxs in ec_groups.values():
                if len(idxs) > 1:
                    row_ec = [0.0] * n_m
                    for idx_e in idxs:
                        row_ec[idx_e] = 1.0
                    A_ub.append(row_ec)
                    b_ub.append(1.0)
            milp_res = BranchAndBoundMILPSolver.solve(
                c=c_obj,
                A_ub=A_ub,
                b_ub=b_ub,
                binary_vars=list(range(n_m)),
                maximize=True,
                max_nodes=800,
            )
            if milp_res.get("status") in ("SOLVED", "OPTIMAL", "INTEGER_FEASIBLE") and "solution" in milp_res:
                milp_sel = [small_pool[i] for i, val in enumerate(milp_res["solution"]) if float(val) > 0.5]
                if sum(costs[u] for u in milp_sel) <= budget:
                    milp_val = cls._eval_noisy_or_coverage(milp_sel, candidates, weights, sim, redundancy_gamma=gamma)
                    if milp_val > best_val + 1e-9 or (not best_sel and milp_sel):
                        best_sel = milp_sel
                        best_val = milp_val
                        optimizer_name = "branch_and_bound_milp"

        # Strictly respect token_budget: never claim units exceed budget or clamp cost dishonestly
        budget_insufficient = False
        if not best_sel:
            used_tokens_final = 0
            budget_insufficient = True
        else:
            used_tokens_final = sum(costs[u] for u in best_sel)
        best_set = set(best_sel)
        best_eclasses = {graph.nodes[u].get("e_class_id") for u in best_sel if graph.nodes[u].get("e_class_id")}
        all_pruned_clones = sorted({
            c for c in candidates
            if c not in best_set and graph.nodes[c].get("e_class_id") in best_eclasses
        } | set(pruned_clones))

        denom = max(1, total_repo_tokens)
        saved_ratio = round(max(0.0, 1.0 - float(used_tokens_final) / float(denom)), 6)
        selected_units = [
            {
                "node_id": u,
                "kind": graph.nodes[u]["kind"],
                "name": graph.nodes[u]["name"],
                "path": graph.nodes[u]["path"],
                "line_start": graph.nodes[u].get("line_start", 1),
                "line_end": graph.nodes[u].get("line_end", 1),
                "tokens": costs[u],
                "signature": graph.nodes[u]["signature"],
                "abi_hash": graph.nodes[u]["abi_hash"],
                "e_class_id": graph.nodes[u].get("e_class_id"),
                "heat_score": float(heat.get(u, 0.0)),
                "ppr_score": float(ppr.get(u, 0.0)),
            }
            for u in best_sel
        ]

        return {
            "selected_units": selected_units,
            "selected_ids": list(best_sel),
            "pruned_e_class_clones": all_pruned_clones,
            "tokens_used": used_tokens_final,
            "token_budget": budget,
            "budget_insufficient": budget_insufficient,
            "total_repo_tokens": total_repo_tokens,
            "candidate_pool_truncated": candidate_pool_truncated,
            "saved_ratio": saved_ratio,
            "compression_ratio": round(float(used_tokens_final) / float(denom), 6),
            "spectral_modularity_lambda2": float(spectral.get("algebraic_connectivity_lambda2", 0.0)),
            "submodular_utility": round(best_val, 8),
            "optimizer": optimizer_name,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
