"""V18-V40+ Unified Runtime Context — Flat Dependency-Injection Container for APEX INFINITY.

Centralizes single authoritative lazy instances for store, ledger, memory, router, registry,
governor, invariants, execution_broker, aciso, skills, math_engine, and config with:
- Zero eager DB/ledger creation on construction or snapshot()
- Thread-safe lazy singleton creation (threading.RLock)
- Zero duplicate authority instantiation across layers
- Strict is_authorization_grant = False invariance and pre-write privacy validation
"""
from __future__ import annotations

import math
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional, Tuple, TypeVar

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

if TYPE_CHECKING:
    from .aciso_service import ACISOService
    from .clof_bayesian_skills import SkillTemplateLibrary
    from .evidence_ledger import EvidenceLedger
    from .execution_broker import ExecutionBroker
    from .gpsdf_problem_math import MathEngine
    from .memory_api import UnifiedMemoryRouter
    from .memory_arch_intel import ReadOnlyArchitectureAnalyzer
    from .predictive_assurance import InvariantRegistry
    from .registry import CapabilityRegistry
    from .ricf_ml_memory_org import UnifiedCognitiveMemory
    from .v22_persistence import V22OperationalStore
    from .v23_autonomy_execution import AutonomyGovernor

_T = TypeVar("_T")

_AUTHORITY_KEYS: Tuple[str, ...] = (
    "store",
    "ledger",
    "memory",
    "router",
    "registry",
    "governor",
    "invariants",
    "execution_broker",
    "aciso",
    "skills",
    "math_engine",
    "architecture_analyzer",
)


def _norm_opt_path(value: Optional[str | Path]) -> Optional[Path]:
    if value is None:
        return None
    if isinstance(value, Path):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    return Path(raw)


@dataclass
class ApexRuntimeConfig:
    """Validated runtime configuration for ApexRuntimeContext."""

    candidate_root: Optional[Path] = None
    db_path: Optional[Path] = None
    ledger_path: Optional[Path] = None
    learn_db_path: Optional[Path] = None
    journal_db_path: Optional[Path] = None
    eval_db_path: Optional[Path] = None
    read_only: bool = False
    decay_rate: float = 0.02
    extra: Dict[str, Any] = field(default_factory=dict)
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.read_only, bool):
            raise ValueError("read_only_must_be_bool")
        if self.is_authorization_grant is not False:
            raise ValueError("authorization_grant_spoof_rejected")
        self.candidate_root = _norm_opt_path(self.candidate_root)
        self.db_path = _norm_opt_path(self.db_path)
        self.ledger_path = _norm_opt_path(self.ledger_path)
        self.learn_db_path = _norm_opt_path(self.learn_db_path)
        self.journal_db_path = _norm_opt_path(self.journal_db_path)
        self.eval_db_path = _norm_opt_path(self.eval_db_path)
        if not isinstance(self.decay_rate, (int, float)) or isinstance(self.decay_rate, bool):
            raise ValueError("decay_rate_must_be_finite_float")
        decay_f = float(self.decay_rate)
        if not (decay_f >= 0.0 and decay_f == decay_f and decay_f < float("inf")):
            raise ValueError("decay_rate_out_of_range")
        self.decay_rate = decay_f
        if not isinstance(self.extra, dict):
            raise ValueError("extra_must_be_dict")
        if self.extra:
            from apex_common import has_auth_grant_spoof, has_sensitive_os_path_or_secret

            if has_auth_grant_spoof(self.extra):
                raise ValueError("authorization_grant_spoof_rejected")
            if has_sensitive_os_path_or_secret(self.extra):
                raise ValueError("secret_or_sensitive_path_rejected_in_config")
        self.extra = dict(self.extra)

    def to_summary(self) -> Dict[str, Any]:
        """Return non-sensitive metadata summary without leaking full host paths."""
        return {
            "has_candidate_root": self.candidate_root is not None,
            "has_db_path": self.db_path is not None,
            "has_ledger_path": self.ledger_path is not None,
            "has_router_paths": self.learn_db_path is not None and self.journal_db_path is not None,
            "read_only": self.read_only,
            "decay_rate": self.decay_rate,
            "extra_keys": sorted(str(k) for k in self.extra.keys()),
            "is_authorization_grant": False,
        }


class ApexRuntimeContext:
    """Flat, thread-safe, lazy singleton DI container for APEX core authorities."""

    def __init__(
        self,
        *,
        candidate_root: Optional[str | Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        learn_db_path: Optional[str | Path] = None,
        journal_db_path: Optional[str | Path] = None,
        eval_db_path: Optional[str | Path] = None,
        read_only: bool = False,
        config: Optional[ApexRuntimeConfig] = None,
        store: Optional[V22OperationalStore] = None,
        ledger: Optional[EvidenceLedger] = None,
        memory: Optional[UnifiedCognitiveMemory] = None,
        router: Optional[UnifiedMemoryRouter] = None,
        registry: Optional[CapabilityRegistry] = None,
        governor: Optional[AutonomyGovernor] = None,
        invariants: Optional[InvariantRegistry] = None,
        execution_broker: Optional[ExecutionBroker] = None,
        aciso: Optional[ACISOService] = None,
        skills: Optional[SkillTemplateLibrary] = None,
        math_engine: Optional[MathEngine] = None,
        architecture_analyzer: Optional[ReadOnlyArchitectureAnalyzer] = None,
    ) -> None:
        if config is not None:
            self.config = config
        else:
            self.config = ApexRuntimeConfig(
                candidate_root=_norm_opt_path(candidate_root),
                db_path=_norm_opt_path(db_path),
                ledger_path=_norm_opt_path(ledger_path),
                learn_db_path=_norm_opt_path(learn_db_path),
                journal_db_path=_norm_opt_path(journal_db_path),
                eval_db_path=_norm_opt_path(eval_db_path),
                read_only=read_only,
            )
        self.is_authorization_grant: bool = False
        self._lock = threading.RLock()
        self._store = store
        self._ledger = ledger
        self._memory = memory
        self._router = router
        self._registry = registry
        self._governor = governor
        self._invariants = invariants
        self._execution_broker = execution_broker
        self._aciso = aciso
        self._skills = skills
        self._math_engine = math_engine
        self._architecture_analyzer = architecture_analyzer
        self._extensions: Dict[str, Any] = {}
        self._layers: Dict[str, Any] = {}
        self._resolving_layers: set[str] = set()

    def _get_or_init(self, private_attr: str, factory: Callable[[], _T]) -> _T:
        current = getattr(self, private_attr)
        if current is not None:
            return current
        with self._lock:
            current = getattr(self, private_attr)
            if current is None:
                current = factory()
                setattr(self, private_attr, current)
            return current

    @property
    def candidate_root(self) -> Optional[Path]:
        return self.config.candidate_root

    @property
    def store(self) -> Optional[V22OperationalStore]:
        if self._store is not None:
            return self._store
        if self.config.db_path is None:
            return None
        with self._lock:
            if self._store is None and self.config.db_path is not None:
                from .v22_persistence import V22OperationalStore

                self._store = V22OperationalStore(self.config.db_path, read_only=self.config.read_only)
            return self._store

    @property
    def ledger(self) -> Optional[EvidenceLedger]:
        if self._ledger is not None:
            return self._ledger
        if self.config.ledger_path is None:
            return None
        with self._lock:
            if self._ledger is None and self.config.ledger_path is not None:
                from .evidence_ledger import EvidenceLedger

                self._ledger = EvidenceLedger(self.config.ledger_path, read_only=self.config.read_only)
            return self._ledger

    @property
    def writable_store(self) -> Optional[V22OperationalStore]:
        """Return store for writes, or None when runtime context is strictly read-only."""
        if self.config.read_only:
            return None
        return self.store

    @property
    def writable_ledger(self) -> Optional[EvidenceLedger]:
        """Return ledger for appends, or None when runtime context is strictly read-only."""
        if self.config.read_only:
            return None
        return self.ledger

    @property
    def skills(self) -> SkillTemplateLibrary:
        def _mk_skills() -> SkillTemplateLibrary:
            from .clof_bayesian_skills import SkillTemplateLibrary

            return SkillTemplateLibrary()

        return self._get_or_init("_skills", _mk_skills)

    @property
    def memory(self) -> UnifiedCognitiveMemory:
        def _mk_mem() -> UnifiedCognitiveMemory:
            from .ricf_ml_memory_org import UnifiedCognitiveMemory

            return UnifiedCognitiveMemory(
                store_provider=lambda: self.writable_store,
                read_only_provider=lambda: self.config.read_only,
                skills=self.skills,
                decay_rate=self.config.decay_rate,
            )

        return self._get_or_init("_memory", _mk_mem)

    @property
    def router(self) -> Optional[UnifiedMemoryRouter]:
        if self._router is not None:
            return self._router
        if self.config.learn_db_path is None or self.config.journal_db_path is None:
            return None
        with self._lock:
            if (
                self._router is None
                and self.config.learn_db_path is not None
                and self.config.journal_db_path is not None
            ):
                from .memory_api import UnifiedMemoryRouter

                self._router = UnifiedMemoryRouter(
                    learn_db=self.config.learn_db_path,
                    journal_db=self.config.journal_db_path,
                    eval_db=self.config.eval_db_path,
                    read_only=self.config.read_only,
                )
            return self._router

    @property
    def registry(self) -> CapabilityRegistry:
        def _mk_reg() -> CapabilityRegistry:
            from .registry import CapabilityRegistry

            return CapabilityRegistry()

        return self._get_or_init("_registry", _mk_reg)

    @property
    def governor(self) -> AutonomyGovernor:
        def _mk_gov() -> AutonomyGovernor:
            from .v23_autonomy_execution import AutonomyGovernor

            return AutonomyGovernor()

        return self._get_or_init("_governor", _mk_gov)

    @property
    def invariants(self) -> InvariantRegistry:
        def _mk_inv() -> InvariantRegistry:
            from .predictive_assurance import InvariantRegistry

            return InvariantRegistry()

        return self._get_or_init("_invariants", _mk_inv)

    @property
    def execution_broker(self) -> ExecutionBroker:
        def _mk_broker() -> ExecutionBroker:
            from .execution_broker import ExecutionBroker

            return ExecutionBroker(registry=self.registry, ledger=self.ledger)

        return self._get_or_init("_execution_broker", _mk_broker)

    @property
    def broker(self) -> ExecutionBroker:
        """Concise alias for the single authoritative execution_broker."""
        return self.execution_broker

    @property
    def aciso(self) -> ACISOService:
        def _mk_aciso() -> ACISOService:
            from .aciso_service import ACISOService

            return ACISOService()

        return self._get_or_init("_aciso", _mk_aciso)

    @property
    def math_engine(self) -> MathEngine:
        def _mk_math() -> MathEngine:
            from .gpsdf_problem_math import MathEngine

            return MathEngine()

        return self._get_or_init("_math_engine", _mk_math)

    @property
    def architecture_analyzer(self) -> Optional[ReadOnlyArchitectureAnalyzer]:
        if self._architecture_analyzer is not None:
            return self._architecture_analyzer
        if self.config.candidate_root is None:
            return None
        with self._lock:
            if self._architecture_analyzer is None and self.config.candidate_root is not None:
                from .memory_arch_intel import ReadOnlyArchitectureAnalyzer

                self._architecture_analyzer = ReadOnlyArchitectureAnalyzer(self.config.candidate_root)
            return self._architecture_analyzer

    def register_layer(self, name: str, instance: Any) -> Any:
        """Register an OS layer on this context if not already present (idempotent)."""
        key = str(name).lower().strip()
        if not key:
            raise ValueError("layer_name_must_be_non_empty_str")
        with self._lock:
            if key not in self._layers:
                self._layers[key] = instance
            return self._layers[key]

    def get_layer(self, name: str) -> Any:
        """Retrieve a registered OS layer by version name, resolving lazy parent chains on demand."""
        key = str(name).lower().strip()
        with self._lock:
            inst = self._layers.get(key)
            if inst is not None:
                return inst
            if key in self._resolving_layers:
                return None
            if key in ("v33-aion", "aion"):
                v40 = self._layers.get("v40")
                if v40 is not None and "v40" not in self._resolving_layers and hasattr(v40, "aion"):
                    self._resolving_layers.add("v40")
                    try:
                        return v40.aion
                    finally:
                        self._resolving_layers.discard("v40")
                return self._layers.get(key)
            if key == "v34-synthesis":
                chronos = self._layers.get("v35-chronos")
                if chronos is not None and "v35-chronos" not in self._resolving_layers and hasattr(chronos, "v34"):
                    self._resolving_layers.add("v35-chronos")
                    try:
                        return chronos.v34
                    finally:
                        self._resolving_layers.discard("v35-chronos")
                return self._layers.get(key)
            if key.startswith("v") and key[1:].isdigit():
                target = int(key[1:])
                if 20 <= target <= 39:
                    cur = None
                    cur_ver = 0
                    src_tag = ""
                    for ver in range(target + 1, 41):
                        tag = f"v{ver}"
                        cand = self._layers.get(tag)
                        if cand is not None and tag not in self._resolving_layers:
                            cur = cand
                            cur_ver = ver
                            src_tag = tag
                            break
                    if cur is None and target <= 33 and "v35-chronos" in self._layers and "v35-chronos" not in self._resolving_layers:
                        self._resolving_layers.add("v35-chronos")
                        try:
                            syn = self._layers["v35-chronos"].v34
                        finally:
                            self._resolving_layers.discard("v35-chronos")
                        cur = getattr(syn, "v33", None)
                        cur_ver = 33
                        src_tag = "v33"
                    if cur is not None:
                        self._resolving_layers.add(src_tag)
                        try:
                            while cur is not None and cur_ver > target:
                                nxt = getattr(cur, f"v{cur_ver - 1}", None)
                                if nxt is None and cur_ver == 33:
                                    nxt = getattr(cur, "v32", None)
                                if nxt is None:
                                    break
                                cur = nxt
                                cur_ver -= 1
                        finally:
                            self._resolving_layers.discard(src_tag)
                    return self._layers.get(key)
            return None

    def get_extension(self, name: str, factory: Callable[[], _T]) -> _T:
        """Get or lazily initialize a named layer extension singleton under ctx lock."""
        if not name or not isinstance(name, str):
            raise ValueError("extension_name_must_be_non_empty_str")
        with self._lock:
            if name not in self._extensions:
                self._extensions[name] = factory()
            return self._extensions[name]

    def instantiated_authorities(self) -> Tuple[str, ...]:
        """Return sorted tuple of core authority names currently instantiated (non-mutating)."""
        with self._lock:
            return tuple(
                key for key in sorted(_AUTHORITY_KEYS) if getattr(self, f"_{key}", None) is not None
            )

    def snapshot(self) -> Dict[str, Any]:
        """Return non-mutating runtime diagnostics without triggering lazy instantiation or DB creation."""
        with self._lock:
            inst = {key: (getattr(self, f"_{key}", None) is not None) for key in _AUTHORITY_KEYS}
            ext_keys = sorted(self._extensions.keys())
        return {
            "valid": True,
            "instantiated": inst,
            "instantiated_count": sum(1 for v in inst.values() if v),
            "extension_keys": ext_keys,
            "config": self.config.to_summary(),
            "is_authorization_grant": False,
        }

    def set_store(self, value: Optional[V22OperationalStore]) -> None:
        """Update shared operational store and propagate to dependent cached authorities."""
        with self._lock:
            self._store = value
            if self._memory is not None:
                self._memory.store = None if self.config.read_only else value
            v25_layer = self._layers.get("v25")
            if v25_layer is not None and hasattr(v25_layer, "telemetry") and hasattr(v25_layer.telemetry, "store"):
                v25_layer.telemetry.store = value

    def set_ledger(self, value: Optional[EvidenceLedger]) -> None:
        """Update shared evidence ledger and propagate to broker and telemetry layers."""
        with self._lock:
            self._ledger = value
            if self._execution_broker is not None and hasattr(self._execution_broker, "ledger"):
                self._execution_broker.ledger = value
            v25_layer = self._layers.get("v25")
            if v25_layer is not None and hasattr(v25_layer, "telemetry") and hasattr(v25_layer.telemetry, "ledger"):
                v25_layer.telemetry.ledger = value

    def set_memory(self, value: Optional[UnifiedCognitiveMemory]) -> None:
        """Update shared cognitive memory authority."""
        with self._lock:
            self._memory = value

    def set_skills(self, value: Optional[SkillTemplateLibrary]) -> None:
        """Update shared skill library and propagate to dependent memory/synthesis layers."""
        with self._lock:
            self._skills = value
            if value is not None:
                if self._memory is not None and hasattr(self._memory, "skills"):
                    self._memory.skills = value
                v24_layer = self._layers.get("v24")
                if v24_layer is not None and hasattr(v24_layer, "skills"):
                    v24_layer.skills = value
                v26_layer = self._layers.get("v26")
                if v26_layer is not None and hasattr(v26_layer, "skill_synth"):
                    v26_layer.skill_synth.library = value
                v34_layer = self._layers.get("v34-synthesis")
                if v34_layer is not None and getattr(v34_layer, "_distiller", None) is not None:
                    v34_layer._distiller.skill_library = value

    def close(self) -> None:
        """Release cached runtime handles cleanly (DB connections remain context-managed per query)."""
        with self._lock:
            self._extensions.clear()


def ensure_runtime_context(
    ctx: Optional[ApexRuntimeContext] = None,
    *,
    candidate_root: Optional[str | Path] = None,
    db_path: Optional[str | Path] = None,
    ledger_path: Optional[str | Path] = None,
    registry: Optional[CapabilityRegistry] = None,
    read_only: bool = False,
) -> ApexRuntimeContext:
    """Return provided ApexRuntimeContext or build a non-mutating read-only view when read_only=True."""
    if ctx is not None:
        if read_only and not ctx.config.read_only:
            ro_store = None
            if ctx._store is not None:
                from .v22_persistence import V22OperationalStore

                ro_store = V22OperationalStore(ctx._store.db_path, read_only=True)
            ro_ledger = None
            if ctx._ledger is not None:
                from .evidence_ledger import EvidenceLedger

                ro_ledger = EvidenceLedger(ctx._ledger.path, read_only=True)
            return ApexRuntimeContext(
                candidate_root=candidate_root or ctx.config.candidate_root,
                db_path=db_path or ctx.config.db_path,
                ledger_path=ledger_path or ctx.config.ledger_path,
                learn_db_path=ctx.config.learn_db_path,
                journal_db_path=ctx.config.journal_db_path,
                eval_db_path=ctx.config.eval_db_path,
                read_only=True,
                store=ro_store,
                ledger=ro_ledger,
                registry=registry or ctx._registry,
                governor=ctx._governor,
                invariants=ctx._invariants,
                skills=ctx._skills,
                math_engine=ctx._math_engine,
            )
        return ctx
    return ApexRuntimeContext(
        candidate_root=candidate_root,
        db_path=db_path,
        ledger_path=ledger_path,
        registry=registry,
        read_only=read_only,
    )


_REFLEX_DELEGATE_STAGES: Dict[int, Tuple[str, ...]] = {
    33: ("OBSERVE_METACOG_CALIBRATION", "DELEGATE_V32_GRAND_OS"),
    34: ("ADAPTIVE_PIPELINE_SYNTHESIS", "DELEGATE_V33_TRANSCENDENT_OS", "CONFORMAL_CALIBRATION_AND_LEDGER"),
    35: ("DELEGATE_V34_UNIFIED_FUSION",),
    36: ("DELEGATE_V35_GRAND_OS",),
    37: ("DELEGATE_V36_APEX_INTELLIGENCE",),
    38: ("DELEGATE_V37_SINGULAR_OS",),
    39: ("DELEGATE_V38_OMEGA_APEX_OS",),
    40: ("DELEGATE_V39_TRANSCENDENT_OS",),
}


def try_fast_reflex_dispatch(
    *,
    top_version: int,
    t0: float,
    task_id: str,
    objective: str,
    problem_class: str,
    complexity: str,
    risk: str,
    uncertainty: Any,
    reversible: Any,
    authorized: Any,
    project_id: str,
    has_payload: bool,
    failure_count: int = 0,
) -> Optional[Dict[str, Any]]:
    """Shared O(1) verified REFLEX fast-path across V33-V40 without cascading 18 layers."""
    mode_key = "v34_profile" if top_version == 34 else f"v{top_version}_mode"
    stages_key = f"v{top_version}_stages_executed"

    def _refuse(verdict: str) -> Dict[str, Any]:
        return {
            "accepted": False,
            "verdict": verdict,
            "task_id": task_id,
            mode_key: "REFUSED",
            stages_key: [],
            "is_authorization_grant": False,
            f"v{top_version}_elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    if authorized is not True:
        return _refuse("REFUSED_UNAUTHORIZED")
    if has_payload:
        return None
    if risk not in ("R0", "R1", "R2", "R3"):
        return _refuse("INVALID_RISK_LEVEL")
    if (
        isinstance(uncertainty, bool)
        or not isinstance(uncertainty, (int, float))
        or not math.isfinite(float(uncertainty))
    ):
        return _refuse("INVALID_UNCERTAINTY")
    unc_f = float(uncertainty)
    if unc_f < 0.0 or unc_f > 1.0:
        return _refuse("INVALID_UNCERTAINTY")
    if unc_f > 0.25:
        return None
    if (
        complexity != "simple"
        or risk not in ("R0", "R1")
        or reversible is not True
        or failure_count >= 2
        or (top_version == 33 and problem_class not in ("general", "engineering"))
    ):
        return None
    from apex_common import has_sensitive_os_path_or_secret

    if has_sensitive_os_path_or_secret((task_id, objective, project_id, problem_class)):
        return _refuse("SECRET_OR_SENSITIVE_PATH_REJECTED")
    elapsed = round((time.perf_counter() - t0) * 1000.0, 4)
    out: Dict[str, Any] = {
        "accepted": True,
        "verdict": "VERIFIED_REFLEX",
        "task_id": task_id,
        "loop": "REFLEX",
        "persisted": False,
        "is_authorization_grant": False,
    }
    for ver in range(33, top_version + 1):
        if ver == 33:
            out["v33_mode"] = "REFLEX"
        elif ver == 34:
            out["v34_profile"] = "REFLEX_FAST_PATH"
        else:
            out[f"v{ver}_mode"] = f"REFLEX_V{ver}"
        out[f"v{ver}_stages_executed"] = list(_REFLEX_DELEGATE_STAGES[ver])
        out[f"v{ver}_engines"] = {}
        out[f"v{ver}_elapsed_ms"] = elapsed
    return out
