"""V35 Grand AI, Agentic, Machine Cognitive, Strategist & ML-Math Sovereign OS.

Layers cleanly atop V34UnifiedSovereignOS (`self.v34 -> V33 -> V32 -> ... -> V20`),
uniting Variational Bayesian CAVI, Empirical Fisher Natural Gradients, Kernel MMD
Shift Detection, Multiplicative-Weights Minimax Equilibrium, Discrete-Time Riccati LQR,
Lazy-Greedy Submodular Selection, and Variational Free-Energy Active Inference with
deterministic R0-R3 authorization gates (`is_authorization_grant = False`).
"""
from __future__ import annotations

import math
import os
import sqlite3
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context, try_fast_reflex_dispatch

if TYPE_CHECKING:
    from .v34_os import V34OmegaSynthesisOS
    from .v35_cache_layout_compiler import PromptSegment
    from .v35_compression_auditor import CompressionTrialOutcome, PinnedProofArtifact
    from .v35_trace_compactor import EpisodicStateSnapshot

V35_GRAND_STAGES: Tuple[str, ...] = (
    "VARIATIONAL_FREE_ENERGY_ASSESSMENT",
    "KERNEL_MMD_DISTRIBUTION_CHECK",
    "VARIATIONAL_ML_AND_NATURAL_GRADIENT",
    "GAME_EQUILIBRIUM_LQR_AND_SUBMODULAR",
    "DELEGATE_V34_UNIFIED_FUSION",
    "LEDGER_AND_FREE_ENERGY_SETTLE",
)


class VariationalFreeEnergyController:
    """Computes Expected Free Energy G(pi) = -EpistemicGain - PragmaticUtility for policy selection."""

    @staticmethod
    def score_policies(
        policies: Sequence[Dict[str, Any]],
        *,
        epistemic_weight: float = 1.0,
        pragmatic_weight: float = 1.0,
    ) -> Dict[str, Any]:
        if not policies:
            raise ValueError("empty_policy_list")
        if (
            isinstance(epistemic_weight, bool)
            or isinstance(pragmatic_weight, bool)
            or not isinstance(epistemic_weight, (int, float))
            or not isinstance(pragmatic_weight, (int, float))
        ):
            raise ValueError("non_finite_policy_weights")
        ep_w = float(epistemic_weight)
        pr_w = float(pragmatic_weight)
        if not (math.isfinite(ep_w) and math.isfinite(pr_w)):
            raise ValueError("non_finite_policy_weights")
        scored: List[Dict[str, Any]] = []
        for pol in policies:
            name = str(pol["name"])
            raw_ig = pol.get("info_gain", 0.0)
            raw_eu = pol.get("expected_utility", 0.0)
            raw_rp = pol.get("risk_penalty", 0.0)
            if isinstance(raw_ig, bool) or isinstance(raw_eu, bool) or isinstance(raw_rp, bool):
                raise ValueError(f"non_finite_policy_metrics:{name}")
            info_gain = float(raw_ig)
            expected_utility = float(raw_eu)
            risk_penalty = float(raw_rp)
            if not (math.isfinite(info_gain) and math.isfinite(expected_utility) and math.isfinite(risk_penalty)):
                raise ValueError(f"non_finite_policy_metrics:{name}")
            # Lower Expected Free Energy G(pi) is preferred
            g_val = risk_penalty - (ep_w * info_gain + pr_w * expected_utility)
            scored.append(
                {
                    "name": name,
                    "expected_free_energy_G": round(g_val, 6),
                    "epistemic_info_gain": round(info_gain, 6),
                    "pragmatic_utility": round(expected_utility, 6),
                    "risk_penalty": round(risk_penalty, 6),
                }
            )
        scored.sort(key=lambda r: (r["expected_free_energy_G"], r["name"]))
        # Softmax Boltzmann policy posterior q(pi) proportional to exp(-G(pi))
        min_g = scored[0]["expected_free_energy_G"]
        weights = [math.exp(-max(-20.0, min(20.0, row["expected_free_energy_G"] - min_g))) for row in scored]
        z = sum(weights) or 1.0
        for row, w in zip(scored, weights):
            row["posterior_prob"] = round(w / z, 6)
        return {
            "selected_policy": scored[0]["name"],
            "min_expected_free_energy": scored[0]["expected_free_energy_G"],
            "ranked_policies": scored,
            "is_authorization_grant": False,
        }


class V35GrandCognitiveOS:
    """Apex V35 Grand Cognitive, Strategist, Agentic & Mathematical ML OS."""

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
        self.ctx.register_layer("v35", self)
        self._candidate_root = candidate_root
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v34: Optional[Any] = None
        from .v35_strategic_control import (
            DiscreteTimeLQRSolver,
            HedgeRegretEquilibriumSolver,
            SubmodularBudgetSelector,
        )
        from .v35_variational_ml import (
            NaturalGradientFisherOptimizer,
            ReproducingKernelMMDAnalyzer,
            VariationalBayesianLinearRegressor,
        )

        self.free_energy = VariationalFreeEnergyController
        self.cavi = VariationalBayesianLinearRegressor
        self.fisher = NaturalGradientFisherOptimizer
        self.mmd = ReproducingKernelMMDAnalyzer
        self.hedge = HedgeRegretEquilibriumSolver
        self.lqr = DiscreteTimeLQRSolver
        self.submodular = SubmodularBudgetSelector

    @property
    def v34(self) -> Any:
        if self._v34 is None:
            from .v34_os import V34UnifiedSovereignOS

            self._v34 = V34UnifiedSovereignOS(
                candidate_root=self._candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v34

    @v34.setter
    def v34(self, value: Any) -> None:
        self._v34 = value

    def get_layer(self, version: str) -> Any:
        v = str(version).lower().strip()
        if v == "v35":
            return self
        return self.v34.get_layer(v)

    def orchestrate_grand_v35(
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
        # V35 Specialized Payloads
        policy_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        mmd_shift_spec: Optional[Dict[str, Any]] = None,
        cavi_spec: Optional[Dict[str, Any]] = None,
        fisher_spec: Optional[Dict[str, Any]] = None,
        minimax_payoff: Optional[Sequence[Sequence[float]]] = None,
        lqr_spec: Optional[Dict[str, Any]] = None,
        submodular_spec: Optional[Dict[str, Any]] = None,
        # Downward V34/V33 Payloads
        v34_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()

        if authorized is not True:
            return {
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "task_id": task_id,
                "v35_mode": "REFUSED",
                "v35_stages_executed": [],
                "is_authorization_grant": False,
                "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        has_v35_payload = any(
            x is not None
            for x in (
                policy_candidates,
                mmd_shift_spec,
                cavi_spec,
                fisher_spec,
                minimax_payoff,
                lqr_spec,
                submodular_spec,
                v34_kwargs,
            )
        )

        fast = try_fast_reflex_dispatch(
            top_version=35,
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
            has_payload=has_v35_payload,
            failure_count=failure_count,
        )
        if fast is not None:
            return fast

        stages_executed: List[str] = []
        engines_out: Dict[str, Any] = {}

        if policy_candidates is not None:
            stages_executed.append("VARIATIONAL_FREE_ENERGY_ASSESSMENT")
            engines_out["free_energy_policy"] = self.free_energy.score_policies(policy_candidates)

        eff_uncertainty = float(uncertainty)
        if mmd_shift_spec is not None:
            stages_executed.append("KERNEL_MMD_DISTRIBUTION_CHECK")
            mmd_res = self.mmd.compute_mmd_squared(
                mmd_shift_spec["sample_p"],
                mmd_shift_spec["sample_q"],
                bandwidth=mmd_shift_spec.get("bandwidth"),
                shift_threshold=float(mmd_shift_spec.get("shift_threshold", 0.15)),
            )
            engines_out["kernel_mmd"] = mmd_res
            if mmd_res["distribution_shift_detected"]:
                eff_uncertainty = max(eff_uncertainty, 0.35)

        if cavi_spec is not None or fisher_spec is not None:
            stages_executed.append("VARIATIONAL_ML_AND_NATURAL_GRADIENT")
            if cavi_spec is not None:
                reg = self.cavi()
                fit_res = reg.fit(cavi_spec["x_rows"], cavi_spec["y_vals"])
                pred_res = reg.predict(cavi_spec["query"]) if cavi_spec.get("query") is not None else None
                engines_out["cavi_bayesian_linear"] = {"fit": fit_res, "prediction": pred_res}
            if fisher_spec is not None:
                engines_out["natural_gradient_fisher"] = self.fisher.fit_logistic(
                    fisher_spec["x_rows"],
                    fisher_spec["y_binary"],
                    lr=float(fisher_spec.get("lr", 0.5)),
                    damping=float(fisher_spec.get("damping", 1e-2)),
                    steps=int(fisher_spec.get("steps", 25)),
                )

        if minimax_payoff is not None or lqr_spec is not None or submodular_spec is not None:
            stages_executed.append("GAME_EQUILIBRIUM_LQR_AND_SUBMODULAR")
            if minimax_payoff is not None:
                engines_out["hedge_minimax_equilibrium"] = self.hedge.solve_minimax(minimax_payoff)
            if lqr_spec is not None:
                engines_out["discrete_lqr_control"] = self.lqr.solve(
                    lqr_spec["A"],
                    lqr_spec["B"],
                    lqr_spec["Q"],
                    lqr_spec["R"],
                    x0=lqr_spec.get("x0"),
                )
            if submodular_spec is not None:
                engines_out["submodular_selection"] = self.submodular.select(
                    submodular_spec["candidates"],
                    submodular_spec["utility_fn"],
                    budget_k=int(submodular_spec["budget_k"]),
                    costs=submodular_spec.get("costs"),
                    max_cost=submodular_spec.get("max_cost"),
                )

        stages_executed.append("DELEGATE_V34_UNIFIED_FUSION")
        v34_params = dict(v34_kwargs or {})
        reserved_v34 = {
            "task_id",
            "objective",
            "problem_class",
            "complexity",
            "risk",
            "reversible",
            "authorized",
            "project_id",
            "verified_outcome",
            "predicted_confidence",
            "failure_count",
        }
        colliding = sorted(k for k in v34_params if k in reserved_v34)
        if colliding:
            raise ValueError(f"v34_kwargs_collides_with_explicit_args:{','.join(colliding)}")
        if "uncertainty" not in v34_params:
            eff_unc = eff_uncertainty
        else:
            from .v35_cache_layout_compiler import _require_finite_float

            eff_unc = _require_finite_float("v34_kwargs.uncertainty", v34_params.pop("uncertainty"))
        v34_res = self.v34.orchestrate_unified_v34(
            task_id=task_id,
            objective=objective,
            problem_class=problem_class,
            complexity=complexity,
            risk=risk,
            uncertainty=eff_unc,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            verified_outcome=verified_outcome,
            predicted_confidence=predicted_confidence,
            failure_count=failure_count,
            **v34_params,
        )

        stages_executed.append("LEDGER_AND_FREE_ENERGY_SETTLE")
        ledger = self.ctx.writable_ledger
        if ledger is not None:
            ledger.append(
                task_id=task_id,
                event_type="v35_grand_cognitive_cycle",
                execution_id=str(v34_res.get("program_id", task_id)),
                payload={
                    "accepted": bool(v34_res.get("accepted", False)),
                    "engines_invoked": sorted(engines_out.keys()),
                    "shift_detected": bool(engines_out.get("kernel_mmd", {}).get("distribution_shift_detected", False)),
                    "is_authorization_grant": False,
                },
            )

        return {
            **v34_res,
            "v35_mode": "GRAND_V35",
            "v35_stages_executed": stages_executed,
            "v35_engines": engines_out,
            "is_authorization_grant": False,
            "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }


class V35TokenEconomyOS:
    """APEX V35 CHRONOS-COMPRESS Sovereign Token Economy Operating System.

    Composes cleanly over ``V34OmegaSynthesisOS`` (``self.v34``) while sharing a
    single ``V22OperationalStore``, ``EvidenceLedger``, ``CapabilityRegistry``,
    ``UnifiedCognitiveMemory``, and ``SkillTemplateLibrary`` (zero duplicate
    authorities, ``is_authorization_grant = False`` universally).
    """

    def __init__(
        self,
        *,
        candidate_root: Optional[Path] = None,
        db_path: Optional[Path] = None,
        ledger_path: Optional[Path] = None,
        registry: Optional[Any] = None,
        v34_synthesis: Optional[V34OmegaSynthesisOS] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        eff_ctx = ctx if ctx is not None else (getattr(v34_synthesis, "ctx", None) if v34_synthesis is not None else None)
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
        self.ctx.register_layer("v35-chronos", self)
        self._db_path = db_path
        self._ledger_path = ledger_path
        self._registry = registry
        self._v34: Optional[Any] = v34_synthesis
        self._v33: Optional[Any] = None
        self._v32: Optional[Any] = None
        self._cache_compiler: Optional[Any] = None
        self._ib_selector: Optional[Any] = None
        self._trace_compactor: Optional[Any] = None
        self._pin_guard: Optional[Any] = None
        self._rollback: Optional[Any] = None
        self._lift_certifier: Optional[Any] = None
        self._overcomp_gate: Optional[Any] = None

    @property
    def cache_compiler(self) -> Any:
        if self._cache_compiler is None:
            from .v35_cache_layout_compiler import CachePartitionCompiler

            self._cache_compiler = CachePartitionCompiler()
        return self._cache_compiler

    @cache_compiler.setter
    def cache_compiler(self, value: Any) -> None:
        self._cache_compiler = value

    @property
    def ib_selector(self) -> Any:
        if self._ib_selector is None:
            from .v35_ast_skeleton_slicer import InformationBottleneckSelector

            self._ib_selector = InformationBottleneckSelector()
        return self._ib_selector

    @ib_selector.setter
    def ib_selector(self, value: Any) -> None:
        self._ib_selector = value

    @property
    def trace_compactor(self) -> Any:
        if self._trace_compactor is None:
            from .v35_trace_compactor import TraceAndHistoryCompactor

            self._trace_compactor = TraceAndHistoryCompactor()
        return self._trace_compactor

    @trace_compactor.setter
    def trace_compactor(self, value: Any) -> None:
        self._trace_compactor = value

    @property
    def pin_guard(self) -> Any:
        if self._pin_guard is None:
            from .v35_compression_auditor import LosslessPinGuard

            self._pin_guard = LosslessPinGuard()
        return self._pin_guard

    @pin_guard.setter
    def pin_guard(self, value: Any) -> None:
        self._pin_guard = value

    @property
    def rollback(self) -> Any:
        if self._rollback is None:
            from .v35_compression_auditor import AdaptiveRollbackController

            self._rollback = AdaptiveRollbackController()
        return self._rollback

    @rollback.setter
    def rollback(self, value: Any) -> None:
        self._rollback = value

    @property
    def lift_certifier(self) -> Any:
        if self._lift_certifier is None:
            from .v35_compression_auditor import CompressionLiftCertifier

            self._lift_certifier = CompressionLiftCertifier()
        return self._lift_certifier

    @lift_certifier.setter
    def lift_certifier(self, value: Any) -> None:
        self._lift_certifier = value

    @property
    def overcomp_gate(self) -> Any:
        if self._overcomp_gate is None:
            from .v35_compression_auditor import OvercompressionGate

            self._overcomp_gate = OvercompressionGate()
        return self._overcomp_gate

    @overcomp_gate.setter
    def overcomp_gate(self, value: Any) -> None:
        self._overcomp_gate = value

    @property
    def v34(self) -> Any:
        if self._v34 is None:
            from .v34_os import V34OmegaSynthesisOS

            self._v34 = V34OmegaSynthesisOS(
                candidate_root=self.candidate_root,
                db_path=self._db_path,
                ledger_path=self._ledger_path,
                registry=self._registry,
                ctx=self.ctx,
            )
        return self._v34

    @v34.setter
    def v34(self, value: Any) -> None:
        self._v34 = value

    @property
    def v33(self) -> Any:
        if self._v33 is None:
            self._v33 = self.ctx.get_layer("v33-aion") or getattr(self.v34, "v33")
        return self._v33

    @v33.setter
    def v33(self, value: Any) -> None:
        self._v33 = value

    @property
    def v32(self) -> Any:
        if self._v32 is None:
            self._v32 = self.ctx.get_layer("v32") or getattr(self.v34, "v32")
        return self._v32

    @v32.setter
    def v32(self, value: Any) -> None:
        self._v32 = value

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

    @staticmethod
    def _collect_repo_files(repo_root: Path, max_files: int = 64) -> Dict[str, str]:
        root = Path(repo_root).resolve()
        if not root.is_dir() or max_files < 1:
            return {}
        out: Dict[str, str] = {}
        skip_parts = {".git", "__pycache__", ".venv", "node_modules", ".apex-omega"}
        for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in skip_parts)
            for fname in sorted(filenames):
                if not fname.endswith(".py"):
                    continue
                if len(out) >= max_files:
                    return out
                p = Path(dirpath) / fname
                try:
                    if not p.is_file():
                        continue
                    rel = p.resolve().relative_to(root)
                    if any(part in skip_parts for part in rel.parts):
                        continue
                    if p.stat().st_size > 128_000:
                        continue
                    out[rel.as_posix()] = p.read_text(encoding="utf-8", errors="replace")
                except (OSError, ValueError, RuntimeError):
                    continue
        return out

    def pack_context(
        self,
        *,
        files_by_path: Optional[Mapping[str, str]] = None,
        repo_root: Optional[Path] = None,
        pinned_symbols: Sequence[str] = (),
        required_symbols: Sequence[str] = (),
        static_segments: Sequence[PromptSegment] = (),
        pinned_items: Sequence[PinnedProofArtifact] = (),
        pin_module_invariants: bool = True,
        token_budget: int = 1200,
        prior_prefix_hash: Optional[str] = None,
    ) -> Dict[str, Any]:
        from .v35_ast_skeleton_slicer import extract_module_invariants
        from .v35_cache_layout_compiler import (
            PromptSegment,
            TIER_VOLATILE_DIFF,
            TIER_VOLATILE_TASK,
            _require_non_neg_int,
            estimate_tokens,
        )
        from .v35_compression_auditor import PinnedProofArtifact

        t0 = time.perf_counter()
        if not isinstance(token_budget, bool) and isinstance(token_budget, int) and token_budget < 0:
            return {
                "valid": False,
                "accepted": False,
                "error": "invalid_negative_token_budget",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        try:
            budget_i = _require_non_neg_int("token_budget", token_budget)
        except ValueError as exc:
            return {
                "valid": False,
                "accepted": False,
                "error": f"invalid_token_budget:{exc}",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        pin_items_list = list(pinned_items)
        for item in pin_items_list:
            if not isinstance(item, PinnedProofArtifact) or not item.content.strip():
                return {
                    "valid": False,
                    "accepted": False,
                    "error": "invalid_pinned_item:empty_or_wrong_type",
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
            if (
                isinstance(item.weight, bool)
                or not isinstance(item.weight, (int, float))
                or not math.isfinite(float(item.weight))
                or float(item.weight) <= 0.0
            ):
                return {
                    "valid": False,
                    "accepted": False,
                    "error": f"invalid_pinned_item_weight:{item.pin_id}",
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }
        src_map = dict(files_by_path) if files_by_path is not None else (
            self._collect_repo_files(repo_root) if repo_root is not None else {}
        )
        mod_inv_blocks: List[str] = []
        mod_inv_pins: List[PinnedProofArtifact] = []
        if bool(pin_module_invariants) and src_map:
            for mod_p in sorted(src_map.keys()):
                inv_lines = extract_module_invariants(src_map[mod_p], module_path=mod_p)
                if inv_lines:
                    mod_inv_blocks.append("\n".join(inv_lines))
                    for idx_inv, inv_line in enumerate(inv_lines):
                        mod_inv_pins.append(
                            PinnedProofArtifact(
                                pin_id=f"modinv:{mod_p}:{idx_inv}",
                                kind="security_invariant",
                                content=inv_line,
                                weight=2.0,
                            )
                        )
        # Reserve budget only for module invariants & pins NOT already covered inside pinned_symbols sources
        pinned_sym_text = ""
        if pinned_symbols and src_map:
            pinned_sym_set = set(pinned_symbols)
            # Include files containing explicitly pinned symbols so in-symbol pins aren't double-charged
            pinned_sym_text = "\n".join(
                src_map[p]
                for p in sorted(src_map.keys())
                if any(ps == p or ps.startswith(f"{p}:") or ps in src_map[p] for ps in pinned_sym_set)
            )
        uncovered_pre_pins = [
            p for p in pin_items_list if not pinned_sym_text or not self.pin_guard.audit_compression([p], pinned_sym_text).passed
        ]
        pin_reserve_tok = sum(estimate_tokens(b) for b in mod_inv_blocks) + sum(
            estimate_tokens(p.content) for p in uncovered_pre_pins
        )
        ib_budget = max(0, budget_i - pin_reserve_tok) if pin_reserve_tok > 0 else budget_i
        sel = self.ib_selector.slice_and_pack_repository(
            src_map,
            pinned_symbols=pinned_symbols,
            required_symbols=required_symbols,
            token_budget=ib_budget,
        )
        packed_code = "\n\n".join(str(item["content"]) for item in sel.selected_items)
        full_code = "\n\n".join(src_map[k] for k in sorted(src_map.keys()))

        cand_pin_segs: List[PromptSegment] = []
        base_pin_segs: List[PromptSegment] = []
        missing_mod_inv = [
            b for b in mod_inv_blocks if any(ln not in packed_code for ln in b.splitlines())
        ]
        mod_inv_extra_tok = estimate_tokens("\n\n".join(missing_mod_inv)) if missing_mod_inv else 0
        if missing_mod_inv:
            cand_pin_segs.append(
                PromptSegment(
                    "module-invariants",
                    "\n\n".join(missing_mod_inv),
                    tier_hint=TIER_VOLATILE_TASK,
                    pinned=True,
                )
            )
        diff_pins = [p for p in pin_items_list if p.kind == "unified_diff"]
        other_pins = [p for p in pin_items_list if p.kind != "unified_diff"]
        missing_other_pins = [
            p for p in other_pins if not self.pin_guard.audit_compression([p], packed_code).passed
        ]
        missing_diff_pins = [
            p for p in diff_pins if not self.pin_guard.audit_compression([p], packed_code).passed
        ]
        if missing_other_pins:
            cand_pin_segs.append(
                PromptSegment(
                    "pinned-proofs",
                    "\n\n".join(p.content for p in missing_other_pins),
                    tier_hint=TIER_VOLATILE_TASK,
                    pinned=True,
                )
            )
        if other_pins:
            base_pin_segs.append(
                PromptSegment(
                    "pinned-proofs",
                    "\n\n".join(p.content for p in other_pins),
                    tier_hint=TIER_VOLATILE_TASK,
                    pinned=True,
                )
            )
        if missing_diff_pins:
            cand_pin_segs.append(
                PromptSegment(
                    "pinned-diffs",
                    "\n\n".join(p.content for p in missing_diff_pins),
                    tier_hint=TIER_VOLATILE_DIFF,
                    pinned=True,
                )
            )
        if diff_pins:
            base_pin_segs.append(
                PromptSegment(
                    "pinned-diffs",
                    "\n\n".join(p.content for p in diff_pins),
                    tier_hint=TIER_VOLATILE_DIFF,
                    pinned=True,
                )
            )

        base_segs = (
            list(static_segments)
            + (
                [PromptSegment("repo-context", full_code, tier_hint=TIER_VOLATILE_TASK)]
                if full_code
                else [PromptSegment("empty", "", tier_hint=TIER_VOLATILE_TASK)]
            )
            + base_pin_segs
        )
        cand_segs = (
            list(static_segments)
            + (
                [PromptSegment("repo-context", packed_code, tier_hint=TIER_VOLATILE_TASK)]
                if src_map
                else [PromptSegment("empty", "", tier_hint=TIER_VOLATILE_TASK)]
            )
            + cand_pin_segs
        )

        admission = self.cache_compiler.compile_and_admit(
            base_segs,
            cand_segs,
            prior_prefix_hash=prior_prefix_hash,
            risk_drop=float(sel.risk_drop),
        )
        plan = admission.candidate_plan
        rendered = "\n\n".join(p for p in (plan.prefix_text if plan else "", plan.suffix_text if plan else "") if p)
        all_pins = pin_items_list + mod_inv_pins
        try:
            pin_audit = self.pin_guard.audit_compression(all_pins, rendered)
        except ValueError as exc:
            return {
                "valid": False,
                "accepted": False,
                "error": f"pin_audit_error:{exc}",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        total_risk_drop = float(sel.risk_drop) + float(pin_audit.risk_drop)
        if float(pin_audit.risk_drop) > 0.0:
            admission = self.cache_compiler.compile_and_admit(
                base_segs,
                cand_segs,
                prior_prefix_hash=prior_prefix_hash,
                risk_drop=total_risk_drop,
            )
            plan = admission.candidate_plan
            rendered = "\n\n".join(p for p in (plan.prefix_text if plan else "", plan.suffix_text if plan else "") if p)
        effective_used = sel.total_tokens_used + mod_inv_extra_tok
        effective_baseline = max(sel.baseline_tokens, estimate_tokens(full_code)) if full_code else sel.baseline_tokens
        effective_red_ratio = (
            round(max(0.0, 1.0 - (float(effective_used) / float(effective_baseline))), 6)
            if effective_baseline > 0
            else sel.token_reduction_ratio
        )
        empty_noop_ok = (not src_map) and (total_risk_drop == 0.0) and bool(admission.prefix_intact) and pin_audit.passed
        full_fit_ok = (
            effective_used <= effective_baseline
            and total_risk_drop == 0.0
            and bool(admission.prefix_intact)
            and pin_audit.passed
        )
        return {
            "valid": True,
            "accepted": bool((admission.accepted or empty_noop_ok or full_fit_ok) and pin_audit.passed),
            "file_count": len(src_map),
            "selected_ids": list(sel.selected_ids),
            "selected_items": [dict(x) for x in sel.selected_items],
            "pinned_ids_retained": list(sel.pinned_ids_retained),
            "pinned_retention_rate": sel.pinned_retention_rate,
            "required_recall": sel.required_recall,
            "total_tokens_used": effective_used,
            "baseline_tokens": effective_baseline,
            "token_reduction_ratio": effective_red_ratio,
            "j_ib_score": sel.j_ib_score,
            "milp_refined": sel.milp_refined,
            "prefix_hash": plan.prefix_hash if plan else "",
            "cache_admission": admission.to_dict(),
            "pin_audit": pin_audit.to_dict(),
            "rendered_text": rendered,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def fold_trace(
        self,
        *,
        raw_log: str,
        head_lines: int = 3,
        tail_lines: int = 3,
    ) -> Dict[str, Any]:
        from .v35_cache_layout_compiler import _require_non_neg_int

        t0 = time.perf_counter()
        try:
            hl = _require_non_neg_int("head_lines", head_lines)
            tl = _require_non_neg_int("tail_lines", tail_lines)
        except ValueError:
            return {
                "valid": False,
                "error": "invalid_anchor_line_counts",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        folded = self.trace_compactor.folder.dedup_tracebacks_and_anchors(
            raw_log,
            head_lines=hl,
            tail_lines=tl,
        )
        out = folded.to_dict()
        out["valid"] = True
        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return out

    def compact_history(
        self,
        *,
        states: Sequence[EpisodicStateSnapshot],
        raw_turn_transcripts: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        res = self.trace_compactor.checkpointer.compact_turns(
            states,
            raw_turn_transcripts=raw_turn_transcripts,
        )
        out = res.to_dict()
        out["valid"] = bool(res.exact_reconstruction_verified)
        out["rendered_text"] = res.rendered_text
        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return out

    def audit_tokens(
        self,
        *,
        pinned_items: Sequence[PinnedProofArtifact] = (),
        compressed_text: str = "",
        uncompressed_baseline: str = "",
        trials: Sequence[CompressionTrialOutcome] = (),
        proposed_token_budget: Optional[int] = None,
        baseline_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        from .v35_cache_layout_compiler import _require_non_neg_int

        t0 = time.perf_counter()
        try:
            prop_i = _require_non_neg_int("proposed_token_budget", proposed_token_budget) if proposed_token_budget is not None else None
            base_i = _require_non_neg_int("baseline_tokens", baseline_tokens) if baseline_tokens is not None else None
        except ValueError as exc:
            return {
                "valid": False,
                "passed": False,
                "error": f"invalid_audit_budget:{exc}",
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        pin_audit = self.pin_guard.audit_compression(pinned_items, compressed_text)
        rb_res = None
        if not pin_audit.passed and uncompressed_baseline:
            rb_res = self.rollback.recover(
                pinned_items=pinned_items,
                artifacts=(),
                compressed_text=compressed_text,
                uncompressed_baseline=uncompressed_baseline,
                fidelity_passed=True,
            )
        lift_res = self.lift_certifier.certify(trials) if trials else None
        gate_res = (
            self.overcomp_gate.evaluate_and_clamp(
                calibration_trials=trials,
                proposed_token_budget=prop_i,
                baseline_tokens=base_i,
            )
            if (trials and prop_i is not None and base_i is not None)
            else None
        )
        pin_ok = bool(pin_audit.passed or (rb_res is not None and rb_res.post_escalation_audit.passed))
        lift_ok = True if lift_res is None else bool(lift_res.certified)
        gate_ok = True if gate_res is None else bool(gate_res.admitted)
        passed = bool(pin_ok and lift_ok and gate_ok)
        return {
            "valid": True,
            "passed": passed,
            "pin_audit": pin_audit.to_dict(),
            "rollback": rb_res.to_dict() if rb_res is not None else None,
            "lift_certification": lift_res.to_dict() if lift_res is not None else None,
            "overcompression_gate": gate_res.to_dict() if gate_res is not None else None,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def execute_token_optimal_cycle(
        self,
        *,
        task_id: str = "v35-chronos-cycle",
        objective: str = "Token-optimal engineering cycle",
        complexity: str = "medium",
        risk: str = "R1",
        uncertainty: float = 0.25,
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        files_by_path: Optional[Mapping[str, str]] = None,
        pinned_symbols: Sequence[str] = (),
        required_symbols: Sequence[str] = (),
        raw_log: str = "",
        states: Sequence[EpisodicStateSnapshot] = (),
        pinned_items: Sequence[PinnedProofArtifact] = (),
        token_budget: int = 1200,
        prior_prefix_hash: Optional[str] = None,
    ) -> Dict[str, Any]:
        from .v35_cache_layout_compiler import _require_finite_float, _require_non_neg_int, estimate_tokens

        t0 = time.perf_counter()
        if authorized is not True:
            return {
                "valid": False,
                "accepted": False,
                "verdict": "REFUSED_UNAUTHORIZED",
                "status": "AUTHORIZATION_REQUIRED",
                "reason": "v35_cycle_requires_authorized_true",
                "is_authorization_grant": False,
                "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        try:
            unc_f = _require_finite_float("uncertainty", uncertainty)
            budget_i = _require_non_neg_int("token_budget", token_budget)
        except ValueError as exc:
            return {
                "valid": False,
                "accepted": False,
                "status": "INVALID_PARAMETERS",
                "reason": str(exc),
                "is_authorization_grant": False,
                "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
        if unc_f < 0.0 or unc_f > 1.0 or risk not in ("R0", "R1", "R2", "R3") or not isinstance(reversible, bool):
            return {
                "valid": False,
                "accepted": False,
                "status": "INVALID_PARAMETERS",
                "reason": "invalid_cycle_control_parameters",
                "is_authorization_grant": False,
                "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        is_reflex = (
            complexity == "simple"
            and risk in ("R0", "R1")
            and reversible
            and 0.0 <= unc_f < 0.2
        )
        stages: List[str] = []
        if is_reflex and not files_by_path and not raw_log and not states and not pinned_items:
            stages.append("LOSSLESS_PIN_AUDIT")
            ledger_ok = True
            ledger_error: Optional[str] = None
            target_ledger = self.ctx.writable_ledger
            if target_ledger is not None and hasattr(target_ledger, "append"):
                stages.append("LEDGER_SETTLE")
                try:
                    target_ledger.append(
                        task_id=task_id,
                        event_type="v35_chronos_token_economy_cycle",
                        execution_id=task_id,
                        payload={
                            "accepted": True,
                            "stages": stages,
                            "is_authorization_grant": False,
                        },
                    )
                except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError) as exc:
                    ledger_ok = False
                    ledger_error = f"{type(exc).__name__}:{exc}"
            accepted = ledger_ok
            out_fast: Dict[str, Any] = {
                "valid": accepted,
                "accepted": accepted,
                "task_id": task_id,
                "v35_mode": "CHRONOS_COMPRESS",
                "reflex_fast_path": True,
                "stages_executed": stages,
                "pack": None,
                "trace": None,
                "history": None,
                "pin_audit": {
                    "passed": True,
                    "pin_count": 0,
                    "retained_count": 0,
                    "pin_recall": 1.0,
                    "risk_drop": 0.0,
                    "dropped_pin_ids": [],
                    "dropped_details": [],
                    "action": "PASS",
                    "is_authorization_grant": False,
                },
                "rollback": None,
                "v34": None,
                "ledger_recorded": ledger_ok,
                "compacted_tokens": 0,
                "baseline_tokens": 0,
                "rendered_text": "",
                "is_authorization_grant": False,
                "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }
            if ledger_error is not None:
                out_fast["ledger_error"] = ledger_error
            return out_fast

        trace_block = ""
        trace_res: Optional[Dict[str, Any]] = None
        if raw_log:
            stages.append("TRACE_LOG_FOLDING")
            trace_res = self.fold_trace(raw_log=raw_log)
            trace_block = str(trace_res.get("rendered_text", ""))

        hist_block = ""
        hist_res: Optional[Dict[str, Any]] = None
        if states:
            stages.append("EPISODIC_DELTA_CHECKPOINT")
            hist_res = self.compact_history(states=states)
            hist_block = str(hist_res.get("rendered_text", ""))

        packed_block = ""
        pack_res: Optional[Dict[str, Any]] = None
        if files_by_path:
            stages.append("IB_AST_CONTEXT_PACK")
            th_rendered = "\n\n".join(x for x in (trace_block, hist_block) if x.strip())
            if pinned_items and th_rendered:
                th_audit = self.pin_guard.audit_compression(pinned_items, th_rendered)
                dropped_set = set(th_audit.dropped_pin_ids)
                pack_pins = [p for p in pinned_items if p.pin_id in dropped_set]
            else:
                pack_pins = list(pinned_items)
            consumed_tok = int((trace_res or {}).get("compacted_tokens", 0)) + int((hist_res or {}).get("compacted_tokens", 0))
            pack_budget = max(0, budget_i - consumed_tok)
            pack_res = self.pack_context(
                files_by_path=files_by_path,
                pinned_symbols=pinned_symbols,
                required_symbols=required_symbols,
                pinned_items=pack_pins,
                token_budget=pack_budget,
                prior_prefix_hash=prior_prefix_hash,
            )
            packed_block = str(pack_res.get("rendered_text", ""))

        combined_comp = "\n\n".join(x for x in (packed_block, trace_block, hist_block) if x.strip())
        combined_base = "\n\n".join(
            x
            for x in (
                "\n\n".join(files_by_path.values()) if files_by_path else "",
                raw_log,
            )
            if x.strip()
        )

        stages.append("LOSSLESS_PIN_AUDIT")
        pin_audit = self.pin_guard.audit_compression(pinned_items, combined_comp)
        rb_res = None
        if not pin_audit.passed:
            stages.append("ADAPTIVE_ROLLBACK_ESCALATION")
            rb_res = self.rollback.recover(
                pinned_items=pinned_items,
                artifacts=(),
                compressed_text=combined_comp,
                uncompressed_baseline=combined_base or combined_comp,
                fidelity_passed=True,
            )
            combined_comp = rb_res.rendered_text
            pin_audit = rb_res.post_escalation_audit

        v34_block: Optional[Dict[str, Any]] = None
        if not is_reflex:
            stages.append("DELEGATE_V34_OMEGA_SYNTHESIS")
            v34_block = self.v34.orchestrate_v34_synthesis(
                task_id=task_id,
                objective=objective,
                complexity=complexity,
                risk=risk,
                uncertainty=unc_f,
                reversible=reversible,
                authorized=authorized,
                project_id=project_id,
            )

        pack_ok = pack_res is None or (bool(pack_res.get("valid")) and bool(pack_res.get("accepted")))
        trace_ok = trace_res is None or bool(trace_res.get("valid"))
        hist_ok = hist_res is None or bool(hist_res.get("valid"))
        v34_ok = v34_block is None or bool(v34_block.get("accepted", False))
        accepted_pre_ledger = bool(pin_audit.passed) and pack_ok and trace_ok and hist_ok and v34_ok

        ledger_ok = True
        ledger_error: Optional[str] = None
        target_ledger = self.ctx.writable_ledger
        if target_ledger is not None and hasattr(target_ledger, "append"):
            stages.append("LEDGER_SETTLE")
            try:
                target_ledger.append(
                    task_id=task_id,
                    event_type="v35_chronos_token_economy_cycle",
                    execution_id=task_id,
                    payload={
                        "accepted": bool(accepted_pre_ledger),
                        "stages": stages,
                        "is_authorization_grant": False,
                    },
                )
            except (OSError, sqlite3.Error, ValueError, TypeError, RuntimeError) as exc:
                ledger_ok = False
                ledger_error = f"{type(exc).__name__}:{exc}"

        accepted = bool(accepted_pre_ledger and ledger_ok)
        out_cycle: Dict[str, Any] = {
            "valid": accepted,
            "accepted": accepted,
            "task_id": task_id,
            "v35_mode": "CHRONOS_COMPRESS",
            "reflex_fast_path": is_reflex,
            "stages_executed": stages,
            "pack": pack_res,
            "trace": trace_res,
            "history": hist_res,
            "pin_audit": pin_audit.to_dict(),
            "rollback": rb_res.to_dict() if rb_res is not None else None,
            "v34": v34_block,
            "ledger_recorded": ledger_ok,
            "compacted_tokens": estimate_tokens(combined_comp),
            "baseline_tokens": estimate_tokens(combined_base),
            "rendered_text": combined_comp,
            "is_authorization_grant": False,
            "v35_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }
        if ledger_error is not None:
            out_cycle["ledger_error"] = ledger_error
        return out_cycle
