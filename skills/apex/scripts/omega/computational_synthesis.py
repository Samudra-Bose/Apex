"""GA-04: Computational Synthesis — MathCompiler, Method Selector, CEGIS & Proof-Carrying Results."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FormalMathProblem:
    problem_id: str
    decision_variables: List[str]
    domains: Dict[str, str]
    constraints: List[str]
    objectives: List[str]
    assumptions: List[str]
    verification_obligations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


METHOD_PORTFOLIO: Dict[str, str] = {
    "symbolic_equations": "computer_algebra",
    "numerical_systems": "numerical_methods",
    "convex_objectives": "convex_optimization",
    "discrete_constraints": "constraint_programming",
    "logical_satisfiability": "sat_smt",
    "graph_optimization": "graph_algorithms",
    "stochastic_systems": "probability_and_simulation",
    "differential_models": "numerical_ode_pde",
    "mathematical_correctness": "proof_obligations",
    "statistical_estimation": "statistical_inference",
}


def select_math_method(problem_structure: str) -> str:
    return METHOD_PORTFOLIO.get(problem_structure, "numerical_methods")


@dataclass(frozen=True)
class ProofCarryingResult:
    problem_id: str
    formal_representation: Dict[str, Any]
    assumptions: List[str]
    chosen_method: str
    solver: str
    solver_version: str
    result: Any
    precision_kind: str  # exact | numerical_approximation
    error_bound: Optional[float]
    verification_artifact: str
    verification_level: str  # reasoned | numerically_validated | symbolically_checked | property_tested | formally_proved

    def is_valid_claim(self) -> Tuple[bool, str]:
        if self.precision_kind == "numerical_approximation" and self.verification_level == "formally_proved":
            return False, "numerical_approximation_cannot_claim_formal_proof"
        if not self.verification_artifact.strip():
            return False, "missing_verification_artifact"
        return True, "proof_carrying_result_valid"


@dataclass
class CEGISResult:
    converged: bool
    iterations: int
    candidate: Optional[Any]
    counterexamples: List[Any] = field(default_factory=list)
    authorized: bool = False  # Synthesized candidates NEVER auto-become authorized production actions


class CEGISynthesizer:
    """Counterexample-Guided Inductive Synthesis: Candidate -> Verification -> Counterexample -> Refinement."""

    def synthesize(
        self,
        propose_fn: Callable[[List[Any]], Any],
        verify_fn: Callable[[Any], Tuple[bool, Optional[Any]]],
        max_iterations: int = 8,
    ) -> CEGISResult:
        counterexamples: List[Any] = []
        candidate: Optional[Any] = None
        for step in range(1, max(1, max_iterations) + 1):
            candidate = propose_fn(list(counterexamples))
            ok, cex = verify_fn(candidate)
            if ok:
                return CEGISResult(
                    converged=True,
                    iterations=step,
                    candidate=candidate,
                    counterexamples=counterexamples,
                    authorized=False,
                )
            if cex is not None:
                counterexamples.append(cex)
        return CEGISResult(
            converged=False,
            iterations=max(1, max_iterations),
            candidate=candidate,
            counterexamples=counterexamples,
            authorized=False,
        )
