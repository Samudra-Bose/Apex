"""APEX INFINITY V15 Package: Knowledge Discovery, Scientific Intelligence & Cognitive Innovation."""

from .control import (
    ADMISSION_STATES,
    ADMISSION_TRANSITIONS,
    V15_EXTENDED_STATE_MAP,
    V15_LIFECYCLE_STAGES,
    evaluate_knowledge_admission,
    evaluate_research_budget,
    route_v15_lifecycle,
    run_meta_scientific_audit,
)
from .discovery import (
    GAP_TYPES,
    HYPOTHESIS_STATES,
    HYPOTHESIS_TRANSITIONS,
    discover_knowledge_gaps,
    evaluate_scientific_hypothesis,
)
from .formal_experiment import (
    EXPERIMENT_SCOPES,
    FORMALIZATION_TYPES,
    VALIDATION_MODES,
    evaluate_formal_discovery,
    orchestrate_experiment,
)
from .substrate import (
    KNOWLEDGE_QUALITY_CLASSES,
    KNOWLEDGE_RELATIONS,
    KNOWLEDGE_TYPES,
    compile_epistemic_knowledge,
    evaluate_knowledge_record,
)
from .synthesis import NOVELTY_CLASSES, evaluate_cross_domain_synthesis

__all__ = [
    "ADMISSION_STATES",
    "ADMISSION_TRANSITIONS",
    "EXPERIMENT_SCOPES",
    "FORMALIZATION_TYPES",
    "GAP_TYPES",
    "HYPOTHESIS_STATES",
    "HYPOTHESIS_TRANSITIONS",
    "KNOWLEDGE_QUALITY_CLASSES",
    "KNOWLEDGE_RELATIONS",
    "KNOWLEDGE_TYPES",
    "NOVELTY_CLASSES",
    "V15_EXTENDED_STATE_MAP",
    "V15_LIFECYCLE_STAGES",
    "compile_epistemic_knowledge",
    "discover_knowledge_gaps",
    "evaluate_cross_domain_synthesis",
    "evaluate_formal_discovery",
    "evaluate_knowledge_admission",
    "evaluate_knowledge_record",
    "evaluate_research_budget",
    "evaluate_scientific_hypothesis",
    "orchestrate_experiment",
    "route_v15_lifecycle",
    "run_meta_scientific_audit",
]
