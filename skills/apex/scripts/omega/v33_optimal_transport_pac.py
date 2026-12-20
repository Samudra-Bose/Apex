"""V33 AION-Omega Layer 5 Frontier: Exact 1D W1 & Fibonacci Sliced Wasserstein OOD,
W1-DR-PAC-Bayes kl^-1 Bounds, Conformal Risk Control (CRC) & Adaptive Hedge + Fisher EWC.

Composes directly over V33 `v33_meta_learning_theory` and V29/V31/V32 modules in pure Python stdlib.
"""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .v31_ml_theory import SplitConformalCalibrator
from .v33_meta_learning_theory import (
    CertifiedSkillPromoter,
    PACBayesGeneralizationAuditor,
    WassersteinShiftDetector,
)


class TopoWassersteinShiftDetector(WassersteinShiftDetector):
    """Exact 1D W1 (with Kantorovich 1-Lipschitz dual witness) & Fibonacci Sliced W1."""

    @staticmethod
    def _parse_1d_samples(samples: Any, label: str) -> List[float]:
        if isinstance(samples, (str, bytes, bytearray, Mapping)):
            raise ValueError(f"{label} must be a non-string numeric sequence.")
        try:
            items = list(samples)
        except TypeError as exc:
            raise ValueError(f"{label} must be iterable.") from exc
        if not items:
            raise ValueError("Sample sequences must be non-empty.")
        out: List[float] = []
        for x in items:
            if isinstance(x, bool):
                raise ValueError(f"{label} cannot contain boolean elements.")
            try:
                fv = float(x)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{label} contains non-numeric element.") from exc
            if not math.isfinite(fv):
                raise ValueError("Sample sequences contain non-finite values.")
            out.append(fv)
        out.sort()
        return out

    @classmethod
    def exact_1d_w1(cls, p_samples: Sequence[float], q_samples: Sequence[float]) -> float:
        """Compute exact overflow-safe 1D W1(P, Q) rejecting bool/non-finite/malformed sequences."""
        ps = cls._parse_1d_samples(p_samples, "p_samples")
        qs = cls._parse_1d_samples(q_samples, "q_samples")
        min_x = min(ps[0], qs[0])
        max_x = max(ps[-1], qs[-1])
        mid = 0.5 * min_x + 0.5 * max_x
        ps_s = [x - mid for x in ps]
        qs_s = [x - mid for x in qs]
        half_span = max(abs(ps_s[0]), abs(ps_s[-1]), abs(qs_s[0]), abs(qs_s[-1]))
        scale = 2.0 if half_span > 1e305 else 1.0
        if scale != 1.0:
            ps_s = [x / scale for x in ps_s]
            qs_s = [x / scale for x in qs_s]

        if len(ps_s) == len(qs_s):
            diff_sum = sum(abs(a - b) for a, b in zip(ps_s, qs_s))
            w_scaled = diff_sum / float(len(ps_s))
            return w_scaled * scale

        n_p, n_q = len(ps_s), len(qs_s)
        inv_p, inv_q = 1.0 / float(n_p), 1.0 / float(n_q)
        i = j = 0
        cdf_p = cdf_q = 0.0
        w1 = 0.0
        prev_x: Optional[float] = None
        while i < n_p or j < n_q:
            if j >= n_q or (i < n_p and ps_s[i] <= qs_s[j]):
                cur_x = ps_s[i]
            else:
                cur_x = qs_s[j]
            if prev_x is not None and cur_x > prev_x:
                gap = abs(cdf_p - cdf_q)
                if gap > 1e-15:
                    w1 += gap * (cur_x - prev_x)
            while i < n_p and ps_s[i] == cur_x:
                cdf_p += inv_p
                i += 1
            while j < n_q and qs_s[j] == cur_x:
                cdf_q += inv_q
                j += 1
            prev_x = cur_x
        return w1 * scale

    @classmethod
    def exact_1d_w1_certified(
        cls,
        p_samples: Sequence[float],
        q_samples: Sequence[float],
    ) -> Dict[str, Any]:
        """Compute exact 1D W1(P, Q) with dual Kantorovich sign-difference optimality check."""
        t0 = time.perf_counter()
        ps_orig = cls._parse_1d_samples(p_samples, "p_samples")
        qs_orig = cls._parse_1d_samples(q_samples, "q_samples")
        w1 = cls.exact_1d_w1(ps_orig, qs_orig)

        min_x = min(ps_orig[0], qs_orig[0])
        max_x = max(ps_orig[-1], qs_orig[-1])
        mid = 0.5 * min_x + 0.5 * max_x
        ps = [x - mid for x in ps_orig]
        qs = [x - mid for x in qs_orig]
        half_span = max(abs(ps[0]), abs(ps[-1]), abs(qs[0]), abs(qs[-1]))
        scale = 2.0 if half_span > 1e305 else 1.0
        if scale != 1.0:
            ps = [x / scale for x in ps]
            qs = [x / scale for x in qs]

        knots = sorted(set(ps) | set(qs))
        phi_at: Dict[float, float] = {}
        cur_phi = 0.0
        n_p, n_q = len(ps), len(qs)
        inv_p, inv_q = 1.0 / float(n_p), 1.0 / float(n_q)
        i = j = 0
        cdf_p = cdf_q = 0.0
        prev_x = knots[0]
        phi_at[prev_x] = 0.0
        max_slope = 0.0
        for x in knots:
            if x > prev_x:
                diff_cdf = cdf_p - cdf_q
                if abs(diff_cdf) <= 1e-15:
                    slope = 0.0
                    delta_phi = 0.0
                else:
                    slope = 1.0 if diff_cdf > 0.0 else -1.0
                    delta_phi = slope * (x - prev_x)
                max_slope = max(max_slope, abs(slope))
                cur_phi += delta_phi
            phi_at[x] = cur_phi
            while i < n_p and ps[i] <= x:
                cdf_p += inv_p
                i += 1
            while j < n_q and qs[j] <= x:
                cdf_q += inv_q
                j += 1
            prev_x = x

        ep_phi = sum(phi_at[x] for x in ps) / float(n_p)
        eq_phi = sum(phi_at[x] for x in qs) / float(n_q)
        dual_val = abs(ep_phi - eq_phi) * scale
        dual_gap = abs(dual_val - w1)
        return {
            "w1": w1,
            "kantorovich_dual_value": dual_val,
            "duality_gap": dual_gap,
            "lipschitz_slope_bound": max_slope if len(knots) > 1 else 0.0,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @staticmethod
    def _parse_point_cloud(points: Any) -> Optional[List[List[float]]]:
        if isinstance(points, (str, bytes, bytearray, Mapping)):
            return None
        try:
            raw_rows = list(points)
        except TypeError:
            return None
        if not raw_rows:
            return None
        out: List[List[float]] = []
        dim: Optional[int] = None
        for r in raw_rows:
            if isinstance(r, (str, bytes, bytearray, Mapping)):
                return None
            try:
                cols = list(r)
            except TypeError:
                return None
            if not cols:
                return None
            if dim is None:
                dim = len(cols)
            elif len(cols) != dim:
                return None
            row_f: List[float] = []
            for x in cols:
                if isinstance(x, bool):
                    return None
                try:
                    fv = float(x)
                except (TypeError, ValueError):
                    return None
                if not math.isfinite(fv):
                    return None
                row_f.append(fv)
            out.append(row_f)
        return out

    @classmethod
    def detect_shift(
        cls,
        *,
        source_points: Sequence[Sequence[float]],
        target_points: Sequence[Sequence[float]],
        shift_threshold: float = 0.75,
        n_slices: int = 32,
    ) -> Dict[str, Any]:
        """Delegate detect_shift cleanly to detect_shift_certified with strict input validation."""
        return cls.detect_shift_certified(
            source_points=source_points,
            target_points=target_points,
            shift_threshold=shift_threshold,
            n_slices=n_slices,
        )

    @classmethod
    def detect_shift_certified(
        cls,
        *,
        source_points: Sequence[Sequence[float]],
        target_points: Sequence[Sequence[float]],
        shift_threshold: float = 0.75,
        n_slices: int = 32,
    ) -> Dict[str, Any]:
        """Deterministic Fibonacci/Halton-lattice Sliced Wasserstein-1 with directional slice extrema."""
        t0 = time.perf_counter()

        def _fail(reason: str) -> Dict[str, Any]:
            return {
                "valid": False,
                "ood_blocked": True,
                "max_slice_w1": 0.0,
                "min_slice_w1": 0.0,
                "reason": reason,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if isinstance(n_slices, bool) or (
            isinstance(n_slices, float) and (not math.isfinite(n_slices) or not n_slices.is_integer())
        ):
            return _fail("invalid_n_slices")
        try:
            n_sl = int(n_slices)
        except (TypeError, ValueError, OverflowError):
            return _fail("invalid_n_slices")
        if n_sl < 4:
            return _fail("invalid_n_slices")

        if isinstance(shift_threshold, bool):
            return _fail("invalid_shift_threshold")
        try:
            thresh = float(shift_threshold)
        except (TypeError, ValueError, OverflowError):
            return _fail("invalid_shift_threshold")
        if not math.isfinite(thresh) or thresh < 0.0:
            return _fail("invalid_shift_threshold")

        src_f = cls._parse_point_cloud(source_points)
        tgt_f = cls._parse_point_cloud(target_points)
        if src_f is None or tgt_f is None:
            return _fail("invalid_or_nonfinite_point_cloud")
        if len(src_f[0]) != len(tgt_f[0]):
            return _fail("dimension_mismatch")

        import sys

        dim = len(src_f[0])
        dirs = cls._fibonacci_directions(dim, n_sl)
        cloud_scale = max((abs(v) for row in (*src_f, *tgt_f) for v in row), default=0.0)
        scale_down = cloud_scale if cloud_scale > 1e140 else 1.0
        src_s = [[v / scale_down for v in row] for row in src_f] if scale_down > 1.0 else src_f
        tgt_s = [[v / scale_down for v in row] for row in tgt_f] if scale_down > 1.0 else tgt_f
        slice_vals: List[float] = []
        fmax = sys.float_info.max
        for theta in dirs:
            ps = [sum(theta[j] * r[j] for j in range(dim)) for r in src_s]
            pt = [sum(theta[j] * r[j] for j in range(dim)) for r in tgt_s]
            w1_s = cls.exact_1d_w1(ps, pt)
            w1_val = w1_s * scale_down if scale_down > 1.0 else w1_s
            slice_vals.append(w1_val if math.isfinite(w1_val) else fmax)

        sw1 = sum(s / float(len(slice_vals)) for s in slice_vals)
        if not math.isfinite(sw1):
            sw1 = fmax
        ood_blocked = sw1 > thresh
        posture = "ESCALATED_DEEP_AUDIT" if ood_blocked else "STANDARD"
        return {
            "valid": True,
            "dim": dim,
            "n_slices": len(dirs),
            "n_source": len(src_f),
            "n_target": len(tgt_f),
            "sliced_wasserstein_1": round(sw1, 9),
            "max_slice_w1": round(max(slice_vals), 9),
            "min_slice_w1": round(min(slice_vals), 9),
            "mean_slice_w1": round(sw1, 9),
            "shift_threshold": round(thresh, 9),
            "ood_blocked": ood_blocked,
            "recommended_verification_posture": posture,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class TopoPACBayesAuditor(PACBayesGeneralizationAuditor):
    """W1-Distributionally-Robust Seeger-Maurer kl^-1 + Catoni PAC-Bayes generalization auditor."""

    @staticmethod
    def binary_kl(q: float, p: float) -> float:
        """Exact binary KL divergence kl(q || p) with exact infinity on boundary mismatches."""
        if isinstance(q, bool) or isinstance(p, bool):
            return float("inf")
        try:
            q_f = float(q)
            p_f = float(p)
        except (TypeError, ValueError):
            return float("inf")
        if not (math.isfinite(q_f) and math.isfinite(p_f)) or not (0.0 <= q_f <= 1.0) or not (0.0 <= p_f <= 1.0):
            return float("inf")
        if q_f == p_f:
            return 0.0
        if p_f <= 0.0:
            return float("inf") if q_f > 0.0 else 0.0
        if p_f >= 1.0:
            return float("inf") if q_f < 1.0 else 0.0
        out = 0.0
        if q_f > 0.0:
            out += q_f * math.log(q_f / p_f)
        if q_f < 1.0:
            out += (1.0 - q_f) * (math.log1p(-q_f) - math.log1p(-p_f))
        return max(0.0, out)

    @staticmethod
    def _binary_kl_log_tail(q: float, u_log1m_p: float) -> float:
        """Evaluate kl(q || p) parameterized by u = ln(1 - p) to avoid cancellation near p -> 1."""
        if u_log1m_p <= -745.0:
            return float("inf") if q < 1.0 else 0.0
        t = math.exp(u_log1m_p)
        out = 0.0
        if q > 0.0:
            out += q * (math.log(q) - math.log1p(-t))
        if q < 1.0:
            out += (1.0 - q) * (math.log1p(-q) - u_log1m_p)
        return max(0.0, out)

    @classmethod
    def _invert_binary_kl_with_tail(
        cls,
        empirical_risk: float,
        eps: float,
        *,
        tol: float = 1e-10,
    ) -> Tuple[float, float]:
        if isinstance(empirical_risk, bool) or isinstance(eps, bool) or isinstance(tol, bool):
            return 1.0, 0.0
        try:
            q_raw = float(empirical_risk)
            eps_raw = float(eps)
            tol_raw = float(tol)
        except (TypeError, ValueError):
            return 1.0, 0.0
        if (
            not (math.isfinite(q_raw) and math.isfinite(eps_raw) and math.isfinite(tol_raw))
            or not (0.0 <= q_raw <= 1.0)
            or eps_raw < 0.0
            or tol_raw <= 0.0
        ):
            return 1.0, 0.0
        if eps_raw == 0.0 or q_raw >= 1.0:
            p0 = min(1.0, max(0.0, q_raw))
            u0 = math.log1p(-p0) if p0 < 1.0 else float("-inf")
            return p0, u0

        u_hi = math.log1p(-q_raw)  # p = q => kl = 0 <= eps
        u_lo = -720.0
        while u_lo > -1e6 and cls._binary_kl_log_tail(q_raw, u_lo) <= eps_raw:
            u_lo *= 2.0
        if cls._binary_kl_log_tail(q_raw, u_lo) <= eps_raw:
            return 1.0, float("-inf")

        for _ in range(110):
            u_mid = 0.5 * (u_lo + u_hi)
            if cls._binary_kl_log_tail(q_raw, u_mid) <= eps_raw:
                u_hi = u_mid
            else:
                u_lo = u_mid
            if abs(u_hi - u_lo) <= 1e-15 * max(1.0, abs(u_hi)):
                break

        u_res = abs(cls._binary_kl_log_tail(q_raw, u_hi) - eps_raw)
        if u_hi <= -53.0:
            return 1.0, u_res
        p_est = min(1.0, max(q_raw, 1.0 - math.exp(u_hi)))
        cands = [p_est, math.nextafter(p_est, 1.0), math.nextafter(p_est, 0.0)]
        valid_cands = [c for c in cands if q_raw <= c < 1.0]
        if valid_cands:
            best_p = min(valid_cands, key=lambda cp: abs(cls.binary_kl(q_raw, cp) - eps_raw))
            return best_p, u_res
        return p_est, u_res

    @classmethod
    def invert_binary_kl(cls, empirical_risk: float, eps: float, *, tol: float = 1e-10) -> float:
        """Return sup { p in [q, 1] : kl(q || p) <= eps } via log-tail bisection (fails conservatively at 1.0)."""
        p_est, _u_res = cls._invert_binary_kl_with_tail(empirical_risk, eps, tol=tol)
        return p_est

    @staticmethod
    def catoni_bound(*, empirical_risk: float, kl_complexity: float, n_samples: int, delta: float = 0.05) -> float:
        """Optimize Catoni Theorem 1.2.8 union-bounded exponential bound over a geometric c > 0 grid."""
        if any(isinstance(v, bool) for v in (empirical_risk, kl_complexity, n_samples, delta)):
            return 1.0
        try:
            q = float(empirical_risk)
            kl_qp = float(kl_complexity)
            d = float(delta)
            n = int(n_samples)
        except (TypeError, ValueError, OverflowError):
            return 1.0
        if isinstance(n_samples, float) and (not math.isfinite(n_samples) or not n_samples.is_integer()):
            return 1.0
        if (
            n < 1
            or not (math.isfinite(q) and 0.0 <= q <= 1.0)
            or not (math.isfinite(kl_qp) and kl_qp >= 0.0)
            or not (math.isfinite(d) and 0.0 < d < 1.0)
        ):
            return 1.0

        c_grid = [0.02 * (1.14 ** step) for step in range(60)]  # spans [0.02, 45.7]
        comp = (kl_qp + math.log(float(len(c_grid)) / d)) / float(n)
        best = 1.0
        for c in c_grid:
            denom = -math.expm1(-c)
            if denom <= 1e-15:
                continue
            val = -math.expm1(-(c * q + comp)) / denom
            if val < best:
                best = val
        return max(q, min(1.0, best))

    @classmethod
    def audit_w1_dr(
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
        """Compute W1-DR-PAC-Bayes kl^-1 bound with Catoni comparison and log-tail residual check."""
        t0 = time.perf_counter()

        def _fail(reason: str) -> Dict[str, Any]:
            return {
                "valid": False,
                "certified": False,
                "pac_bayes_kl_inv_bound": 1.0,
                "mcallester_bound": 1.0,
                "catoni_bound": 1.0,
                "wasserstein_shift_penalty": 0.0,
                "wasserstein_dr_bound": 1.0,
                "bound": 1.0,
                "kl_inversion_residual": 1.0,
                "reason": reason,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if any(
            isinstance(v, bool)
            for v in (empirical_risk, kl_complexity, n_samples, delta, max_bound, sw1_distance, lipschitz_constant)
        ):
            return _fail("boolean_pac_bayes_parameter")
        if isinstance(n_samples, float) and (not math.isfinite(n_samples) or not n_samples.is_integer()):
            return _fail("non_integer_n_samples")
        try:
            q = float(empirical_risk)
            kl_qp = float(kl_complexity)
            n = int(n_samples)
            d = float(delta)
            max_b = float(max_bound)
            sw1 = float(sw1_distance)
            l_lip = float(lipschitz_constant)
        except (TypeError, ValueError, OverflowError):
            return _fail("malformed_pac_bayes_parameter")

        base = cls.audit(
            empirical_risk=q,
            kl_complexity=kl_qp,
            n_samples=n,
            delta=d,
            max_bound=max_b,
            sw1_distance=sw1,
            lipschitz_constant=l_lip,
        )
        if not base.get("valid"):
            out = dict(base)
            out["catoni_bound"] = 1.0
            out["kl_inversion_residual"] = 1.0
            out["is_authorization_grant"] = False
            return out

        seeger_eps = (kl_qp + math.log((2.0 * math.sqrt(float(n))) / d)) / float(n)
        raw_kl_inv, tail_resid = cls._invert_binary_kl_with_tail(q, seeger_eps, tol=1e-12)
        p_resid = tail_resid if raw_kl_inv >= 1.0 - 1e-10 else abs(cls.binary_kl(q, raw_kl_inv) - seeger_eps)
        kl_resid = max(tail_resid, p_resid)
        catoni_b = cls.catoni_bound(empirical_risk=q, kl_complexity=kl_qp, n_samples=n, delta=d)

        dr_pen = l_lip * sw1
        dr_bound = min(1.0, raw_kl_inv + dr_pen)
        certified = dr_bound <= max_b

        out = dict(base)
        out["pac_bayes_kl_inv_bound"] = round(raw_kl_inv, 11)
        out["wasserstein_dr_bound"] = round(dr_bound, 9)
        out["bound"] = round(dr_bound, 9)
        out["certified"] = certified
        out["catoni_bound"] = round(catoni_b, 9)
        out["kl_inversion_residual"] = kl_resid
        out["kl_inversion_tail_residual"] = tail_resid
        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return out


class ConformalRiskController:
    """Distribution-Free Conformal Risk Control (CRC) for monotone bounded losses L_i(lam) in [0, B]."""

    @staticmethod
    def _parse_finite_seq(values: Any) -> Optional[List[float]]:
        if not isinstance(values, (list, tuple)):
            try:
                iter(values)
            except TypeError:
                return None
            if isinstance(values, (str, bytes, bytearray, Mapping)):
                return None
        out: List[float] = []
        for x in values:
            if isinstance(x, bool):
                return None
            try:
                fv = float(x)
            except (TypeError, ValueError):
                return None
            if not math.isfinite(fv):
                return None
            out.append(fv)
        return out

    @staticmethod
    def calibrate_lambda(
        *,
        lambdas: Sequence[float],
        calibration_losses: Sequence[Sequence[float]],
        alpha: float = 0.15,
        loss_bound: float = 1.0,
        require_monotone: bool = True,
    ) -> Dict[str, Any]:
        """Select smallest threshold lambda guaranteeing E[L_{n+1}(lam_hat)] <= alpha under exchangeability."""
        t0 = time.perf_counter()
        if (
            isinstance(lambdas, (str, bytes, bytearray, Mapping))
            or isinstance(calibration_losses, (str, bytes, bytearray, Mapping))
            or not isinstance(require_monotone, bool)
            or isinstance(alpha, bool)
            or isinstance(loss_bound, bool)
        ):
            return {
                "certified": False,
                "abstain": True,
                "reason": "malformed_crc_parameters",
                "is_authorization_grant": False,
            }
        try:
            lam_items = list(lambdas)
            cal_rows = list(calibration_losses)
            if any(isinstance(x, bool) for x in lam_items):
                raise ValueError("bool_in_lambdas")
            lam_list = [float(x) for x in lam_items]
            alpha_f = float(alpha)
            b_f = float(loss_bound)
        except (TypeError, ValueError):
            return {
                "certified": False,
                "abstain": True,
                "reason": "malformed_crc_parameters",
                "is_authorization_grant": False,
            }

        if (
            not lam_list
            or not cal_rows
            or any(not math.isfinite(x) for x in lam_list)
            or not math.isfinite(b_f)
            or b_f <= 0.0
            or not math.isfinite(alpha_f)
            or not (0.0 < alpha_f <= b_f)
        ):
            return {
                "certified": False,
                "abstain": True,
                "reason": "invalid_crc_inputs_or_alpha",
                "is_authorization_grant": False,
            }

        if len(set(lam_list)) != len(lam_list):
            return {
                "certified": False,
                "abstain": True,
                "reason": "duplicate_lambda_grid_values",
                "is_authorization_grant": False,
            }

        m = len(lam_list)
        n = len(cal_rows)
        order = sorted(range(m), key=lambda idx: lam_list[idx])
        sorted_lams = [lam_list[idx] for idx in order]

        col_sums = [0.0] * m
        for i, row in enumerate(cal_rows):
            if not isinstance(row, (list, tuple)) or len(row) != m:
                return {
                    "certified": False,
                    "abstain": True,
                    "reason": f"mismatched_loss_row:{i}",
                    "is_authorization_grant": False,
                }
            prev_v: Optional[float] = None
            for k, orig_idx in enumerate(order):
                raw_v = row[orig_idx]
                if isinstance(raw_v, bool):
                    return {
                        "certified": False,
                        "abstain": True,
                        "reason": f"non_numeric_loss:{i}",
                        "is_authorization_grant": False,
                    }
                try:
                    val = float(raw_v)
                except (TypeError, ValueError):
                    return {
                        "certified": False,
                        "abstain": True,
                        "reason": f"non_numeric_loss:{i}",
                        "is_authorization_grant": False,
                    }
                if not math.isfinite(val) or val < 0.0 or val > b_f:
                    return {
                        "certified": False,
                        "abstain": True,
                        "reason": f"out_of_bounds_loss:{i}",
                        "is_authorization_grant": False,
                    }
                if require_monotone and prev_v is not None and val > prev_v + 1e-12:
                    return {
                        "certified": False,
                        "abstain": True,
                        "reason": "non_monotone_calibration_losses",
                        "is_authorization_grant": False,
                    }
                prev_v = val
                col_sums[k] += val

        min_possible = b_f / float(n + 1)
        if min_possible > alpha_f:
            return {
                "certified": False,
                "abstain": True,
                "reason": "underpowered_finite_sample_crc_cap",
                "selected_lambda": sorted_lams[-1],
                "finite_sample_bound": round(min_possible, 9),
                "n_samples": n,
                "loss_bound": b_f,
                "alpha": alpha_f,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        curve: List[Dict[str, float]] = []
        selected_lam: Optional[float] = None
        selected_bound = float("inf")
        selected_emp = float("inf")

        for k, lam in enumerate(sorted_lams):
            emp_r = col_sums[k] / float(n)
            crc_u = (col_sums[k] + b_f) / float(n + 1)
            curve.append(
                {
                    "lambda": lam,
                    "empirical_risk": round(emp_r, 9),
                    "crc_upper_bound": round(crc_u, 9),
                }
            )
            if selected_lam is None and crc_u <= alpha_f:
                selected_lam = lam
                selected_bound = crc_u
                selected_emp = emp_r

        if selected_lam is None:
            return {
                "certified": False,
                "abstain": True,
                "reason": "no_feasible_lambda_under_alpha",
                "selected_lambda": sorted_lams[-1],
                "finite_sample_bound": round(curve[-1]["crc_upper_bound"], 9),
                "empirical_risk": round(curve[-1]["empirical_risk"], 9),
                "risk_curve": curve,
                "n_samples": n,
                "alpha": alpha_f,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        return {
            "certified": True,
            "abstain": False,
            "selected_lambda": selected_lam,
            "empirical_risk": round(selected_emp, 9),
            "finite_sample_bound": round(selected_bound, 9),
            "risk_curve": curve,
            "n_samples": n,
            "alpha": alpha_f,
            "loss_bound": b_f,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    @classmethod
    def calibrate_split_intervals(
        cls,
        *,
        y_cal: Sequence[float],
        y_hat_cal: Sequence[float],
        y_hat_test: Optional[Sequence[float]] = None,
        alpha: float = 0.10,
        scale_cal: Optional[Sequence[float]] = None,
        scale_test: Optional[Sequence[float]] = None,
    ) -> Dict[str, Any]:
        if isinstance(alpha, bool):
            return {
                "calibrated": False,
                "finite_sample_guaranteed": False,
                "conformal_quantile": float("inf"),
                "intervals": [],
                "reason": "invalid_conformal_alpha",
                "is_authorization_grant": False,
            }
        try:
            alpha_f = float(alpha)
        except (TypeError, ValueError):
            alpha_f = float("nan")
        if not math.isfinite(alpha_f) or not (0.0 < alpha_f < 1.0):
            return {
                "calibrated": False,
                "finite_sample_guaranteed": False,
                "conformal_quantile": float("inf"),
                "intervals": [],
                "reason": "invalid_conformal_alpha",
                "is_authorization_grant": False,
            }

        yc = cls._parse_finite_seq(y_cal)
        yhc = cls._parse_finite_seq(y_hat_cal)
        if yc is None or yhc is None or len(yc) < 2 or len(yc) != len(yhc):
            return {
                "calibrated": False,
                "finite_sample_guaranteed": False,
                "conformal_quantile": float("inf"),
                "intervals": [],
                "reason": "invalid_or_nonfinite_calibration_arrays",
                "is_authorization_grant": False,
            }

        sc_cal: Optional[List[float]] = None
        if scale_cal is not None:
            sc_cal = cls._parse_finite_seq(scale_cal)
            if sc_cal is None or len(sc_cal) != len(yc) or any(v <= 0.0 for v in sc_cal):
                return {
                    "calibrated": False,
                    "finite_sample_guaranteed": False,
                    "conformal_quantile": float("inf"),
                    "intervals": [],
                    "reason": "invalid_or_nonfinite_scale_cal",
                    "is_authorization_grant": False,
                }

        yht: Optional[List[float]] = None
        if y_hat_test is not None:
            yht = cls._parse_finite_seq(y_hat_test)
            if yht is None:
                return {
                    "calibrated": False,
                    "finite_sample_guaranteed": False,
                    "conformal_quantile": float("inf"),
                    "intervals": [],
                    "reason": "invalid_or_nonfinite_y_hat_test",
                    "is_authorization_grant": False,
                }

        sc_test: Optional[List[float]] = None
        if scale_test is not None:
            sc_test = cls._parse_finite_seq(scale_test)
            if sc_test is None or yht is None or len(sc_test) != len(yht) or any(v <= 0.0 for v in sc_test):
                return {
                    "calibrated": False,
                    "finite_sample_guaranteed": False,
                    "conformal_quantile": float("inf"),
                    "intervals": [],
                    "reason": "invalid_or_nonfinite_scale_test",
                    "is_authorization_grant": False,
                }

        cal = SplitConformalCalibrator()
        cal_res = cal.calibrate(yc, yhc, alpha=alpha_f, scale_cal=sc_cal)
        preds = cal.predict_intervals(yht, scales=sc_test) if yht is not None else []
        out = dict(cal_res)
        out["intervals"] = preds
        out["is_authorization_grant"] = False
        return out


class AdaptiveHedgeSkillPromoter(CertifiedSkillPromoter):
    """Anytime Multiplicative-Weights Hedge Regret Router + Verified-Only Fisher EWC Gate."""

    def __init__(
        self,
        *,
        expert_names: Sequence[str] = ("spectral_mcts", "causal_probe", "formal_cegis", "premortem_game"),
        feature_dim: int = 4,
    ) -> None:
        super().__init__(feature_dim=feature_dim)
        names = [str(n).strip() for n in expert_names if str(n).strip()]
        uniq = list(dict.fromkeys(names))
        if not uniq:
            raise ValueError("expert_names must contain at least one non-empty expert identifier")
        self.expert_names: Tuple[str, ...] = tuple(uniq)
        k = float(len(self.expert_names))
        self.weights: Dict[str, float] = {n: 1.0 / k for n in self.expert_names}
        self._log_weights: Dict[str, float] = {n: 0.0 for n in self.expert_names}
        self.cum_losses: Dict[str, float] = {n: 0.0 for n in self.expert_names}
        self.cum_hedge_loss: float = 0.0
        self.round_idx: int = 0

    def update_hedge(self, *, losses: Dict[str, float], verified: bool) -> Dict[str, Any]:
        """Update anytime FTRL Hedge weights strictly when verified is True; reject unverified updates fail-closed."""
        t0 = time.perf_counter()
        if verified is not True:
            return {
                "updated": False,
                "reason": "unverified_outcome_rejected",
                "weights": dict(self.weights),
                "round": self.round_idx,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if not isinstance(losses, Mapping):
            return {
                "updated": False,
                "reason": "invalid_losses_mapping",
                "weights": dict(self.weights),
                "round": self.round_idx,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        parsed: Dict[str, float] = {}
        for name in self.expert_names:
            if name not in losses:
                return {
                    "updated": False,
                    "reason": f"missing_expert_loss:{name}",
                    "weights": dict(self.weights),
                    "round": self.round_idx,
                    "is_authorization_grant": False,
                }
            raw_val = losses[name]
            if isinstance(raw_val, bool):
                return {
                    "updated": False,
                    "reason": f"non_numeric_expert_loss:{name}",
                    "weights": dict(self.weights),
                    "round": self.round_idx,
                    "is_authorization_grant": False,
                }
            try:
                lv = float(raw_val)
            except (TypeError, ValueError):
                return {
                    "updated": False,
                    "reason": f"non_numeric_expert_loss:{name}",
                    "weights": dict(self.weights),
                    "round": self.round_idx,
                    "is_authorization_grant": False,
                }
            if not math.isfinite(lv) or lv < 0.0 or lv > 1.0:
                return {
                    "updated": False,
                    "reason": f"out_of_range_loss:{name}",
                    "weights": dict(self.weights),
                    "round": self.round_idx,
                    "is_authorization_grant": False,
                }
            parsed[name] = lv

        self.round_idx += 1
        k_len = len(self.expert_names)
        ln_k = math.log(float(max(2, k_len)))
        eta_t = math.sqrt((2.0 * ln_k) / float(self.round_idx)) if k_len > 1 else 0.0

        round_loss = sum(self.weights[n] * parsed[n] for n in self.expert_names)
        self.cum_hedge_loss += round_loss
        for n in self.expert_names:
            self.cum_losses[n] += parsed[n]
            # Exact Anytime FTRL Hedge: scale total cumulative loss by current eta_t
            self._log_weights[n] = -eta_t * self.cum_losses[n]

        max_lw = max(self._log_weights.values())
        shifted_lw = {n: self._log_weights[n] - max_lw for n in self.expert_names}
        unnorm = {n: math.exp(max(-700.0, v)) for n, v in shifted_lw.items()}
        z = sum(unnorm.values()) or 1.0
        self.weights = {n: unnorm[n] / z for n in self.expert_names}

        best_expert = min(self.expert_names, key=lambda n: (self.cum_losses[n], n))
        best_cum_loss = self.cum_losses[best_expert]
        regret = self.cum_hedge_loss - best_cum_loss
        envelope = (math.sqrt(2.0 * float(self.round_idx) * ln_k) + math.sqrt(ln_k / 8.0)) if k_len > 1 else 0.0
        top_expert = max(self.expert_names, key=lambda n: (self.weights[n], n))

        return {
            "updated": True,
            "round": self.round_idx,
            "eta_t": round(eta_t, 9),
            "weights": {n: round(self.weights[n], 9) for n in self.expert_names},
            "selected_expert": top_expert,
            "best_hindsight_expert": best_expert,
            "external_regret": round(regret, 9),
            "theoretical_regret_envelope": round(envelope, 9),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def evaluate_and_promote_verified(
        self,
        *,
        verified: bool,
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
        """Fail-closed skill & Fisher-EWC gate requiring verified is True alongside formal + PAC-Bayes + W1 + OPE."""
        if verified is not True or formal_verified is not True:
            reasons: List[str] = []
            if verified is not True:
                reasons.append("unverified_outcome_rejected")
            if formal_verified is not True:
                reasons.append("formal_verification_failed")
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": reasons,
                "ewc_update": None,
                "conformal_calibration": None,
                "is_authorization_grant": False,
            }

        if not isinstance(shift_spec, Mapping) or not isinstance(pac_bayes_spec, Mapping):
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": ["malformed_promotion_spec"],
                "ewc_update": None,
                "conformal_calibration": None,
                "is_authorization_grant": False,
            }

        try:
            sw_res = TopoWassersteinShiftDetector.detect_shift_certified(**dict(shift_spec))
        except (TypeError, ValueError, KeyError, IndexError, ArithmeticError, AttributeError) as exc:
            sw_res = {"valid": False, "ood_blocked": True, "reason": f"malformed_shift_spec:{type(exc).__name__}", "is_authorization_grant": False}

        pb_args = dict(pac_bayes_spec)
        if sw_res.get("valid") and "sliced_wasserstein_1" in sw_res:
            try:
                measured_sw1 = float(sw_res["sliced_wasserstein_1"])
                if "sw1_distance" in pb_args:
                    caller_sw1 = float(pb_args["sw1_distance"])
                    if isinstance(pb_args["sw1_distance"], bool) or not math.isfinite(caller_sw1) or caller_sw1 < 0.0:
                        pb_args["sw1_distance"] = -1.0
                    else:
                        pb_args["sw1_distance"] = max(caller_sw1, measured_sw1)
                else:
                    pb_args["sw1_distance"] = measured_sw1
            except (TypeError, ValueError):
                pb_args["sw1_distance"] = -1.0

        try:
            pb_res = TopoPACBayesAuditor.audit_w1_dr(**pb_args)
        except (TypeError, ValueError, KeyError, IndexError, ArithmeticError, AttributeError) as exc:
            pb_res = {"valid": False, "certified": False, "reason": f"malformed_pac_bayes_spec:{type(exc).__name__}", "is_authorization_grant": False}

        pre_blocks: List[str] = []
        if not sw_res.get("valid", False) or sw_res.get("ood_blocked", True):
            pre_blocks.append("wasserstein_ood_shift_blocked")
        if not pb_res.get("valid", False) or not pb_res.get("certified", False):
            pre_blocks.append("pac_bayes_bound_exceeded")
        if pre_blocks:
            return {
                "promoted": False,
                "verdict": "PROMOTION_BLOCKED",
                "block_reasons": pre_blocks,
                "wasserstein_shift": sw_res,
                "pac_bayes_audit": pb_res,
                "ewc_update": None,
                "conformal_calibration": None,
                "hedge_weights": {n: round(self.weights[n], 9) for n in self.expert_names},
                "is_authorization_grant": False,
            }

        res = dict(
            self.evaluate_and_promote(
                formal_verified=True,
                pac_bayes_spec=pb_args,
                shift_spec=dict(shift_spec),
                logged_decisions=logged_decisions,
                paired_deltas=paired_deltas,
                y_cal=y_cal,
                y_hat_cal=y_hat_cal,
                ewc_X=ewc_X,
                ewc_y=ewc_y,
                min_ess=min_ess,
                min_adoption_samples=min_adoption_samples,
            )
        )
        res["wasserstein_shift"] = sw_res
        res["pac_bayes_audit"] = pb_res
        res["hedge_weights"] = {n: round(self.weights[n], 9) for n in self.expert_names}
        res["is_authorization_grant"] = False
        return res


__all__ = [
    "AdaptiveHedgeSkillPromoter",
    "CertifiedSkillPromoter",
    "ConformalRiskController",
    "PACBayesGeneralizationAuditor",
    "TopoPACBayesAuditor",
    "TopoWassersteinShiftDetector",
    "WassersteinShiftDetector",
]
