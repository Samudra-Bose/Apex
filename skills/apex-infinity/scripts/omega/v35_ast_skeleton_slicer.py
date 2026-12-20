"""APEX V35 CHRONOS-COMPRESS: AST Skeleton Slicer & Information-Bottleneck Selector.

Implements:
  - T-05: ASTSkeletonSlicer (Tier-1 signatures, types, invariants, line spans, ABI hashes)
  - T-06: Multi-Tier Representation Ladder (Tier-0..4 with immutable Tier-0 guard)
  - T-07: Information-Bottleneck CELF Selector (J_IB with E-NCD redundancy & pin lock)
  - T-08: Exact Branch-and-Bound MILP fidelity refinement (Tier-1 vs Tier-0 choice)

Reuses V32 BranchAndBoundMILPSolver, V33 mdl_ncd_similarity, V35 SubmodularBudgetSelector,
and V35 estimate_tokens. Pure Python stdlib only; is_authorization_grant = False always.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
import heapq
import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
import textwrap

from omega.v35_cache_layout_compiler import (
    _require_finite_float,
    _require_non_neg_int,
    canonical_sha256,
    estimate_tokens,
)


TIER_0_EXACT = "TIER_0_EXACT"
TIER_1_AST_SKELETON = "TIER_1_AST_SKELETON"
TIER_2_FOLDED_LOG = "TIER_2_FOLDED_LOG"
TIER_3_STATE_DELTA = "TIER_3_STATE_DELTA"
TIER_4_EXTRACTIVE_DIGEST = "TIER_4_EXTRACTIVE_DIGEST"

VALID_REPRESENTATION_TIERS = (
    TIER_0_EXACT,
    TIER_1_AST_SKELETON,
    TIER_2_FOLDED_LOG,
    TIER_3_STATE_DELTA,
    TIER_4_EXTRACTIVE_DIGEST,
)


@dataclass(frozen=True)
class SymbolSkeleton:
    """AST-derived symbol descriptor supporting exact Tier-0 or skeletonized Tier-1 views."""

    symbol_id: str
    name: str
    kind: str
    module_path: str
    start_line: int
    end_line: int
    signature: str
    abi_hash: str
    invariants: Tuple[str, ...]
    doc_summary: str
    exact_source: str
    skeleton_source: str
    exact_tokens: int
    skeleton_tokens: int
    pinned: bool = False
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class SlicedModuleResult:
    """Complete module slicing output preserving imports, Tier-0 pins, and Tier-1 skeletons."""

    module_path: str
    parsed_with_ast: bool
    imports: Tuple[str, ...]
    symbols: Tuple[SymbolSkeleton, ...]
    rendered_text: str
    original_tokens: int
    sliced_tokens: int
    reduction_ratio: float
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class RepresentationArtifact:
    """Artifact registered on the Tier-0..4 Representation Ladder."""

    artifact_id: str
    kind: str
    tier: str
    pinned_tier0: bool
    exact_content: str
    rendered_content: str
    exact_tokens: int
    rendered_tokens: int
    invariants: Tuple[str, ...] = ()
    metadata: Dict[str, Any] = field(default_factory=dict)
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class CandidateSymbolNode:
    """Symbol or span candidate evaluated under Information-Bottleneck J_IB."""

    node_id: str
    module_path: str
    symbol_name: str
    exact_text: str
    skeleton_text: str
    relevance_weight: float
    pinned_tier0: bool = False
    required: bool = False
    neighbors: Tuple[Tuple[str, float], ...] = ()
    content_hash: str = ""
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class IBSelectionResult:
    """Result of CELF + MILP Information-Bottleneck context selection under token budget."""

    selected_items: Tuple[Dict[str, Any], ...]
    selected_ids: Tuple[str, ...]
    pinned_ids_retained: Tuple[str, ...]
    pinned_retention_rate: float
    required_recall: float
    total_tokens_used: int
    baseline_tokens: int
    token_reduction_ratio: float
    j_ib_score: float
    risk_drop: float
    milp_refined: bool
    solver_backend: str
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


_FALLBACK_DEF_RE = re.compile(
    r"^([ \t]*)(?:export\s+)?(?:async\s+)?(?:def|class|function)\s+([A-Za-z_$][A-Za-z0-9_$]*)(.*)$"
)
_FALLBACK_IMPORT_RE = re.compile(r"^[ \t]*(?:import|from)\s+.+$")


def _safe_doc_summary(node: ast.AST, max_len: int = 90) -> str:
    raw = (ast.get_docstring(node) or "").strip()
    if not raw:
        return ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not lines:
        return ""
    return lines[0][:max_len].replace('"""', '\\"\\"\\"')


def _extract_invariants(node: ast.AST) -> Tuple[str, ...]:
    invs: List[str] = []
    for child in getattr(node, "body", ()):
        if isinstance(child, ast.Assert):
            invs.append(ast.unparse(child)[:140])
        elif isinstance(child, ast.If):
            for sub in child.body:
                if isinstance(sub, ast.Raise) and len(child.body) <= 2:
                    cond = ast.unparse(child.test)[:70]
                    exc = ast.unparse(sub.exc)[:60] if sub.exc is not None else "raise"
                    invs.append(f"if {cond}: raise {exc}")
                    break
        elif isinstance(child, ast.Raise):
            invs.append(ast.unparse(child)[:120])
        elif isinstance(child, ast.For):
            for sub in child.body:
                if isinstance(sub, ast.If):
                    for s2 in sub.body:
                        if isinstance(s2, ast.Raise):
                            cond = ast.unparse(sub.test)[:60]
                            exc = ast.unparse(s2.exc)[:50] if s2.exc is not None else "raise"
                            invs.append(f"if {cond}: raise {exc}")
                            break
    seen: Set[str] = set()
    uniq: List[str] = []
    for item in invs:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return tuple(uniq)


def _format_type_params(node: ast.AST) -> str:
    tps = getattr(node, "type_params", None)
    if not tps:
        return ""
    return "[" + ", ".join(ast.unparse(tp) for tp in tps) + "]"


def _format_fn_signature(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    lines: Optional[List[str]] = None,
) -> str:
    decs = [f"@{ast.unparse(d)}" for d in node.decorator_list]
    if lines is not None and node.body:
        first_body_ln = node.body[0].lineno
        if first_body_ln > node.lineno:
            raw_hdr = textwrap.dedent("\n".join(ln.rstrip() for ln in lines[node.lineno - 1 : first_body_ln - 1]))
            stripped = "\n".join(ln for ln in raw_hdr.splitlines() if ln.strip()).strip()
            if stripped:
                return "\n".join(decs + [stripped])
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    tp_str = _format_type_params(node)
    args_str = ast.unparse(node.args)
    ret_str = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    head = f"{prefix} {node.name}{tp_str}({args_str}){ret_str}:"
    return "\n".join(decs + [head])


def _format_cls_signature(node: ast.ClassDef, lines: Optional[List[str]] = None) -> str:
    decs = [f"@{ast.unparse(d)}" for d in node.decorator_list]
    if lines is not None and node.body:
        first_stmt = node.body[0]
        first_body_ln = first_stmt.lineno
        stmt_decs = getattr(first_stmt, "decorator_list", ())
        if stmt_decs:
            first_body_ln = min([first_body_ln] + [getattr(d, "lineno", first_body_ln) for d in stmt_decs])
        if first_body_ln > node.lineno:
            raw_hdr_lines = [ln.rstrip() for ln in lines[node.lineno - 1 : first_body_ln - 1]]
            raw_hdr = "\n".join(ln for ln in raw_hdr_lines if ln.strip()).strip()
            if raw_hdr:
                return "\n".join(decs + [raw_hdr])
    tp_str = _format_type_params(node)
    parts = [ast.unparse(b) for b in node.bases]
    parts.extend(f"{kw.arg}={ast.unparse(kw.value)}" for kw in node.keywords if kw.arg)
    bases = f"({', '.join(parts)})" if parts else ""
    head = f"class {node.name}{tp_str}{bases}:"
    return "\n".join(decs + [head])


def _render_fn_skeleton(
    sig: str,
    start_line: int,
    end_line: int,
    abi_hash: str,
    doc_summary: str,
    invariants: Tuple[str, ...],
    indent: str = "",
) -> str:
    sig_lines = sig.splitlines()
    out: List[str] = []
    for idx, line in enumerate(sig_lines):
        if idx == len(sig_lines) - 1:
            out.append(f"{indent}{line}  # L{start_line}-{end_line}")
        else:
            out.append(f"{indent}{line}")
    inner = indent + "    "
    if doc_summary:
        out.append(f'{inner}"""{doc_summary[:90]}"""')
    for inv in invariants[:2]:
        out.append(f"{inner}# inv: {inv[:90]}")
    out.append(f"{inner}...")
    return "\n".join(out)


def extract_module_invariants(
    source: str,
    *,
    module_path: str = "module.py",
    max_lines: int = 16,
) -> Tuple[str, ...]:
    """Extract top-level Assert invariants and referenced uppercase constants without altering symbol counts."""
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return ()
    try:
        tree = ast.parse(normalized, filename=module_path)
    except SyntaxError:
        return ()
    lines = normalized.splitlines()
    asserts: List[str] = []
    upper_consts: List[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assert):
            s_ln = node.lineno
            e_ln = node.end_lineno or s_ln
            snippet = "\n".join(lines[s_ln - 1 : e_ln]).strip()
            if snippet:
                asserts.append(snippet)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            t_name = node.targets[0].id
            if t_name.isupper() and (node.end_lineno or node.lineno) - node.lineno <= 2:
                s_ln = node.lineno
                e_ln = node.end_lineno or s_ln
                snippet = "\n".join(lines[s_ln - 1 : e_ln]).strip()
                if snippet:
                    upper_consts.append(snippet)
    if not asserts:
        return ()
    out: List[str] = []
    for const_line in upper_consts:
        lhs = const_line.split("=", 1)[0].strip()
        if any(lhs in a for a in asserts):
            out.append(const_line)
    out.extend(asserts)
    return tuple(out[: max(1, int(max_lines))])


class ASTSkeletonSlicer:
    """Extracts typed AST signatures, invariants, ABI hashes, and skeletons for Python & fallback code."""

    def slice_module(
        self,
        source: str,
        *,
        module_path: str = "module.py",
        pinned_symbols: Sequence[str] = (),
        target_symbols: Sequence[str] = (),
    ) -> SlicedModuleResult:
        normalized = source.replace("\r\n", "\n").replace("\r", "\n")
        orig_tokens = estimate_tokens(normalized)
        if not normalized.strip():
            return SlicedModuleResult(
                module_path=module_path,
                parsed_with_ast=True,
                imports=(),
                symbols=(),
                rendered_text="",
                original_tokens=orig_tokens,
                sliced_tokens=0,
                reduction_ratio=0.0,
                is_authorization_grant=False,
            )

        pin_set = set(pinned_symbols) | set(target_symbols)
        lines = normalized.splitlines()

        try:
            tree = ast.parse(normalized)
        except SyntaxError:
            return self._fallback_slice(normalized, lines, module_path, pin_set, orig_tokens)

        imports: List[str] = []
        symbols: List[SymbolSkeleton] = []
        rendered_blocks: List[str] = []
        used_sym_ids: Set[str] = set()

        def _unique_sym_id(base_id: str, s_ln: int) -> str:
            if base_id not in used_sym_ids:
                used_sym_ids.add(base_id)
                return base_id
            alt = f"{base_id}#L{s_ln}"
            while alt in used_sym_ids:
                alt = f"{alt}_"
            used_sym_ids.add(alt)
            return alt

        for node in tree.body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                s_ln = node.lineno
                e_ln = node.end_lineno or s_ln
                imp_txt = "\n".join(lines[s_ln - 1 : e_ln])
                imports.append(imp_txt)
            elif isinstance(node, ast.Assert):
                s_ln = node.lineno
                e_ln = node.end_lineno or s_ln
                rendered_blocks.append("\n".join(lines[s_ln - 1 : e_ln]))
            elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                t_name = node.targets[0].id
                if t_name.isupper() and (node.end_lineno or node.lineno) - node.lineno <= 2:
                    s_ln = node.lineno
                    e_ln = node.end_lineno or s_ln
                    rendered_blocks.append("\n".join(lines[s_ln - 1 : e_ln]))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                sym = self._build_fn_symbol(node, lines, module_path, "", pin_set, unique_id_fn=_unique_sym_id)
                symbols.append(sym)
                rendered_blocks.append(sym.exact_source if sym.pinned else sym.skeleton_source)
            elif isinstance(node, ast.ClassDef):
                cls_s = node.lineno
                if node.decorator_list:
                    cls_s = min([cls_s] + [getattr(d, "lineno", cls_s) for d in node.decorator_list])
                cls_e = node.end_lineno or cls_s
                cls_exact = "\n".join(lines[cls_s - 1 : cls_e])
                cls_sig = _format_cls_signature(node, lines)
                cls_doc = _safe_doc_summary(node, max_len=90)
                cls_pinned = node.name in pin_set or f"{module_path}:{node.name}" in pin_set
                cls_methods: List[SymbolSkeleton] = []
                cls_fields: List[str] = []
                cls_invs: List[str] = []
                for sub in node.body:
                    if isinstance(sub, (ast.AnnAssign, ast.Assign)):
                        sub_s = sub.lineno
                        sub_e = sub.end_lineno or sub_s
                        field_raw = textwrap.dedent("\n".join(lines[sub_s - 1 : sub_e])).strip()
                        if field_raw:
                            for fl in field_raw.splitlines():
                                cls_fields.append(f"    {fl}")
                    elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        msym = self._build_fn_symbol(
                            sub,
                            lines,
                            module_path,
                            f"{node.name}.",
                            pin_set,
                            indent="    ",
                            unique_id_fn=_unique_sym_id,
                        )
                        cls_methods.append(msym)
                        cls_invs.extend(msym.invariants)
                cls_abi = canonical_sha256(
                    cls_sig + "|" + "|".join(f.strip() for f in cls_fields) + "|" + "|".join(m.abi_hash for m in cls_methods)
                )[:16]
                cls_skel_lines = []
                sig_lines = cls_sig.splitlines()
                for idx, sl in enumerate(sig_lines):
                    if idx == len(sig_lines) - 1:
                        cls_skel_lines.append(f"{sl}  # L{cls_s}-{cls_e} abi={cls_abi[:8]}")
                    else:
                        cls_skel_lines.append(sl)
                if cls_doc:
                    cls_skel_lines.append(f'    """{cls_doc}"""')
                for fl_ln in cls_fields:
                    cls_skel_lines.append(fl_ln)
                for ms in cls_methods:
                    cls_skel_lines.append(ms.exact_source if (cls_pinned or ms.pinned) else ms.skeleton_source)
                if not cls_methods and not cls_fields:
                    cls_skel_lines.append("    ...")
                cls_skel = "\n".join(cls_skel_lines)
                cls_sym = SymbolSkeleton(
                    symbol_id=_unique_sym_id(f"{module_path}:{node.name}", cls_s),
                    name=node.name,
                    kind="class",
                    module_path=module_path,
                    start_line=cls_s,
                    end_line=cls_e,
                    signature=cls_sig,
                    abi_hash=cls_abi,
                    invariants=tuple(cls_invs[:8]),
                    doc_summary=cls_doc,
                    exact_source=cls_exact,
                    skeleton_source=cls_skel,
                    exact_tokens=estimate_tokens(cls_exact),
                    skeleton_tokens=estimate_tokens(cls_skel),
                    pinned=cls_pinned,
                    is_authorization_grant=False,
                )
                symbols.append(cls_sym)
                symbols.extend(cls_methods)
                rendered_blocks.append(cls_exact if cls_pinned else cls_skel)

        header = "\n".join(imports)
        parts = ([header] if header else []) + rendered_blocks
        rendered = "\n\n".join(p for p in parts if p.strip())
        sliced_tokens = estimate_tokens(rendered)
        reduction = max(0.0, (orig_tokens - sliced_tokens) / float(max(1, orig_tokens)))
        return SlicedModuleResult(
            module_path=module_path,
            parsed_with_ast=True,
            imports=tuple(imports),
            symbols=tuple(symbols),
            rendered_text=rendered,
            original_tokens=orig_tokens,
            sliced_tokens=sliced_tokens,
            reduction_ratio=round(reduction, 6),
            is_authorization_grant=False,
        )

    @staticmethod
    def _build_fn_symbol(
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        lines: List[str],
        module_path: str,
        qual_prefix: str,
        pin_set: Set[str],
        indent: str = "",
        unique_id_fn: Optional[Any] = None,
    ) -> SymbolSkeleton:
        s_ln = node.lineno
        if node.decorator_list:
            s_ln = min([s_ln] + [getattr(d, "lineno", s_ln) for d in node.decorator_list])
        e_ln = node.end_lineno or s_ln
        exact = "\n".join(lines[s_ln - 1 : e_ln])
        sig = _format_fn_signature(node, lines)
        doc_summary = _safe_doc_summary(node, max_len=120)
        invariants = _extract_invariants(node)
        abi_hash = canonical_sha256(sig + "|" + "|".join(invariants))[:16]
        qname = f"{qual_prefix}{node.name}"
        pinned = (
            qname in pin_set
            or node.name in pin_set
            or f"{module_path}:{qname}" in pin_set
        )
        skel = _render_fn_skeleton(sig, s_ln, e_ln, abi_hash, doc_summary, invariants, indent=indent)
        base_id = f"{module_path}:{qname}"
        sym_id = unique_id_fn(base_id, s_ln) if unique_id_fn is not None else base_id
        return SymbolSkeleton(
            symbol_id=sym_id,
            name=qname,
            kind="method" if qual_prefix else "function",
            module_path=module_path,
            start_line=s_ln,
            end_line=e_ln,
            signature=sig,
            abi_hash=abi_hash,
            invariants=invariants,
            doc_summary=doc_summary,
            exact_source=exact,
            skeleton_source=skel,
            exact_tokens=estimate_tokens(exact),
            skeleton_tokens=estimate_tokens(skel),
            pinned=pinned,
            is_authorization_grant=False,
        )

    @staticmethod
    def _fallback_slice(
        normalized: str,
        lines: List[str],
        module_path: str,
        pin_set: Set[str],
        orig_tokens: int,
    ) -> SlicedModuleResult:
        imports = [ln.strip() for ln in lines if _FALLBACK_IMPORT_RE.match(ln)]
        symbols: List[SymbolSkeleton] = []
        blocks: List[str] = []
        used_ids: Set[str] = set()
        for idx, ln in enumerate(lines, start=1):
            m = _FALLBACK_DEF_RE.match(ln)
            if not m:
                continue
            indent, name = m.group(1), m.group(2)
            sig = f"{ln.strip()}"
            abi = canonical_sha256(sig)[:16]
            skel = f"{indent}{sig}  # L{idx} abi={abi[:8]}\n{indent}    ..."
            pinned = name in pin_set or f"{module_path}:{name}" in pin_set
            exact_end = min(len(lines), idx + 8)
            exact = "\n".join(lines[idx - 1 : exact_end])
            base_id = f"{module_path}:{name}"
            sym_id = base_id if base_id not in used_ids else f"{base_id}#L{idx}"
            used_ids.add(sym_id)
            symbols.append(
                SymbolSkeleton(
                    symbol_id=sym_id,
                    name=name,
                    kind="fallback_symbol",
                    module_path=module_path,
                    start_line=idx,
                    end_line=exact_end,
                    signature=sig,
                    abi_hash=abi,
                    invariants=(),
                    doc_summary="",
                    exact_source=exact,
                    skeleton_source=skel,
                    exact_tokens=estimate_tokens(exact),
                    skeleton_tokens=estimate_tokens(skel),
                    pinned=pinned,
                    is_authorization_grant=False,
                )
            )
            blocks.append(exact if pinned else skel)

        rendered = "\n\n".join((imports[:12] + blocks) if (imports or blocks) else lines[:20])
        sliced_toks = estimate_tokens(rendered)
        reduction = max(0.0, (orig_tokens - sliced_toks) / float(max(1, orig_tokens)))
        return SlicedModuleResult(
            module_path=module_path,
            parsed_with_ast=False,
            imports=tuple(imports),
            symbols=tuple(symbols),
            rendered_text=rendered,
            original_tokens=orig_tokens,
            sliced_tokens=sliced_toks,
            reduction_ratio=round(reduction, 6),
            is_authorization_grant=False,
        )


PINNED_TIER0_KINDS = frozenset(
    {
        "failing_assertion",
        "ddmin_counterexample",
        "abi_contract",
        "security_invariant",
        "unified_diff",
        "pcpc_proof",
    }
)


class RepresentationLadder:
    """Enforces Tier-0..4 Representation Ladder with immutable Tier-0 protection & expansion."""

    def build_artifact(
        self,
        *,
        artifact_id: str,
        kind: str,
        exact_content: str,
        requested_tier: str,
        pinned_tier0: bool = False,
        skeleton_content: Optional[str] = None,
        folded_content: Optional[str] = None,
        delta_content: Optional[str] = None,
        digest_content: Optional[str] = None,
        invariants: Sequence[str] = (),
    ) -> RepresentationArtifact:
        if requested_tier not in VALID_REPRESENTATION_TIERS:
            raise ValueError(f"invalid_representation_tier:{requested_tier}")

        norm_kind = kind.strip().lower()
        force_pin = bool(pinned_tier0 or norm_kind in PINNED_TIER0_KINDS)
        if force_pin:
            resolved_tier = TIER_0_EXACT
            rendered = exact_content
        elif requested_tier == TIER_0_EXACT:
            resolved_tier = TIER_0_EXACT
            rendered = exact_content
        elif requested_tier == TIER_1_AST_SKELETON:
            if skeleton_content is not None:
                resolved_tier = TIER_1_AST_SKELETON
                rendered = skeleton_content
            else:
                sliced = ASTSkeletonSlicer().slice_module(exact_content, module_path=f"{artifact_id}.py")
                resolved_tier = TIER_1_AST_SKELETON
                rendered = sliced.rendered_text or exact_content
        elif requested_tier == TIER_2_FOLDED_LOG:
            resolved_tier = TIER_2_FOLDED_LOG
            rendered = folded_content if folded_content is not None else exact_content
        elif requested_tier == TIER_3_STATE_DELTA:
            resolved_tier = TIER_3_STATE_DELTA
            rendered = delta_content if delta_content is not None else exact_content
        else:
            resolved_tier = TIER_4_EXTRACTIVE_DIGEST
            if digest_content is not None:
                rendered = digest_content
            else:
                lines = [ln.strip() for ln in exact_content.splitlines() if ln.strip()]
                rendered = "\n".join(lines[:4])

        return RepresentationArtifact(
            artifact_id=artifact_id,
            kind=norm_kind,
            tier=resolved_tier,
            pinned_tier0=force_pin,
            exact_content=exact_content,
            rendered_content=rendered,
            exact_tokens=estimate_tokens(exact_content),
            rendered_tokens=estimate_tokens(rendered),
            invariants=tuple(invariants),
            metadata={"forced_tier0": force_pin},
            is_authorization_grant=False,
        )

    def escalate_to_tier0(self, artifact: RepresentationArtifact) -> RepresentationArtifact:
        return RepresentationArtifact(
            artifact_id=artifact.artifact_id,
            kind=artifact.kind,
            tier=TIER_0_EXACT,
            pinned_tier0=True,
            exact_content=artifact.exact_content,
            rendered_content=artifact.exact_content,
            exact_tokens=artifact.exact_tokens,
            rendered_tokens=artifact.exact_tokens,
            invariants=artifact.invariants,
            metadata={**artifact.metadata, "escalated_from": artifact.tier},
            is_authorization_grant=False,
        )


class InformationBottleneckSelector:
    """Solves budgeted Information-Bottleneck J_IB via CELF greedy + MILP fidelity refinement."""

    def __init__(
        self,
        *,
        gamma_redundancy: float = 0.25,
        lambda_risk: float = 100.0,
        use_milp_refinement: bool = True,
        milp_max_candidates: int = 24,
    ) -> None:
        g_f = _require_finite_float("gamma_redundancy", gamma_redundancy)
        l_f = _require_finite_float("lambda_risk", lambda_risk)
        if g_f < 0.0:
            raise ValueError("gamma_redundancy must be finite and >= 0")
        if l_f < 0.0:
            raise ValueError("lambda_risk must be finite and >= 0")
        mmc = _require_non_neg_int("milp_max_candidates", milp_max_candidates)
        if mmc < 1:
            raise ValueError("milp_max_candidates must be >= 1")
        self.gamma_redundancy = g_f
        self.lambda_risk = l_f
        self.use_milp_refinement = bool(use_milp_refinement)
        self.milp_max_candidates = mmc

    @staticmethod
    def _build_pair_matrices(
        candidates: Sequence[CandidateSymbolNode],
    ) -> Tuple[List[List[float]], List[List[float]], List[int], List[int], int]:
        n = len(candidates)
        id_to_indices: Dict[str, List[int]] = {}
        for i, c in enumerate(candidates):
            id_to_indices.setdefault(c.node_id, []).append(i)
        ncd_sim: List[List[float]] = [[0.0] * n for _ in range(n)]
        reach_p: List[List[float]] = [[0.0] * n for _ in range(n)]
        exact_toks: List[int] = []
        skel_toks: List[int] = []
        baseline_tokens = 0

        for i, ci in enumerate(candidates):
            w = _require_finite_float(f"relevance_weight[{ci.node_id}]", ci.relevance_weight)
            if w < 0.0:
                raise ValueError(f"invalid relevance_weight for {ci.node_id}: {w}")
            et = max(1, estimate_tokens(ci.exact_text)) if ci.exact_text else 1
            st = max(1, estimate_tokens(ci.skeleton_text)) if ci.skeleton_text else et
            exact_toks.append(et)
            skel_toks.append(st)
            baseline_tokens += et
            ncd_sim[i][i] = 1.0
            reach_p[i][i] = 0.99
            for nbr_id, edge_w in ci.neighbors:
                ew_f = _require_finite_float(f"neighbor_weight[{ci.node_id}->{nbr_id}]", edge_w)
                ew = min(0.99, max(0.0, ew_f))
                for j in id_to_indices.get(nbr_id, ()):
                    if j != i:
                        reach_p[i][j] = max(reach_p[i][j], ew)

        if n <= 48:
            if n > 1:
                from omega.v33_topo_spectral_context import mdl_ncd_similarity

                for i in range(n):
                    for j in range(i + 1, n):
                        s_ij = mdl_ncd_similarity(candidates[i].exact_text, candidates[j].exact_text)
                        ncd_sim[i][j] = s_ij
                        ncd_sim[j][i] = s_ij
                        # Clone substitution applies unless both nodes are explicitly required task contracts
                        if s_ij >= 0.70 and not (candidates[i].required and candidates[j].required):
                            clone_cov = min(0.96, s_ij)
                            if candidates[i].required or not candidates[j].required:
                                reach_p[i][j] = max(reach_p[i][j], clone_cov)
                            if candidates[j].required or not candidates[i].required:
                                reach_p[j][i] = max(reach_p[j][i], clone_cov)
        else:
            # Inverted-index shingle filter avoids O(n^2) zlib compressions on large repositories
            stop_toks = {
                "def", "class", "self", "return", "none", "true", "false", "if", "else", "elif",
                "for", "in", "not", "and", "or", "is", "import", "from", "as", "pass", "raise",
                "int", "str", "float", "bool", "dict", "list", "tuple", "set", "any", "optional",
            }
            tok_sets: List[Set[str]] = []
            postings: Dict[str, List[int]] = {}
            norm_texts: List[str] = []
            exact_groups: Dict[str, List[int]] = {}
            tok_re = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+")
            for i, ci in enumerate(candidates):
                txt = ci.exact_text
                norm_t = " ".join(txt.split())
                norm_texts.append(norm_t)
                if norm_t:
                    exact_groups.setdefault(norm_t, []).append(i)
                tset = {t.lower() for t in tok_re.findall(txt)} - stop_toks
                tok_sets.append(tset)
                for t in tset:
                    postings.setdefault(t, []).append(i)

            shared_cnt: Dict[Tuple[int, int], int] = {}
            max_df = max(16, n // 4)
            for plist in postings.values():
                if len(plist) < 2 or len(plist) > max_df:
                    continue
                m = len(plist)
                for a in range(m):
                    ia = plist[a]
                    for b in range(a + 1, m):
                        ib = plist[b]
                        key = (ia, ib)
                        shared_cnt[key] = shared_cnt.get(key, 0) + 1

            scored_pairs: List[Tuple[float, int, int, bool]] = []
            seen_pairs: Set[Tuple[int, int]] = set()
            for grp in exact_groups.values():
                if len(grp) > 1:
                    limit_g = min(len(grp), 16)
                    for a in range(limit_g):
                        for b in range(a + 1, min(limit_g, a + 5)):
                            pair = (grp[a], grp[b])
                            seen_pairs.add(pair)
                            scored_pairs.append((1.0, pair[0], pair[1], True))

            for (ia, ib), sc in shared_cnt.items():
                if sc < 3 or (ia, ib) in seen_pairs:
                    continue
                la = len(norm_texts[ia])
                lb = len(norm_texts[ib])
                if la and lb and (min(la, lb) / float(max(la, lb))) < 0.45:
                    continue
                denom_tok = max(1, min(len(tok_sets[ia]), len(tok_sets[ib])))
                ov = float(sc) / float(denom_tok)
                if ov >= 0.40:
                    scored_pairs.append((ov, ia, ib, False))

            scored_pairs.sort(key=lambda item: (-item[0], item[1], item[2]))
            top_pairs = scored_pairs[:128]
            ncd_fn = None
            if any(not is_exact for _, _, _, is_exact in top_pairs):
                from omega.v33_topo_spectral_context import mdl_ncd_similarity as ncd_fn
            for _, i, j, is_exact in top_pairs:
                s_ij = 1.0 if is_exact or ncd_fn is None else ncd_fn(candidates[i].exact_text, candidates[j].exact_text)
                ncd_sim[i][j] = s_ij
                ncd_sim[j][i] = s_ij
                if s_ij >= 0.70 and not (candidates[i].required and candidates[j].required):
                    clone_cov = min(0.96, s_ij)
                    if candidates[i].required or not candidates[j].required:
                        reach_p[i][j] = max(reach_p[i][j], clone_cov)
                    if candidates[j].required or not candidates[i].required:
                        reach_p[j][i] = max(reach_p[j][i], clone_cov)

        return ncd_sim, reach_p, exact_toks, skel_toks, baseline_tokens

    @staticmethod
    def _build_sparse_context(
        candidates: Sequence[CandidateSymbolNode],
        ncd_sim: Sequence[Sequence[float]],
        reach_p: Sequence[Sequence[float]],
    ) -> Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]]:
        n = len(candidates)
        eff_w = [float(c.relevance_weight) * (1.5 if c.required else 1.0) for c in candidates]
        rel_w = [float(c.relevance_weight) for c in candidates]
        pin_pen = [(1.0 + float(c.relevance_weight)) if c.pinned_tier0 else 0.0 for c in candidates]
        adj_reach: List[List[Tuple[int, float]]] = [
            [(u, reach_p[v][u]) for u in range(n) if reach_p[v][u] > 0.0]
            for v in range(n)
        ]
        adj_sim: List[Dict[int, float]] = [
            {
                u: ncd_sim[v][u]
                for u in range(n)
                if u != v and ncd_sim[v][u] > 0.0 and not (candidates[v].required and candidates[u].required)
            }
            for v in range(n)
        ]
        return eff_w, rel_w, pin_pen, adj_reach, adj_sim

    def _eval_modes_sparse(
        self,
        modes: Mapping[int, str],
        candidates: Sequence[CandidateSymbolNode],
        sparse: Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]],
    ) -> Tuple[float, float]:
        eff_w, rel_w, pin_pen, adj_reach, adj_sim = sparse
        uncov_map: Dict[int, float] = {}
        for v, mode in modes.items():
            fid = 1.0 if mode == TIER_0_EXACT else 0.86
            for u, p_base in adj_reach[v]:
                p_vu = min(0.99, max(0.0, p_base * fid))
                uncov_map[u] = uncov_map.get(u, 1.0) * (1.0 - p_vu)
        cov = sum(eff_w[u] * (1.0 - uv) for u, uv in uncov_map.items())

        red = 0.0
        if self.gamma_redundancy > 0.0 and len(modes) > 1:
            sel_indices = sorted(modes.keys())
            sel_set = set(sel_indices)
            for ia in sel_indices:
                wa = rel_w[ia]
                for ib, s_ab in adj_sim[ia].items():
                    if ib > ia and ib in sel_set:
                        red += min(wa, rel_w[ib]) * s_ab

        risk_drop = sum(
            pen for i, pen in enumerate(pin_pen) if pen > 0.0 and modes.get(i) != TIER_0_EXACT
        )
        return cov - self.gamma_redundancy * red - self.lambda_risk * risk_drop, risk_drop

    def _marginal_gain_sparse(
        self,
        i: int,
        target_mode: str,
        modes: Mapping[int, str],
        uncov: Sequence[float],
        sparse: Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]],
    ) -> float:
        eff_w, rel_w, pin_pen, adj_reach, adj_sim = sparse
        prev_mode = modes.get(i)
        if prev_mode == target_mode or prev_mode == TIER_0_EXACT:
            return 0.0
        fid_old = 0.0 if prev_mode is None else 0.86
        fid_new = 1.0 if target_mode == TIER_0_EXACT else 0.86
        dcov = 0.0
        for u, p_base in adj_reach[i]:
            p_old = min(0.99, max(0.0, p_base * fid_old))
            p_new = min(0.99, max(0.0, p_base * fid_new))
            new_u = uncov[u] * ((1.0 - p_new) / (1.0 - p_old))
            dcov += eff_w[u] * (uncov[u] - new_u)
        dred = 0.0
        if prev_mode is None and self.gamma_redundancy > 0.0:
            wi = rel_w[i]
            dred = sum(min(wi, rel_w[j]) * s_ij for j, s_ij in adj_sim[i].items() if j in modes)
        drisk = 0.0
        if pin_pen[i] > 0.0:
            old_miss = 1.0 if prev_mode != TIER_0_EXACT else 0.0
            new_miss = 1.0 if target_mode != TIER_0_EXACT else 0.0
            drisk = pin_pen[i] * (new_miss - old_miss)
        return dcov - self.gamma_redundancy * dred - self.lambda_risk * drisk

    @staticmethod
    def _apply_mode_sparse(
        i: int,
        target_mode: str,
        modes: Dict[int, str],
        uncov: List[float],
        adj_reach: Sequence[Sequence[Tuple[int, float]]],
    ) -> None:
        prev_mode = modes.get(i)
        fid_old = 0.0 if prev_mode is None else (1.0 if prev_mode == TIER_0_EXACT else 0.86)
        fid_new = 1.0 if target_mode == TIER_0_EXACT else 0.86
        for u, p_base in adj_reach[i]:
            p_old = min(0.99, max(0.0, p_base * fid_old))
            p_new = min(0.99, max(0.0, p_base * fid_new))
            uncov[u] *= (1.0 - p_new) / (1.0 - p_old)
        modes[i] = target_mode

    def evaluate_j_ib(
        self,
        modes: Mapping[int, str],
        candidates: Sequence[CandidateSymbolNode],
        ncd_sim: Sequence[Sequence[float]],
        reach_p: Sequence[Sequence[float]],
    ) -> Tuple[float, float]:
        """Compute J_IB(S) and RiskDrop(S | P_pinned)."""
        n = len(candidates)
        tier_fidelity = {TIER_0_EXACT: 1.0, TIER_1_AST_SKELETON: 0.86}
        eff_w = [
            float(c.relevance_weight) * (1.5 if c.required else 1.0)
            for c in candidates
        ]
        cov = 0.0
        for u in range(n):
            uncov = 1.0
            for v, mode in modes.items():
                fid = tier_fidelity.get(mode, 0.86)
                p_vu = min(0.99, max(0.0, reach_p[v][u] * fid))
                uncov *= 1.0 - p_vu
            cov += eff_w[u] * (1.0 - uncov)

        sel_indices = sorted(modes.keys())
        red = 0.0
        if self.gamma_redundancy > 0.0 and len(sel_indices) > 1:
            for a in range(len(sel_indices)):
                ia = sel_indices[a]
                wa = float(candidates[ia].relevance_weight)
                for b in range(a + 1, len(sel_indices)):
                    ib = sel_indices[b]
                    if candidates[ia].required and candidates[ib].required:
                        continue
                    wb = float(candidates[ib].relevance_weight)
                    red += min(wa, wb) * ncd_sim[ia][ib]

        risk_drop = 0.0
        for i, cand in enumerate(candidates):
            if cand.pinned_tier0 and modes.get(i) != TIER_0_EXACT:
                risk_drop += 1.0 + float(cand.relevance_weight)

        score = cov - self.gamma_redundancy * red - self.lambda_risk * risk_drop
        return score, risk_drop

    def _run_celf_pass(
        self,
        candidates: Sequence[CandidateSymbolNode],
        sparse: Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]],
        exact_toks: Sequence[int],
        skel_toks: Sequence[int],
        token_budget: int,
        cost_normalized: bool,
    ) -> Dict[int, str]:
        adj_reach = sparse[3]
        modes: Dict[int, str] = {}
        uncov: List[float] = [1.0] * len(candidates)
        used_tokens = 0
        for i, cand in enumerate(candidates):
            if cand.pinned_tier0:
                self._apply_mode_sparse(i, TIER_0_EXACT, modes, uncov, adj_reach)
                used_tokens += exact_toks[i]

        # Heap items: (-priority, iteration_evaluated, action_idx, target_mode)
        pq: List[Tuple[float, int, int, str]] = []
        for i, cand in enumerate(candidates):
            if cand.pinned_tier0:
                continue
            if used_tokens + skel_toks[i] <= token_budget:
                gain = self._marginal_gain_sparse(i, TIER_1_AST_SKELETON, modes, uncov, sparse)
                if gain > 0.0:
                    prio = gain / float(max(1, skel_toks[i])) if cost_normalized else gain
                    heapq.heappush(pq, (-prio, 0, i, TIER_1_AST_SKELETON))
            if used_tokens + exact_toks[i] <= token_budget:
                gain = self._marginal_gain_sparse(i, TIER_0_EXACT, modes, uncov, sparse)
                if gain > 0.0:
                    prio = gain / float(max(1, exact_toks[i])) if cost_normalized else gain
                    heapq.heappush(pq, (-prio, 0, i, TIER_0_EXACT))

        step = 0
        while pq:
            neg_prio, eval_step, i, target_mode = heapq.heappop(pq)
            cur_mode = modes.get(i)
            if cur_mode == TIER_0_EXACT or cur_mode == target_mode:
                continue
            prev_cost = exact_toks[i] if cur_mode == TIER_0_EXACT else (skel_toks[i] if cur_mode == TIER_1_AST_SKELETON else 0)
            new_cost = exact_toks[i] if target_mode == TIER_0_EXACT else skel_toks[i]
            delta_cost = max(0, new_cost - prev_cost)
            if used_tokens + delta_cost > token_budget:
                continue

            if eval_step == step:
                gain = self._marginal_gain_sparse(i, target_mode, modes, uncov, sparse)
                if gain > 0.0:
                    self._apply_mode_sparse(i, target_mode, modes, uncov, adj_reach)
                    used_tokens += delta_cost
                    step += 1
                    if target_mode == TIER_1_AST_SKELETON:
                        up_cost = max(0, exact_toks[i] - skel_toks[i])
                        if used_tokens + up_cost <= token_budget:
                            up_gain = self._marginal_gain_sparse(i, TIER_0_EXACT, modes, uncov, sparse)
                            if up_gain > 0.0:
                                up_prio = up_gain / float(max(1, up_cost)) if cost_normalized else up_gain
                                heapq.heappush(pq, (-up_prio, step, i, TIER_0_EXACT))
            else:
                gain = self._marginal_gain_sparse(i, target_mode, modes, uncov, sparse)
                if gain > 0.0:
                    prio = gain / float(max(1, delta_cost)) if cost_normalized else gain
                    heapq.heappush(pq, (-prio, step, i, target_mode))

        return modes

    def _select_celf_prepared(
        self,
        candidates: Sequence[CandidateSymbolNode],
        *,
        token_budget: int,
        ncd_sim: Sequence[Sequence[float]],
        reach_p: Sequence[Sequence[float]],
        exact_toks: Sequence[int],
        skel_toks: Sequence[int],
        baseline_tokens: int,
        sparse: Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]],
    ) -> Tuple[Dict[int, str], IBSelectionResult]:
        # Evaluate cost-normalized CELF, unit-gain greedy, and V35 SubmodularBudgetSelector portfolio
        m_norm = self._run_celf_pass(candidates, sparse, exact_toks, skel_toks, token_budget, True)
        m_unit = self._run_celf_pass(candidates, sparse, exact_toks, skel_toks, token_budget, False)
        best_modes = m_norm
        best_score, _ = self._eval_modes_sparse(m_norm, candidates, sparse)

        s_unit, _ = self._eval_modes_sparse(m_unit, candidates, sparse)
        if s_unit > best_score:
            best_modes = m_unit
            best_score = s_unit

        pinned_base: Dict[int, str] = {
            i: TIER_0_EXACT for i, c in enumerate(candidates) if c.pinned_tier0
        }
        pinned_toks = sum(exact_toks[i] for i in pinned_base)
        rem_toks = max(0, token_budget - pinned_toks)
        eff_w = sparse[0]
        unpinned_indices = [i for i, c in enumerate(candidates) if not c.pinned_tier0 and skel_toks[i] <= rem_toks]
        if len(unpinned_indices) > 24:
            unpinned_indices.sort(key=lambda idx: (-(eff_w[idx] / float(max(1, skel_toks[idx]))), idx))
            unpinned_indices = unpinned_indices[:24]
        if unpinned_indices and rem_toks > 0:
            submod_cands: List[str] = []
            submod_costs: Dict[str, float] = {}
            for i in unpinned_indices:
                k1 = f"{i}|1"
                submod_cands.append(k1)
                submod_costs[k1] = float(skel_toks[i])

            def _sub_util(sel_keys: Sequence[str]) -> float:
                trial = dict(pinned_base)
                for sk in sel_keys:
                    idx_s, _ = sk.split("|", 1)
                    trial[int(idx_s)] = TIER_1_AST_SKELETON
                val, _ = self._eval_modes_sparse(trial, candidates, sparse)
                return val

            from omega.v35_strategic_control import SubmodularBudgetSelector

            sb_res = SubmodularBudgetSelector().select(
                submod_cands,
                _sub_util,
                budget_k=len(unpinned_indices),
                costs=submod_costs,
                max_cost=float(rem_toks),
            )
            m_sub = dict(pinned_base)
            for sk in sb_res.get("selected", []):
                idx_s, _ = str(sk).split("|", 1)
                m_sub[int(idx_s)] = TIER_1_AST_SKELETON
            s_sub, _ = self._eval_modes_sparse(m_sub, candidates, sparse)
            if s_sub > best_score:
                best_modes = m_sub

        return best_modes, self._finalize_result(
            best_modes,
            candidates,
            ncd_sim,
            reach_p,
            exact_toks,
            skel_toks,
            baseline_tokens,
            sparse=sparse,
            milp_refined=False,
            backend="celf_ib",
        )

    def select_celf(
        self,
        candidates: Sequence[CandidateSymbolNode],
        *,
        token_budget: int,
    ) -> IBSelectionResult:
        budget_i = _require_non_neg_int("token_budget", token_budget)
        if not candidates:
            return IBSelectionResult(
                selected_items=(),
                selected_ids=(),
                pinned_ids_retained=(),
                pinned_retention_rate=1.0,
                required_recall=1.0,
                total_tokens_used=0,
                baseline_tokens=0,
                token_reduction_ratio=0.0,
                j_ib_score=0.0,
                risk_drop=0.0,
                milp_refined=False,
                solver_backend="celf_empty",
                is_authorization_grant=False,
            )

        ncd_sim, reach_p, exact_toks, skel_toks, baseline_tokens = self._build_pair_matrices(candidates)
        sparse = self._build_sparse_context(candidates, ncd_sim, reach_p)
        _, result = self._select_celf_prepared(
            candidates,
            token_budget=budget_i,
            ncd_sim=ncd_sim,
            reach_p=reach_p,
            exact_toks=exact_toks,
            skel_toks=skel_toks,
            baseline_tokens=baseline_tokens,
            sparse=sparse,
        )
        return result

    def _finalize_result(
        self,
        modes: Mapping[int, str],
        candidates: Sequence[CandidateSymbolNode],
        ncd_sim: Sequence[Sequence[float]],
        reach_p: Sequence[Sequence[float]],
        exact_toks: Sequence[int],
        skel_toks: Sequence[int],
        baseline_tokens: int,
        *,
        sparse: Optional[Tuple[List[float], List[float], List[float], List[List[Tuple[int, float]]], List[Dict[int, float]]]] = None,
        milp_refined: bool,
        backend: str,
    ) -> IBSelectionResult:
        if sparse is not None:
            j_score, risk_drop = self._eval_modes_sparse(modes, candidates, sparse)
        else:
            j_score, risk_drop = self.evaluate_j_ib(modes, candidates, ncd_sim, reach_p)
        items: List[Dict[str, Any]] = []
        sel_ids: List[str] = []
        pinned_total = 0
        pinned_ret: List[str] = []
        req_total = 0
        req_ret = 0
        used_tokens = 0

        for i, cand in enumerate(candidates):
            if cand.pinned_tier0:
                pinned_total += 1
            if cand.required:
                req_total += 1
            mode = modes.get(i)
            if mode is None:
                continue
            tok = exact_toks[i] if mode == TIER_0_EXACT else skel_toks[i]
            txt = cand.exact_text if mode == TIER_0_EXACT else (cand.skeleton_text or cand.exact_text)
            used_tokens += tok
            sel_ids.append(cand.node_id)
            if cand.pinned_tier0 and mode == TIER_0_EXACT:
                pinned_ret.append(cand.node_id)
            if cand.required:
                req_ret += 1
            items.append(
                {
                    "candidate_index": i,
                    "node_id": cand.node_id,
                    "module_path": cand.module_path,
                    "symbol_name": cand.symbol_name,
                    "tier": mode,
                    "pinned_tier0": cand.pinned_tier0,
                    "required": cand.required,
                    "tokens": tok,
                    "content": txt,
                    "is_authorization_grant": False,
                }
            )

        pin_rate = 1.0 if pinned_total == 0 else (len(pinned_ret) / float(pinned_total))
        req_rec = 1.0 if req_total == 0 else (req_ret / float(req_total))
        red_ratio = max(0.0, (baseline_tokens - used_tokens) / float(max(1, baseline_tokens)))

        return IBSelectionResult(
            selected_items=tuple(items),
            selected_ids=tuple(sel_ids),
            pinned_ids_retained=tuple(pinned_ret),
            pinned_retention_rate=round(pin_rate, 6),
            required_recall=round(req_rec, 6),
            total_tokens_used=used_tokens,
            baseline_tokens=baseline_tokens,
            token_reduction_ratio=round(red_ratio, 6),
            j_ib_score=round(j_score, 6),
            risk_drop=round(risk_drop, 6),
            milp_refined=milp_refined,
            solver_backend=backend,
            is_authorization_grant=False,
        )

    def select_optimal_pack(
        self,
        candidates: Sequence[CandidateSymbolNode],
        *,
        token_budget: int,
    ) -> IBSelectionResult:
        budget_i = _require_non_neg_int("token_budget", token_budget)
        if not candidates:
            return self.select_celf(candidates, token_budget=budget_i)

        ncd_sim, reach_p, exact_toks, skel_toks, baseline_tokens = self._build_pair_matrices(candidates)
        sparse = self._build_sparse_context(candidates, ncd_sim, reach_p)
        celf_modes, celf_res = self._select_celf_prepared(
            candidates,
            token_budget=budget_i,
            ncd_sim=ncd_sim,
            reach_p=reach_p,
            exact_toks=exact_toks,
            skel_toks=skel_toks,
            baseline_tokens=baseline_tokens,
            sparse=sparse,
        )
        if not self.use_milp_refinement:
            return celf_res

        pinned_modes: Dict[int, str] = {
            i: TIER_0_EXACT for i, c in enumerate(candidates) if c.pinned_tier0
        }
        pinned_tokens = sum(exact_toks[i] for i in pinned_modes)
        rem_budget = max(0, int(token_budget) - pinned_tokens)

        unpinned = [i for i, c in enumerate(candidates) if not c.pinned_tier0]
        if not unpinned or rem_budget <= 0:
            return celf_res

        # Rank unpinned frontier and refine top k <= min(12, milp_max_candidates // 2) binary pairs
        scored_unpinned = []
        for i in unpinned:
            w_eff = float(candidates[i].relevance_weight) * (1.5 if candidates[i].required else 1.0)
            scored_unpinned.append((w_eff / float(max(1, skel_toks[i])), w_eff, i))
        scored_unpinned.sort(key=lambda t: (-t[0], -t[1], t[2]))
        max_pairs = max(1, min(6, self.milp_max_candidates // 2, len(scored_unpinned)))
        frontier = [t[2] for t in scored_unpinned[:max_pairs]]

        # Discount linearized value by max similarity to higher-ranked frontier/pinned nodes
        covered_so_far: List[int] = list(pinned_modes.keys())
        c_vec: List[float] = []
        u_weights: List[float] = []
        for i in frontier:
            w_eff = float(candidates[i].relevance_weight) * (1.5 if candidates[i].required else 1.0)
            if candidates[i].required:
                uniq = 1.0
            else:
                max_dup = max((ncd_sim[i][j] for j in covered_so_far), default=0.0)
                uniq = max(0.05, 1.0 - self.gamma_redundancy * max_dup)
            u_weights.append(w_eff * uniq)
            covered_so_far.append(i)

        k = len(frontier)
        for idx in range(k):
            c_vec.append(u_weights[idx] * 0.86)
        for idx in range(k):
            c_vec.append(u_weights[idx] * 0.14)

        A_ub: List[List[float]] = []
        b_ub: List[float] = []
        budget_row = [0.0] * (2 * k)
        for r, ci in enumerate(frontier):
            budget_row[r] = float(skel_toks[ci])
            budget_row[k + r] = float(max(0, exact_toks[ci] - skel_toks[ci]))
        A_ub.append(budget_row)
        b_ub.append(float(rem_budget))

        for r in range(k):
            row = [0.0] * (2 * k)
            row[r] = -1.0
            row[k + r] = 1.0
            A_ub.append(row)
            b_ub.append(0.0)

        milp_modes: Dict[int, str] = {}
        adj_reach = sparse[3]
        milp_uncov: List[float] = [1.0] * len(candidates)
        for i in pinned_modes:
            self._apply_mode_sparse(i, TIER_0_EXACT, milp_modes, milp_uncov, adj_reach)

        used_milp = False
        try:
            from omega.v32_ml_stat_kalman import BranchAndBoundMILPSolver

            sol_dict = BranchAndBoundMILPSolver().solve(
                c=c_vec,
                A_ub=A_ub,
                b_ub=b_ub,
                binary_vars=tuple(range(2 * k)),
                maximize=True,
                max_nodes=250,
                tol=1e-6,
            )
            x = sol_dict.get("solution")
            if isinstance(x, (list, tuple)) and len(x) == 2 * k:
                spent = 0
                for r, ci in enumerate(frontier):
                    if x[r] >= 0.5:
                        want_exact = x[k + r] >= 0.5
                        tok = exact_toks[ci] if want_exact else skel_toks[ci]
                        if spent + tok <= rem_budget:
                            mode_r = TIER_0_EXACT if want_exact else TIER_1_AST_SKELETON
                            self._apply_mode_sparse(ci, mode_r, milp_modes, milp_uncov, adj_reach)
                            spent += tok
                        elif spent + skel_toks[ci] <= rem_budget:
                            self._apply_mode_sparse(ci, TIER_1_AST_SKELETON, milp_modes, milp_uncov, adj_reach)
                            spent += skel_toks[ci]
                # Greedily add remaining non-frontier candidates incrementally
                tail = [t[2] for t in scored_unpinned if t[2] not in milp_modes]
                for ci in tail:
                    rem = rem_budget - spent
                    if rem <= 0:
                        break
                    for cand_mode, cand_cost in (
                        (TIER_0_EXACT, exact_toks[ci]),
                        (TIER_1_AST_SKELETON, skel_toks[ci]),
                    ):
                        if cand_cost <= rem:
                            gain = self._marginal_gain_sparse(ci, cand_mode, milp_modes, milp_uncov, sparse)
                            if gain > 0.0:
                                self._apply_mode_sparse(ci, cand_mode, milp_modes, milp_uncov, adj_reach)
                                spent += cand_cost
                                break
                used_milp = True
        except (ValueError, TypeError, ArithmeticError, KeyError, IndexError, RuntimeError):
            used_milp = False

        j_celf, _ = self._eval_modes_sparse(celf_modes, candidates, sparse)
        j_milp, _ = self._eval_modes_sparse(milp_modes, candidates, sparse) if used_milp else (-math.inf, 0.0)

        if used_milp and j_milp >= j_celf:
            return self._finalize_result(
                milp_modes,
                candidates,
                ncd_sim,
                reach_p,
                exact_toks,
                skel_toks,
                baseline_tokens,
                sparse=sparse,
                milp_refined=True,
                backend="celf_plus_milp_bnb",
            )
        return self._finalize_result(
            celf_modes,
            candidates,
            ncd_sim,
            reach_p,
            exact_toks,
            skel_toks,
            baseline_tokens,
            sparse=sparse,
            milp_refined=used_milp,
            backend="celf_ib_milp_checked" if used_milp else "celf_ib",
        )

    def slice_and_pack_repository(
        self,
        files_by_path: Mapping[str, str],
        *,
        pinned_symbols: Sequence[str] = (),
        required_symbols: Sequence[str] = (),
        relevance_weights: Optional[Mapping[str, float]] = None,
        token_budget: int = 1024,
    ) -> IBSelectionResult:
        budget_i = _require_non_neg_int("token_budget", token_budget)
        slicer = ASTSkeletonSlicer()
        pin_set = set(pinned_symbols)
        req_set = set(required_symbols)
        weights = dict(relevance_weights or {})
        candidates: List[CandidateSymbolNode] = []

        for path in sorted(files_by_path.keys()):
            src = files_by_path[path]
            sliced = slicer.slice_module(
                src,
                module_path=path,
                pinned_symbols=pinned_symbols,
                target_symbols=(),
            )
            pinned_classes: Set[str] = set()
            req_classes: Set[str] = set()
            for sym in sliced.symbols:
                if sym.kind == "class":
                    if sym.symbol_id in pin_set or sym.name in pin_set or f"{path}:{sym.name}" in pin_set:
                        pinned_classes.add(sym.name)
                    if sym.symbol_id in req_set or sym.name in req_set or f"{path}:{sym.name}" in req_set:
                        req_classes.add(sym.name)

            for sym in sliced.symbols:
                if sym.kind == "class" and any(
                    s.kind == "method" and s.module_path == path and s.name.startswith(f"{sym.name}.")
                    for s in sliced.symbols
                ):
                    # Pack individual methods cleanly; parent class pin/req flags propagate below
                    continue
                bare_name = sym.name.split(".", 1)[-1]
                parent_cls = sym.name.split(".", 1)[0] if "." in sym.name else ""
                is_pin = (
                    (sym.symbol_id in pin_set)
                    or (sym.name in pin_set)
                    or (bare_name in pin_set)
                    or (parent_cls in pinned_classes)
                )
                is_req = (
                    is_pin
                    or (sym.symbol_id in req_set)
                    or (sym.name in req_set)
                    or (bare_name in req_set)
                    or (parent_cls in req_classes)
                )
                default_w = 10.0 if is_pin else (6.0 if is_req else 1.5)
                w = float(weights.get(sym.symbol_id, weights.get(sym.name, default_w)))
                candidates.append(
                    CandidateSymbolNode(
                        node_id=sym.symbol_id,
                        module_path=path,
                        symbol_name=sym.name,
                        exact_text=sym.exact_source,
                        skeleton_text=sym.skeleton_source,
                        relevance_weight=w,
                        pinned_tier0=is_pin,
                        required=is_req,
                        content_hash=sym.abi_hash,
                        is_authorization_grant=False,
                    )
                )

        return self.select_optimal_pack(candidates, token_budget=budget_i)
