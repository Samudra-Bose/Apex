"""V25 GWSIF Stages 1-4: Typed World State, Generative Action/Transition Models,
Temporal-Causal World Dynamics, and Generative Future-State & Scenario Engine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from .collective_temporal import TemporalCausalModel
from .sovereignty_v2 import CausalModel, brier_score
from .v22_persistence import V22OperationalStore
from .world_model_x import DynamicWorldModel, SemanticEntity, SemanticWorldModel

ALLOWED_RELATION_TYPES = frozenset({
    "depends_on",
    "causes",
    "precedes",
    "blocks",
    "contains",
    "mitigates",
})

ALLOWED_TRANSITION_MODES = frozenset({"deterministic", "probabilistic", "state_space"})


@dataclass
class WorldEntity:
    entity_id: str
    kind: str
    project_id: str = "default"
    properties: Dict[str, Any] = field(default_factory=dict)
    observed_at: int = 0
    valid_until: Optional[int] = None
    uncertainty: float = 0.0
    provenance: str = "observed"
    is_derived: bool = True


@dataclass
class WorldRelation:
    relation_id: str
    source_id: str
    target_id: str
    relation_type: str
    project_id: str = "default"
    strength: float = 1.0
    lag_steps: int = 0
    evidence_refs: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.relation_type not in ALLOWED_RELATION_TYPES:
            raise ValueError(f"Unsupported relation_type: {self.relation_type}")
        if self.lag_steps < 0:
            raise ValueError("lag_steps must be >= 0")


@dataclass
class WorldStateSnapshot:
    snapshot_id: str
    project_id: str
    revision: int
    entities: Dict[str, WorldEntity]
    relations: List[WorldRelation]
    assumptions: List[str]
    unknowns: List[str]
    stale_entity_ids: List[str]
    contradictions: List[Dict[str, Any]]
    summary_metrics: Dict[str, float]
    projected_at: int
    is_derived_projection: bool = True


class WorldStateProjection:
    """Derived typed world-state projection from SemanticWorldModel / V22OperationalStore.

    Preserves project isolation, detects stale/contradictory claims, and strictly
    separates correlation/precedence ('precedes') from causal assertions ('causes').
    """

    def __init__(self, semantic_world: Optional[SemanticWorldModel] = None) -> None:
        self.semantic_world = semantic_world or SemanticWorldModel()
        self._entities: Dict[Tuple[str, str], WorldEntity] = {}
        self._relations: Dict[Tuple[str, str], WorldRelation] = {}
        self._revisions: Dict[str, int] = {}

    def upsert_entity(self, entity: WorldEntity) -> int:
        key = (entity.project_id, entity.entity_id)
        self._entities[key] = entity
        self.semantic_world.upsert_entity(
            SemanticEntity(
                entity_id=f"{entity.project_id}:{entity.entity_id}",
                kind=entity.kind,
                properties=dict(entity.properties),
                valid=True,
            )
        )
        self._revisions[entity.project_id] = self._revisions.get(entity.project_id, 0) + 1
        return self._revisions[entity.project_id]

    def add_relation(self, rel: WorldRelation) -> int:
        # Never upgrade sequential 'precedes' into 'causes' implicitly
        self._relations[(rel.project_id, rel.relation_id)] = rel
        self._revisions[rel.project_id] = self._revisions.get(rel.project_id, 0) + 1
        return self._revisions[rel.project_id]

    def import_bitemporal_facts(
        self,
        store: V22OperationalStore,
        *,
        project_id: str,
        as_of_valid: str | int = 0,
        now_step: int = 0,
    ) -> int:
        imported = 0
        facts = store.query_as_of(project_id=project_id, valid_at=as_of_valid)
        for fact in facts:
            conf = fact.get("confidence")
            unc = 0.5 if conf is None else max(0.0, min(1.0, 1.0 - float(conf)))
            ent = WorldEntity(
                entity_id=str(fact["entity"]),
                kind="bitemporal_fact",
                project_id=project_id,
                properties={str(fact["predicate"]): fact["claim_value"]},
                observed_at=now_step,
                uncertainty=unc,
                provenance=",".join(fact.get("evidence_refs", [])) or "v22_store",
                is_derived=True,
            )
            self.upsert_entity(ent)
            imported += 1
        return imported

    def project(
        self,
        *,
        snapshot_id: str,
        project_id: str = "default",
        now_step: int = 0,
        staleness_ttl: int = 50,
        required_keys: Optional[Iterable[str]] = None,
        assumptions: Optional[List[str]] = None,
    ) -> WorldStateSnapshot:
        entities = {
            eid: ent
            for (pid, eid), ent in self._entities.items()
            if pid == project_id
        }
        relations = [
            rel
            for (pid, _rid), rel in self._relations.items()
            if pid == project_id
        ]

        stale_ids: List[str] = []
        for eid, ent in sorted(entities.items()):
            expired = ent.valid_until is not None and now_step > ent.valid_until
            aged = (now_step - ent.observed_at) > staleness_ttl
            if expired or aged:
                stale_ids.append(eid)

        contradictions: List[Dict[str, Any]] = []
        edge_map: Dict[Tuple[str, str], Set[str]] = {}
        for rel in relations:
            edge_map.setdefault((rel.source_id, rel.target_id), set()).add(rel.relation_type)
        for (src, dst), kinds in sorted(edge_map.items()):
            if "blocks" in kinds and "mitigates" in kinds:
                contradictions.append({
                    "kind": "relation_conflict",
                    "source_id": src,
                    "target_id": dst,
                    "relations": sorted(kinds),
                })

        for eid, ent in sorted(entities.items()):
            if ent.properties.get("conflicting_values"):
                contradictions.append({
                    "kind": "property_conflict",
                    "entity_id": eid,
                    "details": list(ent.properties["conflicting_values"]),
                })

        unknowns: List[str] = []
        known_prop_keys: Set[str] = set()
        for ent in entities.values():
            known_prop_keys.update(ent.properties.keys())
        for rk in required_keys or ():
            if rk not in entities and rk not in known_prop_keys:
                unknowns.append(rk)

        numeric_vals: List[float] = []
        for ent in entities.values():
            for k, v in ent.properties.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    numeric_vals.append(float(v))

        summary = {
            "entity_count": float(len(entities)),
            "relation_count": float(len(relations)),
            "causal_relation_count": float(sum(1 for r in relations if r.relation_type == "causes")),
            "precedes_relation_count": float(sum(1 for r in relations if r.relation_type == "precedes")),
            "stale_count": float(len(stale_ids)),
            "contradiction_count": float(len(contradictions)),
            "mean_uncertainty": (
                sum(e.uncertainty for e in entities.values()) / len(entities) if entities else 0.0
            ),
            "numeric_signal_mean": sum(numeric_vals) / len(numeric_vals) if numeric_vals else 0.0,
        }
        return WorldStateSnapshot(
            snapshot_id=snapshot_id,
            project_id=project_id,
            revision=self._revisions.get(project_id, 0),
            entities=entities,
            relations=relations,
            assumptions=list(assumptions or []),
            unknowns=unknowns,
            stale_entity_ids=stale_ids,
            contradictions=contradictions,
            summary_metrics=summary,
            projected_at=now_step,
            is_derived_projection=True,
        )


@dataclass
class ActionSchema:
    action_id: str
    name: str
    domain: str = "engineering"
    preconditions: Dict[str, Callable[[Dict[str, float]], bool]] = field(default_factory=dict)
    effects: Dict[str, float] = field(default_factory=dict)
    reversible: bool = True
    risk_tier: str = "R0"
    expected_duration_ms: float = 25.0
    parameter_bounds: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    requires_authorization: bool = True
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ActionSchema is predictive metadata only and never an authorization grant")


@dataclass
class TransitionResult:
    action_id: str
    preconditions_met: bool
    pre_state: Dict[str, float]
    predicted_post_state: Dict[str, float]
    uncertainty_by_var: Dict[str, float]
    probability: float
    assumptions: List[str]
    model_id: str
    model_version: str
    is_simulation: bool = True


class TransitionModel:
    """Generative action-effect and state-space transition model."""

    def __init__(
        self,
        *,
        model_id: str = "tm_default",
        model_version: str = "25.0",
        mode: str = "deterministic",
        dynamic_world: Optional[DynamicWorldModel] = None,
        uncertainty_floor: float = 0.05,
        irreversible_vars: Optional[Set[str]] = None,
    ) -> None:
        if mode not in ALLOWED_TRANSITION_MODES:
            raise ValueError(f"Invalid mode: {mode}")
        self.model_id = model_id
        self.model_version = model_version
        self.mode = mode
        self.dynamic_world = dynamic_world
        self.uncertainty_floor = float(uncertainty_floor)
        self.irreversible_vars: Set[str] = set(irreversible_vars or set())
        self.calibration_error_ewma: float = 0.0

    def check_preconditions(self, action: ActionSchema, state: Dict[str, float]) -> Tuple[bool, List[str]]:
        failed: List[str] = []
        for pname, pred in action.preconditions.items():
            try:
                if not pred(state):
                    failed.append(pname)
            except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError, RuntimeError):
                failed.append(pname)
        for var, (lo, hi) in action.parameter_bounds.items():
            val = state.get(var)
            if val is not None and not (lo <= val <= hi):
                failed.append(f"bound:{var}")
        return (len(failed) == 0, failed)

    def predict(
        self,
        *,
        state: Dict[str, float],
        action: ActionSchema,
        control: Optional[Dict[str, float]] = None,
        assumptions: Optional[List[str]] = None,
    ) -> TransitionResult:
        ok, failed = self.check_preconditions(action, state)
        pre = dict(state)
        post = dict(state)
        unc: Dict[str, float] = {k: self.uncertainty_floor for k in pre}

        if ok:
            if self.mode == "state_space" and self.dynamic_world is not None:
                ctrl = control if control is not None else dict(action.effects)
                post = self.dynamic_world.step(pre, ctrl)
            else:
                for var, delta in action.effects.items():
                    post[var] = float(post.get(var, 0.0)) + float(delta)
            for k in post:
                base_u = self.uncertainty_floor + self.calibration_error_ewma
                if self.mode == "probabilistic":
                    base_u = min(0.95, base_u * 1.5 + 0.05)
                unc[k] = round(base_u, 6)
            prob = max(0.05, min(0.99, 1.0 - self.calibration_error_ewma))
        else:
            prob = 0.0

        return TransitionResult(
            action_id=action.action_id,
            preconditions_met=ok,
            pre_state=pre,
            predicted_post_state=post,
            uncertainty_by_var=unc,
            probability=prob,
            assumptions=list(assumptions or []) + ([f"failed:{f}" for f in failed] if failed else []),
            model_id=self.model_id,
            model_version=self.model_version,
            is_simulation=True,
        )

    def validate_action_effects(
        self,
        *,
        action: ActionSchema,
        pre_state: Dict[str, float],
        observed_post_state: Dict[str, float],
        tolerance: float = 0.15,
    ) -> Dict[str, Any]:
        pred = self.predict(state=pre_state, action=action)
        errors: Dict[str, float] = {}
        for k, obs_val in observed_post_state.items():
            pred_val = pred.predicted_post_state.get(k, pre_state.get(k, 0.0))
            errors[k] = round(float(obs_val) - float(pred_val), 6)
        max_abs_err = max((abs(v) for v in errors.values()), default=0.0)
        mean_abs_err = sum(abs(v) for v in errors.values()) / len(errors) if errors else 0.0
        matched = pred.preconditions_met and max_abs_err <= tolerance
        return {
            "action_id": action.action_id,
            "matched": matched,
            "preconditions_met": pred.preconditions_met,
            "errors": errors,
            "max_abs_error": round(max_abs_err, 6),
            "mean_abs_error": round(mean_abs_err, 6),
        }


@dataclass
class CausalHypothesisCard:
    hypothesis_id: str
    treatment: str
    outcome: str
    lag_steps: int
    identification_assumptions: List[str]
    backdoor_adjustment_set: Set[str]
    falsification_criterion: str
    mechanism_kind: str = "structural"
    confidence: float = 0.5
    falsified: bool = False

    def is_identifiable(self) -> bool:
        return bool(self.identification_assumptions) and bool(self.falsification_criterion.strip())


class DynamicCausalWorld:
    """Extends CausalModel and TemporalCausalModel to separate intervention from correlation."""

    def __init__(
        self,
        causal_model: Optional[CausalModel] = None,
        temporal_model: Optional[TemporalCausalModel] = None,
        irreversible_vars: Optional[Set[str]] = None,
    ) -> None:
        self.causal_model = causal_model or CausalModel(variables=[], edges=[])
        self.temporal_model = temporal_model or TemporalCausalModel()
        self.irreversible_vars: Set[str] = set(irreversible_vars or set())
        self.hypotheses: Dict[str, CausalHypothesisCard] = {}

    def register_hypothesis(self, card: CausalHypothesisCard) -> None:
        self.hypotheses[card.hypothesis_id] = card

    def validate_causal_structure(self) -> Tuple[bool, str]:
        return self.causal_model.validate_acyclic()

    def observational_association(
        self,
        samples: List[Dict[str, float]],
        x_var: str,
        y_var: str,
    ) -> float:
        xs = [float(s.get(x_var, 0.0)) for s in samples]
        ys = [float(s.get(y_var, 0.0)) for s in samples]
        if len(xs) < 2:
            return 0.0
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        vx = sum((x - mx) ** 2 for x in xs)
        vy = sum((y - my) ** 2 for y in ys)
        denom = math.sqrt(vx * vy)
        return round(cov / denom, 6) if denom > 1e-12 else 0.0

    def intervene_do(
        self,
        *,
        do_values: Dict[str, float],
        base_exogenous: Dict[str, float],
        treatment: Optional[str] = None,
        outcome: Optional[str] = None,
    ) -> Dict[str, Any]:
        ok, msg = self.validate_causal_structure()
        if not ok:
            raise ValueError(f"Cyclic causal graph rejected: {msg}")
        confounders = (
            sorted(self.causal_model.find_confounders(treatment, outcome))
            if treatment and outcome and treatment in self.causal_model.variables and outcome in self.causal_model.variables
            else []
        )
        post = self.causal_model.intervene(do_values=do_values, base_exogenous=base_exogenous)
        touched_irreversible = [v for v in do_values if v in self.irreversible_vars]
        return {
            "do_values": dict(do_values),
            "post_intervention_state": post,
            "confounders": confounders,
            "touches_irreversible": bool(touched_irreversible),
            "irreversible_vars": touched_irreversible,
            "is_simulation": True,
        }

    def propagate_temporal(
        self,
        *,
        initial_history: List[Dict[str, float]],
        intervention_step: int,
        interventions: Dict[str, float],
        horizon: int = 3,
    ) -> Dict[str, Any]:
        rollout = self.temporal_model.rollout_counterfactual(
            initial_history=initial_history,
            intervention_step=intervention_step,
            interventions=interventions,
            horizon=horizon,
        )
        rollout["is_simulation"] = True
        return rollout


@dataclass
class TrajectoryStep:
    step_idx: int
    action_id: str
    state: Dict[str, float]
    uncertainty: float
    step_cost: float
    risk_score: float
    is_simulation: bool = True


@dataclass
class TrajectoryRollout:
    rollout_id: str
    model_id: str
    model_version: str
    model_family: str
    steps: List[TrajectoryStep]
    terminal_state: Dict[str, float]
    total_cost: float
    cumulative_risk: float
    feasibility_ok: bool
    assumptions: List[str]
    is_simulation: bool = True


@dataclass
class ScenarioEnsembleResult:
    ensemble_id: str
    rollouts_by_family: Dict[str, List[TrajectoryRollout]]
    family_summaries: Dict[str, Dict[str, float]]
    incomparable_families: bool
    disagreement_score: float
    calibration_metrics: Dict[str, float]
    is_simulation: bool = True


def compute_log_loss(probs: List[float], outcomes: List[int]) -> float:
    if not probs or len(probs) != len(outcomes):
        return 0.0
    total = 0.0
    for p, y in zip(probs, outcomes):
        pc = max(1e-6, min(1.0 - 1e-6, float(p)))
        total += -(y * math.log(pc) + (1 - y) * math.log(1.0 - pc))
    return round(total / len(probs), 6)


def compute_ece(probs: List[float], outcomes: List[int], n_bins: int = 5) -> float:
    if not probs or len(probs) != len(outcomes):
        return 0.0
    ece = 0.0
    n = len(probs)
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        idx = [
            i for i, p in enumerate(probs)
            if (p >= lo and p < hi) or (b == n_bins - 1 and p == 1.0)
        ]
        if not idx:
            continue
        avg_p = sum(probs[i] for i in idx) / len(idx)
        avg_y = sum(outcomes[i] for i in idx) / len(idx)
        ece += (len(idx) / n) * abs(avg_p - avg_y)
    return round(ece, 6)


def calibration_summary(probs: List[float], outcomes: List[int]) -> Dict[str, float]:
    return {
        "brier": round(brier_score(probs, outcomes), 6) if probs and len(probs) == len(outcomes) else 0.0,
        "log_loss": compute_log_loss(probs, outcomes),
        "ece": compute_ece(probs, outcomes),
        "n": float(len(probs)),
    }


class GenerativeFutureEngine:
    """Bounded future-state rollout and scenario ensemble generator (simulation-tagged)."""

    def __init__(self, *, max_depth: int = 6, max_branches: int = 12) -> None:
        self.max_depth = max(1, max_depth)
        self.max_branches = max(1, max_branches)

    def rollout_trajectory(
        self,
        *,
        rollout_id: str,
        initial_state: Dict[str, float],
        actions: List[ActionSchema],
        transition_model: TransitionModel,
        model_family: str = "deterministic",
        cost_fn: Optional[Callable[[Dict[str, float], ActionSchema], float]] = None,
        risk_fn: Optional[Callable[[Dict[str, float], ActionSchema], float]] = None,
    ) -> TrajectoryRollout:
        bounded_actions = actions[: self.max_depth]
        cur_state = dict(initial_state)
        steps: List[TrajectoryStep] = []
        assumptions: List[str] = []
        total_cost = 0.0
        cum_risk = 0.0
        feasible = True

        for idx, act in enumerate(bounded_actions):
            tr = transition_model.predict(state=cur_state, action=act)
            if not tr.preconditions_met:
                feasible = False
                assumptions.extend(tr.assumptions)
                break
            sc = float(cost_fn(tr.predicted_post_state, act)) if cost_fn else (act.expected_duration_ms / 100.0)
            rk = float(risk_fn(tr.predicted_post_state, act)) if risk_fn else (0.6 if not act.reversible else 0.15)
            unc = sum(tr.uncertainty_by_var.values()) / max(1, len(tr.uncertainty_by_var))
            steps.append(
                TrajectoryStep(
                    step_idx=idx,
                    action_id=act.action_id,
                    state=dict(tr.predicted_post_state),
                    uncertainty=round(unc, 6),
                    step_cost=round(sc, 6),
                    risk_score=round(rk, 6),
                    is_simulation=True,
                )
            )
            cur_state = dict(tr.predicted_post_state)
            total_cost += sc
            cum_risk = max(cum_risk, rk)
            assumptions.extend(tr.assumptions)

        return TrajectoryRollout(
            rollout_id=rollout_id,
            model_id=transition_model.model_id,
            model_version=transition_model.model_version,
            model_family=model_family,
            steps=steps,
            terminal_state=cur_state,
            total_cost=round(total_cost, 6),
            cumulative_risk=round(cum_risk, 6),
            feasibility_ok=feasible,
            assumptions=sorted(set(assumptions)),
            is_simulation=True,
        )

    def simulate_ensemble(
        self,
        *,
        ensemble_id: str,
        initial_state: Dict[str, float],
        action_sequences: List[List[ActionSchema]],
        models_by_family: Dict[str, TransitionModel],
        target_var: str = "progress",
        calibration_probs: Optional[List[float]] = None,
        calibration_outcomes: Optional[List[int]] = None,
    ) -> ScenarioEnsembleResult:
        bounded_seqs = action_sequences[: self.max_branches]
        by_family: Dict[str, List[TrajectoryRollout]] = {}
        summaries: Dict[str, Dict[str, float]] = {}

        for fam, tm in models_by_family.items():
            fam_rollouts: List[TrajectoryRollout] = []
            for s_idx, seq in enumerate(bounded_seqs):
                ro = self.rollout_trajectory(
                    rollout_id=f"{ensemble_id}_{fam}_{s_idx}",
                    initial_state=initial_state,
                    actions=seq,
                    transition_model=tm,
                    model_family=fam,
                )
                fam_rollouts.append(ro)
            by_family[fam] = fam_rollouts
            feasible_ro = [r for r in fam_rollouts if r.feasibility_ok]
            vals = [float(r.terminal_state.get(target_var, 0.0)) for r in feasible_ro]
            summaries[fam] = {
                "feasible_count": float(len(feasible_ro)),
                "mean_target": round(sum(vals) / len(vals), 6) if vals else 0.0,
                "min_target": round(min(vals), 6) if vals else 0.0,
                "max_target": round(max(vals), 6) if vals else 0.0,
            }

        # Never silently average incomparable families: compute inter-family disagreement explicitly
        fam_means = [v["mean_target"] for v in summaries.values() if v["feasible_count"] > 0]
        disagreement = round(max(fam_means) - min(fam_means), 6) if len(fam_means) >= 2 else 0.0
        cal = (
            calibration_summary(calibration_probs, calibration_outcomes)
            if calibration_probs is not None and calibration_outcomes is not None
            else {"brier": 0.0, "log_loss": 0.0, "ece": 0.0, "n": 0.0}
        )
        return ScenarioEnsembleResult(
            ensemble_id=ensemble_id,
            rollouts_by_family=by_family,
            family_summaries=summaries,
            incomparable_families=len(models_by_family) > 1,
            disagreement_score=disagreement,
            calibration_metrics=cal,
            is_simulation=True,
        )
