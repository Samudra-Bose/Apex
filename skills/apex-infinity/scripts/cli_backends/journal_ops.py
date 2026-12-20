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

_JRN_SCRIPTS = str(Path(__file__).resolve().parent.parent)
if _JRN_SCRIPTS not in sys.path:
    sys.path.insert(0, _JRN_SCRIPTS)

from apex_common import (
    closing_conn,
    connect_ro as _common_connect_ro,
    connect_rw as _common_connect_rw,
    db_exists_or_reject_symlink,
    emit_json,
    has_table as _has_table,
    immediate_tx,
    now_iso as _now_iso,
    sha256_file as _sha256_file,
    stamp_store_schema_meta,
    validate_payload_texts,
)
from cli_backends import journal_memory_empty_payload, resolve_connector, scripts_dir_str
from cli_backends.consts import BELIEF_STATUSES

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"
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
CREATE INDEX IF NOT EXISTS idx_events_new_state ON events(new_state);
CREATE INDEX IF NOT EXISTS idx_task_proj_state ON task_projections(state);
CREATE INDEX IF NOT EXISTS idx_evidence_task_fresh ON evidence(task_id, freshness);
CREATE INDEX IF NOT EXISTS idx_memory_scope_key ON memory(memory_type, scope, key, status, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_type_scope_key_ver ON memory(memory_type, scope, key, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_scope_status_ver ON memory(scope, status, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_scope_status_type_ver ON memory(scope, status, memory_type, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_scope_status_key_ver ON memory(scope, status, key, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_scope_status_type_key_ver ON memory(scope, status, memory_type, key, version DESC);
CREATE INDEX IF NOT EXISTS idx_memory_scope_created ON memory(scope, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_memory_status_exp ON memory(status, expires_at);
CREATE INDEX IF NOT EXISTS idx_memory_status_type_exp ON memory(status, memory_type, expires_at);
CREATE INDEX IF NOT EXISTS idx_memory_expires_at ON memory(expires_at) WHERE expires_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_experiments_created ON experiments(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kg_scope_subj ON kg_edges(scope, subject, predicate, status);
CREATE INDEX IF NOT EXISTS idx_kg_scope_stat_valid ON kg_edges(scope, status, valid_from DESC);
CREATE INDEX IF NOT EXISTS idx_kg_scope_stat_subj_valid ON kg_edges(scope, status, subject, valid_from DESC);
CREATE INDEX IF NOT EXISTS idx_beliefs_scope_stat ON beliefs(scope, status);
CREATE INDEX IF NOT EXISTS idx_beliefs_status_valid ON beliefs(status, valid_until);
CREATE INDEX IF NOT EXISTS idx_beliefs_stale_due ON beliefs(valid_until) WHERE valid_until IS NOT NULL AND status != 'STALE';
CREATE INDEX IF NOT EXISTS idx_beliefs_scope_verified ON beliefs(scope, last_verified_ts DESC);
CREATE INDEX IF NOT EXISTS idx_belief_hist_id ON belief_history(belief_id, created_at);
CREATE INDEX IF NOT EXISTS idx_blackboard_task ON blackboard(task_id, entry_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_blackboard_task_desc ON blackboard(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_caps_scope_state ON capabilities(scope, state);
CREATE INDEX IF NOT EXISTS idx_caps_scope_upd ON capabilities(scope, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_forecasts_scope_actual ON forecasts(scope, actual_value);
CREATE INDEX IF NOT EXISTS idx_forecasts_actual ON forecasts(abs_error) WHERE actual_value IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leases_task_res ON leases(task_id, resource_key, state);
CREATE INDEX IF NOT EXISTS idx_leases_state_exp ON leases(state, expires_at);
CREATE INDEX IF NOT EXISTS idx_leases_task_desc ON leases(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_task_created ON decision_ledger(task_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_created_desc ON decision_ledger(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_decision_ledger_actual ON decision_ledger(prediction_error) WHERE actual_outcome IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_temp_states_task_ent ON temporal_states(task_id, entity, version);
CREATE INDEX IF NOT EXISTS idx_temp_states_task_obs ON temporal_states(task_id, observed_at ASC, version ASC, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_temp_states_task_ent_obs ON temporal_states(task_id, entity, observed_at ASC, version ASC, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_pred_models_dom ON predictive_models(domain);
CREATE INDEX IF NOT EXISTS idx_pred_models_upd ON predictive_models(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_pred_records_model ON prediction_records(model_id, task_id);
CREATE INDEX IF NOT EXISTS idx_pred_records_created ON prediction_records(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_know_records_dom ON knowledge_records(domain, knowledge_type, verification_classification);
CREATE INDEX IF NOT EXISTS idx_know_records_created ON knowledge_records(created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_know_records_dom_created ON knowledge_records(domain, created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_know_records_type_created ON knowledge_records(knowledge_type, created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_know_records_dom_type_created ON knowledge_records(domain, knowledge_type, created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_know_rel_created ON knowledge_relations(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dec_v16_stage ON decision_records_v16(decision_id, commitment_stage);
CREATE INDEX IF NOT EXISTS idx_dec_v16_created ON decision_records_v16(created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_dec_v16_id_created ON decision_records_v16(decision_id, created_at DESC, version DESC);
CREATE INDEX IF NOT EXISTS idx_dec_mon_v16_id ON decision_monitoring_v16(decision_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_dec_mon_v16_created ON decision_monitoring_v16(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_assur_ev_v17_bnd ON assurance_events_v17(boundary, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_assur_ev_v17_created ON assurance_events_v17(created_at DESC);
"""


_EXPERIMENT_MIGRATION_DDLS: Dict[str, str] = {
    "lineage": "ALTER TABLE experiments ADD COLUMN lineage TEXT NOT NULL DEFAULT ''",
    "iteration": "ALTER TABLE experiments ADD COLUMN iteration INTEGER NOT NULL DEFAULT 1",
    "max_iterations": "ALTER TABLE experiments ADD COLUMN max_iterations INTEGER NOT NULL DEFAULT 3",
}
_ALLOWED_EXPERIMENT_MIGRATION_COLS: frozenset[str] = frozenset(_EXPERIMENT_MIGRATION_DDLS.keys())

_PRAGMA_TABLE_INFO_SQL: Dict[str, str] = {
    "apex_store_meta": 'PRAGMA table_info("apex_store_meta")',
    "assurance_events_v17": 'PRAGMA table_info("assurance_events_v17")',
    "belief_history": 'PRAGMA table_info("belief_history")',
    "beliefs": 'PRAGMA table_info("beliefs")',
    "blackboard": 'PRAGMA table_info("blackboard")',
    "capabilities": 'PRAGMA table_info("capabilities")',
    "decision_ledger": 'PRAGMA table_info("decision_ledger")',
    "decision_monitoring_v16": 'PRAGMA table_info("decision_monitoring_v16")',
    "decision_records_v16": 'PRAGMA table_info("decision_records_v16")',
    "events": 'PRAGMA table_info("events")',
    "evidence": 'PRAGMA table_info("evidence")',
    "experiments": 'PRAGMA table_info("experiments")',
    "forecasts": 'PRAGMA table_info("forecasts")',
    "kg_edges": 'PRAGMA table_info("kg_edges")',
    "knowledge_records": 'PRAGMA table_info("knowledge_records")',
    "knowledge_relations": 'PRAGMA table_info("knowledge_relations")',
    "learning_outcomes": 'PRAGMA table_info("learning_outcomes")',
    "leases": 'PRAGMA table_info("leases")',
    "memory": 'PRAGMA table_info("memory")',
    "memory_fts": 'PRAGMA table_info("memory_fts")',
    "prediction_records": 'PRAGMA table_info("prediction_records")',
    "predictive_models": 'PRAGMA table_info("predictive_models")',
    "task_projections": 'PRAGMA table_info("task_projections")',
    "temporal_states": 'PRAGMA table_info("temporal_states")',
}

_MEMORY_QUERY_MAP: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM memory WHERE scope = ? AND status = 'active' AND (expires_at IS NULL OR expires_at > ?) ORDER BY version DESC LIMIT 20",
    (True, False): "SELECT * FROM memory WHERE scope = ? AND status = 'active' AND (expires_at IS NULL OR expires_at > ?) AND memory_type = ? ORDER BY version DESC LIMIT 20",
    (False, True): "SELECT * FROM memory WHERE scope = ? AND status = 'active' AND (expires_at IS NULL OR expires_at > ?) AND key = ? ORDER BY version DESC LIMIT 20",
    (True, True): "SELECT * FROM memory WHERE scope = ? AND status = 'active' AND (expires_at IS NULL OR expires_at > ?) AND memory_type = ? AND key = ? ORDER BY version DESC LIMIT 20",
}
_PRUNE_MEMORY_FTS_EXPIRED_SQL = (
    "DELETE FROM memory_fts WHERE mem_id IN "
    "(SELECT mem_id FROM memory WHERE expires_at IS NOT NULL AND expires_at <= ?)"
)
_PRUNE_MEMORY_FTS_WORKING_SQL = (
    "DELETE FROM memory_fts WHERE mem_id IN "
    "(SELECT mem_id FROM memory WHERE memory_type = 'working')"
)
_PRUNE_MEMORY_EXPIRED_SQL = "DELETE FROM memory WHERE expires_at IS NOT NULL AND expires_at <= ?"
_PRUNE_MEMORY_WORKING_SQL = "DELETE FROM memory WHERE memory_type = 'working'"
_TEMPORAL_STATE_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM temporal_states WHERE task_id = ? ORDER BY observed_at ASC, version ASC, created_at ASC",
    True: "SELECT * FROM temporal_states WHERE task_id = ? AND entity = ? ORDER BY observed_at ASC, version ASC, created_at ASC",
}
_KNOWLEDGE_QUERY_MAP: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM knowledge_records ORDER BY created_at DESC, version DESC LIMIT 50",
    (True, False): "SELECT * FROM knowledge_records WHERE domain = ? ORDER BY created_at DESC, version DESC LIMIT 50",
    (False, True): "SELECT * FROM knowledge_records WHERE knowledge_type = ? ORDER BY created_at DESC, version DESC LIMIT 50",
    (True, True): "SELECT * FROM knowledge_records WHERE domain = ? AND knowledge_type = ? ORDER BY created_at DESC, version DESC LIMIT 50",
}
_DECISION_STATE_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM decision_records_v16 ORDER BY created_at DESC, version DESC LIMIT 50",
    True: "SELECT * FROM decision_records_v16 WHERE decision_id = ? ORDER BY created_at DESC, version DESC LIMIT 50",
}
_DECISION_BASELINE_SQL = (
    "SELECT version, expected_effect, expected_cost, original_prediction_json "
    "FROM decision_records_v16 WHERE decision_id = ? "
    "ORDER BY version ASC LIMIT 1"
)
_DECISION_MON_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM decision_monitoring_v16 ORDER BY created_at DESC LIMIT 100",
    True: "SELECT * FROM decision_monitoring_v16 WHERE decision_id = ? ORDER BY created_at DESC LIMIT 100",
}
_ASSURANCE_EVENT_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM assurance_events_v17 ORDER BY created_at DESC LIMIT 50",
    True: "SELECT * FROM assurance_events_v17 WHERE boundary = ? ORDER BY created_at DESC LIMIT 50",
}
_KG_EDGE_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM kg_edges WHERE scope = ? AND status = 'active' ORDER BY valid_from DESC LIMIT 50",
    True: "SELECT * FROM kg_edges WHERE scope = ? AND status = 'active' AND subject = ? ORDER BY valid_from DESC LIMIT 50",
}
_BLACKBOARD_SELECT_MAP: Dict[bool, str] = {
    False: "SELECT * FROM blackboard WHERE task_id = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY created_at DESC, rowid DESC LIMIT ?",
    True: "SELECT * FROM blackboard WHERE task_id = ? AND entry_type = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY created_at DESC, rowid DESC LIMIT ?",
}
_LEDGER_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM decision_ledger ORDER BY created_at DESC LIMIT 50",
    True: "SELECT * FROM decision_ledger WHERE task_id = ? ORDER BY created_at DESC LIMIT 50",
}


def _migrate_experiment_column(conn: sqlite3.Connection, col: str) -> None:
    if not isinstance(col, str) or col not in _ALLOWED_EXPERIMENT_MIGRATION_COLS:
        raise ValueError(f"disallowed_experiment_column:{col!r}")
    conn.execute(_EXPERIMENT_MIGRATION_DDLS[col])


def _post_init_journal(conn: sqlite3.Connection) -> None:
    cur_uv = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if (
        cur_uv != 700
        or conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name='idx_experiments_lineage'"
        ).fetchone()
        is None
    ):
        for col in _EXPERIMENT_MIGRATION_DDLS:
            if not _has_col(conn, "experiments", col):
                _migrate_experiment_column(conn, col)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_experiments_lineage ON experiments(lineage)")
    stamp_store_schema_meta(conn, "journal")


_FACADE: Any = None


def _direct_connect(db_path: Path) -> sqlite3.Connection:
    return _common_connect_rw(db_path, _JOURNAL_SCHEMA_SQL, post_init=_post_init_journal)


def _direct_connect_ro(db_path: Path) -> sqlite3.Connection | None:
    return _common_connect_ro(db_path)


def _connect(db_path: Path) -> sqlite3.Connection:
    return resolve_connector(globals(), "_connect", "_ORIGIN_CONNECT", _direct_connect, db_path)


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    return resolve_connector(globals(), "_connect_ro", "_ORIGIN_CONNECT_RO", _direct_connect_ro, db_path)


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
    if (
        not args.task_id.strip()
        or not args.attempt_id.strip()
        or not args.actor.strip()
        or not args.idempotency_key.strip()
    ):
        return _emit({"error": "task_id, attempt_id, actor, and idempotency_key must be non-empty"}, 1)
    if args.expected_rev < 0:
        return _emit({"error": "stale_revision", "expected_rev": args.expected_rev, "actual_rev": 0}, 2)
    err = _validate_payload(args.task_id, args.attempt_id, args.event_type, args.actor, args.idempotency_key, args.evidence_refs, args.metadata)
    if err:
        return _emit({"error": err}, 1)
    db_path = Path(args.db)
    if not db_exists_or_reject_symlink(db_path):
        if args.expected_rev != 0:
            return _emit({"error": "stale_revision", "expected_rev": args.expected_rev, "actual_rev": 0}, 2)
        if args.new_state != "CREATED":
            return _emit({"error": "initial_state_must_be_CREATED", "got": args.new_state}, 1)
    with closing_conn(_connect(db_path)) as conn:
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
        except (sqlite3.Error, ValueError, TypeError, KeyError, IndexError) as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            return _emit({"error": str(exc)}, 1)


def cmd_verify(args: argparse.Namespace) -> int:
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None or not _has_table(conn, "events"):
            return _emit({"valid": False, "error": "task_not_found"}, 1)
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
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None or not _has_table(conn, "events"):
            return _emit({"error": "task_not_found"}, 1)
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
        if not args.task_id.strip() or not args.claim.strip():
            return _emit({"error": "task_id and claim must be non-empty"}, 1)
        err = _validate_payload(args.task_id, args.claim, args.type, args.source, args.artifact, args.env, args.test_cmd, args.result, args.limitations)
        if err:
            return _emit({"error": err}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            ev_id = str(uuid.uuid4())[:12]
            art = Path(args.artifact)
            chash = _sha256_file(art) if art.exists() else None
            with immediate_tx(conn):
                conn.execute(
                    "INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ev_id, args.task_id, args.claim, args.type, args.source, str(art), chash, args.env, args.test_cmd, _now_iso(), args.result, "fresh", args.limitations),
                )
            return _emit({"status": "recorded", "evidence_id": ev_id, "content_hash": chash, "freshness": "fresh"}, 0)

    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None or not _has_table(conn, "evidence"):
            return _emit({"task_id": args.task_id, "total": 0, "stale_ids": [], "all_fresh": True, "read_only": True}, 0)
        rows = conn.execute("SELECT * FROM evidence WHERE task_id = ?", (args.task_id,)).fetchall()
    stale: List[str] = []
    for r in rows:
        if r["artifact_path"] and r["content_hash"]:
            cur = _sha256_file(Path(r["artifact_path"]))
            if cur != r["content_hash"]:
                stale.append(r["evidence_id"])
    db_p = Path(args.db)
    if stale and os.access(db_p, os.W_OK) and os.access(db_p.parent, os.W_OK):
        try:
            with closing_conn(_connect(db_p)) as conn_w:
                with immediate_tx(conn_w):
                    conn_w.executemany(
                        "UPDATE evidence SET freshness = 'stale' WHERE evidence_id = ?",
                        [(eid,) for eid in stale],
                    )
        except (sqlite3.OperationalError, PermissionError):
            pass
    return _emit({"task_id": args.task_id, "total": len(rows), "stale_ids": stale, "all_fresh": len(stale) == 0}, 0 if not stale else 2)


def cmd_memory(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    db_exists = db_exists_or_reject_symlink(db_path)
    if args.mem_cmd in ("query", "export") and not db_exists:
        return _emit(journal_memory_empty_payload(args.scope), 0)
    if args.mem_cmd == "invalidate" and not db_exists:
        return _emit({"invalidated": 0, "scope": args.scope, "key": args.key}, 0)
    if args.mem_cmd == "consolidate" and not db_exists:
        return _emit({"scope": args.scope, "consolidated_superseded": 0}, 0)
    if args.mem_cmd == "prune" and not db_exists:
        return _emit({"pruned_memory_rows": 0}, 0)
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    if args.mem_cmd == "put":
        if not args.memory_type or not args.scope.strip() or not args.key.strip() or not args.content.strip():
            return _emit({"error": "memory_type_scope_key_and_content_required"}, 1)
        if args.ttl is not None and args.ttl < 0:
            return _emit({"error": "ttl must be >= 0"}, 1)
        err = _validate_payload(args.scope, args.key, args.content, args.provenance)
        if err:
            return _emit({"error": err}, 1)
        from apex_common import SENSITIVE_KEY_RE

        if SENSITIVE_KEY_RE.search(args.key):
            return _emit({"error": "secret_rejected"}, 1)
        if args.memory_type == "working" and args.scope == "global":
            return _emit({"error": "working_memory_cannot_be_global"}, 1)
        if args.memory_type == "strategic" and args.scope == "global" and not args.approved:
            return _emit({"error": "strategic_global_memory_requires_approval"}, 1)

    if args.mem_cmd == "query":
        with closing_conn(_connect_ro(db_path)) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "memory"):
                return _emit(journal_memory_empty_payload(args.scope), 0)
            if args.fts:
                safe_fts = '"' + args.fts.replace('"', '""') + '"'
                rows = [
                    dict(r)
                    for r in conn_ro.execute(
                        """
                        SELECT m.* FROM memory m
                        JOIN memory_fts f ON m.mem_id = f.mem_id
                        WHERE m.scope = ? AND m.status = 'active' AND (m.expires_at IS NULL OR m.expires_at > ?) AND memory_fts MATCH ?
                        ORDER BY bm25(memory_fts) ASC, m.version DESC LIMIT 20
                        """,
                        (args.scope, now_iso, safe_fts),
                    ).fetchall()
                ]
                return _emit({"scope": args.scope, "retrieval": "sqlite_fts5_bm25", "read_only": True, "count": len(rows), "items": rows}, 0)
            mtype = str(args.memory_type or "")
            mkey = str(args.key or "")
            mem_sql = _MEMORY_QUERY_MAP[(bool(mtype), bool(mkey))]
            mem_params = [args.scope, now_iso] + [v for v in (mtype, mkey) if v]
            rows = [
                dict(r)
                for r in conn_ro.execute(mem_sql, mem_params).fetchall()
            ]
            return _emit({"scope": args.scope, "retrieval": "exact_metadata", "read_only": True, "count": len(rows), "items": rows}, 0)

    if args.mem_cmd == "export":
        with closing_conn(_connect_ro(db_path)) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "memory"):
                return _emit(journal_memory_empty_payload(args.scope), 0)
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM memory WHERE scope = ? ORDER BY created_at ASC", (args.scope,)).fetchall()]
            return _emit({"scope": args.scope, "read_only": True, "count": len(rows), "items": rows}, 0)

    with closing_conn(_connect(db_path)) as conn:
        if args.mem_cmd == "put":
            ttl = args.ttl if args.ttl is not None else (300 if args.memory_type == "perceptual" else (3600 if args.memory_type == "working" else 0))
            expires_at = (now + timedelta(seconds=ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if ttl > 0 else None

            conn.execute("BEGIN IMMEDIATE")
            conn.execute("UPDATE memory SET status = 'expired' WHERE expires_at IS NOT NULL AND expires_at <= ? AND status = 'active'", (now_iso,))
            prior_row = conn.execute(
                "SELECT * FROM memory WHERE memory_type = ? AND scope = ? AND key = ? ORDER BY version DESC LIMIT 1",
                (args.memory_type, args.scope, args.key),
            ).fetchone()
            next_ver = (prior_row["version"] + 1) if prior_row else 1
            contradiction = False
            duplicate = False
            if prior_row and prior_row["status"] == "active":
                if prior_row["content"] == args.content:
                    duplicate = True
                    conn.execute("COMMIT")
                    return _emit({"status": "duplicate_skipped", "mem_id": prior_row["mem_id"], "version": prior_row["version"]}, 0)
                if args.supersede:
                    conn.execute("UPDATE memory SET status = 'superseded' WHERE mem_id = ?", (prior_row["mem_id"],))
                else:
                    contradiction = True
                    conn.execute("UPDATE memory SET status = 'contradicted' WHERE mem_id = ?", (prior_row["mem_id"],))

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

        if args.mem_cmd == "invalidate":
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("UPDATE memory SET status = 'stale' WHERE scope = ? AND key = ? AND status = 'active'", (args.scope, args.key))
            conn.execute("COMMIT")
            return _emit({"invalidated": cur.rowcount, "scope": args.scope, "key": args.key}, 0)

        if args.mem_cmd == "consolidate":
            with immediate_tx(conn):
                rows = conn.execute(
                    "SELECT mem_id, memory_type, key, version FROM memory WHERE scope = ? AND status = 'active' ORDER BY memory_type, key, version DESC",
                    (args.scope,),
                ).fetchall()
                seen: Set[tuple[str, str]] = set()
                to_supersede: List[tuple[str]] = []
                for r in rows:
                    pair = (r["memory_type"], r["key"])
                    if pair in seen:
                        to_supersede.append((r["mem_id"],))
                    else:
                        seen.add(pair)
                if to_supersede:
                    conn.executemany("UPDATE memory SET status = 'superseded' WHERE mem_id = ?", to_supersede)
            return _emit({"scope": args.scope, "consolidated_superseded": len(to_supersede)}, 0)

        # prune expired & working memory via indexed single-predicate deletes (sync memory_fts; avoids SQLITE_MAX_VARIABLE_NUMBER)
        with immediate_tx(conn):
            has_exp = conn.execute(
                "SELECT 1 FROM memory WHERE expires_at IS NOT NULL AND expires_at <= ? LIMIT 1",
                (now_iso,),
            ).fetchone()
            has_work = conn.execute(
                "SELECT 1 FROM memory WHERE memory_type = 'working' LIMIT 1",
            ).fetchone()
            deleted = 0
            if has_exp:
                conn.execute(_PRUNE_MEMORY_FTS_EXPIRED_SQL, (now_iso,))
                deleted += conn.execute(_PRUNE_MEMORY_EXPIRED_SQL, (now_iso,)).rowcount
            if has_work:
                conn.execute(_PRUNE_MEMORY_FTS_WORKING_SQL)
                deleted += conn.execute(_PRUNE_MEMORY_WORKING_SQL).rowcount
    return _emit({"pruned_memory_rows": deleted}, 0)


EPISTEMIC_PROP_CLASSES = (
    "DIRECT_OBSERVATION", "INDEPENDENTLY_VERIFIED", "SUPPORTED_CLAIM", "INFERENCE",
    "ASSUMPTION", "HYPOTHESIS", "PREDICTION", "SIMULATION", "UNKNOWN", "CONTESTED",
)


_BELIEF_HIST_QUERY_MAP: Dict[bool, str] = {
    False: "SELECT * FROM belief_history ORDER BY rowid ASC LIMIT 50",
    True: "SELECT * FROM belief_history WHERE belief_id = ? ORDER BY created_at ASC LIMIT 50",
}


def cmd_belief(args: argparse.Namespace) -> int:
    if args.b_cmd == "history":
        bid = str(args.belief_id or "")
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "belief_history"):
                return _emit({"read_only": True, "belief_id": bid, "count": 0, "history": []}, 0)
            rows = [
                dict(r)
                for r in conn_ro.execute(
                    _BELIEF_HIST_QUERY_MAP[bool(bid)],
                    (bid,) if bid else (),
                ).fetchall()
            ]
        return _emit({"read_only": True, "belief_id": bid, "count": len(rows), "history": rows}, 0)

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
        with closing_conn(_connect(Path(args.db))) as conn:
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

    db_b = Path(args.db)
    with closing_conn(_connect_ro(db_b)) as conn_r:
        if conn_r is None or not _has_table(conn_r, "beliefs"):
            return _emit({"scope": args.scope, "read_only": True, "count": 0, "beliefs": []}, 0)
        raw_rows = [dict(r) for r in conn_r.execute("SELECT * FROM beliefs WHERE scope = ? ORDER BY last_verified_ts DESC LIMIT 30", (args.scope,)).fetchall()]
    stale_ids = {r["belief_id"] for r in raw_rows if r.get("valid_until") and r["valid_until"] <= now_iso and r["status"] != "STALE"}
    if stale_ids and os.access(db_b, os.W_OK) and os.access(db_b.parent, os.W_OK):
        try:
            with closing_conn(_connect(db_b)) as conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute("UPDATE beliefs SET status = 'STALE' WHERE valid_until IS NOT NULL AND valid_until <= ? AND status != 'STALE'", (now_iso,))
                conn.execute("COMMIT")
                rows = [dict(r) for r in conn.execute("SELECT * FROM beliefs WHERE scope = ? ORDER BY last_verified_ts DESC LIMIT 30", (args.scope,)).fetchall()]
        except (sqlite3.OperationalError, PermissionError):
            rows = [{**r, "status": "STALE"} if r["belief_id"] in stale_ids else r for r in raw_rows]
    elif stale_ids:
        rows = [{**r, "status": "STALE"} if r["belief_id"] in stale_ids else r for r in raw_rows]
    else:
        rows = raw_rows
    return _emit({"scope": args.scope, "read_only": True, "count": len(rows), "beliefs": rows}, 0)


def cmd_blackboard(args: argparse.Namespace) -> int:
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.bb_cmd == "post":
        if not args.task_id.strip() or not args.author.strip() or not args.content.strip():
            return _emit({"error": "task_id, author, and content must be non-empty"}, 1)
        if args.ttl < 0:
            return _emit({"error": "ttl must be >= 0"}, 1)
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

    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None or not _has_table(conn, "blackboard"):
            return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "entries": []}, 0)
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM blackboard WHERE task_id = ? AND (expires_at IS NULL OR expires_at > ?) ORDER BY created_at ASC LIMIT 50",
                (args.task_id, now_iso),
            ).fetchall()
        ]
    return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "entries": rows}, 0)


def cmd_consolidate_episodes(args: argparse.Namespace) -> int:
    now_iso = _now_iso()
    db_path = Path(args.db)
    with closing_conn(_connect_ro(db_path)) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "memory"):
            return _emit({"scope": args.scope, "consolidated_to_semantic": 0, "read_only": True}, 0)
        episodes = [
            dict(ep)
            for ep in conn_ro.execute(
                "SELECT * FROM memory WHERE scope = ? AND memory_type = 'episodic' AND status = 'active' AND confidence IN ('verified','observed') ORDER BY created_at ASC LIMIT 20",
                (args.scope,),
            ).fetchall()
        ]
    if not episodes:
        return _emit({"scope": args.scope, "consolidated_to_semantic": 0}, 0)
    with closing_conn(_connect(db_path)) as conn:
        mem_rows: List[tuple[Any, ...]] = []
        fts_rows: List[tuple[Any, ...]] = []
        with immediate_tx(conn):
            existing = {
                (r[0], r[1])
                for r in conn.execute(
                    "SELECT key, content FROM memory WHERE scope = ? AND memory_type = 'semantic'",
                    (args.scope,),
                ).fetchall()
            }
            for ep in episodes:
                sem_key = f"consolidated:{ep['key']}"
                pair = (sem_key, ep["content"])
                if pair not in existing:
                    existing.add(pair)
                    mid = str(uuid.uuid4())[:12]
                    mem_rows.append((mid, args.scope, sem_key, ep["content"], f"consolidated_from:{ep['mem_id']}", ep["confidence"], now_iso))
                    fts_rows.append((mid, args.scope, sem_key, ep["content"]))
            if mem_rows:
                conn.executemany(
                    "INSERT INTO memory VALUES (?, 'semantic', ?, ?, ?, ?, 1, ?, ?, NULL, 'active')",
                    mem_rows,
                )
                conn.executemany(
                    "INSERT INTO memory_fts (mem_id, scope, key, content) VALUES (?, ?, ?, ?)",
                    fts_rows,
                )
    return _emit({"scope": args.scope, "consolidated_to_semantic": len(mem_rows)}, 0)


def _has_col(conn: sqlite3.Connection | None, table: str, col: str) -> bool:
    if not isinstance(table, str) or table not in _PRAGMA_TABLE_INFO_SQL:
        raise ValueError(f"disallowed_table:{table!r}")
    if not isinstance(col, str) or not col or not col.isascii() or not col.isidentifier():
        raise ValueError(f"disallowed_column:{col!r}")
    if conn is None:
        return False
    present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?", (table,)).fetchone()
    if present is None:
        return False
    return any(str(r[1]) == col for r in conn.execute(_PRAGMA_TABLE_INFO_SQL[table]).fetchall())


def _load_present_tables_and_cols(conn: sqlite3.Connection | None, needed: tuple[str, ...]) -> tuple[Set[str], Dict[str, Set[str]]]:
    if conn is None:
        return set(), {}
    tables = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    cols: Dict[str, Set[str]] = {}
    for tbl in needed:
        if tbl in tables and tbl in _PRAGMA_TABLE_INFO_SQL:
            cols[tbl] = {str(r[1]) for r in conn.execute(_PRAGMA_TABLE_INFO_SQL[tbl]).fetchall()}
    return tables, cols


def cmd_self_model(args: argparse.Namespace) -> int:
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        tables, cols = _load_present_tables_and_cols(
            conn,
            ("task_projections", "evidence", "beliefs", "capabilities", "decision_ledger", "learning_outcomes"),
        )
        tasks = completed = ev_stale = contested_beliefs = cap_verified = cap_cfg = cap_bad = led_cnt = 0
        led_err = None
        ml_rows: List[Any] = []
        if conn is not None:
            if "task_projections" in tables:
                if "state" in cols.get("task_projections", ()):
                    row = conn.execute(
                        "SELECT COUNT(*), SUM(CASE WHEN state = 'COMPLETED' THEN 1 ELSE 0 END) FROM task_projections"
                    ).fetchone()
                    tasks = int(row[0] or 0)
                    completed = int(row[1] or 0)
                else:
                    tasks = int(conn.execute("SELECT COUNT(*) FROM task_projections").fetchone()[0] or 0)
            if "freshness" in cols.get("evidence", ()):
                ev_stale = int(conn.execute("SELECT COUNT(*) FROM evidence WHERE freshness = 'stale'").fetchone()[0] or 0)
            if "status" in cols.get("beliefs", ()):
                contested_beliefs = int(conn.execute("SELECT COUNT(*) FROM beliefs WHERE status IN ('CONTESTED','REFUTED','STALE')").fetchone()[0] or 0)
            if "state" in cols.get("capabilities", ()):
                row = conn.execute(
                    "SELECT "
                    "SUM(CASE WHEN state = 'VERIFIED' THEN 1 ELSE 0 END), "
                    "SUM(CASE WHEN state IN ('CONFIGURED','DISCOVERED') THEN 1 ELSE 0 END), "
                    "SUM(CASE WHEN state IN ('UNAVAILABLE','REVOKED','DEGRADED') THEN 1 ELSE 0 END) "
                    "FROM capabilities"
                ).fetchone()
                cap_verified = int(row[0] or 0)
                cap_cfg = int(row[1] or 0)
                cap_bad = int(row[2] or 0)
            if "decision_ledger" in tables:
                if "prediction_error" in cols.get("decision_ledger", ()):
                    row = conn.execute(
                        "SELECT COUNT(*), AVG(CASE WHEN actual_outcome IS NOT NULL THEN prediction_error END) FROM decision_ledger"
                    ).fetchone()
                    led_cnt = int(row[0] or 0)
                    led_err = row[1]
                else:
                    led_cnt = int(conn.execute("SELECT COUNT(*) FROM decision_ledger").fetchone()[0] or 0)
            if "failure_type" in cols.get("learning_outcomes", ()):
                ml_rows = conn.execute("SELECT failure_type, COUNT(*) AS cnt FROM learning_outcomes WHERE failure_type != 'none' GROUP BY failure_type ORDER BY cnt DESC LIMIT 5").fetchall()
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
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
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

    if args.f_cmd == "record":
        if not args.scope.strip() or not args.target.strip():
            return _emit({"error": "scope and target must be non-empty"}, 1)
        if not math.isfinite(args.predicted):
            return _emit({"error": "predicted_must_be_finite"}, 1)
        err = _validate_payload(args.scope, args.target)
        if err:
            return _emit({"error": err}, 1)
    elif args.f_cmd == "resolve" and not math.isfinite(args.actual):
        return _emit({"error": "actual_must_be_finite"}, 1)
    if args.f_cmd == "resolve" and not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "forecast_not_found"}, 1)
    now_iso = _now_iso()
    with closing_conn(_connect(Path(args.db))) as conn:
        if args.f_cmd == "record":
            fid = str(uuid.uuid4())[:12]
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO forecasts VALUES (?, ?, ?, ?, NULL, NULL, 0, ?, NULL)",
                (fid, args.scope, args.target, args.predicted, now_iso),
            )
            conn.execute("COMMIT")
            return _emit({"status": "forecast_recorded", "forecast_id": fid, "predicted_value": args.predicted}, 0)

        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM forecasts WHERE forecast_id = ?", (args.forecast_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "forecast_not_found"}, 1)
        abs_err = round(abs(float(args.actual) - float(row["predicted_value"])), 4)
        discrepancy = 1 if abs_err > args.threshold else 0
        conn.execute(
            "UPDATE forecasts SET actual_value = ?, abs_error = ?, discrepancy_flag = ?, resolved_at = ? WHERE forecast_id = ?",
            (args.actual, abs_err, discrepancy, now_iso, args.forecast_id),
        )
        conn.execute("COMMIT")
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
        if (
            not args.scope.strip()
            or not args.subject.strip()
            or not args.predicate.strip()
            or not args.object.strip()
        ):
            return _emit({"error": "scope, subject, predicate, and object must be non-empty"}, 1)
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
        if not db_exists_or_reject_symlink(args.db):
            return _emit({"invalidated_edges": 0, "scope": args.scope}, 0)
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute("UPDATE kg_edges SET status = 'stale', valid_to = ? WHERE scope = ? AND subject = ? AND status = 'active'", (now_iso, args.scope, args.subject))
            conn.execute("COMMIT")
        return _emit({"invalidated_edges": cur.rowcount, "scope": args.scope}, 0)
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None or not _has_table(conn, "kg_edges"):
            return _emit({"scope": args.scope, "read_only": True, "count": 0, "edges": []}, 0)
        subj = str(args.subject or "").strip()
        kg_sql = _KG_EDGE_QUERY_MAP[bool(subj)]
        kg_params = (args.scope, subj) if subj else (args.scope,)
        rows = [
            dict(r)
            for r in conn.execute(kg_sql, kg_params).fetchall()
        ]
    return _emit({"scope": args.scope, "read_only": True, "count": len(rows), "edges": rows}, 0)


def cmd_metacog(args: argparse.Namespace) -> int:
    db_path = Path(args.db)
    with closing_conn(_connect_ro(db_path)) as conn:
        tables, cols = _load_present_tables_and_cols(
            conn,
            ("task_projections", "events", "evidence", "memory", "experiments", "forecasts", "learning_outcomes"),
        )
        tasks = completed = failed_events = ev_total = ev_stale = mem_contra = exps = 0
        fc_err = None
        ml_rows: List[Any] = []
        if conn is not None:
            if "task_projections" in tables:
                if "state" in cols.get("task_projections", ()):
                    row = conn.execute(
                        "SELECT COUNT(*), SUM(CASE WHEN state = 'COMPLETED' THEN 1 ELSE 0 END) FROM task_projections"
                    ).fetchone()
                    tasks = int(row[0] or 0)
                    completed = int(row[1] or 0)
                else:
                    tasks = int(conn.execute("SELECT COUNT(*) FROM task_projections").fetchone()[0] or 0)
            if "new_state" in cols.get("events", ()):
                failed_events = int(conn.execute("SELECT COUNT(*) FROM events WHERE new_state IN ('BLOCKED','FAILED')").fetchone()[0] or 0)
            if "evidence" in tables:
                if "freshness" in cols.get("evidence", ()):
                    row = conn.execute(
                        "SELECT COUNT(*), SUM(CASE WHEN freshness = 'stale' THEN 1 ELSE 0 END) FROM evidence"
                    ).fetchone()
                    ev_total = int(row[0] or 0)
                    ev_stale = int(row[1] or 0)
                else:
                    ev_total = int(conn.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] or 0)
            if "status" in cols.get("memory", ()):
                mem_contra = int(conn.execute("SELECT COUNT(*) FROM memory WHERE status = 'contradicted'").fetchone()[0] or 0)
            if "experiments" in tables:
                exps = int(conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] or 0)
            if "abs_error" in cols.get("forecasts", ()):
                fc_err = conn.execute("SELECT AVG(abs_error) FROM forecasts WHERE actual_value IS NOT NULL").fetchone()[0]
            if "learning_outcomes" in tables:
                ml_rows = conn.execute(
                    "SELECT strategy, COUNT(*) AS n, SUM(CASE WHEN verify_passed=1 AND accepted=1 THEN 1 ELSE 0 END) AS succ FROM learning_outcomes GROUP BY strategy LIMIT 10"
                ).fetchall()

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
        if not db_exists_or_reject_symlink(args.db):
            return _emit({"updated": 0, "exp_id": args.exp_id, "auto_apply": False}, 1)
    elif args.exp_cmd == "list":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None:
                return _emit({"count": 0, "experiments": []}, 0)
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM experiments ORDER BY created_at DESC LIMIT 20").fetchall()] if _has_table(conn_ro, "experiments") else []
        return _emit({"count": len(rows), "experiments": rows}, 0)

    with closing_conn(_connect(Path(args.db))) as conn:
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
    return _emit({"updated": cur.rowcount, "exp_id": args.exp_id, "auto_apply": False}, 0 if cur.rowcount else 1)


def cmd_cap(args: argparse.Namespace) -> int:
    """Persist and query runtime capability states without conflating CONFIGURED with VERIFIED."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.cap_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "capabilities"):
                return _emit({"scope": args.scope, "count": 0, "capabilities": []}, 0)
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM capabilities WHERE scope = ? ORDER BY updated_at DESC LIMIT 50", (args.scope,)).fetchall()]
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
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        prev = conn.execute("SELECT state FROM capabilities WHERE cap_id = ?", (cap_id,)).fetchone()
        if prev is not None and args.state != prev["state"]:
            allowed = CAPABILITY_TRANSITIONS.get(prev["state"], set())
            if args.state not in allowed:
                conn.execute("ROLLBACK")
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
    return _emit({"status": "recorded", "cap_id": cap_id, "name": args.name, "state": args.state, "valid_until": valid_until}, 0)


def cmd_lease(args: argparse.Namespace) -> int:
    """Transactional task lease coordination preventing concurrent conflicting mutations."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.lease_cmd == "list":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "leases"):
                return _emit({"task_id": args.task_id, "count": 0, "leases": []}, 0)
            rows = [dict(r) for r in conn_ro.execute("SELECT * FROM leases WHERE task_id = ? ORDER BY created_at DESC LIMIT 50", (args.task_id,)).fetchall()]
        for r in rows:
            r["effective_state"] = "EXPIRED" if (r["state"] == "ACTIVE" and r["expires_at"] <= now_iso) else r["state"]
        return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "leases": rows}, 0)

    err = _validate_payload(args.task_id, args.resource_key, args.owner)
    if err:
        return _emit({"error": err}, 1)
    if args.ttl <= 0:
        return _emit({"error": "lease ttl must be > 0"}, 1)
    if args.lease_cmd != "acquire" and not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "lease_not_found"}, 1)
    if args.lease_cmd == "acquire" and (not args.task_id.strip() or not args.resource_key.strip() or not args.owner.strip()):
        return _emit({"error": "resource_key and owner required"}, 1)
    if args.lease_cmd != "acquire" and not args.lease_id.strip():
        return _emit({"error": "lease_id required"}, 1)

    exp = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE leases SET state = 'EXPIRED', updated_at = ? WHERE state = 'ACTIVE' AND expires_at <= ?", (now_iso, now_iso))

        if args.lease_cmd == "acquire":
            holder = conn.execute(
                "SELECT lease_id, owner_agent, expires_at FROM leases WHERE task_id = ? AND resource_key = ? AND state = 'ACTIVE'",
                (args.task_id, args.resource_key),
            ).fetchone()
            if holder and holder["owner_agent"] != args.owner:
                conn.execute("ROLLBACK")
                return _emit({"error": "lease_conflict", "resource_key": args.resource_key, "held_by": holder["owner_agent"], "expires_at": holder["expires_at"]}, 1)
            if holder:
                conn.execute("UPDATE leases SET expires_at = ?, updated_at = ? WHERE lease_id = ?", (exp, now_iso, holder["lease_id"]))
                lid = holder["lease_id"]
            else:
                lid = str(uuid.uuid4())[:12]
                conn.execute("INSERT INTO leases VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?)", (lid, args.task_id, args.resource_key, args.owner, exp, now_iso, now_iso))
            conn.execute("COMMIT")
            return _emit({"status": "acquired", "lease_id": lid, "task_id": args.task_id, "resource_key": args.resource_key, "owner": args.owner, "expires_at": exp}, 0)

        if not args.lease_id.strip():
            conn.execute("ROLLBACK")
            return _emit({"error": "lease_id required"}, 1)
        row = conn.execute("SELECT * FROM leases WHERE lease_id = ?", (args.lease_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "lease_not_found"}, 1)
        if row["task_id"] != args.task_id:
            conn.execute("ROLLBACK")
            return _emit({"error": "lease_task_mismatch", "expected_task_id": row["task_id"]}, 1)
        if not args.owner.strip() or row["owner_agent"] != args.owner:
            conn.execute("ROLLBACK")
            return _emit({"error": "unauthorized_lease_owner", "held_by": row["owner_agent"]}, 1)
        if row["state"] != "ACTIVE":
            conn.execute("ROLLBACK")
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
    return _emit({"status": new_state.lower(), "lease_id": args.lease_id, "state": new_state}, 0)


def cmd_workspace(args: argparse.Namespace) -> int:
    """Global Cognitive Workspace sharing blackboard storage with dedup, retention & RO select."""
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if args.ws_cmd == "select":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "blackboard"):
                return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "entries": []}, 0)
            etype = str(args.entry_type or "").strip()
            bb_sql = _BLACKBOARD_SELECT_MAP[bool(etype)]
            lim_bb = max(1, min(args.limit, 100))
            bb_params = (args.task_id, etype, now_iso, lim_bb) if etype else (args.task_id, now_iso, lim_bb)
            rows = [dict(r) for r in conn_ro.execute(bb_sql, bb_params).fetchall()]
        return _emit({"task_id": args.task_id, "read_only": True, "count": len(rows), "entries": rows}, 0)

    if args.ws_cmd == "prune":
        if args.max_keep < 0:
            return _emit({"error": "max_keep must be >= 0"}, 1)
        if not db_exists_or_reject_symlink(args.db):
            return _emit({"task_id": args.task_id, "pruned": 0}, 0)
        with closing_conn(_connect(Path(args.db))) as conn:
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
        return _emit({"task_id": args.task_id, "pruned": deleted}, 0)

    if not args.task_id.strip() or not args.author.strip() or not args.content.strip():
        return _emit({"error": "workspace publish requires non-empty task_id, author, and content"}, 1)
    if args.ttl < 0:
        return _emit({"error": "ttl must be >= 0"}, 1)
    err = _validate_payload(args.task_id, args.content, args.author)
    if err:
        return _emit({"error": err}, 1)
    exp = (now + timedelta(seconds=args.ttl)).strftime("%Y-%m-%dT%H:%M:%SZ") if args.ttl > 0 else None
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        dup = conn.execute(
            "SELECT entry_id FROM blackboard WHERE task_id = ? AND entry_type = ? AND content = ? AND (expires_at IS NULL OR expires_at > ?)",
            (args.task_id, args.entry_type or "finding", args.content, now_iso),
        ).fetchone()
        if dup:
            conn.execute("COMMIT")
            return _emit({"status": "duplicate_skipped", "entry_id": dup["entry_id"]}, 0)
        eid = str(uuid.uuid4())[:12]
        conn.execute("INSERT INTO blackboard VALUES (?, ?, ?, ?, ?, ?, ?)", (eid, args.task_id, args.entry_type or "finding", args.author, args.content, now_iso, exp))
        conn.execute("COMMIT")
    return _emit({"status": "published", "entry_id": eid, "task_id": args.task_id, "expires_at": exp}, 0)


def cmd_ledger(args: argparse.Namespace) -> int:
    """Decision Intelligence Ledger separating reasoning quality from outcome luck."""
    if args.led_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "decision_ledger"):
                return _emit({"task_id": args.task_id, "read_only": True, "count": 0, "records": []}, 0)
            tid_q = str(args.task_id or "").strip()
            led_sql = _LEDGER_QUERY_MAP[bool(tid_q)]
            rows = [
                dict(r)
                for r in conn_ro.execute(led_sql, (tid_q,) if tid_q else ()).fetchall()
            ]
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
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO decision_ledger VALUES (?, ?, ?, ?, ?, ?, NULL, NULL, ?, NULL, NULL, ?, NULL)",
                (did, args.task_id, args.decision, args.evidence_refs, args.predicted, args.action or "pending", args.reasoning_quality, now_iso),
            )
            conn.execute("COMMIT")
        return _emit({"status": "recorded", "decision_id": did, "reasoning_quality": args.reasoning_quality}, 0)

    if not args.decision_id.strip() or not args.outcome_quality:
        return _emit({"error": "decision_id and explicit outcome_quality (success|partial|failure) required"}, 1)
    if not math.isfinite(args.actual):
        return _emit({"error": "actual must be finite"}, 1)
    err = _validate_payload(args.decision_id, args.lesson)
    if err:
        return _emit({"error": err}, 1)
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "decision_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT predicted_outcome, reasoning_quality FROM decision_ledger WHERE decision_id = ?", (args.decision_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "decision_not_found"}, 1)
        pred_err = round(abs(float(args.actual) - float(row["predicted_outcome"])), 4)
        conn.execute(
            "UPDATE decision_ledger SET actual_outcome = ?, prediction_error = ?, outcome_quality = ?, lesson = ?, resolved_at = ? WHERE decision_id = ?",
            (args.actual, pred_err, args.outcome_quality, args.lesson or "None", now_iso, args.decision_id),
        )
        conn.execute("COMMIT")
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
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None:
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
        tables = {str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        has_ev = "events" in tables
        has_evi = "evidence" in tables
        has_proj = "task_projections" in tables
        if args.task_id:
            if has_ev:
                erow = conn.execute(
                    "SELECT COUNT(*), COUNT(DISTINCT attempt_id), SUM(CASE WHEN new_state IN ('BLOCKED','FAILED') THEN 1 ELSE 0 END) "
                    "FROM events WHERE task_id = ?",
                    (args.task_id,),
                ).fetchone()
                ev_count = int(erow[0] or 0)
                attempts = int(erow[1] or 0)
                failures = int(erow[2] or 0)
            else:
                ev_count = attempts = failures = 0
            if has_evi:
                ev_row = conn.execute(
                    "SELECT COUNT(*), SUM(CASE WHEN freshness = 'stale' THEN 1 ELSE 0 END) FROM evidence WHERE task_id = ?",
                    (args.task_id,),
                ).fetchone()
                ev_total = int(ev_row[0] or 0)
                ev_stale = int(ev_row[1] or 0)
            else:
                ev_total = ev_stale = 0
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
        if has_proj:
            prow = conn.execute(
                "SELECT COUNT(*), SUM(CASE WHEN state = 'COMPLETED' THEN 1 ELSE 0 END) FROM task_projections"
            ).fetchone()
            tasks = int(prow[0] or 0)
            completed = int(prow[1] or 0)
        else:
            tasks = completed = 0
        ev_count = int(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] or 0) if has_ev else 0
        ev_stale = int(conn.execute("SELECT COUNT(*) FROM evidence WHERE freshness = 'stale'").fetchone()[0] or 0) if has_evi else 0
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
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        if conn is None:
            return _emit({"task_id": args.task_id, "read_only": True, "events": [], "evidence": []}, 0)
        events = [dict(r) for r in conn.execute("SELECT * FROM events WHERE task_id = ? ORDER BY sequence_number ASC", (args.task_id,)).fetchall()] if _has_table(conn, "events") else []
        ev = [dict(r) for r in conn.execute("SELECT * FROM evidence WHERE task_id = ?", (args.task_id,)).fetchall()] if _has_table(conn, "evidence") else []
    return _emit({"task_id": args.task_id, "read_only": True, "events": events, "evidence": ev}, 0)


def _v14_import_dir() -> None:
    sc_dir = scripts_dir_str()
    if sc_dir not in sys.path:
        sys.path.insert(0, sc_dir)


def cmd_temporal_state(args: argparse.Namespace) -> int:
    """V14 Domain 1 Persistent Append-Only Temporal World-State Registry & Reconstruction inside journal.db."""
    _v14_import_dir()
    from v14 import evaluate_temporal_world_state

    if args.ts_cmd in ("history", "reconstruct"):
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "temporal_states"):
                return _emit({"valid": True, "read_only": True, "db_exists": conn_ro is not None, "task_id": args.task_id, "states": [], "history_preserved": True}, 0)
            ent = getattr(args, "entity", "").strip()
            ts_sql = _TEMPORAL_STATE_QUERY_MAP[bool(ent)]
            ts_params = (args.task_id, ent) if ent else (args.task_id,)
            rows = [dict(r) for r in conn_ro.execute(ts_sql, ts_params).fetchall()]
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

    db_path = Path(args.db)
    task_id = str(spec.get("task_id", "")).strip()
    entity = str(spec.get("entity", "")).strip()
    spec_eval = dict(spec)
    pre_prev_key: tuple[Any, ...] | None = None
    with closing_conn(_connect_ro(db_path)) as conn_ro:
        if conn_ro is not None and _has_table(conn_ro, "temporal_states") and task_id and entity:
            prev_row = conn_ro.execute(
                "SELECT state_id, epistemic_class, version, attributes_json FROM temporal_states WHERE task_id = ? AND entity = ? ORDER BY version DESC LIMIT 1",
                (task_id, entity),
            ).fetchone()
            if prev_row:
                caller_prev = spec_eval.get("previous_state")
                if isinstance(caller_prev, dict):
                    if (
                        str(caller_prev.get("state_id", "")) != str(prev_row["state_id"])
                        or str(caller_prev.get("epistemic_class", "")).lower() != str(prev_row["epistemic_class"]).lower()
                        or caller_prev.get("version") != int(prev_row["version"])
                    ):
                        return _emit({"valid": False, "error": "spoofed_or_conflicting_previous_state_rejected", "history_preserved": True}, 1)
                spec_eval["previous_state"] = {
                    "state_id": prev_row["state_id"],
                    "epistemic_class": prev_row["epistemic_class"],
                    "version": int(prev_row["version"]),
                    "attributes": json.loads(prev_row["attributes_json"] or "{}"),
                }
                obs_seen = bool(
                    conn_ro.execute(
                        "SELECT 1 FROM temporal_states WHERE task_id = ? AND entity = ? AND epistemic_class = 'observed' LIMIT 1",
                        (task_id, entity),
                    ).fetchone()
                )
                if obs_seen:
                    spec_eval["entity_previously_observed"] = True
                pre_prev_key = (
                    str(prev_row["state_id"]),
                    str(prev_row["epistemic_class"]),
                    int(prev_row["version"]),
                    str(prev_row["attributes_json"] or "{}"),
                    obs_seen,
                )
    try:
        res_pre = evaluate_temporal_world_state(spec_eval)
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not res_pre.get("valid", False):
        return _emit(res_pre, 1)

    with closing_conn(_connect(db_path)) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            rw_prev_key: tuple[Any, ...] | None = None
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
                    obs_seen = bool(
                        conn.execute(
                            "SELECT 1 FROM temporal_states WHERE task_id = ? AND entity = ? AND epistemic_class = 'observed' LIMIT 1",
                            (task_id, entity),
                        ).fetchone()
                    )
                    rw_prev_key = (
                        str(prev_row["state_id"]),
                        str(prev_row["epistemic_class"]),
                        int(prev_row["version"]),
                        str(prev_row["attributes_json"] or "{}"),
                        obs_seen,
                    )
                    if rw_prev_key != pre_prev_key:
                        spec = dict(spec)
                        spec["previous_state"] = {
                            "state_id": prev_row["state_id"],
                            "epistemic_class": prev_row["epistemic_class"],
                            "version": int(prev_row["version"]),
                            "attributes": json.loads(prev_row["attributes_json"] or "{}"),
                        }
                        if obs_seen:
                            spec["entity_previously_observed"] = True
            if rw_prev_key == pre_prev_key:
                res = res_pre
            else:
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
        except (sqlite3.Error, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"temporal_state_error:{exc}"}, 1)


def cmd_predict_model(args: argparse.Namespace) -> int:
    """V14 Domain 2 & Part III Predictive Model Registry & Prediction Comparison inside journal.db."""
    _v14_import_dir()
    from v14 import run_prediction_engine

    if args.pm_cmd in ("status", "select"):
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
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

    if args.pm_cmd != "register" and not db_exists_or_reject_symlink(args.db):
        return _emit({"valid": False, "error": "model_not_found"}, 1)

    now_iso = _now_iso()
    db_path = Path(args.db)
    if args.pm_cmd == "register":
        try:
            b_err = finite_float(spec, "baseline_error", 0.1)
            if b_err < 0.0:
                raise ValueError("baseline_error must be >= 0.0")
            s2 = dict(spec, action="register", initial_registration=True)
            res_pre = run_prediction_engine(s2)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res_pre.get("valid", False):
            return _emit(res_pre, 1)

    with closing_conn(_connect(db_path)) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")

            if args.pm_cmd == "register":
                b_err = finite_float(spec, "baseline_error", 0.1)
                res = res_pre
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
        except (sqlite3.Error, json.JSONDecodeError, ValueError, TypeError, KeyError, OverflowError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"predict_model_error:{exc}"}, 1)


def cmd_knowledge(args: argparse.Namespace) -> int:
    """V15 Domain 1 Persistent Typed Knowledge Substrate & Relationships inside single journal.db."""
    _v14_import_dir()
    from v15 import KNOWLEDGE_RELATIONS, evaluate_knowledge_record

    if args.kn_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "knowledge_records"):
                return _emit({"valid": True, "read_only": True, "count": 0, "records": [], "relations": []}, 0)
            dom = args.domain.strip()
            ktype = args.knowledge_type.strip()
            kr_sql = _KNOWLEDGE_QUERY_MAP[(bool(dom), bool(ktype))]
            kr_params = [v for v in (dom, ktype) if v]
            recs = [dict(r) for r in conn_ro.execute(kr_sql, kr_params).fetchall()]
            rels = [dict(r) for r in conn_ro.execute("SELECT * FROM knowledge_relations ORDER BY created_at DESC LIMIT 100").fetchall()] if _has_table(conn_ro, "knowledge_relations") else []
            return _emit({"valid": True, "read_only": True, "count": len(recs), "records": recs, "relations": rels}, 0)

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

    with closing_conn(_connect(Path(args.db))) as conn:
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
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"knowledge_record_error:{exc}"}, 1)


def cmd_decision_state(args: argparse.Namespace) -> int:
    """V16 Part VI & VIII Persistent Decision Records & Drift Monitoring inside single journal.db."""
    _v14_import_dir()
    from v11._common import any_secret_text, loads_strict_json, req_str, strict_int
    from v16 import evaluate_commitment_gate, evaluate_decision_monitoring

    if args.ds_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "decision_records_v16"):
                return _emit({"valid": True, "read_only": True, "count": 0, "decisions": [], "monitoring": []}, 0)
            did_q = args.decision_id.strip()
            ds_sql = _DECISION_STATE_QUERY_MAP[bool(did_q)]
            dm_sql = _DECISION_MON_QUERY_MAP[bool(did_q)]
            d_params = (did_q,) if did_q else ()
            recs = [dict(r) for r in conn_ro.execute(ds_sql, d_params).fetchall()]
            mons = (
                [dict(r) for r in conn_ro.execute(dm_sql, d_params).fetchall()]
                if _has_table(conn_ro, "decision_monitoring_v16")
                else []
            )
            return _emit({"valid": True, "read_only": True, "count": len(recs), "decisions": recs, "monitoring": mons}, 0)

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

        with closing_conn(_connect(Path(args.db))) as conn:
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
            except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                return _emit({"valid": False, "error": f"decision_state_db_error:{exc}"}, 1)

    # monitor prediction vs observed outcome preserving & cross-validating original stored prediction
    try:
        res = evaluate_decision_monitoring(spec)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not res.get("valid", False):
        return _emit(res, 1)

    baseline_row = None
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is not None and _has_table(conn_ro, "decision_records_v16"):
            baseline_row = conn_ro.execute(_DECISION_BASELINE_SQL, (res["decision_id"],)).fetchone()

    if baseline_row is not None:
        from efficiency import finite_float

        try:
            stored_pred = loads_strict_json(
                str(baseline_row["original_prediction_json"]),
                "stored original_prediction_json",
            )
            if not isinstance(stored_pred, dict):
                raise ValueError("stored original_prediction_json must be a JSON object")
            if "expected_effect" not in stored_pred or "expected_cost" not in stored_pred:
                raise ValueError("stored original_prediction_json missing expected_effect/expected_cost")
            base_eff = finite_float(stored_pred, "expected_effect", 0.0)
            base_cost = finite_float(stored_pred, "expected_cost", 0.0)
            if base_cost < 0.0:
                raise ValueError("stored original_prediction_json expected_cost must be >= 0")
        except (ValueError, OverflowError, TypeError) as exc:
            return _emit(
                {
                    "valid": False,
                    "decision_id": res["decision_id"],
                    "baseline_cross_validated": False,
                    "error": f"corrupt_original_prediction_json:{exc}",
                },
                1,
            )

        has_spec_eff = "expected_effect" in spec and spec["expected_effect"] is not None
        has_spec_cost = "expected_cost" in spec and spec["expected_cost"] is not None
        mismatch = (
            (has_spec_eff and abs(float(res["expected_effect"]) - base_eff) > 1e-9)
            or (has_spec_cost and abs(float(res["expected_cost"]) - base_cost) > 1e-9)
        )
        spec_eff = float(res["expected_effect"])
        spec_cost = float(res["expected_cost"])
        cross_spec = dict(spec)
        cross_spec["expected_effect"] = base_eff
        cross_spec["expected_cost"] = base_cost
        try:
            res = evaluate_decision_monitoring(cross_spec)
        except (ValueError, OverflowError, TypeError) as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

        if mismatch:
            if "original_prediction_mismatch" not in res["material_triggers"]:
                res["material_triggers"].append("original_prediction_mismatch")
            res["drift_detected"] = True
            res["reconsideration_triggered"] = not bool(res.get("oscillation_blocked", False))
            res["spec_expected_effect"] = spec_eff
            res["spec_expected_cost"] = spec_cost

        res["baseline_cross_validated"] = True
        res["baseline_source"] = "decision_records_v16"
        res["baseline_version"] = int(baseline_row["version"])
        res["baseline_mismatch_detected"] = bool(mismatch)
    else:
        res["baseline_cross_validated"] = False
        res["baseline_source"] = "spec_only"
        res["baseline_mismatch_detected"] = False

    with closing_conn(_connect(Path(args.db))) as conn:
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
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"decision_monitor_db_error:{exc}"}, 1)



def cmd_assurance_event(args: argparse.Namespace) -> int:
    """V17 Domain 5 Persistent Runtime Invariant & Fault Containment Events inside single journal.db."""
    _v14_import_dir()
    from v11._common import any_secret_text, loads_strict_json
    from v17 import evaluate_runtime_invariants

    if args.ae_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "assurance_events_v17"):
                return _emit({"valid": True, "read_only": True, "count": 0, "events": []}, 0)
            bnd = args.boundary.strip().lower()
            ae_sql = _ASSURANCE_EVENT_QUERY_MAP[bool(bnd)]
            rows = [dict(r) for r in conn_ro.execute(ae_sql, (bnd,) if bnd else ()).fetchall()]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "events": rows}, 0)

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
    with closing_conn(_connect(Path(args.db))) as conn:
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
        except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"assurance_event_db_error:{exc}"}, 1)
