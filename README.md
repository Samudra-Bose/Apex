<div align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/wordmark.svg" alt="APEX INFINITY" width="620" />
  </a>
</div>

<p align="center">
  A deterministic control plane, token-budgeted planner, and local FTS5 learning layer for coding agents.<br />
  <a href="https://samudra-bose.github.io/Apex/">Interactive showcase</a> · <a href="docs/README.md">Documentation</a> · <a href="LICENSE">MIT License</a>
</p>

<br />

<a href="https://samudra-bose.github.io/Apex/">
  <img src="docs/assets/apex-showcase.gif" alt="APEX INFINITY interactive showcase" width="100%" />
</a>

<br />
<br />

Coding agents are fast at writing patches, but they tend to edit files before checking constraints, burn through context windows, and repeat old mistakes. APEX INFINITY wraps an explicit `/apex-infinity` lifecycle around agent runs using only the Python 3.10+ standard library and SQLite FTS5—no external packages, no background daemons, and no host lock-in.

Its built-in ACISO subsystem handles token budgeting and metacognition, while external ASOS tooling remains completely optional (`depends_on_asos=false`).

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

## Design

Instead of letting an agent improvise every step, [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) drives a bounded state machine (`cog-fsm` and `auth-fsm` across `R0`–`R3`) backed by `96` canonical contracts (`SCHEMA_VERSION = "7.0"`). Non-mutating reads (`retrieve`, `query`, `verify`, `telemetry`, `export`) are guaranteed never to create missing SQLite files.

Token budgets scale across seven complexity profiles (`NANO` through `MISSION_CRITICAL`) in [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py) with 4-tier context packing and 10-bucket ACISO allocation. Strategy selection prunes dominated plans using Pareto frontiers and Minimax Regret, routes methods via UCB1, and dampens small-sample confidence residuals with `n/(n+4)` empirical-Bayes shrinkage in [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py).

Cross-invocation memory in [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py) keeps raw `invocation_experiences` separate from vetted `learnings`, ranks recall via SQLite FTS5 BM25 + applicability + health (`0700`/`0600` WAL), and strips secrets, private OS paths, and raw transcripts before anything is persisted.

## Versions

- **`V1`–`V17`**: Foundational kernel, epistemic beliefs, CETIE resource profiles, causal dynamics, Pareto/Minimax Regret decision math, and proof-carrying assurance graphs (`96` contracts, `Schema v7.0`).
- **`V18` (current release)**: Integrated ACISO token economics, `invocation_experiences`, FTS5 composite re-ranking, and `n/(n+4)` calibration (`1,221/1,221` passing checks across `290` Evaluation Lab suites and `195` preserved checks).
- **`V20`–`V33`**: Experimental Omega cognitive OS, bitemporal memory, and optimization engines developed in an isolated candidate workspace (not part of the public `V18` release).

## Docs & Community

- [Architecture](docs/ARCHITECTURE.md) · [ACISO](docs/ACISO.md) · [Usage](docs/USAGE.md) · [CLI Reference](docs/CLI_REFERENCE.md)
- [Learning System](docs/LEARNING.md) · [Evaluation Lab](docs/EVALUATION.md) · [Security Model](docs/SECURITY_MODEL.md)
- [Contributing](CONTRIBUTING.md) · [Security Policy](SECURITY.md) · [Licensing Decision](LICENSING_DECISION.md) · [MIT License](LICENSE)
