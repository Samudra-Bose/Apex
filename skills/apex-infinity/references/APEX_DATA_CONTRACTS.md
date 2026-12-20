# APEX INFINITY — Canonical Data Contracts & Migration (`v7.0`)

**Canonical Owner**: Schema Definitions, Enums, SQLite Persistence, `v6.0 -> v7.0` Migration & Rollback.

---

## 1. Canonical Contracts (`apex-kernel.py schema-check --list`)

All 96 contracts (defined in [contracts.v7.json](../schemas/contracts.v7.json) and validated by `apex-kernel.py schema-check`) emit `schema_version = "7.0"` and strictly reject `NaN`/`Infinity` and secret patterns:

- **Proof-Carrying Intelligence & Cognitive Assurance (V17)**: `FormalSpecRecord`, `AssuranceManifestRecord`, `AssuranceGraphRecord`, `DelegationAssuranceRecord`, `RuntimeInvariantRecord`, `LearningAssuranceRecord`, `AssuranceBudgetRecord`, `AssuranceCaseV17Record`

- **Decision-Centric General Intelligence (V16)**: `DecisionRecordV16`, `DecisionCompilerRecord`, `DecisionGraphRecord`, `MultiObjectiveDecisionRecord`, `DecisionEconomicsRecord`, `CommitmentStateRecord`, `DecisionCapabilityRouteRecord`, `DecisionMonitoringRecord`, `DecisionPatternRecord`

- **Predictive World Intelligence & Closed-Loop Control (V14)**: `TemporalWorldStateRecord`, `PredictiveModelRecord`, `PredictionEvaluationRecord`, `CausalDynamicsRecord`, `ClosedLoopControlRecord`, `ResiliencePlanRecord`, `PredictiveLearningRecord`, `SimulationBudgetRecord`
- **Autonomous Knowledge Discovery & Scientific Intelligence (V15)**: `KnowledgeRecordContract`, `KnowledgeCompilationRecord`, `KnowledgeGapRecord`, `ScientificHypothesisRecord`, `FormalDiscoveryRecord`, `ExperimentOrchestrationRecord`, `CrossDomainSynthesisRecord`, `KnowledgeAdmissionRecord`, `ResearchEconomicsRecord`
- **Adaptive Cognitive Organization & Portfolios (V13)**: `CognitiveOrganizationRecord`, `ProgramPortfolioRecord`, `StrategicPortfolioRecord`, `CollectiveCoordinationRecord`, `OrgAttributionRecord`, `OrgTemplateRecord`, `CognitiveDebtRecord`, `MetaOrgGovernRecord`, `OrgEconomicsRecord`

- **Cognitive, Executive & Hierarchical**: `ExecutiveState`, `WorkspaceEntry`, `OpportunityRecord`, `ExecutiveDecisionRecord`, `HierarchicalControlRecord`, `AutonomyEnvelopeRecord`
- **Compositional Intelligence & Verification (V12)**: `CognitiveOperatorRecord`, `CapabilityGraphRecord`, `CognitiveProgramRecord`, `SynthesizedStrategyRecord`, `RepresentationTransformRecord`, `AbstractionRecord`, `MetareasoningRecord`, `VerificationContractRecord`, `CognitivePerformanceRecord`
- **Planning, Goals, Execution & Compilation**: `TaskSpec`, `Objective`, `CompiledObjectiveRecord`, `GoalDecompositionRecord`, `PlanGraph`, `ExecutionTrace`, `WorldModelSnapshot`, `ProblemModelRecord`, `SolutionDiscoveryRecord`, `AlgorithmSelectionRecord`
- **Strategy, Policy, Situation Graph & Empirical Evaluation**: `StrategicPortfolio`, `DecisionRecord`, `StrategyCandidate`, `ScenarioRecord`, `DecisionLedgerRecord`, `SituationGraphRecord`, `CognitivePolicySelectionRecord`, `OutcomeAttributionRecord`, `BenchmarkCaseRecord`, `TaskTraceRecord`, `FailureRecord`, `PolicyEvaluationRecord`
- **Epistemics, Evidence & Argumentation**: `BeliefState`, `BeliefPropositionRecord`, `ClaimRecord`, `EvidenceRecord`, `ArgumentRecord`, `AssuranceCase`
- **Agents, Tools, Memory, Learning & Skill Orchestration**: `CapabilityRecord`, `AgentContract`, `ToolInvocation`, `OutcomeRecord`, `MemoryRecord`, `LearnedPrinciple`, `CognitiveStateRecord`, `ExecutionPipelineRecord`, `PlaybookRecord`, `SkillCompositionRecord`

### Core Enums
- **Sensitivity**: `public | internal | confidential | restricted`
- **Risk Class**: `R0` (read-only) | `R1` (reversible local) | `R2` (material/multi-resource) | `R3` (high-impact/sensitive)
- **Capability State**: `UNKNOWN | DISCOVERED | CONFIGURED | PROBED | VERIFIED | UNAVAILABLE | DEGRADED | REVOKED | STALE`
- **Epistemic Status**: `Verified | Supported | Inferred | Assumed | Unknown | Contested | Refuted | Stale` (and Claim types `observed_fact | verified_fact | source_reported | inference | hypothesis | assumption | prediction | unknown | contradicted`)

---

## 2. SQLite Persistence (`apex-journal.py` `7.0`, `apex-ml.py` `8.0`, `apex-learn.py`, `apex-eval.py`)

Tables maintained via shared `scripts/apex_common.py` (`WAL` journal mode, `synchronous=NORMAL`, `busy_timeout=5000`, `0700` dir / `0600` file, static parameterized SQL + covering indexes, `is_authorization_grant=False` invariants):
- `$XDG_STATE_HOME/apex/journal.db` (`apex-journal.py` & `apex-ml.py`, schema `7.0`/`8.0`): `events` (SHA-256 chained), `task_projections`, `evidence`, `memory` + `memory_fts` (FTS5), `kg_edges`, `beliefs`, `belief_history`, `blackboard` (shared with `workspace`), `forecasts`, `experiments`, `capabilities`, `leases`, `decision_ledger`, `temporal_states`, `predictive_models`, `prediction_records`, `knowledge_records`, `knowledge_relations`, `decision_records_v16`, `decision_monitoring_v16`, `assurance_events_v17`, plus `learning_outcomes`, `policies`, `policy_evaluations`, `calibration_samples`, `cognitive_policy_stats`, `cognitive_program_stats`, `predictive_method_stats`.
- `state/learning/learning.db` (`apex-learn.py`): `learnings`, `learnings_fts`, `learning_effectiveness`, `learning_provenance`, `playbooks`, `playbook_edges`, `playbook_meta_v11`, `playbook_meta_v12`, `org_templates`, `knowledge_artifacts`, `decision_patterns`, `learning_assurance_v17`, `invocation_experiences`.
- `state/observability/v8_eval.db` (`apex-eval.py`): `execution_traces`, `failure_records`, `experiments_v10`, `step_attributions`, `org_attributions`.
- `v22_operational.db` & `EvidenceLedger` (`omega/v22_persistence.py` + `omega/evidence_ledger.py`, schema `3.0`, governed via flat `ApexRuntimeContext`): shared bi-temporal operational fact store, CPG snapshots, checkpoints, cognitive telemetry, and append-only SHA-256 ledger (`0600`).
- Read-only analytical commands (`metacog`, `self-model`, `workspace select`, `ledger query`, `cap query`, `lease list`, `forecast summary|brier`, `experiment list`, `belief history`, `temporal-state history|reconstruct`, `predict-model status|select`, `knowledge query`, `apex-learn.py knowledge-admit query|org-template match`, `apex-ml.py check-regression|method-stats|capability-frontier|meta-govern|policy-select|perf-model analyze|predict-method recommend`, `apex-kernel.py skill-route --ml-db`) use SQLite URI `?mode=ro` when present and never create DB files when absent.

---

## 3. Backward-Compatible `v6.0 -> v7.0` Migration & Rollback

- **Forward Migration (Automatic, Non-Destructive)**: `_connect()` runs `CREATE TABLE IF NOT EXISTS` for `capabilities` and `leases`, and inspects `PRAGMA table_info(experiments)` to `ALTER TABLE` missing `lineage`, `iteration`, and `max_iterations` columns while leaving existing rows intact (`RecoveryBench` verifies `old_v6.db` preservation).
- **Historical `events.schema_version` Preservation**: Existing `v6.0` rows retain `schema_version = '6.0'`; new events/responses write `'7.0'`.
- **Rollback Procedure**: Remove only the installed `apex-infinity` skill directory (or use `scripts/install-apex.sh --remove` to create a backup first); `rm -rf` is never needed on active global files since zero global files are modified.
