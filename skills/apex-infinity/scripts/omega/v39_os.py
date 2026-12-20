"""V39 Apex Transcendent OS — DoubleML, Bregman Mirror/Frank-Wolfe, Langevin MCMC, ACI & SVD.

Layers cleanly atop V38OmegaApexCognitiveOS (`self.v38 -> V37 -> ... -> V20`), sharing
one CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v39_dml_convex_mirror import (
    BregmanMirrorDescentSimplex,
    DoubleMLCausalEstimator,
    FrankWolfeConditionalGradient,
)
from .v39_langevin_spectral_control import (
    AdaptiveConformalController,
    LangevinPosteriorSampler,
    TruncatedSVDSubspaceProjector,
)

V39_STAGES: Tuple[str, ...] = (
    "DML_NEUMAN_ORTHOGONAL_CAUSAL",
    "SVD_LATENT_SUBSPACE_PROJECTION",
    "MIRROR_DESCENT_AND_FRANK_WOLFE",
    "LANGEVIN_POSTERIOR_SAMPLING",
    "ADAPTIVE_CONFORMAL_CALIBRATION",
    "DELEGATE_V38_OMEGA_APEX_OS",
    "LEDGER_SETTLEMENT",
)


class V39ApexTranscendentOS:
    """APEX INFINITY V39 — Complete Nine-Plane AI, Cognitive, Strategist & ML-Math OS."""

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
        self.ctx.register_layer("v39", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v38: Optional[Any] = None
        self.dml = DoubleMLCausalEstimator
        self.mirror = BregmanMirrorDescentSimplex
        self.frank_wolfe = FrankWolfeConditionalGradient
        self.langevin = LangevinPosteriorSampler
        self.aci = AdaptiveConformalController(target_alpha=0.10, gamma=0.05)
        self.svd = TruncatedSVDSubspaceProjector

    @property
    def v38(self) -> Any:
        if self._v38 is None:
            from .v38_os import V38OmegaApexCognitiveOS

            self._v38 = V38OmegaApexCognitiveOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v38

    @v38.setter
    def v38(self, value: Any) -> None:
        self._v38 = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v39":
            return self
        return self.v38.get_layer(v)

    def orchestrate_v39(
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
        # V39 Specialized Payloads
        dml_spec: Optional[Dict[str, Any]] = None,
        svd_spec: Optional[Dict[str, Any]] = None,
        mirror_spec: Optional[Dict[str, Any]] = None,
        frank_wolfe_spec: Optional[Dict[str, Any]] = None,
        langevin_spec: Optional[Dict[str, Any]] = None,
        # Downward V38 Payloads
        v38_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v39_mode": "REFUSED",
                "v39_stages_executed": [],
                "is_authorization_grant": False,
                "v39_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v39_payload = any(
            x is not None
            for x in (dml_spec, svd_spec, mirror_spec, frank_wolfe_spec, langevin_spec, v38_kwargs)
        )

        fast = try_fast_reflex_dispatch(
            top_version=39,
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
            has_payload=has_v39_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = []
        engines_out: Dict[str, Any] = {}

        if dml_spec is not None:
            stages_executed.append("DML_NEUMAN_ORTHOGONAL_CAUSAL")
            engines_out["dml_causal"] = self.dml.estimate(
                dml_spec["X_confounders"],
                dml_spec["T_treatment"],
                dml_spec["Y_outcome"],
                ridge_reg=float(dml_spec.get("ridge_reg", 1e-1)),
            )

        if svd_spec is not None:
            stages_executed.append("SVD_LATENT_SUBSPACE_PROJECTION")
            engines_out["svd_subspace"] = self.svd.fit_transform(
                svd_spec["matrix"],
                rank=int(svd_spec.get("rank", 2)),
            )

        if mirror_spec is not None or frank_wolfe_spec is not None:
            stages_executed.append("MIRROR_DESCENT_AND_FRANK_WOLFE")
            if mirror_spec is not None:
                engines_out["bregman_mirror_descent"] = self.mirror.minimize(
                    mirror_spec["grad_fn"],
                    int(mirror_spec["dim"]),
                    eta=float(mirror_spec.get("eta", 0.25)),
                    steps=int(mirror_spec.get("steps", 120)),
                    loss_fn=mirror_spec.get("loss_fn"),
                )
            if frank_wolfe_spec is not None:
                engines_out["frank_wolfe_opt"] = self.frank_wolfe.minimize(
                    frank_wolfe_spec["grad_fn"],
                    int(frank_wolfe_spec["dim"]),
                    steps=int(frank_wolfe_spec.get("steps", 80)),
                    loss_fn=frank_wolfe_spec.get("loss_fn"),
                )

        if langevin_spec is not None:
            stages_executed.append("LANGEVIN_POSTERIOR_SAMPLING")
            engines_out["langevin_mcmc"] = self.langevin.sample(
                langevin_spec["grad_potential_fn"],
                langevin_spec["init_x"],
                step_size=float(langevin_spec.get("step_size", 0.05)),
                n_steps=int(langevin_spec.get("n_steps", 400)),
                burn_in=int(langevin_spec.get("burn_in", 100)),
            )

        stages_executed.append("DELEGATE_V38_OMEGA_APEX_OS")
        v38_params = dict(v38_kwargs or {})
        v38_res = self.v38.orchestrate_v38(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty if "uncertainty" not in v38_params else float(v38_params.pop("uncertainty")),
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v38_params,
        )

        accepted = bool(v38_res.get("accepted", False))
        stages_executed.append("ADAPTIVE_CONFORMAL_CALIBRATION")
        pred_p = float(predicted_confidence if predicted_confidence is not None else (1.0 - uncertainty))
        engines_out["adaptive_conformal_aci"] = self.aci.update(pred_p, 1.0 if (verified_outcome and accepted) else 0.0)

        stages_executed.append("LEDGER_SETTLEMENT")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v39_transcendent_apex_cycle",
                execution_id=str(v38_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "engines_invoked": sorted(engines_out.keys()),
                    "aci_coverage": engines_out["adaptive_conformal_aci"]["empirical_coverage"],
                    "is_authorization_grant": False,
                },
            )

        return {
            **v38_res,
            "accepted": accepted,
            "v39_mode": "TRANSCENDENT_V39",
            "v39_stages_executed": stages_executed,
            "v39_engines": engines_out,
            "is_authorization_grant": False,
            "v39_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
