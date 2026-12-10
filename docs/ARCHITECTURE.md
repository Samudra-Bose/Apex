# Architecture Guide

APEX INFINITY (V18, Stage 26) is organized as a modular monolith in pure Python standard library (`scripts/`), built around one authoritative deterministic control plane (`scripts/apex-kernel.py`) and one shared primitive library (`scripts/apex_common.py`).

## Six Cooperating Logical Planes

| Plane | Responsibility | Primary Components |
| :--- | :--- | :--- |
| **Control & Assurance** | Invocation FSM (`cog-fsm`), risk/authority boundaries (`auth-fsm`, `R0..R3`), formal specs, program manifests, assurance graphs, delegation containment | `scripts/apex-kernel.py`, `scripts/v17/*`, `scripts/apex_common.py` |
| **World & Evidence** | Hash-chained events, temporal state history, knowledge substrate, epistemic compilation, gap discovery, beliefs | `scripts/apex-journal.py`, `scripts/v14/temporal_world.py`, `scripts/v15/*` |
| **Strategic & Counterfactual** | Decision compilation, Pareto frontier, Minimax Regret, value of information, sensitivity, counterfactual prediction error | `scripts/apex-kernel.py` (`strategy`, `reason`), `scripts/v16/*`, `scripts/v14/causal_dynamics.py` |
| **Adaptive Agentic Orchestration** | Default single-path bias, cost-vs-gain checks, skill-local role manifests (`roles.json`), bounded SQLite leases, conflict detection | `agents/roles.json`, `scripts/efficiency/optimizers.py` (`evaluate_agent_cost`), `scripts/v11/autonomy.py`, `scripts/v13/organization.py` |
| **Persistent Learning & Meta-Intelligence** | Separate `invocation_experiences` and generalized `learnings`, FTS5 BM25+applicability retrieval, held-out `transfer-eval`, shrinkage calibration, `V18_ERROR_TAXONOMY` & anti-bloat metacog gates | `scripts/apex-learn.py`, `scripts/apex-ml.py`, `scripts/efficiency/optimizers.py` |
| **Resource & ACISO Economics** | 7 profiles (`NANO`..`MISSION_CRITICAL`), 4-tier context packing, 9/10-bucket budgets, validated caching, stopping controller | `scripts/apex-cetie.py`, `scripts/efficiency/profiles.py`, `scripts/efficiency/token_budget.py`, `scripts/apex_common.py` |

## Lazy Dispatch & Single Ownership

- `scripts/apex-kernel.py` lazy-loads `scripts/v11/`–`scripts/v17/` on subcommand dispatch while verifying `_V11_KEYS.._V17_KEYS` parity against package state maps.
- Canonical schemas (`96` contracts, `SCHEMA_VERSION = "7.0"`) live exclusively in `schemas/contracts.v7.json` and `scripts/apex-kernel.py` (`CANONICAL_CONTRACTS`), verified in parity by `scripts/skill-health.sh`.
- ACISO is internal to APEX INFINITY; ASOS is external and optional (`depends_on_asos=false`). Detailed historical specifications reside in `references/`.
