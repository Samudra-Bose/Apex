"""V40 Apex Omni Cognitive OS — Krylov CG, Reptile Meta-Learning, RK4 ODE & Lyapunov Stability.

Layers cleanly atop V39ApexTranscendentOS (`self.v39 -> V38 -> ... -> V20`), sharing one
CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v40_krylov_meta_learning import (
    ConjugateGradientKrylovSolver,
    RK4DynamicalIntegrator,
    ReptileMetaLearner,
)
from .v40_omni_synthesizer import CrossEngineProblemRouter, LyapunovStabilityMonitor

V40_OMNI_STAGES: Tuple[str, ...] = (
    "CROSS_ENGINE_PROBLEM_ROUTING",
    "KRYLOV_CG_SPD_SOLVE",
    "REPTILE_META_ADAPTATION",
    "RK4_DYNAMICAL_INTEGRATION",
    "LYAPUNOV_TRAJECTORY_VERIFICATION",
    "DELEGATE_V39_TRANSCENDENT_OS",
    "LEDGER_SETTLEMENT",
)


class V40ApexOmniOS:
    """APEX INFINITY V40 — Complete Ten-Plane AI, Agentic, Cognitive & Mathematical Strategist OS."""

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
        self.ctx.register_layer("v40", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v39: Optional[Any] = None
        self._aion: Optional[Any] = None
        self.cg = ConjugateGradientKrylovSolver
        self.meta_learner = ReptileMetaLearner
        self.rk4 = RK4DynamicalIntegrator
        self.lyapunov = LyapunovStabilityMonitor
        self.router = CrossEngineProblemRouter

    @property
    def v39(self) -> Any:
        if self._v39 is None:
            from .v39_os import V39ApexTranscendentOS

            self._v39 = V39ApexTranscendentOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v39

    @v39.setter
    def v39(self, value: Any) -> None:
        self._v39 = value

    @property
    def aion(self) -> Any:
        if self._aion is None:
            from .v33_os import V33CognitiveCodeOS

            # Share the unified V32GrandOS/store/ledger/registry/ctx with V33CognitiveCodeOS (AION)
            shared_v32 = self.ctx.get_layer("v32")
            if shared_v32 is None:
                shared_v32 = self.v39.get_layer("v32")
            self._aion = V33CognitiveCodeOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
                v32=shared_v32,
            )
        return self._aion

    @aion.setter
    def aion(self, value: Any) -> None:
        self._aion = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v40":
            return self
        if v in ("v33-aion", "aion"):
            return self.aion
        return self.v39.get_layer(v)

    def orchestrate_v40(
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
        # V40 Specialized Payloads
        cg_spec: Optional[Dict[str, Any]] = None,
        meta_spec: Optional[Dict[str, Any]] = None,
        rk4_spec: Optional[Dict[str, Any]] = None,
        lyapunov_P: Optional[Any] = None,
        enforce_lyapunov: bool = True,
        # Downward V39 Payloads
        v39_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v40_mode": "REFUSED",
                "v40_stages_executed": [],
                "is_authorization_grant": False,
                "v40_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v40_payload = any(
            x is not None for x in (cg_spec, meta_spec, rk4_spec, v39_kwargs)
        )

        fast = try_fast_reflex_dispatch(
            top_version=40,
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
            has_payload=has_v40_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = ["CROSS_ENGINE_PROBLEM_ROUTING"]
        route_plan = self.router.route(
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_sparse_spd=cg_spec is not None,
            has_meta_tasks=meta_spec is not None,
            has_trajectory=rk4_spec is not None,
            has_confounders=bool(v39_kwargs and v39_kwargs.get("dml_spec")),
        )
        engines_out: Dict[str, Any] = {"cross_engine_plan": route_plan}

        if cg_spec is not None:
            stages_executed.append("KRYLOV_CG_SPD_SOLVE")
            engines_out["krylov_cg"] = self.cg.solve(
                cg_spec["A"],
                cg_spec["b"],
                tol=float(cg_spec.get("tol", 1e-8)),
            )

        if meta_spec is not None:
            stages_executed.append("REPTILE_META_ADAPTATION")
            engines_out["reptile_meta_learner"] = self.meta_learner.meta_train(
                meta_spec["task_grad_fns"],
                meta_spec["init_theta"],
                inner_lr=float(meta_spec.get("inner_lr", 0.20)),
                inner_steps=int(meta_spec.get("inner_steps", 3)),
                meta_lr=float(meta_spec.get("meta_lr", 0.25)),
                meta_epochs=int(meta_spec.get("meta_epochs", 30)),
            )

        if rk4_spec is not None:
            stages_executed.append("RK4_DYNAMICAL_INTEGRATION")
            rk4_res = self.rk4.integrate(
                rk4_spec["rhs_fn"],
                rk4_spec["z0"],
                t0=float(rk4_spec.get("t0", 0.0)),
                dt=float(rk4_spec.get("dt", 0.05)),
                steps=int(rk4_spec.get("steps", 20)),
            )
            engines_out["rk4_integrator"] = rk4_res
            stages_executed.append("LYAPUNOV_TRAJECTORY_VERIFICATION")
            lyap_res = self.lyapunov.verify_trajectory(rk4_res["trajectory"], P=lyapunov_P)
            engines_out["lyapunov_stability"] = lyap_res
            if enforce_lyapunov and not lyap_res["lyapunov_stable"]:
                return {
                    "accepted": False,
                    "verdict": "BLOCKED_LYAPUNOV_DIVERGENCE",
                    "task_id": task_id,
                    "v40_mode": "LYAPUNOV_BLOCKED",
                    "v40_stages_executed": stages_executed,
                    "v40_engines": engines_out,
                    "is_authorization_grant": False,
                    "v40_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        stages_executed.append("DELEGATE_V39_TRANSCENDENT_OS")
        v39_params = dict(v39_kwargs or {})
        v39_res = self.v39.orchestrate_v39(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty if "uncertainty" not in v39_params else float(v39_params.pop("uncertainty")),
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v39_params,
        )

        accepted = bool(v39_res.get("accepted", False))
        stages_executed.append("LEDGER_SETTLEMENT")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v40_omni_cognitive_cycle",
                execution_id=str(v39_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "routed_engines": route_plan["selected_engines"],
                    "engines_invoked": sorted(engines_out.keys()),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v39_res,
            "accepted": accepted,
            "v40_mode": "OMNI_V40",
            "v40_stages_executed": stages_executed,
            "v40_engines": engines_out,
            "is_authorization_grant": False,
            "v40_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
