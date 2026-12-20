#!/usr/bin/env python3
"""APEX SINGULARITY Pure Read-Only Policy & Validation Kernel (stdlib only).

Separates Task Lifecycle from Operation Authorization, enforces lexicographic
decision constraints, and never mutates state or accesses credentials.
"""

from __future__ import annotations

import importlib
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path
    from typing import Any, Dict, List, Set

_SCRIPTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SKILL_ROOT_STR = os.path.dirname(_SCRIPTS_DIR)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)


def __getattr__(name: str) -> Any:
    if name == "SKILL_ROOT":
        from pathlib import Path

        val = Path(_SKILL_ROOT_STR)
        globals()["SKILL_ROOT"] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

from cli_backends.consts import (  # noqa: E402,F401
    CAPABILITY_STATES,
    CAUSAL_LEVELS,
    COG_STATES,
    CONTROL_MODES,
    PIPELINE_STAGES,
    PROBLEM_CLASSES,
    RISK_ORDER,
    SENSITIVITY_LEVELS,
    STRATEGIC_HORIZONS,
    V10_EXTENDED_STATE_MAP,
    _V11_KEYS,
    _V12_KEYS,
    _V13_KEYS,
    _V14_KEYS,
    _V15_KEYS,
    _V16_KEYS,
    _V17_KEYS,
)

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"

COGNITIVE_MODES = ("FAST", "FOCUSED", "DEEP", "ADVERSARIAL", "RESEARCH", "MULTI-AGENT", "VERIFIED")
EPISTEMIC_STATES = ("Verified", "Supported", "Inferred", "Assumed", "Unknown", "Contested", "Refuted", "Stale")
PORTFOLIO_ACTIONS = ("START", "CONTINUE", "ACCELERATE", "DEFER", "SIMPLIFY", "STOP", "RECONSIDER")
SENSITIVITY_RANK = {name: idx for idx, name in enumerate(SENSITIVITY_LEVELS)}

CAPABILITY_TRANSITIONS: Dict[str, Set[str]] = {
    "UNKNOWN": {"DISCOVERED", "UNAVAILABLE"},
    "DISCOVERED": {"CONFIGURED", "PROBED", "UNAVAILABLE", "REVOKED"},
    "CONFIGURED": {"PROBED", "UNAVAILABLE", "REVOKED", "STALE"},
    "PROBED": {"VERIFIED", "DEGRADED", "UNAVAILABLE", "REVOKED", "STALE"},
    "VERIFIED": {"DEGRADED", "UNAVAILABLE", "REVOKED", "STALE"},
    "DEGRADED": {"PROBED", "VERIFIED", "UNAVAILABLE", "REVOKED", "STALE"},
    "STALE": {"PROBED", "UNAVAILABLE", "REVOKED"},
    "UNAVAILABLE": {"DISCOVERED", "PROBED", "REVOKED"},
    "REVOKED": set(),
}

CANONICAL_CONTRACTS: Dict[str, Dict[str, Any]] = {
    "TaskSpec": {"required": ["task_id", "objective", "risk_classification"], "optional": ["deliverables", "non_goals", "acceptance_criteria", "verification_plan"]},
    "Objective": {"required": ["objective_id", "desired_outcome", "priority", "time_horizon", "success_measures"], "optional": ["dependencies", "constraints", "risks"]},
    "StrategicPortfolio": {"required": ["initiatives", "verification_reserved_ratio"], "optional": ["strategic_interruptions", "rejected"]},
    "DecisionRecord": {"required": ["decision", "options", "recommended_option", "verification_criteria"], "optional": ["assumptions", "failure_scenarios", "reversibility", "sensitivity_margin"]},
    "StrategyCandidate": {"required": ["name", "constraints_ok"], "optional": ["expected_value", "worst_case", "reversibility", "critic_weaknesses", "evidence_score"]},
    "ScenarioRecord": {"required": ["mode"], "optional": ["variables", "best_case", "expected", "worst_case", "assumptions"]},
    "BeliefState": {"required": ["belief_id", "scope", "claim", "status", "provenances"], "optional": ["supporting_evidence", "contradicting_evidence", "valid_until"]},
    "ClaimRecord": {"required": ["claim_id", "statement", "claim_type", "provenance", "verification_status", "sensitivity"], "optional": ["confidence", "assumptions", "valid_until"]},
    "EvidenceRecord": {"required": ["evidence_id", "task_id", "claim", "source", "result", "freshness"], "optional": ["content_hash", "limitations"]},
    "WorldModelSnapshot": {"required": ["timestamp", "root", "snapshot_hash"], "optional": ["manifests", "rules", "vcs", "diff_from_baseline"]},
    "CapabilityRecord": {"required": ["identity", "type", "capability_state"], "optional": ["transport", "endpoint", "limitations", "valid_until"]},
    "AgentContract": {"required": ["agent", "role", "objective", "scope", "allowed_tools", "prohibited_actions", "evidence_requirements", "resource_budget", "escalation_conditions"], "optional": ["risk_class", "can_expand_authority", "independent_verification_required"]},
    "PlanGraph": {"required": ["nodes"], "optional": ["execution_waves", "critical_path", "critical_weight", "resource_budget"]},
    "ExecutionTrace": {"required": ["event_id", "task_id", "event_type", "actor", "timestamp", "new_state"], "optional": ["previous_state", "evidence_refs"]},
    "ToolInvocation": {"required": ["tool_id", "required_cap", "capability_state", "task_risk", "authorized"], "optional": ["latency_ms", "sensitivity", "idempotency_key"]},
    "OutcomeRecord": {"required": ["category", "complexity", "strategy", "verify_passed", "accepted"], "optional": ["duration_ms", "failure_type", "split"]},
    "MemoryRecord": {"required": ["memory_type", "scope", "key", "content", "provenance", "confidence"], "optional": ["version", "expires_at", "status"]},
    "AssuranceCase": {"required": ["CLAIM", "EVIDENCE", "WARRANT", "LIMITATION"], "optional": ["recovery"]},
    "ExecutiveState": {"required": ["active_task", "current_objective", "priority", "cognitive_mode", "fsm_state", "resource_budget", "current_risk", "stop_conditions", "completion_requirements"], "optional": ["active_hypotheses", "relevant_beliefs", "evidence_status", "selected_strategy", "active_plan", "agent_assignments", "available_capabilities", "decision_checkpoints"]},
    "WorkspaceEntry": {"required": ["task_id", "entry_type", "author", "content", "relevance"], "optional": ["provenance", "ttl", "dedup_hash"]},
    "OpportunityRecord": {"required": ["opportunity_id", "category", "title", "leverage_score", "risk_note"], "optional": ["effort", "preserves_verification"]},
    "DecisionLedgerRecord": {"required": ["decision_id", "decision_summary", "evidence_refs", "predicted_outcome"], "optional": ["action_taken", "actual_outcome", "prediction_error", "reasoning_quality", "lesson"]},
    "LearnedPrinciple": {"required": ["learn_id", "category", "principle", "applicability", "support_count", "confidence", "calibration_state", "eval_status"], "optional": ["evidence_summary", "contradiction_count", "limitations", "version"]},
    "CognitiveStateRecord": {"required": ["current_state", "previous_state", "task_id", "risk_class", "profile", "legal_transition"], "optional": ["preconditions_met", "retry_count", "timeout_s", "bound_task_fsm_state"]},
    "ExecutionPipelineRecord": {"required": ["task_id", "profile", "risk_class", "stages", "active_stage", "verification_gate"], "optional": ["bypassed_stages", "degraded_mode", "learning_emitted", "provenance"]},
    "TaskTraceRecord": {"required": ["trace_id", "profile", "objective_category", "activated_stages", "verification_result", "outcome_status"], "optional": ["skipped_stages", "retrieved_learn_ids", "reasoning_methods", "strategy_id", "agents_used", "tools_used", "governance_decision", "resource_metrics", "learning_eval_outcome"]},
    "FailureRecord": {"required": ["failure_id", "failure_category", "symptoms", "expected_vs_actual", "root_cause_hypothesis", "confidence"], "optional": ["contributing_factors", "supporting_evidence", "causal_strength", "recovery_action", "recovery_outcome", "reusable_learning_candidate", "task_category"]},
    "PolicyEvaluationRecord": {"required": ["policy_id", "policy_version", "lifecycle_state", "baseline_policy", "safety_passed", "non_inferior"], "optional": ["matched_cases", "quality_delta", "regression_detected", "approval_required", "rollback_ref"]},
    "BenchmarkCaseRecord": {"required": ["benchmark_id", "category", "split", "complexity", "risk_class", "objective", "acceptance_criteria"], "optional": ["constraints", "invariants", "available_capabilities", "resource_budget", "verification_method", "expected_failure_conditions", "fixture_type"]},
    "ExecutiveDecisionRecord": {"required": ["decision", "alternatives", "relevant_evidence", "constraints", "expected_outcome", "risk", "resource_cost", "selection_reason", "verification_requirement"], "optional": ["intelligence_modes", "horizon", "trivial_skipped"]},
    "ProblemModelRecord": {"required": ["problem_id", "problem_class", "objective", "variables", "constraints", "initial_state", "desired_state", "available_actions"], "optional": ["entities", "relationships", "preconditions", "dependencies", "state_epistemic_tags", "success_conditions", "failure_conditions"]},
    "SolutionDiscoveryRecord": {"required": ["problem_id", "candidates_considered", "selected_candidate", "pruned_candidates", "search_strategy"], "optional": ["duplicates_removed", "counterexample_refinement", "acceptance_criteria_met"]},
    "PlaybookRecord": {"required": ["playbook_id", "category", "applicability", "inputs", "method_steps", "verification_procedure", "lifecycle_state", "version"], "optional": ["failure_conditions", "benchmark_refs", "limitations", "resource_profile"]},
    "SkillCompositionRecord": {"required": ["query", "profile", "selected_skills", "waves", "est_skill_tokens", "token_measurement"], "optional": ["excluded_overlaps", "excluded_conflicts", "missing_capabilities", "fallbacks", "progressive_disclosure", "selection_mode", "detected_intent", "sensed_stack", "execution_dag", "empirical_warnings"]},
    "CompiledObjectiveRecord": {"required": ["objective_id", "objective", "desired_end_state", "explicit_requirements", "traceability_matrix", "verification_plan", "ambiguity_level"], "optional": ["implicit_constraints", "assumptions", "unknowns", "dependencies", "risk", "reversibility", "completion_conditions", "failure_conditions"]},
    "BeliefPropositionRecord": {"required": ["proposition_id", "subject", "predicate", "object_value", "epistemic_class", "provenance", "observation_time"], "optional": ["confidence", "evidence_refs", "contradictory_evidence", "valid_until", "applicability_conditions", "prior_state"]},
    "ArgumentRecord": {"required": ["agent", "claim", "supporting_evidence", "reasoning", "assumptions", "counterarguments", "confidence_limitations", "verification_requirements"], "optional": ["epistemic_class"]},
    "AlgorithmSelectionRecord": {"required": ["problem_class", "selected_algorithm", "selection_reason", "complexity_cost", "verification_difficulty"], "optional": ["admissible_heuristic", "alternatives_considered", "stagnation_fallback"]},
    "HierarchicalControlRecord": {"required": ["levels", "two_way_feedback", "planning_depth", "authority_invariant_preserved"], "optional": ["subordinate_opportunities", "max_planning_depth"]},
    "SituationGraphRecord": {"required": ["task_id", "node_count", "edge_count", "propagated_at_risk_nodes", "task_scoped_ephemeral"], "optional": ["operation", "impact_nodes", "evidence_trace", "alternative_nodes"]},
    "GoalDecompositionRecord": {"required": ["authorized_objective", "means_end", "subgoal_count", "execution_order", "consistency_issues"], "optional": ["total_estimated_cost", "never_invents_external_objectives"]},
    "CognitivePolicySelectionRecord": {"required": ["context", "selected_policy", "selection_mode", "fallback_used"], "optional": ["ucb1_score", "empirical_samples", "regret_vs_baseline", "safe_exploration_allowed"]},
    "OutcomeAttributionRecord": {"required": ["attribution_id", "task_category", "attribution_class", "error_origin", "critical_decisions"], "optional": ["positive_contributors", "negative_contributors", "causal_overclaim_blocked"]},
    "AutonomyEnvelopeRecord": {"required": ["requested_level", "allowed", "source", "auto_self_modify"], "optional": ["max_permitted_for_source", "risk", "error"]},
    "CognitiveOperatorRecord": {"required": ["operator_id", "version", "family", "execution_mode", "input_contract", "output_contract", "preconditions", "postconditions", "required_evidence", "risk_classification", "verification_method", "lifecycle_state"], "optional": ["purpose", "resource_requirements", "expected_cost", "failure_modes", "recovery_behavior", "applicable_categories", "limitations"]},
    "CapabilityGraphRecord": {"required": ["nodes", "edges", "available_mechanisms", "can_invent_unavailable"], "optional": ["matched_operators", "unavailable_capabilities", "restrictions"]},
    "CognitiveProgramRecord": {"required": ["program_id", "objective", "nodes", "edges", "execution_order", "total_estimated_cost", "valid", "verification_obligations"], "optional": ["pruned_candidates", "search_method", "rejection_reasons", "failure_paths"]},
    "SynthesizedStrategyRecord": {"required": ["strategy_id", "strategic_objective", "assumptions", "preconditions", "cognitive_program_ids", "expected_outcomes", "risks", "verification_obligations"], "optional": ["candidate_approach", "resource_budget", "dependencies", "alternative_paths", "decision_checkpoints", "completion_criteria", "nondominated_alternatives", "dominated_pruned", "ordinary_bypassed"]},
    "RepresentationTransformRecord": {"required": ["problem_id", "selected_representation", "valid", "lost_information", "added_assumptions", "constraints_preserved"], "optional": ["source_representation", "destination_representation", "transformation_method", "validation_method", "counterexample_refinement", "never_conceals_loss"]},
    "AbstractionRecord": {"required": ["concrete_case", "structural_pattern", "candidate_abstraction", "applicability_conditions", "validated"], "optional": ["analogy_holds", "analogy_breaks", "transfer_success", "negative_transfer_detected", "rejected_universal_overclaim"]},
    "MetareasoningRecord": {"required": ["operation", "expected_quality_gain", "expected_risk_reduction", "additional_cost", "net_voc", "should_compute"], "optional": ["best_verified_candidate", "best_unverified_candidate", "remaining_budget", "interrupt_reason", "mandatory_governance_preserved"]},
    "VerificationContractRecord": {"required": ["program_id", "classification", "invariants", "verification_method", "passed"], "optional": ["expected_input", "expected_output", "failure_conditions", "acceptable_uncertainty", "counterexample_feedback", "distinguishes_empirical_from_proof"]},
    "CognitivePerformanceRecord": {"required": ["record_id", "problem_type", "operators_used", "verification_quality", "causal_overclaim_blocked"], "optional": ["representation", "program_id", "strategy", "sample_size", "applicability_limits", "matched_baseline_delta", "regression_detected"]},
    "CognitiveOrganizationRecord": {"required": ["organization_id", "structure_type", "nodes", "edges", "coordination_cost", "single_writer_enforced", "can_expand_authority"], "optional": ["competencies_covered", "independent_workstreams", "restructured_from", "state_preserved"]},
    "ProgramPortfolioRecord": {"required": ["portfolio_id", "objective", "candidates", "selected_candidates", "execution_mode", "never_manufactures_probabilities"], "optional": ["pruned_candidates", "ordinary_bypassed", "blocks_irreversible_race"]},
    "StrategicPortfolioRecord": {"required": ["authorized_objective", "subobjectives", "resource_allocations", "coherence_verified", "never_expands_scope"], "optional": ["conflicts", "contention_points", "bottlenecks", "redundant_tasks", "contingencies", "recommended_opportunities"]},
    "CollectiveCoordinationRecord": {"required": ["coordination_id", "team_capabilities", "coordination_overhead", "majority_vote_used", "can_expand_authority"], "optional": ["single_agent_default_used", "disputed_claims", "unresolved_disagreement_preserved", "net_coordination_benefit"]},
    "OrgAttributionRecord": {"required": ["attribution_id", "organization_id", "attribution_class", "interaction_effect", "causal_overclaim_blocked"], "optional": ["component_contributions", "matched_ablation_delta", "verified_improvement"]},
    "OrgTemplateRecord": {"required": ["template_id", "problem_signature", "required_capabilities", "structure_type", "lifecycle_state", "version"], "optional": ["negative_transfer_tested", "transfer_contexts", "applicability_limitations", "auto_activated"]},
    "CognitiveDebtRecord": {"required": ["audit_id", "active_capabilities", "duplicate_capabilities", "unused_capabilities", "recommended_simplifications"], "optional": ["weakly_validated_policies", "stale_items", "high_overhead_structures", "never_deletes_history"]},
    "MetaOrgGovernRecord": {"required": ["governed", "evaluations", "recommendations", "auto_apply_allowed", "can_override_security"], "optional": ["organization_id", "recommended_template"]},
    "OrgEconomicsRecord": {"required": ["organization_id", "verified_quality_score", "risk_penalty", "resource_cost", "coordination_cost", "net_utility", "mandatory_assurance_preserved"], "optional": ["should_stop_optional", "bytes_used", "actual_tokens", "estimated_tokens"]},
    "TemporalWorldStateRecord": {"required": ["state_id", "task_id", "entity", "epistemic_class", "observed_at", "version", "history_preserved"], "optional": ["previous_state_id", "valid_until", "source_reliability", "consistency_issues", "task_scoped_ephemeral", "fresh"]},
    "PredictiveModelRecord": {"required": ["model_id", "model_type", "domain", "version", "lifecycle_state", "horizon", "predictions_not_observations"], "optional": ["input_contract", "output_contract", "assumptions", "limitations", "validation_metrics", "baseline_compared", "simpler_baseline_preferred"]},
    "PredictionEvaluationRecord": {"required": ["prediction_id", "model_id", "model_version", "horizon", "expected_state", "is_observation", "historical_preserved"], "optional": ["actual_outcome", "abs_error", "rel_error", "brier_score", "interval_coverage", "log_loss", "drift_detected"]},
    "CausalDynamicsRecord": {"required": ["model_id", "state_variables", "feedback_loops", "causal_overclaim_blocked", "external_irrev_experiment_blocked"], "optional": ["confounders", "time_delays", "system_id_r2", "held_out_error", "evidence_distinction", "hypotheses_unverified"]},
    "ClosedLoopControlRecord": {"required": ["loop_id", "estimated_state", "selected_action", "receding_step_only", "oscillation_detected", "safe_fallback_active"], "optional": ["hysteresis_applied", "retry_count", "uncertain_vars_preserved", "replan_reason", "authoritative_controller"]},
    "ResiliencePlanRecord": {"required": ["plan_id", "horizon", "selected_method", "disturbances_detected", "mandatory_assurance_preserved"], "optional": ["contingent_branches", "fault_propagation", "degraded_mode", "recovery_candidates", "schedule_uncertainty_disclosed", "partial_failure_hidden"]},
    "PredictiveLearningRecord": {"required": ["method_id", "task_category", "predicted_score", "drift_status", "transfer_validated", "negative_transfer_detected"], "optional": ["actual_score", "sample_size", "calibration_gap", "applicability_conditions", "downgraded_or_retired"]},
    "SimulationBudgetRecord": {"required": ["budget_id", "expected_decision_improvement", "additional_cost", "net_voc", "within_budget", "mandatory_assurance_preserved"], "optional": ["candidate_sequences", "prediction_horizon", "max_scenarios", "max_retries", "should_compute", "bytes_used", "actual_tokens", "estimated_tokens"]},
    "KnowledgeRecordContract": {"required": ["record_id", "knowledge_type", "proposition", "domain", "provenance", "verification_classification", "version"], "optional": ["source", "supporting_evidence", "contradicting_evidence", "assumptions", "applicability_conditions", "validity_period", "confidence", "review_status", "limitations", "relations"]},
    "KnowledgeCompilationRecord": {"required": ["compilation_id", "source", "extracted_claims", "conflicts_detected", "preserves_uncertainty", "preserves_competing_claims"], "optional": ["normalized_claims", "provenance_preserved", "admission_status", "unresolved_contradictions", "authoritative_not_automatic_proof"]},
    "KnowledgeGapRecord": {"required": ["gap_id", "gap_type", "research_question", "expected_decision_impact", "dependency_impact_propagated", "within_authorized_scope"], "optional": ["target_unknown", "why_it_matters", "competing_explanations", "investigation_requirements", "success_criteria", "resource_estimate", "priority_score", "recommended_external_only"]},
    "ScientificHypothesisRecord": {"required": ["hypothesis_id", "mechanism", "lifecycle_state", "falsification_conditions", "distinguishing_observations", "example_only_proof_blocked"], "optional": ["proposition", "scope", "supporting_evidence", "contradicting_evidence", "assumptions", "predicted_consequences", "expected_info_gain", "confidence_limitations", "reasoning_modes"]},
    "FormalDiscoveryRecord": {"required": ["formal_id", "formalization_type", "assumptions_preserved", "validation_mode", "formal_proof_claimed", "examples_only"], "optional": ["expression", "invariants", "constraints_preserved", "counterexample_found", "algorithm_complexity", "measured_limitations", "protected_code_untouched"]},
    "ExperimentOrchestrationRecord": {"required": ["experiment_id", "research_question", "acceptance_criteria", "falsification_criteria", "experiment_scope", "reproducible_verified"], "optional": ["hypothesis", "independent_variables", "dependent_variables", "control_conditions", "confounders", "reproduction_runs", "conclusion", "preserves_failure_evidence"]},
    "CrossDomainSynthesisRecord": {"required": ["synthesis_id", "source_domain", "target_domain", "novelty_classification", "local_vs_global_distinguished", "negative_transfer_detected"], "optional": ["structural_mappings", "analogy_breaks", "testable_implication", "baseline_comparison", "held_out_contexts", "applicability_boundaries"]},
    "KnowledgeAdmissionRecord": {"required": ["artifact_id", "knowledge_type", "lifecycle_state", "version", "independently_validated", "auto_code_modify_blocked"], "optional": ["inputs", "preconditions", "applicability", "outputs", "evidence", "validation_procedure", "limitations", "provenance", "usefulness_score", "negative_transfer"]},
    "ResearchEconomicsRecord": {"required": ["agenda_id", "knowledge_value_per_cost", "should_stop", "assurance_floor_preserved", "auto_apply_allowed"], "optional": ["active_question", "budget", "stop_reason", "unresolved_questions_preserved", "bytes_used", "actual_tokens", "estimated_tokens", "governance_evaluations"]},
    "DecisionRecordV16": {"required": ["decision_id", "decision_type", "parent_objective", "decision_authority", "required_outcome", "reversibility", "decision_status"], "optional": ["parent_decision", "scope", "decision_owner", "constraints", "preferences", "evidence_references", "assumptions", "unresolved_unknowns", "candidate_alternatives", "expected_consequences", "uncertainty", "resource_requirements", "risk_classification", "time_sensitivity", "acceptance_criteria", "verification_requirements", "final_rationale", "observed_outcome", "learning_references"]},
    "DecisionCompilerRecord": {"required": ["compilation_id", "objective", "decisions_identified", "routine_ops_separated", "trivial_skipped"], "optional": ["constraints", "knowns", "unknowns", "evidence_requirements", "alternatives", "verification_obligations", "pipeline_stage"]},
    "DecisionGraphRecord": {"required": ["graph_id", "nodes", "edges", "cycle_detected", "task_scoped_projection"], "optional": ["affected_decisions", "replan_scope_minimal", "invalidated_assumptions", "blocked_decisions", "independent_decisions"]},
    "MultiObjectiveDecisionRecord": {"required": ["decision_id", "hard_constraints_satisfied", "method", "tradeoffs_preserved", "arbitrary_single_score_blocked"], "optional": ["primary_objectives", "secondary_objectives", "strong_preferences", "soft_preferences", "pareto_frontier", "minimax_regret_choice", "sensitivity_margin", "preference_clarification_needed"]},
    "DecisionEconomicsRecord": {"required": ["decision_id", "expected_decision_improvement", "info_cost", "net_voi", "confidence_components", "should_research"], "optional": ["expected_benefit", "expected_cost", "opportunity_cost", "value_of_waiting", "reversibility_score", "adverse_scenario_checked", "stop_reason", "bytes_used", "actual_tokens", "estimated_tokens"]},
    "CommitmentStateRecord": {"required": ["decision_id", "commitment_stage", "reversibility", "authorization_satisfied", "auto_auth_blocked", "verified_requires_observation"], "optional": ["prior_stage", "value_of_waiting_positive", "delay_recommended", "checkpoint_id", "idempotency_key", "rollback_plan", "terminal_state"]},
    "DecisionCapabilityRouteRecord": {"required": ["decision_id", "selected_capabilities", "agent_roles", "agent_self_promote_blocked", "no_majority_vote_truth"], "optional": ["operators", "programs", "tools", "models", "disagreements_resolved", "evidence_comparison"]},
    "DecisionMonitoringRecord": {"required": ["decision_id", "original_prediction_preserved", "drift_detected", "reconsideration_triggered", "oscillation_blocked"], "optional": ["expected_effects", "observed_effects", "expected_cost", "actual_cost", "material_triggers", "cooldown_active", "selective_replan_only"]},
    "DecisionPatternRecord": {"required": ["pattern_id", "lifecycle_state", "version", "decision_quality_at_selection", "outcome_quality", "luck_separated", "security_mutation_blocked"], "optional": ["applicability_conditions", "evidence_count", "negative_transfer", "held_out_tested", "calibration_brier", "counterfactual_inferred", "meta_audit_passed"]},
    "FormalSpecRecord": {"required": ["spec_id", "objective", "requirements", "preconditions", "postconditions", "invariants", "verification_obligations", "assurance_level"], "optional": ["constraints", "dependencies", "authorized_operations", "forbidden_operations", "required_evidence", "acceptance_criteria", "resource_limits", "failure_conditions", "recovery_expectations", "minimal_spec"]},
    "AssuranceManifestRecord": {"required": ["manifest_id", "program_id", "version", "parent_objective", "operators", "static_valid", "assurance_classification"], "optional": ["dependency_graph", "preconditions", "postconditions", "invariants", "authorization_requirements", "resource_limits", "evidence_requirements", "verification_obligations", "assumptions", "failure_paths", "recovery_conditions", "outstanding_obligations", "bounded_analysis_only"]},
    "AssuranceGraphRecord": {"required": ["graph_id", "nodes", "edges", "assurance_classification", "llm_rationale_not_evidence"], "optional": ["affected_claims", "affected_decisions", "affected_programs", "revalidated_obligations", "contradictory_evidence", "untrusted_claim_blocked"]},
    "DelegationAssuranceRecord": {"required": ["delegation_id", "task_id", "scope", "authorized_capabilities", "forbidden_operations", "agent_self_enlarge_blocked", "result_untrusted_until_verified"], "optional": ["requested_capabilities", "available_capabilities", "executed_capabilities", "resource_budget", "evidence_requirements", "verification_criteria", "expiration", "consensus_as_verification_blocked"]},
    "RuntimeInvariantRecord": {"required": ["monitor_id", "boundary", "invariants_checked", "violations_detected", "unsafe_continuation_blocked"], "optional": ["isolated_component", "diagnostic_evidence", "degraded_mode_safe", "security_rule_untouched", "recovery_verified"]},
    "LearningAssuranceRecord": {"required": ["assurance_id", "target_id", "lifecycle_state", "supporting_observations", "held_out_tested", "can_authorize_execution", "kernel_mutation_blocked"], "optional": ["applicability_conditions", "contradictions", "privacy_passed", "baseline_score", "actual_score", "rollback_ready"]},
    "AssuranceBudgetRecord": {"required": ["budget_id", "risk_class", "verification_depth", "total_assurance_cost", "mandatory_checks_preserved", "assurance_debt_items"], "optional": ["reversibility", "external_impact", "debt_ranked", "debt_hidden", "meta_governor_self_grant_blocked"]},
    "AssuranceCaseV17Record": {"required": ["case_id", "claim", "argument", "assumptions", "evidence", "limitations", "assurance_level"], "optional": ["scope", "evidence_refs", "contradictory_evidence", "unresolved_obligations", "within_model_only"]},
}

ALGORITHM_PORTFOLIO = ("direct_lookup", "bfs", "dfs", "best_first", "a_star", "beam", "branch_and_bound", "dp", "csp", "linear", "pareto", "symbolic", "probabilistic", "causal", "counterexample", "htn_contingent")

V3_COGNITIVE_MODES = ("REACTIVE", "ANALYTICAL", "RESEARCH", "SCIENTIFIC", "STRATEGIC", "CREATIVE", "ADVERSARIAL", "PREDICTIVE", "EXECUTION", "RECOVERY", "METACOGNITIVE", "METACOGNITIVE_REVIEW")
INTELLIGENCE_MODES = ("DIRECT", "EXPLORATORY", "ANALYTICAL", "SCIENTIFIC", "MATHEMATICAL", "CREATIVE", "SYSTEMS", "STRATEGIC", "ADVERSARIAL", "PREDICTIVE", "EXECUTION", "RECOVERY", "METACOGNITIVE")
WORLD_STATE_KINDS = ("observed", "inferred", "assumed", "predicted", "simulated")
V9_CONTROL_LOOP = (
    "PERCEIVE", "UNDERSTAND", "CONSTRUCT_PROBLEM_MODEL", "ASSESS_UNCERTAINTY",
    "SELECT_COGNITIVE_MODE", "RETRIEVE_RELEVANT_KNOWLEDGE", "SELECT_REASONING_PORTFOLIO",
    "DISCOVER_SOLUTIONS", "EVALUATE_STRATEGIES", "PLAN", "GOVERNANCE_CHECK",
    "EXECUTE", "OBSERVE_OUTCOMES", "VERIFY", "EVALUATE_QUALITY", "LEARN", "RESPOND",
)
REASONING_MODES = (
    "Deductive", "Inductive", "Abductive", "Bayesian", "Probabilistic",
    "Mathematical", "Symbolic", "LogicalConstraint", "Causal", "Temporal",
    "Relational", "Analogical", "Scientific", "Adversarial", "Counterfactual",
    "SystemsThinking", "Strategic", "Empirical",
)
OPPORTUNITY_CATEGORIES = ("bottleneck", "unused_capability", "repeated_manual", "hidden_dep", "unaddressed_risk", "simplification")

COG_TRANSITIONS: Dict[str, Set[str]] = {
    "IDLE": {"PERCEIVING", "BLOCKED", "FAILED"},
    "PERCEIVING": {"UNDERSTANDING", "RETRIEVING", "COMPLETED", "BLOCKED", "FAILED"},
    "UNDERSTANDING": {"RETRIEVING", "MODELING", "REASONING", "PLANNING", "GOVERNANCE_CHECK", "EXECUTING", "LEARNING", "COMPLETED", "BLOCKED", "FAILED"},
    "RETRIEVING": {"UNDERSTANDING", "MODELING", "REASONING", "PLANNING", "BLOCKED", "FAILED"},
    "MODELING": {"REASONING", "STRATEGIZING", "PLANNING", "RETRIEVING", "BLOCKED", "FAILED"},
    "REASONING": {"STRATEGIZING", "PLANNING", "GOVERNANCE_CHECK", "VERIFYING", "BLOCKED", "FAILED"},
    "STRATEGIZING": {"PLANNING", "GOVERNANCE_CHECK", "BLOCKED", "FAILED"},
    "PLANNING": {"GOVERNANCE_CHECK", "EXECUTING", "BLOCKED", "FAILED"},
    "GOVERNANCE_CHECK": {"EXECUTING", "BLOCKED", "FAILED"},
    "EXECUTING": {"VERIFYING", "RECOVERING", "BLOCKED", "FAILED"},
    "VERIFYING": {"LEARNING", "COMPLETED", "RECOVERING", "EXECUTING", "BLOCKED", "FAILED"},
    "RECOVERING": {"UNDERSTANDING", "MODELING", "PLANNING", "GOVERNANCE_CHECK", "EXECUTING", "BLOCKED", "FAILED"},
    "LEARNING": {"COMPLETED", "IDLE", "FAILED"},
    "COMPLETED": {"IDLE"},
    "BLOCKED": {"RECOVERING", "UNDERSTANDING", "FAILED"},
    "FAILED": {"RECOVERING", "IDLE"},
}
COG_TO_TASK_FSM: Dict[str, str] = {
    "IDLE": "CREATED",
    "PERCEIVING": "UNDERSTANDING",
    "UNDERSTANDING": "UNDERSTANDING",
    "RETRIEVING": "UNDERSTANDING",
    "MODELING": "UNDERSTANDING",
    "REASONING": "PLANNING",
    "STRATEGIZING": "PLANNING",
    "PLANNING": "READY",
    "GOVERNANCE_CHECK": "READY",
    "EXECUTING": "RUNNING",
    "VERIFYING": "VERIFYING",
    "RECOVERING": "PAUSED",
    "LEARNING": "VERIFYING",
    "COMPLETED": "COMPLETED",
    "BLOCKED": "BLOCKED",
    "FAILED": "FAILED",
}

from kernel.fsm_defs import AUTH_TRANSITIONS, TASK_TRANSITIONS  # noqa: F401


def _pkg_fn(pkg_name: str, fn_name: str) -> Any:
    return getattr(importlib.import_module(pkg_name), fn_name)


def _run(cmd: List[str], cwd: str) -> Any:
    import subprocess

    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def _has_git_root(start_dir: str) -> bool:
    if os.environ.get("GIT_DIR"):
        return True
    cur = os.path.abspath(start_dir)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):
            return True
        parent = os.path.dirname(cur)
        if parent == cur:
            return False
        cur = parent


def _git_state(root: Path | str) -> Dict[str, Any]:
    root_s = os.path.abspath(str(root))
    if not _has_git_root(root_s):
        return {"git": False, "branch": None, "head": None, "dirty_count": 0, "dirty_files": [], "digests": {}}
    from pathlib import Path
    from apex_common import sha256_file as _sha256_file

    st = _run(["git", "--no-optional-locks", "status", "--porcelain=v2", "--branch"], root_s)
    if st.returncode != 0:
        return {"git": False, "branch": None, "head": None, "dirty_count": 0, "dirty_files": [], "digests": {}}
    br = "detached"
    hd: str | None = None
    dirty: List[str] = []
    dirty_total = 0
    for line in st.stdout.splitlines():
        if line.startswith("# branch.head "):
            val = line[14:].strip()
            br = "detached" if val == "(detached)" else (val or "detached")
        elif line.startswith("# branch.oid "):
            oid = line[13:].strip()
            hd = oid[:7] if oid and oid != "(initial)" else None
        elif line.startswith("#"):
            continue
        elif line.strip():
            dirty_total += 1
            if len(dirty) < 25:
                if line.startswith("? "):
                    rel = line[2:]
                elif line.startswith("1 "):
                    rel = line.split(" ", 8)[-1]
                elif line.startswith("2 "):
                    rel = line.split("\t", 1)[0].split(" ", 9)[-1]
                elif line.startswith("u "):
                    rel = line.split(" ", 10)[-1]
                else:
                    rel = line.split(" ")[-1]
                dirty.append(rel.strip())
    root_p = Path(root_s)
    digests = {rel: _sha256_file(root_p / rel) for rel in dirty}
    return {"git": True, "branch": br, "head": hd, "dirty_count": dirty_total, "dirty_files": dirty, "digests": digests}


def _str_list(obj: Dict[str, Any], key: str) -> List[str]:
    val = obj.get(key)
    if val is None:
        return []
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise ValueError(f"field {key!r} must be a list of strings")
    return list(val)


_COMPACT_DROP_KEYS = frozenset({
    "schema_version", "available_reasoning_modes", "available_profiles",
    "assumptions", "limitations", "provenance",
    "never_discards_verification_evidence", "token_counts_are_estimates", "estimates_only",
})
_COMPACT_KEEP_EMPTY = frozenset({"valid", "authorized", "error", "verification_gate", "selected_modes"})


def _emit(payload: Dict[str, Any], code: int = 0) -> int:
    if not _COMPACT_MODE and _FORMAT_MODE == "json":
        import json
        from apex_common import has_auth_grant_spoof

        if has_auth_grant_spoof(payload):
            print(
                json.dumps(
                    {"schema_version": SCHEMA_VERSION, "valid": False, "error": "authorization_grant_spoof_rejected", "is_authorization_grant": False},
                    separators=(",", ":"),
                )
            )
            return 1
        out = dict(payload)
        out["schema_version"] = SCHEMA_VERSION
        out["is_authorization_grant"] = False
        try:
            print(json.dumps(out, separators=(",", ":"), allow_nan=False))
        except ValueError as exc:
            print(json.dumps({"schema_version": SCHEMA_VERSION, "error": f"non_finite_output:{exc}", "is_authorization_grant": False}, separators=(",", ":")))
            return 1
        return code
    from apex_common import emit_json

    return emit_json(
        payload,
        code,
        schema_version=SCHEMA_VERSION,
        compact_mode=_COMPACT_MODE,
        format_mode=_FORMAT_MODE,
        drop_keys=_COMPACT_DROP_KEYS,
        keep_empty=_COMPACT_KEEP_EMPTY,
        drop_stages_with_active=True,
    )


def set_emit_mode(compact: bool, fmt: str = "json") -> None:
    """Update kernel output verbosity & format for the active CLI invocation."""
    global _COMPACT_MODE, _FORMAT_MODE
    _COMPACT_MODE = bool(compact)
    _FORMAT_MODE = str(fmt or "json")
