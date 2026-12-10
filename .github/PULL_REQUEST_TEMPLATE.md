## Summary

Describe the change, single-owner module(s) modified, and architectural rationale.

## Checklist

- [ ] Changes stay strictly bounded to APEX INFINITY (zero ASOS or private global config dependencies)
- [ ] `python3 -B -m compileall -q skills/apex-infinity/scripts` passes
- [ ] `bash skills/apex-infinity/scripts/skill-health.sh` passes (`SKILL.md <= 2500B`, `96` contracts)
- [ ] `bash tests/run-all.sh` passes with zero weakened assertions
- [ ] Zero `.db`, `-wal`, `-shm`, `__pycache__`, secrets, or personal paths committed
- [ ] Documentation (`README.md`, `docs/`, `CHANGELOG.md`) updated cleanly if behavior changed
