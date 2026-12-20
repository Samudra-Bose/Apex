"""V27 PCIF Stages 1-4: Unified Situation Model (over GCW/CSF/WorldStateProjection),
Generative State+Observation World Model P(s'|s,a,c,theta) & P(o|s,theta),
PCIF Causal & Counterfactual Engine, and 7-Component Uncertainty Decomposition.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

from .contracts import TaskLifecycleState
from .csf_epistemic import CognitiveStateFabric, EvidenceDependencyGraph
from .global_workspace import GCWSnapshot, GlobalCognitiveWorkspace, StateEstimate
from .gwsif_planning_uncertainty import ModelUncertaintyMonitor, OODAssessment
from .gwsif_world_dynamics import (
    ActionSchema,
    DynamicCausalWorld,
    TransitionModel,
    WorldStateProjection,
    WorldStateSnapshot,
)
from .situation_epistemic import SituationItem, SituationModel, UncertaintyDecomposition


@dataclass
class PCIFSituationEnvelope:
    situation_id: str
    task_id: str
    revision: int
    observed_facts: List[str]
    inferred_states: Dict[str, Any]
    predictions: List[Dict[str, Any]]
    hypothetical_assumptions: List[str]
    unknowns: List[str]
    dependencies: List[str]
    situation_model: SituationModel
    state_estimate: StateEstimate
    gcw_snapshot: Optional[GCWSnapshot] = None
    world_snapshot: Optional[WorldStateSnapshot] = None
    is_derived_projection: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("Situation projection never authorizes execution")


class UnifiedSituationEngine:
    """Derives versioned PCIFSituationEnvelope & StateEstimate over GCW, CSF, and WorldStateProjection."""

    def __init__(
        self,
        *,
        gcw: Optional[GlobalCognitiveWorkspace] = None,
        world_projection: Optional[WorldStateProjection] = None,
    ) -> None:
        self.gcw = gcw or GlobalCognitiveWorkspace()
        self.world_projection = world_projection or WorldStateProjection()
        self._revision_seq = 0

    def build_situation(
        self,
        *,
        task_id: str,
        user_intent: str,
        observed_facts: List[str],
        inferred_states: Dict[str, Any],
        predictions: Optional[List[Dict[str, Any]]] = None,
        assumptions: Optional[List[str]] = None,
        constraints: Optional[List[str]] = None,
        dependencies: Optional[List[str]] = None,
        unknowns: Optional[List[str]] = None,
        task_state: Optional[TaskLifecycleState] = None,
        fabric: Optional[CognitiveStateFabric] = None,
        evidence_graph: Optional[EvidenceDependencyGraph] = None,
        project_id: str = "default",
    ) -> PCIFSituationEnvelope:
        self._revision_seq += 1
        sm = SituationModel(
            task_id=task_id,
            user_intent=user_intent,
            desired_outcomes=[user_intent],
            constraints=list(constraints or []),
            dependencies=list(dependencies or []),
            unknown_variables=list(unknowns or []),
            comprehension_summary=f"rev={self._revision_seq} obs={len(observed_facts)} unk={len(unknowns or [])}",
        )
        for idx, fact in enumerate(observed_facts):
            sm.add_item(SituationItem(f"obs_{idx}", "direct_observation", fact, f"obs_ref:{idx}", 0.95))
        for idx, hyp in enumerate(assumptions or ()):
            sm.add_item(SituationItem(f"hyp_{idx}", "assumption", hyp, f"hyp_ref:{idx}", 0.5))

        gcw_snap: Optional[GCWSnapshot] = None
        if task_state is not None or fabric is not None:
            ok_proj, res_proj = self.gcw.project(
                task_state=task_state,
                fabric=fabric,
                evidence_graph=evidence_graph,
            )
            if ok_proj and isinstance(res_proj, GCWSnapshot):
                gcw_snap = res_proj

        world_snap = self.world_projection.project(
            snapshot_id=f"pcif_w_{task_id}_{self._revision_seq}",
            project_id=project_id,
            assumptions=assumptions,
            required_keys=unknowns,
        )

        # Conservative Bayesian state estimate over independent evidence count
        indep_count = len(observed_facts)
        contrad_count = len(world_snap.contradictions)
        stale_count = len(world_snap.stale_entity_ids)
        post = (indep_count + 1.0) / (indep_count + 2.0 + contrad_count)
        ent = -post * math.log2(max(1e-9, post)) - (1.0 - post) * math.log2(max(1e-9, 1.0 - post))
        est = StateEstimate(
            claim_id=f"state_{task_id}",
            posterior_probability=round(post, 6),
            entropy_bits=round(ent, 6),
            independent_support=indep_count,
            unresolved_contradictions=contrad_count,
            stale_belief_count=stale_count,
            epistemic_status="derived_verified_support" if indep_count >= 1 and contrad_count == 0 else "uncertain",
            uncertainty_note="observational_and_hypothetical_layers_kept_separate",
        )
        return PCIFSituationEnvelope(
            situation_id=f"sit_{task_id}_{self._revision_seq}",
            task_id=task_id,
            revision=self._revision_seq,
            observed_facts=list(observed_facts),
            inferred_states=dict(inferred_states),
            predictions=list(predictions or []),
            hypothetical_assumptions=list(assumptions or []),
            unknowns=sorted(set(list(unknowns or []) + list(world_snap.unknowns))),
            dependencies=list(dependencies or []),
            situation_model=sm,
            state_estimate=est,
            gcw_snapshot=gcw_snap,
            world_snapshot=world_snap,
            is_derived_projection=True,
            is_authorization_grant=False,
        )


@dataclass
class ModelPrediction:
    prediction_id: str
    model_id: str
    model_version: str
    predicted_state: Dict[str, float]
    uncertainty_by_var: Dict[str, float]
    assumptions: List[str]
    evidence_refs: List[str]
    validity_domain: str
    is_simulation: bool = True


class GenerativeObservationWorldModel:
    """Pairs TransitionModel P(s_{t+1}|s_t,a_t,c_t,theta) with ObservationModel P(o_t|s_t,theta)."""

    def __init__(
        self,
        *,
        transition_model: Optional[TransitionModel] = None,
        validity_domain: str = "bounded_local_state_space",
        assumptions: Optional[List[str]] = None,
    ) -> None:
        self.transition_model = transition_model or TransitionModel(model_id="pcif_tm", model_version="27.0")
        self.validity_domain = validity_domain
        self.assumptions = list(assumptions or ["markov_local_context", "calibrated_noise"])
        self.version_history: List[str] = [self.transition_model.model_version]

    def predict_transition(
        self,
        *,
        prediction_id: str,
        state: Dict[str, float],
        action: ActionSchema,
        context: Optional[Dict[str, float]] = None,
        evidence_refs: Optional[List[str]] = None,
    ) -> ModelPrediction:
        # Apply explicit context modulation c_t before transition prediction
        ctx_state = dict(state)
        for ck, cv in (context or {}).items():
            ctx_state[f"ctx:{ck}"] = float(cv)
        tr = self.transition_model.predict(
            state=ctx_state,
            action=action,
            assumptions=self.assumptions,
        )
        return ModelPrediction(
            prediction_id=prediction_id,
            model_id=self.transition_model.model_id,
            model_version=self.transition_model.model_version,
            predicted_state=tr.predicted_post_state,
            uncertainty_by_var=tr.uncertainty_by_var,
            assumptions=tr.assumptions,
            evidence_refs=list(evidence_refs or []),
            validity_domain=self.validity_domain,
            is_simulation=True,
        )

    @staticmethod
    def filter_belief_state(
        *,
        prior_dist: Dict[str, float],
        likelihoods_given_obs: Dict[str, float],
    ) -> Dict[str, Any]:
        """Discrete Bayesian observation update P(s_t | o_t) proportional to P(o_t | s_t, theta) P(s_t)."""
        unnorm = {
            h: max(0.0, float(p)) * max(0.0, float(likelihoods_given_obs.get(h, 0.0)))
            for h, p in prior_dist.items()
        }
        total = sum(unnorm.values())
        if total <= 1e-12:
            norm = dict(prior_dist)
        else:
            norm = {h: round(v / total, 6) for h, v in unnorm.items()}
        ent = -sum(p * math.log2(p) for p in norm.values() if p > 1e-12)
        map_state = max(norm, key=lambda k: norm[k]) if norm else None
        return {
            "posterior": norm,
            "map_state": map_state,
            "entropy_bits": round(ent, 6),
        }


@dataclass(frozen=True)
class CounterfactualResult:
    counterfactual_id: str
    treatment_var: str
    factual_observed: Dict[str, float]
    do_value: float
    counterfactual_state: Dict[str, float]
    individual_effect: Dict[str, float]
    identified: bool
    assumptions: List[str]
    is_simulation: bool = True


class PCIFCausalTemporalEngine:
    """Extends DynamicCausalWorld separating association, identified do() intervention, and counterfactuals."""

    def __init__(self, causal_world: Optional[DynamicCausalWorld] = None) -> None:
        self.causal_world = causal_world or DynamicCausalWorld()

    def assess_association_vs_intervention(
        self,
        *,
        samples: List[Dict[str, float]],
        treatment: str,
        outcome: str,
        do_values: Dict[str, float],
        base_exogenous: Dict[str, float],
        backdoor_adjusted: bool = True,
    ) -> Dict[str, Any]:
        corr = self.causal_world.observational_association(samples, treatment, outcome)
        ok_dag, msg_dag = self.causal_world.validate_causal_structure()
        if not ok_dag or not backdoor_adjusted:
            return {
                "identified": False,
                "reason": msg_dag if not ok_dag else "unadjusted_confounding_risk",
                "observational_correlation": corr,
                "interventional_state": None,
                "epistemic_warning": "Correlation observed; interventional claim withheld without backdoor identification",
            }
        iv = self.causal_world.intervene_do(
            do_values=do_values,
            base_exogenous=base_exogenous,
            treatment=treatment,
            outcome=outcome,
        )
        return {
            "identified": True,
            "observational_correlation": corr,
            "interventional_state": iv["post_intervention_state"],
            "confounders_checked": iv["confounders"],
            "touches_irreversible": iv["touches_irreversible"],
            "is_simulation": True,
        }

    def evaluate_counterfactual(
        self,
        *,
        counterfactual_id: str,
        observed: Dict[str, float],
        do_var: str,
        new_val: float,
        target_vars: List[str],
        identified: bool = True,
        assumptions: Optional[List[str]] = None,
    ) -> CounterfactualResult:
        if not identified:
            return CounterfactualResult(
                counterfactual_id=counterfactual_id,
                treatment_var=do_var,
                factual_observed=dict(observed),
                do_value=new_val,
                counterfactual_state={},
                individual_effect={},
                identified=False,
                assumptions=list(assumptions or ["unidentified_structural_equations"]),
                is_simulation=True,
            )
        cf_state = self.causal_world.causal_model.counterfactual(
            observed=observed,
            do_var=do_var,
            new_val=new_val,
        )
        ite = {
            v: round(float(cf_state.get(v, 0.0)) - float(observed.get(v, 0.0)), 6)
            for v in target_vars
        }
        return CounterfactualResult(
            counterfactual_id=counterfactual_id,
            treatment_var=do_var,
            factual_observed=dict(observed),
            do_value=new_val,
            counterfactual_state=cf_state,
            individual_effect=ite,
            identified=True,
            assumptions=list(assumptions or ["structural_equation_invertibility"]),
            is_simulation=True,
        )


class PCIFUncertaintyEngine:
    """7-component uncertainty decomposition over UncertaintyDecomposition + ModelUncertaintyMonitor."""

    def __init__(self, ood_monitor: Optional[ModelUncertaintyMonitor] = None) -> None:
        self.ood_monitor = ood_monitor or ModelUncertaintyMonitor()

    def decompose(
        self,
        *,
        state: Dict[str, float],
        aleatoric: float,
        epistemic: float,
        measurement: float,
        model_disagreement: float,
        missing_info_count: int,
        conflicting_evidence_count: int,
        observed_residual: Optional[float] = None,
        abstain_threshold: float = 0.55,
    ) -> Dict[str, Any]:
        ood: OODAssessment = self.ood_monitor.assess(
            state=state,
            ensemble_disagreement=model_disagreement,
            observed_residual=observed_residual,
        )
        decomp = UncertaintyDecomposition(
            aleatoric=round(float(aleatoric), 6),
            epistemic=round(float(epistemic), 6),
            missing_information_count=int(missing_info_count),
            model_disagreement=round(float(model_disagreement), 6),
            method_supported=not ood.abstain_model,
            note="decomposed_uncertainty_never_conflated",
        )
        total_reducible = float(epistemic) + float(measurement) + float(model_disagreement)
        abstain = ood.abstain_model or (total_reducible > abstain_threshold) or (conflicting_evidence_count > 0 and missing_info_count > 1)
        recommended_action = (
            "request_information_or_fallback"
            if abstain
            else ("acquire_info" if missing_info_count > 0 or epistemic > 0.30 else "proceed_governed")
        )
        return {
            "decomposition": decomp.to_dict(),
            "measurement_uncertainty": round(float(measurement), 6),
            "distribution_shift_detected": ood.drift_detected or (not ood.in_support),
            "ood_assessment": asdict(ood),
            "conflicting_evidence_count": int(conflicting_evidence_count),
            "total_reducible_uncertainty": round(total_reducible, 6),
            "abstain_recommended": abstain,
            "recommended_action": recommended_action,
        }
