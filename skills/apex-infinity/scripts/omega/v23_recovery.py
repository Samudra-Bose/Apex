"""V23 OM-1 Workstream E: Crash Recovery, Lease Fencing, Reconciliation & Cancellation."""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple

from .evidence_ledger import EvidenceLedger
from .v22_persistence import V22OperationalStore, now_utc_iso


class RecoveryManager:
    """LOAD -> VERIFY -> RECONSTRUCT -> RECONCILE -> REAUTHORIZE -> RESUME."""

    def __init__(self, store: V22OperationalStore, ledger: Optional[EvidenceLedger] = None) -> None:
        self.store = store
        self.ledger = ledger

    def pause_graph(self, *, graph_id: str, project_id: str) -> Dict[str, Any]:
        snap = self.store.get_cpg_snapshot(graph_id, project_id=project_id)
        if not snap:
            return {"valid": False, "error": "unknown_graph_or_project"}
        rev = int(snap["graph_revision"])
        nodes = self.store.get_cpg_node_states(graph_id, rev)
        updates = [
            {"node_id": n["node_id"], "new_state": "WAITING_FOR_APPROVAL"}
            for n in nodes
            if n["state"] in ("PENDING", "READY", "RUNNING")
        ]
        paused = [
            nid
            for nid, ok_u, _ in self.store.batch_update_cpg_node_states(
                graph_id=graph_id,
                graph_revision=rev,
                updates=updates,
                force_admin=True,
            )
            if ok_u
        ]
        ckpt_id = f"ckpt_pause_{graph_id}_r{rev}_{len(paused)}_{uuid.uuid4().hex[:8]}"
        ok_cp, msg_cp = self.store.save_cpg_checkpoint(
            checkpoint_id=ckpt_id,
            graph_id=graph_id,
            graph_revision=rev,
            evidence_refs=["graph_paused"],
            revision=rev,
        )
        if not ok_cp:
            return {
                "valid": False,
                "error": f"pause_checkpoint_failed:{msg_cp}",
                "graph_id": graph_id,
                "revision": rev,
                "paused_nodes": paused,
            }
        return {
            "valid": True,
            "graph_id": graph_id,
            "revision": rev,
            "paused_nodes": paused,
            "checkpoint_id": ckpt_id,
        }

    def cancel_graph(self, *, graph_id: str, project_id: str) -> Dict[str, Any]:
        snap = self.store.get_cpg_snapshot(graph_id, project_id=project_id)
        if not snap:
            return {"valid": False, "error": "unknown_graph_or_project"}
        rev = int(snap["graph_revision"])
        nodes = self.store.get_cpg_node_states(graph_id, rev)
        already_completed: List[str] = []
        updates: List[Dict[str, Any]] = []
        for n in nodes:
            if n["state"] == "COMPLETED":
                already_completed.append(n["node_id"])
            elif n["state"] != "CANCELLED":
                updates.append({"node_id": n["node_id"], "new_state": "CANCELLED"})
        cancelled = [
            nid
            for nid, ok_u, _ in self.store.batch_update_cpg_node_states(
                graph_id=graph_id,
                graph_revision=rev,
                updates=updates,
                force_admin=True,
            )
            if ok_u
        ]
        if self.ledger:
            self.ledger.append(
                task_id=snap["task_id"],
                event_type="cpg_cancelled",
                plan_id=f"{graph_id}@r{rev}",
                payload={"cancelled": cancelled, "preserved_completed": already_completed},
            )
        return {
            "valid": True,
            "graph_id": graph_id,
            "cancelled_nodes": cancelled,
            "preserved_completed_nodes": already_completed,
        }

    def reconcile_node(
        self,
        *,
        graph_id: str,
        project_id: str,
        node_id: str,
        observed_completed: bool,
        evidence_ref: str,
    ) -> Tuple[bool, str]:
        snap = self.store.get_cpg_snapshot(graph_id, project_id=project_id)
        if not snap:
            return False, "unknown_graph_or_project"
        rev = int(snap["graph_revision"])
        nodes = self.store.get_cpg_node_states(graph_id, rev)
        target = next((n for n in nodes if n["node_id"] == node_id), None)
        if target is None:
            return False, "unknown_cpg_node"
        if target["state"] != "NEEDS_RECONCILIATION":
            return False, f"node_not_needing_reconciliation:{target['state']}"
        target_state = "COMPLETED" if observed_completed else "PENDING"
        return self.store.update_cpg_node_state(
            graph_id=graph_id,
            graph_revision=rev,
            node_id=node_id,
            new_state=target_state,
            output_evidence_ref=evidence_ref if observed_completed else None,
            error_detail=None if observed_completed else "reconciled_for_safe_retry",
            force_admin=True,
        )

    def recover_and_resume(
        self,
        *,
        graph_id: str,
        project_id: str,
        worker_id: str,
        current_step: int,
        reauthorized: bool = False,
        verify_only: bool = False,
        respect_active_leases: bool = False,
    ) -> Dict[str, Any]:
        # 1. LOAD
        snap = self.store.get_cpg_snapshot(graph_id, project_id=project_id)
        if not snap:
            return {"valid": False, "error": "unknown_graph_or_project"}
        rev = int(snap["graph_revision"])

        # 2. VERIFY (DB, ledger, checkpoint, envelope)
        st = self.store.schema_status()
        if not st["valid"]:
            return {"valid": False, "error": "db_integrity_failed"}
        ledger_entries: List[Dict[str, Any]] = []
        if self.ledger:
            lok, lmsg, ledger_entries = self.ledger.verify_and_get_task_chain(snap["task_id"])
            if not lok:
                return {"valid": False, "error": f"ledger_integrity_failed:{lmsg}"}
        ckpt = self.store.get_latest_cpg_checkpoint(graph_id, rev)
        if ckpt and not ckpt["integrity_valid"]:
            return {"valid": False, "error": "checkpoint_integrity_hash_mismatch"}

        env_id = snap.get("envelope_id")
        if env_id:
            eok, emsg = self.store.check_envelope_usable(
                envelope_id=env_id,
                project_id=project_id,
                current_step=current_step,
            )
            if not eok:
                return {"valid": False, "error": f"envelope_unusable:{emsg}"}

        # 3. REAUTHORIZE BEFORE MUTATING STATE (unless read-only verify_only)
        if not verify_only and not reauthorized:
            return {
                "valid": False,
                "error": "fresh_reauthorization_required_on_resume",
                "resumable_nodes": [],
            }

        # 4 & 5. RECONSTRUCT & RECONCILE interrupted RUNNING nodes
        nodes = self.store.get_cpg_node_states(graph_id, rev)
        confirmed_keys = {
            e.get("payload", {}).get("idempotency_key"): e.get("entry_hash", "")
            for e in ledger_entries
            if e.get("event_type") == "cpg_node_completed"
        }
        now_iso = now_utc_iso()

        reconciled_completed: List[str] = []
        needs_reconcile: List[str] = []
        resumable: List[str] = []
        active_leased: List[str] = []
        pending_updates: List[Dict[str, Any]] = []
        for n in nodes:
            if n["state"] == "RUNNING":
                cur_lease = str(n.get("worker_lease_id") or "")
                cur_exp = str(n.get("lease_expires_at") or "")
                is_other_active = bool(cur_lease and cur_exp and cur_exp > now_iso and cur_lease != worker_id)
                ikey = n["idempotency_key"]
                if ikey in confirmed_keys and confirmed_keys[ikey]:
                    if not verify_only:
                        pending_updates.append({
                            "node_id": n["node_id"],
                            "new_state": "COMPLETED",
                            "output_evidence_ref": confirmed_keys[ikey],
                        })
                    reconciled_completed.append(n["node_id"])
                elif respect_active_leases and is_other_active:
                    active_leased.append(n["node_id"])
                else:
                    if not verify_only:
                        pending_updates.append({
                            "node_id": n["node_id"],
                            "new_state": "NEEDS_RECONCILIATION",
                            "error_detail": "interrupted_in_running_unknown_outcome",
                        })
                    needs_reconcile.append(n["node_id"])
            elif n["state"] == "NEEDS_RECONCILIATION":
                needs_reconcile.append(n["node_id"])
            elif n["state"] in ("PENDING", "READY", "WAITING_FOR_APPROVAL"):
                resumable.append(n["node_id"])

        if not verify_only and pending_updates:
            self.store.batch_update_cpg_node_states(
                graph_id=graph_id,
                graph_revision=rev,
                updates=pending_updates,
                force_admin=True,
            )

        if needs_reconcile:
            return {
                "valid": False,
                "error": "nodes_require_reconciliation_before_resume",
                "needs_reconciliation": needs_reconcile,
                "reconciled_completed": reconciled_completed,
            }

        if verify_only:
            return {
                "valid": True,
                "mode": "reconcile_check_only",
                "reconciled_completed": reconciled_completed,
                "resumable_nodes": resumable,
                "active_leased_nodes": active_leased,
            }

        if active_leased and not resumable:
            return {
                "valid": False,
                "error": "active_leases_held_by_other_workers",
                "active_leased_nodes": active_leased,
                "reconciled_completed": reconciled_completed,
            }

        # 6. RESUME with leased fencing token on next resumable node
        acquired: List[Dict[str, Any]] = []
        for nid in resumable[:1]:
            lok, token_or_err = self.store.acquire_node_lease(
                graph_id=graph_id,
                graph_revision=rev,
                node_id=nid,
                worker_lease_id=worker_id,
            )
            if not lok:
                return {"valid": False, "error": f"lease_fencing_failed:{token_or_err}"}
            acquired.append({"node_id": nid, "fencing_token": token_or_err, "worker_id": worker_id})

        return {
            "valid": True,
            "resumed": True,
            "graph_id": graph_id,
            "revision": rev,
            "reconciled_completed": reconciled_completed,
            "acquired_leases": acquired,
            "active_leased_nodes": active_leased,
        }
