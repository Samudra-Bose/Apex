"""GA-01: Cognitive Compiler — Intent AST, Cognitive IR (CIR), Semantic Consistency Checker & Task Understanding Artifact."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set


CIR_SCHEMA_VERSION = "1.0"
VALID_TASK_CLASSES = frozenset({"mathematical", "scientific", "engineering", "strategic", "general"})


@dataclass(frozen=True)
class ObjectiveNode:
    node_id: str
    objective: str
    priority: int = 1
    success_predicate: str = ""
    time_horizon: str = "bounded"
    dependencies: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class ConstraintNode:
    node_id: str
    kind: str  # hard | soft | resource | safety | approval
    description: str
    limit_value: Optional[float] = None


@dataclass(frozen=True)
class AssumptionNode:
    node_id: str
    assumption: str
    justification: str
    validity_conditions: List[str] = field(default_factory=list)
    confidence: float = 0.5
    sensitivity: str = "medium"


@dataclass(frozen=True)
class EntityNode:
    node_id: str
    name: str
    entity_type: str
    attributes: Dict[str, Any] = field(default_factory=dict)
    relationships: List[str] = field(default_factory=list)
    valid_from: str = ""


@dataclass(frozen=True)
class ClaimNode:
    node_id: str
    proposition: str
    epistemic_status: str  # known | inferred | disputed | unknown
    evidence_refs: List[str] = field(default_factory=list)
    validity_period: str = "current"


@dataclass(frozen=True)
class VariableNode:
    node_id: str
    name: str
    domain: str
    units: str = ""
    constraints: List[str] = field(default_factory=list)
    uncertainty: float = 0.0


@dataclass(frozen=True)
class ActionNode:
    node_id: str
    operation: str
    preconditions: List[str] = field(default_factory=list)
    expected_effects: List[str] = field(default_factory=list)
    authorization_required: bool = False
    postconditions: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class SuccessNode:
    node_id: str
    criterion: str
    verification_method: str
    required_evidence: List[str] = field(default_factory=list)


@dataclass
class CognitiveIR:
    task_id: str
    task_class: str
    objectives: List[ObjectiveNode] = field(default_factory=list)
    constraints: List[ConstraintNode] = field(default_factory=list)
    assumptions: List[AssumptionNode] = field(default_factory=list)
    entities: List[EntityNode] = field(default_factory=list)
    claims: List[ClaimNode] = field(default_factory=list)
    variables: List[VariableNode] = field(default_factory=list)
    actions: List[ActionNode] = field(default_factory=list)
    success_criteria: List[SuccessNode] = field(default_factory=list)
    schema_version: str = CIR_SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TaskUnderstandingArtifact:
    task_id: str
    interpreted_intent: str
    task_class: str
    explicit_constraints: List[str]
    inferred_requirements: List[str]
    unresolved_ambiguities: List[str]
    assumptions: List[str]
    consistency_issues: List[str]
    formal_problem_representation: Dict[str, Any]
    initial_uncertainty: float
    proposed_reasoning_strategy: List[str]
    verification_requirements: List[str]
    cir: CognitiveIR

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["cir"] = self.cir.to_dict()
        return d


class SemanticConsistencyChecker:
    """Detects ambiguities, conflicting constraints, missing units, cycles, and missing success criteria."""

    def check(self, cir: CognitiveIR) -> List[str]:
        issues: List[str] = []
        if not cir.objectives:
            issues.append("missing_objectives")
        for obj in cir.objectives:
            if not obj.objective.strip():
                issues.append(f"ambiguous_empty_objective:{obj.node_id}")
            if not obj.success_predicate.strip():
                issues.append(f"missing_success_predicate:{obj.node_id}")
        if not cir.success_criteria:
            issues.append("missing_success_criteria")

        # Check circular dependencies among objectives
        adj: Dict[str, List[str]] = {o.node_id: list(o.dependencies) for o in cir.objectives}
        visiting: Set[str] = set()
        visited: Set[str] = set()

        def has_cycle(nid: str) -> bool:
            if nid in visiting:
                return True
            if nid in visited:
                return False
            visiting.add(nid)
            for dep in adj.get(nid, []):
                if dep in adj and has_cycle(dep):
                    return True
            visiting.remove(nid)
            visited.add(nid)
            return False

        for oid in adj:
            if has_cycle(oid):
                issues.append(f"circular_objective_dependency:{oid}")
                break

        # Check missing units on mathematical variables
        if cir.task_class == "mathematical":
            for var in cir.variables:
                if not var.domain.strip():
                    issues.append(f"undeclared_variable_domain:{var.name}")
                if not var.units.strip():
                    issues.append(f"missing_units:{var.name}")

        # Check contradictory hard constraints (simple negation/conflict pair detection)
        hard_descs = [c.description.strip().lower() for c in cir.constraints if c.kind == "hard"]
        for d in hard_descs:
            if f"not {d}" in hard_descs or f"no {d}" in hard_descs:
                issues.append(f"conflicting_hard_constraints:{d}")

        # Check contradictory assumptions
        assump_texts = [a.assumption.strip().lower() for a in cir.assumptions]
        for a in assump_texts:
            if f"not {a}" in assump_texts:
                issues.append(f"contradictory_assumptions:{a}")

        return issues


class CognitiveCompiler:
    """Compiles natural-language objectives into CognitiveIR and TaskUnderstandingArtifact."""

    def __init__(self) -> None:
        self.checker = SemanticConsistencyChecker()

    def classify_task(self, text: str) -> str:
        low = text.lower()
        if any(k in low for k in ("prove", "equation", "optimize", "integral", "matrix", "bayes", "probability")):
            return "mathematical"
        if any(k in low for k in ("hypothesis", "experiment", "falsify", "causal", "observe", "scientific")):
            return "scientific"
        if any(k in low for k in ("strategy", "trade-off", "pareto", "cvar", "adversarial", "option value")):
            return "strategic"
        if any(k in low for k in ("build", "refactor", "compile", "test", "deploy", "architecture", "dependency")):
            return "engineering"
        return "general"

    def _strategy_for(self, task_class: str) -> List[str]:
        mapping = {
            "mathematical": ["symbolic_modeling", "exact_or_numerical_solver", "proof_obligation_check"],
            "scientific": ["hypothesis_generation", "bayesian_experiment_design", "falsification_review"],
            "strategic": ["robust_optimization", "pareto_tradeoff", "scenario_foresight"],
            "engineering": ["dependency_analysis", "bounded_synthesis", "independent_verification"],
            "general": ["structured_decomposition", "evidence_verification"],
        }
        return mapping.get(task_class, ["structured_decomposition"])

    def compile_intent(
        self,
        task_id: str,
        raw_intent: str,
        constraints: Optional[List[ConstraintNode]] = None,
        variables: Optional[List[VariableNode]] = None,
        assumptions: Optional[List[AssumptionNode]] = None,
        success_criteria: Optional[List[SuccessNode]] = None,
        task_class: Optional[str] = None,
    ) -> TaskUnderstandingArtifact:
        tclass = task_class if task_class in VALID_TASK_CLASSES else self.classify_task(raw_intent)
        obj = ObjectiveNode(
            node_id=f"{task_id}:obj1",
            objective=raw_intent.strip(),
            priority=1,
            success_predicate=(success_criteria[0].criterion if success_criteria else ""),
        )
        cir = CognitiveIR(
            task_id=task_id,
            task_class=tclass,
            objectives=[obj] if raw_intent.strip() else [],
            constraints=list(constraints or []),
            assumptions=list(assumptions or []),
            variables=list(variables or []),
            success_criteria=list(success_criteria or []),
        )
        issues = self.checker.check(cir)
        ambiguities = [i for i in issues if "ambiguous" in i or "missing" in i]
        init_uncertainty = min(1.0, 0.15 + 0.15 * len(issues))
        return TaskUnderstandingArtifact(
            task_id=task_id,
            interpreted_intent=raw_intent.strip(),
            task_class=tclass,
            explicit_constraints=[c.description for c in cir.constraints if c.kind in ("hard", "safety", "resource")],
            inferred_requirements=[f"task_class:{tclass}"],
            unresolved_ambiguities=ambiguities,
            assumptions=[a.assumption for a in cir.assumptions],
            consistency_issues=issues,
            formal_problem_representation={
                "variables": [v.name for v in cir.variables],
                "objective_count": len(cir.objectives),
                "constraint_count": len(cir.constraints),
            },
            initial_uncertainty=round(init_uncertainty, 4),
            proposed_reasoning_strategy=self._strategy_for(tclass),
            verification_requirements=[s.verification_method for s in cir.success_criteria] or ["independent_review"],
            cir=cir,
        )
