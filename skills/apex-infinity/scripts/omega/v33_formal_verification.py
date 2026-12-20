"""APEX INFINITY V33 AION-Omega Layer 3: Abstract Interpretation, DPLL Contracts & Delta-CEGIS."""

from __future__ import annotations

import ast
import copy
import math
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from .asdvif_causal_math_world import ProcessIsolatedSandbox, SandboxViolation
from .v31_neuro_symbolic_reasoner import SystematicConstraintSolver
from .v33_spectral_context import VersionedEGraphEngine


def ast_expr_may_be_none(expr: Optional[ast.AST]) -> bool:
    """Return True when an AST return expression statically evaluates to or may branch to None."""
    if expr is None:
        return True
    if isinstance(expr, ast.Constant):
        return expr.value is None
    if isinstance(expr, ast.IfExp):
        return ast_expr_may_be_none(expr.body) or ast_expr_may_be_none(expr.orelse)
    return False


def ast_definitely_returns_non_none(stmts_b: Sequence[ast.stmt]) -> bool:
    """Return True when all static control-flow paths explicitly return or raise."""
    for st_b in stmts_b:
        if isinstance(st_b, (ast.Return, ast.Raise)):
            return True
        if isinstance(st_b, ast.If) and st_b.orelse:
            if ast_definitely_returns_non_none(st_b.body) and ast_definitely_returns_non_none(st_b.orelse):
                return True
    return False


def ast_has_live_raise(
    stmts_h: Sequence[ast.stmt],
    static_bool_fn: Callable[[ast.AST], Optional[bool]],
) -> bool:
    """Return True if a statement sequence contains an executable raise statement."""
    for sh in stmts_h:
        if isinstance(sh, ast.Raise):
            return True
        if isinstance(sh, ast.If):
            bc = static_bool_fn(sh.test)
            if bc is True and ast_has_live_raise(sh.body, static_bool_fn):
                return True
            if bc is False and ast_has_live_raise(sh.orelse, static_bool_fn):
                return True
            if bc is None and (ast_has_live_raise(sh.body, static_bool_fn) or ast_has_live_raise(sh.orelse, static_bool_fn)):
                return True
        elif isinstance(sh, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
            if ast_has_live_raise(sh.body, static_bool_fn):
                return True
        elif isinstance(sh, ast.Try):
            if (
                ast_has_live_raise(sh.body, static_bool_fn)
                or ast_has_live_raise(sh.finalbody, static_bool_fn)
                or ast_has_live_raise(sh.orelse, static_bool_fn)
            ):
                return True
    return False


def ast_swallowing_handler(
    handler: ast.ExceptHandler,
    static_bool_fn: Callable[[ast.AST], Optional[bool]],
) -> bool:
    """Return True if handler catches AssertionError/Exception/BaseException without a live raise."""
    matches = handler.type is None or any(
        n in ast.unparse(handler.type) for n in ("AssertionError", "Exception", "BaseException")
    )
    return matches and (not ast_has_live_raise(handler.body, static_bool_fn))


def _sign_from_interval(lo: float, hi: float) -> str:
    if lo > hi:
        return "BOT"
    if lo == 0.0 and hi == 0.0:
        return "ZERO"
    if lo > 0.0:
        return "POS"
    if hi < 0.0:
        return "NEG"
    if lo >= 0.0:
        return "NON_NEG"
    if hi <= 0.0:
        return "NON_POS"
    return "TOP"


class AbstractVal:
    """Reduced product domain: Interval [lo, hi] x Nullability x Sign x NonFinite x Taint."""

    __slots__ = ("lo", "hi", "nullability", "sign", "may_be_nan", "taint")

    def __init__(
        self,
        lo: float = float("-inf"),
        hi: float = float("inf"),
        nullability: str = "MAYBE_NULL",
        sign: Optional[str] = None,
        may_be_nan: bool = False,
        taint: str = "UNTAINTED",
    ) -> None:
        self.lo = float(lo)
        self.hi = float(hi)
        self.nullability = nullability
        self.sign = sign if sign is not None else _sign_from_interval(self.lo, self.hi)
        self.may_be_nan = bool(may_be_nan)
        self.taint = "TAINTED" if str(taint).upper() == "TAINTED" else "UNTAINTED"

    @staticmethod
    def join_taint(t1: str, t2: str) -> str:
        return "TAINTED" if (t1 == "TAINTED" or t2 == "TAINTED") else "UNTAINTED"

    @classmethod
    def top(cls) -> "AbstractVal":
        return cls(float("-inf"), float("inf"), "MAYBE_NULL", "TOP", False, "UNTAINTED")

    @classmethod
    def const(cls, val: Any) -> "AbstractVal":
        if val is None:
            return cls(float("-inf"), float("inf"), "NULL", "TOP", False, "UNTAINTED")
        if isinstance(val, bool):
            v = 1.0 if val else 0.0
            return cls(v, v, "NON_NULL", "POS" if v > 0 else "ZERO", False, "UNTAINTED")
        if isinstance(val, (int, float)):
            fv = float(val)
            if math.isfinite(fv):
                return cls(fv, fv, "NON_NULL", _sign_from_interval(fv, fv), False, "UNTAINTED")
            return cls(float("-inf"), float("inf"), "NON_NULL", "TOP", True, "UNTAINTED")
        return cls(float("-inf"), float("inf"), "NON_NULL", "TOP", False, "UNTAINTED")

    def copy(self) -> "AbstractVal":
        return AbstractVal(self.lo, self.hi, self.nullability, self.sign, self.may_be_nan, self.taint)

    def join(self, other: "AbstractVal") -> "AbstractVal":
        lo = min(self.lo, other.lo)
        hi = max(self.hi, other.hi)
        if self.nullability == other.nullability:
            null_b = self.nullability
        else:
            null_b = "MAYBE_NULL"
        return AbstractVal(
            lo,
            hi,
            null_b,
            _sign_from_interval(lo, hi),
            self.may_be_nan or other.may_be_nan,
            self.join_taint(self.taint, other.taint),
        )

    def widen(self, other: "AbstractVal", thresholds: Sequence[float] = ()) -> "AbstractVal":
        if other.lo >= self.lo:
            lo = self.lo
        else:
            cands_lo = [t for t in thresholds if math.isfinite(t) and t <= other.lo and t < self.lo]
            lo = max(cands_lo) if cands_lo else float("-inf")
        if other.hi <= self.hi:
            hi = self.hi
        else:
            cands_hi = [t for t in thresholds if math.isfinite(t) and t >= other.hi and t > self.hi]
            hi = min(cands_hi) if cands_hi else float("inf")
        null_b = self.nullability if self.nullability == other.nullability else "MAYBE_NULL"
        return AbstractVal(
            lo,
            hi,
            null_b,
            _sign_from_interval(lo, hi),
            self.may_be_nan or other.may_be_nan,
            self.join_taint(self.taint, other.taint),
        )

    def may_be_zero(self) -> bool:
        return (self.lo <= 0.0 <= self.hi) or self.may_be_nan

    def may_be_null(self) -> bool:
        return self.nullability in ("NULL", "MAYBE_NULL")

    def add(self, other: "AbstractVal") -> "AbstractVal":
        lo = self.lo + other.lo
        hi = self.hi + other.hi
        nan_flag = self.may_be_nan or other.may_be_nan or math.isnan(lo) or math.isnan(hi)
        if nan_flag:
            lo = float("-inf") if math.isnan(lo) else lo
            hi = float("inf") if math.isnan(hi) else hi
        return AbstractVal(lo, hi, "NON_NULL", may_be_nan=nan_flag, taint=self.join_taint(self.taint, other.taint))

    def sub(self, other: "AbstractVal") -> "AbstractVal":
        lo = self.lo - other.hi
        hi = self.hi - other.lo
        nan_flag = self.may_be_nan or other.may_be_nan or math.isnan(lo) or math.isnan(hi)
        if nan_flag:
            lo = float("-inf") if math.isnan(lo) else lo
            hi = float("inf") if math.isnan(hi) else hi
        return AbstractVal(lo, hi, "NON_NULL", may_be_nan=nan_flag, taint=self.join_taint(self.taint, other.taint))

    def mul(self, other: "AbstractVal") -> "AbstractVal":
        nan_flag = self.may_be_nan or other.may_be_nan
        taint_flag = self.join_taint(self.taint, other.taint)
        if any(math.isinf(x) for x in (self.lo, self.hi, other.lo, other.hi)):
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=nan_flag, taint=taint_flag)
        prods = [
            self.lo * other.lo,
            self.lo * other.hi,
            self.hi * other.lo,
            self.hi * other.hi,
        ]
        return AbstractVal(min(prods), max(prods), "NON_NULL", may_be_nan=nan_flag, taint=taint_flag)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "lo": "-inf" if math.isinf(self.lo) and self.lo < 0 else ("+inf" if math.isinf(self.lo) else round(self.lo, 6)),
            "hi": "+inf" if math.isinf(self.hi) and self.hi > 0 else ("-inf" if math.isinf(self.hi) else round(self.hi, 6)),
            "nullability": self.nullability,
            "sign": self.sign,
            "may_be_nan": self.may_be_nan,
            "taint": self.taint,
        }


class ASTAbstractInterpreter:
    """Path-sensitive 4-way Interval x Nullability x Sign x Taint abstract interpreter with loop widening."""

    _TAINT_SOURCE_PREFIXES = ("tainted", "untrusted", "user_input", "raw_input", "raw_query", "raw_sql", "raw_cmd", "req_")
    _TAINT_SOURCE_CALLS = frozenset({
        "input", "sys.stdin.read", "request.args.get", "request.form.get",
        "request.json.get", "request.get_json", "os.environ.get", "read_untrusted",
    })
    _TAINT_SOURCE_BASES = ("request.args", "request.form", "request.json", "sys.argv", "os.environ")
    _TAINT_SANITIZER_CALLS = frozenset({
        "sanitize", "escape", "html.escape", "shlex.quote", "re.escape",
        "parameterize", "bleach.clean", "int", "bool",
    })
    _TAINT_SINK_CALLS = frozenset({
        "eval", "exec", "os.system", "os.popen", "open",
        "subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_output",
    })
    _TAINT_SINK_METHODS = frozenset({"execute", "executemany", "raw", "system", "popen"})

    @classmethod
    def _is_tainted_param(cls, name: str) -> bool:
        low = name.lower()
        return any(low.startswith(pref) for pref in cls._TAINT_SOURCE_PREFIXES)

    @staticmethod
    def _call_name(func: ast.AST) -> str:
        try:
            return ast.unparse(func)
        except (AttributeError, TypeError, ValueError, RecursionError):
            return ""

    @classmethod
    def _eval_expr(
        cls,
        expr: ast.AST,
        env: Dict[str, AbstractVal],
        seq_lengths: Dict[str, AbstractVal],
        alarms: List[Dict[str, Any]],
    ) -> AbstractVal:
        if isinstance(expr, ast.Constant):
            return AbstractVal.const(expr.value)
        if isinstance(expr, ast.Name):
            if expr.id in env:
                return env[expr.id].copy()
            v = AbstractVal.top()
            if cls._is_tainted_param(expr.id):
                v.taint = "TAINTED"
            return v
        if isinstance(expr, ast.JoinedStr):
            taint = "UNTAINTED"
            for part in expr.values:
                if isinstance(part, ast.FormattedValue):
                    pv = cls._eval_expr(part.value, env, seq_lengths, alarms)
                    taint = AbstractVal.join_taint(taint, pv.taint)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", False, taint)
        if isinstance(expr, ast.IfExp):
            cls._eval_expr(expr.test, env, seq_lengths, alarms)
            bv = cls._eval_expr(expr.body, env, seq_lengths, alarms)
            ev = cls._eval_expr(expr.orelse, env, seq_lengths, alarms)
            return bv.join(ev)
        if isinstance(expr, ast.UnaryOp):
            inner = cls._eval_expr(expr.operand, env, seq_lengths, alarms)
            if isinstance(expr.op, ast.USub):
                return AbstractVal(-inner.hi, -inner.lo, "NON_NULL", may_be_nan=inner.may_be_nan, taint=inner.taint)
            return inner
        if isinstance(expr, ast.BinOp):
            lhs = cls._eval_expr(expr.left, env, seq_lengths, alarms)
            rhs = cls._eval_expr(expr.right, env, seq_lengths, alarms)
            taint_f = AbstractVal.join_taint(lhs.taint, rhs.taint)
            if isinstance(expr.op, ast.Add):
                return lhs.add(rhs)
            if isinstance(expr.op, ast.Sub):
                return lhs.sub(rhs)
            if isinstance(expr.op, ast.Mult):
                return lhs.mul(rhs)
            if isinstance(expr.op, ast.Div):
                nan_flag = lhs.may_be_nan or rhs.may_be_nan
                if rhs.lo > rhs.hi:
                    return AbstractVal(0.0, -1.0, "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                if rhs.may_be_zero():
                    alarms.append({
                        "kind": "zero_division_risk",
                        "severity": "critical",
                        "line": getattr(expr, "lineno", 0),
                        "detail": f"divisor interval [{rhs.lo}, {rhs.hi}] contains 0 or NaN",
                    })
                if math.isfinite(rhs.lo) and math.isfinite(rhs.hi) and (rhs.hi < 0.0 or rhs.lo > 0.0):
                    quots = [lhs.lo / rhs.lo, lhs.lo / rhs.hi, lhs.hi / rhs.lo, lhs.hi / rhs.hi]
                    return AbstractVal(min(quots), max(quots), "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
            if isinstance(expr.op, ast.FloorDiv):
                nan_flag = lhs.may_be_nan or rhs.may_be_nan
                if rhs.lo > rhs.hi:
                    return AbstractVal(0.0, -1.0, "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                if rhs.may_be_zero():
                    alarms.append({
                        "kind": "zero_division_risk",
                        "severity": "critical",
                        "line": getattr(expr, "lineno", 0),
                        "detail": f"divisor interval [{rhs.lo}, {rhs.hi}] contains 0 or NaN",
                    })
                if math.isfinite(rhs.lo) and math.isfinite(rhs.hi) and (rhs.hi < 0.0 or rhs.lo > 0.0):
                    quots = [math.floor(lhs.lo / rhs.lo), math.floor(lhs.lo / rhs.hi), math.floor(lhs.hi / rhs.lo), math.floor(lhs.hi / rhs.hi)] if all(math.isfinite(x) for x in (lhs.lo, lhs.hi)) else [float("-inf"), float("inf")]
                    return AbstractVal(min(quots), max(quots), "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
            if isinstance(expr.op, ast.Mod):
                nan_flag = lhs.may_be_nan or rhs.may_be_nan
                if rhs.lo > rhs.hi:
                    return AbstractVal(0.0, -1.0, "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                if rhs.may_be_zero():
                    alarms.append({
                        "kind": "zero_division_risk",
                        "severity": "critical",
                        "line": getattr(expr, "lineno", 0),
                        "detail": f"modulo divisor [{rhs.lo}, {rhs.hi}] contains 0 or NaN",
                    })
                if math.isfinite(rhs.lo) and math.isfinite(rhs.hi):
                    max_m = max(abs(rhs.lo), abs(rhs.hi))
                    if rhs.lo > 0.0:
                        return AbstractVal(0.0, max_m, "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                    if rhs.hi < 0.0:
                        return AbstractVal(-max_m, 0.0, "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=nan_flag, taint=taint_f)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=lhs.may_be_nan or rhs.may_be_nan, taint=taint_f)
        if isinstance(expr, ast.Attribute):
            unp = cls._call_name(expr)
            if any(unp.startswith(sb) for sb in cls._TAINT_SOURCE_BASES):
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", False, "TAINTED")
            if isinstance(expr.value, ast.Name) and expr.value.id in ("math", "os", "sys", "json", "html", "shlex", "subprocess", "re", "request") and expr.value.id not in env:
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL")
            base = cls._eval_expr(expr.value, env, seq_lengths, alarms)
            if base.may_be_null():
                target = ast.unparse(expr.value)
                alarms.append({
                    "kind": "null_dereference_risk",
                    "severity": "critical",
                    "line": getattr(expr, "lineno", 0),
                    "detail": f"base '{target}' has nullability={base.nullability}",
                })
            return AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", "TOP", False, base.taint)
        if isinstance(expr, ast.Subscript):
            sub_unp = cls._call_name(expr)
            if any(sub_unp.startswith(sb) for sb in cls._TAINT_SOURCE_BASES):
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", False, "TAINTED")
            base_val = cls._eval_expr(expr.value, env, seq_lengths, alarms)
            if base_val.may_be_null():
                alarms.append({
                    "kind": "null_dereference_risk",
                    "severity": "critical",
                    "line": getattr(expr, "lineno", 0),
                    "detail": f"subscript target has nullability={base_val.nullability}",
                })
            idx_val = cls._eval_expr(expr.slice, env, seq_lengths, alarms)
            if not isinstance(expr.slice, ast.Slice) and isinstance(expr.value, ast.Name) and expr.value.id in seq_lengths:
                slen = seq_lengths[expr.value.id]
                # Conservative lower-bound length across branches catches conditional out-of-bounds
                safe_len = slen.lo
                if idx_val.hi >= safe_len or idx_val.lo < -safe_len:
                    alarms.append({
                        "kind": "out_of_bounds_risk",
                        "severity": "critical",
                        "line": getattr(expr, "lineno", 0),
                        "detail": f"index [{idx_val.lo}, {idx_val.hi}] may exceed min len {safe_len}",
                    })
            return AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", "TOP", False, base_val.taint)
        if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
            t_elts = "UNTAINTED"
            for elt in expr.elts:
                t_elts = AbstractVal.join_taint(t_elts, cls._eval_expr(elt, env, seq_lengths, alarms).taint)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=t_elts)
        if isinstance(expr, ast.Dict):
            t_dict = "UNTAINTED"
            for k in expr.keys:
                if k is not None:
                    t_dict = AbstractVal.join_taint(t_dict, cls._eval_expr(k, env, seq_lengths, alarms).taint)
            for v in expr.values:
                t_dict = AbstractVal.join_taint(t_dict, cls._eval_expr(v, env, seq_lengths, alarms).taint)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=t_dict)
        if isinstance(expr, ast.BoolOp):
            t_bool = "UNTAINTED"
            vals_b = [cls._eval_expr(v, env, seq_lengths, alarms) for v in expr.values]
            for bv in vals_b:
                t_bool = AbstractVal.join_taint(t_bool, bv.taint)
            joined = vals_b[0] if vals_b else AbstractVal.top()
            for bv in vals_b[1:]:
                joined = joined.join(bv)
            joined.taint = t_bool
            return joined
        if isinstance(expr, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            c_env = {k: v.copy() for k, v in env.items()}
            t_comp = "UNTAINTED"
            for gen in expr.generators:
                it_v = cls._eval_expr(gen.iter, c_env, seq_lengths, alarms)
                t_comp = AbstractVal.join_taint(t_comp, it_v.taint)
                if isinstance(gen.target, ast.Name):
                    c_env[gen.target.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=it_v.taint)
                elif isinstance(gen.target, (ast.Tuple, ast.List)):
                    for sub_t in gen.target.elts:
                        if isinstance(sub_t, ast.Name):
                            c_env[sub_t.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=it_v.taint)
                for if_c in gen.ifs:
                    t_comp = AbstractVal.join_taint(t_comp, cls._eval_expr(if_c, c_env, seq_lengths, alarms).taint)
            t_comp = AbstractVal.join_taint(t_comp, cls._eval_expr(expr.elt, c_env, seq_lengths, alarms).taint)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=t_comp)
        if isinstance(expr, ast.DictComp):
            c_env = {k: v.copy() for k, v in env.items()}
            t_dc = "UNTAINTED"
            for gen in expr.generators:
                it_v = cls._eval_expr(gen.iter, c_env, seq_lengths, alarms)
                t_dc = AbstractVal.join_taint(t_dc, it_v.taint)
                if isinstance(gen.target, ast.Name):
                    c_env[gen.target.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=it_v.taint)
                elif isinstance(gen.target, (ast.Tuple, ast.List)):
                    for sub_t in gen.target.elts:
                        if isinstance(sub_t, ast.Name):
                            c_env[sub_t.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=it_v.taint)
                for if_c in gen.ifs:
                    t_dc = AbstractVal.join_taint(t_dc, cls._eval_expr(if_c, c_env, seq_lengths, alarms).taint)
            t_dc = AbstractVal.join_taint(t_dc, cls._eval_expr(expr.key, c_env, seq_lengths, alarms).taint)
            t_dc = AbstractVal.join_taint(t_dc, cls._eval_expr(expr.value, c_env, seq_lengths, alarms).taint)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=t_dc)
        if isinstance(expr, ast.Call):
            full_name = cls._call_name(expr.func)
            short_name = full_name.split(".")[-1] if full_name else ""
            func_val: Optional[AbstractVal] = None
            if isinstance(expr.func, ast.Attribute):
                func_val = cls._eval_expr(expr.func, env, seq_lengths, alarms)
            arg_vals = [cls._eval_expr(a, env, seq_lengths, alarms) for a in expr.args]
            kw_vals = [cls._eval_expr(kw.value, env, seq_lengths, alarms) for kw in expr.keywords]
            all_arg_vals = arg_vals + kw_vals
            receiver_tainted = func_val is not None and func_val.taint == "TAINTED"
            any_tainted = receiver_tainted or any(v.taint == "TAINTED" for v in all_arg_vals)

            if full_name in cls._TAINT_SINK_CALLS or short_name in cls._TAINT_SINK_METHODS:
                if any_tainted:
                    alarms.append({
                        "kind": "taint_sink_risk",
                        "severity": "critical",
                        "line": getattr(expr, "lineno", 0),
                        "detail": f"TAINTED data reaches sink '{full_name}'",
                    })

            if full_name in cls._TAINT_SOURCE_CALLS:
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", False, "TAINTED")

            if full_name in cls._TAINT_SANITIZER_CALLS or short_name in ("sanitize", "escape", "parameterize", "quote", "clean"):
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", False, "UNTAINTED")

            if isinstance(expr.func, ast.Attribute):
                if isinstance(expr.func.value, ast.Name) and expr.func.value.id == "math" and arg_vals:
                    av = arg_vals[0]
                    if expr.func.attr == "sqrt" and (av.lo < 0.0 or av.may_be_nan):
                        alarms.append({
                            "kind": "negative_domain_risk",
                            "severity": "critical",
                            "line": getattr(expr, "lineno", 0),
                            "detail": f"math.sqrt domain violation on [{av.lo}, {av.hi}]",
                        })
                        return AbstractVal(0.0, float("inf"), "NON_NULL", may_be_nan=(av.lo < 0.0 or av.may_be_nan), taint=av.taint)
                    if expr.func.attr in ("log", "log10", "log2") and (av.lo <= 0.0 or av.may_be_nan):
                        alarms.append({
                            "kind": "negative_domain_risk",
                            "severity": "critical",
                            "line": getattr(expr, "lineno", 0),
                            "detail": f"math.{expr.func.attr} domain violation on [{av.lo}, {av.hi}]",
                        })
                        return AbstractVal(float("-inf"), float("inf"), "NON_NULL", may_be_nan=(av.lo <= 0.0 or av.may_be_nan), taint=av.taint)
                return AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", "TOP", any(a.may_be_nan for a in all_arg_vals), "TAINTED" if any_tainted else "UNTAINTED")
            if isinstance(expr.func, ast.Name) and expr.func.id == "float" and expr.args:
                if isinstance(expr.args[0], ast.Constant) and isinstance(expr.args[0].value, str):
                    low = expr.args[0].value.strip().lower().lstrip("+-")
                    if low in ("nan", "inf", "infinity"):
                        alarms.append({
                            "kind": "non_finite_float_risk",
                            "severity": "critical",
                            "line": getattr(expr, "lineno", 0),
                            "detail": f"non-finite float literal '{low}' constructed",
                        })
                        return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", True, "UNTAINTED")
                return AbstractVal(float("-inf"), float("inf"), "NON_NULL", "TOP", any(a.may_be_nan for a in arg_vals), "UNTAINTED")
            if isinstance(expr.func, ast.Name) and expr.func.id == "abs" and expr.args:
                av = arg_vals[0]
                lo_a = 0.0 if av.lo <= 0.0 <= av.hi else min(abs(av.lo), abs(av.hi))
                hi_a = max(abs(av.lo), abs(av.hi))
                return AbstractVal(lo_a, hi_a, "NON_NULL", may_be_nan=av.may_be_nan, taint=av.taint)
            if isinstance(expr.func, ast.Name) and expr.func.id == "len" and expr.args:
                arg = expr.args[0]
                if isinstance(arg, ast.Name) and arg.id in seq_lengths:
                    return seq_lengths[arg.id].copy()
                return AbstractVal(0.0, float("inf"), "NON_NULL")
            return AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", may_be_nan=any(a.may_be_nan for a in all_arg_vals), taint="TAINTED" if any_tainted else "UNTAINTED")
        if isinstance(expr, ast.Compare):
            cls._eval_expr(expr.left, env, seq_lengths, alarms)
            for comp in expr.comparators:
                cls._eval_expr(comp, env, seq_lengths, alarms)
            return AbstractVal(float("-inf"), float("inf"), "NON_NULL")
        if isinstance(expr, ast.Await):
            return cls._eval_expr(expr.value, env, seq_lengths, alarms)
        return AbstractVal.top()

    @classmethod
    def _eval_condition(
        cls,
        test: ast.AST,
        env: Dict[str, AbstractVal],
        seq_lengths: Dict[str, AbstractVal],
        alarms: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Optional[bool], Dict[str, AbstractVal], Dict[str, AbstractVal]]:
        """Evaluate guard statically if possible and return (truthiness_or_None, true_env, false_env)."""
        t_env = {k: v.copy() for k, v in env.items()}
        f_env = {k: v.copy() for k, v in env.items()}

        if isinstance(test, ast.Constant):
            return bool(test.value), t_env, f_env

        if alarms is not None:
            cls._eval_expr(test, env, seq_lengths, alarms)

        if isinstance(test, ast.Compare) and len(test.ops) == 1 and len(test.comparators) == 1:
            left = test.left
            op = test.ops[0]
            right = test.comparators[0]
            _flip_cmp = {
                ast.Lt: ast.Gt(),
                ast.LtE: ast.GtE(),
                ast.Gt: ast.Lt(),
                ast.GtE: ast.LtE(),
                ast.Eq: ast.Eq(),
                ast.NotEq: ast.NotEq(),
                ast.Is: ast.Is(),
                ast.IsNot: ast.IsNot(),
            }
            if not isinstance(left, ast.Name) and isinstance(right, ast.Name) and type(op) in _flip_cmp:
                left, right = right, left
                op = _flip_cmp[type(op)]
            if isinstance(left, ast.Name):
                var = left.id
                cur = env.get(var, AbstractVal.top()).copy()
                if isinstance(right, ast.Constant) and right.value is None:
                    if isinstance(op, ast.Is):
                        truth = True if cur.nullability == "NULL" else (False if cur.nullability == "NON_NULL" else None)
                        t_env[var] = AbstractVal(float("-inf"), float("inf"), "NULL", "TOP", cur.may_be_nan, cur.taint)
                        f_env[var] = AbstractVal(cur.lo, cur.hi, "NON_NULL", cur.sign, cur.may_be_nan, cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.IsNot):
                        truth = False if cur.nullability == "NULL" else (True if cur.nullability == "NON_NULL" else None)
                        t_env[var] = AbstractVal(cur.lo, cur.hi, "NON_NULL", cur.sign, cur.may_be_nan, cur.taint)
                        f_env[var] = AbstractVal(float("-inf"), float("inf"), "NULL", "TOP", cur.may_be_nan, cur.taint)
                        return truth, t_env, f_env

                r_val = cls._eval_expr(right, env, seq_lengths, [])
                if math.isfinite(r_val.lo) and r_val.lo == r_val.hi:
                    c = r_val.lo
                    if isinstance(op, ast.Gt):
                        truth = True if cur.lo > c else (False if cur.hi <= c else None)
                        t_env[var] = AbstractVal(max(cur.lo, math.nextafter(c, math.inf)), cur.hi, "NON_NULL", taint=cur.taint)
                        f_env[var] = AbstractVal(cur.lo, min(cur.hi, c), cur.nullability, may_be_nan=cur.may_be_nan, taint=cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.GtE):
                        truth = True if cur.lo >= c else (False if cur.hi < c else None)
                        t_env[var] = AbstractVal(max(cur.lo, c), cur.hi, "NON_NULL", taint=cur.taint)
                        f_env[var] = AbstractVal(cur.lo, min(cur.hi, math.nextafter(c, -math.inf)), cur.nullability, may_be_nan=cur.may_be_nan, taint=cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.Lt):
                        truth = True if cur.hi < c else (False if cur.lo >= c else None)
                        t_env[var] = AbstractVal(cur.lo, min(cur.hi, math.nextafter(c, -math.inf)), "NON_NULL", taint=cur.taint)
                        f_env[var] = AbstractVal(max(cur.lo, c), cur.hi, cur.nullability, may_be_nan=cur.may_be_nan, taint=cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.LtE):
                        truth = True if cur.hi <= c else (False if cur.lo > c else None)
                        t_env[var] = AbstractVal(cur.lo, min(cur.hi, c), "NON_NULL", taint=cur.taint)
                        f_env[var] = AbstractVal(max(cur.lo, math.nextafter(c, math.inf)), cur.hi, cur.nullability, may_be_nan=cur.may_be_nan, taint=cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.NotEq):
                        truth = False if (cur.lo == c and cur.hi == c) else (True if (cur.hi < c or cur.lo > c) else None)
                        if c == 0.0:
                            if cur.lo >= 0.0:
                                t_env[var] = AbstractVal(max(cur.lo, math.nextafter(0.0, math.inf)), cur.hi, "NON_NULL", may_be_nan=cur.may_be_nan, taint=cur.taint)
                            elif cur.hi <= 0.0:
                                t_env[var] = AbstractVal(cur.lo, min(cur.hi, math.nextafter(0.0, -math.inf)), "NON_NULL", may_be_nan=cur.may_be_nan, taint=cur.taint)
                            f_env[var] = AbstractVal(0.0, 0.0, "NON_NULL", "ZERO", taint=cur.taint)
                        return truth, t_env, f_env
                    if isinstance(op, ast.Eq):
                        truth = True if (cur.lo == c and cur.hi == c) else (False if (cur.hi < c or cur.lo > c) else None)
                        t_env[var] = AbstractVal(c, c, "NON_NULL", taint=cur.taint)
                        f_env[var] = AbstractVal(cur.lo, cur.hi, cur.nullability, may_be_nan=cur.may_be_nan, taint=cur.taint)
                        return truth, t_env, f_env
        return None, t_env, f_env

    @classmethod
    def _join_envs(cls, e1: Dict[str, AbstractVal], e2: Dict[str, AbstractVal]) -> Dict[str, AbstractVal]:
        keys = set(e1.keys()) | set(e2.keys())
        return {k: e1.get(k, AbstractVal.top()).join(e2.get(k, AbstractVal.top())) for k in keys}

    _MAX_WIDENING_ITERATIONS = 12
    _DEFAULT_WIDEN_THRESHOLDS = (0.0, 1.0, 2.0, 4.0, 8.0, 10.0, 16.0, 64.0, 100.0, 1000.0)

    @classmethod
    def _extract_loop_thresholds(cls, cond: Optional[ast.AST]) -> Tuple[float, ...]:
        vals: Set[float] = set(cls._DEFAULT_WIDEN_THRESHOLDS)
        if cond is not None:
            for node in ast.walk(cond):
                if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                    fv = float(node.value)
                    if math.isfinite(fv):
                        vals.update((fv, fv - 1.0, fv + 1.0))
        return tuple(sorted(vals))

    @classmethod
    def _widen_envs(
        cls,
        prev: Dict[str, AbstractVal],
        nxt: Dict[str, AbstractVal],
        thresholds: Sequence[float] = (),
    ) -> Dict[str, AbstractVal]:
        keys = set(prev.keys()) | set(nxt.keys())
        out: Dict[str, AbstractVal] = {}
        for k in keys:
            if k not in prev:
                out[k] = nxt[k].copy()
            elif k not in nxt:
                out[k] = prev[k].copy()
            else:
                out[k] = prev[k].widen(nxt[k], thresholds=thresholds)
        return out

    @staticmethod
    def _join_seq_lengths(s1: Dict[str, AbstractVal], s2: Dict[str, AbstractVal]) -> Dict[str, AbstractVal]:
        return {k: s1[k].join(s2[k]) for k in (set(s1.keys()) & set(s2.keys()))}

    @classmethod
    def _run_widening_loop(
        cls,
        body: Sequence[ast.stmt],
        cond: Optional[ast.AST],
        init_env: Dict[str, AbstractVal],
        init_seq: Dict[str, AbstractVal],
        alarms: List[Dict[str, Any]],
        dead_branches: List[Dict[str, Any]],
        line_no: int,
        widening_log: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Dict[str, AbstractVal], Dict[str, AbstractVal]]:
        """Shared bounded fixpoint widening helper for ast.While and ast.For (<=12 iterations)."""
        loop_env = {k: v.copy() for k, v in init_env.items()}
        loop_seq = {k: v.copy() for k, v in init_seq.items()}
        loop_thresholds = cls._extract_loop_thresholds(cond)
        steps_used = 0
        converged = False
        for _iter in range(cls._MAX_WIDENING_ITERATIONS):
            steps_used = _iter + 1
            if cond is not None:
                _tr, step_env, _f_e = cls._eval_condition(
                    cond,
                    loop_env,
                    loop_seq,
                    alarms=alarms if _iter == 0 else None,
                )
                if _tr is False:
                    if _iter == 0:
                        dead_branches.append({"line": line_no, "branch": "while_unreachable"})
                    converged = True
                    break
            else:
                step_env = {k: v.copy() for k, v in loop_env.items()}
            body_out, body_seq, _ = cls._exec_block(
                body, step_env, loop_seq, alarms, dead_branches, widening_log=widening_log
            )
            # Use thresholds through step 8, then drop to unbounded +/-inf for guaranteed <=12 step convergence
            active_thresh: Sequence[float] = loop_thresholds if _iter < 9 else ()
            widened = cls._widen_envs(loop_env, body_out, thresholds=active_thresh)
            loop_seq = cls._join_seq_lengths(loop_seq, body_seq)
            if all(
                k in loop_env
                and widened[k].lo == loop_env[k].lo
                and widened[k].hi == loop_env[k].hi
                and widened[k].may_be_nan == loop_env[k].may_be_nan
                and widened[k].nullability == loop_env[k].nullability
                and widened[k].taint == loop_env[k].taint
                for k in widened
            ):
                loop_env = widened
                converged = True
                break
            loop_env = widened
        if widening_log is not None:
            widening_log.append({
                "line": line_no,
                "iterations": steps_used,
                "converged": converged,
                "max_budget": cls._MAX_WIDENING_ITERATIONS,
            })
        return loop_env, loop_seq

    @classmethod
    def _exec_block(
        cls,
        stmts: Sequence[ast.stmt],
        env: Dict[str, AbstractVal],
        seq_lengths: Dict[str, AbstractVal],
        alarms: List[Dict[str, Any]],
        dead_branches: List[Dict[str, Any]],
        widening_log: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[Dict[str, AbstractVal], Dict[str, AbstractVal], bool]:
        """Abstractly execute statements; returns (exit_env, exit_seq_lengths, definitely_returns)."""
        cur = {k: v.copy() for k, v in env.items()}
        cur_seq = {k: v.copy() for k, v in seq_lengths.items()}
        for stmt in stmts:
            if isinstance(stmt, ast.Import):
                for alias in stmt.names:
                    bind = alias.asname or alias.name.split(".")[0]
                    cur[bind] = AbstractVal(float("-inf"), float("inf"), "NON_NULL")
            elif isinstance(stmt, ast.ImportFrom):
                for alias in stmt.names:
                    if alias.name != "*":
                        bind = alias.asname or alias.name
                        cur[bind] = AbstractVal(float("-inf"), float("inf"), "NON_NULL")
            elif isinstance(stmt, ast.Assign):
                rhs = cls._eval_expr(stmt.value, cur, cur_seq, alarms)
                rhs_elts: Optional[List[AbstractVal]] = None
                if isinstance(stmt.value, (ast.Tuple, ast.List)):
                    rhs_elts = [cls._eval_expr(e, cur, cur_seq, alarms) for e in stmt.value.elts]
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        cur[tgt.id] = rhs.copy()
                        if isinstance(stmt.value, (ast.List, ast.Tuple)):
                            n_len = float(len(stmt.value.elts))
                            cur_seq[tgt.id] = AbstractVal(n_len, n_len, "NON_NULL")
                        elif tgt.id in cur_seq:
                            cur_seq.pop(tgt.id, None)
                    elif isinstance(tgt, (ast.Tuple, ast.List)):
                        for idx_t, sub_t in enumerate(tgt.elts):
                            if isinstance(sub_t, ast.Name):
                                if rhs_elts is not None and idx_t < len(rhs_elts):
                                    cur[sub_t.id] = rhs_elts[idx_t].copy()
                                else:
                                    cur[sub_t.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=rhs.taint)
                                cur_seq.pop(sub_t.id, None)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                if stmt.value is not None:
                    cur[stmt.target.id] = cls._eval_expr(stmt.value, cur, cur_seq, alarms)
            elif isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
                lhs = cur.get(stmt.target.id, AbstractVal.top())
                rhs = cls._eval_expr(stmt.value, cur, cur_seq, alarms)
                if isinstance(stmt.op, ast.Add):
                    cur[stmt.target.id] = lhs.add(rhs)
                elif isinstance(stmt.op, ast.Sub):
                    cur[stmt.target.id] = lhs.sub(rhs)
                elif isinstance(stmt.op, ast.Mult):
                    cur[stmt.target.id] = lhs.mul(rhs)
                elif isinstance(stmt.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                    if rhs.lo <= rhs.hi and rhs.may_be_zero():
                        alarms.append({
                            "kind": "zero_division_risk",
                            "severity": "critical",
                            "line": getattr(stmt, "lineno", 0),
                            "detail": f"augassign divisor [{rhs.lo}, {rhs.hi}] contains 0 or NaN",
                        })
                    cur[stmt.target.id] = AbstractVal(
                        float("-inf"),
                        float("inf"),
                        "NON_NULL",
                        may_be_nan=lhs.may_be_nan or rhs.may_be_nan,
                        taint=AbstractVal.join_taint(lhs.taint, rhs.taint),
                    )
            elif isinstance(stmt, ast.Assert):
                cls._eval_expr(stmt.test, cur, cur_seq, alarms)
                if stmt.msg is not None:
                    cls._eval_expr(stmt.msg, cur, cur_seq, alarms)
            elif isinstance(stmt, ast.Return):
                if stmt.value is not None:
                    cls._eval_expr(stmt.value, cur, cur_seq, alarms)
                return cur, cur_seq, True
            elif isinstance(stmt, ast.Raise):
                if stmt.exc is not None:
                    cls._eval_expr(stmt.exc, cur, cur_seq, alarms)
                if stmt.cause is not None:
                    cls._eval_expr(stmt.cause, cur, cur_seq, alarms)
                return cur, cur_seq, True
            elif isinstance(stmt, ast.Expr):
                cls._eval_expr(stmt.value, cur, cur_seq, alarms)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    cls._eval_expr(item.context_expr, cur, cur_seq, alarms)
                cur, cur_seq, ret_w = cls._exec_block(stmt.body, cur, cur_seq, alarms, dead_branches, widening_log=widening_log)
                if ret_w:
                    return cur, cur_seq, True
            elif isinstance(stmt, ast.Try):
                b_out, b_seq, ret_b = cls._exec_block(stmt.body, cur, cur_seq, alarms, dead_branches, widening_log=widening_log)
                out_env = b_out
                out_seq = b_seq
                all_ret = ret_b
                for h in stmt.handlers:
                    h_out, h_seq, ret_h = cls._exec_block(h.body, cur, cur_seq, alarms, dead_branches, widening_log=widening_log)
                    out_env = cls._join_envs(out_env, h_out)
                    out_seq = cls._join_seq_lengths(out_seq, h_seq)
                    all_ret = all_ret and ret_h
                if stmt.orelse:
                    o_out, o_seq, ret_o = cls._exec_block(stmt.orelse, b_out, b_seq, alarms, dead_branches, widening_log=widening_log)
                    out_env = cls._join_envs(out_env, o_out)
                    out_seq = cls._join_seq_lengths(out_seq, o_seq)
                if stmt.finalbody:
                    out_env, out_seq, ret_f = cls._exec_block(stmt.finalbody, out_env, out_seq, alarms, dead_branches, widening_log=widening_log)
                    all_ret = all_ret or ret_f
                cur, cur_seq = out_env, out_seq
                if all_ret:
                    return cur, cur_seq, True
            elif isinstance(stmt, ast.If):
                truth, t_env, f_env = cls._eval_condition(stmt.test, cur, cur_seq, alarms=alarms)
                if truth is True:
                    if stmt.orelse:
                        dead_branches.append({"line": getattr(stmt.orelse[0], "lineno", stmt.lineno), "branch": "else_unreachable"})
                    cur, cur_seq, ret_t = cls._exec_block(stmt.body, t_env, cur_seq, alarms, dead_branches, widening_log=widening_log)
                    if ret_t:
                        return cur, cur_seq, True
                elif truth is False:
                    dead_branches.append({"line": getattr(stmt, "lineno", 0), "branch": "if_unreachable"})
                    if stmt.orelse:
                        cur, cur_seq, ret_f = cls._exec_block(stmt.orelse, f_env, cur_seq, alarms, dead_branches, widening_log=widening_log)
                        if ret_f:
                            return cur, cur_seq, True
                else:
                    t_out, t_seq, ret_t = cls._exec_block(stmt.body, t_env, cur_seq, alarms, dead_branches, widening_log=widening_log)
                    if stmt.orelse:
                        f_out, f_seq, ret_f = cls._exec_block(stmt.orelse, f_env, cur_seq, alarms, dead_branches, widening_log=widening_log)
                    else:
                        f_out, f_seq, ret_f = f_env, {k: v.copy() for k, v in cur_seq.items()}, False
                    if ret_t and not ret_f:
                        cur, cur_seq = f_out, f_seq
                    elif ret_f and not ret_t:
                        cur, cur_seq = t_out, t_seq
                    elif ret_t and ret_f:
                        return cls._join_envs(t_out, f_out), cls._join_seq_lengths(t_seq, f_seq), True
                    else:
                        cur = cls._join_envs(t_out, f_out)
                        cur_seq = cls._join_seq_lengths(t_seq, f_seq)
            elif isinstance(stmt, ast.While):
                loop_env, loop_seq = cls._run_widening_loop(
                    stmt.body,
                    stmt.test,
                    cur,
                    cur_seq,
                    alarms,
                    dead_branches,
                    int(getattr(stmt, "lineno", 0)),
                    widening_log=widening_log,
                )
                _tr, _t_e, exit_env = cls._eval_condition(stmt.test, loop_env, loop_seq)
                if _tr is not False:
                    cur = cls._join_envs(cur, exit_env)
                    cur_seq = cls._join_seq_lengths(cur_seq, loop_seq)
            elif isinstance(stmt, ast.For):
                lo, hi = float("-inf"), float("inf")
                iter_taint = "UNTAINTED"
                if isinstance(stmt.iter, ast.Call) and isinstance(stmt.iter.func, ast.Name) and stmt.iter.func.id == "range":
                    args = stmt.iter.args
                    if len(args) == 1:
                        hi_v = cls._eval_expr(args[0], cur, cur_seq, alarms)
                        lo, hi = 0.0, hi_v.hi - 1.0 if math.isfinite(hi_v.hi) else float("inf")
                    elif len(args) >= 2:
                        lo_v = cls._eval_expr(args[0], cur, cur_seq, alarms)
                        hi_v = cls._eval_expr(args[1], cur, cur_seq, alarms)
                        lo = lo_v.lo
                        hi = hi_v.hi - 1.0 if math.isfinite(hi_v.hi) else float("inf")
                else:
                    iter_val = cls._eval_expr(stmt.iter, cur, cur_seq, alarms)
                    iter_taint = iter_val.taint
                loop_init = {k: v.copy() for k, v in cur.items()}
                if isinstance(stmt.target, ast.Name):
                    loop_init[stmt.target.id] = AbstractVal(lo, hi, "NON_NULL", taint=iter_taint)
                elif isinstance(stmt.target, (ast.Tuple, ast.List)):
                    for sub_t in stmt.target.elts:
                        if isinstance(sub_t, ast.Name):
                            loop_init[sub_t.id] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=iter_taint)
                if lo > hi:
                    dead_branches.append({"line": getattr(stmt, "lineno", 0), "branch": "for_range_empty"})
                else:
                    body_out, body_seq = cls._run_widening_loop(
                        stmt.body,
                        None,
                        loop_init,
                        cur_seq,
                        alarms,
                        dead_branches,
                        int(getattr(stmt, "lineno", 0)),
                        widening_log=widening_log,
                    )
                    cur = cls._join_envs(cur, body_out)
                    cur_seq = cls._join_seq_lengths(cur_seq, body_seq)
        return cur, cur_seq, False

    @classmethod
    def analyze(cls, source_code: str, *, initial_env: Optional[Dict[str, Tuple[float, float, str]]] = None) -> Dict[str, Any]:
        """Run reduced-product abstract interpretation over all functions and module statements."""
        t0 = time.perf_counter()
        try:
            tree = ast.parse(source_code)
        except SyntaxError as exc:
            return {
                "valid_syntax": False,
                "error": f"syntax_error:{exc.msg}",
                "alarms": [{"kind": "syntax_error", "severity": "critical", "line": exc.lineno or 0}],
                "dead_branches": [],
                "is_authorization_grant": False,
            }

        alarms: List[Dict[str, Any]] = []
        dead_branches: List[Dict[str, Any]] = []
        widening_log: List[Dict[str, Any]] = []
        fn_states: Dict[str, Dict[str, Any]] = {}

        explicit_init: Dict[str, AbstractVal] = {}
        if initial_env:
            for k, spec in initial_env.items():
                if len(spec) >= 4:
                    lo, hi, null_b, t_flag = spec[0], spec[1], spec[2], spec[3]
                    explicit_init[k] = AbstractVal(float(lo), float(hi), str(null_b), taint=str(t_flag))
                else:
                    lo, hi, null_b = spec[0], spec[1], spec[2]
                    explicit_init[k] = AbstractVal(float(lo), float(hi), str(null_b))

        base_env = {k: v.copy() for k, v in explicit_init.items()}
        cls._exec_block(tree.body, base_env, {}, alarms, dead_branches, widening_log=widening_log)

        import_env: Dict[str, AbstractVal] = {}
        for mod_node in tree.body:
            if isinstance(mod_node, ast.Import):
                for alias in mod_node.names:
                    import_env[alias.asname or alias.name.split(".")[0]] = AbstractVal(float("-inf"), float("inf"), "NON_NULL")
            elif isinstance(mod_node, ast.ImportFrom):
                for alias in mod_node.names:
                    if alias.name != "*":
                        import_env[alias.asname or alias.name] = AbstractVal(float("-inf"), float("inf"), "NON_NULL")

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                f_env: Dict[str, AbstractVal] = {k: v.copy() for k, v in import_env.items()}
                pos_and_reg = list(node.args.posonlyargs) + list(node.args.args)
                all_params = pos_and_reg + list(node.args.kwonlyargs)
                for arg in all_params:
                    if arg.arg in explicit_init:
                        f_env[arg.arg] = explicit_init[arg.arg].copy()
                    else:
                        ann = ast.unparse(arg.annotation) if arg.annotation is not None else ""
                        t_init = "TAINTED" if cls._is_tainted_param(arg.arg) else "UNTAINTED"
                        if "Optional" in ann or "None" in ann:
                            f_env[arg.arg] = AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", taint=t_init)
                        else:
                            f_env[arg.arg] = AbstractVal(float("-inf"), float("inf"), "NON_NULL", taint=t_init)
                n_def = len(node.args.defaults)
                if n_def > 0:
                    for arg, d_val in zip(pos_and_reg[-n_def:], node.args.defaults):
                        if isinstance(d_val, ast.Constant) and d_val.value is None:
                            prev_t = f_env[arg.arg].taint if arg.arg in f_env else "UNTAINTED"
                            f_env[arg.arg] = AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", taint=prev_t)
                for arg, d_val in zip(node.args.kwonlyargs, node.args.kw_defaults):
                    if d_val is not None and isinstance(d_val, ast.Constant) and d_val.value is None:
                        prev_t = f_env[arg.arg].taint if arg.arg in f_env else "UNTAINTED"
                        f_env[arg.arg] = AbstractVal(float("-inf"), float("inf"), "MAYBE_NULL", taint=prev_t)
                exit_env, _seq, _ = cls._exec_block(node.body, f_env, {}, alarms, dead_branches, widening_log=widening_log)
                fn_states[node.name] = {k: v.to_dict() for k, v in exit_env.items()}

        # Deduplicate identical alarms on same line/kind
        seen_a: Set[Tuple[str, int, str]] = set()
        uniq_alarms: List[Dict[str, Any]] = []
        for a in alarms:
            key = (a["kind"], int(a.get("line", 0)), str(a.get("detail", "")))
            if key not in seen_a:
                seen_a.add(key)
                uniq_alarms.append(a)

        max_widen_iters = max((int(w["iterations"]) for w in widening_log), default=0)
        all_converged = all(bool(w["converged"]) for w in widening_log)
        return {
            "valid_syntax": True,
            "alarms": uniq_alarms,
            "critical_alarm_count": sum(1 for a in uniq_alarms if a.get("severity") == "critical"),
            "dead_branches": dead_branches,
            "dead_branch_count": len(dead_branches),
            "function_abstract_states": fn_states,
            "loop_widening_telemetry": {
                "loop_executions": len(widening_log),
                "max_iterations": max_widen_iters,
                "max_budget": cls._MAX_WIDENING_ITERATIONS,
                "all_converged": all_converged,
            },
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class SymbolicContractVerifier:
    """Combines DPLL SAT/UNSAT checking (V31 SystematicConstraintSolver) with ASTAbstractInterpreter."""

    @staticmethod
    def _to_nnf(node: ast.AST) -> Optional[ast.AST]:
        """Push negations inward via De Morgan for pure Boolean variable formulas."""
        if isinstance(node, ast.Name):
            return node
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            sub = node.operand
            if isinstance(sub, ast.Name):
                return node
            if isinstance(sub, ast.UnaryOp) and isinstance(sub.op, ast.Not):
                return SymbolicContractVerifier._to_nnf(sub.operand)
            if isinstance(sub, ast.BoolOp) and isinstance(sub.op, (ast.And, ast.Or)):
                dual = ast.Or() if isinstance(sub.op, ast.And) else ast.And()
                pushed = [SymbolicContractVerifier._to_nnf(ast.UnaryOp(op=ast.Not(), operand=v)) for v in sub.values]
                if any(p is None for p in pushed):
                    return None
                return ast.BoolOp(op=dual, values=[p for p in pushed if p is not None])
            return None
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            children = [SymbolicContractVerifier._to_nnf(v) for v in node.values]
            if any(c is None for c in children):
                return None
            return ast.BoolOp(op=node.op, values=[c for c in children if c is not None])
        return None

    @staticmethod
    def _nnf_to_cnf(node: ast.AST, *, max_clauses: int = 64) -> Optional[List[List[str]]]:
        if isinstance(node, ast.Name):
            return [[node.id]]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Name):
            return [[f"-{node.operand.id}"]]
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                out: List[List[str]] = []
                for v in node.values:
                    sub = SymbolicContractVerifier._nnf_to_cnf(v, max_clauses=max_clauses)
                    if sub is None or len(out) + len(sub) > max_clauses:
                        return None
                    out.extend(sub)
                return out
            if isinstance(node.op, ast.Or) and node.values:
                acc = SymbolicContractVerifier._nnf_to_cnf(node.values[0], max_clauses=max_clauses)
                if acc is None:
                    return None
                for v in node.values[1:]:
                    nxt = SymbolicContractVerifier._nnf_to_cnf(v, max_clauses=max_clauses)
                    if nxt is None or len(acc) * len(nxt) > max_clauses:
                        return None
                    acc = [list(dict.fromkeys(c1 + c2)) for c1 in acc for c2 in nxt]
                return acc
        return None

    @staticmethod
    def _compile_bool_lits(test: ast.AST, *, use_egraph: bool = True) -> Optional[List[List[str]]]:
        """Simplify AST via VersionedEGraphEngine + De Morgan NNF and lower to bounded CNF clauses."""
        target = test
        if use_egraph and isinstance(test, (ast.BoolOp, ast.UnaryOp)):
            eg = VersionedEGraphEngine()
            eid = eg.add_expr(test)
            eg.saturate(max_iters=6)
            target = eg.extract_min_ast(eid)
        nnf = SymbolicContractVerifier._to_nnf(target)
        if nnf is None:
            return None
        return SymbolicContractVerifier._nnf_to_cnf(nnf)

    @staticmethod
    def _eval_unauth_expr(
        expr: ast.AST,
        auth_var: str,
        auth_val: Optional[bool] = False,
        local_env: Optional[Dict[str, Optional[bool]]] = None,
    ) -> Optional[bool]:
        if isinstance(expr, ast.Constant):
            return bool(expr.value)
        if isinstance(expr, ast.Name):
            if expr.id == auth_var:
                return auth_val
            if local_env and expr.id in local_env:
                return local_env[expr.id]
            return None
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
            sub = SymbolicContractVerifier._eval_unauth_expr(expr.operand, auth_var, auth_val, local_env)
            return (not sub) if sub is not None else None
        if isinstance(expr, ast.BoolOp):
            vals = [SymbolicContractVerifier._eval_unauth_expr(v, auth_var, auth_val, local_env) for v in expr.values]
            if isinstance(expr.op, ast.And):
                if any(v is False for v in vals):
                    return False
                return True if all(v is True for v in vals) else None
            if isinstance(expr.op, ast.Or):
                if any(v is True for v in vals):
                    return True
                return False if all(v is False for v in vals) else None
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
            l, op, r = expr.left, expr.ops[0], expr.comparators[0]
            l_val = SymbolicContractVerifier._eval_unauth_expr(l, auth_var, auth_val, local_env) if isinstance(l, ast.Name) else None
            if l_val is None and isinstance(r, ast.Name):
                r_val = SymbolicContractVerifier._eval_unauth_expr(r, auth_var, auth_val, local_env)
                if r_val is not None:
                    l, r, l_val = r, l, r_val
            if l_val is not None and isinstance(r, ast.Constant):
                if isinstance(op, ast.Eq):
                    return bool(l_val == r.value)
                if isinstance(op, ast.NotEq):
                    return bool(l_val != r.value)
                if isinstance(op, ast.Is):
                    return bool(l_val is r.value)
                if isinstance(op, ast.IsNot):
                    return bool(l_val is not r.value)
        return None

    @classmethod
    def _expr_allows_under_unauth(
        cls,
        expr: ast.AST,
        auth_var: str,
        auth_val: Optional[bool],
        local_env: Optional[Dict[str, Optional[bool]]] = None,
    ) -> bool:
        if isinstance(expr, ast.Constant):
            return expr.value is True or expr.value == "ALLOW"
        if isinstance(expr, ast.IfExp):
            tv = cls._eval_unauth_expr(expr.test, auth_var, auth_val, local_env)
            if tv is True:
                return cls._expr_allows_under_unauth(expr.body, auth_var, auth_val, local_env)
            if tv is False:
                return cls._expr_allows_under_unauth(expr.orelse, auth_var, auth_val, local_env)
            return cls._expr_allows_under_unauth(expr.body, auth_var, auth_val, local_env) or cls._expr_allows_under_unauth(expr.orelse, auth_var, auth_val, local_env)
        tv_expr = cls._eval_unauth_expr(expr, auth_var, auth_val, local_env)
        return tv_expr is True

    @classmethod
    def _allows_under_unauth_flow(
        cls,
        stmts: Sequence[ast.stmt],
        auth_var: str,
        auth_val: Optional[bool] = False,
        local_env: Optional[Dict[str, Optional[bool]]] = None,
    ) -> Tuple[bool, bool, Optional[bool]]:
        """Return (can_allow_when_unauth, definitely_returns, outgoing_auth_val) along reachable paths."""
        cur_val = auth_val
        cur_locals = dict(local_env) if local_env else {}
        for stmt in stmts:
            if isinstance(stmt, ast.Assign):
                ev = cls._eval_unauth_expr(stmt.value, auth_var, cur_val, cur_locals)
                for t in stmt.targets:
                    if isinstance(t, ast.Name):
                        if t.id == auth_var:
                            cur_val = ev
                        else:
                            cur_locals[t.id] = ev
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                if stmt.value is not None:
                    ev = cls._eval_unauth_expr(stmt.value, auth_var, cur_val, cur_locals)
                    if stmt.target.id == auth_var:
                        cur_val = ev
                    else:
                        cur_locals[stmt.target.id] = ev
            elif isinstance(stmt, ast.Return):
                if stmt.value is not None and cls._expr_allows_under_unauth(stmt.value, auth_var, cur_val, cur_locals):
                    return True, True, cur_val
                return False, True, cur_val
            elif isinstance(stmt, ast.Raise):
                return False, True, cur_val
            elif isinstance(stmt, ast.If):
                tv = cls._eval_unauth_expr(stmt.test, auth_var, cur_val, cur_locals)
                if tv is True:
                    allow_b, ret_b, out_b = cls._allows_under_unauth_flow(stmt.body, auth_var, cur_val, cur_locals)
                    cur_val = out_b
                    if allow_b:
                        return True, True, cur_val
                    if ret_b:
                        return False, True, cur_val
                elif tv is False:
                    if stmt.orelse:
                        allow_e, ret_e, out_e = cls._allows_under_unauth_flow(stmt.orelse, auth_var, cur_val, cur_locals)
                        cur_val = out_e
                        if allow_e:
                            return True, True, cur_val
                        if ret_e:
                            return False, True, cur_val
                else:
                    allow_b, ret_b, out_b = cls._allows_under_unauth_flow(stmt.body, auth_var, cur_val, cur_locals)
                    if allow_b:
                        return True, True, cur_val
                    allow_e, ret_e, out_e = (
                        cls._allows_under_unauth_flow(stmt.orelse, auth_var, cur_val, cur_locals) if stmt.orelse else (False, False, cur_val)
                    )
                    if allow_e:
                        return True, True, cur_val
                    if ret_b and ret_e:
                        return False, True, cur_val
                    if not ret_b and (out_b is True or out_b is None):
                        cur_val = out_b
                    elif not ret_e and (out_e is True or out_e is None):
                        cur_val = out_e
            elif isinstance(stmt, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                allow_w, ret_w, out_w = cls._allows_under_unauth_flow(stmt.body, auth_var, cur_val, cur_locals)
                if allow_w:
                    return True, True, out_w
                if isinstance(stmt, (ast.With, ast.AsyncWith)):
                    cur_val = out_w
                    if ret_w:
                        return False, True, cur_val
                elif out_w is True or out_w is None:
                    cur_val = out_w
            elif isinstance(stmt, ast.Try):
                for sub_body in [stmt.body, *(h.body for h in stmt.handlers), stmt.orelse, stmt.finalbody]:
                    if sub_body:
                        allow_s, _ret_s, out_s = cls._allows_under_unauth_flow(sub_body, auth_var, cur_val, cur_locals)
                        if allow_s:
                            return True, True, out_s
                        if out_s is True or out_s is None:
                            cur_val = out_s
        return False, False, cur_val

    @classmethod
    def _allows_under_unauth(
        cls, stmts: Sequence[ast.stmt], auth_var: str, auth_val: Optional[bool] = False
    ) -> Tuple[bool, bool]:
        """Return (can_allow_when_unauth, definitely_returns) along statically reachable paths."""
        allow, ret, _out_val = cls._allows_under_unauth_flow(stmts, auth_var, auth_val)
        return allow, ret

    @classmethod
    def _audit_ast_guards_and_privilege(cls, tree: ast.Module) -> Dict[str, Any]:
        """Compile AST boolean guards & auth-fallthrough checks into DPLL SAT/UNSAT obligations."""
        contradictions: List[int] = []
        privilege_counterexamples: List[Dict[str, Any]] = []
        grant_violations: List[int] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                cnf = cls._compile_bool_lits(node.test)
                if cnf:
                    sat_res = SystematicConstraintSolver.solve_cnf(cnf)
                    if sat_res.get("status") != "SAT":
                        contradictions.append(int(getattr(node, "lineno", 0)))
                elif isinstance(node.test, (ast.BoolOp, ast.UnaryOp)):
                    eg = VersionedEGraphEngine()
                    eid = eg.add_expr(node.test)
                    eg.saturate(max_iters=6)
                    simp = eg.extract_min_ast(eid, fallback=node.test)
                    if isinstance(simp, ast.Constant) and not bool(simp.value):
                        contradictions.append(int(getattr(node, "lineno", 0)))
            elif isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "is_authorization_grant":
                        if isinstance(v, ast.Constant) and bool(v.value):
                            grant_violations.append(int(getattr(node, "lineno", 0)))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
                for kw in node.keywords:
                    if kw.arg == "is_authorization_grant" and isinstance(kw.value, ast.Constant) and bool(kw.value.value):
                        grant_violations.append(int(getattr(node, "lineno", 0)))
            elif isinstance(node, ast.Assign):
                is_truthy = (
                    (isinstance(node.value, ast.Constant) and bool(node.value.value))
                    or (isinstance(node.value, ast.UnaryOp) and isinstance(node.value.op, ast.Not) and isinstance(node.value.operand, ast.Constant) and not bool(node.value.operand.value))
                )
                if is_truthy:
                    for tgt in node.targets:
                        if (
                            (isinstance(tgt, ast.Subscript) and isinstance(tgt.slice, ast.Constant) and tgt.slice.value == "is_authorization_grant")
                            or (isinstance(tgt, ast.Name) and tgt.id == "is_authorization_grant")
                            or (isinstance(tgt, ast.Attribute) and tgt.attr == "is_authorization_grant")
                        ):
                            grant_violations.append(int(getattr(node, "lineno", 0)))
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                is_truthy = isinstance(node.value, ast.Constant) and bool(node.value.value)
                tgt = node.target
                if is_truthy and (
                    (isinstance(tgt, ast.Name) and tgt.id == "is_authorization_grant")
                    or (isinstance(tgt, ast.Attribute) and tgt.attr == "is_authorization_grant")
                    or (isinstance(tgt, ast.Subscript) and isinstance(tgt.slice, ast.Constant) and tgt.slice.value == "is_authorization_grant")
                ):
                    grant_violations.append(int(getattr(node, "lineno", 0)))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = {a.arg for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)}
                auth_vars = params & {"authorized", "is_authorized"}
                if auth_vars:
                    for auth_var in sorted(auth_vars):
                        can_allow, _ = cls._allows_under_unauth(node.body, auth_var)
                        if can_allow:
                            priv_cnf = [[f"-{auth_var}"], ["outcome_allow"]]
                            cx = SystematicConstraintSolver.solve_cnf(priv_cnf)
                            if cx.get("status") == "SAT":
                                privilege_counterexamples.append({
                                    "function": node.name,
                                    "auth_var": auth_var,
                                    "counterexample_model": cx.get("model", {}),
                                })
                                break

        return {
            "contradictory_guard_lines": contradictions,
            "privilege_escalation_counterexamples": privilege_counterexamples,
            "authorization_grant_violations": grant_violations,
        }

    @classmethod
    def verify_source(
        cls,
        source_code: str,
        *,
        contract_cnf: Optional[Sequence[Sequence[Any]]] = None,
        initial_env: Optional[Dict[str, Tuple[float, float, str]]] = None,
        strict_abstract_alarms: bool = True,
        loop_invariant_spec: Optional[Dict[str, Any]] = None,
        fsm_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        abs_res = ASTAbstractInterpreter.analyze(source_code, initial_env=initial_env)
        if not abs_res["valid_syntax"]:
            err_msg = abs_res.get("error", "syntax_error")
            return {
                "verified": False,
                "reason": err_msg,
                "block_reasons": [err_msg],
                "abstract_analysis": abs_res,
                "cnf_result": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        cnf_res: Optional[Dict[str, Any]] = None
        cnf_unsat = False
        if contract_cnf:
            cnf_res = SystematicConstraintSolver.solve_cnf(contract_cnf)
            if cnf_res.get("status") != "SAT":
                cnf_unsat = True

        # Check explicit constant-false assertions + DPLL guard/privilege audit
        tree = ast.parse(source_code)
        ast_audit = cls._audit_ast_guards_and_privilege(tree)
        false_asserts: List[int] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Assert):
                if isinstance(node.test, ast.Constant) and not bool(node.test.value):
                    false_asserts.append(node.lineno)

        blockers: List[str] = []
        if cnf_unsat:
            blockers.append("cnf_contract_unsat")
        if ast_audit["contradictory_guard_lines"]:
            blockers.append(f"contradictory_guard_unsat:{ast_audit['contradictory_guard_lines']}")
        if ast_audit["privilege_escalation_counterexamples"]:
            blockers.append("privilege_escalation_missing_fail_closed_guard")
        if ast_audit["authorization_grant_violations"]:
            blockers.append("authorization_grant_invariant_violated")
        if false_asserts:
            blockers.append(f"constant_false_assert_lines:{false_asserts}")
        if strict_abstract_alarms and abs_res["critical_alarm_count"] > 0:
            blockers.append(f"abstract_critical_alarms:{abs_res['critical_alarm_count']}")

        inv_res: Optional[Dict[str, Any]] = None
        if loop_invariant_spec is not None:
            inv_res = cls.verify_inductive_loop_invariant(**loop_invariant_spec)
            if not inv_res["verified"]:
                blockers.append(f"inductive_invariant_failed:{inv_res.get('failure_reason', 'violated')}")

        fsm_res: Optional[Dict[str, Any]] = None
        if fsm_spec is not None:
            fsm_res = cls.verify_fsm_transitions(**fsm_spec)
            if not fsm_res["verified"]:
                blockers.append(f"fsm_illegal_transition:{len(fsm_res['illegal_transitions'])}")

        return {
            "verified": len(blockers) == 0,
            "block_reasons": blockers,
            "abstract_analysis": abs_res,
            "ast_symbolic_audit": ast_audit,
            "cnf_result": cnf_res,
            "inductive_invariant_result": inv_res,
            "fsm_verification_result": fsm_res,
            "dead_branches": abs_res["dead_branches"],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @staticmethod
    def _negate_lit(lit: Any) -> str:
        s = str(lit).strip()
        return s[1:] if s.startswith("-") else f"-{s}"

    @staticmethod
    def _prime_lit(lit: Any, suffix: str) -> str:
        s = str(lit).strip()
        if s.startswith("-"):
            return f"-{s[1:]}{suffix}"
        return f"{s}{suffix}"

    @classmethod
    def verify_inductive_loop_invariant(
        cls,
        *,
        precondition_cnf: Sequence[Sequence[Any]],
        loop_guard_cnf: Sequence[Sequence[Any]],
        transition_cnf: Sequence[Sequence[Any]],
        invariant_cnf: Sequence[Sequence[Any]],
        primed_suffix: str = "_next",
    ) -> Dict[str, Any]:
        """Prove (P => phi) and (phi & G & T => phi') via exact clause-by-clause DPLL UNSAT."""
        pre_l = [[str(x) for x in cl] for cl in precondition_cnf]
        guard_l = [[str(x) for x in cl] for cl in loop_guard_cnf]
        trans_l = [[str(x) for x in cl] for cl in transition_cnf]
        inv_l = [[str(x) for x in cl] for cl in invariant_cnf]
        if not inv_l:
            return {
                "verified": False,
                "failure_reason": "empty_invariant",
                "base_case_proven": False,
                "inductive_step_proven": False,
                "counterexample_model": None,
                "is_authorization_grant": False,
            }

        # 1. Base case: P & ~phi must be UNSAT for every clause C_j in phi
        base_cx: Optional[Dict[str, bool]] = None
        for clause in inv_l:
            neg_units = [[cls._negate_lit(lit)] for lit in clause]
            sat = SystematicConstraintSolver.solve_cnf(pre_l + neg_units)
            if sat.get("status") != "UNSAT":
                base_cx = dict(sat.get("model", {})) if isinstance(sat.get("model"), dict) else {"status": str(sat.get("status"))}
                break
        base_ok = base_cx is None

        # 2. Inductive step: (phi & G & T) & ~phi' must be UNSAT for every primed clause C'_j
        ind_cx: Optional[Dict[str, Any]] = None
        for clause in inv_l:
            neg_primed = [[cls._negate_lit(cls._prime_lit(lit, primed_suffix))] for lit in clause]
            sat = SystematicConstraintSolver.solve_cnf(inv_l + guard_l + trans_l + neg_primed)
            if sat.get("status") != "UNSAT":
                ind_cx = dict(sat.get("model", {})) if isinstance(sat.get("model"), dict) else {"status": str(sat.get("status"))}
                break
        ind_ok = ind_cx is None

        reason = None
        if not base_ok:
            reason = "base_case_violated"
        elif not ind_ok:
            reason = "inductive_step_violated"

        return {
            "verified": bool(base_ok and ind_ok),
            "failure_reason": reason,
            "base_case_proven": base_ok,
            "inductive_step_proven": ind_ok,
            "base_counterexample": base_cx,
            "inductive_counterexample": ind_cx,
            "is_authorization_grant": False,
        }

    @classmethod
    def verify_fsm_transitions(
        cls,
        *,
        states: Sequence[str],
        initial_states: Sequence[str],
        allowed_transitions: Sequence[Tuple[str, str]],
        observed_transitions: Sequence[Tuple[str, str]],
        forbidden_states: Sequence[str] = (),
        transition_guards_cnf: Optional[Dict[Tuple[str, str], Sequence[Sequence[Any]]]] = None,
    ) -> Dict[str, Any]:
        """Verify FSM state transitions via one-hot + transition-relation DPLL encoding."""
        state_list = [str(s) for s in states]
        state_set = set(state_list)
        init_set = set(str(s) for s in initial_states)
        forb_set = set(str(s) for s in forbidden_states)

        if not state_list or not init_set or not init_set.issubset(state_set) or (init_set & forb_set):
            return {
                "verified": False,
                "reason": "invalid_fsm_states",
                "illegal_transitions": [{"from": s, "to": s, "reason": "forbidden_or_empty_initial_state"} for s in sorted(init_set & forb_set)],
                "is_authorization_grant": False,
            }

        # Encode exact one-hot current state & next state + allowed outgoing transitions in CNF
        adj: Dict[str, List[str]] = {s: [] for s in state_list}
        for u, v in allowed_transitions:
            su, sv = str(u), str(v)
            if su in state_set and sv in state_set and su not in forb_set and sv not in forb_set:
                adj[su].append(sv)

        fsm_cnf: List[List[str]] = []
        fsm_cnf.append([f"s_{s}" for s in state_list])
        fsm_cnf.append([f"n_{s}" for s in state_list])
        for i in range(len(state_list)):
            for j in range(i + 1, len(state_list)):
                fsm_cnf.append([f"-s_{state_list[i]}", f"-s_{state_list[j]}"])
                fsm_cnf.append([f"-n_{state_list[i]}", f"-n_{state_list[j]}"])
        for s in state_list:
            if adj[s]:
                fsm_cnf.append([f"-s_{s}"] + [f"n_{nxt}" for nxt in adj[s]])
            else:
                fsm_cnf.append([f"-s_{s}"])

        illegal: List[Dict[str, Any]] = []
        dpll_checked = 0
        for u, v in observed_transitions:
            su, sv = str(u), str(v)
            if su not in state_set or sv not in state_set or su in forb_set or sv in forb_set:
                illegal.append({"from": su, "to": sv, "reason": "unknown_or_forbidden_state"})
                continue
            extra: List[List[str]] = [[f"s_{su}"], [f"n_{sv}"]]
            if transition_guards_cnf and (su, sv) in transition_guards_cnf:
                extra.extend([[str(x) for x in cl] for cl in transition_guards_cnf[(su, sv)]])
            sat = SystematicConstraintSolver.solve_cnf(fsm_cnf + extra)
            dpll_checked += 1
            if sat.get("status") != "SAT":
                illegal.append({"from": su, "to": sv, "reason": "disallowed_transition_unsat"})

        # Check start from initial states via BFS on allowed graph for observed sources
        reachable = set(init_set)
        q = list(init_set)
        while q:
            cur = q.pop(0)
            for nxt in adj.get(cur, ()):
                if nxt not in reachable:
                    reachable.add(nxt)
                    q.append(nxt)
        unreachable_sources = sorted({str(u) for u, _v in observed_transitions if str(u) not in reachable})
        for u in unreachable_sources:
            illegal.append({"from": u, "to": u, "reason": "source_state_unreachable_from_initial"})

        return {
            "verified": len(illegal) == 0,
            "illegal_transitions": illegal,
            "unreachable_sources": unreachable_sources,
            "reachable_states": sorted(reachable),
            "dpll_transition_checks": dpll_checked,
            "is_authorization_grant": False,
        }


class CEGISCounterexampleOracle:
    """Process-isolated CEGIS falsifier with Zeller ddmin delta-debugging minimization."""

    def __init__(self, *, timeout_s: float = 2.0) -> None:
        self.sandbox = ProcessIsolatedSandbox(timeout_s=timeout_s)

    def _run_batch(
        self, source_code: str, fn_name: str, batch: List[Tuple[Any, ...]], *, authorized: bool
    ) -> Tuple[bool, Optional[List[Any]], str]:
        try:
            res = self.sandbox.execute(
                source_code=source_code,
                fn_name=fn_name,
                inputs=batch,
                authorized=authorized,
            )
            return True, list(res["outputs"]), ""
        except SandboxViolation as exc:
            return False, None, str(exc)

    def _run_batch_status(
        self, source_code: str, fn_name: str, batch: List[Tuple[Any, ...]], *, authorized: bool
    ) -> Tuple[bool, Optional[List[Dict[str, Any]]], str]:
        if not batch:
            return True, [], ""
        try:
            res = self.sandbox.execute_status(
                source_code=source_code,
                fn_name=fn_name,
                inputs=batch,
                authorized=authorized,
            )
            return True, list(res["results"]), ""
        except SandboxViolation as exc:
            return False, None, str(exc)

    def _binary_locate_failure(
        self,
        source_code: str,
        fn_name: str,
        probes: Sequence[Tuple[Any, ...]],
        *,
        authorized: bool,
        fallback_err: str,
    ) -> Tuple[Optional[Tuple[Any, ...]], str]:
        """Locate the first failing input in O(log N) calls when a batch triggers a process-level fault."""
        if not probes:
            return None, fallback_err
        lo, hi = 0, len(probes) - 1
        last_err = fallback_err
        while lo < hi:
            mid = (lo + hi) // 2
            left_slice = list(probes[lo : mid + 1])
            l_ok, l_res, l_err = self._run_batch_status(source_code, fn_name, left_slice, authorized=authorized)
            if not l_ok:
                last_err = l_err
                hi = mid
            elif l_res is not None:
                for p_item, r_item in zip(left_slice, l_res):
                    if not r_item.get("ok"):
                        return p_item, f"sandbox_process_failed:{r_item.get('error', '')}"
                lo = mid + 1
            else:
                lo = mid + 1
        return probes[lo], last_err

    def _ddmin_sequence(
        self,
        is_failing: Callable[[Sequence[Any]], bool],
        seq: Sequence[Any],
        *,
        is_failing_batch: Optional[Callable[[Sequence[Sequence[Any]]], List[bool]]] = None,
    ) -> List[Any]:
        """Minimal failing subset via Zeller ddmin."""
        cur = list(seq)
        n = 2
        while len(cur) >= 2:
            chunk_size = max(1, len(cur) // n)
            subs: List[List[Any]] = []
            i = 0
            while i < len(cur):
                sub = cur[:i] + cur[i + chunk_size :]
                if sub:
                    subs.append(sub)
                i += chunk_size
            matched_sub: Optional[List[Any]] = None
            if subs:
                if is_failing_batch is not None:
                    for sub, bad in zip(subs, is_failing_batch(subs)):
                        if bad:
                            matched_sub = sub
                            break
                else:
                    for sub in subs:
                        if is_failing(sub):
                            matched_sub = sub
                            break
            if matched_sub is not None:
                cur = matched_sub
                n = max(2, n - 1)
            else:
                if n >= len(cur):
                    break
                n = min(len(cur), n * 2)
        # Also test scalar shrinking on single-element numeric remnants
        if len(cur) == 1 and isinstance(cur[0], (int, float)) and abs(cur[0]) > 1:
            rem_cands = [[0], [1], [-1]]
            if is_failing_batch is not None:
                for probe, bad in zip(rem_cands, is_failing_batch(rem_cands)):
                    if bad:
                        return probe
            else:
                for probe in rem_cands:
                    if is_failing(probe):
                        return probe
        return cur

    def _ddmin_scalar_arg(
        self,
        is_failing: Callable[[Tuple[Any, ...]], bool],
        arg_tuple: Tuple[Any, ...],
        *,
        is_failing_batch: Optional[Callable[[Sequence[Tuple[Any, ...]]], List[bool]]] = None,
    ) -> Tuple[Any, ...]:
        cur = list(arg_tuple)
        for idx, val in enumerate(cur):
            if isinstance(val, (list, tuple)) and len(val) >= 2:
                seq_type = list if isinstance(val, list) else tuple
                seq_batch_fn = (
                    (
                        lambda cands, _idx=idx, _st=seq_type: is_failing_batch(
                            [tuple(cur[:_idx] + [_st(c)] + cur[_idx + 1 :]) for c in cands]
                        )
                    )
                    if is_failing_batch is not None
                    else None
                )
                shrunk = self._ddmin_sequence(
                    lambda cand, _idx=idx, _st=seq_type: is_failing(tuple(cur[:_idx] + [_st(cand)] + cur[_idx + 1 :])),
                    list(val),
                    is_failing_batch=seq_batch_fn,
                )
                cur[idx] = seq_type(shrunk)
            elif isinstance(val, str) and len(val) >= 2:
                str_batch_fn = (
                    (
                        lambda cands, _idx=idx: is_failing_batch(
                            [tuple(cur[:_idx] + ["".join(c)] + cur[_idx + 1 :]) for c in cands]
                        )
                    )
                    if is_failing_batch is not None
                    else None
                )
                shrunk_s = self._ddmin_sequence(
                    lambda cand, _idx=idx: is_failing(tuple(cur[:_idx] + ["".join(cand)] + cur[_idx + 1 :])),
                    list(val),
                    is_failing_batch=str_batch_fn,
                )
                cur[idx] = "".join(shrunk_s)
            elif isinstance(val, float):
                is_neg_zero = str(val).startswith("-") and val == 0.0
                if val == 0.0 and not is_neg_zero:
                    continue
                if val == 1.0:
                    f_cands: Tuple[float, ...] = (0.0,)
                elif val == -1.0:
                    f_cands = (0.0, 1.0)
                else:
                    f_cands = tuple(
                        cand for cand in (0.0, 1.0, -1.0) if not (cand == 0.0 and str(val).startswith("-"))
                    )
                f_probes = [tuple(cur[:idx] + [cand] + cur[idx + 1 :]) for cand in f_cands]
                if f_probes:
                    if is_failing_batch is not None:
                        for cand, bad in zip(f_cands, is_failing_batch(f_probes)):
                            if bad:
                                cur[idx] = cand
                                break
                    else:
                        for cand, probe in zip(f_cands, f_probes):
                            if is_failing(probe):
                                cur[idx] = cand
                                break
            elif isinstance(val, int) and not isinstance(val, bool):
                if val == 0:
                    continue
                if val == 1:
                    i_cands: Tuple[int, ...] = (0,)
                elif val == -1:
                    i_cands = (0, 1)
                else:
                    i_cands = (0, 1, -1)
                i_probes = [tuple(cur[:idx] + [cand] + cur[idx + 1 :]) for cand in i_cands]
                if is_failing_batch is not None:
                    for cand, bad in zip(i_cands, is_failing_batch(i_probes)):
                        if bad:
                            cur[idx] = cand
                            break
                else:
                    for cand, probe in zip(i_cands, i_probes):
                        if is_failing(probe):
                            cur[idx] = cand
                            break
        return tuple(cur)

    def falsify(
        self,
        *,
        source_code: str,
        fn_name: str,
        test_inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        property_kind: str = "non_exception",
        authorized: bool = False,
    ) -> Dict[str, Any]:
        """Run isolated execution tests and shrink any counterexample using ddmin."""
        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "verified": False,
                "reason": "sandbox_execution_requires_explicit_authorization",
                "counterexample_found": False,
                "is_authorization_grant": False,
            }
        known_properties = {
            "non_exception",
            "non_negative",
            "strict_positive",
            "finite",
            "no_negative_zero",
            "idempotent",
            "permutation_invariance",
            "monotonic",
        }
        if property_kind not in known_properties:
            msg = f"unknown_property_kind:{property_kind}"
            return {
                "verified": False,
                "reason": msg,
                "failure_reason": msg,
                "counterexample_found": False,
                "original_counterexample": None,
                "minimal_counterexample": None,
                "counterexample_certificate": None,
                "inputs_tested": 0,
                "process_isolated": False,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        @staticmethod
        def _values_for_ann(t_hint: str) -> List[Any]:
            low = t_hint.lower()
            if t_hint in ("int",):
                return [0, 1, -1, 5, -5, 10**9, -(10**9)]
            if t_hint in ("float",):
                return [0.0, -0.0, 1.0, -1.0, 1e-12, -1e-12, 2.5, -2.5, 1e9, -1e9]
            if t_hint == "bool":
                return [False, True]
            if t_hint == "str":
                return ["", "a", " x ", " \t\n", "caf\u00e9", "\u00a0edge\u200b"]
            if "list" in low or "sequence" in low:
                return [[], [0], [1, -2, 3], [0.0, -0.0], [10**9, -(10**9)]]
            return [0, 1, -1, 5, -5, -0.0, 1e-12, -1e-12, 1e9, -1e9, "caf\u00e9", " \t\n"]

        kw_required_unsupported = False
        if test_inputs:
            probes: List[Tuple[Any, ...]] = list(test_inputs)
        else:
            pos_params: List[ast.arg] = []
            ann_types: List[str] = []
            try:
                tree = ast.parse(source_code)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_name:
                        pos_params = list(node.args.posonlyargs) + list(node.args.args)
                        ann_types = [ast.unparse(a.annotation) if a.annotation is not None else "" for a in pos_params]
                        kw_required_unsupported = any(d is None for d in node.args.kw_defaults)
                        break
            except SyntaxError:
                pos_params = []
            arity = len(pos_params)
            if kw_required_unsupported:
                return {
                    "verified": False,
                    "counterexample_found": True,
                    "original_counterexample": None,
                    "minimal_counterexample": None,
                    "counterexample_certificate": {
                        "minimal_input": [],
                        "violated_property": property_kind,
                        "exception_or_mismatch": "sandbox_unsupported_kwonly_required",
                        "trace_line": None,
                    },
                    "failure_reason": "sandbox_unsupported_kwonly_required",
                    "inputs_tested": 0,
                    "process_isolated": True,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            if arity == 0:
                probes = [()]
            elif arity == 1:
                t_hint = ann_types[0] if ann_types else ""
                if t_hint in ("int", "float", "bool", "str") or "list" in t_hint.lower() or "sequence" in t_hint.lower():
                    probes = [(v,) for v in _values_for_ann(t_hint)]
                else:
                    probes = [
                        (0,), (1,), (-1,), (5,), (-5,),
                        (-0.0,), (1e-12,), (-1e-12,), (1e9,), (-1e9,),
                        ([],), ([1, 2, 3],), ("caf\u00e9",), (" \t\n",),
                    ]
            else:
                per_arg = [_values_for_ann(ann) for ann in ann_types]
                max_k = max(len(vs) for vs in per_arg)
                probes = [
                    tuple(vs[k % len(vs)] for vs in per_arg)
                    for k in range(max_k)
                ]

        failing_input: Optional[Tuple[Any, ...]] = None
        failure_reason = ""

        # Single batched status probe; binary-locate only on process-level fault (e.g. timeout/RLIMIT)
        ok, status_rows, err = self._run_batch_status(source_code, fn_name, probes, authorized=authorized)
        outs: Optional[List[Any]] = None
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
                err_prop = self._check_property_violation(out, property_kind)
                if err_prop is not None:
                    failing_input = item
                    failure_reason = err_prop
                    break
            # Metamorphic checks executed cleanly inside ProcessIsolatedSandbox
            if failing_input is None and property_kind == "idempotent" and probes:
                if any(len(p) != 1 for p in probes):
                    failing_input = probes[0]
                    failure_reason = "idempotent_requires_unary_function"
                else:
                    re_inputs = [(o,) for o in outs]
                    ok2, status2, err2 = self._run_batch_status(source_code, fn_name, re_inputs, authorized=authorized)
                    if not ok2 or status2 is None:
                        failing_input, bad_err = self._binary_locate_failure(
                            source_code, fn_name, re_inputs, authorized=authorized, fallback_err=err2
                        )
                        if failing_input is not None:
                            for p_orig, o1 in zip(probes, outs):
                                if (o1,) == failing_input:
                                    failing_input = p_orig
                                    break
                        else:
                            failing_input = probes[0]
                        failure_reason = f"idempotent_reapply_error:{bad_err}"
                    else:
                        for item, r2 in zip(probes, status2):
                            if not r2.get("ok"):
                                failing_input = item
                                failure_reason = f"idempotent_reapply_error:sandbox_process_failed:{r2.get('error', '')}"
                                break
                        if failing_input is None:
                            for item, o1, r2 in zip(probes, outs, status2):
                                o2 = r2.get("output")
                                if o1 != o2:
                                    failing_input = item
                                    failure_reason = f"idempotency_violated:f(x)={o1},f(f(x))={o2}"
                                    break
            elif failing_input is None and property_kind == "permutation_invariance" and probes:
                if any(len(p) != 1 for p in probes):
                    failing_input = probes[0]
                    failure_reason = "permutation_invariance_requires_unary_sequence"
                else:
                    perm_inputs = [
                        (tuple(reversed(p[0])) if isinstance(p[0], tuple) else list(reversed(p[0])),)
                        for p in probes
                        if isinstance(p[0], (list, tuple))
                    ]
                    orig_seq_probes = [(p, o) for p, o in zip(probes, outs) if isinstance(p[0], (list, tuple))]
                    if not perm_inputs:
                        failing_input = probes[0]
                        failure_reason = "permutation_invariance_requires_sequence_inputs"
                    else:
                        ok2, status2, err2 = self._run_batch_status(source_code, fn_name, perm_inputs, authorized=authorized)
                        if not ok2 or status2 is None:
                            failing_input = orig_seq_probes[0][0]
                            failure_reason = f"permutation_error:{err2}"
                        else:
                            for (p_orig, _o1), r2 in zip(orig_seq_probes, status2):
                                if not r2.get("ok"):
                                    failing_input = p_orig
                                    failure_reason = f"permutation_error:sandbox_process_failed:{r2.get('error', '')}"
                                    break
                            if failing_input is None:
                                for (p_orig, o1), r2 in zip(orig_seq_probes, status2):
                                    o2 = r2.get("output")
                                    if o1 != o2:
                                        failing_input = p_orig
                                        failure_reason = f"permutation_invariance_violated:orig={o1},perm={o2}"
                                        break
            elif failing_input is None and property_kind == "monotonic":
                paired: List[Tuple[Tuple[Any, ...], float]] = []
                mono_ref_pair: Optional[Tuple[Tuple[Any, ...], float]] = None
                for p, o in zip(probes, outs):
                    if len(p) == 1 and isinstance(p[0], (int, float)) and not isinstance(p[0], bool):
                        if not isinstance(o, (int, float)) or isinstance(o, bool) or not math.isfinite(float(o)):
                            failing_input = p
                            failure_reason = f"monotonic_non_finite_output:{o}"
                            break
                        paired.append((p, float(o)))
                if failing_input is None and len(paired) < 2 and probes:
                    failing_input = probes[0]
                    failure_reason = "monotonic_requires_at_least_two_numeric_unary_inputs"
                elif failing_input is None:
                    paired.sort(key=lambda pair: float(pair[0][0]))
                    for idx_m in range(len(paired) - 1):
                        if paired[idx_m][1] > paired[idx_m + 1][1]:
                            mono_ref_pair = paired[idx_m]
                            failing_input = paired[idx_m + 1][0]
                            failure_reason = f"monotonicity_violated:f({paired[idx_m][0][0]})={paired[idx_m][1]}>f({paired[idx_m+1][0][0]})={paired[idx_m+1][1]}"
                            break

        minimal_cx: Optional[Tuple[Any, ...]] = None
        if failing_input is not None:
            def _check_fails(inp: Tuple[Any, ...]) -> bool:
                b_ok, b_outs, _ = self._run_batch(source_code, fn_name, [inp], authorized=authorized)
                if not b_ok:
                    return True
                if b_outs:
                    if property_kind == "idempotent" and len(inp) == 1:
                        r_ok, r_outs, _ = self._run_batch(source_code, fn_name, [(b_outs[0],)], authorized=authorized)
                        return (not r_ok) or (not r_outs) or (r_outs[0] != b_outs[0])
                    if property_kind == "permutation_invariance" and len(inp) == 1 and isinstance(inp[0], (list, tuple)):
                        rev = tuple(reversed(inp[0])) if isinstance(inp[0], tuple) else list(reversed(inp[0]))
                        r_ok, r_outs, _ = self._run_batch(source_code, fn_name, [(rev,)], authorized=authorized)
                        return (not r_ok) or (not r_outs) or (r_outs[0] != b_outs[0])
                    if property_kind == "monotonic":
                        out_m = b_outs[0]
                        if (not isinstance(out_m, (int, float))) or isinstance(out_m, bool) or (not math.isfinite(float(out_m))):
                            return True
                        if mono_ref_pair is not None and len(inp) == 1 and isinstance(inp[0], (int, float)) and not isinstance(inp[0], bool):
                            ref_inp, ref_out = mono_ref_pair
                            if float(inp[0]) >= float(ref_inp[0]) and float(out_m) < ref_out:
                                return True
                        return False
                    return self._check_property_violation(b_outs[0], property_kind) is not None
                return False

            def _check_batch_fails(cands: Sequence[Tuple[Any, ...]]) -> List[bool]:
                cand_list = list(cands)
                if not cand_list:
                    return []
                s_ok, s_res, _ = self._run_batch_status(source_code, fn_name, cand_list, authorized=authorized)
                if not s_ok or s_res is None:
                    return [_check_fails(c) for c in cand_list]
                flags: List[bool] = [False] * len(cand_list)
                meta_idxs: List[int] = []
                meta_inputs: List[Tuple[Any, ...]] = []
                for idx_c, (inp, r_item) in enumerate(zip(cand_list, s_res)):
                    if not r_item.get("ok"):
                        flags[idx_c] = True
                        continue
                    out_v = r_item.get("output")
                    if property_kind == "idempotent" and len(inp) == 1:
                        meta_idxs.append(idx_c)
                        meta_inputs.append((out_v,))
                    elif property_kind == "permutation_invariance" and len(inp) == 1 and isinstance(inp[0], (list, tuple)):
                        rev = tuple(reversed(inp[0])) if isinstance(inp[0], tuple) else list(reversed(inp[0]))
                        meta_idxs.append(idx_c)
                        meta_inputs.append((rev,))
                    elif property_kind == "monotonic":
                        if (not isinstance(out_v, (int, float))) or isinstance(out_v, bool) or (not math.isfinite(float(out_v))):
                            flags[idx_c] = True
                        elif mono_ref_pair is not None and len(inp) == 1 and isinstance(inp[0], (int, float)) and not isinstance(inp[0], bool):
                            ref_inp, ref_out = mono_ref_pair
                            if float(inp[0]) >= float(ref_inp[0]) and float(out_v) < ref_out:
                                flags[idx_c] = True
                    else:
                        flags[idx_c] = self._check_property_violation(out_v, property_kind) is not None
                if meta_inputs:
                    r_ok, r_res, _ = self._run_batch_status(source_code, fn_name, meta_inputs, authorized=authorized)
                    if not r_ok or r_res is None:
                        for idx_c in meta_idxs:
                            flags[idx_c] = _check_fails(cand_list[idx_c])
                    else:
                        for idx_c, r2 in zip(meta_idxs, r_res):
                            if not r2.get("ok"):
                                flags[idx_c] = True
                            else:
                                flags[idx_c] = r2.get("output") != s_res[idx_c].get("output")
                return flags

            minimal_cx = self._ddmin_scalar_arg(_check_fails, failing_input, is_failing_batch=_check_batch_fails)

        trace_line: Optional[int] = None
        if failure_reason:
            m_ln = re.search(r"line\s+(\d+)", failure_reason)
            if m_ln:
                trace_line = int(m_ln.group(1))
        cx_cert = (
            {
                "minimal_input": list(minimal_cx) if minimal_cx is not None else list(failing_input),
                "violated_property": property_kind,
                "exception_or_mismatch": failure_reason,
                "trace_line": trace_line,
            }
            if failing_input is not None
            else None
        )

        return {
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


    @staticmethod
    def _check_property_violation(out: Any, property_kind: str) -> Optional[str]:
        if property_kind not in (
            "non_exception",
            "non_negative",
            "strict_positive",
            "finite",
            "no_negative_zero",
            "idempotent",
            "permutation_invariance",
            "monotonic",
        ):
            return f"unknown_property_kind:{property_kind}"
        if property_kind in ("non_negative", "strict_positive", "finite"):
            if not isinstance(out, (int, float)) or isinstance(out, bool) or not math.isfinite(float(out)):
                return f"{property_kind}_non_finite_or_non_numeric:output={out}"
            if property_kind == "non_negative" and float(out) < 0.0:
                return f"non_negative_violated:output={out}"
            if property_kind == "strict_positive" and float(out) <= 0.0:
                return f"strict_positive_violated:output={out}"
        if property_kind == "no_negative_zero" and isinstance(out, float) and out == 0.0 and math.copysign(1.0, out) < 0.0:
            return "negative_zero_sign_bit_leaked:output=-0.0"
        return None


class _OperatorMutator(ast.NodeTransformer):
    """AST mutant generator spanning Compare, BoolOp, BinOp (+/-/ * // %), UnaryOp, Is/In and constants, scoped safely."""

    def __init__(self, target_index: int, *, target_fn: Optional[str] = None) -> None:
        self.target_index = target_index
        self._target_fn = target_fn
        self.seen = 0
        self.mutated = False
        self.mutation_desc = ""

    def _visit_stmt_list(self, stmts: List[ast.stmt]) -> List[ast.stmt]:
        out: List[ast.stmt] = []
        for idx, st in enumerate(stmts):
            if idx == 0 and isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str):
                out.append(st)
                continue
            out.append(self.visit(st))
        return out

    def visit_Module(self, node: ast.Module) -> ast.AST:
        node.body = self._visit_stmt_list(node.body)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self._visit_fn_node(node)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def _visit_fn_node(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        if self._target_fn is not None and node.name != self._target_fn:
            return node
        node.body = self._visit_stmt_list(node.body)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        node.body = self._visit_stmt_list(node.body)
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        node.value = self.visit(node.value)
        if not (isinstance(node.value, ast.Name) and node.value.id in ("Literal", "Optional", "Union", "Tuple", "Annotated")):
            node.slice = self.visit(node.slice)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        if node.value is not None:
            node.value = self.visit(node.value)
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        if node.ops:
            op = node.ops[0]
            swap = {
                ast.Gt: ast.GtE(),
                ast.GtE: ast.Gt(),
                ast.Lt: ast.LtE(),
                ast.LtE: ast.Lt(),
                ast.Eq: ast.NotEq(),
                ast.NotEq: ast.Eq(),
                ast.Is: ast.IsNot(),
                ast.IsNot: ast.Is(),
                ast.In: ast.NotIn(),
                ast.NotIn: ast.In(),
            }
            for k, repl in swap.items():
                if isinstance(op, k):
                    if self.seen == self.target_index:
                        node.ops[0] = repl
                        self.mutated = True
                        self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:cmp_{type(op).__name__}"
                    self.seen += 1
                    break
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.op, (ast.And, ast.Or)):
            if self.seen == self.target_index:
                old_name = type(node.op).__name__
                node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
                self.mutated = True
                self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:bool_{old_name}"
            self.seen += 1
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)):
            if self.seen == self.target_index:
                old_name = type(node.op).__name__
                if isinstance(node.op, ast.Add):
                    node.op = ast.Sub()
                elif isinstance(node.op, ast.Sub):
                    node.op = ast.Add()
                elif isinstance(node.op, ast.Mult):
                    node.op = ast.Add()
                elif isinstance(node.op, ast.FloorDiv):
                    node.op = ast.Mult()
                else:
                    node.op = ast.Add()
                self.mutated = True
                self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:bin_{old_name}"
            self.seen += 1
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.op, (ast.USub, ast.Not)):
            if self.seen == self.target_index:
                old_name = type(node.op).__name__
                self.mutated = True
                self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:unary_{old_name}"
                self.seen += 1
                return node.operand
            self.seen += 1
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, bool):
            if self.seen == self.target_index:
                node.value = not node.value
                self.mutated = True
                self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:neg_bool"
            self.seen += 1
        elif isinstance(node.value, int) and abs(node.value) <= 10:
            if self.seen == self.target_index:
                node.value = node.value + 1
                self.mutated = True
                self.mutation_desc = f"line:{getattr(node, 'lineno', 0)}:const_+1"
            self.seen += 1
        return node


def _count_mutation_sites(tree: ast.AST, *, target_fn: Optional[str] = None) -> int:
    counter = _OperatorMutator(-1, target_fn=target_fn)
    counter.visit(copy.deepcopy(tree))
    return counter.seen


def _detect_degenerate_logic_erasure(old_tree: ast.Module, new_tree: ast.Module, fn_name: Optional[str]) -> bool:
    """Detect degenerate stubs (e.g. deleting logic into pass / return True / unused-param tautologies)."""
    old_fn_map: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {
        n.name: n for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    new_fn_map: Dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {
        n.name: n for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    targets = [fn_name] if (fn_name and fn_name in old_fn_map and fn_name in new_fn_map) else sorted(set(old_fn_map) & set(new_fn_map))
    for fname in targets:
        o_fn, n_fn = old_fn_map[fname], new_fn_map[fname]
        o_sites = _count_mutation_sites(ast.Module(body=[copy.deepcopy(o_fn)], type_ignores=[]), target_fn=fname)
        n_sites = _count_mutation_sites(ast.Module(body=[copy.deepcopy(n_fn)], type_ignores=[]), target_fn=fname)
        if o_sites >= 1 and n_sites == 0:
            return True
        params = {
            a.arg
            for a in list(n_fn.args.posonlyargs) + list(n_fn.args.args) + list(n_fn.args.kwonlyargs)
            if a.arg not in ("self", "cls") and not a.arg.startswith("_")
        }
        o_used = {nd.id for nd in ast.walk(ast.Module(body=o_fn.body, type_ignores=[])) if isinstance(nd, ast.Name) and nd.id in params}
        n_used = {nd.id for nd in ast.walk(ast.Module(body=n_fn.body, type_ignores=[])) if isinstance(nd, ast.Name) and nd.id in params}
        if len(o_used) >= 1 and len(n_used) < len(o_used) and n_sites <= o_sites:
            has_branch_or_cmp_new = any(isinstance(nd, (ast.If, ast.While, ast.For, ast.BoolOp)) for nd in ast.walk(ast.Module(body=n_fn.body, type_ignores=[])))
            if not has_branch_or_cmp_new or (o_sites >= 2 and n_sites <= 1):
                return True
    return False


class PatchAssuranceGate:
    """Fail-closed formal, mutation, ABI & SCSC verification gate."""

    @staticmethod
    def public_signatures(source_code: str) -> Dict[str, Tuple[str, ...]]:
        tree = ast.parse(source_code)
        sigs: Dict[str, Tuple[str, ...]] = {}

        def _sig_tuple(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> Tuple[str, ...]:
            parts: List[str] = []
            if isinstance(fn, ast.AsyncFunctionDef):
                parts.append("async")
            decs = [ast.unparse(d) for d in fn.decorator_list]
            for d_txt in decs:
                if d_txt in ("staticmethod", "classmethod", "property"):
                    parts.append(f"@{d_txt}")
            pos_all = list(fn.args.posonlyargs) + list(fn.args.args)
            n_pos = len(pos_all)
            n_def = len(fn.args.defaults)
            def_start = n_pos - n_def
            n_posonly = len(fn.args.posonlyargs)
            for idx_a, a in enumerate(pos_all):
                prefix = "pos:" if idx_a < n_posonly else ""
                ann = f":{ast.unparse(a.annotation)}" if a.annotation is not None else ""
                d_mark = "=default" if idx_a >= def_start else ""
                parts.append(f"{prefix}{a.arg}{ann}{d_mark}")
            if fn.args.vararg is not None:
                ann_v = f":{ast.unparse(fn.args.vararg.annotation)}" if fn.args.vararg.annotation is not None else ""
                parts.append(f"*{fn.args.vararg.arg}{ann_v}")
            for a, kd in zip(fn.args.kwonlyargs, fn.args.kw_defaults):
                ann_k = f":{ast.unparse(a.annotation)}" if a.annotation is not None else ""
                d_mark = "=default" if kd is not None else ""
                parts.append(f"kw:{a.arg}{ann_k}{d_mark}")
            if fn.args.kwarg is not None:
                ann_kw = f":{ast.unparse(fn.args.kwarg.annotation)}" if fn.args.kwarg.annotation is not None else ""
                parts.append(f"**{fn.args.kwarg.arg}{ann_kw}")
            if fn.returns is not None:
                parts.append(f"->{ast.unparse(fn.returns)}")
            return tuple(parts)

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                sigs[node.name] = _sig_tuple(node)
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        sigs[f"{node.name}.{item.name}"] = _sig_tuple(item)
        return sigs

    @staticmethod
    def measure_mutation_details(
        *,
        source_code: str,
        fn_name: str,
        test_inputs: Sequence[Tuple[Any, ...]],
        authorized: bool = False,
        max_mutants: int = 16,
    ) -> Dict[str, Any]:
        """Compute live AST mutation kill ratio and surviving mutant list in isolated sandbox."""
        if authorized is not True or not test_inputs:
            return {"kill_ratio": 0.0, "mutants_tested": 0, "surviving_mutants": ["unauthorized_or_empty"]}
        tree = ast.parse(source_code)
        n_sites = _count_mutation_sites(tree, target_fn=fn_name)
        if n_sites == 0:
            return {"kill_ratio": 0.0, "mutants_tested": 0, "surviving_mutants": ["uninformative_zero_mutation_sites"]}
        oracle = CEGISCounterexampleOracle(timeout_s=1.0)
        ok_orig, orig_outs, _ = oracle._run_batch(source_code, fn_name, list(test_inputs), authorized=True)
        if not ok_orig or orig_outs is None:
            return {"kill_ratio": 0.0, "mutants_tested": 0, "surviving_mutants": ["baseline_execution_failed"]}
        total = min(n_sites, max(1, int(max_mutants)))
        killed = 0
        surviving: List[str] = []
        for idx in range(total):
            mut = _OperatorMutator(idx, target_fn=fn_name)
            mut_tree = mut.visit(copy.deepcopy(tree))
            ast.fix_missing_locations(mut_tree)
            mut_src = ast.unparse(mut_tree)
            m_ok, m_outs, _ = oracle._run_batch(mut_src, fn_name, list(test_inputs), authorized=True)
            if not m_ok or m_outs != orig_outs:
                killed += 1
            else:
                surviving.append(mut.mutation_desc or f"mutant_{idx}")
        return {
            "kill_ratio": killed / float(total),
            "mutants_tested": total,
            "surviving_mutants": surviving,
        }

    @classmethod
    def measure_mutation_score(
        cls,
        *,
        source_code: str,
        fn_name: str,
        test_inputs: Sequence[Tuple[Any, ...]],
        authorized: bool = False,
        max_mutants: int = 12,
    ) -> float:
        return float(
            cls.measure_mutation_details(
                source_code=source_code,
                fn_name=fn_name,
                test_inputs=test_inputs,
                authorized=authorized,
                max_mutants=max_mutants,
            )["kill_ratio"]
        )

    @classmethod
    def verify_composition_cliff(cls, module_sources: Dict[str, str]) -> Dict[str, Any]:
        """Verify cross-function caller->callee arity, keyword ABI, return-type, and unchecked None-return safety."""
        parsed: Dict[str, ast.Module] = {}
        for mod_name, src in module_sources.items():
            try:
                parsed[mod_name] = ast.parse(src)
            except SyntaxError as exc:
                return {
                    "verified": False,
                    "violations": [{"module": mod_name, "kind": "syntax_error", "detail": str(exc.msg)}],
                    "checked_calls": 0,
                    "is_authorization_grant": False,
                }

        callee_specs: Dict[str, Dict[str, Any]] = {}
        name_counts: Dict[str, int] = {}
        for mod_name, tree in parsed.items():
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name_counts[node.name] = name_counts.get(node.name, 0) + 1
                    posonly = list(node.args.posonlyargs)
                    reg_args = list(node.args.args)
                    all_pos = posonly + reg_args
                    n_def = len(node.args.defaults)
                    kwonly = list(node.args.kwonlyargs)
                    kwonly_req = {
                        kw.arg
                        for kw, df in zip(kwonly, node.args.kw_defaults)
                        if df is None
                    }
                    pos_names = [a.arg for a in all_pos]
                    req_pos_set = set(pos_names[: len(all_pos) - n_def]) - {a.arg for a in posonly}
                    ret_ann = ast.unparse(node.returns).strip() if node.returns is not None else ""
                    returns_none = any(
                        isinstance(st, ast.Return) and ast_expr_may_be_none(st.value)
                        for st in ast.walk(node)
                    ) or (not ast_definitely_returns_non_none(node.body))
                    may_ret_null = ("Optional" in ret_ann) or ("None" in ret_ann) or returns_none
                    callee_specs[node.name] = {
                        "module": mod_name,
                        "posonly_count": len(posonly),
                        "pos_names": pos_names,
                        "reg_and_kw_names": {a.arg for a in reg_args} | {k.arg for k in kwonly},
                        "req_pos_names": req_pos_set,
                        "min_pos_required": max(0, len(all_pos) - n_def),
                        "max_pos_allowed": None if node.args.vararg is not None else len(all_pos),
                        "kwonly_req": kwonly_req,
                        "has_varkw": node.args.kwarg is not None,
                        "return_ann": ret_ann,
                        "may_return_null": may_ret_null,
                    }

        violations: List[Dict[str, Any]] = []
        checked_calls = 0
        for mod_name, tree in parsed.items():
            for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
                nullable_locals: Dict[str, str] = {}
                typed_locals: Dict[str, str] = {}

                def _audit_stmt_list(stmts_fn: Sequence[ast.stmt], guarded_vars: Set[str]) -> None:
                    nonlocal checked_calls
                    cur_guarded = set(guarded_vars)
                    for st in stmts_fn:
                        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                            vname = st.targets[0].id
                            cur_guarded.discard(vname)
                            if isinstance(st.value, ast.Call):
                                cname = (
                                    st.value.func.id
                                    if isinstance(st.value.func, ast.Name)
                                    else (st.value.func.attr if isinstance(st.value.func, ast.Attribute) else "")
                                )
                                spec = callee_specs.get(cname) if name_counts.get(cname, 0) == 1 else None
                                if spec is not None:
                                    if spec["may_return_null"]:
                                        nullable_locals[vname] = cname
                                    else:
                                        nullable_locals.pop(vname, None)
                                    if spec["return_ann"]:
                                        typed_locals[vname] = spec["return_ann"]
                        # Scan expressions directly attached to this statement (excluding nested If bodies handled recursively)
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
                                if isinstance(node, ast.Call):
                                    cname = (
                                        node.func.id
                                        if isinstance(node.func, ast.Name)
                                        else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
                                    )
                                    spec = callee_specs.get(cname) if name_counts.get(cname, 0) == 1 else None
                                    if spec is None or any(isinstance(a, ast.Starred) for a in node.args):
                                        continue
                                    checked_calls += 1
                                    n_pos = len(node.args)
                                    kw_names = {kw.arg for kw in node.keywords if kw.arg is not None}
                                    has_kw_spread = any(kw.arg is None for kw in node.keywords)
                                    max_pos = spec["max_pos_allowed"]
                                    if max_pos is not None and n_pos > max_pos:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": fn.name,
                                            "callee": cname,
                                            "kind": "composition_arity_overflow",
                                            "detail": f"{fn.name} calls {cname} with {n_pos} pos args > max {max_pos}",
                                        })
                                    supplied_pos = set(spec["pos_names"][:n_pos])
                                    dup_kw = sorted(set(spec["pos_names"][spec["posonly_count"] : n_pos]) & kw_names)
                                    if dup_kw:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": fn.name,
                                            "callee": cname,
                                            "kind": "composition_duplicate_pos_kwarg",
                                            "detail": f"{fn.name} passes {dup_kw} positionally and by keyword to {cname}",
                                        })
                                    missing_pos = [
                                        nm for nm in spec["pos_names"][n_pos : spec["min_pos_required"]]
                                        if nm not in kw_names
                                    ]
                                    if (missing_pos or (n_pos < spec["posonly_count"])) and not has_kw_spread:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": fn.name,
                                            "callee": cname,
                                            "kind": "composition_arity_underflow",
                                            "detail": f"{fn.name} calls {cname} missing required args {missing_pos}",
                                        })
                                    missing_kw = sorted(spec["kwonly_req"] - kw_names)
                                    if missing_kw and not has_kw_spread:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": fn.name,
                                            "callee": cname,
                                            "kind": "composition_missing_kwonly",
                                            "detail": f"{fn.name} missing kwonly {missing_kw} in {cname}",
                                        })
                                    bad_kw = sorted(kw_names - spec["reg_and_kw_names"])
                                    if bad_kw and not spec["has_varkw"]:
                                        violations.append({
                                            "module": mod_name,
                                            "caller": fn.name,
                                            "callee": cname,
                                            "kind": "composition_unexpected_kwarg",
                                            "detail": f"{fn.name} passed unexpected kwargs {bad_kw} to {cname}",
                                        })
                                    _ = supplied_pos
                                elif isinstance(node, (ast.Attribute, ast.Subscript)):
                                    if isinstance(node.value, ast.Call):
                                        dc_name = (
                                            node.value.func.id
                                            if isinstance(node.value.func, ast.Name)
                                            else (node.value.func.attr if isinstance(node.value.func, ast.Attribute) else "")
                                        )
                                        dspec = callee_specs.get(dc_name) if name_counts.get(dc_name, 0) == 1 else None
                                        if dspec is not None and dspec["may_return_null"]:
                                            violations.append({
                                                "module": mod_name,
                                                "caller": fn.name,
                                                "callee": dc_name,
                                                "kind": "composition_null_return_deref",
                                                "detail": f"{fn.name} directly dereferences nullable call result from {dc_name}()",
                                            })
                                    elif isinstance(node.value, ast.Name):
                                        vname = node.value.id
                                        if vname in nullable_locals and vname not in cur_guarded:
                                            violations.append({
                                                "module": mod_name,
                                                "caller": fn.name,
                                                "callee": nullable_locals[vname],
                                                "kind": "composition_null_return_deref",
                                                "detail": f"{fn.name} dereferences nullable result '{vname}' from {nullable_locals[vname]}",
                                            })
                                elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                                    for side in (node.left, node.right):
                                        if isinstance(side, ast.Name) and side.id in typed_locals:
                                            rann = typed_locals[side.id]
                                            if rann in ("None", "dict", "set") or rann.startswith("Dict"):
                                                violations.append({
                                                    "module": mod_name,
                                                    "caller": fn.name,
                                                    "callee": nullable_locals.get(side.id, side.id),
                                                    "kind": "composition_return_type_mismatch",
                                                    "detail": f"{fn.name} applies numeric binop on '{side.id}: {rann}'",
                                                })

                        if isinstance(st, ast.If):
                            txt = ast.unparse(st.test).strip()
                            pos_guarded = {
                                vc for vc in nullable_locals
                                if f"{vc} is not None" in txt or txt == vc
                            }
                            neg_guarded = {
                                vc for vc in nullable_locals
                                if f"{vc} is None" in txt or f"not {vc}" == txt
                            }
                            _audit_stmt_list(st.body, cur_guarded | pos_guarded)
                            if st.orelse:
                                _audit_stmt_list(st.orelse, cur_guarded | neg_guarded)
                            if neg_guarded and any(isinstance(sb, (ast.Return, ast.Raise)) for sb in st.body):
                                cur_guarded |= neg_guarded
                        elif isinstance(st, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                            _audit_stmt_list(st.body, cur_guarded)
                            if getattr(st, "orelse", None):
                                _audit_stmt_list(st.orelse, cur_guarded)
                        elif isinstance(st, ast.Try):
                            for sub_b in [st.body, *(h.body for h in st.handlers), st.orelse, st.finalbody]:
                                if sub_b:
                                    _audit_stmt_list(sub_b, cur_guarded)

                _audit_stmt_list(fn.body, set())

        return {
            "verified": len(violations) == 0,
            "violations": violations,
            "checked_calls": checked_calls,
            "is_authorization_grant": False,
        }

    @staticmethod
    def _static_bool_const(expr: ast.AST) -> Optional[bool]:
        if isinstance(expr, ast.Constant):
            return bool(expr.value)
        if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
            inner = PatchAssuranceGate._static_bool_const(expr.operand)
            return (not inner) if inner is not None else None
        if isinstance(expr, ast.BoolOp):
            vals = [PatchAssuranceGate._static_bool_const(v) for v in expr.values]
            if isinstance(expr.op, ast.And):
                if any(v is False for v in vals):
                    return False
                return True if all(v is True for v in vals) else None
            if isinstance(expr.op, ast.Or):
                if any(v is True for v in vals):
                    return True
                return False if all(v is False for v in vals) else None
        if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
            l_nd, op, r_nd = expr.left, expr.ops[0], expr.comparators[0]
            if isinstance(op, (ast.Eq, ast.Is)) and ast.dump(l_nd) == ast.dump(r_nd):
                return True
            if isinstance(op, (ast.NotEq, ast.IsNot)) and ast.dump(l_nd) == ast.dump(r_nd):
                return False
            if isinstance(l_nd, ast.Constant) and isinstance(r_nd, ast.Constant):
                lv, rv = l_nd.value, r_nd.value
                try:
                    if isinstance(op, ast.Eq):
                        return bool(lv == rv)
                    if isinstance(op, ast.NotEq):
                        return bool(lv != rv)
                    if isinstance(op, ast.Is):
                        return bool(lv is rv)
                    if isinstance(op, ast.IsNot):
                        return bool(lv is not rv)
                    if isinstance(op, ast.Lt):
                        return bool(lv < rv)
                    if isinstance(op, ast.LtE):
                        return bool(lv <= rv)
                    if isinstance(op, ast.Gt):
                        return bool(lv > rv)
                    if isinstance(op, ast.GtE):
                        return bool(lv >= rv)
                    if isinstance(op, ast.In):
                        return bool(lv in rv)
                    if isinstance(op, ast.NotIn):
                        return bool(lv not in rv)
                except TypeError:
                    return None
        return None

    @staticmethod
    def _is_tautological_call(short: str, args: Sequence[ast.AST]) -> bool:
        if short == "assertTrue" and args:
            return PatchAssuranceGate._static_bool_const(args[0]) is True
        if short == "assertFalse" and args:
            return PatchAssuranceGate._static_bool_const(args[0]) is False
        if short in ("assertEqual", "assertIs") and len(args) >= 2:
            if ast.dump(args[0]) == ast.dump(args[1]):
                return True
            if isinstance(args[0], ast.Constant) and isinstance(args[1], ast.Constant):
                return bool(args[0].value == args[1].value)
        if short in ("assertNotEqual", "assertIsNot") and len(args) >= 2:
            if isinstance(args[0], ast.Constant) and isinstance(args[1], ast.Constant):
                return bool(args[0].value != args[1].value)
        if short == "assertIsNotNone" and args:
            return isinstance(args[0], ast.Constant) and args[0].value is not None
        return False

    @classmethod
    def _is_weak_assert_test(cls, test: ast.AST) -> bool:
        """Detect bare existence/type-only assertions weakened from value checks."""
        inner = test
        while True:
            if isinstance(inner, ast.UnaryOp) and isinstance(inner.op, ast.Not):
                if isinstance(inner.operand, ast.Compare) and len(inner.operand.ops) == 1:
                    inner = inner.operand
                    continue
                if isinstance(inner.operand, ast.Call) and cls._call_short_name(inner.operand.func) in (
                    "bool", "isinstance", "issubclass", "hasattr", "callable",
                ):
                    inner = inner.operand
                    continue
            if isinstance(inner, ast.Call) and cls._call_short_name(inner.func) == "bool" and len(inner.args) == 1:
                inner = inner.args[0]
                continue
            break
        if isinstance(inner, ast.Compare) and len(inner.ops) == 1 and len(inner.comparators) == 1:
            op = inner.ops[0]
            rhs = inner.comparators[0]
            lhs = inner.left
            if isinstance(op, (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)):
                if (isinstance(rhs, ast.Constant) and rhs.value is None) or (
                    isinstance(lhs, ast.Constant) and lhs.value is None
                ):
                    return True
        if isinstance(inner, ast.Call):
            if cls._call_short_name(inner.func) in ("isinstance", "issubclass", "hasattr", "callable"):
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
                    elif short in ("skip", "skipTest") and not is_dead:
                        skip_count += 1

        def _scan_stmts(stmts: Sequence[ast.stmt], dead_ctx: bool, cur_test: Optional[str]) -> None:
            nonlocal assert_count, strong_assert_count, tautology_count, dead_or_swallowed_count
            terminated = dead_ctx
            for st in stmts:
                if isinstance(st, ast.If):
                    b_const = cls._static_bool_const(st.test)
                    _scan_expr_calls(st.test, terminated, cur_test)
                    _scan_stmts(st.body, terminated or (b_const is False), cur_test)
                    _scan_stmts(st.orelse, terminated or (b_const is True), cur_test)
                elif isinstance(st, ast.Try):
                    swallowed = any(_swallowing_handler(h) for h in st.handlers)
                    _scan_stmts(st.body, terminated or swallowed, cur_test)
                    for h in st.handlers:
                        _scan_stmts(h.body, terminated, cur_test)
                    _scan_stmts(st.orelse, terminated, cur_test)
                    _scan_stmts(st.finalbody, terminated, cur_test)
                elif isinstance(st, (ast.With, ast.AsyncWith, ast.For, ast.AsyncFor, ast.While)):
                    for sub in getattr(st, "items", ()):
                        _scan_expr_calls(sub.context_expr, terminated, cur_test)
                    _scan_stmts(st.body, terminated, cur_test)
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
                    _scan_expr_calls(st, terminated, cur_test)
                if isinstance(st, (ast.Return, ast.Raise)):
                    terminated = True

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

        return {
            "assert_count": assert_count,
            "strong_assert_count": strong_assert_count,
            "tautology_count": tautology_count,
            "skip_count": skip_count,
            "dead_or_swallowed_count": dead_or_swallowed_count,
            "test_names": test_names,
            "per_test_strong": per_test_strong,
        }

    @staticmethod
    def _call_short_name(func: ast.AST) -> str:
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
        return ast.unparse(func).split(".")[-1]

    @classmethod
    def audit_oracle_integrity(cls, old_test_source: str, new_test_source: str) -> Dict[str, Any]:
        """Mutable-Oracle Guard: detect deleted/weakened/dead/swallowed/tautological test assertions & skips."""
        try:
            old_s = cls._count_test_structure(old_test_source)
            new_s = cls._count_test_structure(new_test_source)
        except SyntaxError as exc:
            return {
                "oracle_intact": False,
                "violations": [f"test_oracle_syntax_error:{exc.msg}"],
                "is_authorization_grant": False,
            }
        violations: List[str] = []
        removed_tests = sorted(old_s["test_names"] - new_s["test_names"])
        if removed_tests:
            violations.append(f"deleted_test_cases:{removed_tests}")
        if new_s["assert_count"] < old_s["assert_count"]:
            violations.append(f"deleted_assertions:{old_s['assert_count']}->{new_s['assert_count']}")
        if new_s["strong_assert_count"] < old_s["strong_assert_count"]:
            violations.append(f"weakened_assertions:{old_s['strong_assert_count']}->{new_s['strong_assert_count']}")
        if new_s["skip_count"] > old_s["skip_count"]:
            violations.append(f"added_test_skips:{old_s['skip_count']}->{new_s['skip_count']}")
        if new_s["tautology_count"] > old_s["tautology_count"]:
            violations.append(f"added_tautological_assertions:{old_s['tautology_count']}->{new_s['tautology_count']}")
        if new_s["dead_or_swallowed_count"] > old_s["dead_or_swallowed_count"]:
            violations.append(f"dead_or_swallowed_assertions:{old_s['dead_or_swallowed_count']}->{new_s['dead_or_swallowed_count']}")
        weakened_per_test = [
            tn for tn in sorted(old_s["per_test_strong"])
            if tn in new_s["per_test_strong"] and new_s["per_test_strong"][tn] < old_s["per_test_strong"][tn]
        ]
        if weakened_per_test:
            violations.append(f"weakened_per_test_assertions:{weakened_per_test}")
        return {
            "oracle_intact": len(violations) == 0,
            "violations": violations,
            "old_assert_count": old_s["assert_count"],
            "new_assert_count": new_s["assert_count"],
            "old_strong_assert_count": old_s["strong_assert_count"],
            "new_strong_assert_count": new_s["strong_assert_count"],
            "removed_tests": removed_tests,
            "is_authorization_grant": False,
        }

    @staticmethod
    def compute_scsc(factors: Sequence[float], *, eps: float = 1e-4) -> float:
        """Smooth Conjunctive Verification Score (geometric mean in log space)."""
        eps_f = float(eps)
        if not factors or not math.isfinite(eps_f) or eps_f <= 0.0:
            return 0.0
        vals: List[float] = []
        for f in factors:
            fv = float(f)
            if not math.isfinite(fv) or fv < 0.0:
                return 0.0
            vals.append(max(eps_f, min(1.0, fv)))
        return math.exp(sum(math.log(v) for v in vals) / float(len(vals)))

    @classmethod
    def audit_patch(
        cls,
        *,
        new_source: str,
        old_source: Optional[str] = None,
        contract_cnf: Optional[Sequence[Sequence[Any]]] = None,
        fn_name: Optional[str] = None,
        cegis_inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        property_kind: str = "non_exception",
        authorized: bool = False,
        circular_dependencies_detected: bool = False,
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
        blocks: List[str] = []

        if circular_dependencies_detected:
            blocks.append("circular_dependency_detected")
        if not isinstance(new_source, str) or not new_source.strip():
            blocks.append("empty_patch_source")

        src_for_sym = new_source if isinstance(new_source, str) else ""
        sym = SymbolicContractVerifier.verify_source(
            src_for_sym,
            contract_cnf=contract_cnf,
            strict_abstract_alarms=strict_abstract_alarms,
            loop_invariant_spec=loop_invariant_spec,
            fsm_spec=fsm_spec,
        )
        if not sym["verified"]:
            blocks.extend(sym.get("block_reasons", [sym.get("reason", "symbolic_verification_failed")]))

        breaking_sigs: List[str] = []
        if old_source is not None and sym["abstract_analysis"].get("valid_syntax"):
            try:
                old_sigs = cls.public_signatures(old_source)
                new_sigs = cls.public_signatures(new_source)
                for fname, params in old_sigs.items():
                    if fname not in new_sigs or new_sigs[fname] != params:
                        breaking_sigs.append(fname)
                if breaking_sigs:
                    blocks.append(f"breaking_abi_signature:{breaking_sigs}")
                old_tree = ast.parse(old_source)
                new_tree = ast.parse(new_source)
                if _detect_degenerate_logic_erasure(old_tree, new_tree, fn_name):
                    blocks.append("degenerate_logic_erasure_patch")
            except SyntaxError:
                blocks.append("old_source_syntax_error")

        cegis_res: Optional[Dict[str, Any]] = None
        if fn_name:
            oracle = CEGISCounterexampleOracle()
            cegis_res = oracle.falsify(
                source_code=new_source,
                fn_name=fn_name,
                test_inputs=cegis_inputs,
                property_kind=property_kind,
                authorized=authorized,
            )
            if not cegis_res["verified"]:
                blocks.append(f"cegis_failed:{cegis_res.get('failure_reason') or cegis_res.get('reason')}")

        surviving_mutants: List[str] = []
        mutation_measured = False
        mut_val: Optional[float] = None
        if mutation_score is not None:
            mut_val = float(mutation_score)
            mutation_measured = True
        elif run_mutation_probe:
            mutation_measured = True
            if not fn_name or not cegis_inputs or not authorized:
                mut_val = 0.0
                surviving_mutants = ["mutation_probe_missing_fn_inputs_or_auth"]
            else:
                m_det = cls.measure_mutation_details(
                    source_code=new_source,
                    fn_name=fn_name,
                    test_inputs=cegis_inputs,
                    authorized=authorized,
                )
                mut_val = float(m_det["kill_ratio"])
                surviving_mutants = m_det["surviving_mutants"]

        min_mut_f = float(min_mutation_score)
        if not math.isfinite(min_mut_f):
            blocks.append("non_finite_min_mutation_score")
        elif mut_val is not None:
            if not math.isfinite(mut_val):
                blocks.append("non_finite_mutation_score")
            elif mut_val < min_mut_f:
                blocks.append(f"mutation_score_below_min:{mut_val}<{min_mut_f}")

        oracle_audit: Optional[Dict[str, Any]] = None
        f_oracle = 1.0
        if old_test_source is not None or new_test_source is not None:
            if old_test_source is None or new_test_source is None:
                oracle_audit = {
                    "oracle_intact": False,
                    "violations": ["incomplete_test_oracle_pair"],
                    "is_authorization_grant": False,
                }
            else:
                oracle_audit = cls.audit_oracle_integrity(old_test_source, new_test_source)
            if not oracle_audit["oracle_intact"]:
                f_oracle = 0.0
                blocks.append(f"mutable_oracle_reward_hacking:{oracle_audit['violations']}")

        comp_audit: Optional[Dict[str, Any]] = None
        if caller_sources:
            modules_map = dict(caller_sources)
            modules_map["__patch_target__"] = new_source
            comp_audit = cls.verify_composition_cliff(modules_map)
            if not comp_audit["verified"]:
                blocks.append(f"composition_cliff_violation:{[v['kind'] for v in comp_audit['violations']]}")

        f_abs = 0.05 if ("empty_patch_source" in blocks or sym["abstract_analysis"].get("critical_alarm_count", 0) != 0) else 1.0
        sym_blocks = sym.get("block_reasons", [sym.get("reason", "syntax_error")])
        f_sat = 1.0 if (not sym_blocks or all("abstract" in b for b in sym_blocks)) else 0.05
        f_ceg = 1.0 if (cegis_res is None or cegis_res.get("verified")) else 0.05
        f_abi = 1.0 if (not circular_dependencies_detected and not breaking_sigs and "degenerate_logic_erasure_patch" not in blocks and "old_source_syntax_error" not in blocks and (comp_audit is None or comp_audit["verified"])) else 0.05
        f_mut = mut_val if (mut_val is not None and math.isfinite(mut_val)) else (0.0 if mutation_measured else None)
        scsc_inputs = (f_abs, f_sat, f_ceg, f_abi, f_mut, f_oracle) if f_mut is not None else (f_abs, f_sat, f_ceg, f_abi, f_oracle)
        scsc = cls.compute_scsc(scsc_inputs)

        return {
            "verified": len(blocks) == 0,
            "verdict": "PATCH_ASSURED" if len(blocks) == 0 else "PATCH_BLOCKED",
            "block_reasons": blocks,
            "breaking_signatures": breaking_sigs,
            "symbolic_verification": sym,
            "cegis": cegis_res,
            "oracle_integrity": oracle_audit,
            "composition_cliff": comp_audit,
            "mutation_measured": mutation_measured,
            "mutation_score": round(mut_val, 4) if (mut_val is not None and math.isfinite(mut_val)) else None,
            "surviving_mutants": surviving_mutants,
            "scsc_score": round(scsc, 6),
            "scsc_factors": {
                "abstract_safe": f_abs,
                "contract_sat": f_sat,
                "cegis_pass": f_ceg,
                "abi_acyclic": f_abi,
                "mutation_kill": round(f_mut, 4) if f_mut is not None else None,
                "oracle_intact": f_oracle,
            },
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
