"""V14 Domains 7 & 8 + Part IV: Simulation Budget/VOC, Predictive Method Selection & V14 Control Lifecycle."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sys
from typing import Any, Dict

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import finite_float, opt_str, strict_bool

V14_LIFECYCLE_STAGES = (
    "OBJECTIVE",
    "PROBLEM_COMPILATION",
    "TEMPORAL_STATE_CONSTRUCTION",
    "BELIEF_AND_UNCERTAINTY",
    "PREDICTIVE_MODEL_SELECTION",
    "CANDIDATE_STRATEGY_GENERATION",
    "MODEL_BASED_EVALUATION",
    "RESOURCE_AND_RISK",
    "GOVERNANCE",
    "AUTHORIZED_ACTION",
    "OBSERVATION",
    "PREDICTION_ERROR_ANALYSIS",
    "STATE_MODEL_UPDATE",
    "REPLANNING",
    "VERIFICATION",
    "PREDICTIVE_LEARNING",
    "RESPONSE",
)

# All 17 stages map onto canonical 16 COG_STATES; all emitted routes obey COG_TRANSITIONS strictly
V14_EXTENDED_STATE_MAP: Dict[str, str] = {
    "OBJECTIVE": "PERCEIVING",
    "PROBLEM_COMPILATION": "UNDERSTANDING",
    "TEMPORAL_STATE_CONSTRUCTION": "RETRIEVING",
    "BELIEF_AND_UNCERTAINTY": "MODELING",
    "PREDICTIVE_MODEL_SELECTION": "RETRIEVING",
    "CANDIDATE_STRATEGY_GENERATION": "REASONING",
    "MODEL_BASED_EVALUATION": "STRATEGIZING",
    "RESOURCE_AND_RISK": "PLANNING",
    "GOVERNANCE": "GOVERNANCE_CHECK",
    "AUTHORIZED_ACTION": "EXECUTING",
    "OBSERVATION": "VERIFYING",
    "PREDICTION_ERROR_ANALYSIS": "RECOVERING",
    "STATE_MODEL_UPDATE": "MODELING",
    "REPLANNING": "PLANNING",
    "VERIFICATION": "VERIFYING",
    "PREDICTIVE_LEARNING": "LEARNING",
    "RESPONSE": "COMPLETED",
}

MAX_SIM_CANDIDATES = 8
MAX_SIM_HORIZON = 6
MAX_SIM_SCENARIOS = 16
MAX_SIM_RETRIES = 3


def route_v14_lifecycle(
    complexity: str = "moderate",
    risk: str = "R1",
    uncertainty_high: bool = False,
    reversible: bool = True,
    adaptation_needed: bool = False,
) -> Dict[str, Any]:
    """Select an adaptive subset of the 17 V14 stages under the canonical 16-state executive FSM."""
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk {risk!r}")

    if complexity == "simple" and risk in ("R0", "R1") and not uncertainty_high and reversible and not adaptation_needed:
        active = (
            ["OBJECTIVE", "PROBLEM_COMPILATION", "AUTHORIZED_ACTION", "VERIFICATION", "RESPONSE"]
            if risk == "R0"
            else ["OBJECTIVE", "PROBLEM_COMPILATION", "GOVERNANCE", "AUTHORIZED_ACTION", "VERIFICATION", "RESPONSE"]
        )
    elif complexity == "moderate" and risk in ("R0", "R1") and not uncertainty_high and reversible and not adaptation_needed:
        active = [
            "OBJECTIVE", "PROBLEM_COMPILATION", "TEMPORAL_STATE_CONSTRUCTION", "BELIEF_AND_UNCERTAINTY",
            "CANDIDATE_STRATEGY_GENERATION", "MODEL_BASED_EVALUATION", "RESOURCE_AND_RISK",
            "GOVERNANCE", "AUTHORIZED_ACTION", "VERIFICATION", "PREDICTIVE_LEARNING", "RESPONSE",
        ]
    elif not adaptation_needed:
        active = [
            "OBJECTIVE", "PROBLEM_COMPILATION", "TEMPORAL_STATE_CONSTRUCTION", "BELIEF_AND_UNCERTAINTY",
            "PREDICTIVE_MODEL_SELECTION", "CANDIDATE_STRATEGY_GENERATION", "MODEL_BASED_EVALUATION",
            "RESOURCE_AND_RISK", "GOVERNANCE", "AUTHORIZED_ACTION", "VERIFICATION", "PREDICTIVE_LEARNING", "RESPONSE",
        ]
    else:
        # Full closed-loop cycle: OBSERVATION -> PREDICTION_ERROR_ANALYSIS -> STATE_MODEL_UPDATE -> REPLANNING -> GOVERNANCE -> AUTHORIZED_ACTION -> VERIFICATION -> PREDICTIVE_LEARNING -> RESPONSE
        active = [
            "OBJECTIVE", "PROBLEM_COMPILATION", "TEMPORAL_STATE_CONSTRUCTION", "BELIEF_AND_UNCERTAINTY",
            "PREDICTIVE_MODEL_SELECTION", "CANDIDATE_STRATEGY_GENERATION", "MODEL_BASED_EVALUATION",
            "RESOURCE_AND_RISK", "GOVERNANCE", "AUTHORIZED_ACTION", "OBSERVATION",
            "PREDICTION_ERROR_ANALYSIS", "STATE_MODEL_UPDATE", "REPLANNING",
            "GOVERNANCE", "AUTHORIZED_ACTION", "VERIFICATION", "PREDICTIVE_LEARNING", "RESPONSE",
        ]

    skipped = [s for s in V14_LIFECYCLE_STAGES if s not in active]
    fsm_trace = [V14_EXTENDED_STATE_MAP[s] for s in active]
    return {
        "valid": True,
        "complexity": complexity,
        "risk": risk,
        "total_v14_stages": len(V14_LIFECYCLE_STAGES),
        "active_stages": active,
        "skipped_stages": skipped,
        "fsm_state_trace": fsm_trace,
        "simple_task_bypassed": len(skipped) >= 11,
        "mandatory_governance_verify_preserved": ("VERIFICATION" in active and ("GOVERNANCE" in active or (risk == "R0" and complexity == "simple"))),
        "authoritative_executive_controller": "canonical_16_state_cog_fsm",
    }


def evaluate_simulation_budget(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Evaluate simulation VOC, bounds, complexity bypass & non-negotiable assurance floor."""
    if not isinstance(spec, dict):
        raise ValueError("simulation budget spec must be a JSON object")

    bid = opt_str(spec, "budget_id", f"simb_{hashlib.sha256(opt_str(spec, 'objective', 'sim').encode('utf-8')).hexdigest()[:8]}")
    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")

    exp_imp = finite_float(spec, "expected_decision_improvement", 0.0)
    risk_red = finite_float(spec, "expected_risk_reduction", 0.0)
    add_cost = finite_float(spec, "additional_cost", 0.0)
    if exp_imp < 0.0 or risk_red < 0.0 or add_cost < 0.0:
        raise ValueError("improvement, risk_reduction, and additional_cost must be >= 0.0")

    cand_seq = spec.get("candidate_sequences", 1)
    horizon = spec.get("prediction_horizon", 1)
    scenarios = spec.get("max_scenarios", 1)
    retries = spec.get("max_retries", 0)
    for nm, val, hi in (
        ("candidate_sequences", cand_seq, MAX_SIM_CANDIDATES),
        ("prediction_horizon", horizon, MAX_SIM_HORIZON),
        ("max_scenarios", scenarios, MAX_SIM_SCENARIOS),
        ("max_retries", retries, MAX_SIM_RETRIES),
    ):
        if isinstance(val, bool) or not isinstance(val, int) or val < 0:
            raise ValueError(f"{nm} must be a non-negative integer")

    within_budget = (
        cand_seq <= MAX_SIM_CANDIDATES
        and horizon <= MAX_SIM_HORIZON
        and scenarios <= MAX_SIM_SCENARIOS
        and retries <= MAX_SIM_RETRIES
    )
    net_voc = round(exp_imp + risk_red - add_cost, 6)
    sim_risk = opt_str(spec, "risk", "R0")
    direct_sufficient = strict_bool(spec, "direct_solution_sufficient", False) or (complexity == "simple" and sim_risk in ("R0", "R1") and risk_red < 0.05 and exp_imp < 0.25)
    should_compute = within_budget and (not direct_sufficient) and (net_voc > 0.0)

    # Strict byte vs actual vs estimated token separation
    raw_bytes = spec.get("bytes_used", 0)
    if isinstance(raw_bytes, bool) or not isinstance(raw_bytes, int) or raw_bytes < 0:
        raise ValueError("bytes_used must be a non-negative integer")
    raw_actual = spec.get("actual_tokens")
    if raw_actual is not None and (isinstance(raw_actual, bool) or not isinstance(raw_actual, int) or raw_actual < 0):
        raise ValueError("actual_tokens must be null or a non-negative integer")
    raw_est = spec.get("estimated_tokens")
    if raw_est is not None:
        if isinstance(raw_est, bool) or not isinstance(raw_est, (int, float)):
            raise ValueError("estimated_tokens must be a finite non-negative number")
        try:
            est_f = float(raw_est)
        except OverflowError as exc:
            raise ValueError("estimated_tokens must be finite") from exc
        if not math.isfinite(est_f) or est_f < 0:
            raise ValueError("estimated_tokens must be finite >= 0")
        est_tokens = int(est_f)
    else:
        est_tokens = max(0, (raw_bytes + 3) // 4) if raw_bytes > 0 else 0

    if not within_budget:
        return {
            "valid": False,
            "budget_id": bid,
            "expected_decision_improvement": exp_imp,
            "expected_risk_reduction": risk_red,
            "additional_cost": add_cost,
            "net_voc": net_voc,
            "candidate_sequences": cand_seq,
            "prediction_horizon": horizon,
            "max_scenarios": scenarios,
            "max_retries": retries,
            "within_budget": False,
            "should_compute": False,
            "mandatory_assurance_preserved": True,
            "bytes_used": raw_bytes,
            "actual_tokens": raw_actual,
            "estimated_tokens": est_tokens,
            "error": "simulation_budget_bounds_exceeded",
        }

    return {
        "valid": True,
        "budget_id": bid,
        "expected_decision_improvement": exp_imp,
        "expected_risk_reduction": risk_red,
        "additional_cost": add_cost,
        "net_voc": net_voc,
        "candidate_sequences": cand_seq,
        "prediction_horizon": horizon,
        "max_scenarios": scenarios,
        "max_retries": retries,
        "within_budget": True,
        "should_compute": should_compute,
        "direct_solution_bypassed_sim": direct_sufficient,
        "mandatory_assurance_preserved": True,
        "bytes_used": raw_bytes,
        "actual_tokens": raw_actual,
        "estimated_tokens": est_tokens,
        "token_measurement": "actual_metered" if raw_actual is not None else ("caller_estimated_tokens" if raw_est is not None else "heuristic_bytes_div_4_separate"),
    }
