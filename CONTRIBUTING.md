# Contributing to APEX INFINITY

Thank you for helping strengthen APEX INFINITY. Please keep every change minimal, well-structured, security-hardened, and empirically verified.

## Repository Architecture

APEX INFINITY is a pure-Python standard-library modular monolith structured around one authoritative control plane:

- `SKILL.md`: Compact entry instructions (`<= 2500` bytes; manually invoked `/apex-infinity`).
- `scripts/apex_common.py`: Canonical zero-dependency shared helpers (strict JSON parsing, privacy/secret filters, SQLite `0700/0600` WAL connectors, compact protocol envelopes, cache validation, cached module imports).
- `scripts/apex-kernel.py`: Authoritative read-only policy kernel (`96` contracts, cognitive FSM, formal specs, program manifests, assurance graphs, 4-tier context packing, adaptive reasoning, Pareto/Minimax strategy).
- `scripts/apex-cetie.py` & `scripts/efficiency/`: Resource intelligence (`preflight`/`settle`, 9-bucket & 10-bucket ACISO token budgets, stopping gates, `aciso-metacog`, `cache-check`).
- `scripts/apex-learn.py`: Privacy-filtered persistent memory (`learnings`, FTS5 BM25+applicability retrieval, `invocation_experiences`, playbooks, transfer evaluation).
- `scripts/apex-ml.py`: Method statistics, UCB1/regret selection, empirical-Bayes shrinkage prediction calibration, and fail-closed policy governance.
- `scripts/apex-eval.py`: Evaluation lab runner helpers (`bench`, `outcome-eval`, failure clustering, fault propagation, matched baseline comparators).
- `scripts/apex-journal.py`: Hash-chained event ledger, temporal state tracking, knowledge graph, beliefs, leases, and forecasts.
- `scripts/v11/` .. `scripts/v17/`: Lazy-loaded domain engines for hierarchy, composition, organizational design, temporal prediction, scientific discovery, decision commitment, and proof-carrying assurance.
- `schemas/`: Canonical contracts (`contracts.v7.json`, `96` entries) and benchmark suite metadata (`benchmarks.v8.json`).
- `agents/`: Skill-local role manifests (`roles.json`, `repo-architect.md`, `research-specialist.md`, `quality-verifier.md`).
- `tests/`: Preserved suites (`eval-sovereign.sh` chain, `195` checks) and Evaluation Lab (`eval-lab.sh`, `290` suites).

## Development Environment

- **Python**: Python `3.10+` (verified on Python `3.14.10`; standard library only; optional `tiktoken` if locally installed).
- **OS**: Linux / POSIX environment (`bash`, `python3` with SQLite FTS5 enabled).

## Coding Standards & Module Ownership

1. Reuse `scripts/apex_common.py` for JSON parsing (`loads_strict_json`), bounds validation (`finite_float`, `strict_int`, `strict_bool`), privacy checks (`privacy_check`, `any_secret_text`), and SQLite connections (`connect_rw`, `connect_ro`). Do not duplicate validators or privacy regexes across scripts.
2. Preserve single authoritative ownership: never introduce a second kernel, second learning database, or competing policy engine.
3. Preserve lazy loading of `scripts/v11/`–`scripts/v17/` inside `scripts/apex-kernel.py` and keep CLI `--help` startup latencies fast.
4. Read-only commands (`retrieve`, `recommend`, `query`, `verify`, `telemetry`, `export`) must **never** create missing SQLite database files. Invalid inputs must fail before creating databases.
5. Keep `SKILL.md` strictly `<= 2500` bytes (verified by `scripts/skill-health.sh`).

## Contract & Schema Policy

- `schemas/contracts.v7.json` holds `96` canonical contracts checked by `scripts/skill-health.sh` and `apex-kernel.py schema-check`.
- Keep architecture version (`V18`) separate from data schema version (`SCHEMA_VERSION = "7.0"`). Bump `SCHEMA_VERSION` only when an incompatible data schema migration requires it.

## Required Verification Before Opening a PR

Run all checks from the repository root against isolated temporary paths (never commit `.db`, `-wal`, `-shm`, or `state/` runtime files):

```bash
python3 -m compileall -q skills/apex-infinity/scripts
bash skills/apex-infinity/scripts/skill-health.sh
python3 skills/apex-infinity/scripts/apex-eval.py bench v17-vs-v18
bash tests/run-all.sh
```

Ensure:
- Zero failing or skipped assertions (`1221/1221` across preserved + lab suites).
- `SKILL.md <= 2500` bytes and `0` dangling symlinks.
- Zero private paths, usernames, project identifiers, credentials, or raw transcripts anywhere in diffs or test fixtures.
- Existing backward-compatible CLI signatures and tests are preserved (never delete or weaken assertions).

## Pull Request Workflow

1. Inspect affected modules and confirm single-owner placement.
2. Implement the minimal coherent fix or evolution with unit + adversarial test coverage in `tests/eval-lab.sh`.
3. Update relevant documentation under `docs/` and `references/` (matching observed counts exactly).
4. Submit PR summarizing problem, architectural rationale, exact commands run, and verification outputs.
