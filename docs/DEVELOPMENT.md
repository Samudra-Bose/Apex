# Development Guide

## Module Ownership Map

| File | Primary Responsibility |
| :--- | :--- |
| `scripts/apex_common.py` | Shared validators, privacy filter, WAL SQLite connectors, JSON/human emitters, compact envelopes, cache checks, cached sibling loader |
| `scripts/apex-kernel.py` | Kernel CLI (`96` contracts, FSMs, formal specs, program manifests, 4-tier `context-pack`, `reason`, `strategy`, lazy `v11..v17` dispatch) |
| `scripts/apex-cetie.py` & `scripts/efficiency/` | Profiles, 9/10-bucket budgets, `preflight`/`settle`, `aciso-metacog`, `cache-check`, `compress-output` |
| `scripts/apex-learn.py` | Persistent experiences, generalized lessons, FTS5 BM25+applicability retrieval, playbooks, transfer validation |
| `scripts/apex-ml.py` | Predictive method stats, empirical-Bayes shrinkage calibration, policy evaluation & rollback |
| `scripts/apex-eval.py` | Benchmark runner (`benchmarks.v8.json`), matched comparisons (`bench v17-vs-v18`), FMEA/RCA evaluation |
| `scripts/apex-journal.py` | Hash-chained journal ledger, beliefs, temporal world state, knowledge graph, leases |
| `scripts/v11/`–`scripts/v17/` | Domain-specific reasoning, synthesis, organization, temporal prediction, scientific discovery, decision, and assurance modules |

## Adding Tests & Contracts Without Bloat

- Keep all new unit, integration, and adversarial checks cleanly inside `tests/eval-lab.sh` (`eval-lab.sh` must remain runnable from any clone against `/tmp` fixtures with zero side effects on `state/`).
- Preserve all `96` canonical contract assertions (`tests/eval-lab.sh`, `scripts/skill-health.sh`) unless an intentional schema migration is coordinated across `schemas/contracts.v7.json`, `scripts/apex-kernel.py`, and `scripts/skill-health.sh`.
- Never write runtime `.db` files into the git working tree (`state/` stores `.gitkeep` placeholders only).
