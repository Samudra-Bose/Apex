"""APEX INFINITY V11 Hierarchical Adaptive Intelligence Modules (stdlib only).

Modular cognitive subpackages wired into existing APEX CLIs without creating
duplicate standalone services or extra SQLite databases.
"""

from .autonomy import (
    AUTONOMY_LEVELS,
    V11_CAPABILITY_ROLES,
    V11_EXTENDED_STATE_MAP,
    V11_LIFECYCLE_STAGES,
    V11_TYPED_MESSAGES,
    evaluate_autonomy_envelope,
    map_capability_roles,
    route_v11_lifecycle,
    validate_typed_message,
)
from .hierarchy import decompose_goals, run_hierarchy
from .planning import evaluate_horizon_plan, evaluate_scenario_whatif
from .situation_graph import (
    SITUATION_EDGE_TYPES,
    SITUATION_NODE_TYPES,
    evaluate_situation_graph,
)

__all__ = [
    "AUTONOMY_LEVELS",
    "SITUATION_EDGE_TYPES",
    "SITUATION_NODE_TYPES",
    "V11_CAPABILITY_ROLES",
    "V11_EXTENDED_STATE_MAP",
    "V11_LIFECYCLE_STAGES",
    "V11_TYPED_MESSAGES",
    "decompose_goals",
    "evaluate_autonomy_envelope",
    "evaluate_horizon_plan",
    "evaluate_scenario_whatif",
    "evaluate_situation_graph",
    "map_capability_roles",
    "route_v11_lifecycle",
    "run_hierarchy",
    "validate_typed_message",
]
