#!/usr/bin/env python3
"""Static AST Hygiene & Invariant Auditor for APEX INFINITY (pure Python stdlib)."""

from __future__ import annotations

import argparse
import ast
import builtins
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import AbstractSet, Any, Dict, List, Optional, Sequence, Set, Tuple

_V_OS_FILENAME_RE = re.compile(r"v\d+_os\.py$")

BUILTIN_NAMES: Set[str] = set(dir(builtins)) | {
    "__name__",
    "__file__",
    "__doc__",
    "__package__",
    "__spec__",
    "__builtins__",
    "__cached__",
    "__all__",
    "__annotations__",
    "__path__",
    "Ellipsis",
    "NotImplemented",
}

SQL_RE = re.compile(
    r"\b(?:SELECT\b.*\bFROM|INSERT\s+INTO|UPDATE\b.*\bSET|DELETE\s+FROM|CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE|PRAGMA\s+table_info)\b",
    re.IGNORECASE | re.DOTALL,
)
HOME_PREFIX_RE = re.compile(r"(?:/" + r"home|/" + r"Users)/([A-Za-z0-9._-]+)")
DB_CALL_NAMES: Set[str] = {"connect", "connect_rw", "connect_ro", "_connect", "_connect_ro", "open_db"}


@dataclass
class AuditFinding:
    file: str
    lineno: int
    category: str
    symbol: str
    message: str
    severity: str = "medium"


def _strip_leading_docstring(body: Sequence[ast.stmt]) -> List[ast.stmt]:
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        return list(body[1:])
    return list(body)


def _extract_target_names(node: ast.AST) -> Set[str]:
    names: Set[str] = set()
    if isinstance(node, ast.Name):
        names.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Starred)):
        for sub in ast.iter_child_nodes(node):
            names.update(_extract_target_names(sub))
    return names


def _extract_pattern_names(pat: ast.AST) -> Set[str]:
    names: Set[str] = set()
    if isinstance(pat, ast.MatchAs) and pat.name:
        names.add(pat.name)
    elif isinstance(pat, ast.MatchStar) and pat.name:
        names.add(pat.name)
    elif isinstance(pat, ast.MatchMapping) and pat.rest:
        names.add(pat.rest)
    for child in ast.iter_child_nodes(pat):
        names.update(_extract_pattern_names(child))
    return names


class _LexicalAnalyzer(ast.NodeVisitor):
    """Detects true undefined Name loads across module/class/function/comprehension scopes."""

    def __init__(self, tree: ast.Module) -> None:
        self.future_annotations = any(
            isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"
            and any(a.name == "annotations" for a in stmt.names)
            for stmt in tree.body
        )
        self.scopes: List[Set[str]] = [set(BUILTIN_NAMES)]
        self.cls_scope_flags: List[bool] = [False]
        self.globals_declared: List[Set[str]] = [set()]
        self.undefined: List[Tuple[int, str]] = []
        self.all_loaded_names: Set[str] = set()
        self.in_type_checking = False

    def _is_bound(self, name: str) -> bool:
        for s in reversed(self.scopes):
            if name in s:
                return True
        return False

    def _bind(self, name: str) -> None:
        if name in self.globals_declared[-1]:
            self.scopes[0].add(name)
        else:
            self.scopes[-1].add(name)

    def _prebind_block(self, stmts: Sequence[ast.stmt]) -> None:
        """Bind definitions visible across statements in module/function scope."""
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                self._bind(st.name)
            elif isinstance(st, ast.Import):
                for a in st.names:
                    self._bind(a.asname or a.name.split(".")[0])
            elif isinstance(st, ast.ImportFrom):
                for a in st.names:
                    if a.name != "*":
                        self._bind(a.asname or a.name)
            elif isinstance(st, ast.Assign):
                for t in st.targets:
                    for nm in _extract_target_names(t):
                        self._bind(nm)
            elif isinstance(st, ast.AnnAssign) and isinstance(st.target, ast.Name):
                self._bind(st.target.id)
            elif isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name):
                self._bind(st.target.id)
            elif isinstance(st, (ast.For, ast.AsyncFor)):
                for nm in _extract_target_names(st.target):
                    self._bind(nm)
                self._prebind_block(st.body)
                self._prebind_block(st.orelse)
            elif isinstance(st, (ast.With, ast.AsyncWith)):
                for item in st.items:
                    if item.optional_vars is not None:
                        for nm in _extract_target_names(item.optional_vars):
                            self._bind(nm)
                self._prebind_block(st.body)
            elif isinstance(st, ast.If):
                is_tc = isinstance(st.test, ast.Name) and st.test.id == "TYPE_CHECKING"
                if not is_tc:
                    self._prebind_block(st.body)
                self._prebind_block(st.orelse)
            elif isinstance(st, ast.Try):
                self._prebind_block(st.body)
                for h in st.handlers:
                    if h.name:
                        self._bind(h.name)
                    self._prebind_block(h.body)
                self._prebind_block(st.orelse)
                self._prebind_block(st.finalbody)
            elif isinstance(st, ast.While):
                self._prebind_block(st.body)
                self._prebind_block(st.orelse)
            elif isinstance(st, ast.Global):
                for nm in st.names:
                    self.globals_declared[-1].add(nm)
                    self.scopes[0].add(nm)
            elif isinstance(st, ast.Nonlocal):
                for nm in st.names:
                    self.scopes[-1].add(nm)

    def visit_Module(self, node: ast.Module) -> None:
        self._prebind_block(node.body)
        # Visit non-def statements first, then functions/classes
        deferred: List[ast.stmt] = []
        for st in node.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for dec in st.decorator_list:
                    self.visit(dec)
                deferred.append(st)
            else:
                self.visit(st)
        for st in deferred:
            self.visit(st)

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        is_tc = isinstance(node.test, ast.Name) and node.test.id == "TYPE_CHECKING"
        if is_tc:
            old = self.in_type_checking
            self.in_type_checking = True
            for st in node.body:
                self._collect_names_for_imports(st)
            self.in_type_checking = old
            for st in node.orelse:
                self.visit(st)
        else:
            for st in node.body:
                self.visit(st)
            for st in node.orelse:
                self.visit(st)

    def visit(self, node: ast.AST) -> Any:
        cls = type(node)
        if cls in _LEX_LEAF_SKIP:
            return None
        handler = _LEX_DISPATCH.get(cls)
        if handler is not None:
            return handler(self, node)
        return self.generic_visit(node)

    def generic_visit(self, node: ast.AST) -> None:
        _AST = ast.AST
        _list = list
        _type = type
        _isinstance = isinstance
        _getattr = getattr
        _visit = self.visit
        _leaf_skip = _LEX_LEAF_SKIP
        for f in _get_ast_fields(_type(node)):
            val = _getattr(node, f, None)
            vt = _type(val)
            if vt is _list:
                for item in val:
                    it = _type(item)
                    if it not in _leaf_skip and _isinstance(item, _AST):
                        _visit(item)
            elif vt not in _leaf_skip and _isinstance(val, _AST):
                _visit(val)

    def _collect_names_for_imports(self, node: ast.AST) -> None:
        _Name = ast.Name
        _AST = ast.AST
        _list = list
        _isinstance = isinstance
        _getattr = getattr
        loaded = self.all_loaded_names
        stack: List[ast.AST] = [node]
        while stack:
            n = stack.pop()
            cls = type(n)
            if cls is _Name:
                loaded.add(n.id)  # type: ignore[attr-defined]
                continue
            for f in _get_fields(cls):
                val = _getattr(n, f, None)
                if _isinstance(val, _list):
                    for item in val:
                        if _isinstance(item, _AST):
                            stack.append(item)
                elif _isinstance(val, _AST):
                    stack.append(val)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.all_loaded_names.add(node.id)
            if not self.in_type_checking and not self._is_bound(node.id):
                self.undefined.append((node.lineno, node.id))
        elif isinstance(node.ctx, (ast.Store, ast.Del)):
            self._bind(node.id)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        if len(self.scopes) > 1:
            # Walrus binds in nearest enclosing non-comprehension scope; binding current/parent safe
            self.scopes[-1].add(node.target.id)
            self.scopes[-2].add(node.target.id)
        else:
            self._bind(node.target.id)

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._bind(node.name)
        for d in node.args.defaults:
            if d is not None:
                self.visit(d)
        for d in node.args.kw_defaults:
            if d is not None:
                self.visit(d)
        if node.returns is not None:
            if self.future_annotations:
                self._collect_names_for_imports(node.returns)
            else:
                self.visit(node.returns)
        all_args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
        if node.args.vararg:
            all_args.append(node.args.vararg)
        if node.args.kwarg:
            all_args.append(node.args.kwarg)
        for a in all_args:
            if a.annotation is not None:
                if self.future_annotations:
                    self._collect_names_for_imports(a.annotation)
                else:
                    self.visit(a.annotation)

        fn_scope = {a.arg for a in all_args}
        self.scopes.append(fn_scope)
        self.cls_scope_flags.append(False)
        self.globals_declared.append(set())
        # Temporarily hide immediately enclosing class-body scopes from method bodies (exact Python closure rule)
        masked_cls: List[Tuple[int, Set[str], bool]] = []
        for idx in range(len(self.scopes) - 2, 0, -1):
            if self.cls_scope_flags[idx]:
                masked_cls.append((idx, self.scopes[idx], True))
                self.scopes[idx] = set()
            else:
                break
        self._prebind_block(node.body)
        deferred: List[ast.stmt] = []
        for st in node.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for dec in st.decorator_list:
                    self.visit(dec)
                deferred.append(st)
            else:
                self.visit(st)
        for st in deferred:
            self.visit(st)
        for idx, saved_set, _ in masked_cls:
            self.scopes[idx] = saved_set
        self.scopes.pop()
        self.cls_scope_flags.pop()
        self.globals_declared.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._bind(node.name)
        for dec in node.decorator_list:
            self.visit(dec)
        for b in node.bases:
            self.visit(b)
        for kw in node.keywords:
            self.visit(kw.value)
        cls_scope: Set[str] = set()
        self.scopes.append(cls_scope)
        self.cls_scope_flags.append(True)
        self.globals_declared.append(set())
        self._prebind_block(node.body)
        for st in node.body:
            self.visit(st)
        self.scopes.pop()
        self.cls_scope_flags.pop()
        self.globals_declared.pop()

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for d in node.args.defaults:
            if d is not None:
                self.visit(d)
        for d in node.args.kw_defaults:
            if d is not None:
                self.visit(d)
        all_args = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
        if node.args.vararg:
            all_args.append(node.args.vararg)
        if node.args.kwarg:
            all_args.append(node.args.kwarg)
        self.scopes.append({a.arg for a in all_args})
        self.cls_scope_flags.append(False)
        self.globals_declared.append(set())
        self.visit(node.body)
        self.scopes.pop()
        self.cls_scope_flags.pop()
        self.globals_declared.pop()

    def _visit_comp(self, generators: Sequence[ast.comprehension], exprs: Sequence[ast.AST]) -> None:
        self.scopes.append(set())
        self.cls_scope_flags.append(False)
        self.globals_declared.append(set())
        for idx, gen in enumerate(generators):
            if idx == 0:
                # First iter evaluates in outer scope
                outer = self.scopes.pop()
                outer_c = self.cls_scope_flags.pop()
                outer_g = self.globals_declared.pop()
                self.visit(gen.iter)
                self.scopes.append(outer)
                self.cls_scope_flags.append(outer_c)
                self.globals_declared.append(outer_g)
            else:
                self.visit(gen.iter)
            for nm in _extract_target_names(gen.target):
                self.scopes[-1].add(nm)
            for cond in gen.ifs:
                self.visit(cond)
        for e in exprs:
            self.visit(e)
        self.scopes.pop()
        self.cls_scope_flags.pop()
        self.globals_declared.pop()

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comp(node.generators, [node.elt])

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comp(node.generators, [node.elt])

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comp(node.generators, [node.elt])

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comp(node.generators, [node.key, node.value])

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if isinstance(node.target, ast.Name):
            if self.future_annotations:
                self._collect_names_for_imports(node.annotation)
            else:
                self.visit(node.annotation)
            if node.value is not None:
                self.visit(node.value)
            if node.value is not None or isinstance(node.target.ctx, ast.Store):
                self._bind(node.target.id)
        else:
            self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is not None:
            self.visit(node.type)
        if node.name:
            self._bind(node.name)
        for st in node.body:
            self.visit(st)

    def visit_Match(self, node: ast.Match) -> None:
        self.visit(node.subject)
        for case in node.cases:
            for nm in _extract_pattern_names(case.pattern):
                self._bind(nm)
            if case.guard is not None:
                self.visit(case.guard)
            for st in case.body:
                self.visit(st)

    _DISPATCH: Dict[type, Any] = {}


_LEX_DISPATCH: Dict[type, Any] = {
    ast.Module: _LexicalAnalyzer.visit_Module,
    ast.If: _LexicalAnalyzer.visit_If,
    ast.Name: _LexicalAnalyzer.visit_Name,
    ast.NamedExpr: _LexicalAnalyzer.visit_NamedExpr,
    ast.FunctionDef: _LexicalAnalyzer.visit_FunctionDef,
    ast.AsyncFunctionDef: _LexicalAnalyzer.visit_AsyncFunctionDef,
    ast.ClassDef: _LexicalAnalyzer.visit_ClassDef,
    ast.Lambda: _LexicalAnalyzer.visit_Lambda,
    ast.ListComp: _LexicalAnalyzer.visit_ListComp,
    ast.SetComp: _LexicalAnalyzer.visit_SetComp,
    ast.GeneratorExp: _LexicalAnalyzer.visit_GeneratorExp,
    ast.DictComp: _LexicalAnalyzer.visit_DictComp,
    ast.AnnAssign: _LexicalAnalyzer.visit_AnnAssign,
    ast.ExceptHandler: _LexicalAnalyzer.visit_ExceptHandler,
    ast.Match: _LexicalAnalyzer.visit_Match,
}
_LexicalAnalyzer._DISPATCH = _LEX_DISPATCH

_LEX_LEAF_SKIP = frozenset({
    ast.Constant, ast.Load, ast.Store, ast.Del,
    ast.Pass, ast.Break, ast.Continue,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.LShift, ast.RShift, ast.BitOr, ast.BitXor, ast.BitAnd, ast.MatMult,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot, ast.In, ast.NotIn,
    ast.And, ast.Or, ast.Invert, ast.Not, ast.UAdd, ast.USub,
    str, int, float, bool, bytes, type(None),
})

_NON_CHILD_FIELDS = frozenset({
    "ctx", "kind", "type_comment", "id", "attr", "arg", "asname", "name", "names",
    "module", "level", "is_async", "conversion", "simple", "lineno", "col_offset",
    "end_lineno", "end_col_offset", "value_type",
})

_RAW_FIELDS_CACHE: Dict[type, Tuple[str, ...]] = {}
_AST_ONLY_FIELDS_CACHE: Dict[type, Tuple[str, ...]] = {}


def _get_fields(cls: type) -> Tuple[str, ...]:
    cached = _RAW_FIELDS_CACHE.get(cls)
    if cached is not None:
        return cached
    fields = getattr(cls, "_fields", ())
    _RAW_FIELDS_CACHE[cls] = fields
    return fields


def _get_ast_fields(cls: type) -> Tuple[str, ...]:
    cached = _AST_ONLY_FIELDS_CACHE.get(cls)
    if cached is not None:
        return cached
    raw = _get_fields(cls)
    kept = tuple(f for f in raw if f not in _NON_CHILD_FIELDS)
    _AST_ONLY_FIELDS_CACHE[cls] = kept
    return kept


_DB_NON_CONNECT_NAMES: Set[str] = DB_CALL_NAMES - {"connect"}
_CLOSING_CTX_NAMES: Set[str] = {"closing_conn", "closing_ro", "closing_rw", "closing", "open_db"}
_NON_AUTH_NAME_PREFIXES: Tuple[str, ...] = (
    "orchestrate_",
    "execute_",
    "synthesize_and_certify",
    "merge_and_certify",
)
_AST_FIELDS_CACHE: Dict[type, Tuple[Tuple[str, ...], bool, str]] = {}


def _get_norm_fields(cls: type) -> Tuple[Tuple[str, ...], bool, str]:
    cached = _AST_FIELDS_CACHE.get(cls)
    if cached is not None:
        return cached
    raw_fields = getattr(cls, "_fields", ())
    has_ctx = "ctx" in raw_fields
    kept = tuple(f for f in raw_fields if f not in ("ctx", "type_comment"))
    cached = (kept, has_ctx, cls.__name__)
    _AST_FIELDS_CACHE[cls] = cached
    return cached


def _normalize_fn_ast(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> Tuple[str, int]:
    """Produce an alpha-invariant structural fingerprint of a function body."""
    args = fn.args
    param_names = [a.arg for a in args.posonlyargs]
    param_names.extend(a.arg for a in args.args)
    param_names.extend(a.arg for a in args.kwonlyargs)
    if args.vararg:
        param_names.append(args.vararg.arg)
    if args.kwarg:
        param_names.append(args.kwarg.arg)
    vmap: Dict[str, str] = {nm: f"p{idx}" for idx, nm in enumerate(param_names)}
    counter = [0]
    node_count = [0]
    _builtins = BUILTIN_NAMES
    _AST = ast.AST
    _Name = ast.Name
    _Constant = ast.Constant
    _isinstance = isinstance
    _getattr = getattr
    _list = list
    _cache = _AST_FIELDS_CACHE

    def norm(node: ast.AST) -> str:
        node_count[0] += 1
        cls = type(node)
        if cls is _Name:
            if node.ctx is not None:  # type: ignore[attr-defined]
                node_count[0] += 1
            nid = node.id  # type: ignore[attr-defined]
            if nid in _builtins:
                return f"B:{nid}"
            vn = vmap.get(nid)
            if vn is None:
                vn = f"v{counter[0]}"
                vmap[nid] = vn
                counter[0] += 1
            return f"N:{vn}"
        if cls is _Constant:
            val = node.value  # type: ignore[attr-defined]
            return f"C:{type(val).__name__}:{val!r}"
        meta = _cache.get(cls)
        if meta is None:
            meta = _get_norm_fields(cls)
        fields, has_ctx, cls_name = meta
        if has_ctx and _isinstance(_getattr(node, "ctx", None), _AST):
            node_count[0] += 1
        parts = [cls_name]
        for field in fields:
            val = _getattr(node, field, None)
            if _isinstance(val, _list):
                items: List[str] = []
                for x in val:
                    items.append(norm(x) if _isinstance(x, _AST) else repr(x))
                parts.append(field + "=[" + ",".join(items) + "]")
            elif _isinstance(val, _AST):
                parts.append(field + "=" + norm(val))
            else:
                parts.append(field + "=" + repr(val))
        return "(" + " ".join(parts) + ")"

    body = _strip_leading_docstring(fn.body)
    sig = "|".join([norm(s) for s in body])
    return hashlib.sha256(sig.encode("utf-8")).hexdigest(), node_count[0]


def _ast_has_substr_name(node: ast.AST, substr: str) -> bool:
    stack: List[ast.AST] = [node]
    while stack:
        n = stack.pop()
        if isinstance(n, ast.Name) and substr in n.id:
            return True
        if isinstance(n, ast.Attribute) and substr in n.attr:
            return True
        stack.extend(ast.iter_child_nodes(n))
    return False


def _db_call_name(
    call: ast.Call,
    sqlite_mods: AbstractSet[str] = frozenset({"sqlite3"}),
    connect_aliases: AbstractSet[str] = frozenset(),
) -> Optional[str]:
    f = call.func
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in sqlite_mods and f.attr == "connect":
        return "sqlite3.connect"
    if isinstance(f, ast.Name) and (f.id in connect_aliases or (f.id in _DB_NON_CONNECT_NAMES)):
        return f.id
    if isinstance(f, ast.Attribute) and f.attr in _DB_NON_CONNECT_NAMES:
        return f.attr
    return None


def _is_closing_ctx_expr(expr: ast.AST) -> bool:
    """Return True if a `with` expression wraps its handle in a closing context manager."""
    if not isinstance(expr, ast.Call):
        return False
    f = expr.func
    if isinstance(f, ast.Name):
        return f.id in _CLOSING_CTX_NAMES
    if isinstance(f, ast.Attribute):
        return f.attr in _CLOSING_CTX_NAMES
    return False


def _closed_var_names(stmts: Sequence[ast.stmt]) -> Set[str]:
    """Return local variable names explicitly closed via `<var>.close()` inside stmts."""
    closed: Set[str] = set()
    stack: List[ast.AST] = list(stmts)
    while stack:
        n = stack.pop()
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "close"
            and isinstance(n.func.value, ast.Name)
        ):
            closed.add(n.func.value.id)
        stack.extend(ast.iter_child_nodes(n))
    return closed


def _check_unclosed_db_in_func(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_file: str,
    sqlite_mods: AbstractSet[str] = frozenset({"sqlite3"}),
    connect_aliases: AbstractSet[str] = frozenset(),
) -> List[AuditFinding]:
    """Verify sqlite3 connection calls in function are with-managed, try/finally closed per-var, or returned directly."""
    findings: List[AuditFinding] = []
    # Exempt contextmanager factories and thin connect helper wrappers
    for dec in fn.decorator_list:
        if _ast_has_substr_name(dec, "contextmanager"):
            d_str = ast.unparse(dec) if hasattr(ast, "unparse") else "contextmanager"
            if "contextmanager" in d_str:
                return findings
    if fn.name in (DB_CALL_NAMES | {"closing_conn", "closing_ro", "closing_rw", "__enter__"}):
        return findings

    safe_calls: Set[int] = set()
    db_calls: List[Tuple[ast.Call, str]] = []
    _AST = ast.AST
    _Call = ast.Call
    _With = ast.With
    _AsyncWith = ast.AsyncWith
    _Return = ast.Return
    _Try = ast.Try
    _Assign = ast.Assign
    _Name = ast.Name
    _stmt = ast.stmt

    def visit_stmts(stmts: Sequence[ast.stmt], in_closing_ctx: bool) -> None:
        n = len(stmts)
        for idx in range(n):
            st = stmts[idx]
            if (
                idx + 1 < n
                and isinstance(st, _Assign)
                and len(st.targets) == 1
                and isinstance(st.targets[0], _Name)
                and isinstance(st.value, _Call)
                and _db_call_name(st.value, sqlite_mods, connect_aliases) is not None
            ):
                nxt = stmts[idx + 1]
                if isinstance(nxt, _Try) and nxt.finalbody:
                    if st.targets[0].id in _closed_var_names(nxt.finalbody):
                        safe_calls.add(id(st.value))
            visit(st, in_closing_ctx)

    def visit(node: ast.AST, in_closing_ctx: bool = False) -> None:
        if isinstance(node, _Call):
            if in_closing_ctx:
                safe_calls.add(id(node))
            else:
                nm = _db_call_name(node, sqlite_mods, connect_aliases)
                if nm is not None:
                    db_calls.append((node, nm))
            visit(node.func, in_closing_ctx)
            for arg in node.args:
                visit(arg, in_closing_ctx)
            for kw in node.keywords:
                visit(kw.value, in_closing_ctx)
            return

        if isinstance(node, (_With, _AsyncWith)):
            for item in node.items:
                visit(item.context_expr, in_closing_ctx or _is_closing_ctx_expr(item.context_expr))
                if item.optional_vars is not None:
                    visit(item.optional_vars, in_closing_ctx)
            visit_stmts(node.body, in_closing_ctx)
            return

        if isinstance(node, _Return):
            if node.value is not None:
                if isinstance(node.value, _Call):
                    safe_calls.add(id(node.value))
                visit(node.value, in_closing_ctx)
            return

        if isinstance(node, _Try):
            if node.finalbody:
                closed_vars = _closed_var_names(node.finalbody)
                if closed_vars:
                    for sub in node.body:
                        if (
                            isinstance(sub, _Assign)
                            and len(sub.targets) == 1
                            and isinstance(sub.targets[0], _Name)
                            and sub.targets[0].id in closed_vars
                            and isinstance(sub.value, _Call)
                            and _db_call_name(sub.value, sqlite_mods, connect_aliases) is not None
                        ):
                            safe_calls.add(id(sub.value))
            visit_stmts(node.body, in_closing_ctx)
            for h in node.handlers:
                if h.type is not None:
                    visit(h.type, in_closing_ctx)
                visit_stmts(h.body, in_closing_ctx)
            visit_stmts(node.orelse, in_closing_ctx)
            visit_stmts(node.finalbody, in_closing_ctx)
            return

        for f in node._fields:
            val = getattr(node, f, None)
            if isinstance(val, list):
                if val and isinstance(val[0], _stmt):
                    visit_stmts(val, in_closing_ctx)
                else:
                    for item in val:
                        if isinstance(item, _AST):
                            visit(item, in_closing_ctx)
            elif isinstance(val, _AST):
                visit(val, in_closing_ctx)

    visit(fn, False)

    for call_node, nm in db_calls:
        if id(call_node) not in safe_calls:
            findings.append(
                AuditFinding(
                    file=rel_file,
                    lineno=call_node.lineno,
                    category="unclosed_db_handle",
                    symbol=f"{fn.name}:{nm}",
                    message=f"{nm} without context manager or try/finally close() in {fn.name}",
                    severity="high",
                )
            )
    return findings


def _tarjan_scc(graph: Dict[str, Set[str]]) -> List[List[str]]:
    idx_counter = [0]
    indices: Dict[str, int] = {}
    lowlink: Dict[str, int] = {}
    stack: List[str] = []
    on_stack: Set[str] = set()
    sccs: List[List[str]] = []

    def strongconnect(v: str) -> None:
        indices[v] = lowlink[v] = idx_counter[0]
        idx_counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(graph.get(v, ())):
            if w not in graph:
                continue
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])
        if lowlink[v] == indices[v]:
            comp: List[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1 or (len(comp) == 1 and comp[0] in graph.get(comp[0], ())):
                sccs.append(sorted(comp))

    for m in sorted(graph):
        if m not in indices:
            strongconnect(m)
    return sccs


def _extract_broad_except_name(t_node: ast.AST) -> Optional[str]:
    if isinstance(t_node, ast.Name) and t_node.id in ("Exception", "BaseException"):
        return t_node.id
    if isinstance(t_node, ast.Attribute) and t_node.attr in ("Exception", "BaseException"):
        return t_node.attr
    if isinstance(t_node, ast.Tuple):
        for elt in t_node.elts:
            found = _extract_broad_except_name(elt)
            if found is not None:
                return found
    return None


def _dotted_module_name(path: Path, rel_base: Path) -> str:
    rel = path.relative_to(rel_base).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


_IMPORT_LINE_START_RE = re.compile(r"^(?:import|from)\s")
_IDENT_OR_DOTTED_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*$")
_FROM_IMPORT_RE = re.compile(r"^from\s+(\.*[A-Za-z_][A-Za-z0-9_.]*|\.+)\s+import\s+(.+)$", re.DOTALL)
_COMMENT_LINE_RE = re.compile(r"#[^\n]*")


_STATE_TOK_RE = re.compile(r'"""|\'\'\'|[()\[\]{}"\'#]')


def _scan_line_syntax_state(line: str, in_triple: Optional[str], paren_depth: int) -> Tuple[Optional[str], int, bool]:
    """Update triple-quote and paren depth across a single Python source line using regex token jumps."""
    if in_triple is not None:
        pos = 0
        while True:
            idx = line.find(in_triple, pos)
            if idx == -1:
                return in_triple, paren_depth, False
            # Count preceding backslashes to ignore escaped quotes
            bs = 0
            k = idx - 1
            while k >= 0 and line[k] == "\\":
                bs += 1
                k -= 1
            if bs % 2 == 1:
                pos = idx + 1
                continue
            return _scan_line_syntax_state(line[idx + 3:], None, paren_depth)

    pos = 0
    search = _STATE_TOK_RE.search
    while True:
        m = search(line, pos)
        if m is None:
            return None, paren_depth, line.rstrip("\r\n").endswith("\\")
        tok = m.group(0)
        idx = m.start()
        if tok == "#":
            return None, paren_depth, False
        if tok in ('"""', "'''"):
            end_pos = idx + 3
            return _scan_line_syntax_state(line[end_pos:], tok, paren_depth)
        if tok in ('"', "'"):
            p = idx + 1
            n = len(line)
            while p < n:
                nxt = line.find(tok, p)
                if nxt == -1:
                    return None, paren_depth, line.rstrip("\r\n").endswith("\\")
                bs = 0
                k = nxt - 1
                while k >= 0 and line[k] == "\\":
                    bs += 1
                    k -= 1
                if bs % 2 == 0:
                    pos = nxt + 1
                    break
                p = nxt + 1
            else:
                return None, paren_depth, line.rstrip("\r\n").endswith("\\")
            continue
        if tok in ("(", "[", "{"):
            paren_depth += 1
        elif paren_depth > 0:
            paren_depth -= 1
        pos = idx + 1


def _extract_top_level_imports_fast(src: str, mod_name: str, is_pkg_init: bool) -> Optional[Set[str]]:
    """Extract top-level (non-function-body) imports without full AST parsing; returns None to fall back on ast.parse."""
    deps: Set[str] = set()
    pkg_parts = mod_name.split(".") if is_pkg_init else mod_name.split(".")[:-1]
    lines = src.splitlines()
    n_lines = len(lines)
    in_triple: Optional[str] = None
    paren_depth = 0
    def_indent: Optional[int] = None
    idx = 0

    def _add_target(target: str, names_raw: str) -> bool:
        deps.add(target)
        for item in names_raw.split(","):
            tok = item.strip()
            if not tok:
                continue
            if " as " in tok:
                tok = tok.split(" as ", 1)[0].strip()
            if tok == "*":
                continue
            if not _IDENT_OR_DOTTED_RE.match(tok):
                return False
            deps.add(f"{target}.{tok}")
        return True

    def _add_import_stmt(stmt_txt: str) -> bool:
        cleaned = _COMMENT_LINE_RE.sub("", stmt_txt).replace("\\\n", " ").replace("(", " ").replace(")", " ").strip()
        if cleaned.startswith("import "):
            rest = cleaned[7:].strip()
            for item in rest.split(","):
                tok = item.strip()
                if not tok:
                    continue
                if " as " in tok:
                    tok = tok.split(" as ", 1)[0].strip()
                if not _IDENT_OR_DOTTED_RE.match(tok):
                    return False
                deps.add(tok)
            return True
        m = _FROM_IMPORT_RE.match(cleaned)
        if not m:
            return False
        raw_mod, names_raw = m.group(1), m.group(2)
        level = len(raw_mod) - len(raw_mod.lstrip("."))
        mod = raw_mod[level:] or None
        if level == 0:
            if not mod:
                return False
            return _add_target(mod, names_raw)
        up = level - 1
        if up <= len(pkg_parts):
            base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else pkg_parts
            base = ".".join(base_parts)
            target = f"{base}.{mod}" if (base and mod) else (mod or base)
            if target:
                return _add_target(target, names_raw)
        return True

    while idx < n_lines:
        line = lines[idx]
        if in_triple is not None:
            in_triple, paren_depth, _ = _scan_line_syntax_state(line, in_triple, paren_depth)
            idx += 1
            continue
        stripped = line.lstrip(" \t")
        if not stripped or stripped[0] == "#":
            idx += 1
            continue
        if paren_depth == 0:
            indent = len(line) - len(stripped)
            if def_indent is not None:
                if indent <= def_indent:
                    def_indent = None
                else:
                    in_triple, paren_depth, _ = _scan_line_syntax_state(line, in_triple, paren_depth)
                    idx += 1
                    continue
            if stripped.startswith(("def ", "async def ")):
                # Gather header to handle multi-line signatures
                in_triple, paren_depth, has_bs = _scan_line_syntax_state(stripped, None, 0)
                idx += 1
                while idx < n_lines and (paren_depth > 0 or has_bs or in_triple is not None):
                    in_triple, paren_depth, has_bs = _scan_line_syntax_state(lines[idx], in_triple, paren_depth)
                    idx += 1
                def_indent = indent
                continue
            if _IMPORT_LINE_START_RE.match(stripped):
                buf = [stripped]
                in_triple, paren_depth, has_bs = _scan_line_syntax_state(stripped, None, 0)
                idx += 1
                while idx < n_lines and (paren_depth > 0 or has_bs or in_triple is not None):
                    nxt = lines[idx]
                    buf.append(nxt)
                    in_triple, paren_depth, has_bs = _scan_line_syntax_state(nxt, in_triple, paren_depth)
                    idx += 1
                stmt_txt = "\n".join(buf)
                # Fast-path simple single-line imports without ast.parse
                if ";" in stmt_txt or not _add_import_stmt(stmt_txt):
                    return None
                continue
            # Single-line compound stmt with inline import (e.g. `if cond: import x`)
            if "import" in stripped and ":" in stripped:
                return None
        in_triple, paren_depth, _ = _scan_line_syntax_state(line, in_triple, paren_depth)
        idx += 1
    return deps


def audit_cycles_only(target_dir: Path) -> Dict[str, Any]:
    """Collect top-level dotted module imports and detect circular import SCCs via Tarjan's algorithm."""
    target = target_dir.resolve()
    if target.is_file():
        py_files = [target]
        rel_base = target.parent
    else:
        py_files = sorted(
            p for p in target.rglob("*.py")
            if "__pycache__" not in p.parts and ".git" not in p.parts
        )
        rel_base = target

    mod_map: Dict[str, Path] = {}
    file_mods: List[Tuple[Path, str]] = []
    for p in py_files:
        m = _dotted_module_name(p, rel_base)
        if m:
            mod_map[m] = p
            file_mods.append((p, m))

    raw_mod_deps: Dict[str, Set[str]] = {}
    for p, mod_name in file_mods:
        src = p.read_text(encoding="utf-8", errors="replace")
        if "import" not in src:
            raw_mod_deps[mod_name] = set()
            continue
        fast_deps = _extract_top_level_imports_fast(src, mod_name, p.name == "__init__.py")
        if fast_deps is not None:
            raw_mod_deps[mod_name] = fast_deps
            continue
        try:
            tree = ast.parse(src, str(p))
        except SyntaxError:
            continue
        raw_mod_deps[mod_name] = _collect_top_level_imports(tree, mod_name, p.name == "__init__.py")

    resolved_graph: Dict[str, Set[str]] = {
        m: {dep for dep in deps if dep in mod_map and dep != m}
        for m, deps in sorted(raw_mod_deps.items())
    }
    cycles = _tarjan_scc(resolved_graph)
    return {
        "ok": not cycles,
        "files_scanned": len(py_files),
        "tarjan_scc_cycles": cycles,
        "is_authorization_grant": False,
    }


def _collect_top_level_imports(tree: ast.AST, mod_name: str, is_pkg_init: bool) -> Set[str]:
    """Collect module-load import targets (outside function/method bodies)."""
    deps: Set[str] = set()
    _FunctionDef = ast.FunctionDef
    _AsyncFunctionDef = ast.AsyncFunctionDef
    _Import = ast.Import
    _ImportFrom = ast.ImportFrom
    _AST = ast.AST
    _list = list
    pkg_parts = mod_name.split(".") if is_pkg_init else mod_name.split(".")[:-1]

    stack: List[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, (_FunctionDef, _AsyncFunctionDef)):
            continue
        if isinstance(node, _Import):
            for a in node.names:
                deps.add(a.name)
            continue
        if isinstance(node, _ImportFrom):
            if node.level == 0 and node.module:
                deps.add(node.module)
                for a in node.names:
                    if a.name != "*":
                        deps.add(f"{node.module}.{a.name}")
            elif node.level >= 1:
                up = node.level - 1
                if up <= len(pkg_parts):
                    base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else pkg_parts
                    base = ".".join(base_parts)
                    target = f"{base}.{node.module}" if (base and node.module) else (node.module or base)
                    if target:
                        deps.add(target)
                        for a in node.names:
                            if a.name != "*":
                                deps.add(f"{target}.{a.name}")
            continue
        for f in node._fields:
            val = getattr(node, f, None)
            if isinstance(val, _list):
                for item in val:
                    if isinstance(item, _AST):
                        stack.append(item)
            elif isinstance(val, _AST):
                stack.append(val)
    return deps


def audit_directory(target_dir: Path, *, check_cycles: bool = True) -> Dict[str, Any]:
    target = target_dir.resolve()
    if target.is_file():
        py_files = [target]
        rel_base = target.parent
    else:
        py_files = sorted(
            p for p in target.rglob("*.py")
            if "__pycache__" not in p.parts and ".git" not in p.parts
        )
        rel_base = target

    findings: List[AuditFinding] = []
    loaded_names_by_file: Dict[Path, Set[str]] = {}
    attr_refs_by_file: Dict[Path, Set[str]] = {}
    private_fn_defs: List[Tuple[Path, str, int, str]] = []
    imported_symbols_global: Set[str] = set()
    helper_hashes: Dict[str, List[Tuple[str, int, str]]] = defaultdict(list)

    mod_map: Dict[str, Path] = {}
    file_mod_names: Dict[Path, str] = {}
    for p in py_files:
        m = _dotted_module_name(p, rel_base)
        if m:
            mod_map[m] = p
            file_mod_names[p] = m
    raw_mod_deps: Dict[str, Set[str]] = {}

    _AST = ast.AST
    _Name = ast.Name
    _Load = ast.Load
    _Attribute = ast.Attribute
    _Import = ast.Import
    _ImportFrom = ast.ImportFrom
    _FunctionDef = ast.FunctionDef
    _AsyncFunctionDef = ast.AsyncFunctionDef
    _ExceptHandler = ast.ExceptHandler
    _JoinedStr = ast.JoinedStr
    _Constant = ast.Constant
    _Dict = ast.Dict
    _list = list
    _str = str
    _getattr = getattr
    _isinstance = isinstance
    _home_re = HOME_PREFIX_RE
    _sql_re = SQL_RE
    _non_auth_prefixes = _NON_AUTH_NAME_PREFIXES

    for p in py_files:
        rel = str(p.relative_to(rel_base))
        src = p.read_text(encoding="utf-8", errors="replace")
        lines = src.splitlines()
        try:
            tree = ast.parse(src, str(p))
        except SyntaxError as exc:
            findings.append(AuditFinding(rel, exc.lineno or 1, "syntax_error", p.name, str(exc), "critical"))
            continue

        # 1. Undefined names
        lex = _LexicalAnalyzer(tree)
        lex.visit(tree)
        seen_undef: Set[Tuple[int, str]] = set()
        for ln, sym in lex.undefined:
            if (ln, sym) not in seen_undef:
                seen_undef.add((ln, sym))
                findings.append(AuditFinding(rel, ln, "undefined_names", sym, f"Undefined name '{sym}'", "high"))

        # Single consolidated DFS pass per file for imports, aliases, refs, functions, excepts, f-strings, home leaks, non-auth grants, and cycle deps
        is_init = p.name == "__init__.py"
        is_test_file = p.name.startswith("test_")
        check_non_auth = p.name == "coordinator.py" or bool(_V_OS_FILENAME_RE.match(p.name)) or "facade" in p.name
        mod_name = file_mod_names.get(p, "")
        collect_deps = check_cycles and bool(mod_name)
        pkg_parts = (mod_name.split(".") if is_init else mod_name.split(".")[:-1]) if collect_deps else []
        file_deps: Set[str] = set()

        sqlite_mods: Set[str] = {"sqlite3"}
        connect_aliases: Set[str] = set()
        loaded_names: Set[str] = set(lex.all_loaded_names)
        attr_names: Set[str] = set()
        funcs_info: List[Tuple[ast.FunctionDef | ast.AsyncFunctionDef, Set[str]]] = []

        fn_loaded_stack: List[Set[str]] = []
        fn_auth_stack: List[List[bool]] = []  # [has_auth_key, has_dict]
        in_func_depth = 0
        non_auth_candidates: List[Tuple[int, str]] = []

        def _walk_file(node: ast.AST) -> None:
            nonlocal in_func_depth
            cls = type(node)
            if cls is _Name:
                if _isinstance(node.ctx, _Load):  # type: ignore[attr-defined]
                    nid = node.id  # type: ignore[attr-defined]
                    loaded_names.add(nid)
                    if fn_loaded_stack:
                        fn_loaded_stack[-1].add(nid)
                return
            if cls is _Attribute:
                attr_names.add(node.attr)  # type: ignore[attr-defined]
                _walk_file(node.value)  # type: ignore[attr-defined]
                return
            if cls is _Constant:
                val = node.value  # type: ignore[attr-defined]
                if _isinstance(val, _str):
                    if "/home" in val or "/Users" in val:
                        m = _home_re.search(val)
                        if m:
                            findings.append(
                                AuditFinding(rel, node.lineno, "host_path_leak", m.group(0), "Hardcoded home directory literal", "critical")  # type: ignore[attr-defined]
                            )
                    if check_non_auth and fn_auth_stack and val == "is_authorization_grant":
                        fn_auth_stack[-1][0] = True
                return
            if cls is _Import:
                for a in node.names:  # type: ignore[attr-defined]
                    if a.name in ("sqlite3", "_sqlite3"):
                        sqlite_mods.add(a.asname or a.name)
                    if collect_deps and in_func_depth == 0:
                        file_deps.add(a.name)
                return
            if cls is _ImportFrom:
                mod = node.module  # type: ignore[attr-defined]
                level = node.level  # type: ignore[attr-defined]
                is_sqlite_from = mod in ("sqlite3", "_sqlite3")
                for a in node.names:  # type: ignore[attr-defined]
                    imported_symbols_global.add(a.name)
                    if is_sqlite_from and a.name == "connect":
                        connect_aliases.add(a.asname or a.name)
                if collect_deps and in_func_depth == 0:
                    if level == 0 and mod:
                        file_deps.add(mod)
                        for a in node.names:  # type: ignore[attr-defined]
                            if a.name != "*":
                                file_deps.add(f"{mod}.{a.name}")
                    elif level >= 1:
                        up = level - 1
                        if up <= len(pkg_parts):
                            base_parts = pkg_parts[: len(pkg_parts) - up] if up > 0 else pkg_parts
                            base = ".".join(base_parts)
                            tgt = f"{base}.{mod}" if (base and mod) else (mod or base)
                            if tgt:
                                file_deps.add(tgt)
                                for a in node.names:  # type: ignore[attr-defined]
                                    if a.name != "*":
                                        file_deps.add(f"{tgt}.{a.name}")
                return
            if cls is _ExceptHandler:
                line_txt = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""  # type: ignore[attr-defined]
                if "# noqa: broad-except" not in line_txt:
                    etype = node.type  # type: ignore[attr-defined]
                    if etype is None:
                        findings.append(
                            AuditFinding(rel, node.lineno, "broad_except", "except:", "Bare except handler", "high")  # type: ignore[attr-defined]
                        )
                    else:
                        broad_nm = _extract_broad_except_name(etype)
                        if broad_nm is not None:
                            findings.append(
                                AuditFinding(rel, node.lineno, "broad_except", f"except {broad_nm}", f"Broad except {broad_nm}", "medium")  # type: ignore[attr-defined]
                            )
            elif cls is _JoinedStr:
                txt = "".join(
                    v.value if _isinstance(v, _Constant) and _isinstance(v.value, _str) else " {} "
                    for v in node.values  # type: ignore[attr-defined]
                )
                if _sql_re.search(txt):
                    findings.append(
                        AuditFinding(rel, node.lineno, "unsafe_fstring_sql", "f-string SQL", txt.strip()[:80], "high")  # type: ignore[attr-defined]
                    )
            elif cls is _Dict and check_non_auth and fn_auth_stack:
                fn_auth_stack[-1][1] = True
            elif cls is _FunctionDef or cls is _AsyncFunctionDef:
                in_func_depth += 1
                fn_set: Set[str] = set()
                fn_loaded_stack.append(fn_set)
                if check_non_auth:
                    fn_auth_stack.append([False, False])
                for f in _get_fields(cls):
                    val = _getattr(node, f, None)
                    if _isinstance(val, _list):
                        for item in val:
                            if _isinstance(item, _AST):
                                _walk_file(item)
                    elif _isinstance(val, _AST):
                        _walk_file(val)
                fn_loaded_stack.pop()
                if fn_loaded_stack:
                    fn_loaded_stack[-1].update(fn_set)
                if check_non_auth:
                    has_auth, has_dict = fn_auth_stack.pop()
                    if fn_auth_stack:
                        if has_auth:
                            fn_auth_stack[-1][0] = True
                        if has_dict:
                            fn_auth_stack[-1][1] = True
                    if (
                        cls is _FunctionDef
                        and node.name.startswith(_non_auth_prefixes)  # type: ignore[attr-defined]
                        and not has_auth
                        and has_dict
                    ):
                        non_auth_candidates.append((node.lineno, node.name))  # type: ignore[attr-defined]
                in_func_depth -= 1
                funcs_info.append((node, fn_set))  # type: ignore[arg-type]
                return

            fields = _AST_ONLY_FIELDS_CACHE.get(cls)
            if fields is None:
                fields = _get_ast_fields(cls)
            for f in fields:
                val = _getattr(node, f, None)
                vt = type(val)
                if vt is _list:
                    for item in val:
                        icls = type(item)
                        if icls is _Name:
                            if _isinstance(item.ctx, _Load):
                                nid = item.id
                                loaded_names.add(nid)
                                if fn_loaded_stack:
                                    fn_loaded_stack[-1].add(nid)
                        elif icls is _Constant:
                            cval = item.value
                            if _isinstance(cval, _str):
                                if "/home" in cval or "/Users" in cval:
                                    m = _home_re.search(cval)
                                    if m:
                                        findings.append(
                                            AuditFinding(rel, item.lineno, "host_path_leak", m.group(0), "Hardcoded home directory literal", "critical")
                                        )
                                if check_non_auth and fn_auth_stack and cval == "is_authorization_grant":
                                    fn_auth_stack[-1][0] = True
                        elif icls not in _LEX_LEAF_SKIP and _isinstance(item, _AST):
                            _walk_file(item)
                elif vt is _Name:
                    if _isinstance(val.ctx, _Load):
                        nid = val.id
                        loaded_names.add(nid)
                        if fn_loaded_stack:
                            fn_loaded_stack[-1].add(nid)
                elif vt is _Constant:
                    cval = val.value
                    if _isinstance(cval, _str):
                        if "/home" in cval or "/Users" in cval:
                            m = _home_re.search(cval)
                            if m:
                                findings.append(
                                    AuditFinding(rel, val.lineno, "host_path_leak", m.group(0), "Hardcoded home directory literal", "critical")
                                )
                        if check_non_auth and fn_auth_stack and cval == "is_authorization_grant":
                            fn_auth_stack[-1][0] = True
                elif vt not in _LEX_LEAF_SKIP and _isinstance(val, _AST):
                    _walk_file(val)

        _walk_file(tree)

        loaded_names_by_file[p] = loaded_names
        attr_refs_by_file[p] = attr_names

        if collect_deps:
            raw_mod_deps[mod_name] = file_deps

        # Check __all__ exports
        exported_all: Set[str] = set()
        for st in tree.body:
            if isinstance(st, ast.Assign):
                for t in st.targets:
                    if isinstance(t, ast.Name) and t.id == "__all__" and isinstance(st.value, (ast.List, ast.Tuple, ast.Set)):
                        for elt in st.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                exported_all.add(elt.value)

        # 2. Unused imports (top-level and function-scoped, excluding __init__.py, __all__, TYPE_CHECKING, # noqa)
        if not is_init:
            def _check_imports_in_scope(stmts: Sequence[ast.stmt], ref_names: AbstractSet[str], allow_export: bool) -> None:
                for st in stmts:
                    if isinstance(st, ast.If) and isinstance(st.test, ast.Name) and st.test.id == "TYPE_CHECKING":
                        continue
                    line_txt = lines[st.lineno - 1] if 0 < st.lineno <= len(lines) else ""
                    if "# noqa" in line_txt:
                        continue
                    if isinstance(st, _Import):
                        for a in st.names:
                            bound = a.asname or a.name.split(".")[0]
                            if bound not in ref_names and (not allow_export or bound not in exported_all):
                                findings.append(
                                    AuditFinding(rel, st.lineno, "unused_imports", bound, f"Unused import '{bound}'", "low")
                                )
                    elif isinstance(st, _ImportFrom) and st.module != "__future__":
                        for a in st.names:
                            if a.name == "*":
                                continue
                            bound = a.asname or a.name
                            if bound not in ref_names and (not allow_export or bound not in exported_all):
                                findings.append(
                                    AuditFinding(rel, st.lineno, "unused_imports", bound, f"Unused import '{bound}'", "low")
                                )

            _check_imports_in_scope(tree.body, loaded_names, allow_export=True)
            for fn_node, fn_loaded in funcs_info:
                eff_loaded = (fn_loaded | loaded_names) if lex.future_annotations else fn_loaded
                _check_imports_in_scope(fn_node.body, eff_loaded, allow_export=False)

        # 3-4. Dead private helpers & duplicate helper/method AST fingerprints
        if not is_init:
            for st in tree.body:
                if isinstance(st, (_FunctionDef, _AsyncFunctionDef)):
                    if st.name.startswith("_") and not st.name.startswith("__") and not st.decorator_list:
                        private_fn_defs.append((p, rel, st.lineno, st.name))

        file_has_db_call_name = bool(
            (attr_names & DB_CALL_NAMES)
            or (loaded_names & (_DB_NON_CONNECT_NAMES | connect_aliases))
        )

        for fn_node, _fn_loaded in funcs_info:
            if not (is_test_file and fn_node.name.startswith("test_")):
                h, ncount = _normalize_fn_ast(fn_node)
                if ncount >= 18:
                    helper_hashes[h].append((rel, fn_node.lineno, fn_node.name))
            if file_has_db_call_name:
                findings.extend(_check_unclosed_db_in_func(fn_node, rel, sqlite_mods, connect_aliases))

        # Module-level sqlite3.connect outside functions
        if file_has_db_call_name:
            for st in tree.body:
                if not isinstance(st, (_FunctionDef, _AsyncFunctionDef, ast.ClassDef)):
                    safe_top: Set[int] = set()
                    if isinstance(st, (ast.With, ast.AsyncWith)):
                        for item in st.items:
                            if _is_closing_ctx_expr(item.context_expr):
                                for sub in ast.walk(item.context_expr):
                                    if isinstance(sub, ast.Call):
                                        safe_top.add(id(sub))
                    for sub in ast.walk(st):
                        if isinstance(sub, ast.Call) and id(sub) not in safe_top:
                            nm = _db_call_name(sub, sqlite_mods, connect_aliases)
                            if nm is not None:
                                findings.append(
                                    AuditFinding(rel, sub.lineno, "unclosed_db_handle", nm, f"Top-level {nm} without closing context manager", "high")
                                )

        # 10. Non-authorization contract check on entrypoint payload builders in coordinator/os/facade
        for ln, fn_nm in non_auth_candidates:
            findings.append(
                AuditFinding(
                    rel,
                    ln,
                    "missing_non_auth_grant",
                    fn_nm,
                    f"Entrypoint {fn_nm} returns dict without explicit 'is_authorization_grant'",
                    "medium",
                )
            )

    # Dead private helpers (same-file Load/Attr ref OR explicit cross-file import/attr ref)
    global_attr_refs: Set[str] = set()
    for refs in attr_refs_by_file.values():
        global_attr_refs.update(refs)
    for p, rel, ln, fn_name in private_fn_defs:
        same_file_used = fn_name in loaded_names_by_file.get(p, ()) or fn_name in attr_refs_by_file.get(p, ())
        cross_imported = fn_name in imported_symbols_global or fn_name in global_attr_refs
        if not same_file_used and not cross_imported:
            findings.append(
                AuditFinding(rel, ln, "dead_functions", fn_name, f"Dead private helper '{fn_name}' has zero references", "low")
            )

    # Duplicate helper fingerprints
    for h, locs in helper_hashes.items():
        if len(locs) > 1:
            first_rel, first_ln, first_name = locs[0]
            others = [f"{r}:{l}:{n}" for r, l, n in locs[1:]]
            findings.append(
                AuditFinding(
                    first_rel,
                    first_ln,
                    "duplicate_helpers",
                    first_name,
                    f"Structurally duplicate helper ({h[:8]}) matches {', '.join(others)}",
                    "medium",
                )
            )

    # Unified Circular imports check across full module DAG
    all_cycles: List[List[str]] = []
    if check_cycles:
        resolved_graph: Dict[str, Set[str]] = {
            m: {dep for dep in deps if dep in mod_map and dep != m}
            for m, deps in sorted(raw_mod_deps.items())
        }
        for comp in _tarjan_scc(resolved_graph):
            all_cycles.append(comp)
            findings.append(
                AuditFinding(comp[0].replace(".", "/") + ".py", 1, "circular_imports", "->".join(comp), f"Circular import SCC: {comp}", "critical")
            )

    by_category: Dict[str, int] = defaultdict(int)
    for f in findings:
        by_category[f.category] += 1

    return {
        "ok": len(findings) == 0,
        "root": str(target),
        "files_scanned": len(py_files),
        "total_defects": len(findings),
        "by_category": dict(sorted(by_category.items())),
        "tarjan_scc_cycles": all_cycles,
        "findings": [asdict(f) for f in findings],
        "is_authorization_grant": False,
    }


def audit_file(path: Path) -> List[AuditFinding]:
    report = audit_directory(path, check_cycles=False)
    name = path.name
    return [AuditFinding(**f) for f in report["findings"] if f["file"] == name]


def main(argv: Optional[Sequence[str]] = None) -> int:
    default_root = "public-apex/skills/apex-infinity/scripts"
    if not Path(default_root).exists():
        default_root = str(Path(__file__).resolve().parent)
    ap = argparse.ArgumentParser(description="APEX INFINITY Static AST Hygiene & Invariant Auditor")
    ap.add_argument("--root", default=default_root, help="Directory to audit")
    ap.add_argument("--no-cycles", action="store_true", help="Skip Tarjan SCC cycle detection")
    ap.add_argument("--compact", "-c", action="store_true", help="Compact JSON output")
    ap.add_argument("--fail-on-defects", action="store_true", help="Exit 1 when total_defects > 0")
    ap.add_argument("--summary-only", action="store_true", help="Omit individual findings array")
    args = ap.parse_args(argv)

    target = Path(args.root)
    if not target.exists():
        print(json.dumps({"ok": False, "error": f"missing_root:{target}", "is_authorization_grant": False}))
        return 2

    report = audit_directory(target, check_cycles=not args.no_cycles)
    if args.summary_only:
        report = dict(report)
        report["findings_omitted"] = len(report.pop("findings", []))

    if args.compact:
        print(json.dumps(report, separators=(",", ":")))
    else:
        print(json.dumps(report, indent=2))
    if args.fail_on_defects and report["total_defects"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
