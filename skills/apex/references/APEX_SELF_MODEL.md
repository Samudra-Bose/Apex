# APEX INFINITY — Capability Frontier, Self-Model & Meta-Governor

## 1. Read-Only Runtime & ML Self-Models
- **Journal Self-Model (`apex-journal.py self-model`, `?mode=ro`)**: Derives `capabilities_verified`, `capabilities_configured_only`, `capabilities_failed_or_revoked`, `tasks_observed`, `stale_evidence_items`, `contested_or_stale_beliefs`, `ledger_mean_prediction_error`, and `observed_failure_modes` without creating DBs.
- **Empirical Method & Capability Frontier (`apex-ml.py method-stats | capability-frontier | calibrate`, `?mode=ro`)**: Tracks `(category, strategy)` outcomes under strict `7`-level scope (`UNTESTED | EXPERIMENTAL | PARTIALLY_VALIDATED | VALIDATED_WITHIN_SCOPE | RELIABLE_WITHIN_SCOPE | DEGRADED | RETIRED`), blocks broad reliability claims below `min_samples` (`5`), blocks trust whenever any multi-capability entry is degraded/untested, flags OOD / `--novel-context`, and computes Brier score, 5-bin ECE, Wilson 95% CI, and selective abstention.
- **Meta-Cognitive Governor (`apex-ml.py meta-govern`)**: Inspects privacy-filtered calibration, failure, trace, and learning stats to emit bounded policy recommendations with `auto_apply_allowed: false` and `can_override_deterministic_security: false`.

## 2. Decision Intelligence Ledger (`apex-journal.py ledger record|resolve|query`)
Links: `Decision -> Evidence -> Prediction -> Action -> Actual Outcome -> Prediction Error -> Lesson`, separating `reasoning_quality` (`sound | flawed | uncertain`) from `outcome_quality` (`success | partial | failure`) (`distinguishes_reasoning_from_luck: true`).
