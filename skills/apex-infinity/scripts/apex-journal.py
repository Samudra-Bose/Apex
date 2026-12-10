#!/usr/bin/env python3
"""APEX SINGULARITY Hash-Chained SQLite Event Journal, Projections & Evidence Registry.

Persistence adapter for long-horizon tasks ($XDG_STATE_HOME/apex/journal.db).
Note: A locally controlled SHA-256 hash chain detects accidental corruption or
partial tampering, not a privileged attacker with full DB write access.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

_JRN_SCRIPTS = str(Path(__file__).resolve().parent)
if _JRN_SCRIPTS not in sys.path:
    sys.path.insert(0, _JRN_SCRIPTS)

from apex_common import (
    COMMON_SECRET_PATTERNS as SECRET_PATTERNS,
    SENSITIVE_KEY_RE,
    attach_output_flags,
    closing_conn,
    connect_ro as _common_connect_ro,
    connect_rw as _common_connect_rw,
    emit_json,
    has_table as _has_table,
    now_iso as _now_iso,
    sha256_file as _sha256_file,
    validate_payload_texts,
)

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"
BELIEF_STATUSES = ("UNKNOWN", "HYPOTHESIS", "SUPPORTED", "VERIFIED", "CONTESTED", "REFUTED", "STALE")
BLACKBOARD_TYPES = (
    "state", "finding", "evidence", "decision", "question", "risk", "dep",
    "assignment", "claim", "hypothesis", "plan", "prediction", "event",
    "CLAIM", "EVIDENCE", "HYPOTHESIS", "QUESTION", "PLAN",
    "RESULT", "DISAGREEMENT", "WARNING", "VERIFICATION", "BLOCKER",
)
CAPABILITY_STATES = ("UNKNOWN", "DISCOVERED", "CONFIGURED", "PROBED", "VERIFIED", "UNAVAILABLE", "DEGRADED", "REVOKED", "STALE")
CAPABILITY_TRANSITIONS: Dict[str, Set[str]] = {
    "UNKNOWN": {"DISCOVERED", "UNAVAILABLE"},
    "DISCOVERED": {"CONFIGURED", "PROBED", "UNAVAILABLE", "REVOKED"},
    "CONFIGURED": {"PROBED", "UNAVAILABLE", "REVOKED", "STALE"},
    "PROBED": {"VERIFIED", "DEGRADED", "UNAVAILABLE", "REVOKED", "STALE"},
    "VERIFIED": {"DEGRADED", "UNAVAILABLE", "REVOKED", "STALE"},
    "DEGRADED": {"PROBED", "VERIFIED", "UNAVAILABLE", "REVOKED", "STALE"},
    "STALE": {"PROBED", "UNAVAILABLE", "REVOKED"},
    "UNAVAILABLE": {"DISCOVERED", "PROBED", "REVOKED"},
    "REVOKED": set(),
}
UNIFIED_EVENT_TYPES = (
    "TASK_LIFECYCLE",
    "TASK_CREATED",
    "INTENT_COMPILED",
    "CONTEXT_RESOLVED",
    "BELIEF_UPDATED",
    "HYPOTHESIS_CREATED",
    "EVIDENCE_ACQUIRED",
    "STRATEGY_SELECTED",
    "PLAN_VALIDATED",
    "AUTHORIZATION_GRANTED",
    "ACTION_STARTED",
    "ACTION_COMPLETED",
    "ACTION_FAILED",
    "STATE_CHANGED",
    "EVIDENCE_VERIFIED",
    "TASK_ACCEPTED",
    "EXPERIMENT_RECORDED",
    "POLICY_CANDIDATE_CREATED",
)
MAX_MEMORY_BYTES = 4096


def _validate_payload(*texts: str, max_bytes: int = MAX_MEMORY_BYTES) -> str | None:
    return validate_payload_texts(*texts, max_bytes=max_bytes)

TASK_TRANSITIONS: Dict[str, Set[str]] = {
    "CREATED": {"UNDERSTANDING", "BLOCKED", "CANCELLED"},
    "UNDERSTANDING": {"PLANNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "PLANNING": {"READY", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "READY": {"RUNNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "RUNNING": {"VERIFYING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "VERIFYING": {"COMPLETED", "RUNNING", "PAUSED", "BLOCKED", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "PAUSED": {"UNDERSTANDING", "PLANNING", "READY", "RUNNING", "CANCELLED"},
    "BLOCKED": {"UNDERSTANDING", "PLANNING", "READY", "CANCELLED"},
    "FAILED": {"CREATED", "UNDERSTANDING", "PLANNING", "CANCELLED"},
    "CANCELLED": set(),
}


def _default_db_path() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or (Path.home() / ".local" / "state"))
    return base / "apex" / "journal.db"


def _event_hash(prev_hash: str, row_tuple: tuple[Any, ...]) -> str:
    payload = "|".join(str(x) for x in (prev_hash, *row_tuple))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


_JOURNAL_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    sequence_number INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    previous_state TEXT,
    new_state TEXT NOT NULL,
    actor TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    expected_revision INTEGER NOT NULL,
    idempotency_key TEXT NOT NULL,
    evidence_references TEXT NOT NULL,
    non_sensitive_metadata TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    event_hash TEXT NOT NULL,
    UNIQUE(task_id, sequence_number),
    UNIQUE(task_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS task_projections (
    task_id TEXT PRIMARY KEY,
    attempt_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    state TEXT NOT NULL,
    last_actor TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    claim_supported TEXT NOT NULL,
    evidence_type TEXT NOT NULL,
    source TEXT NOT NULL,
    artifact_path TEXT NOT NULL,
    content_hash TEXT,
    environment TEXT NOT NULL,
    test_command TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    result TEXT NOT NULL,
    freshness TEXT NOT NULL,
    limitations TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory (
    mem_id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    content TEXT NOT NULL,
    provenance TEXT NOT NULL,
    version INTEGER NOT NULL,
    confidence TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experiments (
    exp_id TEXT PRIMARY KEY,
    hypothesis TEXT NOT NULL,
    problem_observed TEXT NOT NULL,
    expected_benefit TEXT NOT NULL,
    baseline_version TEXT NOT NULL,
    eval_status TEXT NOT NULL,
    held_out_status TEXT NOT NULL,
    security_review TEXT NOT NULL,
    approval_status TEXT NOT NULL,
    rollback_ref TEXT NOT NULL,
    created_at TEXT NOT NULL,
    lineage TEXT NOT NULL DEFAULT '',
    iteration INTEGER NOT NULL DEFAULT 1,
    max_iterations INTEGER NOT NULL DEFAULT 3
);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
    mem_id UNINDEXED,
    scope UNINDEXED,
    key,
    content
);
CREATE TABLE IF NOT EXISTS kg_edges (
    edge_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    object TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    confidence TEXT NOT NULL,
    provenance TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beliefs (
    belief_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    claim TEXT NOT NULL,
    status TEXT NOT NULL,
    supporting_evidence TEXT NOT NULL,
    contradicting_evidence TEXT NOT NULL,
    provenances TEXT NOT NULL,
    reliability TEXT NOT NULL,
    valid_until TEXT,
    dependencies TEXT NOT NULL,
    last_verified_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS belief_history (
    hist_id TEXT PRIMARY KEY,
    belief_id TEXT NOT NULL,
    prior_status TEXT NOT NULL,
    new_status TEXT NOT NULL,
    epistemic_class TEXT NOT NULL,
    update_mode TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    uncertainty_note TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS blackboard (
    entry_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    entry_type TEXT NOT NULL,
    author TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT
);
CREATE TABLE IF NOT EXISTS forecasts (
    forecast_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    target TEXT NOT NULL,
    predicted_value REAL NOT NULL,
    actual_value REAL,
    abs_error REAL,
    discrepancy_flag INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS capabilities (
    cap_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    scope TEXT NOT NULL,
    state TEXT NOT NULL,
    target TEXT NOT NULL,
    probe_evidence_id TEXT,
    latency_ms REAL,
    limitations TEXT NOT NULL,
    valid_until TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS leases (
    lease_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    resource_key TEXT NOT NULL,
    owner_agent TEXT NOT NULL,
    state TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_ledger (
    decision_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    decision_summary TEXT NOT NULL,
    evidence_refs TEXT NOT NULL,
    predicted_outcome REAL NOT NULL,
    action_taken TEXT NOT NULL,
    actual_outcome REAL,
    prediction_error REAL,
    reasoning_quality TEXT NOT NULL,
    outcome_quality TEXT,
    lesson TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS temporal_states (
    state_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    entity TEXT NOT NULL,
    epistemic_class TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    valid_until TEXT,
    source_reliability REAL NOT NULL,
    confidence REAL,
    version INTEGER NOT NULL,
    previous_state_id TEXT,
    attributes_json TEXT NOT NULL,
    supporting_evidence_json TEXT NOT NULL,
    contradicting_evidence_json TEXT NOT NULL,
    consistency_issues_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictive_models (
    model_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL,
    model_type TEXT NOT NULL,
    domain TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    baseline_error REAL NOT NULL DEFAULT 0.0,
    current_error REAL NOT NULL DEFAULT 0.0,
    eval_count INTEGER NOT NULL DEFAULT 0,
    spec_json TEXT NOT NULL,
    retired_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prediction_records (
    prediction_id TEXT PRIMARY KEY,
    model_id TEXT NOT NULL,
    model_version INTEGER NOT NULL,
    task_id TEXT NOT NULL,
    proposed_action TEXT NOT NULL,
    horizon INTEGER NOT NULL,
    expected_state_json TEXT NOT NULL,
    predicted_value REAL,
    actual_value REAL,
    abs_error REAL,
    interval_lo REAL,
    interval_hi REAL,
    drift_flagged INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_records (
    record_id TEXT NOT NULL,
    knowledge_type TEXT NOT NULL,
    proposition TEXT NOT NULL,
    domain TEXT NOT NULL,
    source TEXT NOT NULL,
    provenance TEXT NOT NULL,
    supporting_evidence_json TEXT NOT NULL,
    contradicting_evidence_json TEXT NOT NULL,
    assumptions_json TEXT NOT NULL,
    applicability_json TEXT NOT NULL,
    validity_period TEXT NOT NULL,
    confidence REAL,
    verification_classification TEXT NOT NULL,
    version INTEGER NOT NULL,
    review_status TEXT NOT NULL,
    limitations TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (record_id, version)
);
CREATE TABLE IF NOT EXISTS knowledge_relations (
    rel_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    provenance TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(source_id, relation_type, target_id)
);
CREATE TABLE IF NOT EXISTS decision_records_v16 (
    decision_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    parent_objective TEXT NOT NULL,
    reversibility TEXT NOT NULL,
    commitment_stage TEXT NOT NULL,
    expected_effect REAL NOT NULL,
    expected_cost REAL NOT NULL,
    original_prediction_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (decision_id, version)
);
CREATE TABLE IF NOT EXISTS decision_monitoring_v16 (
    monitor_id TEXT PRIMARY KEY,
    decision_id TEXT NOT NULL,
    observed_effect REAL NOT NULL,
    actual_cost REAL NOT NULL,
    drift_detected INTEGER NOT NULL DEFAULT 0,
    reconsideration_triggered INTEGER NOT NULL DEFAULT 0,
    oscillation_blocked INTEGER NOT NULL DEFAULT 0,
    material_triggers_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assurance_events_v17 (
    event_id TEXT PRIMARY KEY,
    boundary TEXT NOT NULL,
    monitor_id TEXT NOT NULL,
    violations_json TEXT NOT NULL,
    unsafe_blocked INTEGER NOT NULL DEFAULT 0,
    fault_isolated INTEGER NOT NULL DEFAULT 0,
    security_rule_untouched INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_task_seq ON events(task_id, sequence_number);
CREATE INDEX IF NOT EXISTS idx_evidence_task_fresh ON evidence(task_id, freshness);
CREATE INDEX IF NOT EXISTS idx_memory_scope_key ON memory(memory_type, scope, key, status);
CREATE INDEX IF NOT EXISTS idx_kg_scope_subj ON kg_edges(scope, subject, predicate, status);
CREATE INDEX IF NOT EXISTS idx_beliefs_scope_stat ON beliefs(scope, status);
CREATE INDEX IF NOT EXISTS idx_belief_hist_id ON belief_history(belief_id, created_at);
CREATE INDEX IF NOT EXISTS idx_blackboard_task ON blackboard(task_id, entry_type, created_at);
CREATE INDEX IF NOT EXISTS idx_caps_scope_state ON capabilities(scope, state);
CREATE INDEX IF NOT EXISTS idx_leases_task_res ON leases(task_id, resource_key, state);
CREATE INDEX IF NOT EXISTS idx_ledger_task_created ON decision_ledger(task_id, created_at);
CREATE INDEX IF NOT EXISTS idx_temp_states_task_ent ON temporal_states(task_id, entity, version);
CREATE INDEX IF NOT EXISTS idx_pred_records_model ON prediction_records(model_id, task_id);
CREATE INDEX IF NOT EXISTS idx_know_records_dom ON knowledge_records(domain, knowledge_type, verification_classification);
CREATE INDEX IF NOT EXISTS idx_dec_v16_stage ON decision_records_v16(decision_id, commitment_stage);
CREATE INDEX IF NOT EXISTS idx_dec_mon_v16_id ON decision_monitoring_v16(decision_id, created_at);
CREATE INDEX IF NOT EXISTS idx_assur_ev_v17_bnd ON assurance_events_v17(boundary, created_at);
"""


def _post_init_journal(conn: sqlite3.Connection) -> None:
    exp_cols = {r[1] for r in conn.execute("PRAGMA table_info(experiments)").fetchall()}
    for col, ddl in (
        ("lineage", "TEXT NOT NULL DEFAULT ''"),
        ("iteration", "INTEGER NOT NULL DEFAULT 1"),
        ("max_iterations", "INTEGER NOT NULL DEFAULT 3"),
    ):
        if col not in exp_cols:
            conn.execute(f"ALTER TABLE experiments ADD COLUMN {col} {ddl}")


def _connect(db_path: Path) -> sqlite3.Connection:
    return _common_connect_rw(db_path, _JOURNAL_SCHEMA_SQL, post_init=_post_init_journal)


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    return _common_connect_ro(db_path)


def _has_col(conn: sqlite3.Connection | None, table: str, col: str) -> bool:
    if not _has_table(conn, table):
        return False
    return any(r[1] == col for r in conn.execute(f"PRAGMA table_info({table})").fetchall())


def _emit(obj: Dict[str, Any], code: int = 0) -> int:
    return emit_json(
        obj,
        code,
        schema_version=SCHEMA_VERSION,
        compact_mode=_COMPACT_MODE,
        format_mode=_FORMAT_MODE,
        drop_keys=("schema_version",),
        keep_empty=("valid", "error", "status", "count"),
    )


def cmd_append(args: argparse.Namespace) -> int:
    err = _validate_payload(args.task_id, args.attempt_id, args.event_type, args.actor, args.idempotency_key, args.evidence_refs, args.metadata)
    if err:
        return _emit({"error": err}, 1)
    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM events WHERE task_id = ? AND idempotency_key = ?",
            (args.task_id, args.idempotency_key),
        ).fetchone()
        if existing:
            conn.execute("COMMIT")
            return _emit(
                {
                    "status": "idempotent_replay",
                    "event_id": existing["event_id"],
                    "seq": existing["sequence_number"],
                    "state": existing["new_state"],
                },
                0,
            )

        rows = conn.execute(
            "SELECT sequence_number, new_state, event_hash FROM events WHERE task_id = ? ORDER BY sequence_number ASC",
            (args.task_id,),
        ).fetchall()
        cur_rev = len(rows)
        cur_state = rows[-1]["new_state"] if rows else None
        prev_hash = rows[-1]["event_hash"] if rows else "GENESIS"

        if args.expected_rev != cur_rev:
            conn.execute("ROLLBACK")
            return _emit({"error": "stale_revision", "expected_rev": args.expected_rev, "actual_rev": cur_rev}, 2)

        if cur_state is None:
            if args.new_state != "CREATED":
                conn.execute("ROLLBACK")
                return _emit({"error": "initial_state_must_be_CREATED", "got": args.new_state}, 1)
        elif args.new_state not in TASK_TRANSITIONS.get(cur_state, set()):
            conn.execute("ROLLBACK")
            return _emit({"error": "invalid_transition", "from": cur_state, "to": args.new_state}, 1)

        ev_id = str(uuid.uuid4())
        seq = cur_rev + 1
        ts = _now_iso()
        eh = _event_hash(
            prev_hash,
            (
                ev_id,
                args.task_id,
                args.attempt_id,
                seq,
                args.event_type,
                SCHEMA_VERSION,
                cur_state,
                args.new_state,
                args.actor,
                ts,
                args.expected_rev,
                args.idempotency_key,
                args.evidence_refs,
                args.metadata,
            ),
        )
        conn.execute(
            """
            INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ev_id,
                args.task_id,
                args.attempt_id,
                seq,
                args.event_type,
                SCHEMA_VERSION,
                cur_state,
                args.new_state,
                args.actor,
                ts,
                args.expected_rev,
                args.idempotency_key,
                args.evidence_refs,
                args.metadata,
                prev_hash,
                eh,
            ),
        )
        conn.execute(
            """
            INSERT INTO task_projections (task_id, attempt_id, revision, state, last_actor, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET
              attempt_id=excluded.attempt_id,
              revision=excluded.revision,
              state=excluded.state,
              last_actor=excluded.last_actor,
              updated_at=excluded.updated_at
            """,
            (args.task_id, args.attempt_id, seq, args.new_state, args.actor, ts),
        )
        conn.execute("COMMIT")
        return _emit({"status": "appended", "event_id": ev_id, "seq": seq, "state": args.new_state, "event_hash": eh}, 0)
    except Exception as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        return _emit({"error": str(exc)}, 1)
    finally:
        conn.close()


def cmd_verify(args: argparse.Namespace) -> int:
    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "events"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"valid": False, "error": "task_not_found"}, 1)
    with closing_conn(conn_ro) as conn:
        rows = conn.execute("SELECT * FROM events WHERE task_id = ? ORDER BY sequence_number ASC", (args.task_id,)).fetchall()
        proj = conn.execute("SELECT * FROM task_projections WHERE task_id = ?", (args.task_id,)).fetchone() if _has_table(conn, "task_projections") else None
    if not rows:
        return _emit({"valid": False, "error": "task_not_found"}, 1)
    prev_state = None
    prev_hash = "GENESIS"
    for idx, r in enumerate(rows, start=1):
        if r["sequence_number"] != idx:
            return _emit({"valid": False, "error": "sequence_gap", "expected": idx, "got": r["sequence_number"]}, 1)
        if prev_state is None:
            if r["new_state"] != "CREATED":
                return _emit({"valid": False, "error": "bad_initial_state"}, 1)
        elif r["new_state"] not in TASK_TRANSITIONS.get(prev_state, set()):
            return _emit({"valid": False, "error": "invalid_historical_transition", "seq": idx}, 1)
        expected_h = _event_hash(
            prev_hash,
            (
                r["event_id"],
                r["task_id"],
                r["attempt_id"],
                r["sequence_number"],
                r["event_type"],
                r["schema_version"],
                r["previous_state"],
                r["new_state"],
                r["actor"],
                r["timestamp"],
                r["expected_revision"],
                r["idempotency_key"],
                r["evidence_references"],
                r["non_sensitive_metadata"],
            ),
        )
        if r["prev_hash"] != prev_hash or r["event_hash"] != expected_h:
            return _emit({"valid": False, "error": "hash_chain_mismatch", "seq": idx}, 1)
        prev_state = r["new_state"]
        prev_hash = r["event_hash"]
    proj_match = bool(proj and proj["revision"] == len(rows) and proj["state"] == prev_state)
    return _emit({"valid": True, "task_id": args.task_id, "rev": len(rows), "state": prev_state, "projection_matches": proj_match}, 0)


def cmd_rebuild(args: argparse.Namespace) -> int:
    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "events"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"error": "task_not_found"}, 1)
    with closing_conn(conn_ro) as conn:
        rows = conn.execute("SELECT * FROM events WHERE task_id = ? ORDER BY sequence_number ASC", (args.task_id,)).fetchall()
        if not rows:
            return _emit({"error": "task_not_found"}, 1)
        last = rows[-1]
        rebuilt = {"task_id": args.task_id, "attempt_id": last["attempt_id"], "revision": len(rows), "state": last["new_state"]}
        live = conn.execute("SELECT * FROM task_projections WHERE task_id = ?", (args.task_id,)).fetchone() if _has_table(conn, "task_projections") else None
    parity = bool(live and live["revision"] == rebuilt["revision"] and live["state"] == rebuilt["state"])
    return _emit({"rebuilt": rebuilt, "matches_live_projection": parity}, 0 if parity else 1)


def cmd_evidence(args: argparse.Namespace) -> int:
    if args.ev_cmd == "add":
        err = _validate_payload(args.task_id, args.claim, args.type, args.source, args.artifact, args.env, args.test_cmd, args.result, args.limitations)
        if err:
            return _emit({"error": err}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            ev_id = str(uuid.uuid4())[:12]
            art = Path(args.artifact)
            chash = _sha256_file(art) if art.exists() else None
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ev_id, args.task_id, args.claim, args.type, args.source, str(art), chash, args.env, args.test_cmd, _now_iso(), args.result, "fresh", args.limitations),
            )
            conn.execute("COMMIT")
            return _emit({"status": "recorded", "evidence_id": ev_id, "content_hash": chash, "freshness": "fresh"}, 0)

    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "evidence"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"task_id": args.task_id, "total": 0, "stale_ids": [], "all_fresh": True, "read_only": True}, 0)
    with closing_conn(conn_ro) as conn:
        rows = conn.execute("SELECT * FROM evidence WHERE task_id = ?", (args.task_id,)).fetchall()
    stale: List[str] = []
    for r in rows:
        if r["artifact_path"] and r["content_hash"]:
            cur = _sha256_file(Path(r["artifact_path"]))
            if cur != r["content_hash"]:
                stale.append(r["evidence_id"])
    if stale:
        with closing_conn(_connect(Path(args.db))) as conn_w:
            conn_w.execute("BEGIN IMMEDIATE")
            for eid in stale:
                conn_w.execute("UPDATE evidence SET freshness = 'stale' WHERE evidence_id = ?", (eid,))
            conn_w.execute("COMMIT")
    return _emit({"task_id": args.task_id, "total": len(rows), "stale_ids": stale, "all_fresh": len(stale) == 0}, 0 if not stale else 2)


def cmd_memory(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    if args.mem_cmd in ("query", "export") and not db_path.exists():
        return _emit({"scope": args.scope, "read_only": True, "count": 0, "items": []}, 0)
    conn = _connect(db_path)
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    if args.mem_cmd == "put":
        if not args.memory_type or not args.key.strip():
            conn.close()
            return _emit({"error": "memory_type_and_key_required"}, 1)
        err = _validate_payload(args.scope, args.key, args.content, args.provenance)
        if err:
            conn.close()
            return _emit({"error": err}, 1)
        if SENSITIVE_KEY_RE.search(args.key):
            conn.close()
            return _emit({"error": "secret_rejected"}, 1)
        if args.memory_type == "working" and args.scope == "global":
            conn.close()
            return _emit({"error": "working_memory_cannot_be_global"}, 1)
        if args.memory_type == "strategic" and args.scope == "global" and not args.approved:
            conn.close()
            return _emit({"error": "strategic_global_memory_requires_approval"}, 1)

        ttl = args.ttl if args.ttl is not None else (300 if args.memory_type == "perceptual" else (3600 if args.memory_type == "working" else 0))
        expires_at = (now + timedelta(seconds=ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if ttl > 0 else None

        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE memory SET status = 'expired' WHERE expires_at IS NOT NULL AND expires_at <= ? AND status = 'active'", (now_iso,))
        prior = conn.execute(
            "SELECT * FROM memory WHERE memory_type = ? AND scope = ? AND key = ? ORDER BY version DESC",
            (args.memory_type, args.scope, args.key),
        ).fetchall()
        next_ver = (prior[0]["version"] + 1) if prior else 1
        contradiction = False
        duplicate = False
        if prior and prior[0]["status"] == "active":
            if prior[0]["content"] == args.content:
                duplicate = True
                conn.execute("COMMIT")
                conn.close()
                return _emit({"status": "duplicate_skipped", "mem_id": prior[0]["mem_id"], "version": prior[0]["version"]}, 0)
            if args.supersede:
                conn.execute("UPDATE memory SET status = 'superseded' WHERE mem_id = ?", (prior[0]["mem_id"],))
            else:
                contradiction = True
                conn.execute("UPDATE memory SET status = 'contradicted' WHERE mem_id = ?", (prior[0]["mem_id"],))

        mem_id = str(uuid.uuid4())[:12]
        conn.execute(
            "INSERT INTO memory VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (mem_id, args.memory_type, args.scope, args.key, args.content, args.provenance, next_ver, args.confidence, now_iso, expires_at, "active"),
        )
        conn.execute(
            "INSERT INTO memory_fts (mem_id, scope, key, content) VALUES (?, ?, ?, ?)",
            (mem_id, args.scope, args.key, args.content),
        )
        conn.execute("COMMIT")
        conn.close()
        return _emit(
            {
                "status": "stored",
                "mem_id": mem_id,
                "version": next_ver,
                "contradiction_detected": contradiction,
                "duplicate_skipped": duplicate,
                "expires_at": expires_at,
            },
            0,
        )

    if args.mem_cmd == "query":
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE memory SET status = 'expired' WHERE expires_at IS NOT NULL AND expires_at <= ? AND status = 'active'", (now_iso,))
        conn.execute("COMMIT")
        if args.fts:
            safe_fts = '"' + args.fts.replace('"', '""') + '"'
            rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT m.* FROM memory m
                    JOIN memory_fts f ON m.mem_id = f.mem_id
                    WHERE m.scope = ? AND m.status = 'active' AND memory_fts MATCH ?
                    ORDER BY bm25(memory_fts) ASC, m.version DESC LIMIT 20
                    """,
                    (args.scope, safe_fts),
                ).fetchall()
            ]
            conn.close()
            return _emit({"scope": args.scope, "retrieval": "sqlite_fts5_bm25", "count": len(rows), "items": rows}, 0)
        sql = "SELECT * FROM memory WHERE scope = ? AND status = 'active'"
        params: List[Any] = [args.scope]
        if args.memory_type:
            sql += " AND memory_type = ?"
            params.append(args.memory_type)
        if args.key:
            sql += " AND key = ?"
            params.append(args.key)
        sql += " ORDER BY version DESC LIMIT 20"
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        conn.close()
        return _emit({"scope": args.scope, "retrieval": "exact_metadata", "count": len(rows), "items": rows}, 0)

    if args.mem_cmd == "invalidate":
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute("UPDATE memory SET status = 'stale' WHERE scope = ? AND key = ? AND status = 'active'", (args.scope, args.key))
        conn.execute("COMMIT")
        conn.close()
        return _emit({"invalidated": cur.rowcount, "scope": args.scope, "key": args.key}, 0)

    if args.mem_cmd == "consolidate":
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT mem_id, memory_type, key, version FROM memory WHERE scope = ? AND status = 'active' ORDER BY memory_type, key, version DESC",
            (args.scope,),
        ).fetchall()
        seen: Set[tuple[str, str]] = set()
        superseded = 0
        for r in rows:
            pair = (r["memory_type"], r["key"])
            if pair in seen:
                conn.execute("UPDATE memory SET status = 'superseded' WHERE mem_id = ?", (r["mem_id"],))
                superseded += 1
            else:
                seen.add(pair)
        conn.execute("COMMIT")
        conn.close()
        return _emit({"scope": args.scope, "consolidated_superseded": superseded}, 0)

    if args.mem_cmd == "export":
        rows = [dict(r) for r in conn.execute("SELECT * FROM memory WHERE scope = ? ORDER BY created_at ASC", (args.scope,)).fetchall()]
        conn.close()
        return _emit({"scope": args.scope, "count": len(rows), "items": rows}, 0)

    # prune expired & working memory (sync memory_fts via subquery; avoids SQLITE_MAX_VARIABLE_NUMBER)
    conn.execute("BEGIN IMMEDIATE")
    where = "(expires_at IS NOT NULL AND expires_at <= ?) OR memory_type = 'working'"
    conn.execute(f"DELETE FROM memory_fts WHERE mem_id IN (SELECT mem_id FROM memory WHERE {where})", (now_iso,))
    cur = conn.execute(f"DELETE FROM memory WHERE {where}", (now_iso,))
    deleted = cur.rowcount
    conn.execute("COMMIT")
    conn.close()
    return _emit({"pruned_memory_rows": deleted}, 0)


EPISTEMIC_PROP_CLASSES = (
    "DIRECT_OBSERVATION", "INDEPENDENTLY_VERIFIED", "SUPPORTED_CLAIM", "INFERENCE",
    "ASSUMPTION", "HYPOTHESIS", "PREDICTION", "SIMULATION", "UNKNOWN", "CONTESTED",
)


def cmd_belief(args: argparse.Namespace) -> int:
    if args.b_cmd == "history":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None or not _has_table(conn_ro, "belief_history"):
            if conn_ro is not None:
                conn_ro.close()
            return _emit({"read_only": True, "belief_id": args.belief_id, "count": 0, "history": []}, 0)
        rows = [
            dict(r)
            for r in conn_ro.execute(
                "SELECT * FROM belief_history WHERE (? = '' OR belief_id = ?) ORDER BY rowid ASC LIMIT 50",
                (args.belief_id, args.belief_id),
            ).fetchall()
        ]
        conn_ro.close()
        return _emit({"read_only": True, "belief_id": args.belief_id, "count": len(rows), "history": rows}, 0)

    if args.b_cmd == "upsert":
        err = _validate_payload(args.belief_id, args.scope, args.claim, args.supporting, args.contradicting, args.provenances, args.valid_until, args.deps)
        if err:
            return _emit({"error": err}, 1)
        ep_class = args.epistemic_class or ("CONTESTED" if args.contradicting else args.status)
        if ep_class not in EPISTEMIC_PROP_CLASSES and ep_class not in BELIEF_STATUSES:
            return _emit({"error": f"invalid epistemic_class: {ep_class!r}"}, 1)
        if args.bayes_justified:
            if (
                args.prior_prob is None
                or args.likelihood_ratio is None
                or not math.isfinite(float(args.prior_prob))
                or not math.isfinite(float(args.likelihood_ratio))
                or not (0.0 < float(args.prior_prob) < 1.0)
                or float(args.likelihood_ratio) <= 0.0
            ):
                return _emit({"error": "bayes_justified requires finite 0 < prior_prob < 1 and likelihood_ratio > 0"}, 1)
    now_iso = _now_iso()
    if args.b_cmd == "upsert":
        conn = _connect(Path(args.db))
        provs = [p.strip() for p in args.provenances.split(",") if p.strip()]
        independent_count = len(set(provs))
        status = args.status
        if args.contradicting and status in ("SUPPORTED", "VERIFIED"):
            status = "CONTESTED"
        bayes_post = None
        update_mode = "qualitative_evidence_revision"
        if args.bayes_justified:
            odds = (float(args.prior_prob) / (1.0 - float(args.prior_prob))) * float(args.likelihood_ratio)
            bayes_post = round(odds / (1.0 + odds), 4)
            update_mode = "bayesian_justified"

        bid = args.belief_id or str(uuid.uuid4())[:12]
        if args.contradicting:
            ep_class = "CONTESTED"
        else:
            ep_class = args.epistemic_class or ("INDEPENDENTLY_VERIFIED" if status == "VERIFIED" else ("SUPPORTED_CLAIM" if status == "SUPPORTED" else status))
        conn.execute("BEGIN IMMEDIATE")
        prev = conn.execute("SELECT status, reliability FROM beliefs WHERE belief_id = ?", (bid,)).fetchone()
        prior_status = prev["status"] if prev else "NONE"
        conn.execute(
            """
            INSERT INTO beliefs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(belief_id) DO UPDATE SET
              scope=excluded.scope,
              claim=excluded.claim,
              status=excluded.status,
              supporting_evidence=excluded.supporting_evidence,
              contradicting_evidence=excluded.contradicting_evidence,
              provenances=excluded.provenances,
              reliability=excluded.reliability,
              valid_until=excluded.valid_until,
              dependencies=excluded.dependencies,
              last_verified_ts=excluded.last_verified_ts
            """,
            (bid, args.scope, args.claim, status, args.supporting, args.contradicting, json.dumps(provs), args.reliability, args.valid_until or None, args.deps, now_iso),
        )
        conn.execute(
            "INSERT INTO belief_history VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4())[:12], bid, prior_status, status, ep_class, update_mode, args.supporting[:200], args.contradicting[:200] or "propagated", now_iso),
        )
        conn.execute("COMMIT")
        conn.close()
        return _emit(
            {
                "status": "upserted",
                "belief_id": bid,
                "prior_status": prior_status,
                "effective_status": status,
                "epistemic_class": ep_class,
                "update_mode": update_mode,
                "bayesian_posterior": bayes_post,
                "independent_sources": independent_count,
                "history_preserved": True,
            },
            0,
        )

    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "beliefs"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"scope": args.scope, "read_only": True, "count": 0, "beliefs": []}, 0)
    with closing_conn(conn_ro) as conn_r:
        raw_rows = [dict(r) for r in conn_r.execute("SELECT * FROM beliefs WHERE scope = ? ORDER BY last_verified_ts DESC LIMIT 30", (args.scope,)).fetchall()]
    stale_ids = [r["belief_id"] for r in raw_rows if r.get("valid_until") and r["valid_until"] <= now_iso and r["status"] != "STALE"]
    if stale_ids:
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE beliefs SET status = 'STALE' WHERE valid_until IS NOT NULL AND valid_until <= ? AND status != 'STALE'", (now_iso,))
            conn.execute("COMMIT")
            rows = [dict(r) for r in conn.execute("SELECT * FROM beliefs WHERE scope = ? ORDER BY last_verified_ts DESC LIMIT 30", (args.scope,)).fetchall()]
    else:
        rows = raw_rows
    return _emit({"scope": args.scope, "read_only": True, "count": len(rows), "beliefs": rows}, 0)


def cmd_blackboard(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.bb_cmd == "post":
        err = _validate_payload(args.task_id, args.content, args.author)
        if err:
            return _emit({"error": err}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            eid = str(uuid.uuid4())[:12]
            exp = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if args.ttl > 0 else None
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO blackboard VALUES (?, ?, ?, ?, ?, ?, ?)", (eid, args.task_id, args.entry_type, args.author, args.content, now_iso, exp))
            conn.execute("COMMIT")
            return _emit({"status": "posted", "entry_id": eid, "task_id": args.task_id, "expires_at": exp}, 0)

    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "blackboard"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "entries": []}, 0)
    with closing_conn(conn_ro) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM blackboard WHERE task_id = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY created_at ASC LIMIT 50",
                (args.task_id, now_iso),
            ).fetchall()
        ]
    return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "entries": rows}, 0)


def cmd_consolidate_episodes(args: argparse.Namespace) -> int:
    conn = _connect(Path(args.db))
    now_iso = _now_iso()
    episodes = conn.execute(
        "SELECT * FROM memory WHERE scope = ? AND memory_type = 'episodic' AND status = 'active' AND confidence IN ('verified','observed') ORDER BY created_at ASC LIMIT 20",
        (args.scope,),
    ).fetchall()
    consolidated = 0
    conn.execute("BEGIN IMMEDIATE")
    for ep in episodes:
        sem_key = f"consolidated:{ep['key']}"
        exists = conn.execute(
            "SELECT 1 FROM memory WHERE scope = ? AND memory_type = 'semantic' AND key = ? AND content = ?",
            (args.scope, sem_key, ep["content"]),
        ).fetchone()
        if not exists:
            mid = str(uuid.uuid4())[:12]
            conn.execute(
                "INSERT INTO memory VALUES (?, 'semantic', ?, ?, ?, ?, 1, ?, ?, NULL, 'active')",
                (mid, args.scope, sem_key, ep["content"], f"consolidated_from:{ep['mem_id']}", ep["confidence"], now_iso),
            )
            conn.execute("INSERT INTO memory_fts (mem_id, scope, key, content) VALUES (?, ?, ?, ?)", (mid, args.scope, sem_key, ep["content"]))
            consolidated += 1
    conn.execute("COMMIT")
    conn.close()
    return _emit({"scope": args.scope, "consolidated_to_semantic": consolidated}, 0)


def cmd_self_model(args: argparse.Namespace) -> int:
    conn = _connect_ro(Path(args.db))
    try:
        tasks = conn.execute("SELECT COUNT(*) FROM task_projections").fetchone()[0] if _has_table(conn, "task_projections") else 0
        completed = conn.execute("SELECT COUNT(*) FROM task_projections WHERE state = 'COMPLETED'").fetchone()[0] if _has_col(conn, "task_projections", "state") else 0
        ev_stale = conn.execute("SELECT COUNT(*) FROM evidence WHERE freshness = 'stale'").fetchone()[0] if _has_col(conn, "evidence", "freshness") else 0
        contested_beliefs = conn.execute("SELECT COUNT(*) FROM beliefs WHERE status IN ('CONTESTED','REFUTED','STALE')").fetchone()[0] if _has_col(conn, "beliefs", "status") else 0
        cap_verified = conn.execute("SELECT COUNT(*) FROM capabilities WHERE state = 'VERIFIED'").fetchone()[0] if _has_col(conn, "capabilities", "state") else 0
        cap_cfg = conn.execute("SELECT COUNT(*) FROM capabilities WHERE state IN ('CONFIGURED','DISCOVERED')").fetchone()[0] if _has_col(conn, "capabilities", "state") else 0
        cap_bad = conn.execute("SELECT COUNT(*) FROM capabilities WHERE state IN ('UNAVAILABLE','REVOKED','DEGRADED')").fetchone()[0] if _has_col(conn, "capabilities", "state") else 0
        led_cnt = conn.execute("SELECT COUNT(*) FROM decision_ledger").fetchone()[0] if _has_table(conn, "decision_ledger") else 0
        led_err = conn.execute("SELECT AVG(prediction_error) FROM decision_ledger WHERE actual_outcome IS NOT NULL").fetchone()[0] if _has_col(conn, "decision_ledger", "prediction_error") else None
        ml_rows: List[Any] = []
        if _has_col(conn, "learning_outcomes", "failure_type"):
            ml_rows = conn.execute("SELECT failure_type, COUNT(*) AS cnt FROM learning_outcomes WHERE failure_type != 'none' GROUP BY failure_type ORDER BY cnt DESC LIMIT 5").fetchall()
    finally:
        if conn is not None:
            conn.close()
    return _emit(
        {
            "evidence_based_self_model": True,
            "read_only": True,
            "db_exists": conn is not None,
            "tasks_observed": tasks,
            "tasks_completed": completed,
            "stale_evidence_items": ev_stale,
            "contested_or_stale_beliefs": contested_beliefs,
            "capabilities_verified": cap_verified,
            "capabilities_configured_only": cap_cfg,
            "capabilities_failed_or_revoked": cap_bad,
            "ledger_decisions": led_cnt,
            "ledger_mean_prediction_error": round(float(led_err), 4) if led_err is not None else None,
            "observed_failure_modes": [{"failure_type": r["failure_type"], "count": r["cnt"]} for r in ml_rows],
            "constraints": ["Kernel is read-only; native permissions authoritative", "CONFIGURED != VERIFIED"],
        },
        0,
    )


def cmd_forecast(args: argparse.Namespace) -> int:
    if args.f_cmd in ("brier", "summary"):
        conn_ro = _connect_ro(Path(args.db))
        try:
            has_tbl = _has_table(conn_ro, "forecasts")
            if args.f_cmd == "brier":
                rows = (
                    conn_ro.execute(
                        "SELECT predicted_value, actual_value FROM forecasts WHERE actual_value IS NOT NULL AND scope = ? AND predicted_value >= 0.0 AND predicted_value <= 1.0 AND actual_value IN (0.0, 1.0)",
                        (args.scope,),
                    ).fetchall()
                    if has_tbl and conn_ro is not None
                    else []
                )
                brier = round(sum((float(r["predicted_value"]) - float(r["actual_value"])) ** 2 for r in rows) / len(rows), 4) if rows else None
                return _emit({"scope": args.scope, "read_only": True, "db_exists": conn_ro is not None, "resolved_binary_forecasts": len(rows), "brier_score": brier}, 0)
            row = (
                conn_ro.execute("SELECT COUNT(*) AS n, AVG(abs_error) AS mae, SUM(discrepancy_flag) AS disc FROM forecasts WHERE actual_value IS NOT NULL AND scope = ?", (args.scope,)).fetchone()
                if has_tbl and conn_ro is not None
                else None
            )
            return _emit(
                {
                    "scope": args.scope,
                    "read_only": True,
                    "db_exists": conn_ro is not None,
                    "resolved_forecasts": row["n"] if row else 0,
                    "mean_abs_error": round(float(row["mae"]), 4) if row and row["mae"] is not None else None,
                    "discrepancies_flagged": int(row["disc"] or 0) if row else 0,
                },
                0,
            )
        finally:
            if conn_ro is not None:
                conn_ro.close()

    if args.f_cmd == "record":
        if not math.isfinite(args.predicted):
            return _emit({"error": "predicted_must_be_finite"}, 1)
        err = _validate_payload(args.scope, args.target)
        if err:
            return _emit({"error": err}, 1)
    elif args.f_cmd == "resolve" and not math.isfinite(args.actual):
        return _emit({"error": "actual_must_be_finite"}, 1)
    if args.f_cmd == "resolve" and not Path(args.db).exists():
        return _emit({"error": "forecast_not_found"}, 1)
    conn = _connect(Path(args.db))
    now_iso = _now_iso()
    if args.f_cmd == "record":
        fid = str(uuid.uuid4())[:12]
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO forecasts VALUES (?, ?, ?, ?, NULL, NULL, 0, ?, NULL)",
            (fid, args.scope, args.target, args.predicted, now_iso),
        )
        conn.execute("COMMIT")
        conn.close()
        return _emit({"status": "forecast_recorded", "forecast_id": fid, "predicted_value": args.predicted}, 0)

    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT * FROM forecasts WHERE forecast_id = ?", (args.forecast_id,)).fetchone()
    if not row:
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "forecast_not_found"}, 1)
    abs_err = round(abs(float(args.actual) - float(row["predicted_value"])), 4)
    discrepancy = 1 if abs_err > args.threshold else 0
    conn.execute(
        "UPDATE forecasts SET actual_value = ?, abs_error = ?, discrepancy_flag = ?, resolved_at = ? WHERE forecast_id = ?",
        (args.actual, abs_err, discrepancy, now_iso, args.forecast_id),
    )
    conn.execute("COMMIT")
    conn.close()
    return _emit(
        {
            "status": "forecast_resolved",
            "forecast_id": args.forecast_id,
            "predicted": row["predicted_value"],
            "actual": args.actual,
            "abs_error": abs_err,
            "discrepancy_detected": bool(discrepancy),
        },
        0,
    )


def cmd_kg(args: argparse.Namespace) -> int:
    now_iso = _now_iso()
    if args.kg_cmd == "put":
        err = _validate_payload(args.scope, args.subject, args.predicate, args.object, args.valid_from, args.valid_to, args.provenance)
        if err:
            return _emit({"error": err}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            edge_id = str(uuid.uuid4())[:12]
            conn.execute(
                "INSERT INTO kg_edges VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (edge_id, args.scope, args.subject, args.predicate, args.object, args.valid_from or now_iso, args.valid_to or None, args.confidence, args.provenance, "active"),
            )
            conn.execute("COMMIT")
        return _emit({"status": "edge_stored", "edge_id": edge_id, "scope": args.scope}, 0)
    if args.kg_cmd == "invalidate":
        if not Path(args.db).exists():
            return _emit({"invalidated_edges": 0, "scope": args.scope}, 0)
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("UPDATE kg_edges SET status = 'stale', valid_to = ? WHERE scope = ? AND subject = ? AND status = 'active'", (now_iso, args.scope, args.subject))
            conn.execute("COMMIT")
        return _emit({"invalidated_edges": cur.rowcount, "scope": args.scope}, 0)
    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None or not _has_table(conn_ro, "kg_edges"):
        if conn_ro is not None:
            conn_ro.close()
        return _emit({"scope": args.scope, "read_only": True, "count": 0, "edges": []}, 0)
    with closing_conn(conn_ro) as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM kg_edges WHERE scope = ? AND status = 'active' AND (? = '' OR subject = ?) ORDER BY valid_from DESC LIMIT 50",
                (args.scope, args.subject, args.subject),
            ).fetchall()
        ]
    return _emit({"scope": args.scope, "read_only": True, "count": len(rows), "edges": rows}, 0)


def cmd_metacog(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    conn = _connect_ro(db_path)
    try:
        tasks = conn.execute("SELECT COUNT(*) FROM task_projections").fetchone()[0] if _has_table(conn, "task_projections") else 0
        completed = conn.execute("SELECT COUNT(*) FROM task_projections WHERE state = 'COMPLETED'").fetchone()[0] if _has_col(conn, "task_projections", "state") else 0
        failed_events = conn.execute("SELECT COUNT(*) FROM events WHERE new_state IN ('BLOCKED','FAILED')").fetchone()[0] if _has_col(conn, "events", "new_state") else 0
        ev_total = conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] if _has_table(conn, "evidence") else 0
        ev_stale = conn.execute("SELECT COUNT(*) FROM evidence WHERE freshness = 'stale'").fetchone()[0] if _has_col(conn, "evidence", "freshness") else 0
        mem_contra = conn.execute("SELECT COUNT(*) FROM memory WHERE status = 'contradicted'").fetchone()[0] if _has_col(conn, "memory", "status") else 0
        exps = conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] if _has_table(conn, "experiments") else 0
        fc_err = conn.execute("SELECT AVG(abs_error) FROM forecasts WHERE actual_value IS NOT NULL").fetchone()[0] if _has_col(conn, "forecasts", "abs_error") else None
        ml_rows: List[Any] = []
        if _has_table(conn, "learning_outcomes"):
            ml_rows = conn.execute(
                "SELECT strategy, COUNT(*) AS n, SUM(CASE WHEN verify_passed=1 AND accepted=1 THEN 1 ELSE 0 END) AS succ FROM learning_outcomes GROUP BY strategy LIMIT 10"
            ).fetchall()
    finally:
        if conn is not None:
            conn.close()

    level1_task = {"tasks_total": tasks, "tasks_completed": completed, "completion_rate": round(completed / tasks, 4) if tasks else None, "blocked_or_failed_events": failed_events}
    level2_strategy = {"strategy_outcomes": [{"strategy": r["strategy"], "n": r["n"], "successes": r["succ"]} for r in ml_rows], "forecast_mae": round(float(fc_err), 4) if fc_err is not None else None}
    level3_arch = {"evidence_total": ev_total, "stale_evidence_count": ev_stale, "memory_contradictions": mem_contra, "experiments_logged": exps}

    payload: Dict[str, Any] = {
        "derived_from": "actual_journal_records",
        "db_exists": conn is not None,
        "read_only": True,
        "level": args.level,
        "note": "Factual measurements only; no fabricated intelligence scores",
    }
    if args.level in ("all", "task"):
        payload["level1_task_reflection"] = level1_task
        payload.update(level1_task)
    if args.level in ("all", "strategy"):
        payload["level2_strategy_reflection"] = level2_strategy
        if args.level == "strategy":
            payload.update(level2_strategy)
    if args.level in ("all", "architecture"):
        payload["level3_architecture_reflection"] = level3_arch
        payload.update(level3_arch)

    return _emit(payload, 0)


def cmd_experiment(args: argparse.Namespace) -> int:
    if args.exp_cmd == "propose":
        if args.iteration < 1 or args.max_iterations < 1:
            return _emit({"error": "iteration and max_iterations must be >= 1"}, 1)
        if args.iteration > args.max_iterations:
            return _emit({"error": "recursive_iteration_budget_exceeded", "iteration": args.iteration, "max_iterations": args.max_iterations, "stop": True}, 1)
        if not args.hypothesis.strip() or not args.problem.strip() or not args.benefit.strip():
            return _emit({"error": "hypothesis, problem, and benefit must be non-empty"}, 1)
        err = _validate_payload(args.hypothesis, args.problem, args.benefit, args.baseline, args.rollback_ref, args.lineage)
        if err:
            return _emit({"error": err}, 1)
    elif args.exp_cmd == "evaluate":
        if not args.exp_id.strip():
            return _emit({"error": "exp_id must be non-empty"}, 1)
        allowed_eval = ("pass", "fail", "waived")
        if args.eval_status not in allowed_eval or args.held_out_status not in allowed_eval or args.security_review not in allowed_eval:
            return _emit({"error": "eval-status, held-out-status, and security-review must each be explicitly set to pass|fail|waived"}, 1)
        err = _validate_payload(args.exp_id, args.eval_status, args.held_out_status, args.security_review)
        if err:
            return _emit({"error": err}, 1)
    elif args.exp_cmd == "list":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None:
            return _emit({"count": 0, "experiments": []}, 0)
        try:
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM experiments ORDER BY created_at DESC LIMIT 20").fetchall()] if _has_table(conn_ro, "experiments") else []
        finally:
            conn_ro.close()
        return _emit({"count": len(rows), "experiments": rows}, 0)

    conn = _connect(Path(args.db))
    if args.exp_cmd == "propose":
        lineage = args.lineage.strip() or hashlib.sha256(args.hypothesis.strip().encode("utf-8")).hexdigest()[:16]
        exp_id = str(uuid.uuid4())[:12]
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT COUNT(*) AS cnt, MIN(max_iterations) AS min_cap FROM experiments WHERE lineage = ?", (lineage,)).fetchone()
        prior_count = int(row["cnt"]) if row else 0
        min_cap = int(row["min_cap"]) if (row and row["min_cap"] is not None) else args.max_iterations
        effective_cap = min(args.max_iterations, min_cap)
        effective_iteration = max(args.iteration, prior_count + 1)
        if prior_count >= effective_cap or effective_iteration > effective_cap:
            conn.execute("ROLLBACK")
            conn.close()
            return _emit(
                {
                    "error": "recursive_iteration_budget_exceeded",
                    "lineage": lineage,
                    "prior_iterations": prior_count,
                    "iteration": effective_iteration,
                    "max_iterations": effective_cap,
                    "stop": True,
                },
                1,
            )
        conn.execute(
            "INSERT INTO experiments (exp_id, hypothesis, problem_observed, expected_benefit, baseline_version, eval_status, held_out_status, security_review, approval_status, rollback_ref, created_at, lineage, iteration, max_iterations) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                exp_id,
                args.hypothesis,
                args.problem,
                args.benefit,
                args.baseline,
                "pending",
                "pending",
                "pending",
                "PENDING_USER_APPROVAL",
                args.rollback_ref,
                _now_iso(),
                lineage,
                effective_iteration,
                effective_cap,
            ),
        )
        conn.execute("COMMIT")
        conn.close()
        return _emit(
            {
                "status": "proposed",
                "exp_id": exp_id,
                "lineage": lineage,
                "iteration": effective_iteration,
                "max_iterations": effective_cap,
                "auto_apply": False,
                "approval_status": "PENDING_USER_APPROVAL",
            },
            0,
        )

    conn.execute("BEGIN IMMEDIATE")
    cur = conn.execute(
        "UPDATE experiments SET eval_status = ?, held_out_status = ?, security_review = ? WHERE exp_id = ?",
        (args.eval_status, args.held_out_status, args.security_review, args.exp_id),
    )
    conn.execute("COMMIT")
    conn.close()
    return _emit({"updated": cur.rowcount, "exp_id": args.exp_id, "auto_apply": False}, 0 if cur.rowcount else 1)


def cmd_cap(args: argparse.Namespace) -> int:
    """Persist and query runtime capability states without conflating CONFIGURED with VERIFIED."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.cap_cmd == "query":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None or not _has_table(conn_ro, "capabilities"):
            if conn_ro is not None:
                conn_ro.close()
            return _emit({"scope": args.scope, "count": 0, "capabilities": []}, 0)
        rows = [dict(r) for r in conn_ro.execute("SELECT * FROM capabilities WHERE scope = ? ORDER BY updated_at DESC LIMIT 50", (args.scope,)).fetchall()]
        conn_ro.close()
        for r in rows:
            if r.get("valid_until") and r["valid_until"] <= now_iso and r["state"] in ("VERIFIED", "PROBED", "DEGRADED"):
                r["effective_state"] = "STALE"
            else:
                r["effective_state"] = r["state"]
        return _emit({"scope": args.scope, "count": len(rows), "capabilities": rows}, 0)

    if not args.name.strip():
        return _emit({"error": "capability name must be non-empty"}, 1)
    if args.state == "VERIFIED" and not args.probe_evidence.strip():
        return _emit({"error": "verified_capability_requires_probe_evidence"}, 1)
    err = _validate_payload(args.name, args.kind, args.scope, args.target, args.probe_evidence, args.limitations)
    if err:
        return _emit({"error": err}, 1)
    if args.latency_ms is not None and (not math.isfinite(args.latency_ms) or args.latency_ms < 0.0):
        return _emit({"error": "latency_ms must be finite and >= 0"}, 1)
    if args.ttl < 0:
        return _emit({"error": "ttl must be >= 0"}, 1)

    cap_id = hashlib.sha256(f"{args.scope}|{args.kind}|{args.name}".encode("utf-8")).hexdigest()[:12]
    valid_until = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if args.ttl > 0 else None
    conn = _connect(Path(args.db))
    conn.execute("BEGIN IMMEDIATE")
    prev = conn.execute("SELECT state FROM capabilities WHERE cap_id = ?", (cap_id,)).fetchone()
    if prev is not None and args.state != prev["state"]:
        allowed = CAPABILITY_TRANSITIONS.get(prev["state"], set())
        if args.state not in allowed:
            conn.execute("ROLLBACK")
            conn.close()
            return _emit({"error": "illegal_capability_transition", "from": prev["state"], "to": args.state, "allowed": sorted(allowed)}, 1)
    conn.execute(
        """
        INSERT INTO capabilities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(cap_id) DO UPDATE SET
            state=excluded.state,
            target=excluded.target,
            probe_evidence_id=excluded.probe_evidence_id,
            latency_ms=excluded.latency_ms,
            limitations=excluded.limitations,
            valid_until=excluded.valid_until,
            updated_at=excluded.updated_at
        """,
        (cap_id, args.name, args.kind, args.scope, args.state, args.target, args.probe_evidence or None, args.latency_ms, args.limitations, valid_until, now_iso),
    )
    conn.execute("COMMIT")
    conn.close()
    return _emit({"status": "recorded", "cap_id": cap_id, "name": args.name, "state": args.state, "valid_until": valid_until}, 0)


def cmd_lease(args: argparse.Namespace) -> int:
    """Transactional task lease coordination preventing concurrent conflicting mutations."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.lease_cmd == "list":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None or not _has_table(conn_ro, "leases"):
            if conn_ro is not None:
                conn_ro.close()
            return _emit({"task_id": args.task_id, "count": 0, "leases": []}, 0)
        rows = [dict(r) for r in conn_ro.execute("SELECT * FROM leases WHERE task_id = ? ORDER BY created_at DESC LIMIT 50", (args.task_id,)).fetchall()]
        conn_ro.close()
        for r in rows:
            r["effective_state"] = "EXPIRED" if (r["state"] == "ACTIVE" and r["expires_at"] <= now_iso) else r["state"]
        return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "leases": rows}, 0)

    err = _validate_payload(args.task_id, args.resource_key, args.owner)
    if err:
        return _emit({"error": err}, 1)
    if args.ttl <= 0:
        return _emit({"error": "lease ttl must be > 0"}, 1)
    if args.lease_cmd != "acquire" and not Path(args.db).exists():
        return _emit({"error": "lease_not_found"}, 1)

    conn = _connect(Path(args.db))
    exp = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute("BEGIN IMMEDIATE")
    conn.execute("UPDATE leases SET state = 'EXPIRED', updated_at = ? WHERE state = 'ACTIVE' AND expires_at <= ?", (now_iso, now_iso))

    if args.lease_cmd == "acquire":
        if not args.resource_key.strip() or not args.owner.strip():
            conn.execute("ROLLBACK")
            conn.close()
            return _emit({"error": "resource_key and owner required"}, 1)
        holder = conn.execute(
            "SELECT lease_id, owner_agent, expires_at FROM leases WHERE task_id = ? AND resource_key = ? AND state = 'ACTIVE'",
            (args.task_id, args.resource_key),
        ).fetchone()
        if holder and holder["owner_agent"] != args.owner:
            conn.execute("ROLLBACK")
            conn.close()
            return _emit({"error": "lease_conflict", "resource_key": args.resource_key, "held_by": holder["owner_agent"], "expires_at": holder["expires_at"]}, 1)
        if holder:
            conn.execute("UPDATE leases SET expires_at = ?, updated_at = ? WHERE lease_id = ?", (exp, now_iso, holder["lease_id"]))
            lid = holder["lease_id"]
        else:
            lid = str(uuid.uuid4())[:12]
            conn.execute("INSERT INTO leases VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?)", (lid, args.task_id, args.resource_key, args.owner, exp, now_iso, now_iso))
        conn.execute("COMMIT")
        conn.close()
        return _emit({"status": "acquired", "lease_id": lid, "task_id": args.task_id, "resource_key": args.resource_key, "owner": args.owner, "expires_at": exp}, 0)

    if not args.lease_id.strip():
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "lease_id required"}, 1)
    row = conn.execute("SELECT * FROM leases WHERE lease_id = ?", (args.lease_id,)).fetchone()
    if not row:
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "lease_not_found"}, 1)
    if row["task_id"] != args.task_id:
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "lease_task_mismatch", "expected_task_id": row["task_id"]}, 1)
    if not args.owner.strip() or row["owner_agent"] != args.owner:
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "unauthorized_lease_owner", "held_by": row["owner_agent"]}, 1)
    if row["state"] != "ACTIVE":
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": f"lease_not_active:{row['state']}"}, 1)
    if args.lease_cmd == "renew":
        conn.execute("UPDATE leases SET expires_at = ?, updated_at = ? WHERE lease_id = ?", (exp, now_iso, args.lease_id))
        new_state = "ACTIVE"
    elif args.lease_cmd == "release":
        conn.execute("UPDATE leases SET state = 'RELEASED', updated_at = ? WHERE lease_id = ?", (now_iso, args.lease_id))
        new_state = "RELEASED"
    else:
        conn.execute("UPDATE leases SET state = 'CANCELLED', updated_at = ? WHERE lease_id = ?", (now_iso, args.lease_id))
        new_state = "CANCELLED"
    conn.execute("COMMIT")
    conn.close()
    return _emit({"status": new_state.lower(), "lease_id": args.lease_id, "state": new_state}, 0)


def cmd_workspace(args: argparse.Namespace) -> int:
    """Global Cognitive Workspace sharing blackboard storage with dedup, retention & RO select."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.ws_cmd == "select":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None or not _has_table(conn_ro, "blackboard"):
            if conn_ro is not None:
                conn_ro.close()
            return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "entries": []}, 0)
        rows = [
            dict(r)
            for r in conn_ro.execute(
                "SELECT * FROM blackboard WHERE task_id = ? AND (? = '' OR entry_type = ?) AND (expires_at IS NULL OR expires_at > ?) ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (args.task_id, args.entry_type, args.entry_type, now_iso, max(1, min(args.limit, 100))),
            ).fetchall()
        ]
        conn_ro.close()
        return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "entries": rows}, 0)

    if args.ws_cmd == "prune":
        conn = _connect(Path(args.db))
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute("DELETE FROM blackboard WHERE task_id = ? AND expires_at IS NOT NULL AND expires_at <= ?", (args.task_id, now_iso))
        deleted = cur.rowcount
        if args.max_keep > 0:
            cur2 = conn.execute(
                "DELETE FROM blackboard WHERE task_id = ? AND entry_id NOT IN (SELECT entry_id FROM blackboard WHERE task_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?)",
                (args.task_id, args.task_id, args.max_keep),
            )
            deleted += cur2.rowcount
        conn.execute("COMMIT")
        conn.close()
        return _emit({"task_id": args.task_id, "pruned": deleted}, 0)

    if not args.content.strip():
        return _emit({"error": "workspace publish requires non-empty content"}, 1)
    err = _validate_payload(args.task_id, args.content, args.author)
    if err:
        return _emit({"error": err}, 1)
    conn = _connect(Path(args.db))
    exp = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if args.ttl > 0 else None
    conn.execute("BEGIN IMMEDIATE")
    dup = conn.execute(
        "SELECT entry_id FROM blackboard WHERE task_id = ? AND entry_type = ? AND content = ? AND (expires_at IS NULL OR expires_at > ?)",
        (args.task_id, args.entry_type or "finding", args.content, now_iso),
    ).fetchone()
    if dup:
        conn.execute("COMMIT")
        conn.close()
        return _emit({"status": "duplicate_skipped", "entry_id": dup["entry_id"]}, 0)
    eid = str(uuid.uuid4())[:12]
    conn.execute("INSERT INTO blackboard VALUES (?, ?, ?, ?, ?, ?, ?)", (eid, args.task_id, args.entry_type or "finding", args.author, args.content, now_iso, exp))
    conn.execute("COMMIT")
    conn.close()
    return _emit({"status": "published", "entry_id": eid, "task_id": args.task_id, "expires_at": exp}, 0)


def cmd_ledger(args: argparse.Namespace) -> int:
    """Decision Intelligence Ledger separating reasoning quality from outcome luck."""
    if args.led_cmd == "query":
        conn_ro = _connect_ro(Path(args.db))
        if conn_ro is None or not _has_table(conn_ro, "decision_ledger"):
            if conn_ro is not None:
                conn_ro.close()
            return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "records": []}, 0)
        rows = [
            dict(r)
            for r in conn_ro.execute(
                "SELECT * FROM decision_ledger WHERE (? = '' OR task_id = ?) ORDER BY created_at DESC LIMIT 50",
                (args.task_id, args.task_id),
            ).fetchall()
        ]
        conn_ro.close()
        return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "records": rows}, 0)

    now_iso = _now_iso()
    if args.led_cmd == "record":
        if not args.task_id.strip() or not args.decision.strip():
            return _emit({"error": "task_id and decision must be non-empty"}, 1)
        if not math.isfinite(args.predicted):
            return _emit({"error": "predicted must be finite"}, 1)
        err = _validate_payload(args.task_id, args.decision, args.evidence_refs, args.action)
        if err:
            return _emit({"error": err}, 1)
        did = str(uuid.uuid4())[:12]
        conn = _connect(Path(args.db))
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT INTO decision_ledger VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, NULL, ?, NULL)",
            (did, args.task_id, args.decision, args.evidence_refs, args.predicted, args.action or "pending", args.reasoning_quality, now_iso),
        )
        conn.execute("COMMIT")
        conn.close()
        return _emit({"status": "recorded", "decision_id": did, "reasoning_quality": args.reasoning_quality}, 0)

    if not args.decision_id.strip() or not args.outcome_quality:
        return _emit({"error": "decision_id and explicit outcome_quality (success|partial|failure) required"}, 1)
    if not math.isfinite(args.actual):
        return _emit({"error": "actual must be finite"}, 1)
    err = _validate_payload(args.decision_id, args.lesson)
    if err:
        return _emit({"error": err}, 1)
    if not Path(args.db).exists():
        return _emit({"error": "decision_not_found"}, 1)
    conn = _connect(Path(args.db))
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT predicted_outcome, reasoning_quality FROM decision_ledger WHERE decision_id = ?", (args.decision_id,)).fetchone()
    if not row:
        conn.execute("ROLLBACK")
        conn.close()
        return _emit({"error": "decision_not_found"}, 1)
    pred_err = round(abs(float(args.actual) - float(row["predicted_outcome"])), 4)
    conn.execute(
        "UPDATE decision_ledger SET actual_outcome = ?, prediction_error = ?, outcome_quality = ?, lesson = ?, resolved_at = ? WHERE decision_id = ?",
        (args.actual, pred_err, args.outcome_quality, args.lesson or "None", now_iso, args.decision_id),
    )
    conn.execute("COMMIT")
    conn.close()
    return _emit(
        {
            "status": "resolved",
            "decision_id": args.decision_id,
            "prediction_error": pred_err,
            "reasoning_quality": row["reasoning_quality"],
            "outcome_quality": args.outcome_quality,
            "distinguishes_reasoning_from_luck": True,
        },
        0,
    )


def cmd_telemetry(args: argparse.Namespace) -> int:
    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None:
        if args.task_id:
            return _emit(
                {
                    "derived_from": "journal_events_and_evidence",
                    "read_only": True,
                    "task_id": args.task_id,
                    "state": None,
                    "events": 0,
                    "attempts": 0,
                    "blocked_or_failed_transitions": 0,
                    "evidence_total": 0,
                    "evidence_stale": 0,
                },
                0,
            )
        return _emit(
            {
                "derived_from": "journal_events_and_evidence",
                "read_only": True,
                "total_tasks": 0,
                "completed_tasks": 0,
                "total_events": 0,
                "stale_evidence": 0,
            },
            0,
        )
    with closing_conn(conn_ro) as conn:
        has_ev = _has_table(conn, "events")
        has_evi = _has_table(conn, "evidence")
        has_proj = _has_table(conn, "task_projections")
        if args.task_id:
            ev_count = conn.execute("SELECT COUNT(*) FROM events WHERE task_id = ?", (args.task_id,)).fetchone()[0] if has_ev else 0
            attempts = conn.execute("SELECT COUNT(DISTINCT attempt_id) FROM events WHERE task_id = ?", (args.task_id,)).fetchone()[0] if has_ev else 0
            failures = conn.execute("SELECT COUNT(*) FROM events WHERE task_id = ? AND new_state IN ('BLOCKED','FAILED')", (args.task_id,)).fetchone()[0] if has_ev else 0
            ev_total = conn.execute("SELECT COUNT(*) FROM evidence WHERE task_id = ?", (args.task_id,)).fetchone()[0] if has_evi else 0
            ev_stale = conn.execute("SELECT COUNT(*) FROM evidence WHERE task_id = ? AND freshness = 'stale'", (args.task_id,)).fetchone()[0] if has_evi else 0
            proj = conn.execute("SELECT state, revision FROM task_projections WHERE task_id = ?", (args.task_id,)).fetchone() if has_proj else None
            return _emit(
                {
                    "derived_from": "journal_events_and_evidence",
                    "read_only": True,
                    "task_id": args.task_id,
                    "state": proj["state"] if proj else None,
                    "events": ev_count,
                    "attempts": attempts,
                    "blocked_or_failed_transitions": failures,
                    "evidence_total": ev_total,
                    "evidence_stale": ev_stale,
                },
                0,
            )
        tasks = conn.execute("SELECT COUNT(*) FROM task_projections").fetchone()[0] if has_proj else 0
        completed = conn.execute("SELECT COUNT(*) FROM task_projections WHERE state = 'COMPLETED'").fetchone()[0] if has_proj else 0
        ev_count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] if has_ev else 0
        ev_stale = conn.execute("SELECT COUNT(*) FROM evidence WHERE freshness = 'stale'").fetchone()[0] if has_evi else 0
    return _emit(
        {
            "derived_from": "journal_events_and_evidence",
            "read_only": True,
            "total_tasks": tasks,
            "completed_tasks": completed,
            "total_events": ev_count,
            "stale_evidence": ev_stale,
        },
        0,
    )


def cmd_export(args: argparse.Namespace) -> int:
    conn_ro = _connect_ro(Path(args.db))
    if conn_ro is None:
        return _emit({"task_id": args.task_id, "read_only": True, "events": [], "evidence": []}, 0)
    with closing_conn(conn_ro) as conn:
        events = [dict(r) for r in conn.execute("SELECT * FROM events WHERE task_id = ? ORDER BY sequence_number ASC", (args.task_id,)).fetchall()] if _has_table(conn, "events") else []
        ev = [dict(r) for r in conn.execute("SELECT * FROM evidence WHERE task_id = ?", (args.task_id,)).fetchall()] if _has_table(conn, "evidence") else []
    return _emit({"task_id": args.task_id, "read_only": True, "events": events, "evidence": ev}, 0)


def _v14_import_dir() -> None:
    sc_dir = str(Path(__file__).resolve().parent)
    if sc_dir not in sys.path:
        sys.path.insert(0, sc_dir)


def cmd_temporal_state(args: argparse.Namespace) -> int:
    """V14 Domain 1 Persistent Append-Only Temporal World-State Registry & Reconstruction inside journal.db."""
    _v14_import_dir()
    from v14 import evaluate_temporal_world_state

    if args.ts_cmd in ("history", "reconstruct"):
        conn_ro = _connect_ro(Path(args.db))
        try:
            if conn_ro is None or not _has_table(conn_ro, "temporal_states"):
                return _emit({"valid": True, "read_only": True, "db_exists": conn_ro is not None, "task_id": args.task_id, "states": [], "history_preserved": True}, 0)
            q = "SELECT * FROM temporal_states WHERE task_id = ?"
            params: List[Any] = [args.task_id]
            if getattr(args, "entity", "").strip():
                q += " AND entity = ?"
                params.append(args.entity.strip())
            q += " ORDER BY observed_at ASC, version ASC, created_at ASC"
            rows = [dict(r) for r in conn_ro.execute(q, params).fetchall()]
        finally:
            if conn_ro is not None:
                conn_ro.close()
        if args.ts_cmd == "history":
            return _emit({"valid": True, "read_only": True, "task_id": args.task_id, "count": len(rows), "states": rows, "history_preserved": True}, 0)
        if not rows:
            return _emit({"valid": True, "read_only": True, "task_id": args.task_id, "initial_state": None, "previous_state": None, "current_known_state": None, "state_deltas": [], "predicted_future_states": [], "simulated_states": [], "history_preserved": True}, 0)
        hist_spec = [
            {
                "state_id": r["state_id"], "entity": r["entity"], "epistemic_class": r["epistemic_class"],
                "observed_at": r["observed_at"], "version": int(r["version"]), "attributes": json.loads(r["attributes_json"] or "{}"),
            }
            for r in rows
        ]
        res = evaluate_temporal_world_state({"action": "reconstruct", "task_id": args.task_id, "history": hist_spec})
        res["read_only"] = True
        return _emit(res, 0 if res.get("valid", False) else 1)

    # record append-only state (never overwrites existing state_id or trusts spoofed previous_state)
    from v11._common import loads_strict_json
    try:
        spec = loads_strict_json(args.spec, "temporal-state JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    perr = _validate_payload(json.dumps(spec, sort_keys=True, allow_nan=False), max_bytes=16384)
    if perr:
        return _emit({"valid": False, "error": perr}, 1)

    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")
        task_id = str(spec.get("task_id", "")).strip()
        entity = str(spec.get("entity", "")).strip()
        if task_id and entity:
            prev_row = conn.execute(
                "SELECT state_id, epistemic_class, version, attributes_json FROM temporal_states WHERE task_id = ? AND entity = ? ORDER BY version DESC LIMIT 1",
                (task_id, entity),
            ).fetchone()
            if prev_row:
                caller_prev = spec.get("previous_state")
                if isinstance(caller_prev, dict):
                    if (
                        str(caller_prev.get("state_id", "")) != str(prev_row["state_id"])
                        or str(caller_prev.get("epistemic_class", "")).lower() != str(prev_row["epistemic_class"]).lower()
                        or caller_prev.get("version") != int(prev_row["version"])
                    ):
                        conn.execute("ROLLBACK")
                        return _emit({"valid": False, "error": "spoofed_or_conflicting_previous_state_rejected", "history_preserved": True}, 1)
                spec = dict(spec)
                spec["previous_state"] = {
                    "state_id": prev_row["state_id"],
                    "epistemic_class": prev_row["epistemic_class"],
                    "version": int(prev_row["version"]),
                    "attributes": json.loads(prev_row["attributes_json"] or "{}"),
                }
                if conn.execute(
                    "SELECT 1 FROM temporal_states WHERE task_id = ? AND entity = ? AND epistemic_class = 'observed' LIMIT 1",
                    (task_id, entity),
                ).fetchone():
                    spec["entity_previously_observed"] = True
        try:
            res = evaluate_temporal_world_state(spec)
        except ValueError as exc:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            conn.execute("ROLLBACK")
            return _emit(res, 1)

        dup = conn.execute("SELECT 1 FROM temporal_states WHERE state_id = ?", (res["state_id"],)).fetchone()
        if dup:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "cannot_overwrite_existing_historical_state_id", "history_preserved": True}, 1)

        conn.execute(
            "INSERT INTO temporal_states VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                res["state_id"], res["task_id"], res["entity"], res["epistemic_class"],
                res["observed_at"], res["valid_until"], res["source_reliability"], res["confidence"],
                res["version"], res["previous_state_id"], json.dumps(res["attributes"], allow_nan=False),
                json.dumps(res["supporting_evidence"]), json.dumps(res["contradicting_evidence"]),
                json.dumps(res["consistency_issues"]), _now_iso(),
            ),
        )
        conn.execute("COMMIT")
        return _emit(res, 0)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _emit({"valid": False, "error": f"temporal_state_error:{exc}"}, 1)
    finally:
        conn.close()


def cmd_predict_model(args: argparse.Namespace) -> int:
    """V14 Domain 2 & Part III Predictive Model Registry & Prediction Comparison inside journal.db."""
    _v14_import_dir()
    from v14 import run_prediction_engine

    if args.pm_cmd in ("status", "select"):
        conn_ro = _connect_ro(Path(args.db))
        try:
            if args.pm_cmd == "status":
                if conn_ro is None or not _has_table(conn_ro, "predictive_models"):
                    return _emit({"valid": True, "read_only": True, "models": [], "predictions": []}, 0)
                mods = [dict(r) for r in conn_ro.execute("SELECT model_id, version, model_type, domain, lifecycle_state, baseline_error, current_error, eval_count, retired_reason FROM predictive_models ORDER BY updated_at DESC").fetchall()]
                preds = [dict(r) for r in conn_ro.execute("SELECT prediction_id, model_id, model_version, task_id, horizon, predicted_value, actual_value, abs_error, drift_flagged FROM prediction_records ORDER BY created_at DESC LIMIT 20").fetchall()]
                return _emit({"valid": True, "read_only": True, "models": mods, "predictions": preds}, 0)
            # select best validated/active model with simplicity baseline tie-break
            if conn_ro is None or not _has_table(conn_ro, "predictive_models"):
                return _emit({"valid": False, "read_only": True, "error": "no_predictive_models_registered"}, 1)
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM predictive_models WHERE domain = ?", (args.domain,)).fetchall()]
        finally:
            if conn_ro is not None:
                conn_ro.close()
        cands = []
        for r in rows:
            sp = json.loads(r["spec_json"] or "{}")
            err_val = r["current_error"] if r["current_error"] is not None else (r["baseline_error"] if r["baseline_error"] is not None else 0.1)
            cands.append({
                "model_id": r["model_id"], "domain": r["domain"], "lifecycle_state": r["lifecycle_state"],
                "validation_error": float(err_val),
                "compute_cost": float(sp.get("compute_cost", 0.1)),
                "complexity_rank": int(sp.get("complexity_rank", 1)),
                "input_compatible": True, "fresh": True,
            })
        res = run_prediction_engine({"action": "select", "domain": args.domain, "candidates": cands})
        res["read_only"] = True
        return _emit(res, 0 if res.get("valid", False) else 1)

    from v11._common import finite_float, loads_strict_json, strict_bool

    try:
        spec = loads_strict_json(args.spec, "predict-model JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    perr = _validate_payload(json.dumps(spec, sort_keys=True, allow_nan=False), max_bytes=16384)
    if perr:
        return _emit({"valid": False, "error": perr}, 1)

    if args.pm_cmd != "register" and not Path(args.db).exists():
        return _emit({"valid": False, "error": "model_not_found"}, 1)

    now_iso = _now_iso()
    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")

        if args.pm_cmd == "register":
            try:
                b_err = finite_float(spec, "baseline_error", 0.1)
                if b_err < 0.0:
                    raise ValueError("baseline_error must be >= 0.0")
                s2 = dict(spec, action="register", initial_registration=True)
                res = run_prediction_engine(s2)
            except ValueError as exc:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": str(exc)}, 1)
            if not res.get("valid", False):
                conn.execute("ROLLBACK")
                return _emit(res, 1)
            old = conn.execute("SELECT lifecycle_state FROM predictive_models WHERE model_id = ?", (res["model_id"],)).fetchone()
            if old:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_overwrite_existing_predictive_model_use_promote_or_new_id"}, 1)
            conn.execute(
                "INSERT INTO predictive_models VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, '', ?, ?)",
                (res["model_id"], res["version"], res["model_type"], res["domain"], res["lifecycle_state"], res["horizon"], b_err, b_err, json.dumps(spec, allow_nan=False), now_iso, now_iso),
            )
            conn.execute("COMMIT")
            return _emit(res, 0)

        if args.pm_cmd == "promote":
            mid = str(spec.get("model_id", "")).strip()
            row = conn.execute("SELECT * FROM predictive_models WHERE model_id = ?", (mid,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "model_not_found"}, 1)
            if row["lifecycle_state"] == "RETIRED":
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_modify_retired_model"}, 1)
            base_spec = json.loads(row["spec_json"] or "{}")
            # Require fresh validation/held-out proof when promoting out of DEGRADED or RECALIBRATION
            if row["lifecycle_state"] in ("DEGRADED", "RECALIBRATION"):
                for k_stale in ("has_validation_data", "held_out_compared", "baseline_compared"):
                    base_spec.pop(k_stale, None)
            req = {**base_spec, **spec, "action": "register", "lifecycle_state": row["lifecycle_state"], "model_id": mid, "model_type": row["model_type"], "domain": row["domain"], "version": int(row["version"]), "horizon": int(row["horizon"])}
            try:
                res = run_prediction_engine(req)
            except ValueError as exc:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": str(exc)}, 1)
            if not res.get("valid", False):
                conn.execute("ROLLBACK")
                return _emit(res, 1)
            new_ver = int(row["version"]) + (1 if res["lifecycle_state"] == "ACTIVE" else 0)
            ret_reason = str(spec.get("retirement_reason", "")) if res["lifecycle_state"] == "RETIRED" else row["retired_reason"]
            conn.execute(
                "UPDATE predictive_models SET lifecycle_state=?, version=?, retired_reason=?, updated_at=? WHERE model_id=?",
                (res["lifecycle_state"], new_ver, ret_reason, now_iso, mid),
            )
            res["version"] = new_ver
            conn.execute("COMMIT")
            return _emit(res, 0)

        if args.pm_cmd == "predict":
            mid = str(spec.get("model_id", "")).strip()
            row = conn.execute("SELECT * FROM predictive_models WHERE model_id = ?", (mid,)).fetchone()
            if not row or row["lifecycle_state"] in ("RETIRED", "DEGRADED"):
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "model_missing_degraded_or_retired", "is_observation": False}, 1)
            try:
                if "predicted_value" not in spec:
                    raise ValueError("predict-model predict requires finite numeric predicted_value")
                p_num = finite_float(spec, "predicted_value", 0.0)
                lo_v = finite_float(spec, "interval_lo", p_num) if spec.get("interval_lo") is not None else None
                hi_v = finite_float(spec, "interval_hi", p_num) if spec.get("interval_hi") is not None else None
                if lo_v is not None and hi_v is not None and hi_v < lo_v:
                    raise ValueError("interval_hi < interval_lo")
                s2 = dict(spec, action="predict", model_version=int(row["version"]), model_type=row["model_type"])
                res = run_prediction_engine(s2)
            except ValueError as exc:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": str(exc)}, 1)
            if not res.get("valid", False):
                conn.execute("ROLLBACK")
                return _emit(res, 1)
            dup_p = conn.execute("SELECT 1 FROM prediction_records WHERE prediction_id = ?", (res["prediction_id"],)).fetchone()
            if dup_p:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "duplicate_prediction_id_cannot_overwrite_forecast"}, 1)
            conn.execute(
                "INSERT INTO prediction_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, 0, ?, NULL)",
                (
                    res["prediction_id"], mid, int(row["version"]), str(spec.get("task_id", "task_default")),
                    res["proposed_action"], res["horizon"], json.dumps(res["expected_state"], allow_nan=False), p_num,
                    lo_v, hi_v, now_iso,
                ),
            )
            conn.execute("COMMIT")
            return _emit(res, 0)

        # resolve prediction against actual observation without mutating or forging predicted_value
        pid = str(spec.get("prediction_id", "")).strip()
        prow = conn.execute("SELECT * FROM prediction_records WHERE prediction_id = ?", (pid,)).fetchone()
        if not prow:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "prediction_not_found"}, 1)
        if prow["resolved_at"] is not None:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "historical_prediction_already_resolved_preserve_immutability"}, 1)
        if prow["predicted_value"] is None:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "stored_prediction_missing_numeric_forecast"}, 1)
        try:
            act_v = finite_float(spec, "actual_value", 0.0)
            prob_flag = strict_bool(spec, "probabilistic_predictions", False)
        except ValueError as exc:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": str(exc)}, 1)
        obs_item: Dict[str, Any] = {"predicted": float(prow["predicted_value"]), "actual": act_v}
        if prow["interval_lo"] is not None and prow["interval_hi"] is not None:
            obs_item["interval_lo"] = float(prow["interval_lo"])
            obs_item["interval_hi"] = float(prow["interval_hi"])
        mrow = conn.execute("SELECT * FROM predictive_models WHERE model_id = ?", (prow["model_id"],)).fetchone()
        b_mae = float(mrow["baseline_error"]) if mrow else 0.1
        try:
            res = run_prediction_engine({
                "action": "compare", "model_id": prow["model_id"], "model_version": int(prow["model_version"]),
                "prediction_id": pid, "horizon": int(prow["horizon"]),
                "observations": [obs_item], "baseline_mae": b_mae,
                "probabilistic_predictions": prob_flag,
            })
        except ValueError as exc:
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": str(exc)}, 1)
        abs_err_v = float(res["abs_error"])
        if not math.isfinite(abs_err_v):
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "prediction_error_non_finite_aborted"}, 1)
        drift_flag = 1 if res.get("drift_detected", False) else 0
        if mrow:
            new_cnt = int(mrow["eval_count"]) + 1
            new_err = round(((float(mrow["current_error"]) * int(mrow["eval_count"])) + abs_err_v) / new_cnt, 6)
            if not math.isfinite(new_err):
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "rolling_error_non_finite_aborted"}, 1)
            nxt_state = "DEGRADED" if (drift_flag and mrow["lifecycle_state"] in ("ACTIVE", "MONITORED")) else mrow["lifecycle_state"]
        conn.execute(
            "UPDATE prediction_records SET actual_value=?, abs_error=?, drift_flagged=?, resolved_at=? WHERE prediction_id=?",
            (act_v, abs_err_v, drift_flag, now_iso, pid),
        )
        if mrow:
            conn.execute(
                "UPDATE predictive_models SET current_error=?, eval_count=?, lifecycle_state=?, updated_at=? WHERE model_id=?",
                (new_err, new_cnt, nxt_state, now_iso, prow["model_id"]),
            )
        conn.execute("COMMIT")
        return _emit(res, 0)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _emit({"valid": False, "error": f"predict_model_error:{exc}"}, 1)
    finally:
        conn.close()


def cmd_knowledge(args: argparse.Namespace) -> int:
    """V15 Domain 1 Persistent Typed Knowledge Substrate & Relationships inside single journal.db."""
    _v14_import_dir()
    from v15 import KNOWLEDGE_RELATIONS, evaluate_knowledge_record

    if args.kn_cmd == "query":
        conn_ro = _connect_ro(Path(args.db))
        try:
            if conn_ro is None or not _has_table(conn_ro, "knowledge_records"):
                return _emit({"valid": True, "read_only": True, "count": 0, "records": [], "relations": []}, 0)
            q = "SELECT * FROM knowledge_records WHERE 1=1"
            params: List[Any] = []
            if args.domain.strip():
                q += " AND domain = ?"
                params.append(args.domain.strip())
            if args.knowledge_type.strip():
                q += " AND knowledge_type = ?"
                params.append(args.knowledge_type.strip())
            q += " ORDER BY created_at DESC, version DESC LIMIT 50"
            recs = [dict(r) for r in conn_ro.execute(q, params).fetchall()]
            rels = [dict(r) for r in conn_ro.execute("SELECT * FROM knowledge_relations ORDER BY created_at DESC LIMIT 100").fetchall()] if _has_table(conn_ro, "knowledge_relations") else []
            return _emit({"valid": True, "read_only": True, "count": len(recs), "records": recs, "relations": rels}, 0)
        finally:
            if conn_ro is not None:
                conn_ro.close()

    from v11._common import loads_strict_json
    try:
        spec = loads_strict_json(args.spec, "knowledge JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    perr = _validate_payload(json.dumps(spec, sort_keys=True, allow_nan=False), max_bytes=16384)
    if perr:
        return _emit({"valid": False, "error": perr}, 1)

    now_iso = _now_iso()
    if args.kn_cmd == "relate":
        sid = str(spec.get("source_id", "")).strip()
        rtype = str(spec.get("relation_type", "")).strip().upper()
        tid = str(spec.get("target_id", "")).strip()
        prov = str(spec.get("provenance", "explicit_relation")).strip()
        if not sid or not tid or rtype not in KNOWLEDGE_RELATIONS:
            return _emit({"valid": False, "error": f"invalid source_id/target_id/relation_type {rtype!r}"}, 1)
    else:
        try:
            res = evaluate_knowledge_record(spec)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")

        if args.kn_cmd == "relate":
            rid = f"krel_{hashlib.sha256(f'{sid}:{rtype}:{tid}'.encode('utf-8')).hexdigest()[:10]}"
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_relations VALUES (?, ?, ?, ?, ?, ?)",
                (rid, sid, rtype, tid, prov, now_iso),
            )
            conn.execute("COMMIT")
            return _emit({"valid": True, "rel_id": rid, "source_id": sid, "relation_type": rtype, "target_id": tid, "provenance": prov}, 0)

        # record typed knowledge record append-only preserving all historical versions
        dup = conn.execute("SELECT MAX(version) AS max_ver FROM knowledge_records WHERE record_id = ?", (res["record_id"],)).fetchone()
        if dup and dup["max_ver"] is not None and int(dup["max_ver"]) >= int(res["version"]):
            conn.execute("ROLLBACK")
            return _emit({"valid": False, "error": "cannot_overwrite_knowledge_record_with_same_or_lower_version", "provenance_preserved": True}, 1)

        conn.execute(
            "INSERT INTO knowledge_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                res["record_id"], res["knowledge_type"], res["proposition"], res["domain"],
                res["source"], res["provenance"], json.dumps(res["supporting_evidence"]),
                json.dumps(res["contradicting_evidence"]), json.dumps(res["assumptions"]),
                json.dumps(res["applicability_conditions"]), res["validity_period"],
                res["confidence"], res["verification_classification"], int(res["version"]),
                res["review_status"], res["limitations"], now_iso,
            ),
        )
        for rel in res["relations"]:
            raw_rel_key = f"{res['record_id']}:{rel['relation_type']}:{rel['target_id']}"
            rel_id = f"krel_{hashlib.sha256(raw_rel_key.encode('utf-8')).hexdigest()[:10]}"
            conn.execute(
                "INSERT OR IGNORE INTO knowledge_relations VALUES (?, ?, ?, ?, ?, ?)",
                (rel_id, res["record_id"], rel["relation_type"], rel["target_id"], res["provenance"], now_iso),
            )
        conn.execute("COMMIT")
        return _emit(res, 0)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _emit({"valid": False, "error": f"knowledge_record_error:{exc}"}, 1)
    finally:
        conn.close()


def cmd_decision_state(args: argparse.Namespace) -> int:
    """V16 Part VI & VIII Persistent Decision Records & Drift Monitoring inside single journal.db."""
    _v14_import_dir()
    from v11._common import any_secret_text, loads_strict_json, req_str, strict_int
    from v16 import evaluate_commitment_gate, evaluate_decision_monitoring

    if args.ds_cmd == "query":
        conn_ro = _connect_ro(Path(args.db))
        try:
            if conn_ro is None or not _has_table(conn_ro, "decision_records_v16"):
                return _emit({"valid": True, "read_only": True, "count": 0, "decisions": [], "monitoring": []}, 0)
            q = "SELECT * FROM decision_records_v16 WHERE 1=1"
            mq = "SELECT * FROM decision_monitoring_v16 WHERE 1=1"
            params: List[Any] = []
            mparams: List[Any] = []
            if args.decision_id.strip():
                did_q = args.decision_id.strip()
                q += " AND decision_id = ?"
                params.append(did_q)
                mq += " AND decision_id = ?"
                mparams.append(did_q)
            q += " ORDER BY created_at DESC, version DESC LIMIT 50"
            mq += " ORDER BY created_at DESC LIMIT 100"
            recs = [dict(r) for r in conn_ro.execute(q, params).fetchall()]
            mons = [dict(r) for r in conn_ro.execute(mq, mparams).fetchall()] if _has_table(conn_ro, "decision_monitoring_v16") else []
            return _emit({"valid": True, "read_only": True, "count": len(recs), "decisions": recs, "monitoring": mons}, 0)
        finally:
            if conn_ro is not None:
                conn_ro.close()

    try:
        spec = loads_strict_json(args.spec, "decision-state JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if any_secret_text(spec):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)
    perr = _validate_payload(json.dumps(spec, sort_keys=True, allow_nan=False), max_bytes=16384)
    if perr:
        return _emit({"valid": False, "error": perr}, 1)

    now_iso = _now_iso()
    if args.ds_cmd == "record":
        try:
            parent_obj = req_str(spec, "parent_objective")
            gate_in = dict(spec, current_stage=spec.get("current_stage", "DISCOVERED"), target_stage=spec.get("target_stage", "FORMALIZED"))
            res = evaluate_commitment_gate(gate_in)
            from efficiency import finite_float
            exp_eff = finite_float(spec, "expected_effect", 0.0)
            exp_cost = finite_float(spec, "expected_cost", 0.0)
            version = strict_int(spec, "version", 1, min_val=1)
            if exp_cost < 0.0:
                raise ValueError("expected_cost >= 0 required")
        except (ValueError, OverflowError, TypeError) as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

        conn = _connect(Path(args.db))
        try:
            conn.execute("BEGIN IMMEDIATE")
            dup = conn.execute("SELECT MAX(version) AS max_ver FROM decision_records_v16 WHERE decision_id = ?", (res["decision_id"],)).fetchone()
            if dup and dup["max_ver"] is not None and int(dup["max_ver"]) >= version:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_overwrite_decision_record_with_same_or_lower_version"}, 1)
            conn.execute(
                "INSERT INTO decision_records_v16 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (res["decision_id"], version, parent_obj, res["reversibility"], res["commitment_stage"], exp_eff, exp_cost, json.dumps({"expected_effect": exp_eff, "expected_cost": exp_cost}, sort_keys=True), now_iso),
            )
            conn.execute("COMMIT")
            res["version"] = version
            res["original_prediction_preserved"] = True
            return _emit(res, 0)
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"decision_state_db_error:{exc}"}, 1)
        finally:
            conn.close()

    # monitor prediction vs observed outcome preserving original prediction
    try:
        res = evaluate_decision_monitoring(spec)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not res.get("valid", False):
        return _emit(res, 1)

    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")
        mid = f"dmon_{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO decision_monitoring_v16 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (mid, res["decision_id"], res["observed_effect"], res["actual_cost"], 1 if res["drift_detected"] else 0, 1 if res["reconsideration_triggered"] else 0, 1 if res["oscillation_blocked"] else 0, json.dumps(res["material_triggers"]), now_iso),
        )
        conn.execute("COMMIT")
        res["monitor_id"] = mid
        return _emit(res, 0)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _emit({"valid": False, "error": f"decision_monitor_db_error:{exc}"}, 1)
    finally:
        conn.close()



def cmd_assurance_event(args: argparse.Namespace) -> int:
    """V17 Domain 5 Persistent Runtime Invariant & Fault Containment Events inside single journal.db."""
    _v14_import_dir()
    from v11._common import any_secret_text, loads_strict_json
    from v17 import evaluate_runtime_invariants

    if args.ae_cmd == "query":
        conn_ro = _connect_ro(Path(args.db))
        try:
            if conn_ro is None or not _has_table(conn_ro, "assurance_events_v17"):
                return _emit({"valid": True, "read_only": True, "count": 0, "events": []}, 0)
            q = "SELECT * FROM assurance_events_v17 WHERE 1=1"
            params: List[Any] = []
            if args.boundary.strip():
                q += " AND boundary = ?"
                params.append(args.boundary.strip().lower())
            q += " ORDER BY created_at DESC LIMIT 50"
            rows = [dict(r) for r in conn_ro.execute(q, params).fetchall()]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "events": rows}, 0)
        finally:
            if conn_ro is not None:
                conn_ro.close()

    try:
        spec = loads_strict_json(args.spec, "assurance-event JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if any_secret_text(spec):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)
    perr = _validate_payload(json.dumps(spec, sort_keys=True, allow_nan=False), max_bytes=16384)
    if perr:
        return _emit({"valid": False, "error": perr}, 1)

    try:
        res = evaluate_runtime_invariants(spec)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if "violations_detected" not in res:
        return _emit(res, 1)

    now_iso = _now_iso()
    conn = _connect(Path(args.db))
    try:
        conn.execute("BEGIN IMMEDIATE")
        eid = f"aev_{uuid.uuid4().hex[:10]}"
        conn.execute(
            "INSERT INTO assurance_events_v17 VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, res["boundary"], res["monitor_id"], json.dumps(res["violations_detected"]), 1 if res["unsafe_continuation_blocked"] else 0, 1 if res["fault_isolated"] else 0, 1 if res["security_rule_untouched"] else 0, now_iso),
        )
        conn.execute("COMMIT")
        res["event_id"] = eid
        return _emit(res, 0 if res.get("valid", False) else 1)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        return _emit({"valid": False, "error": f"assurance_event_db_error:{exc}"}, 1)
    finally:
        conn.close()


def main() -> int:
    p = argparse.ArgumentParser(prog="apex-journal.py", description="APEX SINGULARITY Event Journal & Evidence Registry")
    p.add_argument("--db", default=str(_default_db_path()))
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_a = sub.add_parser("append")
    sp_a.add_argument("--task-id", required=True)
    sp_a.add_argument("--attempt-id", default="att-1")
    sp_a.add_argument("--event-type", default="TASK_LIFECYCLE", choices=list(UNIFIED_EVENT_TYPES))
    sp_a.add_argument("--to", dest="new_state", required=True, choices=sorted(TASK_TRANSITIONS.keys()))
    sp_a.add_argument("--actor", default="primary_agent")
    sp_a.add_argument("--expected-rev", type=int, required=True)
    sp_a.add_argument("--idempotency-key", required=True)
    sp_a.add_argument("--evidence-refs", default="[]")
    sp_a.add_argument("--metadata", default="{}")
    sp_a.set_defaults(func=cmd_append)

    sp_v = sub.add_parser("verify")
    sp_v.add_argument("--task-id", required=True)
    sp_v.set_defaults(func=cmd_verify)

    sp_r = sub.add_parser("rebuild")
    sp_r.add_argument("--task-id", required=True)
    sp_r.set_defaults(func=cmd_rebuild)

    sp_e = sub.add_parser("evidence")
    sp_e.add_argument("ev_cmd", choices=["add", "check"])
    sp_e.add_argument("--task-id", required=True)
    sp_e.add_argument("--claim", default="")
    sp_e.add_argument("--type", default="unit")
    sp_e.add_argument("--source", default="local")
    sp_e.add_argument("--artifact", default="")
    sp_e.add_argument("--env", default="local")
    sp_e.add_argument("--test-cmd", default="")
    sp_e.add_argument("--result", default="")
    sp_e.add_argument("--limitations", default="None")
    sp_e.set_defaults(func=cmd_evidence)

    sp_x = sub.add_parser("export")
    sp_x.add_argument("--task-id", required=True)
    sp_x.set_defaults(func=cmd_export)

    sp_m = sub.add_parser("memory", help="Scoped memory fabric (7+ categories)")
    sp_m.add_argument("mem_cmd", choices=["put", "query", "invalidate", "consolidate", "export", "prune"])
    sp_m.add_argument("--memory-type", default="", choices=["", "perceptual", "working", "episodic", "semantic", "procedural", "strategic", "environmental", "metacognitive", "predictive"])
    sp_m.add_argument("--scope", default="project:default")
    sp_m.add_argument("--key", default="")
    sp_m.add_argument("--fts", default="", help="Optional SQLite FTS5 query string")
    sp_m.add_argument("--content", default="")
    sp_m.add_argument("--provenance", default="observed")
    sp_m.add_argument("--confidence", default="observed", choices=["observed", "verified", "inferred", "assumed"])
    sp_m.add_argument("--ttl", type=int, default=None, help="TTL in seconds (working defaults to 3600)")
    sp_m.add_argument("--supersede", action="store_true")
    sp_m.add_argument("--approved", action="store_true", help="Required for global strategic memory")
    sp_m.set_defaults(func=cmd_memory)

    sp_kg = sub.add_parser("kg", help="Temporal knowledge graph edges")
    sp_kg.add_argument("kg_cmd", choices=["put", "query", "invalidate"])
    sp_kg.add_argument("--scope", default="project:default")
    sp_kg.add_argument("--subject", default="")
    sp_kg.add_argument("--predicate", default="")
    sp_kg.add_argument("--object", default="")
    sp_kg.add_argument("--valid-from", default="")
    sp_kg.add_argument("--valid-to", default="")
    sp_kg.add_argument("--confidence", default="observed", choices=["observed", "verified", "inferred", "assumed"])
    sp_kg.add_argument("--provenance", default="observed")
    sp_kg.set_defaults(func=cmd_kg)

    sp_mc = sub.add_parser("metacog", help="Derive 3-level recursive metacognitive audit summary")
    sp_mc.add_argument("--level", default="all", choices=["all", "task", "strategy", "architecture"])
    sp_mc.set_defaults(func=cmd_metacog)

    sp_bl = sub.add_parser("belief", help="Evidence-backed BeliefRecord & revision history management")
    sp_bl.add_argument("b_cmd", choices=["upsert", "query", "history"])
    sp_bl.add_argument("--belief-id", default="")
    sp_bl.add_argument("--scope", default="project:default")
    sp_bl.add_argument("--claim", default="")
    sp_bl.add_argument("--status", default="HYPOTHESIS", choices=list(BELIEF_STATUSES))
    sp_bl.add_argument("--epistemic-class", default="")
    sp_bl.add_argument("--supporting", default="")
    sp_bl.add_argument("--contradicting", default="")
    sp_bl.add_argument("--provenances", default="")
    sp_bl.add_argument("--reliability", default="medium", choices=["high", "medium", "low"])
    sp_bl.add_argument("--valid-until", default="")
    sp_bl.add_argument("--deps", default="[]")
    sp_bl.add_argument("--bayes-justified", action="store_true")
    sp_bl.add_argument("--prior-prob", type=float, default=None)
    sp_bl.add_argument("--likelihood-ratio", type=float, default=None)
    sp_bl.set_defaults(func=cmd_belief)

    sp_bb = sub.add_parser("blackboard", help="Structured shared agent blackboard")
    sp_bb.add_argument("bb_cmd", choices=["post", "read"])
    sp_bb.add_argument("--task-id", required=True)
    sp_bb.add_argument("--entry-type", default="finding", choices=list(BLACKBOARD_TYPES))
    sp_bb.add_argument("--author", default="primary_agent")
    sp_bb.add_argument("--content", default="")
    sp_bb.add_argument("--ttl", type=int, default=3600)
    sp_bb.set_defaults(func=cmd_blackboard)

    sp_ce = sub.add_parser("consolidate-episodes", help="Consolidate verified episodic summaries to semantic memory")
    sp_ce.add_argument("--scope", default="project:default")
    sp_ce.set_defaults(func=cmd_consolidate_episodes)

    sp_sm = sub.add_parser("self-model", help="Derive evidence-based self-model from journal & ML outcomes")
    sp_sm.set_defaults(func=cmd_self_model)

    sp_fc = sub.add_parser("forecast", help="Predictive world-model forecast & error feedback loop")
    sp_fc.add_argument("f_cmd", choices=["record", "resolve", "summary", "brier"])
    sp_fc.add_argument("--forecast-id", default="")
    sp_fc.add_argument("--scope", default="project:default")
    sp_fc.add_argument("--target", default="duration_ms")
    sp_fc.add_argument("--predicted", type=float, default=0.0)
    sp_fc.add_argument("--actual", type=float, default=0.0)
    sp_fc.add_argument("--threshold", type=float, default=50.0)
    sp_fc.set_defaults(func=cmd_forecast)

    sp_ex = sub.add_parser("experiment", help="Controlled evolution experiment registry")
    sp_ex.add_argument("exp_cmd", choices=["propose", "evaluate", "list"])
    sp_ex.add_argument("--exp-id", default="")
    sp_ex.add_argument("--hypothesis", default="")
    sp_ex.add_argument("--problem", default="")
    sp_ex.add_argument("--benefit", default="")
    sp_ex.add_argument("--baseline", default="current")
    sp_ex.add_argument("--rollback-ref", default="none")
    sp_ex.add_argument("--lineage", default="", help="Experiment lineage identifier for cumulative iteration cap")
    sp_ex.add_argument("--iteration", type=int, default=1, help="Current recursive improvement iteration (>= 1)")
    sp_ex.add_argument("--max-iterations", type=int, default=3, help="Max allowed recursive improvement iterations (>= 1)")
    sp_ex.add_argument("--eval-status", default="", choices=["", "pass", "fail", "waived"])
    sp_ex.add_argument("--held-out-status", default="", choices=["", "pass", "fail", "waived"])
    sp_ex.add_argument("--security-review", default="", choices=["", "pass", "fail", "waived"])
    sp_ex.set_defaults(func=cmd_experiment)

    sp_t = sub.add_parser("telemetry", help="Derive telemetry from existing journal events & evidence")
    sp_t.add_argument("--task-id", default="")
    sp_t.set_defaults(func=cmd_telemetry)

    sp_cp = sub.add_parser("cap", help="Persistent runtime capability state & probe ledger")
    sp_cp.add_argument("cap_cmd", choices=["put", "query"])
    sp_cp.add_argument("--name", default="")
    sp_cp.add_argument("--kind", default="mcp", choices=["mcp", "cli", "agent", "service"])
    sp_cp.add_argument("--scope", default="global")
    sp_cp.add_argument("--state", default="DISCOVERED", choices=list(CAPABILITY_STATES))
    sp_cp.add_argument("--target", default="")
    sp_cp.add_argument("--probe-evidence", default="")
    sp_cp.add_argument("--latency-ms", type=float, default=None)
    sp_cp.add_argument("--limitations", default="None recorded")
    sp_cp.add_argument("--ttl", type=int, default=3600)
    sp_cp.set_defaults(func=cmd_cap)

    sp_ls = sub.add_parser("lease", help="Transactional agent task lease coordination")
    sp_ls.add_argument("lease_cmd", choices=["acquire", "renew", "release", "cancel", "list"])
    sp_ls.add_argument("--task-id", required=True)
    sp_ls.add_argument("--lease-id", default="")
    sp_ls.add_argument("--resource-key", default="")
    sp_ls.add_argument("--owner", default="")
    sp_ls.add_argument("--ttl", type=int, default=300)
    sp_ls.set_defaults(func=cmd_lease)

    sp_ws = sub.add_parser("workspace", help="Global Cognitive Workspace (dedup, retention & RO select)")
    sp_ws.add_argument("ws_cmd", choices=["publish", "select", "prune"])
    sp_ws.add_argument("--task-id", required=True)
    sp_ws.add_argument("--entry-type", default="", choices=["", *BLACKBOARD_TYPES])
    sp_ws.add_argument("--author", default="executive")
    sp_ws.add_argument("--content", default="")
    sp_ws.add_argument("--ttl", type=int, default=3600)
    sp_ws.add_argument("--limit", type=int, default=20)
    sp_ws.add_argument("--max-keep", type=int, default=50)
    sp_ws.set_defaults(func=cmd_workspace)

    sp_lg = sub.add_parser("ledger", help="Decision Intelligence Ledger (reasoning vs outcome luck)")
    sp_lg.add_argument("led_cmd", choices=["record", "resolve", "query"])
    sp_lg.add_argument("--task-id", default="")
    sp_lg.add_argument("--decision-id", default="")
    sp_lg.add_argument("--decision", default="")
    sp_lg.add_argument("--evidence-refs", default="[]")
    sp_lg.add_argument("--predicted", type=float, default=0.0)
    sp_lg.add_argument("--actual", type=float, default=0.0)
    sp_lg.add_argument("--action", default="")
    sp_lg.add_argument("--reasoning-quality", default="sound", choices=["sound", "flawed", "uncertain"])
    sp_lg.add_argument("--outcome-quality", default="", choices=["", "success", "partial", "failure"])
    sp_lg.add_argument("--lesson", default="")
    sp_lg.set_defaults(func=cmd_ledger)

    sp_ts14 = sub.add_parser("temporal-state", help="V14 Domain 1 Persistent Append-Only Temporal World-State Registry")
    ts14_sub = sp_ts14.add_subparsers(dest="ts_cmd", required=True)
    sp_tsr = ts14_sub.add_parser("record")
    sp_tsr.add_argument("--spec", required=True)
    sp_tsh = ts14_sub.add_parser("history")
    sp_tsh.add_argument("--task-id", required=True)
    sp_tsh.add_argument("--entity", default="")
    sp_tsrc = ts14_sub.add_parser("reconstruct")
    sp_tsrc.add_argument("--task-id", required=True)
    sp_tsrc.add_argument("--entity", default="")
    sp_ts14.set_defaults(func=cmd_temporal_state)

    sp_pm14 = sub.add_parser("predict-model", help="V14 Domain 2 & Part III Predictive Model Registry & Resolution")
    pm14_sub = sp_pm14.add_subparsers(dest="pm_cmd", required=True)
    for mcmd in ("register", "promote", "predict", "resolve"):
        sp_m = pm14_sub.add_parser(mcmd)
        sp_m.add_argument("--spec", required=True)
    pm14_sub.add_parser("status")
    sp_msel = pm14_sub.add_parser("select")
    sp_msel.add_argument("--domain", required=True)
    sp_pm14.set_defaults(func=cmd_predict_model)

    sp_kn15 = sub.add_parser("knowledge", help="V15 Domain 1 Typed Knowledge Substrate & Relations inside journal.db")
    kn15_sub = sp_kn15.add_subparsers(dest="kn_cmd", required=True)
    for kcmd in ("record", "relate"):
        sp_k = kn15_sub.add_parser(kcmd)
        sp_k.add_argument("--spec", required=True)
    sp_kq = kn15_sub.add_parser("query")
    sp_kq.add_argument("--domain", default="")
    sp_kq.add_argument("--knowledge-type", default="")
    sp_kn15.set_defaults(func=cmd_knowledge)

    sp_ds16 = sub.add_parser("decision-state", help="V16 Decision Records & Drift Monitoring inside journal.db")
    ds16_sub = sp_ds16.add_subparsers(dest="ds_cmd", required=True)
    for dcmd in ("record", "monitor"):
        sp_d = ds16_sub.add_parser(dcmd)
        sp_d.add_argument("--spec", required=True)
    sp_dq = ds16_sub.add_parser("query")
    sp_dq.add_argument("--decision-id", default="")
    sp_ds16.set_defaults(func=cmd_decision_state)

    sp_ae17 = sub.add_parser("assurance-event", help="V17 Domain 5 Runtime Invariant & Containment Events inside journal.db")
    ae17_sub = sp_ae17.add_subparsers(dest="ae_cmd", required=True)
    sp_aer = ae17_sub.add_parser("record")
    sp_aer.add_argument("--spec", required=True)
    sp_aeq = ae17_sub.add_parser("query")
    sp_aeq.add_argument("--boundary", default="")
    sp_ae17.set_defaults(func=cmd_assurance_event)

    global _COMPACT_MODE, _FORMAT_MODE
    attach_output_flags(p, include_format=True)

    args = p.parse_args()
    _COMPACT_MODE = bool(getattr(args, "compact", False))
    _FORMAT_MODE = str(getattr(args, "format", "json"))
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
