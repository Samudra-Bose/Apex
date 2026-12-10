# ACISO Architecture Inside APEX INFINITY

**ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) is an internal cognitive efficiency and self-assessment architecture embedded directly inside APEX INFINITY (integrated in Stage 24 and expanded in V18 Stages 25–26). It is part of APEX INFINITY itself, not an external product or dependency.

## Core ACISO Components

### 1. Four-Tier Context Architecture (`TIER_0`–`TIER_3`)
Handled by `scripts/apex-kernel.py context-pack`:
- `TIER_0`: Essential executive objective, constraints, active risks, and next action.
- `TIER_1`: Relevant generalized lessons, procedures, and program summaries.
- `TIER_2`: Detailed evidence, historical dependencies, and diagnostic excerpts.
- `TIER_3`: Full source material or large logs (excluded automatically when `--max-context-tier` caps lower tiers).

### 2. Dual-Mode 9-Bucket & 10-Bucket Token Budgeting
Handled by `scripts/efficiency/token_budget.py` and `scripts/apex-cetie.py budget`:
- Preserves the legacy 9-bucket layout (`BUCKETS`) for full backward compatibility.
- Passing `--aciso` activates all `10` ACISO resource categories (`static_skill_instructions`, `task_context`, `retrieved_memory`, `agent_instructions`, `agent_messages`, `tool_input`, `tool_output`, `cli_output`, `final_response`, `learning_consolidation`), reserves verification capacity (`reserved_verification_tokens >= 20%`), triggers escalation/early-stop flags at utilization thresholds, separates byte length from estimated tokens, and explicitly marks `platform_internal_tokens_inaccessible=true`.

### 3. Compact Communication Envelope (Section 3.5)
`scripts/apex_common.py build_compact_protocol()` standardizes internal handoff state:
`{objective, constraints, evidence_refs, state, decision, next_action, risk, uncertainty}` while filtering secrets/sensitive paths and refusing empty objectives. Emitted via `apex-kernel.py reason --objective ...` and `strategy` (`compact_decision_record`).

### 4. Validated Computation Cache (Section 3.6)
`scripts/apex_common.py evaluate_validated_cache()` + `scripts/apex-cetie.py cache-check` require positive `ttl_s`, `age_s >= 0`, `auth_scope == caller_scope`, and non-empty `invalidation_triggers`, failing closed as `HIT`, `STALE`, `INVALIDATED`, or `UNAUTHORIZED`.

### 5. Ten-Question Metacognitive & Anti-Bloat Controller
`scripts/efficiency/optimizers.py evaluate_aciso_metacog()` + `scripts/apex-cetie.py aciso-metacog`:
- Evaluates 10 execution/learning checks (`profile_appropriate` .. `more_efficient_path_available`).
- Separates 7 epistemic stages (`observation` -> `diagnosis` -> `hypothesis` -> `proposed_change` -> `tested_change` -> `approved_policy` -> `verified_improvement`) and rejects stage overclaiming (`stage_promotion_violation`).
- Validates `V18_ERROR_TAXONOMY` (`13` classes), residual prediction bias, `repeated_failures >= 2` escalation, and blocks proposals that duplicate existing logic, lack multi-observation support, contradict verified policies, fail `expected_utility_gain > implementation_cost`, or touch kernel auth/security (`self_modification_of_protected_auth_blocked`).
