"""APEX INFINITY Ω — Central Executive Coordinator (Stage 1 Validated FSM & DAG).

Single authoritative coordinator owning task lifecycle, central FSM transition
validation, atomic cross-process state locking (fcntl.flock + os.replace + 0600),
legacy state migration, ExecutionDAG generation, ACISO cognitive service
integration, real adapter dispatch, R2/R3 independent verification, and settlement.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Dict, Iterator, List, Optional, Tuple

OMEGA_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = OMEGA_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cli_lazy import attach_output_flags, parse_lazy_cli  # noqa: E402

if TYPE_CHECKING:
    from omega.aciso_service import ACISOService
    from omega.cognitive_contracts import ExecutionBrokerRequest, ExecutionBrokerResult
    from omega.contracts import DAGNode, ExecutionScope, TaskLifecycleState, TaskPhase
    from omega.csr_models import AuthorizationGrant, RuntimeHealth, SpecialistAssignment
    from omega.registry import CapabilityRegistry

_COORD_COMPACT_MODE = False
_COORD_FORMAT_MODE = "json"
_COORD_COMPACT_DROP: Tuple[str, ...] = (
    "schema_version",
    "state_schema_version",
    "assumptions",
    "limitations",
    "disclosure",
    "note",
    "notes",
    "probe",
    "env_probe",
    "env_summary",
    "cognitive_workspace",
    "execution_dag",
    "plan_review",
    "v33_stages_executed",
    "v34_stages_executed",
    "v35_stages_executed",
    "v36_stages_executed",
    "v37_stages_executed",
    "v38_stages_executed",
    "v39_stages_executed",
    "v40_stages_executed",
    "v33_engines",
    "v34_engines",
    "v35_engines",
    "v36_engines",
    "v37_engines",
    "v38_engines",
    "v39_engines",
    "v40_engines",
    "stages_executed",
    "heat_kernel_scores",
    "ppr_scores",
    "ollivier_ricci",
    "simplicial_homology",
    "fiedler_vector",
    "selected_symbols",
    "selected_units",
    "edge_types_supported",
    "ricci_bottlenecks",
    "ricci_bottleneck_warnings",
    "elapsed_ms",
    "v33_elapsed_ms",
    "v34_elapsed_ms",
    "v35_elapsed_ms",
    "v40_elapsed_ms",
    "ml_report",
    "conformal_summary",
    "log_strengths",
    "raw_p_values",
    "plan",
)
_COORD_KEEP_EMPTY: Tuple[str, ...] = (
    "valid",
    "accepted",
    "verified",
    "passed",
    "is_authorization_grant",
    "error",
    "deduplicated",
    "authorized",
    "blocked",
    "safe",
    "gate_passed",
    "clean",
)


def _format_human_lines(obj: Any, prefix: str = "") -> List[str]:
    lines: List[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full_k = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                lines.extend(_format_human_lines(v, full_k))
            elif isinstance(v, list):
                lines.append(f"{full_k}: [{len(v)} items]")
            else:
                lines.append(f"{full_k}: {v}")
    else:
        lines.append(f"{prefix}: {obj}" if prefix else str(obj))
    return lines


def _compact_coord_obj(obj: Any, *, is_root: bool = False) -> Any:
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if k in _COORD_COMPACT_DROP:
                continue
            cv = _compact_coord_obj(v, is_root=False)
            if k not in _COORD_KEEP_EMPTY and (cv is None or cv == "" or cv == [] or cv == {}):
                continue
            cleaned[k] = cv
        if is_root:
            cleaned["is_authorization_grant"] = False
        return cleaned
    if isinstance(obj, list):
        items = [_compact_coord_obj(x, is_root=False) for x in obj]
        return [x for x in items if x is not None and x != "" and x != {} and x != []]
    return obj


def _emit_coord_err(msg: str, *, include_passed: bool = False) -> int:
    payload: Dict[str, Any] = {
        "valid": False,
        "accepted": False,
        "verified": False,
        "error": msg,
        "is_authorization_grant": False,
    }
    if include_passed:
        payload["passed"] = False
    _print_coord(payload)
    return 1


def _print_coord(payload: Dict[str, Any]) -> None:
    import json

    if "is_authorization_grant" not in payload:
        payload = {**payload, "is_authorization_grant": False}
    if not _COORD_COMPACT_MODE and _COORD_FORMAT_MODE == "json":
        print(json.dumps(payload, separators=(",", ":")))
        return
    from apex_common import compact_payload

    out = dict(payload)
    if _COORD_COMPACT_MODE:
        out = _compact_coord_obj(
            compact_payload(out, drop_keys=_COORD_COMPACT_DROP, keep_empty=_COORD_KEEP_EMPTY),
            is_root=True,
        )
    if _COORD_FORMAT_MODE == "human":
        rendered = "\n".join(_format_human_lines(out))
        print(rendered if rendered else "valid: True")
        return
    print(json.dumps(out, separators=(",", ":")))


def __getattr__(name: str) -> object:
    if name in (
        "loads_strict_json",
        "finite_float_val",
        "strict_bool_val",
        "strict_int_val",
        "compact_payload",
        "ensure_private_dir",
        "ensure_private_file",
        "audit_all_stores",
    ):
        import apex_common

        return getattr(apex_common, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _validate_opt_store_path(raw: Any, label: str) -> Optional[Path]:
    if raw is None or not str(raw).strip():
        return None
    from apex_common import validate_safe_store_path

    return validate_safe_store_path(raw, label=label, check_sensitive=True)


def _record_accepted_receipt(
    os_cls: Any,
    *,
    cwd_path: Path,
    db_path: Optional[Path],
    ledger_path: Optional[Path],
    ctx: Any,
    task_id: str,
    event_type: str,
    payload: Dict[str, Any],
) -> None:
    inst = os_cls(ctx=ctx) if ctx is not None else os_cls(candidate_root=cwd_path, db_path=db_path, ledger_path=ledger_path)
    if db_path is not None and getattr(inst, "ctx", None) is not None:
        _ = inst.ctx.store
    ledger = getattr(getattr(inst, "ctx", None), "ledger", None)
    if ledger is not None:
        ledger.append(task_id=task_id, event_type=event_type, execution_id=task_id, payload=payload)


class OmegaCoordinator:
    """Single authoritative coordinator for APEX INFINITY Ω."""

    def __init__(
        self,
        registry: Optional[CapabilityRegistry] = None,
        aciso: Optional[ACISOService] = None,
        state_file: Optional[Path] = None,
        ledger_path: Optional[Path] = None,
    ) -> None:
        from omega.evidence_ledger import EvidenceLedger as _EvidenceLedger
        from omega.execution_broker import ExecutionBroker as _ExecutionBroker
        from omega.registry import CapabilityRegistry as _CapabilityRegistry

        self.registry = registry or _CapabilityRegistry()
        self._aciso = aciso
        self.state_file = _validate_opt_store_path(state_file, "state_file") if state_file else None
        self.ledger = _EvidenceLedger(_validate_opt_store_path(ledger_path, "ledger_path")) if ledger_path else None
        self.broker = _ExecutionBroker(self.registry, self.ledger)
        self.tasks: dict[str, object] = {}
        self.corrupt_recovered_from: str | None = None
        if self.state_file and self.state_file.is_file():
            with self._locked(create=False):
                self._load_state_unlocked()

    @property
    def aciso(self) -> Any:
        if self._aciso is None:
            from omega.aciso_service import ACISOService as _ACISOService

            self._aciso = _ACISOService()
        return self._aciso

    @aciso.setter
    def aciso(self, value: Any) -> None:
        self._aciso = value

    @staticmethod
    def _locked_ctx(state_file: Optional[Path], *, create: bool = True) -> Any:
        import contextlib
        import fcntl

        @contextlib.contextmanager
        def _cm() -> Iterator[None]:
            if not state_file:
                yield
                return
            if state_file.is_symlink() or state_file.parent.is_symlink():
                raise ValueError(f"state_file_symlink_forbidden:{state_file}")
            if not create and not state_file.exists():
                yield
                return
            from apex_common import ensure_private_dir, ensure_private_file

            ensure_private_dir(state_file.parent)
            lock_path = state_file.with_suffix(state_file.suffix + ".lock")
            if lock_path.is_symlink():
                raise ValueError(f"state_lock_symlink_forbidden:{lock_path}")
            fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
            ensure_private_file(lock_path)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)

        return _cm()

    def _locked(self, *, create: bool = True) -> Any:
        return self._locked_ctx(self.state_file, create=create)

    def _load_state_unlocked(self) -> None:
        import json
        import time
        from apex_common import loads_strict_json
        from omega.contracts import (
            STATE_SCHEMA_VERSION,
            ExecutionScope,
            TaskLifecycleState,
            VerificationResult,
            migrate_phase_name,
        )

        self.tasks.clear()
        if not self.state_file:
            return
        if self.state_file.is_symlink() or self.state_file.parent.is_symlink():
            raise ValueError(f"state_file_symlink_forbidden:{self.state_file}")
        if not self.state_file.is_file():
            return
        try:
            raw = loads_strict_json(self.state_file.read_text(encoding="utf-8"), label="coordinator state")
            if not isinstance(raw, dict):
                raise ValueError("state root must be JSON object")
        except (OSError, json.JSONDecodeError, ValueError):
            quarantine = self.state_file.with_suffix(f".corrupt-{int(time.time())}")
            os.replace(self.state_file, quarantine)
            self.corrupt_recovered_from = str(quarantine)
            return

        for tid, item in raw.get("tasks", {}).items():
            vr_raw = item.get("verification")
            vr = None
            if isinstance(vr_raw, dict):
                vr = VerificationResult(
                    passed=bool(vr_raw["passed"]),
                    scope=ExecutionScope(vr_raw["scope"]),
                    checks_run=list(vr_raw.get("checks_run", [])),
                    failure_kind=str(vr_raw.get("failure_kind", "none")),
                    next_action=str(vr_raw.get("next_action", "complete")),
                    evidence=dict(vr_raw.get("evidence", {})),
                    task_id=str(vr_raw.get("task_id", tid)),
                    execution_id=str(vr_raw.get("execution_id", "")),
                    reviewer_id=str(vr_raw.get("reviewer_id", "")),
                    artifact_ref=str(vr_raw.get("artifact_ref", "")),
                    policy_version=str(vr_raw.get("policy_version", "7.0")),
                )
            migrated_phase = migrate_phase_name(str(item.get("phase", "CREATED")))
            self.tasks[tid] = TaskLifecycleState(
                task_id=tid,
                objective=item["objective"],
                cwd=item["cwd"],
                complexity=item.get("complexity", "moderate"),
                risk=item.get("risk", "R1"),
                phase=migrated_phase,
                preflight_done=bool(item.get("preflight_done", False)),
                settled=bool(item.get("settled", False)),
                approved=bool(item.get("approved", True)),
                review_status=str(item.get("review_status", "APPROVED")),
                execution_id=str(item.get("execution_id", "")),
                executor_id=str(item.get("executor_id", "apex-omega-coordinator")),
                selected_profile=item.get("selected_profile", "STANDARD"),
                selected_capabilities=list(item.get("selected_capabilities", [])),
                assigned_specialists=list(item.get("assigned_specialists", [])),
                env_summary=dict(item.get("env_summary", {})),
                goal_contract=item.get("goal_contract"),
                context_package=item.get("context_package"),
                execution_dag=item.get("execution_dag"),
                plan_review=item.get("plan_review"),
                cognitive_workspace=item.get("cognitive_workspace"),
                verification=vr,
                notes=list(item.get("notes", [])),
                state_schema_version=STATE_SCHEMA_VERSION,
            )
        for tid, pf in raw.get("preflights", {}).items():
            self.aciso._active_preflights[tid] = pf
        self.aciso._settled_tasks.update(raw.get("settled", []))

    def _save_state_unlocked(self) -> None:
        if not self.state_file:
            return
        import json
        import tempfile
        from apex_common import ensure_private_file
        from omega.contracts import STATE_SCHEMA_VERSION

        if self.state_file.is_symlink() or self.state_file.parent.is_symlink():
            raise ValueError(f"state_file_symlink_forbidden:{self.state_file}")
        payload = json.dumps(
            {
                "state_schema_version": STATE_SCHEMA_VERSION,
                "tasks": {tid: st.to_dict() for tid, st in self.tasks.items()},
                "preflights": self.aciso._active_preflights,
                "settled": sorted(self.aciso._settled_tasks),
            },
            indent=2,
        )
        fd, tmp_name = tempfile.mkstemp(dir=str(self.state_file.parent), prefix=".coord-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            ensure_private_file(tmp_name)
            os.replace(tmp_name, self.state_file)
            ensure_private_file(self.state_file)
        except OSError:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _transition_unlocked(self, state: TaskLifecycleState, target: TaskPhase) -> tuple[bool, str]:
        from omega.contracts import validate_transition

        verified_passed = bool(state.verification and state.verification.passed)
        ok, reason = validate_transition(
            state.phase,
            target,
            risk=state.risk,
            review_status=state.review_status,
            approved=state.approved,
            verified_passed=verified_passed,
        )
        if ok:
            state.phase = target
        return ok, reason

    def transition_task(self, task_id: str, target_phase: TaskPhase) -> Dict[str, Any]:
        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            state = self.tasks[task_id]
            ok, reason = self._transition_unlocked(state, target_phase)
            if not ok:
                return {"valid": False, "error": reason, "current_phase": state.phase.value}
            self._save_state_unlocked()
            return {"valid": True, "task_id": task_id, "phase": state.phase.value, "reason": reason}

    def start_task(
        self,
        objective: str,
        cwd: str,
        complexity: str = "moderate",
        risk: str = "R1",
        task_id: Optional[str] = None,
        probe_env: bool = True,
        learn_db: Optional[str] = None,
        journal_db: Optional[str] = None,
        persist: bool = True,
    ) -> Dict[str, Any]:
        import uuid
        from apex_common import has_sensitive_os_path_or_secret, is_sensitive_workspace_cwd
        from omega.contracts import RECURSIVE_ORCHESTRATORS, DAGNode, ExecutionDAG, TaskLifecycleState, TaskPhase
        from omega.csr_models import BeliefRecord, CognitiveWorkspace
        from omega.env_probe import build_probe
        from omega.memory_api import UnifiedMemoryRouter

        if not isinstance(objective, str) or not objective.strip():
            return {"valid": False, "error": "objective must be non-empty", "is_authorization_grant": False}
        if has_sensitive_os_path_or_secret((objective, task_id)) or is_sensitive_workspace_cwd(cwd):
            return {"valid": False, "error": "secret_or_sensitive_path_rejected", "is_authorization_grant": False}
        if complexity not in ("simple", "moderate", "complex"):
            return {"valid": False, "error": f"invalid complexity: {complexity}"}
        if risk not in ("R0", "R1", "R2", "R3"):
            return {"valid": False, "error": f"invalid risk: {risk}"}
        cwd_resolved = Path(cwd).resolve()
        if not cwd_resolved.is_dir():
            return {"valid": False, "error": "cwd_not_directory"}
        tid = task_id or f"omega_{uuid.uuid4().hex[:12]}"
        with self._locked(create=persist):
            self._load_state_unlocked()
            if tid in self.tasks:
                existing = self.tasks[tid]
                return {
                    "valid": True,
                    "deduplicated": True,
                    "task": existing.to_dict(),
                    "preflight": self.aciso.preflight(tid, cwd=cwd, complexity=complexity, risk=risk),
                    "independent_verification_required": existing.risk in ("R2", "R3"),
                }

            state = TaskLifecycleState(
                task_id=tid,
                objective=objective,
                cwd=cwd,
                complexity=complexity,
                risk=risk,
                phase=TaskPhase.CREATED,
                approved=(risk not in ("R2", "R3")),
                execution_id=f"exec_{uuid.uuid4().hex[:12]}",
            )
            try:
                goal = self.aciso.build_goal_contract(
                    task_id=tid,
                    objective=objective,
                    risk=risk,
                    scope="read_only" if risk == "R0" else "reversible_local",
                )
            except ValueError as exc:
                return {"valid": False, "error": str(exc), "is_authorization_grant": False}
            state.goal_contract = goal.to_dict()
            ok_f, reason_f = self._transition_unlocked(state, TaskPhase.FRAMED)
            if not ok_f:
                return {"valid": False, "error": reason_f}

            preflight = self.aciso.preflight(
                task_id=tid, cwd=cwd, complexity=complexity, risk=risk, query=objective, discover_skills=False
            )
            state.preflight_done = True
            state.selected_profile = str(preflight.get("profile", "STANDARD"))

            if probe_env:
                probe = build_probe(cwd)
                state.env_summary = {
                    "stacks": probe.get("stacks", []),
                    "lockfiles": probe.get("lockfiles", []),
                    "git_branch": probe.get("git", {}).get("branch", ""),
                }

            memory_hits: List[Dict[str, Any]] = []
            if learn_db:
                mem = UnifiedMemoryRouter(learn_db, journal_db or str(Path(learn_db).with_name("journal.db")))
                mem_res = mem.retrieve_lessons(objective, limit=3)
                memory_hits = list(mem_res.get("results", []))

            context_pkg = self.aciso.assemble_context_package(
                task_id=tid,
                project_scope=cwd,
                env_facts=state.env_summary,
                memory_hits=memory_hits,
                constraints=goal.constraints,
            )
            state.context_package = context_pkg.to_dict()

            clusters = self.registry.match_clusters(objective)
            selected_skills: List[str] = []
            selected_agents: List[str] = []
            for cl in clusters[:2]:
                for wave_list in cl.get("waves", {}).values():
                    for sk in wave_list:
                        if sk not in RECURSIVE_ORCHESTRATORS and sk not in selected_skills:
                            selected_skills.append(sk)
                for ag in cl.get("recommended_agents", []):
                    if ag not in selected_agents:
                        selected_agents.append(ag)

            if risk in ("R2", "R3") and "quality-verifier" not in selected_agents:
                selected_agents.append("quality-verifier")

            state.selected_capabilities = selected_skills[:8]
            state.assigned_specialists = selected_agents[:5]

            dag = ExecutionDAG(
                plan_id=f"plan_{tid}",
                task_id=tid,
                nodes=[
                    DAGNode(
                        node_id="n1_context",
                        task_id=tid,
                        objective=f"Gather context & frame: {objective}",
                        required_capabilities=["omega-env-probe"],
                        risk_class=risk,
                        permission_scope="read_only",
                    ),
                    DAGNode(
                        node_id="n2_execute",
                        task_id=tid,
                        objective=objective,
                        dependencies=["n1_context"],
                        required_capabilities=state.selected_capabilities[:4],
                        risk_class=risk,
                        permission_scope="validation" if risk == "R0" else "reversible_local",
                    ),
                    DAGNode(
                        node_id="n3_verify",
                        task_id=tid,
                        objective="Verify acceptance criteria",
                        dependencies=["n2_execute"],
                        required_capabilities=["omega-stack-verify"],
                        risk_class=risk,
                        permission_scope="validation",
                        verification_requirements=["independent_verify" if risk in ("R2", "R3") else "scoped_check"],
                    ),
                ],
            )
            dag_ok, dag_reason = dag.validate()
            if not dag_ok:
                return {"valid": False, "error": dag_reason}
            state.execution_dag = dag.to_dict()

            self._transition_unlocked(state, TaskPhase.PLANNED)
            plan_rev = self.aciso.review_plan(tid, goal, context_pkg, dag)
            state.plan_review = plan_rev.to_dict()
            state.review_status = plan_rev.review_status

            pm = self.aciso.build_problem_model(tid, objective, state.env_summary, goal.constraints)
            belief = BeliefRecord(
                proposition=f"Objective scoped in {cwd}",
                classification="user_statement",
                source_refs=["user_objective"],
                verification_status="unverified",
            )
            ws_obj = CognitiveWorkspace(
                task_id=tid,
                revision=1,
                goal_contract=state.goal_contract,
                problem_model=pm.to_dict(),
                belief_records=[belief.to_dict()],
                context_manifest=state.context_package,
                plan_dag=state.execution_dag,
                plan_review=state.plan_review,
            )
            state.cognitive_workspace = ws_obj.to_dict()

            self._transition_unlocked(state, TaskPhase.REVIEWED)
            if risk in ("R2", "R3"):
                # Default R2/R3 enters AWAITING_APPROVAL unless explicitly approved on delegation
                self._transition_unlocked(state, TaskPhase.AWAITING_APPROVAL)

            self.tasks[tid] = state
            if persist:
                self._save_state_unlocked()
                if self.ledger:
                    self.ledger.append(
                        task_id=tid,
                        event_type="plan_created",
                        plan_id=dag.plan_id,
                        execution_id=state.execution_id,
                        payload={"risk": risk, "review_status": state.review_status},
                    )

            return {
                "valid": True,
                "deduplicated": False,
                "task": state.to_dict(),
                "preflight": preflight,
                "matched_clusters": [c["cluster"] for c in clusters[:2]],
                "memory_lessons_count": len(memory_hits),
                "independent_verification_required": risk in ("R2", "R3"),
            }

    def persist_task(self, task_id: str) -> bool:
        """Persist a staged task from start_task(..., persist=False) atomically; return True if deduplicated."""
        state = self.tasks.get(task_id)
        if state is None:
            return False
        with self._locked(create=True):
            staged = dict(self.tasks)
            self._load_state_unlocked()
            if task_id in self.tasks:
                return True
            self.tasks[task_id] = state
            for k, v in staged.items():
                if k not in self.tasks:
                    self.tasks[k] = v
            self._save_state_unlocked()
        if self.ledger:
            plan_id = (state.execution_dag or {}).get("plan_id", f"plan_{task_id}")
            self.ledger.append(
                task_id=task_id,
                event_type="plan_created",
                plan_id=plan_id,
                execution_id=state.execution_id,
                payload={"risk": state.risk, "review_status": state.review_status},
            )
        return False

    def authorize_delegation(self, task_id: str, specialist_id: str) -> Dict[str, Any]:
        from apex_common import has_sensitive_os_path_or_secret
        from omega.contracts import RECURSIVE_ORCHESTRATORS, TaskPhase

        if not isinstance(specialist_id, str) or not specialist_id.strip():
            return {"authorized": False, "error": "invalid_specialist_id"}
        if has_sensitive_os_path_or_secret((task_id, specialist_id)):
            return {"authorized": False, "error": "secret_or_sensitive_path_rejected", "is_authorization_grant": False}
        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"authorized": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"authorized": False, "error": "unknown_task_id"}
            if specialist_id in RECURSIVE_ORCHESTRATORS:
                return {"authorized": False, "error": "recursive_orchestrator_blocked"}
            resolved = self.registry.resolve_specialist_definition(specialist_id)
            if not resolved.get("found"):
                return {"authorized": False, "error": f"unregistered_specialist:{specialist_id}"}
            state = self.tasks[task_id]
            if state.phase == TaskPhase.CANCELLED:
                return {"authorized": False, "error": "cancelled_task_cannot_delegate"}
            canon_id = resolved["specialist_id"]
            if canon_id in state.assigned_specialists and state.phase == TaskPhase.RUNNING:
                return {
                    "authorized": True,
                    "deduplicated": True,
                    "task_id": task_id,
                    "execution_id": state.execution_id,
                    "specialist": resolved["entry"],
                    "single_executive_authority": "apex-omega-coordinator",
                }
            if state.phase == TaskPhase.AWAITING_APPROVAL:
                state.approved = True
            ok, reason = self._transition_unlocked(state, TaskPhase.RUNNING)
            if not ok:
                return {"authorized": False, "error": reason}
            if canon_id not in state.assigned_specialists:
                state.assigned_specialists.append(canon_id)
            if state.executor_id == "apex-omega-coordinator" and canon_id != "quality-verifier":
                state.executor_id = canon_id
            self._save_state_unlocked()
            return {
                "authorized": True,
                "deduplicated": False,
                "task_id": task_id,
                "execution_id": state.execution_id,
                "specialist": resolved["entry"],
                "definition_path": resolved["definition_path"],
                "fallback": resolved["fallback"],
                "single_executive_authority": "apex-omega-coordinator",
            }

    def execute_via_broker(
        self,
        task_id: str,
        request: ExecutionBrokerRequest,
        *,
        authorized: bool = False,
        grant: Optional[AuthorizationGrant] = None,
    ) -> ExecutionBrokerResult:
        from omega.cognitive_contracts import ExecutionBrokerResult as _ExecutionBrokerResult
        from omega.contracts import TaskPhase

        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return _ExecutionBrokerResult(
                execution_id="none",
                status="blocked",
                exit_code=1,
                error_classification="unknown_task_id",
            )
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return _ExecutionBrokerResult(
                    execution_id="none",
                    status="blocked",
                    exit_code=1,
                    error_classification="unknown_task_id",
                )
            state = self.tasks[task_id]
            if state.phase == TaskPhase.CANCELLED:
                return _ExecutionBrokerResult(
                    execution_id="none",
                    status="blocked",
                    exit_code=1,
                    error_classification="cancelled_task",
                )
            if state.phase in (TaskPhase.REVIEWED, TaskPhase.AWAITING_APPROVAL) and (authorized or grant is not None):
                state.approved = True
                self._transition_unlocked(state, TaskPhase.RUNNING)
            res = self.broker.execute(request, task_id=task_id, authorized=authorized, grant=grant)
            self._save_state_unlocked()
            return res

    def assess_runtime_health(self) -> RuntimeHealth:
        from omega.csr_models import RuntimeHealth as _RuntimeHealth

        ev_ok, _ = self.ledger.verify_integrity() if self.ledger else (True, "no_ledger")
        return _RuntimeHealth(
            coordinator_status="healthy" if ev_ok else "degraded",
            capability_health=[{"id": c.capability_id, "health": c.health} for c in self.registry.list_by_category("adapter")],
            host_connectivity="local_only",
            memory_status="ready",
            evidence_integrity="ok" if ev_ok else "tamper_detected",
            active_tasks=sum(1 for t in self.tasks.values() if not t.settled),
            resource_pressure="nominal",
            failure_rates=0.0,
            policy_denials=0,
            degraded_services=[] if ev_ok else ["evidence_ledger"],
        )

    def create_specialist_assignment(
        self,
        task_id: str,
        specialist_id: str,
        objective: str,
        scope: str = "read_only",
    ) -> SpecialistAssignment:
        import uuid
        from omega.csr_models import SpecialistAssignment as _SpecialistAssignment

        sa = _SpecialistAssignment(
            assignment_id=f"assign_{uuid.uuid4().hex[:10]}",
            parent_task_id=task_id,
            specialist_id=specialist_id,
            objective=objective,
            scope=scope,
            allowed_capabilities=[specialist_id],
        )
        ok, reason = sa.validate()
        if not ok:
            raise ValueError(f"Invalid SpecialistAssignment: {reason}")
        return sa

    def replan_branch(
        self,
        task_id: str,
        failed_node_id: str,
        replacement_nodes: List[DAGNode],
    ) -> Dict[str, Any]:
        """Receding-horizon partial replanning preserving completed nodes."""
        from omega.contracts import DAGNode as _DAGNode, ExecutionDAG, TaskPhase

        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            state = self.tasks[task_id]
            if state.phase == TaskPhase.RUNNING:
                self._transition_unlocked(state, TaskPhase.REPLAN_REQUIRED)
            if state.phase != TaskPhase.REPLAN_REQUIRED:
                return {"valid": False, "error": f"replan_not_allowed_in_phase:{state.phase.value}"}
            existing_nodes = [
                _DAGNode(**n)
                for n in (state.execution_dag or {}).get("nodes", [])
                if n.get("node_id") != failed_node_id
            ]
            new_dag = ExecutionDAG(
                plan_id=(state.execution_dag or {}).get("plan_id", f"plan_{task_id}"),
                task_id=task_id,
                nodes=existing_nodes + replacement_nodes,
            )
            dag_ok, dag_reason = new_dag.validate()
            if not dag_ok:
                return {"valid": False, "error": dag_reason}
            state.execution_dag = new_dag.to_dict()
            if state.cognitive_workspace is not None:
                state.cognitive_workspace["revision"] = int(state.cognitive_workspace.get("revision", 1)) + 1
                state.cognitive_workspace["plan_dag"] = state.execution_dag
                state.cognitive_workspace.setdefault("execution_observations", []).append(
                    {"event": "replan_branch", "replaced_node": failed_node_id}
                )
            self._transition_unlocked(state, TaskPhase.PLANNED)
            self._transition_unlocked(state, TaskPhase.REVIEWED)
            if state.risk in ("R2", "R3") and not state.approved:
                self._transition_unlocked(state, TaskPhase.AWAITING_APPROVAL)
            else:
                self._transition_unlocked(state, TaskPhase.RUNNING)
            self._save_state_unlocked()
            return {
                "valid": True,
                "task_id": task_id,
                "phase": state.phase.value,
                "workspace_revision": (state.cognitive_workspace or {}).get("revision", 1),
            }

    def run_stack_verify(
        self,
        task_id: str,
        execute: bool = False,
        authorized: bool = False,
        reviewer_id: str = "omega-stack-verify",
    ) -> Dict[str, Any]:
        from omega.contracts import TaskPhase, VerificationResult
        from omega.stack_verify import run_verification

        if execute and not authorized:
            return {"valid": False, "error": "execution_requires_explicit_authorization"}
        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            state = self.tasks[task_id]
            if state.phase in (TaskPhase.REVIEWED, TaskPhase.AWAITING_APPROVAL):
                state.approved = True
                self._transition_unlocked(state, TaskPhase.RUNNING)
            vr_raw = run_verification(state.cwd, execute=execute)
            vr = VerificationResult(
                passed=vr_raw.passed,
                scope=vr_raw.scope,
                checks_run=vr_raw.checks_run,
                failure_kind=vr_raw.failure_kind,
                next_action=vr_raw.next_action,
                evidence=vr_raw.evidence,
                task_id=task_id,
                execution_id=state.execution_id,
                reviewer_id=reviewer_id,
                artifact_ref="stack_verify_runner",
                policy_version="7.0",
            )
            state.verification = vr
            self._transition_unlocked(state, TaskPhase.VERIFYING if vr.passed else TaskPhase.BLOCKED)
            self._save_state_unlocked()
            return {"valid": True, "task_id": task_id, "verification": vr.to_dict()}

    def init_long_horizon(
        self,
        task_id: str,
        tasks: List[Dict[str, Any]],
        state_dir: str | Path,
        max_iterations: int = 10,
    ) -> Dict[str, Any]:
        from omega.ralph_adapter import BoundedRalphAdapter

        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            ralph = BoundedRalphAdapter(state_dir, max_iterations=max_iterations)
            res = ralph.init_loop(self.tasks[task_id].objective, tasks)
            if res.get("valid"):
                self.tasks[task_id].notes.append(f"ralph_loop:{res['loop_id']}")
                self._save_state_unlocked()
            return res

    def record_verification(
        self,
        task_id: str,
        passed: bool,
        scope: ExecutionScope,
        checks_run: List[str],
        execution_id: Optional[str] = None,
        reviewer_id: str = "",
        artifact_ref: str = "",
        failure_kind: str = "none",
        next_action: str = "complete",
    ) -> Dict[str, Any]:
        from apex_common import has_sensitive_os_path_or_secret
        from omega.contracts import TaskPhase, VerificationResult

        if has_sensitive_os_path_or_secret((task_id, checks_run, reviewer_id, artifact_ref, failure_kind, next_action)):
            return {"valid": False, "error": "secret_or_sensitive_path_rejected", "is_authorization_grant": False}
        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            state = self.tasks[task_id]
            eff_exec_id = execution_id or state.execution_id
            if eff_exec_id != state.execution_id:
                return {"valid": False, "error": "execution_id_mismatch"}

            if state.risk in ("R2", "R3"):
                if not reviewer_id.strip():
                    return {"valid": False, "error": "r2_r3_requires_reviewer_id"}
                if reviewer_id == state.executor_id or reviewer_id == "self":
                    return {"valid": False, "error": "r2_r3_rejects_self_verification"}
                if not artifact_ref.strip():
                    return {"valid": False, "error": "r2_r3_requires_artifact_ref"}
                if not checks_run:
                    return {"valid": False, "error": "r2_r3_requires_checks_run"}

            if state.phase in (TaskPhase.REVIEWED, TaskPhase.AWAITING_APPROVAL):
                state.approved = True
                self._transition_unlocked(state, TaskPhase.RUNNING)

            vr = VerificationResult(
                passed=passed,
                scope=scope,
                checks_run=checks_run,
                failure_kind=failure_kind,
                next_action=next_action,
                task_id=task_id,
                execution_id=eff_exec_id,
                reviewer_id=reviewer_id,
                artifact_ref=artifact_ref,
                policy_version="7.0",
            )
            state.verification = vr
            ok, reason = self._transition_unlocked(state, TaskPhase.VERIFYING if passed else TaskPhase.BLOCKED)
            if not ok:
                return {"valid": False, "error": reason}
            self._save_state_unlocked()
            if self.ledger:
                self.ledger.append(
                    task_id=task_id,
                    event_type="verification_recorded",
                    plan_id=(state.execution_dag or {}).get("plan_id", ""),
                    execution_id=eff_exec_id,
                    artifact_ref=artifact_ref,
                    verification_id=f"ver_{eff_exec_id}",
                    payload={"passed": passed, "reviewer_id": reviewer_id},
                )
            return {"valid": True, "task_id": task_id, "verification": vr.to_dict()}

    def settle_task(
        self,
        task_id: str,
        est_tokens: int = 800,
        learn_db: Optional[str] = None,
        ml_db: Optional[str] = None,
    ) -> Dict[str, Any]:
        from omega.contracts import TaskPhase

        if est_tokens <= 0:
            return {"valid": False, "error": "est_tokens must be > 0"}
        if self.state_file and not self.state_file.exists() and task_id not in self.tasks:
            return {"valid": False, "error": "unknown_task_id"}
        with self._locked():
            self._load_state_unlocked()
            if task_id not in self.tasks:
                return {"valid": False, "error": "unknown_task_id"}
            state = self.tasks[task_id]
            if state.settled:
                return {"valid": True, "deduplicated": True, "task_id": task_id}
            verified_passed = bool(state.verification and state.verification.passed)
            if state.risk in ("R2", "R3"):
                if not verified_passed:
                    return {"valid": False, "error": "r2_r3_requires_passed_verification_before_settle"}
                if state.verification.execution_id != state.execution_id:
                    return {"valid": False, "error": "stale_verification_execution_id"}
                if not state.verification.reviewer_id or state.verification.reviewer_id == state.executor_id:
                    return {"valid": False, "error": "r2_r3_requires_independent_reviewer"}

            ok, reason = self._transition_unlocked(state, TaskPhase.SETTLED)
            if not ok:
                return {"valid": False, "error": reason}

            settle_res = self.aciso.settle(
                task_id=task_id,
                profile=state.selected_profile,
                risk=state.risk,
                est_tokens=est_tokens,
                verified_passed=verified_passed,
                skills_used=state.selected_capabilities,
                learn_db=learn_db,
                ml_db=ml_db,
                record_experience=True,
            )
            state.settled = True
            self._save_state_unlocked()
            if self.ledger:
                self.ledger.append(
                    task_id=task_id,
                    event_type="task_settled",
                    plan_id=(state.execution_dag or {}).get("plan_id", ""),
                    execution_id=state.execution_id,
                    artifact_ref=state.verification.artifact_ref if state.verification else "",
                    verification_id=f"ver_{state.execution_id}" if state.verification else "",
                    settlement_id=f"settle_{task_id}",
                    payload={"verified_passed": verified_passed},
                )
            return {"valid": True, "deduplicated": False, "task_id": task_id, "settle": settle_res}


_EXECUTION_SCOPES: Tuple[str, ...] = (
    "read_only", "validation", "reversible_local", "high_impact", "destructive",
)
_TASK_PHASES: Tuple[str, ...] = (
    "CREATED", "FRAMED", "PLANNED", "REVIEWED", "AWAITING_APPROVAL",
    "RUNNING", "VERIFYING", "SETTLED", "BLOCKED", "FAILED",
    "CANCELLED", "REPLAN_REQUIRED", "PARTIALLY_COMPLETED", "ROLLBACK_REQUIRED", "ROLLED_BACK",
)
_V34_SUBCOMMANDS: Tuple[str, ...] = (
    "v34-autopilot", "v34-repair", "v34-merge", "v34-recall", "v34-certify", "v34-arena",
)
_V35_SUBCOMMANDS: Tuple[str, ...] = (
    "v35-pack", "v35-fold-trace", "v35-compact-history", "v35-audit-tokens",
)
_V33_SUBCOMMANDS: Tuple[str, ...] = (
    "v33-map", "v33-diagnose", "v33-verify", "v33-strategize", "v33-audit", "v33-goal-status",
)
_COORD_VALUE_FLAGS = frozenset({"--state-file", "--v22-db", "--v22-ledger", "--project-id", "--format"})


def _add_coord_root_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state-file", default="", help="Optional JSON state file for cross-process task tracking")
    parser.add_argument("--v22", action="store_true", help="Opt in to V22 Belief-Space Cognitive OS mode (disabled by default)")
    parser.add_argument("--v23", action="store_true", help="Opt in to V23 Persistent Cognitive Strategy Fabric mode (disabled by default)")
    parser.add_argument("--v30", action="store_true", help="Opt in to V30 Sovereign Neuro-Mathematical & Strategic OS mode (disabled by default)")
    parser.add_argument("--v31", action="store_true", help="Opt in to V31 Grand AI, Agentic, Neuro-Symbolic & ML-Math OS mode (disabled by default)")
    parser.add_argument("--v32", action="store_true", help="Opt in to V32 Combinatorial, Counterfactual, MDP & N-Agent Equilibrium OS mode (disabled by default)")
    parser.add_argument("--v33", action="store_true", help="Opt in to V33 Convex QP, HMM/Factor-Graph, DRO & Meta-Cognitive OS mode (disabled by default)")
    parser.add_argument("--v34", action="store_true", help="Opt in to V34 Unified Meta-Cognitive Synthesis & Causal-Neural-Symbolic Fusion OS mode")
    parser.add_argument("--v35", action="store_true", help="Opt in to V35 Grand AI, Variational ML, Game-Control & Active Inference OS mode")
    parser.add_argument("--v36", action="store_true", help="Opt in to V36 Optimal Transport, BOCPD, Shapley, EXP3 & PAC-Bayes OS mode")
    parser.add_argument("--v37", action="store_true", help="Opt in to V37 RKHS, ALS Latent Factorization, HJB Control & Mean-Field Consensus OS mode")
    parser.add_argument("--v38", action="store_true", help="Opt in to V38 QUBO Annealing, Kernel Attention, Lipschitz, EB & Red-Team OS mode")
    parser.add_argument("--v39", action="store_true", help="Opt in to V39 DoubleML, Mirror/Frank-Wolfe, Langevin MCMC, ACI & SVD OS mode")
    parser.add_argument("--v40", action="store_true", help="Opt in to V40 Krylov CG, Reptile Meta-Learner, RK4 ODE & Lyapunov Omni OS mode")
    parser.add_argument("--unified", action="store_true", help="Opt in to seamless adaptive V20-V40 unified pipeline (routes via V40ApexOmniOS)")
    parser.add_argument("--v22-db", default="", help="Candidate SQLite DB path for V22/V23 operational persistence")
    parser.add_argument("--v22-ledger", default="", help="Optional EvidenceLedger JSONL path for V22/V23 evidence provenance")
    parser.add_argument("--project-id", default="default", help="Project scope identifier for V22/V23 persistence")


def _build_coord_cmd_specs() -> Dict[str, Tuple[str, Any]]:
    def _wrap(fn: Any) -> Any:
        return lambda sp, _sub: fn(sp)

    def _p_plan(p: argparse.ArgumentParser) -> None:
        p.add_argument("--objective", required=True)
        p.add_argument("--cwd", default=".")
        p.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
        p.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        p.add_argument("--task-id", default=None)
        p.add_argument("--no-probe", action="store_true")
        p.add_argument("--learn-db", default=None)
        p.add_argument("--budget-units", type=int, default=100)
        p.add_argument("--authorized", action="store_true", default=None)
        p.add_argument("--deny-auth", action="store_true", help="Test/enforce unauthorized decision rejection under --v22")

    def _p_del(p: argparse.ArgumentParser) -> None:
        p.add_argument("--task-id", required=True)
        p.add_argument("--specialist", required=True)

    def _p_ver(p: argparse.ArgumentParser) -> None:
        p.add_argument("--task-id", required=True)
        p.add_argument("--passed", action="store_true")
        p.add_argument("--checks", default="unit")
        p.add_argument("--scope", default="validation", choices=list(_EXECUTION_SCOPES))
        p.add_argument("--execution-id", default=None)
        p.add_argument("--reviewer-id", default="")
        p.add_argument("--artifact-ref", default="")

    def _p_sv(p: argparse.ArgumentParser) -> None:
        p.add_argument("--task-id", required=True)
        p.add_argument("--execute", action="store_true")
        p.add_argument("--authorized", action="store_true")

    def _p_set(p: argparse.ArgumentParser) -> None:
        p.add_argument("--task-id", required=True)
        p.add_argument("--est-tokens", type=int, default=800)
        p.add_argument("--learn-db", default=None)
        p.add_argument("--ml-db", default=None)

    def _p_tr(p: argparse.ArgumentParser) -> None:
        p.add_argument("--task-id", required=True)
        p.add_argument("--to", required=True, choices=list(_TASK_PHASES))

    def _p_reg(p: argparse.ArgumentParser) -> None:
        p.add_argument("--category", default=None, choices=["skill", "specialist", "adapter"])

    def _p_sa(p: argparse.ArgumentParser) -> None:
        p.add_argument("--journal-db", default="")
        p.add_argument("--learning-db", default="")
        p.add_argument("--ml-db", default="")
        p.add_argument("--eval-db", default="")
        p.add_argument("--require-present", action="store_true")

    def _p_v22_st(p: argparse.ArgumentParser) -> None:
        p.add_argument("--decision-id", default=None)

    def _p_v22_q(p: argparse.ArgumentParser) -> None:
        p.add_argument("--valid-at", required=True)
        p.add_argument("--tx-at", default=None)

    def _p_v23_st(p: argparse.ArgumentParser) -> None:
        p.add_argument("--graph-id", default=None)
        p.add_argument("--envelope-id", default=None)

    def _p_graph(p: argparse.ArgumentParser) -> None:
        p.add_argument("--graph-id", required=True)

    def _p_v23_rs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--graph-id", required=True)
        p.add_argument("--worker-id", default="worker_cli")
        p.add_argument("--current-step", type=int, default=1)
        p.add_argument("--reauthorize", action="store_true", help="Explicit fresh reauthorization for resume")

    def _p_v23_rc(p: argparse.ArgumentParser) -> None:
        p.add_argument("--graph-id", required=True)
        p.add_argument("--node-id", required=True)
        p.add_argument("--observed-completed", action="store_true")
        p.add_argument("--evidence-ref", default="manual_reconcile")

    def _p_v33_map(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--query", default="")
        p.add_argument("--budget-tokens", type=int, default=800)

    def _p_cwd_spec(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--spec", required=True, help="JSON spec or @path/to/spec.json")

    def _p_v33_ver(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--file", default="", help="Python file path to verify")
        p.add_argument("--source", default="", help="Inline Python source code")
        p.add_argument("--old-file", default="", help="Optional original Python file for ABI/erasure audit")
        p.add_argument("--old-test-file", default="", help="Optional baseline test file for Mutable-Oracle Guard")
        p.add_argument("--new-test-file", default="", help="Optional updated test file for Mutable-Oracle Guard")
        p.add_argument("--fn", default=None, help="Function name for CEGIS checks")
        p.add_argument("--property", default="non_exception", help="CEGIS property kind")
        p.add_argument("--inputs", default="", help="Optional JSON list of input tuples for CEGIS/mutation")
        p.add_argument("--cnf", default="", help="Optional JSON CNF clauses")
        p.add_argument("--mutation", action="store_true", default=False, help="Run AST mutation probe (needs --fn, --inputs, --authorized)")
        p.add_argument("--authorized", action="store_true", default=False)

    def _p_v33_aud(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--query", default="")
        p.add_argument("--budget-tokens", type=int, default=800)
        p.add_argument("--file", default="")
        p.add_argument("--source", default="")
        p.add_argument("--fn", default=None)
        p.add_argument("--authorized", action="store_true", default=False)
        p.add_argument("--spec", default="", help="Optional full JSON cycle spec or @path/to/spec.json")

    def _p_v33_goal(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--ledger", default="", help="Optional path to GOAL_LEDGER.json")

    def _p_v34_auto(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--task-id", default="v34-cli-task")
        p.add_argument("--objective", required=True)
        p.add_argument("--complexity", choices=["simple", "moderate", "complex"], default="simple")
        p.add_argument("--risk", choices=["R0", "R1", "R2", "R3"], default="R0")
        p.add_argument("--uncertainty", type=float, default=0.15)
        p.add_argument("--irreversible", action="store_true", default=False)
        p.add_argument("--authorized", action="store_true", default=False)
        p.add_argument("--project-id", default="default")
        p.add_argument("--spec", default="", help="Optional JSON spec or @path")

    def _p_v34_rep(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--task-id", default="v34-cli-repair")
        p.add_argument("--file", default="")
        p.add_argument("--source", default="")
        p.add_argument("--fn", required=True)
        p.add_argument("--property", default="non_exception")
        p.add_argument("--inputs", default="", help="Failing input tuples JSON")
        p.add_argument("--passing", default="", help="Passing input tuples JSON to preserve")
        p.add_argument("--authorized", action="store_true", default=False)

    def _p_v34_mrg(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--task-id", default="v34-cli-merge")
        p.add_argument("--spec", required=True, help="JSON spec or @path")
        p.add_argument("--authorized", action="store_true", default=False)

    def _p_v34_rec(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--project-id", default="default")
        p.add_argument("--query", default="")
        p.add_argument("--code", default="")
        p.add_argument("--file", default="")
        p.add_argument("--seeds", default="", help="Comma-separated seed symbols")
        p.add_argument("--top-k", type=int, default=5)
        p.add_argument("--distill", action="store_true", default=False)
        p.add_argument("--sync-store", action="store_true", default=False)
        p.add_argument("--spec", default="", help="Optional JSON spec or @path")

    def _p_v34_cert(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--cert", required=True, help="Certificate JSON string or @path")
        p.add_argument("--pre-file", default="")
        p.add_argument("--post-file", default="")
        p.add_argument("--ledger-head", default=None)

    def _p_v34_arena(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--alpha", type=float, default=0.05)
        p.add_argument("--n-boot", type=int, default=1000)
        p.add_argument("--seed", type=int, default=34017)

    def _p_v35_pack(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--budget-tokens", type=int, default=1200)
        p.add_argument("--pinned", default="", help="Comma-separated Tier-0 pinned symbols")
        p.add_argument("--required", default="", help="Comma-separated required symbols")
        p.add_argument("--prior-prefix-hash", default=None)
        p.add_argument("--spec", default="", help="Optional JSON spec or @path")

    def _p_v35_fold(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--file", default="", help="Path to log file (confined to --cwd)")
        p.add_argument("--log", default="", help="Inline raw log text")
        p.add_argument("--head-lines", type=int, default=3)
        p.add_argument("--tail-lines", type=int, default=3)

    def _p_v35_aud(p: argparse.ArgumentParser) -> None:
        p.add_argument("--cwd", default=".")
        p.add_argument("--file", default="", help="Compressed bundle file (confined to --cwd)")
        p.add_argument("--text", default="", help="Inline compressed text")
        p.add_argument("--baseline-file", default="", help="Optional baseline file (confined to --cwd)")
        p.add_argument("--baseline-text", default="", help="Optional inline uncompressed baseline")
        p.add_argument("--spec", default="", help="Optional JSON spec or @path with pinned_items/trials")

    return {
        "plan": ("Run unified preflight + env_probe + DAG + routing", _wrap(_p_plan)),
        "delegate": ("Authorize specialist delegation", _wrap(_p_del)),
        "verify": ("Record verification result for a task", _wrap(_p_ver)),
        "stack-verify": ("Run stack_verify adapter through coordinator", _wrap(_p_sv)),
        "settle": ("Settle task via ACISO", _wrap(_p_set)),
        "transition": ("Explicitly transition task phase", _wrap(_p_tr)),
        "registry": ("List unified capabilities", _wrap(_p_reg)),
        "store-audit": ("Read-only cross-store schema compatibility and integrity audit", _wrap(_p_sa)),
        "v22-status": ("Inspect V22 persistence schema and optional DecisionEnvelope (--v22)", _wrap(_p_v22_st)),
        "v22-query": ("Run read-only V22 bitemporal as-of query (--v22)", _wrap(_p_v22_q)),
        "v23-status": ("Inspect V23 schema & optional CPG/envelope status (--v23, read-only)", _wrap(_p_v23_st)),
        "v23-inspect": ("Inspect persisted V23 CPG snapshot, node states & checkpoint (--v23, read-only)", _wrap(_p_graph)),
        "v23-pause": ("Pause a persisted V23 CPG (--v23)", _wrap(_p_graph)),
        "v23-resume": ("Recover and resume a persisted V23 CPG (--v23)", _wrap(_p_v23_rs)),
        "v23-cancel": ("Cancel a persisted V23 CPG preserving completed nodes (--v23)", _wrap(_p_graph)),
        "v23-reconcile": ("Reconcile a NEEDS_RECONCILIATION CPG node (--v23)", _wrap(_p_v23_rc)),
        "v33-map": ("Build spectral repo world model & active context pack (--v33)", _wrap(_p_v33_map)),
        "v33-diagnose": ("Run Bayesian-causal fault localization & VoI probe plan (--v33)", _wrap(_p_cwd_spec)),
        "v33-verify": ("Run AST contract DPLL + isolated CEGIS oracle (--v33)", _wrap(_p_v33_ver)),
        "v33-strategize": ("Run Pareto, EG-MCTS & W1/PAC-Bayes audit (--v33)", _wrap(_p_cwd_spec)),
        "v33-audit": ("Run V33 AION-Omega full spectral+formal+PAC-Bayes audit (--v33)", _wrap(_p_v33_aud)),
        "v33-goal-status": ("Inspect V33 AION-Omega goal ledger & Lyapunov potential (--v33, read-only)", _wrap(_p_v33_goal)),
        "v34-autopilot": ("Run V34 OMEGA-SYNTHESIS autopilot cycle (--v34)", _wrap(_p_v34_auto)),
        "v34-repair": ("Synthesize SyGuS AST repair & Merkle PCPC certificate (--v34)", _wrap(_p_v34_rep)),
        "v34-merge": ("Run Assume-Guarantee AST 3-way semantic swarm merge (--v34)", _wrap(_p_v34_mrg)),
        "v34-recall": ("Hybrid BM25+AST+Spectral-PPR recall & playbook distill (--v34)", _wrap(_p_v34_rec)),
        "v34-certify": ("Offline O(1) Merkle PCPC certificate verifier (--v34)", _wrap(_p_v34_cert)),
        "v34-arena": ("Run 12-challenge SWE Arena & Holm-Bonferroni certifier (--v34)", _wrap(_p_v34_arena)),
        "v35-pack": ("Information-Bottleneck AST & cache-safe context packer (--v35)", _wrap(_p_v35_pack)),
        "v35-fold-trace": ("Structural log folding & stacktrace dedup (--v35)", _wrap(_p_v35_fold)),
        "v35-compact-history": ("State-diff episodic trajectory checkpointer (--v35)", _wrap(_p_cwd_spec)),
        "v35-audit-tokens": ("Zero-loss pin guard, rollback & ETPF certifier (--v35)", _wrap(_p_v35_aud)),
    }


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_lazy_cli(
        prog="omega-coordinator",
        description="APEX INFINITY Ω Central Coordinator",
        command_specs=_build_coord_cmd_specs(),
        root_flags_fn=_add_coord_root_flags,
        value_flags=_COORD_VALUE_FLAGS,
        include_format=True,
        argv=argv,
    )
    V34_SUBCOMMANDS = _V34_SUBCOMMANDS
    V35_SUBCOMMANDS = _V35_SUBCOMMANDS
    global _COORD_COMPACT_MODE, _COORD_FORMAT_MODE
    _COORD_COMPACT_MODE = bool(getattr(args, "compact", False))
    _COORD_FORMAT_MODE = str(getattr(args, "format", "json"))
    if args.v22 and args.v23:
        _print_coord({"valid": False, "error": "conflicting_mode_flags:--v22_and_--v23_mutually_exclusive"})
        return 1
    if args.v30 and (args.v22 or args.v23):
        _print_coord({"valid": False, "error": "conflicting_mode_flags:--v30_mutually_exclusive"})
        return 1
    if args.v31 and (args.v22 or args.v23 or args.v30):
        _print_coord({"valid": False, "error": "conflicting_mode_flags:--v31_mutually_exclusive"})
        return 1
    if args.v32 and (args.v22 or args.v23 or args.v30 or args.v31):
        _print_coord({"valid": False, "error": "conflicting_mode_flags:--v32_mutually_exclusive"})
        return 1
    if args.v33 and (args.v22 or args.v23 or args.v30 or args.v31 or args.v32):
        _print_coord({"valid": False, "error": "conflicting_mode_flags:--v33_mutually_exclusive", "is_authorization_grant": False})
        return 1
    upper_modes = [m for m in ("v34", "v35", "v36", "v37", "v38", "v39", "v40", "unified") if getattr(args, m)]
    if len(upper_modes) > 1 or (upper_modes and (args.v22 or args.v23 or args.v30 or args.v31 or args.v32 or args.v33)):
        _print_coord({"valid": False, "error": "conflicting_mode_flags:mutually_exclusive_version_modes", "is_authorization_grant": False})
        return 1
    if args.cmd in ("v22-status", "v22-query") and not args.v22:
        _print_coord({"valid": False, "error": "v22_subcommand_requires_--v22_opt_in"})
        return 1
    if args.cmd in ("v23-status", "v23-inspect", "v23-pause", "v23-resume", "v23-cancel", "v23-reconcile") and not args.v23:
        _print_coord({"valid": False, "error": "v23_subcommand_requires_--v23_opt_in"})
        return 1
    if args.cmd in _V33_SUBCOMMANDS and not args.v33:
        _print_coord({"valid": False, "error": "v33_subcommand_requires_--v33_opt_in", "is_authorization_grant": False})
        return 1
    if args.cmd in V34_SUBCOMMANDS and not args.v34:
        _print_coord({"valid": False, "error": "v34_subcommand_requires_--v34_opt_in", "is_authorization_grant": False})
        return 1
    if args.cmd in V35_SUBCOMMANDS and not args.v35:
        _print_coord({"valid": False, "error": "v35_subcommand_requires_--v35_opt_in", "is_authorization_grant": False})
        return 1

    try:
        sf = _validate_opt_store_path(args.state_file, "state_file")
        lp = _validate_opt_store_path(args.v22_ledger, "ledger_path")
        validated_v22_db = _validate_opt_store_path(args.v22_db, "v22_db")
    except ValueError as exc:
        return _emit_coord_err(str(exc), include_passed=(args.cmd in V35_SUBCOMMANDS))

    if args.cmd in V35_SUBCOMMANDS:
        import json
        import sqlite3
        import time
        from apex_common import (
            finite_float_val,
            has_auth_grant_spoof,
            is_sensitive_workspace_cwd,
            loads_strict_json,
            read_confined_text,
            strict_bool_val,
            strict_int_val,
        )

        def _err_v35(msg: str) -> int:
            return _emit_coord_err(msg, include_passed=True)

        try:
            cwd_path = Path(getattr(args, "cwd", ".")).resolve()
            if not cwd_path.is_dir():
                return _err_v35("cwd_not_directory")
            if is_sensitive_workspace_cwd(cwd_path):
                return _err_v35("secret_or_sensitive_path_rejected")

            explicit_db = Path(args.v22_db).resolve() if getattr(args, "v22_db", None) else None
            if explicit_db is not None and explicit_db.exists() and not explicit_db.is_file():
                return _err_v35("v22_db_path_not_regular_file")

            def _read_confined_v35(raw_p: str) -> str:
                return read_confined_text(raw_p, cwd=cwd_path)

            def _load_v35_json(raw: str, allowed_keys: Optional[set[str]] = None) -> Dict[str, Any]:
                if raw.startswith("@"):
                    txt = _read_confined_v35(raw[1:])
                else:
                    if len(raw.encode("utf-8")) > 2_097_152:
                        raise ValueError("payload_exceeds_2mb_limit")
                    txt = raw
                loaded = loads_strict_json(txt, label="v35_spec")
                if not isinstance(loaded, dict):
                    raise ValueError("json_payload_must_be_object")
                if has_auth_grant_spoof(loaded):
                    raise ValueError("authorization_grant_spoof_rejected")
                if allowed_keys is not None:
                    extra = sorted(k for k in loaded if k not in allowed_keys)
                    if extra:
                        raise ValueError(f"unexpected_spec_keys:{','.join(extra)}")
                return loaded

            def _req_str_list(val: Any, field_name: str) -> Tuple[str, ...]:
                if not isinstance(val, (list, tuple)):
                    raise ValueError(f"{field_name}_must_be_list")
                out_l: List[str] = []
                for idx_l, elem in enumerate(val):
                    if not isinstance(elem, str):
                        raise ValueError(f"{field_name}[{idx_l}]_must_be_str")
                    out_l.append(elem)
                return tuple(out_l)

            def _req_int_strict(val: Any, field_name: str) -> int:
                return strict_int_val(val, label=field_name)

            def _req_bool_strict(val: Any, field_name: str) -> bool:
                return strict_bool_val(val, label=field_name)

            def _req_finite_num(val: Any, field_name: str) -> float:
                return finite_float_val(val, label=field_name)

            def _req_str_dict(val: Any, field_name: str) -> Dict[str, str]:
                if val is None:
                    return {}
                if not isinstance(val, dict):
                    raise ValueError(f"{field_name}_must_be_dict")
                out_d: Dict[str, str] = {}
                for dk, dv in val.items():
                    if not isinstance(dk, str) or not isinstance(dv, str):
                        raise ValueError(f"{field_name}_entries_must_be_str")
                    out_d[dk] = dv
                return out_d

            def _req_num_dict(val: Any, field_name: str) -> Dict[str, float]:
                if val is None:
                    return {}
                if not isinstance(val, dict):
                    raise ValueError(f"{field_name}_must_be_dict")
                out_nd: Dict[str, float] = {}
                for dk, dv in val.items():
                    if not isinstance(dk, str):
                        raise ValueError(f"{field_name}_keys_must_be_str")
                    out_nd[dk] = _req_finite_num(dv, f"{field_name}[{dk}]")
                return out_nd

            if args.cmd == "v35-pack":
                from omega.v35_cache_layout_compiler import PromptSegment  # noqa: E402
                from omega.v35_os import V35TokenEconomyOS  # noqa: E402

                if _req_int_strict(args.budget_tokens, "budget_tokens") < 1:
                    return _err_v35("invalid_budget_tokens_must_be_positive")
                spec_p = _load_v35_json(
                    args.spec,
                    allowed_keys={"files_by_path", "pinned_symbols", "required_symbols", "static_segments", "token_budget", "prior_prefix_hash"},
                ) if args.spec else {}
                files_map = spec_p.get("files_by_path")
                if files_map is not None and (not isinstance(files_map, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files_map.items())):
                    return _err_v35("invalid_files_by_path")
                pins = (
                    _req_str_list(spec_p["pinned_symbols"], "pinned_symbols")
                    if "pinned_symbols" in spec_p
                    else tuple(s.strip() for s in args.pinned.split(",") if s.strip())
                )
                reqs = (
                    _req_str_list(spec_p["required_symbols"], "required_symbols")
                    if "required_symbols" in spec_p
                    else tuple(s.strip() for s in args.required.split(",") if s.strip())
                )
                segs_raw = spec_p.get("static_segments", ())
                if not isinstance(segs_raw, (list, tuple)):
                    raise ValueError("static_segments_must_be_list")
                segs = []
                for i, sd in enumerate(segs_raw):
                    if not isinstance(sd, dict):
                        raise ValueError(f"static_segments[{i}]_must_be_dict")
                    seg_id = sd.get("segment_id", f"static-{i}")
                    seg_content = sd.get("content", "")
                    if not isinstance(seg_id, str) or not isinstance(seg_content, str):
                        raise ValueError(f"static_segments[{i}]_fields_must_be_str")
                    tier_hint = sd.get("tier_hint")
                    if tier_hint is not None and not isinstance(tier_hint, str):
                        raise ValueError(f"static_segments[{i}].tier_hint_must_be_str")
                    seg_pinned = _req_bool_strict(sd["pinned"], f"static_segments[{i}].pinned") if "pinned" in sd else True
                    segs.append(
                        PromptSegment(
                            segment_id=seg_id,
                            content=seg_content,
                            tier_hint=tier_hint,
                            pinned=seg_pinned,
                        )
                    )
                budget_raw = spec_p["token_budget"] if "token_budget" in spec_p else args.budget_tokens
                budget = _req_int_strict(budget_raw, "token_budget")
                if budget < 1:
                    return _err_v35("invalid_budget_tokens_must_be_positive")
                prior_hash = spec_p.get("prior_prefix_hash", args.prior_prefix_hash)
                if prior_hash is not None and not isinstance(prior_hash, str):
                    raise ValueError("prior_prefix_hash_must_be_str")
                # Zero-DB-create read-only instantiation
                chronos = V35TokenEconomyOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                out_p = chronos.pack_context(
                    files_by_path=files_map,
                    repo_root=None if files_map is not None else cwd_path,
                    pinned_symbols=pins,
                    required_symbols=reqs,
                    static_segments=segs,
                    token_budget=budget,
                    prior_prefix_hash=prior_hash,
                )
                _print_coord(out_p)
                return 0 if out_p.get("valid") and out_p.get("accepted") else 1

            if args.cmd == "v35-fold-trace":
                if not args.file and not args.log:
                    return _err_v35("v35_fold_trace_requires_file_or_log")
                if args.head_lines < 0 or args.tail_lines < 0:
                    return _err_v35("invalid_head_or_tail_lines")
                raw_log = _read_confined_v35(args.file) if args.file else str(args.log)
                if not raw_log.strip():
                    return _err_v35("empty_trace_log")
                from omega.v35_cache_layout_compiler import _require_non_neg_int  # noqa: E402
                from omega.v35_trace_compactor import TraceAndHistoryCompactor  # noqa: E402

                t0_f = time.perf_counter()
                try:
                    hl = _require_non_neg_int("head_lines", args.head_lines)
                    tl = _require_non_neg_int("tail_lines", args.tail_lines)
                except ValueError:
                    out_f = {
                        "valid": False,
                        "error": "invalid_anchor_line_counts",
                        "is_authorization_grant": False,
                        "elapsed_ms": round((time.perf_counter() - t0_f) * 1000.0, 4),
                    }
                else:
                    folded = TraceAndHistoryCompactor().folder.dedup_tracebacks_and_anchors(
                        raw_log,
                        head_lines=hl,
                        tail_lines=tl,
                    )
                    out_f = folded.to_dict()
                    out_f["valid"] = True
                    out_f["is_authorization_grant"] = False
                    out_f["elapsed_ms"] = round((time.perf_counter() - t0_f) * 1000.0, 4)
                _print_coord(out_f)
                return 0 if out_f.get("valid") else 1

            if args.cmd == "v35-compact-history":
                from omega.v35_trace_compactor import EpisodicStateSnapshot, TraceAndHistoryCompactor  # noqa: E402

                spec_h = _load_v35_json(args.spec, allowed_keys={"states", "raw_turn_transcripts"})
                raw_states = spec_h.get("states")
                if not isinstance(raw_states, list):
                    return _err_v35("states_must_be_list")
                snaps = []
                for i, st in enumerate(raw_states):
                    if not isinstance(st, dict):
                        raise ValueError(f"states[{i}]_must_be_dict")
                    turn_i = _req_int_strict(st["turn_id"], f"states[{i}].turn_id") if "turn_id" in st else i
                    snaps.append(
                        EpisodicStateSnapshot(
                            turn_id=turn_i,
                            beliefs=_req_num_dict(st.get("beliefs"), f"states[{i}].beliefs"),
                            active_errors=_req_str_dict(st.get("active_errors"), f"states[{i}].active_errors"),
                            files=_req_str_dict(st.get("files"), f"states[{i}].files"),
                            active_counterexamples=_req_str_dict(
                                st.get("active_counterexamples"), f"states[{i}].active_counterexamples"
                            ),
                        )
                    )
                raw_tr = spec_h.get("raw_turn_transcripts")
                checked_tr = _req_str_list(raw_tr, "raw_turn_transcripts") if raw_tr is not None else None
                t0_h = time.perf_counter()
                res_h = TraceAndHistoryCompactor().checkpointer.compact_turns(
                    snaps,
                    raw_turn_transcripts=checked_tr,
                )
                out_h = res_h.to_dict()
                out_h["valid"] = bool(res_h.exact_reconstruction_verified)
                out_h["rendered_text"] = res_h.rendered_text
                out_h["is_authorization_grant"] = False
                out_h["elapsed_ms"] = round((time.perf_counter() - t0_h) * 1000.0, 4)
                _print_coord(out_h)
                return 0 if out_h.get("valid") else 1

            # v35-audit-tokens
            from omega.v35_compression_auditor import CompressionTrialOutcome, PinnedProofArtifact  # noqa: E402
            from omega.v35_os import V35TokenEconomyOS  # noqa: E402

            # Zero-DB-create read-only instantiation
            chronos = V35TokenEconomyOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
            spec_a = _load_v35_json(
                args.spec,
                allowed_keys={"pinned_items", "trials", "proposed_token_budget", "baseline_tokens"},
            ) if args.spec else {}
            comp_txt = _read_confined_v35(args.file) if args.file else str(args.text)
            base_txt = _read_confined_v35(args.baseline_file) if args.baseline_file else str(args.baseline_text)
            pins_raw = spec_a.get("pinned_items", ())
            if not isinstance(pins_raw, (list, tuple)):
                raise ValueError("pinned_items_must_be_list")
            pin_objs = []
            for idx_p, pd in enumerate(pins_raw):
                if not isinstance(pd, dict):
                    raise ValueError(f"pinned_items[{idx_p}]_must_be_dict")
                if not isinstance(pd.get("pin_id"), str) or not isinstance(pd.get("kind"), str) or not isinstance(pd.get("content"), str):
                    raise ValueError(f"pinned_items[{idx_p}]_fields_must_be_str")
                pw = _req_finite_num(pd["weight"], f"pinned_items[{idx_p}].weight") if "weight" in pd else 1.0
                pin_objs.append(
                    PinnedProofArtifact(
                        pin_id=pd["pin_id"],
                        kind=pd["kind"],
                        content=pd["content"],
                        weight=pw,
                    )
                )
            trials_raw = spec_a.get("trials", ())
            if not isinstance(trials_raw, (list, tuple)):
                raise ValueError("trials_must_be_list")
            trial_objs = []
            for idx_t, td in enumerate(trials_raw):
                if not isinstance(td, dict):
                    raise ValueError(f"trials[{idx_t}]_must_be_dict")
                if not isinstance(td.get("trial_id"), str):
                    raise ValueError(f"trials[{idx_t}].trial_id_must_be_str")
                trial_objs.append(
                    CompressionTrialOutcome(
                        trial_id=td["trial_id"],
                        baseline_passed=_req_bool_strict(td["baseline_passed"], f"trials[{idx_t}].baseline_passed"),
                        compressed_passed=_req_bool_strict(td["compressed_passed"], f"trials[{idx_t}].compressed_passed"),
                        baseline_c_eff=_req_finite_num(td["baseline_c_eff"], f"trials[{idx_t}].baseline_c_eff"),
                        compressed_c_eff=_req_finite_num(td["compressed_c_eff"], f"trials[{idx_t}].compressed_c_eff"),
                        baseline_tokens=_req_int_strict(td["baseline_tokens"], f"trials[{idx_t}].baseline_tokens"),
                        compressed_tokens=_req_int_strict(td["compressed_tokens"], f"trials[{idx_t}].compressed_tokens"),
                        compression_ratio=_req_finite_num(td["compression_ratio"], f"trials[{idx_t}].compression_ratio") if "compression_ratio" in td else 0.0,
                        risk_drop=_req_finite_num(td["risk_drop"], f"trials[{idx_t}].risk_drop") if "risk_drop" in td else 0.0,
                    )
                )
            prop_bud = (
                _req_int_strict(spec_a["proposed_token_budget"], "proposed_token_budget")
                if spec_a.get("proposed_token_budget") is not None
                else None
            )
            base_tok = (
                _req_int_strict(spec_a["baseline_tokens"], "baseline_tokens")
                if spec_a.get("baseline_tokens") is not None
                else None
            )
            out_a = chronos.audit_tokens(
                pinned_items=pin_objs,
                compressed_text=comp_txt,
                uncompressed_baseline=base_txt,
                trials=trial_objs,
                proposed_token_budget=prop_bud,
                baseline_tokens=base_tok,
            )
            _print_coord(out_a)
            return 0 if out_a.get("passed") else 1
        except (OSError, sqlite3.Error, json.JSONDecodeError, TypeError, ValueError, KeyError, AttributeError, RecursionError) as exc:
            return _err_v35(f"{type(exc).__name__}:{exc}")

    if args.cmd in ("v33-map", "v33-diagnose", "v33-verify", "v33-strategize", "v33-audit", "v33-goal-status"):
        import json
        import sqlite3
        from apex_common import (
            has_auth_grant_spoof,
            is_sensitive_workspace_cwd,
            loads_strict_json,
            read_confined_text,
        )
        from omega.v33_os import V33AionOS  # noqa: E402

        def _err_json(msg: str) -> int:
            return _emit_coord_err(msg)

        try:
            cwd_path = Path(getattr(args, "cwd", ".")).resolve()
            if is_sensitive_workspace_cwd(cwd_path):
                return _err_json("secret_or_sensitive_path_rejected")

            def _load_json_spec(raw: str, allowed_keys: Optional[set[str]] = None) -> Dict[str, Any]:
                if raw.startswith("@"):
                    txt = read_confined_text(raw[1:], cwd=cwd_path)
                else:
                    if len(raw.encode("utf-8")) > 2_097_152:
                        raise ValueError("payload_exceeds_2mb_limit")
                    txt = raw
                loaded = loads_strict_json(txt, label="v33_spec")
                if not isinstance(loaded, dict):
                    raise ValueError("spec_must_be_json_object")
                if has_auth_grant_spoof(loaded):
                    raise ValueError("authorization_grant_spoof_rejected")
                if allowed_keys is not None:
                    unknown = sorted(k for k in loaded.keys() if k not in allowed_keys)
                    if unknown:
                        raise ValueError(f"unexpected_spec_keys:{','.join(unknown)}")
                return loaded

            if args.cmd in ("v33-map", "v33-audit") and int(getattr(args, "budget_tokens", 800)) < 1:
                return _err_json("invalid_budget_tokens_must_be_positive")
            if args.cmd == "v33-goal-status":
                if args.ledger:
                    try:
                        ledger_txt = read_confined_text(args.ledger, cwd=cwd_path)
                    except FileNotFoundError:
                        return _err_json("goal_ledger_not_found")
                else:
                    l_path = cwd_path / ".apex-omega" / "ralph-v33" / "GOAL_LEDGER.json"
                    if not l_path.is_file():
                        return _err_json("goal_ledger_not_found")
                    ledger_txt = read_confined_text(l_path, cwd=cwd_path)
                raw_gl = loads_strict_json(ledger_txt, label="goal_ledger")
                if not isinstance(raw_gl, dict) or not isinstance(raw_gl.get("goals"), dict):
                    return _err_json("goal_ledger_malformed")
                goals_d = raw_gl.get("goals", {})
                kids_d = raw_gl.get("spawned_subgoals", {})
                if not isinstance(kids_d, dict):
                    kids_d = {}
                ach_p = sum(1 for v in goals_d.values() if isinstance(v, dict) and v.get("status") == "ACHIEVED")
                ach_c = sum(1 for v in kids_d.values() if isinstance(v, dict) and v.get("status") == "ACHIEVED")
                out_gs = {
                    "valid": True,
                    "campaign": str(raw_gl.get("campaign", "")),
                    "baseline_head": str(raw_gl.get("baseline_head", "")),
                    "achieved_parent_goals": ach_p,
                    "total_parent_goals": len(goals_d),
                    "spawned_subgoals_achieved": ach_c,
                    "spawned_subgoals_total": len(kids_d),
                    "lyapunov_potential": float(raw_gl.get("lyapunov_potential", 0.0)),
                    "open_defects": int(raw_gl.get("open_defects", 0)),
                    "logged_ralph_iterations": int(raw_gl.get("logged_ralph_iterations", 0)),
                    "is_authorization_grant": False,
                }
                _print_coord(out_gs)
                return 0
            if args.cmd == "v33-audit":
                if args.spec:
                    allowed_audit = {
                        "task_id", "objective", "complexity", "risk", "uncertainty", "reversible",
                        "authorized", "project_id", "repo_spec", "ood_spec", "diagnose_spec",
                        "shapley_spec", "probe_spec", "plan_spec", "ids_action_spec",
                        "design_spec", "game_spec", "reconcile_spec", "trajectory_steps",
                        "verify_spec", "crc_spec", "skill_promotion_spec", "hedge_losses",
                    }
                    raw_spec = _load_json_spec(args.spec, allowed_keys=allowed_audit)
                    if not raw_spec.get("task_id") or not raw_spec.get("objective"):
                        return _err_json("v33_audit_spec_requires_task_id_and_objective")
                    spec_full = {k: v for k, v in raw_spec.items() if k != "authorized"}
                    db_p = Path(args.v22_db) if args.v22_db else None
                    # Single-pass dry-run before touching DB when missing or unauthorized (zero-DB-create on refusal)
                    if (
                        not bool(args.authorized)
                        or (db_p is not None and not db_p.exists())
                        or (lp is not None and not lp.exists())
                        or (sf is not None and not sf.exists())
                    ):
                        dry_os = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                        res_aud = dry_os.execute_aion_engineering_cycle(
                            authorized=bool(args.authorized),
                            **spec_full,
                        )
                        if not res_aud.get("accepted") or (db_p is None and lp is None):
                            _print_coord(res_aud)
                            return 0 if res_aud.get("accepted") else 1
                        # Dry-run accepted with target DB/ledger: materialize shared store & record receipt once without re-running solvers
                        coord_aud = OmegaCoordinator(state_file=sf, ledger_path=lp)
                        aion_omega = V33AionOS(candidate_root=cwd_path, db_path=db_p, ledger_path=lp, registry=coord_aud.registry)
                        if db_p is not None:
                            _ = aion_omega.ctx.store
                        aud_ledger = aion_omega.ctx.ledger
                        if aud_ledger is not None:
                            aud_ledger.append(
                                task_id=str(raw_spec["task_id"]),
                                event_type="v33_aion_omega_cycle",
                                execution_id=str(raw_spec["task_id"]),
                                payload={
                                    "accepted": True,
                                    "blocks": list(res_aud.get("block_reasons", [])),
                                    "stages": list(res_aud.get("stages_executed", [])),
                                    "frontier_stages": list(res_aud.get("frontier_stages_executed", [])),
                                    "is_authorization_grant": False,
                                },
                            )
                            aion_block = res_aud.get("aion")
                            if isinstance(aion_block, dict) and isinstance(aion_block.get("cognitive_state_M_t"), dict):
                                aion_block["cognitive_state_M_t"]["E_t"] = True
                        _print_coord(res_aud)
                        return 0
                    coord_aud = OmegaCoordinator(state_file=sf, ledger_path=lp)
                    aion_omega = V33AionOS(candidate_root=cwd_path, db_path=db_p, ledger_path=lp, registry=coord_aud.registry)
                    res_aud = aion_omega.execute_aion_engineering_cycle(
                        authorized=bool(args.authorized),
                        **spec_full,
                    )
                    _print_coord(res_aud)
                    return 0 if res_aud.get("accepted") else 1
                if not cwd_path.is_dir():
                    return _err_json(f"repo_root_not_found:{cwd_path}")
                src_txt = read_confined_text(args.file, cwd=cwd_path) if args.file else (args.source or None)
                if src_txt is not None and not str(src_txt).strip():
                    return _err_json("empty_verification_source")
                seeds = [tok for tok in args.query.replace(",", " ").split() if tok]
                aion_omega = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                res_aud = aion_omega.audit_repository_and_patch(
                    repo_root=cwd_path,
                    seed_queries=seeds,
                    token_budget=args.budget_tokens,
                    source_code=src_txt,
                    fn_name=args.fn,
                    authorized=bool(args.authorized),
                )
                _print_coord(res_aud)
                return 0 if res_aud.get("verified") else 1
            if args.cmd == "v33-map":
                if not cwd_path.is_dir():
                    return _err_json(f"repo_root_not_found:{cwd_path}")
                seeds = [tok for tok in args.query.replace(",", " ").split() if tok]
                aion_omega = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                res_v33 = aion_omega.map_repository(repo_root=cwd_path, seed_queries=seeds, token_budget=args.budget_tokens)
                _print_coord(res_v33)
                return 0 if res_v33.get("valid") else 1
            if args.cmd == "v33-diagnose":
                allowed_diag = {
                    "candidates", "test_outcomes", "trace_observations", "priors",
                    "dependency_parents", "dependency_edges", "leak_prob", "fault_trigger_prob",
                    "symptom_node", "candidate_probes", "probes", "max_probe_cost",
                }
                spec = _load_json_spec(args.spec, allowed_keys=allowed_diag)
                if "candidates" not in spec:
                    return _err_json("v33_diagnose_spec_requires_candidates")
                aion_omega = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                res_v33 = aion_omega.diagnose_faults(**spec)
                _print_coord(res_v33)
                return 0 if res_v33.get("valid") else 1
            if args.cmd == "v33-verify":
                if not args.file and not args.source:
                    return _err_json("v33_verify_requires_non_empty_file_or_source")
                src_txt = read_confined_text(args.file, cwd=cwd_path) if args.file else args.source
                if not str(src_txt or "").strip():
                    return _err_json("empty_verification_source")
                old_src = read_confined_text(args.old_file, cwd=cwd_path) if args.old_file else None
                old_test_src = read_confined_text(args.old_test_file, cwd=cwd_path) if args.old_test_file else None
                new_test_src = read_confined_text(args.new_test_file, cwd=cwd_path) if args.new_test_file else None
                cegis_inputs = None
                if args.inputs:
                    raw_in = loads_strict_json(args.inputs, label="inputs")
                    if not isinstance(raw_in, list):
                        return _err_json("inputs_must_be_json_list_of_tuples")
                    cegis_inputs = [tuple(item) if isinstance(item, list) else (item,) for item in raw_in]
                cnf_list = loads_strict_json(args.cnf, label="cnf") if args.cnf else None
                if cnf_list is not None:
                    if not isinstance(cnf_list, list) or not all(
                        isinstance(cl, list) and all(isinstance(lit, str) and bool(lit.strip()) and lit.strip() != "-" for lit in cl)
                        for cl in cnf_list
                    ):
                        return _err_json("cnf_must_be_list_of_non_empty_string_clauses")
                aion_omega = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                res_v33 = aion_omega.verify_patch(
                    source_code=src_txt,
                    before_source=old_src,
                    fn_name=args.fn,
                    property_kind=args.property,
                    cnf_obligations=cnf_list,
                    inputs=cegis_inputs,
                    authorized=bool(args.authorized),
                    run_mutation_probe=bool(args.mutation),
                    old_test_source=old_test_src,
                    new_test_source=new_test_src,
                )
                _print_coord(res_v33)
                return 0 if res_v33.get("verified") else 1
            allowed_strat = {"candidate_steps", "edit_candidates", "pareto_candidates", "transport_audit"}
            spec = _load_json_spec(args.spec, allowed_keys=allowed_strat)
            aion_omega = V33AionOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
            res_v33 = aion_omega.strategize_engineering(**spec)
            _print_coord(res_v33)
            return 0 if res_v33.get("valid") else 1
        except (sqlite3.Error, OSError, json.JSONDecodeError, TypeError, ValueError, KeyError, AttributeError) as exc:
            return _err_json(f"{type(exc).__name__}:{exc}")

    if args.cmd in V34_SUBCOMMANDS:
        import json
        import sqlite3
        from apex_common import (
            finite_float_val,
            has_auth_grant_spoof,
            has_sensitive_os_path_or_secret,
            is_sensitive_workspace_cwd,
            loads_strict_json,
            read_confined_text,
        )
        from omega.v34_os import V34OmegaSynthesisOS  # noqa: E402

        def _err_v34(msg: str) -> int:
            return _emit_coord_err(msg)

        def _read_confined_v34(raw_p: str, root_dir: Path) -> str:
            return read_confined_text(raw_p, cwd=root_dir)

        def _load_v34_json(raw: str, root_dir: Path) -> Dict[str, Any]:
            if raw.startswith("@"):
                txt = _read_confined_v34(raw[1:], root_dir)
            else:
                if len(raw.encode("utf-8")) > 2_097_152:
                    raise ValueError("payload_exceeds_2mb_limit")
                txt = raw
            loaded = loads_strict_json(txt, label="v34_spec")
            if not isinstance(loaded, dict):
                raise ValueError("json_payload_must_be_object")
            if has_auth_grant_spoof(loaded):
                raise ValueError("authorization_grant_spoof_rejected")
            return loaded

        try:
            cwd_path = Path(getattr(args, "cwd", ".")).resolve()
            if not cwd_path.is_dir():
                return _err_v34("cwd_not_directory")
            if is_sensitive_workspace_cwd(cwd_path):
                return _err_v34("secret_or_sensitive_path_rejected")

            explicit_db = Path(args.v22_db).resolve() if getattr(args, "v22_db", None) else None
            explicit_lp = Path(args.v22_ledger).resolve() if getattr(args, "v22_ledger", None) else None
            if explicit_db is not None and explicit_db.exists() and not explicit_db.is_file():
                return _err_v34("v22_db_path_not_regular_file")

            eff_auth = bool(getattr(args, "authorized", False) and not getattr(args, "deny_auth", False))

            if args.cmd == "v34-autopilot":
                spec_d = _load_v34_json(args.spec, cwd_path) if args.spec else {}
                allowed_auto = {"query_spec", "repair_spec", "swarm_spec", "verify_pcpc_spec", "distill_spec", "v33_specs"}
                extra_k = sorted(k for k in spec_d if k not in allowed_auto)
                if extra_k:
                    return _err_v34(f"unexpected_autopilot_keys:{','.join(extra_k)}")
                if not isinstance(args.objective, str) or not args.objective.strip():
                    return _err_v34("invalid_task_or_objective")
                if has_sensitive_os_path_or_secret((args.task_id, args.objective, args.project_id, spec_d)):
                    return _err_v34("secret_or_sensitive_path_rejected")
                if not eff_auth:
                    return _err_v34("authorization_required_fail_closed")
                if args.risk not in ("R0", "R1", "R2", "R3"):
                    return _err_v34("invalid_risk_level")
                try:
                    unc_f = finite_float_val(args.uncertainty, label="uncertainty")
                except ValueError:
                    return _err_v34("out_of_range_uncertainty")
                if not (0.0 <= unc_f <= 1.0):
                    return _err_v34("out_of_range_uncertainty")
                reversible_b = not bool(args.irreversible)
                if args.risk in ("R2", "R3") and not reversible_b:
                    return _err_v34("high_risk_irreversible_blocked")
                is_reflex = (
                    args.complexity == "simple"
                    and args.risk == "R0"
                    and 0.0 <= float(args.uncertainty) < 0.2
                    and reversible_b
                    and not spec_d
                )
                use_db = None if is_reflex else explicit_db
                use_lp = None if is_reflex else explicit_lp
                if is_reflex or (explicit_db is not None and explicit_db.is_file()):
                    use_db = None if is_reflex else explicit_db
                    use_lp = None if is_reflex else explicit_lp
                    synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=use_db, ledger_path=use_lp)
                    out_a = synth_os.orchestrate_v34_synthesis(
                        task_id=args.task_id,
                        objective=args.objective,
                        complexity=args.complexity,
                        risk=args.risk,
                        uncertainty=unc_f,
                        reversible=reversible_b,
                        authorized=eff_auth,
                        project_id=args.project_id,
                        **spec_d,
                    )
                else:
                    dry_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                    out_a = dry_os.orchestrate_v34_synthesis(
                        task_id=args.task_id,
                        objective=args.objective,
                        complexity=args.complexity,
                        risk=args.risk,
                        uncertainty=unc_f,
                        reversible=reversible_b,
                        authorized=eff_auth,
                        project_id=args.project_id,
                        **spec_d,
                    )
                    if out_a.get("accepted") and (explicit_db is not None or explicit_lp is not None):
                        _record_accepted_receipt(
                            V34OmegaSynthesisOS,
                            cwd_path=cwd_path,
                            db_path=explicit_db,
                            ledger_path=explicit_lp,
                            ctx=None,
                            task_id=args.task_id,
                            event_type="v34_synthesis_autopilot",
                            payload={"accepted": True, "is_authorization_grant": False},
                        )
                out_a["valid"] = bool(out_a.get("accepted"))
                _print_coord(out_a)
                return 0 if out_a.get("accepted") else 1

            if args.cmd == "v34-repair":
                if not args.source and not args.file:
                    return _err_v34("missing_source_or_file")
                src_txt = args.source if args.source else _read_confined_v34(args.file, cwd_path)
                fail_raw = loads_strict_json(args.inputs, label="inputs") if args.inputs else []
                pass_raw = loads_strict_json(args.passing, label="passing") if args.passing else []
                if not isinstance(fail_raw, list) or not isinstance(pass_raw, list):
                    return _err_v34("inputs_and_passing_must_be_lists")
                if has_auth_grant_spoof(fail_raw) or has_auth_grant_spoof(pass_raw):
                    return _err_v34("authorization_grant_spoof_rejected")
                if has_sensitive_os_path_or_secret((args.task_id, args.fn, src_txt, fail_raw, pass_raw)):
                    return _err_v34("secret_or_sensitive_path_rejected")
                fail_in = [tuple(x) if isinstance(x, list) else (x,) for x in fail_raw] if args.inputs else ()
                pass_in = [tuple(x) if isinstance(x, list) else (x,) for x in pass_raw] if args.passing else ()
                if not eff_auth:
                    return _err_v34("authorization_required_fail_closed")
                if explicit_db is not None and explicit_db.is_file():
                    synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=explicit_db, ledger_path=explicit_lp)
                    out_rep = synth_os.synthesize_and_certify_repair(
                        task_id=args.task_id,
                        source_code=src_txt,
                        fn_name=args.fn,
                        failing_inputs=fail_in,
                        passing_inputs=pass_in,
                        property_kind=args.property,
                        authorized=eff_auth,
                    )
                else:
                    dry_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                    out_rep = dry_os.synthesize_and_certify_repair(
                        task_id=args.task_id,
                        source_code=src_txt,
                        fn_name=args.fn,
                        failing_inputs=fail_in,
                        passing_inputs=pass_in,
                        property_kind=args.property,
                        authorized=eff_auth,
                    )
                    if out_rep.get("verified") and (explicit_db is not None or explicit_lp is not None):
                        _record_accepted_receipt(
                            V34OmegaSynthesisOS,
                            cwd_path=cwd_path,
                            db_path=explicit_db,
                            ledger_path=explicit_lp,
                            ctx=None,
                            task_id=args.task_id,
                            event_type="v34_sygus_repair",
                            payload={"verified": True, "is_authorization_grant": False},
                        )
                out_rep["valid"] = bool(out_rep.get("verified"))
                _print_coord(out_rep)
                return 0 if out_rep.get("verified") else 1

            if args.cmd == "v34-merge":
                spec_m = _load_v34_json(args.spec, cwd_path)
                allowed_m = {"base_modules", "branch_a_modules", "branch_b_modules", "conflict_councils", "specialists", "total_token_budget", "min_scsc_score"}
                extra_m = sorted(k for k in spec_m if k not in allowed_m)
                if extra_m:
                    return _err_v34(f"unexpected_merge_keys:{','.join(extra_m)}")
                if has_sensitive_os_path_or_secret((args.task_id, spec_m)):
                    return _err_v34("secret_or_sensitive_path_rejected")
                if not eff_auth:
                    return _err_v34("authorization_required_fail_closed")
                if explicit_db is not None and explicit_db.is_file():
                    synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=explicit_db, ledger_path=explicit_lp)
                    out_m = synth_os.merge_and_certify_swarm(
                        task_id=args.task_id,
                        authorized=eff_auth,
                        **spec_m,
                    )
                else:
                    dry_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                    out_m = dry_os.merge_and_certify_swarm(
                        task_id=args.task_id,
                        authorized=eff_auth,
                        **spec_m,
                    )
                    if out_m.get("accepted") and (explicit_db is not None or explicit_lp is not None):
                        _record_accepted_receipt(
                            V34OmegaSynthesisOS,
                            cwd_path=cwd_path,
                            db_path=explicit_db,
                            ledger_path=explicit_lp,
                            ctx=None,
                            task_id=args.task_id,
                            event_type="v34_swarm_merge",
                            payload={"accepted": True, "is_authorization_grant": False},
                        )
                out_m["valid"] = bool(out_m.get("accepted"))
                _print_coord(out_m)
                return 0 if out_m.get("accepted") else 1

            if args.cmd == "v34-recall":
                if args.top_k <= 0:
                    return _err_v34("invalid_top_k_must_be_positive")
                spec_r = _load_v34_json(args.spec, cwd_path) if args.spec else {}
                allowed_r = {"episodes", "symbol_adjacency", "min_cluster_support", "promote_spec", "drift_spec"}
                extra_r = sorted(k for k in spec_r if k not in allowed_r)
                if extra_r:
                    return _err_v34(f"unexpected_recall_keys:{','.join(extra_r)}")
                code_txt = args.code if args.code else (_read_confined_v34(args.file, cwd_path) if args.file else "")
                seeds = tuple(s.strip() for s in args.seeds.split(",") if s.strip()) if args.seeds else ()
                existing_db = explicit_db if (explicit_db is not None and explicit_db.is_file()) else None
                if existing_db is not None and (args.distill or "promote_spec" in spec_r) and not eff_auth:
                    return _err_v34("authorization_required_for_store_mutation")
                synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=existing_db, ledger_path=None)
                out_rec = synth_os.recall_and_distill_memory(
                    project_id=args.project_id,
                    sync_from_store=bool(args.sync_store),
                    query_text=args.query,
                    query_code=code_txt,
                    seed_symbols=seeds,
                    top_k=args.top_k,
                    distill=bool(args.distill),
                    **spec_r,
                )
                _print_coord(out_rec)
                return 0 if out_rec.get("valid") else 1

            if args.cmd == "v34-certify":
                cert_d = _load_v34_json(args.cert, cwd_path)
                pre_txt = _read_confined_v34(args.pre_file, cwd_path) if args.pre_file else None
                post_txt = _read_confined_v34(args.post_file, cwd_path) if args.post_file else None
                synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
                out_c = synth_os.verify_pcpc(
                    certificate=cert_d,
                    pre_source=pre_txt,
                    post_source=post_txt,
                    expected_ledger_head=args.ledger_head,
                )
                _print_coord(out_c)
                return 0 if out_c.get("verified") else 1

            synth_os = V34OmegaSynthesisOS(candidate_root=cwd_path, db_path=None, ledger_path=None)
            out_ar = synth_os.run_certified_arena(alpha=args.alpha, n_boot=args.n_boot, seed=args.seed)
            out_ar["valid"] = bool(out_ar.get("certified"))
            _print_coord(out_ar)
            return 0 if out_ar.get("certified") else 1
        except (OSError, sqlite3.Error, json.JSONDecodeError, TypeError, ValueError, KeyError, AttributeError, RecursionError) as exc:
            return _err_v34(f"{type(exc).__name__}:{exc}")

    import json
    import sqlite3

    try:
        return _dispatch_core_and_legacy_cmds(args, sf, lp)
    except (
        ImportError,
        sqlite3.Error,
        OSError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
    ) as exc:
        _print_coord({"valid": False, "error": f"{type(exc).__name__}:{exc}", "is_authorization_grant": False})
        return 1


def _dispatch_core_and_legacy_cmds(args: Any, sf: Optional[Path], lp: Optional[Path]) -> int:
    import json
    import sqlite3
    from apex_common import audit_all_stores, has_sensitive_os_path_or_secret, is_sensitive_workspace_cwd
    from omega.contracts import ExecutionScope, TaskPhase
    from omega.registry import CapabilityRegistry

    # Strictly read-only commands execute before constructing OmegaCoordinator or RW stores.
    if args.cmd == "registry":
        items = [c.to_dict() for c in CapabilityRegistry().list_by_category(args.category)]
        _print_coord({"valid": True, "count": len(items), "capabilities": items})
        return 0
    if args.cmd == "store-audit":
        store_paths: Dict[str, str | Path] = {}
        if args.journal_db:
            store_paths["journal"] = _validate_opt_store_path(args.journal_db, "journal_db")
        if args.learning_db:
            store_paths["learning"] = _validate_opt_store_path(args.learning_db, "learning_db")
        if args.ml_db:
            store_paths["ml"] = _validate_opt_store_path(args.ml_db, "ml_db")
        if args.eval_db:
            store_paths["eval"] = _validate_opt_store_path(args.eval_db, "eval_db")
        if args.v22_db or not store_paths:
            vdb = _validate_opt_store_path(args.v22_db, "v22_db") if args.v22_db else (Path.cwd() / ".apex-omega" / "state" / "v22_operational.db")
            store_paths["v22_operational"] = vdb
        lp_opt = Path(args.v22_ledger) if args.v22_ledger else None
        audit_res = audit_all_stores(store_paths, ledger_path=lp_opt, require_present=bool(args.require_present))
        _print_coord(audit_res)
        return 0 if audit_res.get("valid") else 1
    if args.cmd == "v22-status":
        from omega.v22_persistence import V22OperationalStore  # noqa: E402
        db_path = Path(args.v22_db) if args.v22_db else (Path.cwd() / ".apex-omega" / "state" / "v22_operational.db")
        if not db_path.is_file():
            _print_coord({"valid": False, "error": f"missing_v22_db:{db_path}"})
            return 1
        store = V22OperationalStore(db_path, read_only=True)
        st_schema = store.schema_status()
        res: Dict[str, Any] = {
            "valid": bool(st_schema.get("valid")),
            "schema": st_schema,
            "is_authorization_grant": False,
        }
        if not res["valid"]:
            res["error"] = str(st_schema.get("integrity_check", "invalid_schema"))
        if args.decision_id and res["valid"]:
            res["decision"] = store.get_decision_envelope(args.decision_id)
            if res["decision"] is None:
                res["valid"] = False
                res["error"] = "unknown_decision_id"
        _print_coord(res)
        return 0 if res.get("valid") else 1
    if args.cmd == "v22-query":
        from omega.v22_persistence import V22OperationalStore  # noqa: E402
        db_path = Path(args.v22_db) if args.v22_db else (Path.cwd() / ".apex-omega" / "state" / "v22_operational.db")
        if not db_path.is_file():
            _print_coord({"valid": False, "error": f"missing_v22_db:{db_path}"})
            return 1
        store = V22OperationalStore(db_path, read_only=True)
        valid_arg: Any = int(args.valid_at) if args.valid_at.lstrip("-").isdigit() else args.valid_at
        tx_arg: Any = (int(args.tx_at) if args.tx_at.lstrip("-").isdigit() else args.tx_at) if args.tx_at else None
        try:
            rows = store.query_as_of(project_id=args.project_id, valid_at=valid_arg, tx_at=tx_arg)
        except ValueError as exc:
            _print_coord({"valid": False, "error": str(exc)})
            return 1
        _print_coord({"valid": True, "count": len(rows), "facts": rows})
        return 0
    if args.cmd in ("v23-status", "v23-inspect"):
        from omega.v22_persistence import V22OperationalStore  # noqa: E402
        db_path = Path(args.v22_db) if args.v22_db else (Path.cwd() / ".apex-omega" / "state" / "v22_operational.db")
        if not db_path.is_file():
            _print_coord({"valid": False, "error": f"missing_v23_db:{db_path}"})
            return 1
        store = V22OperationalStore(db_path, read_only=True)
        if args.cmd == "v23-status":
            st_schema = store.schema_status()
            res_st: Dict[str, Any] = {
                "valid": bool(st_schema.get("valid")),
                "schema": st_schema,
                "is_authorization_grant": False,
            }
            if not res_st["valid"]:
                res_st["error"] = str(st_schema.get("integrity_check", "invalid_schema"))
            elif args.envelope_id:
                res_st["envelope"] = store.get_autonomy_envelope(args.envelope_id, project_id=args.project_id)
            if res_st["valid"] and args.graph_id:
                res_st["snapshot"] = store.get_cpg_snapshot(args.graph_id, project_id=args.project_id)
            _print_coord(res_st)
            return 0 if res_st.get("valid") else 1
        snap = store.get_cpg_snapshot(args.graph_id, project_id=args.project_id)
        if not snap:
            _print_coord({"valid": False, "error": "unknown_graph_or_project"})
            return 1
        rev = int(snap["graph_revision"])
        res_in = {
            "valid": True,
            "snapshot": snap,
            "node_states": store.get_cpg_node_states(args.graph_id, rev),
            "checkpoint": store.get_latest_cpg_checkpoint(args.graph_id, rev),
            "envelope": store.get_autonomy_envelope(snap["envelope_id"], project_id=args.project_id) if snap.get("envelope_id") else None,
        }
        _print_coord(res_in)
        return 0

    coord = OmegaCoordinator(state_file=sf, ledger_path=lp)

    if args.cmd == "plan":
        if not isinstance(args.objective, str) or not args.objective.strip():
            _print_coord({"valid": False, "error": "objective must be non-empty", "is_authorization_grant": False})
            return 1
        if int(getattr(args, "budget_units", 0)) < 1:
            _print_coord({"valid": False, "error": "budget_units must be >= 1", "is_authorization_grant": False})
            return 1
        cwd_path = Path(args.cwd).resolve()
        if not cwd_path.is_dir():
            _print_coord({"valid": False, "error": "cwd_not_directory", "is_authorization_grant": False})
            return 1
        if is_sensitive_workspace_cwd(cwd_path) or has_sensitive_os_path_or_secret((args.objective, args.task_id, args.project_id)):
            _print_coord({"valid": False, "error": "secret_or_sensitive_path_rejected", "is_authorization_grant": False})
            return 1
        explicit_db = _validate_opt_store_path(args.v22_db, "v22_db") if args.v22_db else None
        validated_learn_db = _validate_opt_store_path(args.learn_db, "learn_db") if args.learn_db else None
        if explicit_db is not None and explicit_db.exists() and not explicit_db.is_file():
            _print_coord({"valid": False, "error": "v22_db_path_not_regular_file", "is_authorization_grant": False})
            return 1

        out = coord.start_task(
            objective=args.objective,
            cwd=args.cwd,
            complexity=args.complexity,
            risk=args.risk,
            task_id=args.task_id,
            probe_env=not args.no_probe,
            learn_db=str(validated_learn_db) if validated_learn_db else None,
            persist=False,
        )
        if args.deny_auth:
            eff_auth = False
        elif args.authorized is True:
            eff_auth = True
        elif args.risk in ("R2", "R3"):
            eff_auth = False
        else:
            eff_auth = True

        def _run_legacy_mode(mode_key: str, factory: Any, runner: Any) -> None:
            nonlocal out
            if not out.get("valid"):
                if mode_key == "v33":
                    out["is_authorization_grant"] = False
                return
            db_path = explicit_db if explicit_db is not None else (cwd_path / ".apex-omega" / "state" / "v22_operational.db")
            eff_tid = out["task"]["task_id"]
            if not eff_auth:
                # Preserve existing-DB blocked telemetry (Scenario H) while creating zero files when DB/ledger are absent.
                use_db = db_path if (mode_key != "v33" and db_path.is_file()) else None
                use_lp = lp if (mode_key != "v33" and use_db is not None and lp is not None) else None
                sub_out = runner(factory(use_db, use_lp), eff_tid)
                out[mode_key] = sub_out
                if mode_key == "v33":
                    out["is_authorization_grant"] = False
                if not sub_out.get("accepted"):
                    out["valid"] = False
                return
            if not db_path.is_file():
                dry_out = runner(factory(None, None), eff_tid)
                if not dry_out.get("accepted"):
                    out[mode_key] = dry_out
                    if mode_key == "v33":
                        out["is_authorization_grant"] = False
                    out["valid"] = False
                    return
            sub_out = runner(factory(db_path, lp), eff_tid)
            out[mode_key] = sub_out
            if mode_key == "v33":
                out["is_authorization_grant"] = False
            if not sub_out.get("accepted"):
                out["valid"] = False

        from omega.runtime_context import ApexRuntimeContext  # noqa: E402

        def _mode_ctx(d: Optional[Path], l: Optional[Path]) -> ApexRuntimeContext:
            return ApexRuntimeContext(
                candidate_root=cwd_path,
                db_path=d,
                ledger_path=l,
                ledger=coord.ledger if (l is not None and l == lp and coord.ledger is not None) else None,
                registry=coord.registry,
            )

        if args.v22:
            try:
                from omega.v22_os import V22CognitiveOS  # noqa: E402
                _run_legacy_mode(
                    "v22",
                    lambda d, l: V22CognitiveOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.run_belief_space_cycle(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, budget_units=args.budget_units, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {"valid": False, "v22": {"accepted": False, "error": f"v22_initialization_or_exec_failed:{exc}"}}
        elif args.v23:
            try:
                from omega.v23_os import V23CognitiveOS  # noqa: E402
                _run_legacy_mode(
                    "v23",
                    lambda d, l: V23CognitiveOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.run_governed_cognitive_cycle(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {"valid": False, "v23": {"accepted": False, "error": f"v23_initialization_or_exec_failed:{exc}"}}
        elif args.v30:
            try:
                from omega.v30_os import V30SovereignOS  # noqa: E402
                _run_legacy_mode(
                    "v30",
                    lambda d, l: V30SovereignOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.solve_grand_challenge(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {"valid": False, "v30": {"accepted": False, "error": f"v30_initialization_or_exec_failed:{exc}"}}
        elif args.v31:
            try:
                from omega.v31_os import V31ApexOS  # noqa: E402
                _run_legacy_mode(
                    "v31",
                    lambda d, l: V31ApexOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.orchestrate_apex_intelligence(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {"valid": False, "v31": {"accepted": False, "error": f"v31_initialization_or_exec_failed:{exc}"}}
        elif args.v32:
            try:
                from omega.v32_os import V32GrandOS  # noqa: E402
                _run_legacy_mode(
                    "v32",
                    lambda d, l: V32GrandOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.orchestrate_grand_os(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {"valid": False, "v32": {"accepted": False, "error": f"v32_initialization_or_exec_failed:{exc}"}}
        elif args.v33:
            try:
                from omega.v33_os import V33TranscendentOS  # noqa: E402
                _run_legacy_mode(
                    "v33",
                    lambda d, l: V33TranscendentOS(ctx=_mode_ctx(d, l)),
                    lambda s, tid: s.orchestrate_transcendent_os(
                        task_id=tid, objective=args.objective, complexity=args.complexity,
                        risk=args.risk, authorized=eff_auth, project_id=args.project_id,
                    ),
                )
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {
                    "valid": False,
                    "v33": {"accepted": False, "error": f"v33_initialization_or_exec_failed:{exc}", "is_authorization_grant": False},
                    "is_authorization_grant": False,
                }
        elif args.v40 or args.v39 or args.v38 or args.v37 or args.unified or args.v36 or args.v35 or args.v34:
            if not out.get("valid"):
                out["is_authorization_grant"] = False
                _print_coord(out)
                return 1
            mode_key = "v40" if (args.v40 or args.unified) else next(m for m in ("v39", "v38", "v37", "v36", "v35", "v34") if getattr(args, m))
            try:
                import importlib

                _dispatch_spec = {
                    "v40": ("omega.v40_os", "V40ApexOmniOS", "orchestrate_v40"),
                    "v39": ("omega.v39_os", "V39ApexTranscendentOS", "orchestrate_v39"),
                    "v38": ("omega.v38_os", "V38OmegaApexCognitiveOS", "orchestrate_v38"),
                    "v37": ("omega.v37_os", "V37SingularCognitiveOS", "orchestrate_v37"),
                    "v36": ("omega.v36_os", "V36ApexIntelligenceOS", "orchestrate_v36"),
                    "v35": ("omega.v35_os", "V35GrandCognitiveOS", "orchestrate_grand_v35"),
                    "v34": ("omega.v34_os", "V34UnifiedSovereignOS", "orchestrate_unified_v34"),
                }
                mod_name, cls_name, method_name = _dispatch_spec[mode_key]
                os_cls = getattr(importlib.import_module(mod_name), cls_name)
                db_path = explicit_db if explicit_db is not None else (cwd_path / ".apex-omega" / "state" / "v22_operational.db")
                is_reflex_cli = args.complexity == "simple" and args.risk in ("R0", "R1") and bool(eff_auth)
                if is_reflex_cli or (eff_auth and db_path.is_file()):
                    os_inst = os_cls(ctx=_mode_ctx(db_path, lp))
                    res_out = getattr(os_inst, method_name)(
                        task_id=out["task"]["task_id"],
                        objective=args.objective,
                        complexity=args.complexity,
                        risk=args.risk,
                        authorized=eff_auth,
                        project_id=args.project_id,
                    )
                else:
                    dry_os = os_cls(ctx=_mode_ctx(None, None))
                    res_out = getattr(dry_os, method_name)(
                        task_id=out["task"]["task_id"],
                        objective=args.objective,
                        complexity=args.complexity,
                        risk=args.risk,
                        authorized=eff_auth,
                        project_id=args.project_id,
                    )
                    if eff_auth and res_out.get("accepted"):
                        _record_accepted_receipt(
                            os_cls,
                            cwd_path=cwd_path,
                            db_path=db_path,
                            ledger_path=lp,
                            ctx=_mode_ctx(db_path, lp),
                            task_id=out["task"]["task_id"],
                            event_type=f"{mode_key}_plan_accepted",
                            payload={"accepted": True, "mode": mode_key, "is_authorization_grant": False},
                        )
                out[mode_key] = res_out
                out["is_authorization_grant"] = False
                if args.unified:
                    for compat_key in ("v39", "v38", "v37", "v36", "v35", "v34"):
                        out[compat_key] = res_out
                if not res_out.get("accepted"):
                    out["valid"] = False
            except (
                ImportError, sqlite3.Error, OSError, json.JSONDecodeError,
                ValueError, TypeError, KeyError, IndexError, AttributeError,
                ArithmeticError, RuntimeError,
            ) as exc:
                out = {
                    "valid": False,
                    "is_authorization_grant": False,
                    mode_key: {
                        "accepted": False,
                        "is_authorization_grant": False,
                        "error": f"{mode_key}_initialization_or_exec_failed:{exc}",
                    },
                }
        if out.get("valid") and not out.get("deduplicated"):
            tid = out["task"]["task_id"]
            if coord.persist_task(tid):
                out["deduplicated"] = True
                out["task"] = coord.tasks[tid].to_dict()
        _print_coord(out)
        return 0 if out.get("valid") else 1
    if args.cmd in ("v23-pause", "v23-resume", "v23-cancel", "v23-reconcile"):
        from omega.v22_persistence import V22OperationalStore  # noqa: E402
        from omega.v23_recovery import RecoveryManager  # noqa: E402
        db_path = Path(args.v22_db) if args.v22_db else (Path.cwd() / ".apex-omega" / "state" / "v22_operational.db")
        if not db_path.is_file():
            _print_coord({"valid": False, "error": f"missing_v23_db:{db_path}"})
            return 1
        store = V22OperationalStore(db_path)
        rec_mgr = RecoveryManager(store, coord.ledger)
        if args.cmd == "v23-pause":
            out_r = rec_mgr.pause_graph(graph_id=args.graph_id, project_id=args.project_id)
        elif args.cmd == "v23-resume":
            out_r = rec_mgr.recover_and_resume(
                graph_id=args.graph_id, project_id=args.project_id,
                worker_id=args.worker_id, current_step=args.current_step, reauthorized=args.reauthorize,
            )
        elif args.cmd == "v23-cancel":
            out_r = rec_mgr.cancel_graph(graph_id=args.graph_id, project_id=args.project_id)
        else:
            ok_rc, msg_rc = rec_mgr.reconcile_node(
                graph_id=args.graph_id, project_id=args.project_id, node_id=args.node_id,
                observed_completed=args.observed_completed, evidence_ref=args.evidence_ref,
            )
            out_r = {"valid": ok_rc, "detail": msg_rc}
        _print_coord(out_r)
        return 0 if out_r.get("valid") else 1
    if args.cmd == "delegate":
        out = coord.authorize_delegation(args.task_id, args.specialist)
        _print_coord(out)
        return 0 if out.get("authorized") else 1
    if args.cmd == "verify":
        out = coord.record_verification(
            args.task_id,
            passed=args.passed,
            scope=ExecutionScope(args.scope),
            checks_run=[c for c in args.checks.split(",") if c],
            execution_id=args.execution_id,
            reviewer_id=args.reviewer_id,
            artifact_ref=args.artifact_ref,
        )
        _print_coord(out)
        return 0 if out.get("valid") else 1
    if args.cmd == "stack-verify":
        out = coord.run_stack_verify(args.task_id, execute=args.execute, authorized=args.authorized)
        _print_coord(out)
        return 0 if out.get("valid") else 1
    if args.cmd == "settle":
        s_learn = _validate_opt_store_path(args.learn_db, "learn_db") if args.learn_db else None
        s_ml = _validate_opt_store_path(args.ml_db, "ml_db") if args.ml_db else None
        out = coord.settle_task(
            args.task_id,
            est_tokens=args.est_tokens,
            learn_db=str(s_learn) if s_learn else None,
            ml_db=str(s_ml) if s_ml else None,
        )
        _print_coord(out)
        return 0 if out.get("valid") else 1
    if args.cmd == "transition":
        out = coord.transition_task(args.task_id, TaskPhase(args.to))
        _print_coord(out)
        return 0 if out.get("valid") else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
