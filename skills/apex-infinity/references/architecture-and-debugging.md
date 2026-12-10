# Architecture, Change-Impact & Causal Debugging Playbook

Load this reference only for complex debugging, change-impact analysis, or architecture-sensitive tasks.

## 1. Change-Impact Blast Radius Checklist
Before substantial edits, inspect:
- Imports & dependency direction (no cycles or layer violations).
- Public interfaces, data/DTO contracts, and backward compatibility.
- State transitions, call paths, configuration dependencies, and runtime interactions.
- Target verification at the most affected interfaces; escalate if blast radius is uncertain.

## 2. Causal Debugging Record
For difficult defects, maintain a compact record:
1. **Observation & Failure Class**: `auth | config | permission | env | tool | code`.
2. **Discriminating Experiment**: Smallest test that separates competing hypotheses (correlation != causation).
3. **Confirmed Root Cause & Rejected Hypotheses**: Evidence for the true cause and what was ruled out.
4. **2-Strike Pivot**: Never repeat a failed experiment without changing diagnostic strategy.
5. **Minimal Fix & Regression Protection**: Patch root cause (`surgical-patch`), not symptom; add targeted regression test.

## 3. Architecture Fitness Invariants
Institutionalize only constraints that protect meaningful project quality using existing test infra (dependency direction, module boundaries, API compatibility, type safety, security, a11y, perf budgets, reproducible builds).
