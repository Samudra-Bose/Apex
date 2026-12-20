"""V35 Algorithmic Game Theory, Discrete-Time LQR Optimal Control & Submodular Selection.

Pure stdlib strategic optimization engines (`is_authorization_grant = False`):
- HedgeRegretEquilibriumSolver: Multiplicative Weights Update (Hedge) two-player
  zero-sum / minimax self-play solver converging to an epsilon-Nash / Coarse
  Correlated Equilibrium (CCE) with O(sqrt(T ln K)) external regret guarantee.
- DiscreteTimeLQRSolver: Exact Discrete-Time Algebraic Riccati Equation (DARE) solver
  computing optimal feedback gain matrix K* and minimum quadratic cost-to-go x0^T P x0.
- SubmodularBudgetSelector: Minoux Lazy-Greedy submodular maximization (1 - 1/e bound)
  for optimal bounded agent/skill/evidence selection under cardinality or cost budget.
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from .v35_variational_ml import _solve_linear_system


def _matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> List[List[float]]:
    r_a, c_a = len(a), len(a[0])
    c_b = len(b[0])
    return [
        [sum(a[i][k] * b[k][j] for k in range(c_a)) for j in range(c_b)]
        for i in range(r_a)
    ]


def _transpose(a: Sequence[Sequence[float]]) -> List[List[float]]:
    return [[a[j][i] for j in range(len(a))] for i in range(len(a[0]))]


class HedgeRegretEquilibriumSolver:
    """Multiplicative Weights (Hedge) self-play equilibrium solver for zero-sum payoff matrices."""

    @staticmethod
    def solve_minimax(
        payoff_matrix: Sequence[Sequence[float]],
        *,
        rounds: int = 400,
    ) -> Dict[str, Any]:
        if not payoff_matrix or not payoff_matrix[0]:
            raise ValueError("empty_payoff_matrix")
        m = len(payoff_matrix)
        n = len(payoff_matrix[0])
        mat: List[List[float]] = []
        max_abs = 1e-9
        for row in payoff_matrix:
            if len(row) != n:
                raise ValueError("ragged_payoff_matrix")
            crow = [float(v) for v in row]
            if not all(math.isfinite(v) for v in crow):
                raise ValueError("non_finite_payoff")
            max_abs = max(max_abs, max(abs(v) for v in crow))
            mat.append(crow)

        t_steps = max(20, int(rounds))
        eta_row = math.sqrt(2.0 * math.log(max(m, 2)) / t_steps) / max_abs
        eta_col = math.sqrt(2.0 * math.log(max(n, 2)) / t_steps) / max_abs

        w_row = [1.0 / m] * m
        w_col = [1.0 / n] * n
        avg_row = [0.0] * m
        avg_col = [0.0] * n

        for _ in range(t_steps):
            for i in range(m):
                avg_row[i] += w_row[i]
            for j in range(n):
                avg_col[j] += w_col[j]

            # Row utility u_row[i] = sum_j M[i][j] w_col[j] (row maximizes)
            u_row = [sum(mat[i][j] * w_col[j] for j in range(n)) for i in range(m)]
            # Col loss l_col[j] = sum_i w_row[i] M[i][j] (col minimizes payoff)
            l_col = [sum(w_row[i] * mat[i][j] for i in range(m)) for j in range(n)]

            max_u = max(u_row)
            w_row_new = [w_row[i] * math.exp(eta_row * (u_row[i] - max_u)) for i in range(m)]
            s_r = sum(w_row_new) or 1.0
            w_row = [x / s_r for x in w_row_new]

            min_l = min(l_col)
            w_col_new = [w_col[j] * math.exp(-eta_col * (l_col[j] - min_l)) for j in range(n)]
            s_c = sum(w_col_new) or 1.0
            w_col = [x / s_c for x in w_col_new]

        row_strat = [x / t_steps for x in avg_row]
        col_strat = [x / t_steps for x in avg_col]
        game_value = sum(row_strat[i] * mat[i][j] * col_strat[j] for i in range(m) for j in range(n))

        # Compute duality gap = max_i (M col_strat)[i] - min_j (row_strat^T M)[j]
        best_row = max(sum(mat[i][j] * col_strat[j] for j in range(n)) for i in range(m))
        best_col = min(sum(row_strat[i] * mat[i][j] for i in range(m)) for j in range(n))
        duality_gap = max(0.0, best_row - best_col)

        return {
            "status": "SOLVED",
            "row_strategy": [round(x, 6) for x in row_strat],
            "col_strategy": [round(x, 6) for x in col_strat],
            "game_value": round(game_value, 6),
            "nash_duality_gap": round(duality_gap, 6),
            "rounds": t_steps,
            "is_authorization_grant": False,
        }


class DiscreteTimeLQRSolver:
    """Solves infinite-horizon Discrete-Time Algebraic Riccati Equation (DARE) for optimal control."""

    @staticmethod
    def solve(
        A: Sequence[Sequence[float]],
        B: Sequence[Sequence[float]],
        Q: Sequence[Sequence[float]],
        R: Sequence[Sequence[float]],
        *,
        x0: Optional[Sequence[float]] = None,
        max_iter: int = 120,
        tol: float = 1e-8,
    ) -> Dict[str, Any]:
        n = len(A)
        m = len(B[0]) if B and B[0] else 0
        if n == 0 or m == 0 or len(B) != n or len(Q) != n or len(R) != m:
            raise ValueError("invalid_lqr_dimensions")

        a_mat = [[float(v) for v in row] for row in A]
        b_mat = [[float(v) for v in row] for row in B]
        q_mat = [[float(v) for v in row] for row in Q]
        r_mat = [[float(v) for v in row] for row in R]
        a_t = _transpose(a_mat)
        b_t = _transpose(b_mat)

        P = [row[:] for row in q_mat]
        K = [[0.0] * n for _ in range(m)]
        converged = False

        for _ in range(max_iter):
            bp = _matmul(b_t, P)
            bpb = _matmul(bp, b_mat)
            g = [[r_mat[i][j] + bpb[i][j] for j in range(m)] for i in range(m)]
            bpa = _matmul(bp, a_mat)
            # K = G^-1 (B^T P A) computed column-by-column
            k_cols: List[List[float]] = []
            for j in range(n):
                rhs_j = [bpa[i][j] for i in range(m)]
                k_cols.append(_solve_linear_system(g, rhs_j))
            K = [[k_cols[j][i] for j in range(n)] for i in range(m)]

            apa = _matmul(_matmul(a_t, P), a_mat)
            apb_k = _matmul(_matmul(_matmul(a_t, P), b_mat), K)
            P_next = [
                [q_mat[i][j] + apa[i][j] - apb_k[i][j] for j in range(n)]
                for i in range(n)
            ]
            diff = max(abs(P_next[i][j] - P[i][j]) for i in range(n) for j in range(n))
            P = P_next
            if diff < tol:
                converged = True
                break

        # Closed-loop A_cl = A - B K and Frobenius norm proxy check
        bk = _matmul(b_mat, K)
        a_cl = [[a_mat[i][j] - bk[i][j] for j in range(n)] for i in range(n)]
        cost_to_go = None
        if x0 is not None:
            xv = [float(v) for v in x0]
            if len(xv) != n or not all(math.isfinite(v) for v in xv):
                raise ValueError("invalid_lqr_initial_state")
            cost_to_go = round(
                sum(xv[i] * P[i][j] * xv[j] for i in range(n) for j in range(n)),
                6,
            )

        return {
            "status": "CONVERGED" if converged else "MAX_ITER_REACHED",
            "gain_matrix_K": [[round(v, 6) for v in row] for row in K],
            "riccati_P": [[round(v, 6) for v in row] for row in P],
            "closed_loop_A": [[round(v, 6) for v in row] for row in a_cl],
            "cost_to_go": cost_to_go,
            "is_authorization_grant": False,
        }


class SubmodularBudgetSelector:
    """Lazy-greedy monotone submodular maximizer with 1 - 1/e optimality bound."""

    @staticmethod
    def select(
        candidates: Sequence[str],
        utility_fn: Callable[[Iterable[str]], float],
        *,
        budget_k: int,
        costs: Optional[Dict[str, float]] = None,
        max_cost: Optional[float] = None,
    ) -> Dict[str, Any]:
        items = list(dict.fromkeys(str(c) for c in candidates))
        k_cap = max(0, min(len(items), int(budget_k)))
        selected: List[str] = []
        cur_val = float(utility_fn(selected))
        cur_cost = 0.0

        # Priority table for lazy marginal gain evaluation
        marginal_ub: Dict[str, float] = {}
        for item in items:
            gain = float(utility_fn([item])) - cur_val
            c_i = float(costs.get(item, 1.0)) if costs else 1.0
            marginal_ub[item] = gain / max(c_i, 1e-9)

        remaining = set(items)
        while len(selected) < k_cap and remaining:
            # Lazy evaluation: test highest upper bound first
            ordered = sorted(remaining, key=lambda x: marginal_ub[x], reverse=True)
            best_item: Optional[str] = None
            best_gain = -1.0
            for cand in ordered:
                c_i = float(costs.get(cand, 1.0)) if costs else 1.0
                if max_cost is not None and (cur_cost + c_i) > float(max_cost) + 1e-9:
                    remaining.discard(cand)
                    continue
                exact_gain = float(utility_fn(selected + [cand])) - cur_val
                exact_density = exact_gain / max(c_i, 1e-9)
                marginal_ub[cand] = exact_density
                # Check if this cand remains >= next item's stale upper bound
                next_ub = max(
                    (marginal_ub[o] for o in ordered if o != cand and o in remaining),
                    default=-1e9,
                )
                if exact_density >= next_ub:
                    if exact_gain > 0.0:
                        best_item = cand
                        best_gain = exact_gain
                    break
            if best_item is None:
                # Fallback linear scan over remaining feasible items
                feasible = [
                    r for r in remaining
                    if max_cost is None or (cur_cost + float(costs.get(r, 1.0) if costs else 1.0)) <= float(max_cost) + 1e-9
                ]
                if not feasible:
                    break
                best_item = max(feasible, key=lambda r: float(utility_fn(selected + [r])) - cur_val)
                best_gain = float(utility_fn(selected + [best_item])) - cur_val
                if best_gain <= 0.0:
                    break
            selected.append(best_item)
            remaining.remove(best_item)
            cur_val += best_gain
            cur_cost += float(costs.get(best_item, 1.0)) if costs else 1.0

        return {
            "selected": selected,
            "total_utility": round(cur_val, 6),
            "total_cost": round(cur_cost, 6),
            "guarantee_ratio": round(1.0 - math.exp(-1.0), 6),
            "is_authorization_grant": False,
        }
