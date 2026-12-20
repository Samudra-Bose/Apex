# APEX INFINITY CLI & Script Reference

Entry points live under [`skills/apex-infinity/scripts/`](../skills/apex-infinity/scripts/) (`apex.py`, `omega/coordinator.py`, and classic `apex-*.py`) and run on Python 3 standard library + POSIX `bash`. Repository packaging helpers live under [`scripts/`](../scripts/) and [`tests/`](../tests/).

---

## 0. Unified Coding-Agent Facade & Omega Coordinator

| Script / Command | Purpose |
|---|---|
| `python3 skills/apex-infinity/scripts/apex.py <cmd> [-c] [--format json\|human]` | Single-entrypoint facade (`auto \| map \| diagnose \| strategize \| verify \| repair \| pack \| health \| bench`) with zero-DB read-only defaults |
| `PYTHONPATH=skills/apex-infinity/scripts python3 skills/apex-infinity/scripts/omega/coordinator.py --v35 <cmd>` | V35 CHRONOS-COMPRESS (`v35-pack`, `v35-fold-trace`, `v35-compact-history`, `v35-audit-tokens`) |
| `PYTHONPATH=skills/apex-infinity/scripts python3 skills/apex-infinity/scripts/omega/coordinator.py --v34 <cmd>` | V34 OMEGA-SYNTHESIS (`v34-autopilot`, `v34-repair`, `v34-merge`, `v34-recall`, `v34-certify`, `v34-arena`) |
| `PYTHONPATH=skills/apex-infinity/scripts python3 skills/apex-infinity/scripts/omega/coordinator.py --v33 <cmd>` | V33 AION (`v33-map`, `v33-diagnose`, `v33-strategize`, `v33-verify`, `v33-audit`, `v33-goal-status`) |
| `python3 skills/apex-infinity/scripts/apex_ast_audit.py --fail-on-defects --summary-only` | Static AST hygiene, SQLite handle lifecycle, undefined symbols & Tarjan SCC cycle gate |

---

## 1. Repository Packaging & Verification Commands (From Repo Root)

| Command | Purpose |
|---|---|
| `bash scripts/install-apex.sh --scope global` | Install `skills/apex-infinity` into `~/.gemini/config/skills/apex-infinity` (or `--target DIR`) with pre-overwrite backup and `state/` preservation |
| `bash scripts/install-apex.sh --scope project --target /path/to/repo` | Install into `<repo>/.agents/skills/apex-infinity` |
| `bash scripts/install-apex.sh --upgrade` | Upgrade an existing installation while preserving `state/` |
| `bash scripts/install-apex.sh --remove` | Remove an installed copy of `apex-infinity` |
| `bash scripts/verify-install.sh [TARGET_DIR]` | Verify skill structure, `compileall`, `skill-health.sh`, schema contracts, CETIE preflight, and `v17-vs-v18` benchmark |
| `bash tests/run-all.sh` | Run full repository verification: bytecode compilation, `skill-health.sh`, `verify-install.sh`, isolated installer lifecycle test, and all 290 Evaluation Lab suites |

---

## 2. Executive Kernel (`skills/apex-infinity/scripts/apex-kernel.py`)

Entry point: [`skills/apex-infinity/scripts/apex-kernel.py`](../skills/apex-infinity/scripts/apex-kernel.py)

| Subcommand | Description |
|---|---|
| `schema-check --list` | Verify canonical contract registry (`96` contracts, schema `7.0`) |
| `fsm` / `cog-fsm` | Validate task lifecycle and cognitive FSM state transitions |
| `auth-fsm` | Validate operation authorization transitions (`R0..R3`) |
| `formal-spec` / `program-manifest` | Compile formal task specifications and proof-carrying program manifests |
| `context-pack` | Pack context into 4-tier bounded token envelopes |
| `reason` / `strategy` | Select adaptive reasoning modes and evaluate Pareto / Minimax Regret strategies |
| `assurance-graph` / `delegation-assure` | Validate evidence assurance graphs and bounded delegation contracts |

---

## 3. Experience, Learning & Retrieval (`skills/apex-infinity/scripts/apex-learn.py`)

Entry point: [`skills/apex-infinity/scripts/apex-learn.py`](../skills/apex-infinity/scripts/apex-learn.py)

| Subcommand | Description |
|---|---|
| `experience record` | Record a privacy-filtered, bounded invocation experience (separate from lesson admission) |
| `experience query` | Query recorded invocation experiences |
| `after-action` | Submit a privacy-filtered lesson candidate from an invocation outcome |
| `learning-assure admit` | Admit a generalized lesson candidate only after evidence, provenance, and privacy checks pass |
| `retrieve --query "..."` | Run BM25 / FTS5 retrieval over generalized lessons with applicability & health re-ranking |
| `evaluate` / `retire` | Track applied lesson effectiveness and retire stale/harmful lessons |

Default persistence path: `skills/apex-infinity/state/` (SQLite WAL mode with `0700` dir / `0600` file permissions when initialized at runtime).

---

## 4. Machine Learning & Calibration (`skills/apex-infinity/scripts/apex-ml.py`)

Entry point: [`skills/apex-infinity/scripts/apex-ml.py`](../skills/apex-infinity/scripts/apex-ml.py)

| Subcommand | Description |
|---|---|
| `predict-method record` / `recommend` | Record method outcomes and compute signed prediction residual (`predicted_score - actual_score`) with conservative `n / (n + 4)` shrinkage calibration |
| `calibrate` | Compute Brier score and Expected Calibration Error (ECE) diagnostics |
| `policy evaluate` | Evaluate policy routing and fail-closed promotion/rollback gates |
| `evaluate` | Run ML policy and prediction evaluation checks |

---

## 5. Cognitive Efficiency & CETIE (`skills/apex-infinity/scripts/apex-cetie.py`)

Entry point: [`skills/apex-infinity/scripts/apex-cetie.py`](../skills/apex-infinity/scripts/apex-cetie.py)

| Subcommand | Description |
|---|---|
| `preflight` | Single-shot startup: select profile, pipeline stages, FTS5 lessons, and skill routing |
| `settle` | Single-shot teardown: efficiency reflection, stop gate, and privacy-safe experience/lesson telemetry |
| `budget` | Evaluate hierarchical 9-bucket or ACISO 10-bucket token budgets |
| `aciso-metacog` | Run 10-question / 7-stage ACISO metacognitive anti-bloat and utility gate |

---

## 6. Evaluation Laboratory (`apex-eval.py` & `eval-lab.sh`)

Entry points:
- [`skills/apex-infinity/scripts/apex-eval.py`](../skills/apex-infinity/scripts/apex-eval.py)
- [`skills/apex-infinity/tests/eval-lab.sh`](../skills/apex-infinity/tests/eval-lab.sh)

| Command | Description |
|---|---|
| `python3 skills/apex-infinity/scripts/apex-eval.py bench v17-vs-v18` | Run comparative V17 vs V18 benchmark assertions |
| `bash skills/apex-infinity/tests/eval-lab.sh` | Run the full Evaluation Lab (`290` suites: `1026` lab assertions + `195` preserved checks = `1221` checks) |
| `bash skills/apex-infinity/scripts/skill-health.sh` | Verify `SKILL.md` byte budget (`<= 2500` bytes), `96` contracts, `3` agent roles, and symlink integrity |

---

## 7. Further Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) and [CHRYSALIS_ARCHITECTURE.md](CHRYSALIS_ARCHITECTURE.md) — `V1`–`V40` architecture, `ApexRuntimeContext`, and engine map
- [USAGE.md](USAGE.md) — Manual `/apex-infinity` invocation patterns and workflows
- [INSTALLATION.md](INSTALLATION.md) — `npx skills add`, `install-apex.sh`, and manual installation
