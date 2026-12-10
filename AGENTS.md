# Coding-Agent Guide (`AGENTS.md`)

This repository contains **APEX INFINITY** (`V18, Stage 26`), a self-contained, manually invoked cognitive intelligence, strategic decision, and proof-carrying assurance skill for coding agents.

- **APEX INFINITY**: The product (`skills/apex-infinity/`).
- **ACISO** (*Autonomous Cognitive Intelligence & Strategic Orchestration*): Integrated internal cognitive/resource/metacognitive layer inside APEX INFINITY.
- **ASOS**: External global tooling (not part of APEX, not required, never modified).

---

## 1. Repository Layout

- `skills/apex-infinity/`: Canonical self-contained Agent Skill package (`SKILL.md`, `scripts/`, `schemas/`, `agents/`, `references/`, `tests/`, `state/`).
- `scripts/`: Packaging helpers (`install-apex.sh`, `verify-install.sh`).
- `tests/`: Unified repository test runner (`run-all.sh`).
- `docs/`: Public user, installation, architecture, security, and contributor guides.
- `.github/`: CI workflows, issue templates, and PR template.

---

## 2. Deterministic Agent Onboarding Procedure

When asked to install APEX INFINITY from this repository:

1. **Read instructions**: Inspect `README.md`, `AGENTS.md`, and `skills/apex-infinity/SKILL.md`.
2. **Inspect target**: Check whether `~/.gemini/config/skills/apex-infinity` or `~/.agents/skills/apex-infinity` (or project `.agents/skills/apex-infinity`) already exists. Never overwrite an unrelated skill.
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

# Full suite (compile + health + installer lifecycle + 290 Evaluation Lab suites + 195 preserved checks)
bash tests/run-all.sh
```

---

## 4. Non-Negotiable Invariants for Contributors & Agents

- **One control plane**: `skills/apex-infinity/scripts/apex-kernel.py` (`96` canonical contracts, `SCHEMA_VERSION = "7.0"`). Do not create a competing kernel or duplicate SQLite store.
- **`SKILL.md` size cap**: `skills/apex-infinity/SKILL.md` must stay `<= 2500` bytes (enforced by `skill-health.sh`).
- **Read-only zero-DB-create**: Read-only queries (`retrieve`, `recommend`, `query`, `verify`, `telemetry`, `export`) must never create missing SQLite files.
- **Privacy & security**: Never persist secrets, OS paths, raw transcripts, or `--project-terms` into durable learning stores; never relax `R2/R3` authorization or kernel immutability checks; never commit `.db`, `-wal`, `-shm`, or `__pycache__` artifacts.
- **Honest claims**: Distinguish synthetic fixture evaluations from real-world task evidence; APEX does not fine-tune LLM weights.
