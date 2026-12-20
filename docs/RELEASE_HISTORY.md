# Release & Version History

## Version Separation Policy

APEX INFINITY tracks five distinct technical dimensions independently:

1. **Architecture Version**: Currently **`V18`**.
2. **Implementation Stage**: Currently **`Stage 26`** (Operational Learning, Retrieval Ranking, Shrinkage Calibration & Persistence Hardening).
3. **Data Schema Version**: Currently **`7.0`** (`SCHEMA_VERSION` across core CLIs and `schemas/contracts.v7.json`; kept separate from architecture version and changed only when persistent data migration requires it).
4. **Canonical Contract Count**: Currently **`96`** contracts (`schemas/contracts.v7.json` synchronized with `CANONICAL_CONTRACTS` in `scripts/apex-kernel.py`).
5. **Evaluation Coverage**: Currently **`290`** Evaluation Lab suites (**`1026/1026`**) plus **`195/195`** preserved regression checks = **`1221/1221`** total checks.

## Verified Milestone Progression

- **Stages 0–21 (`V3`–`V16`)**: Foundational deterministic kernel, epistemic beliefs, CETIE efficiency layer, empirical ML routing, and compositional/decision frameworks (`250` suites, `1066/1066` checks at Stage 21).
- **Stage 22 (`V17`)**: Proof-carrying cognitive programs, assurance graphs, runtime invariant monitoring, and bounded delegation containment (`96` contracts).
- **Stage 23 (Engineering Revision)**: Consolidated `scripts/apex_common.py`, fixed V17 P0 assurance bugs, hardened SQLite (`0700`/`0600` + WAL + `37` indexes) and read-only `0`-DB-create invariants, and introduced lazy loading of `v11..v17` (`286` suites, `1166/1166` checks).
- **Stage 24 (ACISO Integration)**: Added 4-tier context caps, 10-bucket `--aciso` token budgets, compact protocol envelopes, validated caching, and 10-question/7-stage `aciso-metacog` (`287` suites, `1183/1183` checks).
- **Stage 25 (`V18`)**: Added `invocation_experiences`, cross-context `transfer-eval`, OR-token FTS5 retrieval, `V18_ERROR_TAXONOMY`, and `bench v17-vs-v18` (`289` suites, `1202/1202` checks).
- **Stage 26 (`V18` Operational Hardening)**: Wired `settle --record-experience -> preflight --context -> settle --applied-improved`, hardened `exp_id` privacy and `duplicate_exp_id` checks, added composite BM25+applicability+health re-ranking, implemented `n/(n+4)` shrinkage prediction calibration, and expanded metacog utility/contradiction gates (`290` suites, `1221/1221` checks).

- **Unified `apex.py` & `V20`–`V40` Omega Integration (Project Chrysalis)**: Unified `V1`–`V18` contracts with `V20`–`V40` `omega/` subsystems over `ApexRuntimeContext`, added `scripts/apex.py` Sovereign Facade, hardened SQLite lifecycles/indexes and privacy filters, achieved `0` AST defects / `0` Tarjan SCC cycles across `210` files, and trimmed `SKILL.md` to `2115` bytes (`<= 2500B`).

For full per-stage matrices, see [CHRYSALIS_ARCHITECTURE.md](CHRYSALIS_ARCHITECTURE.md) and [`references/APEX_IMPLEMENTATION_ROADMAP.md`](../skills/apex-infinity/references/APEX_IMPLEMENTATION_ROADMAP.md).
