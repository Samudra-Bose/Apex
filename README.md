<div align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/wordmark.svg" alt="APEX INFINITY" width="620" />
  </a>
</div>

<p align="center">
  A deterministic control plane, token-budgeted planner, and local FTS5 learning layer for coding agents.<br />
  <a href="https://samudra-bose.github.io/Apex/">Interactive Atlas</a> · <a href="#install">Install</a> · <a href="docs/README.md">Documentation</a> · <a href="LICENSE">MIT License</a>
</p>

<br />

Coding agents are fast at writing patches, but they tend to edit files before checking constraints, burn through context windows, and repeat old mistakes. **APEX INFINITY (`V18`)** wraps an explicit `/apex-infinity` lifecycle around agent runs using only the **Python 3.10+ standard library** and **SQLite FTS5**—no external packages, no background daemons, and no host lock-in.

Its built-in ACISO subsystem handles token budgeting and metacognition, while external ASOS tooling remains optional (`depends_on_asos=false`).

## 1. Architectural Universe

[`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) drives a bounded state machine (`cog-fsm` and `auth-fsm` across `R0`–`R3`) backed by `96` canonical contracts (`SCHEMA_VERSION = "7.0"`), coordinating ACISO economics, FTS5 memory, empirical ML, strategic analysis, assurance, and the hash-chained evidence journal.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#system">
    <img src="docs/assets/demo-architecture.gif" alt="APEX INFINITY Interactive Architectural Universe" width="100%" />
  </a>
</p>

## 2. Kinetic Lifecycle

Every `/apex-infinity` invocation steps through ten bounded stages—from read-only task intake and ACISO budget allocation to formal specification, strategy pruning, `R0`–`R3` gated execution, and calibrated settlement. Invalid direct jumps to mutating execution are rejected fail-closed.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#lifecycle">
    <img src="docs/assets/demo-lifecycle.gif" alt="APEX INFINITY Kinetic Lifecycle Demonstration" width="100%" />
  </a>
</p>

## 3. Mathematics Lab

Strategy and calibration rely on deterministic client-auditable math: `n/(n+4)` empirical-Bayes shrinkage in [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py), UCB1 policy routing, and Pareto frontier + Minimax Regret pruning in [`v16/analysis.py`](skills/apex-infinity/scripts/v16/analysis.py).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#math-lab">
    <img src="docs/assets/demo-mathlab.gif" alt="APEX INFINITY Mathematics Lab Demonstration" width="100%" />
  </a>
</p>

## 4. Evidence & Capability Atlas

Non-mutating queries (`retrieve`, `query`, `verify`, `telemetry`, `export`) never create missing SQLite files. Secrets, private OS paths, and raw transcripts are stripped before persistence (`0700`/`0600` WAL), and `V20`–`V33` candidate research stays strictly separated from the public `V18` release.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#evidence">
    <img src="docs/assets/demo-evidence.gif" alt="APEX INFINITY Evidence Engine and Capability Atlas" width="100%" />
  </a>
</p>

## Install

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from source and run the full `1,221`-check suite:

```bash
git clone https://github.com/Samudra-Bose/Apex.git && cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
bash tests/run-all.sh
```

Invoke `/apex-infinity` manually inside Gemini CLI or Antigravity (verified), or in Claude Code, Codex CLI, Cursor, and Windsurf (compatible Agent Skills layout).

## Versions & Docs

- **`V1`–`V17`**: Foundational kernel, epistemic beliefs, CETIE resource profiles, causal dynamics, Pareto/Minimax Regret decision math, and proof-carrying assurance graphs (`96` contracts, `Schema v7.0`).
- **`V18` (current release)**: Integrated ACISO token economics, `invocation_experiences`, FTS5 composite re-ranking, and `n/(n+4)` calibration (`1,221/1,221` passing checks across `290` Evaluation Lab suites and `195` preserved checks).
- **`V20`–`V33`**: Experimental Omega cognitive OS, bitemporal memory, and optimization engines developed in an isolated candidate workspace (not part of the public `V18` release).

[Interactive Atlas](https://samudra-bose.github.io/Apex/) · [Docs Hub](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [ACISO](docs/ACISO.md) · [Usage](docs/USAGE.md) · [CLI Reference](docs/CLI_REFERENCE.md) · [Learning](docs/LEARNING.md) · [Evaluation](docs/EVALUATION.md) · [Security](docs/SECURITY_MODEL.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
