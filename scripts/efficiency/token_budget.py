"""Hierarchical 9-bucket token budget controller with constraint preservation."""

from __future__ import annotations

from typing import Dict

from .profiles import PROFILE_DEFAULTS

BUCKETS = (
    "system_instructions",
    "retrieved_memory",
    "task_context",
    "tool_inputs",
    "tool_outputs",
    "agent_comms",
    "reasoning",
    "final_response",
    "learning",
)
WEIGHTS = {
    "system_instructions": 0.08,
    "retrieved_memory": 0.08,
    "task_context": 0.24,
    "tool_inputs": 0.07,
    "tool_outputs": 0.16,
    "agent_comms": 0.09,
    "reasoning": 0.12,
    "final_response": 0.12,
    "learning": 0.04,
}
ACISO_BUCKETS = (
    "static_skill_instructions",
    "task_context",
    "retrieved_memory",
    "agent_instructions",
    "agent_messages",
    "tool_input",
    "tool_output",
    "cli_output",
    "final_response",
    "learning_consolidation",
)
ACISO_WEIGHTS = {
    "static_skill_instructions": 0.08,
    "task_context": 0.22,
    "retrieved_memory": 0.08,
    "agent_instructions": 0.06,
    "agent_messages": 0.06,
    "tool_input": 0.07,
    "tool_output": 0.14,
    "cli_output": 0.07,
    "final_response": 0.14,
    "learning_consolidation": 0.08,
}


def evaluate_budget(
    profile: str,
    spent_by_bucket: Dict[str, int],
    total_budget: int = 0,
    aciso_mode: bool = False,
    reserved_verify_ratio: float = 0.0,
    tokenizer_exact: bool = False,
) -> Dict[str, object]:
    """Allocate hierarchical 9-bucket or ACISO 10-bucket budgets while preserving verification capacity."""
    import math
    if not math.isfinite(reserved_verify_ratio) or not (0.0 <= reserved_verify_ratio <= 0.6):
        raise ValueError("reserved_verify_ratio must be finite in [0.0, 0.6]")
    base = total_budget if total_budget > 0 else int(PROFILE_DEFAULTS[profile]["est_budget"])
    active_buckets = ACISO_BUCKETS if aciso_mode else BUCKETS
    active_weights = ACISO_WEIGHTS if aciso_mode else WEIGHTS
    alloc = {b: max(64, int(round(base * active_weights[b]))) for b in active_buckets}
    spent_clean: Dict[str, int] = {}
    for k, v in spent_by_bucket.items():
        if k not in active_buckets:
            raise ValueError(f"unknown budget bucket: {k!r}")
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"bucket {k!r} spent tokens must be non-negative int")
        spent_clean[k] = v

    total_spent = sum(spent_clean.values())
    reserved_tokens = int(round(base * reserved_verify_ratio)) if reserved_verify_ratio > 0.0 else (max(128, int(round(base * 0.20))) if aciso_mode else 0)
    exec_budget = max(0, base - reserved_tokens)
    remaining = base - total_spent
    util = round(total_spent / base, 4) if base else 0.0
    compress = util >= 0.75
    exhausted = remaining <= 0
    out: Dict[str, object] = {
        "profile": profile,
        "total_budget": base,
        "allocations": alloc,
        "spent": spent_clean,
        "total_spent": total_spent,
        "remaining": max(0, remaining),
        "utilization_ratio": util,
        "compression_threshold_triggered": compress,
        "budget_exhausted": exhausted,
        "recovery_action": "compact_non_critical_context_preserve_constraints_and_auth" if (compress or exhausted) else "none",
        "token_counts_are_estimates": not tokenizer_exact,
    }
    if aciso_mode or reserved_verify_ratio > 0.0 or tokenizer_exact:
        out.update({
            "buckets_mode": "aciso_10" if aciso_mode else "legacy_9",
            "reserved_verification_tokens": reserved_tokens,
            "available_execution_tokens": exec_budget,
            "verification_reserve_protected": total_spent <= exec_budget,
            "escalation_threshold_triggered": util >= 0.85,
            "early_stop_recommended": exhausted or (util >= 0.90),
            "platform_internal_tokens_inaccessible": True,
        })
    return out
