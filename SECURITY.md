# Security Policy

## Architectural Security Guarantees

APEX INFINITY enforces strict fail-closed invariants across its Python stdlib kernel and SQLite persistence layer:

1. **Deterministic Kernel & Permission Boundaries**: Language-model outputs, memory entries, ML recommendations, and synthesized cognitive programs cannot bypass host authorization or modify protected security/governance code (`scripts/v17/`, `scripts/v12/control.py`, `scripts/efficiency/optimizers.py`).
2. **Privacy & Credential Sanitization**: Persistent stores (`apex-learn.py`, `apex-ml.py`, `apex-eval.py`, `apex-journal.py`, `apex_common.py`) reject credentials, private keys, raw conversation transcripts, OS paths, UUIDs, and caller-specified `--project-terms` before creating or updating databases.
3. **File & Database Hardening**: SQLite directories use `0700` permissions; database, `-wal`, and `-shm` files use `0600` permissions; WAL mode (`busy_timeout=5000`) and strict non-finite JSON rejection (`NaN`/`Infinity` blocked) are enforced universally. Read-only commands never create missing database files.
4. **Zero Background Execution**: APEX INFINITY installs no global hooks, background daemons, or ambient conversation surveillance. Execution occurs strictly inside manual `/apex-infinity` invocations or explicit CLI calls.

## Reporting a Vulnerability

Before sending a report, verify that the issue is inside APEX INFINITY rather than an external host environment.

Please **do not open public GitHub issues** containing live exploits, credentials, private paths, or personal database contents. When a private maintainer security contact or repository advisory workflow is published by the repository owner, report:

- Affected module/CLI path and command line inputs.
- Reproduction steps using isolated `/tmp` synthetic fixtures.
- Observed vs expected fail-closed behavior and security impact.

Maintainers aim to acknowledge verified reports promptly, reproduce using isolated tests, add adversarial regression cases to `tests/eval-lab.sh`, and ship a patch with independent verification.
