"""APEX V35 CHRONOS-COMPRESS: Zero-Loss Pin Guard, Auto-Rollback & Lift Certifier.

Implements:
  - T-13: LosslessPinGuard (100% catch rate on dropped assertions/ddmin/ABI/security/diffs)
  - T-14: AdaptiveRollbackController (progressive Tier-1 -> Tier-0 expansion & fallback)
  - T-15: CompressionLiftCertifier (Effective Tokens per Verified Fix & paired stats)
  - T-16: OvercompressionGate (statistical calibration vetoing accuracy-degrading ratios)

Reuses V34 ArenaStatisticalCertifier and V35 Tier-0..4 RepresentationLadder & C_eff.
Pure Python stdlib only; is_authorization_grant = False everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Dict, List, Sequence, Tuple

from omega.v35_ast_skeleton_slicer import (
    RepresentationArtifact,
    RepresentationLadder,
    TIER_0_EXACT,
)
from omega.v35_cache_layout_compiler import (
    _require_finite_float,
    _require_non_neg_int,
    canonical_sha256,
    estimate_tokens,
)


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else obj
    if isinstance(obj, dict):
        return {k: ("<inf>" if False else _json_safe(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(x) for x in obj]
    return obj


@dataclass(frozen=True)
class PinnedProofArtifact:
    """Critical invariant/proof/diff item that MUST survive compression losslessly."""

    pin_id: str
    kind: str  # failing_assertion | ddmin_counterexample | abi_contract | security_invariant | unified_diff
    content: str
    weight: float = 1.0
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class PinAuditResult:
    """Result of LosslessPinGuard fidelity inspection."""

    passed: bool
    pin_count: int
    retained_count: int
    pin_recall: float
    risk_drop: float
    dropped_pin_ids: Tuple[str, ...]
    dropped_details: Tuple[Dict[str, str], ...]
    action: str
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "pin_count": self.pin_count,
            "retained_count": self.retained_count,
            "pin_recall": round(self.pin_recall, 6),
            "risk_drop": round(self.risk_drop, 6),
            "dropped_pin_ids": list(self.dropped_pin_ids),
            "dropped_details": [dict(d) for d in self.dropped_details],
            "action": self.action,
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class RollbackStepResult:
    """Result of progressive Tier-1 -> Tier-0 context escalation & fallback."""

    status: str  # ALREADY_CLEAN | ESCALATED_TO_TIER0 | FULL_UNCOMPRESSED_FALLBACK
    escalation_step: int
    escalated_artifact_ids: Tuple[str, ...]
    restored_pin_ids: Tuple[str, ...]
    rendered_text: str
    post_escalation_audit: PinAuditResult
    used_full_fallback: bool
    tokens_after_rollback: int
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "escalation_step": self.escalation_step,
            "escalated_artifact_ids": list(self.escalated_artifact_ids),
            "restored_pin_ids": list(self.restored_pin_ids),
            "used_full_fallback": self.used_full_fallback,
            "tokens_after_rollback": self.tokens_after_rollback,
            "post_escalation_audit": self.post_escalation_audit.to_dict(),
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class CompressionTrialOutcome:
    """Single paired benchmark trial comparing baseline vs V35 compressed pipeline."""

    trial_id: str
    baseline_passed: bool
    compressed_passed: bool
    baseline_c_eff: float
    compressed_c_eff: float
    baseline_tokens: int
    compressed_tokens: int
    compression_ratio: float
    risk_drop: float = 0.0
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class CompressionLiftReport:
    """Statistical certification of Effective Tokens per Verified Fix & paired uplift."""

    certified: bool
    reason: str
    trial_count: int
    baseline_pass_rate: float
    compressed_pass_rate: float
    baseline_etpf: float
    compressed_etpf: float
    etpf_reduction_ratio: float
    mean_c_eff_saved: float
    paired_bootstrap_ci: Dict[str, Any]
    wilcoxon_c_eff: Dict[str, Any]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return _json_safe(
            {
                "certified": self.certified,
                "reason": self.reason,
                "trial_count": self.trial_count,
                "baseline_pass_rate": round(self.baseline_pass_rate, 6),
                "compressed_pass_rate": round(self.compressed_pass_rate, 6),
                "baseline_etpf": None if not math.isfinite(self.baseline_etpf) else round(self.baseline_etpf, 4),
                "compressed_etpf": None if not math.isfinite(self.compressed_etpf) else round(self.compressed_etpf, 4),
                "etpf_reduction_ratio": 0.0 if not math.isfinite(self.etpf_reduction_ratio) else round(self.etpf_reduction_ratio, 6),
                "mean_c_eff_saved": None if not math.isfinite(self.mean_c_eff_saved) else round(self.mean_c_eff_saved, 4),
                "paired_bootstrap_ci": dict(self.paired_bootstrap_ci),
                "wilcoxon_c_eff": dict(self.wilcoxon_c_eff),
                "is_authorization_grant": False,
            }
        )


@dataclass(frozen=True)
class CalibrationDecision:
    """Anti-overcompression gate verdict clamping unsafe compression targets."""

    admitted: bool
    recommended_action: str  # ADMIT | RAISE_BUDGET_ANTI_OVERCOMPRESSION | ABSTAIN_UNDERPOWERED
    safe_min_keep_ratio: float
    proposed_keep_ratio: float
    adjusted_keep_ratio: float
    adjusted_token_budget: int
    baseline_pass_rate: float
    compressed_pass_rate: float
    upper_drop_bound: float
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "admitted": self.admitted,
            "recommended_action": self.recommended_action,
            "safe_min_keep_ratio": round(self.safe_min_keep_ratio, 6),
            "proposed_keep_ratio": round(self.proposed_keep_ratio, 6),
            "adjusted_keep_ratio": round(self.adjusted_keep_ratio, 6),
            "adjusted_token_budget": self.adjusted_token_budget,
            "baseline_pass_rate": round(self.baseline_pass_rate, 6),
            "compressed_pass_rate": round(self.compressed_pass_rate, 6),
            "upper_drop_bound": round(self.upper_drop_bound, 6),
            "is_authorization_grant": False,
        }


def _normalize_lines(text: str, *, preserve_single_space: bool = False) -> List[str]:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = norm.splitlines()
    lines = [ln if (preserve_single_space and ln == " ") else ln.rstrip() for ln in raw_lines]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return lines


_ABI_LINE_SUFFIX_RE = re.compile(r"\s+#\s*L\d+(?:-\d+)?(?:\s+abi=[0-9a-f]+)?\s*$")


def _strip_abi_line_suffix(line: str, target_stripped: str) -> str:
    if line.startswith(target_stripped):
        tail = line[len(target_stripped):]
        if _ABI_LINE_SUFFIX_RE.fullmatch(tail):
            return target_stripped
    return line


def _pin_line_present(item: PinnedProofArtifact, bundle_lines: List[str]) -> bool:
    is_diff = item.kind.strip().lower() == "unified_diff"
    pin_lines = _normalize_lines(item.content, preserve_single_space=is_diff)
    if not pin_lines:
        return False
    m = len(pin_lines)
    if m > len(bundle_lines):
        return False

    if is_diff:
        # Strict contiguous ordered full-line match for unified diffs (no unordered bag escape)
        return any(bundle_lines[i : i + m] == pin_lines for i in range(len(bundle_lines) - m + 1))

    is_abi = item.kind.strip().lower() == "abi_contract"
    if m > 1:
        if any(bundle_lines[i : i + m] == pin_lines for i in range(len(bundle_lines) - m + 1)):
            return True
        # Allow uniform indentation shift across a multi-line block AND optional '# L...' ABI suffix on signature lines,
        # while strictly rejecting relative dedent/indent structural changes between lines.
        p_indents = [len(ln) - len(ln.lstrip(" \t")) for ln in pin_lines]
        for start in range(len(bundle_lines) - m + 1):
            window = bundle_lines[start : start + m]
            b0 = window[0]
            p0 = pin_lines[0]
            b0_core = _strip_abi_line_suffix(b0, p0.lstrip()) if is_abi else b0
            if not is_abi and b0_core.lstrip() != p0.lstrip():
                continue
            b_ind0 = len(b0) - len(b0.lstrip(" \t"))
            shift = b_ind0 - p_indents[0]
            matched = True
            for k in range(m):
                b_k = window[k]
                p_k = pin_lines[k]
                if not p_k:
                    if b_k != "":
                        matched = False
                        break
                    continue
                b_k_ind = len(b_k) - len(b_k.lstrip(" \t"))
                if b_k_ind - p_indents[k] != shift:
                    matched = False
                    break
                b_k_body = b_k[b_k_ind:]
                p_k_body = p_k[p_indents[k]:]
                if is_abi:
                    b_k_body = _strip_abi_line_suffix(b_k_body, p_k_body)
                if b_k_body != p_k_body:
                    matched = False
                    break
            if matched:
                return True
        return False

    target = pin_lines[0]
    target_l = target.lstrip()
    for b_ln in bundle_lines:
        if b_ln == target or b_ln.lstrip() == target_l:
            return True
        if is_abi:
            # Allow ASTSkeletonSlicer line-span trailing metadata '# L14-28' after exact signature ':'
            b_lst = b_ln.lstrip()
            if _strip_abi_line_suffix(b_lst, target_l) == target_l:
                return True
    return False


class LosslessPinGuard:
    """Verifies Zero-Loss retention of pinned assertions, ddmin inputs, ABIs, security guards & diffs."""

    def audit_compression(
        self,
        pinned_items: Sequence[PinnedProofArtifact],
        compressed_text: str,
    ) -> PinAuditResult:
        if not pinned_items:
            return PinAuditResult(
                passed=True,
                pin_count=0,
                retained_count=0,
                pin_recall=1.0,
                risk_drop=0.0,
                dropped_pin_ids=(),
                dropped_details=(),
                action="PASS_NO_PINS",
                is_authorization_grant=False,
            )

        bundle_lines = _normalize_lines(compressed_text, preserve_single_space=True)
        dropped_ids: List[str] = []
        dropped_details: List[Dict[str, str]] = []
        risk_drop = 0.0
        retained = 0

        for item in pinned_items:
            w = _require_finite_float(f"pin_weight[{item.pin_id}]", item.weight)
            if w <= 0.0:
                raise ValueError(f"invalid_pin_weight:{item.pin_id}")
            pin_lines = _normalize_lines(item.content, preserve_single_space=(item.kind.strip().lower() == "unified_diff"))
            if not pin_lines:
                raise ValueError(f"empty_pin_content:{item.pin_id}")

            present = _pin_line_present(item, bundle_lines)
            if present:
                retained += 1
            else:
                dropped_ids.append(item.pin_id)
                dropped_details.append(
                    {
                        "pin_id": item.pin_id,
                        "kind": item.kind,
                        "missing_digest": canonical_sha256("\n".join(pin_lines))[:16],
                    }
                )
                risk_drop += w

        total = len(pinned_items)
        recall = retained / float(total)
        passed = (len(dropped_ids) == 0) and (risk_drop == 0.0)
        return PinAuditResult(
            passed=passed,
            pin_count=total,
            retained_count=retained,
            pin_recall=recall,
            risk_drop=round(risk_drop, 6),
            dropped_pin_ids=tuple(dropped_ids),
            dropped_details=tuple(dropped_details),
            action="PASS_LOSSLESS_PINS" if passed else "FAIL_PIN_DROPPED_ROLLBACK",
            is_authorization_grant=False,
        )


class AdaptiveRollbackController:
    """Handles progressive Tier-1 -> Tier-0 escalation & full uncompressed fallback on fidelity drops."""

    def __init__(self, max_escalations: int = 2) -> None:
        self.max_escalations = _require_non_neg_int("max_escalations", max_escalations)
        self.guard = LosslessPinGuard()
        self.ladder = RepresentationLadder()

    def _fallback_with_pins(
        self,
        *,
        pinned_items: Sequence[PinnedProofArtifact],
        artifacts: Sequence[RepresentationArtifact],
        baseline_text: str,
        escalation_step: int,
        pre_dropped: Tuple[str, ...],
        escalated_ids: Sequence[str],
    ) -> RollbackStepResult:
        fb_text = baseline_text
        fb_audit = self.guard.audit_compression(pinned_items, fb_text)
        restored = list(pre_dropped)
        if not fb_audit.passed:
            # Handle even duplicate pin_ids cleanly without dict overwrite
            missing_set = set(fb_audit.dropped_pin_ids)
            extras = [p.content for p in pinned_items if p.pin_id in missing_set]
            for pid in fb_audit.dropped_pin_ids:
                if pid not in restored:
                    restored.append(pid)
            if extras:
                fb_text = "\n\n".join(([fb_text] if fb_text else []) + extras)
                fb_audit = self.guard.audit_compression(pinned_items, fb_text)
        return RollbackStepResult(
            status="FULL_UNCOMPRESSED_FALLBACK",
            escalation_step=escalation_step + 1,
            escalated_artifact_ids=tuple(escalated_ids),
            restored_pin_ids=tuple(restored),
            rendered_text=fb_text,
            post_escalation_audit=fb_audit,
            used_full_fallback=True,
            tokens_after_rollback=estimate_tokens(fb_text),
            is_authorization_grant=False,
        )

    def recover(
        self,
        *,
        pinned_items: Sequence[PinnedProofArtifact],
        artifacts: Sequence[RepresentationArtifact],
        compressed_text: str,
        uncompressed_baseline: str,
        fidelity_passed: bool = True,
        hinted_artifact_ids: Sequence[str] = (),
        escalation_step: int = 0,
    ) -> RollbackStepResult:
        step_i = _require_non_neg_int("escalation_step", escalation_step)

        pre_audit = self.guard.audit_compression(pinned_items, compressed_text)
        if pre_audit.passed and fidelity_passed:
            return RollbackStepResult(
                status="ALREADY_CLEAN",
                escalation_step=step_i,
                escalated_artifact_ids=(),
                restored_pin_ids=(),
                rendered_text=compressed_text,
                post_escalation_audit=pre_audit,
                used_full_fallback=False,
                tokens_after_rollback=estimate_tokens(compressed_text),
                is_authorization_grant=False,
            )

        if step_i >= self.max_escalations:
            return self._fallback_with_pins(
                pinned_items=pinned_items,
                artifacts=artifacts,
                baseline_text=uncompressed_baseline,
                escalation_step=step_i,
                pre_dropped=pre_audit.dropped_pin_ids,
                escalated_ids=[a.artifact_id for a in artifacts if a.tier != TIER_0_EXACT],
            )

        hint_set = set(hinted_artifact_ids)
        seen_art_ids: set[str] = set()
        targets: List[RepresentationArtifact] = []
        for art in artifacts:
            if art.artifact_id in seen_art_ids:
                continue
            if art.tier != TIER_0_EXACT and (art.artifact_id in hint_set or (not hint_set and not fidelity_passed)):
                seen_art_ids.add(art.artifact_id)
                targets.append(art)

        # If hints named only unknown/already-Tier-0 artifacts while fidelity failed, escalate any remaining non-Tier-0 or fallback
        if not targets and not fidelity_passed:
            for art in artifacts:
                if art.artifact_id not in seen_art_ids and art.tier != TIER_0_EXACT:
                    seen_art_ids.add(art.artifact_id)
                    targets.append(art)

        escalated_ids: List[str] = []
        updated_text = compressed_text
        for art in targets:
            up = self.ladder.escalate_to_tier0(art)
            escalated_ids.append(art.artifact_id)
            if art.rendered_content and art.rendered_content in updated_text:
                updated_text = updated_text.replace(art.rendered_content, up.exact_content)
            elif up.exact_content not in updated_text:
                updated_text = (updated_text + "\n\n" + up.exact_content).strip()

        restored_pins: List[str] = []
        dropped_set = set(pre_audit.dropped_pin_ids)
        if dropped_set:
            for pin in pinned_items:
                if pin.pin_id in dropped_set:
                    updated_text = (updated_text + "\n\n" + pin.content).strip()
                    restored_pins.append(pin.pin_id)

        # Avoid silent no-op escalation loop when fidelity failed and zero artifacts were escalated
        if not escalated_ids and not fidelity_passed:
            return self._fallback_with_pins(
                pinned_items=pinned_items,
                artifacts=artifacts,
                baseline_text=uncompressed_baseline,
                escalation_step=step_i,
                pre_dropped=pre_audit.dropped_pin_ids,
                escalated_ids=escalated_ids,
            )

        post_audit = self.guard.audit_compression(pinned_items, updated_text)
        if not post_audit.passed:
            return self._fallback_with_pins(
                pinned_items=pinned_items,
                artifacts=artifacts,
                baseline_text=uncompressed_baseline,
                escalation_step=step_i,
                pre_dropped=pre_audit.dropped_pin_ids,
                escalated_ids=escalated_ids,
            )

        return RollbackStepResult(
            status="ESCALATED_TO_TIER0",
            escalation_step=step_i + 1,
            escalated_artifact_ids=tuple(escalated_ids),
            restored_pin_ids=tuple(restored_pins),
            rendered_text=updated_text,
            post_escalation_audit=post_audit,
            used_full_fallback=False,
            tokens_after_rollback=estimate_tokens(updated_text),
            is_authorization_grant=False,
        )


class CompressionLiftCertifier:
    """Computes Effective Tokens per Verified Fix & statistical certification over paired trials."""

    def certify(
        self,
        trials: Sequence[CompressionTrialOutcome],
        *,
        alpha: float = 0.05,
        max_pass_drop: float = 0.0,
        n_boot: int = 400,
    ) -> CompressionLiftReport:
        alpha_f = _require_finite_float("alpha", alpha)
        if not (0.0 < alpha_f < 1.0):
            raise ValueError("alpha must be in (0, 1)")
        drop_f = _require_finite_float("max_pass_drop", max_pass_drop)
        if drop_f < 0.0:
            raise ValueError("max_pass_drop must be finite and >= 0")
        n_boot_i = _require_non_neg_int("n_boot", n_boot)
        if n_boot_i < 100:
            raise ValueError("n_boot must be >= 100")

        n = len(trials)
        if n == 0:
            return CompressionLiftReport(
                certified=False,
                reason="empty_trials",
                trial_count=0,
                baseline_pass_rate=0.0,
                compressed_pass_rate=0.0,
                baseline_etpf=math.inf,
                compressed_etpf=math.inf,
                etpf_reduction_ratio=0.0,
                mean_c_eff_saved=0.0,
                paired_bootstrap_ci={"valid": False, "significant_positive": False, "is_authorization_grant": False},
                wilcoxon_c_eff={"valid": False, "p_value": 1.0, "is_authorization_grant": False},
                is_authorization_grant=False,
            )

        base_c: List[float] = []
        comp_c: List[float] = []
        saved_c: List[float] = []
        base_pass_cnt = 0
        comp_pass_cnt = 0
        max_risk_drop = 0.0

        for tr in trials:
            bc = _require_finite_float(f"baseline_c_eff[{tr.trial_id}]", tr.baseline_c_eff)
            cc = _require_finite_float(f"compressed_c_eff[{tr.trial_id}]", tr.compressed_c_eff)
            rd = _require_finite_float(f"risk_drop[{tr.trial_id}]", tr.risk_drop)
            if bc < 0.0 or cc < 0.0 or rd < 0.0:
                raise ValueError(f"negative_metric_in_{tr.trial_id}")
            base_c.append(bc)
            comp_c.append(cc)
            saved_c.append(bc - cc)
            if tr.baseline_passed:
                base_pass_cnt += 1
            if tr.compressed_passed:
                comp_pass_cnt += 1
            max_risk_drop = max(max_risk_drop, rd)

        base_pr = base_pass_cnt / float(n)
        comp_pr = comp_pass_cnt / float(n)
        pass_drop = base_pr - comp_pr
        # Scale BEFORE summing to avoid 1e308 overflow to +inf when inputs are finite
        base_etpf = math.fsum(v / float(base_pass_cnt) for v in base_c) if base_pass_cnt > 0 else math.inf
        comp_etpf = math.fsum(v / float(comp_pass_cnt) for v in comp_c) if comp_pass_cnt > 0 else math.inf
        if not math.isfinite(comp_etpf):
            etpf_red = 0.0
        elif not math.isfinite(base_etpf):
            etpf_red = 1.0
        else:
            etpf_red = (base_etpf - comp_etpf) / max(1e-9, base_etpf)

        from omega.v34_swe_arena import ArenaStatisticalCertifier

        boot = ArenaStatisticalCertifier.paired_bootstrap_ci(
            apex_scores=saved_c,
            baseline_scores=[0.0] * n,
            alpha=alpha_f,
            n_boot=n_boot_i,
        )
        wilx = ArenaStatisticalCertifier.wilcoxon_signed_rank(x=base_c, y=comp_c)
        mean_saved = math.fsum(d / float(n) for d in saved_c)

        reason = "certified_etpf_uplift"
        certified = True
        wilx_positive = (
            bool(wilx.get("valid"))
            and float(wilx.get("w_plus", 0.0)) > float(wilx.get("w_minus", 0.0))
            and float(wilx.get("p_value", 1.0)) <= alpha_f
        )
        if n < 6:
            certified = False
            reason = f"underpowered_sample_n={n}_lt_6"
        elif max_risk_drop > 0.0:
            certified = False
            reason = f"non_zero_risk_drop:{max_risk_drop}"
        elif pass_drop > drop_f + 1e-12:
            certified = False
            reason = f"pass_rate_degraded:{base_pr:.3f}->{comp_pr:.3f}"
        elif not math.isfinite(comp_etpf) or comp_etpf >= base_etpf:
            certified = False
            reason = "etpf_not_reduced"
        elif not (bool(boot.get("significant_positive")) and wilx_positive and mean_saved > 0.0):
            certified = False
            reason = "statistically_insignificant_or_non_positive_c_eff_reduction"

        return CompressionLiftReport(
            certified=certified,
            reason=reason,
            trial_count=n,
            baseline_pass_rate=base_pr,
            compressed_pass_rate=comp_pr,
            baseline_etpf=base_etpf,
            compressed_etpf=comp_etpf,
            etpf_reduction_ratio=etpf_red if math.isfinite(etpf_red) else 0.0,
            mean_c_eff_saved=mean_saved,
            paired_bootstrap_ci=boot,
            wilcoxon_c_eff=wilx,
            is_authorization_grant=False,
        )


class OvercompressionGate:
    """Calibrates safe compression floor and blocks/clamps accuracy-degrading target budgets."""

    def evaluate_and_clamp(
        self,
        *,
        calibration_trials: Sequence[CompressionTrialOutcome],
        proposed_token_budget: int,
        baseline_tokens: int,
        max_allowable_pass_drop: float = 0.0,
        min_calibration_samples: int = 5,
    ) -> CalibrationDecision:
        prop_b = _require_non_neg_int("proposed_token_budget", proposed_token_budget)
        base_t = _require_non_neg_int("baseline_tokens", baseline_tokens)
        tol_f = _require_finite_float("max_allowable_pass_drop", max_allowable_pass_drop)
        if tol_f < 0.0:
            raise ValueError("max_allowable_pass_drop must be finite and >= 0")
        min_s = _require_non_neg_int("min_calibration_samples", min_calibration_samples)
        if min_s < 1:
            raise ValueError("min_calibration_samples must be >= 1")

        n = len(calibration_trials)
        proposed_keep = min(1.0, float(prop_b) / float(max(1, base_t))) if base_t > 0 else 1.0
        if n < min_s:
            safe_budget = max(prop_b, base_t)
            return CalibrationDecision(
                admitted=False,
                recommended_action="ABSTAIN_UNDERPOWERED",
                safe_min_keep_ratio=1.0,
                proposed_keep_ratio=round(proposed_keep, 6),
                adjusted_keep_ratio=1.0,
                adjusted_token_budget=safe_budget,
                baseline_pass_rate=0.0,
                compressed_pass_rate=0.0,
                upper_drop_bound=1.0,
                is_authorization_grant=False,
            )

        rows: List[Tuple[float, CompressionTrialOutcome]] = []
        for tr in calibration_trials:
            tr_bt = _require_non_neg_int(f"baseline_tokens[{tr.trial_id}]", tr.baseline_tokens)
            tr_ct = _require_non_neg_int(f"compressed_tokens[{tr.trial_id}]", tr.compressed_tokens)
            tr_rd = _require_finite_float(f"risk_drop[{tr.trial_id}]", tr.risk_drop)
            tr_cr = _require_finite_float(f"compression_ratio[{tr.trial_id}]", tr.compression_ratio)
            if tr_rd < 0.0:
                raise ValueError(f"invalid_risk_drop_in_{tr.trial_id}")
            if not (0.0 <= tr_cr <= 1.0):
                raise ValueError(f"compression_ratio must be in [0, 1] in {tr.trial_id}")
            kr = (
                min(1.0, max(0.0, float(tr_ct) / float(max(1, tr_bt))))
                if tr_bt > 0
                else max(0.0, min(1.0, 1.0 - tr_cr))
            )
            rows.append((kr, tr))

        rows.sort(key=lambda item: item[0])
        # Use exact float levels (no 6-decimal rounding mismatch!)
        unique_krs = sorted({r[0] for r in rows})
        all_base_pr = sum(1 for _, t in rows if t.baseline_passed) / float(n)
        all_comp_pr = sum(1 for _, t in rows if t.compressed_passed) / float(n)

        # Evaluate BOTH individual bucket safety AND suffix safety so passing high-keep trials cannot mask failing low-keep buckets
        safe_status_by_tau: List[Tuple[float, bool]] = []
        for tau in unique_krs:
            bucket = [t for kr, t in rows if abs(kr - tau) <= 1e-12]
            suffix = [t for kr, t in rows if kr + 1e-12 >= tau]
            if not bucket or not suffix:
                safe_status_by_tau.append((tau, False))
                continue
            bk_base = sum(1 for t in bucket if t.baseline_passed) / float(len(bucket))
            bk_comp = sum(1 for t in bucket if t.compressed_passed) / float(len(bucket))
            sf_base = sum(1 for t in suffix if t.baseline_passed) / float(len(suffix))
            sf_comp = sum(1 for t in suffix if t.compressed_passed) / float(len(suffix))
            has_risk = any(float(t.risk_drop) > 0.0 for t in suffix)
            is_safe = (
                not has_risk
                and (bk_base - bk_comp) <= tol_f + 1e-12
                and (sf_base - sf_comp) <= tol_f + 1e-12
            )
            safe_status_by_tau.append((tau, is_safe))

        safe_min_keep = 1.0
        for idx in range(len(safe_status_by_tau)):
            tau, _ = safe_status_by_tau[idx]
            if all(flag for _, flag in safe_status_by_tau[idx:]):
                safe_min_keep = tau
                break

        # Compute conservative paired bootstrap upper bound over the admitted suffix (>= safe_min_keep)
        safe_suffix = [t for kr, t in rows if kr + 1e-12 >= safe_min_keep] or [t for _, t in rows]
        base_pass_vec = [1.0 if t.baseline_passed else 0.0 for t in safe_suffix]
        comp_pass_vec = [1.0 if t.compressed_passed else 0.0 for t in safe_suffix]
        from omega.v34_swe_arena import ArenaStatisticalCertifier

        boot = ArenaStatisticalCertifier.paired_bootstrap_ci(
            apex_scores=comp_pass_vec,
            baseline_scores=base_pass_vec,
            alpha=0.05,
            n_boot=250,
        )
        ci_low = float(boot.get("ci_low", -1.0))
        safe_upper_drop = max(0.0, -ci_low) if math.isfinite(ci_low) else 1.0

        # If safe_suffix has sample >= 6 and bootstrap upper-bound drop STILL exceeds tol, bump floor to 1.0
        if len(safe_suffix) >= 6 and safe_upper_drop > tol_f + 1e-9 and (all_comp_pr < all_base_pr):
            safe_min_keep = 1.0

        # Also block 0-token baseline admit if ALL calibration trials degraded accuracy
        all_degraded = safe_min_keep == 1.0 and (all_base_pr - all_comp_pr) > tol_f + 1e-12
        if base_t == 0 and all_degraded:
            return CalibrationDecision(
                admitted=False,
                recommended_action="RAISE_BUDGET_ANTI_OVERCOMPRESSION",
                safe_min_keep_ratio=1.0,
                proposed_keep_ratio=0.0,
                adjusted_keep_ratio=1.0,
                adjusted_token_budget=prop_b,
                baseline_pass_rate=round(all_base_pr, 6),
                compressed_pass_rate=round(all_comp_pr, 6),
                upper_drop_bound=round(safe_upper_drop, 6),
                is_authorization_grant=False,
            )

        if (proposed_keep + 1e-12 >= safe_min_keep) and not all_degraded:
            return CalibrationDecision(
                admitted=True,
                recommended_action="ADMIT",
                safe_min_keep_ratio=round(safe_min_keep, 6),
                proposed_keep_ratio=round(proposed_keep, 6),
                adjusted_keep_ratio=round(proposed_keep, 6),
                adjusted_token_budget=prop_b,
                baseline_pass_rate=round(all_base_pr, 6),
                compressed_pass_rate=round(all_comp_pr, 6),
                upper_drop_bound=round(safe_upper_drop, 6),
                is_authorization_grant=False,
            )

        clamped_budget = max(prop_b, int(math.ceil(float(base_t) * safe_min_keep)))
        return CalibrationDecision(
            admitted=False,
            recommended_action="RAISE_BUDGET_ANTI_OVERCOMPRESSION",
            safe_min_keep_ratio=round(safe_min_keep, 6),
            proposed_keep_ratio=round(proposed_keep, 6),
            adjusted_keep_ratio=round(safe_min_keep, 6),
            adjusted_token_budget=clamped_budget,
            baseline_pass_rate=round(all_base_pr, 6),
            compressed_pass_rate=round(all_comp_pr, 6),
            upper_drop_bound=round(safe_upper_drop, 6),
            is_authorization_grant=False,
        )
