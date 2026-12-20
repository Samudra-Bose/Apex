"""GA-02 & GA-03: Generative World Model (CWM-X) and Experimental Intelligence Engine (EIE)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ami import SolverRegistry
from .csf_epistemic import EvidenceDependencyGraph
from .sovereignty_v2 import CausalModel


# --- GA-02: CWM-X (Semantic, Epistemic, Causal, Dynamic, Self-World + Model Competition) ---

@dataclass
class SemanticEntity:
    entity_id: str
    kind: str
    properties: Dict[str, Any] = field(default_factory=dict)
    relations: List[Tuple[str, str]] = field(default_factory=list)  # (rel, target_id)
    valid: bool = True


class SemanticWorldModel:
    def __init__(self) -> None:
        self.entities: Dict[str, SemanticEntity] = {}

    def upsert_entity(self, entity: SemanticEntity) -> None:
        self.entities[entity.entity_id] = entity

    def neighbors(self, entity_id: str, rel_filter: Optional[str] = None) -> List[str]:
        ent = self.entities.get(entity_id)
        if not ent or not ent.valid:
            return []
        return [tgt for rel, tgt in ent.relations if rel_filter is None or rel == rel_filter]


class DynamicWorldModel:
    """State transition model x_{t+1} = f(x_t, u_t, theta) + eps_t."""

    def __init__(
        self,
        transition_fn: Callable[[Dict[str, float], Dict[str, float], Dict[str, float]], Dict[str, float]],
        theta: Optional[Dict[str, float]] = None,
        process_noise_std: float = 0.0,
    ) -> None:
        self.transition_fn = transition_fn
        self.theta = dict(theta or {})
        self.process_noise_std = max(0.0, process_noise_std)

    def step(self, state: Dict[str, float], control: Dict[str, float]) -> Dict[str, float]:
        return self.transition_fn(dict(state), dict(control), dict(self.theta))

    def rollout(self, initial_state: Dict[str, float], controls: List[Dict[str, float]]) -> List[Dict[str, float]]:
        traj = [dict(initial_state)]
        cur = dict(initial_state)
        for u in controls:
            cur = self.step(cur, u)
            traj.append(cur)
        return traj


@dataclass
class SelfWorldModel:
    """Evidence-backed model of APEX's own runtime, tools, boundaries, and failure modes."""

    available_tools: List[str] = field(default_factory=list)
    permission_boundaries: List[str] = field(default_factory=list)
    tool_reliability: Dict[str, float] = field(default_factory=dict)
    known_limitations: List[str] = field(default_factory=list)

    def record_tool_outcome(self, tool_name: str, succeeded: bool, alpha: float = 0.2) -> float:
        prev = self.tool_reliability.get(tool_name, 0.5)
        obs = 1.0 if succeeded else 0.0
        updated = round((1.0 - alpha) * prev + alpha * obs, 4)
        self.tool_reliability[tool_name] = updated
        return updated


@dataclass
class CompetingModelEntry:
    model_id: str
    assumptions: List[str]
    provenance: str
    predictive_error: float
    falsified: bool = False
    independent_tests_passed: int = 0


class ModelCompetitionRegistry:
    """Maintains M = {M_1, ..., M_k} and selects models surviving independent predictions & falsification."""

    def __init__(self) -> None:
        self.models: Dict[str, CompetingModelEntry] = {}

    def register(self, entry: CompetingModelEntry) -> None:
        self.models[entry.model_id] = entry

    def mark_falsified(self, model_id: str) -> None:
        if model_id in self.models:
            self.models[model_id].falsified = True

    def select_best(self) -> Optional[CompetingModelEntry]:
        eligible = [m for m in self.models.values() if not m.falsified]
        if not eligible:
            return None
        return min(eligible, key=lambda m: (m.predictive_error, -m.independent_tests_passed))


class GenerativeWorldModel:
    """CWM-X integrating Semantic, Epistemic, Causal, Dynamic, Self-World, and Model Competition."""

    def __init__(self, causal_model: Optional[CausalModel] = None) -> None:
        self.semantic = SemanticWorldModel()
        self.epistemic = EvidenceDependencyGraph()
        self.causal = causal_model or CausalModel(variables=[], edges=[])
        self.dynamic: Optional[DynamicWorldModel] = None
        self.self_world = SelfWorldModel()
        self.competition = ModelCompetitionRegistry()


# --- GA-03: Experimental Intelligence Engine (EIE) ---

@dataclass(frozen=True)
class HypothesisSpec:
    hypothesis_id: str
    statement: str
    prior_prob: float
    fragile_assumptions: List[str] = field(default_factory=list)
    falsifying_observation: str = ""


@dataclass(frozen=True)
class ExperimentCandidate:
    experiment_id: str
    expected_info_gain: float
    cost: float
    risk: float
    distinguishes: List[str] = field(default_factory=list)


class ExperimentalIntelligenceEngine:
    """Computes information gain, Bayesian experimental utility, D-optimal Fisher scores, and falsification probes."""

    def __init__(self) -> None:
        self._solver = SolverRegistry()

    def compute_information_gain(
        self,
        prior_probs: List[float],
        outcome_likelihoods: List[List[float]],
    ) -> float:
        """IG(a) = H(B_t) - E[H(B_{t+1}|a)] for discrete hypotheses and discrete outcomes."""
        h_prior_res = self._solver.solve_shannon_entropy(prior_probs)
        if not h_prior_res.get("valid"):
            raise ValueError(h_prior_res.get("error", "invalid_prior"))
        h_prior = float(h_prior_res["entropy_bits"])

        num_outcomes = len(outcome_likelihoods[0]) if outcome_likelihoods else 0
        expected_post_h = 0.0
        for y_idx in range(num_outcomes):
            joint = [prior_probs[h_idx] * outcome_likelihoods[h_idx][y_idx] for h_idx in range(len(prior_probs))]
            p_y = sum(joint)
            if p_y <= 0.0:
                continue
            post = [j / p_y for j in joint]
            h_post = float(self._solver.solve_shannon_entropy(post)["entropy_bits"])
            expected_post_h += p_y * h_post
        return round(max(0.0, h_prior - expected_post_h), 6)

    def select_experiment(
        self,
        candidates: List[ExperimentCandidate],
        lam: float = 0.2,
        mu: float = 0.3,
    ) -> Optional[ExperimentCandidate]:
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda c: c.expected_info_gain - (lam * c.cost) - (mu * c.risk),
        )

    def d_optimal_score(self, fisher_matrix: List[List[float]]) -> float:
        """Compute log det(F(a)) via Gaussian elimination for small SPD Fisher matrices."""
        n = len(fisher_matrix)
        if n == 0 or any(len(row) != n for row in fisher_matrix):
            raise ValueError("fisher_matrix_must_be_nonempty_square")
        mat = [[float(v) for v in row] for row in fisher_matrix]
        det = 1.0
        for i in range(n):
            pivot = mat[i][i]
            if abs(pivot) < 1e-12:
                return float("-inf")
            det *= pivot
            for j in range(i + 1, n):
                factor = mat[j][i] / pivot
                for k in range(i, n):
                    mat[j][k] -= factor * mat[i][k]
        if det <= 0.0:
            return float("-inf")
        return round(math.log(det), 6)

    def generate_falsification_probes(self, hypothesis: HypothesisSpec) -> List[str]:
        probes: List[str] = []
        if hypothesis.falsifying_observation:
            probes.append(f"observe_for:{hypothesis.falsifying_observation}")
        for assump in hypothesis.fragile_assumptions:
            probes.append(f"stress_test_assumption:{assump}")
        probes.append(f"check_confounders_for:{hypothesis.hypothesis_id}")
        return probes
