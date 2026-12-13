<div align="center">

<a href="https://samudra-bose.github.io/Apex/">
  <img src="docs/assets/hero-banner.svg" alt="APEX INFINITY — Proof-Carrying Cognitive Intelligence & ACISO Orchestration" width="100%" />
</a>

<br />
<br />

<p>
  <a href="https://samudra-bose.github.io/Apex/"><img src="https://img.shields.io/badge/Live_Showcase-Explore_Interactive_Site-06B6D4?style=for-the-badge" alt="Live Interactive Showcase" /></a>
  <img src="https://img.shields.io/badge/V18-Schema_v7.0-3B82F6?style=for-the-badge" alt="V18 Schema v7.0" />
  <img src="https://img.shields.io/badge/Checks-1%2C221%2F1%2C221_PASS-10B981?style=for-the-badge" alt="1221/1221 Checks Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-8B5CF6?style=for-the-badge" alt="MIT License" /></a>
</p>

<p>
  <a href="https://samudra-bose.github.io/Apex/">Interactive Showcase</a> &nbsp;·&nbsp;
  <a href="#quickstart">Quickstart</a> &nbsp;·&nbsp;
  <a href="#architecture">Architecture</a> &nbsp;·&nbsp;
  <a href="#engines--mathematics">Engines &amp; Math</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Documentation</a>
</p>

</div>

---

**APEX INFINITY (`V18`)** is a self-contained cognitive control plane and strategic orchestration skill (`/apex-infinity`) for coding agents. Built on the **Python 3.10+ standard library** and **SQLite FTS5**, it turns open-ended agent runs into bounded, contract-checked, empirically calibrated workflows—with zero external dependencies or background daemons.

<div align="center">
  <img src="docs/assets/live-demo.svg" alt="APEX INFINITY Animated Invocation Walkthrough" width="100%" />
</div>

---

## Core Design

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>Deterministic Control</h3>
      <p>Every run is governed by finite-state machines (<code>cog-fsm</code>, <code>auth-fsm</code> <code>R0</code>–<code>R3</code>) and <code>96</code> canonical schema contracts (<code>v7.0</code>). Read-only queries never create or mutate SQLite databases.</p>
    </td>
    <td width="50%" valign="top">
      <h3>ACISO Token Economics</h3>
      <p>Integrated <a href="docs/ACISO.md">ACISO</a> subsystem scales effort across 7 profiles (<code>NANO</code> to <code>MISSION_CRITICAL</code>), 4-tier context packing, and 10-bucket token budgets—operating independently of external ASOS tooling.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>Decision &amp; Empirical Math</h3>
      <p>Prunes dominated plans via <strong>Pareto frontiers</strong> and <strong>Minimax Regret</strong>, routes methods with <strong>UCB1</strong>, and dampens small-sample residual bias via empirical-Bayes <code>n / (n + 4)</code> shrinkage.</p>
    </td>
    <td width="50%" valign="top">
      <h3>Privacy-Filtered FTS5 Memory</h3>
      <p>Separates raw <code>invocation_experiences</code> from generalized <code>learnings</code>, ranks recall via BM25 + applicability + health, and blocks secrets, private paths, and raw transcripts (<code>0700</code>/<code>0600</code> WAL).</p>
    </td>
  </tr>
</table>

---

## Architecture

One authoritative control plane ([`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py)) and shared primitive layer ([`apex_common.py`](skills/apex-infinity/scripts/apex_common.py)) coordinate six logical planes while lazy-loading `V11`–`V17` modules on demand.

<div align="center">
  <img src="docs/assets/architecture.svg" alt="APEX INFINITY Six-Plane Architecture" width="100%" />
</div>

<details>
<summary><strong>Inspect Six-Plane Module Ownership</strong></summary>

| Plane | Responsibility | Components |
| :--- | :--- | :--- |
| **Control & Assurance** | `cog-fsm` & `auth-fsm` (`R0`–`R3`), formal specs, manifests, assurance graphs | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v17/`](skills/apex-infinity/scripts/v17/), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) |
| **World & Evidence** | Hash-chained audit journal, temporal state, epistemic gaps & contradictions | [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py), [`v14/`](skills/apex-infinity/scripts/v14/), [`v15/`](skills/apex-infinity/scripts/v15/) |
| **Strategic & Counterfactual** | Pareto frontier, Minimax Regret, Value of Information, counterfactual error | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v16/`](skills/apex-infinity/scripts/v16/), [`causal_dynamics.py`](skills/apex-infinity/scripts/v14/causal_dynamics.py) |
| **Adaptive Agentic Orchestration** | Single-path bias, `evaluate_agent_cost`, local role manifests, SQLite leases | [`roles.json`](skills/apex-infinity/agents/roles.json), [`v11/`](skills/apex-infinity/scripts/v11/), [`v13/`](skills/apex-infinity/scripts/v13/) |
| **Persistent Learning & Calibration** | Separate experiences vs. learnings, FTS5 BM25 retrieval, `n/(n+4)` shrinkage | [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) |
| **ACISO & Resource Economics** | `NANO`..`MISSION_CRITICAL` profiles, 4-tier packing, 10-bucket budgets, stop gate | [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`efficiency/`](skills/apex-infinity/scripts/efficiency/) |

</details>

---

## Engines & Mathematics

<div align="center">
  <img src="docs/assets/engines-and-math.svg" alt="APEX INFINITY Cognitive Engines and Mathematical Foundations" width="100%" />
</div>

---

## Closed-Loop Lifecycle

<div align="center">
  <img src="docs/assets/lifecycle-pipeline.svg" alt="APEX INFINITY Closed-Loop Intelligence and Verification Lifecycle" width="100%" />
</div>

---

## Quickstart

```bash
# Install globally for coding agents
npx skills add Samudra-Bose/Apex --skill apex-infinity -g

# Or clone, install with transactional staging, and verify (1,221/1,221 checks)
git clone https://github.com/Samudra-Bose/Apex.git && cd Apex
bash scripts/install-apex.sh --scope global && bash scripts/verify-install.sh
bash tests/run-all.sh
```

Invoke `/apex-infinity` manually inside **Gemini CLI** or **Antigravity** (verified), or **Claude Code / Codex CLI / Cursor / Windsurf** (Agent Skills layout compatible).

<details>
<summary><strong>Version Evolution (<code>V1</code>–<code>V18</code>) &amp; Host Compatibility</strong></summary>

### Version Progression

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

---

## Documentation & Community

- **Interactive Showcase**: [**samudra-bose.github.io/Apex**](https://samudra-bose.github.io/Apex/) ([`docs/index.html`](docs/index.html))
- **Guides**: [**Documentation Hub**](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [ACISO](docs/ACISO.md) · [Usage](docs/USAGE.md) · [CLI Reference](docs/CLI_REFERENCE.md) · [Learning](docs/LEARNING.md) · [Evaluation](docs/EVALUATION.md) · [Security Model](docs/SECURITY_MODEL.md)
- **Governance & License**: [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Licensing Decision](LICENSING_DECISION.md) · [**MIT License**](LICENSE)
