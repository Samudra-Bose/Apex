"""V36 Optimal Transport, BOCPD Changepoint, Shapley Coalition, EXP3 & PAC-Bayes OS.

Layers cleanly atop V35GrandCognitiveOS (`self.v35 -> V34 -> V33 -> ... -> V20`),
sharing one CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger,
one UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v36_optimal_transport import (
    BayesianOnlineChangepointDetector,
    EntropicSinkhornTransport,
    ShapleyCoalitionAttributor,
)
from .v36_stochastic_frontier import (
    AdversarialEXP3Bandit,
    GraphHeatKernelDiffuser,
    PACBayesGeneralizationBound,
)

V36_STAGES: Tuple[str, ...] = (
    "BOCPD_STREAM_CHANGEPOINT_SCAN",
    "SINKHORN_WASSERSTEIN_DRIFT",
    "HEAT_KERNEL_TOPOLOGY_DIFFUSION",
    "SHAPLEY_COALITION_ATTRIBUTION",
    "PAC_BAYES_RISK_CERTIFICATION",
    "EXP3_ADVERSARIAL_SELECTION",
    "DELEGATE_V35_GRAND_OS",
    "LEDGER_SETTLEMENT",
)


class V36ApexIntelligenceOS:
    """Apex V36 Autonomous Mathematical AI, Coalition Game, & Certified Cognitive OS."""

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
        self.ctx.register_layer("v36", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v35: Optional[Any] = None
        self.sinkhorn = EntropicSinkhornTransport
        self.bocpd = BayesianOnlineChangepointDetector()
        self.shapley = ShapleyCoalitionAttributor
        self.exp3 = AdversarialEXP3Bandit(
            arms=("REFLEX", "VARIATIONAL_CAVI", "OPTIMAL_TRANSPORT", "CAUSAL_FUSION", "FULL_SOVEREIGN"),
            gamma=0.08,
        )
        self.pac_bayes = PACBayesGeneralizationBound
        self.heat_diffuser = GraphHeatKernelDiffuser

    @property
    def v35(self) -> Any:
        if self._v35 is None:
            from .v35_os import V35GrandCognitiveOS

            self._v35 = V35GrandCognitiveOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v35

    @v35.setter
    def v35(self, value: Any) -> None:
        self._v35 = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v36":
            return self
        return self.v35.get_layer(v)

    def orchestrate_v36(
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
        # V36 Specialized Payloads
        telemetry_stream: Optional[Sequence[float]] = None,
        transport_spec: Optional[Dict[str, Any]] = None,
        heat_graph_spec: Optional[Dict[str, Any]] = None,
        shapley_spec: Optional[Dict[str, Any]] = None,
        pac_bayes_spec: Optional[Dict[str, Any]] = None,
        # Downward V35/V34 Payloads
        v35_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v36_mode": "REFUSED",
                "v36_stages_executed": [],
                "is_authorization_grant": False,
                "v36_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v36_payload = any(
            x is not None
            for x in (
                telemetry_stream,
                transport_spec,
                heat_graph_spec,
                shapley_spec,
                pac_bayes_spec,
                v35_kwargs,
            )
        )

        fast = try_fast_reflex_dispatch(
            top_version=36,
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
            has_payload=has_v36_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = []
        engines_out: Dict[str, Any] = {}
        eff_uncertainty = float(uncertainty)
        pac_certified = True

        if telemetry_stream is not None:
            stages_executed.append("BOCPD_STREAM_CHANGEPOINT_SCAN")
            cp_events: List[Dict[str, Any]] = []
            for x in telemetry_stream:
                cp_events.append(self.bocpd.update(x))
            any_cp = any(ev["changepoint_detected"] for ev in cp_events)
            engines_out["bocpd"] = {
                "steps": len(cp_events),
                "changepoint_detected": any_cp,
                "latest": cp_events[-1] if cp_events else None,
            }
            if any_cp:
                eff_uncertainty = max(eff_uncertainty, 0.30)

        if transport_spec is not None:
            stages_executed.append("SINKHORN_WASSERSTEIN_DRIFT")
            ot_res = self.sinkhorn.solve(
                transport_spec["mu"],
                transport_spec["nu"],
                transport_spec["cost_matrix"],
                epsilon=float(transport_spec.get("epsilon", 0.05)),
            )
            engines_out["sinkhorn_transport"] = ot_res

        if heat_graph_spec is not None:
            stages_executed.append("HEAT_KERNEL_TOPOLOGY_DIFFUSION")
            engines_out["heat_diffusion"] = self.heat_diffuser.diffuse(
                heat_graph_spec["nodes"],
                heat_graph_spec["edges"],
                heat_graph_spec["initial_signal"],
                diffusion_time=float(heat_graph_spec.get("diffusion_time", 0.4)),
            )

        if shapley_spec is not None:
            stages_executed.append("SHAPLEY_COALITION_ATTRIBUTION")
            engines_out["shapley_coalition"] = self.shapley.attribute(
                shapley_spec["agents"],
                shapley_spec["coalition_value_fn"],
            )

        if pac_bayes_spec is not None:
            stages_executed.append("PAC_BAYES_RISK_CERTIFICATION")
            pb_res = self.pac_bayes.compute_bound(
                pac_bayes_spec["posterior_probs"],
                pac_bayes_spec["prior_probs"],
                empirical_risk=float(pac_bayes_spec["empirical_risk"]),
                n_samples=int(pac_bayes_spec["n_samples"]),
                delta=float(pac_bayes_spec.get("delta", 0.05)),
                risk_threshold=float(pac_bayes_spec.get("risk_threshold", 0.30)),
            )
            engines_out["pac_bayes_bound"] = pb_res
            pac_certified = bool(pb_res["certified"])

        stages_executed.append("EXP3_ADVERSARIAL_SELECTION")
        exp3_choice = self.exp3.recommend()
        engines_out["exp3_recommendation"] = exp3_choice

        if not pac_certified:
            return {
                "accepted": False,
                "verdict": "REFUSED_PAC_BAYES_RISK_EXCEEDED",
                "task_id": task_id,
                "v36_mode": "CERTIFICATION_BLOCKED",
                "v36_stages_executed": stages_executed,
                "v36_engines": engines_out,
                "is_authorization_grant": False,
                "v36_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        stages_executed.append("DELEGATE_V35_GRAND_OS")
        v35_params = dict(v35_kwargs or {})
        v35_res = self.v35.orchestrate_grand_v35(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=eff_uncertainty if "uncertainty" not in v35_params else float(v35_params.pop("uncertainty")),
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v35_params,
        )

        accepted = bool(v35_res.get("accepted", False))
        exp3_upd = self.exp3.update(
            exp3_choice["selected_arm"],
            1.0 if accepted else 0.0,
            verified=bool(verified_outcome and accepted),
        )
        engines_out["exp3_update"] = exp3_upd

        stages_executed.append("LEDGER_SETTLEMENT")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v36_apex_intelligence_cycle",
                execution_id=str(v35_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "exp3_arm": exp3_choice["selected_arm"],
                    "engines_invoked": sorted(engines_out.keys()),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v35_res,
            "accepted": accepted,
            "v36_mode": "APEX_V36",
            "v36_stages_executed": stages_executed,
            "v36_engines": engines_out,
            "is_authorization_grant": False,
            "v36_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
