# APEX INFINITY V17+ — Proof-Carrying Intelligence & Formal Cognitive Assurance Architecture

**Canonical Owner**: Architecture Doctrine, Plane Separation, Reasoning Engines & Module Boundaries (`96` contracts in `schemas/contracts.v7.json`, `SKILL.md` `<= 2500B`).

---

## 1. Two-Plane Architectural Doctrine (Modular Monolith)

APEX separates intelligence from deterministic governance across one modular monolith inside `scripts/`:

1. **Cognitive & Discovery Intelligence Plane**:
   - **Kernel & Compositional Control**: `scripts/apex-kernel.py` (with lazy `v11..v17` dispatch + shared zero-dependency `scripts/apex_common.py`) exposing `meta-route`, `compile-objective`, `hierarchy`, `sit-graph`, `synthesize-program`, `org-design`, `temporal-world`, `predict-engine`, `closed-loop`, `knowledge-substrate`, `knowledge-compile`, `gap-discover`, `hypothesis-engine`, `formal-discover`, `experiment-orchestrate`, `cross-synthesis`, `decision-compile`, `decision-graph`, `multi-objective`, `decision-econ`, `commitment-gate`, `decision-route-caps`, `decision-monitor`, `decision-quality`, `v16-route`, `formal-spec`, `program-manifest`, `assurance-graph`, `delegation-assure`, `invariant-monitor`, `assurance-case`, and `v17-route`.
   - **Unified Coding-Agent Facade & Runtime Bus (`scripts/apex.py` + `omega/apex_facade.py` + `omega/runtime_context.py` + `omega/unified_bridge.py`)**: Unifies `V1–V18` contracts/FSM/assurance gates with the acyclic `129`-module `omega/` stack (`0` Tarjan SCC cycles) over a single flat `ApexRuntimeContext` and `UnifiedArchitectureBridge` (`auto|map|diagnose|strategize|verify|repair|pack|health|bench`, `is_authorization_grant=False`).
   - **Shared Core (`scripts/apex_common.py`)**: Single authoritative owner for strict finite JSON parsing, secret/path/PII filters, WAL SQLite `0700/0600` connectors, uniform `-c/--compact` and `--format json|human` output, and cached sibling imports.
   - **Resource & Economics (`scripts/apex-cetie.py`)**: Adaptive depth, `preflight`/`settle`, hierarchical budgets, `metareason`, `org-economics`, `sim-budget`, `research-budget`, `decision-budget`, and `assurance-budget`.
   - **Empirical ML & Governance (`scripts/apex-ml.py`)**: Shadow routing, calibration/drift, `capability-frontier`, `policy-select`, `predict-method`, `model-trust`, `meta-science-govern`, `meta-decision-govern`, and `meta-assurance-govern`.
   - Outputs **proposals, bounded computations, and evidence-tagged candidates only**.
2. **Deterministic Governance & Persistence Plane**:
   - Authoritative native OS/Antigravity host permissions + deterministic stdlib kernel (`cog-fsm` with `--v10-*`..`--v17-*`, `auth-fsm`, `dag`, `tx`, `gateway`, `cap`) + SQLite transactional stores (`scripts/apex-journal.py` `journal.db` incl. `decision-state` & `assurance-event`, `scripts/apex-learn.py` `learning.db` incl. `decision-pattern` & `learning-assure`, `scripts/apex-eval.py` `v8_eval.db`).
   - **Invariants**: No LLM, memory item, ML score, or synthesized artifact can bypass native permissions, expand authority, or mutate protected source files. Invalid CLI `--spec` writes fail before SQLite creation, and read-only queries never create missing DB files. Zero ASOS or global hook dependency.

---

## 2. Four Complementary Reasoning Engines & Arbitration (`arbitrate`)

- **Neural**: Semantic comprehension, code reading, hypothesis generation, synthesis (provider-neutral Antigravity model/subagent layer).
- **Symbolic**: Pure stdlib deterministic kernel (`apex-kernel.py`) + sandboxed AST evaluator (`scripts/v15/formal_experiment.py`) enforcing FSM transitions, Pareto dominance, Minimax Regret, DAG cycle/writer-conflict detection, and schema contracts.
- **Probabilistic**: `simulate`, VOI stopping rules, Brier/ECE calibration, and Beta-Binomial/UCB1 posteriors.
- **Empirical**: Hash-chained journal, temporal state history, knowledge records/relations (`journal.db`), validated artifacts (`learning.db`), and evaluation traces/FMEA (`v8_eval.db`).
- **Arbitration (`apex-kernel.py arbitrate`)**: Symbolic hard constraints veto conflicting proposals (`BLOCKED_BY_SYMBOLIC_CONSTRAINTS`); cross-engine disagreements remain explicit (`UNRESOLVED_DISAGREEMENT_PRESERVED`) without majority-vote truth claims.

---

## 3. Cognitive Pipeline, Agent Hierarchy & Single-Owner Reference Map

- **Unified Lifecycles**: Preserves canonical `16`-state `cog-fsm` across V10–V17 routing (`v17-route` / `--v17-from`..`--v17-to` `11`-stage assured pipeline), bypassing heavy formal/assurance ceremony for trivial requests while enforcing mandatory security/auth gates.
- **Agent Organization**: Skill-local role contracts defined in `agents/roles.json` (`repo-architect`, `research-specialist`, `quality-verifier`) executed via native subagent invocation under `AgentContract` (`can_expand_authority: false`, `R2/R3` requires independent verification) and exclusive SQLite `lease` locks.

| Concern | Single Authoritative Owner |
| :--- | :--- |
| Manual activation & skill dispatch | `SKILL.md` (`name: apex-infinity`, `<= 2500B`) |
| Machine-readable schemas | `schemas/contracts.v7.json` (`96` contracts) |
| Skill-local agent specs | `agents/roles.json` & `agents/*.md` |
| System topology & plane doctrine | `references/APEX_ARCHITECTURE.md` |
| Unified facade & runtime bus | `scripts/apex.py`, `omega/apex_facade.py`, `omega/runtime_context.py`, `omega/unified_bridge.py` (`ApexRuntimeContext`) |
| Cognitive architecture (`V8–V40`) | `references/APEX_COGNITIVE_ARCHITECTURE.md` |
| Trust boundaries & security mitigations | `references/APEX_THREAT_MODEL.md` |
| Phase DAG & capability maturity status | `references/APEX_IMPLEMENTATION_ROADMAP.md` & `references/APEX_ROADMAP.md` |
| Schemas, SQLite DDL & migrations | `references/APEX_DATA_CONTRACTS.md` |
| Benchmark definitions & measured runs | `references/APEX_EVALUATION.md` |
| Operational playbooks | `sovereign-intelligence.md`, `cognitive-os.md`, `ml-and-strategy.md`, `architecture-and-debugging.md`, `domain-verification.md`, `token-and-tool-playbooks.md` |
