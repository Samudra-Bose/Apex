# APEX INFINITY

**APEX INFINITY** (Architecture **V18, Stage 26**) is a self-contained, manually invoked cognitive intelligence, strategic decision, and proof-carrying assurance architecture implemented in pure Python standard library (`96` canonical contracts, `SCHEMA_VERSION = "7.0"`).

> **Licensing Notice**: No open-source license has been assigned yet by the repository owner. See [LICENSE](./LICENSE) and [LICENSING_DECISION.md](./LICENSING_DECISION.md) (**`PUBLIC_READY_PENDING_LICENSE`**).

---

## 1. Product Identity & Relationship to ACISO and ASOS

- **APEX INFINITY** is the standalone product (`SKILL.md` skill name: `apex-infinity`).
- **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*) is an internal architectural layer **inside** APEX INFINITY (integrated in Stage 24): four-tier context budgeting (`TIER_0..TIER_3`), 10-bucket token accounting with reserved verification capacity, compact protocol envelopes, validated caching (`HIT`/`STALE`/`INVALIDATED`/`UNAUTHORIZED`), and 10-question metacognitive evaluation (`aciso-metacog`). ACISO is neither a separate product nor an external dependency.
- **ASOS** (user-specific global tooling/hook environments where installed) is completely external to APEX INFINITY. APEX has **zero dependency on ASOS** (`depends_on_asos=false`), installs no global hooks or daemons, and operates solely inside explicit `/apex-infinity` or CLI invocations.

---

## 2. Problems APEX INFINITY Addresses

1. **Unverified AI Execution**: Enforces deterministic pre-execution contract validation, graph cycle/authority checks (`assurance-graph`, `dag`), `R0..R3` risk gating, and fail-closed distinction between bounded deterministic checks and language-model reasoning.
2. **Token & Context Bloat**: Uses single-shot `apex-cetie.py preflight` / `settle`, 4-tier context packing (`context-pack`), compressed tool logs (`compress-output`), and adaptive depth profiles (`NANO` through `MISSION_CRITICAL`) so trivial tasks take a lightweight path while high-risk tasks preserve independent verification.
3. **Ephemeral, Unvalidated Learning**: Captures compact, privacy-filtered experience records (`invocation_experiences`) separately from universal lessons (`learnings`), enforces multi-observation admission, ranks retrieval using BM25 + applicability context + health scores, detects negative transfer (`NEGATIVE_TRANSFER_ROLLED_BACK`), and applies empirical-Bayes shrinkage (`n / (n + 4)`) to method prediction residuals.

---

## 3. Architecture & Major Capabilities

APEX INFINITY uses a modular monolith built around one authoritative deterministic control plane:

| Module | Ownership | Highlights |
| :--- | :--- | :--- |
| [`scripts/apex_common.py`](./scripts/apex_common.py) | Shared zero-dependency core | Strict non-finite JSON guard (`NaN`/`Inf` rejected), privacy/secret regexes, SQLite WAL `0700`/`0600` connectors, compact handoff envelopes, validated cache checking, cached sibling imports |
| [`scripts/apex-kernel.py`](./scripts/apex-kernel.py) | Deterministic control & policy plane | `96` contracts (`schema-check`), `16`-state `cog-fsm`, `formal-spec`, `program-manifest`, `assurance-graph`, `delegation-assure`, `invariant-monitor`, `assurance-case`, 4-tier `context-pack`, 18-mode `reason`, Minimax Regret & Pareto `strategy`, lazy `scripts/v11/`..`scripts/v17/` dispatch |
| [`scripts/apex-cetie.py`](./scripts/apex-cetie.py) & [`scripts/efficiency/`](./scripts/efficiency/) | Resource, token & metacog intelligence | Adaptive profiles (`NANO`..`MISSION_CRITICAL`), `preflight --context`, `settle --record-experience`, 9-bucket & 10-bucket (`--aciso`) token budgets, `aciso-metacog` (10 questions, 7 epistemic stages, utility-vs-cost & kernel immutability gates), `cache-check`, log `compress-output` |
| [`scripts/apex-learn.py`](./scripts/apex-learn.py) | Persistent cross-invocation learning | Privacy-filtered `invocation_experiences` + `after-action` `learnings` (FTS5 BM25 + applicability/health re-ranking), `transfer-eval`, negative-transfer retirement, `playbook`, `learning-assure` |
| [`scripts/apex-ml.py`](./scripts/apex-ml.py) | Empirical ML & policy governance | Method outcome tracking, UCB1/regret `policy-select`, `predict-method` (`prediction_residual = predicted_score - actual_score`, `n / (n + 4)` shrinkage, drift flagging), fail-closed policy promotion |
| [`scripts/apex-eval.py`](./scripts/apex-eval.py) | Evaluation & failure diagnostics | `13`-category benchmark runner (`schemas/benchmarks.v8.json`), matched comparators (`bench v16-vs-v17`, `bench v17-vs-v18`), `outcome-eval`, RCA `failure` clustering, `fault-propagate` |
| [`scripts/apex-journal.py`](./scripts/apex-journal.py) | Hash-chained state & world/belief store | Append-only event ledger, temporal state tracking, belief updates, knowledge records/graphs, bounded resource leases, forecasts |

For deep module maps see [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) and [`docs/ACISO.md`](./docs/ACISO.md).

---

## 4. Evolution History (`V17` -> `V18 Stage 26`)

| Milestone | Scope | Verified Baseline |
| :--- | :--- | :--- |
| **V17 (Stage 22)** | Formal specs, program manifests, decision/assurance graphs, delegation assurance, runtime invariant monitors (`scripts/v17/`) | `96` canonical contracts, `SCHEMA_VERSION = "7.0"` |
| **Stage 23 Revision** | Unified `apex_common.py`, V17 P0 fixes, `37` SQLite indexes, read-only `0`-DB-create invariants, lazy `v11..v17` imports | `286` suites, `1166/1166` checks |
| **Stage 24 ACISO** | Compact protocol envelopes, validated caching, 4-tier `context-pack`, adaptive `reason`, 10-bucket `--aciso` budget, 10-question `aciso-metacog` | `287` suites, `1183/1183` checks |
| **V18 Stage 25** | `invocation_experiences` table, cross-context `transfer-eval`, OR-token FTS5 retrieval fix, `V18_ERROR_TAXONOMY`, `bench v17-vs-v18` | `289` suites, `1202/1202` checks |
| **V18 Stage 26** | Operational `settle --record-experience -> preflight --context -> settle --applied-improved` loop, `_validate_exp_id` & `duplicate_exp_id` hardening, precision BM25+applicability re-ranking, empirical-Bayes `n/(n+4)` shrinkage calibration, contradiction/utility-cost metacog gates | `290` Evaluation Lab suites (`1026/1026`) + `195/195` preserved = **`1221/1221`** checks |

---

## 5. Requirements & Compatibility

- **Runtime**: Python `3.10+` with SQLite FTS5 enabled (verified on Python `3.14.10`).
- **Shell / OS**: POSIX / Linux environment with `bash`.
- **Dependencies**: Pure Python standard library (`0` mandatory third-party packages). Optional `tiktoken` support is guarded by `try ... except ImportError` in [`scripts/efficiency/optimizers.py`](./scripts/efficiency/optimizers.py).
- **LLM Relationship**: Host LLM execution provides natural-language understanding and generation; APEX scripts provide deterministic validation, orchestration contracts, resource accounting, and SQLite state persistence. Persistent learning **does not fine-tune LLM weights**.

---

## 6. Installation & Verification

Copy the skill into your Gemini CLI skills directory (for example `~/.gemini/config/skills/apex-infinity/`) or run directly from a local clone:

```bash
# 1. Verify syntax, self-containment, contracts (96), and SKILL.md <= 2500 bytes
python3 -m compileall -q scripts
bash scripts/skill-health.sh

# 2. Run the full Evaluation Lab (290 lab suites + 195 preserved checks in isolated /tmp fixtures)
bash tests/eval-lab.sh
```

See [`docs/INSTALLATION.md`](./docs/INSTALLATION.md) for portable skill installation, default state paths (`XDG_STATE_HOME`/skill `state/`), and clean-install verification.

---

## 7. Quick Usage Examples

Invoke manually inside Gemini CLI with `/apex-infinity`, or run the deterministic CLIs directly in isolated temporary fixtures:

```bash
# Single-shot preflight: profile + pipeline + FTS5 retrieval
python3 scripts/apex-cetie.py -c preflight --complexity moderate --risk R1 --query "sqlite WAL" --context "persistence"

# Coordinate 4-tier context packing within TIER_1
python3 scripts/apex-kernel.py context-pack --max-context-tier TIER_1 --items '[{"id":"a","context_tier":"TIER_0","content":"goal"},{"id":"b","context_tier":"TIER_3","content":"raw dump"}]'

# Evaluate ACISO 10-bucket token budget
python3 scripts/apex-cetie.py budget --profile STANDARD --aciso --spent '{"static_skill_instructions":100,"task_context":500}'

# Record privacy-filtered experience & outcome without inventing universal lessons
python3 scripts/apex-cetie.py -c settle --profile STANDARD --risk R1 --est-tokens 400 --verified-passed --no-lesson --record-experience --category procedural --source-domain local_cli

# Matched deterministic V17 vs V18 benchmark comparison
python3 scripts/apex-eval.py bench v17-vs-v18
```

See [`docs/USAGE.md`](./docs/USAGE.md) for full CLI workflows and subcommand references.

---

## 8. Persistent Learning, Security & Privacy

- Raw conversation transcripts (`transcript`, `raw_messages`, `raw_conversation`, `chain_of_thought`), credentials, private keys, OS file paths, UUIDs, and caller-supplied `--project-terms` are rejected fail-closed **before** any DB creation or write.
- A single observation creates only an `admitted_provisional_candidate` (never a universal rule); cross-context `transfer-eval` requires `target_domain != source_domain` and `sample_size >= 3` before validating transfer, and automatically rolls back/retires negative transfer (`delta < -0.05`).
- Read-only queries never create missing database files; database directories use `0700` permissions and DB/`-wal`/`-shm` files use `0600`.
- See [`docs/LEARNING.md`](./docs/LEARNING.md), [`docs/SECURITY_MODEL.md`](./docs/SECURITY_MODEL.md), and [`SECURITY.md`](./SECURITY.md).

---

## 9. Limitations & Maturity Status

- **Synthetic vs. Real-World Evidence**: Automated suites (`1221/1221`) and `bench v17-vs-v18` (`4/4` vs `0`) verify deterministic contracts, regressions, IR precision/recall, shrinkage calibration, and separate-process persistence in isolated fixtures. They do **not** claim unrestricted AGI, LLM accuracy gains without host model evaluation, or large-scale multi-user production telemetry.
- **Calibration Scope**: `apex-ml.py` applies empirical-Bayes mean residual shrinkage (`mean_signed_bias_only_not_full_probabilistic`), not full Bayesian posterior density estimation.
- **Manual Boundary**: Preflight/settle automation is instruction-mediated via [`SKILL.md`](./SKILL.md) rather than enforced by global background hooks.
- **Deferred Items**: External SMT/theorem provers, non-shadow online RL, and remote signing remain deferred (`references/APEX_IMPLEMENTATION_ROADMAP.md`).

---

## 10. Contributing, License & Documentation Index

- **Contributing**: See [`CONTRIBUTING.md`](./CONTRIBUTING.md) and [`CODE_OF_CONDUCT.md`](./CODE_OF_CONDUCT.md).
- **License**: **Pending owner approval** — see [`LICENSE`](./LICENSE) and [`LICENSING_DECISION.md`](./LICENSING_DECISION.md).
- **Docs**: [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | [`docs/INSTALLATION.md`](./docs/INSTALLATION.md) | [`docs/USAGE.md`](./docs/USAGE.md) | [`docs/ACISO.md`](./docs/ACISO.md) | [`docs/LEARNING.md`](./docs/LEARNING.md) | [`docs/EVALUATION.md`](./docs/EVALUATION.md) | [`docs/SECURITY_MODEL.md`](./docs/SECURITY_MODEL.md) | [`docs/DEVELOPMENT.md`](./docs/DEVELOPMENT.md) | [`docs/RELEASE_HISTORY.md`](./docs/RELEASE_HISTORY.md).
# Apex
