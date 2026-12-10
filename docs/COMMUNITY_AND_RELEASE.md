# Community, Release Policy & Ecosystem Readiness

## 1. Release Readiness Status

- **Current Status**: `UNIFIED_RELEASE_READY_PENDING_LICENSE`
- **Architecture**: APEX INFINITY V18 (Stage 26), integrating V17 formal assurance and ACISO strategic orchestration
- **Schema Version**: `7.0` (`96` canonical contracts)
- **Licensing**: Pending explicit owner license selection in [LICENSE](../LICENSE) and [LICENSING_DECISION.md](../LICENSING_DECISION.md).

---

## 2. Target Users & Onboarding

APEX INFINITY is built for:
1. **AI-assisted software engineers** using CLI/IDE coding agents (Gemini CLI, Claude Code, Codex CLI, Cursor, Windsurf, Antigravity) who want structured reasoning, verification-first planning, and bounded token budgets on demand via `/apex-infinity`.
2. **Agentic systems researchers & builders** studying deterministic control planes, proof-carrying program composition, BM25 experience retrieval, and prediction calibration without external service dependencies.
3. **Engineering teams** needing an auditable, zero-background-hook skill package that respects repository boundaries and privacy filters.

### 3-Minute Onboarding Path
1. Install the skill via `npx skills add Samudra-Bose/Apex --skill apex-infinity -g` or `bash scripts/install-apex.sh --scope global`.
2. Verify the install with `bash scripts/verify-install.sh`.
3. Invoke `/apex-infinity` manually inside your coding agent for a complex debugging, architecture, or refactoring task.

---

## 3. Release & Versioning Policy

- **Architecture version vs. schema version**: Architecture evolution (`V17`, `V18 Stage 25`, `V18 Stage 26`) is tracked separately from `SCHEMA_VERSION` (`7.0`). Never bump `SCHEMA_VERSION` unless canonical contract layouts actually change.
- **No unverified claims**: Release notes and benchmarks must cite only directly executed counts from `bash tests/run-all.sh` and `bash skills/apex-infinity/scripts/skill-health.sh`.
- **No runtime artifacts in Git**: `state/*.db*`, `__pycache__/`, and temporary backups must never be committed.

---

## 4. Release Checklist

Before tagging or merging a release PR:
- [ ] `python3 -m compileall -q skills/apex-infinity/scripts` passes with exit code `0`.
- [ ] `bash skills/apex-infinity/scripts/skill-health.sh` passes (`SKILL.md <= 2500B`, `96` contracts, `3` roles, `0` dangling symlinks).
- [ ] `bash tests/run-all.sh` passes (`1221/1221` Evaluation Lab checks + isolated install/upgrade/remove test).
- [ ] `npx --yes skills add . --list` discovers `apex-infinity`.
- [ ] Zero committed `.db`/`.sqlite` files and zero machine-specific `/home/...` or `/Users/...` paths.
- [ ] All relative Markdown links verified.
- [ ] [CHANGELOG.md](../CHANGELOG.md) and [docs/RELEASE_HISTORY.md](RELEASE_HISTORY.md) updated.
- [ ] Owner has confirmed [LICENSE](../LICENSE) terms before public tag publication.

---

## 5. Rollback Procedure

If a release introduces a regression:
1. Revert the merge commit on `main` (`git revert -m 1 <merge_sha>`) rather than force-pushing.
2. Users who installed via `scripts/install-apex.sh` can restore their pre-upgrade backup directory created automatically under their skill parent directory, or run `bash scripts/install-apex.sh --remove` followed by installing the previous release tag.

---

## 6. Ethical Community & Ecosystem Channels

Once licensing is finalized by the repository owner, appropriate channels for sharing APEX INFINITY include:
- GitHub Releases and Discussions on `Samudra-Bose/Apex`
- `skills.sh` / `npx skills` ecosystem listings (via standard `skills/apex-infinity/SKILL.md` discovery)
- Technical blog posts or architecture walkthroughs linking directly to [docs/ARCHITECTURE.md](ARCHITECTURE.md) and reproducible `bash tests/run-all.sh` benchmarks (explicitly noting synthetic Evaluation Lab vs. real-world invocation evidence).
