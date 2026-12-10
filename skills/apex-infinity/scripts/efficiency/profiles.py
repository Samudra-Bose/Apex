"""Adaptive 7-profile complexity estimator and deterministic-first capability router."""

from __future__ import annotations

from typing import Any, Dict

PROFILES = ("NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL")
PROFILE_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "NANO": {"est_budget": 1200, "model_tier": "flash_lite", "multi_agent": False, "reasoning_depth": "FAST"},
    "LITE": {"est_budget": 3000, "model_tier": "flash", "multi_agent": False, "reasoning_depth": "FOCUSED"},
    "STANDARD": {"est_budget": 8000, "model_tier": "inherit", "multi_agent": False, "reasoning_depth": "FOCUSED"},
    "RESEARCH": {"est_budget": 12000, "model_tier": "inherit", "multi_agent": False, "reasoning_depth": "RESEARCH"},
    "DEEP": {"est_budget": 18000, "model_tier": "pro", "multi_agent": True, "reasoning_depth": "DEEP"},
    "STRATEGIC": {"est_budget": 16000, "model_tier": "pro", "multi_agent": False, "reasoning_depth": "DEEP"},
    "MISSION_CRITICAL": {"est_budget": 24000, "model_tier": "pro", "multi_agent": True, "reasoning_depth": "ADVERSARIAL"},
}


def select_profile(
    complexity: str = "simple",
    uncertainty: str = "low",
    risk: str = "R1",
    reversible: bool = True,
    deps_count: int = 0,
    needs_research: bool = False,
    strategic_horizon: bool = False,
    deterministic_solvable: bool = False,
    requested_depth: str = "",
    new_evidence_risk_spike: bool = False,
    no_extra_benefit: bool = False,
) -> Dict[str, Any]:
    """Select the least expensive profile able to safely deliver verified results."""
    escalated = False
    de_escalated = False

    if requested_depth and requested_depth in PROFILES:
        prof = requested_depth
    elif risk == "R3" or new_evidence_risk_spike or (not reversible and uncertainty == "high"):
        prof = "MISSION_CRITICAL"
        escalated = new_evidence_risk_spike
    elif strategic_horizon:
        prof = "STRATEGIC"
    elif needs_research:
        prof = "RESEARCH"
    elif complexity == "complex" or deps_count >= 5 or risk == "R2":
        prof = "DEEP" if (complexity == "complex" and uncertainty == "high") else "STANDARD"
    elif complexity == "moderate" or deps_count >= 2:
        prof = "LITE" if (reversible and uncertainty == "low") else "STANDARD"
    else:
        prof = "NANO" if (reversible and uncertainty == "low" and risk in ("R0", "R1")) else "LITE"

    if no_extra_benefit and prof in ("DEEP", "STANDARD") and reversible and risk in ("R0", "R1") and uncertainty == "low":
        prof = "LITE"
        de_escalated = True

    meta = PROFILE_DEFAULTS[prof]
    return {
        "profile": prof,
        "available_profiles": list(PROFILES),
        "estimated_token_budget": meta["est_budget"],
        "use_deterministic_algorithm": deterministic_solvable,
        "advisory_model_tier": "deterministic_script" if deterministic_solvable else meta["model_tier"],
        "requires_host_model_support": True,
        "multi_agent_default": meta["multi_agent"],
        "reasoning_depth": meta["reasoning_depth"],
        "escalated": escalated,
        "de_escalated": de_escalated,
        "estimates_only": True,
    }
