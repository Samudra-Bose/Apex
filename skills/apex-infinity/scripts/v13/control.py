"""V13 Phases 10 & 12: Unified Resource Economics & V13 Lifecycle Control."""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, req_str, strict_bool

V13_LIFECYCLE_STAGES = (
    "OBJECTIVE",
    "PROBLEM_UNDERSTANDING",
    "UNCERTAINTY_MODELING",
    "CAPABILITY_DISCOVERY",
    "ORG_DESIGN",
    "PROGRAM_PORTFOLIO",
    "STRATEGIC_PORTFOLIO",
    "ECONOMICS_AND_GOVERNANCE",
    "COORDINATED_EXECUTION",
    "VERIFICATION",
    "ADAPTIVE_RESTRUCTURE",
    "RECOVERY_REENTRY",
    "ORGANIZATIONAL_LEARNING",
    "RESPONSE",
)

# Mapped strictly to the canonical 16 COG_STATES; every legal sequence obeys COG_TRANSITIONS
V13_EXTENDED_STATE_MAP: Dict[str, str] = {
    "OBJECTIVE": "PERCEIVING",
    "PROBLEM_UNDERSTANDING": "UNDERSTANDING",
    "UNCERTAINTY_MODELING": "MODELING",
    "CAPABILITY_DISCOVERY": "RETRIEVING",
    "ORG_DESIGN": "REASONING",
    "PROGRAM_PORTFOLIO": "STRATEGIZING",
    "STRATEGIC_PORTFOLIO": "PLANNING",
    "ECONOMICS_AND_GOVERNANCE": "GOVERNANCE_CHECK",
    "COORDINATED_EXECUTION": "EXECUTING",
    "VERIFICATION": "VERIFYING",
    "ADAPTIVE_RESTRUCTURE": "RECOVERING",
    "RECOVERY_REENTRY": "GOVERNANCE_CHECK",
    "ORGANIZATIONAL_LEARNING": "LEARNING",
    "RESPONSE": "COMPLETED",
}


def route_v13_lifecycle(
    complexity: str = "moderate",
    risk: str = "R1",
    uncertainty_high: bool = False,
    reversible: bool = True,
    restructure_needed: bool = False,
) -> Dict[str, Any]:
    """Select an adaptive subset of V13 stages under the canonical 16-state executive FSM."""
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")

    if complexity == "simple" and risk in ("R0", "R1") and not uncertainty_high and reversible and not restructure_needed:
        active = (
            ["OBJECTIVE", "PROBLEM_UNDERSTANDING", "COORDINATED_EXECUTION", "VERIFICATION", "RESPONSE"]
            if risk == "R0"
            else ["OBJECTIVE", "PROBLEM_UNDERSTANDING", "ECONOMICS_AND_GOVERNANCE", "COORDINATED_EXECUTION", "VERIFICATION", "RESPONSE"]
        )
    elif complexity == "moderate" and risk in ("R0", "R1") and not uncertainty_high and reversible and not restructure_needed:
        active = [
            "OBJECTIVE", "PROBLEM_UNDERSTANDING", "UNCERTAINTY_MODELING", "CAPABILITY_DISCOVERY",
            "ORG_DESIGN", "PROGRAM_PORTFOLIO", "STRATEGIC_PORTFOLIO",
            "ECONOMICS_AND_GOVERNANCE", "COORDINATED_EXECUTION", "VERIFICATION",
            "ORGANIZATIONAL_LEARNING", "RESPONSE",
        ]
    elif not restructure_needed:
        active = [s for s in V13_LIFECYCLE_STAGES if s not in ("ADAPTIVE_RESTRUCTURE", "RECOVERY_REENTRY")]
    else:
        # Full cycle with bounded restructuring re-entry through governance + execution + re-verification
        active = [
            "OBJECTIVE", "PROBLEM_UNDERSTANDING", "UNCERTAINTY_MODELING", "CAPABILITY_DISCOVERY",
            "ORG_DESIGN", "PROGRAM_PORTFOLIO", "STRATEGIC_PORTFOLIO",
            "ECONOMICS_AND_GOVERNANCE", "COORDINATED_EXECUTION", "VERIFICATION",
            "ADAPTIVE_RESTRUCTURE", "RECOVERY_REENTRY", "COORDINATED_EXECUTION", "VERIFICATION",
            "ORGANIZATIONAL_LEARNING", "RESPONSE",
        ]

    skipped = [s for s in V13_LIFECYCLE_STAGES if s not in active]
    fsm_trace = [V13_EXTENDED_STATE_MAP[s] for s in active]
    return {
        "valid": True,
        "complexity": complexity,
        "risk": risk,
        "total_v13_stages": len(V13_LIFECYCLE_STAGES),
        "active_stages": active,
        "skipped_stages": skipped,
        "fsm_state_trace": fsm_trace,
        "simple_task_bypassed": len(skipped) >= 8,
        "mandatory_governance_verify_preserved": ("VERIFICATION" in active and ("ECONOMICS_AND_GOVERNANCE" in active or (risk == "R0" and complexity == "simple"))),
        "authoritative_executive_controller": "canonical_16_state_cog_fsm",
    }


def evaluate_org_economics(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate Unified Resource Economics: Verified Quality - Risk Penalty - Resource Cost - Coordination Cost."""
    if not isinstance(spec, dict):
        raise ValueError("org economics spec must be a JSON object")

    org_id = req_str(spec, "organization_id")
    ver_passed = strict_bool(spec, "verification_passed", False)
    raw_quality = finite_float(spec, "verified_quality_score", 0.0)
    if raw_quality < 0.0 or raw_quality > 1.0:
        raise ValueError("verified_quality_score must be within [0.0, 1.0]")
    verified_quality = raw_quality if ver_passed else 0.0

    risk_penalty = finite_float(spec, "risk_penalty", 0.0)
    resource_cost = finite_float(spec, "resource_cost", 0.0)
    coordination_cost = finite_float(spec, "coordination_cost", 0.0)
    if risk_penalty < 0.0 or resource_cost < 0.0 or coordination_cost < 0.0:
        raise ValueError("penalties and costs must be >= 0.0")

    net_utility = round(verified_quality - risk_penalty - resource_cost - coordination_cost, 6)

    marginal_gain = finite_float(spec, "marginal_expected_gain", 0.1)
    marginal_cost = finite_float(spec, "marginal_expected_cost", 0.05)
    budget_remaining = finite_float(spec, "budget_remaining", 1.0)
    safety_reserve = finite_float(spec, "safety_reserve", 0.15)
    if marginal_gain < 0.0 or marginal_cost < 0.0 or budget_remaining < 0.0 or safety_reserve < 0.0:
        raise ValueError("marginal values, budget_remaining, and safety_reserve must be >= 0.0")
    should_stop_optional = (marginal_gain <= marginal_cost) or (budget_remaining <= safety_reserve)

    # Strict telemetry separation: bytes vs metered actual_tokens vs heuristic estimated_tokens
    raw_bytes = spec.get("bytes_used", 0)
    if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
        raise ValueError("bytes_used must be a non-negative integer")
    raw_actual = spec.get("actual_tokens")
    if raw_actual is not None and (isinstance(raw_actual, bool) or not isinstance(raw_actual, int) or raw_actual < 0):
        raise ValueError("actual_tokens must be null or a non-negative integer")
    raw_est = spec.get("estimated_tokens")
    if raw_est is not None:
        if isinstance(raw_est, bool) or not isinstance(raw_est, (int, float)):
            raise ValueError("estimated_tokens must be null or a non-negative finite number")
        try:
            est_f = float(raw_est)
        except OverflowError as exc:
            raise ValueError("estimated_tokens must be a finite number") from exc
        if not math.isfinite(est_f) or est_f < 0:
            raise ValueError("estimated_tokens must be null or a non-negative finite number")
        est_tokens: int | None = int(est_f)
    else:
        est_tokens = max(0, (raw_bytes + 3) // 4) if raw_bytes > 0 else 0

    return {
        "valid": True,
        "organization_id": org_id,
        "verification_passed": ver_passed,
        "verified_quality_score": verified_quality,
        "risk_penalty": risk_penalty,
        "resource_cost": resource_cost,
        "coordination_cost": coordination_cost,
        "net_utility": net_utility,
        "should_stop_optional": should_stop_optional,
        "stop_reason": (
            "budget_at_safety_reserve" if budget_remaining <= safety_reserve
            else ("diminishing_marginal_returns" if marginal_gain <= marginal_cost else "continue_within_budget")
        ),
        "mandatory_assurance_preserved": True,
        "bytes_used": raw_bytes,
        "actual_tokens": raw_actual,
        "estimated_tokens": est_tokens,
        "token_measurement": "actual_metered" if raw_actual is not None else "heuristic_bytes_div_4_separate",
    }
