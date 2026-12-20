"""Unified Coding-Agent Sovereign Facade (P-25) over V1-HEAD APEX INFINITY engines.

Composes V1-V18 canonical contracts/gates, V22-V33 topological/causal/formal engines,
V34 SyGuS+PCPC synthesis/merge/arena, V35 cache-aware token compression, and V40
over ONE flat `ApexRuntimeContext` with strict `is_authorization_grant = False`
and zero-DB-creation parity on read-only paths.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

TYPE_CHECKING = False
if TYPE_CHECKING:
    from .runtime_context import ApexRuntimeContext

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)

from apex_common import (  # noqa: E402
    closing_ro,
    finite_float_val,
    has_auth_grant_spoof,
    has_sensitive_os_path_or_secret,
    is_sensitive_workspace_cwd,
    loads_strict_json,
    read_confined_text,
    strict_bool_val,
    strict_int_val,
)

FACADE_COMMANDS: Tuple[str, ...] = (
    "auto",
    "map",
    "diagnose",
    "strategize",
    "verify",
    "repair",
    "pack",
    "health",
    "bench",
)
_VALID_RISKS = frozenset({"R0", "R1", "R2", "R3"})
_VALID_COMPLEXITIES = frozenset({"simple", "moderate", "complex", "deep"})
_UNCERTAINTY_MAP: Dict[str, float] = {"low": 0.15, "medium": 0.5, "high": 0.85}


def _err(
    error: str,
    *,
    t0: float,
    command: str,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "valid": False,
        "ok": False,
        "command": command,
        "error": error,
        "is_authorization_grant": False,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
    }
    if extra:
        out.update(extra)
    out["is_authorization_grant"] = False
    return out


def _guard_payload(payload: Any, *, command: str, t0: float) -> Optional[Dict[str, Any]]:
    if has_auth_grant_spoof(payload):
        return _err("authorization_grant_spoof_rejected", t0=t0, command=command)
    if has_sensitive_os_path_or_secret(payload):
        return _err("secret_or_sensitive_path_rejected", t0=t0, command=command)
    return None


def _normalize_pinned_items(
    raw_items: Sequence[Any],
    artifact_cls: Any,
    *,
    command: str,
    t0: float,
) -> Tuple[Optional[List[Any]], Optional[Dict[str, Any]]]:
    pins: List[Any] = []
    for idx, raw_p in enumerate(raw_items):
        if isinstance(raw_p, artifact_cls):
            pins.append(raw_p)
        elif isinstance(raw_p, Mapping):
            try:
                pins.append(
                    artifact_cls(
                        pin_id=str(raw_p.get("pin_id", f"pin_{idx}")),
                        kind=str(raw_p.get("kind", "abi_contract")),
                        content=str(raw_p.get("content", "")),
                        weight=finite_float_val(raw_p.get("weight", 1.0), label=f"pinned_items[{idx}].weight"),
                    )
                )
            except (TypeError, ValueError) as exc:
                return None, _err(f"invalid_pinned_item:{exc}", t0=t0, command=command)
        else:
            return None, _err("invalid_pinned_item_type", t0=t0, command=command)
    return pins, None


def __getattr__(name: str) -> Any:
    if name == "try_fast_reflex_dispatch":
        from .runtime_context import try_fast_reflex_dispatch as _tfr

        globals()["try_fast_reflex_dispatch"] = _tfr
        return _tfr
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _resolve_fast_reflex() -> Any:
    fn = globals().get("try_fast_reflex_dispatch")
    if fn is not None:
        return fn
    return __getattr__("try_fast_reflex_dispatch")


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    import math

    if not sorted_vals:
        return 0.0
    pos = max(0.0, min(1.0, q)) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac


def _isolate_fn_in_module(
    source_code: Optional[str],
    fn_name: Optional[str],
) -> Optional[Tuple[str, List[str], int, int]]:
    """Extract top-level target function slice if source_code is a multi-statement module."""
    if not source_code or not fn_name or not str(source_code).strip():
        return None
    import ast

    try:
        tree = ast.parse(source_code)
    except SyntaxError:
        return None
    if len(tree.body) <= 1:
        return None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_name:
            decs = [getattr(d, "lineno", node.lineno) for d in node.decorator_list]
            start_idx = min([node.lineno] + decs) - 1
            end_idx = int(node.end_lineno or node.lineno)
            lines = source_code.splitlines(keepends=False)
            fn_slice = "\n".join(lines[start_idx:end_idx]) + "\n"
            return fn_slice, lines, start_idx, end_idx
    return None


class ApexSovereignFacade:
    """Single-context coding-agent facade routing cleanly across V1-HEAD APEX layers."""

    def __init__(
        self,
        *,
        ctx: Optional[ApexRuntimeContext] = None,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        read_only: bool = False,
    ) -> None:
        from .runtime_context import ensure_runtime_context

        raw_root = candidate_root if candidate_root is not None else Path.cwd()
        resolved_root = Path(raw_root).resolve()
        if is_sensitive_workspace_cwd(raw_root) or is_sensitive_workspace_cwd(resolved_root):
            raise ValueError("secret_or_sensitive_path_rejected")
        self.candidate_root = resolved_root
        self.read_only = bool(read_only)
        effective_db = None if (self.read_only and db_path is not None and not Path(db_path).exists()) else db_path
        effective_led = None if (self.read_only and ledger_path is not None and not Path(ledger_path).exists()) else ledger_path
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=self.candidate_root,
            db_path=effective_db,
            ledger_path=effective_led,
            read_only=self.read_only,
        )
        self.is_authorization_grant: bool = False
        self._v33: Any = None
        self._v34: Any = None
        self._v35: Any = None
        self._bridge: Any = None

    def _get_v33(self) -> Any:
        if self._v33 is None:
            from .v33_os import V33AionOS

            self._v33 = V33AionOS(
                candidate_root=self.candidate_root,
                ctx=self.ctx,
            )
        return self._v33

    def _get_v34(self) -> Any:
        if self._v34 is None:
            from .v34_os import V34OmegaSynthesisOS

            self._v34 = V34OmegaSynthesisOS(
                candidate_root=self.candidate_root,
                ctx=self.ctx,
            )
        return self._v34

    def _get_v35(self) -> Any:
        if self._v35 is None:
            from .v35_os import V35TokenEconomyOS

            self._v35 = V35TokenEconomyOS(
                candidate_root=self.candidate_root,
                ctx=self.ctx,
            )
        return self._v35

    def _get_bridge(self) -> Any:
        if self._bridge is None:
            from .unified_bridge import UnifiedArchitectureBridge

            self._bridge = UnifiedArchitectureBridge(
                candidate_root=self.candidate_root,
                ctx=self.ctx,
                read_only=self.read_only,
            )
        return self._bridge

    def auto(
        self,
        *,
        objective: str,
        task_id: str = "apex-auto",
        complexity: str = "moderate",
        risk: str = "R1",
        reversible: bool = True,
        uncertainty_high: bool = False,
        authorized: bool = False,
        source_code: Optional[str] = None,
        before_source: Optional[str] = None,
        fn_name: Optional[str] = None,
        failing_inputs: Sequence[Tuple[Any, ...]] = (),
        token_budget: int = 1200,
    ) -> Dict[str, Any]:
        """Adaptively route a coding-agent objective to REFLEX, verify/repair, or bridged orchestration."""
        t0 = time.perf_counter()
        if not isinstance(objective, str) or not objective.strip():
            return _err("empty_objective", t0=t0, command="auto")
        if complexity not in _VALID_COMPLEXITIES:
            return _err(f"invalid_complexity:{complexity}", t0=t0, command="auto")
        if risk not in _VALID_RISKS:
            return _err(f"invalid_risk:{risk}", t0=t0, command="auto")
        if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget < 0:
            return _err("invalid_token_budget", t0=t0, command="auto")

        blocked = _guard_payload(
            {"objective": objective, "task_id": task_id, "source_code": source_code, "before_source": before_source},
            command="auto",
            t0=t0,
        )
        if blocked is not None:
            return blocked

        # Fail closed when irreversible / high-risk execution is requested without authorization
        if risk in ("R2", "R3") and (not reversible or failing_inputs) and authorized is not True:
            return _err(
                "r2_r3_execution_requires_explicit_authorization",
                t0=t0,
                command="auto",
                extra={"risk": risk, "reversible": reversible, "route": "BLOCKED_FAIL_CLOSED"},
            )

        # Fast-path REFLEX dispatch when authorized, low-risk, reversible, simple, and no code verification payload
        if (
            complexity == "simple"
            and risk in ("R0", "R1")
            and reversible is True
            and not uncertainty_high
            and source_code is None
            and authorized is True
        ):
            reflex = _resolve_fast_reflex()(
                top_version=40,
                t0=t0,
                task_id=task_id,
                objective=objective,
                problem_class="general",
                complexity=complexity,
                risk=risk,
                uncertainty=_UNCERTAINTY_MAP["low"],
                reversible=True,
                authorized=True,
                project_id="default",
                has_payload=False,
                failure_count=0,
            )
            if reflex is not None:
                accepted = bool(reflex.get("accepted", False))
                return {
                    **reflex,
                    "valid": accepted,
                    "ok": accepted,
                    "command": "auto",
                    "route": "FAST_REFLEX",
                    "is_authorization_grant": False,
                    "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
                }

        # Code verification / repair path if source_code provided
        if source_code is not None and fn_name and failing_inputs and authorized is True:
            rep = self.repair(
                task_id=task_id,
                source_code=source_code,
                fn_name=fn_name,
                failing_inputs=failing_inputs,
                authorized=True,
            )
            return {
                "valid": bool(rep.get("verified", False)),
                "ok": bool(rep.get("verified", False)),
                "command": "auto",
                "route": "SYGUS_REPAIR_PCPC",
                "repair": rep,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if source_code is not None:
            ver = self.verify(
                source_code=source_code,
                before_source=before_source,
                fn_name=fn_name,
                authorized=authorized,
            )
            return {
                "valid": bool(ver.get("valid", False)),
                "ok": bool(ver.get("ok", ver.get("verified", False))),
                "command": "auto",
                "route": "FORMAL_VERIFY",
                "verification": ver,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        if authorized is True:
            bridge_out = self._get_bridge().run_bridged_cycle(
                task_id=task_id,
                objective=objective,
                complexity=complexity,
                risk=risk,
                reversible=reversible,
                authorized=True,
                token_budget=token_budget,
            )
            map_out = self.map_repo(token_budget=min(token_budget, 800)) if self.candidate_root.is_dir() else None
            accepted = bool(bridge_out.get("accepted", False))
            return {
                "valid": accepted,
                "ok": accepted,
                "command": "auto",
                "route": "BRIDGED_DELIBERATIVE",
                "bridge": bridge_out,
                "repo_map": map_out,
                "is_authorization_grant": False,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
            }

        # Read-only deliberative R0/R1 planning route: validates canonical contract & FSM + repo map without authoring actions
        bridge = self._get_bridge()
        c_res = bridge.validate_canonical_contract(
            "TaskSpec",
            {"task_id": task_id, "objective": objective, "risk_classification": risk},
        )
        fsm_res = bridge.transition_cog_fsm(
            task_id=task_id,
            from_state="IDLE",
            to_state="PERCEIVING",
            risk=risk,
            authorized=False,
            record_ledger=False,
        )
        map_out = self.map_repo(token_budget=min(token_budget, 800)) if self.candidate_root.is_dir() else None
        plan_ok = bool(c_res.get("valid", False) and fsm_res.get("valid", False))
        return {
            "valid": plan_ok,
            "ok": plan_ok,
            "command": "auto",
            "route": "READ_ONLY_DELIBERATIVE",
            "commitment_stage": "PROPOSED_READ_ONLY",
            "contract_check": c_res,
            "cog_fsm_transition": fsm_res,
            "repo_map": map_out,
            "is_authorization_grant": False,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def map_repo(
        self,
        *,
        repo_root: Optional[Path] = None,
        seed_queries: Sequence[str] = (),
        token_budget: int = 800,
    ) -> Dict[str, Any]:
        """Execute topological + spectral repository mapping (V33 Layer 1)."""
        t0 = time.perf_counter()
        if isinstance(token_budget, bool) or not isinstance(token_budget, int) or token_budget < 0:
            return _err("invalid_token_budget", t0=t0, command="map")
        blocked = _guard_payload({"seed_queries": list(seed_queries)}, command="map", t0=t0)
        if blocked is not None:
            return blocked
        target_root = repo_root or self.candidate_root
        if is_sensitive_workspace_cwd(target_root):
            return _err("secret_or_sensitive_path_rejected", t0=t0, command="map")
        res = self._get_v33().map_repository(
            repo_root=target_root,
            seed_queries=seed_queries,
            token_budget=token_budget,
        )
        res["command"] = "map"
        res["ok"] = bool(res.get("valid", False))
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def diagnose(
        self,
        *,
        candidates: Sequence[str],
        test_outcomes: Optional[Sequence[Dict[str, Any]]] = None,
        trace_observations: Optional[Sequence[Dict[str, Any]]] = None,
        priors: Optional[Dict[str, float]] = None,
        dependency_edges: Sequence[Tuple[str, str]] = (),
        symptom_node: Optional[str] = None,
        probes: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Run Bayesian causal + IDS root-cause localization (V33 Layer 2)."""
        t0 = time.perf_counter()
        if not candidates:
            return _err("empty_candidates", t0=t0, command="diagnose")
        blocked = _guard_payload(
            {"candidates": list(candidates), "test_outcomes": test_outcomes, "symptom_node": symptom_node},
            command="diagnose",
            t0=t0,
        )
        if blocked is not None:
            return blocked
        res = self._get_v33().diagnose_faults(
            candidates=candidates,
            test_outcomes=test_outcomes,
            trace_observations=trace_observations,
            priors=priors,
            dependency_edges=dependency_edges,
            symptom_node=symptom_node,
            probes=probes,
        )
        res["command"] = "diagnose"
        res["ok"] = bool(res.get("valid", False))
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def strategize(
        self,
        *,
        candidate_steps: Sequence[Dict[str, Any]] = (),
        edit_candidates: Optional[Sequence[Dict[str, Any]]] = None,
        pareto_candidates: Sequence[Dict[str, Any]] = (),
        transport_audit: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run CVaR-Pareto + execution-guided engineering strategy selection (V33 Layer 4)."""
        t0 = time.perf_counter()
        blocked = _guard_payload(
            {"candidate_steps": list(candidate_steps), "edit_candidates": edit_candidates, "pareto_candidates": list(pareto_candidates)},
            command="strategize",
            t0=t0,
        )
        if blocked is not None:
            return blocked
        res = self._get_v33().strategize_engineering(
            candidate_steps=candidate_steps,
            edit_candidates=edit_candidates,
            pareto_candidates=pareto_candidates,
            transport_audit=transport_audit,
        )
        res["command"] = "strategize"
        res["ok"] = bool(res.get("valid", False))
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def verify(
        self,
        *,
        source_code: str,
        before_source: Optional[str] = None,
        fn_name: Optional[str] = None,
        property_kind: str = "non_exception",
        inputs: Optional[Sequence[Tuple[Any, ...]]] = None,
        authorized: bool = False,
        run_mutation_probe: bool = False,
        old_test_source: Optional[str] = None,
        new_test_source: Optional[str] = None,
        caller_sources: Optional[Dict[str, str]] = None,
        contract_name: Optional[str] = None,
        contract_payload: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Verify patch via DBM + DPLL(T) + isolated CEGIS + mutation gate (plus optional contract check)."""
        t0 = time.perf_counter()
        blocked = _guard_payload(
            {
                "source_code": source_code,
                "before_source": before_source,
                "fn_name": fn_name,
                "contract_name": contract_name,
                "contract_payload": dict(contract_payload or {}),
                "old_test_source": old_test_source,
                "new_test_source": new_test_source,
                "caller_sources": dict(caller_sources or {}) if isinstance(caller_sources, Mapping) else caller_sources,
                "inputs": list(inputs) if inputs is not None else None,
            },
            command="verify",
            t0=t0,
        )
        if blocked is not None:
            return blocked

        contract_res: Optional[Dict[str, Any]] = None
        if contract_name is not None:
            contract_res = self._get_bridge().validate_canonical_contract(contract_name, contract_payload or {})
            if not contract_res.get("valid", False):
                if has_sensitive_os_path_or_secret(contract_res):
                    contract_res = {
                        "valid": False,
                        "error": "secret_or_sensitive_path_rejected",
                        "is_authorization_grant": False,
                    }
                    err_label = "secret_or_sensitive_path_rejected"
                else:
                    err_label = "canonical_contract_failed"
                return _err(
                    err_label,
                    t0=t0,
                    command="verify",
                    extra={"verified": False, "contract_check": contract_res},
                )

        if authorized is not True:
            return _err(
                "REFUSED_UNAUTHORIZED",
                t0=t0,
                command="verify",
                extra={"verified": False, "verdict": "PATCH_BLOCKED"},
            )

        if source_code.strip():
            import ast

            try:
                ast.parse(source_code)
            except SyntaxError as exc:
                return _err(f"syntax_error:{exc.msg}", t0=t0, command="verify", extra={"verified": False})

        new_slice = _isolate_fn_in_module(source_code, fn_name)
        old_slice = _isolate_fn_in_module(before_source, fn_name) if before_source else None
        gate_source = new_slice[0] if new_slice is not None else source_code
        gate_before = old_slice[0] if old_slice is not None else before_source

        res = self._get_v33().verify_patch(
            source_code=gate_source,
            before_source=gate_before,
            fn_name=fn_name,
            property_kind=property_kind,
            inputs=inputs,
            authorized=authorized,
            run_mutation_probe=run_mutation_probe,
            old_test_source=old_test_source,
            new_test_source=new_test_source,
            caller_sources=caller_sources,
        )
        is_ok = bool(res.get("verified", False))
        res["valid"] = is_ok
        res["ok"] = is_ok
        res["command"] = "verify"
        if contract_res is not None:
            res["contract_check"] = contract_res
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def repair(
        self,
        *,
        task_id: str = "apex-repair",
        source_code: str,
        fn_name: str,
        failing_inputs: Sequence[Tuple[Any, ...]] = (),
        passing_inputs: Sequence[Tuple[Any, ...]] = (),
        property_kind: str = "non_exception",
        min_scsc_score: float = 0.75,
        authorized: bool = False,
        compile_pcpc: bool = True,
    ) -> Dict[str, Any]:
        """Synthesize minimal AST repair via SyGuS and compile tamper-evident PCPC certificate."""
        t0 = time.perf_counter()
        if authorized is not True:
            return _err(
                "repair_requires_authorized_true",
                t0=t0,
                command="repair",
                extra={"synthesized": False, "verified": False, "pcpc_verified": False},
            )
        blocked = _guard_payload({"task_id": task_id, "source_code": source_code, "fn_name": fn_name}, command="repair", t0=t0)
        if blocked is not None:
            return blocked
        fn_slice_info = _isolate_fn_in_module(source_code, fn_name)
        target_src = fn_slice_info[0] if fn_slice_info is not None else source_code
        res = self._get_v34().synthesize_and_certify_repair(
            task_id=task_id,
            source_code=target_src,
            fn_name=fn_name,
            failing_inputs=failing_inputs,
            passing_inputs=passing_inputs,
            property_kind=property_kind,
            min_scsc_score=min_scsc_score,
            authorized=True,
            compile_pcpc=False if fn_slice_info is not None else compile_pcpc,
        )
        if fn_slice_info is not None and res.get("verified") and res.get("patched_source"):
            from .v34_sygus_pcc import ProofCarryingPatchCompiler

            _orig_fn, lines, s_idx, e_idx = fn_slice_info
            patched_fn = str(res["patched_source"])
            patched_lines = patched_fn.splitlines(keepends=False)
            trailing_nl = "\n" if source_code.endswith("\n") else ""
            full_repaired = "\n".join(lines[:s_idx] + patched_lines + lines[e_idx:]) + trailing_nl
            import ast

            try:
                ast.parse(full_repaired)
            except SyntaxError as exc:
                return _err(
                    f"spliced_syntax_error:{exc.msg}",
                    t0=t0,
                    command="repair",
                    extra={"synthesized": False, "verified": False, "pcpc_verified": False},
                )
            res["patched_source"] = full_repaired
            res["repaired_source"] = full_repaired
            res["module_spliced"] = True
            if compile_pcpc:
                all_inputs = tuple(failing_inputs) + tuple(passing_inputs)
                ver_report = self._get_v33().verify_patch(
                    source_code=patched_fn,
                    before_source=fn_slice_info[0],
                    fn_name=fn_name,
                    property_kind=property_kind,
                    inputs=all_inputs if all_inputs else None,
                    authorized=True,
                )
                ledger_head = "GENESIS"
                if self.ctx is not None and getattr(self.ctx, "ledger", None) is not None:
                    led = self.ctx.ledger
                    h = getattr(led, "head_hash", None)
                    if isinstance(h, str) and h:
                        ledger_head = h
                    elif hasattr(led, "_tail_state"):
                        ledger_head = str(led._tail_state(read_only=True)[1] or "GENESIS")
                cert_out = ProofCarryingPatchCompiler.compile_certificate(
                    task_id=task_id,
                    pre_source=source_code,
                    post_source=full_repaired,
                    fn_name=fn_name,
                    verification_report=ver_report,
                    evidence_ledger_head=ledger_head,
                )
                res["certificate"] = cert_out.get("certificate")
                res["pcpc_verified"] = bool(cert_out.get("compiled", False))
                if not res["pcpc_verified"]:
                    res["verified"] = False
                    res["accepted"] = False
        else:
            res["repaired_source"] = res.get("patched_source")
            res["module_spliced"] = False
        res["valid"] = bool(res.get("verified", False))
        res["ok"] = bool(res.get("verified", False))
        res["command"] = "repair"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def pack(
        self,
        *,
        files_by_path: Optional[Mapping[str, str]] = None,
        repo_root: Optional[Path] = None,
        pinned_symbols: Sequence[str] = (),
        required_symbols: Sequence[str] = (),
        pinned_items: Sequence[Dict[str, Any]] = (),
        static_segments: Sequence[Any] = (),
        token_budget: int = 1200,
        prior_prefix_hash: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Compress repo context with cache-prefix preservation and Tier-0 lossless pinning (V35)."""
        t0 = time.perf_counter()
        from .v35_compression_auditor import PinnedProofArtifact

        blocked = _guard_payload(
            {"pinned_symbols": list(pinned_symbols), "required_symbols": list(required_symbols), "pinned_items": list(pinned_items)},
            command="pack",
            t0=t0,
        )
        if blocked is not None:
            return blocked

        pins, pin_err = _normalize_pinned_items(pinned_items, PinnedProofArtifact, command="pack", t0=t0)
        if pin_err is not None or pins is None:
            return pin_err or _err("invalid_pinned_item_type", t0=t0, command="pack")

        use_root = None if files_by_path is not None else (repo_root or self.candidate_root)
        if use_root is not None and is_sensitive_workspace_cwd(use_root):
            return _err("secret_or_sensitive_path_rejected", t0=t0, command="pack")
        res = self._get_v35().pack_context(
            files_by_path=files_by_path,
            repo_root=use_root,
            pinned_symbols=pinned_symbols,
            required_symbols=required_symbols,
            pinned_items=pins,
            static_segments=list(static_segments),
            token_budget=token_budget,
            prior_prefix_hash=prior_prefix_hash,
        )
        res["ok"] = bool(res.get("valid", False) and res.get("accepted", False))
        res["command"] = "pack"
        res["is_authorization_grant"] = False
        return res

    def fold_trace(
        self,
        *,
        raw_log: str,
        head_lines: int = 3,
        tail_lines: int = 3,
    ) -> Dict[str, Any]:
        """Fold repetitive stacktraces/logs structurally (V35)."""
        t0 = time.perf_counter()
        blocked = _guard_payload({"raw_log": raw_log}, command="fold_trace", t0=t0)
        if blocked is not None:
            return blocked
        res = self._get_v35().fold_trace(raw_log=raw_log, head_lines=head_lines, tail_lines=tail_lines)
        res["ok"] = bool(res.get("valid", False))
        res["command"] = "fold_trace"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def compact_history(
        self,
        *,
        states: Sequence[Any],
        raw_turn_transcripts: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Checkpoint episodic trajectory diffs cleanly (V35)."""
        t0 = time.perf_counter()
        raw_list = [dict(s) if isinstance(s, Mapping) else None for s in states]
        blocked = _guard_payload(
            {
                "states": [x for x in raw_list if x is not None],
                "raw_turn_transcripts": list(raw_turn_transcripts) if raw_turn_transcripts is not None else None,
            },
            command="compact_history",
            t0=t0,
        )
        if blocked is not None:
            return blocked
        norm_states: List[Any] = []
        if states and any(isinstance(s, Mapping) for s in states):
            from .v35_trace_compactor import EpisodicStateSnapshot

            for i, s in enumerate(states):
                if isinstance(s, Mapping):
                    try:
                        tid = strict_int_val(s["turn_id"], label=f"states[{i}].turn_id", min_val=0) if "turn_id" in s else i
                        norm_states.append(
                            EpisodicStateSnapshot(
                                turn_id=tid,
                                beliefs=dict(s.get("beliefs") or {}),
                                active_errors=dict(s.get("active_errors") or {}),
                                files=dict(s.get("files") or {}),
                                active_counterexamples=dict(s.get("active_counterexamples") or {}),
                            )
                        )
                    except (TypeError, ValueError) as exc:
                        return _err(f"invalid_state_snapshot:{exc}", t0=t0, command="compact_history")
                else:
                    norm_states.append(s)
        else:
            norm_states = list(states)
        res = self._get_v35().compact_history(states=norm_states, raw_turn_transcripts=raw_turn_transcripts)
        res["ok"] = bool(res.get("valid", False))
        res["command"] = "compact_history"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def audit_tokens(
        self,
        *,
        pinned_items: Sequence[Any] = (),
        compressed_text: str = "",
        uncompressed_baseline: str = "",
        trials: Sequence[Any] = (),
        proposed_token_budget: Optional[int] = None,
        baseline_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Verify zero-loss pinning and token-compression rollback gates (V35)."""
        t0 = time.perf_counter()
        pin_guard = [
            p if isinstance(p, Mapping) else {"pin_id": getattr(p, "pin_id", ""), "kind": getattr(p, "kind", ""), "content": getattr(p, "content", "")}
            for p in pinned_items
        ]
        trial_guard = [
            t if isinstance(t, Mapping) else {"trial_id": getattr(t, "trial_id", "")}
            for t in trials
        ]
        blocked = _guard_payload(
            {
                "compressed_text": compressed_text,
                "uncompressed_baseline": uncompressed_baseline,
                "pinned_items": pin_guard,
                "trials": trial_guard,
            },
            command="audit_tokens",
            t0=t0,
        )
        if blocked is not None:
            return blocked

        from .v35_compression_auditor import CompressionTrialOutcome, PinnedProofArtifact

        pins, pin_err = _normalize_pinned_items(pinned_items, PinnedProofArtifact, command="audit_tokens", t0=t0)
        if pin_err is not None or pins is None:
            return pin_err or _err("invalid_pinned_item_type", t0=t0, command="audit_tokens")

        norm_trials: List[CompressionTrialOutcome] = []
        for idx, raw_t in enumerate(trials):
            if isinstance(raw_t, CompressionTrialOutcome):
                norm_trials.append(raw_t)
            elif isinstance(raw_t, Mapping):
                try:
                    tid = raw_t.get("trial_id", f"trial_{idx}")
                    if not isinstance(tid, str) or not tid:
                        raise ValueError(f"trials[{idx}].trial_id must be a non-empty string")
                    norm_trials.append(
                        CompressionTrialOutcome(
                            trial_id=tid,
                            baseline_passed=strict_bool_val(raw_t.get("baseline_passed"), label=f"trials[{idx}].baseline_passed"),
                            compressed_passed=strict_bool_val(raw_t.get("compressed_passed"), label=f"trials[{idx}].compressed_passed"),
                            baseline_c_eff=finite_float_val(raw_t.get("baseline_c_eff"), label=f"trials[{idx}].baseline_c_eff"),
                            compressed_c_eff=finite_float_val(raw_t.get("compressed_c_eff"), label=f"trials[{idx}].compressed_c_eff"),
                            baseline_tokens=strict_int_val(raw_t.get("baseline_tokens"), label=f"trials[{idx}].baseline_tokens", min_val=0),
                            compressed_tokens=strict_int_val(raw_t.get("compressed_tokens"), label=f"trials[{idx}].compressed_tokens", min_val=0),
                            compression_ratio=finite_float_val(raw_t.get("compression_ratio", 0.0), label=f"trials[{idx}].compression_ratio"),
                            risk_drop=finite_float_val(raw_t.get("risk_drop", 0.0), label=f"trials[{idx}].risk_drop"),
                        )
                    )
                except (TypeError, ValueError) as exc:
                    return _err(f"invalid_trial_item:{exc}", t0=t0, command="audit_tokens")
            else:
                return _err("invalid_trial_item_type", t0=t0, command="audit_tokens")

        res = self._get_v35().audit_tokens(
            pinned_items=pins,
            compressed_text=compressed_text,
            uncompressed_baseline=uncompressed_baseline,
            trials=norm_trials,
            proposed_token_budget=proposed_token_budget,
            baseline_tokens=baseline_tokens,
        )
        res["ok"] = bool(res.get("passed", res.get("valid", False)))
        res["command"] = "audit_tokens"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def merge_swarm(
        self,
        *,
        task_id: str = "apex-merge",
        authorized: bool = False,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Run Assume-Guarantee AST 3-way semantic swarm merge (V34)."""
        t0 = time.perf_counter()
        if authorized is not True:
            return _err("merge_requires_authorized_true", t0=t0, command="merge_swarm", extra={"accepted": False})
        blocked = _guard_payload({"task_id": task_id, "kwargs": kwargs}, command="merge_swarm", t0=t0)
        if blocked is not None:
            return blocked
        res = self._get_v34().merge_and_certify_swarm(task_id=task_id, authorized=True, **kwargs)
        accepted = bool(res.get("accepted", False))
        res["valid"] = accepted
        res["ok"] = accepted
        res["command"] = "merge_swarm"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def recall_memory(
        self,
        *,
        project_id: str = "default",
        query_text: str = "",
        query_code: str = "",
        seed_symbols: Sequence[str] = (),
        top_k: int = 5,
        distill: bool = False,
        sync_from_store: bool = False,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Run hybrid BM25+AST+Spectral-PPR recall and optional playbook distillation (V34)."""
        t0 = time.perf_counter()
        blocked = _guard_payload({"project_id": project_id, "query_text": query_text, "query_code": query_code, "seed_symbols": list(seed_symbols)}, command="recall_memory", t0=t0)
        if blocked is not None:
            return blocked
        res = self._get_v34().recall_and_distill_memory(
            project_id=project_id,
            sync_from_store=sync_from_store,
            query_text=query_text,
            query_code=query_code,
            seed_symbols=tuple(seed_symbols),
            top_k=top_k,
            distill=distill,
            **kwargs,
        )
        res["ok"] = bool(res.get("valid", False))
        res["command"] = "recall_memory"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def verify_pcpc(
        self,
        *,
        certificate: Mapping[str, Any],
        pre_source: Optional[str] = None,
        post_source: Optional[str] = None,
        expected_ledger_head: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify an offline Merkle PCPC repair certificate (V34)."""
        t0 = time.perf_counter()
        blocked = _guard_payload({"certificate": dict(certificate), "pre_source": pre_source, "post_source": post_source}, command="verify_pcpc", t0=t0)
        if blocked is not None:
            return blocked
        res = self._get_v34().verify_pcpc(
            certificate=dict(certificate),
            pre_source=pre_source,
            post_source=post_source,
            expected_ledger_head=expected_ledger_head,
        )
        verified = bool(res.get("verified", False))
        res["valid"] = verified
        res["ok"] = verified
        res["command"] = "verify_pcpc"
        res["is_authorization_grant"] = False
        res["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return res

    def health(self, *, db_path: Optional[Path] = None, check_cycles: bool = False) -> Dict[str, Any]:
        """Return strictly read-only system health across contracts, SKILL.md, cycles, and DB status."""
        return compute_facade_health(db_path=db_path, check_cycles=check_cycles)

    def bench(
        self,
        *,
        suite: str = "reflex",
        runs: int = 40,
        episodes: Optional[Sequence[Mapping[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Run deterministic read-only micro-benchmark suite (reflex | calibration | arena | all)."""
        t0 = time.perf_counter()
        if suite not in ("reflex", "calibration", "arena", "all"):
            return _err(f"invalid_bench_suite:{suite}", t0=t0, command="bench")
        if isinstance(runs, bool) or not isinstance(runs, int) or runs < 5 or runs > 500:
            return _err("invalid_runs_range", t0=t0, command="bench")

        out: Dict[str, Any] = {"valid": True, "ok": True, "command": "bench", "suite": suite}
        if suite in ("reflex", "all"):
            fast_reflex_fn = _resolve_fast_reflex()

            for _ in range(5):
                fast_reflex_fn(
                    top_version=40,
                    t0=time.perf_counter(),
                    task_id="warmup",
                    objective="warmup",
                    problem_class="general",
                    complexity="simple",
                    risk="R0",
                    uncertainty=_UNCERTAINTY_MAP["low"],
                    reversible=True,
                    authorized=True,
                    project_id="default",
                    has_payload=False,
                    failure_count=0,
                )
            samples: List[float] = []
            for idx in range(runs):
                s0 = time.perf_counter()
                fast_reflex_fn(
                    top_version=40,
                    t0=s0,
                    task_id=f"b_{idx}",
                    objective="quick check",
                    problem_class="general",
                    complexity="simple",
                    risk="R0",
                    uncertainty=_UNCERTAINTY_MAP["low"],
                    reversible=True,
                    authorized=True,
                    project_id="default",
                    has_payload=False,
                    failure_count=0,
                )
                samples.append((time.perf_counter() - s0) * 1000.0)
            samples.sort()
            p50 = _percentile(samples, 0.50)
            p25 = _percentile(samples, 0.25)
            p75 = _percentile(samples, 0.75)
            p95 = _percentile(samples, 0.95)
            out["reflex"] = {
                "n": runs,
                "p50_ms": round(p50, 4),
                "iqr_ms": round(p75 - p25, 4),
                "p95_ms": round(p95, 4),
            }

        if suite in ("calibration", "all"):
            cal_eps = (
                list(episodes)
                if episodes is not None
                else [
                    {
                        "task_id": f"bench_cal_{idx:02d}",
                        "confidence": round(0.55 + 0.015 * idx, 4),
                        "correct": (idx % 5 != 0),
                        "execution_quality": 0.90 if idx % 5 != 0 else 0.72,
                        "outcome_quality": 0.92 if idx % 5 != 0 else 0.30,
                    }
                    for idx in range(25)
                ]
            )
            cal = self._get_bridge().run_empirical_calibration_replay(
                episodes=cal_eps,
                require_reliable=True,
            )
            out["calibration"] = cal
            if not cal.get("calibration_reliable", False):
                out["ok"] = False

        if suite in ("arena", "all"):
            arena = self._get_v34().run_certified_arena()
            out["arena"] = arena
            if not arena.get("ok", arena.get("valid", False)) or arena.get("certified") is False:
                out["ok"] = False

        out["is_authorization_grant"] = False
        out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 4)
        return out


def _contract_count(skill_root: Path) -> int:
    schemas_json = skill_root / "schemas" / "contracts.v7.json"
    if schemas_json.is_file():
        import json

        data = json.loads(schemas_json.read_text(encoding="utf-8"))
        contracts = data.get("contracts")
        if isinstance(contracts, dict):
            return len(contracts)
    from kernel.common_ops import CANONICAL_CONTRACTS

    return len(CANONICAL_CONTRACTS)


def compute_facade_health(*, db_path: Optional[Path] = None, check_cycles: bool = False) -> Dict[str, Any]:
    """Compute strictly read-only system health without constructing full OS layers."""
    t0 = time.perf_counter()
    skill_root = Path(_SCRIPTS_DIR).parent
    skill_md = skill_root / "SKILL.md"
    skill_bytes = skill_md.stat().st_size if skill_md.is_file() else 0

    cycles_count: Optional[int] = None
    if check_cycles:
        import apex_ast_audit as a

        audit_res = a.audit_cycles_only(Path(_SCRIPTS_DIR))
        cycles_count = len(audit_res.get("tarjan_scc_cycles", ()))

    db_info: Dict[str, Any] = {"checked": False, "exists": False, "created": False}
    if db_path is not None:
        p = Path(db_path)
        if p.is_file():
            import sqlite3

            try:
                with closing_ro(p) as conn:
                    if conn is None:
                        db_info = {"checked": True, "exists": False, "created": False}
                    else:
                        qc = conn.execute("PRAGMA quick_check").fetchone()
                        db_info = {"checked": True, "exists": True, "created": False, "quick_check": str(qc[0]) if qc else "unknown"}
            except sqlite3.Error as exc:
                db_info = {"checked": True, "exists": True, "created": False, "error": str(exc)}
        elif p.exists():
            db_info = {"checked": True, "exists": True, "created": False, "error": "not_a_regular_file"}
        else:
            db_info = {"checked": True, "exists": False, "created": False}

    contract_count = _contract_count(skill_root)
    db_healthy = (not db_info.get("exists")) or ("error" not in db_info and db_info.get("quick_check") == "ok")
    healthy = (
        contract_count == 96
        and skill_md.is_file()
        and skill_bytes <= 2500
        and (cycles_count in (None, 0))
        and db_healthy
    )
    return {
        "valid": healthy,
        "ok": healthy,
        "command": "health",
        "contracts": contract_count,
        "schema_version": "7.0",
        "skill_md_bytes": skill_bytes,
        "self_contained": True,
        "depends_on_asos": False,
        "tarjan_cycles": cycles_count,
        "db_status": db_info,
        "is_authorization_grant": False,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
    }


def load_json_spec_arg(raw_spec: Optional[str], *, cwd: Optional[Path] = None) -> Dict[str, Any]:
    """Parse JSON spec string or @path cleanly rejecting NaN/Infinity, sensitive paths, and non-dict roots."""
    if not raw_spec:
        return {}
    text = raw_spec
    if raw_spec.startswith("@"):
        raw_target = raw_spec[1:]
        if has_sensitive_os_path_or_secret(raw_target):
            raise ValueError("sensitive_spec_path_rejected")
        base_cwd = cwd.resolve() if cwd is not None else Path.cwd().resolve()
        text = read_confined_text(raw_target, cwd=base_cwd)
    elif len(text.encode("utf-8")) > 2_097_152:
        raise ValueError("spec_inline_exceeds_2mb_limit")
    parsed = loads_strict_json(text)
    if not isinstance(parsed, dict):
        raise ValueError("spec_must_be_json_object")
    return parsed
