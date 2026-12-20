"""V34 OMEGA-SYNTHESIS Pillar II: Compositional Assume-Guarantee Multi-Agent Swarm
& AST-Aware 3-Way Semantic Patch Merger.

Composes over V31 `VCGAllocator`, V31 `CognitiveCouncilOrchestrator`, V33
`TopoProgramWorldGraph` / `SpectralRepoAnalyzer`, V33 `NeuroSymbolicPatchGate`,
and V34 Pillar I `ProofCarryingPatchCompiler` using pure Python stdlib.
"""

from __future__ import annotations

import ast
import hashlib
import math
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .v31_cognition_strategy import VCGAllocator
from .v31_os import CognitiveCouncilOrchestrator
from .v33_formal_dbm_dpllt import NeuroSymbolicPatchGate
from .v33_spectral_context import SpectralRepoAnalyzer
from .v33_topo_spectral_context import TopoProgramWorldGraph
from .v34_sygus_pcc import ProofCarryingPatchCompiler


@dataclass(frozen=True)
class AssumeGuaranteeContract:
    """Module-level formal Assume-Guarantee (M_i, A_i, G_i) decomposition contract."""

    module_id: str
    owned_files: Tuple[str, ...]
    assumptions: Dict[str, Any]
    guarantees: Dict[str, Any]
    imports_from: Tuple[str, ...]
    exports: Tuple[str, ...]
    topological_layer: int
    estimated_tokens: int
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("AssumeGuaranteeContract never expands execution authority")


class AssumeGuaranteeDecomposer:
    """Decomposes multi-module repositories into Assume-Guarantee contracts (M_i, A_i, G_i)."""

    CONTRACT_VERSION: str = "1.0"

    @staticmethod
    def canonical_signature_hash(sig_info: Mapping[str, Any]) -> str:
        """Compute deterministic short SHA-256 ABI digest over canonical parameter specification."""
        import json

        encoded = json.dumps(dict(sig_info), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()[:16]

    @staticmethod
    def _path_to_module_id(mod_key: str) -> str:
        cleaned = mod_key.replace("\\", "/").strip("/")
        if cleaned.endswith(".py"):
            cleaned = cleaned[:-3]
        parts = [p for p in cleaned.split("/") if p]
        if parts and parts[-1] == "__init__" and len(parts) > 1:
            parts = parts[:-1]
        return ".".join(parts)

    @classmethod
    def _resolve_import_target(
        cls,
        src_mod_id: str,
        raw_mod: Optional[str],
        level: int,
        available_ids: Mapping[str, str],
        *,
        src_is_init: bool = False,
    ) -> Optional[str]:
        if level > 0:
            parts = [p for p in src_mod_id.split(".") if p]
            up = max(0, level - 1) if src_is_init else level
            if up > len(parts):
                return None
            pkg_parts = parts[: len(parts) - up] if up > 0 else list(parts)
            target_mod = ".".join(pkg_parts + ([raw_mod] if raw_mod else []))
            return available_ids.get(target_mod) if target_mod else None
        else:
            target_mod = raw_mod or ""
        if not target_mod:
            return None
        if target_mod in available_ids:
            return available_ids[target_mod]
        # Only suffix-match multi-segment qualified imports so top-level stdlib names
        # (e.g. `import math`) are never shadowed by nested repo modules (`pkg.math`).
        if "." in target_mod:
            for cand_id, canonical in sorted(available_ids.items()):
                if cand_id.endswith(f".{target_mod}"):
                    return canonical
        return None

    @classmethod
    def _extract_fn_guarantee(cls, node: ast.FunctionDef | ast.AsyncFunctionDef, *, is_method: bool = False) -> Dict[str, Any]:
        decs = [ast.unparse(d).split(".")[-1] for d in node.decorator_list]
        is_static = "staticmethod" in decs
        posonly = list(node.args.posonlyargs)
        reg = list(node.args.args)
        all_pos = posonly + reg
        drop = 1 if (is_method and not is_static and all_pos) else 0
        eff_pos = all_pos[drop:]
        eff_posonly_cnt = max(0, len(posonly) - drop)
        n_def = len(node.args.defaults)
        min_pos = max(0, (len(all_pos) - n_def) - drop)
        kwonly = list(node.args.kwonlyargs)
        kw_req = sorted(k.arg for k, d in zip(kwonly, node.args.kw_defaults) if d is None)
        pos_names = [a.arg for a in eff_pos]
        kw_allowed = sorted({a.arg for a in eff_pos[eff_posonly_cnt:]} | {k.arg for k in kwonly})
        ret_ann = ast.unparse(node.returns).strip() if node.returns is not None else ""
        spec = {
            "pos_names": pos_names,
            "posonly_count": eff_posonly_cnt,
            "min_pos_required": min_pos,
            "max_pos_allowed": None if node.args.vararg is not None else len(eff_pos),
            "kw_allowed": kw_allowed,
            "kwonly_req": kw_req,
            "has_vararg": node.args.vararg is not None,
            "has_varkw": node.args.kwarg is not None,
            "return_ann": ret_ann,
        }
        spec["sig_hash"] = cls.canonical_signature_hash(spec)
        return spec

    @classmethod
    def decompose_workspace(
        cls,
        *,
        module_sources: Optional[Mapping[str, str]] = None,
        repo_root: Optional[Path] = None,
        max_files: int = 250,
    ) -> Dict[str, Any]:
        """Extract typed (M_i, A_i, G_i) contracts and topological dependency strata."""
        t0 = time.perf_counter()

        def _fail(reason: str) -> Dict[str, Any]:
            return {
                "decomposed": False,
                "valid": False,
                "verified": False,
                "reason": reason,
                "contracts": [],
                "cycles": [],
                "parallel_waves": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        raw_sources: Dict[str, str] = {}
        file_map: Dict[str, str] = {}
        if module_sources is not None:
            if not isinstance(module_sources, Mapping) or not module_sources:
                return _fail("empty_or_invalid_module_sources")
            for k, v in module_sources.items():
                if not isinstance(k, str) or not k.strip() or not isinstance(v, str):
                    return _fail("invalid_module_source_entry")
                mod_id = cls._path_to_module_id(k) or k.strip()
                raw_sources[mod_id] = v
                file_map[mod_id] = k.strip()
        elif repo_root is not None:
            if isinstance(repo_root, bool) or not isinstance(repo_root, (str, Path)):
                return _fail("invalid_repo_root")
            root_p = Path(repo_root)
            if not root_p.is_dir():
                return _fail("repo_root_not_directory")
            if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files <= 0:
                return _fail("invalid_max_files")
            wg = TopoProgramWorldGraph(root_p)
            wg.build_from_repo(max_files=max_files)
            for nid, ndata in sorted(wg.nodes.items()):
                if ndata.get("kind") == "module":
                    rel = str(ndata.get("path", ""))
                    if rel.endswith(".py"):
                        read_res = wg._safe_read_repo_file(wg.root / rel)
                        if read_res is not None:
                            mod_id = cls._path_to_module_id(rel)
                            raw_sources[mod_id] = read_res[2]
                            file_map[mod_id] = rel
            if not raw_sources:
                return _fail("no_python_modules_in_repo")
        else:
            return _fail("missing_module_sources_and_repo_root")

        parsed: Dict[str, ast.Module] = {}
        for mod_id, src in sorted(raw_sources.items()):
            try:
                parsed[mod_id] = ast.parse(src)
            except SyntaxError as exc:
                return _fail(f"syntax_error:{mod_id}:{exc.lineno}")

        is_pkg_init: Dict[str, bool] = {
            mid: (file_map[mid].replace("\\", "/").endswith("/__init__.py") or file_map[mid].replace("\\", "/") == "__init__.py")
            for mid in file_map
        }

        available_ids: Dict[str, str] = {m: m for m in parsed}

        guarantees_by_mod: Dict[str, Dict[str, Any]] = {}
        exports_by_mod: Dict[str, Tuple[str, ...]] = {}
        assumptions_by_mod: Dict[str, Dict[str, Any]] = {}
        deps_by_mod: Dict[str, List[str]] = {}
        directed_edges: List[Tuple[str, str]] = []

        for mod_id, tree in sorted(parsed.items()):
            g_syms: Dict[str, Any] = {}
            explicit_all: Optional[List[str]] = None
            export_names: List[str] = []
            mod_aliases: Dict[str, str] = {}
            sym_aliases: Dict[str, Tuple[str, str]] = {}
            req_by_provider: Dict[str, Dict[str, Any]] = {}

            for stmt in tree.body:
                if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    g_syms[stmt.name] = cls._extract_fn_guarantee(stmt, is_method=False)
                    if not stmt.name.startswith("_"):
                        export_names.append(stmt.name)
                elif isinstance(stmt, ast.ClassDef):
                    methods: Dict[str, Any] = {}
                    for body_item in stmt.body:
                        if isinstance(body_item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            methods[body_item.name] = cls._extract_fn_guarantee(body_item, is_method=True)
                    cls_entry: Dict[str, Any] = {"kind": "class", "methods": methods}
                    init_g = methods.get("__init__")
                    if isinstance(init_g, Mapping):
                        for k_abi in (
                            "pos_names",
                            "posonly_count",
                            "min_pos_required",
                            "max_pos_allowed",
                            "kw_allowed",
                            "kwonly_req",
                            "has_vararg",
                            "has_varkw",
                            "sig_hash",
                        ):
                            if k_abi in init_g:
                                cls_entry[k_abi] = init_g[k_abi]
                    g_syms[stmt.name] = cls_entry
                    if not stmt.name.startswith("_"):
                        export_names.append(stmt.name)
                elif isinstance(stmt, ast.Assign):
                    for tgt in stmt.targets:
                        if isinstance(tgt, ast.Name):
                            if tgt.id == "__all__" and isinstance(stmt.value, (ast.List, ast.Tuple)):
                                items = [
                                    str(elt.value)
                                    for elt in stmt.value.elts
                                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                                ]
                                explicit_all = items
                            elif not tgt.id.startswith("_"):
                                g_syms[tgt.id] = {"kind": "constant"}
                                export_names.append(tgt.id)
                elif isinstance(stmt, ast.Import):
                    for al in stmt.names:
                        tgt_mod = cls._resolve_import_target(mod_id, al.name, 0, available_ids)
                        if tgt_mod and tgt_mod != mod_id:
                            local = (al.asname or al.name).strip()
                            mod_aliases[local] = tgt_mod
                            req_by_provider.setdefault(tgt_mod, {"symbols": set(), "calls": []})
                elif isinstance(stmt, ast.ImportFrom):
                    raw_m = stmt.module
                    lvl = int(stmt.level or 0)
                    src_init = is_pkg_init.get(mod_id, False)
                    if raw_m is None and lvl > 0:
                        pkg_tgt = cls._resolve_import_target(mod_id, None, lvl, available_ids, src_is_init=src_init)
                        for al in stmt.names:
                            if al.name == "*":
                                continue
                            sub_tgt = cls._resolve_import_target(mod_id, al.name, lvl, available_ids, src_is_init=src_init)
                            local = (al.asname or al.name).strip()
                            if sub_tgt and sub_tgt != mod_id:
                                mod_aliases[local] = sub_tgt
                                req_by_provider.setdefault(sub_tgt, {"symbols": set(), "calls": []})
                            elif pkg_tgt and pkg_tgt != mod_id:
                                ent = req_by_provider.setdefault(pkg_tgt, {"symbols": set(), "calls": []})
                                ent["symbols"].add(al.name)
                                sym_aliases[local] = (pkg_tgt, al.name)
                    else:
                        tgt_mod = cls._resolve_import_target(mod_id, raw_m, lvl, available_ids, src_is_init=src_init)
                        for al in stmt.names:
                            if al.name == "*":
                                continue
                            local = (al.asname or al.name).strip()
                            sub_cand = f"{raw_m}.{al.name}" if raw_m else al.name
                            sub_tgt = cls._resolve_import_target(mod_id, sub_cand, lvl, available_ids, src_is_init=src_init)
                            if sub_tgt and sub_tgt != mod_id and sub_tgt in parsed:
                                mod_aliases[local] = sub_tgt
                                req_by_provider.setdefault(sub_tgt, {"symbols": set(), "calls": []})
                            elif tgt_mod and tgt_mod != mod_id:
                                ent = req_by_provider.setdefault(tgt_mod, {"symbols": set(), "calls": []})
                                ent["symbols"].add(al.name)
                                sym_aliases[local] = (tgt_mod, al.name)

            def _attr_chain(expr: ast.expr) -> Optional[List[str]]:
                parts: List[str] = []
                cur: ast.expr = expr
                while isinstance(cur, ast.Attribute):
                    parts.append(cur.attr)
                    cur = cur.value
                if isinstance(cur, ast.Name):
                    parts.append(cur.id)
                    parts.reverse()
                    return parts
                return None

            # Collect cross-module call assumptions inside AST
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    target_pair: Optional[Tuple[str, str]] = None
                    if isinstance(node.func, ast.Name) and node.func.id in sym_aliases:
                        target_pair = sym_aliases[node.func.id]
                    elif isinstance(node.func, ast.Attribute):
                        chain = _attr_chain(node.func)
                        if chain and len(chain) >= 2:
                            mod_prefix = ".".join(chain[:-1])
                            mod_tgt = mod_aliases.get(mod_prefix)
                            if mod_tgt:
                                target_pair = (mod_tgt, chain[-1])
                    if target_pair is not None:
                        p_mod, p_sym = target_pair
                        ent = req_by_provider.setdefault(p_mod, {"symbols": set(), "calls": []})
                        ent["symbols"].add(p_sym)
                        has_star = any(isinstance(a, ast.Starred) for a in node.args)
                        has_kw = any(kw.arg is None for kw in node.keywords)
                        pos_cnt = sum(1 for a in node.args if not isinstance(a, ast.Starred))
                        kw_names = sorted(kw.arg for kw in node.keywords if kw.arg is not None)
                        ent["calls"].append(
                            {
                                "symbol": p_sym,
                                "pos_count": pos_cnt,
                                "kw_names": kw_names,
                                "has_starargs": has_star,
                                "has_kwargs": has_kw,
                            }
                        )

            norm_assumptions: Dict[str, Any] = {}
            deps: List[str] = []
            for p_mod in sorted(req_by_provider):
                deps.append(p_mod)
                directed_edges.append((mod_id, p_mod))
                norm_assumptions[p_mod] = {
                    "symbols": sorted(req_by_provider[p_mod]["symbols"]),
                    "calls": req_by_provider[p_mod]["calls"],
                }

            guarantees_by_mod[mod_id] = g_syms
            exports_by_mod[mod_id] = tuple(dict.fromkeys(explicit_all if explicit_all is not None else export_names))
            assumptions_by_mod[mod_id] = norm_assumptions
            deps_by_mod[mod_id] = sorted(deps)

        mod_list = sorted(parsed.keys())
        cycles = SpectralRepoAnalyzer.tarjan_scc(mod_list, directed_edges)
        layers: Dict[str, int] = {m: 0 for m in mod_list}
        if not cycles:
            # Relax longest-path DAG layer (leaf providers = layer 0, dependents strictly higher)
            for _ in range(len(mod_list)):
                changed = False
                for m in mod_list:
                    if deps_by_mod[m]:
                        nxt = 1 + max(layers[d] for d in deps_by_mod[m])
                        if nxt != layers[m]:
                            layers[m] = nxt
                            changed = True
                if not changed:
                    break

        contracts: List[Dict[str, Any]] = []
        wave_map: Dict[int, List[str]] = {}
        for m in mod_list:
            tok_est = max(1, len(raw_sources[m]) // 4)
            c_obj = AssumeGuaranteeContract(
                module_id=m,
                owned_files=(file_map[m],),
                assumptions=assumptions_by_mod[m],
                guarantees=guarantees_by_mod[m],
                imports_from=tuple(deps_by_mod[m]),
                exports=exports_by_mod[m],
                topological_layer=layers[m],
                estimated_tokens=tok_est,
                is_authorization_grant=False,
            )
            contracts.append(asdict(c_obj))
            wave_map.setdefault(layers[m], []).append(m)

        parallel_waves = [sorted(wave_map[k]) for k in sorted(wave_map)] if not cycles else []
        ag_check = cls.verify_assume_guarantee(contracts, module_sources=raw_sources)
        return {
            "decomposed": True,
            "valid": True,
            "verified": bool(ag_check["verified"]),
            "contract_count": len(contracts),
            "contracts": contracts,
            "cycles": cycles,
            "parallel_waves": parallel_waves,
            "verification": ag_check,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def verify_assume_guarantee(
        cls,
        contracts: Sequence[Mapping[str, Any]],
        *,
        module_sources: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        """Check whether module guarantees discharge all cross-module assumptions without cycles."""
        t0 = time.perf_counter()
        if not isinstance(contracts, Sequence) or isinstance(contracts, (str, bytes)) or not contracts:
            return {
                "verified": False,
                "valid": False,
                "violations": [{"kind": "empty_contracts"}],
                "cycles": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        by_mod: Dict[str, Mapping[str, Any]] = {}
        owned_seen: Dict[str, str] = {}
        violations: List[Dict[str, Any]] = []
        directed_edges: List[Tuple[str, str]] = []

        for c in contracts:
            if not isinstance(c, Mapping):
                violations.append({"kind": "invalid_contract_entry"})
                continue
            if c.get("is_authorization_grant") is True:
                violations.append({"kind": "authorization_grant_forbidden", "module": c.get("module_id")})
            mid = str(c.get("module_id", "")).strip()
            if not mid:
                violations.append({"kind": "empty_module_id"})
                continue
            if mid in by_mod:
                violations.append({"kind": "duplicate_module_contract", "module": mid})
            by_mod[mid] = c
            for fp in c.get("owned_files", ()):
                f_str = str(fp)
                if f_str in owned_seen and owned_seen[f_str] != mid:
                    violations.append(
                        {"kind": "overlapping_file_ownership", "file": f_str, "modules": [owned_seen[f_str], mid]}
                    )
                owned_seen[f_str] = mid
            for dep in c.get("imports_from", ()):
                directed_edges.append((mid, str(dep)))

        cycles = SpectralRepoAnalyzer.tarjan_scc(sorted(by_mod.keys()), directed_edges)
        if cycles:
            violations.append({"kind": "circular_module_dependency", "cycles": cycles})

        for mid, c in sorted(by_mod.items()):
            assump = c.get("assumptions")
            if not isinstance(assump, Mapping):
                violations.append({"kind": "invalid_assumptions", "module": mid})
                continue
            for p_mod, spec in sorted(assump.items()):
                if p_mod not in by_mod:
                    violations.append({"kind": "missing_provider_module", "consumer": mid, "provider": p_mod})
                    continue
                p_guarantees = by_mod[p_mod].get("guarantees") or {}
                req_syms = spec.get("symbols", []) if isinstance(spec, Mapping) else list(spec or [])
                for sym in req_syms:
                    if sym not in p_guarantees:
                        violations.append(
                            {
                                "kind": "missing_guaranteed_symbol",
                                "consumer": mid,
                                "provider": p_mod,
                                "symbol": sym,
                            }
                        )
                if isinstance(spec, Mapping):
                    for call in spec.get("calls", []):
                        sym = call.get("symbol", "")
                        if sym not in p_guarantees or not isinstance(p_guarantees[sym], Mapping):
                            continue
                        g = p_guarantees[sym]
                        if "min_pos_required" not in g:
                            continue
                        if call.get("has_starargs") or call.get("has_kwargs"):
                            continue
                        pos_cnt = int(call.get("pos_count", 0))
                        kw_names = set(call.get("kw_names", ()))
                        req_total = int(g.get("min_pos_required", 0))
                        posonly_cnt = int(g.get("posonly_count", 0))
                        pos_names = list(g.get("pos_names", ()))
                        kw_fillable = set(pos_names[posonly_cnt:req_total])
                        provided_req = set(pos_names[: min(pos_cnt, req_total)]) | (kw_names & kw_fillable)
                        if len(provided_req) < req_total:
                            violations.append(
                                {
                                    "kind": "assume_guarantee_missing_required_arg",
                                    "consumer": mid,
                                    "provider": p_mod,
                                    "symbol": sym,
                                }
                            )
                        max_pos = g.get("max_pos_allowed")
                        if max_pos is not None and pos_cnt > int(max_pos):
                            violations.append(
                                {
                                    "kind": "assume_guarantee_too_many_pos_args",
                                    "consumer": mid,
                                    "provider": p_mod,
                                    "symbol": sym,
                                    "got": pos_cnt,
                                    "max_allowed": max_pos,
                                }
                            )
                        filled_pos_kw = set(pos_names[posonly_cnt : min(pos_cnt, len(pos_names))]) & kw_names
                        if filled_pos_kw:
                            violations.append(
                                {
                                    "kind": "assume_guarantee_duplicate_argument",
                                    "consumer": mid,
                                    "provider": p_mod,
                                    "symbol": sym,
                                    "duplicate": sorted(filled_pos_kw),
                                }
                            )
                        if not g.get("has_varkw", False):
                            allowed_kw = set(g.get("kw_allowed", ()))
                            unknown_kw = kw_names - allowed_kw
                            if unknown_kw:
                                violations.append(
                                    {
                                        "kind": "assume_guarantee_unexpected_kwarg",
                                        "consumer": mid,
                                        "provider": p_mod,
                                        "symbol": sym,
                                        "unexpected": sorted(unknown_kw),
                                    }
                                )
                        kw_req = set(g.get("kwonly_req", ()))
                        missing_kw = kw_req - kw_names
                        if missing_kw:
                            violations.append(
                                {
                                    "kind": "assume_guarantee_missing_kwonly",
                                    "consumer": mid,
                                    "provider": p_mod,
                                    "symbol": sym,
                                    "missing": sorted(missing_kw),
                                }
                            )

        if module_sources is not None:
            comp_cliff = NeuroSymbolicPatchGate.verify_composition_cliff(dict(module_sources))
            if not comp_cliff.get("verified"):
                for v in comp_cliff.get("violations", []):
                    violations.append({"kind": f"composition_cliff:{v.get('kind')}", "detail": v})

        return {
            "verified": len(violations) == 0,
            "valid": True,
            "violations": violations,
            "cycles": cycles,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


@dataclass(frozen=True)
class SpecialistAllocationPlan:
    """Truthful VCG specialist-to-module allocation with conservation-capped token budgets."""

    assignments: Dict[str, str]
    token_budgets: Dict[str, int]
    payments: Dict[str, float]
    agent_utilities: Dict[str, float]
    total_social_welfare: float
    total_budget_allocated: int
    total_budget_cap: int
    dominant_strategy_truthful: bool
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("SpecialistAllocationPlan never expands execution authority")


class SwarmVCGBudgetAllocator:
    """VCG mechanism allocator assigning Assume-Guarantee sub-tasks & compute budgets to specialists."""

    ALLOCATION_VERSION: str = "1.0"

    @staticmethod
    def score_specialist_bid(
        *,
        domain_affinity: float,
        estimated_success_prob: float,
        historical_brier: float,
        requested_tokens: int,
        contract_tokens: int,
    ) -> float:
        """Compute bounded positive valuation bid v_i(m) balancing calibrated skill and token efficiency."""
        aff = max(0.0, min(1.0, float(domain_affinity)))
        prob = max(0.0, min(1.0, float(estimated_success_prob)))
        brier_penalty = max(0.05, min(1.0, 1.0 - float(historical_brier)))
        eff = float(max(1, contract_tokens)) / float(max(1, requested_tokens))
        eff_clipped = min(2.0, max(0.1, eff))
        return round(10.0 * (0.45 * aff + 0.55 * prob) * brier_penalty * (0.5 + 0.5 * eff_clipped), 6)

    @classmethod
    def allocate_swarm_tasks(
        cls,
        *,
        contracts: Sequence[Mapping[str, Any]],
        specialists: Sequence[Mapping[str, Any]],
        total_token_budget: int = 4096,
    ) -> Dict[str, Any]:
        """Allocate disjoint module contracts to specialist agents using V31 VCGAllocator."""
        t0 = time.perf_counter()

        def _fail(reason: str) -> Dict[str, Any]:
            return {
                "allocated": False,
                "valid": False,
                "reason": reason,
                "assignments": {},
                "module_owners": {},
                "token_budgets": {},
                "payments": {},
                "agent_utilities": {},
                "total_social_welfare": 0.0,
                "total_budget_allocated": 0,
                "dominant_strategy_truthful": False,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if not isinstance(contracts, Sequence) or isinstance(contracts, (str, bytes)) or not contracts:
            return _fail("empty_or_invalid_contracts")
        if not isinstance(specialists, Sequence) or isinstance(specialists, (str, bytes)) or not specialists:
            return _fail("empty_or_invalid_specialists")
        if isinstance(total_token_budget, bool) or not isinstance(total_token_budget, int) or total_token_budget <= 0:
            return _fail("invalid_total_token_budget")

        slot_names: List[str] = []
        contract_tokens: Dict[str, int] = {}
        contract_tags: Dict[str, Set[str]] = {}
        for c in contracts:
            if not isinstance(c, Mapping):
                return _fail("invalid_contract_entry")
            if c.get("is_authorization_grant") is True:
                return _fail("authorization_grant_forbidden")
            mid = str(c.get("module_id", "")).strip()
            if not mid or mid in contract_tokens:
                return _fail("empty_or_duplicate_module_id")
            et = c.get("estimated_tokens", 100)
            if isinstance(et, bool) or not isinstance(et, (int, float)) or not math.isfinite(float(et)) or float(et) <= 0:
                return _fail(f"invalid_contract_tokens:{mid}")
            slot_names.append(mid)
            contract_tokens[mid] = max(1, int(round(float(et))))
            raw_tags = c.get("tags", ())
            if raw_tags is None:
                tags: set[str] = set()
            elif isinstance(raw_tags, (list, tuple, set, frozenset)):
                tags = {str(t).lower() for t in raw_tags}
            else:
                return _fail(f"invalid_contract_tags:{mid}")
            tags.add(mid.lower())
            tags.update(part.lower() for part in mid.replace(".", "_").split("_") if part)
            contract_tags[mid] = tags

        agent_bids: Dict[str, List[float]] = {}
        for sp in specialists:
            if not isinstance(sp, Mapping):
                return _fail("invalid_specialist_entry")
            if sp.get("is_authorization_grant") is True:
                return _fail("authorization_grant_forbidden")
            aid = str(sp.get("agent_id", "")).strip()
            if not aid or aid in agent_bids:
                return _fail("empty_or_duplicate_agent_id")
            explicit = sp.get("explicit_bids")
            if explicit is not None and not isinstance(explicit, Mapping):
                return _fail(f"invalid_explicit_bids:{aid}")

            brier_raw = sp.get("historical_brier", 0.15)
            prob_raw = sp.get("success_prob", 0.80)
            req_tok_raw = sp.get("requested_tokens", 256)
            for num_name, num_v in (("historical_brier", brier_raw), ("success_prob", prob_raw), ("requested_tokens", req_tok_raw)):
                if isinstance(num_v, bool) or not isinstance(num_v, (int, float)) or not math.isfinite(float(num_v)):
                    return _fail(f"invalid_specialist_{num_name}:{aid}")
            if float(req_tok_raw) <= 0:
                return _fail(f"non_positive_requested_tokens:{aid}")

            aff_map = sp.get("affinity") if isinstance(sp.get("affinity"), Mapping) else {}
            raw_sp_tags = sp.get("specialty_tags", ())
            if raw_sp_tags is None:
                sp_tags: set[str] = set()
            elif isinstance(raw_sp_tags, (list, tuple, set, frozenset)):
                sp_tags = {str(t).lower() for t in raw_sp_tags}
            else:
                return _fail(f"invalid_specialist_tags:{aid}")
            bids_vec: List[float] = []
            for mid in slot_names:
                if explicit is not None and mid in explicit:
                    bv = explicit[mid]
                    if isinstance(bv, bool) or not isinstance(bv, (int, float)) or not math.isfinite(float(bv)) or float(bv) < 0.0:
                        return _fail(f"invalid_explicit_bid_value:{aid}:{mid}")
                    bids_vec.append(round(float(bv), 6))
                else:
                    if mid in aff_map:
                        aff_val = aff_map[mid]
                        if isinstance(aff_val, bool) or not isinstance(aff_val, (int, float)) or not math.isfinite(float(aff_val)):
                            return _fail(f"invalid_affinity_value:{aid}:{mid}")
                        dom_aff = max(0.0, min(1.0, float(aff_val)))
                    elif sp_tags:
                        inter = len(sp_tags & contract_tags[mid])
                        union = max(1, len(sp_tags | contract_tags[mid]))
                        dom_aff = max(0.15, float(inter) / float(union))
                    else:
                        dom_aff = 0.5
                    bids_vec.append(
                        cls.score_specialist_bid(
                            domain_affinity=dom_aff,
                            estimated_success_prob=float(prob_raw),
                            historical_brier=max(0.0, min(1.0, float(brier_raw))),
                            requested_tokens=max(1, int(round(float(req_tok_raw)))),
                            contract_tokens=contract_tokens[mid],
                        )
                    )
            agent_bids[aid] = bids_vec

        vcg = VCGAllocator.allocate_slots(slot_names=slot_names, agent_bids=agent_bids)
        if vcg.get("status") != "SOLVED":
            return _fail(f"vcg_failed:{vcg.get('status')}")

        assignments = {str(k): (None if v is None else str(v)) for k, v in vcg.get("assignments", {}).items()}
        payments = {str(k): round(float(v), 6) for k, v in vcg.get("payments", {}).items()}
        utilities = {str(k): round(float(v), 6) for k, v in vcg.get("agent_utilities", {}).items()}
        module_owners = {mid: aid for aid, mid in assignments.items() if mid is not None}

        # Largest-remainder conservation-preserving token budget allocation across assigned modules
        token_budgets: Dict[str, int] = {}
        assigned_mods = [m for m in slot_names if m in module_owners]
        if assigned_mods:
            raw_bids: Dict[str, float] = {}
            max_bid = 1.0
            for mid in assigned_mods:
                aid = module_owners[mid]
                slot_idx = slot_names.index(mid)
                wb = max(0.05, float(agent_bids[aid][slot_idx]))
                raw_bids[mid] = wb
                if wb > max_bid:
                    max_bid = wb
            scale_div = (max_bid / 1e100) if max_bid > 1e100 else 1.0
            weights: Dict[str, float] = {
                mid: 0.65 * (float(contract_tokens[mid]) / scale_div) + 0.35 * ((raw_bids[mid] / scale_div) * 50.0)
                for mid in assigned_mods
            }
            w_sum = max(1e-12, sum(weights.values()))
            exact = {mid: (float(total_token_budget) * weights[mid] / w_sum) for mid in assigned_mods}
            floors = {mid: int(math.floor(exact[mid])) for mid in assigned_mods}
            rem = total_token_budget - sum(floors.values())
            order = sorted(assigned_mods, key=lambda m: (-(exact[m] - floors[m]), m))
            for idx in range(max(0, rem)):
                floors[order[idx % len(order)]] += 1
            token_budgets = floors

        plan = SpecialistAllocationPlan(
            assignments={k: v for k, v in assignments.items() if v is not None},
            token_budgets=token_budgets,
            payments=payments,
            agent_utilities=utilities,
            total_social_welfare=round(float(vcg.get("total_social_welfare", 0.0)), 6),
            total_budget_allocated=sum(token_budgets.values()),
            total_budget_cap=total_token_budget,
            dominant_strategy_truthful=bool(vcg.get("dominant_strategy_truthful", False)),
            is_authorization_grant=False,
        )
        return {
            "allocated": True,
            "valid": True,
            "status": "VCG_ALLOCATED",
            "plan": asdict(plan),
            "assignments": dict(assignments),
            "module_owners": module_owners,
            "token_budgets": dict(token_budgets),
            "payments": payments,
            "agent_utilities": utilities,
            "total_social_welfare": plan.total_social_welfare,
            "total_budget_allocated": plan.total_budget_allocated,
            "total_budget_cap": total_token_budget,
            "unassigned_modules": [m for m in slot_names if m not in module_owners],
            "dominant_strategy_truthful": plan.dominant_strategy_truthful,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class SemanticASTPatchMerger:
    """AST-aware 3-way semantic patch merger fusing imports, functions, classes, and methods."""

    MERGER_VERSION: str = "1.0"

    @staticmethod
    def ast_node_fingerprint(node: ast.AST) -> str:
        """Canonical AST structural fingerprint ignoring formatting and whitespace."""
        return hashlib.sha256(ast.dump(node, annotate_fields=True, include_attributes=False).encode("utf-8")).hexdigest()[:16]

    @classmethod
    def extract_semantic_units(cls, source: str) -> Dict[str, Any]:
        """Parse Python source into ordered imports, module statements, functions, and class methods."""
        if not isinstance(source, str):
            return {"valid": False, "reason": "source_not_str", "is_authorization_grant": False}
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            return {"valid": False, "reason": f"syntax_error:{exc.lineno}", "is_authorization_grant": False}

        docstring = ast.get_docstring(tree, clean=False)
        imports: List[Tuple[str, str]] = []
        units: List[Dict[str, Any]] = []
        start_idx = 0
        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        ):
            start_idx = 1

        seen_fn_counts: Dict[str, int] = {}
        seen_overload_counts: Dict[str, int] = {}
        seen_stmt_calls: Dict[str, int] = {}
        seen_stmt_kinds: Dict[str, int] = {}
        for stmt in tree.body[start_idx:]:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                text = ast.unparse(stmt)
                imports.append((cls.ast_node_fingerprint(stmt), text))
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decs_fn = [ast.unparse(d).split(".")[-1].strip() for d in stmt.decorator_list]
                if "overload" in decs_fn:
                    ov_idx = seen_overload_counts.get(stmt.name, 0)
                    seen_overload_counts[stmt.name] = ov_idx + 1
                    fn_uid = f"fn:{stmt.name}@overload#{ov_idx}"
                else:
                    fn_idx = seen_fn_counts.get(stmt.name, 0)
                    seen_fn_counts[stmt.name] = fn_idx + 1
                    fn_uid = f"fn:{stmt.name}" if fn_idx == 0 else f"fn:{stmt.name}#{fn_idx}"
                units.append(
                    {
                        "unit_id": fn_uid,
                        "kind": "function",
                        "name": stmt.name,
                        "fingerprint": cls.ast_node_fingerprint(stmt),
                        "source": ast.unparse(stmt),
                    }
                )
            elif isinstance(stmt, ast.ClassDef):
                methods: Dict[str, Dict[str, Any]] = {}
                class_body_other: List[Dict[str, Any]] = []
                for b_idx, b_stmt in enumerate(stmt.body):
                    if (
                        b_idx == 0
                        and isinstance(b_stmt, ast.Expr)
                        and isinstance(b_stmt.value, ast.Constant)
                        and isinstance(b_stmt.value.value, str)
                    ):
                        continue
                    if isinstance(b_stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        decs_b = [ast.unparse(d).strip() for d in b_stmt.decorator_list]
                        m_key = b_stmt.name
                        if any(d == f"{b_stmt.name}.setter" or d.endswith(".setter") for d in decs_b):
                            m_key = f"{b_stmt.name}@setter"
                        elif any(d == f"{b_stmt.name}.deleter" or d.endswith(".deleter") for d in decs_b):
                            m_key = f"{b_stmt.name}@deleter"
                        elif any(d == f"{b_stmt.name}.getter" or d.endswith(".getter") for d in decs_b):
                            m_key = f"{b_stmt.name}@getter"
                        if m_key in methods:
                            m_key = f"{b_stmt.name}#{len(methods)}"
                        methods[m_key] = {
                            "fingerprint": cls.ast_node_fingerprint(b_stmt),
                            "source": ast.unparse(b_stmt),
                        }
                    else:
                        fp = cls.ast_node_fingerprint(b_stmt)
                        attr_id: Optional[str] = None
                        if isinstance(b_stmt, ast.Assign) and len(b_stmt.targets) == 1 and isinstance(b_stmt.targets[0], ast.Name):
                            attr_id = f"cls_var:{b_stmt.targets[0].id}"
                        elif isinstance(b_stmt, ast.AnnAssign) and isinstance(b_stmt.target, ast.Name):
                            attr_id = f"cls_var:{b_stmt.target.id}"
                        class_body_other.append({"id": attr_id or f"cls_stmt:{len(class_body_other)}:{fp[:6]}", "fingerprint": fp, "source": ast.unparse(b_stmt)})
                units.append(
                    {
                        "unit_id": f"cls:{stmt.name}",
                        "kind": "class",
                        "name": stmt.name,
                        "header_fingerprint": hashlib.sha256(
                            (
                                stmt.name
                                + "|"
                                + ",".join(ast.unparse(b) for b in stmt.bases)
                                + "|"
                                + ",".join(ast.unparse(d) for d in stmt.decorator_list)
                                + "|"
                                + ",".join(ast.unparse(k) for k in stmt.keywords)
                            ).encode("utf-8")
                        ).hexdigest()[:16],
                        "docstring": ast.get_docstring(stmt, clean=False),
                        "bases": [ast.unparse(b) for b in stmt.bases],
                        "decorators": [ast.unparse(d) for d in stmt.decorator_list],
                        "keywords": [ast.unparse(k) for k in stmt.keywords],
                        "methods": methods,
                        "other_stmts": class_body_other,
                        "fingerprint": cls.ast_node_fingerprint(stmt),
                        "source": ast.unparse(stmt),
                    }
                )
            else:
                fp = cls.ast_node_fingerprint(stmt)
                stmt_name = None
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    stmt_name = f"var:{stmt.targets[0].id}"
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    stmt_name = f"var:{stmt.target.id}"
                elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                    callee_key = ast.unparse(stmt.value.func)
                    c_occ = seen_stmt_calls.get(callee_key, 0)
                    seen_stmt_calls[callee_key] = c_occ + 1
                    stmt_name = f"stmt:call:{callee_key}#{c_occ}"
                else:
                    k_key = type(stmt).__name__
                    k_occ = seen_stmt_kinds.get(k_key, 0)
                    seen_stmt_kinds[k_key] = k_occ + 1
                    stmt_name = f"stmt:kind:{k_key}#{k_occ}"
                units.append(
                    {
                        "unit_id": stmt_name,
                        "kind": "statement",
                        "name": stmt_name,
                        "fingerprint": fp,
                        "source": ast.unparse(stmt),
                    }
                )

        return {
            "valid": True,
            "docstring": docstring,
            "imports": imports,
            "units": units,
            "is_authorization_grant": False,
        }

    @classmethod
    def _merge_class_units(
        cls,
        uid: str,
        base_cls: Optional[Dict[str, Any]],
        a_cls: Optional[Dict[str, Any]],
        b_cls: Optional[Dict[str, Any]],
        branch_a_label: str,
        branch_b_label: str,
    ) -> Tuple[Optional[str], List[Dict[str, Any]]]:
        """Method-level 3-way semantic reconciliation inside a class body."""
        # Standard creation/deletion/single-sided edit cases first
        b_fp = base_cls["fingerprint"] if base_cls else None
        a_fp = a_cls["fingerprint"] if a_cls else None
        c_fp = b_cls["fingerprint"] if b_cls else None
        if a_fp == c_fp:
            return (a_cls["source"] if a_cls else None), []
        if a_fp == b_fp:
            return (b_cls["source"] if b_cls else None), []
        if c_fp == b_fp:
            return (a_cls["source"] if a_cls else None), []
        if a_cls is None or b_cls is None:
            return None, [{
                "unit_id": uid,
                "kind": "class_delete_modify_conflict",
                "branch_a_label": branch_a_label,
                "branch_b_label": branch_b_label,
                "branch_a_source": a_cls["source"] if a_cls else "",
                "branch_b_source": b_cls["source"] if b_cls else "",
            }]
        # Both branches modified class: check header compatibility & merge methods
        if base_cls is not None:
            bh = base_cls["header_fingerprint"]
            ah = a_cls["header_fingerprint"]
            ch = b_cls["header_fingerprint"]
            if ah != bh and ch != bh and ah != ch:
                return None, [{
                    "unit_id": uid,
                    "kind": "class_header_conflict",
                    "branch_a_label": branch_a_label,
                    "branch_b_label": branch_b_label,
                    "branch_a_source": a_cls["source"],
                    "branch_b_source": b_cls["source"],
                }]
            hdr_cls = b_cls if (ah == bh and ch != bh) else a_cls
        elif a_cls["header_fingerprint"] != b_cls["header_fingerprint"]:
            return None, [{
                "unit_id": uid,
                "kind": "class_header_conflict",
                "branch_a_label": branch_a_label,
                "branch_b_label": branch_b_label,
                "branch_a_source": a_cls["source"],
                "branch_b_source": b_cls["source"],
            }]
        else:
            hdr_cls = a_cls

        cls_conflicts: List[Dict[str, Any]] = []
        base_doc = base_cls.get("docstring") if base_cls else None
        a_doc = a_cls.get("docstring")
        b_doc = b_cls.get("docstring")
        if a_doc == b_doc:
            merged_cls_doc = a_doc
        elif a_doc == base_doc:
            merged_cls_doc = b_doc
        elif b_doc == base_doc:
            merged_cls_doc = a_doc
        else:
            merged_cls_doc = a_doc
            cls_conflicts.append({
                "unit_id": f"{uid}.__doc__",
                "kind": "class_docstring_conflict",
                "branch_a_label": branch_a_label,
                "branch_b_label": branch_b_label,
                "branch_a_source": repr(a_doc) if a_doc is not None else "",
                "branch_b_source": repr(b_doc) if b_doc is not None else "",
            })

        base_m = base_cls["methods"] if base_cls else {}
        a_m = a_cls["methods"]
        b_m = b_cls["methods"]
        ordered_m: List[str] = list(dict.fromkeys(list(base_m.keys()) + list(a_m.keys()) + list(b_m.keys())))
        merged_method_sources: List[str] = []
        for mname in ordered_m:
            bm = base_m.get(mname)
            am = a_m.get(mname)
            cm = b_m.get(mname)
            bm_fp = bm["fingerprint"] if bm else None
            am_fp = am["fingerprint"] if am else None
            cm_fp = cm["fingerprint"] if cm else None
            if am_fp == cm_fp:
                chosen = am
            elif am_fp == bm_fp:
                chosen = cm
            elif cm_fp == bm_fp:
                chosen = am
            else:
                cls_conflicts.append({
                    "unit_id": f"{uid}.{mname}",
                    "kind": "class_method_conflict",
                    "branch_a_label": branch_a_label,
                    "branch_b_label": branch_b_label,
                    "branch_a_source": am["source"] if am else "",
                    "branch_b_source": cm["source"] if cm else "",
                })
                chosen = None
            if chosen is not None:
                merged_method_sources.append(chosen["source"])

        base_other = {item["id"]: item for item in (base_cls["other_stmts"] if base_cls else [])}
        a_other = {item["id"]: item for item in a_cls["other_stmts"]}
        b_other = {item["id"]: item for item in b_cls["other_stmts"]}
        other_keys = list(dict.fromkeys(list(base_other.keys()) + list(a_other.keys()) + list(b_other.keys())))
        other_sources: List[str] = []
        for ok in other_keys:
            bo = base_other.get(ok)
            ao = a_other.get(ok)
            co = b_other.get(ok)
            bo_fp = bo["fingerprint"] if bo else None
            ao_fp = ao["fingerprint"] if ao else None
            co_fp = co["fingerprint"] if co else None
            if ao_fp == co_fp:
                chosen_o = ao
            elif ao_fp == bo_fp:
                chosen_o = co
            elif co_fp == bo_fp:
                chosen_o = ao
            else:
                cls_conflicts.append({
                    "unit_id": f"{uid}.{ok}",
                    "kind": "class_attribute_conflict",
                    "branch_a_label": branch_a_label,
                    "branch_b_label": branch_b_label,
                    "branch_a_source": ao["source"] if ao else "",
                    "branch_b_source": co["source"] if co else "",
                })
                chosen_o = None
            if chosen_o is not None:
                other_sources.append(chosen_o["source"])

        if cls_conflicts:
            return None, cls_conflicts

        decs = [f"@{d}" for d in hdr_cls.get("decorators", ())]
        bases_str = ", ".join(list(hdr_cls.get("bases", ())) + list(hdr_cls.get("keywords", ())))
        cls_hdr = f"class {hdr_cls['name']}({bases_str}):" if bases_str else f"class {hdr_cls['name']}:"
        lines: List[str] = decs + [cls_hdr]
        if merged_cls_doc:
            lines.append(f"    {repr(merged_cls_doc)}")
        body_blocks = other_sources + merged_method_sources
        if not body_blocks:
            lines.append("    pass")
        else:
            for blk in body_blocks:
                for raw_ln in blk.splitlines():
                    lines.append(f"    {raw_ln}" if raw_ln.strip() else "")
                lines.append("")
        return "\n".join(lines).rstrip(), []

    @staticmethod
    def naive_line_hunk_overlaps(base_source: str, branch_a_source: str, branch_b_source: str) -> bool:
        """Detect whether line-based diff3 would raise a hunk overlap conflict on base line ranges."""
        import difflib

        base_lines = base_source.splitlines()
        a_sm = difflib.SequenceMatcher(None, base_lines, branch_a_source.splitlines())
        b_sm = difflib.SequenceMatcher(None, base_lines, branch_b_source.splitlines())
        a_ranges = [(i1, i2) for tag, i1, i2, _, _ in a_sm.get_opcodes() if tag != "equal"]
        b_ranges = [(i1, i2) for tag, i1, i2, _, _ in b_sm.get_opcodes() if tag != "equal"]
        for s1, e1 in a_ranges:
            for s2, e2 in b_ranges:
                if s1 == e1 and s2 == e2 and s1 == s2:
                    return True
                if max(s1, s2) <= min(e1, e2):
                    return True
        return False

    @classmethod
    def merge_3way(
        cls,
        *,
        base_source: str,
        branch_a_source: str,
        branch_b_source: str,
        branch_a_label: str = "agent_a",
        branch_b_label: str = "agent_b",
    ) -> Dict[str, Any]:
        """Perform 3-way AST-aware semantic merge detecting true symbol conflicts."""
        t0 = time.perf_counter()

        def _fail(reason: str, conflicts: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
            return {
                "merged": False,
                "valid": reason == "semantic_merge_conflicts",
                "has_conflicts": bool(conflicts),
                "reason": reason,
                "conflicts": list(conflicts),
                "merged_source": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        base_u = cls.extract_semantic_units(base_source)
        a_u = cls.extract_semantic_units(branch_a_source)
        b_u = cls.extract_semantic_units(branch_b_source)
        for tag, parsed_u in (("base", base_u), (branch_a_label, a_u), (branch_b_label, b_u)):
            if not parsed_u.get("valid"):
                return _fail(f"parse_failed:{tag}:{parsed_u.get('reason')}")

        conflicts: List[Dict[str, Any]] = []

        # 1. Module docstring reconciliation
        doc_base, doc_a, doc_b = base_u["docstring"], a_u["docstring"], b_u["docstring"]
        if doc_a == doc_b:
            merged_doc = doc_a
        elif doc_a == doc_base:
            merged_doc = doc_b
        elif doc_b == doc_base:
            merged_doc = doc_a
        else:
            conflicts.append(
                {
                    "unit_id": "module_docstring",
                    "kind": "docstring_conflict",
                    "branch_a_label": branch_a_label,
                    "branch_b_label": branch_b_label,
                    "branch_a_source": repr(doc_a),
                    "branch_b_source": repr(doc_b),
                }
            )
            merged_doc = doc_a

        # 2. Import set reconciliation (base - deleted) U additions, deterministic sorted order
        base_imp = {fp: txt for fp, txt in base_u["imports"]}
        a_imp = {fp: txt for fp, txt in a_u["imports"]}
        b_imp = {fp: txt for fp, txt in b_u["imports"]}
        removed_imp = (set(base_imp) - set(a_imp)) | (set(base_imp) - set(b_imp))
        kept_imp: Dict[str, str] = {}
        for fp, txt in base_imp.items():
            if fp not in removed_imp:
                kept_imp[fp] = txt
        for fp, txt in {**a_imp, **b_imp}.items():
            if fp not in base_imp:
                kept_imp[fp] = txt
        # Partition future imports first, then regular imports deterministically
        imp_texts = sorted(set(kept_imp.values()), key=lambda s: (0 if "__future__" in s else 1, s))

        # 3. 3-way semantic unit reconciliation preserving base order + additions
        base_map = {u["unit_id"]: u for u in base_u["units"]}
        a_map = {u["unit_id"]: u for u in a_u["units"]}
        b_map = {u["unit_id"]: u for u in b_u["units"]}
        ordered_uids = list(dict.fromkeys([u["unit_id"] for u in base_u["units"]] + [u["unit_id"] for u in a_u["units"]] + [u["unit_id"] for u in b_u["units"]]))

        merged_blocks: List[str] = []
        merged_unit_ids: List[str] = []
        for uid in ordered_uids:
            bu = base_map.get(uid)
            au = a_map.get(uid)
            cu = b_map.get(uid)
            bfp = bu["fingerprint"] if bu else None
            afp = au["fingerprint"] if au else None
            cfp = cu["fingerprint"] if cu else None

            if afp == cfp:
                chosen_src = au["source"] if au else None
            elif afp == bfp:
                chosen_src = cu["source"] if cu else None
            elif cfp == bfp:
                chosen_src = au["source"] if au else None
            elif (
                (bu is None or bu["kind"] == "class")
                and (au is not None and au["kind"] == "class")
                and (cu is not None and cu["kind"] == "class")
            ):
                chosen_src, cls_confs = cls._merge_class_units(uid, bu, au, cu, branch_a_label, branch_b_label)
                if cls_confs:
                    conflicts.extend(cls_confs)
            else:
                conflicts.append(
                    {
                        "unit_id": uid,
                        "kind": f"{(au or cu or bu)['kind']}_conflict",
                        "branch_a_label": branch_a_label,
                        "branch_b_label": branch_b_label,
                        "branch_a_source": au["source"] if au else "",
                        "branch_b_source": cu["source"] if cu else "",
                    }
                )
                chosen_src = None

            if chosen_src is not None:
                merged_blocks.append(chosen_src)
                merged_unit_ids.append(uid)

        if conflicts:
            return _fail("semantic_merge_conflicts", conflicts=conflicts)

        parts: List[str] = []
        if merged_doc is not None:
            parts.append(repr(merged_doc))
        if imp_texts:
            parts.append("\n".join(imp_texts))
        if merged_blocks:
            parts.append("\n\n\n".join(merged_blocks))
        merged_source = ("\n\n".join(parts).rstrip() + "\n") if parts else ""
        try:
            ast.parse(merged_source)
        except SyntaxError as exc:
            return _fail(f"merged_ast_invalid:{exc.lineno}")

        return {
            "merged": True,
            "valid": True,
            "has_conflicts": False,
            "reason": "ok",
            "conflicts": [],
            "merged_source": merged_source,
            "merged_unit_ids": merged_unit_ids,
            "imports_fused_count": len(imp_texts),
            "naive_line_hunk_overlapped": cls.naive_line_hunk_overlaps(base_source, branch_a_source, branch_b_source),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


@dataclass(frozen=True)
class SwarmMergeGateResult:
    """Post-merge swarm verification verdict & Proof-Carrying Patch Certificate bundle."""

    accepted: bool
    status: str
    merged_modules: Dict[str, str]
    conflicts_detected: int
    conflicts_arbitrated: int
    global_scsc_min: float
    cycles_detected: int
    certificates: Dict[str, Dict[str, Any]]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("SwarmMergeGateResult never expands execution authority")


class SwarmConflictArbitrator:
    """Arbitrates semantic merge conflicts via CognitiveCouncilOrchestrator + global SCSC/SCC/PCPC gate."""

    GATE_VERSION: str = "1.0"

    @classmethod
    def _apply_branch_selection(
        cls,
        base_source: str,
        branch_a_source: str,
        branch_b_source: str,
        conflicts: Sequence[Dict[str, Any]],
        winner_by_unit: Mapping[str, str],
    ) -> Optional[str]:
        """Re-run 3-way merge after overriding conflicted units cleanly with council-selected branch."""
        a_u = SemanticASTPatchMerger.extract_semantic_units(branch_a_source)
        b_u = SemanticASTPatchMerger.extract_semantic_units(branch_b_source)
        if not a_u.get("valid") or not b_u.get("valid"):
            return None
        # Construct an adjusted copy of branch_b (or branch_a) where each resolved conflict agrees on winner's source
        a_map = {u["unit_id"]: u for u in a_u["units"]}
        b_map = {u["unit_id"]: u for u in b_u["units"]}
        base_u = SemanticASTPatchMerger.extract_semantic_units(base_source) if base_source.strip() else {"valid": True, "docstring": None, "imports": [], "units": []}
        if not base_u.get("valid"):
            return None

        # Replace AST source per resolved unit in a clean synthetic agreed branch pair
        def _rebuild_with_override(prefer_map: Dict[str, str]) -> Optional[str]:
            base_doc_m = base_u.get("docstring")
            a_doc_m = a_u.get("docstring")
            b_doc_m = b_u.get("docstring")
            if prefer_map.get("module_docstring") == "branch_a":
                doc = a_doc_m
            elif prefer_map.get("module_docstring") == "branch_b":
                doc = b_doc_m
            elif a_doc_m == b_doc_m or b_doc_m == base_doc_m:
                doc = a_doc_m
            elif a_doc_m == base_doc_m:
                doc = b_doc_m
            else:
                doc = a_doc_m
            base_imp = {fp: txt for fp, txt in base_u["imports"]}
            a_imp = {fp: txt for fp, txt in a_u["imports"]}
            b_imp = {fp: txt for fp, txt in b_u["imports"]}
            removed_imp = (set(base_imp) - set(a_imp)) | (set(base_imp) - set(b_imp))
            kept_imp = {fp: txt for fp, txt in base_imp.items() if fp not in removed_imp}
            for fp, txt in {**a_imp, **b_imp}.items():
                if fp not in base_imp:
                    kept_imp[fp] = txt
            imp_texts = sorted(set(kept_imp.values()), key=lambda s: (0 if "__future__" in s else 1, s))
            base_map = {u["unit_id"]: u for u in base_u["units"]}
            ordered_uids = list(dict.fromkeys([u["unit_id"] for u in base_u["units"]] + [u["unit_id"] for u in a_u["units"]] + [u["unit_id"] for u in b_u["units"]]))
            blocks: List[str] = []
            for uid in ordered_uids:
                bu = base_map.get(uid)
                au = a_map.get(uid)
                cu = b_map.get(uid)
                bfp = bu["fingerprint"] if bu else None
                afp = au["fingerprint"] if au else None
                cfp = cu["fingerprint"] if cu else None
                is_both_classes = bool(au and cu and au.get("kind") == "class" and cu.get("kind") == "class")
                if uid in prefer_map and not is_both_classes:
                    chosen = au["source"] if (prefer_map[uid] == "branch_a" and au) else (cu["source"] if (prefer_map[uid] == "branch_b" and cu) else None)
                elif afp == cfp:
                    chosen = au["source"] if au else None
                elif afp == bfp:
                    chosen = cu["source"] if cu else None
                elif cfp == bfp:
                    chosen = au["source"] if au else None
                elif au and cu and au.get("kind") == "class" and cu.get("kind") == "class":
                    a_cls_adj = {**au, "methods": dict(au["methods"]), "other_stmts": list(au["other_stmts"])}
                    b_cls_adj = {**cu, "methods": dict(cu["methods"]), "other_stmts": list(cu["other_stmts"])}
                    cls_ovr = prefer_map.get(uid)
                    doc_ovr = prefer_map.get(f"{uid}.__doc__", cls_ovr)
                    if doc_ovr == "branch_a":
                        b_cls_adj["docstring"] = a_cls_adj.get("docstring")
                    elif doc_ovr == "branch_b":
                        a_cls_adj["docstring"] = b_cls_adj.get("docstring")
                    if cls_ovr == "branch_a":
                        for k_hdr in ("header_fingerprint", "bases", "decorators", "keywords"):
                            b_cls_adj[k_hdr] = a_cls_adj[k_hdr]
                    elif cls_ovr == "branch_b":
                        for k_hdr in ("header_fingerprint", "bases", "decorators", "keywords"):
                            a_cls_adj[k_hdr] = b_cls_adj[k_hdr]

                    base_m_map = bu.get("methods", {}) if bu else {}
                    all_m_keys = set(a_cls_adj["methods"]) | set(b_cls_adj["methods"])
                    for m_k in all_m_keys:
                        bm_it = base_m_map.get(m_k)
                        am_it = a_cls_adj["methods"].get(m_k)
                        bm_fp_k = bm_it["fingerprint"] if bm_it else None
                        am_fp_k = am_it["fingerprint"] if am_it else None
                        cm_it = b_cls_adj["methods"].get(m_k)
                        cm_fp_k = cm_it["fingerprint"] if cm_it else None
                        is_m_conflict = (am_fp_k != cm_fp_k) and (am_fp_k != bm_fp_k) and (cm_fp_k != bm_fp_k)
                        m_ovr = prefer_map.get(f"{uid}.{m_k}") or (cls_ovr if is_m_conflict else None)
                        if m_ovr == "branch_a":
                            if m_k in a_cls_adj["methods"]:
                                b_cls_adj["methods"][m_k] = a_cls_adj["methods"][m_k]
                            else:
                                b_cls_adj["methods"].pop(m_k, None)
                        elif m_ovr == "branch_b":
                            if m_k in b_cls_adj["methods"]:
                                a_cls_adj["methods"][m_k] = b_cls_adj["methods"][m_k]
                            else:
                                a_cls_adj["methods"].pop(m_k, None)

                    base_other_m = {x["id"]: x for x in bu.get("other_stmts", [])} if bu else {}
                    a_other_m = {x["id"]: x for x in a_cls_adj["other_stmts"]}
                    b_other_m = {x["id"]: x for x in b_cls_adj["other_stmts"]}
                    for ok_id in set(a_other_m) | set(b_other_m):
                        bo_it = base_other_m.get(ok_id)
                        ao_it = a_other_m.get(ok_id)
                        co_it = b_other_m.get(ok_id)
                        bo_fp = bo_it["fingerprint"] if bo_it else None
                        ao_fp = ao_it["fingerprint"] if ao_it else None
                        co_fp = co_it["fingerprint"] if co_it else None
                        is_o_conflict = (ao_fp != co_fp) and (ao_fp != bo_fp) and (co_fp != bo_fp)
                        o_ovr = prefer_map.get(f"{uid}.{ok_id}") or (cls_ovr if is_o_conflict else None)
                        if o_ovr == "branch_a":
                            if ok_id in a_other_m:
                                b_other_m[ok_id] = a_other_m[ok_id]
                            else:
                                b_other_m.pop(ok_id, None)
                        elif o_ovr == "branch_b":
                            if ok_id in b_other_m:
                                a_other_m[ok_id] = b_other_m[ok_id]
                            else:
                                a_other_m.pop(ok_id, None)
                    a_cls_adj["other_stmts"] = list(a_other_m.values())
                    b_cls_adj["other_stmts"] = list(b_other_m.values())

                    chosen, cls_cfs = SemanticASTPatchMerger._merge_class_units(
                        uid, bu, a_cls_adj, b_cls_adj, "branch_a", "branch_b"
                    )
                    if cls_cfs or chosen is None:
                        return None
                else:
                    return None
                if chosen is not None:
                    blocks.append(chosen)
            parts: List[str] = []
            if doc is not None:
                parts.append(repr(doc))
            if imp_texts:
                parts.append("\n".join(imp_texts))
            if blocks:
                parts.append("\n\n\n".join(blocks))
            src = ("\n\n".join(parts).rstrip() + "\n") if parts else ""
            try:
                ast.parse(src)
                return src
            except SyntaxError:
                return None

        _ = conflicts
        return _rebuild_with_override(dict(winner_by_unit))

    @classmethod
    def orchestrate_merge_and_verify(
        cls,
        *,
        task_id: str,
        base_modules: Mapping[str, str],
        branch_a_modules: Mapping[str, str],
        branch_b_modules: Optional[Mapping[str, str]] = None,
        conflict_councils: Optional[Mapping[str, Sequence[Dict[str, Any]]]] = None,
        min_scsc_score: float = 0.75,
        evidence_ledger_head: str = "GENESIS",
    ) -> Dict[str, Any]:
        """Fuse multi-agent module patches, arbitrate semantic conflicts via council, and emit PCPC certs."""
        t0 = time.perf_counter()

        def _fail(status: str, reason: str, **extra: Any) -> Dict[str, Any]:
            out = {
                "accepted": False,
                "verified": False,
                "status": status,
                "reason": reason,
                "merged_modules": extra.get("merged_modules", {}),
                "conflicts_detected": int(extra.get("conflicts_detected", 0)),
                "conflicts_arbitrated": int(extra.get("conflicts_arbitrated", 0)),
                "global_scsc_min": float(extra.get("global_scsc_min", 0.0)),
                "cycles_detected": int(extra.get("cycles_detected", 0)),
                "certificates": {},
                "violations": extra.get("violations", []),
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
            return out

        if not isinstance(task_id, str) or not task_id.strip():
            return _fail("INVALID_INPUT", "invalid_task_id")
        if not isinstance(base_modules, Mapping) or not base_modules:
            return _fail("INVALID_INPUT", "empty_or_invalid_base_modules")
        if not isinstance(branch_a_modules, Mapping):
            return _fail("INVALID_INPUT", "invalid_branch_a_modules")
        if branch_b_modules is not None and not isinstance(branch_b_modules, Mapping):
            return _fail("INVALID_INPUT", "invalid_branch_b_modules")
        if isinstance(min_scsc_score, bool) or not isinstance(min_scsc_score, (int, float)):
            return _fail("INVALID_INPUT", "invalid_min_scsc_score")
        min_scsc = float(min_scsc_score)
        if not math.isfinite(min_scsc) or min_scsc <= 0.0 or min_scsc > 1.0:
            return _fail("INVALID_INPUT", "out_of_range_min_scsc_score")
        if not isinstance(evidence_ledger_head, str) or not evidence_ledger_head.strip():
            return _fail("INVALID_INPUT", "invalid_evidence_ledger_head")

        b_mods = branch_b_modules if branch_b_modules is not None else base_modules
        councils = conflict_councils if isinstance(conflict_councils, Mapping) else {}
        all_keys = sorted(set(base_modules.keys()) | set(branch_a_modules.keys()) | set(b_mods.keys()))

        merged_modules: Dict[str, str] = {}
        conflicts_detected = 0
        conflicts_arbitrated = 0
        council_decisions: Dict[str, Any] = {}

        for mkey in all_keys:
            base_src = base_modules.get(mkey, "")
            a_src = branch_a_modules.get(mkey, base_src)
            b_src = b_mods.get(mkey, base_src)
            if not isinstance(base_src, str) or not isinstance(a_src, str) or not isinstance(b_src, str):
                return _fail("INVALID_INPUT", f"non_str_module_source:{mkey}")

            if a_src == b_src:
                merged_modules[mkey] = a_src
                continue

            mres = SemanticASTPatchMerger.merge_3way(
                base_source=base_src,
                branch_a_source=a_src,
                branch_b_source=b_src,
            )
            if not mres.get("valid") and not mres.get("has_conflicts"):
                return _fail("MERGE_PARSE_ERROR", f"{mkey}:{mres.get('reason')}")
            if mres.get("merged"):
                merged_modules[mkey] = str(mres["merged_source"])
                continue

            mod_conflicts = list(mres.get("conflicts", []))
            conflicts_detected += len(mod_conflicts)
            winner_by_unit: Dict[str, str] = {}
            for conf in mod_conflicts:
                uid = str(conf["unit_id"])
                c_key_unit = f"{mkey}:{uid}"
                subs = councils.get(c_key_unit) or councils.get(mkey)
                if not subs:
                    return _fail(
                        "CONFLICT_ABSTAINED",
                        f"unresolved_conflict:{c_key_unit}",
                        conflicts_detected=conflicts_detected,
                        conflicts_arbitrated=conflicts_arbitrated,
                    )
                delib = CognitiveCouncilOrchestrator.deliberate(subs, min_independent_sources=2, critical_falsifier_blocks=True)
                council_decisions[c_key_unit] = delib
                if not delib.get("accepted"):
                    return _fail(
                        "CONFLICT_ABSTAINED",
                        f"council_abstained:{c_key_unit}:{delib.get('reasons', [])}",
                        conflicts_detected=conflicts_detected,
                        conflicts_arbitrated=conflicts_arbitrated,
                        violations=[{"module": mkey, "unit_id": uid, "council": delib}],
                    )
                # Correlation-discounted & Brier-calibrated council vote for preferred_branch
                src_counts: Dict[str, int] = {}
                for s in subs:
                    rs = str(s.get("root_source", s.get("agent_id", "unknown")))
                    src_counts[rs] = src_counts.get(rs, 0) + 1
                va = 0.0
                vb = 0.0
                for s in subs:
                    rs = str(s.get("root_source", s.get("agent_id", "unknown")))
                    mult = max(1, src_counts[rs])
                    raw_prob = s.get("probability", 0.5)
                    raw_brier = s.get("brier_score", 0.15)
                    if (
                        isinstance(raw_prob, bool)
                        or not isinstance(raw_prob, (int, float))
                        or not math.isfinite(float(raw_prob))
                        or isinstance(raw_brier, bool)
                        or not isinstance(raw_brier, (int, float))
                        or not math.isfinite(float(raw_brier))
                    ):
                        return _fail(
                            "INVALID_ARBITRATION_INPUT",
                            f"non_finite_submission:{c_key_unit}",
                            conflicts_detected=conflicts_detected,
                            conflicts_arbitrated=conflicts_arbitrated,
                        )
                    prob = max(0.001, min(0.999, float(raw_prob)))
                    brier_v = float(raw_brier)
                    if brier_v < 0.0:
                        return _fail(
                            "INVALID_ARBITRATION_INPUT",
                            f"negative_brier:{c_key_unit}",
                            conflicts_detected=conflicts_detected,
                            conflicts_arbitrated=conflicts_arbitrated,
                        )
                    pref = str(s.get("preferred_branch", "branch_a"))
                    w = (1.0 / float(mult)) * (1.0 / max(0.04, brier_v)) * prob
                    if pref == "branch_b":
                        vb += w
                    else:
                        va += w
                winner_by_unit[uid] = "branch_b" if vb > va else "branch_a"
                conflicts_arbitrated += 1

            resolved_src = cls._apply_branch_selection(base_src, a_src, b_src, mod_conflicts, winner_by_unit)
            if resolved_src is None:
                return _fail(
                    "ARBITRATION_BUILD_FAILED",
                    f"could_not_apply_resolution:{mkey}",
                    conflicts_detected=conflicts_detected,
                    conflicts_arbitrated=conflicts_arbitrated,
                )
            merged_modules[mkey] = resolved_src

        # Global Post-Merge Assume-Guarantee + Tarjan SCC cycle gate
        ag_post = AssumeGuaranteeDecomposer.decompose_workspace(module_sources=merged_modules)
        cycles = list(ag_post.get("cycles", []))
        if not ag_post.get("decomposed") or cycles or not ag_post.get("verified"):
            return _fail(
                "POST_MERGE_AG_OR_CYCLE_BLOCKED",
                "global_assume_guarantee_or_cycle_failed",
                merged_modules=merged_modules,
                conflicts_detected=conflicts_detected,
                conflicts_arbitrated=conflicts_arbitrated,
                cycles_detected=len(cycles),
                violations=ag_post.get("verification", {}).get("violations", [{"cycles": cycles}]),
            )

        # Per-edited-module NeuroSymbolic SCSC gate + Proof-Carrying Patch Certificate compilation
        certificates: Dict[str, Dict[str, Any]] = {}
        scsc_scores: List[float] = []
        for mkey in sorted(merged_modules.keys()):
            pre_s = base_modules.get(mkey, "")
            post_s = merged_modules[mkey]
            if mkey in base_modules and pre_s == post_s:
                continue
            caller_map = {k: v for k, v in merged_modules.items() if k != mkey}
            old_for_gate = pre_s if pre_s.strip() else post_s
            gate = NeuroSymbolicPatchGate.audit_patch(
                new_source=post_s,
                old_source=old_for_gate,
                caller_sources=caller_map if caller_map else None,
            )
            scsc_val = float(gate.get("scsc_score", 0.0))
            scsc_scores.append(scsc_val)
            if not gate.get("verified") or scsc_val < min_scsc:
                return _fail(
                    "POST_MERGE_SCSC_BLOCKED",
                    f"module_failed_gate:{mkey}:scsc={scsc_val}",
                    merged_modules=merged_modules,
                    conflicts_detected=conflicts_detected,
                    conflicts_arbitrated=conflicts_arbitrated,
                    global_scsc_min=min(scsc_scores),
                    violations=[{"module": mkey, "block_reasons": gate.get("block_reasons", [])}],
                )
            comp = ProofCarryingPatchCompiler.compile_certificate(
                task_id=f"{task_id.strip()}:{mkey}",
                pre_source=pre_s if pre_s.strip() else f"# new module: {mkey}\n",
                post_source=post_s,
                fn_name=mkey,
                verification_report=gate,
                evidence_ledger_head=evidence_ledger_head,
            )
            if not comp.get("compiled"):
                return _fail(
                    "PCPC_COMPILATION_FAILED",
                    f"{mkey}:{comp.get('reason')}",
                    merged_modules=merged_modules,
                    conflicts_detected=conflicts_detected,
                    conflicts_arbitrated=conflicts_arbitrated,
                )
            certificates[mkey] = comp["certificate"]

        global_scsc = min(scsc_scores) if scsc_scores else 1.0
        gate_obj = SwarmMergeGateResult(
            accepted=True,
            status="SWARM_MERGED_CERTIFIED",
            merged_modules=merged_modules,
            conflicts_detected=conflicts_detected,
            conflicts_arbitrated=conflicts_arbitrated,
            global_scsc_min=round(global_scsc, 6),
            cycles_detected=0,
            certificates=certificates,
            is_authorization_grant=False,
        )
        return {
            **asdict(gate_obj),
            "verified": True,
            "reason": "ok",
            "council_decisions": council_decisions,
            "assume_guarantee": ag_post["verification"],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


__all__ = [
    "AssumeGuaranteeContract",
    "AssumeGuaranteeDecomposer",
    "SemanticASTPatchMerger",
    "SpecialistAllocationPlan",
    "SwarmConflictArbitrator",
    "SwarmMergeGateResult",
    "SwarmVCGBudgetAllocator",
]
