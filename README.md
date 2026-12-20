<div align="center">
  <a href="https://samudra-bose.github.io/Apex/">
    <img src="docs/assets/wordmark.svg" alt="APEX INFINITY" width="640" />
  </a>

  <p>
    <strong>Give your coding agent structured planning, minimal verified bug fixes, token-saving context packing, and long-term memory — using pure Python standard library.</strong>
  </p>

  <p>
    <a href="https://samudra-bose.github.io/Apex/"><img src="https://img.shields.io/badge/Interactive_Atlas-Live_Demo-ff6b35?style=flat-square" alt="Interactive Atlas" /></a>
    <img src="https://img.shields.io/badge/Python-3.10%2B_Stdlib_Only-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+ Stdlib Only" />
    <img src="https://img.shields.io/badge/Storage-SQLite_FTS5_%2B_WAL-0f766e?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite FTS5 + WAL" />
    <img src="https://img.shields.io/badge/Checks-1%2C221%2F1%2C221_Passing-16a34a?style=flat-square" alt="1221/1221 Passing" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-f59e0b?style=flat-square" alt="MIT License" /></a>
  </p>

  <p>
    <a href="#what-apex-does-in-plain-english">What It Does</a> &nbsp;·&nbsp;
    <a href="#get-started-in-3-minutes">3-Minute Quickstart</a> &nbsp;·&nbsp;
    <a href="#beginner-command-cheat-sheet">Command Cheat Sheet</a> &nbsp;·&nbsp;
    <a href="#visual-tour--interactive-atlas">Visual Tour</a> &nbsp;·&nbsp;
    <a href="#beginner-faq">FAQ</a> &nbsp;·&nbsp;
    <a href="docs/README.md">Full Docs</a>
  </p>
</div>

---

> [!TIP]
> **New to APEX INFINITY?** You do **not** need to install any `pip` packages, configure databases, or understand formal verification to use it. Install once (`npx skills add Samudra-Bose/Apex --skill apex-infinity -g`), verify with one command (`apex.py health --format human`), and type **`/apex-infinity`** before any coding task.

---

## What APEX Does (In Plain English)

AI coding assistants are fast at writing code, yet on real projects they often guess before reading the right files, waste half your context window on noisy logs, break another file when fixing one function, or make the same mistake twice.

**APEX INFINITY** acts as an engineering safety harness and memory brain around your coding agent:

| Common Coding-Agent Problem | Without APEX | With APEX INFINITY |
|---|---|---|
| **Editing blindly** | Jumps straight into changing lines before checking callers or edge cases | Maps files and pinpoints the root cause *before* touching code (`map` & `diagnose`) |
| **Context window bloat** | Dumps whole files and repetitive test logs, blowing through token limits | Packs only relevant code + keeps exact errors/diffs safe (`pack` + Tier-0 pinning) |
| **Fragile "fixes"** | Passes one happy-path example while crashing on `0`, `None`, negative, or boundary inputs | Checks edge cases in an isolated sandbox and finds minimal fixes (`verify` & `repair`) |
| **No safety boundaries** | Can silently mutate files or leave stray state behind | Read-only commands never create files; execution/synthesis require explicit `--authorized` |
| **Repeating old mistakes** | Forgets what worked in past sessions | Learns sanitized patterns locally in SQLite FTS5 without saving secrets or host paths |

Built cleanly on **Python 3.10+ stdlib** and **SQLite FTS5** — no `pip install`, no background servers, no API keys, and zero external dependencies (`depends_on_asos=false`).

---

## Get Started in 3 Minutes

### Step 1 — Install APEX

**Option A — One-line Agent Skill install (recommended):**

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

**Option B — Clone from GitHub with safe backup & verification:**

```bash
git clone https://github.com/Samudra-Bose/Apex.git
cd Apex
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
```

<details>
<summary>Where does this install? (Click to check paths & per-project install)</summary>

- `--scope global` installs cleanly into `~/.gemini/config/skills/apex-infinity` (creating an automatic timestamped backup if an older install exists, and preserving your `state/` databases across upgrades).
- For a single repository only, run:
  ```bash
  bash scripts/install-apex.sh --scope project --target /path/to/your/repo
  ```
  which installs into `/path/to/your/repo/.agents/skills/apex-infinity`.

</details>

---

### Step 2 — Make Sure Everything Works

Run the built-in health check (strictly read-only — creates **zero** database files):

```bash
python3 skills/apex-infinity/scripts/apex.py health --check-cycles --format human
```

You should see `valid: True`, `ok: True`, `contracts: 96`, `tarjan_cycles: 0`, and `db_status: checked=False exists=False created=False`:

```text
command: health
valid: True
ok: True
contracts: 96
schema_version: 7.0
skill_md_bytes: 2115
tarjan_cycles: 0
```

Want to run the full test laboratory (`1,221` checks)?

```bash
bash tests/run-all.sh
```

---

### Step 3 — Use APEX (Pick Way 1 or Way 2)

#### Way 1 — Inside Your AI Coding Agent *(Easiest)*

Just start your prompt with **`/apex-infinity`** inside Gemini CLI or Antigravity (or any compatible Agent Skills client like Claude Code, Codex CLI, Cursor, or Windsurf):

```text
/apex-infinity Find why user_quota crashes on zero-division in billing/, fix it cleanly, and verify with edge cases before finishing.
```

Behind the scenes, the compact [`SKILL.md`](skills/apex-infinity/SKILL.md) kernel guides the agent through packing minimal context, locating the real cause, checking risk boundaries, verifying edge cases, and saving sanitized lessons.

---

#### Way 2 — Directly in Your Terminal (`apex.py`)

You can also run APEX yourself as a CLI toolkit on any project folder (`--cwd .`), using `-c` for compact JSON or `--format human` for readable text:

**1. Shrink a large repo into a clean prompt pack (`pack`)**
```bash
python3 skills/apex-infinity/scripts/apex.py pack --cwd . --budget-tokens 800 --format human
```

**2. Find which files & functions matter for a task (`map`)**
```bash
python3 skills/apex-infinity/scripts/apex.py map --cwd . --query "auth token validate" --format human
```

**3. Let APEX choose the best workflow automatically (`auto`)**
```bash
python3 skills/apex-infinity/scripts/apex.py auto \
  --cwd . --objective "fix off-by-one boundary in parser" --complexity moderate --risk R1 --format human
```

**4. Test a Python function against hidden edge-case crashes (`verify`)**
```bash
python3 skills/apex-infinity/scripts/apex.py verify \
  --source-file path/to/file.py --fn-name calculate_ratio --authorized --format human
```

**5. Synthesize a minimal bug fix + verification certificate (`repair`)**
```bash
python3 skills/apex-infinity/scripts/apex.py repair \
  --source-file path/to/file.py --fn-name calculate_ratio --authorized \
  --spec '{"failing_inputs":[[10, 0]],"passing_inputs":[[10, 2]]}' --format human
```

> [!NOTE]
> Why do `verify` and `repair` ask for `--authorized`? It is an intentional **safety lock** so APEX never executes untrusted code snippets inside its sandbox or generates patches unless you explicitly pass `--authorized`. Read-only inspection commands (`health`, `pack`, `map`, `diagnose`, `strategize`, `bench`) never require it.

---

## Beginner Command Cheat Sheet

| Goal: *"I want to..."* | Command | Read-Only? |
|---|---|---|
| Check if APEX is healthy & cycle-free | `apex.py health --check-cycles --format human` | Yes (`0` DB writes) |
| Fit a repo cleanly inside a token budget | `apex.py pack --cwd . --budget-tokens 800` | Yes (`0` DB writes) |
| Find relevant files & symbols for a bug | `apex.py map --cwd . --query "login bug"` | Yes (`0` DB writes) |
| Rank likely root-cause functions | `apex.py diagnose --spec '{"candidates":["parse","validate"]}'` | Yes (`0` DB writes) |
| Run the full adaptive agent workflow | `apex.py auto --cwd . --objective "..." --complexity moderate --risk R1` | Yes unless authorized |
| Check a function for crash/boundary bugs | `apex.py verify --source-file mod.py --fn-name fn --authorized` | Requires `--authorized` |
| Auto-synthesize & certify a minimal patch | `apex.py repair --source-file mod.py --fn-name fn --authorized --spec '...'` | Requires `--authorized` |
| Run built-in speed & accuracy benchmarks | `apex.py -c bench --suite all` | Yes (`0` DB writes) |

<details>
<summary><strong>Power-User Entrypoints:</strong> <code>omega/coordinator.py</code> and classic <code>apex-*.py</code> scripts</summary>

| Entrypoint | Best For | Example |
|---|---|---|
| [`omega/coordinator.py`](skills/apex-infinity/scripts/omega/coordinator.py) | Direct V33–V40 engines (`v35-fold-trace`, `v34-merge`, `v34-certify`, `v34-recall`, `--v22`..`--v40`) | `PYTHONPATH=skills/apex-infinity/scripts python3 skills/apex-infinity/scripts/omega/coordinator.py --v35 v35-fold-trace --log "INFO ok"` |
| [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py) | `96` schema contracts, FSMs (`cog-fsm`, `auth-fsm`), formal specs, Pareto `strategy` | `python3 skills/apex-infinity/scripts/apex-kernel.py -c schema-check --list` |
| [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py) | `preflight` / `settle`, 10-bucket `--aciso` token budgets, `compress-output` | `python3 skills/apex-infinity/scripts/apex-cetie.py -c preflight --cwd . --complexity moderate --risk R1` |
| [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py) | SQLite FTS5 experience & lesson search (`retrieve --query "..."`) | `python3 skills/apex-infinity/scripts/apex-learn.py retrieve --query "sqlite WAL"` |
| [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) | `n/(n+4)` shrinkage calibration & policy governance | `python3 skills/apex-infinity/scripts/apex-ml.py calibrate evaluate` |
| [`apex-journal.py`](skills/apex-infinity/scripts/apex-journal.py) | Hash-chained events, temporal state, beliefs, leases | `python3 skills/apex-infinity/scripts/apex-journal.py memory query` |

</details>

---

## Visual Tour & Interactive Atlas

Click any showcase below to explore the live [**APEX Computational Atlas**](https://samudra-bose.github.io/Apex/).

### 1. Unified Architecture Universe

One flat dependency container ([`ApexRuntimeContext`](skills/apex-infinity/scripts/omega/runtime_context.py)) connects the classic `V1`–`V18` governance kernel with the `V20`–`V40` Omega engines behind a single entrypoint ([`apex.py`](skills/apex-infinity/scripts/apex.py)) — with zero circular imports across `210` audited scripts.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#system">
    <img src="docs/assets/demo-architecture.gif" alt="APEX INFINITY Interactive Architectural Universe" width="100%" />
  </a>
</p>

<details>
<summary>Under the hood: architecture blueprint & lazy startup optimization</summary>

- **Two-phase lazy CLI parsing** (`cli_lazy.py`) constructs only the invoked subparser (`48.9%`–`78.6%` faster CLI startup vs baseline).
- **Lazy `@property` OS composition** (`v35`–`v40`) avoids constructing lower layers unless requested (`os_init` `4.90 ms -> 0.10 ms`).
- See [docs/CHRYSALIS_ARCHITECTURE.md](docs/CHRYSALIS_ARCHITECTURE.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete architecture diagram.

</details>

---

### 2. Kinetic Lifecycle & Proof-Carrying Synthesis

Simple safe queries take a `0.02 ms` fast path; multi-file engineering tasks flow through cache-safe token packing (`V35`), topological & causal diagnosis (`V33`), and bounded repair synthesis + 3-way semantic AST merging (`V34`).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#lifecycle">
    <img src="docs/assets/demo-lifecycle.gif" alt="APEX INFINITY Kinetic Lifecycle Demonstration" width="100%" />
  </a>
</p>

<details>
<summary>Under the hood: V33 AION, V34 OMEGA-SYNTHESIS & V35 CHRONOS-COMPRESS</summary>

- **V35 CHRONOS-COMPRESS**: Separates immutable prefixes from volatile diffs so LLM prefix caches stay intact while pinning `Tier-0` proofs, assertions, and diffs losslessly.
- **V33 AION**: Maps code graphs (`Ollivier-Ricci` curvature, Betti homology) and ranks root causes with Do-Calculus + Causal Shapley attribution.
- **V34 OMEGA-SYNTHESIS**: Enumerates minimal AST fixes ranked by Minimum Description Length (MDL), merges parallel symbol edits without `diff3` false conflicts, and seals accepted repairs in tamper-evident Merkle Proof-Carrying Patch Certificates (**PCPC**).

</details>

---

### 3. Mathematics Lab & Sandbox Verification

Every check runs offline in pure Python stdlib: boundary analysis, empirical-Bayes `n/(n+4)` calibration, Pareto + Minimax Regret trade-offs, and isolated sandbox counterexample shrinking (`ddmin`).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#math-lab">
    <img src="docs/assets/demo-mathlab.gif" alt="APEX INFINITY Mathematics Lab Demonstration" width="100%" />
  </a>
</p>

<details>
<summary>Under the hood: deterministic pure-stdlib solvers & ApexSWEArena</summary>

- **Calibration & Decisions**: `n/(n+4)` shrinkage, Brier/ECE calibration, Split Conformal intervals, Page-Hinkley drift detection, Pareto & Minimax Regret.
- **Formal & Optimization Solvers**: Simplex LP, Jacobi Eigen, GP Cholesky, Branch-and-Bound MILP, LU-cached Kalman filtering, Relational DBM + Lazy `QF_IDL` `DPLL(T)`, and `ProcessIsolatedSandbox` (`python3 -I -S`, `RLIMIT_CPU`, `RLIMIT_AS`) batched CEGIS + Zeller `ddmin`.
- **Statistical Comparator (`ApexSWEArena`)**: Bradley-Terry MM ratings, Paired Bootstrap CIs, and Holm-Bonferroni corrected Wilcoxon tests over deterministic offline challenges.

</details>

---

### 4. Fail-Closed Security & Evidence Engine

Read-only queries never touch disk. Every verdict includes `is_authorization_grant: false`, rejects `NaN`/`Infinity` and secret or OS home-path leaks before SQLite WAL writes (`0700`/`0600`), and records audit steps in a SHA-256 hash-chained [`EvidenceLedger`](skills/apex-infinity/scripts/omega/evidence_ledger.py).

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/#evidence">
    <img src="docs/assets/demo-evidence.gif" alt="APEX INFINITY Evidence Engine and Capability Atlas" width="100%" />
  </a>
</p>

---

## Architecture Stack (`V1`–`V40`)

| Layer Range | Modules | What It Gives You |
|---|---|---|
| **`V1`–`V10` Core Kernel** | [`apex-kernel.py`](skills/apex-infinity/scripts/apex-kernel.py), [`apex-cetie.py`](skills/apex-infinity/scripts/apex-cetie.py), [`apex_common.py`](skills/apex-infinity/scripts/apex_common.py) | Strict JSON validation, `96` contracts (`v7.0`), lifecycle FSMs, `0700`/`0600` SQLite WAL |
| **`V11`–`V18` Planning & Learning** | [`v11/`](skills/apex-infinity/scripts/v11)–[`v17/`](skills/apex-infinity/scripts/v17), [`apex-learn.py`](skills/apex-infinity/scripts/apex-learn.py), [`apex-ml.py`](skills/apex-infinity/scripts/apex-ml.py) | ACISO budgets, Pareto/Minimax strategies, FTS5 lesson retrieval, `n/(n+4)` calibration |
| **`V20`–`V32` Omega Foundation** | [`omega/`](skills/apex-infinity/scripts/omega), [`runtime_context.py`](skills/apex-infinity/scripts/omega/runtime_context.py), [`unified_bridge.py`](skills/apex-infinity/scripts/omega/unified_bridge.py) | Single DI spine, bi-temporal SQLite store, SHA-256 `EvidenceLedger`, LP/GP/Kalman solvers |
| **`V33`–`V35` AION · Synthesis · Chronos** | [`v33_os.py`](skills/apex-infinity/scripts/omega/v33_os.py), [`v34_os.py`](skills/apex-infinity/scripts/omega/v34_os.py), [`v35_os.py`](skills/apex-infinity/scripts/omega/v35_os.py) | Root-cause localization, DBM/CEGIS sandbox checks, SyGuS+PCPC repair, Tier-0 token packing |
| **`V36`–`V40` & Chrysalis Facade** | [`v36_os.py`](skills/apex-infinity/scripts/omega/v36_os.py)–[`v40_os.py`](skills/apex-infinity/scripts/omega/v40_os.py), [`apex.py`](skills/apex-infinity/scripts/apex.py) | Lazy omni layers, Krylov/RK4/Lyapunov engines, single-command `apex.py` CLI, AST audit |

---

## Beginner FAQ

<details>
<summary><strong>1. Do I need to install third-party libraries or set up API keys?</strong></summary>

No. APEX INFINITY runs 100% on the **Python 3.10+ standard library** (including built-in SQLite FTS5) and POSIX `bash`. It does not call external LLM APIs or fine-tune model weights.

</details>

<details>
<summary><strong>2. Will running APEX on my project create unexpected database files?</strong></summary>

Not on read-only commands. `health`, `pack`, `map`, `diagnose`, `strategize`, `bench`, `retrieve`, and `query` strictly enforce **zero-DB-create** invariants when no database exists. Write commands create isolated `0700`/`0600` WAL SQLite files only at explicit or configured state paths.

</details>

<details>
<summary><strong>3. What does "ACISO vs ASOS" mean?</strong></summary>

**ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) is built inside APEX INFINITY for token budgeting and metacognition. **ASOS** is an unrelated external setup — APEX has zero dependency on it (`depends_on_asos=false`) and modifies no global hooks or settings.

</details>

<details>
<summary><strong>4. Which coding agents work with APEX?</strong></summary>

| Agent / Tool | Install Command | Verification Status |
|---|---|---|
| **Gemini CLI** | `npx skills add Samudra-Bose/Apex --skill apex-infinity -g` | Verified (`/apex-infinity` + external-CWD CLI) |
| **Antigravity** | `bash scripts/install-apex.sh --scope global` | Verified (`tests/run-all.sh` + external-CWD CLI) |
| **Claude Code / Codex CLI** | `bash scripts/install-apex.sh --scope project --target <repo>` | Standard Agent Skills layout compatible |
| **Cursor / Windsurf** | `bash scripts/install-apex.sh --scope project --target <repo>` | Standard Agent Skills layout compatible |

</details>

---

## Verification & Honest Scope

- **Full CI & Evaluation Lab (`bash tests/run-all.sh`)**: `1,221/1,221` checks passing (`290` Evaluation Lab suites `1026/1026` + `195/195` preserved regression checks, `FAIL=0`), installer upgrade/rollback safety tests, and zero-finding [`security-scan.py`](scripts/security-scan.py).
- **Static AST Audit**: [`apex_ast_audit.py`](skills/apex-infinity/scripts/apex_ast_audit.py) verifies all `210` Python scripts (`total_defects=0`, `tarjan_scc_cycles=[]`); [`SKILL.md`](skills/apex-infinity/SKILL.md) stays compact at `2,115` bytes (`<= 2500` byte cap).
- **Honest Scope**: Benchmark suites (`apex.py bench`, `apex-eval.py bench v17-vs-v18`, `ApexSWEArena`) run deterministically on offline stdlib fixtures to prove contracts, math, synthesis, and security invariants — they do not fine-tune LLM weights or claim live external GitHub issue pass rates.

<p align="center">
  <a href="https://samudra-bose.github.io/Apex/">Interactive Atlas</a> &nbsp;·&nbsp;
  <a href="docs/README.md">Docs Hub</a> &nbsp;·&nbsp;
  <a href="docs/CHRYSALIS_ARCHITECTURE.md">Master Architecture</a> &nbsp;·&nbsp;
  <a href="docs/USAGE.md">Usage Guide</a> &nbsp;·&nbsp;
  <a href="docs/CLI_REFERENCE.md">CLI Reference</a> &nbsp;·&nbsp;
  <a href="docs/INSTALLATION.md">Installation</a> &nbsp;·&nbsp;
  <a href="docs/EVALUATION.md">Evaluation</a> &nbsp;·&nbsp;
  <a href="docs/SECURITY_MODEL.md">Security</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Contributing</a> &nbsp;·&nbsp;
  <a href="LICENSE">MIT License</a>
</p>
