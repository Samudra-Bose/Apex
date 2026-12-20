# Coding-Agent Guide (`AGENTS.md`)

This repository contains **APEX INFINITY** (`V1`–`V40` / Project Chrysalis), a self-contained, manually invoked cognitive intelligence, formal verification, bounded synthesis, cache-aware token optimization, and proof-carrying assurance skill for coding agents.

- **APEX INFINITY**: The product (`skills/apex-infinity/`).
- **Unified Entrypoint**: `skills/apex-infinity/scripts/apex.py` (`ApexSovereignFacade` over `ApexRuntimeContext`), alongside classic `apex-{kernel,cetie,journal,learn,ml,eval}.py` and deep `omega/coordinator.py`.
- **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*): Integrated internal cognitive/resource/metacognitive layer inside APEX INFINITY.
- **ASOS**: External global tooling (not part of APEX, not required, never modified).

---

## 1. Repository Layout

- `skills/apex-infinity/`: Canonical self-contained Agent Skill package (`SKILL.md`, `scripts/`, `scripts/omega/`, `schemas/`, `agents/`, `references/`, `tests/`, `state/`).
- `scripts/`: Packaging & security helpers (`install-apex.sh`, `verify-install.sh`, `security-scan.py`).
- `tests/`: Unified repository test runner (`run-all.sh`).
- `docs/`: Public user, installation, architecture, security, contributor guides, and interactive Atlas (`docs/index.html`).
- `.github/`: CI workflows, issue templates, and PR template.

---

## 2. Deterministic Agent Onboarding Procedure

When asked to install APEX INFINITY from this repository:

1. **Read instructions**: Inspect `README.md`, `AGENTS.md`, and `skills/apex-infinity/SKILL.md`.
2. **Inspect target**: Check whether a target skill directory already exists globally or per-project (`~/.gemini/config/skills/apex-infinity`, `~/.agents/skills/apex-infinity`, or `<project>/.agents/skills/apex-infinity`). Never overwrite an unrelated skill or symlink.
3. **Check prerequisites**: Verify `python3` (`3.10+` with SQLite FTS5) and `bash`.
4. **Explain intended scope**: State clearly whether installing globally or per-project.
5. **Install only the requested skill**:
   - Via Agent Skills CLI: `npx skills add Samudra-Bose/Apex --skill apex-infinity -g`
   - Or via local safe installer: `bash scripts/install-apex.sh --scope global` (use `--upgrade` if already installed so a backup is created first).
6. **Run verification**: `bash scripts/verify-install.sh <installed_path>`.
7. **Report**: Return exact installed path, health output, and verification exit status.

Never blindly execute arbitrary scripts outside the documented install/verify/test commands.

---

## 3. Verification & Test Commands

```bash
# Quick verification of packaged skill
bash scripts/verify-install.sh

# Static AST hygiene + cycle audit (210 scripts)
python3 -B skills/apex-infinity/scripts/apex_ast_audit.py --fail-on-defects --summary-only

# Full suite (compile + health + installer lifecycle + 290 Evaluation Lab suites + 195 preserved checks)
bash tests/run-all.sh
```

---

## 4. Non-Negotiable Invariants for Contributors & Agents

- **One runtime authority**: Preserve the `96` canonical contracts (`SCHEMA_VERSION = "7.0"`) and single `ApexRuntimeContext` store/ledger/memory/registry spine (`is_authorization_grant = False` universally). Never create competing DBs or bypass `R2/R3` authorization.
- **`SKILL.md` size cap**: `skills/apex-infinity/SKILL.md` must stay `<= 2500` bytes (enforced by `skill-health.sh`).
- **Read-only zero-DB-create**: Read-only queries (`retrieve`, `recommend`, `query`, `verify`, `telemetry`, `export`, `apex.py health|map|diagnose|strategize|pack|bench`) must never create missing SQLite files.
- **Privacy & security**: Never persist secrets, OS paths, raw transcripts, or `--project-terms` into durable learning stores; never commit `.db`, `-wal`, `-shm`, `.bak`, or `__pycache__` artifacts.
- **Honest claims**: Distinguish offline deterministic fixture benchmarks from live LLM/repository task evidence; APEX does not fine-tune LLM weights.
