"""V33 Sequential HMM & Exact Graphical Factor-Graph Inference Engine.

Implements:
1. HiddenMarkovModelEngine: Log-space Viterbi MAP decoding, scaled Forward-Backward
   posterior marginals & exact log-likelihood, and Baum-Welch EM parameter learning.
2. FactorGraphInferenceEngine: Exact discrete Variable Elimination over arbitrary
   multi-variable factor graphs with evidence restriction and min-fill ordering.
"""
from __future__ import annotations

import itertools
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple


class HiddenMarkovModelEngine:
    """Discrete Hidden Markov Model supporting Viterbi, Forward-Backward & Baum-Welch EM."""

    @staticmethod
    def _validate(
        pi: Sequence[float], A: Sequence[Sequence[float]], B: Sequence[Sequence[float]], obs_seq: Optional[Sequence[int]] = None
    ) -> Optional[str]:
        s = len(pi)
        if s == 0 or len(A) != s or len(B) != s:
            return "invalid_hmm_dimensions"
        if any(len(r) != s for r in A) or not B[0] or any(len(r) != len(B[0]) for r in B):
            return "invalid_hmm_matrix_shapes"
        if any(float(v) < -1e-12 for v in pi):
            return "negative_probability_pi"
        if abs(sum(float(v) for v in pi) - 1.0) > 1e-4:
            return "unnormalized_pi"
        for i in range(s):
            if any(float(v) < -1e-12 for v in A[i]):
                return f"negative_probability_A_row:{i}"
            if abs(sum(float(v) for v in A[i]) - 1.0) > 1e-4:
                return f"unnormalized_A_row:{i}"
            if any(float(v) < -1e-12 for v in B[i]):
                return f"negative_probability_B_row:{i}"
            if abs(sum(float(v) for v in B[i]) - 1.0) > 1e-4:
                return f"unnormalized_B_row:{i}"
        if obs_seq is not None:
            n_obs = len(B[0])
            for o in obs_seq:
                if isinstance(o, bool) or not isinstance(o, int) or o < 0 or o >= n_obs:
                    return "observation_out_of_bounds"
        return None

    @classmethod
    def viterbi(
        cls,
        *,
        pi: Sequence[float],
        A: Sequence[Sequence[float]],
        B: Sequence[Sequence[float]],
        obs_seq: Sequence[int],
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        err = cls._validate(pi, A, B, obs_seq=obs_seq)
        if err or not obs_seq:
            return {"status": "INVALID", "reason": err or "empty_obs_seq", "is_authorization_grant": False}

        s = len(pi)
        T = len(obs_seq)
        eps = 1e-300

        def logp(x: float) -> float:
            return math.log(max(eps, float(x)))

        dp = [[float("-inf")] * s for _ in range(T)]
        bp = [[0] * s for _ in range(T)]
        o0 = int(obs_seq[0])
        for i in range(s):
            dp[0][i] = logp(pi[i]) + logp(B[i][o0])

        for t in range(1, T):
            ot = int(obs_seq[t])
            for j in range(s):
                em = logp(B[j][ot])
                best_val = float("-inf")
                best_prev = 0
                for i in range(s):
                    cand = dp[t - 1][i] + logp(A[i][j]) + em
                    if cand > best_val:
                        best_val = cand
                        best_prev = i
                dp[t][j] = best_val
                bp[t][j] = best_prev

        last_state = max(range(s), key=lambda i: dp[T - 1][i])
        path = [0] * T
        path[T - 1] = last_state
        for t in range(T - 2, -1, -1):
            path[t] = bp[t + 1][path[t + 1]]

        return {
            "status": "SOLVED",
            "map_path": path,
            "log_joint_prob": round(dp[T - 1][last_state], 9),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def forward_backward(
        cls,
        *,
        pi: Sequence[float],
        A: Sequence[Sequence[float]],
        B: Sequence[Sequence[float]],
        obs_seq: Sequence[int],
    ) -> Dict[str, Any]:
        err = cls._validate(pi, A, B, obs_seq=obs_seq)
        if err or not obs_seq:
            return {"status": "INVALID", "reason": err or "empty_obs_seq", "is_authorization_grant": False}

        s = len(pi)
        T = len(obs_seq)
        alpha = [[0.0] * s for _ in range(T)]
        c_scale = [0.0] * T

        o0 = int(obs_seq[0])
        for i in range(s):
            alpha[0][i] = float(pi[i]) * float(B[i][o0])
        c0 = sum(alpha[0])
        c_scale[0] = c0 if c0 > 1e-300 else 1e-300
        for i in range(s):
            alpha[0][i] /= c_scale[0]

        for t in range(1, T):
            ot = int(obs_seq[t])
            for j in range(s):
                alpha[t][j] = sum(alpha[t - 1][i] * float(A[i][j]) for i in range(s)) * float(B[j][ot])
            ct = sum(alpha[t])
            c_scale[t] = ct if ct > 1e-300 else 1e-300
            for j in range(s):
                alpha[t][j] /= c_scale[t]

        beta = [[0.0] * s for _ in range(T)]
        for i in range(s):
            beta[T - 1][i] = 1.0
        for t in range(T - 2, -1, -1):
            ot1 = int(obs_seq[t + 1])
            for i in range(s):
                beta[t][i] = sum(float(A[i][j]) * float(B[j][ot1]) * beta[t + 1][j] for j in range(s)) / c_scale[t + 1]

        gamma: List[List[float]] = []
        for t in range(T):
            row = [alpha[t][i] * beta[t][i] for i in range(s)]
            rs = sum(row) or 1.0
            gamma.append([round(v / rs, 9) for v in row])

        log_lik = sum(math.log(max(1e-300, c)) for c in c_scale)
        return {
            "status": "SOLVED",
            "posteriors": gamma,
            "log_likelihood": round(log_lik, 9),
            "alpha": alpha,
            "beta": beta,
            "c_scale": c_scale,
            "is_authorization_grant": False,
        }

    @classmethod
    def baum_welch(
        cls,
        *,
        pi_init: Sequence[float],
        A_init: Sequence[Sequence[float]],
        B_init: Sequence[Sequence[float]],
        obs_seq: Sequence[int],
        n_iter: int = 15,
    ) -> Dict[str, Any]:
        err = cls._validate(pi_init, A_init, B_init, obs_seq=obs_seq)
        if err or len(obs_seq) < 2:
            return {"status": "INVALID", "reason": err or "obs_seq_too_short", "is_authorization_grant": False}

        s = len(pi_init)
        m = len(B_init[0])
        T = len(obs_seq)
        pi = [float(v) for v in pi_init]
        A = [[float(v) for v in r] for r in A_init]
        B = [[float(v) for v in r] for r in B_init]
        ll_history: List[float] = []

        for _ in range(max(1, int(n_iter))):
            fb = cls.forward_backward(pi=pi, A=A, B=B, obs_seq=obs_seq)
            if fb.get("status") != "SOLVED":
                return fb
            ll_history.append(fb["log_likelihood"])
            alpha = fb["alpha"]
            beta = fb["beta"]
            c_scale = fb["c_scale"]

            # Unrounded exact gammas & xis
            gammas = []
            for t in range(T):
                row = [alpha[t][i] * beta[t][i] for i in range(s)]
                rs = sum(row) or 1e-12
                gammas.append([v / rs for v in row])

            new_pi = [max(1e-6, gammas[0][i]) for i in range(s)]
            pi_sum = sum(new_pi)
            pi = [v / pi_sum for v in new_pi]

            new_A = [[1e-6] * s for _ in range(s)]
            for t in range(T - 1):
                ot1 = int(obs_seq[t + 1])
                xi_t = [[alpha[t][i] * A[i][j] * B[j][ot1] * beta[t + 1][j] / c_scale[t + 1] for j in range(s)] for i in range(s)]
                xi_sum = sum(sum(r) for r in xi_t) or 1e-12
                for i in range(s):
                    for j in range(s):
                        new_A[i][j] += xi_t[i][j] / xi_sum
            for i in range(s):
                rs = sum(new_A[i])
                A[i] = [v / rs for v in new_A[i]]

            new_B = [[1e-6] * m for _ in range(s)]
            for t in range(T):
                ot = int(obs_seq[t])
                for i in range(s):
                    new_B[i][ot] += gammas[t][i]
            for i in range(s):
                rs = sum(new_B[i])
                B[i] = [v / rs for v in new_B[i]]

        final_fb = cls.forward_backward(pi=pi, A=A, B=B, obs_seq=obs_seq)
        ll_history.append(final_fb["log_likelihood"])
        return {
            "status": "SOLVED",
            "pi": [round(v, 6) for v in pi],
            "A": [[round(v, 6) for v in r] for r in A],
            "B": [[round(v, 6) for v in r] for r in B],
            "log_likelihood_history": ll_history,
            "is_authorization_grant": False,
        }


class FactorGraphInferenceEngine:
    """Exact Discrete Variable Elimination over arbitrary multi-variable factor graphs."""

    @staticmethod
    def infer_marginal(
        *,
        domains: Dict[str, Sequence[Any]],
        factors: Sequence[Tuple[Sequence[str], Dict[Tuple[Any, ...], float]]],
        query_var: str,
        evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        ev = dict(evidence or {})
        if query_var not in domains or query_var in ev:
            return {"status": "INVALID", "reason": "invalid_or_observed_query_var", "is_authorization_grant": False}
        for scope, _ in factors:
            for v in scope:
                if v not in domains:
                    return {"status": "INVALID", "reason": f"undeclared_factor_var:{v}", "is_authorization_grant": False}

        # 1. Restrict all factors to observed evidence
        active_factors: List[Tuple[List[str], Dict[Tuple[Any, ...], float]]] = []
        for scope, table in factors:
            sc = list(scope)
            free_pos = [idx for idx, v in enumerate(sc) if v not in ev]
            new_sc = [sc[idx] for idx in free_pos]
            new_tbl: Dict[Tuple[Any, ...], float] = {}
            for key, pot in table.items():
                if any(key[idx] != ev[sc[idx]] for idx, v in enumerate(sc) if v in ev):
                    continue
                new_key = tuple(key[idx] for idx in free_pos)
                new_tbl[new_key] = float(pot)
            active_factors.append((new_sc, new_tbl))

        def multiply_factors(
            f_list: List[Tuple[List[str], Dict[Tuple[Any, ...], float]]]
        ) -> Tuple[List[str], Dict[Tuple[Any, ...], float]]:
            union_vars: List[str] = []
            for sc, _ in f_list:
                for v in sc:
                    if v not in union_vars:
                        union_vars.append(v)
            if not union_vars:
                prod = 1.0
                for _, tbl in f_list:
                    prod *= tbl.get((), 1.0)
                return [], {(): prod}

            out_tbl: Dict[Tuple[Any, ...], float] = {}
            for combo in itertools.product(*[domains[v] for v in union_vars]):
                val_map = {v: combo[idx] for idx, v in enumerate(union_vars)}
                p = 1.0
                for sc, tbl in f_list:
                    sub_key = tuple(val_map[v] for v in sc)
                    p *= tbl.get(sub_key, 0.0)
                if p > 0.0:
                    out_tbl[combo] = p
            return union_vars, out_tbl

        def sum_out(
            factor: Tuple[List[str], Dict[Tuple[Any, ...], float]], var: str
        ) -> Tuple[List[str], Dict[Tuple[Any, ...], float]]:
            sc, tbl = factor
            if var not in sc:
                return factor
            v_pos = sc.index(var)
            new_sc = [v for i, v in enumerate(sc) if i != v_pos]
            new_tbl: Dict[Tuple[Any, ...], float] = {}
            for key, pot in tbl.items():
                red_key = tuple(val for i, val in enumerate(key) if i != v_pos)
                new_tbl[red_key] = new_tbl.get(red_key, 0.0) + pot
            return new_sc, new_tbl

        # 2. Eliminate hidden variables (min-factor-degree greedy order)
        hidden = {v for v in domains if v != query_var and v not in ev}
        while hidden:
            next_v = min(
                hidden,
                key=lambda v: sum(len(sc) for sc, _ in active_factors if v in sc),
            )
            hidden.remove(next_v)
            involving = [f for f in active_factors if next_v in f[0]]
            remaining = [f for f in active_factors if next_v not in f[0]]
            if involving:
                prod_f = multiply_factors(involving)
                remaining.append(sum_out(prod_f, next_v))
            active_factors = remaining

        # 3. Multiply remaining factors over query_var and normalize
        final_sc, final_tbl = multiply_factors(active_factors)
        raw_dist: Dict[Any, float] = {}
        for val in domains[query_var]:
            key = (val,) if final_sc == [query_var] else ()
            raw_dist[val] = final_tbl.get(key, 0.0)

        z_part = sum(raw_dist.values())
        if z_part <= 1e-300:
            return {"status": "ZERO_PROBABILITY_EVIDENCE", "partition_z": 0.0, "is_authorization_grant": False}

        post = {val: round(raw_dist[val] / z_part, 9) for val in domains[query_var]}
        map_val = max(domains[query_var], key=lambda val: post[val])
        return {
            "status": "SOLVED",
            "query_var": query_var,
            "posterior": post,
            "map_state": map_val,
            "partition_z": round(z_part, 12),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
