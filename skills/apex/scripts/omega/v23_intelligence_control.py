"""V23 Stages 4-8: Model Portfolio + Abstention, Collective Topology & Strategic Foresight Engine."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from .sovereignty_v2 import compute_cvar


# --- Stage 5: Multi-Model Portfolio & Abstention Intelligence ---

MODEL_KINDS = frozenset({"llm", "math_solver", "predictive", "causal", "deterministic"})
VALID_RESULT_KINDS = frozenset({
    "probability", "confidence_score", "numerical_residual",
    "deterministic_validation", "qualitative", "abstention",
})


@dataclass(frozen=True)
class ModelResultContract:
    """Typed model result preventing incomparable score flattening."""

    model_id: str
    result_kind: str
    conclusion: str
    value: Optional[float]
    independent_sources: List[str] = field(default_factory=list)
    shared_model_family: str = "generic"
    verified: bool = True


@dataclass(frozen=True)
class ModelEntry:
    model_id: str
    model_kind: str
    supported_classes: List[str]
    reliability: float
    calibration_error: float
    cost_score: float
    latency_ms: float
    shared_evidence_refs: List[str] = field(default_factory=list)
    authorized: bool = True


class ModelPortfolioRegistry:
    """Governed portfolio distinguishing model kinds, checking independence & abstaining on disagreement."""

    def __init__(self) -> None:
        self.models: Dict[str, ModelEntry] = {}

    def register(self, entry: ModelEntry) -> Tuple[bool, str]:
        if entry.model_kind not in MODEL_KINDS:
            return False, f"invalid_model_kind:{entry.model_kind}"
        self.models[entry.model_id] = entry
        return True, "model_registered"

    def select_model(self, problem_class: str) -> Optional[ModelEntry]:
        eligible = [
            m for m in self.models.values()
            if m.authorized and (problem_class in m.supported_classes or "general" in m.supported_classes)
        ]
        if not eligible:
            return None
        return max(eligible, key=lambda m: (m.reliability - m.calibration_error - 0.2 * m.cost_score, m.model_id))

    def ensemble_evaluate(
        self,
        outputs: List[Tuple[str, str, float]],  # (model_id, conclusion, confidence)
        *,
        disagreement_threshold: float = 0.35,
        min_independent_sources: int = 1,
    ) -> Dict[str, Any]:
        if not outputs:
            return {"abstain": True, "reason": "no_model_outputs"}

        distinct_sources: Set[str] = set()
        conclusion_weights: Dict[str, float] = {}
        for mid, conclusion, conf in outputs:
            entry = self.models.get(mid)
            if not entry or not entry.authorized:
                continue
            srcs = set(entry.shared_evidence_refs or [mid])
            novel = len(srcs - distinct_sources)
            distinct_sources.update(srcs)
            if entry.calibration_error > 0.35:
                continue
            w = conf * entry.reliability * (1.0 if novel > 0 else 0.0)
            conclusion_weights[conclusion] = round(conclusion_weights.get(conclusion, 0.0) + w, 6)

        if len(distinct_sources) < min_independent_sources or not conclusion_weights:
            return {"abstain": True, "reason": "insufficient_independent_or_calibrated_models", "independent_sources": len(distinct_sources)}

        total_w = sum(conclusion_weights.values())
        best_conc = max(conclusion_weights, key=lambda k: conclusion_weights[k])
        consensus_share = conclusion_weights[best_conc] / total_w if total_w > 0 else 0.0
        disagreement = round(1.0 - consensus_share, 6)
        if disagreement > disagreement_threshold:
            return {
                "abstain": True,
                "reason": "material_model_disagreement",
                "disagreement": disagreement,
                "candidate_weights": conclusion_weights,
            }
        return {
            "abstain": False,
            "selected_conclusion": best_conc,
            "disagreement": disagreement,
            "independent_sources": len(distinct_sources),
            "candidate_weights": conclusion_weights,
        }

    def evaluate_typed_ensemble(
        self,
        results: List[ModelResultContract],
        *,
        min_independent_families: int = 1,
    ) -> Dict[str, Any]:
        """Typed model evaluation: refuses to flatten incomparable result kinds and tracks model families."""
        if not results:
            return {"abstain": True, "reason": "empty_typed_results"}
        for r in results:
            if r.result_kind not in VALID_RESULT_KINDS:
                return {"abstain": True, "reason": f"invalid_result_kind:{r.result_kind}"}
            if r.result_kind == "abstention" or not r.verified:
                return {"abstain": True, "reason": f"model_abstained_or_unverified:{r.model_id}"}

        kinds = {r.result_kind for r in results}
        if len(kinds) > 1:
            return {"abstain": True, "reason": f"incomparable_result_types:{','.join(sorted(kinds))}"}

        distinct_sources: Set[str] = set()
        distinct_families: Set[str] = set()
        conclusions: Dict[str, float] = {}
        for r in results:
            entry = self.models.get(r.model_id)
            if not entry or not entry.authorized:
                continue
            srcs = set(r.independent_sources or entry.shared_evidence_refs or [r.model_id])
            novel = len(srcs - distinct_sources)
            distinct_sources.update(srcs)
            distinct_families.add(r.shared_model_family)
            if novel == 0:
                continue
            val = float(r.value) if r.value is not None else entry.reliability
            conclusions[r.conclusion] = round(conclusions.get(r.conclusion, 0.0) + max(0.0, val), 6)

        if len(distinct_families) < min_independent_families or not conclusions:
            return {
                "abstain": True,
                "reason": "insufficient_independent_families_or_sources",
                "families": len(distinct_families),
                "sources": len(distinct_sources),
            }
        best = max(conclusions, key=lambda k: conclusions[k])
        total = sum(conclusions.values())
        disagreement = round(1.0 - (conclusions[best] / total if total > 0 else 0.0), 6)
        if disagreement > 0.35:
            return {"abstain": True, "reason": "material_typed_disagreement", "disagreement": disagreement}
        return {
            "abstain": False,
            "result_kind": next(iter(kinds)),
            "selected_conclusion": best,
            "disagreement": disagreement,
            "independent_families": len(distinct_families),
            "independent_sources": len(distinct_sources),
        }


# --- Stage 7: Collective Topology Selection ---

def select_collective_topology(
    *,
    complexity: str,
    risk: str,
    needs_independent_review: bool,
    deterministic_sufficient: bool = False,
) -> str:
    if deterministic_sufficient and risk in ("R0", "R1"):
        return "direct_local"
    if needs_independent_review or risk in ("R2", "R3"):
        return "parallel_independent"
    if complexity == "complex":
        return "hub_and_spoke"
    return "sequential_expert"


# --- Stage 8: Strategic Foresight & Contingency Engine ---

SCENARIO_CATEGORIES = frozenset({
    "expected", "optimistic", "adverse", "resource_constrained", "model_failure", "dependency_failure"
})


@dataclass(frozen=True)
class ScenarioSpec:
    scenario_id: str
    category: str
    assumptions: List[str]
    loss_samples: List[float]
    expected_utility: float
    reversible: bool


@dataclass(frozen=True)
class ContingencyPlan:
    contingency_id: str
    trigger_condition: str
    alternative_action: str
    requires_authorization: bool = True
    is_authorization_grant: bool = False


class StrategicForesightEngine:
    """Evaluates scenario portfolios with CVaR tail risk and generates non-authorizing contingencies."""

    def evaluate_portfolio(
        self,
        scenarios: List[ScenarioSpec],
        *,
        alpha_cvar: float = 0.80,
    ) -> Dict[str, Any]:
        if not scenarios:
            return {"valid": False, "reason": "empty_scenarios"}
        rows: List[Dict[str, Any]] = []
        for sc in scenarios:
            cvar = compute_cvar(sc.loss_samples, alpha=alpha_cvar) if sc.loss_samples else 1.0
            rows.append({
                "scenario_id": sc.scenario_id,
                "category": sc.category,
                "expected_utility": sc.expected_utility,
                "cvar_loss": cvar,
                "reversible": sc.reversible,
                "risk_adjusted_score": round(sc.expected_utility - 0.5 * cvar + (0.1 if sc.reversible else 0.0), 6),
            })
        best = max(rows, key=lambda r: r["risk_adjusted_score"])
        cont = ContingencyPlan(
            contingency_id=f"cont_{best['scenario_id']}",
            trigger_condition=f"cvar_loss>{best['cvar_loss']}",
            alternative_action="fallback_safe_reversible_plan",
        )
        return {"valid": True, "scenarios": rows, "preferred": best, "contingency": asdict(cont)}
