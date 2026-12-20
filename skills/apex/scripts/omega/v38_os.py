"""V38 Omega-Apex Grand Cognitive OS — QUBO, Cross-Attention, Lipschitz, EB & Red-Team.

Layers cleanly atop V37SingularCognitiveOS (`self.v37 -> V36 -> ... -> V20`), sharing one
CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v38_meta_cognizer import AdversarialRedTeamCritic, EmpiricalBayesHierarchicalPooler
from .v38_spectral_attention_opt import (
    KernelCrossAttentionSynthesizer,
    LipschitzSpectralStabilityCertifier,
    SimulatedQuantumAnnealingQUBO,
)

V38_STAGES: Tuple[str, ...] = (
    "EMPIRICAL_BAYES_HIERARCHICAL_PRIOR",
    "KERNEL_CROSS_ATTENTION_SYNTHESIS",
    "QUBO_COMBINATORIAL_ASSIGNMENT",
    "LIPSCHITZ_SPECTRAL_STABILITY_CHECK",
    "ADVERSARIAL_RED_TEAM_STRESS_TEST",
    "DELEGATE_V37_SINGULAR_OS",
    "LEDGER_SETTLEMENT",
)


class V38OmegaApexCognitiveOS:
    """APEX INFINITY V38 — Complete Unified Cognitive, Mathematical ML, Agentic & Strategic OS."""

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
        self.ctx.register_layer("v38", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v37: Optional[Any] = None
        self.attention = KernelCrossAttentionSynthesizer
        self.lipschitz = LipschitzSpectralStabilityCertifier
        self.qubo = SimulatedQuantumAnnealingQUBO
        self.eb_pooler = EmpiricalBayesHierarchicalPooler
        self.red_team = AdversarialRedTeamCritic

    @property
    def v37(self) -> Any:
        if self._v37 is None:
            from .v37_os import V37SingularCognitiveOS

            self._v37 = V37SingularCognitiveOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v37

    @v37.setter
    def v37(self, value: Any) -> None:
        self._v37 = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v38":
            return self
        return self.v37.get_layer(v)

    def orchestrate_v38(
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
        # V38 Specialized Payloads
        eb_family_stats: Optional[Dict[str, Tuple[int, int]]] = None,
        attention_spec: Optional[Dict[str, Any]] = None,
        qubo_matrix: Optional[Sequence[Sequence[float]]] = None,
        lipschitz_matrices: Optional[Sequence[Sequence[Sequence[float]]]] = None,
        red_team_spec: Optional[Dict[str, Any]] = None,
        # Downward V37 Payloads
        v37_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v38_mode": "REFUSED",
                "v38_stages_executed": [],
                "is_authorization_grant": False,
                "v38_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v38_payload = any(
            x is not None
            for x in (eb_family_stats, attention_spec, qubo_matrix, lipschitz_matrices, red_team_spec, v37_kwargs)
        )

        fast = try_fast_reflex_dispatch(
            top_version=38,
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
            has_payload=has_v38_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = []
        engines_out: Dict[str, Any] = {}

        if eb_family_stats is not None:
            stages_executed.append("EMPIRICAL_BAYES_HIERARCHICAL_PRIOR")
            engines_out["empirical_bayes_pool"] = self.eb_pooler.pool(eb_family_stats)

        if attention_spec is not None:
            stages_executed.append("KERNEL_CROSS_ATTENTION_SYNTHESIS")
            engines_out["kernel_cross_attention"] = self.attention.attend(
                attention_spec["query"],
                attention_spec["keys"],
                attention_spec["values"],
                temperature=float(attention_spec.get("temperature", 1.0)),
            )

        if qubo_matrix is not None:
            stages_executed.append("QUBO_COMBINATORIAL_ASSIGNMENT")
            engines_out["qubo_solver"] = self.qubo.solve(qubo_matrix)

        if lipschitz_matrices is not None:
            stages_executed.append("LIPSCHITZ_SPECTRAL_STABILITY_CHECK")
            lip_res = self.lipschitz.certify_pipeline(lipschitz_matrices)
            engines_out["lipschitz_stability"] = lip_res
            if not lip_res["certified"]:
                return {
                    "accepted": False,
                    "verdict": "BLOCKED_LIPSCHITZ_INSTABILITY",
                    "task_id": task_id,
                    "v38_mode": "STABILITY_BLOCKED",
                    "v38_stages_executed": stages_executed,
                    "v38_engines": engines_out,
                    "is_authorization_grant": False,
                    "v38_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        if red_team_spec is not None:
            stages_executed.append("ADVERSARIAL_RED_TEAM_STRESS_TEST")
            rt_res = self.red_team.evaluate(
                base_confidence=float(red_team_spec.get("base_confidence", 1.0 - uncertainty)),
                dependency_count=int(red_team_spec.get("dependency_count", 0)),
                budget_utilization=float(red_team_spec.get("budget_utilization", 0.5)),
                reversible=bool(red_team_spec.get("reversible", reversible)),
                min_robust_margin=float(red_team_spec.get("min_robust_margin", 0.25)),
            )
            engines_out["red_team_critic"] = rt_res
            if not rt_res["passed"]:
                return {
                    "accepted": False,
                    "verdict": rt_res["verdict"],
                    "task_id": task_id,
                    "v38_mode": "RED_TEAM_BLOCKED",
                    "v38_stages_executed": stages_executed,
                    "v38_engines": engines_out,
                    "is_authorization_grant": False,
                    "v38_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        stages_executed.append("DELEGATE_V37_SINGULAR_OS")
        v37_params = dict(v37_kwargs or {})
        v37_res = self.v37.orchestrate_v37(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty if "uncertainty" not in v37_params else float(v37_params.pop("uncertainty")),
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v37_params,
        )

        accepted = bool(v37_res.get("accepted", False))
        stages_executed.append("LEDGER_SETTLEMENT")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v38_omega_apex_cycle",
                execution_id=str(v37_res.get("program_id", task_id)),
                payload={
                    "accepted": accepted,
                    "engines_invoked": sorted(engines_out.keys()),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v37_res,
            "accepted": accepted,
            "v38_mode": "OMEGA_APEX_V38",
            "v38_stages_executed": stages_executed,
            "v38_engines": engines_out,
            "is_authorization_grant": False,
            "v38_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
