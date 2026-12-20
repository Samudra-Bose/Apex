<div align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/wordmark.svg" alt="APEX INFINITY" width="640" />
  </a>
</div>

<p align="center">
  <strong>A self-contained, proof-carrying cognitive control plane, formal repair synthesizer,<br />cache-aware token optimizer, and FTS5 learning kernel for coding agents.</strong>
</p>

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">Interactive Atlas</a> &nbsp;·&nbsp;
  <a href="#quickstart">Quickstart</a> &nbsp;·&nbsp;
  <a href="#using-apex">How to Use</a> &nbsp;·&nbsp;
  <a href="#unified-stack-v1v40">Architecture (V1–V40)</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Docs Hub</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT License</a>
</p>

<p align="center">
  <code>Python 3.10+ Stdlib Only</code> &nbsp;·&nbsp;
  <code>SQLite FTS5 + WAL</code> &nbsp;·&nbsp;
  <code>96 Contracts (v7.0)</code> &nbsp;·&nbsp;
  <code>210 Audited Scripts (0 Cycles)</code> &nbsp;·&nbsp;
  <code>1,221/1,221 Checks</code>
</p>

---

Coding agents write code fast, but on multi-file repositories they often guess before checking constraints, burn through prefix caches and context windows, break cross-module interfaces, and repeat prior mistakes. **APEX INFINITY** wraps an explicit, manually invoked `/apex-infinity` architecture and deterministic CLI runtime ([`apex.py`](skills/apex-infinity/scripts/apex.py)) around agent sessions using **pure Python standard library** and **SQLite FTS5**—zero external dependencies, zero background daemons, and zero external orchestration lock-in (`depends_on_asos=false`).

Integrated **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) handles adaptive token budgets and metacognitive anti-bloat gates internally, while the unified **Project Chrysalis** stack connects `V1`–`V18` formal governance directly to the `V20`–`V40` topological, causal, SyGuS synthesis, and token-economy engines over one flat [`ApexRuntimeContext`](skills/apex-infinity/scripts/omega/runtime_context.py).

## 1. Architectural Universe

[`apex.py`](skills/apex-infinity/scripts/apex.py) and [`ApexSovereignFacade`](skills/apex-infinity/scripts/omega/apex_facade.py) expose one ergonomic entrypoint (`auto | map | diagnose | strategize | verify | repair | pack | health | bench`), while [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) and [`OmegaCoordinator`](skills/apex-infinity/scripts/omega/coordinator.py) coordinate `96` canonical schema contracts (`SCHEMA_VERSION = "7.0"`), two-phase lazy CLI dispatch (`49%`–`79%` startup reduction), and `129` acyclic `omega/` modules (`0` Tarjan SCC cycles).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#system">
    <img src="docs/assets/demo-architecture.gif" alt="APEX INFINITY Interactive Architectural Universe" width="100%" />
  </a>
</p>

## 2. Kinetic Lifecycle & Proof-Carrying Synthesis

Simple, authorized `R0`/`R1` queries short-circuit through `try_fast_reflex_dispatch` (`0.02 ms`). Complex multi-file tasks advance through bounded cognitive stages—**V35 CHRONOS-COMPRESS** cache-safe Tier-0 token slicing, **V33 AION** Ollivier-Ricci + Betti spectral mapping and Do-Calculus / Causal Shapley fault localization, and **V34 OMEGA-SYNTHESIS** bounded SyGuS AST repair, Assume-Guarantee 3-way semantic AST merging, and tamper-evident Merkle Proof-Carrying Patch Certificates (**PCPC**).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#lifecycle">
    <img src="docs/assets/demo-lifecycle.gif" alt="APEX INFINITY Kinetic Lifecycle Demonstration" width="100%" />
  </a>
</p>

## 3. Mathematics Lab & Formal Solvers

Every quantitative gate runs deterministically in pure Python stdlib: `n/(n+4)` empirical-Bayes shrinkage and ECE/Brier/Split-Conformal calibration ([`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py)), Pareto + Minimax Regret pruning ([`v16/analysis.py`](skills/apex-infinity/scripts/v16/analysis.py)), Simplex LP, Jacobi Eigen, GP Cholesky, Branch-and-Bound MILP, LU-cached Kalman filtering, Relational DBM + Lazy `QF_IDL` `DPLL(T)`, isolated [`ProcessIsolatedSandbox`](skills/apex-infinity/scripts/omega/asdvif_causal_math_world.py) CEGIS (`ddmin`), and non-parametric `ApexSWEArena` testing (Bradley-Terry MM, Paired Bootstrap, Holm-Bonferroni Wilcoxon).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#math-lab">
    <img src="docs/assets/demo-mathlab.gif" alt="APEX INFINITY Mathematics Lab Demonstration" width="100%" />
  </a>
</p>

## 4. Evidence Engine & Fail-Closed Security

Every non-mutating CLI or facade call enforces strict zero-DB-creation invariants. Every response stamps `is_authorization_grant: false`, rejects `NaN`/`Infinity` and `R2`/`R3` unauthorized actions fail-closed, strips secrets and OS paths before SQLite WAL persistence (`0700`/`0600`), chains audit records in an append-only SHA-256 [`EvidenceLedger`](skills/apex-infinity/scripts/omega/evidence_ledger.py), and passes [`apex_ast_audit.py`](skills/apex-infinity/scripts/apex_ast_audit.py) (`0` defects across `210` files) and [`security-scan.py`](scripts/security-scan.py) (`0` findings).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#evidence">
    <img src="docs/assets/demo-evidence.gif" alt="APEX INFINITY Evidence Engine and Capability Atlas" width="100%" />
  </a>
</p>

---

## Quickstart

### Install for Coding Agents (`npx skills` or Source)

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

Or install from source with transactional staging, automatic backup, and post-install verification:

```bash
git clone https://github.com/Samudra-Bose/Apex.git && cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
bash tests/run-all.sh
```

> Use `bash scripts/install-apex.sh --scope project --target /path/to/repo` for per-project `.agents/skills/apex-infinity` installation, or `--upgrade` to update safely while preserving `state/`.

---

## Using APEX

### Option A — Inside a Coding Agent

Invoke **`/apex-infinity`** manually in Gemini CLI or Antigravity (verified), or in Claude Code, Codex CLI, Cursor, and Windsurf (compatible Agent Skills layout). The `2,115`-byte [`SKILL.md`](skills/apex-infinity/SKILL.md) kernel automatically steers the agent through:

1. **Pack & Map**: Prefix-cache-preserving Tier-0 context slicing (`apex.py pack` / `map`)
2. **Diagnose**: Causal fault localization before editing (`apex.py diagnose`)
3. **Strategize**: Pareto/Minimax risk planning (`apex.py strategize`)
4. **Verify & Repair**: DBM + `DPLL(T)` + isolated CEGIS / SyGuS + Merkle PCPC (`apex.py verify` / `repair --authorized`)
5. **Settle**: Privacy-filtered experience recording (`apex-cetie.py settle`)

### Option B — Unified Facade CLI (`skills/apex-infinity/scripts/apex.py`)

Use **`-c`** for compact JSON or **`--format human`** for terminal-readable summaries across any repository:

```bash
# 1. Read-only system health & AST circular-import check (creates 0 DB files)
python3 skills/apex-infinity/scripts/apex.py health --check-cycles --format human

# 2. Pack repository context within a strict token budget while keeping prefix stability
python3 skills/apex-infinity/scripts/apex.py -c pack --cwd /path/to/repo --budget-tokens 800

# 3. Map structural hotspots (spectral context + AST symbols)
python3 skills/apex-infinity/scripts/apex.py -c map --cwd /path/to/repo --query "auth token validate"

# 4. Adaptive routing for a multi-step engineering task
python3 skills/apex-infinity/scripts/apex.py -c auto \
  --cwd /path/to/repo --objective "fix off-by-one boundary in parser" --complexity moderate --risk R1

# 5. Formal verification & bounded SyGuS repair with Merkle PCPC (requires --authorized)
python3 skills/apex-infinity/scripts/apex.py -c verify \
  --source-file /path/to/repo/mod.py --fn-name calc --authorized
python3 skills/apex-infinity/scripts/apex.py -c repair \
  --source-file /path/to/repo/mod.py --fn-name calc --authorized \
  --spec '{"failing_inputs":[[0]],"passing_inputs":[[4]]}'

# 6. Run deterministic REFLEX, 25-task calibration replay, and 12-challenge SWE Arena benchmarks
python3 skills/apex-infinity/scripts/apex.py -c bench --suite all
```

### Option C — Classic Kernel & Deep Omega Controls

| Entrypoint | Purpose | Example |
|---|---|---|
| [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) | `96` contracts, `cog-fsm`, `auth-fsm`, specs, 4-tier context packing | `python3 skills/apex-infinity/scripts/apex-kernel.py -c schema-check --list` |
| [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py) | Single-shot `preflight` / `settle`, 10-bucket `--aciso` budgets, log compression | `python3 skills/apex-infinity/scripts/apex-cetie.py -c preflight --cwd . --complexity moderate --risk R1` |
| [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py) | FTS5 BM25 retrieval, `invocation_experiences`, `transfer-eval` | `python3 skills/apex-infinity/scripts/apex-learn.py retrieve --query "sqlite WAL"` |
| [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) | UCB1 method routing, `n/(n+4)` shrinkage calibration, policy governance | `python3 skills/apex-infinity/scripts/apex-ml.py calibrate evaluate` |
| [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py) | Hash-chained events, temporal world state, beliefs, leases | `python3 skills/apex-infinity/scripts/apex-journal.py memory query` |
| [`omega/coordinator.py`](skills/apex-infinity/scripts/omega/coordinator.py) | Direct `--v22`..`--v40` & `--v33`..`--v35` subcommands (`v35-fold-trace`, `v34-merge`, `v34-certify`) | `PYTHONPATH=skills/apex-infinity/scripts python3 skills/apex-infinity/scripts/omega/coordinator.py --v35 v35-fold-trace --log "INFO ok"` |

---

## Unified Stack (`V1`–`V40`)

| Layer Range | Subsystems | Key Capabilities |
|---|---|---|
| **`V1`–`V10` Core & CETIE** | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) | Two-phase lazy dispatch, `96` contracts (`Schema v7.0`), `cog-fsm`, `auth-fsm`, `0700`/`0600` WAL safety |
| **`V11`–`V18` Cognition & ACISO** | [`v11/`](skills/apex-infinity/scripts/v11)–[`v17/`](skills/apex-infinity/scripts/v17), [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) | Hierarchical planning, `sit-graph`, Pareto/Minimax Regret, assurance graphs, ACISO budgets, FTS5 + `n/(n+4)` calibration |
| **`V20`–`V32` Omega Foundation** | [`omega/`](skills/apex-infinity/scripts/omega), [`runtime_context.py`](skills/apex-infinity/scripts/omega/runtime_context.py), [`unified_bridge.py`](skills/apex-infinity/scripts/omega/unified_bridge.py) | Flat DI container, bi-temporal SQLite store, SHA-256 `EvidenceLedger`, Simplex/Jacobi/GP/MILP/Kalman, `VCGAllocator` |
| **`V33`–`V35` AION · Synthesis · Chronos** | [`v33_os.py`](skills/apex-infinity/scripts/omega/v33_os.py), [`v34_os.py`](skills/apex-infinity/scripts/omega/v34_os.py), [`v35_os.py`](skills/apex-infinity/scripts/omega/v35_os.py) | Spectral/Betti mapping, Causal Shapley, DBM+`DPLL(T)`+CEGIS `ddmin`, SyGuS+PCPC, 3-way AST merge, Tier-0 cache packing |
| **`V36`–`V40` & Chrysalis Facade** | [`v36_os.py`](skills/apex-infinity/scripts/omega/v36_os.py)–[`v40_os.py`](skills/apex-infinity/scripts/omega/v40_os.py), [`apex.py`](skills/apex-infinity/scripts/apex.py) | Lazy `@property` omni layers, RKHS/Krylov/RK4/Lyapunov engines, unified `apex.py` CLI, AST & static hygiene auditor |

---

## Verification & Honest Methodological Scope

- **Repository Suite (`bash tests/run-all.sh`)**: Verified **`1,221/1,221`** checks (`290` Evaluation Lab suites `1026/1026` + `195/195` preserved checks, `FAIL=0`), transactional installer lifecycle + rollback tests, and zero-finding [`security-scan.py`](scripts/security-scan.py) enforcement.
- **Static Audit & Health**: `python3 skills/apex-infinity/scripts/apex_ast_audit.py --fail-on-defects --summary-only` scans all `210` Python scripts cleanly (`total_defects=0`, `tarjan_scc_cycles=[]`); [`SKILL.md`](skills/apex-infinity/SKILL.md) stays compact at `2,115` bytes (`<= 2500` byte cap).
- **Methodological Honesty**: Benchmarks (`apex.py bench`, `apex-eval.py bench v17-vs-v18`, `ApexSWEArena`) run on deterministic pure-stdlib offline fixtures to verify formal contracts, causal localization math, compression fidelity, calibration math, and adversarial containment. They do **not** fine-tune LLM weights or substitute for live repository E2E benchmarks.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">Interactive Atlas</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Docs Hub</a> &nbsp;·&nbsp;
  <a href="docs/CHRYSALIS_ARCHITECTURE.md">Master Architecture</a> &nbsp;·&nbsp;
  <a href="docs/ACISO.md">ACISO</a> &nbsp;·&nbsp;
  <a href="docs/USAGE.md">Usage Guide</a> &nbsp;·&nbsp;
  <a href="docs/CLI_REFERENCE.md">CLI Reference</a> &nbsp;·&nbsp;
  <a href="docs/LEARNING.md">Learning</a> &nbsp;·&nbsp;
  <a href="docs/EVALUATION.md">Evaluation</a> &nbsp;·&nbsp;
  <a href="docs/SECURITY_MODEL.md">Security</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contributing</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT License</a>
</p>
