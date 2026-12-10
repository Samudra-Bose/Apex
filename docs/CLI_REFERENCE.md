# APEX INFINITY CLI & Script Reference

All skill runtime scripts live under [`skills/apex-infinity/scripts/`](../skills/apex-infinity/scripts/) and run on Python 3 standard library + POSIX `bash`. Repository packaging helpers live under [`scripts/`](../scripts/) and [`tests/`](../tests/).

---

## 1. Repository Packaging & Verification Commands

| Command | Purpose |
|---|---|
| `bash scripts/install-apex.sh --scope global` | Install `skills/apex-infinity` into `~/.gemini/config/skills/apex-infinity` (or `--target DIR`) with pre-overwrite backup and `state/` preservation |
| `bash scripts/install-apex.sh --scope project --target /path/to/repo` | Install into `<repo>/.agents/skills/apex-infinity` |
| `bash scripts/install-apex.sh --upgrade` | Upgrade an existing installation while preserving `state/` |
| `bash scripts/install-apex.sh --remove` | Remove an installed copy of `apex-infinity` |
| `bash scripts/verify-install.sh [TARGET_DIR]` | Verify skill structure, `compileall`, `skill-health.sh`, schema contracts, CETIE preflight, and `v17-vs-v18` benchmark |
| `bash tests/run-all.sh` | Run full repository verification: bytecode compilation, `skill-health.sh`, `verify-install.sh`, isolated installer lifecycle test, and all 290 Evaluation Lab suites |

---

## 2. Executive Kernel (`apex-kernel.py`)

Entry point: [`skills/apex-infinity/scripts/apex-kernel.py`](../skills/apex-infinity/scripts/apex-kernel.py)

| Subcommand | Description |
|---|---|
| `schema-check --list` | Verify canonical contract registry (`96` contracts, schema `7.0`) |
| `fsm --help` | Inspect or run Cognitive FSM state transitions |
| `pipeline --help` | Execute or inspect the unified cognitive pipeline |
| `gate --help` | Run deterministic authorization / boundary checks |
| `status` | Report kernel, schema, and active state health |

---

## 3. Experience, Learning & Retrieval (`apex-learn.py`)

Entry point: [`skills/apex-infinity/scripts/apex-learn.py`](../skills/apex-infinity/scripts/apex-learn.py)

| Subcommand | Description |
|---|---|
| `experience record ...` | Record a privacy-filtered, bounded invocation experience (separate from lesson admission) |
| `experience list` | List recorded invocation experiences |
| `lesson admit ...` | Admit a generalized lesson candidate only after evidence & privacy checks pass |
| `retrieve --query "..."` | Run BM25 / FTS5 retrieval over generalized lessons with applicability filtering |
| `stats` | Inspect experience, lesson, and negative-transfer counters |

Default persistence path: `skills/apex-infinity/state/` (SQLite WAL mode with `0700` dir / `0600` file permissions when initialized at runtime).

---

## 4. Machine Learning & Calibration (`apex-ml.py`)

Entry point: [`skills/apex-infinity/scripts/apex-ml.py`](../skills/apex-infinity/scripts/apex-ml.py)

| Subcommand | Description |
|---|---|
| `predict ...` | Score strategy/policy candidates with uncertainty bounds |
| `calibrate ...` | Compute signed prediction residual (`predicted_score - actual_score`), small-sample conservative bias correction, and drift checks |
| `policy-eval ...` | Evaluate policy routing against held-out outcomes |

---

## 5. Cognitive Efficiency & CETIE (`apex-cetie.py`)

Entry point: [`skills/apex-infinity/scripts/apex-cetie.py`](../skills/apex-infinity/scripts/apex-cetie.py)

| Subcommand | Description |
|---|---|
| `preflight` | Run single-shot token budget, complexity, and context-tier preflight |
| `settle` | Settle invocation resource accounting and experience-recording eligibility |
| `budget --help` | Inspect or compute Pareto token allocation across reasoning tiers |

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

- [ARCHITECTURE.md](ARCHITECTURE.md) — Six-plane architecture, V11–V18 modules, and ACISO integration
- [USAGE.md](USAGE.md) — Manual `/apex-infinity` invocation patterns and workflows
- [INSTALLATION.md](INSTALLATION.md) — `npx skills add`, `install-apex.sh`, and manual installation
