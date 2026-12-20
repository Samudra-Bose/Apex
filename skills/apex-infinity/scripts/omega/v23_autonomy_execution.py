"""V23 Stages 9-13: Decision Reconstruction, Governed Autonomy Envelopes & CPG-to-ExecutionDAG Compiler."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .contracts import DAGNode, ExecutionDAG
from .evidence_ledger import EvidenceLedger
from .strategy_fabric import CognitiveProcessGraph
from .v22_persistence import V22OperationalStore


# --- Stage 10: Decision Reconstruction Engine ---

class DecisionReconstructor:
    """Reconstructs why a decision was made & what beliefs held at the time using V22OperationalStore + EvidenceLedger."""

    def reconstruct(
        self,
        *,
        decision_id: str,
        project_id: str,
        store: V22OperationalStore,
        ledger: Optional[EvidenceLedger] = None,
    ) -> Dict[str, Any]:
        dec = store.get_decision_envelope(decision_id)
        if not dec:
            return {"found": False, "error": "unknown_decision_id"}
        created_at = dec["created_at"]
        facts_then = store.query_as_of(project_id=project_id, valid_at=created_at, tx_at=created_at)
        facts_now = store.query_as_of(project_id=project_id, valid_at=created_at)
        superseded_since = [
            f["fact_id"] for f in facts_then
            if all(n["fact_id"] != f["fact_id"] or n["version_seq"] != f["version_seq"] for n in facts_now)
        ]
        ev_ok = store.verify_decision_evidence(decision_id, ledger) if ledger else (True, "ledger_not_supplied")
        return {
            "found": True,
            "decision": dec,
            "beliefs_at_decision_time": facts_then,
            "beliefs_now_about_then": facts_now,
            "superseded_fact_ids": superseded_since,
            "evidence_verification": {"ok": ev_ok[0], "detail": ev_ok[1]},
        }


# --- Stage 11: Governed Autonomy Envelopes ---

class AutonomyLevel(str, Enum):
    LEVEL_A_RECOMMEND = "Level_A_Recommend"
    LEVEL_B_PREPARE = "Level_B_Prepare"
    LEVEL_C_BOUNDED_EXEC = "Level_C_Bounded"
    LEVEL_D_SUPERVISED = "Level_D_Supervised"


APPROVAL_REQUIRED_ACTIONS = frozenset({
    "irreversible_op", "production_change", "global_config_change",
    "external_publish", "permission_change", "live_install", "destructive_migration",
})


@dataclass(frozen=True)
class AutonomyEnvelope:
    envelope_id: str
    task_id: str
    level: AutonomyLevel
    allowed_capabilities: Tuple[str, ...]
    max_delegation_depth: int
    reversible_only: bool
    permitted_workspace: str
    expiry_step: int
    explicit_approval_grant: Optional[str] = None

    def cannot_self_expand(self, requested_caps: List[str], current_step: int) -> Tuple[bool, str]:
        if current_step > self.expiry_step:
            return False, "autonomy_envelope_expired"
        for cap in requested_caps:
            if cap not in self.allowed_capabilities:
                return False, f"capability_outside_autonomy_envelope:{cap}"
        return True, "envelope_scope_ok"


class AutonomyGovernor:
    """Validates proposed actions against policy-derived AutonomyEnvelope (never self-expands)."""

    def authorize_proposal(
        self,
        *,
        envelope: AutonomyEnvelope,
        capability_id: str,
        action_class: str,
        reversible: bool,
        workspace_path: str,
        current_step: int,
    ) -> Tuple[bool, str]:
        ok, msg = envelope.cannot_self_expand([capability_id], current_step)
        if not ok:
            return False, msg
        if envelope.level in (AutonomyLevel.LEVEL_A_RECOMMEND, AutonomyLevel.LEVEL_B_PREPARE):
            if action_class != "read_only_analysis":
                return False, f"execution_disallowed_at_{envelope.level.value}"
        if envelope.reversible_only and not reversible:
            return False, "irreversible_action_disallowed_by_envelope"
        if action_class in APPROVAL_REQUIRED_ACTIONS and envelope.explicit_approval_grant is not True:
            return False, f"explicit_approval_required_for:{action_class}"
        if not str(workspace_path).strip() or not str(envelope.permitted_workspace).strip():
            return False, "workspace_boundary_violation"
        try:
            perm_p = Path(envelope.permitted_workspace).resolve()
            ws_p = Path(workspace_path).resolve()
            if not ws_p.is_relative_to(perm_p):
                return False, "workspace_boundary_violation"
        except (OSError, RuntimeError, ValueError):
            return False, "workspace_boundary_violation"
        return True, "autonomy_envelope_satisfied"


# --- Stage 12: Cognitive-to-Execution Compilation ---

def compile_cpg_to_execution_dag(
    cpg: CognitiveProcessGraph,
    *,
    risk_class: str = "R1",
    envelope: Optional[AutonomyEnvelope] = None,
    current_step: int = 0,
    allow_bounded_loops: bool = False,
) -> Tuple[bool, Any]:
    """Compiles a validated CPG into a finite acyclic ExecutionDAG while preserving envelope limits."""
    ok, msg = cpg.validate(allow_bounded_loops=allow_bounded_loops)
    if not ok:
        return False, f"invalid_cpg:{msg}"

    if envelope is not None:
        if current_step > envelope.expiry_step:
            return False, "autonomy_envelope_expired_for_compile"
        if envelope.task_id != cpg.task_id:
            return False, "autonomy_envelope_task_mismatch"

    feedback_pairs = {(lp.feedback_src, lp.entry_node): lp for lp in cpg.loops.values()} if allow_bounded_loops else {}
    deps_by_node: Dict[str, List[str]] = {nid: [] for nid in cpg.nodes}
    for e in cpg.edges:
        if e.relation in ("depends_on", "requires", "triggers"):
            if (e.src, e.dst) in feedback_pairs:
                continue
            deps_by_node[e.dst].append(e.src)

    dag_nodes: List[DAGNode] = []
    # Unroll declared bounded loops finitely if present, otherwise 1:1 deterministic compile
    loop_entry_to_lp = {lp.entry_node: lp for lp in cpg.loops.values()} if allow_bounded_loops else {}
    for nid, n in cpg.nodes.items():
        if envelope is not None and n.required_capabilities:
            cap_ok, cap_msg = envelope.cannot_self_expand(list(n.required_capabilities), current_step)
            if not cap_ok:
                return False, f"compilation_permission_escalation_rejected:{cap_msg}"

        reqs = list(n.required_capabilities) or [n.kind]
        dag_nodes.append(
            DAGNode(
                node_id=nid,
                task_id=cpg.task_id,
                objective=f"[{envelope.envelope_id if envelope else 'no_env'}] {n.purpose}",
                dependencies=sorted(deps_by_node[nid]),
                required_capabilities=reqs,
                input_contract=n.input_contract,
                output_contract=n.output_contract,
                risk_class=risk_class,
                verification_requirements=[n.verification_required],
                recovery_strategy=f"revert_{nid}",
            )
        )
        if nid in loop_entry_to_lp:
            lp = loop_entry_to_lp[nid]
            prev_unroll = nid
            for it in range(2, lp.max_iterations + 1):
                uid = f"{nid}__iter{it}"
                dag_nodes.append(
                    DAGNode(
                        node_id=uid,
                        task_id=cpg.task_id,
                        objective=f"[{lp.loop_id}:iter={it}/{lp.max_iterations}] {n.purpose}",
                        dependencies=[prev_unroll],
                        required_capabilities=reqs,
                        input_contract=n.input_contract,
                        output_contract=n.output_contract,
                        risk_class=risk_class,
                        verification_requirements=[n.verification_required, f"exit:{lp.exit_condition}"],
                        recovery_strategy=f"revert_{uid}",
                    )
                )
                prev_unroll = uid

    dag = ExecutionDAG(plan_id=f"cpg_exec_{cpg.task_id}", task_id=cpg.task_id, nodes=dag_nodes)
    d_ok, d_msg = dag.validate()
    if not d_ok:
        return False, f"execution_dag_invalid:{d_msg}"
    return True, dag
