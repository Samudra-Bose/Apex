"""APEX INFINITY V33 AION-Omega Layer 2: Bayesian-Causal Fault Localization & Active Inference Probing."""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .asdvif_epistemic_experiment import CorrelatedBayesianEngine
from .v30_strategy_game_pomdp import ActiveInferencePOMDPPlanner
from .v32_causal_continual import StructuralCausalModel


class BayesianCausalLocalizer:
    """Correlation-guarded Noisy-OR + Pearl Counterfactual (PN/PS) fault localizer."""

    @staticmethod
    def _validate_dist(
        candidates: Sequence[str], priors: Optional[Dict[str, float]] = None
    ) -> Dict[str, float]:
        if not candidates:
            return {}
        n = len(candidates)
        if not priors:
            return {c: 1.0 / float(n) for c in candidates}
        raw: Dict[str, float] = {}
        for c in candidates:
            val = float(priors.get(c, 1.0 / float(n)))
            if not math.isfinite(val) or val < 0.0:
                raise ValueError(f"Invalid non-finite or negative prior for {c}: {val}")
            raw[c] = max(1e-6, val)
        z = sum(raw.values())
        return {c: raw[c] / z for c in candidates}

    _FAIL_PARENT_THRESH = 0.5
    _BLAME_WEIGHTS = (0.55, 0.20, 0.10, 0.15)  # posterior, PN, PS, PNS

    @classmethod
    def _compute_pearl_pn_ps(
        cls,
        candidate: str,
        candidates: Sequence[str],
        dependency_parents: Dict[str, Sequence[str]],
        direct_failure_rate: Dict[str, float],
    ) -> Dict[str, float]:
        """Use V32 StructuralCausalModel (Pearl 3-step counterfactual) with SCC condensation for cycle symmetry."""
        cand_sorted = sorted(candidates)
        cand_set = set(cand_sorted)

        # Iterative/recursive Tarjan SCC over cand_sorted -> children map so cycles are broken order-invariantly
        children: Dict[str, List[str]] = {c: [] for c in cand_sorted}
        for v in cand_sorted:
            for p in dependency_parents.get(v, ()):
                if p in cand_set and p != v and v not in children[p]:
                    children[p].append(v)

        index_counter = 0
        indices: Dict[str, int] = {}
        lowlink: Dict[str, int] = {}
        scc_stack: List[str] = []
        on_stack: set[str] = set()
        sccs: List[List[str]] = []

        for root in cand_sorted:
            if root in indices:
                continue
            call_stack: List[Tuple[str, List[str], int]] = [(root, sorted(children[root]), 0)]
            indices[root] = lowlink[root] = index_counter
            index_counter += 1
            scc_stack.append(root)
            on_stack.add(root)
            while call_stack:
                v, nbrs, n_idx = call_stack[-1]
                if n_idx < len(nbrs):
                    w = nbrs[n_idx]
                    call_stack[-1] = (v, nbrs, n_idx + 1)
                    if w not in indices:
                        indices[w] = lowlink[w] = index_counter
                        index_counter += 1
                        scc_stack.append(w)
                        on_stack.add(w)
                        call_stack.append((w, sorted(children[w]), 0))
                    elif w in on_stack:
                        lowlink[v] = min(lowlink[v], indices[w])
                else:
                    call_stack.pop()
                    if call_stack:
                        parent_v = call_stack[-1][0]
                        lowlink[parent_v] = min(lowlink[parent_v], lowlink[v])
                    if lowlink[v] == indices[v]:
                        comp: List[str] = []
                        while True:
                            w = scc_stack.pop()
                            on_stack.remove(w)
                            comp.append(w)
                            if w == v:
                                break
                        sccs.append(sorted(comp))

        scc_id: Dict[str, int] = {}
        for idx_s, comp in enumerate(sccs):
            for c in comp:
                scc_id[c] = idx_s

        # Inter-SCC parents (removes intra-SCC back-edges symmetrically for every member of a cycle)
        inter_parents: Dict[str, List[str]] = {}
        for c in cand_sorted:
            comp_idx = scc_id[c]
            ext = sorted({
                p
                for peer in sccs[comp_idx]
                for p in dependency_parents.get(peer, ())
                if p in cand_set and scc_id[p] != comp_idx
            })
            inter_parents[c] = ext

        # Check whether candidate or any transitive descendant had observed failing execution
        reach: set[str] = {candidate}
        q = [candidate]
        while q:
            cur = q.pop()
            for nxt in children.get(cur, ()):
                if nxt not in reach:
                    reach.add(nxt)
                    q.append(nxt)
        involved_in_failure = any(direct_failure_rate.get(n, 0.0) > 0.0 for n in reach)

        scm = StructuralCausalModel()
        # Tarjan produces reverse topological order (sinks first -> roots last); iterate reversed for parent-first add
        for comp in reversed(sccs):
            for v in comp:
                pars = inter_parents[v]

                def _fn(vals: Dict[str, float], _pars: Tuple[str, ...] = tuple(pars)) -> float:
                    parent_drive = max((float(vals.get(p, 0.0)) for p in _pars), default=0.0)
                    return 1.0 if parent_drive >= cls._FAIL_PARENT_THRESH else 0.0

                scm.add_equation(v, pars, _fn)

        sinks = [
            c
            for c in cand_sorted
            if not any(scc_id[other] != scc_id[c] and c in inter_parents[other] for other in cand_sorted)
        ]
        direct_bad = [c for c in cand_sorted if direct_failure_rate.get(c, 0.0) >= cls._FAIL_PARENT_THRESH]
        y_parents = list(dict.fromkeys(sinks + direct_bad)) or list(cand_sorted)
        scm.add_equation(
            "Y_failure",
            y_parents,
            lambda vals, _yp=tuple(y_parents): 1.0 if max((float(vals.get(s, 0.0)) for s in _yp), default=0.0) >= cls._FAIL_PARENT_THRESH else 0.0,
        )

        # Descendants & ancestors using inter-SCC DAG + cycle co-reachability
        if not involved_in_failure or direct_failure_rate.get(candidate, 0.0) <= 0.0:
            return {
                "probability_of_necessity_pn": 0.0,
                "probability_of_sufficiency_ps": 0.0,
                "probability_of_necessity_and_sufficiency_pns": 0.0,
                "root_cause_bonus": 0.0,
            }

        def _inter_ancestors(node: str) -> set[str]:
            seen: set[str] = set()
            st = list(inter_parents.get(node, ()))
            while st:
                cur = st.pop()
                if cur in cand_set and cur not in seen:
                    seen.add(cur)
                    st.extend(inter_parents.get(cur, ()))
            return seen

        cand_ancestors = _inter_ancestors(candidate)
        obs_fail = {
            c: 1.0 if (c == candidate or (c in cand_ancestors and direct_failure_rate.get(c, 0.0) >= cls._FAIL_PARENT_THRESH)) else 0.0
            for c in cand_sorted
        }
        changed = True
        while changed:
            changed = False
            for c in cand_sorted:
                if obs_fail[c] < cls._FAIL_PARENT_THRESH:
                    if any(obs_fail.get(p, 0.0) >= cls._FAIL_PARENT_THRESH for p in inter_parents.get(c, ())):
                        obs_fail[c] = 1.0
                        changed = True
        obs_fail["Y_failure"] = 1.0

        cf_nec = scm.counterfactual(
            observed_evidence=obs_fail,
            interventions={candidate: 0.0},
            query_var="Y_failure",
        )
        pn_raw = 0.0
        if cf_nec.get("status") == "SOLVED":
            cf_y = float(cf_nec.get("counterfactual_value", 1.0))
            pn_raw = max(0.0, min(1.0, 1.0 - cf_y))

        obs_ok = {c: 0.0 for c in cand_sorted}
        obs_ok["Y_failure"] = 0.0
        cf_suf = scm.counterfactual(
            observed_evidence=obs_ok,
            interventions={candidate: 1.0},
            query_var="Y_failure",
        )
        ps_raw = 0.0
        if cf_suf.get("status") == "SOLVED":
            cf_y2 = float(cf_suf.get("counterfactual_value", 0.0))
            ps_raw = max(0.0, min(1.0, cf_y2))

        has_failing_parent = any(
            direct_failure_rate.get(p, 0.0) >= cls._FAIL_PARENT_THRESH
            for p in inter_parents.get(candidate, ())
            if p in cand_set
        )
        root_bonus = 0.25 if (not inter_parents.get(candidate) or not has_failing_parent) else 0.0
        # Pearl Theorem 9.2.15 (monotonicity): PNS = P(Y_{do(v=1)}=1, Y_{do(v=0)}=0)
        pns_raw = max(0.0, min(1.0, pn_raw + ps_raw - 1.0)) if (pn_raw > 0.0 and ps_raw > 0.0) else 0.0
        return {
            "probability_of_necessity_pn": round(pn_raw, 6),
            "probability_of_sufficiency_ps": round(ps_raw, 6),
            "probability_of_necessity_and_sufficiency_pns": round(pns_raw, 6),
            "root_cause_bonus": round(root_bonus, 6),
        }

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
        """Compute correlation-guarded Noisy-OR Bayesian posteriors + Pearl PN/PS blame ranking."""
        t0 = time.perf_counter()
        if not candidates:
            return {
                "valid": False,
                "reason": "no_candidates",
                "ranked_causes": [],
                "posterior": {},
                "entropy_bits": 0.0,
                "is_authorization_grant": False,
            }

        cand_list = list(dict.fromkeys(str(c) for c in candidates))
        try:
            prior_map = cls._validate_dist(cand_list, priors)
        except ValueError as exc:
            return {
                "valid": False,
                "reason": str(exc),
                "ranked_causes": [],
                "posterior": {},
                "entropy_bits": 0.0,
                "is_authorization_grant": False,
            }
        dep_map = {str(k): [str(p) for p in v] for k, v in (dependency_parents or {}).items()}
        lp_raw, pt_raw = float(leak_prob), float(fault_trigger_prob)
        if not math.isfinite(lp_raw) or not math.isfinite(pt_raw):
            return {
                "valid": False,
                "reason": "non_finite_leak_or_trigger_prob",
                "ranked_causes": [],
                "posterior": {},
                "entropy_bits": 0.0,
                "is_authorization_grant": False,
            }
        p_leak = max(1e-4, min(0.5, lp_raw))
        p_trig = max(0.5, min(0.999, pt_raw))

        # Accumulate Noisy-OR likelihoods per observation with source_root_id for echo discounting
        observations: List[Tuple[str, Dict[str, float]]] = []
        cover_fail_counts: Dict[str, float] = {c: 0.0 for c in cand_list}
        cover_total_counts: Dict[str, float] = {c: 0.0 for c in cand_list}
        parsed_outcomes: List[Tuple[str, Set[str], bool, float]] = []
        src_counts: Dict[str, int] = {}

        for idx, item in enumerate(test_outcomes):
            src_root = str(item.get("root_source", item.get("test_id", f"obs_{idx}")))
            covered = set(str(x) for x in item.get("covered_nodes", ()))
            failed = bool(item.get("failed", False))
            w = float(item.get("weight", 1.0))
            if not math.isfinite(w) or w < 0.0:
                return {
                    "valid": False,
                    "reason": "non_finite_or_negative_weight",
                    "ranked_causes": [],
                    "posterior": {},
                    "entropy_bits": 0.0,
                    "is_authorization_grant": False,
                }
            if w == 0.0:
                continue
            src_counts[src_root] = src_counts.get(src_root, 0) + 1
            parsed_outcomes.append((src_root, covered, failed, w))

        for src_root, covered, failed, w in parsed_outcomes:
            echo_denom = float(max(1, src_counts.get(src_root, 1)))
            eff_w = w / echo_denom
            likes: Dict[str, float] = {}
            for c in cand_list:
                is_cov = c in covered
                if is_cov:
                    cover_total_counts[c] += eff_w
                    if failed:
                        cover_fail_counts[c] += eff_w
                # Noisy-OR: P(fail | faulty=c) = 1 - (1 - p_leak)*(1 - p_trig*I(cov))
                p_fail = 1.0 - (1.0 - p_leak) * (1.0 - (p_trig if is_cov else 0.0))
                p_obs = p_fail if failed else (1.0 - p_fail)
                likes[c] = max(1e-6, p_obs ** min(2.0, w))
            observations.append((src_root, likes))

        bayes_res = CorrelatedBayesianEngine.update_with_dependency_guard(
            priors=prior_map,
            observations=observations,
        )
        posterior = bayes_res["posterior"]

        direct_fail_rate = {
            c: (cover_fail_counts[c] / cover_total_counts[c] if cover_total_counts[c] > 0.0 else 0.0)
            for c in cand_list
        }

        ranked: List[Dict[str, Any]] = []
        for c in cand_list:
            cf = cls._compute_pearl_pn_ps(c, cand_list, dep_map, direct_fail_rate)
            post_p = float(posterior.get(c, 0.0))
            # Combined causal blame integrates Bayesian posterior with Pearl PN/PS/PNS counterfactual credit
            w_post, w_pn, w_ps, w_pns = cls._BLAME_WEIGHTS
            causal_score = (
                w_post * post_p
                + w_pn * cf["probability_of_necessity_pn"]
                + w_ps * cf["probability_of_sufficiency_ps"]
                + w_pns * cf["probability_of_necessity_and_sufficiency_pns"]
                + cf["root_cause_bonus"]
            )
            ranked.append(
                {
                    "candidate": c,
                    "posterior_prob": round(post_p, 6),
                    "causal_blame_score": round(causal_score, 6),
                    "fail_coverage_rate": round(direct_fail_rate[c], 6),
                    "probability_of_necessity_pn": cf["probability_of_necessity_pn"],
                    "probability_of_sufficiency_ps": cf["probability_of_sufficiency_ps"],
                    "probability_of_necessity_and_sufficiency_pns": cf["probability_of_necessity_and_sufficiency_pns"],
                }
            )

        ranked.sort(key=lambda r: (-r["causal_blame_score"], -r["posterior_prob"], r["candidate"]))
        top_post = max(posterior.values()) if posterior else 0.0

        return {
            "valid": True,
            "top_suspect": ranked[0]["candidate"],
            "top_posterior": round(top_post, 6),
            "ranked_causes": ranked,
            "posterior": posterior,
            "entropy_bits": 0.0 if abs(float(bayes_res["entropy_bits"])) < 1e-12 else bayes_res["entropy_bits"],
            "effective_independent_sources": bayes_res["effective_independent_sources"],
            "correlated_duplicates_discounted": bayes_res["correlated_duplicates"],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ActiveDiagnosticProber:
    """Active Inference POMDP VoI selector deciding PROBE_BEFORE_PATCH vs PATCH_DIRECTLY."""

    @classmethod
    def recommend_probe(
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
        """Solve finite-horizon POMDP over patch vs informative probes via Expected Free Energy G."""
        t0 = time.perf_counter()
        n_s = len(hypotheses)
        if n_s == 0 or len(posterior_probs) != n_s:
            return {
                "valid": False,
                "reason": "mismatched_hypotheses_and_posterior",
                "recommended_mode": "ABSTAIN",
                "is_authorization_grant": False,
            }

        probs = [float(p) for p in posterior_probs]
        patch_cost_f = float(patch_cost_on_wrong_hypothesis)
        conf_thresh_f = float(confidence_threshold)
        ent_thresh_f = float(entropy_threshold_bits)
        ep_weight_f = float(epistemic_weight)
        min_ig_f = float(min_info_gain_nats)
        max_cost_f = None if max_probe_cost is None else float(max_probe_cost)
        if (
            any((not math.isfinite(p) or p < 0.0) for p in probs)
            or sum(probs) <= 0.0
            or not math.isfinite(patch_cost_f)
            or patch_cost_f < 0.0
            or not math.isfinite(conf_thresh_f)
            or not (0.0 <= conf_thresh_f <= 1.0)
            or not math.isfinite(ent_thresh_f)
            or ent_thresh_f < 0.0
            or not math.isfinite(ep_weight_f)
            or ep_weight_f < 0.0
            or not math.isfinite(min_ig_f)
            or min_ig_f < 0.0
            or (max_cost_f is not None and (not math.isfinite(max_cost_f) or max_cost_f < 0.0))
        ):
            return {
                "valid": False,
                "reason": "non_finite_or_invalid_prober_parameters",
                "recommended_mode": "ABSTAIN",
                "is_authorization_grant": False,
            }
        tot = sum(probs)
        belief = [p / tot for p in probs]
        top_prob = max(belief)
        entropy_bits = -sum(p * math.log2(p) for p in belief if p > 1e-12)

        states = [str(h) for h in hypotheses]
        # Identity transitions (hidden root cause stays fixed during diagnostic probe)
        T_eye = [[1.0 if i == j else 0.0 for j in range(n_s)] for i in range(n_s)]

        # Actions: patch:<hyp> for every candidate hypothesis plus each diagnostic probe
        best_s = max(range(n_s), key=lambda idx: belief[idx])
        patch_action = f"patch:{states[best_s]}"
        patch_actions = [f"patch:{states[s]}" for s in range(n_s)]
        patch_action_set = set(patch_actions)
        actions = list(patch_actions)
        observations = ["signal_positive", "signal_negative"]

        risk_matrix: Dict[str, List[float]] = {
            f"patch:{states[p_idx]}": [
                0.05 if s == p_idx else patch_cost_f
                for s in range(n_s)
            ]
            for p_idx in range(n_s)
        }
        transition_matrix: Dict[str, List[List[float]]] = {pa: T_eye for pa in patch_actions}
        # Patch yields uninformative immediate observation before outcome verification
        observation_matrix: Dict[str, List[List[float]]] = {
            pa: [[0.5, 0.5] for _ in range(n_s)]
            for pa in patch_actions
        }

        expected_patch_risk = sum(belief[s] * risk_matrix[patch_action][s] for s in range(n_s))
        probe_meta: Dict[str, Dict[str, Any]] = {}
        rejected_probes: List[Dict[str, Any]] = []
        for idx_p, p in enumerate(candidate_probes):
            pid = str(p.get("probe_id", f"probe_{idx_p}"))
            c_raw = float(p.get("cost", 0.5))
            tpr_raw = float(p.get("sensitivity", 0.92))
            fpr_raw = float(p.get("false_positive_rate", 0.06))
            if (
                not math.isfinite(c_raw)
                or c_raw < 0.0
                or not math.isfinite(tpr_raw)
                or not (0.0 <= tpr_raw <= 1.0)
                or not math.isfinite(fpr_raw)
                or not (0.0 <= fpr_raw <= 1.0)
            ):
                return {
                    "valid": False,
                    "reason": f"non_finite_or_out_of_range_probe_param:{pid}",
                    "recommended_mode": "ABSTAIN",
                    "is_authorization_grant": False,
                }
            cost = c_raw
            targets = set(str(t) for t in p.get("discriminates", ()))
            tpr = max(0.01, min(0.99, tpr_raw))
            fpr = max(0.01, min(0.99, fpr_raw))

            obs_mat: List[List[float]] = []
            for s_name in states:
                if s_name in targets:
                    obs_mat.append([tpr, 1.0 - tpr])
                else:
                    obs_mat.append([fpr, 1.0 - fpr])

            # Analytical Mutual Information I(H; Y_a | b_t) in nats
            info_gain_nats = 0.0
            for obs_idx in (0, 1):
                p_obs = sum(belief[s_idx] * obs_mat[s_idx][obs_idx] for s_idx in range(n_s))
                if p_obs > 1e-12:
                    for s_idx in range(n_s):
                        likelihood = obs_mat[s_idx][obs_idx]
                        if belief[s_idx] > 1e-12 and likelihood > 1e-12:
                            info_gain_nats += belief[s_idx] * likelihood * math.log(likelihood / p_obs)

            if info_gain_nats <= min_ig_f:
                rejected_probes.append({
                    "probe_id": pid,
                    "reason": "zero_info_gain",
                    "cost": round(cost, 6),
                    "expected_info_gain_nats": round(info_gain_nats, 10),
                })
                continue
            if max_cost_f is not None and cost > max_cost_f:
                rejected_probes.append({
                    "probe_id": pid,
                    "reason": "over_budget_max_probe_cost",
                    "cost": round(cost, 6),
                    "expected_info_gain_nats": round(info_gain_nats, 10),
                })
                continue
            if cost > expected_patch_risk:
                rejected_probes.append({
                    "probe_id": pid,
                    "reason": "over_budget_exceeds_patch_risk",
                    "cost": round(cost, 6),
                    "expected_info_gain_nats": round(info_gain_nats, 10),
                })
                continue

            actions.append(pid)
            risk_matrix[pid] = [cost] * n_s
            transition_matrix[pid] = T_eye
            observation_matrix[pid] = obs_mat
            probe_meta[pid] = {"cost": cost, "discriminates": sorted(targets)}

        pomdp = ActiveInferencePOMDPPlanner.plan(
            states=states,
            prior_belief=belief,
            actions=actions,
            observations=observations,
            risk_matrix=risk_matrix,
            transition_matrix=transition_matrix,
            observation_matrix=observation_matrix,
            horizon=1 if len(actions) > 12 else 2,
            gamma=0.85,
            epistemic_weight=epistemic_weight,
        )
        if pomdp.get("status") != "SOLVED":
            return {
                "valid": False,
                "reason": pomdp.get("reason", "pomdp_failed"),
                "recommended_mode": "ABSTAIN",
                "is_authorization_grant": False,
            }

        rec_action = str(pomdp["recommended_action"])
        breakdown = {row["action"]: row for row in pomdp["action_breakdown"]}
        for row in pomdp["action_breakdown"]:
            act_id = str(row["action"])
            if act_id in probe_meta:
                ig = float(row["immediate_info_gain_nats"])
                c_val = max(1e-6, float(probe_meta[act_id]["cost"]))
                row["voi_per_cost"] = round(ig / c_val, 6)
            else:
                row["voi_per_cost"] = 0.0

        rec_row = breakdown[rec_action]
        patch_row = breakdown[patch_action]
        voi_net = float(patch_row["expected_free_energy"]) - float(rec_row["expected_free_energy"])

        ent_thresh = float(entropy_threshold_bits)
        if not math.isfinite(ent_thresh) or ent_thresh < 0.0:
            return {
                "valid": False,
                "reason": "non_finite_or_negative_entropy_threshold",
                "recommended_mode": "ABSTAIN",
                "is_authorization_grant": False,
            }

        uncertain = (top_prob < conf_thresh_f) or (entropy_bits > ent_thresh and top_prob < 0.90)
        need_probe = uncertain and (rec_action not in patch_action_set) and bool(probe_meta) and (voi_net > 0.0)
        mode = "PROBE_BEFORE_PATCH" if need_probe else "PATCH_DIRECTLY"
        directive = "PROBE_BEFORE_PATCH" if need_probe else "PATCH"

        best_voi_probe = None
        if probe_meta:
            best_voi_probe = max(
                probe_meta.keys(),
                key=lambda pid: (float(breakdown[pid]["voi_per_cost"]), -float(probe_meta[pid]["cost"])),
            )

        return {
            "valid": True,
            "directive": directive,
            "recommended_mode": mode,
            "recommended_action": rec_action if need_probe else patch_action,
            "highest_voi_per_cost_probe": best_voi_probe,
            "voi_per_cost": breakdown[rec_action]["voi_per_cost"],
            "top_hypothesis": states[best_s],
            "top_posterior": round(top_prob, 6),
            "posterior_entropy_bits": round(entropy_bits, 6),
            "expected_free_energy": rec_row["expected_free_energy"],
            "expected_info_gain_nats": rec_row["immediate_info_gain_nats"],
            "voi_net_gain": round(voi_net, 6),
            "rejected_probes": rejected_probes,
            "action_breakdown": pomdp["action_breakdown"],
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
