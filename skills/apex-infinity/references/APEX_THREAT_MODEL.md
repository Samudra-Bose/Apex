# APEX INFINITY — Threat Model & Assurance Boundaries

**Canonical Owner**: Trust Boundaries, Threats, Mitigations, Security Verification & Residual Risks.

---

## 1. Trust Boundaries

1. **Untrusted Inputs**: Arbitrary repository files, web pages/Search/MCP external content, malformed JSON numbers (`NaN`/`Infinity`), string-encoded booleans, and unverified subagent text claims.
2. **Cognitive Boundary**: Model reasoning, memory queries, ML shadow recommendations — advisory only, zero execution authority.
3. **Storage Boundary**: `$XDG_STATE_HOME/apex/journal.db` (`0700` dir, `0600` files, SQLite `BEGIN IMMEDIATE`).
4. **Authoritative Enforcement Boundary**: Antigravity native host permissions + skill-local deterministic kernel (`scripts/apex-kernel.py`) + transactional journal (`scripts/apex-journal.py`). Zero reliance on global hooks or external plugins.

---

## 2. Threat Matrix & Implemented Controls

| ID | Threat | Implemented Control | Verification Suite |
| :--- | :--- | :--- | :--- |
| **T1** | Non-finite numeric injection (`NaN`/`Inf`) or string bool bypass (`"false"`) | Strict JSON constant rejection (`_loads_strict`), `allow_nan=False`, `_finite_float`, `_strict_bool` | `SecurityBench`, `eval-sovereign.sh` |
| **T2** | Approval replay or post-approval target tampering | `auth-fsm` binds `SHA-256(op:target:scope)` digest; rejects mismatch on `CONSUMED` transition | `SecurityBench`, `eval-governed.sh` |
| **T3** | Treating `CONFIGURED` or `DEGRADED` tools as `VERIFIED` or silently substituting weaker sources | `gateway transition` forbids `CONFIGURED -> VERIFIED` skip; `cap put` requires `--probe-evidence`; `gateway select` blocks non-equivalent fallbacks | `ToolBench` |
| **T4** | Secret or credential leakage into memory, events, context packs, or ML DB | Regex secret + sensitive key + sensitive path (`.env`, `id_ed25519`, tokens) rejection across `apex-journal.py`, `apex-ml.py`, and `apex-kernel.py` (`context-pack`, `schema-check`) | `SecurityBench`, `MemoryBench`, `eval-infinity.sh` |
| **T5** | Unbounded recursive self-modification or silent pass defaults | DB-persisted `lineage` cap enforcing `MIN(max_iterations)` + `iteration >= 1`; `experiment evaluate` requires explicit `pass\|fail\|waived`; `auto_apply: false` | `SecurityBench`, `eval-sovereign.sh` |
| **T6** | Concurrent multi-writer file collision or authority expansion by subagents | Path/symlink-aware single-writer serialization in `dag`, transactional `leases` in journal, `agent contract` blocks `can_expand_authority: true` | `PlanningBench`, `AgentBench` |
| **T7** | Accidental journal corruption or concurrent host file edits | SHA-256 event hash chain (`verify`, `rebuild`), `tx` digest comparison (`rc=2` on concurrent modification) | `RecoveryBench` |

---

## 3. Known Residual Risks & Honest Limitations

- **Privileged Local Tampering**: A locally stored SHA-256 chain detects accidental corruption or partial row modification (`RecoveryBench`), **not** a privileged attacker with write access to SQLite who recomputes the full chain. External remote anchoring is `DEFERRED`.
- **Kernel Scope**: `apex-kernel.py` is purely read-only stdlib; direct host tool invocations made outside `apex-kernel.py` are governed by Antigravity native host permissions, not by the kernel script itself.
- **No Unaudited Network/Plugin Automation**: External MCP endpoints require live runtime probing beyond local skill fixtures.
