# Adaptive Test & Domain Verification Checklists (V0–V5)

Load this reference when selecting verification depth or domain-specific tests.

## 1. Adaptive Test Selection Matrix
Select by change surface, dependency impact, risk, and runtime cost (never install new frameworks unapproved):
- **Unit / Component (`V2`)**: Isolated logic, state transitions, error/empty/loading paths.
- **Integration / Contract (`V3`)**: Cross-module boundaries, API schemas, DB rollbacks.
- **Property-Based**: Complex invariants, serialization/round-trip laws.
- **Differential**: Refactoring or migrations comparing old vs new behavior.
- **Fuzzing**: Parsers or untrusted input handlers with security/reliability risk.
- **Mutation**: When test-suite strength is uncertain and cost is justified.
- **Real Browser / Perf (`V4`)**: Playwright `browser_snapshot` (1280x800 & 375x667), console/network errors, keyboard nav, contrast; `chrome-devtools` traces.

## 2. Domain Checklists & Degraded-Mode Rules
- **Frontend**: A11y, real browser behavior, responsive layouts, performance.
- **Backend & Full-Stack**: Contracts, auth, input validation, error handling, real FE-BE integration (mocks != live prod).
- **AI/ML & Data**: Data integrity, fixed seeds/reproducibility, leakage checks, baselines, eval metrics, memory/VRAM.
- **Infra & Desktop/Linux**: Config validity, permissions, deployment safety, rollback, runtime/resource diagnostics.
- **Research**: Source quality, freshness, corroboration, assumptions, uncertainty.
- **Degraded Mode**: If browser/test/MCP tools are unavailable, execute available static checks (`V0/V1`) and explicitly report unverified runtime scope.
