"""V30 Active Inference POMDP, Adversarial Game Theory & Real-Options Strategy Engine.

Implements:
1. ActiveInferencePOMDPPlanner: Discrete partially observable horizon-H planner minimizing
   Expected Free Energy G(pi) = Pragmatic Risk - w * Epistemic Info Gain + discounted future G,
   automatically choosing informative sensing under ambiguity and decisive action under certainty.
2. AdversarialGameEngine: Two-player zero-sum mixed Nash equilibrium solver (Regret Matching
   + exact exploitability gap) and deterministic Alpha-Beta Minimax game-tree search with
   principal variation extraction.
3. RealOptionsStrategist: Quantifies wait-and-learn real-option deferral value against
   irreversible commitment (strictly non-authorizing: is_authorization_grant=False).
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Sequence, Tuple


def _entropy(dist: Sequence[float]) -> float:
    return -sum(p * math.log(p) for p in dist if p > 1e-15)


class ActiveInferencePOMDPPlanner:
    """Finite-horizon discrete POMDP planner driven by Expected Free Energy minimization."""

    @staticmethod
    def _normalize(vec: Sequence[float]) -> List[float]:
        s = sum(max(0.0, float(v)) for v in vec)
        if s <= 1e-15:
            n = len(vec)
            return [1.0 / float(n)] * n if n > 0 else []
        return [max(0.0, float(v)) / s for v in vec]

    @classmethod
    def plan(
        cls,
        *,
        states: Sequence[str],
        prior_belief: Sequence[float],
        actions: Sequence[str],
        observations: Sequence[str],
        risk_matrix: Dict[str, Sequence[float]],
        transition_matrix: Dict[str, Sequence[Sequence[float]]],
        observation_matrix: Dict[str, Sequence[Sequence[float]]],
        horizon: int = 2,
        gamma: float = 0.98,
        epistemic_weight: float = 1.0,
    ) -> Dict[str, Any]:
        """Evaluate every first action a in `actions` over belief-tree horizon H >= 1.

        risk_matrix[a][s]: immediate pragmatic risk/cost in hidden state s under action a (lower is better).
        transition_matrix[a][s][s_next]: P(s_next | s, a).
        observation_matrix[a][s_next][o]: P(o | s_next, a).
        """
        t0 = time.perf_counter()
        n_s = len(states)
        n_o = len(observations)
        if n_s == 0 or not actions or n_o == 0 or len(prior_belief) != n_s:
            return {"status": "INVALID", "reason": "invalid_pomdp_dimensions", "is_authorization_grant": False}

        h_eff = max(1, min(4, int(horizon)))
        b0 = cls._normalize(prior_belief)
        node_evals = 0

        def eval_action(belief: List[float], action: str, depth_left: int) -> Tuple[float, float, float]:
            nonlocal node_evals
            node_evals += 1
            r_vec = risk_matrix[action]
            T = transition_matrix[action]
            O = observation_matrix[action]

            pragmatic_risk = sum(belief[s] * float(r_vec[s]) for s in range(n_s))

            # Predicted next-state belief before observation
            b_next = [0.0] * n_s
            for s in range(n_s):
                if belief[s] <= 1e-12:
                    continue
                for sn in range(n_s):
                    b_next[sn] += belief[s] * float(T[s][sn])
            b_next = cls._normalize(b_next)

            # Observation likelihood P(o | b, a) and posterior beliefs b'(s' | o)
            h_prior_next = _entropy(b_next)
            exp_h_post = 0.0
            future_risk = 0.0
            for o_idx in range(n_o):
                unnorm_post = [b_next[sn] * float(O[sn][o_idx]) for sn in range(n_s)]
                p_o = sum(unnorm_post)
                if p_o <= 1e-10:
                    continue
                post = [v / p_o for v in unnorm_post]
                exp_h_post += p_o * _entropy(post)
                if depth_left > 1:
                    best_sub_g = min(eval_action(post, a2, depth_left - 1)[0] for a2 in actions)
                    future_risk += p_o * best_sub_g

            info_gain = max(0.0, h_prior_next - exp_h_post)
            total_g = pragmatic_risk - epistemic_weight * info_gain + gamma * future_risk
            return total_g, pragmatic_risk, info_gain

        action_scores: List[Dict[str, Any]] = []
        for a in actions:
            g_val, p_risk, info_gain = eval_action(b0, a, h_eff)
            action_scores.append(
                {
                    "action": a,
                    "expected_free_energy": round(g_val, 9),
                    "immediate_pragmatic_risk": round(p_risk, 9),
                    "immediate_info_gain_nats": round(info_gain, 9),
                }
            )

        action_scores.sort(key=lambda row: row["expected_free_energy"])
        return {
            "status": "SOLVED",
            "recommended_action": action_scores[0]["action"],
            "min_expected_free_energy": action_scores[0]["expected_free_energy"],
            "prior_entropy_nats": round(_entropy(b0), 9),
            "horizon": h_eff,
            "nodes_evaluated": node_evals,
            "action_breakdown": action_scores,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class AdversarialGameEngine:
    """Two-player zero-sum mixed Nash solver and Alpha-Beta sequential tree search."""

    @staticmethod
    def solve_zero_sum_matrix_game(
        payoff_matrix: Sequence[Sequence[float]],
        *,
        iterations: int = 3000,
    ) -> Dict[str, Any]:
        """Solve zero-sum matrix game (Row MAX vs Col MIN) using Regret Matching+.

        Returns mixed strategies (p_row, q_col), minimax value estimate, and exact exploitability gap.
        """
        t0 = time.perf_counter()
        m = len(payoff_matrix)
        n = len(payoff_matrix[0]) if m > 0 else 0
        if m == 0 or n == 0 or any(len(row) != n for row in payoff_matrix):
            return {"status": "INVALID", "reason": "invalid_payoff_matrix", "is_authorization_grant": False}

        M = [[float(v) for v in row] for row in payoff_matrix]
        r_row = [0.0] * m
        r_col = [0.0] * n
        sum_p = [0.0] * m
        sum_q = [0.0] * n
        iters = max(200, int(iterations))

        def regret_to_strategy(regrets: List[float], k: int) -> List[float]:
            pos = [max(0.0, val) for val in regrets]
            tot = sum(pos)
            if tot > 1e-15:
                return [v / tot for v in pos]
            return [1.0 / float(k)] * k

        for t in range(1, iters + 1):
            p = regret_to_strategy(r_row, m)
            q = regret_to_strategy(r_col, n)

            # Accumulate with linear-averaging weight t (Regret Matching+ fast convergence)
            for i in range(m):
                sum_p[i] += float(t) * p[i]
            for j in range(n):
                sum_q[j] += float(t) * q[j]

            # Expected payoff u_row[i] = (M q)[i], u_game = p^T M q
            mq = [sum(M[i][j] * q[j] for j in range(n)) for i in range(m)]
            u_game = sum(p[i] * mq[i] for i in range(m))
            for i in range(m):
                r_row[i] = max(0.0, r_row[i] + (mq[i] - u_game))

            # Column player minimizes M => wants lower (p^T M)[j], so regret for col j is (u_game - (p^T M)[j])
            pm = [sum(p[i] * M[i][j] for i in range(m)) for j in range(n)]
            for j in range(n):
                r_col[j] = max(0.0, r_col[j] + (u_game - pm[j]))

        tot_p = sum(sum_p)
        tot_q = sum(sum_q)
        p_star = [v / tot_p for v in sum_p]
        q_star = [v / tot_q for v in sum_q]

        row_best_response = max(sum(M[i][j] * q_star[j] for j in range(n)) for i in range(m))
        col_best_response = min(sum(p_star[i] * M[i][j] for i in range(m)) for j in range(n))
        exploitability_gap = max(0.0, row_best_response - col_best_response)
        game_value = 0.5 * (row_best_response + col_best_response)

        return {
            "status": "SOLVED",
            "row_strategy": [round(v, 9) for v in p_star],
            "col_strategy": [round(v, 9) for v in q_star],
            "game_value": round(game_value, 9),
            "row_security_level": round(col_best_response, 9),
            "col_security_ceiling": round(row_best_response, 9),
            "exploitability_gap": round(exploitability_gap, 9),
            "iterations": iters,
            "solver": "regret_matching_plus",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @staticmethod
    def alpha_beta_search(
        root_state: Any,
        *,
        is_terminal: Callable[[Any], bool],
        evaluate: Callable[[Any], float],
        children: Callable[[Any, bool], Sequence[Tuple[str, Any]]],
        max_depth: int = 6,
        maximizing: bool = True,
    ) -> Dict[str, Any]:
        """Exact Minimax search with Alpha-Beta pruning returning value & principal variation."""
        t0 = time.perf_counter()
        nodes = 0
        pruned = 0

        def ab(state: Any, depth: int, alpha: float, beta: float, is_max: bool) -> Tuple[float, List[str]]:
            nonlocal nodes, pruned
            nodes += 1
            if depth <= 0 or is_terminal(state):
                return float(evaluate(state)), []
            moves = list(children(state, is_max))
            if not moves:
                return float(evaluate(state)), []

            best_pv: List[str] = []
            if is_max:
                val = float("-inf")
                for idx, (label, nxt) in enumerate(moves):
                    c_val, c_pv = ab(nxt, depth - 1, alpha, beta, False)
                    if c_val > val:
                        val = c_val
                        best_pv = [label] + c_pv
                    alpha = max(alpha, val)
                    if beta <= alpha:
                        pruned += max(0, len(moves) - idx - 1)
                        break
                return val, best_pv
            else:
                val = float("inf")
                for idx, (label, nxt) in enumerate(moves):
                    c_val, c_pv = ab(nxt, depth - 1, alpha, beta, True)
                    if c_val < val:
                        val = c_val
                        best_pv = [label] + c_pv
                    beta = min(beta, val)
                    if beta <= alpha:
                        pruned += max(0, len(moves) - idx - 1)
                        break
                return val, best_pv

        val, pv = ab(root_state, max(1, int(max_depth)), float("-inf"), float("inf"), maximizing)
        return {
            "status": "SOLVED",
            "minimax_value": round(val, 9),
            "principal_variation": pv,
            "recommended_move": pv[0] if pv else None,
            "nodes_evaluated": nodes,
            "pruned_branches": pruned,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class RealOptionsStrategist:
    """Evaluates irreversible commitment EV vs Wait-and-Learn deferral Real Option Value."""

    @staticmethod
    def evaluate_deferral_option(
        *,
        state_probs: Sequence[float],
        action_payoffs: Dict[str, Sequence[float]],
        probe_cost: float = 0.0,
        delay_penalty: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute Commit-Now EV (max_a E[U(a, s)]) vs Wait-and-Learn EV (E[max_a U(a, s)] - costs)."""
        n_s = len(state_probs)
        if n_s == 0 or not action_payoffs or any(len(v) != n_s for v in action_payoffs.values()):
            return {"status": "INVALID", "reason": "invalid_real_options_inputs", "is_authorization_grant": False}
        probs = ActiveInferencePOMDPPlanner._normalize(state_probs)

        commit_scores: List[Tuple[str, float]] = []
        for action, payoffs in action_payoffs.items():
            ev = sum(probs[s] * float(payoffs[s]) for s in range(n_s))
            commit_scores.append((action, ev))
        commit_scores.sort(key=lambda pair: pair[1], reverse=True)
        best_now_action, commit_now_ev = commit_scores[0]

        # Expected value with perfect state discovery before irreversible commit (Jensen gap >= 0)
        perfect_info_ev = 0.0
        optimal_per_state: List[str] = []
        for s in range(n_s):
            best_s_act = max(action_payoffs.keys(), key=lambda a: float(action_payoffs[a][s]))
            optimal_per_state.append(best_s_act)
            perfect_info_ev += probs[s] * float(action_payoffs[best_s_act][s])

        wait_and_learn_ev = perfect_info_ev - float(probe_cost) - float(delay_penalty)
        option_value = wait_and_learn_ev - commit_now_ev
        decision = "DEFER_AND_PROBE" if option_value > 1e-9 else "COMMIT_BEST_ACTION"

        return {
            "status": "SOLVED",
            "recommendation": decision,
            "best_commit_now_action": best_now_action,
            "commit_now_ev": round(commit_now_ev, 9),
            "wait_and_learn_ev": round(wait_and_learn_ev, 9),
            "option_value_of_waiting": round(option_value, 9),
            "value_of_perfect_information": round(max(0.0, perfect_info_ev - commit_now_ev), 9),
            "state_conditional_optimal_actions": optimal_per_state,
            "is_authorization_grant": False,
        }
