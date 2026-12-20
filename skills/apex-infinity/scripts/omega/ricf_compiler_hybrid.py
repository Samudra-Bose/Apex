"""V28 RICF Stages 1-4: Cognitive Architecture Compiler (CognitiveProgram -> CPG),
Bounded Recursive Strategy Synthesis Engine, and 8-Paradigm Hybrid Reasoning Engine.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

from .gpsdf_problem_math import MathEngine
from .gpsdf_science_collective import ScientificDiscoveryEngine
from .gpsdf_synthesis_proof import ProgramSynthesizer, TheoremProofEngine
from .pcif_sim_control_agents import PredictiveCounterfactualSimulator
from .pcif_situation_causal import GenerativeObservationWorldModel, PCIFCausalTemporalEngine
from .strategy_fabric import CPGNode, CognitiveProcessGraph

VALID_REASONING_PARADIGMS = frozenset({
    "neural",
    "symbolic",
    "probabilistic",
    "mathematical",
    "causal",
    "algorithmic",
    "simulation",
    "scientific",
})

PARADIGM_TO_CPG_KIND: Dict[str, str] = {
    "neural": "situation_modeling",
    "symbolic": "math_solving",
    "probabilistic": "belief_estimation",
    "mathematical": "math_solving",
    "causal": "causal_analysis",
    "algorithmic": "planning",
    "simulation": "counterfactual_sim",
    "scientific": "hypothesis_generation",
}


@dataclass
class CognitiveProgram:
    program_id: str
    task_id: str
    problem_class: str
    architecture_label: str
    reasoning_methods: List[str]
    capability_dependencies: List[Tuple[str, str]]
    selected_solvers: List[str]
    agent_topology: List[str]
    data_requirements: List[str]
    evidence_requirements: List[str]
    verification_strategy: List[str]
    resource_budgets: Dict[str, float]
    recovery_conditions: List[str]
    stopping_criteria: List[str]
    cpg: CognitiveProcessGraph
    score: float = 0.0
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("CognitiveProgram NEVER grants execution authorization")
        for rm in self.reasoning_methods:
            if rm not in VALID_REASONING_PARADIGMS:
                raise ValueError(f"Unsupported reasoning paradigm: {rm}")


class CognitiveArchitectureCompiler:
    """Compiles a problem objective + requirements into a bounded CognitiveProgram & valid CPG."""

    def __init__(self, *, max_nodes: int = 12, max_specialists: int = 4) -> None:
        self.max_nodes = max(3, max_nodes)
        self.max_specialists = max(1, max_specialists)

    def compile(
        self,
        *,
        program_id: str,
        task_id: str,
        problem_class: str,
        architecture_label: str,
        reasoning_methods: List[str],
        selected_solvers: List[str],
        agent_topology: List[str],
        verification_strategy: List[str],
        resource_budgets: Optional[Dict[str, float]] = None,
        data_requirements: Optional[List[str]] = None,
        evidence_requirements: Optional[List[str]] = None,
        recovery_conditions: Optional[List[str]] = None,
        stopping_criteria: Optional[List[str]] = None,
    ) -> CognitiveProgram:
        bounded_methods = list(dict.fromkeys(reasoning_methods))[: self.max_nodes - 2]
        bounded_agents = list(dict.fromkeys(agent_topology))[: self.max_specialists]
        cpg = CognitiveProcessGraph(task_id=task_id)

        deps: List[Tuple[str, str]] = []
        prev_nid: Optional[str] = None
        for idx, method in enumerate(bounded_methods):
            if method not in VALID_REASONING_PARADIGMS:
                raise ValueError(f"Invalid reasoning paradigm: {method}")
            nid = f"step_{idx}_{method}"
            cpg.add_node(
                CPGNode(
                    node_id=nid,
                    parent_task_id=task_id,
                    kind=PARADIGM_TO_CPG_KIND[method],
                    purpose=f"Execute {method} reasoning stage",
                    input_contract="task_context",
                    output_contract=f"{method}_artifact",
                    required_capabilities=list(selected_solvers[:2] or [method]),
                    expected_cost=0.15,
                    risk_score=0.1,
                    is_execution_permission=False,
                )
            )
            if prev_nid is not None:
                cpg.add_edge(prev_nid, "depends_on", nid)
                deps.append((prev_nid, nid))
            prev_nid = nid

        ver_nid = "independent_verification"
        cpg.add_node(
            CPGNode(
                node_id=ver_nid,
                parent_task_id=task_id,
                kind="verification",
                purpose="; ".join(verification_strategy or ["verify_outputs"]),
                input_contract="reasoning_artifacts",
                output_contract="verified_cognitive_result",
                is_execution_permission=False,
            )
        )
        if prev_nid is not None:
            cpg.add_edge(prev_nid, "verifies", ver_nid)
            deps.append((prev_nid, ver_nid))

        ok_cpg, msg_cpg = cpg.validate()
        if not ok_cpg:
            raise ValueError(f"Compiled CPG invalid: {msg_cpg}")

        return CognitiveProgram(
            program_id=program_id,
            task_id=task_id,
            problem_class=problem_class,
            architecture_label=architecture_label,
            reasoning_methods=bounded_methods,
            capability_dependencies=deps,
            selected_solvers=list(selected_solvers),
            agent_topology=bounded_agents,
            data_requirements=list(data_requirements or ["task_inputs"]),
            evidence_requirements=list(evidence_requirements or ["verification_artifact"]),
            verification_strategy=list(verification_strategy or ["independent_check"]),
            resource_budgets=dict(resource_budgets or {"max_cost": 5.0, "max_tokens": 8000.0}),
            recovery_conditions=list(recovery_conditions or ["fallback_to_deterministic_baseline"]),
            stopping_criteria=list(stopping_criteria or ["verification_passed_or_budget_exhausted"]),
            cpg=cpg,
            is_authorization_grant=False,
        )


class RecursiveStrategySynthesisEngine:
    """Synthesizes, recursively refines (bounded), and selects problem-specific CognitivePrograms."""

    def __init__(self, compiler: Optional[CognitiveArchitectureCompiler] = None, *, max_refinement_depth: int = 2) -> None:
        self.compiler = compiler or CognitiveArchitectureCompiler()
        self.max_refinement_depth = max(1, min(3, max_refinement_depth))

    def discover_required_paradigms(self, *, problem_class: str, features: Dict[str, Any]) -> List[str]:
        methods: List[str] = []
        if problem_class == "mathematical" or features.get("symbolic_constraints"):
            methods.extend(["symbolic", "mathematical"])
        if features.get("optimization_objective") or features.get("needs_code_synthesis"):
            methods.append("algorithmic")
        if features.get("causal_question") or problem_class == "scientific":
            methods.extend(["causal", "scientific"])
        if features.get("uncertainty", 0.0) > 0.25:
            methods.append("probabilistic")
        if features.get("consequential") or problem_class == "strategic":
            methods.append("simulation")
        if not methods or features.get("unstructured_intent"):
            methods.insert(0, "neural")
        return list(dict.fromkeys(methods))

    def _score_program(self, prog: CognitiveProgram, *, features: Dict[str, Any], budget_limit: float) -> float:
        needed = set(self.discover_required_paradigms(problem_class=prog.problem_class, features=features))
        covered = len(needed & set(prog.reasoning_methods)) / max(1, len(needed))
        cost = 0.15 * len(prog.reasoning_methods) + 0.10 * len(prog.agent_topology)
        risk_bonus = 0.25 if any("counterexample" in v or "proof" in v for v in prog.verification_strategy) else 0.05
        if cost > budget_limit:
            return -10.0
        return round(1.5 * covered + risk_bonus - 0.35 * cost, 6)

    def synthesize_architecture(
        self,
        *,
        task_id: str,
        problem_class: str,
        features: Dict[str, Any],
        budget_limit: float = 2.0,
    ) -> Dict[str, Any]:
        discovered = self.discover_required_paradigms(problem_class=problem_class, features=features)
        candidates_specs = [
            {
                "label": "minimal_direct",
                "methods": discovered[:1] or ["neural"],
                "solvers": ["fast_solver"],
                "agents": [],
                "ver": ["sanity_check"],
            },
            {
                "label": "tailored_hybrid",
                "methods": discovered,
                "solvers": ["math_engine", "bayesian_filter", "causal_world"],
                "agents": ["mathematical_scientist", "independent_verifier"] if problem_class == "mathematical" else ["scientific_investigator", "causal_scientist", "independent_verifier"],
                "ver": ["counterexample_search", "numerical_stress"],
            },
            {
                "label": "heavy_collective",
                "methods": list(dict.fromkeys(discovered + ["probabilistic", "simulation"])),
                "solvers": ["math_engine", "program_synthesizer", "causal_world", "pareto_ctrl"],
                "agents": ["chief_reasoning_analyst", "mathematical_scientist", "adversarial_reviewer", "independent_verifier"],
                "ver": ["proof_check", "counterexample_search", "replication"],
            },
        ]

        compiled: List[CognitiveProgram] = []
        for idx, spec in enumerate(candidates_specs):
            p = self.compiler.compile(
                program_id=f"prog_{task_id}_{spec['label']}_{idx}",
                task_id=task_id,
                problem_class=problem_class,
                architecture_label=spec["label"],
                reasoning_methods=spec["methods"],
                selected_solvers=spec["solvers"],
                agent_topology=spec["agents"],
                verification_strategy=spec["ver"],
                resource_budgets={"max_cost": budget_limit},
            )
            p.score = self._score_program(p, features=features, budget_limit=budget_limit)
            compiled.append(p)

        # Bounded recursive refinement: prune agents if best exceeds budget or refine weakest coverage
        depth = 0
        best = max(compiled, key=lambda c: c.score)
        while depth < self.max_refinement_depth and best.score < 0.0:
            depth += 1
            pruned = self.compiler.compile(
                program_id=f"prog_{task_id}_refined_d{depth}",
                task_id=task_id,
                problem_class=problem_class,
                architecture_label=f"refined_bounded_d{depth}",
                reasoning_methods=best.reasoning_methods[:2],
                selected_solvers=best.selected_solvers[:1],
                agent_topology=best.agent_topology[:1],
                verification_strategy=best.verification_strategy[:1],
                resource_budgets={"max_cost": budget_limit},
            )
            pruned.score = self._score_program(pruned, features=features, budget_limit=budget_limit)
            compiled.append(pruned)
            best = max(compiled, key=lambda c: c.score)

        return {
            "selected_program": best,
            "candidates_evaluated": [{"program_id": c.program_id, "label": c.architecture_label, "score": c.score} for c in compiled],
            "refinement_iterations": depth,
            "discovered_paradigms": discovered,
        }


class HybridReasoningEngine:
    """Executes coordinated multi-paradigm reasoning over existing V24-V27 engines."""

    def __init__(
        self,
        *,
        math_engine: Optional[MathEngine] = None,
        causal_engine: Optional[PCIFCausalTemporalEngine] = None,
        world_model: Optional[GenerativeObservationWorldModel] = None,
        synthesizer: Optional[ProgramSynthesizer] = None,
        prover: Optional[TheoremProofEngine] = None,
        simulator: Optional[PredictiveCounterfactualSimulator] = None,
        science: Optional[ScientificDiscoveryEngine] = None,
    ) -> None:
        self.math = math_engine or MathEngine()
        self.causal = causal_engine or PCIFCausalTemporalEngine()
        self.world = world_model or GenerativeObservationWorldModel()
        self.synthesizer = synthesizer or ProgramSynthesizer()
        self.prover = prover or TheoremProofEngine()
        self.simulator = simulator or PredictiveCounterfactualSimulator()
        self.science = science or ScientificDiscoveryEngine()

    def execute_program(
        self,
        *,
        program: CognitiveProgram,
        payloads: Dict[str, Any],
    ) -> Dict[str, Any]:
        outputs: Dict[str, Any] = {}
        for paradigm in program.reasoning_methods:
            if paradigm == "mathematical" and "linear_system" in payloads:
                A, b = payloads["linear_system"]
                outputs["mathematical"] = self.math.solve_linear_system(A, b)
            elif paradigm == "probabilistic" and "bayes_filter" in payloads:
                bf = payloads["bayes_filter"]
                outputs["probabilistic"] = self.world.filter_belief_state(
                    prior_dist=bf["prior"],
                    likelihoods_given_obs=bf["likelihoods"],
                )
            elif paradigm == "symbolic" and "poly_identity" in payloads:
                lhs, rhs = payloads["poly_identity"]
                outputs["symbolic"] = asdict(
                    self.prover.prove_polynomial_identity(
                        theorem_id=f"th_{program.task_id}",
                        statement="symbolic_polynomial_identity",
                        lhs_coeffs=lhs,
                        rhs_coeffs=rhs,
                    )
                )
            elif paradigm == "causal" and "causal_samples" in payloads:
                cs = payloads["causal_samples"]
                outputs["causal"] = self.causal.assess_association_vs_intervention(
                    samples=cs["samples"],
                    treatment=cs["treatment"],
                    outcome=cs["outcome"],
                    do_values=cs["do_values"],
                    base_exogenous=cs["base_exogenous"],
                    backdoor_adjusted=cs.get("backdoor_adjusted", True),
                )
            elif paradigm == "algorithmic" and "cegis_spec" in payloads:
                spec = payloads["cegis_spec"]
                art = self.synthesizer.synthesize_scalar_rule(
                    program_id=f"syn_{program.task_id}",
                    spec_fn=spec["spec_fn"],
                    seed_inputs=spec["seed_inputs"],
                )
                outputs["algorithmic"] = {"status": art.verification_status, "converged": art.cegis_result.converged}
            elif paradigm == "simulation" and "sim_pair" in payloads:
                sp = payloads["sim_pair"]
                ev = self.simulator.compare_actions(
                    scenario_id=f"sim_{program.task_id}",
                    initial_state=sp["state"],
                    action_a=sp["action_a"],
                    action_b=sp["action_b"],
                    transition_model=self.world.transition_model,
                    value_fn=sp["value_fn"],
                )
                outputs["simulation"] = asdict(ev)
            elif paradigm == "scientific" and "experiment" in payloads:
                ex = payloads["experiment"]
                rec = self.science.run_and_record_experiment(
                    investigation_id=f"inv_{program.task_id}",
                    hypothesis_id=ex["hypothesis_id"],
                    prior_probs=ex["prior"],
                    likelihoods_for_observed=ex["likelihoods"],
                    samples=ex["samples"],
                    finding_kind=ex.get("finding_kind", "EMPIRICAL"),
                    seed=ex.get("seed", 7),
                    analysis_procedure="ricf_hybrid",
                    assumptions=ex.get("assumptions", ["controlled"]),
                )
                outputs["scientific"] = asdict(rec)
            else:
                outputs[paradigm] = {"status": "APPLIED_PATTERN", "paradigm": paradigm}

        return {
            "program_id": program.program_id,
            "executed_paradigms": list(outputs.keys()),
            "paradigm_outputs": outputs,
            "is_authorization_grant": False,
        }
