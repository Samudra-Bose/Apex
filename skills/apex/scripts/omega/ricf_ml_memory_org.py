"""V28 RICF Stages 5-7: Deterministic ML Research & Optimization Fabric (CV/Calibration/Shift/Adversarial),
6-Layer Unified Cognitive Memory (Backed by Single V22OperationalStore & SkillTemplateLibrary),
and 11-Role Dynamic Multi-Agent Organization with Pseudo-Consensus & Dissent Guards.
"""
from __future__ import annotations

import math
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import reject_durable_secret_or_os_path  # noqa: E402

from .clof_bayesian_skills import SkillTemplateLibrary
from .clof_trace_attribution import CognitiveRunTrace, OutcomeVector
from .gpsdf_problem_math import MathEngine
from .gpsdf_science_collective import CollectiveScientificReasoner, ScientificSubmission
from .gwsif_collective_learning import CollectiveWorldReconciler, SpecialistWorldProposal
from .gwsif_planning_uncertainty import ModelUncertaintyMonitor
from .gwsif_world_dynamics import calibration_summary
from .v22_persistence import LazyStoreHolderMixin, V22OperationalStore

VALID_MEMORY_CATEGORIES = frozenset({
    "episodic",
    "semantic",
    "procedural",
    "strategic",
    "scientific",
    "causal",
    "mathematical",
    "prospective",
    "metacognitive",
    "predictive",
})

VALID_V28_ROLES = frozenset({
    "chief_reasoning_analyst",
    "mathematical_scientist",
    "ml_researcher",
    "causal_scientist",
    "world_model_researcher",
    "algorithm_architect",
    "strategic_planner",
    "scientific_investigator",
    "adversarial_reviewer",
    "independent_verifier",
    "resource_economist",
})


@dataclass(frozen=True)
class ModelDeploymentProposal:
    proposal_id: str
    model_family: str
    hyperparameters: Dict[str, Any]
    dataset_size: int
    seed: int
    baseline_mse: float
    candidate_cv_mse: float
    adversarial_mse: float
    shift_detected: bool
    beats_baseline: bool
    recommended_for_proposal: bool
    assumptions: List[str]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("ModelDeploymentProposal never grants deployment permission")


class MLResearchFabric:
    """Zero-dependency ML lifecycle: Data -> Features -> Ridge/Logistic/Ensemble -> CV -> Calibration -> Proposal."""

    def __init__(self, math_engine: Optional[MathEngine] = None) -> None:
        self.math = math_engine or MathEngine()

    def fit_ridge(self, X: List[List[float]], y: List[float], l2_reg: float = 0.1) -> List[float]:
        """Exact closed-form Ridge regression w = (X^T X + l2*I)^{-1} X^T y (with bias feature)."""
        if not X:
            return []
        d = len(X[0]) + 1
        Xa = [list(row) + [1.0] for row in X]
        A = [[0.0] * d for _ in range(d)]
        b = [0.0] * d
        for row, target in zip(Xa, y):
            for i in range(d):
                b[i] += row[i] * float(target)
                for j in range(d):
                    A[i][j] += row[i] * row[j]
        for i in range(d - 1):  # do not regularize bias term
            A[i][i] += float(l2_reg)
        A[d - 1][d - 1] += 1e-8
        sol = self.math.solve_linear_system(A, b)
        if sol.get("status") not in ("SOLVED", "APPROXIMATE"):
            return [0.0] * (d - 1) + [sum(y) / len(y)]
        return [float(w) for w in sol["solution"]]

    @staticmethod
    def predict_linear(weights: List[float], X: List[List[float]]) -> List[float]:
        return [
            sum(w * x for w, x in zip(weights[:-1], row)) + weights[-1]
            for row in X
        ]

    @staticmethod
    def fit_logistic(
        X: List[List[float]],
        y: List[int],
        *,
        l2_reg: float = 0.05,
        lr: float = 0.25,
        epochs: int = 80,
    ) -> List[float]:
        if not X:
            return []
        d = len(X[0]) + 1
        w = [0.0] * d
        n = len(X)
        for _ in range(epochs):
            grad = [0.0] * d
            for row, label in zip(X, y):
                z = sum(w[j] * row[j] for j in range(d - 1)) + w[-1]
                z = max(-20.0, min(20.0, z))
                p = 1.0 / (1.0 + math.exp(-z))
                diff = p - float(label)
                for j in range(d - 1):
                    grad[j] += diff * row[j]
                grad[d - 1] += diff
            for j in range(d - 1):
                w[j] -= lr * ((grad[j] / n) + l2_reg * w[j])
            w[d - 1] -= lr * (grad[d - 1] / n)
        return w

    @staticmethod
    def predict_logistic_probs(weights: List[float], X: List[List[float]]) -> List[float]:
        out: List[float] = []
        for row in X:
            z = sum(w * x for w, x in zip(weights[:-1], row)) + weights[-1]
            z = max(-20.0, min(20.0, z))
            out.append(round(1.0 / (1.0 + math.exp(-z)), 6))
        return out

    def run_regression_experiment(
        self,
        *,
        experiment_id: str,
        X: List[List[float]],
        y: List[float],
        l2_grid: Optional[List[float]] = None,
        k_folds: int = 4,
        seed: int = 42,
        feature_bounds: Optional[Dict[str, Tuple[float, float]]] = None,
        eval_shift_sample: Optional[Dict[str, float]] = None,
    ) -> ModelDeploymentProposal:
        """Runs seeded k-fold CV hyperparameter selection + ensemble + shift + adversarial stress vs baseline."""
        n = len(X)
        if n < 4 or len(y) != n:
            raise ValueError("Dataset requires >= 4 paired samples")

        grid = list(l2_grid or [0.01, 0.2, 2.0])
        fold_count = max(2, min(k_folds, n))

        # Mean predictor baseline CV MSE
        base_errs: List[float] = []
        cand_errs: Dict[float, List[float]] = {lam: [] for lam in grid}
        ens_errs: List[float] = []

        for f in range(fold_count):
            val_idx = {i for i in range(n) if (i % fold_count) == f}
            X_tr = [X[i] for i in range(n) if i not in val_idx]
            y_tr = [y[i] for i in range(n) if i not in val_idx]
            X_va = [X[i] for i in range(n) if i in val_idx]
            y_va = [y[i] for i in range(n) if i in val_idx]

            mean_y = sum(y_tr) / len(y_tr)
            base_errs.extend((mean_y - yt) ** 2 for yt in y_va)

            fold_preds: List[List[float]] = []
            for lam in grid:
                w = self.fit_ridge(X_tr, y_tr, l2_reg=lam)
                preds = self.predict_linear(w, X_va)
                fold_preds.append(preds)
                cand_errs[lam].extend((yp - yt) ** 2 for yp, yt in zip(preds, y_va))

            # Average ensemble across grid models
            ens_p = [sum(fp[i] for fp in fold_preds) / len(fold_preds) for i in range(len(y_va))]
            ens_errs.extend((ep - yt) ** 2 for ep, yt in zip(ens_p, y_va))

        baseline_mse = sum(base_errs) / len(base_errs)
        mse_by_lam = {lam: sum(errs) / len(errs) for lam, errs in cand_errs.items()}
        best_lam = min(mse_by_lam, key=lambda k: mse_by_lam[k])
        ens_mse = sum(ens_errs) / len(ens_errs)
        best_cv_mse = min(mse_by_lam[best_lam], ens_mse)
        family = "ridge_ensemble" if ens_mse <= mse_by_lam[best_lam] else "ridge_single"

        # Fit final model on full data solely for adversarial robustness measurement
        w_final = self.fit_ridge(X, y, l2_reg=best_lam)
        adv_X = [[val + 0.05 * ((idx % 2) * 2 - 1) for idx, val in enumerate(row)] for row in X]
        adv_preds = self.predict_linear(w_final, adv_X)
        adv_mse = sum((ap - yt) ** 2 for ap, yt in zip(adv_preds, y)) / n

        shift_detected = False
        if feature_bounds and eval_shift_sample:
            mon = ModelUncertaintyMonitor(support_bounds=feature_bounds)
            shift_detected = mon.assess(state=eval_shift_sample).abstain_model

        beats_base = best_cv_mse < baseline_mse * 0.95
        rec = beats_base and not shift_detected and math.isfinite(best_cv_mse)
        return ModelDeploymentProposal(
            proposal_id=f"ml_prop_{experiment_id}",
            model_family=family,
            hyperparameters={"best_l2": best_lam, "grid": grid, "k_folds": fold_count},
            dataset_size=n,
            seed=seed,
            baseline_mse=round(baseline_mse, 6),
            candidate_cv_mse=round(best_cv_mse, 6),
            adversarial_mse=round(adv_mse, 6),
            shift_detected=shift_detected,
            beats_baseline=beats_base,
            recommended_for_proposal=rec,
            assumptions=["linear_or_regularized_additive_signal", "iid_cv_folds"],
            is_authorization_grant=False,
        )

    def evaluate_classifier_calibration(
        self,
        *,
        X_train: List[List[float]],
        y_train: List[int],
        X_test: List[List[float]],
        y_test: List[int],
    ) -> Dict[str, Any]:
        w = self.fit_logistic(X_train, y_train)
        probs = self.predict_logistic_probs(w, X_test)
        acc = sum(1 for p, y in zip(probs, y_test) if (p >= 0.5) == (y == 1)) / max(1, len(y_test))
        cal = calibration_summary(probs, y_test)
        return {"accuracy": round(acc, 6), "calibration": cal, "weights_dim": len(w)}

    @staticmethod
    def profile_and_check_leakage(
        *,
        X_train: List[List[float]],
        y_train: List[float],
        X_test: List[List[float]],
        train_ids: Optional[List[str]] = None,
        test_ids: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        id_overlap = sorted(set(train_ids or []) & set(test_ids or []))
        tr_rows = {tuple(round(float(v), 6) for v in r) for r in X_train}
        te_rows = {tuple(round(float(v), 6) for v in r) for r in X_test}
        exact_row_overlap = len(tr_rows & te_rows)
        n_feats = len(X_train[0]) if X_train else 0
        const_feats: List[int] = []
        for j in range(n_feats):
            vals = {round(float(r[j]), 9) for r in X_train}
            if len(vals) <= 1:
                const_feats.append(j)
        # Check extreme single-feature-to-target correlation (>0.999) as target leakage indicator
        suspect_target_leak = False
        if len(X_train) >= 4 and len(y_train) == len(X_train):
            my = sum(y_train) / len(y_train)
            vy = sum((y - my) ** 2 for y in y_train)
            for j in range(n_feats):
                col = [float(r[j]) for r in X_train]
                mx = sum(col) / len(col)
                vx = sum((x - mx) ** 2 for x in col)
                den = math.sqrt(vx * vy)
                if den > 1e-12:
                    corr = abs(sum((x - mx) * (y - my) for x, y in zip(col, y_train)) / den)
                    if corr > 0.999:
                        suspect_target_leak = True
        leakage_detected = bool(id_overlap) or exact_row_overlap > 0 or suspect_target_leak
        return {
            "leakage_detected": leakage_detected,
            "id_overlap_count": len(id_overlap),
            "exact_row_overlap": exact_row_overlap,
            "constant_feature_indices": const_feats,
            "suspect_target_leak": suspect_target_leak,
        }

    @staticmethod
    def build_model_card(
        *,
        proposal: ModelDeploymentProposal,
        leakage_report: Dict[str, Any],
        calibration_metrics: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "proposal_id": proposal.proposal_id,
            "model_family": proposal.model_family,
            "hyperparameters": dict(proposal.hyperparameters),
            "dataset_size": proposal.dataset_size,
            "seed": proposal.seed,
            "baseline_mse": proposal.baseline_mse,
            "candidate_cv_mse": proposal.candidate_cv_mse,
            "adversarial_mse": proposal.adversarial_mse,
            "leakage_clean": not bool(leakage_report.get("leakage_detected", False)),
            "calibration": dict(calibration_metrics or {}),
            "assumptions": list(proposal.assumptions),
            "authorized": False,
            "is_authorization_grant": False,
        }


class UnifiedCognitiveMemory(LazyStoreHolderMixin):
    """Organizes 6 cognitive memory views over existing V22OperationalStore & SkillTemplateLibrary."""

    def __init__(
        self,
        *,
        store: Optional[V22OperationalStore] = None,
        store_provider: Optional[Callable[[], Optional[V22OperationalStore]]] = None,
        read_only_provider: Optional[Callable[[], bool]] = None,
        skills: Optional[SkillTemplateLibrary] = None,
        decay_rate: float = 0.02,
    ) -> None:
        self._store = store
        self._store_provider = store_provider
        self._read_only_provider = read_only_provider
        self.skills = skills or SkillTemplateLibrary()
        self.decay_rate = float(decay_rate)
        self._in_mem_records: List[Dict[str, Any]] = []
        self._in_mem_id_index: Dict[str, int] = {}
        self._in_mem_entity_claims: Dict[Tuple[str, str, str], Dict[str, int]] = {}
        self._in_mem_entity_totals: Dict[Tuple[str, str, str], int] = {}

    def store_memory(
        self,
        *,
        category: str,
        project_id: str,
        entity: str,
        claim_value: str,
        confidence: float,
        evidence_refs: List[str],
        age_steps: int = 0,
    ) -> Dict[str, Any]:
        if category not in VALID_MEMORY_CATEGORIES:
            raise ValueError(f"Unsupported memory category: {category}")
        reject_durable_secret_or_os_path((project_id, entity, claim_value, evidence_refs))
        decayed_conf = round(max(0.0, min(1.0, float(confidence) * math.exp(-self.decay_rate * max(0, age_steps)))), 6)
        if self._read_only_provider is not None and self._read_only_provider():
            return {
                "memory_id": None,
                "category": category,
                "project_id": project_id,
                "entity": entity,
                "claim_value": claim_value,
                "raw_confidence": float(confidence),
                "decayed_confidence": decayed_conf,
                "evidence_refs": list(evidence_refs),
                "contradiction_count": 0,
                "trusted": False,
                "persisted": False,
                "read_only_skipped": True,
            }
        if not self._in_mem_records and self._in_mem_id_index:
            self._in_mem_id_index.clear()
            self._in_mem_entity_claims.clear()
            self._in_mem_entity_totals.clear()
        entity_key = (project_id, category, entity)
        total_for_entity = self._in_mem_entity_totals.get(entity_key, 0)
        claims_map = self._in_mem_entity_claims.get(entity_key)
        same_claim_count = claims_map.get(claim_value, 0) if claims_map is not None else 0
        contradiction_count = total_for_entity - same_claim_count

        memory_id = f"mem_{uuid.uuid4().hex[:8]}"
        while memory_id in self._in_mem_id_index:
            memory_id = f"mem_{uuid.uuid4().hex[:8]}"
        rec = {
            "memory_id": memory_id,
            "category": category,
            "project_id": project_id,
            "entity": entity,
            "claim_value": claim_value,
            "raw_confidence": float(confidence),
            "decayed_confidence": decayed_conf,
            "evidence_refs": list(evidence_refs),
            "contradiction_count": contradiction_count,
            "trusted": bool(evidence_refs) and contradiction_count == 0 and decayed_conf >= 0.5,
        }
        self._in_mem_id_index[memory_id] = len(self._in_mem_records)
        self._in_mem_records.append(rec)
        self._in_mem_entity_totals[entity_key] = total_for_entity + 1
        if claims_map is None:
            self._in_mem_entity_claims[entity_key] = {claim_value: 1}
        else:
            claims_map[claim_value] = same_claim_count + 1

        persisted = False
        if self.store is not None and not getattr(self.store, "read_only", False):
            ok, _ = self.store.insert_fact(
                fact_id=rec["memory_id"],
                project_id=project_id,
                entity=f"{category}:{entity}",
                predicate="memory_claim",
                claim_value=claim_value,
                valid_from=0,
                evidence_refs=evidence_refs,
                confidence=decayed_conf,
            )
            persisted = ok
        rec["persisted"] = persisted
        return rec

    def validate_and_promote_skill(
        self,
        *,
        template_id: str,
        version: str,
        task_class: str,
        trace: CognitiveRunTrace,
        outcome: OutcomeVector,
        independent_tests_passed: bool,
        safety_violations: int = 0,
    ) -> Tuple[bool, Any]:
        if not independent_tests_passed:
            return False, "procedural_skill_requires_independent_test_verification"
        return self.skills.extract_from_run(
            template_id=template_id,
            version=version,
            task_class=task_class,
            trace=trace,
            outcome=outcome,
            safety_violations=safety_violations,
        )


class DynamicMultiAgentOrg:
    """11-role dynamic specialist organization preventing correlated consensus & preserving dissent."""

    def __init__(self) -> None:
        self.reconciler = CollectiveWorldReconciler(min_independent_sources=2)
        self.sci = CollectiveScientificReasoner()

    def build_org(self, *, problem_class: str, max_roles: int = 4) -> List[str]:
        catalog: Dict[str, List[str]] = {
            "mathematical": ["chief_reasoning_analyst", "mathematical_scientist", "algorithm_architect", "independent_verifier"],
            "ml": ["chief_reasoning_analyst", "ml_researcher", "adversarial_reviewer", "independent_verifier"],
            "scientific": ["chief_reasoning_analyst", "scientific_investigator", "causal_scientist", "independent_verifier"],
            "strategic": ["strategic_planner", "world_model_researcher", "resource_economist", "adversarial_reviewer"],
        }
        roles = catalog.get(problem_class, ["chief_reasoning_analyst", "world_model_researcher", "independent_verifier"])[:max_roles]
        for r in roles:
            if r not in VALID_V28_ROLES:
                raise ValueError(f"Unknown V28 specialist role: {r}")
        return roles

    def deliberate_with_guards(
        self,
        *,
        proposals: List[SpecialistWorldProposal],
        scientific_checks: Optional[List[ScientificSubmission]] = None,
    ) -> Dict[str, Any]:
        world_res = self.reconciler.reconcile(proposals)
        sci_res = self.sci.adjudicate(scientific_checks) if scientific_checks else None
        abstained = (not world_res.get("accepted")) and (sci_res is None or sci_res.get("status") != "VERIFIED")
        return {
            "world_reconciliation": world_res,
            "scientific_adjudication": sci_res,
            "dissent_preserved": world_res.get("unresolved_dissent", []),
            "shared_source_detected": world_res.get("shared_source_warning", False),
            "abstained": abstained,
            "executive_bypass_blocked": True,
        }
