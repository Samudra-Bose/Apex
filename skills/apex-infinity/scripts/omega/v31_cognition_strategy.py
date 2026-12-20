"""V31 Machine Cognition & Grand Strategist Engine.

Implements:
1. CognitiveTreeSearcher: AlphaZero-style PUCT Monte Carlo Tree Search over arbitrary
   sequential cognitive/reasoning state graphs with principal line extraction.
2. StackelbergStrategist: Exact Conitzer-Sandholm bilevel leader-follower mixed commitment
   solver composing V30 SimplexLPSolver per follower best-response region.
3. VCGAllocator: Exact Vickrey-Clarke-Groves dominant-strategy truthful slot/compute
   allocation mechanism with Clarke pivot payments.
"""
from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .v30_math_opt import SimplexLPSolver


class _MCTSNode:
    __slots__ = ("state", "parent", "action", "prior", "visits", "value_sum", "children", "expanded")

    def __init__(
        self,
        state: Any,
        *,
        parent: Optional["_MCTSNode"] = None,
        action: Optional[str] = None,
        prior: float = 1.0,
    ) -> None:
        self.state = state
        self.parent = parent
        self.action = action
        self.prior = float(prior)
        self.visits = 0
        self.value_sum = 0.0
        self.children: List[_MCTSNode] = []
        self.expanded = False

    @property
    def q_value(self) -> float:
        return self.value_sum / float(self.visits) if self.visits > 0 else 0.0


class CognitiveTreeSearcher:
    """PUCT Monte Carlo Tree Searcher for deep lookahead reasoning and branch discovery."""

    @staticmethod
    def search(
        root_state: Any,
        *,
        is_terminal: Callable[[Any], bool],
        expand: Callable[[Any], Sequence[Tuple[str, Any, float]]],
        evaluate: Callable[[Any], float],
        simulations: int = 80,
        c_puct: float = 1.414,
        max_depth: int = 8,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n_sims = max(5, int(simulations))
        root = _MCTSNode(root_state)

        def expand_node(node: _MCTSNode) -> None:
            raw_children = list(expand(node.state))
            if not raw_children:
                node.expanded = True
                return
            total_p = sum(max(1e-6, float(p)) for _, _, p in raw_children)
            for act, nxt_state, raw_p in raw_children:
                p_norm = max(1e-6, float(raw_p)) / total_p
                node.children.append(_MCTSNode(nxt_state, parent=node, action=act, prior=p_norm))
            node.expanded = True

        if is_terminal(root.state):
            val = float(evaluate(root.state))
            return {
                "status": "SOLVED",
                "recommended_action": None,
                "expected_value": round(val, 9),
                "principal_line": [],
                "simulations": 0,
                "root_actions": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        expand_node(root)
        if not root.children:
            val = float(evaluate(root.state))
            return {
                "status": "SOLVED",
                "recommended_action": None,
                "expected_value": round(val, 9),
                "principal_line": [],
                "simulations": 0,
                "root_actions": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        for _ in range(n_sims):
            node = root
            depth = 0
            # 1. Selection via PUCT
            while node.expanded and node.children and not is_terminal(node.state) and depth < max_depth:
                sqrt_parent = math.sqrt(max(1, node.visits))
                # First-play urgency slightly below current parent mean encourages prior exploration safely
                best_child = max(
                    node.children,
                    key=lambda ch: (ch.q_value if ch.visits > 0 else node.q_value)
                    + c_puct * ch.prior * sqrt_parent / (1.0 + float(ch.visits)),
                )
                node = best_child
                depth += 1

            # 2. Expansion
            if not node.expanded and not is_terminal(node.state) and depth < max_depth:
                expand_node(node)
                if node.children:
                    # Pick highest-prior unexpanded child for immediate rollout evaluation
                    node = max(node.children, key=lambda ch: ch.prior)

            # 3. Evaluation
            leaf_val = float(evaluate(node.state))

            # 4. Backpropagation
            cur: Optional[_MCTSNode] = node
            while cur is not None:
                cur.visits += 1
                cur.value_sum += leaf_val
                cur = cur.parent

        root_stats = [
            {
                "action": ch.action,
                "visits": ch.visits,
                "q_value": round(ch.q_value, 9),
                "prior": round(ch.prior, 6),
            }
            for ch in root.children
        ]
        root_stats.sort(key=lambda r: (r["visits"], r["q_value"]), reverse=True)

        # Principal line along most-visited descendants
        pv: List[str] = []
        cursor = root
        seen_guard = 0
        while cursor.children and seen_guard < max_depth:
            best_c = max(cursor.children, key=lambda ch: (ch.visits, ch.q_value))
            if best_c.visits == 0 or best_c.action is None:
                break
            pv.append(best_c.action)
            cursor = best_c
            seen_guard += 1

        return {
            "status": "SOLVED",
            "recommended_action": root_stats[0]["action"],
            "expected_value": root_stats[0]["q_value"],
            "principal_line": pv,
            "simulations": n_sims,
            "root_actions": root_stats,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class StackelbergStrategist:
    """Exact bilevel Leader-Follower mixed commitment solver using V30 SimplexLPSolver."""

    @staticmethod
    def solve(
        *,
        leader_payoffs: Sequence[Sequence[float]],
        follower_payoffs: Sequence[Sequence[float]],
    ) -> Dict[str, Any]:
        """Compute Strong Stackelberg Equilibrium (SSE) where Leader commits first to x in Delta_m.

        leader_payoffs[i][j], follower_payoffs[i][j] for leader action i, follower action j.
        """
        t0 = time.perf_counter()
        m = len(leader_payoffs)
        n = len(leader_payoffs[0]) if m > 0 else 0
        if m == 0 or n == 0 or len(follower_payoffs) != m or any(len(r) != n for r in leader_payoffs) or any(len(r) != n for r in follower_payoffs):
            return {"status": "INVALID", "reason": "invalid_bimatrix_dimensions", "is_authorization_grant": False}

        L = [[float(v) for v in row] for row in leader_payoffs]
        F = [[float(v) for v in row] for row in follower_payoffs]

        best_leader_val = float("-inf")
        best_x: Optional[List[float]] = None
        best_follower_br: Optional[int] = None
        feasible_regions = 0

        # Conitzer-Sandholm: solve one LP per follower pure best response j_star
        for j_star in range(n):
            c_obj = [L[i][j_star] for i in range(m)]
            # sum(x) <= 1.0 AND -sum(x) <= -1.0 (exact probability simplex)
            A_ub: List[List[float]] = [[1.0] * m, [-1.0] * m]
            b_ub: List[float] = [1.0, -1.0]

            # Best response constraints: for all j != j_star, (F[:, j] - F[:, j_star]) . x <= 0
            for j in range(n):
                if j == j_star:
                    continue
                row = [F[i][j] - F[i][j_star] for i in range(m)]
                A_ub.append(row)
                b_ub.append(0.0)

            lp_res = SimplexLPSolver.solve(c=c_obj, A_ub=A_ub, b_ub=b_ub, maximize=True)
            if lp_res.get("status") != "SOLVED":
                continue
            feasible_regions += 1
            x_cand = [float(v) for v in lp_res["solution"]]
            l_val = sum(L[i][j_star] * x_cand[i] for i in range(m))
            if l_val > best_leader_val + 1e-9:
                best_leader_val = l_val
                best_x = x_cand
                best_follower_br = j_star

        if best_x is None or best_follower_br is None:
            return {"status": "INFEASIBLE", "reason": "no_stackelberg_feasible_region", "is_authorization_grant": False}

        # Compare against best pure leader commitment baseline
        best_pure_val = float("-inf")
        for i in range(m):
            f_br_pure = max(range(n), key=lambda j: (F[i][j], L[i][j]))
            best_pure_val = max(best_pure_val, L[i][f_br_pure])

        follower_expected = sum(F[i][best_follower_br] * best_x[i] for i in range(m))
        return {
            "status": "SOLVED",
            "leader_mixed_strategy": [round(v, 9) for v in best_x],
            "follower_best_response": best_follower_br,
            "leader_expected_utility": round(best_leader_val, 9),
            "follower_expected_utility": round(follower_expected, 9),
            "pure_leader_baseline_utility": round(best_pure_val, 9),
            "commitment_gain_over_pure": round(best_leader_val - best_pure_val, 9),
            "feasible_regions_evaluated": feasible_regions,
            "solver": "conitzer_sandholm_simplex_lp",
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class VCGAllocator:
    """Exact Vickrey-Clarke-Groves dominant-strategy truthful slot/task auction."""

    @staticmethod
    def _solve_max_welfare(bids: Dict[str, List[float]], slots: List[str], excluded_agent: Optional[str] = None) -> Tuple[float, Dict[str, Optional[str]]]:
        agents = [a for a in sorted(bids.keys()) if a != excluded_agent]
        n_agents = len(agents)
        n_slots = len(slots)
        if n_agents == 0 or n_slots == 0:
            return 0.0, {a: None for a in bids.keys()}

        # Branch-and-bound exact maximum weight bipartite matching
        best_w = 0.0
        best_assign: Dict[str, Optional[str]] = {a: None for a in agents}
        # Per-agent max upper bound for admissible pruning
        max_bid = [max(0.0, max((float(v) for v in bids[a]), default=0.0)) for a in agents]
        suffix_ub = [0.0] * (n_agents + 1)
        for idx in range(n_agents - 1, -1, -1):
            suffix_ub[idx] = suffix_ub[idx + 1] + max_bid[idx]

        used_slots = [False] * n_slots
        cur_assign: Dict[str, Optional[str]] = {}

        def dfs(idx: int, cur_w: float) -> None:
            nonlocal best_w, best_assign
            if cur_w + suffix_ub[idx] <= best_w + 1e-12:
                return
            if idx == n_agents:
                if cur_w > best_w + 1e-12:
                    best_w = cur_w
                    best_assign = dict(cur_assign)
                return
            a = agents[idx]
            row = bids[a]
            # Order slots by descending bid for fast incumbent finding
            cand_slots = sorted(
                [(s_idx, float(row[s_idx])) for s_idx in range(n_slots) if not used_slots[s_idx] and float(row[s_idx]) > 0.0],
                key=lambda pair: pair[1],
                reverse=True,
            )
            for s_idx, b_val in cand_slots:
                used_slots[s_idx] = True
                cur_assign[a] = slots[s_idx]
                dfs(idx + 1, cur_w + b_val)
                used_slots[s_idx] = False
            # Option: agent wins nothing (bid = 0)
            cur_assign[a] = None
            dfs(idx + 1, cur_w)

        dfs(0, 0.0)
        return best_w, best_assign

    @classmethod
    def allocate_slots(
        cls,
        *,
        slot_names: Sequence[str],
        agent_bids: Dict[str, Sequence[float]],
    ) -> Dict[str, Any]:
        """Allocate each agent at most 1 slot maximizing social welfare with Clarke pivot payments."""
        t0 = time.perf_counter()
        slots = list(slot_names)
        if not slots or not agent_bids:
            return {"status": "INVALID", "reason": "empty_slots_or_bids", "is_authorization_grant": False}
        n_slots = len(slots)
        for a, vec in agent_bids.items():
            if len(vec) != n_slots or any(float(v) < 0.0 for v in vec):
                return {"status": "INVALID", "reason": f"invalid_bid_vector:{a}", "is_authorization_grant": False}

        bids_f = {a: [float(v) for v in vec] for a, vec in agent_bids.items()}
        slot_idx_map = {s: idx for idx, s in enumerate(slots)}

        total_w, assign = cls._solve_max_welfare(bids_f, slots, excluded_agent=None)
        payments: Dict[str, float] = {}
        utilities: Dict[str, float] = {}

        for a in sorted(bids_f.keys()):
            won_slot = assign.get(a)
            val_a = bids_f[a][slot_idx_map[won_slot]] if won_slot is not None else 0.0
            others_in_opt = total_w - val_a
            w_without_a, _ = cls._solve_max_welfare(bids_f, slots, excluded_agent=a)
            clark_payment = max(0.0, w_without_a - others_in_opt)
            payments[a] = round(clark_payment, 9)
            utilities[a] = round(val_a - clark_payment, 9)

        return {
            "status": "SOLVED",
            "assignments": assign,
            "payments": payments,
            "agent_utilities": utilities,
            "total_social_welfare": round(total_w, 9),
            "total_revenue": round(sum(payments.values()), 9),
            "dominant_strategy_truthful": True,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
