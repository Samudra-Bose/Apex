"""APEX INFINITY V12 Compositional General Intelligence Modules (stdlib only)."""

from .abstraction import run_abstraction_engine
from .capability_graph import MECHANISM_TYPES, evaluate_capability_graph
from .control import (
    IMPROVEMENT_AUTHORITIES,
    V12_EXTENDED_STATE_MAP,
    V12_LIFECYCLE_STAGES,
    evaluate_self_improvement_gate,
    route_v12_lifecycle,
)
from .metareasoning import run_metareasoning
from .operators import (
    BUILTIN_OPERATORS,
    OPERATOR_FAMILIES,
    run_operator_registry,
    validate_operator_spec,
)
from .program_synthesis import synthesize_cognitive_program, validate_cognitive_program
from .representations import REPRESENTATION_FORMS, run_representation_engine
from .strategy_synthesis import STRATEGY_ARCHETYPES, run_strategy_synthesis
from .verification import EVIDENCE_CLASSIFICATIONS, run_verification_fabric

__all__ = [
    "BUILTIN_OPERATORS",
    "EVIDENCE_CLASSIFICATIONS",
    "IMPROVEMENT_AUTHORITIES",
    "MECHANISM_TYPES",
    "OPERATOR_FAMILIES",
    "REPRESENTATION_FORMS",
    "STRATEGY_ARCHETYPES",
    "V12_EXTENDED_STATE_MAP",
    "V12_LIFECYCLE_STAGES",
    "evaluate_capability_graph",
    "evaluate_self_improvement_gate",
    "route_v12_lifecycle",
    "run_abstraction_engine",
    "run_metareasoning",
    "run_operator_registry",
    "run_representation_engine",
    "run_strategy_synthesis",
    "run_verification_fabric",
    "synthesize_cognitive_program",
    "validate_cognitive_program",
    "validate_operator_spec",
]
