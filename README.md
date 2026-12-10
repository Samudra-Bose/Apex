# APEX INFINITY

**A standalone, proof-carrying cognitive intelligence and strategic orchestration skill for coding agents.**

> **Release Status:** `UNIFIED_RELEASE_READY_PENDING_LICENSE` — Architecture **V18 (Stage 26)**, Schema **`7.0`** (`96` canonical contracts), **`1221/1221`** verified checks (`FAIL=0`). Licensing terms are pending explicit owner selection in [LICENSE](LICENSE) and [LICENSING_DECISION.md](LICENSING_DECISION.md).

---

![APEX INFINITY Six-Plane Architecture](docs/assets/architecture.svg)

---

## Why APEX INFINITY?

Coding agents are strong at local code edits, yet often struggle on unfamiliar, multi-step engineering problems: jumping into edits without formalizing constraints, overflowing context windows, repeating past mistakes, or overclaiming unverified results.

**APEX INFINITY** wraps an explicit, manually invoked cognitive control plane (`/apex-infinity`) around coding-agent execution using pure Python standard library + SQLite FTS5:

- **Deterministic Control & Assurance**: Enforces `96` canonical schema contracts (`SCHEMA_VERSION = "7.0"`), finite-state invocation lifecycles (`cog-fsm`, `auth-fsm`), formal specifications, and proof-carrying program manifests.
- **ACISO Strategic Orchestration**: Integrates **Autonomous Cognitive Intelligence & Strategic Orchestration** (`ACISO`) natively for risk-aware planning, Pareto/Minimax Regret strategy evaluation, and 10-bucket token budgeting.
- **Privacy-Filtered Persistent Learning**: Separates raw `invocation_experiences` from vetted generalized `learnings`, retrieves prior lessons via BM25 + applicability + health re-ranking, and blocks credentials, paths, or raw transcripts from durable storage.
- **Empirical-Bayes Calibration & Anti-Bloat Metacognition**: Tracks signed prediction residuals (`predicted_score - actual_score`), applies conservative `n / (n + 4)` shrinkage, and rejects contradictory or low-utility self-modification proposals.
- **Zero External Dependencies**: Runs on Python `3.10+` standard library and POSIX `bash` with zero background daemons, zero global hooks, and full independence from external orchestration suites.

---

## Quickstart

### 1. Install Globally for Coding Agents

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from a local clone with backup & verification:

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

Invoke `/apex-infinity` manually inside Gemini CLI, Claude Code, Codex CLI, Cursor, Windsurf, or Antigravity when tackling complex debugging, architecture, or multi-file engineering tasks. See [AGENTS.md](AGENTS.md) and [docs/USAGE.md](docs/USAGE.md) for the `preflight -> specify -> reason -> strategize -> verify -> settle` lifecycle.

---

## Supported Coding Agents & Compatibility

APEX INFINITY ships in standard Agent Skills layout ([`skills/apex-infinity/SKILL.md`](skills/apex-infinity/SKILL.md), `2492` bytes). Format discovery (`npx skills add . --list`) and isolated external-CWD CLI execution are verified; live host-specific UI invocation on third-party editors is marked unverified until tested on those hosts:

| Host | Distribution | Format Discovery | Installation Tested | Invocation / Runtime Tested |
|---|---|---|---|---|
| **Gemini CLI** | `npx skills add` / `install-apex.sh` | Verified (`apex-infinity`) | Verified | Verified (`/apex-infinity` + external-CWD CLI) |
| **Antigravity** | `npx skills add` / `install-apex.sh` | Verified (`npx skills add . --list`) | Verified | Verified (external-CWD CLI + `tests/run-all.sh`) |
| **Claude Code / Codex CLI** | `npx skills add` / `install-apex.sh --scope project` | Verified (Agent Skills layout) | Unverified on live host | Unverified on live host (format-compatible) |
| **Cursor / Windsurf** | `npx skills add` / `install-apex.sh --scope project` | Verified (Agent Skills layout) | Unverified on live host | Unverified on live host (format-compatible) |

---

## Architecture & Core Modules

All runtime modules live under [`skills/apex-infinity/`](skills/apex-infinity/):

| Subsystem | Location | Responsibility |
|---|---|---|
| **Skill Entrypoint** | [`skills/apex-infinity/SKILL.md`](skills/apex-infinity/SKILL.md) | Concise (`2374B`) manual invocation instructions & invariants |
| **Shared Primitives** | [`skills/apex-infinity/scripts/apex_common.py`](skills/apex-infinity/scripts/apex_common.py) | Strict JSON validation (`NaN`/`Infinity` rejection), DB permissions (`0700`/`0600`), token estimation |
| **Executive Kernel** | [`skills/apex-infinity/scripts/apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) | `96` contracts (`SCHEMA_VERSION = "7.0"`), FSMs, formal specs, 4-tier context packing, lazy `v11..v17` dispatch |
| **CETIE & ACISO** | [`skills/apex-infinity/scripts/apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py) & [`efficiency/`](skills/apex-infinity/scripts/efficiency/) | `NANO..MISSION_CRITICAL` profiles, 9/10-bucket budgets, `preflight`/`settle`, `aciso-metacog` |
| **Experience & Learning** | [`skills/apex-infinity/scripts/apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py) | `invocation_experiences`, privacy-filtered `learnings`, FTS5 BM25+applicability retrieval, `transfer-eval` |
| **ML & Calibration** | [`skills/apex-infinity/scripts/apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) | Method stats, UCB1/regret selection, `n/(n+4)` shrinkage calibration, fail-closed policy governance |
| **Journal & World Model** | [`skills/apex-infinity/scripts/apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py) | Hash-chained event ledger, temporal world state, beliefs, leases |
| **Evaluation Lab** | [`skills/apex-infinity/scripts/apex-eval.py`](skills/apex-infinity/scripts/apex-eval.py) & [`tests/eval-lab.sh`](skills/apex-infinity/tests/eval-lab.sh) | `290` test suites (`1221/1221` checks), `bench v17-vs-v18`, FMEA/RCA |

---

## ACISO vs. ASOS (Identity Boundary)

- **APEX INFINITY**: The standalone, self-contained cognitive intelligence skill in this repository.
- **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*): An integrated architectural capability *inside* APEX INFINITY (strategic budgets, 4-tier context packing, metacognitive gating).
- **ASOS**: An external personal tooling/orchestration setup unrelated to this distribution. APEX INFINITY has **zero** dependency on ASOS (`depends_on_asos=false`) and modifies no global hooks, configs, or external skills.

---

## Evaluation Evidence & Known Limitations

- **Evaluation Lab (`bash tests/run-all.sh`)**: `290` suites, `1026/1026` new lab assertions + `195/195` preserved checks = **`1221/1221` PASS (`FAIL=0`)**.
- **Matched Benchmark (`apex-eval.py bench v17-vs-v18`)**: Evaluates 4 deterministic axes (`cross_invocation_memory_and_transfer`, `recalibrated_method_selection`, `delegation_economics`, `metacog_antibloat_and_bias`) in isolated `/tmp` fixtures.
- **Methodological Honesty**: `bench v17-vs-v18` explicitly reports `synthetic_matched_comparison=true` and `real_world_task_evidence=false`. Deterministic checks verify contracts, invariants, ranking, calibration math, and adversarial containment; they do **not** claim AGI or underlying LLM weight training.

---

## Roadmap

1. **Owner License Finalization**: Confirm and publish final open-source license terms in [LICENSE](LICENSE).
2. **Real-World Task Telemetry**: Collect opt-in, privacy-filtered production benchmark baselines alongside existing synthetic suites.
3. **Extended Agent Presets**: Add turnkey project-level templates for additional agent runtimes while keeping `SKILL.md <= 2500` bytes.

---

## Documentation & Community

- [AGENTS.md](AGENTS.md) — Coding-agent onboarding and architectural invariants
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Six-plane architecture and module map
- [docs/INSTALLATION.md](docs/INSTALLATION.md) — `npx skills add`, `install-apex.sh`, and runtime state paths
- [docs/USAGE.md](docs/USAGE.md) — Manual `/apex-infinity` workflow and command examples
- [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md) — Complete CLI and script reference
- [docs/ACISO.md](docs/ACISO.md) — ACISO strategic orchestration & ASOS independence
- [docs/LEARNING.md](docs/LEARNING.md) — Experience learning, FTS5 retrieval & calibration
- [docs/EVALUATION.md](docs/EVALUATION.md) — Evaluation Lab & benchmark methodology
- [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) — Threat model, privacy gates & SQLite hardening
- [docs/COMMUNITY_AND_RELEASE.md](docs/COMMUNITY_AND_RELEASE.md) — Release checklist, rollback & community onboarding
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [CHANGELOG.md](CHANGELOG.md)
