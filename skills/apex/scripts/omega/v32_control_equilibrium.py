"""V32 Stochastic Bellman MDP, N-Player General-Sum Equilibrium & Pareto Optimizer.

Implements:
1. DiscountedMDPValueIterator: Exact infinite-horizon discounted Bellman Value Iteration
   with Banach contraction residual certification (eps * (1 - gamma) / (2 * gamma)).
2. GeneralizedNashEquilibriumSolver: Multi-agent N-player general-sum Regret Matching
   computing empirical Coarse Correlated Equilibrium (CCE) with verified max regret,
   social welfare, and Price of Anarchy diagnostics.
3. ParetoMultiObjectiveOptimizer: Exact non-dominated Pareto frontier extractor with
   normalized Utopia-point knee selection.
"""
from __future__ import annotations

import itertools
import math
import time
from typing import Any, Dict, List, Sequence, Tuple


class DiscountedMDPValueIterator:
    """Exact infinite-horizon discounted Markov Decision Process Value Iteration solver."""

    @staticmethod
    def solve(
        *,
        states: Sequence[str],
        actions: Sequence[str],
        transitions: Dict[str, Dict[str, Dict[str, float]]],
        rewards: Dict[str, Dict[str, float]],
        gamma: float = 0.95,
        tol: float = 1e-6,
        max_iter: int = 2000,
    ) -> Dict[str, Any]:
        """Compute eps-optimal V* and greedy deterministic policy pi*.

        transitions[s][a][s_next] = P(s_next | s, a); rewards[s][a] = R(s, a).
        """
        t0 = time.perf_counter()
        if not states or not actions or not (0.0 < gamma < 1.0):
            return {"status": "INVALID", "reason": "invalid_mdp_spec_or_gamma", "is_authorization_grant": False}

        s_list = list(states)
        s_set = set(s_list)
        a_list = list(actions)
        for s in s_list:
            for a in transitions.get(s, {}):
                dist = transitions[s][a]
                if any(sn not in s_set for sn in dist):
                    bad = sorted(sn for sn in dist if sn not in s_set)
                    return {"status": "INVALID", "reason": f"unknown_transition_target:{s}:{a}:{bad[0]}", "is_authorization_grant": False}
                if any(float(p) < -1e-9 for p in dist.values()):
                    return {"status": "INVALID", "reason": f"negative_prob:{s}:{a}", "is_authorization_grant": False}
                ps = sum(float(p) for p in dist.values())
                if abs(ps - 1.0) > 1e-4:
                    return {"status": "INVALID", "reason": f"unnormalized_transition:{s}:{a}", "is_authorization_grant": False}

        V: Dict[str, float] = {s: 0.0 for s in s_list}
        bellman_stop = float(tol) * (1.0 - float(gamma)) / (2.0 * float(gamma))
        iters = 0
        max_delta = float("inf")

        for iters in range(1, max(1, int(max_iter)) + 1):
            V_next: Dict[str, float] = {}
            max_delta = 0.0
            for s in s_list:
                avail = list(transitions.get(s, {}).keys()) or a_list
                best_q = float("-inf")
                for a in avail:
                    r_sa = float(rewards.get(s, {}).get(a, 0.0))
                    dist = transitions.get(s, {}).get(a, {s: 1.0})
                    exp_next = sum(float(p) * V.get(sn, 0.0) for sn, p in dist.items())
                    q_val = r_sa + float(gamma) * exp_next
                    if q_val > best_q:
                        best_q = q_val
                V_next[s] = best_q
                max_delta = max(max_delta, abs(best_q - V[s]))
            V = V_next
            if max_delta <= bellman_stop:
                break

        policy: Dict[str, str] = {}
        q_table: Dict[str, Dict[str, float]] = {}
        for s in s_list:
            avail = list(transitions.get(s, {}).keys()) or a_list
            q_s: Dict[str, float] = {}
            for a in avail:
                r_sa = float(rewards.get(s, {}).get(a, 0.0))
                dist = transitions.get(s, {}).get(a, {s: 1.0})
                q_s[a] = round(r_sa + float(gamma) * sum(float(p) * V.get(sn, 0.0) for sn, p in dist.items()), 9)
            q_table[s] = q_s
            policy[s] = max(avail, key=lambda a: q_s[a])

        subopt_bound = 2.0 * float(gamma) * max_delta / max(1e-9, 1.0 - float(gamma))
        return {
            "status": "SOLVED" if max_delta <= bellman_stop else "APPROXIMATE",
            "policy": policy,
            "values": {s: round(V[s], 9) for s in s_list},
            "q_table": q_table,
            "bellman_residual": round(max_delta, 12),
            "suboptimality_bound": round(subopt_bound, 9),
            "iterations": iters,
            "gamma": float(gamma),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class GeneralizedNashEquilibriumSolver:
    """N-player general-sum Coarse Correlated Equilibrium solver via Regret Matching."""

    @staticmethod
    def solve_cce(
        *,
        num_actions: Sequence[int],
        payoff_table: Dict[Tuple[int, ...], Sequence[float]],
        iterations: int = 1200,
    ) -> Dict[str, Any]:
        """Compute empirical Coarse Correlated Equilibrium across N general-sum agents.

        payoff_table[(a_0, ..., a_{N-1})] -> (u_0, ..., u_{N-1}).
        """
        t0 = time.perf_counter()
        n_players = len(num_actions)
        if n_players < 2 or any(k < 1 for k in num_actions):
            return {"status": "INVALID", "reason": "invalid_num_actions", "is_authorization_grant": False}

        all_profiles = list(itertools.product(*[range(k) for k in num_actions]))
        for prof in all_profiles:
            if prof not in payoff_table or len(payoff_table[prof]) != n_players:
                return {"status": "INVALID", "reason": f"missing_or_bad_payoff:{prof}", "is_authorization_grant": False}

        regrets: List[List[float]] = [[0.0] * int(k) for k in num_actions]
        sum_marginals: List[List[float]] = [[0.0] * int(k) for k in num_actions]
        joint_empirical: Dict[Tuple[int, ...], float] = {prof: 0.0 for prof in all_profiles}
        iters = max(200, int(iterations))
        weight_sum = 0.0

        def regret_dist(r_vec: List[float]) -> List[float]:
            pos = [max(0.0, v) for v in r_vec]
            tot = sum(pos)
            if tot > 1e-15:
                return [v / tot for v in pos]
            return [1.0 / float(len(r_vec))] * len(r_vec)

        for t in range(1, iters + 1):
            strats = [regret_dist(regrets[p]) for p in range(n_players)]
            w = float(t)  # Linear time-averaging accelerates convergence cleanly
            weight_sum += w
            for p in range(n_players):
                for a in range(num_actions[p]):
                    sum_marginals[p][a] += w * strats[p][a]

            # Exact expected utilities over product profile distribution at step t
            u_cur = [0.0] * n_players
            u_alt = [[0.0] * int(num_actions[p]) for p in range(n_players)]

            for prof in all_profiles:
                prob_prof = 1.0
                for p in range(n_players):
                    prob_prof *= strats[p][prof[p]]
                joint_empirical[prof] += w * prob_prof
                if prob_prof <= 1e-15:
                    continue
                pay = payoff_table[prof]
                for p in range(n_players):
                    u_cur[p] += prob_prof * float(pay[p])

            # Marginal opponent probabilities for each player's pure deviations
            for p in range(n_players):
                other_players = [q for q in range(n_players) if q != p]
                for prof_others in itertools.product(*[range(num_actions[q]) for q in other_players]):
                    prob_others = 1.0
                    base = [0] * n_players
                    for idx, q in enumerate(other_players):
                        prob_others *= strats[q][prof_others[idx]]
                        base[q] = prof_others[idx]
                    if prob_others <= 1e-15:
                        continue
                    for a_p in range(num_actions[p]):
                        base[p] = a_p
                        u_alt[p][a_p] += prob_others * float(payoff_table[tuple(base)][p])

            for p in range(n_players):
                for a_p in range(num_actions[p]):
                    regrets[p][a_p] = max(0.0, regrets[p][a_p] + (u_alt[p][a_p] - u_cur[p]))

        mu = {prof: val / weight_sum for prof, val in joint_empirical.items()}
        marginals = [[round(v / weight_sum, 9) for v in row] for row in sum_marginals]

        # Exact external deviation regret of each player under correlated joint distribution mu
        exp_payoffs = [sum(mu[prof] * float(payoff_table[prof][p]) for prof in all_profiles) for p in range(n_players)]
        max_ext_regrets: List[float] = []
        for p in range(n_players):
            best_dev = float("-inf")
            for a_dev in range(num_actions[p]):
                dev_u = 0.0
                for prof in all_profiles:
                    alt_prof = list(prof)
                    alt_prof[p] = a_dev
                    dev_u += mu[prof] * float(payoff_table[tuple(alt_prof)][p])
                best_dev = max(best_dev, dev_u)
            max_ext_regrets.append(max(0.0, best_dev - exp_payoffs[p]))

        social_welfare = sum(exp_payoffs)
        opt_welfare = max(sum(float(v) for v in payoff_table[prof]) for prof in all_profiles)
        poa = opt_welfare / social_welfare if social_welfare > 1e-9 else float("inf")
        max_regret = max(max_ext_regrets)

        return {
            "status": "SOLVED",
            "equilibrium_type": "coarse_correlated_equilibrium",
            "marginal_strategies": marginals,
            "expected_payoffs": [round(v, 9) for v in exp_payoffs],
            "max_external_regret": round(max_regret, 9),
            "per_player_regrets": [round(v, 9) for v in max_ext_regrets],
            "social_welfare": round(social_welfare, 9),
            "optimal_centralized_welfare": round(opt_welfare, 9),
            "price_of_anarchy": round(poa, 6) if math.isfinite(poa) else None,
            "iterations": iters,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class ParetoMultiObjectiveOptimizer:
    """Exact Pareto non-dominated frontier & normalized Utopia-knee compromise selector."""

    @staticmethod
    def extract_frontier(
        *,
        candidates: Sequence[Dict[str, Any]],
        maximize: Sequence[bool],
    ) -> Dict[str, Any]:
        """Candidates require `id` and `objectives: Sequence[float]`."""
        t0 = time.perf_counter()
        if not candidates or not maximize:
            return {"status": "INVALID", "reason": "empty_candidates_or_directions", "is_authorization_grant": False}
        k = len(maximize)
        if any(len(c.get("objectives", ())) != k for c in candidates):
            return {"status": "INVALID", "reason": "objective_dimension_mismatch", "is_authorization_grant": False}

        # Convert everything into unified maximization orientation
        normed_vecs: List[List[float]] = [
            [float(c["objectives"][j]) if maximize[j] else -float(c["objectives"][j]) for j in range(k)]
            for c in candidates
        ]

        frontier_indices: List[int] = []
        dominated_ids: List[str] = []
        for i, vi in enumerate(normed_vecs):
            is_dominated = False
            for j, vj in enumerate(normed_vecs):
                if i == j:
                    continue
                if all(vj[d] >= vi[d] - 1e-12 for d in range(k)) and any(vj[d] > vi[d] + 1e-12 for d in range(k)):
                    is_dominated = True
                    break
            if is_dominated:
                dominated_ids.append(str(candidates[i]["id"]))
            else:
                frontier_indices.append(i)

        frontier = [candidates[i] for i in frontier_indices]
        # Normalized Utopia compromise knee point in [0, 1]^k
        f_vecs = [normed_vecs[i] for i in frontier_indices]
        mins = [min(v[d] for v in f_vecs) for d in range(k)]
        maxs = [max(v[d] for v in f_vecs) for d in range(k)]

        best_knee = frontier[0]
        best_dist = float("inf")
        for cand, fv in zip(frontier, f_vecs):
            dist2 = 0.0
            for d in range(k):
                span = maxs[d] - mins[d]
                scaled = (fv[d] - mins[d]) / span if span > 1e-12 else 1.0
                dist2 += (1.0 - scaled) ** 2
            dist = math.sqrt(dist2)
            if dist < best_dist:
                best_dist = dist
                best_knee = cand

        return {
            "status": "SOLVED",
            "pareto_frontier_ids": [str(c["id"]) for c in frontier],
            "dominated_ids": dominated_ids,
            "frontier_size": len(frontier),
            "knee_compromise_id": str(best_knee["id"]),
            "knee_utopia_distance": round(best_dist, 9),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
