# APEX INFINITY Documentation Hub

Welcome to the documentation for **APEX INFINITY (`V1`–`V40` / Project Chrysalis)**.  
For the interactive GitHub Pages showcase, open [`docs/index.html`](index.html).

---

## Core Architecture & Economics

| Document | Description |
| :--- | :--- |
| [**Architecture Guide**](ARCHITECTURE.md) | Layered `V1`–`V40` design, `ApexRuntimeContext` DI spine, lazy dispatch, and schema invariants |
| [**Chrysalis Master Architecture**](CHRYSALIS_ARCHITECTURE.md) | Complete Mermaid blueprint and module/solver index across `V1`–`V40` (`210` files, `0` cycles) |
| [**ACISO Subsystem**](ACISO.md) | Integrated Autonomous Cognitive Intelligence & Strategic Orchestration, 10-bucket budgets, and `aciso-metacog` |
| [**Learning System**](LEARNING.md) | Separate `invocation_experiences` vs `learnings`, FTS5 BM25+applicability+health retrieval, and `n/(n+4)` calibration |
| [**Security Model**](SECURITY_MODEL.md) | `auth-fsm` (`R0`–`R3`), `0700`/`0600` SQLite WAL, read-only zero-DB-create, and privacy filtering |

---

## Getting Started & Operations

| Document | Description |
| :--- | :--- |
| [**Installation Guide**](INSTALLATION.md) | `npx skills add`, `install-apex.sh`, `verify-install.sh`, and host compatibility matrix |
| [**Usage Guide**](USAGE.md) | `apex.py` single-command workflows, `/apex-infinity` invocation, and `omega/coordinator.py` modes |
| [**CLI Reference**](CLI_REFERENCE.md) | Authoritative commands across `apex.py`, `omega/coordinator.py`, `apex-kernel.py`, `apex-cetie.py`, `apex-learn.py`, and `apex-ml.py` |

---

## Verification, Evolution & Community

| Document | Description |
| :--- | :--- |
| [**Evaluation Lab**](EVALUATION.md) | `290` benchmark suites (`1,026/1,026`) + `195/195` preserved checks = `1,221/1,221` total |
| [**Release History**](RELEASE_HISTORY.md) | Version separation policy and verified V3–V18 Stage 26 milestones |
| [**Development Guide**](DEVELOPMENT.md) | Contributor workflow, invariants, and test commands |
| [**Community & Release**](COMMUNITY_AND_RELEASE.md) | Governance, release readiness, and PR workflow |
| [**Licensing Decision**](../LICENSING_DECISION.md) | Provenance audit and prepared MIT License recommendation |
