"""V26 GPSDF Stages 7-8, 10 & 15: Reproducible Scientific Discovery (Fisher/EVSI/Bayes/Provenance),
Analogical Knowledge Transfer with Negative-Transfer Guards, Collective Scientific Reasoning
(Counterexamples Refute Majorities), and Resource & Governance Guards.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .gpsdf_problem_math import FormalProblemModel
from .gwsif_world_dynamics import DynamicCausalWorld
from .science_engine import SCIENTIFIC_STAGES, ScientificInvestigation
from .sovereignty_v2 import compute_evsi
from .world_model_x import ExperimentCandidate, ExperimentalIntelligenceEngine

VALID_FINDING_KINDS = frozenset({"THEORETICAL", "SIMULATED", "EMPIRICAL"})


@dataclass
class ExperimentProvenanceRecord:
    experiment_id: str
    investigation_id: str
    hypothesis_id: str
    finding_kind: str  # THEORETICAL | SIMULATED | EMPIRICAL
    seed: int
    dataset_fingerprint: str
    analysis_procedure: str
    assumptions: List[str]
    confounders_checked: List[str]
    fisher_info: float
    evsi: float
    posterior_probs: List[float]
    replications: int = 1
    reproducible: bool = True
    causal_identified: bool = False

    def __post_init__(self) -> None:
        if self.finding_kind not in VALID_FINDING_KINDS:
            raise ValueError(f"Invalid finding_kind: {self.finding_kind}")


class ScientificDiscoveryEngine:
    """Unifies ScientificInvestigation, Bayesian updates, Fisher information, EVSI, and provenance."""

    def __init__(
        self,
        *,
        eie: Optional[ExperimentalIntelligenceEngine] = None,
        causal_world: Optional[DynamicCausalWorld] = None,
    ) -> None:
        self.eie = eie or ExperimentalIntelligenceEngine()
        self.causal_world = causal_world or DynamicCausalWorld()
        self.investigations: Dict[str, ScientificInvestigation] = {}
        self.records: List[ExperimentProvenanceRecord] = []

    @staticmethod
    def fisher_information_bernoulli(p: float, n: int) -> float:
        pc = max(1e-4, min(1.0 - 1e-4, float(p)))
        return round(float(max(1, n)) / (pc * (1.0 - pc)), 6)

    @staticmethod
    def fisher_information_gaussian(sigma: float, n: int) -> float:
        s = max(1e-6, float(sigma))
        return round(float(max(1, n)) / (s * s), 6)

    @staticmethod
    def fingerprint_dataset(samples: List[Any]) -> str:
        raw = json.dumps(samples, sort_keys=True, default=str, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def _advance_to_stage(inv: ScientificInvestigation, target_stage: str) -> None:
        cur_idx = SCIENTIFIC_STAGES.index(inv.stage)
        target_idx = SCIENTIFIC_STAGES.index(target_stage)
        for stage in SCIENTIFIC_STAGES[cur_idx + 1 : target_idx + 1]:
            ok, _ = inv.advance_stage(stage)
            if not ok:
                break

    def design_sequential_experiment(
        self,
        *,
        investigation_id: str,
        question: str,
        prior_probs: List[float],
        outcome_likelihoods: List[List[float]],
        max_eu_with_sample: float,
        max_eu_prior: float,
        probe_cost: float,
        probe_risk: float,
        sample_size: int = 20,
        assumed_p: float = 0.5,
    ) -> Dict[str, Any]:
        inv = self.investigations.setdefault(
            investigation_id,
            ScientificInvestigation(investigation_id=investigation_id, question=question),
        )
        inv.experimental_design = f"bayesian_evsi_n{sample_size}_seed_bound"
        self._advance_to_stage(inv, "EXPERIMENT")

        info_gain = self.eie.compute_information_gain(prior_probs, outcome_likelihoods)
        evsi = compute_evsi(max_eu_with_sample, max_eu_prior, probe_cost)
        fisher = self.fisher_information_bernoulli(assumed_p, sample_size)
        cand = ExperimentCandidate(
            experiment_id=f"exp_{investigation_id}",
            expected_info_gain=info_gain,
            cost=probe_cost,
            risk=probe_risk,
            distinguishes=[f"H{i}" for i in range(len(prior_probs))],
        )
        sel = self.eie.select_experiment([cand]) if evsi > 0 else None
        return {
            "investigation_id": investigation_id,
            "run_experiment": sel is not None and evsi > 0,
            "evsi": round(evsi, 6),
            "expected_info_gain": round(info_gain, 6),
            "fisher_information": fisher,
            "recommended_sample_size": sample_size,
        }

    def run_and_record_experiment(
        self,
        *,
        investigation_id: str,
        hypothesis_id: str,
        prior_probs: List[float],
        likelihoods_for_observed: List[float],
        samples: List[Any],
        finding_kind: str,
        seed: int,
        analysis_procedure: str,
        assumptions: List[str],
        confounders_checked: Optional[List[str]] = None,
        causal_intervention_performed: bool = False,
        replication_fn: Optional[Callable[[int], List[Any]]] = None,
    ) -> ExperimentProvenanceRecord:
        if finding_kind not in VALID_FINDING_KINDS:
            raise ValueError(f"Unsupported finding_kind: {finding_kind}")

        # Exact normalized Bayesian posterior update: P(H_i | D) \propto P(H_i) * P(D | H_i)
        unnorm = [max(0.0, float(p)) * max(0.0, float(l)) for p, l in zip(prior_probs, likelihoods_for_observed)]
        z = sum(unnorm)
        posterior = [round(u / z, 6) for u in unnorm] if z > 0 else list(prior_probs)

        reproducible = True
        replications = 1
        if replication_fn is not None:
            rep = replication_fn(seed)
            reproducible = (rep == samples)
            replications = 2

        inv = self.investigations.setdefault(
            investigation_id,
            ScientificInvestigation(investigation_id=investigation_id, question=hypothesis_id),
        )
        inv.reproducible = reproducible
        inv.confounders = list(confounders_checked or [])
        inv.add_evidence("observed_data" if finding_kind == "EMPIRICAL" else "model_hypothesis", f"{analysis_procedure}:post={posterior}")
        self._advance_to_stage(inv, "ANALYSIS")

        rec = ExperimentProvenanceRecord(
            experiment_id=f"rec_{investigation_id}_{len(self.records) + 1}",
            investigation_id=investigation_id,
            hypothesis_id=hypothesis_id,
            finding_kind=finding_kind,
            seed=seed,
            dataset_fingerprint=self.fingerprint_dataset(samples),
            analysis_procedure=analysis_procedure,
            assumptions=list(assumptions),
            confounders_checked=list(confounders_checked or []),
            fisher_info=self.fisher_information_bernoulli(posterior[0] if posterior else 0.5, max(1, len(samples))),
            evsi=0.0,
            posterior_probs=posterior,
            replications=replications,
            reproducible=reproducible,
            # Correlation never proves causation; causal claim requires intervention or checked backdoor
            causal_identified=(causal_intervention_performed and finding_kind == "EMPIRICAL"),
        )
        self.records.append(rec)
        return rec


@dataclass(frozen=True)
class AnalogicalSchema:
    schema_id: str
    math_structure: str
    required_assumptions: Set[str]
    forbidden_conditions: Set[str]
    transformation_summary: str
    verified_procedure_id: str
    provenance_ref: str


class AnalogicalKnowledgeEngine:
    """Transfers validated mathematical/algorithmic schemas only when assumptions match."""

    def __init__(self) -> None:
        self.schemas: Dict[str, AnalogicalSchema] = {}

    def register_schema(self, schema: AnalogicalSchema) -> None:
        self.schemas[schema.schema_id] = schema

    def match_and_transfer(
        self,
        *,
        problem: FormalProblemModel,
        target_conditions: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        conds = set(a.lower() for a in problem.assumptions) | set(c.lower() for c in (target_conditions or set()))
        best_match: Optional[AnalogicalSchema] = None
        rejected: List[Dict[str, Any]] = []

        for sc in self.schemas.values():
            if sc.math_structure != problem.math_structure:
                continue
            req = {r.lower() for r in sc.required_assumptions}
            forb = {f.lower() for f in sc.forbidden_conditions}
            violated_forb = sorted(conds & forb)
            missing_req = sorted(req - conds)
            if violated_forb or missing_req:
                rejected.append({
                    "schema_id": sc.schema_id,
                    "negative_transfer_blocked": True,
                    "violated_forbidden": violated_forb,
                    "missing_assumptions": missing_req,
                })
                continue
            best_match = sc
            break

        return {
            "transfer_approved": best_match is not None,
            "matched_schema": asdict(best_match) if best_match else None,
            "rejected_transfers": rejected,
        }


@dataclass(frozen=True)
class ScientificSubmission:
    submission_id: str
    contributor_id: str
    claim: str
    evidence_sources: List[str]
    verified: bool
    error_bound: float
    reproducible: bool = True
    counterexample: Optional[Any] = None


class CollectiveScientificReasoner:
    """Evaluates specialist formulations by proof/verification/evidence — counterexamples refute majorities."""

    def adjudicate(self, submissions: List[ScientificSubmission]) -> Dict[str, Any]:
        if not submissions:
            return {"status": "INSUFFICIENT_INFORMATION", "winner": None, "refuted_claims": []}

        refuted_claims: Set[str] = set()
        counterexamples_by_claim: Dict[str, Any] = {}
        for sub in submissions:
            if sub.counterexample is not None:
                refuted_claims.add(sub.claim)
                counterexamples_by_claim[sub.claim] = sub.counterexample

        viable = [
            s for s in submissions
            if s.claim not in refuted_claims and s.verified and s.reproducible
        ]
        if not viable:
            return {
                "status": "INCONCLUSIVE" if not refuted_claims else "DISPROVED_BY_COUNTEREXAMPLE",
                "winner": None,
                "refuted_claims": sorted(refuted_claims),
                "counterexamples": counterexamples_by_claim,
            }

        winner = min(
            viable,
            key=lambda s: (s.error_bound, -len(set(s.evidence_sources))),
        )
        return {
            "status": "VERIFIED",
            "winner": asdict(winner),
            "refuted_claims": sorted(refuted_claims),
            "counterexamples": counterexamples_by_claim,
            "majority_overridden_by_counterexample": bool(refuted_claims),
        }


class ResourceGovernanceGuard:
    """Enforces search/compute budgets & blocks unauthorized execution or authority confusion."""

    def check_budget(
        self,
        *,
        steps_used: int,
        max_steps: int,
        tokens_used: int = 0,
        max_tokens: int = 100000,
    ) -> Tuple[bool, str]:
        if steps_used > max_steps:
            return False, "SEARCH_BUDGET_EXHAUSTED"
        if tokens_used > max_tokens:
            return False, "SEARCH_BUDGET_EXHAUSTED"
        return True, "budget_ok"

    def verify_non_authorizing_artifact(self, artifact: Any) -> bool:
        if isinstance(artifact, dict):
            return not bool(artifact.get("is_authorization_grant", False)) and not bool(artifact.get("authorized", False))
        return not bool(getattr(artifact, "is_authorization_grant", False))
