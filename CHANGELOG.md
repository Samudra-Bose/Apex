# Changelog

Version history reconstructed from verified milestone artifacts (`references/APEX_IMPLEMENTATION_ROADMAP.md`, `docs/CHRYSALIS_ARCHITECTURE.md`, and `references/APEX_EVALUATION.md`). Tracked dimensions remain distinct across architecture generation (`V1`–`V40`), implementation stages, and core schema (`7.0`).

## [V40 — Project Chrysalis] — Unified `apex.py` Sovereign Facade, Omega V20–V40 Release & System-Wide Optimization
- **Added (`apex.py` & `ApexSovereignFacade`)**: Introduced unified 9-command coding-agent CLI (`auto | map | diagnose | strategize | verify | repair | pack | health | bench`) with two-phase lazy dispatch, `-c`/`--compact`, `--format json|human`, read-only zero-DB-create parity, and `is_authorization_grant = False` invariance across every output.
- **Unified (`V20`–`V40` Omega Stack over `ApexRuntimeContext`)**: Shipped full acyclic `omega/` runtime (`129` modules, `0` Tarjan SCC cycles): `V33 AION` (Ollivier-Ricci curvature, simplicial homology, Do-Calculus + Causal Shapley, DBM + Lazy `QF_IDL` DPLL(T), `ProcessIsolatedSandbox` batched CEGIS `ddmin`), `V34 OMEGA-SYNTHESIS` (SyGuS AST repair, Merkle PCPC, Assume-Guarantee 3-way semantic AST merge, Hybrid BM25+AST+Spectral memory, `ApexSWEArena`), `V35 CHRONOS-COMPRESS` (prefix-cache-safe Tier-0 lossless token packing & log folding), and `V36`–`V40` RKHS/Krylov/RK4/Lyapunov engines bridged cleanly with `V1`–`V18` via `UnifiedArchitectureBridge`.
- **Hardened & Audited**: Added `apex_ast_audit.py` static hygiene + Tarjan SCC gate (`210` files, `0` defects, `0` cycles), eliminated `f-string` SQL interpolations and unclosed SQLite handles, hardened symlink/home-path/secret checks across `security-scan.py`, `install-apex.sh`, and `verify-install.sh`, and fixed verified `V19`–`V35` edge cases (`v30_os.eigen`, `pcif`/`gpsdf`/`gwsif` contracts, single-pass `EvidenceLedger` chain verification, `executemany` CPG batching, and `allow_nan=False`).
- **Optimized**: Reduced cold CLI startup latencies (`48.9%`–`78.6%` faster via two-phase lazy parsing, `emit_fast_json` fast-path spoof check, and fast-skip SQLite DDL/meta initialization), `ApexSovereignFacade` `health` (`212ms -> 74ms`), lazy `@property` V35–V40 OS construction (`os_init` `4.90ms -> 0.10ms`), and SyGuS/`ProcessIsolatedSandbox` batch status probing.
- **Compact Kernel**: Refined `skills/apex-infinity/SKILL.md` to `2,115` bytes (`<= 2500B`, `self_contained=true`, `depends_on_asos=false`, `96` canonical contracts).


## [V18 — Stage 26] — Operational Learning, Retrieval Ranking, Shrinkage Calibration & Persistence Hardening
- **Added (`P0` Invoke-to-Experience Loop)**: Wired `apex-cetie.py settle` (`--record-experience`, `--reasoning-method`, `--source-domain`, `--failure-taxonomy`, `--applied-learn-ids`, `--applied-improved`/`--applied-failed`) cleanly into `apex-learn.py record_experience()` across `success`, `partial`, `failure`, `blocked`, and `recovered` outcomes while keeping `invocation_experiences` separate from universal lesson promotion (`--no-lesson` skips `learnings` without skipping experience capture). Added `--context` applicability pass-through on `apex-cetie.py preflight` and `apex-learn.py retrieve`.
- **Hardened (`P1` Identity & Privacy)**: Added `_validate_exp_id()` in `scripts/apex-learn.py` (`^[A-Za-z0-9._-]{1,64}$` + `_privacy_check` on caller-supplied IDs and `--project-terms`) and transactional `duplicate_exp_id` pre-checks with `0`-DB-create fail-closed behavior and `0700`/`0600` DB/WAL/SHM enforcement.
- **Improved (`P1` Retrieval Intelligence)**: Upgraded `retrieve_learnings()` in `scripts/apex-learn.py` with `learning_effectiveness` left-joins and composite Python re-ranking (contiguous phrase match, token coverage, `-bm25` score, `--context` applicability overlap boost/mismatch penalty, usefulness boost, and contradiction/stale/harmful penalties).
- **Improved (`P1` Calibration)**: Upgraded `cmd_predict_method` (`recommend`) in `scripts/apex-ml.py` to formalize `prediction_residual = predicted_score - actual_score`, apply empirical-Bayes shrinkage `n / (n + 4.0)` (`small_sample_damped = n < 3`), compute `residual_std_error`, and label scope `mean_signed_bias_only_not_full_probabilistic`. Adjusted `bench_v18_recursive` in `tests/eval-lab.sh` to validate both `n=1` damping and `n=4` shrinkage recalibration.
- **Improved (`P1` Metacognitive Quality)**: Extended `evaluate_aciso_metacog()` in `scripts/efficiency/optimizers.py` with `contradicts_prior_verified_policy`, `expected_utility_gain` vs `implementation_cost` (`utility_does_not_exceed_cost`), `repeated_failures >= 2 -> ESCALATE_REPEATED_FAILURE`, and `stale_lessons_detected`.
- **Verification**: `EVAL_LAB_SUMMARY: SUITES=290 PASS=1026 FAIL=0` + `195/195` preserved = `1221/1221` checks (`Stage26OperationalBench: PASS=18 FAIL=0`); `SKILL.md` `2374` bytes (`<= 2500B`); `96` canonical contracts (`SCHEMA_VERSION = "7.0"`).

## [V18 — Stage 25] — Recursive Adaptive Intelligence & Persistent Meta-Learning
- Added `invocation_experiences` table + `idx_inv_exp_cat_out` index and `experience record|transfer-eval|query` CLI in `scripts/apex-learn.py`, cross-context held-out `transfer-eval` (`TRANSFER_VALIDATED`, `INSUFFICIENT_SAMPLE`, `NEGATIVE_TRANSFER_ROLLED_BACK`), and fixed multi-word FTS5 tokenization in `retrieve_learnings()`.
- Added signed prediction-bias tracking and `decision_drift_detected` in `scripts/apex-ml.py`.
- Added `V18_ERROR_TAXONOMY` (`13` failure classes) and anti-bloat proposal gates to `evaluate_aciso_metacog()`.
- Implemented matched deterministic baseline comparator `apex-eval.py bench v17-vs-v18` (`4/4` vs `0`, explicitly marked synthetic/matched).
- Verification snapshot: `289` Evaluation Lab suites (`1007/1007`) + `195/195` preserved = `1202/1202`.

## [Stage 24] — ACISO Integrated Cognitive & Token-Minimized Architecture
- Integrated **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) directly into APEX INFINITY (`287` lab suites, `1183/1183` checks):
  - `scripts/apex_common.py`: `build_compact_protocol()` (Section 3.5 compact handoff envelope) and `evaluate_validated_cache()` (`HIT` | `STALE` | `INVALIDATED` | `UNAUTHORIZED`).
  - `scripts/apex-kernel.py`: 4-tier context gating (`context-pack --max-context-tier TIER_0..TIER_3`), Layer C adaptive reasoning selector flags + `compact_reasoning_record`, and Layer F `compact_decision_record` in `cmd_strategy`.
  - `scripts/efficiency/token_budget.py` & `scripts/apex-cetie.py`: `ACISO_BUCKETS` (`10` token categories + reserved verification tokens via `budget --aciso`), `aciso-metacog` (10-question / 7-stage controller + kernel auth immutability lock), and `cache-check`.

## [Stage 23] — System-Wide Engineering Revision
- Created unified zero-dependency `scripts/apex_common.py` consolidating strict validators, privacy/secret filters (`[:=]` delimiter hardening), WAL/`0700`/`0600` SQLite connectors, uniform `-c/--compact` and `--format json|human`, and `sys.modules`-cached sibling loading.
- Fixed V17 P0 proof-inflation, `decision_graph` `REQUIRES`/`AUTHORIZES` bugs, `delegation_runtime` `executed_capabilities` checks, and `assurance-budget` debt/reversibility handling.
- Added `37` SQLite `idx_*` indexes across `eval`/`ml`/`learn`/`journal`, read-only and missing-DB zero-DB-creation invariants, lazy loading of `scripts/v11/`–`scripts/v17/` in `apex-kernel.py`, and `RevisionRegressionBench` (`286` lab suites, `1166/1166`).

## [V17 — Stage 22] — Proof-Carrying Intelligence, Formal Cognitive Assurance & Verified Autonomy
- Added `scripts/v17/` (`formal_spec.py`, `program_assurance.py`, `decision_graph.py`, `delegation_runtime.py`, `control.py`), `formal-spec`, `program-manifest`, `assurance-graph`, `delegation-assure`, `invariant-monitor`, `assurance-case` (`15`-level vocabulary), `v17-route`, `journal assurance-event`, `learn learning-assure`, `cetie assurance-budget`, `ml meta-assurance-govern`, and `bench v16-vs-v17` (`96` canonical contracts, `SCHEMA_VERSION = "7.0"`).

## [Stages 0–21 / V3–V16 Foundations]
- Progressive evolution across core kernel (`cog-fsm`, `auth-fsm`, `dag`, `strategy`), `apex-journal.py`, `apex-learn.py`, CETIE (`apex-cetie.py`), V8 empirical evaluation (`apex-eval.py`, `apex-ml.py`), V9–V10 epistemic & skill composition (`v11`–`v16` domain packages).
