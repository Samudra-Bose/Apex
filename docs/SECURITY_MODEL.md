# Security & Privacy Model

## 1. Fail-Closed Authorization Plane

- Language-model proposals, retrieved memories, predictive scores, and cognitive programs never grant execution authority.
- Kernel routing enforces deterministic `auth-fsm`, `cog-fsm` transition preconditions (`--verify-passed` gating for `R2`/`R3`), and immutable kernel security constraints (`scripts/v12/control.py` `evaluate_self_improvement_gate`, `scripts/v17/` assurance modules).
- Multi-agent delegation (`scripts/v17/delegation_runtime.py`, `agents/roles.json`) blocks capability self-expansion (`executed_capabilities` validated against `authorized_capabilities` and `forbidden_operations`) and preserves conflicting evidence rather than overriding safety via majority votes.

## 2. Privacy & Identifier Sanitization (`scripts/apex_common.py`)

Before any experience record, lesson, failure trace, hypothesis, or journal entry can be created:
- Rejects raw transcript payloads (`transcript`, `raw_messages`, `raw_conversation`, `chain_of_thought`) and regex-detected dialogue markers (`TRANSCRIPT_RE`).
- Rejects credential patterns (`sk-`, `ghp_`, `github_pat_`, `Bearer`, PEM private keys, `api_key=...`, `secret:...`), sensitive files (`.env`, `id_rsa`, `/etc/shadow`, `/etc/passwd`, including across `:`/`=` delimiters), OS filesystem paths (`PATH_LEAK_RE`), UUIDs, and caller-provided `--project-terms`.
- `_validate_exp_id()` in `scripts/apex-learn.py` restricts caller-supplied IDs to `^[A-Za-z0-9._-]{1,64}$`, runs `_privacy_check()`, and fails closed on `duplicate_exp_id`.

## 3. SQLite & Filesystem Containment

- State directories are enforced at `0700`; database, `-wal`, and `-shm` files are enforced at `0600` (`connect_rw()`).
- Read-only commands (`retrieve`, `recommend`, `query`, `verify`, `telemetry`, `export`) use `connect_ro()` (`file:...?mode=ro` URI) or existence checks and **never create missing DB files**.
- Malformed or non-finite JSON (`NaN`, `Infinity`, `-Infinity`) is rejected via `loads_strict_json()` before persistence.
