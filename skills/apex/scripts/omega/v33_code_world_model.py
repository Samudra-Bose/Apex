"""V33 AION Pillar I — Spectral Codebase World Model & Submodular Active Context Sensing.

Pure stdlib AST/structural program hypergraph, spectral Laplacian modularity analyzer
(reusing V30 SymmetricJacobiEigenSolver), Tarjan SCC cycle detector, Personalized PageRank,
and budgeted submodular active context compiler (reusing V32 BranchAndBoundMILPSolver).
All outputs strictly set `is_authorization_grant = False`.
"""
from __future__ import annotations

import ast
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .v30_math_opt import SymmetricJacobiEigenSolver
from .v32_ml_stat_kalman import BranchAndBoundMILPSolver

_SKIP_DIRS: Set[str] = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".apex-omega", ".mypy_cache", ".pytest_cache"
}
_EXT_FALLBACK: Set[str] = {".js", ".ts", ".tsx", ".jsx", ".cpp", ".cc", ".h", ".hpp", ".json", ".md"}


def _cyclomatic_complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            score += 1 + len(child.ifs)
    return score


class ProgramWorldGraph:
    """Multi-layer AST & structural Program Dependence Hypergraph over a repository."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, str]] = []
        self._module_to_id: Dict[str, str] = {}
        self._symbol_to_ids: Dict[str, List[str]] = {}

    @classmethod
    def build_from_repo(
        cls,
        repo_root: str | Path,
        *,
        max_files: int = 250,
    ) -> "ProgramWorldGraph":
        graph = cls(Path(repo_root))
        files: List[Path] = []
        for dirpath, dirnames, filenames in os.walk(graph.root):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not d.startswith("."))
            for fname in sorted(filenames):
                p = Path(dirpath) / fname
                try:
                    resolved = p.resolve()
                    resolved.relative_to(graph.root)
                except (OSError, ValueError):
                    continue
                if resolved.suffix == ".py" or resolved.suffix in _EXT_FALLBACK:
                    files.append(p)
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break

        raw_py_trees: List[Tuple[str, Path, ast.AST, str]] = []
        for fpath in files:
            rel = fpath.relative_to(graph.root).as_posix()
            try:
                text = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            tokens = max(1, len(text.split()) + len(text) // 16)
            if fpath.suffix == ".py":
                is_pkg_init = fpath.name == "__init__.py"
                mod_name = rel[:-3].replace("/", ".")
                if mod_name.endswith(".__init__"):
                    mod_name = mod_name[:-9]
                is_test = "test" in rel.lower()
                mod_id = f"mod:{rel}"
                graph.nodes[mod_id] = {
                    "id": mod_id,
                    "kind": "test" if is_test else "module",
                    "name": mod_name,
                    "is_package": is_pkg_init,
                    "path": rel,
                    "start_line": 1,
                    "end_line": max(1, len(text.splitlines())),
                    "signature": f"module {mod_name}",
                    "complexity": 1,
                    "tokens": tokens,
                    "is_public": not Path(rel).name.startswith("_"),
                }
                graph._module_to_id[mod_name] = mod_id
                try:
                    tree = ast.parse(text, filename=rel)
                    raw_py_trees.append((mod_id, fpath, tree, text))
                except SyntaxError:
                    continue
            else:
                doc_id = f"file:{rel}"
                sigs = re.findall(r"(?:function|class|export\s+(?:function|class|const))\s+([A-Za-z_][A-Za-z0-9_]*)", text)
                graph.nodes[doc_id] = {
                    "id": doc_id,
                    "kind": "resource",
                    "name": rel,
                    "path": rel,
                    "start_line": 1,
                    "end_line": max(1, len(text.splitlines())),
                    "signature": ", ".join(sigs[:6]) or rel,
                    "complexity": 1,
                    "tokens": tokens,
                    "is_public": True,
                }

        # Pass 1: Extract Python classes and functions
        for mod_id, fpath, tree, text in raw_py_trees:
            rel = fpath.relative_to(graph.root).as_posix()
            lines = text.splitlines()
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    sym_id = f"sym:{rel}:{node.name}:{node.lineno}"
                    end_ln = int(getattr(node, "end_lineno", node.lineno) or node.lineno)
                    seg_lines = lines[max(0, node.lineno - 1) : end_ln]
                    sym_tokens = max(1, len(" ".join(seg_lines).split()) + sum(len(l) for l in seg_lines) // 16)
                    if isinstance(node, ast.ClassDef):
                        sig = f"class {node.name}"
                        kind = "class"
                    else:
                        args = [a.arg for a in node.args.args]
                        sig = f"def {node.name}({', '.join(args)})"
                        kind = "test" if ("test" in rel.lower() or node.name.startswith("test_")) else "function"
                    graph.nodes[sym_id] = {
                        "id": sym_id,
                        "kind": kind,
                        "name": node.name,
                        "path": rel,
                        "start_line": int(node.lineno),
                        "end_line": end_ln,
                        "signature": sig,
                        "complexity": _cyclomatic_complexity(node),
                        "tokens": sym_tokens,
                        "is_public": not node.name.startswith("_"),
                    }
                    graph._symbol_to_ids.setdefault(node.name, []).append(sym_id)
                    graph.edges.append({"src": mod_id, "dst": sym_id, "type": "symbol"})

        # Pass 2: Extract import, call, inherit, and test edges
        for mod_id, _fpath, tree, _text in raw_py_trees:
            src_node = graph.nodes[mod_id]
            rel = src_node["path"]
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        dst_mod = graph._resolve_module(alias.name)
                        if dst_mod and dst_mod != mod_id:
                            graph.edges.append({"src": mod_id, "dst": dst_mod, "type": "import"})
                elif isinstance(node, ast.ImportFrom):
                    base_mod = node.module or ""
                    if node.level > 0:
                        pkg_parts = src_node["name"].split(".")
                        trim = (node.level - 1) if src_node.get("is_package") else node.level
                        prefix = ".".join(pkg_parts[: max(0, len(pkg_parts) - trim)])
                        base_mod = f"{prefix}.{base_mod}".strip(".")
                    dst_mod = graph._resolve_module(base_mod)
                    if dst_mod and dst_mod != mod_id:
                        graph.edges.append({"src": mod_id, "dst": dst_mod, "type": "import"})
                    for alias in node.names:
                        for sym_dst in graph._symbol_to_ids.get(alias.name, []):
                            if graph.nodes[sym_dst]["path"] != rel:
                                graph.edges.append({"src": mod_id, "dst": sym_dst, "type": "import"})
                elif isinstance(node, ast.ClassDef):
                    cls_id = f"sym:{rel}:{node.name}:{node.lineno}"
                    for base in node.bases:
                        bname = base.id if isinstance(base, ast.Name) else (base.attr if isinstance(base, ast.Attribute) else "")
                        for dst_cls in graph._symbol_to_ids.get(bname, []):
                            if dst_cls != cls_id:
                                graph.edges.append({"src": cls_id, "dst": dst_cls, "type": "inherit"})
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    fn_id = f"sym:{rel}:{node.name}:{node.lineno}"
                    edge_kind = "test" if graph.nodes[fn_id]["kind"] == "test" else "call"
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            cname = (
                                sub.func.id
                                if isinstance(sub.func, ast.Name)
                                else (sub.func.attr if isinstance(sub.func, ast.Attribute) else "")
                            )
                            for dst_sym in graph._symbol_to_ids.get(cname, []):
                                if dst_sym != fn_id:
                                    graph.edges.append({"src": fn_id, "dst": dst_sym, "type": edge_kind})

        return graph

    def _resolve_module(self, dotted: str) -> Optional[str]:
        if dotted in self._module_to_id:
            return self._module_to_id[dotted]
        parts = dotted.split(".")
        while len(parts) > 1:
            parts.pop()
            cand = ".".join(parts)
            if cand in self._module_to_id:
                return self._module_to_id[cand]
        return None

    def blast_radius(self, seed_ids: Sequence[str], *, max_hops: int = 2) -> List[str]:
        adj: Dict[str, Set[str]] = {}
        for e in self.edges:
            adj.setdefault(e["src"], set()).add(e["dst"])
            adj.setdefault(e["dst"], set()).add(e["src"])
        visited: Set[str] = set(s for s in seed_ids if s in self.nodes)
        frontier = list(visited)
        for _ in range(max_hops):
            nxt: List[str] = []
            for cur in frontier:
                for nb in sorted(adj.get(cur, ())):
                    if nb not in visited:
                        visited.add(nb)
                        nxt.append(nb)
            frontier = nxt
        return sorted(visited)


class SpectralRepoAnalyzer:
    """Computes Normalized Laplacian lambda_2, Tarjan SCC cycles & Personalized PageRank."""

    @staticmethod
    def tarjan_scc(node_ids: Sequence[str], directed_edges: Sequence[Tuple[str, str]]) -> List[List[str]]:
        adj: Dict[str, List[str]] = {n: [] for n in node_ids}
        for u, v in directed_edges:
            if u in adj and v in adj and u != v:
                adj[u].append(v)

        index_counter = 0
        indices: Dict[str, int] = {}
        lowlink: Dict[str, int] = {}
        stack: List[str] = []
        on_stack: Set[str] = set()
        sccs: List[List[str]] = []

        def strongconnect(v: str) -> None:
            nonlocal index_counter
            indices[v] = lowlink[v] = index_counter
            index_counter += 1
            stack.append(v)
            on_stack.add(v)
            for w in adj[v]:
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
                if len(comp) > 1:
                    sccs.append(sorted(comp))

        for nid in node_ids:
            if nid not in indices:
                strongconnect(nid)
        return sccs

    @staticmethod
    def personalized_pagerank(
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        seeds: Sequence[str],
        *,
        alpha: float = 0.85,
        iters: int = 30,
    ) -> Dict[str, float]:
        nodes = list(node_ids)
        n = len(nodes)
        if n == 0:
            return {}
        idx = {nid: i for i, nid in enumerate(nodes)}
        adj: List[Set[int]] = [set() for _ in range(n)]
        for u, v in edges:
            if u in idx and v in idx and u != v:
                adj[idx[u]].add(idx[v])
                adj[idx[v]].add(idx[u])

        seed_vec = [0.0] * n
        valid_seeds = [idx[s] for s in seeds if s in idx]
        if valid_seeds:
            w = 1.0 / float(len(valid_seeds))
            for si in valid_seeds:
                seed_vec[si] = w
        else:
            seed_vec = [1.0 / float(n)] * n

        p = seed_vec[:]
        for _ in range(max(5, iters)):
            nxt = [(1.0 - alpha) * s for s in seed_vec]
            for i in range(n):
                if not adj[i]:
                    for j in range(n):
                        nxt[j] += alpha * p[i] / float(n)
                else:
                    share = alpha * p[i] / float(len(adj[i]))
                    for nb in adj[i]:
                        nxt[nb] += share
            p = nxt
        return {nid: round(p[idx[nid]], 6) for nid in nodes}

    @classmethod
    def analyze(
        cls,
        graph: ProgramWorldGraph,
        *,
        seed_queries: Sequence[str] = (),
    ) -> Dict[str, Any]:
        module_ids = sorted(
            nid for nid, data in graph.nodes.items() if data["kind"] in ("module", "test")
        )
        import_edges = [
            (e["src"], e["dst"])
            for e in graph.edges
            if e["type"] == "import" and e["src"] in module_ids and e["dst"] in module_ids
        ]
        cycles = cls.tarjan_scc(module_ids, import_edges)

        # Normalized Laplacian L_sym = I - D^{-1/2} A D^{-1/2} on module graph (<= 45 nodes uses exact Jacobi)
        n = len(module_ids)
        lambda_2 = 0.0
        fiedler_vector: List[float] = []
        spectral_skipped_reason: Optional[str] = None
        if n > 45:
            spectral_skipped_reason = "module_count_exceeds_jacobi_limit_45"
        elif n > 1:
            idx = {m: i for i, m in enumerate(module_ids)}
            adj = [[0.0] * n for _ in range(n)]
            for u, v in import_edges:
                iu, iv = idx[u], idx[v]
                adj[iu][iv] = adj[iv][iu] = 1.0
            deg = [sum(adj[i]) for i in range(n)]
            l_sym = [[0.0] * n for _ in range(n)]
            for i in range(n):
                l_sym[i][i] = 1.0 if deg[i] > 0.0 else 0.0
                for j in range(n):
                    if i != j and adj[i][j] > 0.0:
                        l_sym[i][j] = -adj[i][j] / math.sqrt(deg[i] * deg[j])
            eig = SymmetricJacobiEigenSolver.eigen(l_sym)
            # SymmetricJacobiEigenSolver returns eigenvalues descending & eigenvectors as columns eigvecs[row][col]
            vals = eig.get("eigenvalues", [])
            vecs = eig.get("eigenvectors", [])
            if len(vals) >= 2:
                col_idx = len(vals) - 2
                lambda_2 = max(0.0, round(float(vals[col_idx]), 6))
                if len(vecs) == n:
                    fiedler_vector = [round(float(vecs[r][col_idx]), 6) for r in range(n)]

        # Match seed queries against all node names/paths/signatures
        q_lower = [q.lower() for q in seed_queries if q]
        matched_seeds: List[str] = []
        if q_lower:
            for nid, data in graph.nodes.items():
                hay = f"{data['name']} {data['path']} {data['signature']}".lower()
                if any(q in hay for q in q_lower):
                    matched_seeds.append(nid)

        all_ids = sorted(graph.nodes.keys())
        all_edges = [(e["src"], e["dst"]) for e in graph.edges]
        ppr = cls.personalized_pagerank(all_ids, all_edges, matched_seeds)

        return {
            "node_count": len(graph.nodes),
            "module_count": n,
            "edge_count": len(graph.edges),
            "circular_dependency_sccs": cycles,
            "has_circular_dependencies": bool(cycles),
            "algebraic_connectivity_lambda2": lambda_2,
            "fiedler_vector": fiedler_vector,
            "spectral_skipped_reason": spectral_skipped_reason,
            "matched_seeds": matched_seeds[:15],
            "ppr_scores": ppr,
            "is_authorization_grant": False,
        }


class ActiveContextOptimizer:
    """Budgeted submodular coverage + redundancy optimizer with MILP refinement."""

    @staticmethod
    def compile_context_pack(
        graph: ProgramWorldGraph,
        spectral: Dict[str, Any],
        *,
        token_budget: int = 800,
        redundancy_gamma: float = 0.15,
        use_milp_if_small: bool = True,
    ) -> Dict[str, Any]:
        budget = max(1, int(token_budget))
        ppr = spectral.get("ppr_scores", {})
        all_units = sorted(
            [nid for nid in graph.nodes if graph.nodes[nid]["kind"] in ("function", "class", "test", "module", "resource")],
            key=lambda x: (-float(ppr.get(x, 0.0)), x),
        )
        total_repo_tokens = sum(int(graph.nodes[nid]["tokens"]) for nid in graph.nodes if graph.nodes[nid]["kind"] in ("module", "resource"))

        # Candidate pool capped at top 60 PPR units for fast greedy convergence
        candidates = all_units[:60]
        if not candidates:
            return {
                "selected_units": [],
                "used_tokens": 0,
                "token_budget": budget,
                "coverage_score": 0.0,
                "token_savings_ratio": 1.0,
                "is_authorization_grant": False,
            }

        # Build bipartite influence weights p_{v->u} from graph edges
        neighbors: Dict[str, Set[str]] = {nid: {nid} for nid in candidates}
        cand_set = set(candidates)
        for e in graph.edges:
            if e["src"] in cand_set and e["dst"] in cand_set:
                neighbors[e["src"]].add(e["dst"])
                neighbors[e["dst"]].add(e["src"])

        w_u = {nid: max(0.01, float(ppr.get(nid, 0.01))) for nid in candidates}

        def f_obj(chosen: Set[str]) -> float:
            covered: Set[str] = set()
            for v in chosen:
                covered.update(neighbors[v])
            cov_val = sum(w_u[u] for u in covered)
            # Redundancy penalty for selecting units in the exact same file with shared neighbor overlap
            overlap_pen = 0.0
            chosen_list = sorted(chosen)
            for i in range(len(chosen_list)):
                for j in range(i + 1, len(chosen_list)):
                    a, b = chosen_list[i], chosen_list[j]
                    if graph.nodes[a]["path"] == graph.nodes[b]["path"]:
                        overlap_pen += redundancy_gamma * min(w_u[a], w_u[b])
            return cov_val - overlap_pen

        selected: Set[str] = set()
        used_tokens = 0

        # Small high-stakes path: MILP weighted coverage maximization when <= 24 candidates
        if use_milp_if_small and len(candidates) <= 24:
            c_vec = [sum(w_u[u] for u in neighbors[v]) for v in candidates]
            costs = [float(graph.nodes[v]["tokens"]) for v in candidates]
            milp = BranchAndBoundMILPSolver.solve(
                c=c_vec,
                A_ub=[costs],
                b_ub=[float(budget)],
                binary_vars=list(range(len(candidates))),
                maximize=True,
                max_nodes=800,
            )
            if milp.get("status") in ("OPTIMAL", "SOLVED") and milp.get("solution"):
                for idx_v, bit in enumerate(milp["solution"]):
                    if float(bit) >= 0.5:
                        tok = int(graph.nodes[candidates[idx_v]]["tokens"])
                        if used_tokens + tok <= budget:
                            selected.add(candidates[idx_v])
                            used_tokens += tok

        # Cost-Benefit Lazy Greedy pass (completes packing or handles |V| > 24)
        cur_score = f_obj(selected)
        remaining = [v for v in candidates if v not in selected]
        while remaining:
            best_v: Optional[str] = None
            best_ratio = -1e18
            for v in remaining:
                tok = max(1, int(graph.nodes[v]["tokens"]))
                if used_tokens + tok > budget:
                    continue
                gain = f_obj(selected | {v}) - cur_score
                ratio = gain / float(tok)
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_v = v
            if best_v is None or best_ratio <= 0.0:
                break
            selected.add(best_v)
            used_tokens += int(graph.nodes[best_v]["tokens"])
            cur_score = f_obj(selected)
            remaining.remove(best_v)

        packed_list = sorted(selected, key=lambda x: (-float(ppr.get(x, 0.0)), x))
        units_out = [
            {
                "id": nid,
                "path": graph.nodes[nid]["path"],
                "start_line": graph.nodes[nid]["start_line"],
                "end_line": graph.nodes[nid]["end_line"],
                "signature": graph.nodes[nid]["signature"],
                "complexity": graph.nodes[nid]["complexity"],
                "tokens": graph.nodes[nid]["tokens"],
                "ppr_relevance": float(ppr.get(nid, 0.0)),
            }
            for nid in packed_list
        ]
        denom = max(1, total_repo_tokens)
        return {
            "selected_units": units_out,
            "used_tokens": used_tokens,
            "total_repo_tokens": total_repo_tokens,
            "token_budget": budget,
            "token_savings_ratio": round(max(0.0, 1.0 - (used_tokens / float(denom))), 4),
            "coverage_score": round(cur_score, 6),
            "is_authorization_grant": False,
        }
