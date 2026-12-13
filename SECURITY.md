# Security Policy

## Architectural Security Guarantees

APEX INFINITY enforces strict fail-closed invariants across its Python stdlib kernel and SQLite persistence layer:

1. **Deterministic Kernel & Permission Boundaries**: Language-model outputs, memory entries, ML recommendations, and synthesized cognitive programs cannot bypass host authorization or modify protected security/governance code (`scripts/v17/`, `scripts/v12/control.py`, `scripts/efficiency/optimizers.py`).
2. **Privacy & Credential Sanitization**: Persistent stores (`apex-learn.py`, `apex-ml.py`, `apex-eval.py`, `apex-journal.py`, `apex_common.py`) reject credentials, private keys, raw conversation transcripts, OS paths, UUIDs, and caller-specified `--project-terms` before creating or updating databases.
3. **File & Database Hardening**: SQLite directories use `0700` permissions; database, `-wal`, and `-shm` files use `0600` permissions; WAL mode (`busy_timeout=5000`) and strict non-finite JSON rejection (`NaN`/`Infinity` blocked) are enforced universally. Read-only commands never create missing database files.
4. **Zero Background Execution**: APEX INFINITY installs no global hooks, background daemons, or ambient conversation surveillance. Execution occurs strictly inside manual `/apex-infinity` invocations or explicit CLI calls.

## Reporting a Vulnerability

Before sending a report, verify that the issue is inside APEX INFINITY rather than an external host environment.

Please **do not open public GitHub issues** containing live exploits, credentials, private paths, or personal database contents.

### Private Reporting Channel

1. **GitHub Private Vulnerability Reporting (Security Advisories)**:
   - Submit a private report at: `https://github.com/Samudra-Bose/Apex/security/advisories/new`
   - *Owner Setup Note*: If GitHub Private Vulnerability Reporting is not yet enabled on the repository, the repository owner must enable **Settings → Code security and analysis → Private vulnerability reporting** in GitHub before external reporters can submit advisories.
2. Include in your report:
   - Affected module/CLI path and command line inputs.
   - Reproduction steps using isolated `/tmp` synthetic fixtures.
   - Observed vs. expected fail-closed behavior and security impact.

Maintainers aim to acknowledge verified reports promptly, reproduce using isolated tests, add adversarial regression cases to `skills/apex-infinity/tests/eval-lab.sh` or `tests/run-all.sh`, and ship a patch with independent verification.
