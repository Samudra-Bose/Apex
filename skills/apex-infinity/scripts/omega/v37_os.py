"""V37 Singular AI, RKHS Latent Embedding, Stochastic HJB Control & Mean-Field Consensus OS.

Layers cleanly atop V36ApexIntelligenceOS (`self.v36 -> V35 -> ... -> V20`), sharing one
CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v37_mean_field_control import (
    ApproximateHJBPolicyEvaluator,
    MeanFieldMultiAgentConsensus,
)
from .v37_rkhs_latent import (
    KernelRidgeRKHSRegressor,
    OrthogonalAlternatingFactorizer,
)

V37_SINGULAR_STAGES: Tuple[str, ...] = (
    "MEAN_FIELD_BELIEF_CONSENSUS",
    "RKHS_FUNCTIONAL_APPROXIMATION",
    "ALS_LATENT_AFFINITY_FACTORIZATION",
    "STOCHASTIC_HJB_POLICY_EVALUATION",
    "DELEGATE_V36_APEX_INTELLIGENCE",
    "LEDGER_SETTLEMENT",
)


class V37SingularCognitiveOS:
    """Apex V37 Singular Unified Cognitive, Mathematical ML, Game & Control OS."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        registry: Optional[CapabilityRegistry] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
        )
        self.ctx.register_layer("v37", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v36: Optional[Any] = None
        self.rkhs = KernelRidgeRKHSRegressor
        self.als = OrthogonalAlternatingFactorizer
        self.hjb = ApproximateHJBPolicyEvaluator
        self.consensus = MeanFieldMultiAgentConsensus

    @property
    def v36(self) -> Any:
        if self._v36 is None:
            from .v36_os import V36ApexIntelligenceOS

            self._v36 = V36ApexIntelligenceOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v36

    @v36.setter
    def v36(self, value: Any) -> None:
        self._v36 = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v37":
            return self
        return self.v36.get_layer(v)

    def orchestrate_v37(
        self,
        *,
        task_id: str,
        objective: str,
        problem_class: str = "engineering",
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        verified_outcome: bool = True,
        predicted_confidence: Optional[float] = None,
        failure_count: int = 0,
        # V37 Specialized Payloads
        consensus_spec: Optional[Dict[str, Any]] = None,
        rkhs_spec: Optional[Dict[str, Any]] = None,
        als_spec: Optional[Dict[str, Any]] = None,
        hjb_spec: Optional[Dict[str, Any]] = None,
        # Downward V36 Payloads
        v36_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v37_mode": "REFUSED",
                "v37_stages_executed": [],
                "is_authorization_grant": False,
                "v37_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v37_payload = any(
            x is not None for x in (consensus_spec, rkhs_spec, als_spec, hjb_spec, v36_kwargs)
        )

        fast = try_fast_reflex_dispatch(
            top_version=37,
            t0=t0,
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            has_payload=has_v37_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = []
        engines_out: Dict[str, Any] = {}

        if consensus_spec is not None:
            stages_executed.append("MEAN_FIELD_BELIEF_CONSENSUS")
            engines_out["mean_field_consensus"] = self.consensus.converge(
                consensus_spec["agents"],
                consensus_spec["edges"],
                consensus_spec["initial_beliefs"],
                rounds=int(consensus_spec.get("rounds", 40)),
            )

        if rkhs_spec is not None:
            stages_executed.append("RKHS_FUNCTIONAL_APPROXIMATION")
            krr = self.rkhs(
                reg_lambda=float(rkhs_spec.get("reg_lambda", 1e-2)),
                gamma=float(rkhs_spec.get("gamma", 0.5)),
            )
            fit_res = krr.fit(rkhs_spec["x_rows"], rkhs_spec["y_vals"])
            pred_res = krr.predict(rkhs_spec["query"]) if rkhs_spec.get("query") is not None else None
            engines_out["rkhs_kernel_ridge"] = {"fit": fit_res, "prediction": pred_res}

        if als_spec is not None:
            stages_executed.append("ALS_LATENT_AFFINITY_FACTORIZATION")
            engines_out["als_factorization"] = self.als.factorize(
                als_spec["observed_matrix"],
                rank=int(als_spec.get("rank", 2)),
                reg=float(als_spec.get("reg", 0.05)),
                iters=int(als_spec.get("iters", 25)),
            )

        if hjb_spec is not None:
            stages_executed.append("STOCHASTIC_HJB_POLICY_EVALUATION")
            engines_out["hjb_stochastic_control"] = self.hjb.solve_1d(**hjb_spec)

        stages_executed.append("DELEGATE_V36_APEX_INTELLIGENCE")
        v36_params = dict(v36_kwargs or {})
        v36_res = self.v36.orchestrate_v36(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty if "uncertainty" not in v36_params else float(v36_params.pop("uncertainty")),
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v36_params,
        )

        accepted = bool(v36_res.get("accepted", False))
        stages_executed.append("LEDGER_SETTLEMENT")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v37_singular_cognitive_cycle",
                execution_id=str(v36_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "engines_invoked": sorted(engines_out.keys()),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v36_res,
            "accepted": accepted,
            "v37_mode": "SINGULAR_V37",
            "v37_stages_executed": stages_executed,
            "v37_engines": engines_out,
            "is_authorization_grant": False,
            "v37_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
