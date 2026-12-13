<div align="center">

<img src="docs/assets/hero-banner.svg" alt="APEX INFINITY — Proof-Carrying Cognitive Intelligence & ACISO Strategic Orchestration" width="100%" />

<p>
  <img src="https://img.shields.io/badge/Architecture-V18%20(Stage%2026)-3B82F6?style=flat-square" alt="Architecture V18 Stage 26" />
  <img src="https://img.shields.io/badge/Schema-v7.0%20(96%20Contracts)-8B5CF6?style=flat-square" alt="Schema v7.0 - 96 Contracts" />
  <img src="https://img.shields.io/badge/Runtime-Python%203.10%2B%20Stdlib%20%7C%20SQLite%20FTS5-06B6D4?style=flat-square" alt="Python 3.10+ Stdlib" />
  <img src="https://img.shields.io/badge/Verification-1%2C221%2F1%2C221%20Checks%20Passing-10B981?style=flat-square" alt="1221/1221 Checks Passing" />
  <img src="https://img.shields.io/badge/License-Pending%20MIT%20Approval-64748B?style=flat-square" alt="License Pending Approval" />
</p>

<p>
  <a href="#quickstart">Quickstart</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#intelligence-lifecycle">Lifecycle</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="docs/index.html">Interactive Showcase</a> ·
  <a href="SECURITY.md">Security</a>
</p>

</div>

---

## What is APEX INFINITY?

**APEX INFINITY** is a standalone, proof-carrying cognitive intelligence and strategic orchestration skill (`/apex-infinity`) for coding agents. Built entirely on the **Python 3.10+ standard library**, **SQLite FTS5**, and POSIX **bash**, it adds a deterministic control plane, formal specification checking, resource-aware token budgeting, and privacy-filtered cross-invocation learning around coding-agent workflows—without external dependencies or background daemons.

> **Product Identity Boundaries**
> - **APEX INFINITY** is the standalone product ([`skills/apex-infinity/`](skills/apex-infinity/)).
> - **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) is an **integrated internal subsystem** inside APEX INFINITY ([`docs/ACISO.md`](docs/ACISO.md)).
> - **ASOS** is an **external, optional** orchestration system (`depends_on_asos=false`). APEX operates independently of ASOS or host-specific plugins.

---

## The Problem It Addresses

Coding agents excel at localized code edits, yet frequently fail on unfamiliar, multi-step engineering tasks:
- Editing files before formalizing constraints, invariants, or acceptance criteria.
- Exhausting context budgets on unstructured file reads and verbose tool outputs.
- Repeating past failure modes across sessions—or conversely, polluting future prompts with raw transcripts, private paths, or secrets.
- Overclaiming confidence without empirical calibration or independent verification gates.

APEX INFINITY addresses these failure modes with explicit finite-state control, typed contracts, empirical-Bayes calibration, and verifiable execution boundaries.

---

## Architecture

APEX INFINITY operates as a modular monolith governed by a single deterministic control plane ([`scripts/apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py)) and shared primitive library ([`scripts/apex_common.py`](skills/apex-infinity/scripts/apex_common.py)).

![APEX INFINITY Six-Plane Architecture](docs/assets/architecture.svg)

| Plane | Responsibility | Primary Components |
| :--- | :--- | :--- |
| **Control & Assurance** | `cog-fsm` & `auth-fsm` (`R0`–`R3`), formal specs, program manifests, assurance graphs | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v17/`](skills/apex-infinity/scripts/v17/), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) |
| **World & Evidence** | Hash-chained audit journal, temporal world state, epistemic gap & contradiction tracking | [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py), [`v14/`](skills/apex-infinity/scripts/v14/), [`v15/`](skills/apex-infinity/scripts/v15/) |
| **Strategic & Counterfactual** | Pareto frontier, Minimax Regret, value of information, sensitivity, counterfactual error | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v16/`](skills/apex-infinity/scripts/v16/), [`causal_dynamics.py`](skills/apex-infinity/scripts/v14/causal_dynamics.py) |
| **Adaptive Agentic Orchestration** | Default single-path bias, cost-vs-gain gate, skill-local role manifests, bounded SQLite leases | [`roles.json`](skills/apex-infinity/agents/roles.json), [`v11/`](skills/apex-infinity/scripts/v11/), [`v13/`](skills/apex-infinity/scripts/v13/) |
| **Persistent Learning & Calibration** | Separate `invocation_experiences` & `learnings`, FTS5 BM25 retrieval, `n/(n+4)` shrinkage, anti-bloat | [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) |
| **ACISO & Resource Economics** | `NANO`..`MISSION_CRITICAL` profiles, 4-tier context packing, 10-bucket budgets, stop controller | [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`efficiency/`](skills/apex-infinity/scripts/efficiency/) |

---

## Intelligence Lifecycle

Every explicit `/apex-infinity` invocation follows a bounded, inspectable lifecycle rather than open-ended freeform execution:

```mermaid
flowchart LR
    A["User Objective"] --> B["Preflight & Problem Modeling"]
    B --> C["Belief & Cognitive State"]
    C --> D["FTS5 Memory & Knowledge"]
    D --> E["Reasoning & Strategy Synthesis"]
    E --> F["Workflow & Assurance Spec"]
    F --> G["Governed Execution (R0-R3)"]
    G --> H["Evidence & Verification"]
    H --> I["Privacy-Filtered Settle & Learn"]
```

1. **Preflight & Context Retrieval**: `apex-cetie.py preflight` and `apex-learn.py` classify complexity/risk (`NANO`–`MISSION_CRITICAL`), allocate a 10-bucket ACISO token budget, and retrieve prior vetted lessons via composite BM25 + applicability + health ranking.
2. **Formal Specification & Strategy**: `apex-kernel.py` enforces `cog-fsm` transitions, builds formal specs/manifests, and evaluates alternatives via Pareto/Minimax Regret and UCB1 method selection.
3. **Governed Execution & Verification**: Actions respect `auth-fsm` (`R0`–`R3`) boundaries, runtime invariant checks, and bounded delegation leases (`roles.json`).
4. **Settle & Empirical Calibration**: `settle` records compact `invocation_experiences`, filters secrets/paths before any lesson promotion, updates `n/(n+4)` shrinkage calibration residuals, and runs anti-bloat metacognitive gates.

---

## Mathematical & Machine-Learning Capabilities

APEX INFINITY performs deterministic decision math and empirical online calibration without fine-tuning LLM weights:

- **Multi-Criteria Decision Theory**: Pareto dominance filtering, Minimax Regret scoring, Value of Information (VoI), and sensitivity analysis ([`v16/`](skills/apex-infinity/scripts/v16/)).
- **Bandit Method Selection**: UCB1 and regret-minimizing method selection backed by empirical task-family outcome history ([`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py)).
- **Empirical-Bayes Shrinkage Calibration**: Tracks signed prediction residuals (`predicted_score - actual_score`) with conservative `n / (n + 4)` shrinkage to prevent overconfidence on small sample sizes.
- **Composite FTS5 Retrieval**: Combines SQLite FTS5 BM25 lexical relevance, task-family applicability, and lesson health/effectiveness scoring ([`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py)).

---

## Governance, Security & Verification Boundaries

- **96 Canonical Contracts (`SCHEMA_VERSION = "7.0"`)**: Synchronized between [`contracts.v7.json`](skills/apex-infinity/schemas/contracts.v7.json) and `apex-kernel.py`, enforced by [`skill-health.sh`](skills/apex-infinity/scripts/skill-health.sh).
- **Read-Only Zero-DB-Create Invariant**: Read-only queries (`retrieve`, `recommend`, `query`, `verify`, `telemetry`, `export`) never create missing SQLite databases.
- **Database Hardening**: `0700` directory / `0600` file permissions, SQLite WAL mode, and `37` schema indexes.
- **Privacy Filtering**: Credentials, private OS home paths, `--project-terms`, and raw transcripts are blocked from durable learning stores and audited via [`scripts/security-scan.py`](scripts/security-scan.py).
- **Skill Size Cap**: [`skills/apex-infinity/SKILL.md`](skills/apex-infinity/SKILL.md) is capped at `<= 2500` bytes.

---

## Architectural Evolution

APEX INFINITY separates **publicly released milestones** from experimental candidate research:

| Milestone | Scope | Status | Verification |
| :--- | :--- | :--- | :--- |
| **V3–V16 (Stages 0–21)** | Deterministic kernel, epistemic beliefs, CETIE budgets, decision & causal engines | Released | `250` suites, `1,066/1,066` checks |
| **V17 (Stage 22)** | Proof-carrying cognitive programs, assurance graphs, bounded delegation | Released | `96` canonical contracts |
| **Stage 23 (Revision)** | `apex_common.py` consolidation, `0700`/`0600` SQLite WAL, lazy `v11..v17` loading | Released | `286` suites, `1,166/1,166` checks |
| **Stage 24 (ACISO)** | 4-tier context caps, 10-bucket `--aciso` budgets, `aciso-metacog` | Released | `287` suites, `1,183/1,183` checks |
| **V18 (Stages 25–26)** | `invocation_experiences`, `transfer-eval`, FTS5 re-ranking, `n/(n+4)` calibration | **Current Public Release** | `290` Lab suites (`1,026/1,026`) + `195/195` checks = **`1,221/1,221`** |

> **Note on Candidate Architecture**: Experimental Omega and post-V18 research modules are developed separately in isolated candidate workspaces and are not part of the public `V18 (Stage 26)` release until independently validated and merged.

---

## Quickstart

### 1. Install the Publicly Supported Skill

```bash
# Via Agent Skills CLI
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from a local clone with transactional staging, automatic backup, and post-install verification:

```bash
git clone https://github.com/Samudra-Bose/Apex.git
cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
```

### 2. Run the Full Verification Suite

```bash
bash tests/run-all.sh
```

### 3. Invoke in Your Coding Agent

Invoke `/apex-infinity` manually inside **Gemini CLI** or **Antigravity** (verified), or **Claude Code / Codex CLI / Cursor / Windsurf** (Agent Skills layout compatible; live host UI invocation unverified—see [`docs/INSTALLATION.md`](docs/INSTALLATION.md)).

```text
/apex-infinity <complex debugging, architecture, or multi-file engineering objective>
```

---

## Documentation

| Guide | Focus |
| :--- | :--- |
| [**Documentation Hub**](docs/README.md) | Complete index and reading paths |
| [**Architecture**](docs/ARCHITECTURE.md) | Six-plane design, lazy dispatch, and single control plane |
| [**ACISO Subsystem**](docs/ACISO.md) | Token economics, 10-bucket budgets, and metacognition |
| [**Usage Guide**](docs/USAGE.md) | End-to-end `preflight -> specify -> verify -> settle` workflow |
| [**CLI Reference**](docs/CLI_REFERENCE.md) | Kernel, CETIE, Learn, ML, and Journal commands |
| [**Learning System**](docs/LEARNING.md) | Privacy filtering, FTS5 retrieval, and empirical calibration |
| [**Evaluation Lab**](docs/EVALUATION.md) | `290` benchmark suites and `1,221` verification checks |
| [**Security Model**](docs/SECURITY_MODEL.md) | `R0`–`R3` authorization, DB permissions, and threat boundaries |
| [**Release History**](docs/RELEASE_HISTORY.md) | Version separation policy and verified milestones |

---

## Project Status, Contributing & Licensing

- **Status**: `V18 (Stage 26)` is verified (`1,221/1,221` checks passing on synthetic & operational fixtures; APEX does not fine-tune LLM weights).
- **Contributing**: See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`DEVELOPMENT.md`](docs/DEVELOPMENT.md), and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
- **Security**: Report vulnerabilities privately via [`SECURITY.md`](SECURITY.md).
- **Licensing**: Copyright ownership and dependency provenance have been audited ([`LICENSING_DECISION.md`](LICENSING_DECISION.md)). Public MIT licensing is prepared and awaiting explicit owner sign-off in [`LICENSE`](LICENSE).
