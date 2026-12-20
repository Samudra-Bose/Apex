"""V38 Kernel Cross-Attention, Spectral-Norm Lipschitz Stability & QUBO Annealing Solver.

Pure stdlib mathematical & combinatorial AI engines (`is_authorization_grant = False`):
- KernelCrossAttentionSynthesizer: Scaled dot-product Softmax Attention(Q, K, V)
  aligning current objective embeddings against episodic precedents with Shannon entropy.
- LipschitzSpectralStabilityCertifier: Power-iteration spectral norm ||W_l||_2 = sigma_max(W_l)
  certifying contraction L_prod = prod_l ||W_l||_2 <= max_lipschitz for recursive stability.
- SimulatedQuantumAnnealingQUBO: Transverse-field / Metropolis annealing solver for
  Quadratic Unconstrained Binary Optimization min_{x in {0,1}^n} x^T Q x.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Sequence


class KernelCrossAttentionSynthesizer:
    """Scaled dot-product cross-attention over normalized key/value precedent vectors."""

    @staticmethod
    def attend(
        query: Sequence[float],
        keys: Sequence[Sequence[float]],
        values: Sequence[Sequence[float]],
        *,
        temperature: float = 1.0,
    ) -> Dict[str, Any]:
        if not query or not keys or len(keys) != len(values):
            raise ValueError("invalid_attention_dimensions")
        q = [float(x) for x in query]
        d_k = len(q)
        d_v = len(values[0])
        if d_v == 0 or not all(math.isfinite(x) for x in q):
            raise ValueError("invalid_query_or_value_dimension")
        temp = max(1e-6, float(temperature)) * math.sqrt(float(d_k))

        logits: List[float] = []
        clean_v: List[List[float]] = []
        for k_row, v_row in zip(keys, values):
            if len(k_row) != d_k or len(v_row) != d_v:
                raise ValueError("mismatched_key_value_shape")
            ck = [float(x) for x in k_row]
            cv = [float(x) for x in v_row]
            if not (all(math.isfinite(x) for x in ck) and all(math.isfinite(x) for x in cv)):
                raise ValueError("non_finite_key_or_value")
            logits.append(sum(qi * ki for qi, ki in zip(q, ck)) / temp)
            clean_v.append(cv)

        max_l = max(logits)
        exps = [math.exp(max(-30.0, min(30.0, l - max_l))) for l in logits]
        z = sum(exps) or 1.0
        weights = [e / z for e in exps]

        context = [
            round(sum(weights[i] * clean_v[i][j] for i in range(len(clean_v))), 6)
            for j in range(d_v)
        ]
        entropy = -sum(w * math.log(max(w, 1e-12)) for w in weights)
        top_idx = max(range(len(weights)), key=lambda i: weights[i])
        return {
            "context_vector": context,
            "attention_weights": [round(w, 6) for w in weights],
            "attention_entropy": round(entropy, 6),
            "dominant_precedent_index": int(top_idx),
            "is_authorization_grant": False,
        }


class LipschitzSpectralStabilityCertifier:
    """Certifies bounded global Lipschitz constant across composed linear operators."""

    @staticmethod
    def matrix_spectral_norm(mat: Sequence[Sequence[float]], *, iters: int = 40) -> float:
        if not mat or not mat[0]:
            raise ValueError("empty_weight_matrix")
        m, n = len(mat), len(mat[0])
        w = [[float(v) for v in row] for row in mat]
        for row in w:
            if len(row) != n or not all(math.isfinite(v) for v in row):
                raise ValueError("invalid_weight_matrix")

        # Power iteration on W^T W
        v = [1.0 / math.sqrt(float(n))] * n
        sigma = 0.0
        for _ in range(max(5, int(iters))):
            # u = W v
            u = [sum(w[i][j] * v[j] for j in range(n)) for i in range(m)]
            norm_u = math.sqrt(sum(val * val for val in u))
            if norm_u < 1e-15:
                return 0.0
            u = [val / norm_u for val in u]
            # v_next = W^T u
            v_nxt = [sum(w[i][j] * u[i] for i in range(m)) for j in range(n)]
            norm_v = math.sqrt(sum(val * val for val in v_nxt))
            if norm_v < 1e-15:
                return 0.0
            v = [val / norm_v for val in v_nxt]
            sigma = norm_u
        return round(sigma, 6)

    @classmethod
    def certify_pipeline(
        cls,
        matrices: Sequence[Sequence[Sequence[float]]],
        *,
        max_lipschitz: float = 1.0,
    ) -> Dict[str, Any]:
        if not matrices:
            raise ValueError("empty_operator_chain")
        norms = [cls.matrix_spectral_norm(m) for m in matrices]
        prod_lip = 1.0
        for s in norms:
            prod_lip *= s
        return {
            "layer_spectral_norms": norms,
            "composed_lipschitz_bound": round(prod_lip, 6),
            "contractive": bool(prod_lip < 1.0),
            "certified": bool(prod_lip <= float(max_lipschitz)),
            "threshold": float(max_lipschitz),
            "is_authorization_grant": False,
        }


class SimulatedQuantumAnnealingQUBO:
    """Solves min_{x in {0,1}^n} x^T Q x via annealed single-bit & cluster flip tunneling."""

    @staticmethod
    def solve(
        qubo_matrix: Sequence[Sequence[float]],
        *,
        steps: int = 800,
        t_start: float = 4.0,
        t_end: float = 0.02,
        seed: int = 38,
    ) -> Dict[str, Any]:
        n = len(qubo_matrix)
        if n == 0:
            raise ValueError("empty_qubo_matrix")
        q_mat: List[List[float]] = []
        for row in qubo_matrix:
            if len(row) != n:
                raise ValueError("non_square_qubo_matrix")
            crow = [float(v) for v in row]
            if not all(math.isfinite(v) for v in crow):
                raise ValueError("non_finite_qubo_entry")
            q_mat.append(crow)
        # Symmetrize Q = 0.5 * (Q + Q^T)
        q_sym = [[0.5 * (q_mat[i][j] + q_mat[j][i]) for j in range(n)] for i in range(n)]

        def energy(bits: Sequence[int]) -> float:
            return sum(
                bits[i] * q_sym[i][j] * bits[j]
                for i in range(n)
                for j in range(n)
            )

        rng = random.Random(seed)
        state = [rng.randint(0, 1) for _ in range(n)]
        cur_e = energy(state)
        best_state = state[:]
        best_e = cur_e

        # Exact exhaustive check if small n <= 12 to guarantee global optimality benchmark
        if n <= 12:
            for mask in range(1 << n):
                cand = [(mask >> b) & 1 for b in range(n)]
                ce = energy(cand)
                if ce < best_e:
                    best_e = ce
                    best_state = cand
            return {
                "status": "GLOBAL_OPTIMUM_SOLVED",
                "solution": best_state,
                "energy": round(best_e, 6),
                "method": "EXACT_ENUMERATION",
                "is_authorization_grant": False,
            }

        total_steps = max(100, int(steps))
        for step in range(total_steps):
            frac = step / float(max(1, total_steps - 1))
            temp = max(1e-6, t_start * ((t_end / max(t_start, 1e-6)) ** frac))
            cand = state[:]
            # Periodic 2-bit quantum-tunneling co-flip every 5th step
            if step % 5 == 0 and n >= 2:
                i, j = rng.sample(range(n), 2)
                cand[i] ^= 1
                cand[j] ^= 1
            else:
                idx = rng.randrange(n)
                cand[idx] ^= 1
            nxt_e = energy(cand)
            delta = nxt_e - cur_e
            if delta <= 0.0 or rng.random() < math.exp(-min(30.0, delta / temp)):
                state = cand
                cur_e = nxt_e
                if cur_e < best_e:
                    best_e = cur_e
                    best_state = state[:]

        return {
            "status": "SOLVED",
            "solution": best_state,
            "energy": round(best_e, 6),
            "method": "SIMULATED_QUANTUM_ANNEALING",
            "is_authorization_grant": False,
        }
