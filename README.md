<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/hero-banner.svg" alt="APEX INFINITY" width="100%" />
  </a>
</p>

<p align="center">
  <strong>A deterministic cognitive control plane and strategic orchestration skill for coding agents.</strong>
</p>

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">Interactive Site</a> &nbsp;&bull;&nbsp;
  <a href="#quickstart">Quickstart</a> &nbsp;&bull;&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;&bull;&nbsp;
  <a href="docs/README.md">Documentation</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/release-V18-0D1117?style=flat-square&labelColor=0D1117&color=3B82F6" alt="Release V18" />
  <img src="https://img.shields.io/badge/schema-v7.0_(96_contracts)-0D1117?style=flat-square&labelColor=0D1117&color=06B6D4" alt="Schema v7.0" />
  <img src="https://img.shields.io/badge/checks-1%2C221%2F1%2C221_passing-0D1117?style=flat-square&labelColor=0D1117&color=10B981" alt="1221/1221 Checks" />
  <img src="https://img.shields.io/badge/runtime-python_3.10%2B_stdlib-0D1117?style=flat-square&labelColor=0D1117&color=64748B" alt="Python 3.10+ Stdlib" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0D1117?style=flat-square&labelColor=0D1117&color=8B5CF6" alt="MIT License" /></a>
</p>

<br />

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/showcase-motion.svg" alt="APEX INFINITY Animated Control Plane Showcase" width="100%" />
  </a>
</p>

<br />

Most coding agents jump straight into editing files—losing track of constraints, blowing through context windows, and repeating old mistakes. **APEX INFINITY** wraps an explicit `/apex-infinity` lifecycle around agent runs using pure **Python 3.10+ stdlib** and **SQLite FTS5**, with zero external dependencies or background daemons.

> **Boundaries:** **APEX INFINITY** is the standalone skill ([`skills/apex-infinity/`](skills/apex-infinity/)). **ACISO** is its built-in token-economics & metacognitive subsystem ([`docs/ACISO.md`](docs/ACISO.md)). **ASOS** is external and optional (`depends_on_asos=false`).

## Quickstart

```bash
# Install globally via Agent Skills CLI
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from source with transactional staging, automatic backup, and full suite verification (`1,221/1,221` checks):

```bash
git clone https://github.com/Samudra-Bose/Apex.git && cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
bash tests/run-all.sh
```

Invoke `/apex-infinity` manually inside **Gemini CLI** or **Antigravity** (verified), or **Claude Code / Codex CLI / Cursor / Windsurf** (Agent Skills layout compatible).

## Highlights

| Capability | What It Does |
| :--- | :--- |
| **Finite-State Control** | Enforces `cog-fsm` & `auth-fsm` (`R0`–`R3`) transitions across `96` canonical contracts (`SCHEMA_VERSION = "7.0"`). |
| **ACISO Economics** | Scales effort across `NANO`–`MISSION_CRITICAL` profiles, 4-tier context packing, and 10-bucket token budgets. |
| **Decision & Empirical Math** | Prunes dominated plans via Pareto frontiers & Minimax Regret, routes with UCB1, and calibrates residuals via `n/(n+4)` shrinkage. |
| **Privacy-Filtered FTS5 Memory** | Separates raw `invocation_experiences` from vetted `learnings`, ranked by BM25 + applicability + health (`0700`/`0600` WAL). |
| **Read-Only Safety** | Non-mutating queries never create missing SQLite files; secrets, private paths, and raw transcripts are blocked from durable storage. |

## Architecture

One control plane ([`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py)) and shared primitive library ([`apex_common.py`](skills/apex-infinity/scripts/apex_common.py)) coordinate six cooperating planes while lazy-loading `V11`–`V17` subsystems on demand.

<p align="center">
  <img src="docs/assets/architecture.svg" alt="APEX INFINITY Six-Plane Architecture" width="100%" />
</p>

<details>
<summary>Inspect module ownership, V1–V18 evolution, and host compatibility</summary>

### Six-Plane Module Map

| Plane | Responsibility | Modules |
| :--- | :--- | :--- |
| **Control & Assurance** | `cog-fsm` & `auth-fsm` (`R0`–`R3`), formal specs, manifests, assurance graphs | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v17/`](skills/apex-infinity/scripts/v17/), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) |
| **World & Evidence** | Hash-chained audit journal, temporal state, epistemic gaps & contradictions | [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py), [`v14/`](skills/apex-infinity/scripts/v14/), [`v15/`](skills/apex-infinity/scripts/v15/) |
| **Strategic & Counterfactual** | Pareto frontier, Minimax Regret, Value of Information, counterfactual error | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v16/`](skills/apex-infinity/scripts/v16/), [`causal_dynamics.py`](skills/apex-infinity/scripts/v14/causal_dynamics.py) |
| **Adaptive Agentic Orchestration** | Single-path bias, `evaluate_agent_cost`, local role manifests, SQLite leases | [`roles.json`](skills/apex-infinity/agents/roles.json), [`v11/`](skills/apex-infinity/scripts/v11/), [`v13/`](skills/apex-infinity/scripts/v13/) |
| **Persistent Learning & Calibration** | Separate experiences vs. learnings, FTS5 BM25 retrieval, `n/(n+4)` shrinkage | [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) |
| **ACISO & Resource Economics** | `NANO`..`MISSION_CRITICAL` profiles, 4-tier packing, 10-bucket budgets, stop gate | [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`efficiency/`](skills/apex-infinity/scripts/efficiency/) |

### Version Evolution (`V1`–`V18`)

| Version | Milestone | Status | Coverage |
| :--- | :--- | :--- | :--- |
| **`V1`–`V10`** | Foundational kernel, epistemic beliefs, CETIE profiles, empirical ML routing | Released | Preserved baseline |
| **`V11`–`V16`** | Adaptive autonomy, causal dynamics, epistemic gaps, Pareto & Minimax Regret | Released | `250` suites (`1,066/1,066`) |
| **`V17`** | Proof-carrying programs, assurance graphs, runtime invariants, `96` contracts | Released | `Schema v7.0` |
| **`V18`** | Integrated ACISO economics, `invocation_experiences`, FTS5 re-ranking, `n/(n+4)` | **Current Release** | **`1,221/1,221`** (`290` Lab + `195` checks) |
| **`V20`–`V33`** | Experimental Omega cognitive OS, bitemporal memory, QP/CVaR/HMM/DRO/causal | *Candidate Research* | Isolated workspace (not released) |

### Host Compatibility

| Host | Format Discovery | Installation | Runtime |
| :--- | :--- | :--- | :--- |
| **Gemini CLI** | Verified | Verified | Verified (`/apex-infinity` + external-CWD CLI) |
| **Antigravity** | Verified | Verified | Verified (external-CWD CLI + `tests/run-all.sh`) |
| **Claude Code / Codex CLI / Cursor / Windsurf** | Verified (Agent Skills layout) | Unverified on live host | Format-compatible |

</details>

## Documentation

Explore the interactive showcase at [**samudra-bose.github.io/Apex**](https://samudra-bose.github.io/Apex/) or browse the guides directly:

- [**Documentation Hub**](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [ACISO](docs/ACISO.md) · [Usage](docs/USAGE.md) · [CLI Reference](docs/CLI_REFERENCE.md)
- [Learning System](docs/LEARNING.md) · [Evaluation Lab](docs/EVALUATION.md) · [Security Model](docs/SECURITY_MODEL.md)
- [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Licensing Decision](LICENSING_DECISION.md) · [**MIT License**](LICENSE)
