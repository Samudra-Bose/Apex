# Architecture Guide

APEX INFINITY (`V1`–`V40` / Project Chrysalis) runs on pure Python standard library (`skills/apex-infinity/scripts/`), unifying its deterministic `V1`–`V18` control plane (`scripts/apex-kernel.py`, `scripts/apex_common.py`) and `V20`–`V40` `omega/` intelligence/synthesis engines (`scripts/omega/`) behind one flat [`ApexRuntimeContext`](../skills/apex-infinity/scripts/omega/runtime_context.py) DI container and the [`apex.py`](../skills/apex-infinity/scripts/apex.py) facade.

See [CHRYSALIS_ARCHITECTURE.md](CHRYSALIS_ARCHITECTURE.md) for the complete `V1`–`V40` architecture diagram and engine table.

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

- `scripts/apex.py` provides one unified facade (`ApexSovereignFacade`) over `V1`–`V40` with zero-DB read-only defaults and fast `health` / `REFLEX` dispatch.
- `scripts/apex-kernel.py`, `apex-cetie.py`, `apex-{journal,learn,ml,eval}.py`, and `omega/coordinator.py` use two-phase lazy subcommand parsing via `scripts/cli_lazy.py`, and `v35`–`v40` OS layers defer heavy lower-layer construction until accessed.
- Canonical schemas (`96` contracts, `SCHEMA_VERSION = "7.0"`) live in `schemas/contracts.v7.json` and `scripts/kernel/common_ops.py` (`CANONICAL_CONTRACTS`), verified in parity by `scripts/skill-health.sh`.
- ACISO is internal to APEX INFINITY; ASOS is external and optional (`depends_on_asos=false`). Detailed module specs reside in `../skills/apex-infinity/references/`.
