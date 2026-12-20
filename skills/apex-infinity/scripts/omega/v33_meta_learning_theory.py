"""APEX INFINITY V33 AION-Omega Layer 5: Sliced Wasserstein OOD, PAC-Bayes kl^-1 & Skill Promotion."""

from __future__ import annotations

import math
import time
from typing import Any, Dict, List, Optional, Sequence

from .asdvif_knowledge_evolution import StatisticalAdoptionGate
from .clof_experiments_eval import DoublyRobustEvaluator, LoggedDecision
from .v31_ml_theory import SplitConformalCalibrator
from .v32_causal_continual import ElasticWeightConsolidationLearner


class WassersteinShiftDetector:
    """Exact piecewise-CDF 1D Wasserstein-1 and deterministic Fibonacci-lattice Sliced W1."""

    @staticmethod
    def exact_1d_w1(p_samples: Sequence[float], q_samples: Sequence[float]) -> float:
        """Compute exact W1(P, Q) = int |F_P(x) - F_Q(x)| dx supporting arbitrary sample counts."""
        ps = sorted(float(x) for x in p_samples)
        qs = sorted(float(x) for x in q_samples)
        if not ps or not qs:
            raise ValueError("Sample sequences must be non-empty.")
        if any(not math.isfinite(x) for x in ps) or any(not math.isfinite(x) for x in qs):
            raise ValueError("Sample sequences contain non-finite values.")

        if len(ps) == len(qs):
            return sum(abs(a - b) for a, b in zip(ps, qs)) / float(len(ps))

        n_p, n_q = len(ps), len(qs)
        inv_p, inv_q = 1.0 / float(n_p), 1.0 / float(n_q)
        i = j = 0
        cdf_p = cdf_q = 0.0
        w1 = 0.0
        prev_x: Optional[float] = None

        while i < n_p or j < n_q:
            if j >= n_q or (i < n_p and ps[i] <= qs[j]):
                cur_x = ps[i]
            else:
                cur_x = qs[j]
            if prev_x is not None and cur_x > prev_x:
                w1 += abs(cdf_p - cdf_q) * (cur_x - prev_x)
            while i < n_p and ps[i] == cur_x:
                cdf_p += inv_p
                i += 1
            while j < n_q and qs[j] == cur_x:
                cdf_q += inv_q
                j += 1
            prev_x = cur_x
        return w1

    @staticmethod
    def _fibonacci_directions(dim: int, n_slices: int) -> List[List[float]]:
        """Deterministic quasi-uniform unit vectors on S^{dim-1} via Golden Ratio lattice."""
        if dim == 1:
            return [[1.0]]
        phi = (1.0 + math.sqrt(5.0)) / 2.0
        dirs: List[List[float]] = []
        k_slices = max(4, int(n_slices))
        if dim == 2:
            for m in range(k_slices):
                ang = (2.0 * math.pi * m) / float(k_slices)
                dirs.append([math.cos(ang), math.sin(ang)])
        elif dim == 3:
            for m in range(k_slices):
                z = 1.0 - (2.0 * (m + 0.5)) / float(k_slices)
                r = math.sqrt(max(0.0, 1.0 - z * z))
                theta = 2.0 * math.pi * ((m * phi) % 1.0)
                dirs.append([r * math.cos(theta), r * math.sin(theta), z])
        else:
            # Precompute generalized Kronecker / Halton prime square-root frequencies once for all slices
            _primes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53]
            cand_p = _primes[-1] + 2
            while len(_primes) < 2 * dim:
                if all(cand_p % p != 0 for p in _primes):
                    _primes.append(cand_p)
                cand_p += 2
            irrs1 = [math.sqrt(float(_primes[j])) % 1.0 for j in range(dim)]
            irrs2 = [math.sqrt(float(_primes[j + dim])) % 1.0 for j in range(dim)]
            for m in range(k_slices):
                vec: List[float] = []
                for j in range(dim):
                    u1 = (((m + 1) * irrs1[j]) % 1.0)
                    u1 = max(1e-6, min(1.0 - 1e-6, u1))
                    u2 = (((m + 1) * irrs2[j]) % 1.0)
                    g = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
                    vec.append(g)
                norm = math.sqrt(sum(v * v for v in vec)) or 1.0
                dirs.append([v / norm for v in vec])
        return dirs

    @classmethod
    def detect_shift(
        cls,
        *,
        source_points: Sequence[Sequence[float]],
        target_points: Sequence[Sequence[float]],
        shift_threshold: float = 0.75,
        n_slices: int = 32,
    ) -> Dict[str, Any]:
        """Compute deterministic Sliced Wasserstein-1 (SW1) and flag OOD distribution shift."""
        t0 = time.perf_counter()
        thresh = float(shift_threshold)
        if not math.isfinite(thresh) or thresh < 0.0:
            return {"valid": False, "ood_blocked": True, "reason": "invalid_shift_threshold", "is_authorization_grant": False}
        if not source_points or not target_points:
            return {"valid": False, "ood_blocked": True, "reason": "empty_distribution_samples", "is_authorization_grant": False}

        dim = len(source_points[0])
        if dim < 1 or any(len(r) != dim for r in source_points) or any(len(r) != dim for r in target_points):
            return {"valid": False, "ood_blocked": True, "reason": "dimension_mismatch", "is_authorization_grant": False}

        for r in list(source_points) + list(target_points):
            if any(not math.isfinite(float(x)) for x in r):
                return {"valid": False, "ood_blocked": True, "reason": "non_finite_sample_coordinate", "is_authorization_grant": False}

        dirs = cls._fibonacci_directions(dim, n_slices)
        src_f = [[float(x) for x in r] for r in source_points]
        tgt_f = [[float(x) for x in r] for r in target_points]

        slice_vals: List[float] = []
        for theta in dirs:
            proj_s = [sum(theta[j] * r[j] for j in range(dim)) for r in src_f]
            proj_t = [sum(theta[j] * r[j] for j in range(dim)) for r in tgt_f]
            slice_vals.append(cls.exact_1d_w1(proj_s, proj_t))

        sw1 = sum(slice_vals) / float(len(slice_vals))
        ood_blocked = sw1 > thresh

        return {
            "valid": True,
            "sliced_wasserstein_1": round(sw1, 9),
            "shift_threshold": thresh,
            "ood_blocked": ood_blocked,
            "recommended_verification_posture": "ESCALATED_DEEP_AUDIT" if ood_blocked else "STANDARD",
            "n_slices": len(dirs),
            "dim": dim,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class PACBayesGeneralizationAuditor:
    """Exact binary KL inversion kl^{-1}(q, eps) Seeger-Maurer & McAllester PAC-Bayes auditor."""

    @staticmethod
    def binary_kl(q: float, p: float) -> float:
        q_c = max(0.0, min(1.0, float(q)))
        p_c = max(1e-12, min(1.0 - 1e-12, float(p)))
        out = 0.0
        if q_c > 0.0:
            out += q_c * math.log(q_c / p_c)
        if q_c < 1.0:
            out += (1.0 - q_c) * math.log((1.0 - q_c) / (1.0 - p_c))
        return max(0.0, out)

    @classmethod
    def invert_binary_kl(cls, empirical_risk: float, eps: float, *, tol: float = 1e-10) -> float:
        """Return sup { p in [q, 1] : kl(q || p) <= eps } accurate to tol via bisection (fails conservatively at 1.0)."""
        q_raw = float(empirical_risk)
        eps_raw = float(eps)
        tol_raw = float(tol)
        if not (math.isfinite(q_raw) and math.isfinite(eps_raw) and math.isfinite(tol_raw)) or eps_raw < 0.0:
            return 1.0
        q = max(0.0, min(1.0, q_raw))
        rhs = eps_raw
        tol_f = max(1e-13, tol_raw)
        hi_cap = 1.0 - 1e-12
        if rhs <= 0.0 or q >= hi_cap:
            return q
        lo, hi = q, hi_cap
        for _ in range(75):
            mid = 0.5 * (lo + hi)
            if cls.binary_kl(q, mid) <= rhs:
                lo = mid
            else:
                hi = mid
            if (hi - lo) <= tol_f * 0.05:
                break
        return lo

    @classmethod
    def audit(
        cls,
        *,
        empirical_risk: float,
        kl_complexity: float,
        n_samples: int,
        delta: float = 0.05,
        max_bound: float = 0.35,
        sw1_distance: float = 0.0,
        lipschitz_constant: float = 0.0,
    ) -> Dict[str, Any]:
        """Compute Seeger-Maurer kl^-1, McAllester, and W1-DR-PAC-Bayes generalization bounds."""
        t0 = time.perf_counter()
        q = float(empirical_risk)
        kl_qp = float(kl_complexity)
        n = int(n_samples)
        d = float(delta)
        max_b = float(max_bound)
        sw1 = float(sw1_distance)
        l_lip = float(lipschitz_constant)
        if (
            n < 2
            or not (0.0 <= q <= 1.0)
            or not math.isfinite(kl_qp)
            or kl_qp < 0.0
            or not (0.0 < d < 1.0)
            or not math.isfinite(max_b)
            or not (0.0 <= max_b <= 1.0)
            or not math.isfinite(sw1)
            or sw1 < 0.0
            or not math.isfinite(l_lip)
            or l_lip < 0.0
        ):
            return {
                "valid": False,
                "certified": False,
                "pac_bayes_kl_inv_bound": 1.0,
                "mcallester_bound": 1.0,
                "wasserstein_shift_penalty": 0.0,
                "wasserstein_dr_bound": 1.0,
                "bound": 1.0,
                "reason": "invalid_or_zero_samples_pac_bayes_inputs",
                "is_authorization_grant": False,
            }

        seeger_eps = (kl_qp + math.log((2.0 * math.sqrt(float(n))) / d)) / float(n)
        kl_inv_bound = cls.invert_binary_kl(q, seeger_eps)
        mcallester_bound = min(1.0, q + math.sqrt(seeger_eps * 0.5))
        wasserstein_shift_penalty = l_lip * sw1
        wasserstein_dr_bound = min(1.0, kl_inv_bound + wasserstein_shift_penalty)
        certified = wasserstein_dr_bound <= max_b

        return {
            "valid": True,
            "certified": certified,
            "empirical_risk": round(q, 9),
            "seeger_complexity": round(seeger_eps, 9),
            "pac_bayes_kl_inv_bound": round(kl_inv_bound, 9),
            "mcallester_bound": round(mcallester_bound, 9),
            "wasserstein_shift_penalty": round(wasserstein_shift_penalty, 9),
            "wasserstein_dr_bound": round(wasserstein_dr_bound, 9),
            "sw1_distance": round(sw1, 9),
            "lipschitz_constant": round(l_lip, 9),
            "max_allowed_bound": max_b,
            "n_samples": n,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class CertifiedSkillPromoter:
    """Fail-closed meta-learning skill gate: Formal + PAC-Bayes + W1 + DR-OPE + Adoption + Conformal + EWC."""

    def __init__(self, *, feature_dim: int = 4) -> None:
        self.ewc = ElasticWeightConsolidationLearner(feature_dim=feature_dim)
        self.conformal = SplitConformalCalibrator()
        self.ope = DoublyRobustEvaluator()

    def evaluate_and_promote(
        self,
        *,
        formal_verified: bool,
        pac_bayes_spec: Dict[str, Any],
        shift_spec: Dict[str, Any],
        logged_decisions: Sequence[Dict[str, Any]],
        paired_deltas: Sequence[float],
        y_cal: Optional[Sequence[float]] = None,
        y_hat_cal: Optional[Sequence[float]] = None,
        ewc_X: Optional[Sequence[Sequence[float]]] = None,
        ewc_y: Optional[Sequence[float]] = None,
        min_ess: float = 3.0,
        min_adoption_samples: int = 5,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        blocks: List[str] = []

        if not formal_verified:
            blocks.append("formal_verification_failed")

        sw_res = WassersteinShiftDetector.detect_shift(**shift_spec)
        if sw_res.get("ood_blocked", True):
            blocks.append("wasserstein_ood_shift_blocked")

        pb_args = dict(pac_bayes_spec)
        if sw_res.get("valid") and "sliced_wasserstein_1" in sw_res:
            measured_sw1 = float(sw_res["sliced_wasserstein_1"])
            if "sw1_distance" in pb_args:
                try:
                    caller_sw1 = float(pb_args["sw1_distance"])
                except (TypeError, ValueError):
                    caller_sw1 = -1.0
                if not math.isfinite(caller_sw1) or caller_sw1 < 0.0:
                    pb_args["sw1_distance"] = -1.0
                else:
                    pb_args["sw1_distance"] = max(caller_sw1, measured_sw1)
            else:
                pb_args["sw1_distance"] = measured_sw1
        pb_res = PACBayesGeneralizationAuditor.audit(**pb_args)
        if not pb_res.get("certified"):
            blocks.append("pac_bayes_bound_exceeded")

        decisions: List[LoggedDecision] = []
        bad_logged = False
        for i, item in enumerate(logged_decisions):
            try:
                c_prob = float(item["candidate_prob"])
                b_prop = float(item["behavior_propensity"]) if item.get("behavior_propensity") is not None else None
                rew = float(item["reward"]) if item.get("reward") is not None else None
                qh = float(item.get("q_hat_taken", 0.0))
                dmv = float(item.get("dm_value", 0.0))
            except (KeyError, TypeError, ValueError):
                bad_logged = True
                break
            nums = [c_prob, qh, dmv] + ([b_prop] if b_prop is not None else []) + ([rew] if rew is not None else [])
            if any(not math.isfinite(v) for v in nums) or c_prob < 0.0 or c_prob > 1.0 or (b_prop is not None and (b_prop <= 0.0 or b_prop > 1.0)):
                bad_logged = True
                break
            decisions.append(
                LoggedDecision(
                    task_id=str(item.get("task_id", f"t_{i}")),
                    candidate_prob=c_prob,
                    behavior_propensity=b_prop,
                    reward=rew,
                    q_hat_taken=qh,
                    dm_value=dmv,
                )
            )
        if bad_logged:
            ope_res = {"status": "non_finite_logged_decision"}
            blocks.append("non_finite_logged_decision")
        else:
            ope_res = self.ope.evaluate(decisions, min_ess=min_ess)
            ci_low = float(ope_res.get("dr_ci95_low", -1.0))
            if ope_res.get("status") != "valid_estimate" or not math.isfinite(ci_low) or ci_low <= 0.0:
                blocks.append(f"dr_ope_not_valid:{ope_res.get('status')}")

        parsed_deltas: List[float] = []
        bad_deltas = False
        for d in paired_deltas:
            try:
                dv = float(d)
            except (TypeError, ValueError):
                bad_deltas = True
                break
            if not math.isfinite(dv):
                bad_deltas = True
                break
            parsed_deltas.append(dv)
        if bad_deltas:
            blocks.append("non_finite_paired_delta")

        adopt_res = (
            {"adopt": False, "reason": "non_finite_paired_delta"}
            if bad_deltas
            else StatisticalAdoptionGate.evaluate_adoption(
                paired_deltas=parsed_deltas,
                min_samples=min_adoption_samples,
                epsilon=0.01,
            )
        )
        if not adopt_res.get("adopt") and f"adoption_gate_rejected:{adopt_res.get('reason')}" not in blocks:
            blocks.append(f"adoption_gate_rejected:{adopt_res.get('reason')}")

        conformal_res = None
        ewc_res = None
        if len(blocks) == 0:
            if y_cal is not None and y_hat_cal is not None and len(y_cal) >= 2:
                try:
                    yc_f = [float(v) for v in y_cal]
                    yhc_f = [float(v) for v in y_hat_cal]
                    if len(yc_f) != len(yhc_f) or any(not math.isfinite(v) for v in yc_f + yhc_f):
                        blocks.append("invalid_conformal_calibration_inputs")
                except (TypeError, ValueError):
                    blocks.append("invalid_conformal_calibration_inputs")
            if ewc_X is not None and ewc_y is not None and len(ewc_X) >= 1:
                try:
                    if len(ewc_X) != len(ewc_y) or any(len(r) != self.ewc.dim for r in ewc_X):
                        blocks.append("invalid_ewc_training_shape")
                    elif any(not math.isfinite(float(x)) for r in ewc_X for x in r) or any(not math.isfinite(float(v)) for v in ewc_y):
                        blocks.append("non_finite_ewc_training_values")
                except (TypeError, ValueError):
                    blocks.append("invalid_ewc_training_values")

        promoted = len(blocks) == 0
        if promoted:
            if y_cal is not None and y_hat_cal is not None and len(y_cal) >= 2:
                conformal_res = self.conformal.calibrate(y_cal, y_hat_cal, alpha=0.10)
            if ewc_X is not None and ewc_y is not None and len(ewc_X) >= 1:
                ewc_res = self.ewc.fit_task(ewc_X, ewc_y)

        return {
            "promoted": promoted,
            "verdict": "SKILL_CERTIFIED_AND_PROMOTED" if promoted else "PROMOTION_BLOCKED",
            "block_reasons": blocks,
            "pac_bayes": pb_res,
            "wasserstein_shift": sw_res,
            "dr_ope": ope_res,
            "adoption_gate": adopt_res,
            "conformal_calibration": conformal_res,
            "ewc_update": ewc_res,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
