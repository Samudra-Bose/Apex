"""V33 AION-Omega Layer 1 Frontier: Topological, Information-Geometric & Spectral Code World Model.

Composes directly atop V33 `v33_spectral_context` (`ProgramWorldGraph`, `VersionedEGraphEngine`,
`SpectralRepoAnalyzer`, `ActiveContextOptimizer`), V30 (`SimplexLPSolver`, `SymmetricJacobiEigenSolver`),
and V32 (`BranchAndBoundMILPSolver`) — adding MDL/NCD (`zlib`) similarity, Discrete Ollivier-Ricci
curvature, Simplicial Homology Betti numbers (`beta_0`, `beta_1`), and E-NCD MILP context selection.
"""

from __future__ import annotations

import ast
import math
import time
import zlib
from collections import deque
from functools import lru_cache
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple, Sequence

from .v30_math_opt import SimplexLPSolver, SymmetricJacobiEigenSolver
from .v33_spectral_context import (
    ASTEGraphCanonicalizer,
    ActiveContextOptimizer,
    ProgramWorldGraph,
    SpectralRepoAnalyzer,
    VersionedEGraphEngine,
)


class TopoProgramWorldGraph(ProgramWorldGraph):
    """Multi-relation AST/polyglot hypergraph enriched with structural source spans & digests."""

    def build_from_repo(self, *, max_files: int = 250) -> Dict[str, Any]:
        summary = super().build_from_repo(max_files=max_files)
        seen_tc: Set[Tuple[Any, Any]] = set()
        norm_edges: List[Dict[str, Any]] = []
        for edge in self.edges:
            if edge.get("type") in ("TESTS", "tests", "TEST_COVERS"):
                key = (edge.get("src"), edge.get("dst"))
                if key in seen_tc:
                    continue
                seen_tc.add(key)
                edge_copy = dict(edge)
                edge_copy["type"] = "TEST_COVERS"
                norm_edges.append(edge_copy)
            else:
                norm_edges.append(edge)
        self.edges = norm_edges

        for nd in self.nodes.values():
            nd["fan_in"] = 0
            nd["fan_out"] = 0
        for edge in self.edges:
            src, dst = edge.get("src"), edge.get("dst")
            if src in self.nodes:
                self.nodes[src]["fan_out"] = self.nodes[src].get("fan_out", 0) + 1
            if dst in self.nodes:
                self.nodes[dst]["fan_in"] = self.nodes[dst].get("fan_in", 0) + 1

        edge_type_counts: Dict[str, int] = {}
        for edge in self.edges:
            etype = str(edge.get("type", "UNKNOWN"))
            edge_type_counts[etype] = edge_type_counts.get(etype, 0) + 1
        kind_counts: Dict[str, int] = {}
        for node in self.nodes.values():
            kind = str(node.get("kind", "unknown"))
            kind_counts[kind] = kind_counts.get(kind, 0) + 1
        summary = dict(summary)
        summary["edge_count"] = len(self.edges)
        summary["edge_type_counts"] = edge_type_counts
        summary["edge_types_supported"] = list(
            dict.fromkeys("TEST_COVERS" if str(t) == "TESTS" else str(t) for t in summary.get("edge_types_supported", ()))
        )
        summary["node_kind_counts"] = kind_counts
        summary["is_authorization_grant"] = False
        return summary


def _normalize_mdl_payload(text: str) -> bytes:
    """Alpha-normalize Python AST when parseable without collapsing classes/statements to Mod()."""
    s = str(text or "").strip()
    if not s:
        return b""
    try:
        tree = ast.parse(s)
        parts: List[str] = []
        for st in tree.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parts.append(ASTEGraphCanonicalizer.canonicalize_ast(st))
            elif isinstance(st, ast.ClassDef):
                body_parts = [
                    ASTEGraphCanonicalizer.canonicalize_ast(m)
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                    else ast.dump(m, include_attributes=False)
                    for m in st.body
                ]
                bases = [ast.dump(b, include_attributes=False) for b in st.bases]
                parts.append(f"Cls({st.name};bases=[{','.join(bases)}];body=[{';'.join(body_parts)}])")
            else:
                parts.append(ast.dump(st, include_attributes=False))
        if parts:
            return ("Mod(" + ";".join(parts) + ")").encode("utf-8")
    except SyntaxError:
        pass
    return " ".join(s.split()).encode("utf-8")


def _trigram_set(ba: bytes) -> FrozenSet[str]:
    sa = ba.decode("utf-8", errors="ignore")
    return frozenset(sa[i:i + 3] for i in range(max(1, len(sa) - 2)))


def _trigram_jaccard_from_sets(ga: FrozenSet[str], gb: FrozenSet[str]) -> float:
    union_len = len(ga | gb)
    if union_len == 0:
        return 0.0
    return 1.0 - (float(len(ga & gb)) / float(union_len))


@lru_cache(maxsize=512)
def _prepare_mdl_entry(src: str) -> Tuple[bytes, float, float, Optional[FrozenSet[str]]]:
    ba = _normalize_mdl_payload(src)
    if not ba:
        return (b"", 0.0, 0.0, None)
    if len(ba) < 48:
        return (ba, 0.0, 0.0, _trigram_set(ba))
    ca = float(len(zlib.compress(ba, level=9)))
    caa = float(len(zlib.compress(ba + b"\n" + ba, level=9)))
    return (ba, ca, caa, None)


def _mdl_ncd_distance_prepared(
    ea: Tuple[bytes, float, float, Optional[FrozenSet[str]]],
    eb: Tuple[bytes, float, float, Optional[FrozenSet[str]]],
) -> float:
    ba, ca, caa, ga = ea
    bb, cb, cbb, gb = eb
    if not ba and not bb:
        return 0.0
    if not ba or not bb:
        return 1.0
    if ba == bb:
        return 0.0
    if min(len(ba), len(bb)) < 48:
        return max(0.0, min(1.0, _trigram_jaccard_from_sets(ga or _trigram_set(ba), gb or _trigram_set(bb))))
    cab = float(len(zlib.compress(ba + b"\n" + bb, level=9)))
    cba = float(len(zlib.compress(bb + b"\n" + ba, level=9)))
    joint = 0.5 * (cab + cba)
    denom = max(ca, cb, 1.0)
    self_floor = min(0.25, 0.5 * (max(0.0, (caa - ca) / max(ca, 1.0)) + max(0.0, (cbb - cb) / max(cb, 1.0))))
    raw = max(0.0, (joint - min(ca, cb)) / denom)
    norm = max(0.0, raw - self_floor) / max(1e-6, 1.0 - self_floor)
    return max(0.0, min(1.0, norm))


def mdl_ncd_distance(src_a: str, src_b: str) -> float:
    """Compute Normalized Compression Distance via stdlib zlib with short-string trigram guard."""
    if src_a == src_b:
        return 0.0
    return _mdl_ncd_distance_prepared(_prepare_mdl_entry(src_a), _prepare_mdl_entry(src_b))


def mdl_ncd_similarity(src_a: str, src_b: str) -> float:
    """Normalized compression similarity in [0.0, 1.0]."""
    return max(0.0, min(1.0, 1.0 - mdl_ncd_distance(src_a, src_b)))


class TopoVersionedEGraphEngine(VersionedEGraphEngine):
    """Versioned E-Graph adding string-AST ingestion and bounded iterative equality saturation."""

    def add_expr(
        self,
        expr: Any,
        *,
        branch: str = "root",
        alpha_env: Optional[Dict[str, str]] = None,
    ) -> int:
        if branch not in self._branches:
            self.fork_branch(branch, parent_branch="root")
        node = ast.parse(expr, mode="eval").body if isinstance(expr, str) else expr
        return super().add_expr(node, branch=branch, alpha_env=alpha_env)

    def saturate(self, branch: str = "root", *, max_iters: int = 8, max_nodes: int = 2048) -> Dict[str, Any]:
        """Run bounded equality saturation with all parent rules, congruence rebuild & max_nodes cap."""
        b = self._get_branch(branch)
        max_it = max(1, min(32, int(max_iters)))
        max_nd = max(1, int(max_nodes))
        before_cnt = len(b["eclasses"])
        rewrites = 0
        converged = False
        iters_done = 0

        for it in range(1, max_it + 1):
            iters_done = it
            step_res = super().saturate(branch, max_iters=1, max_nodes=max_nd)
            step_applied = int(step_res.get("rewrites", 0))

            # Congruence rebuild: two nodes with same canonical operator & children merge
            seen_canon: Dict[Tuple[str, Tuple[int, ...], Any], int] = {}
            for cid in list(b["eclasses"].keys()):
                rc = self.find(cid, branch=branch)
                for op, ch, val in list(b["eclasses"].get(cid, ())):
                    n_ch = tuple(self.find(c, branch=branch) for c in ch)
                    key = (op, n_ch, val)
                    prev = seen_canon.get(key)
                    if prev is None:
                        seen_canon[key] = rc
                    elif self.find(prev, branch=branch) != self.find(rc, branch=branch):
                        self.union(prev, rc, branch=branch)
                        step_applied += 1

            rewrites += step_applied
            if step_applied == 0 or len(b["hashcons"]) >= max_nd:
                converged = step_applied == 0
                break

        after_cnt = len(b["eclasses"])
        comp_ratio = round(float(before_cnt) / float(max(1, after_cnt)), 6)
        return {
            "branch": branch,
            "rewrites_applied": rewrites,
            "eclass_count_before": before_cnt,
            "eclass_count_after": after_cnt,
            "compression_ratio": comp_ratio,
            "iterations": iters_done,
            "converged": converged,
            "enode_count": len(b["hashcons"]),
            "is_authorization_grant": False,
        }


class TopoSpectralRepoAnalyzer(SpectralRepoAnalyzer):
    """Topological, Ricci-curvature & spectral repository analyzer built over SpectralRepoAnalyzer."""

    @classmethod
    def compute_laplacian_spectrum(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
        *,
        jacobi_limit: int = 128,
    ) -> Dict[str, Any]:
        """Compute L_sym eigenspectrum via V30 SymmetricJacobiEigenSolver (<=128) or Krylov fallback."""
        ids = list(dict.fromkeys(str(n) for n in node_ids))
        n = len(ids)
        if n == 0:
            return {
                "valid": True,
                "node_ids": [],
                "lambda_2": 0.0,
                "fiedler_vector": [],
                "eigenvalues": [],
                "eigenvectors": [],
                "laplacian": [],
                "degrees": [],
                "solver": "empty",
                "is_authorization_grant": False,
            }
        if n == 1:
            return {
                "valid": True,
                "node_ids": ids,
                "lambda_2": 0.0,
                "fiedler_vector": [1.0],
                "eigenvalues": [0.0],
                "eigenvectors": [[1.0]],
                "laplacian": [[0.0]],
                "degrees": [0.0],
                "solver": "singleton",
                "is_authorization_grant": False,
            }

        l_sym, deg = cls.normalized_laplacian(ids, edges)
        if n <= int(jacobi_limit):
            eig = SymmetricJacobiEigenSolver.eigen(l_sym)
            raw_vals = [max(0.0, float(v)) for v in eig["eigenvalues"]]
            raw_mat = eig["eigenvectors"]  # column j is j-th eigenvector
            cols = [[float(raw_mat[r][col]) for r in range(n)] for col in range(len(raw_vals))]
            pairs = sorted(zip(raw_vals, cols), key=lambda pr: pr[0])
            evals = [p[0] for p in pairs]
            evecs = [p[1] for p in pairs]
            lambda_2 = evals[1] if len(evals) > 1 else 0.0
            fiedler = evecs[1] if len(evecs) > 1 else [0.0] * n
            solver = "v30_jacobi"
        else:
            lambda_2, fiedler = cls._power_fiedler_fallback(l_sym, deg)
            evals = [0.0, float(lambda_2)]
            u0_norm = math.sqrt(sum(max(0.0, d) for d in deg))
            u0 = [math.sqrt(max(0.0, d)) / u0_norm if u0_norm > 0.0 else 1.0 / math.sqrt(n) for d in deg]
            evecs = [u0, list(fiedler)]
            solver = "krylov_power_fallback"

        return {
            "valid": True,
            "node_ids": ids,
            "lambda_2": float(lambda_2),
            "fiedler_vector": list(fiedler),
            "eigenvalues": evals,
            "eigenvectors": evecs,
            "laplacian": l_sym,
            "degrees": list(deg),
            "solver": solver,
            "is_authorization_grant": False,
        }

    @classmethod
    def heat_kernel_spectral_matrix(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
        *,
        tau: float = 1.0,
    ) -> Dict[str, Any]:
        """Compute exact H_tau = exp(-tau L_sym) = U diag(exp(-tau lambda_i)) U^T."""
        tau_f = float(tau)
        if not math.isfinite(tau_f) or tau_f <= 0.0:
            return {
                "valid": False,
                "reason": "tau_must_be_finite_positive",
                "matrix": [],
                "node_ids": [],
                "expected_trace": 0.0,
                "is_authorization_grant": False,
            }
        spec = cls.compute_laplacian_spectrum(node_ids, edges)
        ids = spec["node_ids"]
        n = len(ids)
        if n == 0:
            return {
                "valid": True,
                "node_ids": [],
                "matrix": [],
                "expected_trace": 0.0,
                "is_authorization_grant": False,
            }
        if spec["solver"] in ("singleton", "v30_jacobi"):
            evals = spec["eigenvalues"]
            evecs = spec["eigenvectors"]  # evecs[k] is k-th eigenvector length n
            weights = [math.exp(-tau_f * max(0.0, lam)) for lam in evals]
            H = [[0.0] * n for _ in range(n)]
            for k, wk in enumerate(weights):
                vk = evecs[k]
                for i in range(n):
                    vi = vk[i] * wk
                    for j in range(i, n):
                        val = vi * vk[j]
                        H[i][j] += val
                        if i != j:
                            H[j][i] += val
            expected_trace = sum(weights)
        else:
            # Sparse Euler semigroup fallback for |V| > 128 with bounded tau/steps
            tau_eff = min(100.0, tau_f)
            steps = min(64, max(24, int(math.ceil(4.0 * tau_eff))))
            dt = tau_eff / float(steps)
            l_sym = spec["laplacian"]
            sparse_rows = [[(c, v) for c, v in enumerate(row) if abs(v) > 1e-15] for row in l_sym]
            H = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
            for _ in range(steps):
                nxt = [[0.0] * n for _ in range(n)]
                for r, terms in enumerate(sparse_rows):
                    out_row = nxt[r]
                    h_r = H[r]
                    for j in range(n):
                        out_row[j] = h_r[j]
                    for c_idx, val in terms:
                        h_c = H[c_idx]
                        coeff = dt * val
                        for j in range(n):
                            out_row[j] -= coeff * h_c[j]
                H = nxt
            expected_trace = sum(H[i][i] for i in range(n))
        return {
            "valid": True,
            "node_ids": ids,
            "matrix": H,
            "expected_trace": float(expected_trace),
            "tau": tau_f,
            "is_authorization_grant": False,
        }

    @classmethod
    def propagate_heat_blast(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
        seed_ids: Sequence[str],
        *,
        tau: float = 1.0,
    ) -> Dict[str, float]:
        """Map seed vector e_s through H_tau e_s returning multi-hop continuous impact field."""
        hk = cls.heat_kernel_spectral_matrix(node_ids, edges, tau=tau)
        if not hk.get("valid") or not hk["node_ids"]:
            return {}
        ids = hk["node_ids"]
        idx_map = {nid: i for i, nid in enumerate(ids)}
        seed_set = list(dict.fromkeys(idx_map[s] for s in seed_ids if s in idx_map))
        if not seed_set:
            return {nid: 0.0 for nid in ids}
        norm_s = 1.0 / float(len(seed_set))
        H = hk["matrix"]
        out: Dict[str, float] = {}
        for i, nid in enumerate(ids):
            out[nid] = sum(H[i][j] * norm_s for j in seed_set)
        return out

    @classmethod
    def _all_pairs_hop_distances(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
    ) -> Tuple[Dict[str, Set[str]], Dict[Tuple[str, str], float]]:
        adj: Dict[str, Set[str]] = {nid: set() for nid in node_ids}
        for u, v, w in edges:
            su, sv = str(u), str(v)
            if su == sv or su not in adj or sv not in adj:
                continue
            if not math.isfinite(float(w)) or float(w) <= 0.0:
                continue
            adj[su].add(sv)
            adj[sv].add(su)
        dist: Dict[Tuple[str, str], float] = {}
        for src in node_ids:
            dist[(src, src)] = 0.0
            q: deque[str] = deque([src])
            while q:
                cur = q.popleft()
                d_cur = dist[(src, cur)]
                for nbr in sorted(adj[cur]):
                    if (src, nbr) not in dist:
                        dist[(src, nbr)] = d_cur + 1.0
                        q.append(nbr)
        return adj, dist

    @classmethod
    def _exact_emd_simplex(
        cls,
        mu: Dict[str, float],
        nu: Dict[str, float],
        dist: Dict[Tuple[str, str], float],
        *,
        diameter_fallback: float,
    ) -> Tuple[float, bool]:
        """Exact Earth Mover's Distance W_1(mu, nu) via V30 SimplexLPSolver."""
        keys = sorted(set(mu.keys()) | set(nu.keys()))
        sup: List[Tuple[str, float]] = []
        dem: List[Tuple[str, float]] = []
        for k in keys:
            diff = float(mu.get(k, 0.0)) - float(nu.get(k, 0.0))
            if diff > 1e-13:
                sup.append((k, diff))
            elif diff < -1e-13:
                dem.append((k, -diff))
        if not sup or not dem:
            return 0.0, True

        m_sup = sum(w for _, w in sup)
        m_dem = sum(w for _, w in dem)
        if m_sup <= 1e-13 or m_dem <= 1e-13:
            return 0.0, True
        if abs(m_sup - m_dem) > 1e-15:
            scale = m_sup / m_dem
            dem = [(k, w * scale) for k, w in dem]

        if len(sup) == 1 and len(dem) == 1:
            d_ij = dist.get((sup[0][0], dem[0][0]), diameter_fallback)
            return float(m_sup * d_ij), True

        nu_n, nv_n = len(sup), len(dem)
        dists = [
            dist.get((u_k, v_k), diameter_fallback)
            for u_k, _ in sup
            for v_k, _ in dem
        ]
        k_cap = max(dists, default=1.0) + 1.0
        c = [k_cap - d for d in dists]
        a_ub: List[List[float]] = []
        b_ub: List[float] = []
        for i in range(nu_n):
            row = [0.0] * (nu_n * nv_n)
            base = i * nv_n
            for j in range(nv_n):
                row[base + j] = 1.0
            a_ub.append(row)
            b_ub.append(sup[i][1])
        for j in range(nv_n):
            row = [0.0] * (nu_n * nv_n)
            for i in range(nu_n):
                row[i * nv_n + j] = 1.0
            a_ub.append(row)
            b_ub.append(dem[j][1])

        res = SimplexLPSolver.solve(
            c=c,
            A_ub=a_ub,
            b_ub=b_ub,
            maximize=True,
            max_pivots=max(600, 16 * nu_n * nv_n),
        )
        if res.get("status") == "SOLVED" and "objective_value" in res:
            w1 = max(0.0, k_cap * m_sup - float(res["objective_value"]))
            return float(w1), True
        # Deterministic minimum-cost flow greedy fallback if Simplex hits huge degree pivot limit
        pairs = sorted(
            ((dists[i * nv_n + j], i, j) for i in range(nu_n) for j in range(nv_n)),
            key=lambda t: t[0],
        )
        rem_s = [w for _, w in sup]
        rem_d = [w for _, w in dem]
        w1_approx = 0.0
        for d_val, i, j in pairs:
            flow = min(rem_s[i], rem_d[j])
            if flow > 0.0:
                w1_approx += flow * d_val
                rem_s[i] -= flow
                rem_d[j] -= flow
        return float(w1_approx), False

    @classmethod
    def ollivier_ricci_curvature(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[str, str, float]],
        *,
        idleness: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute Discrete Ollivier-Ricci Curvature kappa(u, v) = 1 - W_1(m_u, m_v) / d(u, v)."""
        t0 = time.perf_counter()
        idle_f = float(idleness)
        if not math.isfinite(idle_f) or not (0.0 <= idle_f < 1.0):
            return {
                "valid": False,
                "reason": "idleness_must_be_in_[0,1)",
                "edge_curvatures": {},
                "bottleneck_bridges": [],
                "is_authorization_grant": False,
            }

        ids = list(dict.fromkeys(str(n) for n in node_ids))
        adj, dist = cls._all_pairs_hop_distances(ids, edges)
        if any(not math.isfinite(float(w)) or float(w) <= 0.0 for _, _, w in edges):
            return {
                "valid": False,
                "reason": "non_positive_or_non_finite_edge_weight",
                "edge_curvatures": {},
                "bottleneck_bridges": [],
                "is_authorization_grant": False,
            }

        measures: Dict[str, Dict[str, float]] = {}
        for u in ids:
            nbrs = sorted(adj[u])
            if not nbrs:
                measures[u] = {u: 1.0}
            else:
                share = (1.0 - idle_f) / float(len(nbrs))
                mu: Dict[str, float] = {nbr: share for nbr in nbrs}
                if idle_f > 0.0:
                    mu[u] = idle_f
                measures[u] = mu

        undir_edges: List[Tuple[str, str]] = []
        seen_e: Set[Tuple[str, str]] = set()
        for u in ids:
            for v in sorted(adj[u]):
                pair = (u, v) if u <= v else (v, u)
                if pair not in seen_e:
                    seen_e.add(pair)
                    undir_edges.append(pair)

        diam_fb = float(max(1, len(ids)))
        curvatures: Dict[str, float] = {}
        all_lp_exact = True
        for u, v in undir_edges:
            d_uv = max(1e-12, float(dist.get((u, v), 1.0)))
            w1_uv, is_exact = cls._exact_emd_simplex(measures[u], measures[v], dist, diameter_fallback=diam_fb)
            all_lp_exact = all_lp_exact and is_exact
            kappa = 1.0 - (w1_uv / d_uv)
            curvatures[f"{u}--{v}"] = round(float(kappa), 8)

        ranked_bridges = sorted(
            ({"edge": k, "curvature": v} for k, v in curvatures.items()),
            key=lambda item: (item["curvature"], item["edge"]),
        )
        mean_k = sum(curvatures.values()) / float(len(curvatures)) if curvatures else 0.0
        min_k = min(curvatures.values()) if curvatures else 0.0
        return {
            "valid": True,
            "idleness": idle_f,
            "edge_count": len(undir_edges),
            "edge_curvatures": curvatures,
            "mean_curvature": round(mean_k, 8),
            "min_curvature": round(min_k, 8),
            "bottleneck_bridges": [b for b in ranked_bridges if b["curvature"] < 0.0] or ranked_bridges[:3],
            "lp_exact": all_lp_exact,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def simplicial_homology_betti(
        cls,
        node_ids: Sequence[str],
        edges: Sequence[Tuple[Any, ...]],
    ) -> Dict[str, Any]:
        """Compute exact Simplicial Homology Betti numbers (beta_0, beta_1) over the clique 2-complex."""
        t0 = time.perf_counter()
        ids = list(dict.fromkeys(str(n) for n in node_ids))
        idx_of = {nid: i for i, nid in enumerate(ids)}
        n = len(ids)
        if n == 0:
            return {
                "valid": True,
                "vertex_count": 0,
                "edge_count": 0,
                "triangle_count": 0,
                "beta_0": 0,
                "beta_1": 0,
                "cycle_space_dim": 0,
                "boundary_rank": 0,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        adj_idx: List[Set[int]] = [set() for _ in range(n)]
        undir_idx: List[Tuple[int, int]] = []
        edge_lookup: Dict[Tuple[int, int], int] = {}
        for item in edges:
            if len(item) < 2:
                continue
            su, sv = str(item[0]), str(item[1])
            if su == sv or su not in idx_of or sv not in idx_of:
                continue
            iu, iv = idx_of[su], idx_of[sv]
            pair = (iu, iv) if iu < iv else (iv, iu)
            if pair not in edge_lookup:
                edge_lookup[pair] = len(undir_idx)
                undir_idx.append(pair)
                adj_idx[iu].add(iv)
                adj_idx[iv].add(iu)

        # Connected components -> beta_0
        visited = [False] * n
        beta_0 = 0
        for start in range(n):
            if visited[start]:
                continue
            beta_0 += 1
            visited[start] = True
            q: deque[int] = deque([start])
            while q:
                cur = q.popleft()
                for nxt in adj_idx[cur]:
                    if not visited[nxt]:
                        visited[nxt] = True
                        q.append(nxt)

        # Sparse boundary matrix d_2: C_2 -> C_1 over GF(1_000_000_007)
        prime = 1_000_000_007
        pivots: Dict[int, Dict[int, int]] = {}
        tri_count = 0
        for u in range(n):
            nbrs_u = sorted(v for v in adj_idx[u] if v > u)
            for idx_j, v in enumerate(nbrs_u):
                e_uv = edge_lookup[(u, v)]
                for w in nbrs_u[idx_j + 1:]:
                    if w in adj_idx[v]:
                        tri_count += 1
                        row: Dict[int, int] = {
                            e_uv: 1,
                            edge_lookup[(u, w)]: prime - 1,
                            edge_lookup[(v, w)]: 1,
                        }
                        # Reduce row against existing echelon pivots
                        while row:
                            lead = min(row.keys())
                            coeff = row[lead] % prime
                            if coeff == 0:
                                row.pop(lead)
                                continue
                            piv = pivots.get(lead)
                            if piv is None:
                                inv = pow(coeff, prime - 2, prime)
                                norm_row = {col: (val * inv) % prime for col, val in row.items() if (val * inv) % prime != 0}
                                pivots[lead] = norm_row
                                break
                            for col, pv in piv.items():
                                nv = (row.get(col, 0) - coeff * pv) % prime
                                if nv == 0:
                                    row.pop(col, None)
                                else:
                                    row[col] = nv

        boundary_rank = len(pivots)
        cycle_space_dim = max(0, len(undir_idx) - n + beta_0)
        beta_1 = max(0, cycle_space_dim - boundary_rank)
        return {
            "valid": True,
            "vertex_count": n,
            "edge_count": len(undir_idx),
            "triangle_count": tri_count,
            "beta_0": beta_0,
            "beta_1": beta_1,
            "cycle_space_dim": cycle_space_dim,
            "boundary_rank": boundary_rank,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def analyze(
        cls,
        graph: ProgramWorldGraph,
        *,
        seed_queries: Sequence[str] = (),
        tau: float = 1.0,
        ricci_idleness: float = 0.0,
    ) -> Dict[str, Any]:
        """Full spectral + Ollivier-Ricci + Simplicial Homology analysis on ProgramWorldGraph."""
        base = super().analyze(graph, seed_queries=seed_queries, tau=tau)
        if not base.get("valid", True):
            return base
        mod_ids = sorted(nid for nid, data in graph.nodes.items() if data.get("kind") in ("module", "test"))
        imp_edges = [
            (str(e["src"]), str(e["dst"]), float(e.get("weight", 1.0)))
            for e in graph.edges
            if e.get("type") in ("IMPORTS", "import") and e.get("src") in mod_ids and e.get("dst") in mod_ids
        ]
        if imp_edges:
            topo_ids = mod_ids
            topo_edges = imp_edges
        else:
            topo_ids = sorted(graph.nodes.keys())
            topo_edges = [
                (str(e["src"]), str(e["dst"]), float(e.get("weight", 1.0)))
                for e in graph.edges
                if e.get("src") in graph.nodes and e.get("dst") in graph.nodes and float(e.get("weight", 1.0)) > 0.0
            ]
        ricci = cls.ollivier_ricci_curvature(topo_ids, topo_edges, idleness=ricci_idleness)
        betti = cls.simplicial_homology_betti(topo_ids, topo_edges)
        out = dict(base)
        out["ollivier_ricci"] = ricci
        out["simplicial_homology"] = betti
        out["beta_0"] = betti["beta_0"]
        out["beta_1"] = betti["beta_1"]
        out["ricci_bottlenecks"] = ricci.get("bottleneck_bridges", [])
        out["is_authorization_grant"] = False
        return out


class TopoActiveContextOptimizer(ActiveContextOptimizer):
    """Submodular + E-Graph/MDL-NCD deduplicated + Branch-and-Bound MILP Context Compiler."""

    @staticmethod
    def _node_source_slice(graph: ProgramWorldGraph, nid: str) -> str:
        nd = graph.nodes.get(nid, {})
        rel = str(nd.get("path", ""))
        if rel:
            loaded = graph._safe_read_repo_file(graph.root / rel)
            if loaded is not None:
                _p, _r, txt = loaded
                lines = txt.splitlines()
                s = max(1, int(nd.get("line_start", 1))) - 1
                e = max(s + 1, int(nd.get("line_end", s + 1)))
                return "\n".join(lines[s:e])
        return f"{nd.get('signature', '')} {' '.join(nd.get('calls', ()))}"

    @classmethod
    def _build_similarity_map(
        cls,
        graph: ProgramWorldGraph,
        candidates: Sequence[str],
        weights: Dict[str, float],
    ) -> Dict[str, Dict[str, float]]:
        sim = super()._build_similarity_map(graph, candidates, weights)
        # Augment same-kind symbol structural similarity via AST-normalized MDL/NCD (precomputed once per symbol)
        fn_prepared: List[Tuple[str, Tuple[bytes, float, float, Optional[FrozenSet[str]]]]] = []
        for c in candidates:
            if graph.nodes[c].get("kind") != "function":
                continue
            sc = cls._node_source_slice(graph, c)
            if len(sc.strip()) >= 20:
                fn_prepared.append((c, _prepare_mdl_entry(sc)))
        for i, (ci, ei) in enumerate(fn_prepared):
            for j in range(i + 1, len(fn_prepared)):
                cj, ej = fn_prepared[j]
                ncd_s = max(0.0, min(1.0, 1.0 - _mdl_ncd_distance_prepared(ei, ej)))
                if ncd_s >= 0.85:
                    prev = sim[ci].get(cj, 0.0)
                    fused = max(prev, min(0.97, ncd_s))
                    sim[ci][cj] = fused
                    sim[cj][ci] = fused
        return sim

    @classmethod
    def compile_context_pack(
        cls,
        graph: ProgramWorldGraph,
        spectral: Dict[str, Any],
        *,
        token_budget: int = 800,
        redundancy_gamma: float = 0.15,
        use_milp_if_small: bool = True,
        enable_milp: Optional[bool] = None,
        enable_ncd_dedup: bool = True,
        ncd_dedup_threshold: float = 0.88,
        max_candidates: int = 120,
    ) -> Dict[str, Any]:
        eff_milp = use_milp_if_small if enable_milp is None else bool(enable_milp)
        budget_i = int(token_budget)
        gamma_f = float(redundancy_gamma)
        work_graph: Any = graph
        ncd_cluster_nodes: Set[str] = set()

        if enable_ncd_dedup and graph.nodes and budget_i > 0 and math.isfinite(gamma_f) and gamma_f >= 0.0:
            heat = spectral.get("heat_kernel_scores", {})
            ppr = spectral.get("ppr_scores", {})
            matched_set = set(spectral.get("matched_seeds", ()))
            cap = max(1, int(max_candidates))
            all_units = sorted(
                [nid for nid in graph.nodes if graph.nodes[nid]["kind"] in ("function", "class", "test", "module")],
                key=lambda x: (-0.5 * (float(heat.get(x, 0.0)) + float(ppr.get(x, 0.0))), x),
            )
            pool_set = set(all_units[:cap])

            def _unit_weight(nid: str) -> float:
                return max(
                    1e-4,
                    0.5 * float(heat.get(nid, 0.0))
                    + 0.5 * float(ppr.get(nid, 0.0))
                    + (0.15 if nid in matched_set else 0.002),
                )

            def _unit_cost(nid: str) -> int:
                return max(1, int(graph.nodes[nid].get("tokens", 1)))

            fn_nodes = sorted(
                [nid for nid in all_units[:cap] if graph.nodes[nid].get("kind") == "function"],
                key=lambda x: (_unit_cost(x) <= budget_i, _unit_weight(x), -_unit_cost(x), x),
                reverse=True,
            )
            proxy_nodes = {nid: dict(nd) for nid, nd in graph.nodes.items()}
            reps: List[Tuple[str, Tuple[bytes, float, float, Optional[FrozenSet[str]]], str]] = []
            for fid in fn_nodes:
                if fid not in pool_set:
                    continue
                src_u = cls._node_source_slice(graph, fid)
                if len(src_u.strip()) < 20:
                    continue
                prep_u = _prepare_mdl_entry(src_u)
                assigned_ec = proxy_nodes[fid].get("e_class_id")
                merged_ec: Optional[str] = None
                for rep_id, rep_prep, rep_ec in reps:
                    if proxy_nodes[rep_id].get("path") == proxy_nodes[fid].get("path"):
                        continue
                    same_ast = bool(assigned_ec and assigned_ec == rep_ec)
                    ncd_hit = (1.0 - _mdl_ncd_distance_prepared(prep_u, rep_prep)) >= float(ncd_dedup_threshold)
                    if same_ast or ncd_hit:
                        merged_ec = rep_ec
                        if ncd_hit:
                            ncd_cluster_nodes.add(rep_id)
                            ncd_cluster_nodes.add(fid)
                        break
                if merged_ec is not None:
                    proxy_nodes[fid]["e_class_id"] = merged_ec
                else:
                    ec_label = str(assigned_ec or f"ncd_{fid}")
                    proxy_nodes[fid]["e_class_id"] = ec_label
                    reps.append((fid, prep_u, ec_label))

            class _GraphView:
                def __init__(self, orig: ProgramWorldGraph, nodes_map: Dict[str, Dict[str, Any]]) -> None:
                    self.root = orig.root
                    self.nodes = nodes_map
                    self.edges = orig.edges
                    self.e_classes = orig.e_classes
                    self._safe_read_repo_file = orig._safe_read_repo_file

            work_graph = _GraphView(graph, proxy_nodes)

        res = dict(
            super().compile_context_pack(
                work_graph,
                spectral,
                token_budget=token_budget,
                redundancy_gamma=redundancy_gamma,
                use_milp_if_small=eff_milp,
                max_candidates=max_candidates,
            )
        )
        selected = list(res.get("selected_units", []))
        selected_set = set(res.get("selected_ids", []))
        pruned_all_clones = [c for c in dict.fromkeys(res.get("pruned_e_class_clones", [])) if c not in selected_set]
        pruned_ncd = [c for c in pruned_all_clones if c in ncd_cluster_nodes]
        res["pruned_e_class_clones"] = pruned_all_clones
        res["pruned_ncd_clones"] = pruned_ncd
        res["pre_dedup_pruned_count"] = len(pruned_all_clones)
        res["selected_symbols"] = list(selected)
        res["ricci_bottleneck_warnings"] = [
            b for b in spectral.get("ricci_bottlenecks", [])
            if float(b.get("curvature", 0.0)) < 0.0
        ][:5]
        res["betti_numbers"] = {
            "beta_0": int(spectral.get("beta_0", 0)),
            "beta_1": int(spectral.get("beta_1", 0)),
        }
        res["is_authorization_grant"] = False
        return res


__all__ = [
    "ASTEGraphCanonicalizer",
    "ActiveContextOptimizer",
    "ProgramWorldGraph",
    "SpectralRepoAnalyzer",
    "TopoActiveContextOptimizer",
    "TopoProgramWorldGraph",
    "TopoSpectralRepoAnalyzer",
    "TopoVersionedEGraphEngine",
    "VersionedEGraphEngine",
    "mdl_ncd_distance",
    "mdl_ncd_similarity",
]
