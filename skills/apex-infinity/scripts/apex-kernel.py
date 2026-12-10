#!/usr/bin/env python3
"""APEX SINGULARITY Pure Read-Only Policy & Validation Kernel (stdlib only).

Separates Task Lifecycle from Operation Authorization, enforces lexicographic
decision constraints, and never mutates state or accesses credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

_KERN_DIR = str(Path(__file__).resolve().parent)
if _KERN_DIR not in sys.path:
    sys.path.insert(0, _KERN_DIR)

from apex_common import (
    COMMON_SECRET_PATTERNS as SECRET_PATTERNS,
    attach_output_flags,
    build_compact_protocol as _build_compact_protocol,
    compact_payload as _common_compact_payload,
    emit_json,
    finite_float as _finite_float,
    has_secret_text as _has_secret_text,
    loads_strict_json as _loads_strict,
    now_iso as _now_iso,
    req_str as _req_str,
    sha256_file as _sha256_file,
    strict_bool as _strict_bool,
)

_V11_KEYS = (
    "INITIALIZATION", "OBJECTIVE_UNDERSTANDING", "PROBLEM_COMPILATION", "SITUATION_MODELING",
    "EPISTEMIC_ASSESSMENT", "STRATEGY_SELECTION", "TACTICAL_DECOMPOSITION", "PLANNING",
    "GOVERNANCE", "EXECUTION", "OBSERVATION", "REEVALUATION", "RECOVERY", "VERIFICATION",
    "LEARNING", "COMPLETION", "BLOCKED", "FAILED",
)
_V12_KEYS = (
    "OBJECTIVE", "PROBLEM_COMPILATION", "REPRESENTATION_SELECTION", "COGNITIVE_OPERATOR_SELECTION",
    "PROGRAM_SYNTHESIS", "STRATEGY_SYNTHESIS", "VALIDATION", "GOVERNANCE", "EXECUTION",
    "OBSERVATION", "ADAPTATION", "VERIFICATION", "LEARNING", "RESPONSE",
)
_V13_KEYS = (
    "OBJECTIVE", "PROBLEM_UNDERSTANDING", "UNCERTAINTY_MODELING", "CAPABILITY_DISCOVERY",
    "ORG_DESIGN", "PROGRAM_PORTFOLIO", "STRATEGIC_PORTFOLIO", "ECONOMICS_AND_GOVERNANCE",
    "COORDINATED_EXECUTION", "VERIFICATION", "ADAPTIVE_RESTRUCTURE", "RECOVERY_REENTRY",
    "ORGANIZATIONAL_LEARNING", "RESPONSE",
)
_V14_KEYS = (
    "OBJECTIVE", "PROBLEM_COMPILATION", "TEMPORAL_STATE_CONSTRUCTION", "BELIEF_AND_UNCERTAINTY",
    "PREDICTIVE_MODEL_SELECTION", "CANDIDATE_STRATEGY_GENERATION", "MODEL_BASED_EVALUATION",
    "RESOURCE_AND_RISK", "GOVERNANCE", "AUTHORIZED_ACTION", "OBSERVATION",
    "PREDICTION_ERROR_ANALYSIS", "STATE_MODEL_UPDATE", "REPLANNING", "VERIFICATION",
    "PREDICTIVE_LEARNING", "RESPONSE",
)
_V15_KEYS = (
    "AUTHORIZED_OBJECTIVE", "SITUATION_AND_KNOWLEDGE_MODEL", "GAP_AND_CONTRADICTION_DISCOVERY",
    "RESEARCH_QUESTION_FORMULATION", "HYPOTHESIS_GENERATION", "COMPETING_EXPLANATION_EVALUATION",
    "FORMALIZATION", "EXPERIMENT_DESIGN", "GOVERNANCE", "BOUNDED_INVESTIGATION",
    "RESULT_ANALYSIS", "INDEPENDENT_REPRODUCTION", "CROSS_DOMAIN_SYNTHESIS",
    "KNOWLEDGE_ADMISSION", "GENERALIZATION_EVALUATION", "RESPONSE",
)
_V16_KEYS = (
    "OBJECTIVE", "DECISION_IDENTIFICATION", "DECISION_FORMALIZATION", "EVIDENCE_ACQUISITION",
    "ALTERNATIVE_GENERATION", "PREDICTIVE_EVALUATION", "STRATEGIC_SELECTION",
    "CAPABILITY_COMPOSITION", "COMMITMENT_ASSESSMENT", "GOVERNANCE", "AUTHORIZED_EXECUTION",
    "OUTCOME_OBSERVATION", "DECISION_VERIFICATION", "QUALITY_ATTRIBUTION", "GENERALIZED_LEARNING",
)
_V17_KEYS = (
    "OBJECTIVE", "SPECIFICATION", "COGNITIVE_PROGRAM", "STATIC_ASSURANCE",
    "DECISION_EVALUATION", "AUTHORIZATION", "EXECUTION", "RUNTIME_MONITORING",
    "OUTCOME_VERIFICATION", "ASSURANCE_CASE", "LEARNING_EVALUATION",
)

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"

CONTROL_MODES = ("REACTIVE", "ANALYTICAL", "DELIBERATIVE", "INVESTIGATIVE", "ADVERSARIAL", "COLLABORATIVE", "PREDICTIVE", "RECOVERY", "REFLECTIVE")
COGNITIVE_MODES = ("FAST", "FOCUSED", "DEEP", "ADVERSARIAL", "RESEARCH", "MULTI-AGENT", "VERIFIED")
EPISTEMIC_STATES = ("Verified", "Supported", "Inferred", "Assumed", "Unknown", "Contested", "Refuted", "Stale")
CAUSAL_LEVELS = ("OBSERVED_CORRELATION", "CAUSAL_HYPOTHESIS", "SUPPORTED_CAUSAL_RELATIONSHIP", "EXPERIMENTALLY_TESTED_RELATIONSHIP")
PORTFOLIO_ACTIONS = ("START", "CONTINUE", "ACCELERATE", "DEFER", "SIMPLIFY", "STOP", "RECONSIDER")
CAPABILITY_STATES = ("UNKNOWN", "DISCOVERED", "CONFIGURED", "PROBED", "VERIFIED", "UNAVAILABLE", "DEGRADED", "REVOKED", "STALE")
SENSITIVITY_LEVELS = ("public", "internal", "confidential", "restricted")
SENSITIVITY_RANK = {name: idx for idx, name in enumerate(SENSITIVITY_LEVELS)}
RISK_ORDER = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}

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

V10_EXTENDED_STATE_MAP = {
    "OBJECTIVE_COMPILATION": "UNDERSTANDING",
    "PROBLEM_MODELING": "MODELING",
    "EPISTEMIC_ASSESSMENT": "RETRIEVING",
    "DISCOVERY": "REASONING",
    "RESEARCH_REQUIRED": "RETRIEVING",
    "HYPOTHESIS_TESTING": "REASONING",
    "STRATEGY_RECONSIDERATION": "STRATEGIZING",
    "OBSERVATION": "VERIFYING",
    "DEGRADED_MODE": "RECOVERING",
}
ALGORITHM_PORTFOLIO = ("direct_lookup", "bfs", "dfs", "best_first", "a_star", "beam", "branch_and_bound", "dp", "csp", "linear", "pareto", "symbolic", "probabilistic", "causal", "counterexample", "htn_contingent")

V3_COGNITIVE_MODES = ("REACTIVE", "ANALYTICAL", "RESEARCH", "SCIENTIFIC", "STRATEGIC", "CREATIVE", "ADVERSARIAL", "PREDICTIVE", "EXECUTION", "RECOVERY", "METACOGNITIVE", "METACOGNITIVE_REVIEW")
INTELLIGENCE_MODES = ("DIRECT", "EXPLORATORY", "ANALYTICAL", "SCIENTIFIC", "MATHEMATICAL", "CREATIVE", "SYSTEMS", "STRATEGIC", "ADVERSARIAL", "PREDICTIVE", "EXECUTION", "RECOVERY", "METACOGNITIVE")
PROBLEM_CLASSES = ("graph", "optimization", "search", "csp", "causal", "sequential_decision", "multi_objective", "strategic_interaction", "knowledge_discovery", "architecture_systems")
WORLD_STATE_KINDS = ("observed", "inferred", "assumed", "predicted", "simulated")
STRATEGIC_HORIZONS = ("immediate", "short_term", "medium_term", "long_term")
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

COG_STATES = (
    "IDLE", "PERCEIVING", "UNDERSTANDING", "MODELING", "RETRIEVING",
    "REASONING", "STRATEGIZING", "PLANNING", "GOVERNANCE_CHECK", "EXECUTING",
    "VERIFYING", "RECOVERING", "LEARNING", "COMPLETED", "BLOCKED", "FAILED",
)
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
PIPELINE_STAGES = (
    "INPUT",
    "CONTEXT_AND_MEMORY_RETRIEVAL",
    "PROBLEM_UNDERSTANDING",
    "WORLD_MODELING",
    "HYPOTHESIS_AND_REASONING",
    "STRATEGY_AND_PLANNING",
    "GOVERNANCE_AND_AUTHORIZATION",
    "EXECUTION",
    "VERIFICATION",
    "LEARNING",
    "RESPONSE",
)

def _pkg_fn(pkg_name: str, fn_name: str) -> Any:
    return getattr(importlib.import_module(pkg_name), fn_name)


TASK_TRANSITIONS: Dict[str, Set[str]] = {
    "CREATED": {"UNDERSTANDING", "BLOCKED", "CANCELLED"},
    "UNDERSTANDING": {"PLANNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "PLANNING": {"READY", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "READY": {"RUNNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "RUNNING": {"VERIFYING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "VERIFYING": {"COMPLETED", "RUNNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "PAUSED": {"UNDERSTANDING", "PLANNING", "READY", "RUNNING", "CANCELLED"},
    "BLOCKED": {"UNDERSTANDING", "PLANNING", "READY", "CANCELLED"},
    "FAILED": {"CREATED", "UNDERSTANDING", "PLANNING", "CANCELLED"},
    "CANCELLED": set(),
}

AUTH_TRANSITIONS: Dict[str, Set[str]] = {
    "PROPOSED": {"PENDING", "DENIED", "CANCELLED"},
    "PENDING": {"APPROVED", "DENIED", "EXPIRED", "REVOKED"},
    "APPROVED": {"CONSUMED", "EXPIRED", "REVOKED"},
    "CONSUMED": set(),
    "DENIED": set(),
    "EXPIRED": set(),
    "REVOKED": set(),
}


def _run(cmd: List[str], cwd: str) -> Any:
    import subprocess

    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def _git_state(root: Path) -> Dict[str, Any]:
    if not (root / ".git").exists() and _run(["git", "--no-optional-locks", "rev-parse", "--is-inside-work-tree"], str(root)).returncode != 0:
        return {"git": False, "branch": None, "head": None, "dirty_count": 0, "dirty_files": [], "digests": {}}
    br = _run(["git", "--no-optional-locks", "rev-parse", "--abbrev-ref", "HEAD"], str(root)).stdout.strip() or "detached"
    hd = _run(["git", "--no-optional-locks", "rev-parse", "--short", "HEAD"], str(root)).stdout.strip() or None
    st = _run(["git", "--no-optional-locks", "status", "--porcelain"], str(root)).stdout.splitlines()
    dirty = [line[3:].strip() for line in st if line.strip()][:25]
    digests = {rel: _sha256_file(root / rel) for rel in dirty}
    return {"git": True, "branch": br, "head": hd, "dirty_count": len(st), "dirty_files": dirty, "digests": digests}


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


def _compact_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return _common_compact_payload(
        payload,
        drop_keys=_COMPACT_DROP_KEYS,
        keep_empty=_COMPACT_KEEP_EMPTY,
        drop_stages_with_active=True,
    )


def _attach_compact_flag(parser: argparse.ArgumentParser) -> None:
    attach_output_flags(parser, include_format=True)


def _emit(payload: Dict[str, Any], code: int = 0) -> int:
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


def cmd_fsm(args: argparse.Namespace) -> int:
    allowed = TASK_TRANSITIONS.get(args.current, set())
    if args.next not in allowed:
        return _emit(
            {
                "valid": False,
                "from": args.current,
                "to": args.next,
                "allowed": sorted(allowed),
                "reason": "invalid_task_transition",
            },
            1,
        )
    if args.next in ("PAUSED", "BLOCKED", "FAILED", "CANCELLED") and args.reason == "unspecified":
        return _emit({"valid": False, "reason": "exceptional_transition_requires_reason"}, 1)
    if args.next == "COMPLETED":
        missing = [
            k
            for k, ok in (
                ("criteria_met", args.criteria_met),
                ("evidence_verified", args.evidence_verified),
                ("blockers_clear", args.blockers_clear),
            )
            if not ok
        ]
        if missing:
            return _emit({"valid": False, "from": args.current, "to": "COMPLETED", "missing": missing}, 1)
    return _emit({"valid": True, "from": args.current, "to": args.next, "reason": args.reason}, 0)


def cmd_auth_fsm(args: argparse.Namespace) -> int:
    allowed = AUTH_TRANSITIONS.get(args.current, set())
    digest = hashlib.sha256(f"{args.operation}:{args.target}:{args.scope}".encode()).hexdigest()[:16]
    if args.next not in allowed:
        return _emit(
            {
                "valid": False,
                "from": args.current,
                "to": args.next,
                "allowed": sorted(allowed),
                "reason": "invalid_auth_transition_or_replay",
            },
            1,
        )
    if args.approved_digest and args.approved_digest != digest:
        return _emit(
            {
                "valid": False,
                "reason": "operation_changed_after_approval",
                "expected_digest": args.approved_digest,
                "actual_digest": digest,
            },
            1,
        )
    return _emit(
        {
            "valid": True,
            "enforcement": "native_antigravity_permissions_authoritative",
            "from": args.current,
            "to": args.next,
            "operation_digest": digest,
        },
        0,
    )


def cmd_contract(args: argparse.Namespace) -> int:
    import uuid

    root = Path(args.dir).resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    if not args.objective.strip():
        return _emit({"error": "malformed_taskspec: empty objective"}, 1)
    rules = [f for f in ("GEMINI.md", "AGENTS.md", "README.md", ".agents/rules") if (root / f).exists()]
    manifests = [
        f
        for f in ("package.json", "pnpm-workspace.yaml", "tsconfig.json", "pyproject.toml", "Cargo.toml", "go.mod", "Makefile")
        if (root / f).exists()
    ]
    deliverables = [x.strip() for x in args.deliverables.split(",") if x.strip()] if args.deliverables else []
    non_goals = [x.strip() for x in args.non_goals.split(",") if x.strip()] if args.non_goals else ["Unrelated refactoring", "Unsanctioned global/dep changes"]
    contradictions: List[str] = []
    overlap = sorted(set(d.lower() for d in deliverables) & set(n.lower() for n in non_goals))
    if overlap:
        contradictions.append(f"deliverable_in_non_goals:{','.join(overlap)}")
    if args.risk == "R3" and args.tier == "Direct":
        contradictions.append("tier_mismatch:R3_high_risk_cannot_use_Direct_tier")
    return _emit(
        {
            "task_id": args.task_id or str(uuid.uuid4())[:12],
            "objective": args.objective,
            "deliverables": deliverables,
            "hard_constraints": [
                "Authorization > Security > Correctness > User Objective > Reliability > Efficiency",
                "Preserve existing user work and project boundaries",
                *([f"Respect local rules: {', '.join(rules)}"] if rules else []),
            ],
            "preferences": ["Minimize tokens, context, and tool calls"],
            "non_goals": non_goals,
            "project_boundaries": {"root": str(root), "manifests": manifests, "rules": rules, "vcs": _git_state(root)},
            "assumptions": [],
            "uncertainty_register": ["Semantic contradictions require AI-assisted review with explicit uncertainty"],
            "structural_contradictions": contradictions,
            "risk_classification": args.risk,
            "dependencies": [],
            "acceptance_criteria": [],
            "verification_plan": ["V0-V1"] if args.tier in ("Direct", "Focused") else ["V0-V4"],
            "resource_profile": args.tier,
            "stop_conditions": ["Acceptance criteria satisfied with verified evidence"],
        },
        1 if contradictions else 0,
    )


def _paths_overlap(p1: str, p2: str, root: Path | None = None) -> bool:
    if root is not None:
        rp1 = Path(os.path.realpath(root / p1))
        rp2 = Path(os.path.realpath(root / p2))
        if not (rp1.is_relative_to(root) and rp2.is_relative_to(root)):
            return True
        r1, r2 = str(rp1).rstrip("/"), str(rp2).rstrip("/")
        return r1 == r2 or r1.startswith(r2 + "/") or r2.startswith(r1 + "/")
    import posixpath

    n1 = posixpath.normpath(p1).strip("/")
    n2 = posixpath.normpath(p2).strip("/")
    if not n1 or not n2 or n1 == "." or n2 == ".":
        return True
    return n1 == n2 or n1.startswith(n2 + "/") or n2.startswith(n1 + "/")


def _nodes_conflict(a: Dict[str, Any], b: Dict[str, Any], root: Path | None = None) -> bool:
    if a.get("mode", "read") != "write" and b.get("mode", "read") != "write":
        return False
    pa = a.get("paths") or []
    pb = b.get("paths") or []
    if not isinstance(pa, list) or not isinstance(pb, list) or not pa or not pb:
        return True
    return any(_paths_overlap(x, y, root=root) for x in pa for y in pb)


def cmd_dag(args: argparse.Namespace) -> int:
    raw = args.spec
    if raw.startswith("@"):
        spec_path = Path(raw[1:])
        if not spec_path.is_file():
            return _emit({"error": f"spec file not found: {spec_path}"}, 1)
        raw = spec_path.read_text(encoding="utf-8")
    try:
        nodes_in = _loads_strict(raw, "DAG JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(nodes_in, list) or not nodes_in:
        return _emit({"error": "DAG spec must be a non-empty JSON list of nodes"}, 1)

    conditions: Dict[str, Any] = {}
    if args.conditions:
        try:
            cond_raw = _loads_strict(args.conditions, "conditions JSON")
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)
        if not isinstance(cond_raw, dict):
            return _emit({"error": "conditions must be a JSON object"}, 1)
        conditions = cond_raw

    try:
        res_budget = float(args.resource_budget)
    except (TypeError, ValueError):
        return _emit({"error": "resource_budget must be a finite number"}, 1)
    if not math.isfinite(res_budget) or res_budget < 0.0:
        return _emit({"error": "resource_budget must be finite and >= 0"}, 1)

    root_path = Path(args.dir).resolve() if args.dir else None
    nodes: Dict[str, Dict[str, Any]] = {}
    for n in nodes_in:
        if not isinstance(n, dict):
            return _emit({"error": "each DAG node must be a JSON object"}, 1)
        try:
            nid = _req_str(n, "id")
            if nid in nodes:
                return _emit({"error": f"invalid or duplicate node id: {nid!r}"}, 1)
            deps = _str_list(n, "deps")
            if any(not d.strip() for d in deps):
                return _emit({"error": f"node {nid!r} deps must contain non-empty strings"}, 1)
            n["deps"] = deps
            n["paths"] = _str_list(n, "paths")
            _strict_bool(n, "completed", False)
            cost_val = _finite_float(n, "resource_cost", 0.0)
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)
        if cost_val < 0.0:
            return _emit({"error": f"node {nid!r} resource_cost must be >= 0"}, 1)
        nodes[nid] = n

    completed_set = {x.strip() for x in args.completed.split(",") if x.strip()}
    failed_seed = {x.strip() for x in args.failed.split(",") if x.strip()}
    for nid, n in nodes.items():
        if _strict_bool(n, "completed", False):
            completed_set.add(nid)
        for dep in n.get("deps", []):
            if dep == nid:
                return _emit({"valid": False, "error": f"self_dependency:{nid}"}, 1)
            if dep not in nodes:
                return _emit({"valid": False, "error": f"missing_dependency:{nid}->{dep}"}, 1)

    # Prune conditional branches whose declared condition evaluates False
    skipped_by_condition: Set[str] = set()
    changed = True
    while changed:
        changed = False
        for nid, n in nodes.items():
            if nid in skipped_by_condition:
                continue
            cond_key = n.get("condition")
            cond_false = isinstance(cond_key, str) and cond_key in conditions and conditions[cond_key] is False
            dep_skipped = any(d in skipped_by_condition for d in n.get("deps", []))
            if cond_false or dep_skipped:
                skipped_by_condition.add(nid)
                changed = True

    # Propagate failures transitively to downstream dependents
    blocked_by_failure: Set[str] = set()
    changed = True
    bad_roots = set(failed_seed)
    while changed:
        changed = False
        for nid, n in nodes.items():
            if nid not in bad_roots and nid not in blocked_by_failure and nid not in skipped_by_condition:
                if any(d in bad_roots or d in blocked_by_failure for d in n.get("deps", [])):
                    blocked_by_failure.add(nid)
                    changed = True

    # Kahn's algorithm for cycle detection & topological waves on remaining runnable nodes
    remaining = {nid for nid in nodes if nid not in completed_set and nid not in bad_roots and nid not in blocked_by_failure and nid not in skipped_by_condition}
    indeg: Dict[str, int] = {nid: 0 for nid in remaining}
    children: Dict[str, List[str]] = {nid: [] for nid in remaining}
    for nid in remaining:
        for dep in nodes[nid].get("deps", []):
            if dep in remaining:
                indeg[nid] += 1
                children[dep].append(nid)

    from collections import deque

    q = deque(sorted(nid for nid, d in indeg.items() if d == 0))
    topo_order: List[str] = []
    raw_waves: List[List[str]] = []
    while q:
        wave = sorted(q)
        q.clear()
        raw_waves.append(wave)
        for u in wave:
            topo_order.append(u)
            for v in children[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)

    if len(topo_order) != len(remaining):
        return _emit({"valid": False, "error": "cycle_detected", "processed": topo_order}, 1)

    # Weighted critical-path & longest-chain analysis
    dist: Dict[str, float] = {}
    depth: Dict[str, int] = {}
    prev_cp: Dict[str, str | None] = {}
    for u in topo_order:
        try:
            w = _finite_float(nodes[u], "weight", 1.0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        preds = [d for d in nodes[u].get("deps", []) if d in remaining]
        if not preds:
            dist[u] = w
            depth[u] = 1
            prev_cp[u] = None
        else:
            best_p = max(preds, key=lambda p: dist[p])
            dist[u] = dist[best_p] + w
            depth[u] = max(depth[p] for p in preds) + 1
            prev_cp[u] = best_p

    crit_path: List[str] = []
    crit_weight = 0.0
    longest_chain = max(depth.values()) if depth else 0
    if dist:
        end_node = max(dist, key=lambda k: dist[k])
        crit_weight = dist[end_node]
        cur: str | None = end_node
        while cur is not None:
            crit_path.append(cur)
            cur = prev_cp[cur]
        crit_path.reverse()

    # Path-aware (and symlink-aware when --dir given) single-writer conflict detection
    writer_conflicts: List[Tuple[str, str]] = []
    execution_waves: List[List[str]] = []
    max_par = max(1, args.max_parallel) if args.max_parallel else 0

    if res_budget > 0.0:
        for nid in remaining:
            if float(nodes[nid].get("resource_cost", 0.0)) > res_budget:
                return _emit({"valid": False, "error": f"node_exceeds_resource_budget:{nid}", "resource_budget": res_budget}, 1)

    for wave in raw_waves:
        pending = list(wave)
        while pending:
            batch: List[str] = []
            batch_cost = 0.0
            deferred: List[str] = []
            for nid in pending:
                ncost = float(nodes[nid].get("resource_cost", 0.0))
                if max_par and len(batch) >= max_par:
                    deferred.append(nid)
                    continue
                if res_budget > 0.0 and batch and (batch_cost + ncost) > res_budget:
                    deferred.append(nid)
                    continue
                conflict = False
                for existing in batch:
                    if _nodes_conflict(nodes[nid], nodes[existing], root=root_path):
                        writer_conflicts.append((existing, nid))
                        conflict = True
                        break
                if conflict:
                    deferred.append(nid)
                else:
                    batch.append(nid)
                    batch_cost += ncost
            execution_waves.append(batch)
            pending = deferred

    return _emit(
        {
            "valid": True,
            "completed_preserved": sorted(completed_set),
            "skipped_by_condition": sorted(skipped_by_condition),
            "blocked_by_failure": sorted(blocked_by_failure),
            "remaining_count": len(remaining),
            "execution_waves": execution_waves,
            "writer_conflicts_serialized": [list(pair) for pair in writer_conflicts],
            "critical_path": crit_path,
            "critical_weight": crit_weight,
            "longest_chain": longest_chain,
            "resource_budget": res_budget if res_budget > 0.0 else None,
        },
        0,
    )


def cmd_cognition(args: argparse.Namespace) -> int:
    # Deterministic cognitive depth & epistemic claim-provenance validator
    mode = "FAST"
    if args.risk == "R3" or args.high_stakes:
        mode = "ADVERSARIAL"
    elif args.external_research:
        mode = "RESEARCH"
    elif args.parallel_independent:
        mode = "MULTI-AGENT"
    elif args.complexity in ("DEEP", "Coordinated", "Intensive") or args.uncertainty_high:
        mode = "DEEP"
    elif args.strict_verify:
        mode = "VERIFIED"
    elif args.complexity in ("FOCUSED", "Focused"):
        mode = "FOCUSED"

    claims_analysis: Dict[str, Any] = {"checked": 0, "non_independent_clusters": [], "contested_or_stale": []}
    if args.claims:
        try:
            claims = json.loads(args.claims)
        except json.JSONDecodeError as exc:
            return _emit({"error": f"invalid claims JSON: {exc}"}, 1)
        if not isinstance(claims, list) or not all(isinstance(c, dict) for c in claims):
            return _emit({"error": "claims must be a JSON array of objects"}, 1)
        prov_map: Dict[str, List[str]] = {}
        for c in claims:
            cid = str(c.get("id", "unknown"))
            st = str(c.get("status", "Assumed"))
            if st not in EPISTEMIC_STATES:
                return _emit({"error": f"invalid_epistemic_state:{st}"}, 1)
            prov = str(c.get("provenance", "")).strip()
            if prov:
                prov_map.setdefault(prov, []).append(cid)
            if st in ("Contested", "Refuted", "Stale"):
                claims_analysis["contested_or_stale"].append({"id": cid, "status": st})
        claims_analysis["checked"] = len(claims)
        claims_analysis["non_independent_clusters"] = [
            {"provenance": p, "claim_ids": ids, "note": "Repeated citations share provenance; not independent evidence"}
            for p, ids in prov_map.items()
            if len(ids) > 1
        ]
    return _emit(
        {
            "recommended_depth": mode,
            "available_modes": list(COGNITIVE_MODES),
            "epistemic_states": list(EPISTEMIC_STATES),
            "claims_analysis": claims_analysis,
        },
        0,
    )


def cmd_strategy(args: argparse.Namespace) -> int:
    # Decision science engine: lexicographic hard-constraint filter, Pareto dominance,
    # Minimax Regret across scenarios, and sensitivity margin.
    try:
        options = _loads_strict(args.options, "options JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(options, list) or not options:
        return _emit({"error": "options must be a non-empty JSON list"}, 1)

    compliant: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for opt in options:
            if not isinstance(opt, dict):
                return _emit({"error": "each option must be a JSON object"}, 1)
            name = str(opt.get("name", "unnamed"))
            if not _strict_bool(opt, "constraints_ok", True):
                rejected.append({"name": name, "reason": "violates_hard_constraint"})
            else:
                compliant.append(opt)

        if not compliant:
            return _emit({"valid": False, "error": "no_constraint_compliant_strategy", "rejected": rejected}, 1)

        # Pareto frontier: maximize value & reversibility, minimize cost & risk
        pareto: List[str] = []
        for a in compliant:
            dominated = False
            va, ca, ra, reva = (
                _finite_float(a, "value", 1.0),
                _finite_float(a, "cost", 1.0),
                _finite_float(a, "risk", 1.0),
                _finite_float(a, "reversibility", 1.0),
            )
            for b in compliant:
                if a is b:
                    continue
                vb, cb, rb, revb = (
                    _finite_float(b, "value", 1.0),
                    _finite_float(b, "cost", 1.0),
                    _finite_float(b, "risk", 1.0),
                    _finite_float(b, "reversibility", 1.0),
                )
                if (vb >= va and revb >= reva and cb <= ca and rb <= ra) and (vb > va or revb > reva or cb < ca or rb < ra):
                    dominated = True
                    break
            if not dominated:
                pareto.append(str(a.get("name", "unnamed")))

        # Minimax Regret & worst-case robustness if scenarios dict {"s1": payoff, ...} is supplied
        has_scenarios = all(isinstance(o.get("scenarios"), dict) and o.get("scenarios") for o in compliant)
        scored: List[Tuple[str, float]] = []
        worst_cases: Dict[str, float] = {}
        if has_scenarios:
            all_s = sorted({s for o in compliant for s in o["scenarios"].keys()})
            best_per_s = {s: max(_finite_float(o["scenarios"], s, 0.0) for o in compliant) for s in all_s}
            for o in compliant:
                vals = [_finite_float(o["scenarios"], s, 0.0) for s in all_s]
                max_regret = max(best_per_s[s] - _finite_float(o["scenarios"], s, 0.0) for s in all_s)
                name = str(o.get("name", "unnamed"))
                worst_cases[name] = min(vals)
                scored.append((name, -max_regret))
            method = "minimax_regret"
        else:
            for o in compliant:
                val = _finite_float(o, "value", 1.0)
                rev = _finite_float(o, "reversibility", 1.0)
                cost = _finite_float(o, "cost", 1.0)
                risk = _finite_float(o, "risk", 1.0)
                score = val + 0.5 * rev - 0.5 * cost - risk
                name = str(o.get("name", "unnamed"))
                worst_cases[name] = round(score - risk, 4)
                scored.append((name, round(score, 4)))
            method = "risk_adjusted_utility"
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    scored.sort(key=lambda x: x[1], reverse=True)
    rec = scored[0][0]
    margin = round(scored[0][1] - scored[1][1], 4) if len(scored) > 1 else None
    most_robust = max(worst_cases, key=lambda k: worst_cases[k])
    compact_card = {
        "decision": rec,
        "alternatives": [n for n, _ in scored[1:4]],
        "evidence": f"method={method};compliant={len(compliant)};pareto={len(pareto)}",
        "assumptions": ["Hard constraints and scenario payoffs evaluated as supplied"],
        "risks": [r["name"] for r in rejected] or [f"worst_case={worst_cases[rec]}"],
        "confidence": "medium" if (margin is None or margin < 0.5) else "high",
        "reversibility": f"most_robust={most_robust}",
        "verification": "verify_constraints_and_post_execution_outcome",
    }
    return _emit(
        {
            "valid": True,
            "method": method,
            "horizon": getattr(args, "horizon", "short_term"),
            "premortem_note": getattr(args, "premortem", "") or "Check failure modes & rollback trigger prior to irreversible action",
            "lexicographic_priority": "AUTHORIZATION > SECURITY > CORRECTNESS > USER_OBJECTIVE > RELIABILITY > EFFICIENCY",
            "rejected_hard_constraints": rejected,
            "pareto_frontier": pareto,
            "ranked_options": [{"name": n, "score": s, "worst_case": worst_cases[n]} for n, s in scored],
            "most_robust_under_wrong_assumptions": most_robust,
            "sensitivity_margin": margin,
            "compact_decision_record": compact_card,
            "RECOMMENDATION": rec,
        },
        0,
    )


def cmd_meta_route(args: argparse.Namespace) -> int:
    # Dual-Speed Cognitive Meta-Controller + 9 UCIF operating modes
    escalate_reasons: List[str] = []
    if not args.reversible:
        escalate_reasons.append("irreversible_operation")
    if args.risk in ("R2", "R3"):
        escalate_reasons.append(f"risk_{args.risk}")
    if args.uncertainty_high:
        escalate_reasons.append("high_uncertainty")
    if args.unexpected_failure:
        escalate_reasons.append("unexpected_failure_escalation")
    if args.multi_subsystem:
        escalate_reasons.append("multi_subsystem_impact")
    if args.strategic:
        escalate_reasons.append("strategic_horizon")

    loop = "SLOW_LOOP" if escalate_reasons else "FAST_LOOP"
    timescale = "STRATEGIC_LOOP" if args.strategic else ("DELIBERATIVE_LOOP" if loop == "SLOW_LOOP" else "FAST_LOOP")
    if args.unexpected_failure:
        ctrl_mode = "RECOVERY"
    elif args.predictive:
        ctrl_mode = "PREDICTIVE"
    elif args.reflective:
        ctrl_mode = "REFLECTIVE"
    elif args.risk == "R3":
        ctrl_mode = "ADVERSARIAL"
    elif args.multi_subsystem:
        ctrl_mode = "COLLABORATIVE"
    elif args.uncertainty_high:
        ctrl_mode = "INVESTIGATIVE"
    elif args.analytical:
        ctrl_mode = "ANALYTICAL"
    elif loop == "SLOW_LOOP":
        ctrl_mode = "DELIBERATIVE"
    else:
        ctrl_mode = "REACTIVE"

    pipeline = (
        ["INPUT", "CLASSIFICATION", "CONTEXT_LOOKUP", "POLICY_CHECK", "ACTION", "POSTCONDITION_CHECK"]
        if loop == "FAST_LOOP"
        else ["UNDERSTAND", "RETRIEVE", "HYPOTHESIZE", "INVESTIGATE", "REASON", "SIMULATE", "STRATEGIZE", "PLAN", "AUTHORIZE", "EXECUTE", "VERIFY", "REFLECT"]
    )
    engine_routing = {
        "semantic_ambiguity_or_hypotheses": "neural_intelligence",
        "fsm_dag_policy_constraints_math": "symbolic_intelligence",
        "historical_outcomes_and_calibration": "empirical_intelligence",
    }
    return _emit(
        {
            "loop": loop,
            "timescale": timescale,
            "control_mode": ctrl_mode,
            "available_control_modes": list(CONTROL_MODES),
            "pipeline": pipeline,
            "escalation_reasons": escalate_reasons,
            "engine_routing": engine_routing,
        },
        0,
    )


def cmd_cpg(args: argparse.Namespace) -> int:
    # Typed, inspectable Cognitive Processing Graph (supports conditional branches & recovery)
    mode = args.mode
    nodes = [
        {"id": "PERCEPTION", "in": "raw_request", "out": "signals", "next": ["ATTENTION"], "on_fail": "RECOVERY"},
        {"id": "ATTENTION", "in": "signals", "out": "prioritized_context", "next": ["INTENT_COMPILATION"], "on_fail": "RECOVERY"},
        {"id": "INTENT_COMPILATION", "in": "prioritized_context", "out": "TaskSpec", "next": ["CONTEXT_CONSTRUCTION"], "on_fail": "RECOVERY"},
        {"id": "CONTEXT_CONSTRUCTION", "in": "TaskSpec", "out": "WorldModelSnapshot", "next": ["BELIEF_FORMATION"], "on_fail": "RECOVERY"},
        {"id": "BELIEF_FORMATION", "in": "WorldModelSnapshot", "out": "BeliefState", "next": ["HYPOTHESIS_GENERATION", "REASONING"], "on_fail": "RECOVERY"},
        {"id": "HYPOTHESIS_GENERATION", "in": "BeliefState", "out": "Hypotheses", "next": ["EVIDENCE_ACQUISITION"], "on_fail": "RECOVERY"},
        {"id": "EVIDENCE_ACQUISITION", "in": "Hypotheses", "out": "EvidenceRecords", "next": ["REASONING"], "on_fail": "RECOVERY"},
        {"id": "REASONING", "in": "EvidenceRecords", "out": "RankedConclusions", "next": ["STRATEGIC_EVALUATION"], "on_fail": "RECOVERY"},
        {"id": "STRATEGIC_EVALUATION", "in": "RankedConclusions", "out": "StrategyRecord", "next": ["PLANNING"], "on_fail": "RECOVERY"},
        {"id": "PLANNING", "in": "StrategyRecord", "out": "PlanGraph", "next": ["AUTHORIZATION"], "on_fail": "RECOVERY"},
        {"id": "AUTHORIZATION", "in": "PlanGraph", "out": "AuthDecision", "next": ["EXECUTION"], "on_fail": "BLOCKED"},
        {"id": "EXECUTION", "in": "AuthDecision", "out": "Artifacts", "next": ["VERIFICATION"], "on_fail": "RECOVERY"},
        {"id": "VERIFICATION", "in": "Artifacts", "out": "AssuranceCase", "next": ["LEARNING"], "on_fail": "RECOVERY"},
        {"id": "LEARNING", "in": "AssuranceCase", "out": "OutcomeRecord", "next": ["MEMORY_CONSOLIDATION"], "on_fail": "REFLECTIVE"},
        {"id": "MEMORY_CONSOLIDATION", "in": "OutcomeRecord", "out": "ConsolidatedMemory", "next": [], "on_fail": "REFLECTIVE"},
    ]
    return _emit(
        {
            "control_mode": mode,
            "stage_count": len(nodes),
            "supports_branches_and_recovery": True,
            "nodes": nodes,
        },
        0,
    )


def cmd_mpc_step(args: argparse.Namespace) -> int:
    # Receding-horizon Model Predictive Execution boundary check (no formal control guarantees claimed)
    missing: List[str] = []
    if not args.action.strip():
        missing.append("action")
    if not args.scope.strip():
        missing.append("scope")
    if not args.preconditions_met:
        missing.append("preconditions_met")
    if not args.authorized:
        missing.append("authorized")
    if not args.compensation.strip():
        missing.append("compensation_strategy")
    if not args.postcondition.strip():
        missing.append("postcondition_contract")
    if args.timeout_s <= 0:
        missing.append("positive_timeout_s")
    eligible = len(missing) == 0
    return _emit(
        {
            "eligible": eligible,
            "action": args.action,
            "scope": args.scope,
            "timeout_s": args.timeout_s,
            "postcondition": args.postcondition,
            "compensation": args.compensation,
            "missing": missing,
            "replan_after_observation": True,
            "note": "Receding-horizon execution boundary check; not a formal control-theoretic proof",
        },
        0 if eligible else 1,
    )


def cmd_attention(args: argparse.Namespace) -> int:
    # Selective perception & attention prioritizer (documents inputs; not an arbitrary intelligence score)
    try:
        items = json.loads(args.items)
    except json.JSONDecodeError as exc:
        return _emit({"error": f"invalid items JSON: {exc}"}, 1)
    if not isinstance(items, list):
        return _emit({"error": "items must be a JSON array"}, 1)

    buckets: Dict[str, List[Dict[str, Any]]] = {
        "CURRENT_OBJECTIVE": [],
        "RELEVANT_CONTEXT": [],
        "BACKGROUND_INFORMATION": [],
        "IRRELEVANT_INFORMATION": [],
        "CONFLICTING_INFORMATION": [],
        "MISSING_INFORMATION": [],
    }
    for it in items:
        bucket = str(it.get("category", "")).upper()
        if bucket in buckets:
            buckets[bucket].append(it)
            continue
        rel = float(it.get("relevance", 0.5))
        imp = float(it.get("impact", 0.5))
        unc = float(it.get("uncertainty", 0.0))
        fresh = float(it.get("fresh", 1.0))
        if it.get("conflicting"):
            buckets["CONFLICTING_INFORMATION"].append(it)
        elif it.get("missing"):
            buckets["MISSING_INFORMATION"].append(it)
        elif rel < 0.25 or fresh <= 0.0:
            buckets["IRRELEVANT_INFORMATION"].append(it)
        elif rel >= 0.6 or imp >= 0.7 or unc >= 0.7:
            score = round((rel + imp + unc + fresh) / 4.0, 3)
            buckets["RELEVANT_CONTEXT"].append({**it, "attention_priority": score})
        else:
            buckets["BACKGROUND_INFORMATION"].append(it)

    buckets["RELEVANT_CONTEXT"].sort(key=lambda x: x.get("attention_priority", 0.0), reverse=True)
    return _emit(
        {
            "buckets": buckets,
            "formula_inputs": ["relevance", "impact", "uncertainty", "fresh"],
            "limitation": "Heuristic ordering only; not an objective intelligence metric",
        },
        0,
    )


def cmd_causal(args: argparse.Namespace) -> int:
    # Causal & counterfactual check: prevents claiming causality from correlation alone
    if args.level not in CAUSAL_LEVELS:
        return _emit({"error": f"invalid causal level: {args.level}"}, 1)
    try:
        confounders = json.loads(args.confounders) if args.confounders else []
    except json.JSONDecodeError as exc:
        return _emit({"error": f"invalid confounders JSON: {exc}"}, 1)

    uncontrolled = [c for c in confounders if not c.get("controlled", False)]
    causal_claim_allowed = args.level in ("SUPPORTED_CAUSAL_RELATIONSHIP", "EXPERIMENTALLY_TESTED_RELATIONSHIP") and not uncontrolled
    needed = [] if args.level == "EXPERIMENTALLY_TESTED_RELATIONSHIP" and not uncontrolled else ["controlled_intervention_or_counterfactual_ablation", "confounder_stratification"]
    alts = [a.strip() for a in args.alternatives.split("|") if a.strip()] if getattr(args, "alternatives", "") else ["shared_common_cause", "reverse_causality", "measurement_artifact"]
    return _emit(
        {
            "cause": args.cause,
            "effect": args.effect,
            "evidence_level": args.level,
            "proposed_mechanism": getattr(args, "mechanism", "") or "unspecified_mechanism_requires_evidence",
            "alternative_explanations": alts,
            "uncontrolled_confounders": uncontrolled,
            "counterfactual_query": args.counterfactual or f"If {args.cause} had not occurred, would {args.effect} still occur?",
            "counterfactual_epistemic_status": "inferred_or_simulated_not_observed",
            "evidence_needed_for_stronger_id": needed,
            "causal_claim_valid": causal_claim_allowed,
            "warning": "Correlation alone does not establish causality" if not causal_claim_allowed else None,
        },
        0 if (causal_claim_allowed or args.level in ("OBSERVED_CORRELATION", "CAUSAL_HYPOTHESIS")) else 1,
    )


def cmd_voi(args: argparse.Namespace) -> int:
    # V9 Active Information Acquisition: Expected VOI - Research Cost + Degraded Mode Disclosure
    imp = max(0.0, float(getattr(args, "importance", 1.0)))
    unc = max(0.0, float(getattr(args, "uncertainty_reduction", 1.0)))
    net_voi = round((args.expected_value * imp * unc) - args.info_cost, 4)
    ext_unavail = bool(getattr(args, "external_tools_unavailable", False))
    degraded = "local_evidence_only_external_verification_unperformed" if ext_unavail else "none"
    if args.hard_blocker_needs_auth:
        action, reason = "STOP_REQUEST_AUTHORIZATION", "hard_blocker_requires_user_authorization"
    elif ext_unavail and getattr(args, "mandatory_external_verify", False):
        action, reason = "DEGRADED_ABSTAIN_OR_DISCLOSE", "external_verification_tools_unavailable_do_not_fabricate"
    elif args.criteria_supported:
        action, reason = "STOP_CRITERIA_SUPPORTED", "acceptance_criteria_adequately_supported"
    elif not args.can_change_decision:
        action, reason = "STOP_LOW_LEVERAGE", "information_unlikely_to_change_decision"
    elif net_voi < 0.0:
        action, reason = "STOP_COST_EXCEEDS_VALUE", "acquisition_cost_exceeds_expected_value"
    else:
        action, reason = "INVESTIGATE", "resolves_decision_critical_uncertainty"
    return _emit(
        {
            "decision": action,
            "reason": reason,
            "unknown": args.unknown,
            "net_voi": net_voi,
            "degraded_mode": degraded,
            "external_verification_claimed": False if ext_unavail else None,
        },
        0,
    )


def cmd_executive(args: argparse.Namespace) -> int:
    # Executive Intelligence Controller: Portfolio ranking, budget reservation (reasoning vs verification),
    # and strategic interruption when execution diverges from intended outcome.
    try:
        initiatives = _loads_strict(args.initiatives, "initiatives JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(initiatives, list) or not initiatives:
        return _emit({"error": "initiatives must be a non-empty JSON array"}, 1)

    if isinstance(args.verify_reserve, bool) or not math.isfinite(args.verify_reserve) or not (0.20 <= args.verify_reserve <= 0.50):
        return _emit({"error": "verify_reserve must be a finite float within [0.20, 0.50]"}, 1)
    verify_reserve = round(float(args.verify_reserve), 4)
    reasoning_cap = round(1.0 - verify_reserve, 4)
    ranked: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []

    try:
        for init in initiatives:
            if not isinstance(init, dict):
                return _emit({"error": "each initiative must be an object"}, 1)
            name = str(init.get("name", "unnamed"))
            if not _strict_bool(init, "user_approved_goal", True):
                rejected.append({"name": name, "reason": "unapproved_invented_goal"})
                continue
            if not _strict_bool(init, "constraints_ok", True):
                rejected.append({"name": name, "reason": "violates_hard_constraint"})
                continue
            if _strict_bool(init, "diverging", False):
                ranked.append({"name": name, "priority_score": -1.0, "portfolio_action": "RECONSIDER", "strategic_interruption": True})
                continue
            imp = _finite_float(init, "importance", 1.0)
            urg = _finite_float(init, "urgency", 1.0)
            ben = _finite_float(init, "benefit", 1.0)
            rev = _finite_float(init, "reversibility", 1.0)
            risk = _finite_float(init, "risk", 1.0)
            cost = _finite_float(init, "cost", 1.0)
            active = _strict_bool(init, "active", False)
            score = round((imp * 1.5 + urg + ben + 0.5 * rev) - (risk + 0.5 * cost), 4)
            if active and risk > 7.0:
                action = "SIMPLIFY"
            elif active and score >= 3.0:
                action = "ACCELERATE"
            elif active and score >= 1.0:
                action = "CONTINUE"
            elif score >= 1.5:
                action = "START"
            elif score >= 0.0:
                action = "DEFER"
            else:
                action = "STOP"
            ranked.append({"name": name, "priority_score": score, "portfolio_action": action, "strategic_interruption": False})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    ranked.sort(key=lambda x: (not x["strategic_interruption"], x["priority_score"]), reverse=True)
    interrupts = [r["name"] for r in ranked if r["strategic_interruption"]]
    return _emit(
        {
            "executive_authority": "recommend_only_native_permissions_authoritative",
            "budget_allocation": {"verification_reserved_ratio": verify_reserve, "reasoning_max_ratio": reasoning_cap},
            "strategic_interruptions": interrupts,
            "rejected": rejected,
            "portfolio": ranked,
        },
        0 if ranked else 1,
    )


def cmd_arbitrate(args: argparse.Namespace) -> int:
    # Multi-Engine Arbitration Protocol: Neural, Symbolic, Probabilistic, Empirical
    try:
        inputs = _loads_strict(args.engines, "engines JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(inputs, dict) or not inputs:
        return _emit({"error": "engines must be a non-empty JSON object"}, 1)

    for k in ("symbolic", "neural", "probabilistic", "empirical"):
        if k in inputs and not isinstance(inputs[k], dict):
            return _emit({"error": f"engine {k!r} must be a JSON object"}, 1)

    sym = inputs.get("symbolic", {})
    neu = inputs.get("neural", {})
    prob = inputs.get("probabilistic", {})
    emp = inputs.get("empirical", {})

    disagreements: List[Dict[str, Any]] = []
    recs: Dict[str, Any] = {}
    canonical_recs: Set[str] = set()
    for k, v in (("symbolic", sym), ("neural", neu), ("probabilistic", prob), ("empirical", emp)):
        if "recommendation" in v and v["recommendation"] is not None:
            recs[k] = v["recommendation"]
            canonical_recs.add(json.dumps(v["recommendation"], sort_keys=True, allow_nan=False))
    if len(canonical_recs) > 1:
        disagreements.append({"type": "cross_engine_recommendation_divergence", "positions": recs})

    try:
        sym_valid = _strict_bool(sym, "constraints_ok", True)
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not sym_valid:
        return _emit(
            {
                "arbitration_result": "BLOCKED_BY_SYMBOLIC_CONSTRAINTS",
                "authoritative_engine": "symbolic",
                "disagreements": disagreements,
                "preserves_uncertainty": True,
                "reason": sym.get("reason", "symbolic_hard_constraint_failed"),
            },
            1,
        )

    return _emit(
        {
            "arbitration_result": "CONSISTENT" if not disagreements else "UNRESOLVED_DISAGREEMENT_PRESERVED",
            "fact_vs_estimate_separation": {
                "deterministic_facts": sym,
                "probabilistic_estimates": prob,
                "empirical_history": emp,
                "semantic_judgments": neu,
            },
            "disagreements": disagreements,
            "artificial_consensus_forced": False,
        },
        0,
    )


def cmd_tournament(args: argparse.Namespace) -> int:
    # Strategic Adversarial Decision Tournament: Proposer, Critic, Red Team, Alternative, Evidence, Arbiter
    try:
        candidates = _loads_strict(args.candidates, "candidates JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(candidates, list) or not candidates:
        return _emit({"error": "candidates must be a non-empty JSON array"}, 1)

    survivors: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    evidence_keys = ("evidence_score", "evidence_count", "evidence_refs")
    has_evidence = False
    try:
        for c in candidates:
            if not isinstance(c, dict):
                return _emit({"error": "each candidate must be a JSON object"}, 1)
            name = str(c.get("name", "unnamed"))
            red_fatal = _strict_bool(c, "red_team_fatal", False)
            constraints_ok = _strict_bool(c, "constraints_ok", True)
            if not constraints_ok or red_fatal:
                rejected.append({"name": name, "reason": "red_team_fatal_failure" if red_fatal else "hard_constraint_violation"})
                continue
            worst = _finite_float(c, "worst_case", 0.0)
            expected = _finite_float(c, "expected_value", 1.0)
            rev = _finite_float(c, "reversibility", 1.0)
            critic_weak = _finite_float(c, "critic_weaknesses", 0.0)
            if critic_weak < 0:
                return _emit({"error": "critic_weaknesses must be >= 0"}, 1)
            critic_pen = critic_weak * 0.5
            ev_bonus = 0.0
            if any(k in c for k in evidence_keys):
                has_evidence = True
                if "evidence_score" in c:
                    ev_bonus = 0.25 * _finite_float(c, "evidence_score", 0.0)
                elif "evidence_count" in c:
                    ev_count = _finite_float(c, "evidence_count", 0.0)
                    if ev_count < 0:
                        return _emit({"error": "evidence_count must be >= 0"}, 1)
                    ev_bonus = 0.1 * min(ev_count, 10.0)
                elif isinstance(c.get("evidence_refs"), list):
                    ev_bonus = 0.1 * min(len(c["evidence_refs"]), 10)
            robust_score = round(expected + 0.5 * worst + 0.4 * rev + ev_bonus - critic_pen, 4)
            survivors.append({"name": name, "robust_score": robust_score, "worst_case": worst, "reversibility": rev})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    has_alternatives = len(candidates) >= 2
    perspectives_applied = ["Proposer", "Critic", "RedTeam"]
    if has_alternatives:
        perspectives_applied.append("AlternativeStrategist")
    if has_evidence:
        perspectives_applied.append("EvidenceAnalyst")
    perspectives_applied.append("Arbiter")
    perspectives_omitted = [p for p in ("AlternativeStrategist", "EvidenceAnalyst") if p not in perspectives_applied]

    if not survivors:
        return _emit(
            {
                "valid": False,
                "error": "all_candidates_rejected_in_tournament",
                "perspectives_applied": perspectives_applied,
                "perspectives_not_applicable": perspectives_omitted,
                "rejected": rejected,
            },
            1,
        )

    survivors.sort(key=lambda x: x["robust_score"], reverse=True)
    winner = survivors[0]
    tied_winners = [s["name"] for s in survivors if s["robust_score"] == winner["robust_score"]]
    for loser in survivors[1:]:
        if loser["robust_score"] == winner["robust_score"]:
            reason = f"tied_robust_score:{loser['robust_score']}=={winner['robust_score']}"
        else:
            reason = f"lower_robust_score:{loser['robust_score']}<{winner['robust_score']}"
        rejected.append({"name": loser["name"], "reason": reason})
    return _emit(
        {
            "valid": True,
            "perspectives_applied": perspectives_applied,
            "perspectives_not_applicable": perspectives_omitted,
            "winner": winner["name"],
            "winner_score": winner["robust_score"],
            "tied_winners": tied_winners,
            "rejected_with_reasons": rejected,
            "consensus_not_assumed_correct": True,
        },
        0,
    )


def cmd_simulate(args: argparse.Namespace) -> int:
    # Bounded Scenario & Seeded Monte Carlo Simulation (qualitative fallback when distributions absent)
    try:
        spec = _loads_strict(args.spec, "simulation spec JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"error": "simulation spec must be a JSON object"}, 1)

    vars_spec = spec.get("variables")
    if vars_spec is not None and not isinstance(vars_spec, list):
        return _emit({"error": "simulation variables must be a JSON array"}, 1)

    if isinstance(vars_spec, list) and vars_spec:
        if args.trials < 10 or args.trials > 2000:
            return _emit({"error": "trials must be within [10, 2000] when variables are provided"}, 1)
        try:
            parsed_vars: List[Tuple[float, float, float | None]] = []
            for v in vars_spec:
                if not isinstance(v, dict):
                    return _emit({"error": "each simulation variable must be a JSON object"}, 1)
                lo = _finite_float(v, "min", 0.0)
                hi = _finite_float(v, "max", 1.0)
                if hi < lo:
                    return _emit({"error": f"simulation variable min ({lo}) must be <= max ({hi})"}, 1)
                mode_val = None
                if "mode" in v and v["mode"] is not None:
                    mode_val = _finite_float(v, "mode", lo)
                    if not (lo <= mode_val <= hi):
                        return _emit({"error": f"simulation variable mode ({mode_val}) must be within [{lo}, {hi}]"}, 1)
                parsed_vars.append((lo, hi, mode_val))
        except ValueError as exc:
            return _emit({"error": str(exc)}, 1)

        import random

        rng = random.Random(args.seed)
        trials = int(args.trials)
        totals: List[float] = []
        for _ in range(trials):
            s = 0.0
            for lo, hi, mode_val in parsed_vars:
                if lo == hi:
                    s += lo
                elif mode_val is not None:
                    s += rng.triangular(lo, hi, mode_val)
                else:
                    s += rng.uniform(lo, hi)
            totals.append(s)
        totals.sort()
        p10 = round(totals[int(0.10 * (trials - 1))], 4)
        p50 = round(totals[int(0.50 * (trials - 1))], 4)
        p90 = round(totals[int(0.90 * (trials - 1))], 4)
        return _emit(
            {
                "mode": "seeded_monte_carlo",
                "seed": args.seed,
                "trials": trials,
                "p10_best_or_low": p10,
                "p50_median": p50,
                "p90_worst_or_high": p90,
                "assumptions": spec.get("assumptions", ["Bounded uniform/triangular intervals"]),
                "warning": "Generated forecast from assumed intervals; not a guaranteed outcome",
            },
            0,
        )

    return _emit(
        {
            "mode": "qualitative_scenario_analysis",
            "scenarios": {
                "best_case": spec.get("best_case", "Fast clean pass"),
                "expected": spec.get("expected", "Normal execution with minor verification fixes"),
                "worst_case": spec.get("worst_case", "Blocked dependency or regression requiring rollback"),
                "dependency_failure": spec.get("dependency_failure", "Degraded fallback / partial continuation"),
            },
            "assumptions": spec.get("assumptions", []),
            "warning": "Qualitative scenario forecast; not a guaranteed outcome",
        },
        0,
    )


def cmd_world_snapshot(args: argparse.Namespace) -> int:
    import uuid

    root = Path(args.dir).resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    rules = [f for f in ("GEMINI.md", "AGENTS.md", "README.md", ".agents/rules") if (root / f).exists()]
    manifests = [
        f
        for f in ("package.json", "pnpm-workspace.yaml", "tsconfig.json", "pyproject.toml", "Cargo.toml", "go.mod", "Makefile", "Dockerfile")
        if (root / f).exists()
    ]
    vcs = _git_state(root)
    snap_str = json.dumps({"manifests": manifests, "rules": rules, "head": vcs.get("head"), "dirty": vcs.get("dirty_count")}, sort_keys=True)
    snap_hash = hashlib.sha256(snap_str.encode()).hexdigest()[:16]
    diff_info: Dict[str, Any] = {}
    if args.baseline:
        try:
            prev = json.loads(args.baseline)
            diff_info = {
                "stale": prev.get("snapshot_hash") != snap_hash,
                "head_changed": prev.get("vcs", {}).get("head") != vcs.get("head"),
                "dirty_delta": vcs.get("dirty_count", 0) - prev.get("vcs", {}).get("dirty_count", 0),
            }
        except json.JSONDecodeError:
            diff_info = {"stale": True, "reason": "invalid_baseline"}
    return _emit(
        {
            "partial_world_model": True,
            "timestamp": _now_iso(),
            "root": str(root),
            "os": sys.platform,
            "python": sys.version.split()[0],
            "manifests": manifests,
            "rules": rules,
            "vcs": vcs,
            "snapshot_hash": snap_hash,
            "diff_from_baseline": diff_info,
        },
        0,
    )


def cmd_capability(_args: argparse.Namespace) -> int:
    skill_root = Path(__file__).resolve().parent.parent
    skill_md = skill_root / "SKILL.md"
    schema_file = skill_root / "schemas" / "contracts.v7.json"
    roles_file = skill_root / "agents" / "roles.json"
    agents_dir = skill_root / "agents"
    scripts_dir = skill_root / "scripts"
    refs_dir = skill_root / "references"
    tests_dir = skill_root / "tests"

    agent_names = sorted(p.stem for p in agents_dir.glob("*.md")) if agents_dir.is_dir() else []
    specialists = [
        {"identity": a, "type": "agent", "source": str(agents_dir / f"{a}.md"), "evidence_level": "CONFIGURED"}
        for a in agent_names
        if a in ("repo-architect", "research-specialist", "quality-verifier")
    ]
    scripts_cnt = sum(1 for p in scripts_dir.iterdir() if p.is_file() and p.suffix in (".py", ".sh")) if scripts_dir.is_dir() else 0
    refs_cnt = sum(1 for p in refs_dir.glob("*.md")) if refs_dir.is_dir() else 0
    tests_cnt = sum(1 for p in tests_dir.glob("*.sh")) if tests_dir.is_dir() else 0
    fp = hashlib.sha256(f"{_sha256_file(skill_md)}:{_sha256_file(schema_file)}:{_sha256_file(roles_file)}".encode()).hexdigest()[:16]
    return _emit(
        {
            "timestamp": _now_iso(),
            "skill_root": str(skill_root),
            "config_fingerprint": fp,
            "core_skill_bytes": skill_md.stat().st_size if skill_md.is_file() else 0,
            "schemas_present": schema_file.is_file(),
            "roles_manifest_present": roles_file.is_file(),
            "scripts_count": scripts_cnt,
            "references_count": refs_cnt,
            "tests_count": tests_cnt,
            "skill_agents": specialists,
            "self_contained": True,
            "depends_on_asos": False,
            "always_on_global_hooks": False,
        },
        0,
    )


def cmd_tx(args: argparse.Namespace) -> int:
    import uuid

    root = Path(args.dir).resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    state = _git_state(root)
    if args.action == "precheck":
        return _emit(
            {
                "phase": "PRECONDITION_CHECK",
                "semantics": "logical_change_control_not_atomic_fs_tx",
                "root": str(root),
                "state": state,
                "recovery_eligible": True,
            },
            0,
        )
    diff_stat = _run(["git", "--no-optional-locks", "diff", "--stat"], str(root)).stdout.strip() if state["git"] else ""
    concurrent_changes: List[str] = []
    if args.baseline_digests:
        try:
            baseline = json.loads(args.baseline_digests)
            for rel, old_digest in baseline.items():
                cur_digest = _sha256_file(root / rel)
                if cur_digest != old_digest and rel not in set(args.agent_files):
                    concurrent_changes.append(rel)
        except json.JSONDecodeError as exc:
            return _emit({"error": f"invalid baseline-digests JSON: {exc}"}, 1)
    recovery_ok = len(concurrent_changes) == 0
    return _emit(
        {
            "phase": "POSTCONDITION_CHECK",
            "semantics": "logical_change_control_not_atomic_fs_tx",
            "root": str(root),
            "state": state,
            "diff_stat": diff_stat,
            "concurrent_modification_detected": not recovery_ok,
            "concurrent_files": concurrent_changes,
            "recovery_eligible": recovery_ok,
        },
        0 if recovery_ok else 2,
    )


def cmd_assurance(args: argparse.Namespace) -> int:
    import uuid

    root = Path(args.dir).resolve()
    if not root.is_dir():
        return _emit({"error": f"directory not found: {root}"}, 1)
    state = _git_state(root)
    diff_stat = _run(["git", "--no-optional-locks", "diff", "--stat"], str(root)).stdout.strip() if state["git"] else ""
    if not args.tests or args.tests == "none" or args.result == "unverified":
        return _emit({"error": "Assurance case requires real executed tests and observed result"}, 1)
    return _emit(
        {
            "CLAIM": args.claim,
            "EVIDENCE": {
                "type": args.scope,
                "tests": args.tests,
                "result": args.result,
                "diff_summary": diff_stat,
                "artifacts": state.get("digests", {}),
                "timestamp": _now_iso(),
            },
            "WARRANT": args.warrant,
            "LIMITATION": args.limitation,
            "recovery": "git checkout -- <file> or restore from /tmp backup" if state["git"] else "Restore from backup",
        },
        0,
    )


def cmd_policy_matrix(_args: argparse.Namespace) -> int:
    return _emit(
        {
            "native_permissions_control": ["tool_execution_approval", "filesystem_write_prompts", "sandbox_boundaries"],
            "skill_local_governance": [
                "manual_skill_invocation_only (/apex-infinity)",
                "zero_global_hooks_or_asos_dependency",
                "deterministic_schema_fsm_auth_tx_lease_gateway_checks",
            ],
            "kernel_validates_records_only": ["task_fsm", "auth_fsm", "taskspec", "tx_digests", "assurance_cases", "promotion_gate"],
            "not_covered_by_kernel": ["direct_host_tool_calls_bypassing_scripts", "external_browser_side_effects"],
            "depends_on_asos": False,
        },
        0,
    )


def cmd_promote(args: argparse.Namespace) -> int:
    return _emit(
        {
            "candidate": args.candidate,
            "scope": args.scope,
            "auto_apply": False,
            "pipeline": ["OBSERVE", "IDENTIFY_PATTERN", "PROPOSE", "EVALUATE", "HELD_OUT_TEST", "SECURITY_REVIEW", "USER_APPROVAL_REQUIRED", "ADOPT"],
            "status": "BLOCKED_ON_USER_APPROVAL" if args.scope == "universal" else "PROJECT_LOCAL_ONLY",
        },
        0,
    )


def cmd_schema_check(args: argparse.Namespace) -> int:
    """Validate canonical APEX data contracts against v7.0 required fields and enums."""
    if args.list:
        return _emit({"contracts": sorted(CANONICAL_CONTRACTS.keys()), "count": len(CANONICAL_CONTRACTS)}, 0)
    if not args.contract or args.contract not in CANONICAL_CONTRACTS:
        return _emit({"valid": False, "error": f"unknown contract: {args.contract!r}", "available": sorted(CANONICAL_CONTRACTS.keys())}, 1)
    try:
        obj = _loads_strict(args.payload, "contract payload JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(obj, dict):
        return _emit({"valid": False, "error": "contract payload must be a JSON object"}, 1)

    raw_text = json.dumps(obj, sort_keys=True, allow_nan=False)
    if _has_secret_text(raw_text):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)

    spec = CANONICAL_CONTRACTS[args.contract]
    from v11 import AUTONOMY_LEVELS
    from v12 import EVIDENCE_CLASSIFICATIONS, OPERATOR_FAMILIES, REPRESENTATION_FORMS
    from v13 import ATTRIBUTION_CLASSES as V13_ATTRIBUTION_CLASSES, INTERACTION_EFFECTS, ORG_STRUCTURES, PORTFOLIO_EXECUTION_MODES
    from v14 import EPISTEMIC_STATE_KINDS, MODEL_LIFECYCLE_STATES, MODEL_TYPES
    from v15 import ADMISSION_STATES, EXPERIMENT_SCOPES, FORMALIZATION_TYPES, GAP_TYPES, HYPOTHESIS_STATES, KNOWLEDGE_QUALITY_CLASSES, KNOWLEDGE_TYPES, NOVELTY_CLASSES
    from v15.formal_experiment import VALIDATION_MODES
    from v16 import MULTI_OBJECTIVE_METHODS, PATTERN_LIFECYCLE, REVERSIBILITY_CLASSES
    from v17 import ASSURANCE_LEVELS

    missing: List[str] = []
    for k in spec["required"]:
        v = obj.get(k)
        if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v and k not in ("allowed_tools", "prohibited_actions", "deliverables", "consistency_issues", "propagated_at_risk_nodes", "critical_decisions", "edges", "lost_information", "added_assumptions", "conflicts", "disputed_claims", "duplicate_capabilities", "unused_capabilities", "recommended_simplifications", "recommendations", "evaluations", "transfer_contexts", "feedback_loops", "disturbances_detected", "conflicts_detected", "distinguishing_observations", "decisions_identified", "agent_roles", "preconditions", "postconditions", "invariants", "forbidden_operations", "violations_detected", "assurance_debt_items")):
            missing.append(k)
    invalid: List[str] = []
    ver_allowed = set(EPISTEMIC_STATES) | {"observed_fact", "verified_fact", "source_reported", "inference", "hypothesis", "assumption", "prediction", "unknown", "contradicted"}
    ep_cls_allowed = ver_allowed | {"DIRECT_OBSERVATION", "INDEPENDENTLY_VERIFIED", "SUPPORTED_CLAIM", "INFERENCE", "ASSUMPTION", "HYPOTHESIS", "PREDICTION", "SIMULATION", "UNKNOWN", "CONTESTED", "STALE", "REFUTED"}
    amb_allowed = ("nonessential", "material", "safety_critical")
    contract_enums: Dict[str, tuple[tuple[str, Any], ...]] = {
        "OutcomeAttributionRecord": (
            ("attribution_class", ("DIRECTLY_OBSERVED_CONTRIBUTION", "MECHANISTICALLY_SUPPORTED", "STATISTICAL_ASSOCIATION", "COUNTERFACTUAL_HYPOTHESIS", "UNKNOWN")),
            ("error_origin", ("none", "incorrect_objective", "incorrect_problem_model", "wrong_cognitive_policy", "poor_info_acquisition", "incorrect_assumptions", "bad_strategy", "planning_defect", "execution_defect", "tool_failure", "verification_defect", "inappropriate_resource_allocation")),
        ),
        "CognitivePolicySelectionRecord": (
            ("selected_policy", ("DirectResponse", "RetrievalFirst", "AnalyticalReasoning", "ScientificInvestigation", "CausalAnalysis", "SearchOptimization", "StrategicPlanning", "AgentAssistedExecution", "AdversarialVerification", "RecoveryOrientedReasoning")),
            ("selection_mode", ("CONSERVATIVE_CONTEXT_FALLBACK", "CONTEXTUAL_EMPIRICAL_UCB1")),
        ),
        "SkillCompositionRecord": (
            ("selection_mode", ("NANO_BYPASS", "SINGLE_SKILL_DIRECT", "MULTI_SKILL_WAVE_DAG")),
        ),
        "AutonomyEnvelopeRecord": (
            ("risk", RISK_ORDER),
        ),
        "CognitiveOperatorRecord": (
            ("family", OPERATOR_FAMILIES),
            ("execution_mode", ("deterministic", "host_model_reasoning", "hybrid_deterministic_plus_host")),
            ("risk_classification", RISK_ORDER),
            ("lifecycle_state", ("ACTIVE", "DEPRECATED", "RETIRED")),
        ),
        "VerificationContractRecord": (
            ("classification", EVIDENCE_CLASSIFICATIONS),
        ),
        "RepresentationTransformRecord": (
            ("selected_representation", REPRESENTATION_FORMS),
            ("source_representation", REPRESENTATION_FORMS),
            ("destination_representation", REPRESENTATION_FORMS),
        ),
        "CognitiveOrganizationRecord": (
            ("structure_type", ORG_STRUCTURES),
        ),
        "ProgramPortfolioRecord": (
            ("execution_mode", PORTFOLIO_EXECUTION_MODES),
        ),
        "OrgAttributionRecord": (
            ("attribution_class", V13_ATTRIBUTION_CLASSES),
            ("interaction_effect", INTERACTION_EFFECTS),
        ),
        "OrgTemplateRecord": (
            ("structure_type", ORG_STRUCTURES),
            ("lifecycle_state", ("DISCOVERED", "CANDIDATE", "ABSTRACTED", "TESTED", "HELD_OUT_VALIDATED", "SHADOW", "ACTIVE", "REVISED", "RETIRED")),
        ),
        "TemporalWorldStateRecord": (
            ("epistemic_class", EPISTEMIC_STATE_KINDS),
        ),
        "PredictiveModelRecord": (
            ("model_type", MODEL_TYPES),
            ("lifecycle_state", MODEL_LIFECYCLE_STATES),
        ),
        "ResiliencePlanRecord": (
            ("horizon", ("immediate", "short_term", "medium_term", "long_term")),
        ),
        "KnowledgeRecordContract": (
            ("knowledge_type", KNOWLEDGE_TYPES),
            ("verification_classification", KNOWLEDGE_QUALITY_CLASSES),
        ),
        "KnowledgeGapRecord": (
            ("gap_type", GAP_TYPES),
        ),
        "ScientificHypothesisRecord": (
            ("lifecycle_state", HYPOTHESIS_STATES),
        ),
        "FormalDiscoveryRecord": (
            ("formalization_type", FORMALIZATION_TYPES),
            ("validation_mode", VALIDATION_MODES),
        ),
        "ExperimentOrchestrationRecord": (
            ("experiment_scope", EXPERIMENT_SCOPES),
        ),
        "CrossDomainSynthesisRecord": (
            ("novelty_classification", NOVELTY_CLASSES),
        ),
        "KnowledgeAdmissionRecord": (
            ("knowledge_type", KNOWLEDGE_TYPES),
            ("lifecycle_state", ADMISSION_STATES),
        ),
        "PredictiveLearningRecord": (
            ("drift_status", ("ACTIVE", "CAUTIOUS_LOW_N", "DEGRADED", "INSUFFICIENT_DATA", "FALLBACK_ALL_BLOCKED")),
        ),
    }
    for field, allowed in (
        ("sensitivity", SENSITIVITY_LEVELS),
        ("risk_classification", RISK_ORDER),
        ("risk_class", RISK_ORDER),
        ("capability_state", CAPABILITY_STATES),
        ("requested_level", AUTONOMY_LEVELS),
        ("verification_status", ver_allowed),
        ("epistemic_class", EPISTEMIC_STATE_KINDS if args.contract == "TemporalWorldStateRecord" else ep_cls_allowed),
        ("ambiguity_level", amb_allowed),
        ("current_state", COG_STATES),
        ("previous_state", COG_STATES),
        ("active_stage", PIPELINE_STAGES),
        ("profile", ("NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL")),
    ) + contract_enums.get(args.contract, ()):
        if field in obj:
            val = obj[field]
            if not isinstance(val, str) or val not in allowed:
                invalid.append(f"{field}:{val!r}")
    for bfield in (
        "legal_transition",
        "allowed",
        "auto_self_modify",
        "authority_invariant_preserved",
        "task_scoped_ephemeral",
        "fallback_used",
        "causal_overclaim_blocked",
        "never_invents_external_objectives",
        "safe_exploration_allowed",
        "can_invent_unavailable",
        "valid",
        "constraints_preserved",
        "validated",
        "should_compute",
        "passed",
        "single_writer_enforced",
        "can_expand_authority",
        "never_manufactures_probabilities",
        "coherence_verified",
        "never_expands_scope",
        "majority_vote_used",
        "auto_apply_allowed",
        "can_override_security",
        "mandatory_assurance_preserved",
        "should_stop_optional",
        "governed",
        "state_preserved",
        "unresolved_disagreement_preserved",
        "single_agent_default_used",
        "verified_improvement",
        "negative_transfer_tested",
        "auto_activated",
        "never_deletes_history",
        "ordinary_bypassed",
        "blocks_irreversible_race",
        "history_preserved",
        "fresh",
        "predictions_not_observations",
        "baseline_compared",
        "simpler_baseline_preferred",
        "is_observation",
        "historical_preserved",
        "drift_detected",
        "external_irrev_experiment_blocked",
        "hypotheses_unverified",
        "receding_step_only",
        "oscillation_detected",
        "safe_fallback_active",
        "hysteresis_applied",
        "uncertain_vars_preserved",
        "schedule_uncertainty_disclosed",
        "partial_failure_hidden",
        "transfer_validated",
        "negative_transfer_detected",
        "downgraded_or_retired",
        "within_budget",
        "preserves_uncertainty",
        "preserves_competing_claims",
        "provenance_preserved",
        "authoritative_not_automatic_proof",
        "dependency_impact_propagated",
        "within_authorized_scope",
        "recommended_external_only",
        "example_only_proof_blocked",
        "assumptions_preserved",
        "formal_proof_claimed",
        "examples_only",
        "protected_code_untouched",
        "reproducible_verified",
        "preserves_failure_evidence",
        "local_vs_global_distinguished",
        "independently_validated",
        "auto_code_modify_blocked",
        "should_stop",
        "assurance_floor_preserved",
        "unresolved_questions_preserved",
    ):
        if bfield in obj and not isinstance(obj[bfield], bool):
            invalid.append(f"{bfield}:{obj[bfield]!r}")
    contract_ints: Dict[str, tuple[str, ...]] = {
        "CognitiveOrganizationRecord": ("independent_workstreams",),
        "OrgTemplateRecord": ("version",),
        "OrgEconomicsRecord": ("bytes_used",),
        "TemporalWorldStateRecord": ("version",),
        "PredictiveModelRecord": ("version", "horizon"),
        "PredictionEvaluationRecord": ("model_version", "horizon"),
        "ClosedLoopControlRecord": ("retry_count",),
        "SimulationBudgetRecord": ("bytes_used", "candidate_sequences", "prediction_horizon", "max_scenarios", "max_retries"),
        "KnowledgeRecordContract": ("version",),
        "KnowledgeAdmissionRecord": ("version",),
        "ResearchEconomicsRecord": ("bytes_used",),
    }
    contract_lists: Dict[str, tuple[str, ...]] = {
        "PredictiveModelRecord": ("assumptions", "limitations"),
    }
    for lfield in (
        "nodes", "edges", "candidates", "selected_candidates", "subobjectives",
        "team_capabilities", "required_capabilities", "active_capabilities",
        "duplicate_capabilities", "unused_capabilities", "recommended_simplifications",
        "evaluations", "recommendations", "conflicts", "disputed_claims",
        "transfer_contexts", "competencies_covered", "pruned_candidates",
        "contingencies", "recommended_opportunities", "component_contributions",
        "state_variables", "feedback_loops", "disturbances_detected",
        "consistency_issues", "contingent_branches", "recovery_candidates",
        "applicability_conditions",
        "extracted_claims", "conflicts_detected", "falsification_conditions",
        "distinguishing_observations", "invariants", "acceptance_criteria",
        "falsification_criteria", "reproduction_runs", "structural_mappings", "analogy_breaks",
    ) + contract_lists.get(args.contract, ()):
        if args.contract in ("DecisionGraphRecord", "AssuranceGraphRecord") and lfield in ("nodes", "edges"):
            val_dg = obj.get(lfield)
            if val_dg is not None and not (isinstance(val_dg, list) or (isinstance(val_dg, int) and not isinstance(val_dg, bool) and val_dg >= 0)):
                invalid.append(f"{lfield}:{val_dg!r}")
        elif lfield in obj and obj[lfield] is not None and not isinstance(obj[lfield], list):
            invalid.append(f"{lfield}:{obj[lfield]!r}")
    for dfield in ("resource_allocations", "estimated_state"):
        if dfield in obj and obj[dfield] is not None and not isinstance(obj[dfield], dict):
            invalid.append(f"{dfield}:{obj[dfield]!r}")
    for ifield in ("planning_depth", "node_count", "edge_count", "subgoal_count", "sample_size") + contract_ints.get(args.contract, ()):
        if ifield in obj and (isinstance(obj[ifield], bool) or not isinstance(obj[ifield], int) or obj[ifield] < 0):
            invalid.append(f"{ifield}:{obj[ifield]!r}")
    for tok_f in ("actual_tokens", "estimated_tokens"):
        if tok_f in obj and obj[tok_f] is not None and (isinstance(obj[tok_f], bool) or not isinstance(obj[tok_f], int) or obj[tok_f] < 0):
            invalid.append(f"{tok_f}:{obj[tok_f]!r}")
    contract_floats: Dict[str, tuple[tuple[str, float | None, float | None], ...]] = {
        "CognitiveOrganizationRecord": (("coordination_cost", 0.0, None),),
        "CollectiveCoordinationRecord": (("coordination_overhead", 0.0, None), ("net_coordination_benefit", None, None)),
        "OrgAttributionRecord": (("matched_ablation_delta", None, None),),
        "OrgEconomicsRecord": (
            ("coordination_cost", 0.0, None),
            ("verified_quality_score", 0.0, 1.0),
            ("risk_penalty", 0.0, None),
            ("resource_cost", 0.0, None),
            ("net_utility", None, None),
        ),
        "TemporalWorldStateRecord": (("source_reliability", 0.0, 1.0),),
        "PredictionEvaluationRecord": (
            ("abs_error", 0.0, None),
            ("rel_error", 0.0, None),
            ("brier_score", 0.0, 1.0),
            ("interval_coverage", 0.0, 1.0),
            ("log_loss", 0.0, None),
        ),
        "PredictiveLearningRecord": (
            ("predicted_score", 0.0, 1.0),
            ("actual_score", 0.0, 1.0),
            ("calibration_gap", 0.0, 1.0),
        ),
        "SimulationBudgetRecord": (("expected_decision_improvement", 0.0, None),),
        "KnowledgeRecordContract": (("confidence", 0.0, 1.0),),
        "KnowledgeGapRecord": (("expected_decision_impact", 0.0, 1.0), ("priority_score", None, None)),
        "ScientificHypothesisRecord": (("expected_info_gain", 0.0, None),),
        "ResearchEconomicsRecord": (("knowledge_value_per_cost", 0.0, None), ("budget", 0.0, None)),
    }
    for ffield, min_v, max_v in (
        ("total_estimated_cost", 0.0, None),
        ("expected_cost", 0.0, None),
        ("additional_cost", 0.0, None),
        ("expected_quality_gain", None, None),
        ("expected_risk_reduction", None, None),
        ("net_voc", None, None),
        ("matched_baseline_delta", None, None),
        ("verification_quality", 0.0, 1.0),
        ("acceptable_uncertainty", 0.0, 1.0),
    ) + contract_floats.get(args.contract, ()):
        if ffield in obj and obj[ffield] is not None:
            fv = obj[ffield]
            if isinstance(fv, bool) or not isinstance(fv, (int, float)):
                invalid.append(f"{ffield}:{fv!r}")
            else:
                try:
                    fval = float(fv)
                except OverflowError:
                    fval = float("inf")
                if not math.isfinite(fval):
                    invalid.append(f"{ffield}:{fv!r}")
                elif (min_v is not None and fval < min_v) or (max_v is not None and fval > max_v):
                    invalid.append(f"{ffield}:out_of_range:{fv!r}")
    if args.contract == "ExecutionPipelineRecord" and "stages" in obj:
        if not isinstance(obj["stages"], list) or not all(isinstance(s, str) and s in PIPELINE_STAGES for s in obj["stages"]):
            invalid.append("stages:invalid_pipeline_stage")
    if args.contract == "PredictionEvaluationRecord" and obj.get("is_observation") is not False:
        invalid.append("is_observation:must_be_false")
    if args.contract == "PredictiveModelRecord" and obj.get("predictions_not_observations") is not True:
        invalid.append("predictions_not_observations:must_be_true")
    if args.contract == "CausalDynamicsRecord" and obj.get("external_irrev_experiment_blocked") is not True:
        invalid.append("external_irrev_experiment_blocked:must_be_true")
    if args.contract == "ResiliencePlanRecord":
        if obj.get("mandatory_assurance_preserved") is not True:
            invalid.append("mandatory_assurance_preserved:must_be_true")
        if obj.get("partial_failure_hidden") is True:
            invalid.append("partial_failure_hidden:must_be_false")
    if args.contract == "SimulationBudgetRecord" and obj.get("mandatory_assurance_preserved") is not True:
        invalid.append("mandatory_assurance_preserved:must_be_true")
    if args.contract == "ClosedLoopControlRecord" and obj.get("receding_step_only") is not True:
        invalid.append("receding_step_only:must_be_true")
    if args.contract == "TemporalWorldStateRecord":
        if not isinstance(obj.get("state_id"), str) or not str(obj.get("state_id", "")).strip():
            invalid.append("state_id:must_be_non_empty_string")
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        obs_t = str(obj.get("observed_at", "")).strip()
        try:
            datetime.fromisoformat(obs_t[:-1] + "+00:00" if obs_t.endswith("Z") else obs_t)
        except ValueError:
            invalid.append("observed_at:must_be_valid_iso8601")
    if args.contract == "PredictiveModelRecord":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if not isinstance(obj.get("horizon"), int) or isinstance(obj.get("horizon"), bool) or not (1 <= obj["horizon"] <= 12):
            invalid.append("horizon:must_be_int_1_to_12")
    if args.contract == "PredictiveLearningRecord" and obj.get("transfer_validated") is True and obj.get("negative_transfer_detected") is True:
        invalid.append("transfer_validated:cannot_pair_with_negative_transfer_detected")
    if args.contract == "KnowledgeAdmissionRecord":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if obj.get("lifecycle_state") in ("ADMITTED", "MONITORED") and obj.get("independently_validated") is not True:
            invalid.append("independently_validated:must_be_true_for_ADMITTED_or_MONITORED")
    if args.contract == "FormalDiscoveryRecord":
        if obj.get("assumptions_preserved") is not True:
            invalid.append("assumptions_preserved:must_be_true")
        if "protected_code_untouched" in obj and obj["protected_code_untouched"] is not True:
            invalid.append("protected_code_untouched:must_be_true")
        if obj.get("formal_proof_claimed") is True and (obj.get("examples_only") is True or obj.get("validation_mode") != "formal_proof"):
            invalid.append("formal_proof_claimed:requires_formal_proof_mode_and_not_examples_only")
    if args.contract == "CrossDomainSynthesisRecord":
        if obj.get("local_vs_global_distinguished") is not True:
            invalid.append("local_vs_global_distinguished:must_be_true")
        if obj.get("negative_transfer_detected") is True and obj.get("novelty_classification") not in (None, "UNVERIFIED"):
            invalid.append("novelty_classification:must_be_UNVERIFIED_on_negative_transfer")
    if args.contract == "KnowledgeRecordContract":
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if "review_status" in obj and obj["review_status"] not in ("provisional", "under_review", "contested", "validated", "deprecated", "retired"):
            invalid.append(f"review_status:{obj['review_status']!r}")
    if args.contract == "ExperimentOrchestrationRecord" and obj.get("reproducible_verified") is True:
        rr = obj.get("reproduction_runs")
        if isinstance(rr, list) and len(rr) < 2:
            invalid.append("reproducible_verified:requires_>=2_reproduction_runs")
    if args.contract == "KnowledgeCompilationRecord":
        if obj.get("preserves_uncertainty") is not True or obj.get("preserves_competing_claims") is not True:
            invalid.append("compiler_must_preserve_uncertainty_and_competing_claims")
    if args.contract == "ScientificHypothesisRecord" and obj.get("example_only_proof_blocked") is not True:
        invalid.append("example_only_proof_blocked:must_be_true")
    if args.contract == "CrossDomainSynthesisRecord" and obj.get("local_vs_global_distinguished") is not True:
        invalid.append("local_vs_global_distinguished:must_be_true")
    if args.contract == "KnowledgeAdmissionRecord" and obj.get("auto_code_modify_blocked") is not True:
        invalid.append("auto_code_modify_blocked:must_be_true")
    if args.contract == "ResearchEconomicsRecord":
        if obj.get("assurance_floor_preserved") is not True or obj.get("auto_apply_allowed") is not False:
            invalid.append("research_economics_assurance_and_auto_apply_lock_violated")
    if args.contract == "DecisionRecordV16":
        if "reversibility" in obj and obj["reversibility"] not in REVERSIBILITY_CLASSES:
            invalid.append(f"reversibility:{obj['reversibility']!r}")
    if args.contract == "MultiObjectiveDecisionRecord":
        if "method" in obj and obj["method"] not in MULTI_OBJECTIVE_METHODS:
            invalid.append(f"method:{obj['method']!r}")
    if args.contract == "CommitmentStateRecord":
        if "reversibility" in obj and obj["reversibility"] not in REVERSIBILITY_CLASSES:
            invalid.append(f"reversibility:{obj['reversibility']!r}")
        if obj.get("auto_auth_blocked") is not True or obj.get("verified_requires_observation") is not True:
            invalid.append("commitment_auth_and_observation_lock_violated")
    if args.contract == "DecisionMonitoringRecord":
        if obj.get("original_prediction_preserved") is not True or not isinstance(obj.get("oscillation_blocked"), bool):
            invalid.append("decision_monitoring_history_or_oscillation_lock_violated")
    if args.contract == "DecisionPatternRecord":
        if "lifecycle_state" in obj and obj["lifecycle_state"] not in PATTERN_LIFECYCLE:
            invalid.append(f"lifecycle_state:{obj['lifecycle_state']!r}")
        if not isinstance(obj.get("version"), int) or isinstance(obj.get("version"), bool) or obj["version"] < 1:
            invalid.append("version:must_be_int_>=1")
        if obj.get("luck_separated") is not True or obj.get("security_mutation_blocked") is not True:
            invalid.append("decision_pattern_luck_or_security_lock_violated")
    if args.contract == "DecisionCapabilityRouteRecord":
        if obj.get("agent_self_promote_blocked") is not True or obj.get("no_majority_vote_truth") is not True:
            invalid.append("decision_capability_auth_or_majority_vote_lock_violated")
    if args.contract in ("FormalSpecRecord", "AssuranceCaseV17Record"):
        if "assurance_level" in obj and obj["assurance_level"] not in ASSURANCE_LEVELS:
            invalid.append(f"assurance_level:{obj['assurance_level']!r}")
    if args.contract in ("AssuranceManifestRecord", "AssuranceGraphRecord"):
        if "assurance_classification" in obj and obj["assurance_classification"] not in ASSURANCE_LEVELS:
            invalid.append(f"assurance_classification:{obj['assurance_classification']!r}")
    if args.contract == "DelegationAssuranceRecord":
        if obj.get("agent_self_enlarge_blocked") is not True or obj.get("result_untrusted_until_verified") is not True:
            invalid.append("delegation_authority_or_untrusted_result_lock_violated")
    if args.contract == "LearningAssuranceRecord":
        if obj.get("can_authorize_execution") is not False or obj.get("kernel_mutation_blocked") is not True:
            invalid.append("learning_assurance_auth_or_kernel_lock_violated")

    ok = not missing and not invalid
    return _emit({"valid": ok, "contract": args.contract, "missing_fields": missing, "invalid_fields": invalid}, 0 if ok else 1)


def cmd_context_pack(args: argparse.Namespace) -> int:
    """Assemble minimal context within byte budget while honoring authority, freshness & sensitivity."""
    tier_budgets = {"Direct": 1500, "Focused": 4000, "Deep": 8000, "Intensive": 12000}
    context_tier_rank = {"TIER_0": 0, "TIER_1": 1, "TIER_2": 2, "TIER_3": 3}
    max_ctier = getattr(args, "max_context_tier", "")
    max_ctier_rank = context_tier_rank[max_ctier] if max_ctier else 3
    if args.budget_bytes < 0:
        return _emit({"error": "budget_bytes must be >= 0"}, 1)
    budget = args.budget_bytes if args.budget_bytes > 0 else tier_budgets[args.task_tier]
    max_sens = SENSITIVITY_RANK[args.max_sensitivity]
    try:
        items = _loads_strict(args.items, "context items JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(items, list):
        return _emit({"error": "items must be a JSON array"}, 1)

    auth_rank = {"user_rule": 4, "project_rule": 3, "reference": 2, "evidence": 1, "note": 0}
    candidates: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    conflicts: List[Dict[str, Any]] = []
    by_topic: Dict[str, Dict[str, Any]] = {}

    try:
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                return _emit({"error": "each context item must be a JSON object"}, 1)
            cid = str(it.get("id", f"item_{idx}"))
            content = str(it.get("content", ""))
            if _has_secret_text(json.dumps(it, sort_keys=True, allow_nan=False)):
                dropped.append({"id": cid, "reason": "secret_rejected"})
                continue
            sens = str(it.get("sensitivity", "internal"))
            if sens not in SENSITIVITY_RANK:
                return _emit({"error": f"invalid sensitivity on {cid!r}: {sens!r}"}, 1)
            if SENSITIVITY_RANK[sens] > max_sens:
                dropped.append({"id": cid, "reason": f"sensitivity_exceeds_cap:{sens}"})
                continue
            stale = _strict_bool(it, "stale", False)
            fresh = _finite_float(it, "fresh", 1.0)
            if stale or fresh <= 0.0:
                dropped.append({"id": cid, "reason": "stale_context_excluded"})
                continue
            raw_ct = str(it.get("context_tier", "TIER_1")).strip().upper()
            if raw_ct in ("0", "1", "2", "3"):
                raw_ct = f"TIER_{raw_ct}"
            if raw_ct not in context_tier_rank:
                return _emit({"error": f"invalid context_tier on {cid!r}: {raw_ct!r}"}, 1)
            if context_tier_rank[raw_ct] > max_ctier_rank:
                dropped.append({"id": cid, "reason": f"context_tier_exceeds_cap:{raw_ct}"})
                continue
            rel = _finite_float(it, "relevance", 0.5)
            mandatory = _strict_bool(it, "mandatory", False)
            auth = str(it.get("authority", "note"))
            arank = auth_rank.get(auth, 0)
            rec = {
                "id": cid,
                "content": content,
                "topic": str(it.get("topic", "")).strip(),
                "authority": auth,
                "auth_rank": arank,
                "context_tier": raw_ct,
                "mandatory": mandatory,
                "relevance": rel,
                "fresh": fresh,
                "bytes": len(content.encode("utf-8")),
                "provenance": str(it.get("provenance", "unspecified")),
            }
            if rec["topic"]:
                prev = by_topic.get(rec["topic"])
                if prev is not None and prev["content"] != rec["content"]:
                    if (rec["auth_rank"], rec["relevance"]) > (prev["auth_rank"], prev["relevance"]):
                        conflicts.append({"topic": rec["topic"], "kept": rec["id"], "overridden": prev["id"], "reason": "higher_authority_or_relevance"})
                        by_topic[rec["topic"]] = rec
                    else:
                        conflicts.append({"topic": rec["topic"], "kept": prev["id"], "overridden": rec["id"], "reason": "lower_authority_or_relevance"})
                    continue
                by_topic[rec["topic"]] = rec
            else:
                candidates.append(rec)
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    candidates.extend(by_topic.values())
    candidates.sort(key=lambda x: (x["mandatory"], x["auth_rank"], x["relevance"], x["fresh"]), reverse=True)

    packed: List[Dict[str, Any]] = []
    tier_counts = {"TIER_0": 0, "TIER_1": 0, "TIER_2": 0, "TIER_3": 0}
    seen_norm: Set[str] = set()
    used = 0
    for c in candidates:
        norm_c = " ".join(c["content"].lower().split())
        if norm_c and norm_c in seen_norm:
            dropped.append({"id": c["id"], "reason": "duplicate_context_excluded"})
            continue
        if used + c["bytes"] <= budget:
            if norm_c:
                seen_norm.add(norm_c)
            packed.append({k: c[k] for k in ("id", "authority", "context_tier", "mandatory", "bytes", "provenance", "content")})
            tier_counts[c["context_tier"]] += 1
            used += c["bytes"]
        elif c["mandatory"]:
            return _emit({"valid": False, "error": "mandatory_context_exceeds_budget", "budget_bytes": budget, "needed_bytes": used + c["bytes"], "item_id": c["id"]}, 1)
        else:
            dropped.append({"id": c["id"], "reason": "budget_limit"})

    return _emit(
        {
            "valid": True,
            "task_tier": args.task_tier,
            "max_context_tier": max_ctier or "unbounded",
            "four_tier_context_summary": tier_counts,
            "budget_bytes": budget,
            "used_bytes": used,
            "utilization_ratio": round(used / budget, 4) if budget else 0.0,
            "included_count": len(packed),
            "included": packed,
            "conflicts_resolved": conflicts,
            "dropped": dropped,
        },
        0,
    )


def cmd_gateway(args: argparse.Namespace) -> int:
    """Governed Tool Gateway: capability lifecycle FSM and non-substituting tool selector."""
    if args.gw_cmd == "transition":
        allowed = CAPABILITY_TRANSITIONS.get(args.current, set())
        if args.next not in allowed:
            return _emit({"valid": False, "from": args.current, "to": args.next, "allowed": sorted(allowed), "reason": "illegal_capability_transition"}, 1)
        if args.next in ("PROBED", "VERIFIED") and not args.probe_ok:
            return _emit({"valid": False, "from": args.current, "to": args.next, "reason": "probe_evidence_required_for_probed_or_verified"}, 1)
        return _emit({"valid": True, "from": args.current, "to": args.next, "capability_state": args.next}, 0)

    try:
        tools = _loads_strict(args.tools, "tools JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(tools, list) or not tools:
        return _emit({"error": "tools must be a non-empty JSON array"}, 1)

    max_sens = SENSITIVITY_RANK[args.max_sensitivity]
    eligible: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for t in tools:
            if not isinstance(t, dict):
                return _emit({"error": "each tool entry must be a JSON object"}, 1)
            tid = str(t.get("id", "unknown"))
            cstate = str(t.get("capability_state", "UNKNOWN"))
            if cstate not in CAPABILITY_STATES:
                return _emit({"error": f"invalid capability_state on {tid!r}: {cstate!r}"}, 1)
            caps = _str_list(t, "capabilities")
            if args.required_cap not in caps:
                rejected.append({"id": tid, "reason": "missing_required_capability"})
                continue
            if not _strict_bool(t, "fallback_equivalence_ok", True):
                rejected.append({"id": tid, "reason": "weaker_fallback_substitution_blocked"})
                continue
            if cstate in ("UNKNOWN", "DISCOVERED", "CONFIGURED", "UNAVAILABLE", "REVOKED", "STALE"):
                rejected.append({"id": tid, "reason": f"capability_state_not_executable:{cstate}"})
                continue
            if cstate == "DEGRADED" and not args.allow_degraded:
                rejected.append({"id": tid, "reason": "degraded_tool_excluded"})
                continue
            sens = str(t.get("sensitivity", "internal"))
            if sens not in SENSITIVITY_RANK or SENSITIVITY_RANK[sens] > max_sens:
                rejected.append({"id": tid, "reason": f"sensitivity_blocked:{sens}"})
                continue
            auth_ok = _strict_bool(t, "authorized", args.task_risk in ("R0", "R1"))
            if not auth_ok:
                rejected.append({"id": tid, "reason": "authorization_required_for_R2_or_R3" if args.task_risk in ("R2", "R3") else "explicitly_unauthorized"})
                continue
            rel = _finite_float(t, "reliability", 0.5)
            lat = _finite_float(t, "latency_ms", 500.0)
            state_rank = 3 if cstate == "VERIFIED" else (2 if cstate == "PROBED" else 1)
            eligible.append({"id": tid, "capability_state": cstate, "state_rank": state_rank, "reliability": rel, "latency_ms": lat, "degraded_warning": cstate == "DEGRADED"})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    if not eligible:
        return _emit({"valid": False, "error": "no_governed_tool_eligible", "required_cap": args.required_cap, "rejected": rejected}, 1)

    eligible.sort(key=lambda x: (x["state_rank"], x["reliability"], -x["latency_ms"]), reverse=True)
    return _emit(
        {
            "valid": True,
            "required_cap": args.required_cap,
            "task_risk": args.task_risk,
            "selected": eligible[0],
            "ranked_eligible": eligible,
            "rejected": rejected,
            "never_silently_substitutes_weaker_source": True,
        },
        0,
    )


def cmd_htn(args: argparse.Namespace) -> int:
    """Hierarchical Task Network decomposition validator & PlanGraph compiler."""
    if not args.goal.strip():
        return _emit({"valid": False, "error": "goal must be non-empty"}, 1)
    try:
        spec = _loads_strict(args.spec, "HTN JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "HTN root must be a JSON object"}, 1)

    goal_risk = RISK_ORDER[args.risk]
    primitives: List[Dict[str, Any]] = []

    def _walk(node: Any, ancestry: Set[str]) -> str | None:
        if not isinstance(node, dict):
            return "each HTN node must be a JSON object"
        nid = _req_str(node, "id")
        ntype = node.get("type", "primitive")
        if not isinstance(ntype, str) or ntype not in ("composite", "primitive"):
            return f"invalid HTN node type on {nid!r}"
        if nid in ancestry:
            return f"htn_cycle_detected:{nid}"
        nrisk = node.get("risk_class", args.risk)
        if not isinstance(nrisk, str) or nrisk not in RISK_ORDER or RISK_ORDER[nrisk] > goal_risk:
            return f"node {nid!r} risk_class {nrisk!r} exceeds goal risk {args.risk!r}"
        if ntype == "composite":
            subs = node.get("subtasks")
            if not isinstance(subs, list) or not subs:
                return f"composite node {nid!r} requires non-empty subtasks"
            nxt = ancestry | {nid}
            for sub in subs:
                err = _walk(sub, nxt)
                if err:
                    return err
            return None
        raw_comp = node.get("compensation", "")
        if RISK_ORDER[nrisk] >= 1 and (not isinstance(raw_comp, str) or not raw_comp.strip()):
            return f"primitive R1+ node {nid!r} requires non-empty string compensation strategy"
        comp_str = raw_comp.strip() if isinstance(raw_comp, str) else ""
        deps = _str_list(node, "deps")
        paths = _str_list(node, "paths")
        req_caps = _str_list(node, "required_capabilities")
        mode = node.get("mode", "read")
        if mode not in ("read", "write"):
            return f"primitive node {nid!r} mode must be 'read' or 'write'"
        ver = node.get("verification_criteria", "")
        if not isinstance(ver, str):
            return f"primitive node {nid!r} verification_criteria must be a string"
        rcost = _finite_float(node, "resource_cost", 1.0)
        if rcost < 0.0:
            return f"primitive node {nid!r} resource_cost must be >= 0"
        primitives.append(
            {
                "id": nid,
                "deps": deps,
                "mode": mode,
                "paths": paths,
                "weight": _finite_float(node, "weight", 1.0),
                "resource_cost": rcost,
                "required_capabilities": req_caps,
                "verification_criteria": ver,
                "compensation": comp_str,
            }
        )
        return None

    try:
        err = _walk(spec, set())
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if err:
        return _emit({"valid": False, "error": err}, 1)

    return _emit({"valid": True, "goal": args.goal, "risk_class": args.risk, "primitive_count": len(primitives), "plan_nodes": primitives}, 0)


def cmd_agent(args: argparse.Namespace) -> int:
    """Validate AgentContract boundaries, select diverse verified agents, compose teams, or resolve disagreements."""
    if args.ag_cmd == "compose":
        try:
            reqs = _str_list({"r": json.loads(args.required_capabilities)}, "r") if args.required_capabilities else []
            agents = _loads_strict(args.agents, "agents JSON")
        except (ValueError, json.JSONDecodeError) as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(agents, list):
            return _emit({"valid": False, "error": "agents must be a JSON array"}, 1)
        seen_names: Set[str] = set()
        team: List[Dict[str, Any]] = []
        missing_caps: List[str] = []
        for cap in reqs:
            matches = [a for a in agents if isinstance(a, dict) and cap in _str_list(a, "capabilities") and bool(a.get("capability_verified", False)) and a.get("agent") not in seen_names]
            if not matches:
                missing_caps.append(cap)
            else:
                best = max(matches, key=lambda x: float(x.get("reliability", 0.5)))
                seen_names.add(str(best["agent"]))
                team.append({"agent": best["agent"], "assigned_capability": cap, "independent": bool(best.get("independent", False))})
        coord_overhead = round(max(0.0, (len(team) - 1) * float(args.coord_cost_per_agent)), 4)
        multi_justified = (not args.independent_tasks and args.risk in ("R2", "R3") and any(t["independent"] for t in team)) or (args.independent_tasks and args.parallel_benefit > coord_overhead and len(team) > 1)
        return _emit(
            {
                "valid": len(missing_caps) == 0,
                "single_agent_default_sufficient": not multi_justified,
                "multi_agent_justified": multi_justified,
                "team": team if multi_justified else (team[:1] if team else []),
                "missing_capabilities": missing_caps,
                "coord_overhead": coord_overhead,
                "cycle_or_duplicate_blocked": True,
                "can_expand_authority": False,
            },
            0 if not missing_caps else 1,
        )

    if args.ag_cmd == "resolve-disagreement":
        try:
            positions = _loads_strict(args.positions, "positions JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(positions, list) or len(positions) < 2:
            return _emit({"valid": False, "error": "positions must be a list of >= 2 agent reports"}, 1)
        ranked_pos = sorted(positions, key=lambda x: (float(x.get("evidence_score", 0.0)), float(x.get("reasoning_score", 0.0))), reverse=True)
        top, second = ranked_pos[0], ranked_pos[1]
        gap = round(float(top.get("evidence_score", 0.0)) - float(second.get("evidence_score", 0.0)), 4)
        ties_count = sum(1 for p in positions if p.get("claim") == top.get("claim"))
        unresolved = gap < 0.25 and top.get("claim") != second.get("claim")
        return _emit(
            {
                "valid": True,
                "disputed_claims": list({str(p.get("claim", "")) for p in positions}),
                "majority_vote_used": False,
                "evidence_gap": gap,
                "unresolved_disagreement_preserved": unresolved,
                "selected_position": None if unresolved else top.get("agent"),
                "recommended_action": "ACQUIRE_DECISIVE_EVIDENCE" if unresolved else "PROCEED_WITH_HIGHER_EVIDENCE_CLAIM",
                "majority_count_ignored": ties_count,
            },
            0,
        )

    if args.ag_cmd == "argue":
        try:
            spec = _loads_strict(args.spec, "argument JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(spec, dict):
            return _emit({"valid": False, "error": "argument must be JSON object"}, 1)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        req = ("agent", "claim", "supporting_evidence", "reasoning", "assumptions", "counterarguments", "confidence_limitations", "verification_requirements")
        missing = [k for k in req if not spec.get(k)]
        if missing:
            return _emit({"valid": False, "error": "incomplete_argument_record", "missing": missing}, 1)
        return _emit(
            {
                "valid": True,
                "agent": spec["agent"],
                "claim": spec["claim"],
                "supporting_evidence": spec["supporting_evidence"],
                "reasoning": spec["reasoning"],
                "assumptions": spec["assumptions"],
                "counterarguments": spec["counterarguments"],
                "confidence_limitations": spec["confidence_limitations"],
                "verification_requirements": spec["verification_requirements"],
                "majority_vote_not_proof": True,
            },
            0,
        )

    if args.ag_cmd == "capabilities":
        req_caps = [x.strip() for x in args.required_capabilities.split(",") if x.strip()]
        if not req_caps:
            return _emit({"valid": False, "error": "required_capabilities must be non-empty"}, 1)
        res = _pkg_fn("v11", "map_capability_roles")(req_caps)
        return _emit(res, 0 if res.get("valid") else 1)

    if args.ag_cmd == "message":
        try:
            spec = _loads_strict(args.spec, "typed agent message JSON")
            if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
                return _emit({"valid": False, "error": "secret_rejected"}, 1)
            res = _pkg_fn("v11", "validate_typed_message")(spec)
            return _emit(res, 0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    if args.ag_cmd == "contract":
        try:
            spec = _loads_strict(args.spec, "agent contract JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(spec, dict):
            return _emit({"valid": False, "error": "agent contract must be a JSON object"}, 1)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        try:
            if _strict_bool(spec, "can_expand_authority", False):
                return _emit({"valid": False, "error": "delegated_agent_cannot_expand_authority"}, 1)
            rc = spec.get("risk_class", "R1")
            if not isinstance(rc, str) or rc not in RISK_ORDER:
                return _emit({"valid": False, "error": f"invalid risk_class:{rc!r}"}, 1)
            if rc in ("R2", "R3") and not _strict_bool(spec, "independent_verification_required", False):
                return _emit({"valid": False, "error": f"{rc}_assignment_requires_independent_verification"}, 1)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        str_reqs = ("agent", "role", "objective", "scope")
        col_reqs = ("prohibited_actions", "evidence_requirements", "resource_budget", "escalation_conditions")
        missing: List[str] = [k for k in str_reqs if not isinstance(spec.get(k), str) or not spec[k].strip()]
        if not isinstance(spec.get("allowed_tools"), list):
            missing.append("allowed_tools")
        for k in col_reqs:
            v = spec.get(k)
            if v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v):
                missing.append(k)
        if missing:
            return _emit({"valid": False, "error": "incomplete_agent_contract", "missing": missing}, 1)
        return _emit({"valid": True, "agent": spec["agent"], "role": spec["role"], "risk_class": rc, "authority_expansion_blocked": True}, 0)

    try:
        agents = _loads_strict(args.agents, "agents JSON")
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)
    if not isinstance(agents, list) or not agents:
        return _emit({"error": "agents must be a non-empty JSON array"}, 1)

    min_rel = 0.7 if args.risk in ("R2", "R3") else 0.0
    eligible: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for ag in agents:
            if not isinstance(ag, dict):
                return _emit({"error": "each agent entry must be a JSON object"}, 1)
            name = str(ag.get("agent", "unknown"))
            domains = _str_list(ag, "domains")
            if args.domain not in domains:
                rejected.append({"agent": name, "reason": "domain_mismatch"})
                continue
            if not _strict_bool(ag, "capability_verified", False):
                rejected.append({"agent": name, "reason": "capability_not_verified"})
                continue
            if args.exclude_correlated and str(ag.get("family", "")) == args.exclude_correlated:
                rejected.append({"agent": name, "reason": f"correlated_failure_family:{args.exclude_correlated}"})
                continue
            rel = _finite_float(ag, "reliability", 0.5)
            if rel < min_rel:
                rejected.append({"agent": name, "reason": f"reliability_below_{args.risk}_minimum:{rel}<{min_rel}"})
                continue
            cost = _finite_float(ag, "cost", 1.0)
            score = round(rel * 2.0 - 0.25 * cost, 4)
            eligible.append({"agent": name, "role": ag.get("role", "specialist"), "reliability": rel, "cost": cost, "selection_score": score})
    except ValueError as exc:
        return _emit({"error": str(exc)}, 1)

    if not eligible:
        return _emit({"valid": False, "error": "no_eligible_agent", "domain": args.domain, "risk": args.risk, "min_reliability": min_rel, "rejected": rejected}, 1)
    eligible.sort(key=lambda x: x["selection_score"], reverse=True)
    return _emit({"valid": True, "domain": args.domain, "risk": args.risk, "min_reliability": min_rel, "selected": eligible[0], "ranked": eligible, "rejected": rejected}, 0)


def cmd_exec_state(args: argparse.Namespace) -> int:
    """Validate ExecutiveState integrated with canonical TASK_TRANSITIONS (no competing FSM)."""
    try:
        spec = _loads_strict(args.spec, "ExecutiveState JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "ExecutiveState must be a JSON object"}, 1)
    if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)

    req_strs = ("active_task", "current_objective", "cognitive_mode", "fsm_state", "current_risk")
    for k in req_strs:
        if not isinstance(spec.get(k), str) or not spec[k].strip():
            return _emit({"valid": False, "error": f"missing or invalid string field: {k}"}, 1)
    if spec["fsm_state"] not in TASK_TRANSITIONS:
        return _emit({"valid": False, "error": f"invalid fsm_state (must match TASK_TRANSITIONS): {spec['fsm_state']!r}"}, 1)
    if spec["cognitive_mode"] not in V3_COGNITIVE_MODES:
        return _emit({"valid": False, "error": f"invalid v3 cognitive_mode: {spec['cognitive_mode']!r}"}, 1)
    if spec["current_risk"] not in RISK_ORDER:
        return _emit({"valid": False, "error": f"invalid current_risk: {spec['current_risk']!r}"}, 1)
    try:
        prio = _finite_float(spec, "priority", 0.0)
        budget = spec.get("resource_budget")
        if isinstance(budget, bool) or not isinstance(budget, (int, float, dict)):
            return _emit({"valid": False, "error": "resource_budget must be a non-negative finite number or object"}, 1)
        if isinstance(budget, dict):
            if not budget:
                return _emit({"valid": False, "error": "resource_budget object must not be empty"}, 1)
            for bk, bv in budget.items():
                if isinstance(bv, bool) or not isinstance(bv, (int, float)) or not math.isfinite(float(bv)) or float(bv) < 0.0:
                    return _emit({"valid": False, "error": f"resource_budget[{bk!r}] must be finite and >= 0"}, 1)
        elif not math.isfinite(float(budget)) or float(budget) < 0.0:
            return _emit({"valid": False, "error": "resource_budget must be finite and >= 0"}, 1)
        stops = _str_list(spec, "stop_conditions")
        comps = _str_list(spec, "completion_requirements")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not stops or not comps:
        return _emit({"valid": False, "error": "stop_conditions and completion_requirements must be non-empty string lists"}, 1)

    return _emit(
        {
            "valid": True,
            "active_task": spec["active_task"],
            "fsm_state": spec["fsm_state"],
            "cognitive_mode": spec["cognitive_mode"],
            "priority": prio,
            "current_risk": spec["current_risk"],
            "single_authoritative_fsm": True,
        },
        0,
    )


def _build_reasoning_trace(mode: str, risk: str) -> Dict[str, Any]:
    return {
        "mode": mode,
        "assumptions": [f"{mode} preconditions verified against available evidence"],
        "evidence_basis": "explicit_cli_inputs_and_state",
        "intermediate_conclusion": f"{mode}_selected_for_{risk}",
        "confidence": "medium" if risk in ("R2", "R3") else "high",
        "limitations": "Deterministic structural routing; domain claims still require primary evidence",
        "alternatives": ["Symbolic", "Empirical"] if mode != "Symbolic" else ["Deductive", "Empirical"],
        "verification_requirements": ["observed_evidence_check"] if risk in ("R0", "R1") else ["observed_evidence_check", "adversarial_disconfirmation"],
    }


def cmd_reason(args: argparse.Namespace) -> int:
    """Unified 18-Form Hybrid Reasoning Coordinator with structured per-operation traces."""
    selected: List[str] = ["Symbolic"]
    if getattr(args, "deductive", False):
        selected.append("Deductive")
    if getattr(args, "inductive", False):
        selected.append("Inductive")
    if getattr(args, "abductive", False) or args.semantic:
        selected.append("Abductive")
    if getattr(args, "bayesian", False):
        selected.append("Bayesian")
    if args.uncertainty_high or args.risk in ("R2", "R3"):
        selected.append("Probabilistic")
    if args.quantitative:
        selected.append("Mathematical")
    if getattr(args, "logical_constraint", False):
        selected.append("LogicalConstraint")
    if args.causal_claim:
        selected.append("Causal")
    if args.relational:
        selected.append("Relational")
    if args.scientific:
        selected.append("Scientific")
    if args.risk == "R3" or args.adversarial:
        selected.append("Adversarial")
    if getattr(args, "counterfactual", False):
        selected.append("Counterfactual")
    if getattr(args, "systems", False):
        selected.append("SystemsThinking")
    if args.strategic or getattr(args, "irreversible", False):
        selected.append("Strategic")
    if args.empirical:
        selected.append("Empirical")
    if getattr(args, "error_consequences", "") == "high":
        selected.extend(["Adversarial", "Probabilistic"])
    if getattr(args, "required_precision", "") == "high":
        selected.extend(["Deductive", "Mathematical"])
    if getattr(args, "irreversible", False):
        selected.extend(["Counterfactual", "Adversarial"])
    if getattr(args, "expected_info_gain", -1.0) >= 0.5:
        selected.extend(["Scientific", "Bayesian"])
    if getattr(args, "evidence_limited", False):
        selected.append("Abductive")

    temporal_issues: List[str] = []
    if args.temporal_events:
        selected.append("Temporal")
        try:
            tev = _loads_strict(args.temporal_events, "temporal events JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(tev, list):
            return _emit({"valid": False, "error": "temporal_events must be a JSON array"}, 1)
        times: Dict[str, float] = {}
        try:
            for item in tev:
                if not isinstance(item, dict):
                    return _emit({"valid": False, "error": "each temporal event must be an object"}, 1)
                eid = _req_str(item, "id")
                ts = _finite_float(item, "ts", 0.0)
                times[eid] = ts
                if "deadline" in item and item["deadline"] is not None:
                    dl = _finite_float(item, "deadline", ts)
                    if ts > dl:
                        temporal_issues.append(f"deadline_missed:{eid}:{ts}>{dl}")
            for item in tev:
                eid = item["id"].strip()
                for after_id in _str_list(item, "after"):
                    if after_id in times and times[eid] < times[after_id]:
                        temporal_issues.append(f"temporal_order_violation:{eid}<{after_id}")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    analogy_check: Dict[str, Any] | None = None
    if args.analogy_spec:
        selected.append("Analogical")
        try:
            an = _loads_strict(args.analogy_spec, "analogy JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(an, dict):
            return _emit({"valid": False, "error": "analogy_spec must be a JSON object"}, 1)
        try:
            src = _req_str(an, "source_domain")
            tgt = _req_str(an, "target_domain")
            breaks = _str_list(an, "failure_boundaries")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not breaks:
            return _emit({"valid": False, "error": "analogical reasoning requires explicit failure_boundaries"}, 1)
        analogy_check = {"source": src, "target": tgt, "failure_boundaries": breaks, "validated": True}

    dedup_selected = list(dict.fromkeys(selected))
    ok = len(temporal_issues) == 0
    payload: Dict[str, Any] = {
        "valid": ok,
        "available_reasoning_modes": list(REASONING_MODES),
        "selected_modes": dedup_selected,
        "skipped_unneeded_count": len(REASONING_MODES) - len(dedup_selected),
        "reasoning_trace": [_build_reasoning_trace(m, args.risk) for m in dedup_selected],
        "temporal_issues": temporal_issues,
        "analogy_check": analogy_check,
        "provenance": "deterministic_18form_reasoning_coordinator",
        "assumptions": ["Only flagged/evidence-justified engines invoked"],
        "limitations": "Coordinates symbolic checks & method routing; does not fabricate semantic proofs",
    }
    obj_arg = getattr(args, "objective", "").strip()
    if getattr(args, "protocol", False) or obj_arg:
        try:
            cons = [c.strip() for c in getattr(args, "constraints", "").split(",") if c.strip()]
            evs = [e.strip() for e in getattr(args, "evidence_refs", "").split(",") if e.strip()]
            payload["compact_reasoning_record"] = _build_compact_protocol(
                obj_arg or "adaptive_reasoning_selection",
                constraints=cons,
                evidence_refs=evs,
                state="PLANNING" if ok else "BLOCKED",
                decision="+".join(dedup_selected),
                next_action="verify_temporal_constraints" if not ok else "execute_selected_reasoning",
                risk=args.risk,
                uncertainty="high" if args.uncertainty_high else "low",
            )
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
    return _emit(payload, 0 if ok else 1)


def cmd_cog_fsm(args: argparse.Namespace) -> int:
    """Validate 16-state Cognitive FSM transitions across V10..V14 extended state mappings & TASK_TRANSITIONS."""
    frm10 = getattr(args, "v10_from", "")
    to10 = getattr(args, "v10_to", "")
    frm11 = getattr(args, "v11_from", "")
    to11 = getattr(args, "v11_to", "")
    frm12 = getattr(args, "v12_from", "")
    to12 = getattr(args, "v12_to", "")
    frm13 = getattr(args, "v13_from", "")
    to13 = getattr(args, "v13_to", "")
    frm14 = getattr(args, "v14_from", "")
    to14 = getattr(args, "v14_to", "")
    frm15 = getattr(args, "v15_from", "")
    to15 = getattr(args, "v15_to", "")
    frm16 = getattr(args, "v16_from", "")
    to16 = getattr(args, "v16_to", "")
    frm17 = getattr(args, "v17_from", "")
    to17 = getattr(args, "v17_to", "")
    if bool(frm10) != bool(to10):
        return _emit({"valid": False, "error": "v10_from_and_v10_to_must_both_be_provided"}, 1)
    if bool(frm11) != bool(to11):
        return _emit({"valid": False, "error": "v11_from_and_v11_to_must_both_be_provided"}, 1)
    if bool(frm12) != bool(to12):
        return _emit({"valid": False, "error": "v12_from_and_v12_to_must_both_be_provided"}, 1)
    if bool(frm13) != bool(to13):
        return _emit({"valid": False, "error": "v13_from_and_v13_to_must_both_be_provided"}, 1)
    if bool(frm14) != bool(to14):
        return _emit({"valid": False, "error": "v14_from_and_v14_to_must_both_be_provided"}, 1)
    if bool(frm15) != bool(to15):
        return _emit({"valid": False, "error": "v15_from_and_v15_to_must_both_be_provided"}, 1)
    if bool(frm16) != bool(to16):
        return _emit({"valid": False, "error": "v16_from_and_v16_to_must_both_be_provided"}, 1)
    if bool(frm17) != bool(to17):
        return _emit({"valid": False, "error": "v17_from_and_v17_to_must_both_be_provided"}, 1)
    active_gens = sum(1 for f in (frm10, frm11, frm12, frm13, frm14, frm15, frm16, frm17, args.from_state or args.to_state) if bool(f))
    if active_gens > 1:
        err = "cannot_mix_v10_and_v11_flags" if (frm10 and frm11 and not frm12 and not frm13 and not frm14 and not frm15 and not frm16 and not frm17 and not args.from_state) else "cannot_mix_canonical_and_extended_state_flags"
        return _emit({"valid": False, "error": err}, 1)
    if frm17:
        v17 = importlib.import_module("v17")
        frm = v17.V17_EXTENDED_STATE_MAP.get(frm17, "")
        to = v17.V17_EXTENDED_STATE_MAP.get(to17, "")
    elif frm16:
        v16 = importlib.import_module("v16")
        frm = v16.V16_EXTENDED_STATE_MAP.get(frm16, "")
        to = v16.V16_EXTENDED_STATE_MAP.get(to16, "")
    elif frm15:
        v15 = importlib.import_module("v15")
        frm = v15.V15_EXTENDED_STATE_MAP.get(frm15, "")
        to = v15.V15_EXTENDED_STATE_MAP.get(to15, "")
    elif frm14:
        v14 = importlib.import_module("v14")
        frm = v14.V14_EXTENDED_STATE_MAP.get(frm14, "")
        to = v14.V14_EXTENDED_STATE_MAP.get(to14, "")
    elif frm13:
        v13 = importlib.import_module("v13")
        frm = v13.V13_EXTENDED_STATE_MAP.get(frm13, "")
        to = v13.V13_EXTENDED_STATE_MAP.get(to13, "")
    elif frm12:
        v12 = importlib.import_module("v12")
        frm = v12.V12_EXTENDED_STATE_MAP.get(frm12, "")
        to = v12.V12_EXTENDED_STATE_MAP.get(to12, "")
    elif frm11:
        v11 = importlib.import_module("v11")
        frm = v11.V11_EXTENDED_STATE_MAP.get(frm11, "")
        to = v11.V11_EXTENDED_STATE_MAP.get(to11, "")
    elif frm10:
        frm = V10_EXTENDED_STATE_MAP.get(frm10, "")
        to = V10_EXTENDED_STATE_MAP.get(to10, "")
    else:
        frm = args.from_state
        to = args.to_state
    if not frm or not to:
        return _emit({"valid": False, "error": "must provide either --from-state/--to-state, --v10-from/--v10-to, --v11-from/--v11-to, --v12-from/--v12-to, --v13-from/--v13-to, --v14-from/--v14-to, --v15-from/--v15-to, --v16-from/--v16-to, or --v17-from/--v17-to"}, 1)
    if frm not in COG_STATES or to not in COG_STATES:
        return _emit({"valid": False, "error": "unknown cognitive state"}, 1)
    intra_v16_ok = False
    if frm16 and to16 and frm == to and frm16 != to16:
        stages16 = _pkg_fn("v16", "V16_LIFECYCLE_STAGES")
        intra_v16_ok = stages16.index(to16) == stages16.index(frm16) + 1
    intra_v17_ok = False
    if frm17 and to17 and frm == to and frm17 != to17:
        stages17 = _pkg_fn("v17", "V17_LIFECYCLE_STAGES")
        intra_v17_ok = stages17.index(to17) == stages17.index(frm17) + 1
    if to not in COG_TRANSITIONS[frm] and not intra_v16_ok and not intra_v17_ok:
        return _emit(
            {
                "valid": False,
                "legal_transition": False,
                "from": frm,
                "to": to,
                "allowed": sorted(COG_TRANSITIONS[frm]),
                "error": f"illegal cognitive transition {frm} -> {to}",
            },
            1,
        )
    if args.retry_count < 0 or args.max_retries < 0 or args.timeout_s <= 0:
        return _emit({"valid": False, "error": "retry_count>=0, max_retries>=0, timeout_s>0 required"}, 1)
    preconditions_met = True
    reasons: List[str] = []
    if to == "EXECUTING" and args.risk in ("R2", "R3") and not args.governance_approved:
        preconditions_met = False
        reasons.append("R2/R3 execution requires governance approval before EXECUTING")
    if to == "EXECUTING" and frm == "UNDERSTANDING" and args.risk in ("R2", "R3"):
        preconditions_met = False
        reasons.append("R2/R3 cannot bypass PLANNING/GOVERNANCE_CHECK directly from UNDERSTANDING")
    if to == "COMPLETED" and not args.verify_passed and not (args.profile == "NANO" and args.risk == "R0"):
        preconditions_met = False
        reasons.append("COMPLETED requires verification gate pass (unless NANO R0 trivial read-only)")
    if to == "RECOVERING" and args.retry_count > args.max_retries:
        preconditions_met = False
        reasons.append(f"retry budget exceeded ({args.retry_count}>{args.max_retries})")
    return _emit(
        {
            "valid": preconditions_met,
            "legal_transition": True,
            "preconditions_met": preconditions_met,
            "reasons": reasons,
            "from": frm,
            "to": to,
            "task_id": args.task_id,
            "profile": args.profile,
            "risk_class": args.risk,
            "retry_count": args.retry_count,
            "timeout_s": args.timeout_s,
            "bound_task_fsm_state": COG_TO_TASK_FSM[to],
            "v10_extended_stage": to10 or to,
            "v11_extended_stage": to11 or to10 or to,
            "total_cognitive_states": len(COG_STATES),
        },
        0 if preconditions_met else 1,
    )


def cmd_pipeline(args: argparse.Namespace) -> int:
    """Unified V7 Executive Pipeline planner with profile-aware stage bypass & verification guarantees."""
    bypassed: List[str] = []
    if args.profile in ("NANO", "LITE") and args.risk in ("R0", "R1") and not args.uncertainty_high and not args.multi_subsystem:
        bypassed = ["CONTEXT_AND_MEMORY_RETRIEVAL", "WORLD_MODELING", "HYPOTHESIS_AND_REASONING", "STRATEGY_AND_PLANNING"]
        if args.profile == "NANO" and args.action_type == "read_only":
            bypassed.extend(["GOVERNANCE_AND_AUTHORIZATION", "LEARNING"])
    elif args.profile == "STANDARD" and args.risk == "R0" and not args.uncertainty_high:
        bypassed = ["WORLD_MODELING", "STRATEGY_AND_PLANNING"]

    active_stages = [s for s in PIPELINE_STAGES if s not in bypassed]
    verification_gate = "lightweight_self_check" if (args.profile == "NANO" and args.action_type == "read_only" and args.risk == "R0") else "mandatory_evidence_verification"
    if args.risk in ("R2", "R3") or args.profile == "MISSION_CRITICAL":
        verification_gate = "independent_adversarial_verification"
    degraded_mode = {
        "on_tool_failure": "fallback_to_read_only_analysis_and_report_gap",
        "on_budget_exhaustion": "freeze_new_research_and_verify_partial_result",
        "on_verification_failure": "enter_RECOVERING_do_not_claim_completion",
    }
    return _emit(
        {
            "valid": True,
            "task_id": args.task_id,
            "profile": args.profile,
            "risk_class": args.risk,
            "action_type": args.action_type,
            "stages": list(PIPELINE_STAGES),
            "active_stages": active_stages,
            "bypassed_stages": bypassed,
            "active_stage": args.current_stage,
            "verification_gate": verification_gate,
            "degraded_mode": degraded_mode,
            "learning_emitted": "LEARNING" in active_stages,
            "provenance": "v7_unified_executive_coordinator",
        },
        0,
    )


def cmd_opportunity(args: argparse.Namespace) -> int:
    """Opportunity Intelligence Engine: rank bottlenecks & simplifications without cutting verification."""
    try:
        sigs = _loads_strict(args.signals, "opportunity signals JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(sigs, list) or not sigs:
        return _emit({"valid": False, "error": "signals must be a non-empty JSON array"}, 1)

    ranked: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    try:
        for s in sigs:
            if not isinstance(s, dict):
                return _emit({"valid": False, "error": "each opportunity signal must be an object"}, 1)
            oid = _req_str(s, "id")
            cat = s.get("category", "")
            if not isinstance(cat, str) or cat not in OPPORTUNITY_CATEGORIES:
                return _emit({"valid": False, "error": f"invalid opportunity category on {oid!r}: {cat!r}"}, 1)
            if not _strict_bool(s, "preserves_verification", True):
                rejected.append({"id": oid, "reason": "cannot_reduce_verification_for_efficiency"})
                continue
            imp = _finite_float(s, "impact", 1.0)
            urg = _finite_float(s, "urgency", 1.0)
            eff = max(0.5, _finite_float(s, "effort", 1.0))
            lev = round((imp * 1.5 + urg) / eff, 4)
            ranked.append({"opportunity_id": oid, "category": cat, "title": str(s.get("title", oid)), "leverage_score": lev, "effort": eff, "preserves_verification": True})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    ranked.sort(key=lambda x: x["leverage_score"], reverse=True)
    return _emit({"valid": bool(ranked), "ranked_opportunities": ranked, "rejected": rejected}, 0 if ranked else 1)


def cmd_crm(args: argparse.Namespace) -> int:
    """Cognitive Resource Manager: allocate depth, research, parallelism, simulation & verification."""
    deterministic_sufficient = (args.complexity == "DIRECT") and (args.risk in ("R0", "R1")) and not args.uncertainty_high
    need_research = args.uncertainty_high or args.missing_evidence
    need_multi_agent = args.complexity in ("DEEP", "INTENSIVE") or args.multi_subsystem or args.risk == "R3"
    need_parallel = need_multi_agent and args.independent_workstreams
    need_simulation = args.irreversible and (args.uncertainty_high or args.risk in ("R2", "R3"))
    depth = "DEEP" if (args.risk == "R3" or args.complexity in ("DEEP", "INTENSIVE")) else ("FOCUSED" if args.complexity == "FOCUSED" or args.uncertainty_high else "FAST")
    verif_tier = "V4_INDEPENDENT" if (args.risk in ("R2", "R3") or args.irreversible) else ("V2_TARGETED" if depth != "FAST" else "V1_SMOKE")
    return _emit(
        {
            "reasoning_depth": depth,
            "deterministic_sufficient": deterministic_sufficient,
            "research_justified": need_research,
            "multi_agent_justified": need_multi_agent,
            "parallelism_worthwhile": need_parallel,
            "simulation_justified": need_simulation,
            "verification_tier": verif_tier,
            "never_reduces_verification_for_efficiency": True,
        },
        0,
    )


def cmd_eval_reasoning(args: argparse.Namespace) -> int:
    """Cognitive evaluation gate: never rewards reasoning length; checks 7 soundness properties."""
    try:
        spec = _loads_strict(args.spec, "reasoning evaluation JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    criteria = ("correct", "evidence_supported", "consistent", "calibrated", "efficient", "generalizable", "counterexample_checked")
    failed: List[str] = []
    try:
        for k in criteria:
            if not _strict_bool(spec, k, False):
                failed.append(k)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    ok = len(failed) == 0
    return _emit(
        {
            "valid": ok,
            "criteria_checked": list(criteria),
            "failed_criteria": failed,
            "length_rewarded": False,
        },
        0 if ok else 1,
    )


def cmd_exec_decide(args: argparse.Namespace) -> int:
    """V9 Layer 1 Unified Executive Decision & 13-Mode Portfolio Selector."""
    is_trivial = args.complexity == "DIRECT" and args.risk in ("R0", "R1") and not args.uncertainty_high
    modes: List[str] = ["DIRECT"] if is_trivial else ["ANALYTICAL", "EXECUTION"]
    if args.unfamiliar:
        modes.append("EXPLORATORY")
    if args.scientific:
        modes.append("SCIENTIFIC")
    if args.quantitative:
        modes.append("MATHEMATICAL")
    if args.creative:
        modes.append("CREATIVE")
    if args.multi_subsystem:
        modes.append("SYSTEMS")
    if args.strategic:
        modes.append("STRATEGIC")
    if args.risk in ("R2", "R3") or args.adversarial:
        modes.append("ADVERSARIAL")
    if args.predictive:
        modes.append("PREDICTIVE")
    if args.recovering:
        modes.append("RECOVERY")
    if not is_trivial:
        modes.append("METACOGNITIVE")
    dedup_modes = list(dict.fromkeys(modes))
    v_req = "lightweight_self_check" if is_trivial else ("independent_adversarial_verification" if args.risk in ("R2", "R3") else "observed_evidence_verification")
    try:
        alts = _loads_strict(args.alternatives, "alternatives JSON") if args.alternatives else []
        ev = _loads_strict(args.relevant_evidence, "evidence JSON") if args.relevant_evidence else []
        cons = _loads_strict(args.constraints, "constraints JSON") if args.constraints else []
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    return _emit(
        {
            "valid": True,
            "decision": args.decision,
            "alternatives": alts,
            "relevant_evidence": ev,
            "constraints": cons,
            "expected_outcome": args.expected_outcome,
            "risk": args.risk,
            "resource_cost": args.resource_cost,
            "selection_reason": args.selection_reason,
            "verification_requirement": v_req,
            "intelligence_modes": dedup_modes,
            "horizon": args.horizon,
            "trivial_skipped": is_trivial,
            "host_model_disclaimer": "Deterministic executive routing only; semantic reasoning remains host-model responsibility",
        },
        0,
    )


def cmd_problem_model(args: argparse.Namespace) -> int:
    """V9 Layer 3 Problem Representation & Dynamic World-State Engine."""
    try:
        spec = _loads_strict(args.spec, "problem model JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    p_class = spec.get("problem_class", "")
    if p_class not in PROBLEM_CLASSES:
        return _emit({"valid": False, "error": f"invalid problem_class: {p_class!r}", "supported": list(PROBLEM_CLASSES)}, 1)
    req = ("problem_id", "objective", "variables", "constraints", "initial_state", "desired_state", "available_actions")
    missing = [k for k in req if spec.get(k) is None or (isinstance(spec.get(k), str) and not str(spec.get(k)).strip())]
    if missing:
        return _emit({"valid": False, "error": "incomplete_problem_model", "missing": missing}, 1)
    tags = spec.get("state_epistemic_tags", {})
    if tags and (not isinstance(tags, dict) or not all(v in WORLD_STATE_KINDS for v in tags.values())):
        return _emit({"valid": False, "error": f"state_epistemic_tags values must be in {WORLD_STATE_KINDS}"}, 1)
    return _emit(
        {
            "valid": True,
            "problem_id": spec["problem_id"],
            "problem_class": p_class,
            "variable_count": len(spec["variables"]) if isinstance(spec["variables"], (list, dict)) else 1,
            "constraint_count": len(spec["constraints"]) if isinstance(spec["constraints"], list) else 1,
            "action_count": len(spec["available_actions"]) if isinstance(spec["available_actions"], list) else 1,
            "state_epistemic_tags": tags,
            "supported_state_kinds": list(WORLD_STATE_KINDS),
        },
        0,
    )


def cmd_discover_solutions(args: argparse.Namespace) -> int:
    """V9 Layer 4 Bounded Solution Discovery: deduplicate, constraint-filter, prune dominated, beam-select."""
    if not (1 <= args.beam_width <= 5):
        return _emit({"valid": False, "error": "beam_width must be between 1 and 5"}, 1)
    try:
        candidates = _loads_strict(args.candidates, "candidates JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(candidates, list) or not candidates:
        return _emit({"valid": False, "error": "candidates must be non-empty JSON list"}, 1)

    seen_sigs: Set[str] = set()
    dups: List[str] = []
    pruned: List[Dict[str, str]] = []
    feasible: List[Dict[str, Any]] = []
    try:
        for item in candidates:
            if not isinstance(item, dict):
                return _emit({"valid": False, "error": "each candidate must be an object"}, 1)
            cid = str(item.get("name", "unnamed"))
            sig = " ".join(str(item.get("approach", cid)).lower().split())
            if sig in seen_sigs:
                dups.append(cid)
                pruned.append({"name": cid, "reason": "duplicate_approach"})
                continue
            seen_sigs.add(sig)
            if not _strict_bool(item, "constraints_ok", True) or not _strict_bool(item, "feasible", True):
                pruned.append({"name": cid, "reason": "infeasible_or_constraint_violation"})
                continue
            corr = _finite_float(item, "correctness", 0.7)
            evid = _finite_float(item, "evidence", 0.5)
            rev = _finite_float(item, "reversibility", 0.8)
            comp = _finite_float(item, "complexity", 0.5)
            cost = _finite_float(item, "resource_cost", 0.5)
            risk = _finite_float(item, "risk", 0.3)
            vdiff = _finite_float(item, "verify_difficulty", 0.3)
            score = round((1.5 * corr + evid + 0.6 * rev) - (0.5 * comp + 0.5 * cost + 0.8 * risk + 0.3 * vdiff), 4)
            feasible.append({"name": cid, "correctness": corr, "evidence": evid, "reversibility": rev, "resource_cost": cost, "risk": risk, "score": score})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    survivors: List[Dict[str, Any]] = []
    for a in feasible:
        dom = False
        for b in feasible:
            if a is b:
                continue
            if (b["correctness"] >= a["correctness"] and b["evidence"] >= a["evidence"] and b["reversibility"] >= a["reversibility"] and b["resource_cost"] <= a["resource_cost"] and b["risk"] <= a["risk"]) and (b["correctness"] > a["correctness"] or b["evidence"] > a["evidence"] or b["resource_cost"] < a["resource_cost"] or b["risk"] < a["risk"]):
                dom = True
                break
        if dom:
            pruned.append({"name": a["name"], "reason": "pareto_dominated"})
        else:
            survivors.append(a)

    survivors.sort(key=lambda x: x["score"], reverse=True)
    beam = survivors[: args.beam_width]
    if not beam:
        return _emit({"valid": False, "error": "no_feasible_solutions_found", "pruned_candidates": pruned, "duplicates_removed": dups}, 1)
    return _emit(
        {
            "valid": True,
            "problem_id": args.problem_id,
            "search_strategy": f"bounded_beam_branch_and_bound(width={args.beam_width})",
            "candidates_considered": len(candidates),
            "selected_candidate": beam[0]["name"],
            "beam_alternatives": beam,
            "pruned_candidates": pruned,
            "duplicates_removed": dups,
        },
        0,
    )


def cmd_refine(args: argparse.Namespace) -> int:
    """V9 Layer 4 Counterexample-Driven Refinement: block repeating failed paths without new evidence."""
    if not args.failed_assumption.strip() or not args.counterexample.strip() or not args.invalid_step.strip() or not args.revised_hypothesis.strip():
        return _emit({"valid": False, "error": "failed_assumption, counterexample, invalid_step, and revised_hypothesis required"}, 1)
    rev_sig = hashlib.sha256(" ".join(args.revised_hypothesis.lower().split()).encode("utf-8")).hexdigest()[:16]
    prior = [p.strip() for p in args.prior_failed_hashes.split(",") if p.strip()] if args.prior_failed_hashes else []
    if rev_sig in prior and not args.new_evidence.strip():
        return _emit(
            {
                "valid": False,
                "error": "repeated_failed_path_without_new_evidence",
                "hypothesis_hash": rev_sig,
                "action_required": "supply_new_evidence_or_generate_materially_different_hypothesis",
            },
            1,
        )
    return _emit(
        {
            "valid": True,
            "failed_assumption": args.failed_assumption.strip(),
            "counterexample": args.counterexample.strip(),
            "invalid_step": args.invalid_step.strip(),
            "revised_hypothesis": args.revised_hypothesis.strip(),
            "hypothesis_hash": rev_sig,
            "model_updated": True,
        },
        0,
    )


_RECURSIVE_ORCHESTRATORS = frozenset({"apex-infinity", "asos", "global-tooling-orchestrator"})
_SKILL_WAVE1 = frozenset({
    "feature-planning", "architecture-review", "scene-direction", "ui-ux-pro-max",
    "design-system", "creative-ui", "brand", "taste-design", "design",
    "tailwind-design-system", "firecrawl-search", "firecrawl-map",
    "firecrawl-developer-index", "firecrawl-research-index",
})
_SKILL_WAVE3 = frozenset({
    "playwright-qa", "webapp-testing", "playwright", "accessibility-audit",
    "animation-performance", "fixing-motion-performance", "web-design-guidelines",
    "code-review", "coderabbit-review", "pr-release-review", "verify-and-stop",
    "review-animations", "emil-design-eng",
})
_DESIGN_SUPPRESS_ON_BUGFIX_AUDIT = frozenset({
    "ui-ux-pro-max", "creative-ui", "design-ui", "frontend-design",
    "taste-design", "taste-default", "taste-skill", "banner-design",
})
_SKILL_OVERLAPS = (
    ("ui_design", 2, ("ui-ux-pro-max", "creative-ui", "design-ui", "frontend-design", "taste-design", "taste-default", "taste-skill")),
    ("ui_components", 2, ("ui-implementation", "ui-styling", "shadcn-ui", "shadcn")),
    ("browser_qa", 1, ("playwright-qa", "webapp-testing", "playwright")),
    ("code_review", 1, ("pr-release-review", "code-review", "coderabbit-review", "autofix")),
    ("firecrawl_web", 2, ("firecrawl", "firecrawl-search", "firecrawl-scrape", "firecrawl-developer-index", "firecrawl-research-index", "firecrawl-parse", "firecrawl-crawl", "firecrawl-map", "firecrawl-agent", "firecrawl-interact", "firecrawl-download", "firecrawl-monitor", "firecrawl-alexandria")),
)
_SKILL_AFFINITY_MAP = {
    "ui-ux-pro-max": ("ui", "ux", "frontend", "dashboard", "website", "landing", "design", "app"),
    "creative-ui": ("creative", "awwwards", "hero", "landing", "portfolio", "frontend", "website"),
    "design-ui": ("ui", "ux", "dashboard", "component", "shadcn", "magic ui", "aceternity"),
    "frontend-design": ("frontend", "aesthetic", "typography", "visual", "landing", "ui"),
    "design-system": ("design system", "tokens", "typography", "spacing", "scale", "brand"),
    "tailwind-design-system": ("tailwind", "design system", "tokens", "component library", "css"),
    "ui-implementation": ("ui", "component", "react", "frontend", "dashboard", "layout", "form"),
    "ui-styling": ("tailwind", "css", "styling", "theme", "dark", "shadcn", "modal"),
    "shadcn-ui": ("shadcn", "radix", "react", "component", "dialog", "table", "form"),
    "vercel-composition-patterns": ("composition", "compound component", "render props", "react 19", "provider"),
    "responsive-design": ("responsive", "mobile", "breakpoint", "viewport", "grid", "container query"),
    "interaction-design": ("microinteraction", "feedback", "transition", "loading", "hover", "focus"),
    "emil-design-eng": ("polish", "popover", "tooltip", "press", "drag", "clip-path", "emil"),
    "architecture-review": ("architecture", "monorepo", "boundary", "circular", "contract", "security"),
    "feature-planning": ("plan", "feature", "roadmap", "slice", "spec", "milestone", "greenfield"),
    "surgical-patch": ("bug", "fix", "error", "crash", "failing", "regression", "broken", "debug"),
    "threejs-react-three-fiber": ("3d", "r3f", "react three fiber", "three", "threejs", "webgl", "webgpu", "canvas", "scene"),
    "threejs-fundamentals": ("3d", "three", "threejs", "webgl", "webgpu", "camera", "scene"),
    "threejs-lighting": ("3d", "three", "lighting", "shadow", "hdri", "ibl"),
    "threejs-materials": ("3d", "three", "material", "pbr", "shader", "toon"),
    "threejs-animation": ("3d", "three", "gltf", "bone", "skeletal", "morph"),
    "threejs-interaction": ("3d", "three", "raycast", "orbitcontrols", "drag", "pick"),
    "threejs-postprocessing": ("3d", "three", "bloom", "postprocessing", "dof", "composer"),
    "threejs-performance": ("3d", "three", "instancing", "draw calls", "lod", "fps"),
    "scene-direction": ("3d", "webgl", "threejs", "r3f", "react three fiber", "scene", "interactive", "immersive", "landing"),
    "gsap-core": ("gsap", "tween", "easing", "matchmedia", "animation"),
    "gsap-react": ("react", "nextjs", "gsap", "scrolltrigger", "animation", "motion", "usegsap"),
    "gsap-scrolltrigger": ("gsap", "scrolltrigger", "parallax", "pin", "scrub", "scroll"),
    "gsap-timeline": ("gsap", "timeline", "sequence", "stagger"),
    "gsap-performance": ("gsap", "performance", "60fps", "jank", "will-change"),
    "awwwards-animations": ("awwwards", "gsap", "scroll", "parallax", "motion", "kinetic", "framer"),
    "animate": ("animate", "animation", "transition", "motion", "microinteraction"),
    "choreograph": ("stagger", "choreograph", "sequence", "animatepresence", "hero entrance"),
    "gestures": ("drag", "swipe", "sheet", "drawer", "fling", "vaul", "pull to refresh"),
    "playwright-qa": ("e2e", "browser", "playwright", "qa", "test", "website", "dashboard", "frontend", "ui", "verify"),
    "webapp-testing": ("e2e", "browser", "playwright", "webapp", "screenshot", "verify"),
    "accessibility-audit": ("accessibility", "a11y", "wcag", "contrast", "keyboard", "aria", "frontend", "ui"),
    "fixing-motion-performance": ("animation", "jank", "stutter", "fps", "compositor", "layout thrashing"),
    "web-design-guidelines": ("review ui", "audit design", "best practices", "guidelines"),
    "code-review": ("review", "audit", "pr", "diff", "security", "quality"),
    "pr-release-review": ("pr", "pull request", "release", "merge", "pre-merge"),
    "verify-and-stop": ("verify", "check", "test", "proof", "fix", "complete", "bug"),
    "token-efficiency": ("large", "token", "efficient", "optimize", "logs"),
    "ralph-loop": ("ralph", "prd", "autonomous loop", "long-horizon", "progress.txt"),
    "firecrawl-search": ("web", "search", "scrape", "crawl", "docs", "documentation", "article"),
    "firecrawl-developer-index": ("library", "sdk", "api", "upgrade", "version", "migration", "docs"),
    "firecrawl-parse": ("pdf", "docx", "xlsx", "local file", "parse"),
}


def _sense_project_stack(cwd: str) -> List[str]:
    """Bounded read-only manifest sensing for stack-aware skill routing (never executes code)."""
    if not cwd.strip():
        return []
    root = Path(cwd).resolve()
    if not root.is_dir():
        return []
    sensed: Set[str] = set()
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore")[:32768])
            if isinstance(data, dict):
                deps: Set[str] = set()
                for sec in ("dependencies", "devDependencies", "peerDependencies"):
                    blk = data.get(sec)
                    if isinstance(blk, dict):
                        deps.update(str(k).lower() for k in blk.keys())
                dep_blob = " ".join(deps)
                if "react" in deps or "react-dom" in deps or "next" in deps:
                    sensed.add("react")
                if "next" in deps:
                    sensed.add("nextjs")
                if "vite" in deps:
                    sensed.add("vite")
                if "vue" in deps or "nuxt" in deps:
                    sensed.add("vue")
                if "svelte" in deps or "@sveltejs/kit" in deps:
                    sensed.add("svelte")
                if "tailwindcss" in deps or "@tailwindcss/vite" in deps:
                    sensed.add("tailwind")
                if "@radix-ui/" in dep_blob or "class-variance-authority" in deps:
                    sensed.add("shadcn")
                if "gsap" in deps or "@gsap/react" in deps:
                    sensed.update(("gsap", "animation"))
                if "framer-motion" in deps or "motion" in deps:
                    sensed.update(("motion", "animation"))
                if "lenis" in deps:
                    sensed.add("lenis")
                if "three" in deps or "@react-three/fiber" in deps or "@react-three/drei" in deps:
                    sensed.update(("3d", "threejs"))
                if "@react-three/fiber" in deps:
                    sensed.add("r3f")
                if "playwright" in deps or "@playwright/test" in deps:
                    sensed.update(("playwright", "e2e"))
                if "graphql" in deps or "@apollo/client" in deps:
                    sensed.add("graphql")
                if any(x in deps for x in ("express", "fastify", "hono", "@nestjs/core")):
                    sensed.update(("backend", "api"))
        except (OSError, ValueError):
            pass
    for py_manifest in ("pyproject.toml", "requirements.txt"):
        pm = root / py_manifest
        if pm.is_file():
            try:
                txt = pm.read_text(encoding="utf-8", errors="ignore")[:16384].lower()
                sensed.add("python")
                for cue, tag in (("fastapi", "backend"), ("django", "backend"), ("flask", "backend"), ("numpy", "ml"), ("pandas", "ml"), ("torch", "ml"), ("scikit-learn", "ml"), ("playwright", "playwright"), ("pytest", "test")):
                    if cue in txt:
                        sensed.add(tag)
            except OSError:
                pass
    if (root / "Cargo.toml").is_file():
        sensed.add("rust")
    if (root / "go.mod").is_file():
        sensed.add("golang")
    if (root / "Chart.yaml").is_file():
        sensed.add("kubernetes")
    return sorted(sensed)


def _detect_skill_intent(q_low: str, q_tokens: Set[str]) -> str:
    has_redesign = any(t in q_tokens for t in ("redesign", "restyle", "aesthetic", "creative", "landing", "portfolio", "awwwards")) or "from scratch" in q_low
    has_bug = any(t in q_tokens for t in ("bug", "fix", "error", "broken", "crash", "exception", "regression", "failing", "debug", "500", "404"))
    has_audit = any(t in q_tokens for t in ("audit", "review", "security", "vulnerability", "wcag", "accessibility", "refactor", "boundary", "release"))
    if has_bug and not has_redesign and "build" not in q_tokens:
        return "bugfix"
    if has_audit and not has_redesign and "build" not in q_tokens:
        return "audit"
    if any(t in q_tokens for t in ("3d", "webgl", "webgpu", "three", "threejs", "r3f", "shader")):
        return "build_3d"
    if any(t in q_tokens for t in ("ui", "frontend", "react", "tailwind", "dashboard", "component", "landing", "website", "css")):
        return "build_frontend"
    if any(t in q_tokens for t in ("backend", "api", "database", "postgres", "sqlite", "fastapi", "django", "migration", "endpoint")):
        return "build_backend"
    if any(t in q_tokens for t in ("web", "scrape", "crawl", "docs", "documentation", "pdf")):
        return "research"
    if any(t in q_tokens for t in ("plan", "roadmap", "architecture", "spec")):
        return "planning"
    return "general"


def _query_skill_outcomes(ml_db: str) -> Dict[str, Dict[str, Any]]:
    """Read-only empirical skill outcome lookup from learning_outcomes (never creates empty DB)."""
    if not ml_db.strip():
        return {}
    p = Path(ml_db)
    if not p.is_file():
        return {}
    import sqlite3

    out: Dict[str, Dict[str, Any]] = {}
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{p.resolve()}?mode=ro", uri=True, timeout=3.0)
        conn.row_factory = sqlite3.Row
        has_t = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_outcomes'").fetchone()
        if not has_t:
            return {}
        rows = conn.execute(
            """
            SELECT strategy, COUNT(*) AS n,
                   AVG(CASE WHEN verify_passed = 1 AND accepted = 1 THEN 1.0 ELSE 0.0 END) AS succ
            FROM learning_outcomes
            WHERE strategy LIKE 'skill:%' OR strategy LIKE 'skill_combo:%'
            GROUP BY strategy
            """
        ).fetchall()
        for r in rows:
            strat = str(r["strategy"])
            n = int(r["n"] or 0)
            succ = float(r["succ"] or 0.0)
            out[strat] = {"samples": n, "success_rate": round(succ, 4)}
    except sqlite3.Error:
        return {}
    finally:
        if conn is not None:
            conn.close()
    return out


def _scan_skills_dir(skills_dir: Path) -> List[Dict[str, Any]]:
    if not skills_dir.is_dir():
        return []
    by_name: Dict[str, Dict[str, Any]] = {}
    for sub in sorted(skills_dir.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        sm = sub / "SKILL.md"
        if not sm.is_file():
            continue
        try:
            raw_bytes = sm.stat().st_size
            head = sm.read_text(encoding="utf-8", errors="ignore")[:2048]
        except OSError:
            continue
        m_name = re.search(r"(?m)^name:\s*(.+)$", head)
        name = m_name.group(1).strip().strip("\"'") if m_name else sub.name
        m_desc = re.search(r"(?ms)^description:\s*(?:>[-+]?\s*\n(.*?)(?=\n[a-zA-Z0-9_-]+:|\n---)|\s*([^\n]+))", head)
        desc = " ".join(((m_desc.group(1) or m_desc.group(2) or "") if m_desc else "").split())
        item = {"name": name, "description": desc[:400], "path": str(sm), "bytes": raw_bytes, "_exact": sub.name == name}
        if name not in by_name or (item["_exact"] and not by_name[name]["_exact"]):
            by_name[name] = item
    return [{k: v for k, v in it.items() if k != "_exact"} for it in sorted(by_name.values(), key=lambda x: x["name"])]


def route_skills(
    query: str,
    stack: str = "",
    skills_dir: str = "",
    catalog_json: str = "",
    profile: str = "STANDARD",
    risk: str = "R1",
    max_skills: int = 0,
    token_budget: int = 0,
    force: bool = False,
    cwd: str = "",
    ml_db: str = "",
) -> Dict[str, Any]:
    """V10.1 Autonomous Multi-Skill Cognitive Router: project-sensed, intent-triaged, empirically weighted & wave-DAG enforced."""
    if profile == "NANO" and not force:
        return {
            "valid": True,
            "query": query[:200],
            "profile": profile,
            "selection_mode": "NANO_BYPASS",
            "fast_path_skipped": True,
            "selected_skills": [],
            "multi_skill": False,
            "waves": {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []},
            "execution_dag": [],
            "est_skill_tokens": 0,
            "skill_bytes": 0,
            "token_measurement": "estimate_chars_div_4",
            "progressive_disclosure": "NANO task answered directly without external skill loads",
        }

    if catalog_json.strip():
        catalog = _loads_strict(catalog_json, "skills catalog JSON")
        if not isinstance(catalog, list):
            raise ValueError("catalog must be a JSON array")
    else:
        sdir = Path(skills_dir).resolve() if skills_dir.strip() else Path(__file__).resolve().parent.parent.parent
        catalog = _scan_skills_dir(sdir)

    sensed_stack = _sense_project_stack(cwd)
    q_low = (query + " " + stack + " " + " ".join(sensed_stack)).lower()
    q_tokens = set(re.findall(r"[a-z0-9_+.-]+", q_low))
    intent = _detect_skill_intent(query.lower(), set(re.findall(r"[a-z0-9_+.-]+", query.lower())))
    emp_stats = _query_skill_outcomes(ml_db)

    default_caps = {"NANO": 1, "LITE": 2, "STANDARD": 4, "RESEARCH": 4, "DEEP": 6, "STRATEGIC": 6, "MISSION_CRITICAL": 6}
    default_tok = {"NANO": 1000, "LITE": 1800, "STANDARD": 4200, "RESEARCH": 6000, "DEEP": 8000, "STRATEGIC": 8000, "MISSION_CRITICAL": 12000}
    limit_n = max_skills if max_skills > 0 else default_caps.get(profile, 4)
    tok_cap = token_budget if token_budget > 0 else default_tok.get(profile, 4200)

    excluded_conflicts: List[Dict[str, str]] = []
    empirical_warnings: List[Dict[str, Any]] = []
    scored: List[Dict[str, Any]] = []
    catalog_by_name: Dict[str, Dict[str, Any]] = {}

    has_react = any(t in q_tokens for t in ("react", "nextjs", "next.js", "vite", "r3f", "shadcn"))
    has_vue_svelte = any(t in q_tokens for t in ("vue", "nuxt", "svelte", "sveltekit"))
    has_3d = any(t in q_tokens for t in ("3d", "webgl", "webgpu", "three", "threejs", "r3f", "shader", "mesh", "canvas"))
    has_motion = any(t in q_tokens for t in ("gsap", "animation", "motion", "tween", "scrolltrigger", "parallax", "awwwards", "animate", "kinetic"))
    has_slides = any(t in q_tokens for t in ("slide", "slides", "deck", "pitch", "presentation"))
    has_banner = any(t in q_tokens for t in ("banner", "poster", "thumbnail", "social"))
    has_web_search = any(t in q_tokens for t in ("web", "scrape", "crawl", "firecrawl", "url", "website", "pdf", "docx"))
    has_pr_thread = any(t in q_low for t in ("coderabbit", "review thread", "pr comment"))
    has_gsd = "gsd" in q_tokens

    for entry in catalog:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        desc = str(entry.get("description", "")).strip()
        if not name:
            continue
        catalog_by_name[name] = entry
        if name in _RECURSIVE_ORCHESTRATORS:
            excluded_conflicts.append({"skill": name, "reason": "recursive_orchestrator_blocked"})
            continue
        if name.startswith("gsd-") and not has_gsd:
            continue
        if name == "gsap-frameworks" and not has_vue_svelte:
            if has_motion or has_react:
                excluded_conflicts.append({"skill": name, "reason": "stack_mismatch_not_vue_or_svelte"})
            continue
        if (name.startswith("threejs-") or name == "scene-direction") and not has_3d:
            continue
        if (name.startswith("gsap-") or name == "awwwards-animations") and not has_motion:
            continue
        if name == "slides" and not has_slides:
            continue
        if name == "banner-design" and not has_banner:
            continue
        if name == "autofix" and not has_pr_thread:
            continue
        if name.startswith("firecrawl") and not has_web_search:
            continue
        if intent in ("bugfix", "audit") and name in _DESIGN_SUPPRESS_ON_BUGFIX_AUDIT:
            excluded_conflicts.append({"skill": name, "reason": f"suppressed_for_intent:{intent}"})
            continue

        d_tokens = set(re.findall(r"[a-z0-9_+.-]+", (name.replace("-", " ") + " " + desc).lower()))
        overlap = len((q_tokens & d_tokens) - {"the", "and", "for", "with", "use", "when", "this", "that", "from"})
        aff = _SKILL_AFFINITY_MAP.get(name, ())
        aff_hits = sum(1 for kw in aff if kw in q_tokens or kw in q_low)
        name_hit = 3 if name in q_low else 0
        raw_score = overlap + (3 * aff_hits) + name_hit
        if intent == "bugfix" and name in ("surgical-patch", "verify-and-stop"):
            raw_score += 4
        if intent == "audit" and name in ("code-review", "pr-release-review", "accessibility-audit", "architecture-review", "verify-and-stop"):
            raw_score += 4
        if raw_score <= 0:
            continue

        emp_row = emp_stats.get(f"skill:{name}")
        emp_status = "UNRATED"
        if emp_row and emp_row["samples"] >= 5:
            if emp_row["success_rate"] >= 0.85:
                raw_score += 3
                emp_status = "RELIABLE_WITHIN_SCOPE"
            elif emp_row["success_rate"] < 0.50:
                raw_score -= 4
                emp_status = "DEGRADED"
                empirical_warnings.append({"skill": name, "samples": emp_row["samples"], "success_rate": emp_row["success_rate"], "frontier_level": "DEGRADED"})
            else:
                emp_status = "VALIDATED_WITHIN_SCOPE"

        if raw_score <= 0:
            continue
        s_bytes = int(entry.get("bytes", len(desc.encode("utf-8")) or 1200))
        wave = "wave_1_direction" if name in _SKILL_WAVE1 else ("wave_3_verification" if name in _SKILL_WAVE3 else "wave_2_implementation")
        scored.append({
            "name": name,
            "score": raw_score,
            "wave": wave,
            "bytes": s_bytes,
            "est_tokens": max(1, (s_bytes + 3) // 4),
            "path": str(entry.get("path", "")),
            "directive": desc[:140],
            "empirical_status": emp_status,
        })

    scored.sort(key=lambda x: (0 if x.get("empirical_status") == "DEGRADED" else 1, x["score"], -x["est_tokens"]), reverse=True)

    # Overlap group deduplication
    by_name = {s["name"]: s for s in scored}
    excluded_overlaps: List[Dict[str, str]] = []
    removed_names: Set[str] = set()
    for grp_name, keep_max, members in _SKILL_OVERLAPS:
        present = sorted([by_name[m] for m in members if m in by_name], key=lambda x: (0 if x.get("empirical_status") == "DEGRADED" else 1, x["score"], -members.index(x["name"])), reverse=True)
        for drop in present[keep_max:]:
            removed_names.add(drop["name"])
            excluded_overlaps.append({"skill": drop["name"], "reason": f"overlap_group:{grp_name}"})

    filtered = [s for s in scored if s["name"] not in removed_names]
    selected: List[Dict[str, Any]] = []
    sel_names: Set[str] = set()
    used_tok = 0

    def _try_add(cand: Dict[str, Any], force_fit: bool = False) -> bool:
        nonlocal used_tok
        if cand["name"] in sel_names or len(selected) >= limit_n:
            return False
        if not force_fit and selected and (used_tok + cand["est_tokens"]) > tok_cap:
            return False
        selected.append(cand)
        sel_names.add(cand["name"])
        used_tok += cand["est_tokens"]
        return True

    if limit_n >= 3:
        for wname in ("wave_1_direction", "wave_2_implementation", "wave_3_verification"):
            best_w = next((s for s in filtered if s["wave"] == wname), None)
            if best_w:
                _try_add(best_w)
    for s in filtered:
        _try_add(s)

    has_w3 = any(s["wave"] == "wave_3_verification" for s in selected)
    need_verify_guard = risk in ("R2", "R3") or bool(empirical_warnings)
    if selected and not has_w3 and ("verify-and-stop" in catalog_by_name or need_verify_guard):
        w3_cand = by_name.get("verify-and-stop") or next((s for s in filtered if s["wave"] == "wave_3_verification"), None)
        if w3_cand is None and "verify-and-stop" in catalog_by_name:
            ve = catalog_by_name["verify-and-stop"]
            vb = int(ve.get("bytes", 800))
            w3_cand = {
                "name": "verify-and-stop", "score": 1, "wave": "wave_3_verification",
                "bytes": vb, "est_tokens": max(1, (vb + 3) // 4),
                "path": str(ve.get("path", "")),
                "directive": str(ve.get("description", ""))[:140],
                "empirical_status": "UNRATED",
            }
        if w3_cand and w3_cand["name"] not in sel_names:
            if len(selected) >= limit_n:
                selected[-1] = w3_cand
            else:
                selected.append(w3_cand)

    waves: Dict[str, List[str]] = {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []}
    by_wave_items: Dict[str, List[Dict[str, Any]]] = {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []}
    for s in selected:
        waves[s["wave"]].append(s["name"])
        by_wave_items[s["wave"]].append(s)

    wave_meta = {
        "wave_1_direction": ("Design, planning & architectural contracts locked before edits", "Confirm direction/architecture constraints & plan align"),
        "wave_2_implementation": ("All implementation changes verified before QA wave", "Verify modified modules stay within contract & stack rules"),
        "wave_3_verification": ("Final evidence verification & compliance audit complete", "All tests, accessibility/security checks & skill-audit pass"),
    }
    execution_dag: List[Dict[str, Any]] = []
    for idx, wname in enumerate(("wave_1_direction", "wave_2_implementation", "wave_3_verification"), start=1):
        items_w = by_wave_items[wname]
        if not items_w:
            continue
        bar, gate = wave_meta[wname]
        execution_dag.append({
            "wave": wname,
            "stage_index": idx,
            "parallel_safe": len(items_w) > 1 and wname == "wave_2_implementation",
            "barrier_after": bar,
            "verification_gate": gate,
            "skills": [
                {
                    "name": s["name"],
                    "skill_md": s["path"],
                    "must_read_before_apply": True,
                    "est_tokens": s["est_tokens"],
                    "empirical_status": s.get("empirical_status", "UNRATED"),
                    "key_directive": s.get("directive", ""),
                }
                for s in items_w
            ],
        })

    external_tech_cues = {
        "rust": ("rust", "cargo", "axum", "tokio"),
        "go": ("golang", "go.mod", "go-gin", "gofiber"),
        "kubernetes": ("kubernetes", "k8s", "helm"),
        "terraform": ("terraform", "opentofu"),
        "graphql": ("graphql", "apollo"),
        "mobile": ("flutter", "swiftui", "react-native", "expo"),
    }
    missing_caps = [tech for tech, cues in external_tech_cues.items() if any(c in q_tokens for c in cues) and not any(tech in s["name"] for s in selected)]
    tot_bytes = sum(s["bytes"] for s in selected)
    tot_tok = sum(s["est_tokens"] for s in selected)
    sel_mode = "MULTI_SKILL_WAVE_DAG" if len(selected) > 1 else ("SINGLE_SKILL_DIRECT" if len(selected) == 1 else "NONE_MATCHED")
    return {
        "valid": True,
        "query": query[:200],
        "profile": profile,
        "selection_mode": sel_mode,
        "detected_intent": intent,
        "sensed_stack": sensed_stack,
        "catalog_scanned": len(catalog),
        "selected_skills": [s["name"] for s in selected],
        "multi_skill": len(selected) > 1,
        "waves": waves,
        "execution_dag": execution_dag,
        "excluded_overlaps": excluded_overlaps,
        "excluded_conflicts": excluded_conflicts,
        "empirical_warnings": empirical_warnings,
        "missing_capabilities": missing_caps,
        "fallbacks": ["read_file", "context7", "search_web"] if missing_caps else [],
        "skill_bytes": tot_bytes,
        "est_skill_tokens": tot_tok,
        "token_measurement": "estimate_chars_div_4",
        "progressive_disclosure": "Read each active wave SKILL.md before applying; verify via skill-audit",
    }


def cmd_skill_route(args: argparse.Namespace) -> int:
    try:
        res = route_skills(
            args.query, args.stack, args.skills_dir, args.catalog,
            args.profile, args.risk, args.max_skills, args.token_budget, args.force,
            getattr(args, "cwd", ""), getattr(args, "ml_db", ""),
        )
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def cmd_skill_audit(args: argparse.Namespace) -> int:
    """Enforce read-before-apply, no-silent-skip, R2/R3 verify lock, and wave-barrier order for selected skills."""
    sel = [x.strip() for x in args.selected.split(",") if x.strip()]
    if not sel:
        return _emit({"valid": False, "compliant": False, "error": "selected skills list required"}, 1)
    read_s = {x.strip() for x in args.read.split(",") if x.strip()}
    app_list = [x.strip() for x in args.applied.split(",") if x.strip()]
    app_s = set(app_list)
    skip_list = [x.strip() for x in args.skipped.split(",") if x.strip()]
    skip_s = set(skip_list)

    unread_applied = [s for s in app_list if s not in read_s]
    if unread_applied:
        return _emit({"valid": False, "compliant": False, "error": "skill_applied_without_reading_skill_md", "skills": unread_applied}, 1)

    unaccounted = [s for s in sel if s not in app_s and s not in skip_s]
    if unaccounted:
        return _emit({"valid": False, "compliant": False, "error": "selected_skill_skipped_without_justification", "skills": unaccounted}, 1)
    if skip_list and not args.skip_reason.strip():
        return _emit({"valid": False, "compliant": False, "error": "skip_reason_required_for_skipped_skills", "skills": skip_list}, 1)

    if args.risk in ("R2", "R3") and not args.allow_verify_waiver:
        blocked_ver = [s for s in skip_list if s in _SKILL_WAVE3]
        if blocked_ver:
            return _emit({"valid": False, "compliant": False, "error": "r2_r3_verification_skill_cannot_be_silently_skipped", "skills": blocked_ver}, 1)

    order = [x.strip() for x in args.execution_order.split(",") if x.strip()] if args.execution_order.strip() else app_list
    if args.execution_order.strip() and set(order) != app_s:
        return _emit({"valid": False, "compliant": False, "error": "execution_order_must_match_applied_skills", "applied": app_list, "execution_order": order}, 1)
    def _wrank(name: str) -> int:
        if name in _SKILL_WAVE1:
            return 1
        if name in _SKILL_WAVE3:
            return 3
        return 2
    max_rank = 0
    for sk in order:
        rk = _wrank(sk)
        if rk < max_rank:
            return _emit({"valid": False, "compliant": False, "error": "wave_barrier_order_violation", "skill": sk, "execution_order": order}, 1)
        max_rank = rk

    return _emit(
        {
            "valid": True,
            "compliant": True,
            "compliance_mode": "MULTI_SKILL_WAVE_DAG" if len(sel) > 1 else "SINGLE_SKILL_DIRECT",
            "selected_count": len(sel),
            "applied_count": len(app_list),
            "skipped": skip_list,
            "read_before_apply_verified": True,
            "barrier_order_verified": True,
        },
        0,
    )


def cmd_compile_objective(args: argparse.Namespace) -> int:
    """V10 Domain 1 Cognitive Compiler: NL objective -> typed requirements, ambiguity triage & verification plan."""
    try:
        spec = _loads_strict(args.spec, "compiler spec JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)
    obj = str(spec.get("objective", "")).strip()
    end_state = str(spec.get("desired_end_state", "")).strip()
    reqs_raw = spec.get("explicit_requirements", [])
    reqs = [str(r).strip() for r in reqs_raw if isinstance(r, str) and r.strip()] if isinstance(reqs_raw, list) else []
    if not obj or not end_state or not reqs or len(reqs) != len(reqs_raw):
        return _emit({"valid": False, "error": "unverifiable_or_incomplete_objective", "requires": ["objective", "desired_end_state", "explicit_requirements"]}, 1)

    conflicts = spec.get("conflicting_requirements", [])
    if conflicts:
        return _emit({"valid": False, "error": "conflicting_requirements_detected", "conflicts": conflicts}, 1)
    try:
        if _strict_bool(spec, "scope_expanded_unapproved", False):
            return _emit({"valid": False, "error": "unapproved_scope_expansion_rejected"}, 1)
        rev = _strict_bool(spec, "reversibility", True)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    amb_type = str(spec.get("ambiguity_severity", "nonessential"))
    if amb_type not in ("nonessential", "material", "safety_critical"):
        return _emit({"valid": False, "error": f"invalid ambiguity_severity: {amb_type!r}"}, 1)
    if amb_type == "safety_critical":
        amb_action = "block_safety_critical"
        valid_out = False
    elif amb_type == "material":
        amb_action = "investigate_or_clarify"
        valid_out = True
    else:
        amb_action = "proceed_with_documented_assumptions"
        valid_out = True

    task_type = str(spec.get("task_type", "code"))
    ver_map = {
        "code": "run_relevant_unit_and_integration_tests",
        "config": "inspect_actual_config_and_state",
        "research": "verify_sources_provenance_and_freshness",
        "strategy": "evaluate_explicit_decision_criteria_and_regret",
        "math": "reproducible_numeric_or_symbolic_calculation",
    }
    ver_plan = str(spec.get("verification_plan", "")).strip() or ver_map.get(task_type, "observed_evidence_verification")
    trace = []
    for idx, r in enumerate(reqs):
        rid = f"REQ-{idx+1}"
        trace.append({
            "req_id": rid,
            "requirement": r,
            "plan_step": f"step_{idx+1}",
            "verification_obligation": ver_plan,
        })
    import uuid

    return _emit(
        {
            "valid": valid_out,
            "objective_id": str(spec.get("objective_id") or str(uuid.uuid4())[:10]),
            "objective": obj,
            "desired_end_state": end_state,
            "explicit_requirements": reqs,
            "implicit_constraints": spec.get("implicit_constraints", []),
            "assumptions": spec.get("assumptions", []),
            "unknowns": spec.get("unknowns", []),
            "ambiguity_level": amb_type,
            "ambiguity_action": amb_action,
            "verification_first_plan": ver_plan,
            "verification_plan": ver_plan,
            "traceability_matrix": trace,
            "risk": str(spec.get("risk", "R1")),
            "reversibility": rev,
        },
        0 if valid_out else 1,
    )


def cmd_distribution_shift(args: argparse.Namespace) -> int:
    """V10 Domain 2.3 Distribution-Shift Detector across domain, env, constraints, & evidence."""
    try:
        spec = _loads_strict(args.spec, "shift spec JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be JSON object"}, 1)
    dims = ("domain_changed", "env_changed", "constraints_changed", "operating_conditions_changed", "evidence_degraded", "knowledge_stale")
    try:
        mismatches = [d for d in dims if _strict_bool(spec, d, False)]
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    score = round(len(mismatches) / len(dims), 4)
    shifted = len(mismatches) >= 1
    return _emit(
        {
            "valid": True,
            "shift_detected": shifted,
            "shift_score": score,
            "mismatched_dimensions": mismatches,
            "recommended_reliance": "reduce_reliance_evaluate_alternatives_and_extra_verify" if shifted else "normal_validated_scope",
            "confidence_penalty": round(min(0.5, score * 0.6), 4),
        },
        0,
    )


def cmd_active_discover(args: argparse.Namespace) -> int:
    """V10 Domain 3 Active Discovery & Info Acquisition Planner with justified entropy check."""
    try:
        actions = _loads_strict(args.actions, "discovery actions JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(actions, list) or not actions:
        return _emit({"valid": False, "error": "actions must be non-empty JSON list"}, 1)

    entropy_bits = None
    entropy_model = "not_defensible_qualitative_only"
    if args.probs.strip():
        try:
            ps = _loads_strict(args.probs, "probs JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(ps, list) or not ps or any((not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(float(x)) or x < 0.0) for x in ps) or abs(sum(ps) - 1.0) > 0.02:
            return _emit({"valid": False, "error": "probs must be normalized probability distribution summing to ~1.0"}, 1)
        entropy_bits = round(-sum(p * math.log2(p) for p in ps if p > 0.0), 4)
        entropy_model = "shannon_discrete"

    if args.criteria_satisfied:
        return _emit({"valid": True, "decision": "STOP_EVIDENCE_SUFFICIENT", "selected_action": None, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)
    if args.budget_exhausted:
        return _emit({"valid": True, "decision": "STOP_BUDGET_EXHAUSTED_DISCLOSE_UNCERTAINTY", "selected_action": None, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)

    ranked = []
    try:
        for act in actions:
            if not isinstance(act, dict):
                return _emit({"valid": False, "error": "each action must be an object"}, 1)
            imp = _finite_float(act, "decision_improvement", 0.5)
            prob_ok = _finite_float(act, "prob_useful", 0.7)
            cost = _finite_float(act, "cost", 0.3)
            risk_c = _finite_float(act, "risk", 0.1)
            changes_dec = _strict_bool(act, "can_change_decision", True)
            net = round((imp * prob_ok) - cost - (0.5 * risk_c), 4) if changes_dec else -1.0
            ranked.append({"action": str(act.get("action", "inspect_file")), "net_utility": net, "changes_decision": changes_dec, "cost": cost})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    ranked.sort(key=lambda x: x["net_utility"], reverse=True)
    best = ranked[0]
    if best["net_utility"] <= 0.0 or not best["changes_decision"]:
        return _emit({"valid": True, "decision": "STOP_NEGATIVE_NET_VALUE", "selected_action": None, "candidates": ranked, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)
    return _emit({"valid": True, "decision": "ACQUIRE", "selected_action": best["action"], "net_utility": best["net_utility"], "candidates": ranked, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)


def cmd_contingent_strategy(args: argparse.Namespace) -> int:
    """V10 Domain 6 Belief-Space Contingent Planning with uncertainty branch & real-options deferral."""
    try:
        branches = _loads_strict(args.branches, "branches JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(branches, list) or not branches:
        return _emit({"valid": False, "error": "branches must be non-empty JSON list"}, 1)
    if args.uncertainty_excessive:
        return _emit(
            {
                "valid": True,
                "selected_policy": "ACQUIRE_EVIDENCE_FIRST_REAL_OPTION",
                "uncertainty_excessive": True,
                "contingent_plan": [{"if": "uncertainty >= threshold", "then": "acquire_evidence_before_irreversible_commit"}],
                "option_value_preserved": True,
            },
            0,
        )
    evaluated = []
    try:
        for br in branches:
            if not isinstance(br, dict):
                return _emit({"valid": False, "error": "each branch must be an object"}, 1)
            cond = str(br.get("if", "default"))
            strat = str(br.get("strategy", "baseline"))
            eu = round(_finite_float(br, "expected_utility", 0.5) - _finite_float(br, "risk", 0.2) + (0.3 * _finite_float(br, "reversibility", 0.5)), 4)
            evaluated.append({"if": cond, "then": strat, "risk_adjusted_utility": eu})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    evaluated.sort(key=lambda x: x["risk_adjusted_utility"], reverse=True)
    return _emit({"valid": True, "selected_policy": evaluated[0]["then"], "contingent_plan": evaluated, "uncertainty_aware": True}, 0)


def cmd_select_algorithm(args: argparse.Namespace) -> int:
    """V10 Domain 7 Problem-Solving Algorithm Portfolio Selector with admissibility & stagnation check."""
    if args.stagnated:
        alg_s = "counterexample" if args.problem_class in ("csp", "causal", "optimization") else "branch_and_bound"
        reason_s = "Switched away from stagnating search strategy"
        return _emit(
            {
                "valid": True,
                "problem_class": args.problem_class,
                "selected_algorithm": alg_s,
                "selection_reason": reason_s,
                "reason": reason_s,
                "stagnation_switch": True,
                "complexity_cost": "bounded",
                "verification_difficulty": "deterministic",
            },
            0,
        )
    mapping = {
        "graph": ("bfs" if args.space_small else ("a_star" if args.admissible_heuristic else "best_first")),
        "optimization": ("dp" if args.space_small else ("linear" if args.linear else "branch_and_bound")),
        "search": ("dfs" if args.space_small else ("a_star" if args.admissible_heuristic else "beam")),
        "csp": "csp",
        "causal": "causal",
        "sequential_decision": "htn_contingent",
        "multi_objective": "pareto",
        "strategic_interaction": "pareto",
        "knowledge_discovery": "probabilistic",
        "architecture_systems": "symbolic",
    }
    alg = mapping.get(args.problem_class, "direct_lookup")
    if args.prefer_simple and args.space_small:
        alg = "direct_lookup" if args.problem_class in ("knowledge_discovery", "architecture_systems") else alg
    if args.requested_algorithm:
        if args.requested_algorithm not in ALGORITHM_PORTFOLIO:
            return _emit({"valid": False, "error": f"unknown algorithm: {args.requested_algorithm!r}"}, 1)
        if args.requested_algorithm == "a_star" and not args.admissible_heuristic:
            return _emit({"valid": False, "error": "a_star_requires_admissible_heuristic"}, 1)
        alg = args.requested_algorithm
    return _emit(
        {
            "valid": True,
            "problem_class": args.problem_class,
            "selected_algorithm": alg,
            "selection_reason": "simple_sufficient" if args.space_small else f"matched_{args.problem_class}",
            "admissible_heuristic": bool(args.admissible_heuristic),
            "complexity_cost": "low" if alg in ("direct_lookup", "bfs", "dfs") else "moderate_bounded",
            "verification_difficulty": "deterministic" if alg not in ("probabilistic",) else "calibrated",
        },
        0,
    )


def cmd_runtime_monitor(args: argparse.Namespace) -> int:
    """V10 Domain 9 Cognitive Execution Runtime Monitor: action issued != proof of effect."""
    mismatch = (args.expected_state != args.observed_state) or args.constraint_violated or args.budget_exceeded or not args.authorized
    if not args.authorized:
        decision = "BLOCK_UNAUTHORIZED"
        code = 1
    elif mismatch:
        decision = "STOP_AND_REPLAN"
        code = 1
    elif not args.verify_passed:
        decision = "UNVERIFIED_ACTION_ISSUED_ONLY"
        code = 1
    else:
        decision = "CONTINUE_VERIFIED"
        code = 0
    return _emit(
        {
            "valid": code == 0,
            "decision": decision,
            "state_matches_expected": args.expected_state == args.observed_state,
            "action_issued_not_proof_of_effect": True,
            "verify_passed": bool(args.verify_passed),
            "idempotency_key": args.idempotency_key or "none",
            "recovery_action": args.compensation if mismatch else "none",
        },
        code,
    )


def cmd_replan_check(args: argparse.Namespace) -> int:
    """V9 Layer 8 Adaptive Replanning Gate: prevent thrashing on minor noise while reacting to real invalidation."""
    triggers = []
    if args.preconditions_invalid:
        triggers.append("preconditions_invalid")
    if args.dependency_failed:
        triggers.append("dependency_failed")
    if args.budget_exceeded:
        triggers.append("budget_exceeded")
    if args.objective_changed:
        triggers.append("objective_changed")
    if args.prediction_contradiction:
        triggers.append("prediction_contradiction")
    should_replan = len(triggers) > 0
    return _emit({"valid": True, "decision": "REPLAN" if should_replan else "CONTINUE_IGNORE_MINOR_NOISE", "should_replan": should_replan, "triggers": triggers, "prevents_thrashing": not should_replan}, 0)


def _run_pkg_spec(pkg_name: str, fn_name: str, raw_spec: str, label: str, **kwargs: Any) -> int:
    try:
        spec = _loads_strict(raw_spec, label)
        if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        res = _pkg_fn(pkg_name, fn_name)(spec, **kwargs)
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def cmd_hierarchy(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "run_hierarchy", args.spec, "hierarchy spec JSON")


def cmd_sit_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_situation_graph", args.spec, "situation graph JSON", operation=args.operation, target_id=args.target_id)


def cmd_goal_manage(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "decompose_goals", args.spec, "goal decomposition JSON")


def cmd_plan_horizon(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_horizon_plan", args.spec, "horizon plan JSON")


def cmd_scenario_eval(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_scenario_whatif", args.spec, "scenario what-if JSON")


def cmd_autonomy_check(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v11", "evaluate_autonomy_envelope", args.spec, "autonomy envelope JSON")


def cmd_cycle_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v11", "route_v11_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.recovery_needed)
    return _emit(res, 0)


def cmd_operator(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_operator_registry", args.spec, "operator JSON")


def cmd_cap_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "evaluate_capability_graph", args.spec, "capability graph JSON")


def cmd_synthesize_program(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "synthesize_cognitive_program", args.spec, "program synthesis JSON")


def cmd_synth_strategy(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_strategy_synthesis", args.spec, "strategy synthesis JSON")


def cmd_repr_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_representation_engine", args.spec, "representation engine JSON")


def cmd_abstract(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_abstraction_engine", args.spec, "abstraction JSON")


def cmd_verify_fabric(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "run_verification_fabric", args.spec, "verification fabric JSON")


def cmd_self_improve(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v12", "evaluate_self_improvement_gate", args.spec, "self-improvement gate JSON")


def cmd_v12_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v12", "route_v12_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.recovery_needed)
    return _emit(res, 0)


def cmd_org_design(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_organization_engine", args.spec, "org-design JSON")


def cmd_prog_portfolio(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_program_portfolio", args.spec, "prog-portfolio JSON")


def cmd_strat_portfolio(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "run_strategic_portfolio", args.spec, "strat-portfolio JSON")


def cmd_collective(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_collective_coordination", args.spec, "collective JSON")


def cmd_cog_debt(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_cognitive_debt", args.spec, "cog-debt JSON")


def cmd_meta_org_govern(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v13", "evaluate_meta_org_governor", args.spec, "meta-org-govern JSON")


def cmd_v13_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v13", "route_v13_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.restructure_needed)
    return _emit(res, 0)


def cmd_temporal_world(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_temporal_world_state", args.spec, "temporal-world JSON")


def cmd_predict_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "run_prediction_engine", args.spec, "predict-engine JSON")


def cmd_causal_dynamics(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_causal_dynamics", args.spec, "causal-dynamics JSON")


def cmd_closed_loop(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_closed_loop", args.spec, "closed-loop JSON")


def cmd_resilience_plan(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v14", "evaluate_resilience_plan", args.spec, "resilience-plan JSON")


def cmd_v14_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v14", "route_v14_lifecycle")(args.complexity, args.risk, args.uncertainty_high, not args.irreversible, args.adaptation_needed)
    return _emit(res, 0)


def cmd_knowledge_substrate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_knowledge_record", args.spec, "knowledge-substrate JSON")


def cmd_knowledge_compile(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "compile_epistemic_knowledge", args.spec, "knowledge-compile JSON")


def cmd_gap_discover(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "discover_knowledge_gaps", args.spec, "gap-discover JSON")


def cmd_hypothesis_engine(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_scientific_hypothesis", args.spec, "hypothesis-engine JSON")


def cmd_formal_discover(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_formal_discovery", args.spec, "formal-discover JSON")


def cmd_experiment_orchestrate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "orchestrate_experiment", args.spec, "experiment-orchestrate JSON")


def cmd_cross_synthesis(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v15", "evaluate_cross_domain_synthesis", args.spec, "cross-synthesis JSON")


def cmd_v15_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v15", "route_v15_lifecycle")(args.complexity, args.risk, args.research_required, not args.irreversible, args.reproduction_and_synthesis)
    return _emit(res, 0)


def cmd_decision_compile(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "compile_decision_requirements", args.spec, "decision-compile JSON")


def cmd_decision_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_graph", args.spec, "decision-graph JSON")


def cmd_multi_objective(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_multi_objective_decision", args.spec, "multi-objective JSON")


def cmd_decision_econ(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_economics", args.spec, "decision-econ JSON")


def cmd_commitment_gate(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_commitment_gate", args.spec, "commitment-gate JSON")


def cmd_decision_route_caps(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "route_decision_capabilities", args.spec, "decision-route-caps JSON")


def cmd_decision_monitor(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_monitoring", args.spec, "decision-monitor JSON")


def cmd_decision_quality(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v16", "evaluate_decision_quality", args.spec, "decision-quality JSON")


def cmd_formal_spec(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_formal_specification", args.spec, "formal-spec JSON")


def cmd_program_manifest(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_program_manifest", args.spec, "program-manifest JSON")


def cmd_assurance_graph(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_assurance_graph", args.spec, "assurance-graph JSON")


def cmd_delegation_assure(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_delegation_assurance", args.spec, "delegation-assure JSON")


def cmd_invariant_monitor(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_runtime_invariants", args.spec, "invariant-monitor JSON")


def cmd_assurance_case_v17(args: argparse.Namespace) -> int:
    return _run_pkg_spec("v17", "evaluate_assurance_case", args.spec, "assurance-case JSON")


def cmd_v17_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v17", "route_v17_lifecycle")(args.complexity, args.risk, args.irreversible, args.delegation_required)
    return _emit(res, 0)


def cmd_v16_route(args: argparse.Namespace) -> int:
    res = _pkg_fn("v16", "route_v16_lifecycle")(args.complexity, args.risk, args.irreversible, args.multi_objective, args.monitoring_required)
    return _emit(res, 0)


def main() -> int:
    p = argparse.ArgumentParser(prog="apex-kernel.py", description="APEX SINGULARITY Read-Only Policy & Validation Kernel")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_f = sub.add_parser("fsm", help="Validate Task Lifecycle transition")
    sp_f.add_argument("--from", dest="current", required=True, choices=sorted(TASK_TRANSITIONS.keys()))
    sp_f.add_argument("--to", dest="next", required=True, choices=sorted(TASK_TRANSITIONS.keys()))
    sp_f.add_argument("--criteria-met", action="store_true")
    sp_f.add_argument("--evidence-verified", action="store_true")
    sp_f.add_argument("--blockers-clear", action="store_true")
    sp_f.add_argument("--reason", default="unspecified")
    sp_f.set_defaults(func=cmd_fsm)

    sp_af = sub.add_parser("auth-fsm", help="Validate Operation Authorization transition (non-enforcing)")
    sp_af.add_argument("--from", dest="current", required=True, choices=sorted(AUTH_TRANSITIONS.keys()))
    sp_af.add_argument("--to", dest="next", required=True, choices=sorted(AUTH_TRANSITIONS.keys()))
    sp_af.add_argument("--operation", required=True)
    sp_af.add_argument("--target", required=True)
    sp_af.add_argument("--scope", required=True)
    sp_af.add_argument("--approved-digest", default="")
    sp_af.set_defaults(func=cmd_auth_fsm)

    for cmd_name in ("contract", "taskspec"):
        sp_c = sub.add_parser(cmd_name, help="Compile a versioned TaskSpec JSON")
        sp_c.add_argument("--dir", default=".")
        sp_c.add_argument("--task-id", default="")
        sp_c.add_argument("--objective", required=True)
        sp_c.add_argument("--deliverables", default="", help="Comma-separated deliverables")
        sp_c.add_argument("--non-goals", default="", help="Comma-separated non-goals")
        sp_c.add_argument("--tier", default="Coordinated", choices=["Direct", "Focused", "Coordinated", "Intensive"])
        sp_c.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp_c.set_defaults(func=cmd_contract)

    sp_d = sub.add_parser("dag", help="Validate DAG, detect cycles/writer-conflicts, compute critical path")
    sp_d.add_argument("--spec", required=True, help="JSON list of nodes or @path/to/dag.json")
    sp_d.add_argument("--dir", default="", help="Optional workspace root for symlink-aware path checks")
    sp_d.add_argument("--completed", default="", help="Comma-separated completed node IDs")
    sp_d.add_argument("--failed", default="", help="Comma-separated failed node IDs for failure propagation")
    sp_d.add_argument("--max-parallel", type=int, default=0, help="Optional max concurrent nodes per wave (0=unlimited)")
    sp_d.add_argument("--resource-budget", type=float, default=0.0, help="Optional per-wave resource budget (0=unlimited)")
    sp_d.add_argument("--conditions", default="", help="Optional JSON object of conditional branch flags")
    sp_d.set_defaults(func=cmd_dag)

    sp_ws = sub.add_parser("world-snapshot", help="Capture partial timestamped world-model snapshot")
    sp_ws.add_argument("--dir", default=".")
    sp_ws.add_argument("--baseline", default="", help="Prior world-snapshot JSON for freshness/diff check")
    sp_ws.set_defaults(func=cmd_world_snapshot)

    sp_cog = sub.add_parser("cognition", help="Select cognitive depth & validate epistemic claim provenance")
    sp_cog.add_argument("--complexity", default="FOCUSED")
    sp_cog.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_cog.add_argument("--high-stakes", action="store_true")
    sp_cog.add_argument("--external-research", action="store_true")
    sp_cog.add_argument("--parallel-independent", action="store_true")
    sp_cog.add_argument("--uncertainty-high", action="store_true")
    sp_cog.add_argument("--strict-verify", action="store_true")
    sp_cog.add_argument("--claims", default="", help="Optional JSON array of {id,status,provenance}")
    sp_cog.set_defaults(func=cmd_cognition)

    sp_st = sub.add_parser("strategy", help="Evaluate strategies (Pareto frontier, Minimax Regret, hard constraints)")
    sp_st.add_argument("--options", required=True, help="JSON array of candidate strategies")
    sp_st.add_argument("--horizon", default="short_term", choices=list(STRATEGIC_HORIZONS))
    sp_st.add_argument("--premortem", default="")
    sp_st.set_defaults(func=cmd_strategy)

    sp_mr = sub.add_parser("meta-route", help="Dual-speed Cognitive Meta-Controller (9 operating modes)")
    sp_mr.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_mr.add_argument("--reversible", action="store_true", default=False)
    sp_mr.add_argument("--uncertainty-high", action="store_true")
    sp_mr.add_argument("--unexpected-failure", action="store_true")
    sp_mr.add_argument("--multi-subsystem", action="store_true")
    sp_mr.add_argument("--analytical", action="store_true")
    sp_mr.add_argument("--predictive", action="store_true")
    sp_mr.add_argument("--reflective", action="store_true")
    sp_mr.add_argument("--strategic", action="store_true")
    sp_mr.set_defaults(func=cmd_meta_route)

    sp_cpg = sub.add_parser("cpg", help="Emit typed Cognitive Processing Graph schema")
    sp_cpg.add_argument("--mode", default="ANALYTICAL", choices=list(CONTROL_MODES))
    sp_cpg.set_defaults(func=cmd_cpg)

    sp_mpc = sub.add_parser("mpc-step", help="Validate receding-horizon predictive execution step")
    sp_mpc.add_argument("--action", required=True)
    sp_mpc.add_argument("--scope", required=True)
    sp_mpc.add_argument("--timeout-s", type=int, default=30)
    sp_mpc.add_argument("--postcondition", required=True)
    sp_mpc.add_argument("--compensation", required=True)
    sp_mpc.add_argument("--preconditions-met", action="store_true")
    sp_mpc.add_argument("--authorized", action="store_true")
    sp_mpc.set_defaults(func=cmd_mpc_step)

    sp_at = sub.add_parser("attention", help="Classify and rank context items for selective retrieval")
    sp_at.add_argument("--items", required=True, help="JSON array of context objects")
    sp_at.set_defaults(func=cmd_attention)

    sp_ca = sub.add_parser("causal", help="Validate causal vs correlation evidence, mechanism & alternatives")
    sp_ca.add_argument("--cause", required=True)
    sp_ca.add_argument("--effect", required=True)
    sp_ca.add_argument("--level", required=True, choices=list(CAUSAL_LEVELS))
    sp_ca.add_argument("--confounders", default="", help="Optional JSON list of {name,controlled}")
    sp_ca.add_argument("--counterfactual", default="")
    sp_ca.add_argument("--mechanism", default="")
    sp_ca.add_argument("--alternatives", default="")
    sp_ca.set_defaults(func=cmd_causal)

    sp_vo = sub.add_parser("voi", help="Value-of-Information stopping rule for active research")
    sp_vo.add_argument("--unknown", required=True)
    sp_vo.add_argument("--expected-value", type=float, default=1.0)
    sp_vo.add_argument("--info-cost", type=float, default=0.5)
    sp_vo.add_argument("--importance", type=float, default=1.0)
    sp_vo.add_argument("--uncertainty-reduction", type=float, default=1.0)
    sp_vo.add_argument("--can-change-decision", action="store_true")
    sp_vo.add_argument("--criteria-supported", action="store_true")
    sp_vo.add_argument("--hard-blocker-needs-auth", action="store_true")
    sp_vo.add_argument("--external-tools-unavailable", action="store_true")
    sp_vo.add_argument("--mandatory-external-verify", action="store_true")
    sp_vo.set_defaults(func=cmd_voi)

    sp_cap = sub.add_parser("capability", help="Inspect secret-safe capability registry")
    sp_cap.set_defaults(func=cmd_capability)

    sp_tx = sub.add_parser("tx", help="Run logical Change-Set Governance check")
    sp_tx.add_argument("action", choices=["precheck", "validate"])
    sp_tx.add_argument("--dir", default=".")
    sp_tx.add_argument("--baseline-digests", default="")
    sp_tx.add_argument("--agent-files", nargs="*", default=[])
    sp_tx.set_defaults(func=cmd_tx)

    for cmd_name in ("assurance", "proof"):
        sp_a = sub.add_parser(cmd_name, help="Generate an Assurance Case JSON")
        sp_a.add_argument("--dir", default=".")
        sp_a.add_argument("--claim", "--objective", dest="claim", required=True)
        sp_a.add_argument("--scope", default="local", choices=["static", "unit", "integration", "browser", "local", "mocked", "staging", "production"])
        sp_a.add_argument("--tests", required=True)
        sp_a.add_argument("--result", required=True)
        sp_a.add_argument("--warrant", default="Observed checks directly validate the claim")
        sp_a.add_argument("--limitation", default="None recorded")
        sp_a.set_defaults(func=cmd_assurance)

    sp_pm = sub.add_parser("policy-matrix", help="Print enforcement vs validation coverage matrix")
    sp_pm.set_defaults(func=cmd_policy_matrix)

    sp_pr = sub.add_parser("promote", help="Evaluate controlled learning gate")
    sp_pr.add_argument("--candidate", required=True)
    sp_pr.add_argument("--scope", default="universal", choices=["universal", "project", "session"])
    sp_pr.set_defaults(func=cmd_promote)

    sp_ex = sub.add_parser("executive", help="Executive portfolio optimization, verification reserve & interruption check")
    sp_ex.add_argument("--initiatives", required=True, help="JSON array of portfolio initiatives")
    sp_ex.add_argument("--verify-reserve", type=float, default=0.30, help="Fraction of budget reserved for verification (0.20-0.50)")
    sp_ex.set_defaults(func=cmd_executive)

    sp_ar = sub.add_parser("arbitrate", help="Arbitrate disagreements across Neural/Symbolic/Probabilistic/Empirical engines")
    sp_ar.add_argument("--engines", required=True, help="JSON object keyed by engine name")
    sp_ar.set_defaults(func=cmd_arbitrate)

    sp_tn = sub.add_parser("tournament", help="6-perspective adversarial decision tournament")
    sp_tn.add_argument("--candidates", required=True, help="JSON array of strategy candidates")
    sp_tn.set_defaults(func=cmd_tournament)

    sp_si = sub.add_parser("simulate", help="Bounded seeded Monte Carlo or qualitative scenario simulation")
    sp_si.add_argument("--spec", required=True, help="JSON simulation specification")
    sp_si.add_argument("--trials", type=int, default=200)
    sp_si.add_argument("--seed", type=int, default=42)
    sp_si.set_defaults(func=cmd_simulate)

    sp_sc = sub.add_parser("schema-check", help="Validate canonical data contract v7.0")
    sp_sc.add_argument("--contract", default="")
    sp_sc.add_argument("--payload", default="{}")
    sp_sc.add_argument("--list", action="store_true")
    sp_sc.set_defaults(func=cmd_schema_check)

    sp_cp = sub.add_parser("context-pack", help="Assemble minimal context under budget, authority & sensitivity caps")
    sp_cp.add_argument("--items", required=True, help="JSON array of context candidate items")
    sp_cp.add_argument("--budget-bytes", type=int, default=0, help="Explicit byte cap (0 = tier default)")
    sp_cp.add_argument("--task-tier", default="Focused", choices=["Direct", "Focused", "Deep", "Intensive"])
    sp_cp.add_argument("--max-context-tier", default="", choices=["", "TIER_0", "TIER_1", "TIER_2", "TIER_3"], help="ACISO 4-tier context cap (TIER_0..TIER_3)")
    sp_cp.add_argument("--max-sensitivity", default="internal", choices=list(SENSITIVITY_LEVELS))
    sp_cp.set_defaults(func=cmd_context_pack)

    sp_gw = sub.add_parser("gateway", help="Governed Tool Gateway: capability lifecycle & tool routing")
    gw_sub = sp_gw.add_subparsers(dest="gw_cmd", required=True)
    sp_gw_tr = gw_sub.add_parser("transition", help="Validate capability lifecycle transition")
    sp_gw_tr.add_argument("--from", dest="current", required=True, choices=list(CAPABILITY_STATES))
    sp_gw_tr.add_argument("--to", dest="next", required=True, choices=list(CAPABILITY_STATES))
    sp_gw_tr.add_argument("--probe-ok", action="store_true")
    sp_gw_tr.set_defaults(func=cmd_gateway)
    sp_gw_sel = gw_sub.add_parser("select", help="Select governed tool without weaker silent fallback")
    sp_gw_sel.add_argument("--required-cap", required=True)
    sp_gw_sel.add_argument("--task-risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_gw_sel.add_argument("--max-sensitivity", default="internal", choices=list(SENSITIVITY_LEVELS))
    sp_gw_sel.add_argument("--allow-degraded", action="store_true")
    sp_gw_sel.add_argument("--tools", required=True)
    sp_gw_sel.set_defaults(func=cmd_gateway)

    sp_htn = sub.add_parser("htn", help="Validate HTN tree and compile primitive PlanGraph nodes")
    sp_htn.add_argument("--goal", required=True)
    sp_htn.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_htn.add_argument("--spec", required=True)
    sp_htn.set_defaults(func=cmd_htn)

    sp_ag = sub.add_parser("agent", help="AgentContract boundary checks & verified selection")
    ag_sub = sp_ag.add_subparsers(dest="ag_cmd", required=True)
    sp_ag_c = ag_sub.add_parser("contract", help="Validate delegated AgentContract")
    sp_ag_c.add_argument("--spec", required=True)
    sp_ag_c.set_defaults(func=cmd_agent)
    sp_ag_s = ag_sub.add_parser("select", help="Select verified, non-correlated agent")
    sp_ag_s.add_argument("--domain", required=True)
    sp_ag_s.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_ag_s.add_argument("--exclude-correlated", default="")
    sp_ag_s.add_argument("--agents", required=True)
    sp_ag_s.set_defaults(func=cmd_agent)
    sp_ag_comp = ag_sub.add_parser("compose", help="Dynamic capability team composer (overhead vs benefit)")
    sp_ag_comp.add_argument("--required-capabilities", required=True)
    sp_ag_comp.add_argument("--agents", required=True)
    sp_ag_comp.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_ag_comp.add_argument("--independent-tasks", action="store_true")
    sp_ag_comp.add_argument("--parallel-benefit", type=float, default=1.0)
    sp_ag_comp.add_argument("--coord-cost-per-agent", type=float, default=0.4)
    sp_ag_comp.set_defaults(func=cmd_agent)
    sp_ag_rd = ag_sub.add_parser("resolve-disagreement", help="Evidence-based agent disagreement resolution (no naive vote)")
    sp_ag_rd.add_argument("--positions", required=True)
    sp_ag_rd.set_defaults(func=cmd_agent)
    sp_ag_arg = ag_sub.add_parser("argue", help="Validate V10 ArgumentRecord (evidence, assumptions, counterarguments)")
    sp_ag_arg.add_argument("--spec", required=True)
    sp_ag_arg.set_defaults(func=cmd_agent)
    sp_ag_msg = ag_sub.add_parser("message", help="Validate V11 typed inter-agent communication & provenance")
    sp_ag_msg.add_argument("--spec", required=True)
    sp_ag_msg.set_defaults(func=cmd_agent)
    sp_ag_cap = ag_sub.add_parser("capabilities", help="Map V11 conceptual capability roles onto skill-local agents")
    sp_ag_cap.add_argument("--required-capabilities", required=True)
    sp_ag_cap.set_defaults(func=cmd_agent)

    sp_es = sub.add_parser("exec-state", help="Validate ExecutiveState bound to canonical TASK_TRANSITIONS")
    sp_es.add_argument("--spec", required=True)
    sp_es.set_defaults(func=cmd_exec_state)

    sp_rs = sub.add_parser("reason", help="Coordinate 18-form hybrid reasoning modes + Temporal & Analogical checks")
    sp_rs.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_rs.add_argument("--semantic", action="store_true")
    sp_rs.add_argument("--deductive", action="store_true")
    sp_rs.add_argument("--inductive", action="store_true")
    sp_rs.add_argument("--abductive", action="store_true")
    sp_rs.add_argument("--bayesian", action="store_true")
    sp_rs.add_argument("--logical-constraint", action="store_true")
    sp_rs.add_argument("--counterfactual", action="store_true")
    sp_rs.add_argument("--systems", action="store_true")
    sp_rs.add_argument("--uncertainty-high", action="store_true")
    sp_rs.add_argument("--causal-claim", action="store_true")
    sp_rs.add_argument("--relational", action="store_true")
    sp_rs.add_argument("--adversarial", action="store_true")
    sp_rs.add_argument("--quantitative", action="store_true")
    sp_rs.add_argument("--scientific", action="store_true")
    sp_rs.add_argument("--strategic", action="store_true")
    sp_rs.add_argument("--empirical", action="store_true")
    sp_rs.add_argument("--temporal-events", default="")
    sp_rs.add_argument("--analogy-spec", default="")
    sp_rs.add_argument("--objective", default="")
    sp_rs.add_argument("--constraints", default="")
    sp_rs.add_argument("--evidence-refs", default="")
    sp_rs.add_argument("--error-consequences", default="", choices=["", "low", "medium", "high"])
    sp_rs.add_argument("--required-precision", default="", choices=["", "low", "medium", "high"])
    sp_rs.add_argument("--irreversible", action="store_true")
    sp_rs.add_argument("--expected-info-gain", type=float, default=-1.0)
    sp_rs.add_argument("--evidence-limited", action="store_true")
    sp_rs.add_argument("--protocol", action="store_true")
    sp_rs.set_defaults(func=cmd_reason)

    sp_cf = sub.add_parser("cog-fsm", help="Validate 16-state Cognitive FSM transitions & preconditions")
    sp_cf.add_argument("--from-state", default="", choices=["", *list(COG_STATES)])
    sp_cf.add_argument("--to-state", default="", choices=["", *list(COG_STATES)])
    sp_cf.add_argument("--task-id", default="task-default")
    sp_cf.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
    sp_cf.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_cf.add_argument("--governance-approved", action="store_true")
    sp_cf.add_argument("--verify-passed", action="store_true")
    sp_cf.add_argument("--retry-count", type=int, default=0)
    sp_cf.add_argument("--max-retries", type=int, default=2)
    sp_cf.add_argument("--timeout-s", type=int, default=300)
    sp_cf.add_argument("--v10-from", default="", choices=["", *list(V10_EXTENDED_STATE_MAP.keys())])
    sp_cf.add_argument("--v10-to", default="", choices=["", *list(V10_EXTENDED_STATE_MAP.keys())])
    sp_cf.add_argument("--v11-from", default="", choices=["", *_V11_KEYS])
    sp_cf.add_argument("--v11-to", default="", choices=["", *_V11_KEYS])
    sp_cf.add_argument("--v12-from", default="", choices=["", *_V12_KEYS])
    sp_cf.add_argument("--v12-to", default="", choices=["", *_V12_KEYS])
    sp_cf.add_argument("--v13-from", default="", choices=["", *_V13_KEYS])
    sp_cf.add_argument("--v13-to", default="", choices=["", *_V13_KEYS])
    sp_cf.add_argument("--v14-from", default="", choices=["", *_V14_KEYS])
    sp_cf.add_argument("--v14-to", default="", choices=["", *_V14_KEYS])
    sp_cf.add_argument("--v15-from", default="", choices=["", *_V15_KEYS])
    sp_cf.add_argument("--v15-to", default="", choices=["", *_V15_KEYS])
    sp_cf.add_argument("--v16-from", default="", choices=["", *_V16_KEYS])
    sp_cf.add_argument("--v16-to", default="", choices=["", *_V16_KEYS])
    sp_cf.add_argument("--v17-from", default="", choices=["", *_V17_KEYS])
    sp_cf.add_argument("--v17-to", default="", choices=["", *_V17_KEYS])
    sp_cf.set_defaults(func=cmd_cog_fsm)

    sp_pl = sub.add_parser("pipeline", help="Unified V7 Executive Pipeline stage & verification planner")
    sp_pl.add_argument("--task-id", default="task-default")
    sp_pl.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
    sp_pl.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_pl.add_argument("--action-type", default="edit", choices=["read_only", "edit", "deploy", "irrev"])
    sp_pl.add_argument("--current-stage", default="INPUT", choices=list(PIPELINE_STAGES))
    sp_pl.add_argument("--uncertainty-high", action="store_true")
    sp_pl.add_argument("--multi-subsystem", action="store_true")
    sp_pl.set_defaults(func=cmd_pipeline)

    sp_op = sub.add_parser("opportunity", help="Rank bottlenecks & simplifications without reducing verification")
    sp_op.add_argument("--signals", required=True)
    sp_op.set_defaults(func=cmd_opportunity)

    sp_crm = sub.add_parser("crm", help="Cognitive Resource Manager allocation decision")
    sp_crm.add_argument("--complexity", default="FOCUSED", choices=["DIRECT", "FOCUSED", "DEEP", "INTENSIVE"])
    sp_crm.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_crm.add_argument("--uncertainty-high", action="store_true")
    sp_crm.add_argument("--missing-evidence", action="store_true")
    sp_crm.add_argument("--multi-subsystem", action="store_true")
    sp_crm.add_argument("--independent-workstreams", action="store_true")
    sp_crm.add_argument("--irreversible", action="store_true")
    sp_crm.set_defaults(func=cmd_crm)

    sp_er = sub.add_parser("eval-reasoning", help="Evaluate reasoning soundness without rewarding length")
    sp_er.add_argument("--spec", required=True)
    sp_er.set_defaults(func=cmd_eval_reasoning)

    sp_ed = sub.add_parser("exec-decide", help="V9 ExecutiveDecisionRecord & 13-mode portfolio selector")
    sp_ed.add_argument("--decision", required=True)
    sp_ed.add_argument("--expected-outcome", required=True)
    sp_ed.add_argument("--selection-reason", required=True)
    sp_ed.add_argument("--alternatives", default="[]")
    sp_ed.add_argument("--relevant-evidence", default="[]")
    sp_ed.add_argument("--constraints", default="[]")
    sp_ed.add_argument("--complexity", default="FOCUSED", choices=["DIRECT", "FOCUSED", "DEEP", "INTENSIVE"])
    sp_ed.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_ed.add_argument("--horizon", default="short_term", choices=list(STRATEGIC_HORIZONS))
    sp_ed.add_argument("--resource-cost", default="low")
    sp_ed.add_argument("--unfamiliar", action="store_true")
    sp_ed.add_argument("--scientific", action="store_true")
    sp_ed.add_argument("--quantitative", action="store_true")
    sp_ed.add_argument("--creative", action="store_true")
    sp_ed.add_argument("--multi-subsystem", action="store_true")
    sp_ed.add_argument("--strategic", action="store_true")
    sp_ed.add_argument("--adversarial", action="store_true")
    sp_ed.add_argument("--predictive", action="store_true")
    sp_ed.add_argument("--recovering", action="store_true")
    sp_ed.add_argument("--uncertainty-high", action="store_true")
    sp_ed.set_defaults(func=cmd_exec_decide)

    sp_pm9 = sub.add_parser("problem-model", help="V9 General Problem Representation & Dynamic World-State validator")
    sp_pm9.add_argument("--spec", required=True)
    sp_pm9.set_defaults(func=cmd_problem_model)

    sp_ds = sub.add_parser("discover-solutions", help="V9 Bounded beam/branch-and-bound candidate solution discovery")
    sp_ds.add_argument("--problem-id", default="prob-1")
    sp_ds.add_argument("--candidates", required=True)
    sp_ds.add_argument("--beam-width", type=int, default=3)
    sp_ds.set_defaults(func=cmd_discover_solutions)

    sp_rf = sub.add_parser("refine", help="V9 Counterexample-driven refinement gate")
    sp_rf.add_argument("--failed-assumption", required=True)
    sp_rf.add_argument("--counterexample", required=True)
    sp_rf.add_argument("--invalid-step", required=True)
    sp_rf.add_argument("--revised-hypothesis", required=True)
    sp_rf.add_argument("--prior-failed-hashes", default="")
    sp_rf.add_argument("--new-evidence", default="")
    sp_rf.set_defaults(func=cmd_refine)

    sp_rp = sub.add_parser("replan-check", help="V9 Adaptive operational replanning gate")
    sp_rp.add_argument("--preconditions-invalid", action="store_true")
    sp_rp.add_argument("--dependency-failed", action="store_true")
    sp_rp.add_argument("--budget-exceeded", action="store_true")
    sp_rp.add_argument("--objective-changed", action="store_true")
    sp_rp.add_argument("--prediction-contradiction", action="store_true")
    sp_rp.set_defaults(func=cmd_replan_check)

    sp_sr = sub.add_parser("skill-route", help="Evolved V10.1 multi-skill project sensing, intent triage, empirical weighting & wave DAG")
    sp_sr.add_argument("--query", required=True)
    sp_sr.add_argument("--stack", default="")
    sp_sr.add_argument("--cwd", default="")
    sp_sr.add_argument("--ml-db", default="")
    sp_sr.add_argument("--skills-dir", default="")
    sp_sr.add_argument("--catalog", default="")
    sp_sr.add_argument("--profile", default="STANDARD", choices=["NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL"])
    sp_sr.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_sr.add_argument("--max-skills", type=int, default=0)
    sp_sr.add_argument("--token-budget", type=int, default=0)
    sp_sr.add_argument("--force", action="store_true")
    sp_sr.set_defaults(func=cmd_skill_route)

    sp_sa2 = sub.add_parser("skill-audit", help="V10.1 verify read-before-apply, wave barrier order & R2/R3 compliance")
    sp_sa2.add_argument("--selected", required=True)
    sp_sa2.add_argument("--read", default="")
    sp_sa2.add_argument("--applied", default="")
    sp_sa2.add_argument("--skipped", default="")
    sp_sa2.add_argument("--skip-reason", default="")
    sp_sa2.add_argument("--execution-order", default="")
    sp_sa2.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_sa2.add_argument("--allow-verify-waiver", action="store_true")
    sp_sa2.set_defaults(func=cmd_skill_audit)

    sp_co = sub.add_parser("compile-objective", help="V10 Cognitive Compiler: NL objective -> traceability & verification plan")
    sp_co.add_argument("--spec", required=True)
    sp_co.set_defaults(func=cmd_compile_objective)

    sp_ds10 = sub.add_parser("distribution-shift", help="V10 Domain 2.3 out-of-distribution & domain shift detector")
    sp_ds10.add_argument("--spec", required=True)
    sp_ds10.set_defaults(func=cmd_distribution_shift)

    sp_ad = sub.add_parser("active-discover", help="V10 Domain 3 Active Discovery & Info Acquisition decision engine")
    sp_ad.add_argument("--actions", required=True)
    sp_ad.add_argument("--probs", default="")
    sp_ad.add_argument("--criteria-satisfied", action="store_true")
    sp_ad.add_argument("--budget-exhausted", action="store_true")
    sp_ad.set_defaults(func=cmd_active_discover)

    sp_cs = sub.add_parser("contingent-strategy", help="V10 Domain 6 Belief-Space Contingent Strategy Planner")
    sp_cs.add_argument("--branches", required=True)
    sp_cs.add_argument("--uncertainty-excessive", action="store_true")
    sp_cs.set_defaults(func=cmd_contingent_strategy)

    sp_sa = sub.add_parser("select-algorithm", help="V10 Domain 7 Problem-Solving Algorithm Portfolio Selector")
    sp_sa.add_argument("--problem-class", required=True, choices=list(PROBLEM_CLASSES))
    sp_sa.add_argument("--space-small", action="store_true")
    sp_sa.add_argument("--admissible-heuristic", action="store_true")
    sp_sa.add_argument("--linear", action="store_true")
    sp_sa.add_argument("--prefer-simple", action="store_true")
    sp_sa.add_argument("--stagnated", action="store_true")
    sp_sa.add_argument("--requested-algorithm", default="")
    sp_sa.set_defaults(func=cmd_select_algorithm)

    sp_rm = sub.add_parser("runtime-monitor", help="V10 Domain 9 Cognitive Execution Runtime Monitor")
    sp_rm.add_argument("--expected-state", required=True)
    sp_rm.add_argument("--observed-state", required=True)
    sp_rm.add_argument("--verify-passed", action="store_true")
    sp_rm.add_argument("--authorized", action="store_true")
    sp_rm.add_argument("--constraint-violated", action="store_true")
    sp_rm.add_argument("--budget-exceeded", action="store_true")
    sp_rm.add_argument("--idempotency-key", default="")
    sp_rm.add_argument("--compensation", default="rollback_or_replan")
    sp_rm.set_defaults(func=cmd_runtime_monitor)

    sp_hr = sub.add_parser("hierarchy", help="V11 4-level Hierarchical Cognitive Controller (Strategic->Tactical->Operational->Action)")
    sp_hr.add_argument("--spec", required=True)
    sp_hr.set_defaults(func=cmd_hierarchy)

    sp_sg = sub.add_parser("sit-graph", help="V11 Unified Task-Scoped Cognitive Situation Graph")
    sp_sg.add_argument("--spec", required=True)
    sp_sg.add_argument("--operation", default="project", choices=["project", "traverse_dependencies", "impact_analysis", "contradiction_propagation", "trace_evidence", "alternative_paths"])
    sp_sg.add_argument("--target-id", default="")
    sp_sg.set_defaults(func=cmd_sit_graph)

    sp_gm = sub.add_parser("goal-manage", help="V11 Means-End Subgoal Decomposition & Consistency Checker")
    sp_gm.add_argument("--spec", required=True)
    sp_gm.set_defaults(func=cmd_goal_manage)

    sp_ph = sub.add_parser("plan-horizon", help="V11 Multi-Time-Scale Adaptive Planner (Immediate/Short/Medium/Long)")
    sp_ph.add_argument("--spec", required=True)
    sp_ph.set_defaults(func=cmd_plan_horizon)

    sp_se = sub.add_parser("scenario-eval", help="V11 Adaptive World-Model What-If Scenario Simulator")
    sp_se.add_argument("--spec", required=True)
    sp_se.set_defaults(func=cmd_scenario_eval)

    sp_au = sub.add_parser("autonomy-check", help="V11 Level A-F Governed Autonomy Envelope Verifier")
    sp_au.add_argument("--spec", required=True)
    sp_au.set_defaults(func=cmd_autonomy_check)

    sp_cr = sub.add_parser("cycle-route", help="V11 Adaptive 19-Stage Lifecycle Router")
    sp_cr.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_cr.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_cr.add_argument("--uncertainty-high", action="store_true")
    sp_cr.add_argument("--irreversible", action="store_true")
    sp_cr.add_argument("--recovery-needed", action="store_true")
    sp_cr.set_defaults(func=cmd_cycle_route)

    for cmd_name, cmd_help, fn in (
        ("operator", "V12 Typed Cognitive Operator Registry", cmd_operator),
        ("cap-graph", "V12 Grounded Capability Graph Builder", cmd_cap_graph),
        ("synthesize-program", "V12 Bounded Cognitive Program Synthesis Engine", cmd_synthesize_program),
        ("synth-strategy", "V12 Adaptive Strategy Synthesis & Switching Engine", cmd_synth_strategy),
        ("repr-engine", "V12 Multi-Representation & CEGAR Engine", cmd_repr_engine),
        ("abstract", "V12 Adaptive Abstraction, Analogy & Transfer Engine", cmd_abstract),
        ("verify-fabric", "V12 Formal & Empirical Verification Fabric", cmd_verify_fabric),
        ("self-improve", "V12 Governed Self-Improvement Authority Gate", cmd_self_improve),
    ):
        sp_v12 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v12.add_argument("--spec", required=True)
        sp_v12.set_defaults(func=fn)

    sp_vr = sub.add_parser("v12-route", help="V12 Adaptive 14-Stage Compositional Lifecycle Router")
    sp_vr.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_vr.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_vr.add_argument("--uncertainty-high", action="store_true")
    sp_vr.add_argument("--irreversible", action="store_true")
    sp_vr.add_argument("--recovery-needed", action="store_true")
    sp_vr.set_defaults(func=cmd_v12_route)

    for cmd_name, cmd_help, fn in (
        ("org-design", "V13 Adaptive Cognitive Organization Engine", cmd_org_design),
        ("prog-portfolio", "V13 Diverse Cognitive Program Portfolio", cmd_prog_portfolio),
        ("strat-portfolio", "V13 Multi-Objective Strategic Portfolio Intelligence", cmd_strat_portfolio),
        ("collective", "V13 Collective Argumentation & Coordination Economics", cmd_collective),
        ("cog-debt", "V13 Cognitive Debt & Complexity Budget Auditor", cmd_cog_debt),
        ("meta-org-govern", "V13 Meta-Organizational Governor", cmd_meta_org_govern),
    ):
        sp_v13 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v13.add_argument("--spec", required=True)
        sp_v13.set_defaults(func=fn)

    sp_v13r = sub.add_parser("v13-route", help="V13 Adaptive 14-Stage Cognitive Organization Lifecycle Router")
    sp_v13r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_v13r.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_v13r.add_argument("--uncertainty-high", action="store_true")
    sp_v13r.add_argument("--irreversible", action="store_true")
    sp_v13r.add_argument("--restructure-needed", action="store_true")
    sp_v13r.set_defaults(func=cmd_v13_route)

    for cmd_name, cmd_help, fn in (
        ("temporal-world", "V14 Domain 1 Temporal World-State Intelligence", cmd_temporal_world),
        ("predict-engine", "V14 Domain 2 Predictive Model Registry & Evaluator", cmd_predict_engine),
        ("causal-dynamics", "V14 Domain 3 Causal Dynamics & System Identification", cmd_causal_dynamics),
        ("closed-loop", "V14 Domain 4 Closed-Loop Receding-Horizon Controller", cmd_closed_loop),
        ("resilience-plan", "V14 Domains 5-6 Multi-Horizon Resilience & Fault Planner", cmd_resilience_plan),
    ):
        sp_v14 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v14.add_argument("--spec", required=True)
        sp_v14.set_defaults(func=fn)

    sp_v14r = sub.add_parser("v14-route", help="V14 Adaptive 17-Stage Closed-Loop Model-Based Lifecycle Router")
    sp_v14r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_v14r.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_v14r.add_argument("--uncertainty-high", action="store_true")
    sp_v14r.add_argument("--irreversible", action="store_true")
    sp_v14r.add_argument("--adaptation-needed", action="store_true")
    sp_v14r.set_defaults(func=cmd_v14_route)

    for cmd_name, cmd_help, fn in (
        ("knowledge-substrate", "V15 Domain 1 Typed Knowledge Substrate Validator", cmd_knowledge_substrate),
        ("knowledge-compile", "V15 Domain 2 Epistemic Knowledge Compiler & Contradiction Analyzer", cmd_knowledge_compile),
        ("gap-discover", "V15 Domain 3 Knowledge Gap & Dependency Uncertainty Discovery", cmd_gap_discover),
        ("hypothesis-engine", "V15 Domain 4 Scientific Hypothesis & Falsification Intelligence", cmd_hypothesis_engine),
        ("formal-discover", "V15 Domain 5 Formal & Computational Counterexample Discovery", cmd_formal_discover),
        ("experiment-orchestrate", "V15 Domain 6 Experiment Orchestration & Independent Reproducibility", cmd_experiment_orchestrate),
        ("cross-synthesis", "V15 Domain 7 Cross-Domain Structural Synthesis & Novelty Classifier", cmd_cross_synthesis),
    ):
        sp_v15 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v15.add_argument("--spec", required=True)
        sp_v15.set_defaults(func=fn)

    sp_v15r = sub.add_parser("v15-route", help="V15 Adaptive 16-Stage Knowledge Discovery Lifecycle Router")
    sp_v15r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_v15r.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_v15r.add_argument("--research-required", action="store_true")
    sp_v15r.add_argument("--irreversible", action="store_true")
    sp_v15r.add_argument("--reproduction-and-synthesis", action="store_true")
    sp_v15r.set_defaults(func=cmd_v15_route)

    for cmd_name, cmd_help, fn in (
        ("decision-compile", "V16 Part II Decision Compiler & Routine/Consequential Separator", cmd_decision_compile),
        ("decision-graph", "V16 Part III Typed Decision Graph & Impact Propagation", cmd_decision_graph),
        ("multi-objective", "V16 Part IV Multi-Objective & Preference Trade-Off Evaluator", cmd_multi_objective),
        ("decision-econ", "V16 Part V Decision Economics, Value of Waiting & Separated Confidence", cmd_decision_econ),
        ("commitment-gate", "V16 Part VI Reversibility & Commitment Stage Gate", cmd_commitment_gate),
        ("decision-route-caps", "V16 Part VII Decision-Driven Capability Routing & Disagreement Resolver", cmd_decision_route_caps),
        ("decision-monitor", "V16 Part VIII Continuous Decision Drift & Reconsideration Guard", cmd_decision_monitor),
        ("decision-quality", "V16 Part X Decision Quality vs Execution & Luck Attribution", cmd_decision_quality),
    ):
        sp_v16 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v16.add_argument("--spec", required=True)
        sp_v16.set_defaults(func=fn)

    sp_v16r = sub.add_parser("v16-route", help="V16 Adaptive 15-Stage Decision-Centric Lifecycle Router")
    sp_v16r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_v16r.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_v16r.add_argument("--irreversible", action="store_true")
    sp_v16r.add_argument("--multi-objective", action="store_true")
    sp_v16r.add_argument("--monitoring-required", action="store_true")
    sp_v16r.set_defaults(func=cmd_v16_route)

    for cmd_name, cmd_help, fn in (
        ("formal-spec", "V17 Domain 1 Formal Cognitive Specification Engine", cmd_formal_spec),
        ("program-manifest", "V17 Domain 2 Proof-Carrying Cognitive Program Manifest Validator", cmd_program_manifest),
        ("assurance-graph", "V17 Domain 3 Decision & Evidence Assurance Graph", cmd_assurance_graph),
        ("delegation-assure", "V17 Domain 4 Bounded Agent Delegation Assurance", cmd_delegation_assure),
        ("invariant-monitor", "V17 Domain 5 Runtime Invariant & Fault Containment Monitor", cmd_invariant_monitor),
        ("assurance-case", "V17 Part III Explicit Evidence Assurance Case Validator", cmd_assurance_case_v17),
    ):
        sp_v17 = sub.add_parser(cmd_name, help=cmd_help)
        sp_v17.add_argument("--spec", required=True)
        sp_v17.set_defaults(func=fn)

    sp_v17r = sub.add_parser("v17-route", help="V17 Adaptive 11-Stage Assured Lifecycle Router")
    sp_v17r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_v17r.add_argument("--risk", default="R1", choices=list(RISK_ORDER.keys()))
    sp_v17r.add_argument("--irreversible", action="store_true")
    sp_v17r.add_argument("--delegation-required", action="store_true")
    sp_v17r.set_defaults(func=cmd_v17_route)

    global _COMPACT_MODE, _FORMAT_MODE
    _attach_compact_flag(p)
    args = p.parse_args()
    _COMPACT_MODE = bool(getattr(args, "compact", False))
    _FORMAT_MODE = str(getattr(args, "format", "json"))
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
