# APEX INFINITY — World Model, Representation, Shift & Capabilities

## 1. Versioned Environment Snapshots (`apex-kernel.py world-snapshot`)
- Captures root rules, manifests, OS/Python, git branch/HEAD/dirty file digests, and a deterministic `snapshot_hash`.
- Detects drift against `--baseline` (`stale`, `head_changed`, `dirty_delta`); `problem-model` separates `observed | inferred | assumed | predicted | simulated` states across `10` problem classes, and `distribution-shift` flags domain/environment/constraint mismatches.

## 2. Capability Lifecycle & Tool Gateway (`gateway` + `cap`)
- **Strict Lifecycle**: `UNKNOWN -> DISCOVERED -> CONFIGURED -> PROBED -> VERIFIED | DEGRADED | UNAVAILABLE | REVOKED | STALE`.
- `CONFIGURED` cannot jump to `VERIFIED` without `PROBED`; `REVOKED` is terminal; `cap query` flags expired active entries as `effective_state: STALE`.
- **Governed Tool Gateway** (`gateway select`): Rejects non-executable states (`CONFIGURED`, `STALE`, `REVOKED`), blocks weaker silent fallback substitutions (`fallback_equivalence_ok: false`), and blocks explicit `"authorized": false` even on `R0/R1`.

## 3. Simulation vs Reality Invariant
- `simulate` models assumed uncertainty bounds (`seeded_monte_carlo` or `qualitative_scenario_analysis`) clearly labeled as forecasts, **never** real-world verification evidence.
