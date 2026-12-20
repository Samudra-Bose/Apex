"""V34 Unified Sovereign Cognitive OS — Causal-Neural-Symbolic Fusion & Adaptive V20-V34 Orchestration.

Layers cleanly atop V33TranscendentOS (`self.v33 -> V32 -> ... -> V20`), sharing one
CapabilityRegistry, one V22OperationalStore (SQLite), one EvidenceLedger, one
UnifiedCognitiveMemory, and MathEngine, with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import json
import math
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import has_sensitive_os_path_or_secret  # noqa: E402

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch
from .v33_os import V33AionOS, V33TranscendentOS
from .v34_assume_guarantee_swarm import (
    AssumeGuaranteeDecomposer,
    SwarmConflictArbitrator,
    SwarmVCGBudgetAllocator,
)
from .v34_causal_fusion import NeuroSymbolicFusionEngine, StructuralCausalModel
from .v34_memory_skill_distiller import (
    CertifiedPlaybookDistiller,
    HybridCognitiveMemoryRetriever,
)
from .v34_sygus_pcc import (
    ProofCarryingPatchCompiler,
    ProofCarryingPatchVerifier,
    SyGuSProgramSynthesizer,
)
from .v34_swe_arena import ArenaStatisticalCertifier
from .v34_meta_synthesis import (
    AdaptivePipelineSynthesizer,
    ConformalCalibrator,
    SpectralGraphAnalyzer,
)

V34_UNIFIED_STAGES: Tuple[str, ...] = (
    "ADAPTIVE_PIPELINE_SYNTHESIS",
    "CAUSAL_INTERVENTION_FUSION",
    "SPECTRAL_BOTTLENECK_ANALYSIS",
    "NEURO_SYMBOLIC_ARBITRATION",
    "DELEGATE_V33_TRANSCENDENT_OS",
    "CONFORMAL_CALIBRATION_AND_LEDGER",
)


class V34UnifiedSovereignOS:
    """Unified V34 Meta-Cognitive Synthesis & Causal-Neural-Symbolic Sovereign OS."""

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
        self.ctx.register_layer("v34", self)
        self.v33 = V33TranscendentOS(
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
            ctx=self.ctx,
        )
        self.fusion = NeuroSymbolicFusionEngine
        self.spectral = SpectralGraphAnalyzer
        self.conformal = ConformalCalibrator(alpha=0.10)
        self.synthesizer = AdaptivePipelineSynthesizer

    def get_layer(self, version: str) -> Any:
        """Return the underlying V20-V34 OS instance for unified cross-layer dispatch."""
        v = str(version).lower().strip()
        if v == "v34":
            return self
        layer = self.ctx.get_layer(v)
        if layer is None:
            raise ValueError(f"unsupported_v_layer:{version}")
        return layer

    def orchestrate_unified_v34(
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
        # V34 Specialized Payloads
        causal_model_spec: Optional[Dict[str, Any]] = None,
        graph_spec: Optional[Dict[str, Any]] = None,
        neural_score: float = 0.85,
        probabilistic_score: Optional[float] = None,
        symbolic_constraints_ok: bool = True,
        # Optional downward V33/V32 Payloads
        v33_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        # Hard authorization gate before any synthesis or downward delegation
        if not authorized:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if has_sensitive_os_path_or_secret((task_id, objective, problem_class, project_id, causal_model_spec, graph_spec, v33_kwargs)):
            return {
                "accepted": False,
                "verdict": "SECRET_OR_SENSITIVE_PATH_REJECTED",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if risk not in ("R0", "R1", "R2", "R3"):
            return {
                "accepted": False,
                "verdict": "INVALID_RISK_LEVEL",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if (
            isinstance(uncertainty, bool)
            or not isinstance(uncertainty, (int, float))
            or not math.isfinite(float(uncertainty))
            or not (0.0 <= float(uncertainty) <= 1.0)
        ):
            return {
                "accepted": False,
                "verdict": "INVALID_UNCERTAINTY",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if (
            isinstance(neural_score, bool)
            or not isinstance(neural_score, (int, float))
            or not math.isfinite(float(neural_score))
            or not (0.0 <= float(neural_score) <= 1.0)
        ):
            return {
                "accepted": False,
                "verdict": "INVALID_NEURAL_SCORE",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if causal_model_spec is not None and not isinstance(causal_model_spec, Mapping):
            return {
                "accepted": False,
                "verdict": "INVALID_CAUSAL_SPEC",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if graph_spec is not None and not isinstance(graph_spec, Mapping):
            return {
                "accepted": False,
                "verdict": "INVALID_GRAPH_SPEC",
                "task_id": task_id,
                "v34_profile": "REFUSED",
                "v34_stages_executed": [],
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        fast = try_fast_reflex_dispatch(
            top_version=34,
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
            has_payload=bool(causal_model_spec is not None or graph_spec is not None or bool(v33_kwargs)),
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        synth = self.synthesizer.synthesize(
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            has_causal_payload=causal_model_spec is not None,
            has_v33_payload=bool(v33_kwargs),
            has_graph_payload=graph_spec is not None,
            failure_count=failure_count,
        )
        profile = synth["profile"]
        stages_executed: List[str] = ["ADAPTIVE_PIPELINE_SYNTHESIS"]
        engines_out: Dict[str, Any] = {"adaptive_pipeline": synth}

        causal_ate = 0.0
        if causal_model_spec is not None:
            stages_executed.append("CAUSAL_INTERVENTION_FUSION")
            try:
                scm = StructuralCausalModel(
                    nodes=causal_model_spec["nodes"],
                    edges=causal_model_spec["edges"],
                    base_noise=causal_model_spec.get("base_noise"),
                )
                ate_res = scm.average_treatment_effect(
                    causal_model_spec["treatment"],
                    causal_model_spec["outcome"],
                    treat_high=float(causal_model_spec.get("treat_high", 1.0)),
                    treat_low=float(causal_model_spec.get("treat_low", 0.0)),
                )
                causal_ate = float(ate_res["ate"])
                cf_res = None
                if causal_model_spec.get("counterfactual"):
                    cf_cfg = causal_model_spec["counterfactual"]
                    cf_res = scm.counterfactual(
                        observed=cf_cfg["observed"],
                        interventions=cf_cfg["interventions"],
                        target=cf_cfg["target"],
                    )
                engines_out["causal_scm"] = {"ate": ate_res, "counterfactual": cf_res}
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                return {
                    "accepted": False,
                    "verdict": f"INVALID_CAUSAL_SPEC:{type(exc).__name__}",
                    "task_id": task_id,
                    "v34_profile": profile,
                    "v34_stages_executed": stages_executed,
                    "is_authorization_grant": False,
                    "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        if graph_spec is not None:
            stages_executed.append("SPECTRAL_BOTTLENECK_ANALYSIS")
            try:
                engines_out["spectral_graph"] = self.spectral.analyze(
                    nodes=graph_spec["nodes"],
                    edges=graph_spec["edges"],
                )
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                return {
                    "accepted": False,
                    "verdict": f"INVALID_GRAPH_SPEC:{type(exc).__name__}",
                    "task_id": task_id,
                    "v34_profile": profile,
                    "v34_stages_executed": stages_executed,
                    "is_authorization_grant": False,
                    "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        stages_executed.append("NEURO_SYMBOLIC_ARBITRATION")
        prob_score = float(probabilistic_score if probabilistic_score is not None else max(0.0, min(1.0, 1.0 - uncertainty)))
        fusion_res = self.fusion.fuse(
            neural_score=neural_score,
            probabilistic_score=prob_score,
            causal_ate=causal_ate,
            symbolic_constraints_ok=symbolic_constraints_ok,
        )
        engines_out["neuro_symbolic_fusion"] = fusion_res

        if not fusion_res["accepted"]:
            return {
                "accepted": False,
                "verdict": fusion_res["verdict"],
                "task_id": task_id,
                "v34_profile": profile,
                "v34_stages_executed": stages_executed,
                "v34_engines": engines_out,
                "is_authorization_grant": False,
                "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        stages_executed.append("DELEGATE_V33_TRANSCENDENT_OS")
        v33_params = dict(v33_kwargs or {})
        v33_res = self.v33.orchestrate_transcendent_os(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=fusion_res["fused_confidence"],
            **v33_params,
        )

        stages_executed.append("CONFORMAL_CALIBRATION_AND_LEDGER")
        pred_conf = float(predicted_confidence if predicted_confidence is not None else fusion_res["fused_confidence"])
        conformal_interval = self.conformal.predict_interval(pred_conf)
        self.conformal.observe_residual(pred_conf, 1.0 if verified_outcome else 0.0)
        engines_out["conformal_interval"] = conformal_interval

        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v34_unified_cycle",
                execution_id=str(v33_res.get("program_id", task_id)),
                payload={
                    "profile": profile,
                    "verdict": fusion_res["verdict"],
                    "fused_confidence": fusion_res["fused_confidence"],
                    "accepted": bool(v33_res.get("accepted", False)),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v33_res,
            "accepted": bool(v33_res.get("accepted", False)) and bool(fusion_res["accepted"]),
            "v34_profile": profile,
            "v34_stages_executed": stages_executed,
            "v34_engines": engines_out,
            "is_authorization_grant": False,
            "v34_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


V34_OMEGA_SYNTHESIS_STAGES: Tuple[str, ...] = (
    "RECALL_HYBRID_MEMORY",
    "SENSE_V33_AION_CONTEXT",
    "SYNTHESIZE_SYGUS_REPAIR",
    "COMPOSE_ASSUME_GUARANTEE_SWARM",
    "COMPILE_MERKLE_PCPC_CERT",
    "DISTILL_OR_PROMOTE_PLAYBOOK",
    "CERTIFY_ARENA_STATISTICS",
    "RECORD_LEDGER_PROOF",
)


class V34OmegaSynthesisOS:
    """V34 OMEGA-SYNTHESIS Sovereign Operating System composing cleanly over V33AionOS.

    Shares one V22OperationalStore, one EvidenceLedger, one UnifiedCognitiveMemory, one
    SkillTemplateLibrary, and one CapabilityRegistry without duplicating authorities.
    """

    def __init__(
        self,
        *,
        candidate_root: Optional[Path] = None,
        db_path: Optional[Path] = None,
        ledger_path: Optional[Path] = None,
        registry: Optional[CapabilityRegistry] = None,
        v33_aion: Optional[V33AionOS] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        eff_ctx = ctx if ctx is not None else (getattr(v33_aion, "ctx", None) if v33_aion is not None else None)
        resolved_root = (
            Path(candidate_root).resolve()
            if candidate_root
            else (eff_ctx.candidate_root if (eff_ctx is not None and eff_ctx.candidate_root is not None) else Path.cwd().resolve())
        )
        self.ctx = ensure_runtime_context(
            eff_ctx,
            candidate_root=resolved_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
        )
        self.candidate_root = self.ctx.candidate_root if self.ctx.candidate_root is not None else resolved_root
        self.ctx.register_layer("v34-synthesis", self)
        self.v33 = v33_aion if v33_aion is not None else V33AionOS(
            candidate_root=self.candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
            ctx=self.ctx,
        )
        self.v32 = self.ctx.get_layer("v32") or getattr(self.v33, "v32")
        self._v28 = self.ctx.get_layer("v28")
        self._v24 = self.ctx.get_layer("v24")
        self._v22 = self.ctx.get_layer("v22")
        self.retriever = HybridCognitiveMemoryRetriever()
        self._distiller: Optional[CertifiedPlaybookDistiller] = None

    @property
    def shared_store(self) -> Any:
        return self.ctx.store

    @shared_store.setter
    def shared_store(self, value: Any) -> None:
        self.ctx.set_store(value)

    @property
    def shared_ledger(self) -> Any:
        return self.ctx.ledger

    @shared_ledger.setter
    def shared_ledger(self, value: Any) -> None:
        self.ctx.set_ledger(value)

    @property
    def shared_memory(self) -> Any:
        return self.ctx.memory

    @shared_memory.setter
    def shared_memory(self, value: Any) -> None:
        self.ctx.set_memory(value)

    @property
    def shared_skills(self) -> Any:
        return self.ctx.skills

    @shared_skills.setter
    def shared_skills(self, value: Any) -> None:
        self.ctx.set_skills(value)

    @property
    def distiller(self) -> CertifiedPlaybookDistiller:
        if self._distiller is None:
            self._distiller = CertifiedPlaybookDistiller(
                memory=self.ctx.memory,
                skill_library=self.ctx.skills,
            )
        return self._distiller

    def _current_ledger_head(self) -> str:
        if self.shared_ledger is not None and hasattr(self.shared_ledger, "_tail_state"):
            try:
                is_ro = bool(self.ctx.config.read_only)
                try:
                    _seq, head_hash = self.shared_ledger._tail_state(read_only=is_ro)
                except TypeError:
                    if is_ro:
                        return str(getattr(self.shared_ledger, "head_hash", "GENESIS") or "GENESIS")
                    _seq, head_hash = self.shared_ledger._tail_state()
                return str(head_hash or "GENESIS")
            except (OSError, json.JSONDecodeError, ValueError, TypeError, AttributeError):
                pass
        return "GENESIS"

    def _record_ledger(self, *, task_id: str, event_type: str, artifact_ref: str = "", payload: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        target_ledger = self.ctx.writable_ledger
        if target_ledger is None or not hasattr(target_ledger, "append"):
            return None
        try:
            return target_ledger.append(
                task_id=task_id,
                event_type=event_type,
                artifact_ref=artifact_ref,
                payload=payload or {},
            )
        except (OSError, ValueError, TypeError, RuntimeError, AttributeError):
            return None

    def synthesize_and_certify_repair(
        self,
        *,
        task_id: str = "v34-repair",
        source_code: str,
        fn_name: str,
        failing_inputs: Sequence[Tuple[Any, ...]] = (),
        passing_inputs: Sequence[Tuple[Any, ...]] = (),
        property_kind: str = "non_exception",
        diagnostics: Optional[Dict[str, Any]] = None,
        grammar_families: Optional[Tuple[str, ...]] = None,
        max_candidates: int = 32,
        min_scsc_score: float = 0.75,
        min_mutation_score: float = 0.0,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        authorized: bool = True,
        project_id: str = "default",
        compile_pcpc: bool = True,
    ) -> Dict[str, Any]:
        """Execute SyGuS AST repair synthesis -> DBM/DPLL(T)/CEGIS gates -> PCPC Merkle certificate."""
        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "synthesized": False,
                "verified": False,
                "accepted": False,
                "pcpc_verified": False,
                "status": "AUTHORIZATION_REQUIRED",
                "reason": "repair_synthesis_requires_authorized_true",
                "certificate": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if has_sensitive_os_path_or_secret(
            (task_id, source_code, fn_name, failing_inputs, passing_inputs, property_kind, diagnostics, old_test_source, new_test_source, caller_sources, project_id)
        ):
            return {
                "synthesized": False,
                "verified": False,
                "accepted": False,
                "pcpc_verified": False,
                "status": "PRIVACY_REJECTED",
                "reason": "secret_or_sensitive_path_rejected",
                "certificate": None,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        kwargs: Dict[str, Any] = {
            "source_code": source_code,
            "fn_name": fn_name,
            "failing_inputs": failing_inputs,
            "passing_inputs": passing_inputs,
            "property_kind": property_kind,
            "diagnostics": diagnostics,
            "max_candidates": max_candidates,
            "min_scsc_score": min_scsc_score,
            "min_mutation_score": min_mutation_score,
            "old_test_source": old_test_source,
            "new_test_source": new_test_source,
            "caller_sources": caller_sources,
            "authorized": True,
        }
        if grammar_families is not None:
            kwargs["grammar_families"] = grammar_families

        synth = SyGuSProgramSynthesizer.synthesize_repair(**kwargs)
        pcpc_cert: Optional[Dict[str, Any]] = None
        pcpc_verified = False
        if synth.get("verified") and compile_pcpc:
            comp = ProofCarryingPatchCompiler.compile_certificate(
                task_id=task_id,
                pre_source=source_code,
                post_source=str(synth["patched_source"]),
                fn_name=fn_name,
                verification_report=synth["verification_report"],
                evidence_ledger_head=self._current_ledger_head(),
            )
            if comp.get("compiled"):
                pcpc_cert = comp["certificate"]
                vchk = ProofCarryingPatchVerifier.verify_certificate(
                    pcpc_cert, pre_source=source_code, post_source=str(synth["patched_source"])
                )
                pcpc_verified = bool(vchk.get("verified"))

        accepted = bool(synth.get("verified")) and ((not compile_pcpc) or pcpc_verified)
        if accepted and self.shared_ledger is not None:
            self._record_ledger(
                task_id=task_id,
                event_type="V34_SYGUS_PCPC_REPAIR",
                artifact_ref=(pcpc_cert or {}).get("merkle_root", ""),
                payload={"fn_name": fn_name, "scsc_score": synth.get("scsc_score", 0.0), "verified": True},
            )
        if accepted and self.ctx.writable_store is not None and self.shared_memory is not None:
            try:
                self.shared_memory.store_memory(
                    category="procedural",
                    project_id=project_id,
                    entity=f"{task_id}:{fn_name}",
                    claim_value=json.dumps(
                        {
                            "episode_id": f"{task_id}:{fn_name}",
                            "problem_text": f"repaired {fn_name} ({property_kind})",
                            "bug_code": source_code,
                            "repaired_code": str(synth["patched_source"]),
                            "root_cause_symbols": [fn_name],
                            "strategy_tag": str(synth.get("selected_candidate", {}).get("family", property_kind)),
                            "verified": True,
                            "scsc_score": float(synth.get("scsc_score", 0.0)),
                        },
                        sort_keys=True,
                    ),
                    confidence=float(synth.get("scsc_score", 0.0)),
                    evidence_refs=[(pcpc_cert or {}).get("merkle_root", task_id)],
                )
            except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError):
                pass

        return {
            **synth,
            "verified": accepted,
            "accepted": accepted,
            "pcpc_verified": pcpc_verified,
            "certificate": pcpc_cert,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def merge_and_certify_swarm(
        self,
        *,
        task_id: str = "v34-swarm-merge",
        base_modules: Dict[str, str],
        branch_a_modules: Dict[str, str],
        branch_b_modules: Optional[Dict[str, str]] = None,
        conflict_councils: Optional[Dict[str, Sequence[Dict[str, Any]]]] = None,
        specialists: Optional[Sequence[Dict[str, Any]]] = None,
        total_token_budget: int = 4096,
        min_scsc_score: float = 0.75,
        authorized: bool = True,
    ) -> Dict[str, Any]:
        """Decompose Assume-Guarantee contracts, allocate VCG budgets, 3-way AST merge & certify PCPC."""
        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "accepted": False,
                "verified": False,
                "status": "AUTHORIZATION_REQUIRED",
                "reason": "swarm_merge_requires_authorized_true",
                "certificates": {},
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if has_sensitive_os_path_or_secret((task_id, base_modules, branch_a_modules, branch_b_modules, conflict_councils, specialists)):
            return {
                "accepted": False,
                "verified": False,
                "status": "PRIVACY_REJECTED",
                "reason": "secret_or_sensitive_path_rejected",
                "certificates": {},
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        decomp = AssumeGuaranteeDecomposer.decompose_workspace(module_sources=base_modules)
        alloc = None
        if specialists is not None:
            if not decomp.get("decomposed"):
                return {
                    "accepted": False,
                    "verified": False,
                    "status": "DECOMPOSITION_FAILED",
                    "reason": str(decomp.get("reason", "workspace_decomposition_failed")),
                    "assume_guarantee_decomposition": {
                        "decomposed": decomp.get("decomposed"),
                        "contract_count": decomp.get("contract_count", 0),
                        "parallel_waves": decomp.get("parallel_waves", []),
                    },
                    "vcg_allocation": None,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            alloc = SwarmVCGBudgetAllocator.allocate_swarm_tasks(
                contracts=decomp["contracts"],
                specialists=specialists,
                total_token_budget=total_token_budget,
            )
            if not alloc.get("allocated"):
                return {
                    "accepted": False,
                    "verified": False,
                    "status": "ALLOCATION_REJECTED",
                    "reason": str(alloc.get("reason", "vcg_allocation_failed")),
                    "assume_guarantee_decomposition": {
                        "decomposed": decomp.get("decomposed"),
                        "contract_count": decomp.get("contract_count", 0),
                        "parallel_waves": decomp.get("parallel_waves", []),
                    },
                    "vcg_allocation": alloc,
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        arb = SwarmConflictArbitrator.orchestrate_merge_and_verify(
            task_id=task_id,
            base_modules=base_modules,
            branch_a_modules=branch_a_modules,
            branch_b_modules=branch_b_modules,
            conflict_councils=conflict_councils,
            min_scsc_score=min_scsc_score,
            evidence_ledger_head=self._current_ledger_head(),
        )
        if arb.get("accepted") and self.shared_ledger is not None:
            self._record_ledger(
                task_id=task_id,
                event_type="V34_SWARM_MERGE_CERTIFIED",
                artifact_ref=",".join(sorted(arb.get("certificates", {}).keys())),
                payload={"global_scsc_min": arb.get("global_scsc_min", 0.0)},
            )
        return {
            **arb,
            "assume_guarantee_decomposition": {
                "decomposed": decomp.get("decomposed"),
                "contract_count": decomp.get("contract_count", 0),
                "parallel_waves": decomp.get("parallel_waves", []),
            },
            "vcg_allocation": alloc,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def recall_and_distill_memory(
        self,
        *,
        episodes: Sequence[Dict[str, Any]] = (),
        project_id: str = "default",
        sync_from_store: bool = False,
        query_text: str = "",
        query_code: str = "",
        seed_symbols: Sequence[str] = (),
        symbol_adjacency: Optional[Dict[str, Sequence[str]]] = None,
        top_k: int = 5,
        distill: bool = False,
        min_cluster_support: int = 2,
        promote_spec: Optional[Dict[str, Any]] = None,
        drift_spec: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run hybrid BM25+AST+Spectral-PPR retrieval and optional EM-GMM playbook distillation/promotion."""
        t0 = time.perf_counter()
        if not isinstance(query_text, str) or not isinstance(query_code, str):
            return {"valid": False, "reason": "invalid_query_text_or_code_type", "is_authorization_grant": False}
        if promote_spec is not None and not isinstance(promote_spec, Mapping):
            return {"valid": False, "reason": "promote_spec_not_mapping", "is_authorization_grant": False}
        if drift_spec is not None and not isinstance(drift_spec, Mapping):
            return {"valid": False, "reason": "drift_spec_not_mapping", "is_authorization_grant": False}
        if sync_from_store and self.shared_store is not None:
            idx_res = self.retriever.index_from_store(
                self.shared_store,
                project_id=project_id,
                extra_episodes=episodes,
                only_verified=True,
            )
        elif episodes:
            idx_res = self.retriever.index_episodes(episodes, only_verified=True)
        else:
            idx_res = {"indexed": True, "indexed_count": len(self.retriever._episodes), "skipped_count": 0}

        ret_res = None
        if query_text or query_code or seed_symbols:
            ret_res = self.retriever.retrieve(
                query_text=query_text,
                query_code=query_code,
                seed_symbols=seed_symbols,
                symbol_adjacency=symbol_adjacency,
                top_k=top_k,
            )

        distill_res = None
        if distill and episodes:
            distill_res = self.distiller.distill_playbooks(
                episodes,
                min_cluster_support=min_cluster_support,
                project_id=project_id,
            )

        promote_res = None
        sub_valid = True
        if promote_spec is not None:
            try:
                promote_res = self.distiller.promote_playbook(**promote_spec)
            except (TypeError, KeyError, ValueError) as exc:
                sub_valid = False
                promote_res = {"promoted": False, "verdict": "PROMOTION_BLOCKED", "block_reasons": [f"promote_spec_error:{exc}"], "is_authorization_grant": False}

        drift_res = None
        if drift_spec is not None:
            try:
                drift_res = self.distiller.monitor_and_quarantine_drift(**drift_spec)
                if not drift_res.get("valid", False):
                    sub_valid = False
            except (TypeError, KeyError, ValueError) as exc:
                sub_valid = False
                drift_res = {"valid": False, "quarantined": False, "reason": f"drift_spec_error:{exc}", "is_authorization_grant": False}

        pb_recall = self.distiller.recall_playbooks(query_text=query_text, query_code=query_code, top_k=min(3, max(1, top_k)))
        return {
            "valid": sub_valid and bool(idx_res.get("indexed", False)) and (ret_res is None or bool(ret_res.get("valid", False))),
            "index": idx_res,
            "retrieval": ret_res,
            "distillation": distill_res,
            "promotion": promote_res,
            "drift_monitor": drift_res,
            "playbooks": pb_recall.get("playbooks", []),
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def verify_pcpc(
        self,
        *,
        certificate: Dict[str, Any],
        pre_source: Optional[str] = None,
        post_source: Optional[str] = None,
        expected_ledger_head: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify an immutable SHA-256 Merkle Proof-Carrying Patch Certificate offline."""
        return ProofCarryingPatchVerifier.verify_certificate(
            certificate,
            pre_source=pre_source,
            post_source=post_source,
            expected_ledger_head=expected_ledger_head,
        )

    def run_certified_arena(
        self,
        *,
        alpha: float = 0.05,
        n_boot: int = 1000,
        seed: int = 34017,
    ) -> Dict[str, Any]:
        """Execute deterministic 12-challenge SWE Arena + Holm-Bonferroni Statistical Certification."""
        return ArenaStatisticalCertifier.certify_arena_tournament(
            alpha=alpha,
            n_boot=n_boot,
            seed=seed,
        )

    def orchestrate_v34_synthesis(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        query_spec: Optional[Dict[str, Any]] = None,
        repair_spec: Optional[Dict[str, Any]] = None,
        swarm_spec: Optional[Dict[str, Any]] = None,
        verify_pcpc_spec: Optional[Dict[str, Any]] = None,
        distill_spec: Optional[Dict[str, Any]] = None,
        v33_specs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Execute full V34 OMEGA-SYNTHESIS autopilot cycle with <0.6ms REFLEX fast-path."""
        t0 = time.perf_counter()

        if not isinstance(task_id, str) or not task_id.strip() or not isinstance(objective, str) or not objective.strip():
            return {"accepted": False, "verified": False, "reason": "invalid_task_or_objective", "is_authorization_grant": False}
        if has_sensitive_os_path_or_secret((task_id, objective, project_id, query_spec, repair_spec, swarm_spec, verify_pcpc_spec, distill_spec, v33_specs)):
            return {"accepted": False, "verified": False, "reason": "secret_or_sensitive_path_rejected", "is_authorization_grant": False}
        if risk not in ("R0", "R1", "R2", "R3"):
            return {"accepted": False, "verified": False, "reason": "invalid_risk_level", "is_authorization_grant": False}
        if isinstance(uncertainty, bool) or not isinstance(uncertainty, (int, float)) or not math.isfinite(float(uncertainty)) or not (0.0 <= float(uncertainty) <= 1.0):
            return {"accepted": False, "verified": False, "reason": "out_of_range_uncertainty", "is_authorization_grant": False}
        unc_f = float(uncertainty)
        if not isinstance(reversible, bool):
            return {"accepted": False, "verified": False, "reason": "invalid_reversible_flag", "is_authorization_grant": False}
        if not isinstance(authorized, bool) or not authorized:
            return {"accepted": False, "verified": False, "reason": "authorization_required_fail_closed", "is_authorization_grant": False}
        if risk in ("R2", "R3") and (not reversible or not authorized):
            return {"accepted": False, "verified": False, "reason": "high_risk_irreversible_blocked", "is_authorization_grant": False}

        has_heavy_specs = any(x is not None for x in (query_spec, repair_spec, swarm_spec, verify_pcpc_spec, distill_spec, v33_specs))
        if complexity == "simple" and risk == "R0" and 0.0 <= unc_f < 0.2 and reversible and not has_heavy_specs:
            return {
                "accepted": True,
                "verified": True,
                "mode": "REFLEX_V34_FAST",
                "task_id": task_id,
                "stages_executed": ["V34_REFLEX_FAST_PATH"],
                "engines": {},
                "block_reasons": [],
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        stages_executed: List[str] = []
        engines: Dict[str, Any] = {}
        blocks: List[str] = []

        for s_name, s_val in (
            ("query_spec", query_spec),
            ("repair_spec", repair_spec),
            ("swarm_spec", swarm_spec),
            ("verify_pcpc_spec", verify_pcpc_spec),
            ("distill_spec", distill_spec),
            ("v33_specs", v33_specs),
        ):
            if s_val is not None and not isinstance(s_val, dict):
                blocks.append(f"{s_name}_not_dict")

        if (isinstance(query_spec, dict) or isinstance(distill_spec, dict)) and "query_spec_not_dict" not in blocks and "distill_spec_not_dict" not in blocks:
            stages_executed.append("RECALL_HYBRID_MEMORY")
            mem_kw: Dict[str, Any] = {"project_id": project_id}
            if isinstance(query_spec, dict):
                mem_kw.update(query_spec)
            if isinstance(distill_spec, dict):
                mem_kw.update(distill_spec)
            try:
                mem_res = self.recall_and_distill_memory(**mem_kw)
                engines["memory_and_distillation"] = mem_res
                if not mem_res.get("valid"):
                    blocks.append("v34_memory_stage_failed")
                if isinstance(distill_spec, dict) and distill_spec.get("distill") and not (mem_res.get("distillation") or {}).get("distilled"):
                    blocks.append("v34_distillation_failed")
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                blocks.append(f"v34_memory_spec_error:{type(exc).__name__}")

        if isinstance(v33_specs, dict) and v33_specs:
            stages_executed.append("SENSE_V33_AION_CONTEXT")
            try:
                v33_res = self.v33.execute_aion_engineering_cycle(
                    task_id=task_id,
                    objective=objective,
                    complexity=complexity,
                    risk=risk,
                    uncertainty=unc_f,
                    reversible=reversible,
                    authorized=authorized,
                    project_id=project_id,
                    **v33_specs,
                )
                engines["v33_aion"] = v33_res
                if not v33_res.get("accepted"):
                    blocks.append("v33_aion_cycle_blocked")
            except (TypeError, KeyError, ValueError) as exc:
                blocks.append(f"v33_specs_error:{type(exc).__name__}")

        if isinstance(repair_spec, dict):
            stages_executed.extend(["SYNTHESIZE_SYGUS_REPAIR", "COMPILE_MERKLE_PCPC_CERT"])
            rep_kw = dict(repair_spec)
            rep_kw.setdefault("task_id", task_id)
            rep_kw.setdefault("project_id", project_id)
            rep_kw["authorized"] = authorized
            try:
                rep_res = self.synthesize_and_certify_repair(**rep_kw)
                engines["sygus_pcpc_repair"] = rep_res
                if not rep_res.get("accepted"):
                    blocks.append(f"v34_repair_blocked:{rep_res.get('reason', rep_res.get('status'))}")
            except (TypeError, KeyError, ValueError, AttributeError) as exc:
                blocks.append(f"v34_repair_spec_error:{type(exc).__name__}")

        if isinstance(swarm_spec, dict):
            stages_executed.append("COMPOSE_ASSUME_GUARANTEE_SWARM")
            sw_kw = dict(swarm_spec)
            sw_kw.setdefault("task_id", f"{task_id}:swarm")
            sw_kw["authorized"] = authorized
            try:
                sw_res = self.merge_and_certify_swarm(**sw_kw)
                engines["swarm_merge"] = sw_res
                if not sw_res.get("accepted"):
                    blocks.append(f"v34_swarm_blocked:{sw_res.get('status')}")
            except (TypeError, KeyError, ValueError) as exc:
                blocks.append(f"v34_swarm_spec_error:{type(exc).__name__}")

        if isinstance(verify_pcpc_spec, dict):
            stages_executed.append("VERIFY_MERKLE_PCPC_CERT")
            try:
                vp_res = self.verify_pcpc(**verify_pcpc_spec)
                engines["pcpc_verify"] = vp_res
                if not vp_res.get("verified"):
                    blocks.append(f"v34_pcpc_verify_failed:{vp_res.get('status')}")
            except (TypeError, KeyError, ValueError) as exc:
                blocks.append(f"v34_verify_spec_error:{type(exc).__name__}")

        accepted = len(blocks) == 0
        if self.shared_ledger is not None:
            stages_executed.append("RECORD_LEDGER_PROOF")
            self._record_ledger(
                task_id=task_id,
                event_type="V34_AUTOPILOT_CYCLE",
                payload={"accepted": accepted, "stages": stages_executed, "block_reasons": blocks},
            )

        return {
            "accepted": accepted,
            "verified": accepted,
            "mode": "FULL_V34_OMEGA_SYNTHESIS",
            "task_id": task_id,
            "stages_executed": list(dict.fromkeys(stages_executed)),
            "engines": engines,
            "block_reasons": blocks,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


__all__ = [
    "V34OmegaSynthesisOS",
    "V34UnifiedSovereignOS",
    "V34_OMEGA_SYNTHESIS_STAGES",
    "V34_UNIFIED_STAGES",
]
