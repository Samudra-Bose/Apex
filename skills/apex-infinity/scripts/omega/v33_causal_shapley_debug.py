"""V33 AION-Omega Layer 2 Frontier: Pearl Do-Calculus, Counterfactual PN/PS/PNS,
Causal Shapley-Owen Multi-Fault Attribution & Information-Directed Active Probing.

Composes directly over V33 `v33_causal_diagnostics`, V32 `StructuralCausalModel`,
and V30 `ActiveInferencePOMDPPlanner` with pure Python standard library.
"""

from __future__ import annotations

import math
import random
import time
from collections import deque
from itertools import combinations
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from .v33_causal_diagnostics import ActiveDiagnosticProber, BayesianCausalLocalizer


class DoCalcBayesianLocalizer(BayesianCausalLocalizer):
    """Causal fault localizer integrating correlated Noisy-OR, Do-Calculus back-door discovery & PN/PS/PNS."""

    @classmethod
    def localize(
        cls,
        *,
        candidates: Sequence[str],
        test_outcomes: Sequence[Dict[str, Any]],
        priors: Optional[Dict[str, float]] = None,
        dependency_parents: Optional[Dict[str, Sequence[str]]] = None,
        leak_prob: float = 0.05,
        fault_trigger_prob: float = 0.90,
    ) -> Dict[str, Any]:
        for idx_o, item in enumerate(test_outcomes):
            if not isinstance(item, dict):
                return {"valid": False, "reason": f"test_outcome_not_dict:{idx_o}", "ranked_causes": [], "is_authorization_grant": False}
            raw_w = item.get("weight", 1.0)
            if raw_w is None or isinstance(raw_w, bool):
                return {"valid": False, "reason": f"non_numeric_outcome_weight:{idx_o}", "ranked_causes": [], "is_authorization_grant": False}
            try:
                wf = float(raw_w)
            except (TypeError, ValueError):
                return {"valid": False, "reason": f"non_numeric_outcome_weight:{idx_o}", "ranked_causes": [], "is_authorization_grant": False}
            if not math.isfinite(wf) or wf <= 0.0:
                return {"valid": False, "reason": f"non_positive_or_non_finite_weight:{idx_o}", "ranked_causes": [], "is_authorization_grant": False}

        res = dict(
            super().localize(
                candidates=candidates,
                test_outcomes=test_outcomes,
                priors=priors,
                dependency_parents=dependency_parents,
                leak_prob=leak_prob,
                fault_trigger_prob=fault_trigger_prob,
            )
        )
        if res.get("valid"):
            cand_list = list(dict.fromkeys(str(c) for c in candidates))
            src_sets: Dict[str, Set[str]] = {c: set() for c in cand_list}
            for i, item in enumerate(test_outcomes):
                if not bool(item.get("failed", False)):
                    continue
                src_r = str(item.get("root_source", item.get("test_id", f"obs_{i}")))
                cov = set(str(x) for x in item.get("covered_nodes", ()))
                for c in cand_list:
                    if c in cov:
                        src_sets[c].add(src_r)
            res["effective_failure_sources"] = {c: float(len(src_sets[c])) for c in cand_list}
        res["is_authorization_grant"] = False
        return res

    @staticmethod
    def _build_dag(
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str]],
    ) -> Tuple[List[str], Dict[str, Set[str]], Dict[str, Set[str]], bool]:
        """Construct adjacency dicts and check acyclicity via Kahn's topological sort."""
        v_list = list(dict.fromkeys(str(n) for n in nodes))
        v_set = set(v_list)
        children: Dict[str, Set[str]] = {n: set() for n in v_list}
        parents: Dict[str, Set[str]] = {n: set() for n in v_list}
        for u_raw, v_raw in edges:
            u, v = str(u_raw), str(v_raw)
            if u not in v_set:
                v_list.append(u)
                v_set.add(u)
                children[u] = set()
                parents[u] = set()
            if v not in v_set:
                v_list.append(v)
                v_set.add(v)
                children[v] = set()
                parents[v] = set()
            if u == v:
                return v_list, children, parents, True
            if v not in children[u]:
                children[u].add(v)
                parents[v].add(u)

        indeg = {n: len(parents[n]) for n in v_list}
        q: deque[str] = deque(n for n in v_list if indeg[n] == 0)
        visited = 0
        while q:
            cur = q.popleft()
            visited += 1
            for nxt in children[cur]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    q.append(nxt)
        has_cycle = visited != len(v_list)
        return v_list, children, parents, has_cycle

    @staticmethod
    def _reachable(starts: Sequence[str], adj: Dict[str, Set[str]], *, exclude_starts: bool = False) -> Set[str]:
        seen: Set[str] = set()
        q: deque[str] = deque()
        for s in starts:
            if s in adj and s not in seen:
                seen.add(s)
                q.append(s)
        while q:
            cur = q.popleft()
            for nxt in adj.get(cur, ()):
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        if exclude_starts:
            return seen - set(starts)
        return seen

    @classmethod
    def is_backdoor_admissible(
        cls,
        *,
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        treatment: str,
        outcome: str,
        adjustment_set: Sequence[str],
        unobserved_nodes: Sequence[str] = (),
    ) -> bool:
        """Exact Pearl Back-Door Criterion via Ancestral Moralization over mutilated DAG G_{underline{X}}."""
        v_list, children, parents, has_cycle = cls._build_dag(nodes, edges)
        if has_cycle or treatment not in children or outcome not in children or treatment == outcome:
            return False
        unobs = set(str(u) for u in unobserved_nodes)
        z_set = set(str(z) for z in adjustment_set)
        if (z_set & unobs) or treatment in z_set or outcome in z_set:
            return False
        if not z_set.issubset(set(v_list)):
            return False

        # Condition (i): no node in Z may be a descendant of X in original DAG
        desc_x = cls._reachable([treatment], children, exclude_starts=True)
        if z_set & desc_x:
            return False

        # Mutilated DAG G_{\underline{X}}: delete all outgoing edges from treatment
        mut_parents: Dict[str, Set[str]] = {
            n: {p for p in parents[n] if p != treatment}
            for n in v_list
        }
        anc = cls._reachable([treatment, outcome, *sorted(z_set)], mut_parents, exclude_starts=False)

        # Moral graph M(anc): undirected edges in anc + co-parents of any node in anc
        moral: Dict[str, Set[str]] = {n: set() for n in anc}
        for c in anc:
            ps = sorted(p for p in mut_parents[c] if p in anc)
            for idx_i, p1 in enumerate(ps):
                moral[p1].add(c)
                moral[c].add(p1)
                for p2 in ps[idx_i + 1:]:
                    moral[p1].add(p2)
                    moral[p2].add(p1)

        # X and Y are d-separated by Z in G_{\underline{X}} iff no path in M(anc) \ Z
        if treatment in z_set or outcome in z_set:
            return False
        seen: Set[str] = {treatment}
        q: deque[str] = deque([treatment])
        while q:
            cur = q.popleft()
            if cur == outcome:
                return False
            for nxt in moral.get(cur, ()):
                if nxt not in z_set and nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        return True

    @classmethod
    def find_backdoor_adjustment_set(
        cls,
        *,
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        treatment: str,
        outcome: str,
        unobserved_nodes: Sequence[str] = (),
        max_exact_candidates: int = 12,
    ) -> Dict[str, Any]:
        """Discover a minimal admissible Back-Door adjustment set Z (if identifiable)."""
        t0 = time.perf_counter()
        v_list, children, parents, has_cycle = cls._build_dag(nodes, edges)
        if has_cycle:
            return {
                "valid": False,
                "identifiable": False,
                "reason": "cyclic_causal_graph_rejected",
                "adjustment_set": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if treatment not in children or outcome not in children or treatment == outcome:
            return {
                "valid": False,
                "identifiable": False,
                "reason": "invalid_treatment_or_outcome",
                "adjustment_set": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        unobs = set(str(u) for u in unobserved_nodes)
        desc_x = cls._reachable([treatment], children, exclude_starts=True)
        # Candidate observable non-descendant confounders/ancestors
        pool = sorted(
            n for n in v_list
            if n not in unobs and n != treatment and n != outcome and n not in desc_x
        )

        # Priority 1: empty set (unconfounded back-door path)
        if cls.is_backdoor_admissible(
            nodes=v_list, edges=edges, treatment=treatment, outcome=outcome,
            adjustment_set=[], unobserved_nodes=unobs,
        ):
            return {
                "valid": True,
                "identifiable": True,
                "adjustment_set": [],
                "candidate_pool": pool,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # Restrict pool primarily to back-door relevant ancestors in G_{\underline{X}} (avoids spurious M-bias colliders)
        mut_parents = {n: {p for p in parents[n] if p != treatment} for n in v_list}
        rel_anc = cls._reachable([treatment, outcome], mut_parents, exclude_starts=True) & set(pool)
        search_pool = sorted(rel_anc) if rel_anc else pool
        if len(search_pool) <= max_exact_candidates:
            for k in range(1, len(search_pool) + 1):
                for comb in combinations(search_pool, k):
                    if cls.is_backdoor_admissible(
                        nodes=v_list, edges=edges, treatment=treatment, outcome=outcome,
                        adjustment_set=comb, unobserved_nodes=unobs,
                    ):
                        return {
                            "valid": True,
                            "identifiable": True,
                            "adjustment_set": list(comb),
                            "candidate_pool": pool,
                            "is_authorization_grant": False,
                            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                        }

        # Fallback: greedy backward elimination from full rel_anc / pool
        cur = list(search_pool)
        if cls.is_backdoor_admissible(
            nodes=v_list, edges=edges, treatment=treatment, outcome=outcome,
            adjustment_set=cur, unobserved_nodes=unobs,
        ):
            changed = True
            while changed:
                changed = False
                for z in list(cur):
                    trial = [x for x in cur if x != z]
                    if cls.is_backdoor_admissible(
                        nodes=v_list, edges=edges, treatment=treatment, outcome=outcome,
                        adjustment_set=trial, unobserved_nodes=unobs,
                    ):
                        cur = trial
                        changed = True
                        break
            return {
                "valid": True,
                "identifiable": True,
                "adjustment_set": cur,
                "candidate_pool": pool,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        return {
            "valid": True,
            "identifiable": False,
            "reason": "no_observable_backdoor_adjustment_set",
            "adjustment_set": [],
            "candidate_pool": pool,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def rank_counterfactual_causes(
        cls,
        *,
        candidates: Sequence[str],
        test_outcomes: Sequence[Dict[str, Any]],
        dependency_parents: Optional[Dict[str, Sequence[str]]] = None,
        priors: Optional[Dict[str, float]] = None,
        leak_prob: float = 0.05,
        fault_trigger_prob: float = 0.90,
        outcome_node: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Rank candidate bugs by Pearl PN/PS/PNS + back-door identifiability over call/dataflow DAG."""
        res = cls.localize(
            candidates=candidates,
            test_outcomes=test_outcomes,
            priors=priors,
            dependency_parents=dependency_parents,
            leak_prob=leak_prob,
            fault_trigger_prob=fault_trigger_prob,
        )
        if not res.get("valid"):
            return res
        dep_map = dependency_parents or {}
        edges = [(str(p), str(child)) for child, ps in dep_map.items() for p in ps]
        cand_list = list(dict.fromkeys(str(c) for c in candidates))
        top_x = res.get("top_suspect", "")
        v_all, ch_map, _, has_cycle = cls._build_dag(cand_list, edges)
        if has_cycle:
            res["backdoor_audit"] = {
                "valid": False,
                "reason": "cyclic_causal_graph_rejected",
                "is_authorization_grant": False,
            }
        else:
            if outcome_node is not None:
                target_y = str(outcome_node)
            else:
                sinks = [n for n in sorted(v_all) if not ch_map.get(n) and n != top_x]
                others = [n for n in sorted(v_all) if n != top_x]
                target_y = sinks[0] if sinks else (others[0] if others else "")
            if top_x and target_y and top_x != target_y:
                res["backdoor_audit"] = cls.find_backdoor_adjustment_set(
                    nodes=cand_list,
                    edges=edges,
                    treatment=top_x,
                    outcome=target_y,
                )
            else:
                res["backdoor_audit"] = {
                    "valid": True,
                    "identifiable": True,
                    "adjustment_set": [],
                    "is_authorization_grant": False,
                }
        res["is_authorization_grant"] = False
        return res


class CausalShapleyAttributor:
    """Exact & permutation Causal Shapley-Owen multi-fault credit assignment over do-interventions."""

    @staticmethod
    def build_mechanism_oracle(
        failure_mechanisms: Sequence[Dict[str, Any]],
    ) -> Callable[[Set[str]], float]:
        """Build deterministic counterfactual pass-probability oracle v(S) from failure mechanisms."""
        parsed: List[Tuple[str, Set[str], float]] = []
        tot_w = 0.0
        for idx, mech in enumerate(failure_mechanisms):
            if not isinstance(mech, dict):
                raise ValueError(f"failure_mechanism_not_dict:{idx}")
            raw_w = mech.get("weight", 1.0)
            if raw_w is None or isinstance(raw_w, bool):
                raise ValueError(f"invalid_failure_mechanism_weight:{idx}")
            try:
                w = float(raw_w)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid_failure_mechanism_weight:{idx}") from exc
            if not math.isfinite(w) or w < 0.0:
                raise ValueError(f"non_finite_or_negative_mechanism_weight:{idx}")
            if w == 0.0:
                continue
            if "required_all_fixes" in mech or "conjunctive_fixes" in mech:
                req = set(str(x) for x in mech.get("required_all_fixes", mech.get("conjunctive_fixes", ())))
                parsed.append(("conjunctive", req, w))
            else:
                req = set(str(x) for x in mech.get("covered_bugs", mech.get("required_any_fix", ())))
                parsed.append(("disjunctive", req, w))
            tot_w += w
        if failure_mechanisms and tot_w <= 0.0:
            raise ValueError("zero_total_mechanism_weight")

        def _oracle(fixed_set: Set[str]) -> float:
            if tot_w <= 0.0:
                return 1.0
            pass_w = 0.0
            for mode, req, w in parsed:
                if not req:
                    pass_w += w
                elif mode == "conjunctive":
                    if req.issubset(fixed_set):
                        pass_w += w
                else:
                    if req & fixed_set:
                        pass_w += w
            return pass_w / tot_w

        return _oracle

    @classmethod
    def attribute(
        cls,
        *,
        candidates: Sequence[str],
        counterfactual_pass_fn: Optional[Callable[[Set[str]], float]] = None,
        failure_mechanisms: Optional[Sequence[Dict[str, Any]]] = None,
        exact_k_limit: int = 8,
        mc_permutations: int = 256,
        seed: int = 33013,
    ) -> Dict[str, Any]:
        """Compute exact Shapley + Owen interactions (K <= exact_k_limit) or antithetic MC Shapley."""
        t0 = time.perf_counter()
        for p_name, raw_v in (("exact_k_limit", exact_k_limit), ("mc_permutations", mc_permutations), ("seed", seed)):
            if raw_v is None or isinstance(raw_v, bool):
                return {"valid": False, "reason": f"invalid_shapley_param:{p_name}", "shapley_values": {}, "top_co_culprits": [], "is_authorization_grant": False}
            try:
                f_v = float(raw_v)
            except (TypeError, ValueError):
                return {"valid": False, "reason": f"invalid_shapley_param:{p_name}", "shapley_values": {}, "top_co_culprits": [], "is_authorization_grant": False}
            if not math.isfinite(f_v):
                return {"valid": False, "reason": f"non_finite_shapley_param:{p_name}", "shapley_values": {}, "top_co_culprits": [], "is_authorization_grant": False}
        exact_k_i = int(exact_k_limit)
        mc_perms_i = int(mc_permutations)
        seed_i = int(seed)
        if exact_k_i < 0 or mc_perms_i < 1:
            return {"valid": False, "reason": "non_positive_shapley_hyperparam", "shapley_values": {}, "top_co_culprits": [], "is_authorization_grant": False}
        cands = list(dict.fromkeys(str(c) for c in candidates if str(c).strip()))
        k = len(cands)
        if k == 0:
            return {
                "valid": False,
                "reason": "no_candidates",
                "shapley_values": {},
                "top_co_culprits": [],
                "is_authorization_grant": False,
            }

        oracle = counterfactual_pass_fn
        if oracle is None:
            if not failure_mechanisms:
                return {
                    "valid": False,
                    "reason": "requires_counterfactual_pass_fn_or_failure_mechanisms",
                    "shapley_values": {},
                    "top_co_culprits": [],
                    "is_authorization_grant": False,
                }
            try:
                oracle = cls.build_mechanism_oracle(failure_mechanisms)
            except (TypeError, ValueError) as exc:
                return {
                    "valid": False,
                    "reason": str(exc),
                    "shapley_values": {},
                    "top_co_culprits": [],
                    "is_authorization_grant": False,
                }

        def _safe_eval(fixed: Set[str]) -> Optional[float]:
            try:
                val = float(oracle(fixed))
                return val if math.isfinite(val) else None
            except (TypeError, ValueError, ZeroDivisionError):
                return None

        v_empty = _safe_eval(set())
        v_full = _safe_eval(set(cands))
        if v_empty is None or v_full is None:
            return {
                "valid": False,
                "reason": "non_finite_oracle_evaluation",
                "shapley_values": {},
                "top_co_culprits": [],
                "is_authorization_grant": False,
            }

        shapley: Dict[str, float] = {c: 0.0 for c in cands}
        interactions: Dict[str, float] = {}
        solver = "exact_coalitional"

        if k <= exact_k_i:
            n_masks = 1 << k
            values: List[float] = [0.0] * n_masks
            values[0] = v_empty
            values[n_masks - 1] = v_full
            for mask in range(1, n_masks - 1):
                subset = {cands[i] for i in range(k) if (mask >> i) & 1}
                v_m = _safe_eval(subset)
                if v_m is None:
                    return {
                        "valid": False,
                        "reason": "non_finite_oracle_subset_evaluation",
                        "shapley_values": {},
                        "top_co_culprits": [],
                        "is_authorization_grant": False,
                    }
                values[mask] = v_m

            fact_k = float(math.factorial(k))
            fact_cache = [float(math.factorial(s)) for s in range(k + 1)]
            for i in range(k):
                bit_i = 1 << i
                phi_i = 0.0
                for mask in range(n_masks):
                    if mask & bit_i:
                        continue
                    s_sz = mask.bit_count()
                    w = (fact_cache[s_sz] * fact_cache[k - s_sz - 1]) / fact_k
                    phi_i += w * (values[mask | bit_i] - values[mask])
                shapley[cands[i]] = phi_i

            if k >= 2:
                fact_km1 = float(math.factorial(k - 1))
                for i in range(k):
                    bi = 1 << i
                    for j in range(i + 1, k):
                        bj = 1 << j
                        phi_ij = 0.0
                        for mask in range(n_masks):
                            if (mask & bi) or (mask & bj):
                                continue
                            s_sz = mask.bit_count()
                            w_int = (fact_cache[s_sz] * fact_cache[k - s_sz - 2]) / fact_km1
                            delta2 = (
                                values[mask | bi | bj]
                                - values[mask | bi]
                                - values[mask | bj]
                                + values[mask]
                            )
                            phi_ij += w_int * delta2
                        interactions[f"{cands[i]}__{cands[j]}"] = phi_ij
        else:
            solver = "stratified_permutation_mc"
            rng = random.Random(seed_i)
            accum = {c: 0.0 for c in cands}
            n_perms = max(16, mc_perms_i)
            for _ in range(n_perms):
                order = list(cands)
                rng.shuffle(order)
                # Antithetic pair: forward and reversed permutation reduce variance dramatically
                for seq in (order, list(reversed(order))):
                    cur_set: Set[str] = set()
                    cur_v = v_empty
                    for elem in seq:
                        cur_set.add(elem)
                        nxt_v = v_full if len(cur_set) == k else _safe_eval(cur_set)
                        if nxt_v is None:
                            return {
                                "valid": False,
                                "reason": "non_finite_oracle_perm_evaluation",
                                "shapley_values": {},
                                "top_co_culprits": [],
                                "is_authorization_grant": False,
                            }
                        accum[elem] += nxt_v - cur_v
                        cur_v = nxt_v
            denom = float(2 * n_perms)
            for c in cands:
                shapley[c] = accum[c] / denom
            # Exact efficiency projection: sum_i phi_i = v_full - v_empty
            gap = (v_full - v_empty) - sum(shapley.values())
            adj = gap / float(k)
            for c in cands:
                shapley[c] += adj

        ranked = sorted(cands, key=lambda c: (-shapley[c], c))
        eff_err = abs(sum(shapley.values()) - (v_full - v_empty))
        return {
            "valid": True,
            "solver": solver,
            "v_none_fixed": v_empty,
            "v_all_fixed": v_full,
            "efficiency_error": eff_err,
            "shapley_values": shapley,
            "pairwise_interactions": interactions,
            "top_co_culprits": ranked,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ActiveIDSDiagnosticProber(ActiveDiagnosticProber):
    """Belief-Space POMDP + Information-Directed Sampling (Psi_t = Delta^2 / g) Active Prober."""

    @staticmethod
    def _normalize_probe(probe: Dict[str, Any], idx: int) -> Dict[str, Any]:
        norm = dict(probe)
        norm.setdefault("probe_id", f"probe_{idx}")
        if "discriminates" not in norm and "target_hypotheses" in norm:
            norm["discriminates"] = norm["target_hypotheses"]
        if "false_positive_rate" not in norm and "false_positive" in norm:
            norm["false_positive_rate"] = norm["false_positive"]
        return norm

    @classmethod
    def select_probe_ids(
        cls,
        *,
        hypotheses: Sequence[str],
        posterior_probs: Sequence[float],
        candidate_probes: Sequence[Dict[str, Any]],
        patch_cost_on_wrong_hypothesis: float = 10.0,
        confidence_threshold: float = 0.72,
        entropy_threshold_bits: float = 0.75,
        epistemic_weight: float = 2.5,
        max_probe_cost: Optional[float] = None,
        min_info_gain_nats: float = 1e-9,
    ) -> Dict[str, Any]:
        """Select optimal diagnostic probe via V30 POMDP Expected Free Energy & IDS ratio Psi_t."""
        norm_probes = [cls._normalize_probe(p, idx) for idx, p in enumerate(candidate_probes)]
        base = cls.recommend_probe(
            hypotheses=hypotheses,
            posterior_probs=posterior_probs,
            candidate_probes=norm_probes,
            patch_cost_on_wrong_hypothesis=patch_cost_on_wrong_hypothesis,
            confidence_threshold=confidence_threshold,
            entropy_threshold_bits=entropy_threshold_bits,
            epistemic_weight=epistemic_weight,
            max_probe_cost=max_probe_cost,
            min_info_gain_nats=min_info_gain_nats,
        )
        if not base.get("valid"):
            return base

        # Compute exact IDS metric Psi_t(a) = Delta_t(a)^2 / g_t(a) safely (zero-info -> rejected)
        probs = [float(p) for p in posterior_probs]
        tot = sum(probs)
        belief = [p / tot for p in probs]
        h_cur_nats = -sum(p * math.log(p) for p in belief if p > 1e-12)
        breakdown = {row["action"]: row for row in base.get("action_breakdown", [])}
        probe_evals: Dict[str, Dict[str, Any]] = {}
        best_ids_probe: Optional[str] = None
        best_psi = float("inf")

        for np_dict in norm_probes:
            pid = str(np_dict["probe_id"])
            if pid not in breakdown:
                continue
            ig_nats = float(breakdown[pid]["immediate_info_gain_nats"])
            cost = float(np_dict.get("cost", 0.5))
            rem_h = max(0.0, h_cur_nats - ig_nats)
            delta = cost + rem_h
            psi = (delta * delta) / ig_nats if ig_nats > max(1e-12, float(min_info_gain_nats)) else float("inf")
            probe_evals[pid] = {
                "cost": round(cost, 6),
                "info_gain_nats": round(ig_nats, 8),
                "info_gain_bits": round(ig_nats / math.log(2.0), 8),
                "expected_regret_proxy": round(delta, 8),
                "ids_info_ratio": round(psi, 8) if math.isfinite(psi) else float("inf"),
            }
            if math.isfinite(psi) and (psi < best_psi - 1e-12 or (abs(psi - best_psi) <= 1e-12 and (best_ids_probe is None or pid < best_ids_probe))):
                best_psi = psi
                best_ids_probe = pid

        rej_zero = [
            r["probe_id"] for r in base.get("rejected_probes", [])
            if r.get("reason") == "zero_info_gain"
        ]
        rej_budget = [
            r["probe_id"] for r in base.get("rejected_probes", [])
            if "over_budget" in str(r.get("reason", ""))
        ]

        out = dict(base)
        need_probe = base.get("recommended_mode") == "PROBE_BEFORE_PATCH"
        out["selected_probe"] = (best_ids_probe or base.get("highest_voi_per_cost_probe")) if need_probe else None
        out["ids_best_probe"] = best_ids_probe
        if need_probe and best_ids_probe is not None and best_ids_probe in breakdown:
            row = breakdown[best_ids_probe]
            out["pomdp_recommended_action"] = base.get("recommended_action")
            out["recommended_action"] = best_ids_probe
            ig_sel = float(row["immediate_info_gain_nats"])
            out["expected_info_gain_nats"] = round(ig_sel, 8)
            out["expected_info_gain_bits"] = round(ig_sel / math.log(2.0), 8)
            if best_ids_probe in probe_evals:
                cost_sel = max(1e-9, float(probe_evals[best_ids_probe]["cost"]))
                out["voi_per_cost"] = round(ig_sel / cost_sel, 8)
                out["ids_info_ratio"] = probe_evals[best_ids_probe]["ids_info_ratio"]
            if "expected_free_energy" in row:
                out["expected_free_energy"] = float(row["expected_free_energy"])
        out["probe_evaluations"] = probe_evals
        out["rejected_zero_info_probes"] = rej_zero
        out["rejected_over_budget_probes"] = rej_budget
        out["is_authorization_grant"] = False
        return out

    @classmethod
    def diagnose_before_patch_step(
        cls,
        *,
        hypotheses: Sequence[str],
        posterior_probs: Sequence[float],
        candidate_probes: Sequence[Dict[str, Any]],
        confidence_threshold: float = 0.72,
        entropy_threshold_bits: float = 0.75,
        max_probe_cost: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Enforce Diagnose-Before-Patch gate: block speculative mutation when entropy exceeds threshold."""
        res = cls.select_probe_ids(
            hypotheses=hypotheses,
            posterior_probs=posterior_probs,
            candidate_probes=candidate_probes,
            confidence_threshold=confidence_threshold,
            entropy_threshold_bits=entropy_threshold_bits,
            max_probe_cost=max_probe_cost,
        )
        return res

    @classmethod
    def update_and_recheck_gate(
        cls,
        *,
        hypotheses: Sequence[str],
        posterior_probs: Sequence[float],
        executed_probe: Dict[str, Any],
        observed_positive: bool,
        remaining_probes: Sequence[Dict[str, Any]] = (),
        confidence_threshold: float = 0.72,
        entropy_threshold_bits: float = 0.75,
        max_probe_cost: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Apply exact Bayesian likelihood update for probe observation & re-evaluate PATCH vs PROBE."""
        hyps = [str(h) for h in hypotheses]
        if not hyps or len(posterior_probs) != len(hyps):
            return {"valid": False, "reason": "mismatched_hypotheses", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        try:
            probs = [float(p) for p in posterior_probs]
        except (TypeError, ValueError):
            return {"valid": False, "reason": "non_numeric_posterior_probs", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        if any(not math.isfinite(p) or p < 0.0 for p in probs) or sum(probs) <= 0.0:
            return {"valid": False, "reason": "invalid_posterior_probs", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        if not isinstance(executed_probe, dict):
            return {"valid": False, "reason": "executed_probe_not_dict", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        p_norm = cls._normalize_probe(executed_probe, 0)
        raw_tpr = p_norm.get("sensitivity", 0.92)
        raw_fpr = p_norm.get("false_positive_rate", 0.06)
        if raw_tpr is None or raw_fpr is None or isinstance(raw_tpr, bool) or isinstance(raw_fpr, bool):
            return {"valid": False, "reason": "invalid_probe_likelihood", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        try:
            tpr_r = float(raw_tpr)
            fpr_r = float(raw_fpr)
        except (TypeError, ValueError):
            return {"valid": False, "reason": "non_numeric_probe_likelihood", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        if not math.isfinite(tpr_r) or not math.isfinite(fpr_r) or not (0.0 <= tpr_r <= 1.0) or not (0.0 <= fpr_r <= 1.0):
            return {"valid": False, "reason": "invalid_probe_likelihood", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        tpr = max(0.01, min(0.99, tpr_r))
        fpr = max(0.01, min(0.99, fpr_r))
        targets = set(str(x) for x in p_norm.get("discriminates", ()))

        unnorm: List[float] = []
        tot_prior = sum(probs)
        for h, p in zip(hyps, probs):
            prior_h = p / tot_prior
            l_pos = tpr if h in targets else fpr
            likelihood = l_pos if observed_positive else (1.0 - l_pos)
            unnorm.append(prior_h * likelihood)
        z = sum(unnorm)
        if z <= 0.0:
            return {"valid": False, "reason": "zero_evidence_marginal", "recommended_mode": "ABSTAIN", "is_authorization_grant": False}
        updated = [u / z for u in unnorm]

        gate = cls.select_probe_ids(
            hypotheses=hyps,
            posterior_probs=updated,
            candidate_probes=remaining_probes,
            confidence_threshold=confidence_threshold,
            entropy_threshold_bits=entropy_threshold_bits,
            max_probe_cost=max_probe_cost,
        )
        gate["updated_posterior"] = {h: round(u, 6) for h, u in zip(hyps, updated)}
        gate["is_authorization_grant"] = False
        return gate


__all__ = [
    "ActiveDiagnosticProber",
    "ActiveIDSDiagnosticProber",
    "BayesianCausalLocalizer",
    "CausalShapleyAttributor",
    "DoCalcBayesianLocalizer",
]
