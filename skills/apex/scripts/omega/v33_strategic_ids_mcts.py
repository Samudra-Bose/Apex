"""V33 AION-Omega Layer 4 Frontier: Execution-Guided PUCT MCTS, Information-Directed Sampling (IDS),
CVaR-Constrained 6D Pareto, Real Options, Stackelberg Pre-Mortem Game & Anti-Thrashing Governor.

Composes directly over V33 `v33_strategic_cognition`, V30/V31/V32 engines in pure Python stdlib.
"""

from __future__ import annotations

import ast
import math
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .v30_strategy_game_pomdp import RealOptionsStrategist
from .v31_cognition_strategy import CognitiveTreeSearcher
from .v33_strategic_cognition import (
    AdversarialPatchGame,
    ExecutionGuidedCodePlanner,
    StrategicDesignOptimizer,
    TrajectoryStabilityGovernor,
    _empirical_cvar,
)


def _safe_float(val: Any) -> Optional[float]:
    if isinstance(val, bool):
        return None
    try:
        fv = float(val)
    except (TypeError, ValueError, OverflowError):
        return None
    return fv if math.isfinite(fv) else None


def _safe_int(val: Any) -> Optional[int]:
    if isinstance(val, bool):
        return None
    if isinstance(val, float) and (not math.isfinite(val) or not val.is_integer()):
        return None
    try:
        return int(val)
    except (TypeError, ValueError, OverflowError):
        return None


class ExecutionGuidedIDSPlanner(ExecutionGuidedCodePlanner):
    """PUCT MCTS + Information-Directed Sampling (IDS) Planner over executable code rewards."""

    @staticmethod
    def plan_edits(
        *,
        edit_candidates: Sequence[Dict[str, Any]],
        initial_failing_tests: int = 4,
        max_depth: int = 3,
        simulations: int = 60,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        if isinstance(edit_candidates, (str, bytes, dict)) or not edit_candidates:
            return {
                "status": "INVALID",
                "reason": "no_edit_candidates",
                "recommended_action": None,
                "is_authorization_grant": False,
            }

        init_fail = _safe_int(initial_failing_tests)
        max_d = _safe_int(max_depth)
        sims = _safe_int(simulations)
        if init_fail is None or init_fail < 0 or max_d is None or max_d < 1 or sims is None or sims < 1:
            return {
                "status": "INVALID",
                "reason": "invalid_mcts_planner_hyperparams",
                "recommended_action": None,
                "is_authorization_grant": False,
            }

        cands: List[Dict[str, Any]] = []
        for i, c in enumerate(edit_candidates):
            if not isinstance(c, dict):
                return {
                    "status": "INVALID",
                    "reason": f"malformed_edit_candidate:{i}",
                    "recommended_action": None,
                    "is_authorization_grant": False,
                }
            fixes_f = _safe_float(c.get("expected_fixes", 1))
            risk_f = _safe_float(c.get("regression_risk", 0.05))
            scsc_f = _safe_float(c.get("scsc_score", 1.0))
            mod_f = _safe_float(c.get("spectral_modularity_delta", 0.0))
            ricci_f = _safe_float(c.get("ricci_curvature_delta", 0.0))
            mdl_f = _safe_float(c.get("mdl_diff_minimality", 0.5))
            prior_f = _safe_float(c.get("prior", 1.0))
            if (
                any(v is None for v in (fixes_f, risk_f, scsc_f, mod_f, ricci_f, mdl_f, prior_f))
                or fixes_f < 0.0  # type: ignore[operator]
                or risk_f < 0.0  # type: ignore[operator]
                or prior_f <= 0.0  # type: ignore[operator]
            ):
                return {
                    "status": "INVALID",
                    "reason": f"non_finite_or_invalid_edit_candidate:{c.get('id', i)}",
                    "recommended_action": None,
                    "is_authorization_grant": False,
                }
            cands.append({
                "id": str(c.get("id", f"edit_{i}")),
                "fixes": max(0, int(fixes_f)),  # type: ignore[arg-type]
                "risk": float(risk_f),  # type: ignore[arg-type]
                "scsc": max(0.05, min(1.0, float(scsc_f))),  # type: ignore[arg-type]
                "mod_delta": float(mod_f),  # type: ignore[arg-type]
                "ricci_delta": float(ricci_f),  # type: ignore[arg-type]
                "mdl_min": max(0.0, min(1.0, float(mdl_f))),  # type: ignore[arg-type]
                "prior": max(1e-3, float(prior_f)),  # type: ignore[arg-type]
            })

        root_state = (init_fail, frozenset(), 0.0, 1.0, 0.0, 0.0, 1.0, 0)

        def is_terminal(st: Tuple[int, frozenset, float, float, float, float, float, int]) -> bool:
            fails, _u, _rk, _sc, _md, _rc, _ml, depth = st
            return fails <= 0 or depth >= max(1, int(max_depth))

        def expand(
            st: Tuple[int, frozenset, float, float, float, float, float, int],
        ) -> List[Tuple[str, Tuple[int, frozenset, float, float, float, float, float, int], float]]:
            fails, used, risk_sum, sc_min, mod_sum, ricci_sum, mdl_min, depth = st
            if is_terminal(st):
                return []
            out: List[Tuple[str, Tuple[int, frozenset, float, float, float, float, float, int], float]] = []
            for c in cands:
                if c["id"] in used:
                    continue
                nxt_fails = max(0, fails - c["fixes"])
                nxt = (
                    nxt_fails,
                    used | frozenset({c["id"]}),
                    risk_sum + c["risk"],
                    min(sc_min, c["scsc"]),
                    mod_sum + c["mod_delta"],
                    ricci_sum + c["ricci_delta"],
                    min(mdl_min, c["mdl_min"]),
                    depth + 1,
                )
                out.append((c["id"], nxt, c["prior"]))
            return out

        def evaluate(st: Tuple[int, frozenset, float, float, float, float, float, int]) -> float:
            fails, _used, risk_sum, sc_min, mod_sum, ricci_sum, mdl_min, depth = st
            solved_frac = (init_fail - fails) / float(max(1, init_fail))
            score = (
                0.50 * solved_frac * sc_min
                + 0.12 * mod_sum
                + 0.10 * ricci_sum
                + 0.10 * mdl_min
                - 0.35 * risk_sum
                - 0.04 * float(depth)
            )
            return max(-1.0, min(1.0, score))

        mcts = CognitiveTreeSearcher.search(
            root_state,
            is_terminal=is_terminal,
            expand=expand,
            evaluate=evaluate,
            simulations=sims,
            max_depth=max_d,
        )
        mcts["best_value"] = mcts.get("expected_value", 0.0)
        mcts["is_authorization_grant"] = False
        mcts["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return mcts

    @staticmethod
    def _mutual_info_from_signals(belief: Sequence[float], signals: Sequence[Any]) -> Optional[float]:
        m = len(belief)
        sig_probs: Dict[Any, float] = {}
        try:
            for i in range(m):
                sig_probs[signals[i]] = sig_probs.get(signals[i], 0.0) + belief[i]
        except TypeError:
            return None
        h_sig = -sum(p * math.log(p) for p in sig_probs.values() if p > 1e-15)
        # Since deterministic signal Y_a = f_a(theta) has H(Y_a | theta) = 0, I(theta; Y_a) = H(Y_a)
        return max(0.0, h_sig)

    @classmethod
    def select_action_ids(
        cls,
        *,
        prior_belief: Sequence[float],
        arm_specs: Sequence[Dict[str, Any]],
        min_info_gain_nats: float = 1e-12,
    ) -> Dict[str, Any]:
        """Select action minimizing Russo-Van Roy Information Ratio Psi_t(a) = Delta_t(a)^2 / g_t(a)."""
        t0 = time.perf_counter()
        if (
            isinstance(prior_belief, (str, bytes, dict))
            or isinstance(arm_specs, (str, bytes, dict))
            or not prior_belief
            or not arm_specs
        ):
            return {"valid": False, "reason": "empty_or_malformed_belief_or_arms", "selected_action": None, "is_authorization_grant": False}

        min_ig = _safe_float(min_info_gain_nats)
        if min_ig is None or min_ig < 0.0:
            return {"valid": False, "reason": "invalid_min_info_gain_nats", "selected_action": None, "is_authorization_grant": False}
        eff_min_ig = max(1e-15, min_ig)

        b_raw: List[float] = []
        for x in prior_belief:
            fx = _safe_float(x)
            if fx is None or fx < 0.0:
                return {"valid": False, "reason": "invalid_prior_belief", "selected_action": None, "is_authorization_grant": False}
            b_raw.append(fx)
        if sum(b_raw) <= 0.0:
            return {"valid": False, "reason": "invalid_prior_belief", "selected_action": None, "is_authorization_grant": False}
        b_tot = sum(b_raw)
        b = [x / b_tot for x in b_raw]
        m = len(b)

        parsed: List[Dict[str, Any]] = []
        for idx, arm in enumerate(arm_specs):
            if not isinstance(arm, dict):
                return {"valid": False, "reason": f"malformed_arm_spec:{idx}", "selected_action": None, "is_authorization_grant": False}
            aid = str(arm.get("action", f"arm_{idx}"))
            rews = arm.get("rewards")
            if not isinstance(rews, (list, tuple)) or len(rews) != m:
                return {"valid": False, "reason": f"mismatched_reward_len:{aid}", "selected_action": None, "is_authorization_grant": False}
            r_vals: List[float] = []
            for r in rews:
                fr = _safe_float(r)
                if fr is None:
                    return {"valid": False, "reason": f"non_finite_reward:{aid}", "selected_action": None, "is_authorization_grant": False}
                r_vals.append(fr)

            if "info_gain_nats" in arm:
                ig_val = _safe_float(arm["info_gain_nats"])
                if ig_val is None or ig_val < 0.0:
                    return {"valid": False, "reason": f"invalid_info_gain:{aid}", "selected_action": None, "is_authorization_grant": False}
                ig = ig_val
            elif "signals" in arm:
                sigs = arm["signals"]
                if not isinstance(sigs, (list, tuple)) or len(sigs) != m:
                    return {"valid": False, "reason": f"mismatched_signal_len:{aid}", "selected_action": None, "is_authorization_grant": False}
                ig_opt = cls._mutual_info_from_signals(b, sigs)
                if ig_opt is None:
                    return {"valid": False, "reason": f"unhashable_signals:{aid}", "selected_action": None, "is_authorization_grant": False}
                ig = ig_opt
            else:
                ig_opt = cls._mutual_info_from_signals(b, r_vals)
                if ig_opt is None:
                    return {"valid": False, "reason": f"invalid_info_gain:{aid}", "selected_action": None, "is_authorization_grant": False}
                ig = ig_opt
            parsed.append({"action": aid, "rewards": r_vals, "info_gain_nats": ig})

        v_star = sum(b[th] * max(arm["rewards"][th] for arm in parsed) for th in range(m))
        scores: Dict[str, Dict[str, Optional[float]]] = {}
        best_action: Optional[str] = None
        best_psi = float("inf")

        for arm in parsed:
            aid = arm["action"]
            exp_r = sum(b[th] * arm["rewards"][th] for th in range(m))
            delta = max(0.0, v_star - exp_r)
            ig = arm["info_gain_nats"]
            if delta <= 1e-12:
                psi = 0.0
            elif ig <= eff_min_ig:
                psi = float("inf")
            else:
                psi = (delta * delta) / ig
            scores[aid] = {
                "expected_reward": exp_r,
                "regret": delta,
                "info_gain_nats": ig,
                "ids_ratio": psi,
            }
            if math.isfinite(psi) and (
                (psi < best_psi - 1e-12) or (abs(psi - best_psi) <= 1e-12 and (best_action is None or aid < best_action))
            ):
                best_psi = psi
                best_action = aid

        if best_action is None or not math.isfinite(best_psi):
            return {
                "valid": False,
                "reason": "all_arms_zero_info_gain_infinite_ratio",
                "selected_action": None,
                "best_ids_ratio": None,
                "v_star": v_star,
                "action_scores": scores,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        return {
            "valid": True,
            "selected_action": best_action,
            "best_ids_ratio": best_psi,
            "v_star": v_star,
            "action_scores": scores,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class TopoStrategicDesignOptimizer(StrategicDesignOptimizer):
    """6D Pareto Frontier + exact Rockafellar-Uryasev CVaR_alpha cap + Real Options valuation."""

    @staticmethod
    def exact_cvar(losses: Sequence[float], alpha: float = 0.90) -> float:
        """Exact discrete Rockafellar-Uryasev CVaR_alpha with strict non-bool/finite checks."""
        if isinstance(alpha, bool) or isinstance(losses, (str, bytes, dict)):
            return float("inf")
        try:
            items = list(losses)
        except TypeError:
            return float("inf")
        if any(isinstance(x, bool) for x in items):
            return float("inf")
        return _empirical_cvar(items, alpha=alpha)

    @classmethod
    def evaluate_designs(cls, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        """Fail-closed wrapper guarding malformed design specs before delegating to Pareto/CVaR solver."""
        cands = kwargs.get("candidates") if "candidates" in kwargs else (args[0] if args else None)
        if isinstance(cands, (str, bytes, dict)) or not cands:
            return {"status": "INVALID", "reason": "empty_or_malformed_candidates", "pareto_frontier": [], "is_authorization_grant": False}
        try:
            cand_list = list(cands)
        except TypeError:
            return {"status": "INVALID", "reason": "malformed_candidates_iterable", "pareto_frontier": [], "is_authorization_grant": False}
        for idx, c in enumerate(cand_list):
            if not isinstance(c, dict) or not str(c.get("id", "")).strip():
                return {"status": "INVALID", "reason": f"malformed_design_candidate:{idx}", "pareto_frontier": [], "is_authorization_grant": False}
            if "loss_samples" in c and c["loss_samples"] is not None:
                ls = c["loss_samples"]
                if not isinstance(ls, (list, tuple)) or any(_safe_float(x) is None for x in ls):
                    return {"status": "INVALID", "reason": f"invalid_loss_samples:{c.get('id')}", "pareto_frontier": [], "is_authorization_grant": False}
            objs = c.get("objectives")
            if isinstance(objs, dict):
                if any(_safe_float(v) is None for v in objs.values()):
                    return {"status": "INVALID", "reason": f"invalid_objectives:{c.get('id')}", "pareto_frontier": [], "is_authorization_grant": False}
            elif isinstance(objs, (list, tuple)):
                if any(_safe_float(v) is None for v in objs):
                    return {"status": "INVALID", "reason": f"invalid_objectives:{c.get('id')}", "pareto_frontier": [], "is_authorization_grant": False}
            elif objs is not None:
                return {"status": "INVALID", "reason": f"invalid_objectives_type:{c.get('id')}", "pareto_frontier": [], "is_authorization_grant": False}
        for k_num in ("cvar_alpha", "max_cvar_cap"):
            if k_num in kwargs and kwargs[k_num] is not None and _safe_float(kwargs[k_num]) is None:
                return {"status": "INVALID", "reason": f"invalid_{k_num}", "pareto_frontier": [], "is_authorization_grant": False}
        try:
            res = dict(super().evaluate_designs(*args, **kwargs))
        except (KeyError, TypeError, ValueError) as exc:
            return {"status": "INVALID", "reason": f"malformed_design_spec:{type(exc).__name__}", "pareto_frontier": [], "is_authorization_grant": False}
        res["is_authorization_grant"] = False
        return res

    @staticmethod
    def evaluate_modular_reversibility(
        *,
        state_probs: Sequence[float],
        action_payoffs: Dict[str, Sequence[float]],
        probe_cost: float = 0.0,
        delay_penalty: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute modular deferral Real Options value via V30 RealOptionsStrategist with finiteness guards."""
        if (
            isinstance(state_probs, (str, bytes, dict))
            or not state_probs
            or not isinstance(action_payoffs, dict)
            or not action_payoffs
        ):
            return {"status": "INVALID", "reason": "empty_or_malformed_states_or_payoffs", "is_authorization_grant": False}
        sp_f: List[float] = []
        for p in state_probs:
            fp = _safe_float(p)
            if fp is None or fp < 0.0:
                return {"status": "INVALID", "reason": "invalid_state_probabilities", "is_authorization_grant": False}
            sp_f.append(fp)
        pc_f = _safe_float(probe_cost)
        dp_f = _safe_float(delay_penalty)
        if sum(sp_f) <= 0.0 or pc_f is None or pc_f < 0.0 or dp_f is None or dp_f < 0.0:
            return {"status": "INVALID", "reason": "invalid_probe_cost_or_delay_penalty", "is_authorization_grant": False}
        parsed_payoffs: Dict[str, List[float]] = {}
        for act, row in action_payoffs.items():
            if not isinstance(row, (list, tuple)) or len(row) != len(sp_f):
                return {"status": "INVALID", "reason": f"invalid_payoff_row:{act}", "is_authorization_grant": False}
            prow: List[float] = []
            for v in row:
                fv = _safe_float(v)
                if fv is None:
                    return {"status": "INVALID", "reason": f"invalid_payoff_row:{act}", "is_authorization_grant": False}
                prow.append(fv)
            parsed_payoffs[str(act)] = prow
        res = dict(
            RealOptionsStrategist.evaluate_deferral_option(
                state_probs=sp_f,
                action_payoffs=parsed_payoffs,
                probe_cost=pc_f,
                delay_penalty=dp_f,
            )
        )
        res["is_authorization_grant"] = False
        return res


class AdversarialPreMortemGame(AdversarialPatchGame):
    """Stackelberg + Pre-Mortem Inversion & AST Hazard Gate."""

    @staticmethod
    def _scan_ast_hazards(patch_source: str) -> List[str]:
        try:
            tree = ast.parse(patch_source)
        except SyntaxError as exc:
            return [f"syntax_error@line{exc.lineno or 0}"]

        hazards: List[str] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
                for default_node in defaults:
                    if isinstance(default_node, (ast.List, ast.Dict, ast.Set)):
                        hazards.append(f"mutable_default_arg:{node.name}@line{node.lineno}")
                    elif (
                        isinstance(default_node, ast.Call)
                        and isinstance(default_node.func, ast.Name)
                        and default_node.func.id in {"list", "dict", "set"}
                    ):
                        hazards.append(f"mutable_default_arg:{node.name}@line{node.lineno}")
            elif isinstance(node, ast.ExceptHandler):
                if node.type is None:
                    hazards.append(f"bare_except@line{node.lineno}")
                elif len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    hazards.append(f"silent_exception_swallow@line{node.lineno}")
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"eval", "exec"}
            ):
                hazards.append(f"dynamic_code_exec:{node.func.id}@line{node.lineno}")
        return sorted(set(hazards))

    @staticmethod
    def _stackelberg_margin(
        *,
        stackelberg_res: Optional[Dict[str, Any]],
        leader_payoffs: Optional[Sequence[Sequence[float]]],
        follower_payoffs: Optional[Sequence[Sequence[float]]],
    ) -> float:
        if (
            not isinstance(stackelberg_res, dict)
            or stackelberg_res.get("status") != "SOLVED"
            or not leader_payoffs
            or not follower_payoffs
        ):
            return 0.0
        m = len(leader_payoffs)
        n = len(leader_payoffs[0]) if m > 0 else 0
        if m == 0 or n == 0 or len(follower_payoffs) != m:
            return 0.0
        sse_util = float(stackelberg_res.get("leader_expected_utility", 0.0))
        if not math.isfinite(sse_util):
            return 0.0
        follower_u = [sum(float(follower_payoffs[i][j]) for i in range(m)) / float(m) for j in range(n)]
        max_f = max(follower_u)
        br_cols = [j for j, val in enumerate(follower_u) if val >= max_f - 1e-12]
        naive_util = min(sum(float(leader_payoffs[i][j]) for i in range(m)) / float(m) for j in br_cols)
        return round(sse_util - naive_util, 8)

    @classmethod
    def evaluate(
        cls,
        *,
        zero_sum_payoff_matrix: Sequence[Sequence[float]],
        stackelberg_leader_payoffs: Optional[Sequence[Sequence[float]]] = None,
        stackelberg_follower_payoffs: Optional[Sequence[Sequence[float]]] = None,
        council_submissions: Optional[Sequence[Dict[str, Any]]] = None,
        vcg_slots: Optional[Sequence[str]] = None,
        vcg_agent_bids: Optional[Dict[str, Sequence[float]]] = None,
        patch_source: Optional[str] = None,
        premortem_scenarios: Sequence[Dict[str, Any]] = (),
        severity_threshold: float = 0.70,
    ) -> Dict[str, Any]:
        """Evaluate minimax + Stackelberg commitment + Pre-Mortem AST/scenario inversion."""
        t0 = time.perf_counter()
        thresh = _safe_float(severity_threshold)
        if thresh is None or not (0.0 <= thresh <= 1.0):
            return {
                "accepted": False,
                "block_reasons": ["invalid_premortem_severity_threshold"],
                "premortem_audit": {
                    "verified": False,
                    "detected_ast_hazards": [],
                    "unmitigated_failures": ["invalid_premortem_severity_threshold"],
                    "stackelberg_vs_naive_margin": 0.0,
                },
                "is_authorization_grant": False,
            }

        if (stackelberg_leader_payoffs is None) != (stackelberg_follower_payoffs is None):
            return {
                "accepted": False,
                "block_reasons": ["incomplete_stackelberg_matrices"],
                "premortem_audit": {
                    "verified": False,
                    "detected_ast_hazards": [],
                    "unmitigated_failures": ["incomplete_stackelberg_matrices"],
                    "stackelberg_vs_naive_margin": 0.0,
                },
                "is_authorization_grant": False,
            }

        if patch_source is not None and not isinstance(patch_source, str):
            return {
                "accepted": False,
                "block_reasons": ["malformed_patch_source_type"],
                "premortem_audit": {
                    "verified": False,
                    "detected_ast_hazards": ["malformed_patch_source_type"],
                    "unmitigated_failures": ["malformed_patch_source_type"],
                    "stackelberg_vs_naive_margin": 0.0,
                },
                "is_authorization_grant": False,
            }

        if isinstance(zero_sum_payoff_matrix, (str, bytes, dict)) or not zero_sum_payoff_matrix or any(
            not isinstance(row, (list, tuple)) or not row or any(_safe_float(v) is None for v in row)
            for row in zero_sum_payoff_matrix
        ):
            return {
                "accepted": False,
                "block_reasons": ["empty_or_invalid_zero_sum_payoff_matrix"],
                "premortem_audit": {
                    "verified": False,
                    "detected_ast_hazards": [],
                    "unmitigated_failures": [],
                    "stackelberg_vs_naive_margin": 0.0,
                },
                "is_authorization_grant": False,
            }

        base = AdversarialPatchGame.evaluate(
            zero_sum_payoff_matrix=zero_sum_payoff_matrix,
            stackelberg_leader_payoffs=stackelberg_leader_payoffs,
            stackelberg_follower_payoffs=stackelberg_follower_payoffs,
            council_submissions=council_submissions,
            vcg_slots=vcg_slots,
            vcg_agent_bids=vcg_agent_bids,
        )

        blocks = list(base.get("block_reasons", []))
        ast_hazards = cls._scan_ast_hazards(patch_source) if patch_source is not None else []
        unmitigated: List[str] = list(ast_hazards)

        for idx, sc in enumerate(premortem_scenarios):
            if not isinstance(sc, dict):
                unmitigated.append(f"malformed_scenario_{idx}")
                continue
            mode = str(sc.get("mode", f"scenario_{idx}"))
            sev = _safe_float(sc.get("severity", 0.0))
            if sev is None or sev < 0.0:
                unmitigated.append(f"invalid_or_nonfinite_severity:{mode}")
                continue
            guard_ok = sc.get("guard_verified", False) is True
            if sev >= thresh and not guard_ok:
                unmitigated.append(f"unguarded_premortem:{mode}(sev={round(sev, 4)})")

        if unmitigated and "premortem_unmitigated_failures" not in blocks:
            blocks.append("premortem_unmitigated_failures")

        margin = cls._stackelberg_margin(
            stackelberg_res=base.get("stackelberg"),
            leader_payoffs=stackelberg_leader_payoffs,
            follower_payoffs=stackelberg_follower_payoffs,
        )

        verified = len(unmitigated) == 0 and len(blocks) == 0
        out = dict(base)
        out["block_reasons"] = blocks
        out["accepted"] = len(blocks) == 0
        out["premortem_audit"] = {
            "verified": verified,
            "detected_ast_hazards": ast_hazards,
            "unmitigated_failures": unmitigated,
            "stackelberg_vs_naive_margin": margin,
        }
        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round(float(base.get("elapsed_ms", 0.0)) + (time.perf_counter() - t0) * 1000.0, 4)
        return out


class TopoTrajectoryGovernor(TrajectoryStabilityGovernor):
    """Bidirectional hunk grounding + deterministic 2/3-cycle, Kalman NIS, PH & churn anti-thrasher."""

    def __init__(
        self,
        *,
        oscillation_window: int = 4,
        stagnation_limit: int = 3,
        nis_threshold: float = 9.0,
        ph_threshold: float = 1.8,
        churn_without_progress_cap: int = 60,
    ) -> None:
        super().__init__(
            oscillation_window=oscillation_window,
            stagnation_limit=stagnation_limit,
            nis_threshold=nis_threshold,
            ph_threshold=ph_threshold,
        )
        cap = _safe_int(churn_without_progress_cap)
        self.churn_without_progress_cap = max(1, cap if cap is not None else 60)
        self._cumulative_churn: int = 0
        self._churn_since_improvement: int = 0
        self._best_loss: float = float("inf")
        self._best_checkpoint_step: int = 0

    @staticmethod
    def reconcile_patch_hunks(
        *,
        patch_hunks: Sequence[Dict[str, Any]],
        diagnosed_root_causes: Sequence[str],
        objective_keywords: Sequence[str],
        allowed_files: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Bidirectional causal/objective hunk alignment with non-vacuous grounding anchors."""
        if not isinstance(patch_hunks, (list, tuple)):
            return {
                "reconciled": False,
                "strategic_interrupt": "PRUNE_BRANCH",
                "reason": "malformed_patch_hunks",
                "aligned_hunks": [],
                "ungrounded_hunks": [],
                "out_of_scope_hunks": [],
                "total_hunks": 0,
                "grounding_ratio": 0.0,
                "is_authorization_grant": False,
            }
        n_total = len(patch_hunks)
        if n_total > 0 and not diagnosed_root_causes and not objective_keywords and allowed_files is None:
            return {
                "reconciled": False,
                "strategic_interrupt": "PRUNE_BRANCH",
                "reason": "missing_grounding_anchors",
                "aligned_hunks": [],
                "ungrounded_hunks": [str(h.get("hunk_id", f"h_{i}") if isinstance(h, dict) else f"h_{i}") for i, h in enumerate(patch_hunks)],
                "out_of_scope_hunks": [],
                "total_hunks": n_total,
                "grounding_ratio": 0.0,
                "is_authorization_grant": False,
            }
        res = dict(
            TrajectoryStabilityGovernor.reconcile_patch_hunks(
                patch_hunks=patch_hunks,
                diagnosed_root_causes=diagnosed_root_causes,
                objective_keywords=objective_keywords,
                allowed_files=allowed_files,
            )
        )
        n_aligned = len(res.get("aligned_hunks", ()))
        res["total_hunks"] = n_total
        res["grounding_ratio"] = round(n_aligned / float(n_total), 6) if n_total > 0 else 0.0
        res["is_authorization_grant"] = False
        return res

    def record_step(self, *, state_signature: str, residual_loss: float, diff_churn: int = 0) -> Dict[str, Any]:
        churn = _safe_int(diff_churn)
        loss_chk = _safe_float(residual_loss)
        if churn is None or churn < 0 or loss_chk is None:
            reason = "negative_or_invalid_diff_churn" if (churn is None or churn < 0) else "non_finite_residual_loss"
            return {
                "directive": "ABORT_OR_ESCALATE",
                "strategic_interrupt": "ABSTAIN_WITH_EVIDENCE",
                "reason": reason,
                "step": len(self._hashes) + 1,
                "cumulative_churn": self._cumulative_churn,
                "best_checkpoint_step": self._best_checkpoint_step,
                "cycle_detected": False,
                "cycle_length": None,
                "is_authorization_grant": False,
            }

        prev_hashes = list(self._hashes)
        prev_best = self._best_loss
        out = dict(
            super().record_step(
                state_signature=str(state_signature),
                residual_loss=loss_chk,
                diff_churn=churn,
            )
        )
        if out.get("reason") == "non_finite_residual_loss":
            out["cumulative_churn"] = self._cumulative_churn
            out["best_checkpoint_step"] = self._best_checkpoint_step
            out["cycle_detected"] = False
            out["cycle_length"] = None
            out["is_authorization_grant"] = False
            return out

        self._cumulative_churn += churn
        loss_f = float(residual_loss)
        if loss_f < prev_best - 1e-6:
            self._best_loss = loss_f
            self._best_checkpoint_step = int(out["step"])
            self._churn_since_improvement = 0
        else:
            self._churn_since_improvement += churn

        h_cur = str(out.get("state_hash", ""))
        cycle_len: Optional[int] = None
        tail = prev_hashes[-self.oscillation_window :]
        for dist in range(1, len(tail) + 1):
            if tail[-dist] == h_cur:
                cycle_len = dist
                break

        if (
            out.get("strategic_interrupt") == "CONTINUE"
            and len(self._losses) >= 2
            and self._churn_since_improvement >= self.churn_without_progress_cap
        ):
            out["directive"] = "ABORT_OR_ESCALATE"
            out["strategic_interrupt"] = "BACKTRACK_TO_CHECKPOINT"
            out["reason"] = "non_convergent_diff_churn"

        out["cumulative_churn"] = self._cumulative_churn
        out["churn_since_improvement"] = self._churn_since_improvement
        out["best_checkpoint_step"] = self._best_checkpoint_step
        out["cycle_detected"] = cycle_len is not None
        out["cycle_length"] = cycle_len
        out["is_authorization_grant"] = False
        return out


__all__ = [
    "AdversarialPatchGame",
    "AdversarialPreMortemGame",
    "ExecutionGuidedCodePlanner",
    "ExecutionGuidedIDSPlanner",
    "StrategicDesignOptimizer",
    "TopoStrategicDesignOptimizer",
    "TopoTrajectoryGovernor",
    "TrajectoryStabilityGovernor",
    "_empirical_cvar",
]
