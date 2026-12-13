<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/wordmark.svg" alt="APEX INFINITY" width="660" />
  </a>
</p>

<p align="center">
  <strong>A proof-carrying cognitive control plane and token-budgeted orchestration skill for coding agents.</strong>
</p>

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">Live Showcase</a> &nbsp;&bull;&nbsp;
  <a href="#install">Install</a> &nbsp;&bull;&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;&bull;&nbsp;
  <a href="docs/README.md">Docs</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/V18-Schema_v7.0-18181B?style=flat-square&labelColor=18181B&color=FF6B35" alt="V18 Schema v7.0" />
  <img src="https://img.shields.io/badge/tests-1%2C221%2F1%2C221_passing-18181B?style=flat-square&labelColor=18181B&color=22C55E" alt="1221/1221 Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-18181B?style=flat-square&labelColor=18181B&color=F59E0B" alt="MIT License" /></a>
</p>

<br />

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/apex-showcase.gif" alt="APEX INFINITY Interactive Showcase" width="100%" />
  </a>
</p>

<br />

Coding agents are good at writing patches, yet they routinely jump into edits before checking constraints, burn through context budgets, or repeat the same mistakes across sessions. **APEX INFINITY** wraps an explicit `/apex-infinity` lifecycle around agent runs using only the **Python 3.10+ standard library** and **SQLite FTS5**—no external packages, no background daemons, and no host lock-in.

> **ACISO** is built into APEX INFINITY for token budgeting and metacognitive checks ([`docs/ACISO.md`](docs/ACISO.md)). **ASOS** is separate and optional (`depends_on_asos=false`).

## Install

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from a local clone and run the full `1,221`-check suite:

```bash
git clone https://github.com/Samudra-Bose/Apex.git && cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
bash tests/run-all.sh
```

Invoke `/apex-infinity` manually in **Gemini CLI** or **Antigravity** (verified), or **Claude Code / Codex CLI / Cursor / Windsurf** (standard Agent Skills layout).

## How it works

- **Finite-state control:** [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) enforces `cog-fsm` and `auth-fsm` (`R0`–`R3`) transitions across `96` canonical schema contracts (`v7.0`). Read-only queries never create missing SQLite files.
- **Token economics:** [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py) scales depth across `NANO` to `MISSION_CRITICAL` profiles, 4-tier context packing, and 10-bucket ACISO budgets.
- **Decision math & calibration:** Prunes dominated plans with Pareto frontiers and Minimax Regret, routes methods via UCB1, and dampens small-sample residual bias using `n/(n+4)` empirical-Bayes shrinkage ([`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py)).
- **Privacy-filtered memory:** [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py) separates raw `invocation_experiences` from vetted `learnings`, ranks recall via SQLite FTS5 BM25 + applicability + health (`0700`/`0600` WAL), and strips secrets, private OS paths, and raw transcripts.

<details>
<summary>Architecture, V1–V18 history, and host compatibility</summary>

### Six-Plane Module Map

| Plane | Responsibility | Modules |
| :--- | :--- | :--- |
| **Control &amp; Assurance** | `cog-fsm` &amp; `auth-fsm` (`R0`–`R3`), formal specs, manifests, assurance graphs | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v17/`](skills/apex-infinity/scripts/v17/), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) |
| **World &amp; Evidence** | Hash-chained audit journal, temporal state, epistemic gaps &amp; contradictions | [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py), [`v14/`](skills/apex-infinity/scripts/v14/), [`v15/`](skills/apex-infinity/scripts/v15/) |
| **Strategic &amp; Counterfactual** | Pareto frontier, Minimax Regret, Value of Information, counterfactual error | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`v16/`](skills/apex-infinity/scripts/v16/), [`causal_dynamics.py`](skills/apex-infinity/scripts/v14/causal_dynamics.py) |
| **Adaptive Agentic Orchestration** | Single-path bias, `evaluate_agent_cost`, local role manifests, SQLite leases | [`roles.json`](skills/apex-infinity/agents/roles.json), [`v11/`](skills/apex-infinity/scripts/v11/), [`v13/`](skills/apex-infinity/scripts/v13/) |
| **Persistent Learning &amp; Calibration** | Separate experiences vs. learnings, FTS5 BM25 retrieval, `n/(n+4)` shrinkage | [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) |
| **ACISO &amp; Resource Economics** | `NANO`..`MISSION_CRITICAL` profiles, 4-tier packing, 10-bucket budgets, stop gate | [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`efficiency/`](skills/apex-infinity/scripts/efficiency/) |

### Version Evolution (`V1`–`V18`)

| Version | Milestone | Status | Coverage |
| :--- | :--- | :--- | :--- |
| **`V1`–`V10`** | Foundational kernel, epistemic beliefs, CETIE profiles, empirical ML routing | Released | Preserved baseline |
| **`V11`–`V16`** | Adaptive autonomy, causal dynamics, epistemic gaps, Pareto &amp; Minimax Regret | Released | `250` suites (`1,066/1,066`) |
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

[**Interactive Showcase**](https://samudra-bose.github.io/Apex/) · [**Docs Hub**](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [ACISO](docs/ACISO.md) · [Usage](docs/USAGE.md) · [CLI](docs/CLI_REFERENCE.md) · [Learning](docs/LEARNING.md) · [Evaluation](docs/EVALUATION.md) · [Security](docs/SECURITY_MODEL.md) · [Contributing](CONTRIBUTING.md) · [**MIT License**](LICENSE)
