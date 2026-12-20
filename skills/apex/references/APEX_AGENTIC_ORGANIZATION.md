# APEX INFINITY — Hierarchical Agentic Organization & Argumentation

**Canonical Manifest**: [agents/roles.json](../agents/roles.json) (reuses native Antigravity subagents cleanly without creating duplicate specialists).

## 1. Five-Layer Conceptual Mapping
- **Executive Layer**: Executive Controller (`apex-kernel.py exec-state|executive`), Risk/Governance (`auth-fsm`, `policy-matrix`).
- **Intelligence Layer**: `research-specialist` ([agents/research-specialist.md](../agents/research-specialist.md)) + kernel epistemic/world/predictive checks (`cognition`, `world-snapshot`, `simulate`).
- **Strategic Layer**: Kernel decision science (`strategy`, `tournament`, `opportunity`).
- **Engineering Layer**: Host execution + `repo-architect` ([agents/repo-architect.md](../agents/repo-architect.md)) + `htn`/`dag` planning.
- **Assurance Layer**: Independent `quality-verifier` ([agents/quality-verifier.md](../agents/quality-verifier.md)) + `assurance`.

## 2. Delegation Contracts, Diversity & Leases
- **`agent contract`**: Validates objective, scope, `allowed_tools` (`[]` allowed for read-only roles), `prohibited_actions`, `evidence_requirements`, `resource_budget`, `escalation_conditions`. Blocks `can_expand_authority: true` and enforces `independent_verification_required: true` for `R2/R3`.
- **`agent select|compose|resolve-disagreement|argue`**: Filters verified domain capability (`reliability >= 0.7` for `R2/R3`), excludes correlated failure families (`--exclude-correlated`), weights coordination overhead against parallel gain (`compose`), resolves disagreements by evidence quality (`resolve-disagreement`), and enforces structured `ArgumentRecord` evidence + counterarguments (`argue`, rejecting majority vote as proof).
- **Concurrency Safety**: `apex-journal.py lease` enforces mutual-exclusion locks with owner + task verification and TTL expiry.
