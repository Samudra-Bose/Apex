"""V34 OMEGA-SYNTHESIS Pillar III: Hybrid BM25 + AST-Fingerprint + Spectral RRF
Memory Retrieval & Certified Hierarchical Skill Distillation.

Composes over V22 `V22OperationalStore`, `ricf_ml_memory_org.UnifiedCognitiveMemory`,
`clof_bayesian_skills.SkillTemplateLibrary`, V31 `PageHinkleyDriftMonitor`,
V32 `ExpectationMaximizationGMM`, and V33 `TopoWassersteinShiftDetector`,
`TopoPACBayesAuditor`, `ConformalRiskController`, `AdaptiveHedgeSkillPromoter`
using pure Python stdlib.
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
import sqlite3
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import has_sensitive_os_path_or_secret  # noqa: E402

from .clof_bayesian_skills import CognitiveRunTrace, OutcomeVector, SkillTemplateLibrary
from .clof_trace_attribution import CognitiveProcessEvent
from .ricf_ml_memory_org import UnifiedCognitiveMemory
from .v31_ml_theory import PageHinkleyDriftMonitor
from .v32_ml_stat_kalman import ExpectationMaximizationGMM
from .v33_optimal_transport_pac import (
    AdaptiveHedgeSkillPromoter,
    ConformalRiskController,
    TopoWassersteinShiftDetector,
)
from .v33_topo_spectral_context import TopoVersionedEGraphEngine


_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+")


def tokenize_code_query(text: str) -> List[str]:
    """Deterministically tokenize camelCase, snake_case, and dotted identifiers."""
    if not isinstance(text, str) or not text:
        return []
    raw_tokens = _TOKEN_RE.findall(text)
    out: List[str] = []
    for tok in raw_tokens:
        # Split camelCase and snake_case boundaries
        sub = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", tok).lower().split("_")
        for s in sub:
            if s:
                out.append(s)
    return out


def extract_ast_kgrams(source: str, *, k: int = 3) -> Set[str]:
    """Extract alpha-invariant AST node-type & operator path k-grams from Python code."""
    if not isinstance(source, str) or not source.strip() or isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        return set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        toks = tokenize_code_query(source)
        if not toks:
            return set()
        eff_k = min(k, len(toks))
        return {"tok:" + "|".join(toks[i : i + eff_k]) for i in range(max(1, len(toks) - eff_k + 1))}

    labels: List[str] = []

    def _node_tag(n: ast.AST) -> str:
        name = type(n).__name__
        if isinstance(n, ast.Constant):
            return f"Const:{type(n.value).__name__}"
        if isinstance(n, ast.Compare):
            ops = ",".join(type(o).__name__ for o in n.ops)
            return f"Cmp:{ops}"
        if isinstance(n, ast.BinOp):
            return f"BinOp:{type(n.op).__name__}"
        if isinstance(n, ast.UnaryOp):
            return f"UnOp:{type(n.op).__name__}"
        if isinstance(n, ast.BoolOp):
            return f"Bool:{type(n.op).__name__}"
        return name

    def _dfs(node: ast.AST) -> None:
        labels.append(_node_tag(node))
        for ch in ast.iter_child_nodes(node):
            _dfs(ch)

    _dfs(tree)
    if not labels:
        return set()
    eff_k = min(k, len(labels))
    grams: Set[str] = {"ast:" + ">".join(labels[i : i + eff_k]) for i in range(len(labels) - eff_k + 1)}
    # Also attach normalized E-Graph return-expression structural tags (alpha-renaming invariant)
    eg = TopoVersionedEGraphEngine()

    def _extract_min_egraph(cid: int, seen: Set[int]) -> str:
        rep = eg.find(cid, "root")
        if rep in seen:
            return f"rec:{rep}"
        nodes = list(eg._branches["root"]["eclasses"].get(rep, ()))
        if not nodes:
            return f"empty:{rep}"
        best_op, best_ch, best_val = min(nodes, key=lambda item: (len(item[1]), item[0], repr(item[2])))
        if not best_ch:
            return f"{best_op}({best_val!r})"
        seen_nxt = seen | {rep}
        return f"{best_op}({','.join(_extract_min_egraph(ch_id, seen_nxt) for ch_id in best_ch)})"

    for stmt in ast.walk(tree):
        if isinstance(stmt, ast.Return) and stmt.value is not None:
            try:
                norm_expr = _alpha_normalize_expr(stmt.value)
                ec = eg.add_expr(norm_expr, branch="root")
                eg.saturate("root", max_iters=4, max_nodes=512)
                canon_term = _extract_min_egraph(ec, set())
                sig = hashlib.sha256(canon_term.encode("utf-8")).hexdigest()[:16]
                grams.add(f"eg:{sig}")
            except (SyntaxError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
                pass
    return grams


def _alpha_normalize_expr(node: ast.AST) -> ast.AST:
    """Replace local variable identifiers deterministically (v0, v1, ...) for alpha-equivalence."""
    mapping: Dict[str, str] = {}

    class _Renamer(ast.NodeTransformer):
        def visit_Name(self, n: ast.Name) -> ast.AST:
            if n.id not in mapping:
                mapping[n.id] = f"v{len(mapping)}"
            return ast.copy_location(ast.Name(id=mapping[n.id], ctx=n.ctx), n)

    cloned = ast.fix_missing_locations(_Renamer().visit(ast.parse(ast.unparse(node), mode="eval").body))
    return cloned


def set_jaccard(a: Set[str], b: Set[str]) -> float:
    """Exact Jaccard similarity |A & B| / |A | B| in [0, 1]."""
    if not a and not b:
        return 0.0
    union = len(a | b)
    return float(len(a & b)) / float(union) if union > 0 else 0.0


@dataclass(frozen=True)
class MemoryEpisode:
    """Verified (or quarantined unverified) coding-agent repair episode for hybrid memory."""

    episode_id: str
    problem_text: str
    bug_code: str
    repaired_code: str
    root_cause_symbols: Tuple[str, ...] = ()
    strategy_tag: str = "generic"
    verified: bool = True
    recency_step: int = 0
    scsc_score: float = 0.0
    feature_vector: Tuple[float, ...] = ()
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("MemoryEpisode never expands execution authority")


class HybridCognitiveMemoryRetriever:
    """Hybrid Okapi BM25 + AST k-gram / E-Graph + Spectral PPR retriever via RRF."""

    RETRIEVER_VERSION: str = "1.0"
    DEFAULT_K1: float = 1.5
    DEFAULT_B: float = 0.75
    DEFAULT_AST_KGRAM_K: int = 3
    DEFAULT_RRF_K: int = 60

    def __init__(
        self,
        *,
        k1: float = DEFAULT_K1,
        b: float = DEFAULT_B,
        ast_k: int = DEFAULT_AST_KGRAM_K,
        rrf_k: int = DEFAULT_RRF_K,
    ) -> None:
        if isinstance(k1, bool) or not isinstance(k1, (int, float)) or not math.isfinite(float(k1)) or float(k1) < 0.0:
            raise ValueError("k1 must be a finite float >= 0")
        if isinstance(b, bool) or not isinstance(b, (int, float)) or not math.isfinite(float(b)) or not (0.0 <= float(b) <= 1.0):
            raise ValueError("b must be in [0, 1]")
        if isinstance(ast_k, bool) or not isinstance(ast_k, int) or ast_k <= 0:
            raise ValueError("ast_k must be a positive int")
        if isinstance(rrf_k, bool) or not isinstance(rrf_k, int) or rrf_k <= 0:
            raise ValueError("rrf_k must be a positive int")
        self.k1 = float(k1)
        self.b = float(b)
        self.ast_k = int(ast_k)
        self.rrf_k = int(rrf_k)
        self._episodes: Dict[str, Dict[str, Any]] = {}
        self._doc_freq: Dict[str, int] = {}
        self._avg_doc_len: float = 0.0
        self._symbol_to_episodes: Dict[str, Set[str]] = {}
        self._quarantined_ids: Set[str] = set()

    def index_episodes(
        self,
        episodes: Sequence[Mapping[str, Any]],
        *,
        only_verified: bool = True,
    ) -> Dict[str, Any]:
        """Build Okapi BM25, AST k-gram + E-Graph, and symbol co-occurrence index over verified episodes."""
        t0 = time.perf_counter()
        if not isinstance(episodes, Sequence) or isinstance(episodes, (str, bytes)):
            return {
                "indexed": False,
                "indexed_count": 0,
                "skipped_count": 0,
                "reason": "invalid_episodes_sequence",
                "is_authorization_grant": False,
            }

        self._episodes.clear()
        self._doc_freq.clear()
        self._symbol_to_episodes.clear()
        skipped = 0
        privacy_rejected = 0
        total_len = 0

        for idx, ep in enumerate(episodes):
            if not isinstance(ep, Mapping):
                skipped += 1
                continue
            if ep.get("is_authorization_grant") is True:
                skipped += 1
                continue
            is_ver = ep.get("verified") is True
            if only_verified and not is_ver:
                skipped += 1
                continue
            eid = str(ep.get("episode_id", f"ep_{idx}")).strip()
            if not eid:
                skipped += 1
                continue
            if ep.get("quarantined") is True or eid in self._quarantined_ids:
                skipped += 1
                continue
            if has_sensitive_os_path_or_secret(dict(ep)):
                skipped += 1
                privacy_rejected += 1
                continue

            prob_text = str(ep.get("problem_text", ""))
            bug_code = str(ep.get("bug_code", ""))
            repaired_code = str(ep.get("repaired_code", ""))
            strat = str(ep.get("strategy_tag", "generic"))
            raw_syms = ep.get("root_cause_symbols", ())
            if raw_syms is None:
                syms: Tuple[str, ...] = ()
            elif isinstance(raw_syms, (str, bytes)):
                s_one = raw_syms.decode("utf-8", errors="ignore").strip() if isinstance(raw_syms, bytes) else raw_syms.strip()
                syms = (s_one,) if s_one else ()
            elif isinstance(raw_syms, Sequence) and not isinstance(raw_syms, dict):
                syms = tuple(str(s).strip() for s in raw_syms if str(s).strip())
            else:
                syms = ()
            rec_raw = ep.get("recency_step", idx)
            rec_step = int(rec_raw) if (not isinstance(rec_raw, bool) and isinstance(rec_raw, (int, float)) and math.isfinite(float(rec_raw))) else idx
            scsc_raw = ep.get("scsc_score", 0.0)
            scsc_val = float(scsc_raw) if (not isinstance(scsc_raw, bool) and isinstance(scsc_raw, (int, float)) and math.isfinite(float(scsc_raw))) else 0.0

            if eid in self._episodes:
                old_ep = self._episodes[eid]
                for old_tk in old_ep.get("tf", {}):
                    nv = self._doc_freq.get(old_tk, 0) - 1
                    if nv <= 0:
                        self._doc_freq.pop(old_tk, None)
                    else:
                        self._doc_freq[old_tk] = nv
                for old_sym in old_ep.get("norm_symbols", ()):
                    bucket = self._symbol_to_episodes.get(old_sym)
                    if bucket is not None:
                        bucket.discard(eid)
                        if not bucket:
                            self._symbol_to_episodes.pop(old_sym, None)

            doc_text = " ".join([prob_text, strat, " ".join(syms), bug_code])
            tokens = tokenize_code_query(doc_text)
            tf: Dict[str, int] = {}
            for tk in tokens:
                tf[tk] = tf.get(tk, 0) + 1
            for tk in tf:
                self._doc_freq[tk] = self._doc_freq.get(tk, 0) + 1

            bug_grams = extract_ast_kgrams(bug_code, k=self.ast_k)
            rep_grams = extract_ast_kgrams(repaired_code, k=self.ast_k)
            ast_grams = bug_grams | rep_grams
            norm_syms = {s.lower() for s in syms} | set(tokenize_code_query(" ".join(syms)))
            for s_norm in norm_syms:
                self._symbol_to_episodes.setdefault(s_norm, set()).add(eid)

            self._episodes[eid] = {
                "episode_id": eid,
                "problem_text": prob_text,
                "bug_code": bug_code,
                "repaired_code": repaired_code,
                "root_cause_symbols": syms,
                "norm_symbols": norm_syms,
                "strategy_tag": strat,
                "verified": is_ver,
                "recency_step": rec_step,
                "scsc_score": round(scsc_val, 6),
                "tf": tf,
                "doc_len": len(tokens),
                "bug_ast_grams": bug_grams,
                "rep_ast_grams": rep_grams,
                "ast_grams": ast_grams,
                "payload": dict(ep),
            }
            total_len += len(tokens)

        n_docs = len(self._episodes)
        total_len = sum(int(ep_item.get("doc_len", 0)) for ep_item in self._episodes.values())
        self._avg_doc_len = float(total_len) / float(n_docs) if n_docs > 0 else 1.0
        indexed_ok = not (n_docs == 0 and privacy_rejected > 0)
        out_idx: Dict[str, Any] = {
            "indexed": indexed_ok,
            "indexed_count": n_docs,
            "skipped_count": skipped,
            "privacy_rejected_count": privacy_rejected,
            "vocab_size": len(self._doc_freq),
            "avg_doc_len": round(self._avg_doc_len, 4),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
        if not indexed_ok:
            out_idx["reason"] = "secret_or_sensitive_path_rejected"
        return out_idx

    def score_bm25(self, query_text: str) -> Dict[str, float]:
        """Compute exact Okapi BM25+ score over all indexed episodes."""
        n_docs = len(self._episodes)
        if n_docs == 0:
            return {}
        q_tokens = tokenize_code_query(query_text)
        if not q_tokens:
            return {eid: 0.0 for eid in self._episodes}
        scores: Dict[str, float] = {eid: 0.0 for eid in self._episodes}
        avg_dl = max(1.0, self._avg_doc_len)
        for qt in set(q_tokens):
            df = self._doc_freq.get(qt, 0)
            if df == 0:
                continue
            idf = math.log(((float(n_docs) - float(df) + 0.5) / (float(df) + 0.5)) + 1.0)
            q_mult = float(q_tokens.count(qt))
            for eid, rec in self._episodes.items():
                f = float(rec["tf"].get(qt, 0))
                if f <= 0.0:
                    continue
                dl = float(rec["doc_len"])
                denom = f + self.k1 * (1.0 - self.b + self.b * (dl / avg_dl))
                tf_norm = (f * (self.k1 + 1.0)) / max(1e-12, denom)
                scores[eid] += q_mult * idf * tf_norm
        return {eid: round(sc, 8) for eid, sc in scores.items()}

    def score_ast_structural(self, query_code: str) -> Dict[str, float]:
        """Compute alpha-invariant AST k-gram + E-Graph structural Jaccard similarity."""
        if not self._episodes:
            return {}
        q_grams = extract_ast_kgrams(query_code, k=self.ast_k)
        if not q_grams:
            return {eid: 0.0 for eid in self._episodes}
        out: Dict[str, float] = {}
        for eid, rec in self._episodes.items():
            j_bug = set_jaccard(q_grams, rec["bug_ast_grams"])
            j_rep = set_jaccard(q_grams, rec["rep_ast_grams"])
            out[eid] = round(max(j_bug, 0.75 * j_rep), 8)
        return out

    DEFAULT_PPR_ALPHA: float = 0.85

    def score_spectral_ppr(
        self,
        *,
        seed_symbols: Sequence[str] = (),
        query_text: str = "",
        symbol_adjacency: Optional[Mapping[str, Sequence[str]]] = None,
        alpha: float = DEFAULT_PPR_ALPHA,
        max_iter: int = 35,
    ) -> Dict[str, float]:
        """Compute Personalized PageRank over bipartite (symbol <-> episode) & repo call-graph adjacency."""
        if not self._episodes:
            return {}
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not math.isfinite(float(alpha)) or not (0.0 < float(alpha) < 1.0):
            raise ValueError("alpha must be in (0, 1)")
        if isinstance(max_iter, bool) or not isinstance(max_iter, int) or max_iter <= 0:
            raise ValueError("max_iter must be a positive int")

        adj: Dict[str, Dict[str, float]] = {}

        def _add_edge(u: str, v: str, w: float) -> None:
            if u == v or w <= 0.0:
                return
            adj.setdefault(u, {})[v] = adj.get(u, {}).get(v, 0.0) + w
            adj.setdefault(v, {})[u] = adj.get(v, {}).get(u, 0.0) + w

        for eid, rec in self._episodes.items():
            enode = f"ep:{eid}"
            adj.setdefault(enode, {})
            for sym in rec["norm_symbols"]:
                _add_edge(enode, f"sym:{sym}", 1.0)
            strat_node = f"tag:{rec['strategy_tag'].lower()}"
            _add_edge(enode, strat_node, 0.35)

        if isinstance(symbol_adjacency, Mapping):
            for src_s, dst_list in symbol_adjacency.items():
                u_norm = str(src_s).strip().lower()
                if not u_norm or not isinstance(dst_list, (list, tuple, set, frozenset)):
                    continue
                for dst_s in dst_list:
                    v_norm = str(dst_s).strip().lower()
                    if v_norm:
                        _add_edge(f"sym:{u_norm}", f"sym:{v_norm}", 0.85)
                        for tk_u in tokenize_code_query(u_norm):
                            _add_edge(f"sym:{u_norm}", f"sym:{tk_u}", 0.4)
                        for tk_v in tokenize_code_query(v_norm):
                            _add_edge(f"sym:{v_norm}", f"sym:{tk_v}", 0.4)

        seed_weights: Dict[str, float] = {}
        eff_seeds = () if seed_symbols is None else (
            (seed_symbols,) if isinstance(seed_symbols, str) else (
                seed_symbols if isinstance(seed_symbols, Sequence) and not isinstance(seed_symbols, (bytes, dict)) else ()
            )
        )
        for s in eff_seeds:
            sn = str(s).strip().lower()
            if not sn:
                continue
            cand_u = f"sym:{sn}"
            if cand_u in adj:
                seed_weights[cand_u] = seed_weights.get(cand_u, 0.0) + 1.0
            for tk in tokenize_code_query(sn):
                cand_tk = f"sym:{tk}"
                if cand_tk in adj:
                    seed_weights[cand_tk] = seed_weights.get(cand_tk, 0.0) + 0.5
        if not seed_weights and isinstance(query_text, str) and query_text.strip():
            for tk in tokenize_code_query(query_text):
                cand_tk = f"sym:{tk}"
                if cand_tk in adj:
                    seed_weights[cand_tk] = seed_weights.get(cand_tk, 0.0) + 0.5

        if not seed_weights:
            return {eid: 0.0 for eid in self._episodes}

        s_tot = sum(seed_weights.values())
        p_vec = {k: v / s_tot for k, v in seed_weights.items()}
        r_vec: Dict[str, float] = dict(p_vec)
        deg = {u: sum(nbrs.values()) for u, nbrs in adj.items()}
        alph = float(alpha)
        one_minus = 1.0 - alph

        for _ in range(max_iter):
            nxt: Dict[str, float] = {k: one_minus * w for k, w in p_vec.items()}
            dangling_mass = 0.0
            for u, ru in r_vec.items():
                if ru <= 0.0:
                    continue
                d = deg.get(u, 0.0)
                if d <= 0.0:
                    dangling_mass += ru
                    continue
                factor = alph * (ru / d)
                for v, w_uv in adj[u].items():
                    nxt[v] = nxt.get(v, 0.0) + factor * w_uv
            if dangling_mass > 0.0:
                d_factor = alph * dangling_mass
                for k, w in p_vec.items():
                    nxt[k] = nxt.get(k, 0.0) + d_factor * w
            diff = sum(abs(nxt.get(k, 0.0) - r_vec.get(k, 0.0)) for k in set(nxt) | set(r_vec))
            r_vec = nxt
            if diff < 1e-8:
                break

        return {eid: round(r_vec.get(f"ep:{eid}", 0.0), 8) for eid in self._episodes}

    def evaluate_retrieval_benchmark(
        self,
        queries: Sequence[Mapping[str, Any]],
        *,
        symbol_adjacency: Optional[Mapping[str, Sequence[str]]] = None,
        weights: Tuple[float, float, float] = (1.0, 1.35, 1.25),
    ) -> Dict[str, Any]:
        """Compare 3-way RRF against BM25-only and Recency-only on MRR@3 and Recall@5."""
        if not self._episodes or not isinstance(queries, Sequence) or isinstance(queries, (str, bytes, dict)) or not queries:
            return {"evaluated": False, "reason": "empty_or_invalid_corpus_or_queries", "is_authorization_grant": False}

        recency_ranked = sorted(self._episodes.keys(), key=lambda eid: (-self._episodes[eid]["recency_step"], eid))
        metrics: Dict[str, Dict[str, List[float]]] = {
            "rrf_hybrid": {"mrr3": [], "recall5": []},
            "bm25_only": {"mrr3": [], "recall5": []},
            "recency_only": {"mrr3": [], "recall5": []},
        }

        for q in queries:
            if not isinstance(q, Mapping):
                continue
            raw_rel = q.get("relevant_ids", ())
            relevant = {str(x) for x in (raw_rel if isinstance(raw_rel, Sequence) and not isinstance(raw_rel, (str, bytes, dict)) else ())}
            if not relevant:
                continue
            q_text = str(q.get("query_text", ""))
            q_code = str(q.get("query_code", ""))
            raw_q_seeds = q.get("seed_symbols", ())
            seeds = tuple(str(s) for s in raw_q_seeds) if isinstance(raw_q_seeds, Sequence) and not isinstance(raw_q_seeds, (str, bytes, dict)) else ()

            rrf_ids = [
                item["episode_id"]
                for item in self.retrieve(
                    query_text=q_text,
                    query_code=q_code,
                    seed_symbols=seeds,
                    symbol_adjacency=symbol_adjacency,
                    top_k=5,
                    weights=weights,
                ).get("results", [])
            ]
            bm25_sc = self.score_bm25(q_text)
            bm25_ids = sorted(bm25_sc.keys(), key=lambda eid: (-bm25_sc[eid], -self._episodes[eid]["recency_step"], eid))[:5]
            rec_ids = recency_ranked[:5]

            for name, ranked in (("rrf_hybrid", rrf_ids), ("bm25_only", bm25_ids), ("recency_only", rec_ids)):
                mrr3 = 0.0
                for idx, eid in enumerate(ranked[:3]):
                    if eid in relevant:
                        mrr3 = 1.0 / float(idx + 1)
                        break
                hits5 = len(set(ranked[:5]) & relevant) / float(len(relevant))
                metrics[name]["mrr3"].append(mrr3)
                metrics[name]["recall5"].append(hits5)

        summary = {
            name: {
                "mrr_at_3": round(sum(vals["mrr3"]) / float(max(1, len(vals["mrr3"]))), 6),
                "recall_at_5": round(sum(vals["recall5"]) / float(max(1, len(vals["recall5"]))), 6),
            }
            for name, vals in metrics.items()
        }
        return {
            "evaluated": True,
            "query_count": len(metrics["rrf_hybrid"]["mrr3"]),
            "indexed_count": len(self._episodes),
            "summary": summary,
            "rrf_beats_bm25": (
                summary["rrf_hybrid"]["mrr_at_3"] > summary["bm25_only"]["mrr_at_3"]
                and summary["rrf_hybrid"]["recall_at_5"] >= summary["bm25_only"]["recall_at_5"]
            ),
            "rrf_beats_recency": (
                summary["rrf_hybrid"]["mrr_at_3"] > summary["recency_only"]["mrr_at_3"]
                and summary["rrf_hybrid"]["recall_at_5"] > summary["recency_only"]["recall_at_5"]
            ),
            "is_authorization_grant": False,
        }

    def _compute_spectral_ppr_channel(
        self,
        seed_symbols: Sequence[str],
        query_text: str,
        symbol_adjacency: Optional[Mapping[str, Sequence[str]]] = None,
    ) -> Dict[str, float]:
        return self.score_spectral_ppr(
            seed_symbols=seed_symbols,
            query_text=query_text,
            symbol_adjacency=symbol_adjacency,
        )

    def retrieve(
        self,
        *,
        query_text: str = "",
        query_code: str = "",
        seed_symbols: Sequence[str] = (),
        symbol_adjacency: Optional[Mapping[str, Sequence[str]]] = None,
        top_k: int = 5,
        weights: Tuple[float, float, float] = (1.0, 1.35, 1.25),
    ) -> Dict[str, Any]:
        """Retrieve top-k historical repair episodes using BM25 + AST/E-Graph + Spectral PPR."""
        t0 = time.perf_counter()
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            return {
                "retrieved": False,
                "valid": False,
                "reason": "invalid_top_k",
                "results": [],
                "is_authorization_grant": False,
            }
        if not isinstance(weights, (tuple, list)) or len(weights) != 3:
            return {"retrieved": False, "valid": False, "reason": "invalid_weights", "results": [], "is_authorization_grant": False}
        for w in weights:
            if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(float(w)) or float(w) < 0.0:
                return {"retrieved": False, "valid": False, "reason": "invalid_weight_value", "results": [], "is_authorization_grant": False}
        if not self._episodes:
            return {
                "retrieved": True,
                "valid": True,
                "results": [],
                "indexed_count": 0,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        w_bm25, w_ast, w_ppr = (float(weights[0]), float(weights[1]), float(weights[2]))
        bm25_scores = self.score_bm25(query_text)
        ast_scores = self.score_ast_structural(query_code)
        ppr_scores = self._compute_spectral_ppr_channel(seed_symbols, query_text, symbol_adjacency)

        def _ranks(sc_map: Dict[str, float]) -> Dict[str, int]:
            ordered = sorted(sc_map.keys(), key=lambda eid: (-sc_map[eid], -self._episodes[eid]["recency_step"], eid))
            return {eid: (rank + 1) for rank, eid in enumerate(ordered)}

        r_bm25 = _ranks(bm25_scores)
        r_ast = _ranks(ast_scores)
        r_ppr = _ranks(ppr_scores)

        scored_items: List[Tuple[float, str]] = []
        max_ppr = max((v for v in ppr_scores.values()), default=0.0)
        for eid in self._episodes:
            b_sc = bm25_scores[eid]
            a_sc = ast_scores[eid]
            p_sc = ppr_scores[eid]
            conf_bm25 = (b_sc / (b_sc + 1.5)) if b_sc > 0.0 else 0.0
            conf_ast = max(0.0, min(1.0, a_sc))
            conf_ppr = (p_sc / max_ppr) if (max_ppr > 0.0 and p_sc > 0.0) else 0.0
            rrf = (
                (w_bm25 * conf_bm25 / float(self.rrf_k + r_bm25[eid]))
                + (w_ast * conf_ast / float(self.rrf_k + r_ast[eid]))
                + (w_ppr * conf_ppr / float(self.rrf_k + r_ppr[eid]))
            )
            scored_items.append((rrf, eid))

        scored_items.sort(key=lambda item: (-item[0], -self._episodes[item[1]]["recency_step"], item[1]))
        results: List[Dict[str, Any]] = []
        for sc, eid in scored_items[:top_k]:
            ep = self._episodes[eid]
            results.append(
                {
                    "episode_id": eid,
                    "rrf_score": round(sc, 8),
                    "bm25_score": bm25_scores[eid],
                    "ast_jaccard": ast_scores[eid],
                    "ppr_score": ppr_scores[eid],
                    "strategy_tag": ep["strategy_tag"],
                    "repaired_code": ep["repaired_code"],
                    "root_cause_symbols": ep["root_cause_symbols"],
                    "scsc_score": ep["scsc_score"],
                }
            )
        return {
            "retrieved": True,
            "valid": True,
            "results": results,
            "indexed_count": len(self._episodes),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def index_from_store(
        self,
        store: Any,
        *,
        project_id: str = "default",
        valid_at: str = "2099-01-01T00:00:00Z",
        extra_episodes: Sequence[Mapping[str, Any]] = (),
        only_verified: bool = True,
    ) -> Dict[str, Any]:
        """Read-only ingest verified memory episodes from V22OperationalStore alongside extra_episodes."""
        if extra_episodes is None:
            loaded: List[Dict[str, Any]] = []
        elif isinstance(extra_episodes, Sequence) and not isinstance(extra_episodes, (str, bytes, dict)):
            loaded = list(extra_episodes)
        else:
            return {"indexed": False, "reason": "malformed_extra_episodes", "is_authorization_grant": False}
        if store is not None and hasattr(store, "query_as_of"):
            try:
                rows = store.query_as_of(project_id=project_id, valid_at=valid_at)
            except (sqlite3.Error, ValueError, TypeError, RuntimeError, OSError) as exc:
                return {"indexed": False, "reason": f"store_query_error:{exc}", "is_authorization_grant": False}
            for idx, row in enumerate(rows):
                if not isinstance(row, Mapping):
                    continue
                ent = str(row.get("entity", ""))
                cval = str(row.get("claim_value", ""))
                parsed_payload: Dict[str, Any] = {}
                if cval.strip().startswith("{"):
                    try:
                        obj = json.loads(cval)
                        if isinstance(obj, dict):
                            parsed_payload = obj
                    except (json.JSONDecodeError, ValueError, TypeError):
                        parsed_payload = {}
                rec_raw_p = parsed_payload.get("recency_step", idx)
                eff_rec = int(rec_raw_p) if (not isinstance(rec_raw_p, bool) and isinstance(rec_raw_p, (int, float)) and math.isfinite(float(rec_raw_p))) else idx
                sc_raw_p = parsed_payload.get("scsc_score", row.get("confidence", 0.0))
                eff_sc = float(sc_raw_p) if (not isinstance(sc_raw_p, bool) and isinstance(sc_raw_p, (int, float)) and math.isfinite(float(sc_raw_p))) else 0.0
                loaded.append(
                    {
                        "episode_id": str(parsed_payload.get("episode_id") or row.get("fact_id") or f"store_{idx}"),
                        "problem_text": str(parsed_payload.get("problem_text") or cval),
                        "bug_code": str(parsed_payload.get("bug_code") or ""),
                        "repaired_code": str(parsed_payload.get("repaired_code") or ""),
                        "root_cause_symbols": tuple(parsed_payload.get("root_cause_symbols") or ([ent.split(":", 1)[-1]] if ent else ())),
                        "strategy_tag": str(parsed_payload.get("strategy_tag") or (ent.split(":", 1)[0] if ":" in ent else "store_memory")),
                        "verified": bool(parsed_payload.get("verified", bool(row.get("evidence_refs")))),
                        "recency_step": eff_rec,
                        "scsc_score": eff_sc,
                        "is_authorization_grant": False,
                    }
                )
        return self.index_episodes(loaded, only_verified=only_verified)


PLAYBOOK_STATES: frozenset[str] = frozenset({"CANDIDATE", "CERTIFIED", "QUARANTINED_DRIFT"})


@dataclass(frozen=True)
class PlaybookMacro:
    """Cluster-distilled executable playbook macro extracted from verified episodes."""

    playbook_id: str
    cluster_id: int
    strategy_tag: str
    support_count: int
    template_pattern: str
    mean_scsc_score: float
    promotion_state: str
    feature_centroid: Tuple[float, ...]
    episode_ids: Tuple[str, ...]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("PlaybookMacro never expands execution authority")
        if self.promotion_state not in PLAYBOOK_STATES:
            raise ValueError(f"Unsupported promotion_state: {self.promotion_state}")


class CertifiedPlaybookDistiller:
    """Distills GMM-clustered repair playbooks & enforces W1-DR-PAC-Bayes + CRC + EWC + PH governance."""

    DISTILLER_VERSION: str = "1.0"

    def __init__(
        self,
        *,
        memory: Optional[UnifiedCognitiveMemory] = None,
        skill_library: Optional[SkillTemplateLibrary] = None,
        promoter: Optional[AdaptiveHedgeSkillPromoter] = None,
        store: Optional[Any] = None,
    ) -> None:
        self.skills = skill_library if skill_library is not None else SkillTemplateLibrary()
        self.memory = memory if memory is not None else UnifiedCognitiveMemory(store=store, skills=self.skills)
        self.promoter = promoter if promoter is not None else AdaptiveHedgeSkillPromoter(feature_dim=4)
        self._playbooks: Dict[str, Dict[str, Any]] = {}
        self._drift_monitors: Dict[str, PageHinkleyDriftMonitor] = {}

    @staticmethod
    def episode_feature_vector(episode: Mapping[str, Any]) -> Tuple[float, ...]:
        """Compute deterministic 4D structural-strategy feature vector for EM-GMM clustering."""
        raw_fv = episode.get("feature_vector")
        if isinstance(raw_fv, (list, tuple)) and len(raw_fv) >= 2:
            vals: List[float] = []
            valid = True
            for x in raw_fv:
                if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
                    valid = False
                    break
                vals.append(float(x))
            if valid:
                while len(vals) < 4:
                    vals.append(0.0)
                return tuple(round(v, 6) for v in vals[:4])

        rep_src = str(episode.get("repaired_code", "") or episode.get("bug_code", ""))
        ast_nodes = 0
        branch_nodes = 0
        try:
            tree = ast.parse(rep_src)
            for node in ast.walk(tree):
                ast_nodes += 1
                if isinstance(node, (ast.If, ast.IfExp, ast.For, ast.While, ast.BoolOp)):
                    branch_nodes += 1
        except SyntaxError:
            ast_nodes = max(1, len(rep_src) // 8)
            branch_nodes = 1
        strat = str(episode.get("strategy_tag", "generic")).strip().lower()
        strat_code = float(int(hashlib.sha256(strat.encode("utf-8")).hexdigest()[:4], 16) % 97) / 25.0
        raw_sc = episode.get("scsc_score", 0.85)
        if raw_sc is None or isinstance(raw_sc, bool) or not isinstance(raw_sc, (int, float)):
            scsc = 0.0
        else:
            scsc = float(raw_sc)
            if not math.isfinite(scsc):
                scsc = 0.0
        return (
            round(min(10.0, float(ast_nodes) / 10.0), 6),
            round(min(10.0, float(branch_nodes)), 6),
            round(strat_code, 6),
            round(max(0.0, min(1.0, scsc)), 6),
        )

    @staticmethod
    def _build_template_pattern(rep_code: str) -> str:
        """Produce alpha-canonicalized reusable repair pattern string from representative solution."""
        if not isinstance(rep_code, str) or not rep_code.strip():
            return ""
        try:
            tree = ast.parse(rep_code)
            mapping: Dict[str, str] = {}

            class _PatRenamer(ast.NodeTransformer):
                def __init__(self) -> None:
                    self._renamed_outer = False

                def visit_FunctionDef(self, n: ast.FunctionDef) -> ast.AST:
                    if not self._renamed_outer:
                        self._renamed_outer = True
                        new_args = []
                        for i, a in enumerate(n.args.args):
                            p = f"param_{i}"
                            mapping[a.arg] = p
                            new_args.append(ast.arg(arg=p, annotation=a.annotation))
                        n.args.args = new_args
                        n.name = "target_fn"
                    return self.generic_visit(n)

                def visit_Name(self, n: ast.Name) -> ast.AST:
                    if n.id in mapping:
                        return ast.copy_location(ast.Name(id=mapping[n.id], ctx=n.ctx), n)
                    return n

            cleaned = ast.fix_missing_locations(_PatRenamer().visit(tree))
            return ast.unparse(cleaned)
        except (SyntaxError, ValueError, TypeError, AttributeError, RecursionError):
            return rep_code.strip()

    def distill_playbooks(
        self,
        episodes: Sequence[Mapping[str, Any]],
        *,
        min_cluster_support: int = 2,
        k_max: int = 4,
        project_id: str = "default",
    ) -> Dict[str, Any]:
        """Cluster verified episodes via EM-GMM into candidate playbook macros persisted via UCM/CLOF."""
        t0 = time.perf_counter()
        if isinstance(min_cluster_support, bool) or not isinstance(min_cluster_support, int) or min_cluster_support <= 0:
            return {"distilled": False, "verified": False, "reason": "invalid_min_cluster_support", "playbook_count": 0, "playbooks": [], "is_authorization_grant": False}
        if isinstance(k_max, bool) or not isinstance(k_max, int) or k_max <= 0:
            return {"distilled": False, "verified": False, "reason": "invalid_k_max", "playbook_count": 0, "playbooks": [], "is_authorization_grant": False}
        if not isinstance(episodes, Sequence) or isinstance(episodes, (str, bytes)):
            return {"distilled": False, "verified": False, "reason": "invalid_episodes_sequence", "playbook_count": 0, "playbooks": [], "is_authorization_grant": False}
        if has_sensitive_os_path_or_secret(project_id):
            return {"distilled": False, "verified": False, "reason": "secret_or_sensitive_path_rejected", "playbook_count": 0, "playbooks": [], "is_authorization_grant": False}

        verified_eps: List[Dict[str, Any]] = []
        skipped_unverified = 0
        for idx, ep in enumerate(episodes):
            if not isinstance(ep, Mapping):
                skipped_unverified += 1
                continue
            if ep.get("is_authorization_grant") is True or ep.get("verified") is not True or ep.get("quarantined") is True:
                skipped_unverified += 1
                continue
            if has_sensitive_os_path_or_secret(dict(ep)):
                skipped_unverified += 1
                continue
            scsc = ep.get("scsc_score", 0.9)
            if isinstance(scsc, bool) or not isinstance(scsc, (int, float)) or not math.isfinite(float(scsc)) or float(scsc) <= 0.0:
                skipped_unverified += 1
                continue
            rec = dict(ep)
            rec["episode_id"] = str(ep.get("episode_id") or f"v_ep_{idx}")
            rec["scsc_score"] = min(1.0, float(scsc))
            verified_eps.append(rec)

        if len(verified_eps) < min_cluster_support:
            return {
                "distilled": False,
                "verified": False,
                "reason": "insufficient_verified_episodes",
                "playbook_count": 0,
                "verified_episode_count": len(verified_eps),
                "skipped_unverified": skipped_unverified,
                "playbooks": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        feat_matrix = [list(self.episode_feature_vector(ep)) for ep in verified_eps]
        eff_kmax = max(1, min(k_max, len(verified_eps) // max(1, min_cluster_support)))
        gmm = ExpectationMaximizationGMM.fit_auto(feat_matrix, k_min=1, k_max=eff_kmax)
        if gmm.get("fitted") and isinstance(gmm.get("best_model"), Mapping):
            labels = list(gmm["best_model"].get("labels", [0] * len(verified_eps)))
            best_k = int(gmm.get("best_k", 1))
        else:
            # Deterministic fallback grouping by strategy_tag if EM-GMM input is completely degenerate
            tag_to_cid: Dict[str, int] = {}
            labels = []
            for ep in verified_eps:
                t_key = str(ep.get("strategy_tag", "generic"))
                if t_key not in tag_to_cid:
                    tag_to_cid[t_key] = len(tag_to_cid)
                labels.append(tag_to_cid[t_key])
            best_k = max(1, len(tag_to_cid))

        clusters: Dict[int, List[Tuple[int, Dict[str, Any]]]] = {}
        for idx, cid in enumerate(labels):
            clusters.setdefault(int(cid), []).append((idx, verified_eps[idx]))

        distilled_list: List[Dict[str, Any]] = []
        for cid, members in sorted(clusters.items()):
            if len(members) < min_cluster_support:
                continue
            tag_counts: Dict[str, int] = {}
            for _, ep in members:
                st = str(ep.get("strategy_tag", "generic"))
                tag_counts[st] = tag_counts.get(st, 0) + 1
            dom_strat = max(tag_counts.keys(), key=lambda t: (tag_counts[t], t))
            best_ep = max((ep for _, ep in members), key=lambda e: (float(e["scsc_score"]), str(e["episode_id"])))
            pattern = self._build_template_pattern(str(best_ep.get("repaired_code", "")))
            mean_scsc = round(sum(float(ep["scsc_score"]) for _, ep in members) / float(len(members)), 6)
            centroid = tuple(
                round(sum(feat_matrix[i][d] for i, _ in members) / float(len(members)), 6)
                for d in range(4)
            )
            ep_ids = tuple(str(ep["episode_id"]) for _, ep in members)
            pb_id = f"pb_{dom_strat}_{cid}_{hashlib.sha256('|'.join(ep_ids).encode('utf-8')).hexdigest()[:8]}"

            pm = PlaybookMacro(
                playbook_id=pb_id,
                cluster_id=cid,
                strategy_tag=dom_strat,
                support_count=len(members),
                template_pattern=pattern,
                mean_scsc_score=mean_scsc,
                promotion_state="CANDIDATE",
                feature_centroid=centroid,
                episode_ids=ep_ids,
                is_authorization_grant=False,
            )

            # Register into SkillTemplateLibrary + UnifiedCognitiveMemory
            trace = CognitiveRunTrace(
                run_id=f"distill_{pb_id}",
                task_id=pb_id,
                project_id=project_id,
                strategy_id=dom_strat,
                graph_id="v34_playbook_distill",
                graph_revision=len(self._playbooks) + 1,
            )
            trace.append_event(
                CognitiveProcessEvent(
                    event_id=f"ev_{pb_id}",
                    run_id=trace.run_id,
                    task_id=pb_id,
                    event_type="VERIFICATION_COMPLETED",
                    correlation_id=pb_id,
                    component_id="v34_playbook_distiller",
                    component_version=self.DISTILLER_VERSION,
                    evidence_refs=list(ep_ids),
                    is_measured=True,
                )
            )
            outcome = OutcomeVector(
                correctness=mean_scsc,
                completeness=1.0,
                evidence_quality=mean_scsc,
                verification_quality=mean_scsc,
                constraint_satisfied=True,
            )
            self.skills.extract_from_run(
                template_id=pb_id,
                version="1.0",
                task_class=dom_strat,
                trace=trace,
                outcome=outcome,
                safety_violations=0,
            )
            self.memory.store_memory(
                category="procedural",
                project_id=project_id,
                entity=pb_id,
                claim_value=json.dumps({"playbook_id": pb_id, "strategy": dom_strat, "pattern": pattern}, sort_keys=True),
                confidence=mean_scsc,
                evidence_refs=list(ep_ids),
            )

            bug_grams: Set[str] = set()
            rep_grams: Set[str] = extract_ast_kgrams(pattern, k=3)
            problem_tokens: Set[str] = set(tokenize_code_query(dom_strat))
            for _, ep in members:
                bug_grams |= extract_ast_kgrams(str(ep.get("bug_code", "")), k=3)
                rep_grams |= extract_ast_kgrams(str(ep.get("repaired_code", "")), k=3)
                problem_tokens |= set(tokenize_code_query(str(ep.get("problem_text", ""))))

            pb_dict = asdict(pm)
            self._playbooks[pb_id] = {
                **pb_dict,
                "bug_grams": bug_grams,
                "rep_grams": rep_grams,
                "keywords": problem_tokens,
                "certifications": {},
            }
            self._drift_monitors[pb_id] = PageHinkleyDriftMonitor(delta=0.005, threshold=1.5, min_samples=5)
            distilled_list.append(pb_dict)

        return {
            "distilled": len(distilled_list) > 0,
            "verified": len(distilled_list) > 0,
            "best_k": best_k,
            "playbook_count": len(distilled_list),
            "verified_episode_count": len(verified_eps),
            "skipped_unverified": skipped_unverified,
            "playbooks": distilled_list,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def recall_playbooks(
        self,
        *,
        query_text: str = "",
        query_code: str = "",
        top_k: int = 3,
        include_quarantined: bool = False,
    ) -> Dict[str, Any]:
        """Retrieve relevant active/certified playbooks excluding QUARANTINED_DRIFT by default."""
        t0 = time.perf_counter()
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            return {"recalled": False, "reason": "invalid_top_k", "playbooks": [], "is_authorization_grant": False}

        q_toks = set(tokenize_code_query(query_text))
        q_grams = extract_ast_kgrams(query_code, k=3)
        scored: List[Tuple[float, str]] = []
        for pb_id, rec in self._playbooks.items():
            if not include_quarantined and rec["promotion_state"] == "QUARANTINED_DRIFT":
                continue
            j_ast = max(set_jaccard(q_grams, rec["bug_grams"]), 0.8 * set_jaccard(q_grams, rec["rep_grams"])) if q_grams else 0.0
            j_tok = set_jaccard(q_toks, rec["keywords"]) if q_toks else 0.0
            cert_mult = 1.25 if rec["promotion_state"] == "CERTIFIED" else 1.0
            score = cert_mult * (0.65 * j_ast + 0.35 * j_tok) * float(rec["mean_scsc_score"])
            scored.append((score, pb_id))

        scored.sort(key=lambda item: (-item[0], -self._playbooks[item[1]]["support_count"], item[1]))
        out: List[Dict[str, Any]] = []
        for sc, pb_id in scored[:top_k]:
            rec = self._playbooks[pb_id]
            out.append(
                {
                    "playbook_id": pb_id,
                    "strategy_tag": rec["strategy_tag"],
                    "promotion_state": rec["promotion_state"],
                    "support_count": rec["support_count"],
                    "mean_scsc_score": rec["mean_scsc_score"],
                    "template_pattern": rec["template_pattern"],
                    "recall_score": round(sc, 6),
                    "is_authorization_grant": False,
                }
            )
        return {
            "recalled": True,
            "playbooks": out,
            "total_registered": len(self._playbooks),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def promote_playbook(
        self,
        *,
        playbook_id: str,
        verified: bool,
        formal_verified: bool,
        pac_bayes_spec: Dict[str, Any],
        shift_spec: Dict[str, Any],
        logged_decisions: Sequence[Dict[str, Any]],
        paired_deltas: Sequence[float],
        y_cal: Optional[Sequence[float]] = None,
        y_hat_cal: Optional[Sequence[float]] = None,
        ewc_X: Optional[Sequence[Sequence[float]]] = None,
        ewc_y: Optional[Sequence[float]] = None,
        crc_lambdas: Optional[Sequence[float]] = None,
        crc_calibration_losses: Optional[Sequence[Sequence[float]]] = None,
        crc_alpha: float = 0.15,
    ) -> Dict[str, Any]:
        """Promote playbook only if verified, W1-DR-PAC-Bayes, CRC, DR-OPE, and EWC all pass."""
        t0 = time.perf_counter()
        if not isinstance(playbook_id, str) or playbook_id not in self._playbooks:
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": ["unknown_playbook_id"],
                "promotion_state": None,
                "is_authorization_grant": False,
            }
        rec = self._playbooks[playbook_id]
        if rec["promotion_state"] == "QUARANTINED_DRIFT":
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": ["playbook_quarantined_for_drift"],
                "promotion_state": "QUARANTINED_DRIFT",
                "is_authorization_grant": False,
            }

        def _block_bad(reasons: List[str]) -> Dict[str, Any]:
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": reasons,
                "playbook_id": playbook_id,
                "promotion_state": rec["promotion_state"],
                "crc": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if not isinstance(logged_decisions, Sequence) or isinstance(logged_decisions, (str, bytes, dict)):
            return _block_bad(["malformed_logged_decisions"])
        for row_d in logged_decisions:
            if not isinstance(row_d, Mapping):
                return _block_bad(["malformed_logged_decision_entry"])
            for fk in ("candidate_prob", "behavior_propensity", "reward", "q_hat_taken", "dm_value"):
                if fk in row_d and isinstance(row_d[fk], bool):
                    return _block_bad([f"boolean_not_allowed_in_logged_decision:{fk}"])
        if not isinstance(paired_deltas, Sequence) or isinstance(paired_deltas, (str, bytes, dict)) or any(isinstance(x, bool) for x in paired_deltas):
            return _block_bad(["malformed_or_boolean_paired_deltas"])
        if y_cal is not None and (not isinstance(y_cal, Sequence) or isinstance(y_cal, (str, bytes, dict)) or any(isinstance(x, bool) for x in y_cal)):
            return _block_bad(["malformed_or_boolean_y_cal"])
        if y_hat_cal is not None and (not isinstance(y_hat_cal, Sequence) or isinstance(y_hat_cal, (str, bytes, dict)) or any(isinstance(x, bool) for x in y_hat_cal)):
            return _block_bad(["malformed_or_boolean_y_hat_cal"])
        if ewc_y is not None and (not isinstance(ewc_y, Sequence) or isinstance(ewc_y, (str, bytes, dict)) or any(isinstance(x, bool) for x in ewc_y)):
            return _block_bad(["malformed_or_boolean_ewc_y"])
        if ewc_X is not None:
            if not isinstance(ewc_X, Sequence) or isinstance(ewc_X, (str, bytes, dict)):
                return _block_bad(["malformed_ewc_X"])
            for r_x in ewc_X:
                if not isinstance(r_x, Sequence) or isinstance(r_x, (str, bytes, dict)) or any(isinstance(v, bool) for v in r_x):
                    return _block_bad(["malformed_or_boolean_ewc_X"])

        crc_res: Optional[Dict[str, Any]] = None
        crc_blocks: List[str] = []
        crc_passed = True
        if crc_lambdas is not None or crc_calibration_losses is not None:
            if crc_lambdas is None or crc_calibration_losses is None:
                crc_passed = False
                crc_blocks.append("incomplete_crc_calibration_spec")
                crc_res = {"certified": False, "reason": "incomplete_crc_calibration_spec"}
            else:
                crc_res = ConformalRiskController.calibrate_lambda(
                    lambdas=crc_lambdas,
                    calibration_losses=crc_calibration_losses,
                    alpha=crc_alpha,
                )
                if not crc_res.get("certified"):
                    crc_passed = False
                    crc_blocks.append(f"crc_not_certified:{crc_res.get('reason', 'risk_exceeded')}")

        # Do NOT mutate EWC weights if CRC already blocked promotion!
        prom = self.promoter.evaluate_and_promote_verified(
            verified=verified,
            formal_verified=formal_verified,
            pac_bayes_spec=pac_bayes_spec,
            shift_spec=shift_spec,
            logged_decisions=logged_decisions,
            paired_deltas=paired_deltas,
            y_cal=y_cal,
            y_hat_cal=y_hat_cal,
            ewc_X=ewc_X if crc_passed else None,
            ewc_y=ewc_y if crc_passed else None,
        )
        blocks = list(prom.get("block_reasons", [])) + crc_blocks
        promoted_ok = bool(prom.get("promoted")) and crc_passed
        if promoted_ok:
            rec["promotion_state"] = "CERTIFIED"
            rec["certifications"] = {
                "pac_bayes": prom.get("pac_bayes_audit"),
                "wasserstein_shift": prom.get("wasserstein_shift"),
                "dr_ope": prom.get("dr_ope"),
                "ewc_update": prom.get("ewc_update"),
                "crc": crc_res,
            }
            for tgt_st in ("VALIDATED", "SHADOW_TESTED", "APPROVED", "AVAILABLE"):
                self.skills.transition(playbook_id, "1.0", tgt_st)

        return {
            **prom,
            "promoted": promoted_ok,
            "verdict": "PROMOTED" if promoted_ok else "PROMOTION_BLOCKED",
            "block_reasons": list(dict.fromkeys(blocks)),
            "playbook_id": playbook_id,
            "promotion_state": rec["promotion_state"],
            "crc": crc_res,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def monitor_and_quarantine_drift(
        self,
        *,
        playbook_id: str,
        residual_sequence: Sequence[float] = (),
        source_points: Optional[Sequence[Sequence[float]]] = None,
        target_points: Optional[Sequence[Sequence[float]]] = None,
        shift_threshold: float = 0.75,
    ) -> Dict[str, Any]:
        """Detect runtime error/OOD drift via Page-Hinkley + SW1 and demote to QUARANTINED_DRIFT."""
        t0 = time.perf_counter()
        if not isinstance(playbook_id, str) or playbook_id not in self._playbooks:
            return {
                "valid": False,
                "quarantined": False,
                "reason": "unknown_playbook_id",
                "is_authorization_grant": False,
            }
        if isinstance(shift_threshold, bool) or not isinstance(shift_threshold, (int, float)) or not math.isfinite(float(shift_threshold)) or float(shift_threshold) <= 0.0:
            return {
                "valid": False,
                "quarantined": False,
                "reason": "invalid_shift_threshold",
                "is_authorization_grant": False,
            }

        if residual_sequence is None or not isinstance(residual_sequence, Sequence) or isinstance(residual_sequence, (str, bytes, dict)):
            return {
                "valid": False,
                "quarantined": False,
                "reason": "malformed_residual_sequence",
                "is_authorization_grant": False,
            }
        validated_res: List[float] = []
        for r in residual_sequence:
            if isinstance(r, bool) or not isinstance(r, (int, float)) or not math.isfinite(float(r)):
                return {
                    "valid": False,
                    "quarantined": False,
                    "reason": "non_finite_residual_in_sequence",
                    "is_authorization_grant": False,
                }
            validated_res.append(float(r))

        rec = self._playbooks[playbook_id]
        mon = self._drift_monitors.setdefault(playbook_id, PageHinkleyDriftMonitor(delta=0.005, threshold=1.5, min_samples=5))
        ph_last: Optional[Dict[str, Any]] = None
        for r_val in validated_res:
            ph_last = mon.update(r_val)

        sw_res: Optional[Dict[str, Any]] = None
        sw_drifted = False
        if source_points is not None and target_points is not None:
            sw_res = TopoWassersteinShiftDetector.detect_shift_certified(
                source_points=source_points,
                target_points=target_points,
                shift_threshold=float(shift_threshold),
            )
            sw_drifted = not sw_res.get("valid", False) or bool(sw_res.get("ood_blocked", False))

        ph_drifted = bool(ph_last and ph_last.get("drift_detected", False))
        quarantined = ph_drifted or sw_drifted or rec["promotion_state"] == "QUARANTINED_DRIFT"
        reasons: List[str] = []
        if ph_drifted:
            reasons.append(f"page_hinkley_drift_stat={ph_last.get('ph_statistic')}")
        if sw_drifted:
            reasons.append(f"wasserstein_ood_sw1={sw_res.get('sliced_wasserstein_1') if sw_res else 'invalid'}")

        if quarantined:
            rec["promotion_state"] = "QUARANTINED_DRIFT"
            self.skills.transition(playbook_id, "1.0", "DEPRECATED")

        return {
            "valid": True,
            "playbook_id": playbook_id,
            "quarantined": quarantined,
            "promotion_state": rec["promotion_state"],
            "ph_drifted": ph_drifted,
            "sw_drifted": sw_drifted,
            "ph_state": ph_last,
            "wasserstein_shift": sw_res,
            "reasons": reasons,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


__all__ = [
    "CertifiedPlaybookDistiller",
    "HybridCognitiveMemoryRetriever",
    "MemoryEpisode",
    "PLAYBOOK_STATES",
    "PlaybookMacro",
    "extract_ast_kgrams",
    "set_jaccard",
    "tokenize_code_query",
]
