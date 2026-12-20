"""V22 OM-1 Stage 1: Transactional SQLite Persistence for Bitemporal Memory & DecisionEnvelope.

Enforces:
- WAL mode, foreign_keys=ON, busy_timeout=5000, 0700/0600 permissions
- Schema versioning & reversible migration table
- True bitemporal dimensions (valid_from/valid_to and tx_from/tx_to in UTC ISO-8601)
- Non-destructive transaction-time supersession & valid-time closure
- DB-level CHECK(is_authorization_grant = 0) on DecisionEnvelope
- EvidenceLedger reference integrity verification without payload duplication
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from apex_common import (
    closing_conn,
    closing_ro,
    connect_rw,
    ensure_private_dir,
    ensure_private_file,
    has_sensitive_os_path_or_secret,
    has_table,
    is_sensitive_workspace_cwd,
    loads_strict_json,
    stamp_store_schema_meta,
)
from .belief_control import DecisionEnvelope
from .evidence_ledger import EvidenceLedger


SCHEMA_VERSION = "3.0"
_USER_VERSION = 300
ENVELOPE_STATES = frozenset({"DRAFT", "VALIDATED", "ACTIVE", "SUSPENDED", "EXPIRED", "REVOKED", "COMPLETED"})
ENVELOPE_TRANSITIONS: Dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"VALIDATED", "REVOKED", "EXPIRED"}),
    "VALIDATED": frozenset({"ACTIVE", "SUSPENDED", "REVOKED", "EXPIRED"}),
    "ACTIVE": frozenset({"SUSPENDED", "COMPLETED", "REVOKED", "EXPIRED"}),
    "SUSPENDED": frozenset({"ACTIVE", "REVOKED", "EXPIRED"}),
    "EXPIRED": frozenset(),
    "REVOKED": frozenset(),
    "COMPLETED": frozenset(),
}
CPG_NODE_STATES = frozenset({
    "PENDING", "READY", "RUNNING", "WAITING_FOR_INPUT", "WAITING_FOR_APPROVAL",
    "COMPLETED", "FAILED", "CANCELLED", "SKIPPED", "NEEDS_RECONCILIATION",
})
MAX_UTC = "9999-12-31T23:59:59+00:00"
MIN_UTC = "0001-01-01T00:00:00+00:00"


def now_utc_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


def normalize_utc_iso(val: str | int) -> str:
    if isinstance(val, bool):
        raise ValueError("bool_not_allowed_for_utc_iso")
    if isinstance(val, int):
        # Deterministic synthetic epoch mapping for integer-step callers
        dt = datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=val)
        return dt.isoformat(timespec="microseconds")
    dt = datetime.datetime.fromisoformat(val)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).isoformat(timespec="microseconds")


_ALLOWED_V22_ROLLBACK_SQL: Dict[str, str] = {
    "DROP TABLE IF EXISTS cpg_checkpoints": "DROP TABLE IF EXISTS cpg_checkpoints",
    "DROP TABLE IF EXISTS cpg_node_states": "DROP TABLE IF EXISTS cpg_node_states",
    "DROP TABLE IF EXISTS cpg_snapshots": "DROP TABLE IF EXISTS cpg_snapshots",
    "DROP TABLE IF EXISTS autonomy_envelopes": "DROP TABLE IF EXISTS autonomy_envelopes",
    "DROP TABLE IF EXISTS clof_policy_evaluations": "DROP TABLE IF EXISTS clof_policy_evaluations",
    "DROP TABLE IF EXISTS clof_skill_templates": "DROP TABLE IF EXISTS clof_skill_templates",
    "DROP TABLE IF EXISTS clof_traces": "DROP TABLE IF EXISTS clof_traces",
    "DROP TABLE IF EXISTS decision_envelopes": "DROP TABLE IF EXISTS decision_envelopes",
    "DROP TABLE IF EXISTS bitemporal_facts": "DROP TABLE IF EXISTS bitemporal_facts",
}

_CPG_SNAPSHOT_SQL: Dict[Tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM cpg_snapshots WHERE graph_id = ? ORDER BY graph_revision DESC LIMIT 1",
    (True, False): "SELECT * FROM cpg_snapshots WHERE graph_id = ? AND project_id = ? ORDER BY graph_revision DESC LIMIT 1",
    (False, True): "SELECT * FROM cpg_snapshots WHERE graph_id = ? AND graph_revision = ?",
    (True, True): "SELECT * FROM cpg_snapshots WHERE graph_id = ? AND project_id = ? AND graph_revision = ?",
}


class LazyStoreHolderMixin:
    """Shared lazy store provider property/setter mixin preventing duplicate store wrappers."""

    _store: Optional["V22OperationalStore"]
    _store_provider: Any

    @property
    def store(self) -> Optional["V22OperationalStore"]:
        if self._store is None and self._store_provider is not None:
            self._store = self._store_provider()
        return self._store

    @store.setter
    def store(self, value: Optional["V22OperationalStore"]) -> None:
        self._store = value


class V22OperationalStore:
    """SQLite-backed transactional repository for Bitemporal Facts and DecisionEnvelopes."""

    def __init__(self, db_path: str | Path, *, read_only: bool = False) -> None:
        self.db_path = Path(db_path)
        self.read_only = bool(read_only)
        if not self.read_only:
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            raise sqlite3.OperationalError("V22OperationalStore opened read_only")
        return connect_rw(self.db_path, "", foreign_keys=True)

    def _is_schema_current_fast(self) -> bool:
        if not self.db_path.is_file():
            return False
        with closing_ro(self.db_path) as conn:
            if conn is None:
                return False
            row = conn.execute("PRAGMA user_version").fetchone()
            if not row or int(row[0]) < _USER_VERSION:
                return False
            idx_row = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_cpg_ckpt_lookup'"
            ).fetchone()
            if idx_row is None:
                return False
            sup_row = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_bitemp_sup'"
            ).fetchone()
            return sup_row is not None

    def _init_db(self) -> None:
        if self._is_schema_current_fast():
            return
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS v22_schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at TEXT NOT NULL,
                        description TEXT NOT NULL,
                        rollback_sql TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bitemporal_facts (
                        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        fact_id TEXT NOT NULL,
                        version_seq INTEGER NOT NULL,
                        project_id TEXT NOT NULL,
                        entity TEXT NOT NULL,
                        predicate TEXT NOT NULL,
                        claim_value TEXT NOT NULL,
                        valid_from TEXT NOT NULL,
                        valid_to TEXT NOT NULL,
                        tx_from TEXT NOT NULL,
                        tx_to TEXT NOT NULL,
                        evidence_refs_json TEXT NOT NULL,
                        confidence REAL,
                        supersedes_fact_id TEXT,
                        idempotency_key TEXT UNIQUE,
                        schema_version TEXT NOT NULL,
                        UNIQUE(fact_id, version_seq)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE INDEX IF NOT EXISTS idx_bitemp_lookup
                    ON bitemporal_facts(project_id, valid_from, valid_to, tx_from, tx_to)
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS decision_envelopes (
                        decision_id TEXT PRIMARY KEY,
                        task_id TEXT NOT NULL,
                        belief_revision INTEGER NOT NULL,
                        candidates_json TEXT NOT NULL,
                        selected_action TEXT,
                        evidence_refs_json TEXT NOT NULL,
                        assumptions_json TEXT NOT NULL,
                        predicted_outcomes_json TEXT NOT NULL,
                        risk_score REAL NOT NULL,
                        cost_score REAL NOT NULL,
                        rationale TEXT NOT NULL,
                        verification_required TEXT NOT NULL,
                        authorization_ref TEXT,
                        is_authorization_grant INTEGER NOT NULL CHECK(is_authorization_grant = 0),
                        created_at TEXT NOT NULL,
                        status TEXT NOT NULL,
                        supersedes_decision_id TEXT,
                        idempotency_key TEXT UNIQUE,
                        schema_version TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS autonomy_envelopes (
                        envelope_id TEXT PRIMARY KEY,
                        task_id TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        parent_envelope_id TEXT,
                        autonomy_level TEXT NOT NULL,
                        allowed_capabilities_json TEXT NOT NULL,
                        max_delegation_depth INTEGER NOT NULL,
                        reversible_only INTEGER NOT NULL,
                        permitted_workspace TEXT NOT NULL,
                        policy_version TEXT NOT NULL,
                        lifecycle_state TEXT NOT NULL,
                        revision INTEGER NOT NULL,
                        expires_at_step INTEGER NOT NULL,
                        explicit_approval_grant TEXT,
                        is_authorization_grant INTEGER NOT NULL CHECK(is_authorization_grant = 0),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cpg_snapshots (
                        graph_id TEXT NOT NULL,
                        graph_revision INTEGER NOT NULL,
                        task_id TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        strategy_id TEXT NOT NULL,
                        goal_ids_json TEXT NOT NULL,
                        nodes_json TEXT NOT NULL,
                        edges_json TEXT NOT NULL,
                        loops_json TEXT NOT NULL,
                        parent_revision INTEGER,
                        revision_reason TEXT NOT NULL,
                        envelope_id TEXT,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (graph_id, graph_revision)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cpg_node_states (
                        graph_id TEXT NOT NULL,
                        graph_revision INTEGER NOT NULL,
                        node_id TEXT NOT NULL,
                        state TEXT NOT NULL,
                        attempt INTEGER NOT NULL DEFAULT 0,
                        idempotency_key TEXT NOT NULL,
                        worker_lease_id TEXT,
                        lease_expires_at TEXT,
                        fencing_token INTEGER NOT NULL DEFAULT 0,
                        output_evidence_ref TEXT,
                        error_detail TEXT,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (graph_id, graph_revision, node_id),
                        FOREIGN KEY (graph_id, graph_revision) REFERENCES cpg_snapshots(graph_id, graph_revision) ON DELETE CASCADE
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cpg_checkpoints (
                        checkpoint_id TEXT PRIMARY KEY,
                        graph_id TEXT NOT NULL,
                        graph_revision INTEGER NOT NULL,
                        completed_nodes_json TEXT NOT NULL,
                        pending_nodes_json TEXT NOT NULL,
                        failed_nodes_json TEXT NOT NULL,
                        evidence_refs_json TEXT NOT NULL,
                        revision INTEGER NOT NULL,
                        integrity_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (graph_id, graph_revision) REFERENCES cpg_snapshots(graph_id, graph_revision) ON DELETE CASCADE
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO v22_schema_migrations(version, applied_at, description, rollback_sql)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "1.0",
                        now_utc_iso(),
                        "Initial bitemporal_facts and decision_envelopes schema",
                        "DROP TABLE IF EXISTS decision_envelopes; DROP TABLE IF EXISTS bitemporal_facts;",
                    ),
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS clof_traces (
                        run_id TEXT PRIMARY KEY,
                        task_id TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        strategy_id TEXT NOT NULL,
                        graph_id TEXT NOT NULL,
                        graph_revision INTEGER NOT NULL,
                        trace_json TEXT NOT NULL,
                        outcome_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS clof_skill_templates (
                        template_id TEXT NOT NULL,
                        version TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        task_class TEXT NOT NULL,
                        lifecycle_state TEXT NOT NULL,
                        template_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (template_id, version)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS clof_policy_evaluations (
                        eval_id TEXT PRIMARY KEY,
                        policy_id TEXT NOT NULL,
                        policy_version TEXT NOT NULL,
                        project_id TEXT NOT NULL,
                        promotion_state TEXT NOT NULL,
                        eval_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_bitemp_ent_ver ON bitemporal_facts(project_id, entity, version_seq DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_bitemp_sup ON bitemporal_facts(fact_id, project_id, tx_to, version_seq DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_cpg_ckpt_lookup ON cpg_checkpoints(graph_id, graph_revision, revision DESC, created_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_clof_traces_task_created ON clof_traces(task_id, created_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_dec_env_task_created ON decision_envelopes(task_id, created_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_aut_env_proj_state ON autonomy_envelopes(project_id, lifecycle_state)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_clof_skills_proj_state ON clof_skill_templates(project_id, lifecycle_state, updated_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_clof_skills_class_state ON clof_skill_templates(task_class, lifecycle_state, updated_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_clof_policy_pol_proj ON clof_policy_evaluations(policy_id, project_id, created_at DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_clof_policy_proj_state ON clof_policy_evaluations(project_id, promotion_state, created_at DESC)")
                conn.execute(
                    """
                    INSERT OR IGNORE INTO v22_schema_migrations(version, applied_at, description, rollback_sql)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "2.0",
                        now_utc_iso(),
                        "Additive V23 OM-1 autonomy_envelopes, cpg_snapshots, cpg_node_states & cpg_checkpoints",
                        "DROP TABLE IF EXISTS cpg_checkpoints; DROP TABLE IF EXISTS cpg_node_states; DROP TABLE IF EXISTS cpg_snapshots; DROP TABLE IF EXISTS autonomy_envelopes;",
                    ),
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO v22_schema_migrations(version, applied_at, description, rollback_sql)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "3.0",
                        now_utc_iso(),
                        "Additive V24 CLOF clof_traces, clof_skill_templates & clof_policy_evaluations",
                        "DROP TABLE IF EXISTS clof_policy_evaluations; DROP TABLE IF EXISTS clof_skill_templates; DROP TABLE IF EXISTS clof_traces;",
                    ),
                )
                stamp_store_schema_meta(conn, "v22_operational")
                conn.execute("PRAGMA user_version = 300")
                conn.execute("COMMIT")
                ensure_private_dir(self.db_path.parent)
                for sidecar in (self.db_path, Path(f"{self.db_path}-wal"), Path(f"{self.db_path}-shm")):
                    ensure_private_file(sidecar)
            except (sqlite3.Error, OSError):
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def schema_status(self) -> Dict[str, Any]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "v22_schema_migrations"):
                return {
                    "schema_version": SCHEMA_VERSION,
                    "migrations": [],
                    "integrity_check": "missing_db" if conn is None else "missing_schema",
                    "valid": False,
                }
            rows = conn.execute("SELECT version, applied_at, description FROM v22_schema_migrations ORDER BY version").fetchall()
            chk = conn.execute("PRAGMA integrity_check").fetchone()[0]
            return {
                "schema_version": SCHEMA_VERSION,
                "migrations": [dict(r) for r in rows],
                "integrity_check": chk,
                "valid": chk == "ok" and any(r["version"] == SCHEMA_VERSION for r in rows),
            }

    def rollback_schema_for_test(self) -> Tuple[bool, str]:
        """Execute recorded rollback DDL on candidate-owned test DB only (reverse migration order)."""
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                rows = conn.execute(
                    "SELECT version, rollback_sql FROM v22_schema_migrations ORDER BY version DESC"
                ).fetchall()
                if not rows:
                    return False, "missing_migration_record"
                conn.execute("BEGIN IMMEDIATE")
                for row in rows:
                    for stmt in row["rollback_sql"].split(";"):
                        s = stmt.strip()
                        if s:
                            if s not in _ALLOWED_V22_ROLLBACK_SQL:
                                raise ValueError(f"disallowed_rollback_sql:{s!r}")
                            conn.execute(_ALLOWED_V22_ROLLBACK_SQL[s])
                conn.execute("DELETE FROM v22_schema_migrations")
                conn.execute("PRAGMA user_version = 0")
                conn.execute("COMMIT")
                return True, "rolled_back"
            except (sqlite3.Error, ValueError):
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    # --- Bitemporal Operations ---

    def insert_fact(
        self,
        *,
        fact_id: str,
        project_id: str,
        entity: str,
        predicate: str,
        claim_value: str,
        valid_from: str | int,
        valid_to: str | int = MAX_UTC,
        evidence_refs: Optional[List[str]] = None,
        confidence: Optional[float] = None,
        tx_from: Optional[str | int] = None,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((fact_id, project_id, entity, predicate, claim_value, evidence_refs, idempotency_key)):
            return False, "secret_or_sensitive_path_rejected"
        vf = normalize_utc_iso(valid_from)
        vt = normalize_utc_iso(valid_to) if valid_to != MAX_UTC else MAX_UTC
        if vf > vt:
            return False, "invalid_valid_interval:valid_from>valid_to"
        tf = normalize_utc_iso(tx_from) if tx_from is not None else now_utc_iso()
        ev_json = json.dumps(list(evidence_refs or []), separators=(",", ":"), allow_nan=False)

        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                if idempotency_key:
                    existing_idem = conn.execute(
                        "SELECT fact_id FROM bitemporal_facts WHERE idempotency_key = ?",
                        (idempotency_key,),
                    ).fetchone()
                    if existing_idem:
                        conn.execute("COMMIT")
                        return True, "idempotent_duplicate_fact"
                existing_id = conn.execute(
                    "SELECT fact_id FROM bitemporal_facts WHERE fact_id = ?",
                    (fact_id,),
                ).fetchone()
                if existing_id:
                    conn.execute("ROLLBACK")
                    return False, f"duplicate_fact_id:{fact_id}"
                conn.execute(
                    """
                    INSERT INTO bitemporal_facts(
                        fact_id, version_seq, project_id, entity, predicate, claim_value,
                        valid_from, valid_to, tx_from, tx_to, evidence_refs_json,
                        confidence, supersedes_fact_id, idempotency_key, schema_version
                    ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (fact_id, project_id, entity, predicate, claim_value, vf, vt, tf, MAX_UTC, ev_json, confidence, idempotency_key, SCHEMA_VERSION),
                )
                conn.execute("COMMIT")
                return True, "fact_inserted"
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def supersede_fact(
        self,
        *,
        fact_id: str,
        project_id: str,
        new_claim_value: str,
        new_valid_from: Optional[str | int] = None,
        new_valid_to: Optional[str | int] = None,
        evidence_refs: Optional[List[str]] = None,
        confidence: Optional[float] = None,
        tx_time: Optional[str | int] = None,
    ) -> Tuple[bool, str]:
        """Non-destructive transaction-time correction / valid-time update."""
        if has_sensitive_os_path_or_secret((fact_id, project_id, new_claim_value, evidence_refs)):
            return False, "secret_or_sensitive_path_rejected"
        t_now = normalize_utc_iso(tx_time) if tx_time is not None else now_utc_iso()
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                cur = conn.execute(
                    """
                    SELECT * FROM bitemporal_facts
                    WHERE fact_id = ? AND project_id = ? AND tx_to = ?
                    ORDER BY version_seq DESC LIMIT 1
                    """,
                    (fact_id, project_id, MAX_UTC),
                ).fetchone()
                if not cur:
                    conn.execute("ROLLBACK")
                    return False, "active_fact_not_found_in_project"
                vf = normalize_utc_iso(new_valid_from) if new_valid_from is not None else cur["valid_from"]
                vt = (normalize_utc_iso(new_valid_to) if new_valid_to != MAX_UTC else MAX_UTC) if new_valid_to is not None else cur["valid_to"]
                if vf > vt:
                    conn.execute("ROLLBACK")
                    return False, "invalid_valid_interval:valid_from>valid_to"

                conn.execute("UPDATE bitemporal_facts SET tx_to = ? WHERE row_id = ?", (t_now, cur["row_id"]))
                ev_json = json.dumps(
                    list(evidence_refs if evidence_refs is not None else loads_strict_json(cur["evidence_refs_json"])),
                    separators=(",", ":"),
                    allow_nan=False,
                )
                conn.execute(
                    """
                    INSERT INTO bitemporal_facts(
                        fact_id, version_seq, project_id, entity, predicate, claim_value,
                        valid_from, valid_to, tx_from, tx_to, evidence_refs_json,
                        confidence, supersedes_fact_id, idempotency_key, schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                    """,
                    (
                        fact_id,
                        cur["version_seq"] + 1,
                        project_id,
                        cur["entity"],
                        cur["predicate"],
                        new_claim_value,
                        vf,
                        vt,
                        t_now,
                        MAX_UTC,
                        ev_json,
                        confidence if confidence is not None else cur["confidence"],
                        f"{fact_id}@v{cur['version_seq']}",
                        SCHEMA_VERSION,
                    ),
                )
                conn.execute("COMMIT")
                return True, "fact_superseded"
            except (sqlite3.Error, ValueError, TypeError, json.JSONDecodeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def query_as_of(
        self,
        *,
        project_id: str,
        valid_at: str | int,
        tx_at: Optional[str | int] = None,
    ) -> List[Dict[str, Any]]:
        va = normalize_utc_iso(valid_at)
        ta = normalize_utc_iso(tx_at) if tx_at is not None else now_utc_iso()
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "bitemporal_facts"):
                return []
            rows = conn.execute(
                """
                SELECT fact_id, version_seq, project_id, entity, predicate, claim_value,
                       valid_from, valid_to, tx_from, tx_to, evidence_refs_json, confidence, supersedes_fact_id
                FROM bitemporal_facts
                WHERE project_id = ?
                  AND valid_from <= ? AND ? <= valid_to
                  AND tx_from <= ? AND ? < tx_to
                ORDER BY fact_id, version_seq
                """,
                (project_id, va, va, ta, ta),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            try:
                for r in rows:
                    d = dict(r)
                    d["evidence_refs"] = loads_strict_json(d.pop("evidence_refs_json"))
                    out.append(d)
            except (ValueError, TypeError) as exc:
                raise sqlite3.DatabaseError(f"corrupt_fact_json:{exc}") from exc
            return out

    # --- DecisionEnvelope Persistence ---

    def save_decision_envelope(
        self,
        env: DecisionEnvelope,
        *,
        evidence_refs: Optional[List[str]] = None,
        predicted_outcomes: Optional[Dict[str, Any]] = None,
        rationale: str = "",
        verification_required: str = "independent_check",
        authorization_ref: Optional[str] = None,
        status: str = "recorded",
        supersedes_decision_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if env.is_authorization_grant:
            return False, "decision_envelope_cannot_be_authorization_grant"
        if has_sensitive_os_path_or_secret(
            (
                env.decision_id,
                env.task_id,
                env.selected_action,
                env.feasible_actions,
                env.assumptions,
                env.rejected_actions,
                env.reevaluation_conditions,
                evidence_refs,
                predicted_outcomes,
                rationale,
                verification_required,
                authorization_ref,
                status,
                supersedes_decision_id,
                idempotency_key,
            )
        ):
            return False, "secret_or_sensitive_path_rejected"
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                if idempotency_key:
                    existing = conn.execute(
                        "SELECT decision_id FROM decision_envelopes WHERE idempotency_key = ?",
                        (idempotency_key,),
                    ).fetchone()
                    if existing:
                        conn.execute("COMMIT")
                        return True, "idempotent_duplicate_decision"
                dup = conn.execute(
                    "SELECT decision_id FROM decision_envelopes WHERE decision_id = ?",
                    (env.decision_id,),
                ).fetchone()
                if dup:
                    conn.execute("ROLLBACK")
                    return False, f"duplicate_decision_id:{env.decision_id}"
                conn.execute(
                    """
                    INSERT INTO decision_envelopes(
                        decision_id, task_id, belief_revision, candidates_json, selected_action,
                        evidence_refs_json, assumptions_json, predicted_outcomes_json,
                        risk_score, cost_score, rationale, verification_required, authorization_ref,
                        is_authorization_grant, created_at, status, supersedes_decision_id,
                        idempotency_key, schema_version
                    ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        env.decision_id,
                        env.task_id,
                        json.dumps(env.feasible_actions, separators=(",", ":"), allow_nan=False),
                        env.selected_action,
                        json.dumps(list(evidence_refs or []), separators=(",", ":"), allow_nan=False),
                        json.dumps(env.assumptions, separators=(",", ":"), allow_nan=False),
                        json.dumps(predicted_outcomes or {}, separators=(",", ":"), allow_nan=False),
                        env.risk_score,
                        env.cost_score,
                        rationale or f"BSSCE utility={env.expected_utility}",
                        verification_required,
                        authorization_ref,
                        now_utc_iso(),
                        status,
                        supersedes_decision_id,
                        idempotency_key,
                        SCHEMA_VERSION,
                    ),
                )
                conn.execute("COMMIT")
                return True, "decision_envelope_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def get_decision_envelope(self, decision_id: str) -> Optional[Dict[str, Any]]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "decision_envelopes"):
                return None
            row = conn.execute("SELECT * FROM decision_envelopes WHERE decision_id = ?", (decision_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["feasible_actions"] = loads_strict_json(d.pop("candidates_json"))
                d["evidence_refs"] = loads_strict_json(d.pop("evidence_refs_json"))
                d["assumptions"] = loads_strict_json(d.pop("assumptions_json"))
                d["predicted_outcomes"] = loads_strict_json(d.pop("predicted_outcomes_json"))
            except (ValueError, TypeError) as exc:
                raise sqlite3.DatabaseError(f"corrupt_decision_envelope_json:{exc}") from exc
            d["is_authorization_grant"] = bool(d["is_authorization_grant"])
            return d

    def verify_decision_evidence(self, decision_id: str, ledger: EvidenceLedger) -> Tuple[bool, str]:
        rec = self.get_decision_envelope(decision_id)
        if not rec:
            return False, "unknown_decision_id"
        if not rec["evidence_refs"]:
            return False, "missing_required_evidence_refs"
        ok, msg, chain = ledger.verify_and_get_task_chain(rec["task_id"])
        if not ok:
            return False, f"ledger_integrity_failed:{msg}"
        known: set[str] = set()
        for entry in chain:
            eh = entry.get("entry_hash")
            if eh:
                known.add(eh)
            ar = entry.get("artifact_ref")
            if ar:
                known.add(ar)
        missing = [ref for ref in rec["evidence_refs"] if ref not in known]
        if missing:
            return False, f"missing_evidence_in_ledger:{','.join(missing)}"
        return True, "evidence_refs_verified"

    # --- V23 OM-1 Workstream B: Persistent AutonomyEnvelope Lifecycle ---

    def save_autonomy_envelope(
        self,
        *,
        envelope_id: str,
        task_id: str,
        project_id: str,
        autonomy_level: str,
        allowed_capabilities: List[str],
        max_delegation_depth: int,
        reversible_only: bool,
        permitted_workspace: str,
        expires_at_step: int,
        policy_version: str = "7.0",
        parent_envelope_id: Optional[str] = None,
        explicit_approval_grant: Optional[str] = None,
        lifecycle_state: str = "DRAFT",
    ) -> Tuple[bool, str]:
        if lifecycle_state not in ENVELOPE_STATES:
            return False, f"invalid_envelope_state:{lifecycle_state}"
        if max_delegation_depth < 0:
            return False, "negative_delegation_depth"
        if has_sensitive_os_path_or_secret(
            (
                envelope_id,
                task_id,
                project_id,
                autonomy_level,
                allowed_capabilities,
                permitted_workspace,
                policy_version,
                parent_envelope_id,
                explicit_approval_grant,
                lifecycle_state,
            )
        ) or is_sensitive_workspace_cwd(permitted_workspace):
            return False, "secret_or_sensitive_path_rejected"
        now_iso = now_utc_iso()
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute(
                    "SELECT envelope_id FROM autonomy_envelopes WHERE envelope_id = ?",
                    (envelope_id,),
                ).fetchone()
                if existing:
                    conn.execute("ROLLBACK")
                    return False, f"duplicate_envelope_id:{envelope_id}"
                conn.execute(
                    """
                    INSERT INTO autonomy_envelopes(
                        envelope_id, task_id, project_id, parent_envelope_id, autonomy_level,
                        allowed_capabilities_json, max_delegation_depth, reversible_only,
                        permitted_workspace, policy_version, lifecycle_state, revision,
                        expires_at_step, explicit_approval_grant, is_authorization_grant,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 0, ?, ?)
                    """,
                    (
                        envelope_id, task_id, project_id, parent_envelope_id, autonomy_level,
                        json.dumps(list(allowed_capabilities), separators=(",", ":"), allow_nan=False),
                        max_delegation_depth, 1 if reversible_only else 0, permitted_workspace,
                        policy_version, lifecycle_state, expires_at_step, explicit_approval_grant,
                        now_iso, now_iso,
                    ),
                )
                conn.execute("COMMIT")
                return True, "autonomy_envelope_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def get_autonomy_envelope(self, envelope_id: str, project_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "autonomy_envelopes"):
                return None
            if project_id is not None:
                row = conn.execute(
                    "SELECT * FROM autonomy_envelopes WHERE envelope_id = ? AND project_id = ?",
                    (envelope_id, project_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM autonomy_envelopes WHERE envelope_id = ?",
                    (envelope_id,),
                ).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["allowed_capabilities"] = loads_strict_json(d.pop("allowed_capabilities_json"))
            except (ValueError, TypeError) as exc:
                raise sqlite3.DatabaseError(f"corrupt_autonomy_envelope_json:{exc}") from exc
            d["reversible_only"] = bool(d["reversible_only"])
            d["is_authorization_grant"] = bool(d["is_authorization_grant"])
            return d

    def transition_autonomy_envelope(
        self,
        *,
        envelope_id: str,
        project_id: str,
        new_state: str,
        expected_revision: int,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((envelope_id, project_id, new_state)):
            return False, "secret_or_sensitive_path_rejected"
        if new_state not in ENVELOPE_STATES:
            return False, f"invalid_envelope_state:{new_state}"
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT lifecycle_state, revision FROM autonomy_envelopes WHERE envelope_id = ? AND project_id = ?",
                    (envelope_id, project_id),
                ).fetchone()
                if not row:
                    conn.execute("ROLLBACK")
                    return False, "unknown_envelope_in_project"
                cur_state, cur_rev = row["lifecycle_state"], int(row["revision"])
                if cur_rev != expected_revision:
                    conn.execute("ROLLBACK")
                    return False, f"cas_revision_conflict:expected={expected_revision},actual={cur_rev}"
                if new_state not in ENVELOPE_TRANSITIONS.get(cur_state, frozenset()):
                    conn.execute("ROLLBACK")
                    return False, f"invalid_envelope_transition:{cur_state}->{new_state}"
                cur = conn.execute(
                    """
                    UPDATE autonomy_envelopes
                    SET lifecycle_state = ?, revision = revision + 1, updated_at = ?
                    WHERE envelope_id = ? AND project_id = ? AND revision = ?
                    """,
                    (new_state, now_utc_iso(), envelope_id, project_id, expected_revision),
                )
                if cur.rowcount != 1:
                    conn.execute("ROLLBACK")
                    return False, "concurrent_modification_conflict"
                conn.execute("COMMIT")
                return True, f"envelope_transitioned:{new_state}"
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def check_envelope_usable(
        self,
        *,
        envelope_id: str,
        project_id: str,
        current_step: int,
        expected_policy_version: str = "7.0",
    ) -> Tuple[bool, str]:
        env = self.get_autonomy_envelope(envelope_id, project_id=project_id)
        if not env:
            return False, "unknown_envelope_or_project_mismatch"
        if env["lifecycle_state"] != "ACTIVE":
            return False, f"envelope_not_active:{env['lifecycle_state']}"
        if current_step > int(env["expires_at_step"]):
            return False, "envelope_expired"
        if env["policy_version"] != expected_policy_version:
            return False, f"policy_version_mismatch:{env['policy_version']}!={expected_policy_version}"
        return True, "envelope_usable"

    # --- V23 OM-1 Workstream C: Persistent CPG Snapshots, Node States & Checkpoints ---

    def save_cpg_snapshot(
        self,
        *,
        graph_id: str,
        graph_revision: int,
        task_id: str,
        project_id: str,
        strategy_id: str,
        goal_ids: List[str],
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        loops: Optional[List[Dict[str, Any]]] = None,
        parent_revision: Optional[int] = None,
        revision_reason: str = "initial_synthesis",
        envelope_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret(
            (graph_id, task_id, project_id, strategy_id, goal_ids, nodes, edges, loops, revision_reason, envelope_id)
        ):
            return False, "secret_or_sensitive_path_rejected"
        now_iso = now_utc_iso()
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                exists = conn.execute(
                    "SELECT graph_id FROM cpg_snapshots WHERE graph_id = ? AND graph_revision = ?",
                    (graph_id, graph_revision),
                ).fetchone()
                if exists:
                    conn.execute("ROLLBACK")
                    return False, f"immutable_graph_revision_exists:{graph_id}@{graph_revision}"
                conn.execute(
                    """
                    INSERT INTO cpg_snapshots(
                        graph_id, graph_revision, task_id, project_id, strategy_id,
                        goal_ids_json, nodes_json, edges_json, loops_json,
                        parent_revision, revision_reason, envelope_id, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        graph_id, graph_revision, task_id, project_id, strategy_id,
                        json.dumps(list(goal_ids), separators=(",", ":"), allow_nan=False),
                        json.dumps(list(nodes), separators=(",", ":"), allow_nan=False),
                        json.dumps(list(edges), separators=(",", ":"), allow_nan=False),
                        json.dumps(list(loops or []), separators=(",", ":"), allow_nan=False),
                        parent_revision, revision_reason, envelope_id, now_iso,
                    ),
                )
                node_rows = []
                for n in nodes:
                    nid = str(n["node_id"])
                    node_rows.append(
                        (graph_id, graph_revision, nid, f"{task_id}:{graph_id}:rev{graph_revision}:{nid}", now_iso)
                    )
                if node_rows:
                    conn.executemany(
                        """
                        INSERT INTO cpg_node_states(
                            graph_id, graph_revision, node_id, state, attempt,
                            idempotency_key, worker_lease_id, lease_expires_at,
                            fencing_token, output_evidence_ref, error_detail, updated_at
                        ) VALUES (?, ?, ?, 'PENDING', 0, ?, NULL, NULL, 0, NULL, NULL, ?)
                        """,
                        node_rows,
                    )
                conn.execute("COMMIT")
                return True, "cpg_snapshot_saved"
            except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def get_cpg_snapshot(
        self,
        graph_id: str,
        *,
        graph_revision: Optional[int] = None,
        project_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "cpg_snapshots"):
                return None
            params: List[Any] = [graph_id]
            if project_id is not None:
                params.append(project_id)
            if graph_revision is not None:
                params.append(graph_revision)
            sql_key = (project_id is not None, graph_revision is not None)
            row = conn.execute(_CPG_SNAPSHOT_SQL[sql_key], params).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                d["goal_ids"] = loads_strict_json(d.pop("goal_ids_json"))
                d["nodes"] = loads_strict_json(d.pop("nodes_json"))
                d["edges"] = loads_strict_json(d.pop("edges_json"))
                d["loops"] = loads_strict_json(d.pop("loops_json"))
            except (ValueError, TypeError) as exc:
                raise sqlite3.DatabaseError(f"corrupt_cpg_snapshot_json:{exc}") from exc
            return d

    def get_cpg_node_states(self, graph_id: str, graph_revision: int) -> List[Dict[str, Any]]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "cpg_node_states"):
                return []
            rows = conn.execute(
                "SELECT * FROM cpg_node_states WHERE graph_id = ? AND graph_revision = ? ORDER BY node_id",
                (graph_id, graph_revision),
            ).fetchall()
            return [dict(r) for r in rows]

    def acquire_node_lease(
        self,
        *,
        graph_id: str,
        graph_revision: int,
        node_id: str,
        worker_lease_id: str,
        lease_ttl_seconds: int = 30,
    ) -> Tuple[bool, Any]:
        """Acquire worker lease with monotonically increasing fencing_token."""
        now_dt = datetime.datetime.now(datetime.timezone.utc)
        now_iso = now_dt.isoformat(timespec="microseconds")
        exp_iso = (now_dt + datetime.timedelta(seconds=lease_ttl_seconds)).isoformat(timespec="microseconds")
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT state, worker_lease_id, lease_expires_at, fencing_token FROM cpg_node_states WHERE graph_id = ? AND graph_revision = ? AND node_id = ?",
                    (graph_id, graph_revision, node_id),
                ).fetchone()
                if not row:
                    conn.execute("ROLLBACK")
                    return False, "unknown_cpg_node"
                if row["state"] in ("COMPLETED", "CANCELLED"):
                    conn.execute("ROLLBACK")
                    return False, f"terminal_node_state:{row['state']}"
                cur_lease, cur_exp = row["worker_lease_id"], row["lease_expires_at"]
                if cur_lease and cur_exp and cur_exp > now_iso and cur_lease != worker_lease_id:
                    conn.execute("ROLLBACK")
                    return False, f"lease_held_by_other_worker:{cur_lease}"
                new_fence = int(row["fencing_token"]) + 1
                conn.execute(
                    """
                    UPDATE cpg_node_states
                    SET state = 'RUNNING', attempt = attempt + 1, worker_lease_id = ?, lease_expires_at = ?,
                        fencing_token = ?, updated_at = ?
                    WHERE graph_id = ? AND graph_revision = ? AND node_id = ? AND fencing_token = ?
                    """,
                    (worker_lease_id, exp_iso, new_fence, now_iso, graph_id, graph_revision, node_id, int(row["fencing_token"])),
                )
                conn.execute("COMMIT")
                return True, new_fence
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    @staticmethod
    def _validate_cpg_node_update(
        *,
        graph_id: str,
        node_id: str,
        new_state: str,
        output_evidence_ref: Optional[str],
        error_detail: Optional[str],
    ) -> Optional[str]:
        if new_state not in CPG_NODE_STATES:
            return f"invalid_cpg_node_state:{new_state}"
        if new_state == "COMPLETED" and not (output_evidence_ref and output_evidence_ref.strip()):
            return "completed_node_requires_output_evidence_ref"
        if has_sensitive_os_path_or_secret((graph_id, node_id, output_evidence_ref, error_detail)):
            return "secret_or_sensitive_path_rejected"
        return None

    @staticmethod
    def _check_node_transition_allowed(
        row: sqlite3.Row,
        *,
        expected_fencing_token: Optional[int],
        force_admin: bool,
        now_iso: str,
    ) -> Optional[str]:
        if row["state"] in ("COMPLETED", "CANCELLED"):
            return f"terminal_node_state:{row['state']}"
        if expected_fencing_token is not None and int(row["fencing_token"]) != expected_fencing_token:
            return f"stale_fencing_token:expected={row['fencing_token']},got={expected_fencing_token}"
        if expected_fencing_token is None and not force_admin:
            cur_lease = row["worker_lease_id"]
            cur_exp = row["lease_expires_at"]
            if cur_lease and cur_exp and str(cur_exp) > now_iso:
                return f"active_lease_requires_fencing_token:{cur_lease}"
        return None

    def update_cpg_node_state(
        self,
        *,
        graph_id: str,
        graph_revision: int,
        node_id: str,
        new_state: str,
        expected_fencing_token: Optional[int] = None,
        output_evidence_ref: Optional[str] = None,
        error_detail: Optional[str] = None,
        force_admin: bool = False,
    ) -> Tuple[bool, str]:
        err = self._validate_cpg_node_update(
            graph_id=graph_id,
            node_id=node_id,
            new_state=new_state,
            output_evidence_ref=output_evidence_ref,
            error_detail=error_detail,
        )
        if err is not None:
            return False, err
        now_iso = now_utc_iso()
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT state, fencing_token, worker_lease_id, lease_expires_at FROM cpg_node_states WHERE graph_id = ? AND graph_revision = ? AND node_id = ?",
                    (graph_id, graph_revision, node_id),
                ).fetchone()
                if not row:
                    conn.execute("ROLLBACK")
                    return False, "unknown_cpg_node"
                guard_err = self._check_node_transition_allowed(
                    row,
                    expected_fencing_token=expected_fencing_token,
                    force_admin=force_admin,
                    now_iso=now_iso,
                )
                if guard_err is not None:
                    conn.execute("ROLLBACK")
                    return False, guard_err
                conn.execute(
                    """
                    UPDATE cpg_node_states
                    SET state = ?, output_evidence_ref = COALESCE(?, output_evidence_ref),
                        error_detail = COALESCE(?, error_detail), worker_lease_id = NULL, lease_expires_at = NULL,
                        updated_at = ?
                    WHERE graph_id = ? AND graph_revision = ? AND node_id = ?
                    """,
                    (new_state, output_evidence_ref, error_detail, now_iso, graph_id, graph_revision, node_id),
                )
                conn.execute("COMMIT")
                return True, f"node_state_updated:{new_state}"
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def batch_update_cpg_node_states(
        self,
        *,
        graph_id: str,
        graph_revision: int,
        updates: List[Dict[str, Any]],
        force_admin: bool = False,
    ) -> List[Tuple[str, bool, str]]:
        """Apply multiple CPG node state transitions inside a single SQLite transaction."""
        if not updates:
            return []
        validated: List[Tuple[int, Dict[str, Any]]] = []
        results: List[Tuple[str, bool, str]] = [("", False, "")] * len(updates)
        for idx, upd in enumerate(updates):
            nid = str(upd["node_id"])
            new_state = str(upd["new_state"])
            err = self._validate_cpg_node_update(
                graph_id=graph_id,
                node_id=nid,
                new_state=new_state,
                output_evidence_ref=upd.get("output_evidence_ref"),
                error_detail=upd.get("error_detail"),
            )
            if err is not None:
                results[idx] = (nid, False, err)
            else:
                validated.append((idx, upd))
        if not validated:
            return results
        now_iso = now_utc_iso()
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    "SELECT node_id, state, fencing_token, worker_lease_id, lease_expires_at "
                    "FROM cpg_node_states WHERE graph_id = ? AND graph_revision = ?",
                    (graph_id, graph_revision),
                ).fetchall()
                row_map = {str(r["node_id"]): r for r in rows}
                params_list: List[Tuple[Any, ...]] = []
                pending_idx: List[Tuple[int, str, str]] = []
                for idx, upd in validated:
                    nid = str(upd["node_id"])
                    new_state = str(upd["new_state"])
                    row = row_map.get(nid)
                    if not row:
                        results[idx] = (nid, False, "unknown_cpg_node")
                        continue
                    guard_err = self._check_node_transition_allowed(
                        row,
                        expected_fencing_token=upd.get("expected_fencing_token"),
                        force_admin=force_admin,
                        now_iso=now_iso,
                    )
                    if guard_err is not None:
                        results[idx] = (nid, False, guard_err)
                        continue
                    params_list.append((
                        new_state,
                        upd.get("output_evidence_ref"),
                        upd.get("error_detail"),
                        now_iso,
                        graph_id,
                        graph_revision,
                        nid,
                    ))
                    pending_idx.append((idx, nid, new_state))
                if params_list:
                    conn.executemany(
                        """
                        UPDATE cpg_node_states
                        SET state = ?, output_evidence_ref = COALESCE(?, output_evidence_ref),
                            error_detail = COALESCE(?, error_detail), worker_lease_id = NULL, lease_expires_at = NULL,
                            updated_at = ?
                        WHERE graph_id = ? AND graph_revision = ? AND node_id = ?
                        """,
                        params_list,
                    )
                    conn.execute("COMMIT")
                    for idx, nid, new_state in pending_idx:
                        results[idx] = (nid, True, f"node_state_updated:{new_state}")
                else:
                    conn.execute("ROLLBACK")
                return results
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return [(str(upd["node_id"]), False, f"sqlite_error:{exc}") for upd in updates]

    def save_cpg_checkpoint(
        self,
        *,
        checkpoint_id: str,
        graph_id: str,
        graph_revision: int,
        evidence_refs: Optional[List[str]] = None,
        revision: int = 1,
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((checkpoint_id, graph_id, evidence_refs)):
            return False, "secret_or_sensitive_path_rejected"
        ev_list = list(evidence_refs or [])
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    "SELECT node_id, state FROM cpg_node_states WHERE graph_id = ? AND graph_revision = ? ORDER BY node_id",
                    (graph_id, graph_revision),
                ).fetchall()
                if not rows:
                    conn.execute("ROLLBACK")
                    return False, "unknown_graph_or_empty_nodes"
                completed = [str(r["node_id"]) for r in rows if r["state"] == "COMPLETED"]
                failed = [str(r["node_id"]) for r in rows if r["state"] in ("FAILED", "NEEDS_RECONCILIATION")]
                pending = [
                    str(r["node_id"])
                    for r in rows
                    if r["state"] not in ("COMPLETED", "FAILED", "CANCELLED", "SKIPPED")
                ]
                payload = json.dumps(
                    {
                        "checkpoint_id": checkpoint_id,
                        "graph_id": graph_id,
                        "graph_revision": graph_revision,
                        "completed": completed,
                        "pending": pending,
                        "failed": failed,
                        "evidence_refs": ev_list,
                        "revision": revision,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                integrity_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                conn.execute(
                    """
                    INSERT INTO cpg_checkpoints(
                        checkpoint_id, graph_id, graph_revision, completed_nodes_json,
                        pending_nodes_json, failed_nodes_json, evidence_refs_json,
                        revision, integrity_hash, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        checkpoint_id, graph_id, graph_revision,
                        json.dumps(completed, separators=(",", ":"), allow_nan=False),
                        json.dumps(pending, separators=(",", ":"), allow_nan=False),
                        json.dumps(failed, separators=(",", ":"), allow_nan=False),
                        json.dumps(ev_list, separators=(",", ":"), allow_nan=False),
                        revision, integrity_hash, now_utc_iso(),
                    ),
                )
                conn.execute("COMMIT")
                return True, "checkpoint_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def get_latest_cpg_checkpoint(self, graph_id: str, graph_revision: int) -> Optional[Dict[str, Any]]:
        with closing_ro(self.db_path) as conn:
            if conn is None or not has_table(conn, "cpg_checkpoints"):
                return None
            row = conn.execute(
                "SELECT * FROM cpg_checkpoints WHERE graph_id = ? AND graph_revision = ? ORDER BY revision DESC, created_at DESC LIMIT 1",
                (graph_id, graph_revision),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            try:
                completed = loads_strict_json(d.pop("completed_nodes_json"))
                pending = loads_strict_json(d.pop("pending_nodes_json"))
                failed = loads_strict_json(d.pop("failed_nodes_json"))
                evidence_refs = loads_strict_json(d.pop("evidence_refs_json"))
            except (ValueError, TypeError):
                d["integrity_valid"] = False
                d["error"] = "corrupt_checkpoint_json"
                return d
            expected = hashlib.sha256(
                json.dumps(
                    {
                        "checkpoint_id": d["checkpoint_id"],
                        "graph_id": d["graph_id"],
                        "graph_revision": d["graph_revision"],
                        "completed": completed,
                        "pending": pending,
                        "failed": failed,
                        "evidence_refs": evidence_refs,
                        "revision": d["revision"],
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                ).encode("utf-8")
            ).hexdigest()
            d["completed_nodes"] = completed
            d["pending_nodes"] = pending
            d["failed_nodes"] = failed
            d["evidence_refs"] = evidence_refs
            d["integrity_valid"] = (expected == d["integrity_hash"])
            return d

    # --- V24 CLOF Schema 3.0 Operations ---

    def save_clof_trace(
        self,
        *,
        run_id: str,
        task_id: str,
        project_id: str,
        strategy_id: str,
        graph_id: str,
        graph_revision: int,
        trace_dict: Dict[str, Any],
        outcome_dict: Dict[str, Any],
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((run_id, task_id, project_id, strategy_id, graph_id, trace_dict, outcome_dict)):
            return False, "secret_or_sensitive_path_rejected"
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO clof_traces(
                        run_id, task_id, project_id, strategy_id, graph_id, graph_revision,
                        trace_json, outcome_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id, task_id, project_id, strategy_id, graph_id, graph_revision,
                        json.dumps(trace_dict, separators=(",", ":"), allow_nan=False),
                        json.dumps(outcome_dict, separators=(",", ":"), allow_nan=False),
                        now_utc_iso(),
                    ),
                )
                conn.execute("COMMIT")
                return True, "clof_trace_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def save_clof_skill_template(
        self,
        *,
        template_id: str,
        version: str,
        project_id: str,
        task_class: str,
        lifecycle_state: str,
        template_dict: Dict[str, Any],
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((template_id, version, project_id, task_class, lifecycle_state, template_dict)):
            return False, "secret_or_sensitive_path_rejected"
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO clof_skill_templates(
                        template_id, version, project_id, task_class, lifecycle_state, template_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        template_id, version, project_id, task_class, lifecycle_state,
                        json.dumps(template_dict, separators=(",", ":"), allow_nan=False), now_utc_iso(),
                    ),
                )
                conn.execute("COMMIT")
                return True, "clof_skill_template_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"

    def save_clof_policy_evaluation(
        self,
        *,
        eval_id: str,
        policy_id: str,
        policy_version: str,
        project_id: str,
        promotion_state: str,
        eval_dict: Dict[str, Any],
    ) -> Tuple[bool, str]:
        if has_sensitive_os_path_or_secret((eval_id, policy_id, policy_version, project_id, promotion_state, eval_dict)):
            return False, "secret_or_sensitive_path_rejected"
        with closing_conn(self._connect()) as conn:
            assert conn is not None
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT OR REPLACE INTO clof_policy_evaluations(
                        eval_id, policy_id, policy_version, project_id, promotion_state, eval_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        eval_id, policy_id, policy_version, project_id, promotion_state,
                        json.dumps(eval_dict, separators=(",", ":"), allow_nan=False), now_utc_iso(),
                    ),
                )
                conn.execute("COMMIT")
                return True, "clof_policy_eval_saved"
            except (sqlite3.Error, ValueError, TypeError) as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                return False, f"sqlite_error:{exc}"
