"""APEX INFINITY V33 AION-Omega Layer 4: Execution-Guided Planning, Pareto/CVaR, Games & Trajectory Control."""

from __future__ import annotations

import hashlib
import math
import posixpath
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .v30_strategy_game_pomdp import AdversarialGameEngine, RealOptionsStrategist
from .v31_cognition_strategy import (
    CognitiveTreeSearcher,
    StackelbergStrategist,
    VCGAllocator,
)
from .v31_ml_theory import PageHinkleyDriftMonitor
from .v31_os import CognitiveCouncilOrchestrator
from .v32_control_equilibrium import ParetoMultiObjectiveOptimizer
from .v32_ml_stat_kalman import AdaptiveKalmanFilter


def _empirical_cvar(losses: Sequence[float], alpha: float = 0.90) -> float:
    """Exact discrete Rockafellar-Uryasev CVaR_alpha (superquantile integral over [alpha, 1])."""
    alpha_f = float(alpha)
    if not math.isfinite(alpha_f) or not (0.0 < alpha_f <= 1.0):
        raise ValueError(f"Invalid cvar_alpha: {alpha}")
    vals_raw = [float(x) for x in losses]
    if any(not math.isfinite(x) for x in vals_raw):
        raise ValueError("Non-finite loss sample in empirical CVaR.")
    vals = sorted(vals_raw)
    if not vals:
        return 0.0
    n = len(vals)
    if alpha_f >= 1.0 - 1e-12:
        return vals[-1]
    alpha_n = alpha_f * float(n)
    m = min(n - 1, max(0, int(math.floor(alpha_n))))
    boundary_w = max(0.0, min(1.0, float(m + 1) - alpha_n))
    denom = (1.0 - alpha_f) * float(n)
    tail_sum = boundary_w * vals[m] + sum(vals[m + 1 :])
    return tail_sum / max(1e-15, denom)


class ExecutionGuidedCodePlanner:
    """PUCT Monte Carlo Tree Search planner over verifiable multi-step edit operations."""

    @staticmethod
    def plan_edits(
        *,
        edit_candidates: Sequence[Dict[str, Any]],
        initial_failing_tests: int = 4,
        max_depth: int = 3,
        simulations: int = 60,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        if not edit_candidates:
            return {
                "status": "INVALID",
                "reason": "no_edit_candidates",
                "recommended_action": None,
                "is_authorization_grant": False,
            }

        cands: List[Dict[str, Any]] = []
        for i, c in enumerate(edit_candidates):
            fixes_f = float(c.get("expected_fixes", 1))
            risk_f = float(c.get("regression_risk", 0.05))
            scsc_f = float(c.get("scsc_score", 1.0))
            mod_f = float(c.get("spectral_modularity_delta", 0.0))
            prior_f = float(c.get("prior", 1.0))
            if not all(math.isfinite(v) for v in (fixes_f, risk_f, scsc_f, mod_f, prior_f)) or fixes_f < 0.0 or risk_f < 0.0 or prior_f <= 0.0:
                return {
                    "status": "INVALID",
                    "reason": f"non_finite_or_invalid_edit_candidate:{c.get('id', i)}",
                    "recommended_action": None,
                    "is_authorization_grant": False,
                }
            cands.append({
                "id": str(c.get("id", f"edit_{i}")),
                "fixes": max(0, int(fixes_f)),
                "risk": risk_f,
                "scsc": max(0.05, min(1.0, scsc_f)),
                "mod_delta": mod_f,
                "prior": max(1e-3, prior_f),
            })
        init_fail = max(0, int(initial_failing_tests))
        root_state = (init_fail, frozenset(), 0.0, 1.0, 0.0, 0)

        def is_terminal(st: Tuple[int, frozenset, float, float, float, int]) -> bool:
            fails, _used, _risk, _sc, _md, depth = st
            return fails <= 0 or depth >= max(1, int(max_depth))

        def expand(st: Tuple[int, frozenset, float, float, float, int]) -> List[Tuple[str, Tuple[int, frozenset, float, float, float, int], float]]:
            fails, used, risk_sum, sc_min, mod_sum, depth = st
            if is_terminal(st):
                return []
            out: List[Tuple[str, Tuple[int, frozenset, float, float, float, int], float]] = []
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
                    depth + 1,
                )
                out.append((c["id"], nxt, c["prior"]))
            return out

        def evaluate(st: Tuple[int, frozenset, float, float, float, int]) -> float:
            fails, _used, risk_sum, sc_min, mod_sum, depth = st
            solved_frac = (init_fail - fails) / float(max(1, init_fail))
            score = 0.65 * solved_frac * sc_min + 0.15 * mod_sum - 0.35 * risk_sum - 0.05 * float(depth)
            return max(-1.0, min(1.0, score))

        mcts = CognitiveTreeSearcher.search(
            root_state,
            is_terminal=is_terminal,
            expand=expand,
            evaluate=evaluate,
            simulations=simulations,
            max_depth=max_depth,
        )
        mcts["is_authorization_grant"] = False
        mcts["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return mcts


class StrategicDesignOptimizer:
    """6D Pareto Frontier + CVaR_alpha Tail-Risk Cap + Real Options Deferral Analyzer."""

    OBJECTIVE_DIRECTIONS = (True, True, True, True, False, False)

    @classmethod
    def evaluate_designs(
        cls,
        *,
        candidates: Sequence[Dict[str, Any]],
        max_cvar_risk: Optional[float] = None,
        cvar_alpha: float = 0.90,
        deferral_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Select Utopia-knee design along 6D Pareto frontier filtered by CVaR_alpha cap."""
        t0 = time.perf_counter()
        if not candidates:
            return {"status": "INVALID", "reason": "no_design_candidates", "is_authorization_grant": False}

        alpha_f = float(cvar_alpha)
        if not math.isfinite(alpha_f) or not (0.0 < alpha_f <= 1.0):
            return {"status": "INVALID", "reason": "invalid_cvar_alpha", "is_authorization_grant": False}
        if max_cvar_risk is not None and not math.isfinite(float(max_cvar_risk)):
            return {"status": "INVALID", "reason": "non_finite_max_cvar_risk", "is_authorization_grant": False}

        filtered: List[Dict[str, Any]] = []
        rejected_cvar: List[Dict[str, Any]] = []
        for c in candidates:
            objs = c.get("objectives", ())
            if len(objs) != 6 or any(not math.isfinite(float(x)) for x in objs):
                return {"status": "INVALID", "reason": f"invalid_6d_objectives:{c.get('id')}", "is_authorization_grant": False}
            samples = c.get("loss_samples", ())
            try:
                cvar_val = _empirical_cvar(samples, alpha=alpha_f) if samples else float(objs[4])
            except ValueError as exc:
                return {"status": "INVALID", "reason": f"{c.get('id')}:{exc}", "is_authorization_grant": False}
            entry = {
                "id": str(c["id"]),
                "objectives": [float(x) for x in objs],
                "cvar_risk": round(cvar_val, 6),
            }
            if max_cvar_risk is not None and cvar_val > float(max_cvar_risk):
                rejected_cvar.append(entry)
            else:
                filtered.append(entry)

        if not filtered:
            return {
                "status": "BLOCKED_CVAR_CAP",
                "reason": "all_candidates_exceeded_cvar_alpha_cap",
                "rejected_cvar": rejected_cvar,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        pareto = ParetoMultiObjectiveOptimizer.extract_frontier(
            candidates=filtered,
            maximize=cls.OBJECTIVE_DIRECTIONS,
        )
        real_opt = None
        if deferral_spec:
            try:
                sp = deferral_spec["state_probs"]
                ap = deferral_spec["action_payoffs"]
                pc = float(deferral_spec.get("probe_cost", 0.0))
                dp = float(deferral_spec.get("delay_penalty", 0.0))
                bad_sp = (not sp) or any(not math.isfinite(float(v)) or float(v) < 0.0 for v in sp)
                bad_ap = (not ap) or any(
                    not math.isfinite(float(x)) for row in ap.values() for x in row
                )
                if bad_sp or bad_ap or not math.isfinite(pc) or pc < 0.0 or not math.isfinite(dp) or dp < 0.0:
                    return {"status": "INVALID", "reason": "non_finite_or_invalid_deferral_spec", "is_authorization_grant": False}
                real_opt = RealOptionsStrategist.evaluate_deferral_option(
                    state_probs=sp,
                    action_payoffs=ap,
                    probe_cost=pc,
                    delay_penalty=dp,
                )
            except (KeyError, TypeError, ValueError):
                return {"status": "INVALID", "reason": "malformed_deferral_spec", "is_authorization_grant": False}
            if not isinstance(real_opt, dict) or real_opt.get("status") != "SOLVED":
                return {"status": "INVALID", "reason": f"deferral_option_failed:{(real_opt or {}).get('status')}", "is_authorization_grant": False}
            for k_opt in ("commit_now_ev", "wait_and_learn_ev", "option_value_of_waiting"):
                if not math.isfinite(float(real_opt.get(k_opt, float("nan")))):
                    return {"status": "INVALID", "reason": "non_finite_real_options_result", "is_authorization_grant": False}

        return {
            "status": "SOLVED",
            "pareto_frontier_ids": pareto["pareto_frontier_ids"],
            "dominated_ids": pareto["dominated_ids"],
            "knee_compromise_id": pareto["knee_compromise_id"],
            "knee_utopia_distance": pareto["knee_utopia_distance"],
            "cvar_alpha": cvar_alpha,
            "cvar_filtered_out": rejected_cvar,
            "real_options": real_opt,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class AdversarialPatchGame:
    """Zero-sum Regret Matching+, Stackelberg commitment, Brier Council & VCG role allocation."""

    @staticmethod
    def evaluate(
        *,
        zero_sum_payoff_matrix: Sequence[Sequence[float]],
        stackelberg_leader_payoffs: Optional[Sequence[Sequence[float]]] = None,
        stackelberg_follower_payoffs: Optional[Sequence[Sequence[float]]] = None,
        council_submissions: Optional[Sequence[Dict[str, Any]]] = None,
        vcg_slots: Optional[Sequence[str]] = None,
        vcg_agent_bids: Optional[Dict[str, Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        blocks: List[str] = []

        if any(not math.isfinite(float(x)) for row in zero_sum_payoff_matrix for x in row):
            return {"accepted": False, "block_reasons": ["non_finite_zero_sum_payoff_matrix"], "is_authorization_grant": False}
        if stackelberg_leader_payoffs is not None and any(not math.isfinite(float(x)) for row in stackelberg_leader_payoffs for x in row):
            return {"accepted": False, "block_reasons": ["non_finite_stackelberg_leader_payoffs"], "is_authorization_grant": False}
        if stackelberg_follower_payoffs is not None and any(not math.isfinite(float(x)) for row in stackelberg_follower_payoffs for x in row):
            return {"accepted": False, "block_reasons": ["non_finite_stackelberg_follower_payoffs"], "is_authorization_grant": False}
        if council_submissions is not None:
            for sub in council_submissions:
                p_sub = float(sub.get("probability", 0.5))
                b_sub = float(sub.get("brier_score", 0.15))
                if not (math.isfinite(p_sub) and math.isfinite(b_sub)):
                    return {"accepted": False, "block_reasons": ["non_finite_council_submission"], "is_authorization_grant": False}
        if vcg_agent_bids is not None:
            for _ag, vec in vcg_agent_bids.items():
                if any(not math.isfinite(float(v)) for v in vec):
                    return {"accepted": False, "block_reasons": ["non_finite_vcg_bids"], "is_authorization_grant": False}

        zs = AdversarialGameEngine.solve_zero_sum_matrix_game(zero_sum_payoff_matrix)
        if zs.get("status") != "SOLVED":
            blocks.append("zero_sum_game_invalid")

        stk = None
        if stackelberg_leader_payoffs is not None and stackelberg_follower_payoffs is not None:
            stk = StackelbergStrategist.solve(
                leader_payoffs=stackelberg_leader_payoffs,
                follower_payoffs=stackelberg_follower_payoffs,
            )
            if stk.get("status") != "SOLVED":
                blocks.append("stackelberg_infeasible")

        council = None
        if council_submissions is not None:
            council = CognitiveCouncilOrchestrator.deliberate(council_submissions)
            if not council.get("accepted"):
                blocks.append("council_abstained_or_blocked")

        vcg = None
        if vcg_slots is not None and vcg_agent_bids is not None:
            vcg = VCGAllocator.allocate_slots(slot_names=vcg_slots, agent_bids=vcg_agent_bids)
            if vcg.get("status") != "SOLVED":
                blocks.append("vcg_allocation_invalid")

        return {
            "accepted": len(blocks) == 0,
            "block_reasons": blocks,
            "zero_sum": zs,
            "stackelberg": stk,
            "council": council,
            "vcg": vcg,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class TrajectoryStabilityGovernor:
    """Bidirectional patch reconciliation + Kalman NIS + Page-Hinkley + state-hash anti-thrash controller."""

    VALID_INTERRUPTS = (
        "CONTINUE",
        "PRUNE_BRANCH",
        "BACKTRACK_TO_CHECKPOINT",
        "RE_ABDUCT_ROOT_CAUSE",
        "ESCALATE_RED_TEAM",
        "ABSTAIN_WITH_EVIDENCE",
    )

    def __init__(
        self,
        *,
        oscillation_window: int = 4,
        stagnation_limit: int = 3,
        nis_threshold: float = 9.0,
        ph_threshold: float = 1.8,
    ) -> None:
        nis_f = float(nis_threshold)
        ph_f = float(ph_threshold)
        if not math.isfinite(nis_f) or nis_f <= 0.0 or not math.isfinite(ph_f) or ph_f <= 0.0:
            raise ValueError("nis_threshold and ph_threshold must be finite and positive")
        self.oscillation_window = max(2, int(oscillation_window))
        self.stagnation_limit = max(2, int(stagnation_limit))
        self._hashes: List[str] = []
        self._losses: List[float] = []
        self._kalman = AdaptiveKalmanFilter(
            F=[[1.0]],
            H=[[1.0]],
            Q=[[0.05]],
            R=[[0.15]],
            x0=[0.5],
            P0=[[0.5]],
            anomaly_nis_threshold=nis_f,
        )
        self._ph = PageHinkleyDriftMonitor(delta=0.01, threshold=ph_f, min_samples=3)

    @staticmethod
    def reconcile_patch_hunks(
        *,
        patch_hunks: Sequence[Dict[str, Any]],
        diagnosed_root_causes: Sequence[str],
        objective_keywords: Sequence[str],
        allowed_files: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Forward-backward alignment check connecting diff hunks to root causes, scope & objective."""
        if not patch_hunks:
            return {
                "reconciled": False,
                "aligned_hunks": [],
                "ungrounded_hunks": [],
                "out_of_scope_hunks": [],
                "reason": "empty_patch_hunks",
                "strategic_interrupt": "PRUNE_BRANCH",
                "is_authorization_grant": False,
            }
        def _norm_scope_path(raw: Any) -> Optional[str]:
            s = str(raw or "").strip().replace("\\", "/")
            if not s or "\x00" in s or s.startswith("/") or s.startswith("~"):
                return None
            if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
                return None
            normed = posixpath.normpath(s)
            if normed in ("", ".") or normed == ".." or normed.startswith("../") or "/../" in normed:
                return None
            return normed.lower()

        roots = [str(r).strip().lower() for r in diagnosed_root_causes if str(r).strip()]
        objs = [str(o).strip().lower() for o in objective_keywords if str(o).strip()]
        norm_allowed: List[str] = []
        has_invalid_allow = False
        for af in (allowed_files or ()):
            na = _norm_scope_path(af)
            if na is None:
                if str(af or "").strip():
                    has_invalid_allow = True
            else:
                norm_allowed.append(na)
        ungrounded: List[str] = []
        out_of_scope: List[str] = []
        aligned: List[str] = []
        for idx, h in enumerate(patch_hunks):
            hid = str(h.get("hunk_id", f"hunk_{idx}"))
            sym = str(h.get("target_symbol", "")).strip().lower()
            raw_fpath = str(h.get("target_file", "")).strip()
            fpath = _norm_scope_path(raw_fpath)
            f_check = fpath or ""
            rationale = str(h.get("rationale", "")).strip().lower()
            sym_tokens = {tok for tok in sym.replace(":", ".").replace("/", ".").split(".") if tok}
            if roots:
                b_ok = bool(sym or f_check) and any(
                    r in sym_tokens or r == sym or (len(r) >= 3 and (r in sym or r in f_check))
                    for r in roots
                )
            else:
                b_ok = True
            f_ok = any(o in sym or o in f_check or o in rationale for o in objs) if objs else True
            scope_ok = True
            if allowed_files is not None:
                scope_ok = (fpath is not None) and (not has_invalid_allow) and bool(norm_allowed) and any(
                    (fpath == af) if ("/" in af) else (fpath == af or fpath.endswith("/" + af))
                    for af in norm_allowed
                )
                if not scope_ok:
                    out_of_scope.append(hid)
            if b_ok and f_ok and scope_ok:
                aligned.append(hid)
            else:
                ungrounded.append(hid)
        reconciled_ok = (len(ungrounded) == 0) and (not has_invalid_allow)
        return {
            "reconciled": reconciled_ok,
            "invalid_allowed_files": has_invalid_allow,
            "aligned_hunks": aligned,
            "ungrounded_hunks": ungrounded,
            "out_of_scope_hunks": out_of_scope,
            "strategic_interrupt": "CONTINUE" if reconciled_ok else "PRUNE_BRANCH",
            "is_authorization_grant": False,
        }

    def record_step(self, *, state_signature: str, residual_loss: float, diff_churn: int = 0) -> Dict[str, Any]:
        loss = float(residual_loss)
        if not math.isfinite(loss):
            return {
                "directive": "ABORT_OR_ESCALATE",
                "strategic_interrupt": "ABSTAIN_WITH_EVIDENCE",
                "reason": "non_finite_residual_loss",
                "step": len(self._hashes) + 1,
                "is_authorization_grant": False,
            }

        h = hashlib.sha256(str(state_signature).encode("utf-8")).hexdigest()[:16]
        is_cycle = h in self._hashes[-self.oscillation_window :]
        self._hashes.append(h)
        self._losses.append(loss)

        is_bounce = False
        if len(self._losses) >= 3:
            l0, l1, l2 = self._losses[-3:]
            if l1 < l0 - 0.05 and l2 > l1 + 0.05 and l2 >= 0.85 * l0:
                is_bounce = True

        kf_res = self._kalman.step([loss], reject_anomalies=False)
        ph_res = self._ph.update(loss)
        nis = float(kf_res.get("nis", kf_res.get("normalized_innovation_squared", 0.0)))

        # Stagnation: plateau (excluding converged zero-loss) OR sustained micro-creep stalling
        stagnant = False
        if len(self._losses) >= self.stagnation_limit:
            tail = self._losses[-self.stagnation_limit :]
            if max(tail) > 1e-6 and min(tail[1:]) >= tail[0] - 1e-4:
                stagnant = True
        slow_w = max(5, self.stagnation_limit + 2)
        if not stagnant and len(self._losses) >= slow_w and loss > 1e-2:
            if self._losses[-slow_w] - loss < 2e-3:
                stagnant = True

        directive = "CONTINUE"
        interrupt = "CONTINUE"
        reason = "healthy_convergence"
        if is_cycle or is_bounce:
            directive = "ROLLBACK_AND_SWITCH"
            interrupt = "RE_ABDUCT_ROOT_CAUSE"
            reason = "state_hash_oscillation_cycle" if is_cycle else "residual_loss_bounce_oscillation"
        elif ph_res.get("drift_detected") or nis > self._kalman.anomaly_threshold:
            directive = "ABORT_OR_ESCALATE"
            interrupt = "BACKTRACK_TO_CHECKPOINT" if diff_churn > 40 else "ESCALATE_RED_TEAM"
            reason = "kalman_nis_or_page_hinkley_drift"
        elif stagnant:
            directive = "DECOMPOSE_OR_ASK_USER"
            interrupt = "ABSTAIN_WITH_EVIDENCE"
            reason = "loss_plateau_stagnation"

        return {
            "directive": directive,
            "strategic_interrupt": interrupt,
            "reason": reason,
            "step": len(self._hashes),
            "state_hash": h,
            "residual_loss": round(loss, 6),
            "kalman_nis": round(nis, 6),
            "page_hinkley_drift": bool(ph_res.get("drift_detected")),
            "is_authorization_grant": False,
        }
