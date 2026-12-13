<div align="center">

<img src="docs/assets/hero-banner.svg" alt="APEX INFINITY — Proof-Carrying Cognitive Intelligence & ACISO Strategic Orchestration" width="100%" />

<p>
  <a href="https://samudra-bose.github.io/Apex/"><img src="https://img.shields.io/badge/Interactive%20Showcase-Live%20Site-06B6D4?style=flat-square" alt="Live Interactive Showcase" /></a>
  <img src="https://img.shields.io/badge/Architecture-V18-3B82F6?style=flat-square" alt="Architecture V18" />
  <img src="https://img.shields.io/badge/Schema-v7.0%20(96%20Contracts)-8B5CF6?style=flat-square" alt="Schema v7.0 - 96 Contracts" />
  <img src="https://img.shields.io/badge/Runtime-Python%203.10%2B%20Stdlib%20%7C%20SQLite%20FTS5-0EA5E9?style=flat-square" alt="Python 3.10+ Stdlib" />
  <img src="https://img.shields.io/badge/Checks-1%2C221%2F1%2C221%20Passing-10B981?style=flat-square" alt="1221/1221 Checks Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-10B981?style=flat-square" alt="MIT License" /></a>
</p>

<p>
  <a href="https://samudra-bose.github.io/Apex/"><strong>Live Showcase</strong></a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#cognitive-engines--mathematics">Engines &amp; Math</a> ·
  <a href="#intelligence-lifecycle">Lifecycle</a> ·
  <a href="#evolution-v1v18">Evolution</a> ·
  <a href="#quickstart">Quickstart</a> ·
  <a href="docs/README.md">Docs</a>
</p>

</div>

---

## What is APEX INFINITY?

**APEX INFINITY (`V18`)** is a standalone, proof-carrying cognitive intelligence and strategic orchestration skill (`/apex-infinity`) for coding agents. Built entirely on the **Python 3.10+ standard library**, **SQLite FTS5**, and POSIX **bash**, it wraps coding-agent workflows in a deterministic control plane, formal specification checks, resource-aware token budgeting, and privacy-filtered cross-invocation learning—with zero external dependencies or background daemons.

> **Product Identity Boundaries**
> - **APEX INFINITY**: The standalone product ([`skills/apex-infinity/`](skills/apex-infinity/)).
> - **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*): Integrated internal cognitive & token-economics subsystem ([`docs/ACISO.md`](docs/ACISO.md)).
> - **ASOS**: External, optional orchestration tooling (`depends_on_asos=false`). APEX operates independently of ASOS.

---

## Why APEX INFINITY?

Coding agents are fast at localized edits, yet often struggle on complex, multi-step engineering problems: jumping into mutations before formalizing constraints, exhausting context budgets, repeating past mistakes, or overclaiming unverified results.

| Challenge | How APEX INFINITY Solves It |
| :--- | :--- |
| **Unstructured Execution** | Enforces finite-state invocation lifecycles (`cog-fsm`, `auth-fsm`) and `96` canonical contracts (`SCHEMA_VERSION = "7.0"`). |
| **Context Window Bloat** | Applies ACISO `NANO`–`MISSION_CRITICAL` profiles, 4-tier context packing, and 10-bucket token budgets. |
| **Repeated Failure Modes** | Separates raw `invocation_experiences` from vetted `learnings`, retrieved via composite FTS5 BM25 + applicability + health ranking. |
| **Overconfident Claims** | Calibrates prediction residuals with conservative `n / (n + 4)` empirical-Bayes shrinkage and anti-bloat metacognitive gates. |
| **Privacy & Safety Risks** | Blocks credentials, private OS home paths, and raw transcripts from durable storage; enforces `0700`/`0600` SQLite WAL and read-only zero-DB-create invariants. |

---

## Architecture

APEX INFINITY is organized as a modular monolith governed by one deterministic control plane ([`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py)) and one shared primitive library ([`apex_common.py`](skills/apex-infinity/scripts/apex_common.py)), lazy-loading `V11`–`V17` subsystems on demand.

<div align="center">
  <img src="docs/assets/architecture.svg" alt="APEX INFINITY Six-Plane Architecture" width="100%" />
</div>

<details>
<summary><strong>Inspect Six-Plane Module Ownership</strong></summary>

| Plane | Responsibility | Primary Components |
| :--- | :--- | :--- |
| **1. Control & Assurance** | `cog-fsm` & `auth-fsm` (`R0`–`R3`), formal specs, program manifests, assurance graphs | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v17/`](skills/apex-infinity/scripts/v17/), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) |
| **2. World & Evidence** | Hash-chained audit journal, temporal world state, epistemic gap & contradiction tracking | [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py), [`v14/`](skills/apex-infinity/scripts/v14/), [`v15/`](skills/apex-infinity/scripts/v15/) |
| **3. Strategic & Counterfactual** | Pareto frontier, Minimax Regret, Value of Information, counterfactual error tracking | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v16/`](skills/apex-infinity/scripts/v16/), [`causal_dynamics.py`](skills/apex-infinity/scripts/v14/causal_dynamics.py) |
| **4. Adaptive Agentic Orchestration** | Default single-path bias, `evaluate_agent_cost`, skill-local roles, bounded SQLite leases | [`roles.json`](skills/apex-infinity/agents/roles.json), [`v11/`](skills/apex-infinity/scripts/v11/), [`v13/`](skills/apex-infinity/scripts/v13/) |
| **5. Persistent Learning & Calibration** | Separate experiences & learnings, FTS5 BM25 retrieval, `n/(n+4)` shrinkage, anti-bloat | [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) |
| **6. ACISO & Resource Economics** | `NANO`..`MISSION_CRITICAL` profiles, 4-tier context packing, 10-bucket budgets, stop gate | [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`efficiency/`](skills/apex-infinity/scripts/efficiency/) |

</details>

---

## Cognitive Engines & Mathematics

Every strategic, probabilistic, and learning decision in `V18` is backed by deterministic mathematics and empirical online calibration—without fine-tuning LLM weights:

<div align="center">
  <img src="docs/assets/engines-and-math.svg" alt="APEX INFINITY Cognitive Engines and Mathematical Foundations" width="100%" />
</div>

- **Decision & Game Theory (`V16`)**: Filters dominated options via **Pareto frontier** analysis, selects robust actions via **Minimax Regret** ($\min_a \max_s [U^*(s) - U(a,s)]$), and quantifies **Value of Information (VoI)** before expensive exploration.
- **Empirical ML & Retrieval (`V18`)**: Routes reasoning methods with **UCB1 bandit selection**, calibrates confidence residuals via **empirical-Bayes shrinkage** ($\frac{n}{n + 4}$), and ranks memory via **SQLite FTS5 BM25 + applicability + health**.
- **Formal Assurance & Causal Modeling (`V14`–`V17`)**: Enforces `cog-fsm` and `auth-fsm` (`R0`–`R3`) state transitions, program manifests, assurance graphs, and counterfactual prediction-error checks.
- **ACISO Economics & Provenance (`V18`)**: Allocates **10-bucket token budgets** across 7 complexity profiles (`NANO` to `MISSION_CRITICAL`) and logs provenance in a **hash-chained SQLite WAL journal** (`0700`/`0600`, `37` indexes).

---

## Intelligence Lifecycle

Every explicit `/apex-infinity` invocation runs through a bounded, fail-closed 7-phase loop:

<div align="center">
  <img src="docs/assets/lifecycle-pipeline.svg" alt="APEX INFINITY Closed-Loop Intelligence and Verification Lifecycle" width="100%" />
</div>

```mermaid
flowchart LR
    A["User Objective"] --> B["Preflight & ACISO Budget"]
    B --> C["Formal Spec & cog-fsm"]
    C --> D["FTS5 Lesson Recall"]
    D --> E["Pareto / Regret / UCB1"]
    E --> F["Governed Execution (R0-R3)"]
    F --> G["Assurance & Proof Gate"]
    G --> H["Privacy-Filtered Settle & n/(n+4)"]
```

---

## Evolution (`V1`–`V18`)

APEX INFINITY maintains strict separation between **publicly released `V` architectures** and isolated **candidate research**:

| Version | Core Advancement | Status | Verified Coverage |
| :--- | :--- | :--- | :--- |
| **`V1`–`V10`** | Foundational skill kernel, epistemic beliefs, CETIE resource profiles, empirical ML routing | Released | Preserved baseline suites |
| **`V11`–`V13`** | Adaptive autonomy, bounded delegation, organizational cost-vs-gain orchestration | Released | `v11/`–`v13/` modules |
| **`V14`–`V16`** | Temporal world state, causal dynamics, epistemic gap discovery, Pareto & Minimax Regret | Released | `250` suites (`1,066/1,066`) |
| **`V17`** | Proof-carrying cognitive programs, assurance graphs, runtime invariants, `96` contracts | Released | `Schema v7.0` parity |
| **`V18`** | Integrated ACISO economics, `invocation_experiences`, FTS5 re-ranking, `n/(n+4)` calibration | **Current Public Release** | `290` Lab suites (`1,026/1,026`) + `195/195` = **`1,221/1,221`** |
| **`V20`–`V33`** | Experimental Omega cognitive OS, bitemporal memory, QP/CVaR/HMM/DRO/causal engines | *Candidate Research* | Isolated candidate workspace (not in public release) |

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

<details>
<summary><strong>Supported Coding Agents Matrix</strong></summary>

| Host | Distribution | Format Discovery | Installation | Runtime |
| :--- | :--- | :--- | :--- | :--- |
| **Gemini CLI** | `npx skills add` / `install-apex.sh` | Verified | Verified | Verified (`/apex-infinity` + external-CWD CLI) |
| **Antigravity** | `npx skills add` / `install-apex.sh` | Verified | Verified | Verified (external-CWD CLI + `tests/run-all.sh`) |
| **Claude Code / Codex CLI** | `npx skills add` / `install-apex.sh --scope project` | Verified (layout) | Unverified on live host | Format-compatible |
| **Cursor / Windsurf** | `npx skills add` / `install-apex.sh --scope project` | Verified (layout) | Unverified on live host | Format-compatible |

</details>

---

## Documentation & Community

| Resource | Focus |
| :--- | :--- |
| [**Interactive Showcase**](https://samudra-bose.github.io/Apex/) | Live architecture explorer, animated 10-phase lifecycle, and timeline ([`docs/index.html`](docs/index.html)) |
| [**Documentation Hub**](docs/README.md) | Complete index across Architecture, ACISO, CLI, Learning, Security, and Evaluation |
| [**Architecture**](docs/ARCHITECTURE.md) & [**ACISO**](docs/ACISO.md) | Six-plane internals, lazy dispatch, and 10-bucket token economics |
| [**Usage**](docs/USAGE.md) & [**CLI Reference**](docs/CLI_REFERENCE.md) | End-to-end `preflight -> specify -> verify -> settle` commands |
| [**Security Model**](docs/SECURITY_MODEL.md) & [**SECURITY.md**](SECURITY.md) | `R0`–`R3` gates, `0700`/`0600` DB hardening, and private vulnerability reporting |
| [**Contributing**](CONTRIBUTING.md) & [**License**](LICENSE) | Contributor guide, [`LICENSING_DECISION.md`](LICENSING_DECISION.md), and **MIT License** |
