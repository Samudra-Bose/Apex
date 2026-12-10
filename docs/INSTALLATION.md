# Installation & Runtime Setup

## Requirements

- **Python**: `3.10+` with SQLite FTS5 enabled (verified on Python `3.14.10`).
- **Shell / OS**: POSIX/Linux with `bash`.
- **Mandatory External Packages**: None (standard library only). Optional `tiktoken` enhances exact token measurement when installed locally.

## Option 1: Install via `skills` CLI (Recommended)

APEX INFINITY follows the standard Agent Skills repository layout (`skills/apex-infinity/SKILL.md`), compatible with Gemini CLI, Claude Code, Codex CLI, Cursor, Windsurf, and Antigravity:

```bash
npx skills add Samudra-Bose/Apex --skill apex-infinity -g
```

To preview discovered skills without installing:

```bash
npx skills add Samudra-Bose/Apex --list
```

## Option 2: Install via `scripts/install-apex.sh`

From a local clone of this repository:

```bash
bash scripts/install-apex.sh --scope global
bash scripts/verify-install.sh
```

Supports `--scope global|project`, `--target DIR`, `--upgrade`, `--reinstall`, `--remove`, and `--dry-run`. Existing `state/` directories are preserved across upgrades and pre-overwrite backups are created automatically.

## Option 3: Manual Skill Copy

1. Copy `skills/apex-infinity` into a standard skill directory:

```bash
mkdir -p ~/.gemini/config/skills/apex-infinity
cp -a skills/apex-infinity/. ~/.gemini/config/skills/apex-infinity/
```

2. Verify skill health and full tests from the installed directory:

```bash
cd ~/.gemini/config/skills/apex-infinity
python3 -m compileall -q scripts
bash scripts/skill-health.sh
bash tests/eval-lab.sh
```

Expected health output:
- `SKILL: apex-infinity (bytes=2374, self_contained=true, depends_on_asos=false)`
- `CONTRACTS: 96 schema=contracts.v7.json`
- `DANGLING_SYMLINKS: 0`

## Running Directly from a Local Checkout

From the repository root:

```bash
python3 skills/apex-infinity/scripts/apex-kernel.py --help
python3 skills/apex-infinity/scripts/apex-cetie.py --help
bash skills/apex-infinity/scripts/skill-health.sh
bash tests/run-all.sh
```

## Persistent State Locations, Backups & Recovery

Runtime databases are created **only on explicit write operations** (never by read-only queries) and use `0700` directory + `0600` DB/`-wal`/`-shm` permissions:

| Store | Default Location | Purpose |
| :--- | :--- | :--- |
| Learning & Experience DB | `state/learning/learning.db` (relative to skill root) | `learnings`, `learnings_fts`, `learning_effectiveness`, `invocation_experiences`, `playbooks`, `decision_patterns`, `learning_assurance_v17` |
| Journal & ML DB | `${XDG_STATE_HOME:-~/.local/state}/apex/journal.db` | Hash-chained `events`, `evidence`, `belief`, `knowledge`, `learning_outcomes`, `predictive_method_stats` |
| Evaluation DB | `state/observability/v8_eval.db` (relative to skill root) | Traces, FMEA failure records, controlled experiment records |

You can override any DB path explicitly with `--db <path>` or `--learn-db <path>` / `--ml-db <path>`.

**Backup & Recovery**: Because SQLite runs in WAL mode, stop active APEX CLI commands before copying state directories, or use `sqlite3 ... ".backup ..."` to snapshot consistently.

## Troubleshooting

- **`SKILL.md exceeds 2500 bytes`**: Keep user edits in `docs/` or `references/`; `SKILL.md` must remain `<= 2500` bytes.
- **`non-finite JSON constant` or `privacy_filter_rejected`**: APEX rejects `NaN`/`Infinity`, credential patterns, raw transcripts, and explicit filesystem paths by design. Use abstract identifiers and finite numeric inputs.
