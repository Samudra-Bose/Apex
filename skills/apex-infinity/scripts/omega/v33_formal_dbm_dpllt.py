"""V33 AION-Omega Layer 3 Frontier: Relational DBM Abstract Interpretation,
Lazy DPLL(T) SMT Modulo Linear Difference Logic (QF_IDL), CEGIS & SCSC Gate.

Composes directly over V33 `v33_formal_verification` and V31 `SystematicConstraintSolver`
using pure Python standard library only.
"""

from __future__ import annotations

import ast
import math
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .v31_neuro_symbolic_reasoner import SystematicConstraintSolver
from .v33_formal_verification import (
    ASTAbstractInterpreter,
    CEGISCounterexampleOracle,
    PatchAssuranceGate,
    SymbolicContractVerifier,
    ast_definitely_returns_non_none,
    ast_expr_may_be_none,
    ast_swallowing_handler,
)

INF = float("inf")


class DBMZone:
    """Canonical Difference-Bound Matrix (Zone) domain: x_i - x_j <= M[i][j] with v_0 = ZERO = 0."""

    def __init__(self, variables: Sequence[str]) -> None:
        clean: List[str] = ["ZERO"]
        for v in variables:
            sv = str(v)
            if sv and sv != "ZERO" and sv not in clean:
                clean.append(sv)
        self.vars: List[str] = clean
        self.idx: Dict[str, int] = {v: i for i, v in enumerate(self.vars)}
        n = len(self.vars)
        self.mat: List[List[float]] = [
            [0.0 if i == j else INF for j in range(n)]
            for i in range(n)
        ]
        self.bottom: bool = False

    def copy(self) -> "DBMZone":
        z = DBMZone([])
        z.vars = list(self.vars)
        z.idx = dict(self.idx)
        z.mat = [list(row) for row in self.mat]
        z.bottom = self.bottom
        return z

    def ensure_var(self, name: str) -> int:
        sv = str(name)
        if sv in self.idx:
            return self.idx[sv]
        old_n = len(self.vars)
        self.idx[sv] = old_n
        self.vars.append(sv)
        for row in self.mat:
            row.append(INF)
        new_row = [INF] * (old_n + 1)
        new_row[old_n] = 0.0
        self.mat.append(new_row)
        return old_n

    def add_diff(self, x: str, y: str, c: float) -> None:
        """Enforce x - y <= c (using 'ZERO' for unary bounds)."""
        if self.bottom:
            return
        cf = float(c)
        if math.isnan(cf):
            self.bottom = True
            return
        ix = self.ensure_var(x)
        iy = self.ensure_var(y)
        if cf < self.mat[ix][iy]:
            self.mat[ix][iy] = cf

    def close(self) -> bool:
        """O(n^3) Floyd-Warshall canonical shortest-path closure. Returns False iff bottom."""
        if self.bottom:
            return False
        n = len(self.vars)
        m = self.mat
        for k in range(n):
            mk = m[k]
            for i in range(n):
                mik = m[i][k]
                if mik == INF:
                    continue
                mi = m[i]
                for j in range(n):
                    mkj = mk[j]
                    if mkj == INF:
                        continue
                    cand = mik + mkj
                    if cand < mi[j]:
                        mi[j] = cand
                        if i == j and cand < 0.0:
                            self.bottom = True
                            return False
        for i in range(n):
            if m[i][i] < 0.0:
                self.bottom = True
                return False
        return True

    def bound_diff(self, x: str, y: str) -> float:
        """Return tightest upper bound on x - y (after closure)."""
        if self.bottom or x not in self.idx or y not in self.idx:
            return -INF if self.bottom else INF
        return float(self.mat[self.idx[x]][self.idx[y]])

    def interval(self, x: str) -> Tuple[float, float]:
        if self.bottom:
            return (1.0, 0.0)
        if x not in self.idx:
            return (-INF, INF)
        ix = self.idx[x]
        low = -self.mat[0][ix] if self.mat[0][ix] != INF else -INF
        high = self.mat[ix][0]
        return (low, high)

    def forget(self, x: str) -> None:
        if self.bottom or x not in self.idx or x == "ZERO":
            return
        self.close()
        if self.bottom:
            return
        ix = self.idx[x]
        n = len(self.vars)
        for i in range(n):
            if i != ix:
                self.mat[i][ix] = INF
                self.mat[ix][i] = INF
        self.mat[ix][ix] = 0.0

    def assign_const(self, x: str, c: float) -> None:
        if self.bottom:
            return
        self.forget(x)
        if self.bottom:
            return
        self.add_diff(x, "ZERO", float(c))
        self.add_diff("ZERO", x, -float(c))
        self.close()

    def assign_self_offset(self, x: str, offset: float) -> None:
        if self.bottom:
            return
        ix = self.ensure_var(x)
        off = float(offset)
        n = len(self.vars)
        for i in range(n):
            if i != ix:
                if self.mat[ix][i] != INF:
                    self.mat[ix][i] += off
                if self.mat[i][ix] != INF:
                    self.mat[i][ix] -= off
        self.close()

    def assign_var_offset(self, x: str, y: str, offset: float) -> None:
        if self.bottom:
            return
        if x == y:
            self.assign_self_offset(x, offset)
            return
        self.ensure_var(y)
        self.forget(x)
        if self.bottom:
            return
        self.add_diff(x, y, float(offset))
        self.add_diff(y, x, -float(offset))
        self.close()

    def assign_midpoint(self, target: str, low_v: str, high_v: str) -> None:
        """Exact relational invariant for (low + high) // 2 supporting aliasing target in (low_v, high_v)."""
        if self.bottom:
            return
        self.close()
        self.ensure_var(low_v)
        self.ensure_var(high_v)
        lh = self.bound_diff(low_v, high_v)
        snap = self.copy()
        self.forget(target)
        if self.bottom:
            return
        if lh <= 0.0:
            if target != low_v:
                self.add_diff(low_v, target, 0.0)
            else:
                for u in snap.vars:
                    if u != target:
                        d_u = snap.bound_diff(u, low_v)
                        if d_u != INF:
                            self.add_diff(u, target, d_u)
            if target != high_v:
                self.add_diff(target, high_v, -1.0 if lh <= -1.0 else 0.0)
            else:
                for u in snap.vars:
                    if u != target:
                        d_u = snap.bound_diff(high_v, u)
                        if d_u != INF:
                            self.add_diff(target, u, d_u)
        self.close()

    def join(self, other: "DBMZone") -> "DBMZone":
        if self.bottom:
            return other.copy()
        if other.bottom:
            return self.copy()
        a = self.copy()
        b = other.copy()
        a.close()
        b.close()
        if a.bottom:
            return b
        if b.bottom:
            return a
        all_vars = list(a.vars)
        for v in b.vars:
            if v not in all_vars:
                all_vars.append(v)
        for v in all_vars:
            a.ensure_var(v)
            b.ensure_var(v)
        out = DBMZone(all_vars)
        n = len(all_vars)
        for i, vi in enumerate(all_vars):
            ai, bi = a.idx[vi], b.idx[vi]
            for j, vj in enumerate(all_vars):
                aj, bj = a.idx[vj], b.idx[vj]
                va, vb = a.mat[ai][aj], b.mat[bi][bj]
                out.mat[i][j] = INF if (va == INF or vb == INF) else max(va, vb)
        return out

    def widen(self, next_zone: "DBMZone") -> "DBMZone":
        """Sound unclosed Mine DBM widening: drop unstable upper bounds to +inf."""
        if self.bottom:
            return next_zone.copy()
        if next_zone.bottom:
            return self.copy()
        all_vars = list(self.vars)
        for v in next_zone.vars:
            if v not in all_vars:
                all_vars.append(v)
        a = self.copy()
        b = next_zone.copy()
        for v in all_vars:
            a.ensure_var(v)
            b.ensure_var(v)
        out = DBMZone(all_vars)
        for i, vi in enumerate(all_vars):
            ai, bi = a.idx[vi], b.idx[vi]
            for j, vj in enumerate(all_vars):
                aj, bj = a.idx[vj], b.idx[vj]
                va, vb = a.mat[ai][aj], b.mat[bi][bj]
                out.mat[i][j] = va if vb <= va else INF
        return out

    def equals_matrix(self, other: "DBMZone") -> bool:
        if self.bottom != other.bottom:
            return False
        if self.bottom:
            return True
        if set(self.vars) != set(other.vars):
            return False
        for vi in self.vars:
            for vj in self.vars:
                if self.mat[self.idx[vi]][self.idx[vj]] != other.mat[other.idx[vi]][other.idx[vj]]:
                    return False
        return True


def _linear_term(node: ast.AST) -> Optional[Tuple[Optional[str], float]]:
    """Parse variable / constant / var + int / var - int expressions linearly."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return (None, float(node.value))
    if isinstance(node, ast.Name):
        return (f"py:{node.id}", 0.0)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len" and len(node.args) == 1 and isinstance(node.args[0], ast.Name):
        return (f"len${node.args[0].id}", 0.0)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant):
        if isinstance(node.operand.value, (int, float)) and not isinstance(node.operand.value, bool):
            return (None, -float(node.operand.value))
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
        l_t = _linear_term(node.left)
        r_t = _linear_term(node.right)
        if l_t is not None and r_t is not None:
            lv, lo = l_t
            rv, ro = r_t
            sign = 1.0 if isinstance(node.op, ast.Add) else -1.0
            if lv is not None and rv is None:
                return (lv, lo + sign * ro)
            if lv is None and rv is not None and isinstance(node.op, ast.Add):
                return (rv, lo + ro)
            if lv is None and rv is None:
                return (None, lo + sign * ro)
    return None


def _assigned_target_names(target: ast.AST) -> List[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        out: List[str] = []
        for elt in target.elts:
            out.extend(_assigned_target_names(elt))
        return out
    return []


def _has_float_literal(node: ast.AST) -> bool:
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, float):
            return True
    return False


def _annotation_mentions_float(ann: Optional[ast.AST]) -> bool:
    if ann is None:
        return False
    for sub in ast.walk(ann):
        if isinstance(sub, ast.Name) and sub.id == "float":
            return True
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and "float" in sub.value:
            return True
    return False


def _expr_yields_float(node: Optional[ast.AST], float_vars: Set[str]) -> bool:
    if node is None:
        return False
    if _has_float_literal(node):
        return True
    for sub in ast.walk(node):
        if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Div):
            return True
        if isinstance(sub, ast.Name) and f"py:{sub.id}" in float_vars:
            return True
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) and sub.func.id == "float":
            return True
    return False


def _collect_float_vars(stmts: Sequence[ast.stmt], fn_node: Optional[ast.FunctionDef | ast.AsyncFunctionDef] = None) -> Set[str]:
    """Collect variables typed or initialized as float (`py:<name>`) to avoid unsound integer tightening."""
    float_vars: Set[str] = set()
    if fn_node is not None:
        all_args = list(fn_node.args.posonlyargs) + list(fn_node.args.args) + list(fn_node.args.kwonlyargs)
        if fn_node.args.vararg is not None:
            all_args.append(fn_node.args.vararg)
        if fn_node.args.kwarg is not None:
            all_args.append(fn_node.args.kwarg)
        for arg in all_args:
            if _annotation_mentions_float(arg.annotation):
                float_vars.add(f"py:{arg.arg}")
    for _pass in range(2):
        for st in stmts:
            for sub in ast.walk(st):
                if isinstance(sub, ast.AnnAssign) and _annotation_mentions_float(sub.annotation):
                    for vname in _assigned_target_names(sub.target):
                        float_vars.add(f"py:{vname}")
                if isinstance(sub, ast.AnnAssign) and sub.value is not None and _expr_yields_float(sub.value, float_vars):
                    for vname in _assigned_target_names(sub.target):
                        float_vars.add(f"py:{vname}")
                elif isinstance(sub, ast.Assign) and _expr_yields_float(sub.value, float_vars):
                    for tgt in sub.targets:
                        for vname in _assigned_target_names(tgt):
                            float_vars.add(f"py:{vname}")
                elif isinstance(sub, ast.AugAssign) and (_expr_yields_float(sub.value, float_vars) or isinstance(sub.op, ast.Div)):
                    for vname in _assigned_target_names(sub.target):
                        float_vars.add(f"py:{vname}")
    return float_vars


def _collect_loop_mutated_names(stmts: Sequence[ast.stmt]) -> Set[str]:
    names: Set[str] = set()
    for node in stmts:
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assign):
                for t in sub.targets:
                    names.update(_assigned_target_names(t))
            elif isinstance(sub, (ast.AnnAssign, ast.AugAssign)):
                names.update(_assigned_target_names(sub.target))
            elif isinstance(sub, ast.For):
                names.update(_assigned_target_names(sub.target))
            elif isinstance(sub, ast.Delete):
                for t in sub.targets:
                    names.update(_assigned_target_names(t))
    return names


class RelationalAbstractInterpreter(ASTAbstractInterpreter):
    """4-Lattice Relational DBM + Sign + Nullability + Taint Abstract Interpreter with Loop Widening."""

    @staticmethod
    def _apply_atomic_cmp(
        z_t: DBMZone,
        z_f: DBMZone,
        left: ast.AST,
        op: ast.cmpop,
        right: ast.AST,
        float_vars: Optional[Set[str]] = None,
    ) -> None:
        lt = _linear_term(left)
        rt = _linear_term(right)
        if lt is None or rt is None:
            return
        lv, lo = lt
        rv, ro = rt
        x = lv or "ZERO"
        y = rv or "ZERO"
        c_rhs = ro - lo  # inequality expresses x - y op c_rhs
        fv = float_vars or set()
        is_float_cmp = (
            _has_float_literal(left)
            or _has_float_literal(right)
            or (lv is not None and lv in fv)
            or (rv is not None and rv in fv)
        )
        int_tighten = (
            1.0
            if (not is_float_cmp and math.isfinite(c_rhs) and float(c_rhs).is_integer())
            else 0.0
        )
        if isinstance(op, ast.Lt):
            z_t.add_diff(x, y, c_rhs - int_tighten)
            z_f.add_diff(y, x, -c_rhs)
        elif isinstance(op, ast.LtE):
            z_t.add_diff(x, y, c_rhs)
            z_f.add_diff(y, x, -c_rhs - int_tighten)
        elif isinstance(op, ast.Gt):
            z_t.add_diff(y, x, -c_rhs - int_tighten)
            z_f.add_diff(x, y, c_rhs)
        elif isinstance(op, ast.GtE):
            z_t.add_diff(y, x, -c_rhs)
            z_f.add_diff(x, y, c_rhs - int_tighten)
        elif isinstance(op, ast.Eq):
            z_t.add_diff(x, y, c_rhs)
            z_t.add_diff(y, x, -c_rhs)
        elif isinstance(op, ast.NotEq):
            z_f.add_diff(x, y, c_rhs)
            z_f.add_diff(y, x, -c_rhs)

    @classmethod
    def _split_cond_zone(
        cls,
        zone: DBMZone,
        test: ast.AST,
        float_vars: Optional[Set[str]] = None,
    ) -> Tuple[DBMZone, DBMZone]:
        zt = zone.copy()
        zf = zone.copy()
        if isinstance(test, ast.Compare) and test.ops and len(test.ops) == len(test.comparators):
            terms = [test.left] + list(test.comparators)
            if len(test.ops) == 1:
                cls._apply_atomic_cmp(zt, zf, terms[0], test.ops[0], terms[1], float_vars=float_vars)
            else:
                # Chained comparisons are conjunctive: apply every pair on true branch, leave false branch sound
                dummy_f = zone.copy()
                for idx_p, op in enumerate(test.ops):
                    cls._apply_atomic_cmp(zt, dummy_f, terms[idx_p], op, terms[idx_p + 1], float_vars=float_vars)
            zt.close()
            zf.close()
            return zt, zf
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            cur = zone.copy()
            for v in test.values:
                sub_t, _ = cls._split_cond_zone(cur, v, float_vars=float_vars)
                cur = sub_t
            cur.close()
            return cur, zf
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
            cur_f = zone.copy()
            for v in test.values:
                _, sub_f = cls._split_cond_zone(cur_f, v, float_vars=float_vars)
                cur_f = sub_f
            cur_f.close()
            return zt, cur_f
        return zt, zf

    @classmethod
    def _check_subscripts(
        cls,
        nodes: Sequence[ast.AST],
        zone: DBMZone,
        seq_bounds: Dict[str, str],
        alarms: List[Dict[str, Any]],
        default_line: int,
    ) -> None:
        cur = zone.copy()
        cur.close()
        if cur.bottom:
            return
        for sub in nodes:
            if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name):
                arr_name = sub.value.id
                len_var = seq_bounds.get(arr_name, f"len${arr_name}")
                iterm = _linear_term(sub.slice)
                line_no = int(getattr(sub, "lineno", default_line))
                if iterm is not None and iterm[0] is not None:
                    idx_var, idx_off = iterm
                    cur.ensure_var(idx_var)
                    cur.ensure_var(len_var)
                    cur.close()
                    low_bound_ok = cur.bound_diff("ZERO", idx_var) <= idx_off
                    diff_up = cur.bound_diff(idx_var, len_var)
                    if not low_bound_ok or diff_up > (-1.0 - idx_off):
                        kind = (
                            "relational_off_by_one_index"
                            if (low_bound_ok and diff_up == (-idx_off))
                            else "relational_out_of_bounds_index"
                        )
                        alarms.append({
                            "kind": kind,
                            "line": line_no,
                            "detail": f"subscript {arr_name}[{idx_var}+{idx_off}] upper diff={diff_up} vs len={len_var}",
                        })
                elif iterm is not None and iterm[0] is None:
                    c_idx = float(iterm[1])
                    cur.ensure_var(len_var)
                    cur.close()
                    min_len_neg = cur.bound_diff("ZERO", len_var)
                    if c_idx < 0.0 or min_len_neg > (-c_idx - 1.0):
                        alarms.append({
                            "kind": "relational_out_of_bounds_index",
                            "line": line_no,
                            "detail": f"const subscript {arr_name}[{c_idx}] vs len={len_var} bound={-min_len_neg}",
                        })

    @classmethod
    def _check_cond_subscripts(
        cls,
        test: ast.AST,
        zone: DBMZone,
        seq_bounds: Dict[str, str],
        alarms: List[Dict[str, Any]],
        default_line: int,
        float_vars: Optional[Set[str]] = None,
    ) -> None:
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            cur = zone.copy()
            for part in test.values:
                cls._check_subscripts(list(ast.walk(part)), cur, seq_bounds, alarms, default_line)
                cur, _ = cls._split_cond_zone(cur, part, float_vars=float_vars)
                if cur.bottom:
                    break
            return
        cls._check_subscripts(list(ast.walk(test)), zone, seq_bounds, alarms, default_line)

    @classmethod
    def _exec_zone_stmts(
        cls,
        stmts: Sequence[ast.stmt],
        zone: DBMZone,
        seq_bounds: Dict[str, str],
        alarms: List[Dict[str, Any]],
        widening_steps: List[int],
        float_vars: Optional[Set[str]] = None,
    ) -> DBMZone:
        cur = zone.copy()
        cur.close()
        if cur.bottom:
            return cur
        for st in stmts:
            st_line = int(getattr(st, "lineno", 0))
            if isinstance(st, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return, ast.Expr, ast.Assert, ast.Raise)):
                cls._check_subscripts(list(ast.walk(st)), cur, seq_bounds, alarms, st_line)
            elif isinstance(st, ast.If):
                cls._check_cond_subscripts(st.test, cur, seq_bounds, alarms, st_line, float_vars=float_vars)
            elif isinstance(st, ast.For):
                cls._check_subscripts(list(ast.walk(st.iter)), cur, seq_bounds, alarms, st_line)
            elif isinstance(st, ast.With):
                for item in st.items:
                    cls._check_subscripts(list(ast.walk(item.context_expr)), cur, seq_bounds, alarms, st_line)

            if isinstance(st, ast.Assign):
                if len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                    tgt = f"py:{st.targets[0].id}"
                    # Check midpoint (a + b) // 2 pattern
                    if (
                        isinstance(st.value, ast.BinOp)
                        and isinstance(st.value.op, ast.FloorDiv)
                        and isinstance(st.value.right, ast.Constant)
                        and st.value.right.value == 2
                        and isinstance(st.value.left, ast.BinOp)
                        and isinstance(st.value.left.op, ast.Add)
                        and isinstance(st.value.left.left, ast.Name)
                        and isinstance(st.value.left.right, ast.Name)
                    ):
                        cur.assign_midpoint(
                            tgt,
                            f"py:{st.value.left.left.id}",
                            f"py:{st.value.left.right.id}",
                        )
                    else:
                        lt = _linear_term(st.value)
                        if lt is not None:
                            rv, ro = lt
                            if rv is None:
                                cur.assign_const(tgt, ro)
                            else:
                                cur.assign_var_offset(tgt, rv, ro)
                        else:
                            cur.forget(tgt)
                else:
                    for t_node in st.targets:
                        for vname in _assigned_target_names(t_node):
                            cur.forget(f"py:{vname}")
            elif isinstance(st, ast.AnnAssign):
                if st.value is not None:
                    if isinstance(st.target, ast.Name):
                        tgt = f"py:{st.target.id}"
                        lt = _linear_term(st.value)
                        if lt is not None:
                            rv, ro = lt
                            if rv is None:
                                cur.assign_const(tgt, ro)
                            else:
                                cur.assign_var_offset(tgt, rv, ro)
                        else:
                            cur.forget(tgt)
                    else:
                        for vname in _assigned_target_names(st.target):
                            cur.forget(f"py:{vname}")
            elif isinstance(st, ast.AugAssign):
                if isinstance(st.target, ast.Name) and isinstance(st.op, (ast.Add, ast.Sub)):
                    lt = _linear_term(st.value)
                    if lt is not None and lt[0] is None:
                        delta = lt[1] if isinstance(st.op, ast.Add) else -lt[1]
                        cur.assign_self_offset(f"py:{st.target.id}", delta)
                    else:
                        cur.forget(f"py:{st.target.id}")
                else:
                    for vname in _assigned_target_names(st.target):
                        cur.forget(f"py:{vname}")
            elif isinstance(st, ast.Delete):
                for t_node in st.targets:
                    for vname in _assigned_target_names(t_node):
                        cur.forget(f"py:{vname}")
            elif isinstance(st, ast.If):
                zt, zf = cls._split_cond_zone(cur, st.test, float_vars=float_vars)
                if zt.bottom and st.body:
                    alarms.append({"kind": "dbm_dead_if_branch", "line": int(getattr(st, "lineno", 0)), "detail": "true branch unreachable under DBM"})
                if zf.bottom and st.orelse:
                    alarms.append({"kind": "dbm_dead_else_branch", "line": int(getattr(st, "lineno", 0)), "detail": "else branch unreachable under DBM"})
                bt = cls._exec_zone_stmts(st.body, zt, seq_bounds, alarms, widening_steps, float_vars=float_vars) if not zt.bottom else zt
                bf = cls._exec_zone_stmts(st.orelse, zf, seq_bounds, alarms, widening_steps, float_vars=float_vars) if (st.orelse and not zf.bottom) else zf
                cur = bt.join(bf)
                if cur.bottom:
                    return cur
            elif isinstance(st, ast.While):
                inv = cur.copy()
                steps = 0
                converged = False
                for _ in range(12):
                    steps += 1
                    zt, _ = cls._split_cond_zone(inv, st.test, float_vars=float_vars)
                    if zt.bottom:
                        converged = True
                        break
                    probe_alarms: List[Dict[str, Any]] = []
                    body_out = cls._exec_zone_stmts(st.body, zt, seq_bounds, probe_alarms, widening_steps, float_vars=float_vars)
                    widened = inv.widen(inv.join(body_out))
                    if widened.equals_matrix(inv):
                        inv = widened
                        converged = True
                        break
                    inv = widened
                if not converged:
                    for mv in sorted(_collect_loop_mutated_names(st.body)):
                        inv.forget(f"py:{mv}")
                    inv.close()
                widening_steps.append(steps)
                # Check condition subscripts at fixed point (handles while arr[i] > 0: i += 1!)
                cls._check_cond_subscripts(st.test, inv, seq_bounds, alarms, st_line, float_vars=float_vars)
                zt_fp, zf_exit = cls._split_cond_zone(inv, st.test, float_vars=float_vars)
                if not zt_fp.bottom:
                    cls._exec_zone_stmts(st.body, zt_fp, seq_bounds, alarms, widening_steps, float_vars=float_vars)
                zf_exit.close()
                cur = cls._exec_zone_stmts(st.orelse, zf_exit, seq_bounds, alarms, widening_steps, float_vars=float_vars) if (st.orelse and not zf_exit.bottom) else zf_exit
                cur.close()
            elif isinstance(st, ast.For):
                loop_inv = cur.copy()
                for tname in _assigned_target_names(st.target):
                    loop_inv.forget(f"py:{tname}")
                for mv in sorted(_collect_loop_mutated_names(st.body)):
                    loop_inv.forget(f"py:{mv}")
                loop_inv.close()
                _ = cls._exec_zone_stmts(st.body, loop_inv, seq_bounds, alarms, widening_steps, float_vars=float_vars)
                cur = cls._exec_zone_stmts(st.orelse, loop_inv, seq_bounds, alarms, widening_steps, float_vars=float_vars) if st.orelse else loop_inv
            elif isinstance(st, ast.Try):
                try_z = cls._exec_zone_stmts(st.body, cur, seq_bounds, alarms, widening_steps, float_vars=float_vars)
                branches: List[DBMZone] = []
                if st.orelse and not try_z.bottom:
                    branches.append(cls._exec_zone_stmts(st.orelse, try_z, seq_bounds, alarms, widening_steps, float_vars=float_vars))
                elif not try_z.bottom:
                    branches.append(try_z)
                for h in st.handlers:
                    hz = cur.copy()
                    for mv in sorted(_collect_loop_mutated_names(st.body)):
                        hz.forget(f"py:{mv}")
                    if h.name:
                        hz.forget(f"py:{h.name}")
                    hz.close()
                    hb = cls._exec_zone_stmts(h.body, hz, seq_bounds, alarms, widening_steps, float_vars=float_vars)
                    if not hb.bottom:
                        branches.append(hb)
                if branches:
                    joined = branches[0]
                    for br in branches[1:]:
                        joined = joined.join(br)
                    cur = joined
                else:
                    cur = try_z
                if st.finalbody:
                    f_start = cur if not cur.bottom else zone.copy()
                    cur = cls._exec_zone_stmts(st.finalbody, f_start, seq_bounds, alarms, widening_steps, float_vars=float_vars)
            elif isinstance(st, ast.With):
                for item in st.items:
                    if item.optional_vars is not None:
                        for vname in _assigned_target_names(item.optional_vars):
                            cur.forget(f"py:{vname}")
                cur = cls._exec_zone_stmts(st.body, cur, seq_bounds, alarms, widening_steps, float_vars=float_vars)
            elif isinstance(st, (ast.Return, ast.Raise)):
                ret_z = cur.copy()
                ret_z.bottom = True
                return ret_z
        return cur

    @classmethod
    def analyze(
        cls,
        source_code: str,
        *,
        seq_bounds: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Execute combined Base 4-Lattice Abstract Interpretation + Relational DBM Zone analysis."""
        t0 = time.perf_counter()
        base = super().analyze(source_code)
        if not base.get("valid_syntax"):
            out = dict(base)
            out["relational_safe"] = False
            out["is_authorization_grant"] = False
            return out

        tree = ast.parse(source_code)
        sb = {k: f"py:{v}" for k, v in (seq_bounds or {}).items()}
        rel_alarms: List[Dict[str, Any]] = []
        widen_steps: List[int] = []
        fn_zones: Dict[str, Dict[str, Any]] = {}

        mod_stmts = [s for s in tree.body if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        mod_floats = _collect_float_vars(mod_stmts)
        if mod_stmts or not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree)):
            z_mod = DBMZone(list(sb.values()))
            final_mod = cls._exec_zone_stmts(mod_stmts, z_mod, sb, rel_alarms, widen_steps, float_vars=mod_floats)
            fn_zones["<module>"] = {"vars": final_mod.vars, "bottom": final_mod.bottom}

        fns = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for fn in fns:
            params = [f"py:{a.arg}" for a in fn.args.posonlyargs] + [f"py:{a.arg}" for a in fn.args.args]
            fn_floats = mod_floats | _collect_float_vars(fn.body, fn_node=fn)
            z = DBMZone(params + list(sb.values()))
            final_z = cls._exec_zone_stmts(fn.body, z, sb, rel_alarms, widen_steps, float_vars=fn_floats)
            fn_zones[fn.name] = {"vars": final_z.vars, "bottom": final_z.bottom}

        combined_alarms = list(base.get("alarms", [])) + rel_alarms
        alarm_kinds = sorted({str(a.get("kind", "unknown")) for a in combined_alarms})
        rel_safe = (len(rel_alarms) == 0)
        all_safe = bool(base.get("critical_alarm_count", 0) == 0) and rel_safe
        out = dict(base)
        out["alarms"] = combined_alarms
        out["alarm_kinds"] = alarm_kinds
        out["relational_alarms"] = rel_alarms
        out["relational_safe"] = rel_safe
        out["critical_alarm_count"] = int(base.get("critical_alarm_count", 0)) + len(rel_alarms)
        out["dbm_zones"] = fn_zones
        out["max_widening_steps"] = max(widen_steps, default=0)
        out["all_safe"] = all_safe
        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return out


class BellmanFordTheorySolver:
    """Linear Integer Difference Logic (QF_IDL) Theory Solver with minimal negative-cycle core."""

    @classmethod
    def check_consistency(
        cls,
        constraints: Sequence[Tuple[str, str, str, int]],
    ) -> Dict[str, Any]:
        """Solve conjunction of difference constraints (lit, u, v, c) meaning u - v <= c."""
        t0 = time.perf_counter()
        nodes_set: Set[str] = {"ZERO"}
        edges: List[Tuple[str, str, str, int]] = []  # (src=v, dst=u, lit, weight=c)

        for item in constraints:
            if len(item) != 4:
                return {
                    "valid": False,
                    "status": "INVALID",
                    "reason": "constraint_must_be_4_tuple",
                    "minimal_conflict_core": [],
                    "is_authorization_grant": False,
                }
            lit, u, v, c = str(item[0]), str(item[1]), str(item[2]), item[3]
            if isinstance(c, bool):
                return {
                    "valid": False,
                    "status": "INVALID",
                    "reason": f"non_numeric_weight:{lit}",
                    "minimal_conflict_core": [],
                    "is_authorization_grant": False,
                }
            if isinstance(c, int):
                wi: Any = int(c)
            else:
                try:
                    cf = float(c)
                except (TypeError, ValueError):
                    return {
                        "valid": False,
                        "status": "INVALID",
                        "reason": f"non_numeric_weight:{lit}",
                        "minimal_conflict_core": [],
                        "is_authorization_grant": False,
                    }
                if not math.isfinite(cf):
                    return {
                        "valid": False,
                        "status": "INVALID",
                        "reason": f"non_finite_weight:{lit}",
                        "minimal_conflict_core": [],
                        "is_authorization_grant": False,
                    }
                wi = int(cf) if cf.is_integer() else cf
            if u == v and wi < 0:
                return {
                    "valid": True,
                    "status": "T_UNSAT",
                    "model": {},
                    "minimal_conflict_core": [lit],
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            nodes_set.add(u)
            nodes_set.add(v)
            if u != v:
                # u - v <= c  <=>  dist[u] <= dist[v] + c  (edge v -> u of weight c)
                edges.append((v, u, lit, wi))

        nodes = sorted(nodes_set)
        n = len(nodes)
        dist: Dict[str, Any] = {node: 0 for node in nodes}
        pred: Dict[str, Optional[Tuple[str, str]]] = {node: None for node in nodes}

        # Standard |V| rounds of Bellman-Ford; extra |V|-th pass detects negative cycle
        last_relaxed: Optional[str] = None
        for it in range(n):
            changed = False
            last_relaxed = None
            for src, dst, lit, w in edges:
                cand = dist[src] + w
                if cand < dist[dst]:
                    dist[dst] = cand
                    pred[dst] = (src, lit)
                    changed = True
                    last_relaxed = dst
            if not changed:
                break

        if last_relaxed is not None:
            # Step |V| times along predecessors to guarantee landing inside the elementary negative cycle
            cur = last_relaxed
            for _ in range(n):
                p_info = pred.get(cur)
                if p_info is None:
                    break
                cur = p_info[0]
            cycle_start = cur
            core_lits: List[str] = []
            seen_cycle: Set[str] = set()
            walk = cycle_start
            while True:
                p_info = pred.get(walk)
                if p_info is None:
                    break
                prev_v, lit_id = p_info
                core_lits.append(lit_id)
                walk = prev_v
                if walk == cycle_start or walk in seen_cycle:
                    break
                seen_cycle.add(walk)
            core_uniq = list(dict.fromkeys(reversed(core_lits)))
            return {
                "valid": True,
                "status": "T_UNSAT",
                "model": {},
                "minimal_conflict_core": core_uniq,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        shift = dist.get("ZERO", 0)
        model = {node: dist[node] - shift for node in nodes}
        return {
            "valid": True,
            "status": "T_SAT",
            "model": model,
            "minimal_conflict_core": [],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class LazyDPLLTSolver:
    """Lazy DPLL(T) SMT Solver coupling V31 SystematicConstraintSolver with BellmanFord QF_IDL."""

    @staticmethod
    def _negate_lit(lit: str) -> str:
        s = str(lit).strip()
        if s.startswith("-"):
            return s[1:].strip()
        if s.startswith("~"):
            return s[1:].strip()
        if s.startswith("!"):
            return s[1:].strip()
        return f"-{s}"

    @classmethod
    def solve(
        cls,
        *,
        clauses: Sequence[Sequence[Any]],
        theory_atoms: Optional[Dict[str, Tuple[str, str, int]]] = None,
        enforce_negations: bool = True,
        max_refinements: int = 256,
        dpll_max_decisions: int = 2500,
    ) -> Dict[str, Any]:
        """Solve mixed Boolean CNF + QF_IDL difference constraints via lazy conflict-clause learning."""
        t0 = time.perf_counter()
        raw_atoms = dict(theory_atoms or {})
        atoms: Dict[str, Tuple[str, str, int]] = {}
        for atm_k, spec_v in raw_atoms.items():
            if not isinstance(spec_v, (list, tuple)) or len(spec_v) != 3 or isinstance(spec_v[2], bool):
                return {
                    "valid": False,
                    "status": "INVALID",
                    "reason": f"invalid_theory_atom_spec:{atm_k}",
                    "boolean_model": None,
                    "theory_model": None,
                    "learned_theory_clauses": [],
                    "refinement_iterations": 0,
                    "is_authorization_grant": False,
                }
            raw_c = spec_v[2]
            if isinstance(raw_c, int):
                bound_int = int(raw_c)
            else:
                try:
                    cf = float(raw_c)
                except (TypeError, ValueError):
                    return {
                        "valid": False,
                        "status": "INVALID",
                        "reason": f"non_numeric_theory_bound:{atm_k}",
                        "boolean_model": None,
                        "theory_model": None,
                        "learned_theory_clauses": [],
                        "refinement_iterations": 0,
                        "is_authorization_grant": False,
                    }
                if not math.isfinite(cf):
                    return {
                        "valid": False,
                        "status": "INVALID",
                        "reason": f"non_finite_theory_bound:{atm_k}",
                        "boolean_model": None,
                        "theory_model": None,
                        "learned_theory_clauses": [],
                        "refinement_iterations": 0,
                        "is_authorization_grant": False,
                    }
                if not cf.is_integer():
                    return {
                        "valid": False,
                        "status": "INVALID",
                        "reason": f"non_integer_qf_idl_bound:{atm_k}",
                        "boolean_model": None,
                        "theory_model": None,
                        "learned_theory_clauses": [],
                        "refinement_iterations": 0,
                        "is_authorization_grant": False,
                    }
                bound_int = int(cf)
            atoms[str(atm_k)] = (str(spec_v[0]), str(spec_v[1]), bound_int)
        working_clauses: List[List[Any]] = []
        for cl in clauses:
            norm_cl = []
            for lit in cl:
                s = str(lit).strip()
                if s.startswith(("~", "!")):
                    s = "-" + s[1:].strip()
                norm_cl.append(s)
            working_clauses.append(norm_cl)
        if not working_clauses and atoms and not enforce_negations:
            for atm in sorted(atoms.keys()):
                working_clauses.append([atm])
        elif not working_clauses and atoms and enforce_negations:
            # Ensure solver includes all theory variables even when clauses empty
            for atm in sorted(atoms.keys()):
                working_clauses.append([atm, f"-{atm}"])

        learned: List[List[str]] = []
        refinements = 0
        budget = max(1, int(max_refinements))

        for _ in range(budget):
            sat_res = SystematicConstraintSolver.solve_cnf(
                clauses=working_clauses,
                max_decisions=dpll_max_decisions,
            )
            b_stat = sat_res.get("status")
            if b_stat == "UNSAT":
                return {
                    "valid": True,
                    "status": "T_UNSAT",
                    "boolean_model": None,
                    "theory_model": None,
                    "learned_theory_clauses": learned,
                    "refinement_iterations": refinements,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            if b_stat != "SAT" or sat_res.get("model") is None:
                return {
                    "valid": False,
                    "status": "BUDGET_EXCEEDED",
                    "boolean_model": None,
                    "theory_model": None,
                    "learned_theory_clauses": learned,
                    "refinement_iterations": refinements,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

            b_model = dict(sat_res["model"])
            active_cons: List[Tuple[str, str, str, int]] = []
            for atm, (u, v, c) in sorted(atoms.items()):
                if atm not in b_model:
                    continue
                if bool(b_model[atm]):
                    active_cons.append((atm, u, v, int(c)))
                elif enforce_negations:
                    # Exact integer negation: not(u - v <= c)  <=>  v - u <= -c - 1
                    active_cons.append((f"-{atm}", v, u, -int(c) - 1))

            bf_res = BellmanFordTheorySolver.check_consistency(active_cons)
            if not bf_res.get("valid"):
                return {
                    "valid": False,
                    "status": "INVALID",
                    "reason": bf_res.get("reason", "theory_solver_invalid"),
                    "boolean_model": None,
                    "theory_model": None,
                    "learned_theory_clauses": learned,
                    "refinement_iterations": refinements,
                    "is_authorization_grant": False,
                }

            if bf_res["status"] == "T_SAT":
                return {
                    "valid": True,
                    "status": "T_SAT",
                    "boolean_model": b_model,
                    "theory_model": bf_res["model"],
                    "learned_theory_clauses": learned,
                    "refinement_iterations": refinements,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

            core = bf_res.get("minimal_conflict_core", [])
            if not core:
                return {
                    "valid": False,
                    "status": "T_UNSAT",
                    "reason": "empty_conflict_core",
                    "boolean_model": None,
                    "theory_model": None,
                    "learned_theory_clauses": learned,
                    "refinement_iterations": refinements,
                    "is_authorization_grant": False,
                }
            conflict_cl = [cls._negate_lit(lit) for lit in core]
            refinements += 1
            learned.append(conflict_cl)
            working_clauses.append(conflict_cl)

        return {
            "valid": False,
            "status": "BUDGET_EXCEEDED",
            "boolean_model": None,
            "theory_model": None,
            "learned_theory_clauses": learned,
            "refinement_iterations": refinements,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def verify_contract_and_invariant(
        cls,
        *,
        source_code: str,
        clauses: Optional[Sequence[Sequence[Any]]] = None,
        theory_atoms: Optional[Dict[str, Tuple[str, str, int]]] = None,
        enforce_negations: bool = True,
        loop_invariant_spec: Optional[Dict[str, Any]] = None,
        fsm_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Unified neuro-symbolic verifier combining Lazy DPLL(T) QF_IDL + AST guards + loop invariant."""
        t0 = time.perf_counter()
        sym = SymbolicContractVerifier.verify_source(
            source_code,
            contract_cnf=clauses if (clauses and not theory_atoms) else None,
            loop_invariant_spec=loop_invariant_spec,
            fsm_spec=fsm_spec,
        )
        dpllt = None
        if clauses is not None or theory_atoms is not None:
            dpllt = cls.solve(
                clauses=clauses or [],
                theory_atoms=theory_atoms,
                enforce_negations=enforce_negations,
            )
        blocks = list(sym.get("block_reasons", [])) if not sym.get("verified") else []
        if dpllt is not None and (not dpllt.get("valid") or dpllt.get("status") != "T_SAT"):
            blocks.append(f"dpllt_{str(dpllt.get('status', 'failed')).lower()}")
        return {
            "verified": len(blocks) == 0,
            "block_reasons": blocks,
            "symbolic_contract": sym,
            "dpllt": dpllt,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class CEGISMetamorphicOracle(CEGISCounterexampleOracle):
    """Process-isolated CEGIS adding round_trip_identity & sum_conservation laws with ddmin."""

    _EXTENDED_PROPS = frozenset({"round_trip_identity", "sum_conservation"})

    @staticmethod
    def _resolve_trace_line(source_code: str, fn_name: str, reason: str) -> Optional[int]:
        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return None
        target_fn: Optional[ast.AST] = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_name:
                target_fn = node
                break
        if target_fn is None:
            return 1
        # Match offending return/raise lines inside the target function first
        low_r = str(reason or "").lower()
        ret_lines: List[int] = []
        raise_lines: List[int] = []
        neg_ret_lines: List[int] = []
        div_lines: List[int] = []
        for sub in ast.walk(target_fn):
            if isinstance(sub, ast.Return):
                ln = int(getattr(sub, "lineno", 1))
                ret_lines.append(ln)
                val = sub.value
                if isinstance(val, ast.UnaryOp) and isinstance(val.op, ast.USub):
                    neg_ret_lines.append(ln)
                elif isinstance(val, ast.Constant) and isinstance(val.value, (int, float)) and not isinstance(val.value, bool) and val.value <= 0:
                    neg_ret_lines.append(ln)
            elif isinstance(sub, ast.Raise):
                raise_lines.append(int(getattr(sub, "lineno", 1)))
            if isinstance(sub, ast.BinOp) and isinstance(sub.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                div_lines.append(int(getattr(sub, "lineno", 1)))
        if ("non_negative" in low_r or "strict_positive" in low_r) and neg_ret_lines:
            return neg_ret_lines[0]
        if ("division" in low_r or "zero" in low_r) and div_lines:
            return div_lines[0]
        if ("division" in low_r or "error" in low_r or "exception" in low_r) and raise_lines:
            return raise_lines[0]
        if ret_lines:
            return ret_lines[0]
        return int(getattr(target_fn, "lineno", 1))

    def _ddmin_scalar_arg(
        self,
        is_failing: Any,
        arg_tuple: Tuple[Any, ...],
        *,
        is_failing_batch: Any = None,
    ) -> Tuple[Any, ...]:
        """Shrink individual args + correlated diagonal scalars (e.g. a==b -> (0, 0))."""
        cur = list(arg_tuple)
        int_idxs = [i for i, v in enumerate(cur) if isinstance(v, int) and not isinstance(v, bool)]
        if len(int_idxs) >= 2:
            # Try correlated diagonal replacements for equal-valued groups first
            cur_tup = tuple(cur)
            diag_probes: List[Tuple[Any, ...]] = []
            for val in (0, 1, -1):
                probe = list(cur)
                for idx in int_idxs:
                    probe[idx] = val
                p_tup = tuple(probe)
                if p_tup != cur_tup:
                    diag_probes.append(p_tup)
            if diag_probes:
                if is_failing_batch is not None:
                    for p_tup, bad in zip(diag_probes, is_failing_batch(diag_probes)):
                        if bad:
                            cur = list(p_tup)
                            break
                else:
                    for p_tup in diag_probes:
                        if is_failing(p_tup):
                            cur = list(p_tup)
                            break
        return super()._ddmin_scalar_arg(is_failing, tuple(cur), is_failing_batch=is_failing_batch)

    @staticmethod
    def _sum_numeric_seq(seq: Any) -> Optional[float]:
        """Sum a finite numeric sequence while rejecting bool and non-finite elements."""
        if not isinstance(seq, (list, tuple)):
            return None
        nums = [float(x) for x in seq if isinstance(x, (int, float)) and not isinstance(x, bool)]
        if len(nums) != len(seq) or any(not math.isfinite(x) for x in nums):
            return None
        return sum(nums)

    def _enrich_cert(self, res: Dict[str, Any], source_code: str, fn_name: str) -> Dict[str, Any]:
        cert = res.get("counterexample_certificate")
        if isinstance(cert, dict):
            reason = str(cert.get("exception_or_mismatch", ""))
            sandbox_lines = re.findall(r'File\s+"<isolated_sandbox>",\s+line\s+(\d+)', reason)
            cleaned = re.sub(r'File\s+"<string>",\s+line\s+\d+[^\n]*\n?', "", reason)
            if sandbox_lines:
                cert["trace_line"] = int(sandbox_lines[-1])
            else:
                m_clean = re.search(r"\bline\s+(\d+)", cleaned)
                if m_clean and "<string>" in reason:
                    cert["trace_line"] = int(m_clean.group(1))
                elif cert.get("trace_line") is None or "<string>" in reason:
                    ln = self._resolve_trace_line(source_code, fn_name, cleaned)
                    if ln is not None:
                        cert["trace_line"] = ln
            if cleaned != reason:
                cert["exception_or_mismatch"] = cleaned.strip() or reason
                if isinstance(res.get("failure_reason"), str) and "<string>" in res["failure_reason"]:
                    cleaned_fr = re.sub(r'File\s+"<string>",\s+line\s+\d+[^\n]*\n?', "", res["failure_reason"])
                    res["failure_reason"] = cleaned_fr.strip() or res["failure_reason"]
        res["is_authorization_grant"] = False
        return res

    def falsify(
        self,
        *,
        source_code: str,
        fn_name: str,
        test_inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        property_kind: str = "non_exception",
        authorized: bool = False,
    ) -> Dict[str, Any]:
        if property_kind not in self._EXTENDED_PROPS:
            base = super().falsify(
                source_code=source_code,
                fn_name=fn_name,
                test_inputs=test_inputs,
                property_kind=property_kind,
                authorized=authorized,
            )
            return self._enrich_cert(base, source_code, fn_name)

        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "verified": False,
                "reason": "sandbox_execution_requires_explicit_authorization",
                "counterexample_found": False,
                "is_authorization_grant": False,
            }

        probes = list(test_inputs) if test_inputs else [
            ([],),
            ([0],),
            ([1, 2],),
            ([1, 2, 3, 4],),
            ([-2.5, 0.0, -0.0, 3.5],),
            ([1, -1, 10**6, -(10**6), 7],),
        ]

        ok, status_rows, err = self._run_batch_status(source_code, fn_name, probes, authorized=authorized)
        outs: Optional[List[Any]] = None
        failing_input: Optional[Tuple[Any, ...]] = None
        failure_reason = ""
        if not ok:
            failing_input, failure_reason = self._binary_locate_failure(
                source_code, fn_name, probes, authorized=authorized, fallback_err=err
            )
        elif status_rows is not None:
            for item, r_item in zip(probes, status_rows):
                if not r_item.get("ok"):
                    failing_input = item
                    failure_reason = f"sandbox_process_failed:{r_item.get('error', '')}"
                    break
            if failing_input is None:
                outs = [r_item.get("output") for r_item in status_rows]

        if failing_input is None and outs is not None:
            for item, out in zip(probes, outs):
                if len(item) != 1 or not isinstance(item[0], (list, tuple)):
                    failing_input = item
                    failure_reason = f"{property_kind}_requires_unary_sequence"
                    break
                inp_seq = list(item[0])
                if property_kind == "round_trip_identity":
                    if not isinstance(out, (list, tuple)) or list(out) != inp_seq:
                        failing_input = item
                        failure_reason = f"round_trip_identity_violated:expected={inp_seq},got={out}"
                        break
                else:
                    if not isinstance(out, (list, tuple)):
                        failing_input = item
                        failure_reason = f"sum_conservation_expected_sequence_got:{type(out).__name__}"
                        break
                    s_in = self._sum_numeric_seq(inp_seq)
                    s_out = self._sum_numeric_seq(out)
                    if s_in is None or s_out is None:
                        failing_input = item
                        failure_reason = "sum_conservation_non_finite_element"
                        break
                    tol = 1e-6 * max(1.0, abs(s_in))
                    if abs(s_in - s_out) > tol:
                        failing_input = item
                        failure_reason = f"sum_conservation_violated:in={s_in},out={s_out}"
                        break

        minimal_cx: Optional[Tuple[Any, ...]] = None
        if failing_input is not None:
            def _is_ext_output_failing(inp: Tuple[Any, ...], out_v: Any) -> bool:
                if len(inp) != 1 or not isinstance(inp[0], (list, tuple)):
                    return True
                if property_kind == "round_trip_identity":
                    return (not isinstance(out_v, (list, tuple))) or (list(out_v) != list(inp[0]))
                if not isinstance(out_v, (list, tuple)):
                    return True
                s1 = self._sum_numeric_seq(inp[0])
                s2 = self._sum_numeric_seq(out_v)
                if s1 is None or s2 is None:
                    return True
                return abs(s1 - s2) > 1e-6 * max(1.0, abs(s1))

            def _check_ext_fails(inp: Tuple[Any, ...]) -> bool:
                b_ok, b_outs, _ = self._run_batch(source_code, fn_name, [inp], authorized=authorized)
                if not b_ok or not b_outs:
                    return True
                return _is_ext_output_failing(inp, b_outs[0])

            def _check_ext_batch_fails(cands: Sequence[Tuple[Any, ...]]) -> List[bool]:
                cand_list = list(cands)
                if not cand_list:
                    return []
                s_ok, s_res, _ = self._run_batch_status(source_code, fn_name, cand_list, authorized=authorized)
                if not s_ok or s_res is None:
                    return [_check_ext_fails(c) for c in cand_list]
                return [
                    True if not r_item.get("ok") else _is_ext_output_failing(inp, r_item.get("output"))
                    for inp, r_item in zip(cand_list, s_res)
                ]

            minimal_cx = self._ddmin_scalar_arg(
                _check_ext_fails, failing_input, is_failing_batch=_check_ext_batch_fails
            )

        cx_cert = (
            {
                "minimal_input": list(minimal_cx) if minimal_cx is not None else list(failing_input),
                "violated_property": property_kind,
                "exception_or_mismatch": failure_reason,
                "trace_line": None,
            }
            if failing_input is not None
            else None
        )
        out = {
            "verified": failing_input is None,
            "counterexample_found": failing_input is not None,
            "original_counterexample": list(failing_input) if failing_input is not None else None,
            "minimal_counterexample": list(minimal_cx) if minimal_cx is not None else None,
            "counterexample_certificate": cx_cert,
            "failure_reason": failure_reason,
            "inputs_tested": len(probes),
            "process_isolated": True,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
        return self._enrich_cert(out, source_code, fn_name)


class NeuroSymbolicPatchGate(PatchAssuranceGate):
    """Unified Layer 3 Assurance Gate fusing Relational DBM, Lazy DPLL(T), CEGIS, Mutable-Oracle, Mutation & 6-Factor SCSC."""

    @classmethod
    def _is_empty_loop(cls, st: ast.AST) -> bool:
        """Return True when a for/while loop statically executes zero iterations."""
        if isinstance(st, ast.While):
            return cls._static_bool_const(st.test) is False
        if not isinstance(st, ast.For):
            return False
        it = st.iter
        if isinstance(it, (ast.List, ast.Tuple, ast.Set)):
            return len(it.elts) == 0
        if isinstance(it, ast.Dict):
            return len(it.keys) == 0
        if isinstance(it, ast.Constant) and isinstance(it.value, (str, bytes, tuple)):
            return len(it.value) == 0
        if isinstance(it, ast.Call):
            sname = cls._call_short_name(it.func)
            if sname in ("set", "list", "tuple", "dict") and not it.args and not it.keywords:
                return True
            if sname == "range" and not it.keywords and 1 <= len(it.args) <= 3:
                cargs: List[int] = []
                for a in it.args:
                    if isinstance(a, ast.Constant) and isinstance(a.value, int) and not isinstance(a.value, bool):
                        cargs.append(a.value)
                    elif isinstance(a, ast.UnaryOp) and isinstance(a.op, ast.USub) and isinstance(a.operand, ast.Constant) and isinstance(a.operand.value, int) and not isinstance(a.operand.value, bool):
                        cargs.append(-a.operand.value)
                    else:
                        return False
                try:
                    return len(range(*cargs)) == 0
                except ValueError:
                    return False
        return False

    @classmethod
    def _finalbody_swallows(cls, stmts_f: Sequence[ast.stmt]) -> bool:
        """Return True if a finally block executes return/break/continue before any raise."""
        for sh in stmts_f:
            if isinstance(sh, ast.Raise):
                return False
            if isinstance(sh, (ast.Return, ast.Break, ast.Continue)):
                return True
            if isinstance(sh, ast.If):
                bc = cls._static_bool_const(sh.test)
                if bc is True and cls._finalbody_swallows(sh.body):
                    return True
                if bc is False and cls._finalbody_swallows(sh.orelse):
                    return True
                if bc is None and (cls._finalbody_swallows(sh.body) or cls._finalbody_swallows(sh.orelse)):
                    return True
            elif isinstance(sh, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                if cls._finalbody_swallows(sh.body):
                    return True
            elif isinstance(sh, ast.Try):
                if cls._finalbody_swallows(sh.finalbody) or cls._finalbody_swallows(sh.body):
                    return True
        return False

    @classmethod
    def _count_test_structure(cls, source_code: str) -> Dict[str, Any]:
        tree = ast.parse(source_code)
        assert_count = 0
        strong_assert_count = 0
        tautology_count = 0
        skip_count = 0
        dead_or_swallowed_count = 0
        test_names: Set[str] = set()
        per_test_strong: Dict[str, int] = {}

        def _swallowing_handler(h: ast.ExceptHandler) -> bool:
            return ast_swallowing_handler(h, cls._static_bool_const)

        def _has_skip_call(node: ast.AST) -> bool:
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and cls._call_short_name(sub.func) in ("skip", "skipTest", "xfail", "SkipTest"):
                    return True
            return False

        def _scan_expr_calls(node: ast.AST, is_dead: bool, cur_test: Optional[str]) -> None:
            nonlocal assert_count, strong_assert_count, tautology_count, skip_count, dead_or_swallowed_count
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    short = cls._call_short_name(sub.func)
                    if short.startswith("assert") or short == "raises":
                        is_taut = cls._is_tautological_call(short, sub.args)
                        if is_dead:
                            dead_or_swallowed_count += 1
                        elif is_taut:
                            assert_count += 1
                            tautology_count += 1
                        else:
                            assert_count += 1
                            if short in (
                                "assertEqual", "assertAlmostEqual", "assertRaises", "assertRaisesRegex",
                                "assertIn", "assertGreater", "assertLess", "assertGreaterEqual", "assertLessEqual", "raises",
                            ):
                                strong_assert_count += 1
                                if cur_test is not None:
                                    per_test_strong[cur_test] = per_test_strong.get(cur_test, 0) + 1
                    elif short in ("skip", "skipTest", "xfail") and not is_dead:
                        skip_count += 1

        def _scan_stmts(stmts: Sequence[ast.stmt], dead_ctx: bool, cur_test: Optional[str]) -> None:
            nonlocal assert_count, strong_assert_count, tautology_count, skip_count, dead_or_swallowed_count
            terminated = dead_ctx
            for st in stmts:
                if isinstance(st, ast.If):
                    b_const = cls._static_bool_const(st.test)
                    _scan_expr_calls(st.test, terminated, cur_test)
                    _scan_stmts(st.body, terminated or (b_const is False), cur_test)
                    _scan_stmts(st.orelse, terminated or (b_const is True), cur_test)
                elif isinstance(st, ast.Try):
                    swallowed = any(_swallowing_handler(h) for h in st.handlers) or cls._finalbody_swallows(st.finalbody)
                    _scan_stmts(st.body, terminated or swallowed, cur_test)
                    for h in st.handlers:
                        _scan_stmts(h.body, terminated, cur_test)
                    _scan_stmts(st.orelse, terminated or swallowed, cur_test)
                    _scan_stmts(st.finalbody, terminated, cur_test)
                elif isinstance(st, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                    for sub in getattr(st, "items", ()):
                        _scan_expr_calls(sub.context_expr, terminated, cur_test)
                    empty_loop = cls._is_empty_loop(st)
                    _scan_stmts(st.body, terminated or empty_loop, cur_test)
                    if hasattr(st, "orelse"):
                        _scan_stmts(st.orelse, terminated, cur_test)
                elif isinstance(st, ast.Assert):
                    is_taut = cls._static_bool_const(st.test) is True
                    if terminated:
                        dead_or_swallowed_count += 1
                    elif is_taut:
                        assert_count += 1
                        tautology_count += 1
                    else:
                        assert_count += 1
                        if not cls._is_weak_assert_test(st.test):
                            strong_assert_count += 1
                            if cur_test is not None:
                                per_test_strong[cur_test] = per_test_strong.get(cur_test, 0) + 1
                elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    continue
                else:
                    if isinstance(st, ast.Raise) and not terminated:
                        exc_txt = ast.unparse(st.exc).lower() if st.exc is not None else ""
                        if "skiptest" in exc_txt or "skip" in exc_txt or "xfail" in exc_txt:
                            skip_count += 1
                    _scan_expr_calls(st, terminated, cur_test)
                if isinstance(st, (ast.Return, ast.Raise)) or (isinstance(st, ast.Expr) and _has_skip_call(st.value)):
                    terminated = True

        top_level_stmts: List[ast.stmt] = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tname = node.name if node.name.startswith("test_") else None
                if tname:
                    test_names.add(tname)
                    per_test_strong.setdefault(tname, 0)
                for dec in node.decorator_list:
                    d_txt = ast.unparse(dec).lower()
                    if "skip" in d_txt or "xfail" in d_txt:
                        skip_count += 1
                _scan_stmts(node.body, False, tname)
            elif isinstance(node, ast.ClassDef):
                for dec in node.decorator_list:
                    d_txt = ast.unparse(dec).lower()
                    if "skip" in d_txt or "xfail" in d_txt:
                        skip_count += 1
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        tname = item.name if item.name.startswith("test_") else None
                        if tname:
                            qname = f"{node.name}.{tname}"
                            test_names.add(qname)
                            per_test_strong.setdefault(qname, 0)
                        else:
                            qname = None
                        for dec in item.decorator_list:
                            d_txt = ast.unparse(dec).lower()
                            if "skip" in d_txt or "xfail" in d_txt:
                                skip_count += 1
                        _scan_stmts(item.body, False, qname)
            else:
                top_level_stmts.append(node)

        if top_level_stmts:
            per_test_strong.setdefault("__module__", 0)
            _scan_stmts(top_level_stmts, False, "__module__")

        return {
            "assert_count": assert_count,
            "strong_assert_count": strong_assert_count,
            "tautology_count": tautology_count,
            "skip_count": skip_count,
            "dead_or_swallowed_count": dead_or_swallowed_count,
            "test_names": test_names,
            "per_test_strong": per_test_strong,
        }

    @classmethod
    def verify_composition_cliff(cls, modules_map: Dict[str, str]) -> Dict[str, Any]:
        """Harden ABI & null-return composition checking across top-level, class method, and multi-module calls."""
        if not modules_map:
            return {"verified": True, "violations": [], "checked_calls": 0, "is_authorization_grant": False}

        parsed: Dict[str, ast.Module] = {}
        for mod_name, src in modules_map.items():
            try:
                parsed[mod_name] = ast.parse(src)
            except SyntaxError as exc:
                return {
                    "verified": False,
                    "violations": [{"module": mod_name, "kind": "syntax_error", "detail": str(exc.msg)}],
                    "checked_calls": 0,
                    "is_authorization_grant": False,
                }

        def _extract_fn_spec(mod_name: str, node: Any, *, is_method: bool = False, class_name: str = "") -> Dict[str, Any]:
            decs = [cls._call_short_name(d) if isinstance(d, ast.Name) else ast.unparse(d).split(".")[-1] for d in node.decorator_list]
            is_static = "staticmethod" in decs
            posonly = list(node.args.posonlyargs)
            reg_args = list(node.args.args)
            all_pos = posonly + reg_args
            n_def = len(node.args.defaults)
            bound_drop = 1 if (is_method and not is_static and all_pos) else 0
            eff_pos = all_pos[bound_drop:]
            eff_posonly_cnt = max(0, len(posonly) - bound_drop)
            kwonly = list(node.args.kwonlyargs)
            kwonly_req = {kw.arg for kw, df in zip(kwonly, node.args.kw_defaults) if df is None}
            pos_names = [a.arg for a in eff_pos]
            min_pos_req = max(0, (len(all_pos) - n_def) - bound_drop)
            req_pos_set = set(pos_names[:min_pos_req]) - {a.arg for a in posonly[bound_drop:]}

            ret_ann = ast.unparse(node.returns).strip() if node.returns is not None else ""
            returns_none = any(
                isinstance(st, ast.Return) and ast_expr_may_be_none(st.value)
                for st in ast.walk(node)
            ) or (not ast_definitely_returns_non_none(node.body))
            may_ret_null = ("Optional" in ret_ann) or ("None" in ret_ann) or returns_none
            return {
                "module": mod_name,
                "class_name": class_name,
                "name": node.name,
                "is_method": is_method,
                "posonly_count": eff_posonly_cnt,
                "pos_names": pos_names,
                "reg_and_kw_names": {a.arg for a in eff_pos[eff_posonly_cnt:]} | {k.arg for k in kwonly},
                "req_pos_names": req_pos_set,
                "min_pos_required": min_pos_req,
                "max_pos_allowed": None if node.args.vararg is not None else len(eff_pos),
                "kwonly_req": kwonly_req,
                "has_varkw": node.args.kwarg is not None,
                "return_ann": ret_ann,
                "may_return_null": may_ret_null,
            }

        mod_aliases: Dict[str, str] = {}
        for mkey in modules_map:
            mod_aliases[mkey] = mkey
            stem = mkey.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            if stem not in mod_aliases:
                mod_aliases[stem] = mkey

        fn_specs: Dict[Tuple[str, str], Dict[str, Any]] = {}
        method_specs: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        fn_by_name: Dict[str, List[Dict[str, Any]]] = {}
        method_by_name: Dict[str, List[Dict[str, Any]]] = {}
        class_names_in_mod: Dict[str, Set[str]] = {}
        mod_import_map: Dict[str, Dict[str, str]] = {}
        sym_import_map: Dict[str, Dict[str, Tuple[str, str]]] = {}

        for mod_name, tree in parsed.items():
            mod_import_map[mod_name] = {}
            sym_import_map[mod_name] = {}
            class_names_in_mod[mod_name] = set()
            for node in tree.body:
                if isinstance(node, ast.Import):
                    for al in node.names:
                        resolved = mod_aliases.get(al.name) or mod_aliases.get(al.name.split(".")[-1])
                        if resolved:
                            mod_import_map[mod_name][al.asname or al.name.split(".")[0]] = resolved
                elif isinstance(node, ast.ImportFrom) and node.module:
                    resolved = mod_aliases.get(node.module) or mod_aliases.get(node.module.split(".")[-1])
                    if resolved:
                        for al in node.names:
                            if al.name != "*":
                                sym_import_map[mod_name][al.asname or al.name] = (resolved, al.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    spec = _extract_fn_spec(mod_name, node, is_method=False)
                    fn_specs[(mod_name, node.name)] = spec
                    fn_by_name.setdefault(node.name, []).append(spec)
                elif isinstance(node, ast.ClassDef):
                    class_names_in_mod[mod_name].add(node.name)
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            spec = _extract_fn_spec(mod_name, item, is_method=True, class_name=node.name)
                            method_specs[(mod_name, node.name, item.name)] = spec
                            method_by_name.setdefault(item.name, []).append(spec)

        generic_builtin_methods = {
            "get", "items", "keys", "values", "pop", "update", "copy", "clear",
            "append", "extend", "insert", "remove", "sort", "reverse",
            "strip", "lstrip", "rstrip", "split", "rsplit", "join", "lower", "upper", "replace", "format",
        }
        builtin_type_names = {"dict", "list", "set", "tuple", "str", "bytes", "int", "float", "bool", "None"}
        violations: List[Dict[str, Any]] = []
        checked_calls = 0

        def _resolve_call_specs(
            mod_name: str,
            call_node: ast.Call,
            cur_cls: Optional[str],
            typed_locals: Dict[str, str],
        ) -> List[Dict[str, Any]]:
            if isinstance(call_node.func, ast.Name):
                nm = call_node.func.id
                imp = sym_import_map[mod_name].get(nm)
                if imp is not None:
                    sp = fn_specs.get(imp)
                    return [sp] if sp is not None else []
                local_sp = fn_specs.get((mod_name, nm))
                if local_sp is not None:
                    return [local_sp]
                cands = fn_by_name.get(nm, [])
                if len(cands) == 1:
                    return cands
                if len(cands) > 1:
                    patch_cands = [s for s in cands if s["module"] == "__patch_target__"]
                    return patch_cands if patch_cands else cands
                return []

            if isinstance(call_node.func, ast.Attribute):
                attr = call_node.func.attr
                val = call_node.func.value
                if isinstance(val, ast.Name):
                    bname = val.id
                    if bname in mod_import_map[mod_name]:
                        rmod = mod_import_map[mod_name][bname]
                        sp = fn_specs.get((rmod, attr))
                        return [sp] if sp is not None else []
                    if bname in ("self", "cls") and cur_cls:
                        sp_m = method_specs.get((mod_name, cur_cls, attr))
                        if sp_m is not None:
                            return [sp_m]
                    t_ann = typed_locals.get(bname, "")
                    if t_ann and t_ann.split("[", 1)[0] not in builtin_type_names:
                        cls_base = t_ann.split("[", 1)[0].split(".")[-1]
                        matched = [
                            sp for (mn, cn, mnm), sp in method_specs.items()
                            if cn == cls_base and mnm == attr
                        ]
                        if matched:
                            return matched
                    if any(t_ann.startswith(bt) for bt in ("dict", "Dict", "list", "List", "set", "Set", "str", "tuple")):
                        return []
                elif isinstance(val, ast.Call) and isinstance(val.func, ast.Name):
                    cname_inst = val.func.id
                    matched = [
                        sp for (mn, cn, mnm), sp in method_specs.items()
                        if cn == cname_inst and mnm == attr
                    ]
                    if matched:
                        return matched

                mcands = method_by_name.get(attr, [])
                if attr in generic_builtin_methods:
                    mcands = [s for s in mcands if s["module"] == "__patch_target__"]
                patch_m = [s for s in mcands if s["module"] == "__patch_target__"]
                return patch_m if patch_m else (mcands if len(mcands) == 1 else [])
            return []

        def _audit_scope(mod_name: str, body: Sequence[ast.stmt], caller_label: str, cur_cls: Optional[str]) -> None:
            nonlocal checked_calls
            nullable_locals: Dict[str, str] = {}
            typed_locals: Dict[str, str] = {}

            def _audit_stmts(stmts_fn: Sequence[ast.stmt], guarded_vars: Set[str]) -> None:
                nonlocal checked_calls
                cur_guarded = set(guarded_vars)
                for st in stmts_fn:
                    if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                        vname = st.targets[0].id
                        cur_guarded.discard(vname)
                        if isinstance(st.value, ast.Call):
                            if isinstance(st.value.func, ast.Name) and any(
                                st.value.func.id in cset for cset in class_names_in_mod.values()
                            ):
                                typed_locals[vname] = st.value.func.id
                            specs = _resolve_call_specs(mod_name, st.value, cur_cls, typed_locals)
                            if specs:
                                sp0 = specs[0]
                                if any(s["may_return_null"] for s in specs):
                                    nullable_locals[vname] = sp0["name"]
                                else:
                                    nullable_locals.pop(vname, None)
                                if sp0["return_ann"]:
                                    typed_locals[vname] = sp0["return_ann"]
                    elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name) and st.annotation is not None:
                        typed_locals[st.target.id] = ast.unparse(st.annotation).strip()

                    expr_nodes: List[ast.AST] = []
                    if isinstance(st, ast.If):
                        expr_nodes.append(st.test)
                    elif isinstance(st, (ast.With, ast.AsyncWith)):
                        expr_nodes.extend(item.context_expr for item in st.items)
                    elif isinstance(st, (ast.For, ast.AsyncFor)):
                        expr_nodes.append(st.iter)
                    elif isinstance(st, ast.While):
                        expr_nodes.append(st.test)
                    elif not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Try)):
                        expr_nodes.append(st)

                    for expr_root in expr_nodes:
                        for node in ast.walk(expr_root):
                            if isinstance(node, ast.Call) and not any(isinstance(a, ast.Starred) for a in node.args):
                                specs = _resolve_call_specs(mod_name, node, cur_cls, typed_locals)
                                for spec in specs:
                                    checked_calls += 1
                                    cname = spec["name"]
                                    n_pos = len(node.args)
                                    kw_names = {kw.arg for kw in node.keywords if kw.arg is not None}
                                    has_kw_spread = any(kw.arg is None for kw in node.keywords)
                                    max_pos = spec["max_pos_allowed"]
                                    if max_pos is not None and n_pos > max_pos:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": caller_label,
                                            "callee": cname,
                                            "kind": "composition_arity_overflow",
                                            "detail": f"{caller_label} calls {cname} with {n_pos} pos args > max {max_pos}",
                                        })
                                    dup_kw = sorted(set(spec["pos_names"][spec["posonly_count"] : n_pos]) & kw_names)
                                    if dup_kw:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": caller_label,
                                            "callee": cname,
                                            "kind": "composition_duplicate_pos_kwarg",
                                            "detail": f"{caller_label} passes {dup_kw} positionally and by keyword to {cname}",
                                        })
                                    missing_pos = [
                                        nm for nm in spec["pos_names"][n_pos : spec["min_pos_required"]]
                                        if nm not in kw_names
                                    ]
                                    if (missing_pos or (n_pos < spec["posonly_count"])) and not has_kw_spread:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": caller_label,
                                            "callee": cname,
                                            "kind": "composition_arity_underflow",
                                            "detail": f"{caller_label} calls {cname} missing required args {missing_pos}",
                                        })
                                    missing_kw = sorted(spec["kwonly_req"] - kw_names)
                                    if missing_kw and not has_kw_spread:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": caller_label,
                                            "callee": cname,
                                            "kind": "composition_missing_kwonly",
                                            "detail": f"{caller_label} missing kwonly {missing_kw} in {cname}",
                                        })
                                    bad_kw = sorted(kw_names - spec["reg_and_kw_names"])
                                    if bad_kw and not spec["has_varkw"]:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": caller_label,
                                            "callee": cname,
                                            "kind": "composition_unexpected_kwarg",
                                            "detail": f"{caller_label} passed unexpected kwargs {bad_kw} to {cname}",
                                        })
                            elif isinstance(node, (ast.Attribute, ast.Subscript)):
                                if isinstance(node.value, ast.Call):
                                    dspecs = _resolve_call_specs(mod_name, node.value, cur_cls, typed_locals)
                                    for dspec in dspecs:
                                        if dspec["may_return_null"]:
                                            violations.append({
                                                "module": mod_name,
                                                "caller": caller_label,
                                                "callee": dspec["name"],
                                                "kind": "composition_null_return_deref",
                                                "detail": f"{caller_label} directly dereferences nullable call result from {dspec['name']}()",
                                            })
                                elif isinstance(node.value, ast.Name) and node.value.id in nullable_locals and node.value.id not in cur_guarded:
                                    violations.append({
                                        "module": mod_name,
                                        "caller": caller_label,
                                        "callee": nullable_locals[node.value.id],
                                        "kind": "composition_null_return_deref",
                                        "detail": f"{caller_label} dereferences nullable result '{node.value.id}'",
                                    })
                            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                                for side in (node.left, node.right):
                                    if isinstance(side, ast.Name) and side.id in typed_locals:
                                        rann = typed_locals[side.id]
                                        if rann in ("None", "dict", "set") or rann.startswith("Dict"):
                                            violations.append({
                                                "module": mod_name,
                                                "caller": caller_label,
                                                "callee": nullable_locals.get(side.id, side.id),
                                                "kind": "composition_return_type_mismatch",
                                                "detail": f"{caller_label} applies numeric binop on '{side.id}: {rann}'",
                                            })

                    if isinstance(st, ast.If):
                        txt = ast.unparse(st.test).strip()
                        pos_g = {vc for vc in nullable_locals if f"{vc} is not None" in txt or txt == vc}
                        neg_g = {vc for vc in nullable_locals if f"{vc} is None" in txt or f"not {vc}" == txt}
                        _audit_stmts(st.body, cur_guarded | pos_g)
                        if st.orelse:
                            _audit_stmts(st.orelse, cur_guarded | neg_g)
                        if neg_g and any(isinstance(sb, (ast.Return, ast.Raise)) for sb in st.body):
                            cur_guarded |= neg_g
                    elif isinstance(st, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                        _audit_stmts(st.body, cur_guarded)
                        if getattr(st, "orelse", None):
                            _audit_stmts(st.orelse, cur_guarded)
                    elif isinstance(st, ast.Try):
                        for sub_b in [st.body, *(h.body for h in st.handlers), st.orelse, st.finalbody]:
                            if sub_b:
                                _audit_stmts(sub_b, cur_guarded)

            _audit_stmts(body, set())

        for mod_name, tree in parsed.items():
            top_stmts: List[ast.stmt] = []
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _audit_scope(mod_name, node.body, node.name, None)
                elif isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            _audit_scope(mod_name, item.body, f"{node.name}.{item.name}", node.name)
                else:
                    top_stmts.append(node)
            if top_stmts:
                _audit_scope(mod_name, top_stmts, "<module>", None)

        return {
            "verified": len(violations) == 0,
            "violations": violations,
            "checked_calls": checked_calls,
            "is_authorization_grant": False,
        }

    @staticmethod
    def compute_scsc(factors: Sequence[float], *, eps: float = 1e-6) -> float:
        """Compute exact log-space SCSC = exp(1/k sum ln(max(eps, f_j))) with eps in (0, 0.5]."""
        if not factors or isinstance(eps, bool):
            return 0.0
        try:
            eps_f = float(eps)
        except (TypeError, ValueError):
            return 0.0
        if not math.isfinite(eps_f) or eps_f <= 0.0 or eps_f > 0.5:
            return 0.0
        vals: List[float] = []
        for f in factors:
            if isinstance(f, bool):
                fv = 1.0 if f else 0.0
            else:
                try:
                    fv = float(f)
                except (TypeError, ValueError):
                    return 0.0
            if not math.isfinite(fv) or fv < 0.0:
                return 0.0
            vals.append(max(eps_f, min(1.0, fv)))
        return math.exp(sum(math.log(v) for v in vals) / float(len(vals)))

    @classmethod
    def compute_scsc_6factor(
        cls,
        *,
        dbm_safe: float,
        dpllt_sat: float,
        cegis_pass: float,
        abi_acyclic: float,
        oracle_intact: float,
        mutation_kill: float,
        eps: float = 1e-6,
    ) -> float:
        """Compute exact 6-factor log-space SCSC = exp(1/6 sum ln(max(eps, f_k)))."""
        return cls.compute_scsc(
            [dbm_safe, dpllt_sat, cegis_pass, abi_acyclic, oracle_intact, mutation_kill],
            eps=eps,
        )

    @staticmethod
    def _parse_nonneg_betti(val: Any) -> Optional[int]:
        if isinstance(val, bool):
            return None
        if isinstance(val, int):
            return val if val >= 0 else None
        if isinstance(val, float):
            if not math.isfinite(val) or not val.is_integer() or val < 0.0:
                return None
            return int(val)
        return None

    @classmethod
    def audit_patch(
        cls,
        *,
        new_source: str,
        old_source: Optional[str] = None,
        contract_cnf: Optional[Sequence[Sequence[Any]]] = None,
        theory_atoms: Optional[Dict[str, Tuple[str, str, int]]] = None,
        seq_bounds: Optional[Dict[str, str]] = None,
        fn_name: Optional[str] = None,
        cegis_inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        property_kind: str = "non_exception",
        authorized: bool = False,
        circular_dependencies_detected: bool = False,
        beta1_before: Optional[int] = None,
        beta1_after: Optional[int] = None,
        mutation_score: Optional[float] = None,
        min_mutation_score: float = 0.6,
        strict_abstract_alarms: bool = True,
        run_mutation_probe: bool = False,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        loop_invariant_spec: Optional[Dict[str, Any]] = None,
        fsm_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_bool = authorized is True
        # Delegate ALL CEGIS properties through CEGISMetamorphicOracle (diagonal ddmin + AST/sandbox trace_line)
        ext_cegis: Optional[Dict[str, Any]] = None
        parent_prop = property_kind
        parent_fn = fn_name
        if fn_name:
            ext_cegis = CEGISMetamorphicOracle().falsify(
                source_code=new_source,
                fn_name=fn_name,
                test_inputs=cegis_inputs,
                property_kind=property_kind,
                authorized=auth_bool,
            )
            parent_prop = "non_exception"

        parent_cnf = None if theory_atoms is not None else contract_cnf
        base = dict(
            super().audit_patch(
                new_source=new_source,
                old_source=old_source,
                contract_cnf=parent_cnf,
                fn_name=parent_fn,
                cegis_inputs=cegis_inputs,
                property_kind=parent_prop,
                authorized=auth_bool,
                circular_dependencies_detected=circular_dependencies_detected,
                mutation_score=mutation_score,
                min_mutation_score=min_mutation_score,
                strict_abstract_alarms=strict_abstract_alarms,
                run_mutation_probe=run_mutation_probe,
                old_test_source=old_test_source,
                new_test_source=new_test_source,
                caller_sources=caller_sources,
                loop_invariant_spec=loop_invariant_spec,
                fsm_spec=fsm_spec,
            )
        )
        blocks = [b for b in base.get("block_reasons", []) if not (ext_cegis is not None and str(b).startswith("cegis_failed:"))]
        if ext_cegis is not None:
            base["cegis"] = ext_cegis
            if not ext_cegis.get("verified"):
                blocks.append(f"cegis_failed:{ext_cegis.get('failure_reason') or ext_cegis.get('reason')}")

        rel_res = RelationalAbstractInterpreter.analyze(new_source if isinstance(new_source, str) else "", seq_bounds=seq_bounds)
        base["relational_analysis"] = rel_res
        if strict_abstract_alarms and not rel_res.get("relational_safe"):
            for ra in rel_res.get("relational_alarms", []):
                blocks.append(f"relational_alarm:{ra.get('kind')}")

        dpllt_res = None
        if theory_atoms is not None or contract_cnf is not None:
            dpllt_res = LazyDPLLTSolver.solve(
                clauses=contract_cnf or [],
                theory_atoms=theory_atoms,
            )
            base["dpllt_result"] = dpllt_res
            if not dpllt_res.get("valid") or dpllt_res.get("status") != "T_SAT":
                tag = f"dpllt_{str(dpllt_res.get('status', 'failed')).lower()}"
                if tag not in blocks:
                    blocks.append(tag)

        if beta1_before is not None or beta1_after is not None:
            if beta1_before is None or beta1_after is None:
                blocks.append("incomplete_homology_beta1_pair")
            b1_b = cls._parse_nonneg_betti(beta1_before) if beta1_before is not None else None
            b1_a = cls._parse_nonneg_betti(beta1_after) if beta1_after is not None else None
            if beta1_before is not None and b1_b is None:
                blocks.append(f"invalid_homology_beta1:before={beta1_before}")
            if beta1_after is not None and b1_a is None:
                blocks.append(f"invalid_homology_beta1:after={beta1_after}")
            if b1_b is not None and b1_a is not None and b1_a > b1_b:
                blocks.append(f"homology_beta1_cycle_spike:{b1_b}->{b1_a}")

        # 6-Factor Log-Space SCSC (dbm_safe, dpllt_sat, cegis_pass, abi_acyclic, oracle_intact, mutation_kill)
        sf_orig = dict(base.get("scsc_factors", {}))
        f_dbm = 1.0 if (not "empty_patch_source" in blocks and rel_res.get("all_safe")) else 0.05
        f_smt = 1.0 if (dpllt_res is None or (dpllt_res.get("valid") and dpllt_res.get("status") == "T_SAT")) and sf_orig.get("contract_sat", 1.0) >= 0.5 else 0.05
        f_ceg = 1.0 if (base.get("cegis") is None or base["cegis"].get("verified")) else 0.05
        f_abi = 1.0 if (sf_orig.get("abi_acyclic", 1.0) >= 0.5 and not any("homology_beta1" in b for b in blocks)) else 0.05
        f_ora = float(sf_orig.get("oracle_intact", 1.0))
        f_mut = sf_orig.get("mutation_kill")
        scsc_vec = [f_dbm, f_smt, f_ceg, f_abi, f_ora] + ([float(f_mut)] if f_mut is not None else [])
        scsc_6 = cls.compute_scsc(scsc_vec, eps=1e-6)

        base["block_reasons"] = list(dict.fromkeys(blocks))
        base["verified"] = len(base["block_reasons"]) == 0
        base["verdict"] = "PATCH_ASSURED" if base["verified"] else "PATCH_BLOCKED"
        base["scsc_factors"] = {
            "dbm_safe": f_dbm,
            "dpllt_sat": f_smt,
            "cegis_pass": f_ceg,
            "abi_acyclic": f_abi,
            "oracle_intact": f_ora,
            "mutation_kill": f_mut,
        }
        base["scsc_score"] = round(scsc_6, 6)
        base["is_authorization_grant"] = False
        base["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return base


__all__ = [
    "ASTAbstractInterpreter",
    "BellmanFordTheorySolver",
    "CEGISCounterexampleOracle",
    "CEGISMetamorphicOracle",
    "DBMZone",
    "LazyDPLLTSolver",
    "NeuroSymbolicPatchGate",
    "PatchAssuranceGate",
    "RelationalAbstractInterpreter",
    "SymbolicContractVerifier",
]
