# APEX INFINITY — Governance, Runtime Guard & Skill Boundary

## 1. Absolute Installation Boundary
All APEX INFINITY code, schemas, agent manifests, references, and tests live strictly inside the installed `apex-infinity` skill root (for example `~/.gemini/config/skills/apex-infinity/`, `~/.agents/skills/apex-infinity/`, or `<repo>/.agents/skills/apex-infinity/`).
- **Manually Invoked Only**: Activates solely on `/apex-infinity` or explicit user request.
- **Zero Side Effects Elsewhere**: No global `GEMINI.md` changes, no global hooks, no plugin installs/disables, no ASOS dependency, and no changes to existing ASOS config.

## 2. Authoritative Control Plane
1. Host OS & Antigravity native permissions remain supreme.
2. Kernel (`apex-kernel.py`) is pure read-only stdlib; journal (`apex-journal.py`) enforces SHA-256 event hash chaining, `0700`/`0600` file perms, and secret rejection.
3. Mutations follow: `Inspect -> Baseline -> Checkpoint -> Authorize (auth-fsm) -> Execute (mpc-step + lease + runtime-monitor) -> Validate (tx + skill-audit) -> Verify (quality-verifier + assurance) -> Commit or Recover`.
4. Neither LLM output nor agent self-reporting counts as verification evidence.
