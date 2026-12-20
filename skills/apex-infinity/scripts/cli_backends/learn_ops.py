#!/usr/bin/env python3
"""APEX INFINITY V4 — Persistent Cross-Conversation Meta-Learning Engine (stdlib + SQLite FTS5).

Maintains project-independent, privacy-filtered generalized principles across invocations in
skill-local state (state/learning/learning.db, 0700/0600). Single experiences create
provisional candidates only; admission requires independent corroboration; negative transfer
retires harmful policies; kernel security and authorization code are never modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

_LEARN_SCRIPTS = str(Path(__file__).resolve().parent.parent)
if _LEARN_SCRIPTS not in sys.path:
    sys.path.insert(0, _LEARN_SCRIPTS)

from apex_common import (
    any_secret_text,
    closing_conn,
    connect_ro as _common_connect_ro,
    connect_rw as _common_connect_rw,
    db_exists_or_reject_symlink,
    emit_json,
    finite_float,
    has_sensitive_os_path_or_secret,
    has_table as _has_table,
    immediate_tx,
    loads_strict_json,
    now_iso as _now_iso,
    opt_str,
    privacy_check as _privacy_check,
    req_str,
    stamp_store_schema_meta,
    strict_bool,
    strict_int,
)
from cli_backends import default_skill_db, learn_retrieve_empty_payload, resolve_connector, scripts_dir_str
from cli_backends.consts import LEARNING_CATEGORIES, OUTCOME_TYPES

SCHEMA_VERSION = "7.0"
_COMPACT_MODE = False
_FORMAT_MODE = "json"
_TOKEN_GE2_RE = re.compile(r"[A-Za-z0-9_]{2,}")
_TOKEN_ANY_RE = re.compile(r"[A-Za-z0-9_]+")
_LOWER_TOKEN_RE = re.compile(r"[a-z0-9_]+")

CATEGORY_ALIASES = {
    "general_semantic": "semantic",
    "procedural_methodological": "procedural",
    "reasoning_epistemic": "reasoning",
    "strategic_decision": "strategic",
    "empirical_policy": "predictive",
}
LOGICAL_STORE_MAP = {
    "semantic": "general_knowledge",
    "procedural": "procedures_reasoning",
    "reasoning": "procedures_reasoning",
    "epistemic": "procedures_reasoning",
    "strategic": "strategic_predictive",
    "predictive": "strategic_predictive",
    "metacognitive": "metacognitive_efficiency",
    "operational": "metacognitive_efficiency",
    "efficiency": "metacognitive_efficiency",
}


def _default_db_path() -> Path:
    return Path(default_skill_db("learning", "learning.db"))


def _emit(payload: Dict[str, Any], code: int = 0) -> int:
    return emit_json(
        payload,
        code,
        schema_version=SCHEMA_VERSION,
        compact_mode=_COMPACT_MODE,
        format_mode=_FORMAT_MODE,
        drop_keys=("schema_version",),
        keep_empty=("valid", "error", "status", "learn_id", "count", "learnings"),
    )


_LEARN_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS learnings (
    learn_id TEXT PRIMARY KEY,
    norm_hash TEXT NOT NULL,
    category TEXT NOT NULL,
    principle TEXT NOT NULL,
    applicability TEXT NOT NULL,
    evidence_summary TEXT NOT NULL,
    support_count INTEGER NOT NULL,
    contradiction_count INTEGER NOT NULL,
    confidence REAL NOT NULL,
    calibration_state TEXT NOT NULL,
    limitations TEXT NOT NULL,
    version INTEGER NOT NULL,
    eval_status TEXT NOT NULL,
    last_outcome TEXT NOT NULL,
    baseline_rate REAL,
    applied_rate REAL,
    created_at TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS learnings_fts USING fts5(
    learn_id UNINDEXED,
    category UNINDEXED,
    applicability,
    principle
);
CREATE TABLE IF NOT EXISTS learning_effectiveness (
    learn_id TEXT PRIMARY KEY,
    retrieval_count INTEGER NOT NULL DEFAULT 0,
    application_count INTEGER NOT NULL DEFAULT 0,
    successful_applications INTEGER NOT NULL DEFAULT 0,
    failed_applications INTEGER NOT NULL DEFAULT 0,
    redundant_count INTEGER NOT NULL DEFAULT 0,
    stale_count INTEGER NOT NULL DEFAULT 0,
    harmful_count INTEGER NOT NULL DEFAULT 0,
    transfer_contexts_json TEXT NOT NULL DEFAULT '[]',
    usefulness_score REAL NOT NULL DEFAULT 0.0,
    last_validated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learning_provenance (
    event_id TEXT PRIMARY KEY,
    learn_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    detail TEXT NOT NULL,
    context_tag TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS playbooks (
    playbook_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    applicability TEXT NOT NULL,
    inputs_json TEXT NOT NULL,
    required_caps_json TEXT NOT NULL,
    method_steps_json TEXT NOT NULL,
    expected_output TEXT NOT NULL,
    verification_procedure TEXT NOT NULL,
    resource_profile TEXT NOT NULL,
    failure_conditions TEXT NOT NULL,
    benchmark_refs TEXT NOT NULL,
    limitations TEXT NOT NULL,
    version INTEGER NOT NULL,
    lifecycle_state TEXT NOT NULL,
    support_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS playbook_edges (
    composite_id TEXT NOT NULL,
    component_id TEXT NOT NULL,
    PRIMARY KEY (composite_id, component_id)
);
CREATE TABLE IF NOT EXISTS playbook_meta_v11 (
    playbook_id TEXT PRIMARY KEY,
    preconditions_json TEXT NOT NULL DEFAULT '[]',
    decision_branches_json TEXT NOT NULL DEFAULT '[]',
    recovery_methods_json TEXT NOT NULL DEFAULT '[]',
    isolated_test_passed INTEGER NOT NULL DEFAULT 0,
    held_out_passed INTEGER NOT NULL DEFAULT 0,
    shadow_passed INTEGER NOT NULL DEFAULT 0,
    transfer_contexts_json TEXT NOT NULL DEFAULT '[]',
    transfer_fail_contexts_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS playbook_meta_v12 (
    playbook_id TEXT PRIMARY KEY,
    problem_signature TEXT NOT NULL DEFAULT '',
    operator_composition_json TEXT NOT NULL DEFAULT '[]',
    abstraction_level TEXT NOT NULL DEFAULT 'DISCOVERED',
    negative_transfer_tested INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS org_templates (
    template_id TEXT PRIMARY KEY,
    problem_signature TEXT NOT NULL,
    required_capabilities_json TEXT NOT NULL,
    structure_type TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    isolated_test_passed INTEGER NOT NULL DEFAULT 0,
    held_out_passed INTEGER NOT NULL DEFAULT 0,
    shadow_passed INTEGER NOT NULL DEFAULT 0,
    negative_transfer_tested INTEGER NOT NULL DEFAULT 0,
    negative_transfer_count INTEGER NOT NULL DEFAULT 0,
    transfer_contexts_json TEXT NOT NULL DEFAULT '[]',
    transfer_fail_contexts_json TEXT NOT NULL DEFAULT '[]',
    applicability_limitations TEXT NOT NULL DEFAULT '',
    support_count INTEGER NOT NULL DEFAULT 0,
    failure_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS knowledge_artifacts (
    artifact_id TEXT PRIMARY KEY,
    knowledge_type TEXT NOT NULL,
    proposition_summary TEXT NOT NULL,
    applicability TEXT NOT NULL,
    validation_procedure TEXT NOT NULL,
    limitations TEXT NOT NULL,
    provenance TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    independently_validated INTEGER NOT NULL DEFAULT 0,
    retrieval_count INTEGER NOT NULL DEFAULT 0,
    application_count INTEGER NOT NULL DEFAULT 0,
    successful_count INTEGER NOT NULL DEFAULT 0,
    negative_transfer_count INTEGER NOT NULL DEFAULT 0,
    usefulness_score REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_patterns (
    pattern_id TEXT PRIMARY KEY,
    applicability_conditions TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    supporting_observations INTEGER NOT NULL DEFAULT 0,
    held_out_tested INTEGER NOT NULL DEFAULT 0,
    negative_transfer INTEGER NOT NULL DEFAULT 0,
    baseline_score REAL NOT NULL DEFAULT 0.7,
    actual_score REAL NOT NULL DEFAULT 0.7,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learning_assurance_v17 (
    assurance_id TEXT PRIMARY KEY,
    target_id TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    supporting_observations INTEGER NOT NULL DEFAULT 0,
    held_out_tested INTEGER NOT NULL DEFAULT 0,
    negative_transfer INTEGER NOT NULL DEFAULT 0,
    baseline_score REAL NOT NULL DEFAULT 0.7,
    actual_score REAL NOT NULL DEFAULT 0.7,
    can_authorize_execution INTEGER NOT NULL DEFAULT 0,
    kernel_mutation_blocked INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS invocation_experiences (
    exp_id TEXT PRIMARY KEY,
    profile TEXT NOT NULL,
    objective_category TEXT NOT NULL,
    reasoning_method TEXT NOT NULL,
    program_id TEXT NOT NULL,
    capabilities_json TEXT NOT NULL,
    strategy_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    failure_taxonomy TEXT NOT NULL,
    est_tokens INTEGER NOT NULL,
    verified_quality REAL NOT NULL,
    transfer_eligible INTEGER NOT NULL DEFAULT 0,
    source_domain TEXT NOT NULL,
    target_domain TEXT NOT NULL DEFAULT '',
    baseline_rate REAL,
    transfer_rate REAL,
    transfer_delta REAL,
    transfer_status TEXT NOT NULL DEFAULT 'OBSERVED',
    evidence_provenance TEXT NOT NULL,
    learn_id TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_learn_cat_status ON learnings(eval_status, category, confidence DESC);
CREATE INDEX IF NOT EXISTS idx_learn_status_conf ON learnings(eval_status, confidence DESC, support_count DESC);
CREATE INDEX IF NOT EXISTS idx_learn_norm_hash ON learnings(norm_hash, eval_status);
CREATE INDEX IF NOT EXISTS idx_learn_prov_id ON learning_provenance(learn_id, created_at);
CREATE INDEX IF NOT EXISTS idx_learn_eff_score ON learning_effectiveness(usefulness_score DESC);
CREATE INDEX IF NOT EXISTS idx_inv_exp_cat_out ON invocation_experiences(objective_category, outcome, transfer_eligible);
CREATE INDEX IF NOT EXISTS idx_inv_exp_created ON invocation_experiences(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inv_exp_trans_created ON invocation_experiences(transfer_eligible, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inv_exp_cat_created ON invocation_experiences(objective_category, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inv_exp_cat_trans_created ON invocation_experiences(objective_category, transfer_eligible, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_inv_exp_domain ON invocation_experiences(source_domain, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_playbooks_cat_state ON playbooks(category, lifecycle_state, support_count DESC);
CREATE INDEX IF NOT EXISTS idx_playbooks_state_sup ON playbooks(lifecycle_state, support_count DESC);
CREATE INDEX IF NOT EXISTS idx_org_tpl_state ON org_templates(lifecycle_state, problem_signature);
CREATE INDEX IF NOT EXISTS idx_ka_type_state ON knowledge_artifacts(knowledge_type, lifecycle_state, usefulness_score DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ka_state_score ON knowledge_artifacts(lifecycle_state, usefulness_score DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ka_type_score ON knowledge_artifacts(knowledge_type, usefulness_score DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ka_score ON knowledge_artifacts(usefulness_score DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ka_valid_score ON knowledge_artifacts(independently_validated, usefulness_score DESC);
CREATE INDEX IF NOT EXISTS idx_dp_state ON decision_patterns(lifecycle_state, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_dp_upd ON decision_patterns(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_la17_target ON learning_assurance_v17(target_id, lifecycle_state);
CREATE INDEX IF NOT EXISTS idx_la17_state_upd ON learning_assurance_v17(lifecycle_state, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_la17_upd ON learning_assurance_v17(updated_at DESC);
"""


def _post_init_learn(conn: sqlite3.Connection) -> None:
    stamp_store_schema_meta(conn, "learning")


_FACADE: Any = None


def _direct_connect(db_path: Path) -> sqlite3.Connection:
    return _common_connect_rw(db_path, _LEARN_SCHEMA_SQL, post_init=_post_init_learn)


def _connect(db_path: Path) -> sqlite3.Connection:
    return resolve_connector(globals(), "_connect", "_ORIGIN_CONNECT", _direct_connect, db_path)


def _log_provenance(conn: sqlite3.Connection, learn_id: str, stage: str, detail: str, context_tag: str = "", now_iso: str = "") -> None:
    conn.execute(
        "INSERT INTO learning_provenance VALUES (?, ?, ?, ?, ?, ?)",
        (str(uuid.uuid4())[:12], learn_id, stage, detail, context_tag, now_iso or _now_iso()),
    )


def _direct_connect_ro(db_path: Path) -> sqlite3.Connection | None:
    return _common_connect_ro(db_path)


def _connect_ro(db_path: Path) -> sqlite3.Connection | None:
    return resolve_connector(globals(), "_connect_ro", "_ORIGIN_CONNECT_RO", _direct_connect_ro, db_path)


def _calibrated_conf(support: int, contra: int, eval_status: str) -> float:
    if eval_status == "retired":
        return 0.0
    raw = (1.0 + support) / (2.0 + support + 2.0 * contra)
    if support <= 1 and contra == 0:
        return min(0.45, round(raw, 4))
    return min(0.95, round(raw, 4))


_AFTER_ACTION_STAGES = (
    "EXPERIENCE_OBSERVATION",
    "OUTCOME_ANALYSIS",
    "PATTERN_EXTRACTION",
    "ABSTRACTION",
    "GENERALIZATION",
    "PRIVACY_AND_CONTEXT_FILTER",
    "EVIDENCE_EVALUATION",
    "NOVELTY_CHECK",
    "CONTRADICTION_CHECK",
    "LEARNING_ADMISSION",
    "PERSISTENT_KNOWLEDGE_UPDATE",
    "FUTURE_RETRIEVAL_READY",
)


def _validate_after_action_inputs(
    outcome: str,
    principle: str,
    applicability: str,
    evidence_summary: str,
    limitations: str,
    project_terms: str,
    no_lesson: bool,
) -> tuple[Dict[str, Any], int] | None:
    stages = list(_AFTER_ACTION_STAGES)
    if no_lesson:
        return (
            {
                "status": "skipped_no_reusable_lesson",
                "outcome": outcome,
                "invented_lesson": False,
                "pipeline_stages": stages[:6],
            },
            0,
        )
    if not principle.strip() or not applicability.strip():
        return ({"error": "principle and applicability must be non-empty unless --no-lesson is set"}, 1)
    p_terms = [x.strip() for x in project_terms.split(",") if x.strip()] if project_terms else []
    for lbl, val in (
        ("principle", principle),
        ("applicability", applicability),
        ("evidence_summary", evidence_summary),
        ("limitations", limitations),
    ):
        perr = _privacy_check(lbl, val, p_terms)
        if perr:
            return ({"error": "privacy_filter_rejected", "detail": perr, "pipeline_stages": stages[:6]}, 1)
    return None


def _record_after_action_in_conn(
    conn: sqlite3.Connection,
    *,
    outcome: str,
    canonical_cat: str,
    principle: str,
    applicability: str,
    evidence_summary: str,
    limitations: str,
    contradicts: str,
    now_iso: str,
) -> Dict[str, Any]:
    stages = list(_AFTER_ACTION_STAGES)
    norm_text = " ".join(principle.strip().lower().split())
    norm_hash = hashlib.sha256(f"{canonical_cat}|{norm_text}".encode("utf-8")).hexdigest()[:24]

    contra_target_status = None
    if contradicts.strip():
        crow = conn.execute("SELECT * FROM learnings WHERE learn_id = ?", (contradicts.strip(),)).fetchone()
        if crow:
            new_c = int(crow["contradiction_count"]) + 1
            sup = int(crow["support_count"])
            new_status = "retired" if (new_c >= sup and new_c >= 2) else "contradicted"
            new_cal = "retired" if new_status == "retired" else "degraded"
            new_conf = _calibrated_conf(sup, new_c, new_status)
            conn.execute(
                "UPDATE learnings SET contradiction_count = ?, confidence = ?, calibration_state = ?, eval_status = ?, reviewed_at = ? WHERE learn_id = ?",
                (new_c, new_conf, new_cal, new_status, now_iso, contradicts.strip()),
            )
            contra_target_status = {"learn_id": contradicts.strip(), "eval_status": new_status, "confidence": new_conf}

    existing = conn.execute(
        "SELECT * FROM learnings WHERE norm_hash = ? AND eval_status != 'retired'",
        (norm_hash,),
    ).fetchone()
    if existing:
        sup = int(existing["support_count"]) + 1
        contra = int(existing["contradiction_count"])
        ver = int(existing["version"]) + 1
        new_status = "admitted" if (sup >= 2 and contra == 0) else existing["eval_status"]
        new_cal = "calibrated" if new_status == "admitted" else existing["calibration_state"]
        conf = _calibrated_conf(sup, contra, new_status)
        conn.execute(
            "UPDATE learnings SET support_count = ?, confidence = ?, calibration_state = ?, version = ?, eval_status = ?, last_outcome = ?, reviewed_at = ? WHERE learn_id = ?",
            (sup, conf, new_cal, ver, new_status, outcome, now_iso, existing["learn_id"]),
        )
        _log_provenance(conn, existing["learn_id"], "ADMISSION" if new_status == "admitted" else "CONSOLIDATION", f"support={sup},outcome={outcome}", now_iso=now_iso)
        return {
            "status": "consolidated",
            "learn_id": existing["learn_id"],
            "category": canonical_cat,
            "logical_store": LOGICAL_STORE_MAP.get(canonical_cat, "general_knowledge"),
            "support_count": sup,
            "contradiction_count": contra,
            "confidence": conf,
            "calibration_state": new_cal,
            "eval_status": new_status,
            "contradicted_prior": contra_target_status,
            "pipeline_stages": stages,
        }

    lid = str(uuid.uuid4())[:12]
    conf = _calibrated_conf(1, 0, "candidate")
    conn.execute(
        "INSERT INTO learnings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)",
        (
            lid,
            norm_hash,
            canonical_cat,
            principle.strip(),
            applicability.strip(),
            evidence_summary.strip() or f"abstracted_from:{outcome}",
            1,
            0,
            conf,
            "provisional_candidate",
            limitations.strip() or "Single observation; requires corroboration",
            1,
            "candidate",
            outcome,
            now_iso,
            now_iso,
        ),
    )
    conn.execute(
        "INSERT INTO learnings_fts (learn_id, category, applicability, principle) VALUES (?, ?, ?, ?)",
        (lid, canonical_cat, applicability.strip(), principle.strip()),
    )
    conn.execute(
        "INSERT OR IGNORE INTO learning_effectiveness (learn_id, last_validated_at) VALUES (?, ?)",
        (lid, now_iso),
    )
    _log_provenance(conn, lid, "CANDIDATE", f"cat={canonical_cat},outcome={outcome}", now_iso=now_iso)
    return {
        "status": "admitted_provisional_candidate",
        "learn_id": lid,
        "category": canonical_cat,
        "logical_store": LOGICAL_STORE_MAP.get(canonical_cat, "general_knowledge"),
        "support_count": 1,
        "confidence": conf,
        "calibration_state": "provisional_candidate",
        "eval_status": "candidate",
        "auto_promoted_universal": False,
        "contradicted_prior": contra_target_status,
        "pipeline_stages": stages,
    }


def record_after_action(
    db_path: Path,
    outcome: str,
    category: str = "procedural_methodological",
    principle: str = "",
    applicability: str = "",
    evidence_summary: str = "",
    limitations: str = "",
    project_terms: str = "",
    contradicts: str = "",
    no_lesson: bool = False,
) -> tuple[Dict[str, Any], int]:
    """Execute 12-stage privacy-filtered after-action learning cycle without emitting stdout."""
    early = _validate_after_action_inputs(
        outcome, principle, applicability, evidence_summary, limitations, project_terms, no_lesson
    )
    if early is not None:
        return early

    canonical_cat = CATEGORY_ALIASES.get(category, category)
    now_iso = _now_iso()
    with closing_conn(_connect(db_path)) as conn:
        with immediate_tx(conn):
            res = _record_after_action_in_conn(
                conn,
                outcome=outcome,
                canonical_cat=canonical_cat,
                principle=principle,
                applicability=applicability,
                evidence_summary=evidence_summary,
                limitations=limitations,
                contradicts=contradicts,
                now_iso=now_iso,
            )
    return (res, 0)


def cmd_after_action(args: argparse.Namespace) -> int:
    payload, code = record_after_action(
        Path(args.db),
        args.outcome,
        args.category,
        args.principle,
        args.applicability,
        args.evidence_summary,
        args.limitations,
        args.project_terms,
        args.contradicts,
        args.no_lesson,
    )
    return _emit(payload, code)


_RETRIEVE_SQL_TEMPLATES: Dict[tuple[bool, bool, bool, bool], str] = {
    (True, True, False, False): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?) AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, True, False, True): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?) AND l.category = ? AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, True, True, False): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?, ?) AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, True, True, True): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?, ?) AND l.category = ? AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, False, False, False): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id WHERE l.eval_status IN (?) AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, False, False, True): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id WHERE l.eval_status IN (?) AND l.category = ? AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, False, True, False): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id WHERE l.eval_status IN (?, ?) AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (True, False, True, True): "SELECT l.*, (-bm25(learnings_fts)) AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l JOIN learnings_fts f ON l.learn_id = f.learn_id WHERE l.eval_status IN (?, ?) AND l.category = ? AND l.confidence >= ? AND learnings_fts MATCH ? ORDER BY (l.eval_status = 'admitted') DESC, bm25(learnings_fts) ASC, l.confidence DESC LIMIT ?",
    (False, True, False, False): "SELECT l.*, 0.0 AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?) AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, True, False, True): "SELECT l.*, 0.0 AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?) AND l.category = ? AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, True, True, False): "SELECT l.*, 0.0 AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?, ?) AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, True, True, True): "SELECT l.*, 0.0 AS _bm25, COALESCE(e.stale_count, 0) AS _stale_cnt, COALESCE(e.harmful_count, 0) AS _harm_cnt, COALESCE(e.usefulness_score, 0.0) AS _usefulness FROM learnings l LEFT JOIN learning_effectiveness e ON l.learn_id = e.learn_id WHERE l.eval_status IN (?, ?) AND l.category = ? AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, False, False, False): "SELECT l.*, 0.0 AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l WHERE l.eval_status IN (?) AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, False, False, True): "SELECT l.*, 0.0 AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l WHERE l.eval_status IN (?) AND l.category = ? AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, False, True, False): "SELECT l.*, 0.0 AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l WHERE l.eval_status IN (?, ?) AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
    (False, False, True, True): "SELECT l.*, 0.0 AS _bm25, 0 AS _stale_cnt, 0 AS _harm_cnt, 0.0 AS _usefulness FROM learnings l WHERE l.eval_status IN (?, ?) AND l.category = ? AND l.confidence >= ? ORDER BY (l.eval_status = 'admitted') DESC, l.confidence DESC, l.support_count DESC LIMIT ?",
}


_PLAYBOOK_MATCH_SQL_TEMPLATES: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM playbooks WHERE lifecycle_state IN (?, ?) ORDER BY (lifecycle_state = 'ACTIVE') DESC, support_count DESC LIMIT 20",
    (True, False): "SELECT * FROM playbooks WHERE lifecycle_state IN (?, ?, ?) ORDER BY (lifecycle_state = 'ACTIVE') DESC, support_count DESC LIMIT 20",
    (False, True): "SELECT * FROM playbooks WHERE lifecycle_state IN (?, ?) AND category = ? ORDER BY (lifecycle_state = 'ACTIVE') DESC, support_count DESC LIMIT 20",
    (True, True): "SELECT * FROM playbooks WHERE lifecycle_state IN (?, ?, ?) AND category = ? ORDER BY (lifecycle_state = 'ACTIVE') DESC, support_count DESC LIMIT 20",
}

_ORG_TEMPLATE_MATCH_SQL_TEMPLATES: Dict[bool, str] = {
    False: "SELECT * FROM org_templates WHERE lifecycle_state IN (?, ?, ?) ORDER BY version DESC, support_count DESC",
    True: "SELECT * FROM org_templates WHERE lifecycle_state IN (?, ?, ?, ?, ?, ?, ?, ?) ORDER BY version DESC, support_count DESC",
}
_ALLOWED_ORG_TEMPLATE_STATES: frozenset[str] = frozenset({
    "ACTIVE", "SHADOW", "HELD_OUT_VALIDATED", "TESTED", "ABSTRACTED", "CANDIDATE", "DISCOVERED", "REVISED",
})

_KA_QUERY_SQL_TEMPLATES: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM knowledge_artifacts WHERE lifecycle_state IN ('ADMITTED', 'MONITORED') ORDER BY usefulness_score DESC, updated_at DESC LIMIT 50",
    (True, False): "SELECT * FROM knowledge_artifacts ORDER BY usefulness_score DESC, updated_at DESC LIMIT 50",
    (False, True): "SELECT * FROM knowledge_artifacts WHERE knowledge_type = ? AND lifecycle_state IN ('ADMITTED', 'MONITORED') ORDER BY usefulness_score DESC, updated_at DESC LIMIT 50",
    (True, True): "SELECT * FROM knowledge_artifacts WHERE knowledge_type = ? ORDER BY usefulness_score DESC, updated_at DESC LIMIT 50",
}

_DP_QUERY_SQL_TEMPLATES: Dict[bool, str] = {
    False: "SELECT * FROM decision_patterns WHERE lifecycle_state IN ('CANARY', 'ACTIVE') ORDER BY updated_at DESC LIMIT 50",
    True: "SELECT * FROM decision_patterns ORDER BY updated_at DESC LIMIT 50",
}

_LA_QUERY_SQL_TEMPLATES: Dict[bool, str] = {
    False: "SELECT * FROM learning_assurance_v17 WHERE lifecycle_state IN ('CANARY', 'ACTIVE') ORDER BY updated_at DESC LIMIT 50",
    True: "SELECT * FROM learning_assurance_v17 ORDER BY updated_at DESC LIMIT 50",
}

_EXP_QUERY_SQL_TEMPLATES: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM invocation_experiences ORDER BY created_at DESC LIMIT 20",
    (True, False): "SELECT * FROM invocation_experiences WHERE transfer_eligible = 1 ORDER BY created_at DESC LIMIT 20",
    (False, True): "SELECT * FROM invocation_experiences WHERE objective_category = ? ORDER BY created_at DESC LIMIT 20",
    (True, True): "SELECT * FROM invocation_experiences WHERE objective_category = ? AND transfer_eligible = 1 ORDER BY created_at DESC LIMIT 20",
}


def retrieve_learnings(
    db_path: Path,
    query: str = "",
    category: str = "",
    include_candidates: bool = False,
    limit: int = 10,
    min_confidence: float = 0.0,
    token_budget: int = 0,
    compact: bool = False,
    ultra_compact: bool = False,
    applicability_context: str = "",
) -> tuple[Dict[str, Any], int]:
    """Read-only precision-ranked retrieval across generalized principles (ranks phrase/overlap/applicability & demotes stale/harmful)."""
    if not math.isfinite(min_confidence) or not (0.0 <= min_confidence <= 1.0):
        return ({"error": "min_confidence must be finite within [0.0, 1.0]"}, 1)
    if token_budget < 0:
        return ({"error": "token_budget must be >= 0"}, 1)
    with closing_conn(_connect_ro(db_path)) as conn:
        if conn is None:
            return (learn_retrieve_empty_payload(), 0)
        raw_tokens = _TOKEN_GE2_RE.findall(query.lower()) if query.strip() else []
        if query.strip() and not raw_tokens:
            raw_tokens = _TOKEN_ANY_RE.findall(query.lower())
        q_tokens = list(dict.fromkeys(raw_tokens[:12]))
        ctx_tokens = set(_TOKEN_GE2_RE.findall(applicability_context.lower())) if applicability_context.strip() else set()
        cat_filter = CATEGORY_ALIASES.get(category, category) if category else ""
        statuses = ("admitted", "candidate") if include_candidates else ("admitted",)
        has_eff = _has_table(conn, "learning_effectiveness")
        fetch_limit = max(20, min(max(1, limit) * 4, 50))
        has_query = bool(query.strip())
        has_cat = bool(cat_filter)
        sql_tmpl = _RETRIEVE_SQL_TEMPLATES[(has_query, has_eff, bool(include_candidates), has_cat)]
        params: List[Any] = [*statuses]
        if has_cat:
            params.append(cat_filter)
        params.append(min_confidence)
        if has_query:
            all_toks = _TOKEN_ANY_RE.findall(query.strip())
            safe_q = " OR ".join(f'"{t}"' for t in dict.fromkeys(all_toks[:12])) if all_toks else ('"' + query.strip().replace('"', '""') + '"')
            params.append(safe_q)
        params.append(fetch_limit)
        raw_rows = [dict(r) for r in conn.execute(sql_tmpl, params).fetchall()]

    q_phrase = " ".join(query.strip().lower().split())
    scored: List[tuple[float, Dict[str, Any]]] = []
    for r in raw_rows:
        harm_cnt = int(r.pop("_harm_cnt", 0) or 0)
        stale_cnt = int(r.pop("_stale_cnt", 0) or 0)
        usefulness = float(r.pop("_usefulness", 0.0) or 0.0)
        bm25_pos = float(r.pop("_bm25", 0.0) or 0.0)
        if not include_candidates and harm_cnt >= 2:
            continue
        p_low = str(r.get("principle", "")).lower()
        a_low = str(r.get("applicability", "")).lower()
        doc_tokens = set(_TOKEN_ANY_RE.findall(f"{p_low} {a_low}"))
        phrase_hit = 1.0 if (q_phrase and q_phrase in f"{p_low} {a_low}") else 0.0
        matched_q = sum(1 for t in q_tokens if t in doc_tokens)
        cov = (matched_q / len(q_tokens)) if q_tokens else 0.0
        app_tokens = set(_TOKEN_GE2_RE.findall(a_low))
        app_boost = 0.0
        if ctx_tokens and app_tokens:
            ov = len(ctx_tokens & app_tokens)
            app_boost = (1.5 * (ov / max(1, min(len(ctx_tokens), len(app_tokens))))) if ov > 0 else -1.2
        contra = int(r.get("contradiction_count", 0) or 0)
        adm_boost = 1.0 if r.get("eval_status") == "admitted" else 0.0
        rank_score = (
            adm_boost
            + 3.0 * phrase_hit
            + 2.8 * cov
            + 0.25 * max(-2.0, min(bm25_pos, 8.0))
            + app_boost
            + float(r.get("confidence", 0.0))
            + 0.35 * usefulness
            - 1.0 * contra
            - 0.9 * stale_cnt
            - 1.5 * harm_cnt
        )
        scored.append((rank_score, r))

    scored.sort(key=lambda item: (item[0], float(item[1].get("confidence", 0.0))), reverse=True)
    ranked_rows = [r for _, r in scored][: max(1, min(limit, 50))]

    rows: List[Dict[str, Any]] = []
    seen_principles: set[str] = set()
    est_tokens = 0
    for r in ranked_rows:
        norm_p = " ".join(str(r.get("principle", "")).lower().split())
        if norm_p in seen_principles:
            continue
        seen_principles.add(norm_p)
        if ultra_compact:
            item = {"cat": r["category"], "p": r["principle"], "app": r["applicability"]}
        elif compact:
            item = {k: r[k] for k in ("learn_id", "category", "principle", "applicability", "confidence", "eval_status")}
        else:
            item = {**r, "logical_store": LOGICAL_STORE_MAP.get(r["category"], "general_knowledge")}
        tok = max(1, len(json.dumps(item, separators=(",", ":"))) // 4)
        if token_budget > 0 and rows and (est_tokens + tok) > token_budget:
            break
        rows.append(item)
        est_tokens += tok
    if ultra_compact:
        return ({"count": len(rows), "tok": est_tokens, "learnings": rows}, 0)
    return ({"read_only": True, "db_exists": True, "compact": compact, "estimated_tokens": est_tokens, "count": len(rows), "learnings": rows}, 0)


def cmd_retrieve(args: argparse.Namespace) -> int:
    payload, code = retrieve_learnings(
        Path(args.db),
        args.query,
        args.category,
        args.include_candidates,
        args.limit,
        args.min_confidence,
        args.token_budget,
        bool(getattr(args, "compact", False)),
        bool(getattr(args, "ultra_compact", False)),
        getattr(args, "context", ""),
    )
    return _emit(payload, code)


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Evaluate learned principle against baseline; auto-retire on negative transfer."""
    for name, val in (("baseline_rate", args.baseline_rate), ("applied_rate", args.applied_rate)):
        if not math.isfinite(val) or not (0.0 <= val <= 1.0):
            return _emit({"error": f"{name} must be finite within [0.0, 1.0]"}, 1)
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "learning_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        now_iso = _now_iso()
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM learnings WHERE learn_id = ?", (args.learn_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "learning_not_found"}, 1)
        delta = round(args.applied_rate - args.baseline_rate, 4)
        neg_transfer = delta < -0.05
        if neg_transfer:
            new_status, new_cal, new_conf = "retired", "retired", 0.0
        elif delta >= 0.05 and int(row["support_count"]) >= 2 and int(row["contradiction_count"]) == 0:
            new_status, new_cal, new_conf = "admitted", "calibrated", min(0.95, round(float(row["confidence"]) + 0.05, 4))
        else:
            new_status, new_cal, new_conf = row["eval_status"], row["calibration_state"], float(row["confidence"])
        conn.execute(
            "UPDATE learnings SET eval_status = ?, calibration_state = ?, confidence = ?, baseline_rate = ?, applied_rate = ?, reviewed_at = ? WHERE learn_id = ?",
            (new_status, new_cal, new_conf, args.baseline_rate, args.applied_rate, now_iso, args.learn_id),
        )
        _log_provenance(conn, args.learn_id, "RETIRED" if neg_transfer else "TRANSFER_EVAL", f"delta={delta},neg={neg_transfer}", now_iso=now_iso)
        conn.execute("COMMIT")
    return _emit(
        {
            "learn_id": args.learn_id,
            "baseline_rate": args.baseline_rate,
            "applied_rate": args.applied_rate,
            "improvement_delta": delta,
            "negative_transfer_detected": neg_transfer,
            "eval_status": new_status,
            "calibration_state": new_cal,
            "confidence": new_conf,
            "modifies_kernel_security": False,
        },
        2 if neg_transfer else 0,
    )


def cmd_retire(args: argparse.Namespace) -> int:
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"retired": 0, "learn_id": args.learn_id}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE learnings SET eval_status = 'retired', calibration_state = 'retired', confidence = 0.0, reviewed_at = ? WHERE learn_id = ?",
            (_now_iso(), args.learn_id),
        )
        if cur.rowcount:
            _log_provenance(conn, args.learn_id, "RETIRED", "manual_or_policy_retirement")
        conn.execute("COMMIT")
    return _emit({"retired": cur.rowcount, "learn_id": args.learn_id}, 0 if cur.rowcount else 1)


def cmd_retrieval_eval(args: argparse.Namespace) -> int:
    """V8 Learning Effectiveness: evaluate retrieval utility, application outcome & cross-context transfer."""
    verdict = args.verdict
    ctx = args.context_tag.strip()
    pterms = [t.strip() for t in getattr(args, "project_terms", "").split(",") if t.strip()]
    if has_sensitive_os_path_or_secret({"context_tag": ctx, "learn_id": args.learn_id}):
        return _emit({"error": "privacy_filter_rejected", "detail": "sensitive_os_path_or_secret"}, 1)
    if ctx:
        perr = _privacy_check("context_tag", ctx, pterms)
        if perr:
            return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
    now_iso = _now_iso()
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "learning_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM learnings WHERE learn_id = ?", (args.learn_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "learning_not_found"}, 1)
        conn.execute("INSERT OR IGNORE INTO learning_effectiveness (learn_id, last_validated_at) VALUES (?, ?)", (args.learn_id, now_iso))
        eff = dict(conn.execute("SELECT * FROM learning_effectiveness WHERE learn_id = ?", (args.learn_id,)).fetchone())
        ret_n = int(eff["retrieval_count"]) + 1
        app_n = int(eff["application_count"])
        succ_n = int(eff["successful_applications"])
        fail_n = int(eff["failed_applications"])
        red_n = int(eff["redundant_count"]) + (1 if verdict == "redundant" else 0)
        stale_n = int(eff["stale_count"]) + (1 if verdict == "stale" else 0)
        harm_n = int(eff["harmful_count"]) + (1 if verdict in ("harmful", "contradictory") else 0)
        ctxs = json.loads(eff["transfer_contexts_json"] or "[]")
        if ctx and ctx not in ctxs:
            ctxs.append(ctx)

        if args.applied_success or verdict in ("correct", "applicable"):
            app_n += 1
            succ_n += 1
        elif args.applied_fail or verdict == "harmful":
            app_n += 1
            fail_n += 1

        usefulness = round((succ_n - 1.5 * fail_n - 2.0 * harm_n) / max(1, ret_n), 4)
        auto_retired = False
        new_status = row["eval_status"]
        new_cal = row["calibration_state"]
        new_conf = float(row["confidence"])
        if harm_n >= 2 or (fail_n >= 2 and succ_n == 0) or verdict == "harmful" and fail_n >= 1:
            new_status, new_cal, new_conf = "retired", "retired", 0.0
            auto_retired = True
            conn.execute("UPDATE learnings SET eval_status = ?, calibration_state = ?, confidence = ?, reviewed_at = ? WHERE learn_id = ?", (new_status, new_cal, new_conf, now_iso, args.learn_id))

        conn.execute(
            """UPDATE learning_effectiveness SET
               retrieval_count = ?, application_count = ?, successful_applications = ?, failed_applications = ?,
               redundant_count = ?, stale_count = ?, harmful_count = ?, transfer_contexts_json = ?,
               usefulness_score = ?, last_validated_at = ? WHERE learn_id = ?""",
            (ret_n, app_n, succ_n, fail_n, red_n, stale_n, harm_n, json.dumps(ctxs), usefulness, now_iso, args.learn_id),
        )
        _log_provenance(conn, args.learn_id, "RETIRED" if auto_retired else "APPLICATION", f"verdict={verdict},usefulness={usefulness}", ctx, now_iso)
        conn.execute("COMMIT")
    return _emit(
        {
            "learn_id": args.learn_id,
            "verdict": verdict,
            "retrieval_count": ret_n,
            "application_count": app_n,
            "successful_applications": succ_n,
            "failed_applications": fail_n,
            "distinct_transfer_contexts": len(ctxs),
            "generalization_verified": len(ctxs) >= 2 and succ_n >= 2 and fail_n == 0,
            "usefulness_score": usefulness,
            "auto_retired": auto_retired,
            "eval_status": new_status,
        },
        0,
    )


def cmd_provenance(args: argparse.Namespace) -> int:
    """Read-only audit history of a learned principle (preserves retired history)."""
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None:
            return _emit({"read_only": True, "db_exists": False, "events": []}, 0)
        tbls = {r[0] for r in conn_ro.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        lr = conn_ro.execute("SELECT learn_id, category, eval_status, confidence FROM learnings WHERE learn_id = ?", (args.learn_id,)).fetchone() if "learnings" in tbls else None
        eff = conn_ro.execute("SELECT * FROM learning_effectiveness WHERE learn_id = ?", (args.learn_id,)).fetchone() if "learning_effectiveness" in tbls else None
        evs = [dict(r) for r in conn_ro.execute("SELECT * FROM learning_provenance WHERE learn_id = ? ORDER BY rowid ASC", (args.learn_id,)).fetchall()] if "learning_provenance" in tbls else []
        return _emit(
            {
                "read_only": True,
                "db_initialized": bool(tbls & {"learnings", "learning_provenance"}),
                "learning": dict(lr) if lr else None,
                "effectiveness": dict(eff) if eff else None,
                "events": evs,
            },
            0,
        )


PLAYBOOK_STATES = ("DISCOVERED", "CANDIDATE", "VALIDATED", "ACTIVE", "REVISED", "RETIRED")


def cmd_playbook(args: argparse.Namespace) -> int:
    """V9 Cognitive Playbook Library: DISCOVERED -> CANDIDATE -> VALIDATED -> ACTIVE -> REVISED | RETIRED."""
    if args.pb_cmd == "match":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None:
                return _emit({"read_only": True, "count": 0, "playbooks": []}, 0)
            tbl = conn_ro.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='playbooks'").fetchone()
            if not tbl:
                return _emit({"read_only": True, "count": 0, "playbooks": []}, 0)
            inc_cand = bool(args.include_candidates)
            allowed = ("ACTIVE", "VALIDATED", "CANDIDATE") if inc_cand else ("ACTIVE", "VALIDATED")
            if not all(s in PLAYBOOK_STATES for s in allowed):
                raise ValueError(f"disallowed_playbook_state:{allowed!r}")
            cat_pb = str(args.category or "").strip()
            pb_params = (*allowed, cat_pb) if cat_pb else allowed
            rows = [
                dict(r)
                for r in conn_ro.execute(
                    _PLAYBOOK_MATCH_SQL_TEMPLATES[(inc_cand, bool(cat_pb))],
                    pb_params,
                ).fetchall()
            ]
            return _emit({"read_only": True, "count": len(rows), "playbooks": rows}, 0)

    now_iso = _now_iso()
    pb_pterms = [t.strip() for t in getattr(args, "project_terms", "").split(",") if t.strip()]
    if args.pb_cmd == "discover":
        if not args.category.strip() or not args.applicability.strip() or not args.verification.strip():
            return _emit({"error": "category, applicability, and verification_procedure must be non-empty"}, 1)
        def _reject_const(v: str) -> None:
            raise ValueError(f"invalid_json_constant:{v}")
        meta_lists: Dict[str, str] = {}
        for mlbl, mraw in (
            ("preconditions", getattr(args, "preconditions", "[]")),
            ("branches", getattr(args, "branches", "[]")),
            ("recovery_methods", getattr(args, "recovery_methods", "[]")),
        ):
            try:
                parsed = json.loads(mraw, parse_constant=_reject_const)
            except ValueError as exc:
                return _emit({"error": f"invalid_{mlbl}_json", "detail": str(exc)}, 1)
            if not isinstance(parsed, list):
                return _emit({"error": f"{mlbl}_must_be_json_list"}, 1)
            norm_m = json.dumps(parsed, separators=(",", ":"))
            perr = _privacy_check(mlbl, norm_m, pb_pterms)
            if perr:
                return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
            meta_lists[mlbl] = norm_m
        psig = getattr(args, "problem_signature", "").strip()
        if psig:
            perr = _privacy_check("problem_signature", psig, pb_pterms)
            if perr:
                return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
        op_raw = getattr(args, "operator_composition", "[]")
        try:
            op_parsed = json.loads(op_raw, parse_constant=_reject_const)
        except ValueError as exc:
            return _emit({"error": "invalid_operator_composition_json", "detail": str(exc)}, 1)
        if not isinstance(op_parsed, list) or not all(isinstance(x, str) and x.strip() for x in op_parsed):
            return _emit({"error": "operator_composition_must_be_string_list"}, 1)
        op_norm = json.dumps(op_parsed, separators=(",", ":"))
        perr = _privacy_check("operator_composition", op_norm, pb_pterms)
        if perr:
            return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
        for lbl, val in (
            ("applicability", args.applicability), ("steps", args.steps),
            ("verification", args.verification), ("limitations", args.limitations),
            ("playbook_id", args.playbook_id), ("category", args.category),
            ("inputs", args.inputs), ("required_caps", args.required_caps),
            ("expected_output", args.expected_output), ("failure_conditions", args.failure_conditions),
            ("resource_profile", args.resource_profile),
        ):
            perr = _privacy_check(lbl, val, pb_pterms)
            if perr:
                return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
        steps_list = [s.strip() for s in args.steps.split("|") if s.strip()]
        if not steps_list:
            return _emit({"error": "at least one method step required"}, 1)
        pid = args.playbook_id.strip() or str(uuid.uuid4())[:12]
        init_state = "CANDIDATE" if args.candidate else "DISCOVERED"
        abs_lvl = "ABSTRACTED" if getattr(args, "abstracted", False) else init_state
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing_pb = conn.execute("SELECT lifecycle_state FROM playbooks WHERE playbook_id = ?", (pid,)).fetchone()
            if existing_pb and existing_pb["lifecycle_state"] == "RETIRED":
                conn.execute("ROLLBACK")
                return _emit({"error": "retired_playbook_cannot_be_overwritten", "playbook_id": pid, "lifecycle_state": "RETIRED"}, 1)
            conn.execute("DELETE FROM playbook_edges WHERE composite_id = ?", (pid,))
            conn.execute(
                "INSERT OR REPLACE INTO playbooks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, 1, ?, 0, 0, ?, ?)",
                (
                    pid, args.category, args.applicability.strip(),
                    args.inputs, args.required_caps, json.dumps(steps_list),
                    args.expected_output.strip(), args.verification.strip(),
                    args.resource_profile, args.failure_conditions.strip(),
                    args.limitations.strip() or "Unvalidated discovered procedure",
                    init_state, now_iso, now_iso,
                ),
            )
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v11 VALUES (?, ?, ?, ?, 0, 0, 0, '[]', '[]', ?)",
                (pid, meta_lists["preconditions"], meta_lists["branches"], meta_lists["recovery_methods"], now_iso),
            )
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v12 VALUES (?, ?, ?, ?, 0, ?)",
                (pid, psig, op_norm, abs_lvl, now_iso),
            )
            _log_provenance(conn, pid, f"PLAYBOOK_{init_state}", f"cat={args.category}", now_iso=now_iso)
            conn.execute("COMMIT")
        return _emit({"status": "playbook_recorded", "playbook_id": pid, "lifecycle_state": init_state, "v12_stage": abs_lvl, "operator_composition": op_parsed, "auto_activated": False}, 0)

    if args.pb_cmd == "compose":
        if not args.applicability.strip() or not args.verification.strip():
            return _emit({"error": "applicability and verification must be non-empty"}, 1)
        for lbl, val in (
            ("applicability", args.applicability), ("verification", args.verification),
            ("category", args.category), ("playbook_id", args.playbook_id),
            ("resource_profile", args.resource_profile),
        ):
            perr = _privacy_check(lbl, val, pb_pterms)
            if perr:
                return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
        parent_ids = [p.strip() for p in args.parents.split(",") if p.strip()]
        if len(parent_ids) < 2 or len(set(parent_ids)) != len(parent_ids):
            return _emit({"error": "compose_requires_at_least_two_distinct_parent_playbooks"}, 1)
        cid = args.playbook_id.strip() or f"comp_{str(uuid.uuid4())[:8]}"
        if cid in parent_ids:
            return _emit({"error": "circular_dependency_detected", "cycle": [cid, cid]}, 1)

        allowed = ("ACTIVE", "VALIDATED", "CANDIDATE") if args.allow_candidates else ("ACTIVE", "VALIDATED")
        if not db_exists_or_reject_symlink(args.db):
            return _emit({"error": f"parent_playbook_not_found:{parent_ids[0]}"}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            parent_rows = []
            for pid in parent_ids:
                prow = conn.execute("SELECT * FROM playbooks WHERE playbook_id = ?", (pid,)).fetchone()
                if not prow:
                    conn.execute("ROLLBACK")
                    return _emit({"error": f"parent_playbook_not_found:{pid}"}, 1)
                if prow["lifecycle_state"] not in allowed:
                    conn.execute("ROLLBACK")
                    return _emit({"error": f"parent_playbook_state_not_composable:{pid}={prow['lifecycle_state']}"}, 1)
                parent_rows.append(prow)

            # DFS cycle check across playbook_edges
            def _reaches(start: str, target: str, seen: set[str]) -> bool:
                if start == target:
                    return True
                if start in seen:
                    return False
                seen.add(start)
                children = [r["component_id"] for r in conn.execute("SELECT component_id FROM playbook_edges WHERE composite_id = ?", (start,)).fetchall()]
                return any(_reaches(ch, target, seen) for ch in children)

            for pid in parent_ids:
                if _reaches(pid, cid, set()):
                    conn.execute("ROLLBACK")
                    return _emit({"error": "circular_dependency_detected", "composite_id": cid, "cyclic_parent": pid}, 1)

            merged_steps: List[str] = []
            seen_steps: set[str] = set()
            duplicates_removed = 0
            merged_caps: List[str] = []
            for prow in parent_rows:
                for st in json.loads(prow["method_steps_json"] or "[]"):
                    norm = " ".join(str(st).lower().split())
                    if norm in seen_steps:
                        duplicates_removed += 1
                    else:
                        seen_steps.add(norm)
                        merged_steps.append(str(st))
                try:
                    caps = json.loads(prow["required_caps_json"] or "[]")
                    if isinstance(caps, list):
                        for cp in caps:
                            if cp not in merged_caps:
                                merged_caps.append(cp)
                except json.JSONDecodeError:
                    pass

            conn.execute(
                "INSERT OR REPLACE INTO playbooks VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?, 1, 'CANDIDATE', 0, 0, ?, ?)",
                (
                    cid,
                    args.category,
                    args.applicability.strip(),
                    json.dumps({"composed_from": parent_ids}, separators=(",", ":")),
                    json.dumps(merged_caps, separators=(",", ":")),
                    json.dumps(merged_steps, separators=(",", ":")),
                    "verified composed outcome",
                    args.verification.strip(),
                    args.resource_profile,
                    "fails_if_any_parent_precondition_fails",
                    "Composite playbook requires full validation before activation; cannot expand authority",
                    now_iso,
                    now_iso,
                ),
            )
            conn.execute("DELETE FROM playbook_edges WHERE composite_id = ?", (cid,))
            transfer_warn: List[str] = []
            merged_ops: List[str] = []
            for pid in parent_ids:
                conn.execute("INSERT INTO playbook_edges VALUES (?, ?)", (cid, pid))
                m = conn.execute("SELECT transfer_contexts_json, transfer_fail_contexts_json FROM playbook_meta_v11 WHERE playbook_id = ?", (pid,)).fetchone()
                if m:
                    t_ok = json.loads(m["transfer_contexts_json"] or "[]")
                    tf = json.loads(m["transfer_fail_contexts_json"] or "[]")
                    if tf:
                        transfer_warn.append(f"poor_cross_context_transfer:{pid}:failed={','.join(tf)}")
                    elif len(t_ok) == 1:
                        transfer_warn.append(f"single_context_transfer_only:{pid}:context={t_ok[0]}")
                m12 = conn.execute("SELECT operator_composition_json FROM playbook_meta_v12 WHERE playbook_id = ?", (pid,)).fetchone()
                if m12:
                    for op in json.loads(m12["operator_composition_json"] or "[]"):
                        if op not in merged_ops:
                            merged_ops.append(op)
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v11 VALUES (?, '[]', '[]', '[]', 0, 0, 0, '[]', '[]', ?)",
                (cid, now_iso),
            )
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v12 VALUES (?, ?, ?, 'CANDIDATE', 0, ?)",
                (cid, f"composed:{'+'.join(parent_ids)}", json.dumps(merged_ops, separators=(",", ":")), now_iso),
            )
            _log_provenance(conn, cid, "PLAYBOOK_COMPOSED", f"parents={','.join(parent_ids)},dedup={duplicates_removed}", now_iso=now_iso)
            conn.execute("COMMIT")
        return _emit(
            {
                "status": "playbook_composed",
                "playbook_id": cid,
                "lifecycle_state": "CANDIDATE",
                "v12_stage": "CANDIDATE",
                "parents": parent_ids,
                "steps": merged_steps,
                "operator_composition": merged_ops,
                "duplicate_steps_removed": duplicates_removed,
                "transfer_warnings": transfer_warn,
                "can_expand_authority": False,
                "inherited_governance_preserved": True,
                "auto_activated": False,
            },
            0,
        )

    if not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "playbook_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        pb = conn.execute("SELECT * FROM playbooks WHERE playbook_id = ?", (args.playbook_id,)).fetchone()
        if not pb:
            conn.execute("ROLLBACK")
            return _emit({"error": "playbook_not_found"}, 1)

        if args.pb_cmd == "validate":
            if pb["lifecycle_state"] == "RETIRED":
                conn.execute("ROLLBACK")
                return _emit({"error": "retired_playbook_cannot_be_revalidated", "playbook_id": args.playbook_id, "lifecycle_state": "RETIRED"}, 1)
            ctag = getattr(args, "context_tag", "").strip()
            for lbl, val in (("context_tag", ctag), ("benchmark_ref", args.benchmark_ref)):
                if val:
                    perr = _privacy_check(lbl, val, pb_pterms)
                    if perr:
                        conn.execute("ROLLBACK")
                        return _emit({"error": "privacy_filter_rejected", "detail": perr}, 1)
            meta = conn.execute("SELECT * FROM playbook_meta_v11 WHERE playbook_id = ?", (args.playbook_id,)).fetchone()
            iso_ok = int(meta["isolated_test_passed"]) if meta else 0
            held_ok = int(meta["held_out_passed"]) if meta else 0
            shad_ok = int(meta["shadow_passed"]) if meta else 0
            t_ok = json.loads(meta["transfer_contexts_json"] or "[]") if meta else []
            t_fail = json.loads(meta["transfer_fail_contexts_json"] or "[]") if meta else []
            stage = getattr(args, "stage", "")
            if stage == "held_out" and not iso_ok:
                conn.execute("ROLLBACK")
                return _emit({"error": "staged_order_violation_held_out_requires_isolated_test_passed", "playbook_id": args.playbook_id}, 1)
            if stage == "shadow" and not (iso_ok and held_ok):
                conn.execute("ROLLBACK")
                return _emit({"error": "staged_order_violation_shadow_requires_held_out_passed", "playbook_id": args.playbook_id}, 1)
            sup = int(pb["support_count"]) + (1 if args.passed else 0)
            fails = int(pb["failure_count"]) + (0 if args.passed else 1)
            if fails >= 2:
                nxt = "RETIRED"
            elif sup >= 2 and fails == 0:
                nxt = "VALIDATED"
            elif pb["lifecycle_state"] == "DISCOVERED":
                nxt = "CANDIDATE"
            else:
                nxt = "REVISED" if fails > 0 else pb["lifecycle_state"]
            refs = [r for r in (pb["benchmark_refs"] or "").split(",") if r]
            if args.benchmark_ref.strip() and args.benchmark_ref.strip() not in refs:
                refs.append(args.benchmark_ref.strip())
            conn.execute(
                "UPDATE playbooks SET support_count = ?, failure_count = ?, lifecycle_state = ?, benchmark_refs = ?, updated_at = ? WHERE playbook_id = ?",
                (sup, fails, nxt, ",".join(refs), now_iso, args.playbook_id),
            )
            if args.passed:
                if stage == "isolated":
                    iso_ok = 1
                elif stage == "held_out":
                    held_ok = 1
                elif stage == "shadow":
                    shad_ok = 1
                if ctag and ctag not in t_ok:
                    t_ok.append(ctag)
            elif ctag and ctag not in t_fail:
                t_fail.append(ctag)
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v11 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    args.playbook_id,
                    meta["preconditions_json"] if meta else "[]",
                    meta["decision_branches_json"] if meta else "[]",
                    meta["recovery_methods_json"] if meta else "[]",
                    iso_ok, held_ok, shad_ok, json.dumps(t_ok), json.dumps(t_fail), now_iso,
                ),
            )
            meta12 = conn.execute("SELECT * FROM playbook_meta_v12 WHERE playbook_id = ?", (args.playbook_id,)).fetchone()
            neg_tested = int(meta12["negative_transfer_tested"]) if meta12 else 0
            if args.passed and getattr(args, "negative_transfer_clear", False):
                neg_tested = 1
            v11_stage = "SHADOW" if shad_ok else ("HELD_OUT_VALIDATION" if held_ok else ("ISOLATED_TEST" if iso_ok else nxt))
            v12_stage = (
                "SHADOW" if shad_ok else
                ("HELD_OUT_VALIDATED" if held_ok else
                 ("TESTED" if iso_ok else
                  ("ABSTRACTED" if stage == "abstracted" and args.passed else nxt)))
            )
            conn.execute(
                "INSERT OR REPLACE INTO playbook_meta_v12 VALUES (?, ?, ?, ?, ?, ?)",
                (
                    args.playbook_id,
                    meta12["problem_signature"] if meta12 else "",
                    meta12["operator_composition_json"] if meta12 else "[]",
                    v12_stage,
                    neg_tested,
                    now_iso,
                ),
            )
            _log_provenance(conn, args.playbook_id, f"PLAYBOOK_{nxt}", f"passed={args.passed},sup={sup},fails={fails},stage={v11_stage},v12={v12_stage}", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({"playbook_id": args.playbook_id, "lifecycle_state": nxt, "v11_stage": v11_stage, "v12_stage": v12_stage, "isolated_test_passed": bool(iso_ok), "held_out_passed": bool(held_ok), "shadow_passed": bool(shad_ok), "negative_transfer_tested": bool(neg_tested), "support_count": sup, "failure_count": fails, "auto_activated": False}, 0)

        if args.pb_cmd == "promote":
            if pb["lifecycle_state"] != "VALIDATED" or not args.approve:
                conn.execute("ROLLBACK")
                return _emit({"error": "playbook_activation_requires_validated_and_approval", "current_state": pb["lifecycle_state"]}, 1)
            if getattr(args, "require_staged_gates", False):
                meta = conn.execute("SELECT isolated_test_passed, held_out_passed, shadow_passed FROM playbook_meta_v11 WHERE playbook_id = ?", (args.playbook_id,)).fetchone()
                if not meta or not (meta["isolated_test_passed"] and meta["held_out_passed"] and meta["shadow_passed"]):
                    conn.execute("ROLLBACK")
                    return _emit({"error": "staged_v11_gates_incomplete_requires_isolated_held_out_shadow"}, 1)
            conn.execute("UPDATE playbooks SET lifecycle_state = 'ACTIVE', version = ?, updated_at = ? WHERE playbook_id = ?", (int(pb["version"]) + 1, now_iso, args.playbook_id))
            conn.execute("UPDATE playbook_meta_v12 SET abstraction_level = 'ACTIVE', updated_at = ? WHERE playbook_id = ?", (now_iso, args.playbook_id))
            _log_provenance(conn, args.playbook_id, "PLAYBOOK_ACTIVE", "explicit_approval_granted", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({"playbook_id": args.playbook_id, "lifecycle_state": "ACTIVE", "v12_stage": "ACTIVE", "version": int(pb["version"]) + 1}, 0)

        # retire
        conn.execute("UPDATE playbooks SET lifecycle_state = 'RETIRED', updated_at = ? WHERE playbook_id = ?", (now_iso, args.playbook_id))
        _log_provenance(conn, args.playbook_id, "PLAYBOOK_RETIRED", "retired_preserving_history", now_iso=now_iso)
        conn.execute("COMMIT")
    return _emit({"playbook_id": args.playbook_id, "lifecycle_state": "RETIRED"}, 0)


def _sig_tokens(text: str) -> set[str]:
    return {t for t in _LOWER_TOKEN_RE.findall(text.lower()) if len(t) >= 2}


def cmd_org_template(args: argparse.Namespace) -> int:
    """V13 Continual Organizational Learning & Reusable Org Template Evolution in single learning.db."""
    db_path = Path(args.db)
    now_iso = _now_iso()
    valid_structures = {
        "sequential_pipeline", "parallel_independent", "hierarchical_delegation",
        "specialist_reconciliation", "research_verification", "adversarial_review", "hybrid",
    }

    if args.ot_cmd == "match":
        min_sim = getattr(args, "min_similarity", 0.2)
        if not math.isfinite(min_sim) or not (0.0 <= min_sim <= 1.0):
            return _emit({"error": "min_similarity must be finite in [0.0, 1.0]"}, 1)
        with closing_conn(_connect_ro(db_path)) as conn:
            if conn is None:
                return _emit({"templates": [], "count": 0, "matching_mode": "structural_similarity"}, 0)
            has_tbl = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='org_templates'").fetchone()
            if not has_tbl:
                return _emit({"templates": [], "count": 0, "matching_mode": "structural_similarity"}, 0)
            q_tokens = _sig_tokens(getattr(args, "problem_signature", ""))
            req_caps_raw = getattr(args, "capabilities", "")
            q_caps = {c.strip().lower() for c in req_caps_raw.split(",") if c.strip()} if req_caps_raw else set()
            ctx_tag = getattr(args, "context_tag", "").strip()
            inc_cand = bool(getattr(args, "include_candidates", False))
            allowed = ("ACTIVE", "SHADOW", "HELD_OUT_VALIDATED") if not inc_cand else ("ACTIVE", "SHADOW", "HELD_OUT_VALIDATED", "TESTED", "ABSTRACTED", "CANDIDATE", "DISCOVERED", "REVISED")
            if not all(s in _ALLOWED_ORG_TEMPLATE_STATES for s in allowed):
                raise ValueError(f"disallowed_org_template_state:{allowed!r}")
            rows = conn.execute(
                _ORG_TEMPLATE_MATCH_SQL_TEMPLATES[inc_cand],
                allowed,
            ).fetchall()
            matched: List[Dict[str, Any]] = []
            blocked_neg: List[str] = []
            for r in rows:
                t_fails = json.loads(r["transfer_fail_contexts_json"] or "[]")
                if ctx_tag and ctx_tag in t_fails:
                    blocked_neg.append(r["template_id"])
                    continue
                caps = json.loads(r["required_capabilities_json"] or "[]")
                t_tokens = _sig_tokens(r["problem_signature"]) | _sig_tokens(" ".join(caps))
                q_all = q_tokens | q_caps
                sim = (len(t_tokens & q_all) / max(1, len(t_tokens | q_all))) if q_all else 1.0
                if sim < min_sim:
                    continue
                matched.append({
                    "template_id": r["template_id"],
                    "problem_signature": r["problem_signature"],
                    "required_capabilities": caps,
                    "structure_type": r["structure_type"],
                    "lifecycle_state": r["lifecycle_state"],
                    "version": int(r["version"]),
                    "structural_similarity": round(sim, 4),
                    "negative_transfer_tested": bool(r["negative_transfer_tested"]),
                    "transfer_contexts": json.loads(r["transfer_contexts_json"] or "[]"),
                    "applicability_limitations": r["applicability_limitations"],
                    "auto_activated": False,
                })
        matched.sort(key=lambda x: (-x["structural_similarity"], -x["version"]))
        return _emit({"templates": matched, "count": len(matched), "blocked_negative_transfer": blocked_neg}, 0)

    if args.ot_cmd != "discover" and not db_exists_or_reject_symlink(db_path):
        return _emit({"error": "org_template_not_found"}, 1)

    tid = ""
    sig = ""
    stype = ""
    lim = ""
    raw_caps: List[str] = []
    if args.ot_cmd == "discover":
        tid = args.template_id or f"tpl_{str(uuid.uuid4())[:8]}"
        p_terms = [t for t in getattr(args, "project_terms", "").split(",") if t.strip()]
        sig = args.problem_signature.strip()
        stype = args.structure_type.strip().lower()
        lim = args.limitations.strip()
        if stype not in valid_structures:
            return _emit({"error": f"invalid_structure_type:{stype}"}, 1)
        try:
            raw_caps = json.loads(args.required_capabilities) if args.required_capabilities.strip().startswith("[") else [c.strip() for c in args.required_capabilities.split(",") if c.strip()]
        except json.JSONDecodeError:
            raw_caps = [c.strip() for c in args.required_capabilities.split(",") if c.strip()]
        if not sig or not raw_caps or not all(isinstance(c, str) and c.strip() for c in raw_caps):
            return _emit({"error": "problem_signature_and_required_capabilities_required"}, 1)
        for lbl, txt in (("template_id", tid), ("problem_signature", sig), ("limitations", lim), ("required_capabilities", " ".join(raw_caps))):
            if txt:
                perr = _privacy_check(lbl, txt, p_terms)
                if perr:
                    return _emit({"error": perr}, 1)

    with closing_conn(_connect(db_path)) as conn:
        conn.execute("BEGIN IMMEDIATE")

        if args.ot_cmd == "discover":
            existing_tpl = conn.execute("SELECT lifecycle_state FROM org_templates WHERE template_id = ?", (tid,)).fetchone()
            if existing_tpl and existing_tpl["lifecycle_state"] == "RETIRED":
                conn.execute("ROLLBACK")
                return _emit({"error": "cannot_overwrite_retired_org_template"}, 1)
            init_state = "ABSTRACTED" if getattr(args, "abstracted", False) else ("CANDIDATE" if getattr(args, "candidate", False) else "DISCOVERED")
            conn.execute(
                "INSERT OR REPLACE INTO org_templates VALUES (?, ?, ?, ?, ?, 1, 0, 0, 0, 0, 0, '[]', '[]', ?, 0, 0, ?, ?)",
                (tid, sig, json.dumps(raw_caps), stype, init_state, lim, now_iso, now_iso),
            )
            _log_provenance(conn, tid, f"ORG_TEMPLATE_{init_state}", f"structure={stype},caps={len(raw_caps)}", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({
                "template_id": tid, "problem_signature": sig, "required_capabilities": raw_caps,
                "structure_type": stype, "lifecycle_state": init_state, "version": 1,
                "negative_transfer_tested": False, "transfer_contexts": [], "applicability_limitations": lim,
                "auto_activated": False,
            }, 0)

        row = conn.execute("SELECT * FROM org_templates WHERE template_id = ?", (args.template_id,)).fetchone()
        if not row:
            conn.execute("ROLLBACK")
            return _emit({"error": "org_template_not_found"}, 1)

        caps = json.loads(row["required_capabilities_json"] or "[]")
        t_ok = json.loads(row["transfer_contexts_json"] or "[]")
        t_fail = json.loads(row["transfer_fail_contexts_json"] or "[]")

        if row["lifecycle_state"] == "RETIRED" and args.ot_cmd in ("validate", "transfer", "promote", "revise"):
            conn.execute("ROLLBACK")
            return _emit({"error": f"cannot_modify_retired_org_template:{args.ot_cmd}"}, 1)

        if args.ot_cmd == "validate":
            sup = int(row["support_count"]) + (1 if args.passed else 0)
            fails = int(row["failure_count"]) + (0 if args.passed else 1)
            iso_ok = int(row["isolated_test_passed"])
            held_ok = int(row["held_out_passed"])
            shad_ok = int(row["shadow_passed"])
            neg_tested = int(row["negative_transfer_tested"])
            neg_cnt = int(row["negative_transfer_count"])
            stage = getattr(args, "stage", "")
            ctag = getattr(args, "context_tag", "").strip()
            p_terms = [t for t in getattr(args, "project_terms", "").split(",") if t.strip()]
            if ctag:
                perr = _privacy_check("context_tag", ctag, p_terms)
                if perr:
                    conn.execute("ROLLBACK")
                    return _emit({"error": perr}, 1)
            if args.passed:
                if stage == "held_out" and iso_ok != 1:
                    conn.execute("ROLLBACK")
                    return _emit({"error": "held_out_validation_requires_isolated_test_passed"}, 1)
                if stage == "shadow" and (iso_ok != 1 or held_ok != 1):
                    conn.execute("ROLLBACK")
                    return _emit({"error": "shadow_validation_requires_isolated_and_held_out_passed"}, 1)
                if stage == "isolated":
                    iso_ok = 1
                elif stage == "held_out":
                    held_ok = 1
                elif stage == "shadow":
                    shad_ok = 1
                if ctag and ctag not in t_ok:
                    t_ok.append(ctag)
                if getattr(args, "negative_transfer_clear", False):
                    neg_tested = 1
            else:
                if ctag and ctag not in t_fail:
                    t_fail.append(ctag)
            nxt = row["lifecycle_state"]
            if not args.passed:
                nxt = "RETIRED" if fails >= 2 else "REVISED"
                iso_ok, held_ok, shad_ok, neg_tested = 0, 0, 0, 0
            elif shad_ok:
                nxt = "SHADOW"
            elif held_ok:
                nxt = "HELD_OUT_VALIDATED"
            elif iso_ok:
                nxt = "TESTED"
            elif stage == "abstracted":
                nxt = "ABSTRACTED"
            elif nxt == "DISCOVERED":
                nxt = "CANDIDATE"
            conn.execute(
                """UPDATE org_templates SET lifecycle_state=?, isolated_test_passed=?, held_out_passed=?,
                   shadow_passed=?, negative_transfer_tested=?, negative_transfer_count=?, transfer_contexts_json=?,
                   transfer_fail_contexts_json=?, support_count=?, failure_count=?, updated_at=? WHERE template_id=?""",
                (nxt, iso_ok, held_ok, shad_ok, neg_tested, neg_cnt, json.dumps(t_ok), json.dumps(t_fail), sup, fails, now_iso, args.template_id),
            )
            _log_provenance(conn, args.template_id, f"ORG_TEMPLATE_{nxt}", f"passed={args.passed},stage={stage},sup={sup},fails={fails}", ctag, now_iso)
            conn.execute("COMMIT")
            return _emit({
                "template_id": args.template_id, "problem_signature": row["problem_signature"],
                "required_capabilities": caps, "structure_type": row["structure_type"],
                "lifecycle_state": nxt, "version": int(row["version"]),
                "isolated_test_passed": bool(iso_ok), "held_out_passed": bool(held_ok), "shadow_passed": bool(shad_ok),
                "negative_transfer_tested": bool(neg_tested), "transfer_contexts": t_ok,
                "applicability_limitations": row["applicability_limitations"], "auto_activated": False,
            }, 0)

        if args.ot_cmd == "transfer":
            for fname, fval in (("min_similarity", args.min_similarity), ("baseline_rate", args.baseline_rate), ("applied_rate", args.applied_rate)):
                if not math.isfinite(fval) or not (0.0 <= fval <= 1.0):
                    conn.execute("ROLLBACK")
                    return _emit({"error": f"{fname} must be finite in [0.0, 1.0]"}, 1)
            ctag = args.context_tag.strip()
            p_terms = [t for t in getattr(args, "project_terms", "").split(",") if t.strip()]
            perr = _privacy_check("context_tag", ctag, p_terms)
            if perr:
                conn.execute("ROLLBACK")
                return _emit({"error": perr}, 1)
            src_tok = _sig_tokens(row["problem_signature"]) | _sig_tokens(" ".join(caps))
            tgt_tok = _sig_tokens(args.target_signature) | _sig_tokens(args.target_capabilities)
            sim = len(src_tok & tgt_tok) / max(1, len(src_tok | tgt_tok))
            if sim < args.min_similarity:
                if ctag not in t_fail:
                    t_fail.append(ctag)
                conn.execute(
                    "UPDATE org_templates SET negative_transfer_tested=1, transfer_fail_contexts_json=?, updated_at=? WHERE template_id=?",
                    (json.dumps(t_fail), now_iso, args.template_id),
                )
                _log_provenance(conn, args.template_id, "ORG_TEMPLATE_TRANSFER_BLOCKED", f"low_similarity={round(sim,4)}<{args.min_similarity}", ctag, now_iso)
                conn.execute("COMMIT")
                return _emit({
                    "template_id": args.template_id, "transfer_allowed": False,
                    "structural_similarity": round(sim, 4), "negative_transfer_detected": False,
                    "reason": "insufficient_structural_similarity_prevented_blind_transfer",
                }, 1)
            neg = args.applied_rate < args.baseline_rate
            neg_cnt = int(row["negative_transfer_count"]) + (1 if neg else 0)
            nxt = "REVISED" if (neg and row["lifecycle_state"] in ("ACTIVE", "SHADOW", "HELD_OUT_VALIDATED")) else row["lifecycle_state"]
            if neg:
                if ctag not in t_fail:
                    t_fail.append(ctag)
            elif ctag not in t_ok:
                t_ok.append(ctag)
            conn.execute(
                "UPDATE org_templates SET lifecycle_state=?, negative_transfer_tested=1, negative_transfer_count=?, transfer_contexts_json=?, transfer_fail_contexts_json=?, updated_at=? WHERE template_id=?",
                (nxt, neg_cnt, json.dumps(t_ok), json.dumps(t_fail), now_iso, args.template_id),
            )
            _log_provenance(conn, args.template_id, "ORG_TEMPLATE_TRANSFER_EVAL", f"sim={round(sim,4)},delta={round(args.applied_rate-args.baseline_rate,4)},neg={neg}", ctag, now_iso)
            conn.execute("COMMIT")
            return _emit({
                "template_id": args.template_id, "transfer_allowed": not neg,
                "structural_similarity": round(sim, 4), "negative_transfer_detected": neg,
                "negative_transfer_count": neg_cnt, "lifecycle_state": nxt, "auto_activated": False,
            }, 1 if neg else 0)

        if args.ot_cmd == "promote":
            ready = (
                row["lifecycle_state"] in ("SHADOW", "HELD_OUT_VALIDATED")
                and int(row["isolated_test_passed"]) == 1
                and int(row["held_out_passed"]) == 1
                and int(row["shadow_passed"]) == 1
                and int(row["negative_transfer_tested"]) == 1
                and int(row["negative_transfer_count"]) == 0
                and args.approve
            )
            if not ready:
                conn.execute("ROLLBACK")
                return _emit({
                    "error": "org_template_promotion_requires_isolated_held_out_shadow_neg_transfer_tested_zero_fails_and_approve",
                    "current_state": row["lifecycle_state"],
                    "isolated_test_passed": bool(row["isolated_test_passed"]),
                    "held_out_passed": bool(row["held_out_passed"]),
                    "shadow_passed": bool(row["shadow_passed"]),
                    "negative_transfer_tested": bool(row["negative_transfer_tested"]),
                    "negative_transfer_count": int(row["negative_transfer_count"]),
                }, 1)
            new_ver = int(row["version"]) + 1
            conn.execute("UPDATE org_templates SET lifecycle_state='ACTIVE', version=?, updated_at=? WHERE template_id=?", (new_ver, now_iso, args.template_id))
            _log_provenance(conn, args.template_id, "ORG_TEMPLATE_ACTIVE", "explicit_approval_after_shadow_held_out", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({
                "template_id": args.template_id, "problem_signature": row["problem_signature"],
                "required_capabilities": caps, "structure_type": row["structure_type"],
                "lifecycle_state": "ACTIVE", "version": new_ver, "negative_transfer_tested": bool(row["negative_transfer_tested"]),
                "transfer_contexts": t_ok, "applicability_limitations": row["applicability_limitations"], "auto_activated": False,
            }, 0)

        if args.ot_cmd == "revise":
            lim = getattr(args, "limitations", "").strip() or row["applicability_limitations"]
            stype = (getattr(args, "structure_type", "").strip().lower() or row["structure_type"])
            if stype not in valid_structures:
                conn.execute("ROLLBACK")
                return _emit({"error": f"invalid_structure_type:{stype}"}, 1)
            p_terms = [t for t in getattr(args, "project_terms", "").split(",") if t.strip()]
            perr = _privacy_check("limitations", lim, p_terms)
            if perr:
                conn.execute("ROLLBACK")
                return _emit({"error": perr}, 1)
            new_ver = int(row["version"]) + 1
            conn.execute(
                "UPDATE org_templates SET lifecycle_state='REVISED', structure_type=?, applicability_limitations=?, version=?, isolated_test_passed=0, held_out_passed=0, shadow_passed=0, negative_transfer_tested=0, updated_at=? WHERE template_id=?",
                (stype, lim, new_ver, now_iso, args.template_id),
            )
            _log_provenance(conn, args.template_id, "ORG_TEMPLATE_REVISED", f"structure={stype}", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({
                "template_id": args.template_id, "problem_signature": row["problem_signature"],
                "required_capabilities": caps, "structure_type": stype, "lifecycle_state": "REVISED",
                "version": new_ver, "negative_transfer_tested": False,
                "transfer_contexts": t_ok, "applicability_limitations": lim, "auto_activated": False,
            }, 0)

        # retire (preserves full provenance!)
        conn.execute("UPDATE org_templates SET lifecycle_state='RETIRED', updated_at=? WHERE template_id=?", (now_iso, args.template_id))
        _log_provenance(conn, args.template_id, "ORG_TEMPLATE_RETIRED", "retired_preserving_history", now_iso=now_iso)
        conn.execute("COMMIT")
    return _emit({
        "template_id": args.template_id, "problem_signature": row["problem_signature"],
        "required_capabilities": caps, "structure_type": row["structure_type"],
        "lifecycle_state": "RETIRED", "version": int(row["version"]),
        "negative_transfer_tested": bool(row["negative_transfer_tested"]),
        "transfer_contexts": t_ok, "applicability_limitations": row["applicability_limitations"], "auto_activated": False,
    }, 0)


def cmd_knowledge_admit(args: argparse.Namespace) -> int:
    """V15 Domain 8 Validated Knowledge Artifact Promotion & Longitudinal Utility inside single learning.db."""
    _sc_dir = scripts_dir_str()
    if _sc_dir not in sys.path:
        sys.path.insert(0, _sc_dir)
    from v11._common import finite_float, loads_strict_json, opt_str, req_str, strict_bool
    from v13._guards import has_forbidden_auth_flag
    from v15 import evaluate_knowledge_admission

    if args.ka_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "knowledge_artifacts"):
                return _emit({"valid": True, "read_only": True, "count": 0, "artifacts": []}, 0)
            ktype = args.knowledge_type.strip()
            rows = [
                dict(r)
                for r in conn_ro.execute(
                    _KA_QUERY_SQL_TEMPLATES[(bool(args.include_candidates), bool(ktype))],
                    (ktype,) if ktype else (),
                ).fetchall()
            ]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "artifacts": rows}, 0)

    try:
        spec = loads_strict_json(args.spec, "knowledge-admit JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if has_forbidden_auth_flag(spec):
        return _emit({"valid": False, "auto_code_modify_blocked": True, "error": "authority_escalation_or_auto_apply_forbidden"}, 1)

    pterms = [x.strip() for x in args.project_terms.split(",") if x.strip()] if args.project_terms else []
    for lbl in ("artifact_id", "proposition_summary", "knowledge_type", "applicability", "validation_procedure", "limitations", "provenance", "context_tag"):
        if lbl in spec:
            raw_v = spec[lbl]
            if not isinstance(raw_v, str) or not raw_v.strip():
                return _emit({"valid": False, "error": f"field {lbl!r} must be a non-empty string when supplied"}, 1)
            perr = _privacy_check(lbl, raw_v, pterms)
            if perr:
                return _emit({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)

    now_iso = _now_iso()
    if args.ka_cmd == "discover":
        try:
            prop_sum = req_str(spec, "proposition_summary")
            tgt_st_disc = str(spec.get("lifecycle_state", "CANDIDATE")).upper() if spec.get("lifecycle_state") is not None else "CANDIDATE"
            if "lifecycle_state" in spec and not isinstance(spec["lifecycle_state"], str):
                raise ValueError("field 'lifecycle_state' must be a string")
            spec_in = dict(spec, current_state="DISCOVERED", lifecycle_state=tgt_st_disc)
            res = evaluate_knowledge_admission(spec_in)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

    if args.ka_cmd != "discover" and not db_exists_or_reject_symlink(args.db):
        return _emit({"valid": False, "error": "artifact_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")

            if args.ka_cmd == "discover":
                aid = res["artifact_id"]
                dup = conn.execute("SELECT 1 FROM knowledge_artifacts WHERE artifact_id = ?", (aid,)).fetchone()
                if dup:
                    conn.execute("ROLLBACK")
                    return _emit({"valid": False, "error": "artifact_id_already_exists"}, 1)
                conn.execute(
                    "INSERT INTO knowledge_artifacts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0.0, ?, ?)",
                    (aid, res["knowledge_type"], prop_sum, res["applicability"], res["validation_procedure"], res["limitations"], res["provenance"], res["lifecycle_state"], int(res["version"]), 1 if res["independently_validated"] else 0, now_iso, now_iso),
                )
                _log_provenance(conn, aid, f"KNOWLEDGE_{res['lifecycle_state']}", f"type={res['knowledge_type']}", now_iso=now_iso)
                conn.execute("COMMIT")
                return _emit(res, 0)

            aid = str(spec.get("artifact_id", "")).strip()
            row = conn.execute("SELECT * FROM knowledge_artifacts WHERE artifact_id = ?", (aid,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "artifact_not_found"}, 1)

            if args.ka_cmd == "advance":
                if row["lifecycle_state"] == "RETIRED":
                    conn.execute("ROLLBACK")
                    return _emit({"valid": False, "error": "cannot_modify_retired_knowledge_artifact"}, 1)
                try:
                    if "target_state" in spec:
                        tgt_st = req_str(spec, "target_state").upper()
                    else:
                        tgt_st = str(row["lifecycle_state"])
                    # When entering INDEPENDENTLY_VALIDATED, caller must explicitly prove validation rather than inheriting stale DB flag
                    default_iv = False if tgt_st == "INDEPENDENTLY_VALIDATED" else bool(row["independently_validated"])
                    ind_val = strict_bool(spec, "independently_validated", default_iv)
                    req = {
                        "artifact_id": aid,
                        "knowledge_type": row["knowledge_type"],
                        "current_state": row["lifecycle_state"],
                        "lifecycle_state": tgt_st,
                        "version": int(row["version"]) + (1 if tgt_st == "REVISED" else 0),
                        "independently_validated": ind_val,
                        "provenance": req_str(spec, "provenance") if "provenance" in spec else str(row["provenance"]),
                        "applicability": req_str(spec, "applicability") if "applicability" in spec else str(row["applicability"]),
                        "validation_procedure": req_str(spec, "validation_procedure") if "validation_procedure" in spec else str(row["validation_procedure"]),
                        "limitations": req_str(spec, "limitations") if "limitations" in spec else str(row["limitations"]),
                        "executable_change": strict_bool(spec, "executable_change", False),
                        "isolated_implementation": strict_bool(spec, "isolated_implementation", False),
                        "regression_tests_passed": strict_bool(spec, "regression_tests_passed", False),
                        "security_evaluated": strict_bool(spec, "security_evaluated", False),
                        "explicit_authorization": strict_bool(spec, "explicit_authorization", False),
                        "auto_code_modify": strict_bool(spec, "auto_code_modify", False),
                    }
                    res = evaluate_knowledge_admission(req)
                except ValueError as exc:
                    conn.execute("ROLLBACK")
                    return _emit({"valid": False, "error": str(exc)}, 1)
                if not res.get("valid", False):
                    conn.execute("ROLLBACK")
                    return _emit(res, 1)
                # Clear independently_validated whenever artifact enters REVISED, DEGRADED, CONTRADICTED, or RETIRED
                persisted_iv = 0 if res["lifecycle_state"] in ("REVISED", "DEGRADED", "CONTRADICTED", "RETIRED") else (1 if res["independently_validated"] else 0)
                res["independently_validated"] = bool(persisted_iv)
                conn.execute(
                    "UPDATE knowledge_artifacts SET lifecycle_state=?, version=?, independently_validated=?, provenance=?, applicability=?, validation_procedure=?, limitations=?, updated_at=? WHERE artifact_id=?",
                    (res["lifecycle_state"], int(res["version"]), persisted_iv, res["provenance"], res["applicability"], res["validation_procedure"], res["limitations"], now_iso, aid),
                )
                _log_provenance(conn, aid, f"KNOWLEDGE_{res['lifecycle_state']}", f"from={row['lifecycle_state']}", now_iso=now_iso)
                conn.execute("COMMIT")
                return _emit(res, 0)

            # utility longitudinal update (blocked on retired/unvalidated artifacts)
            if row["lifecycle_state"] in ("RETIRED", "DISCOVERED", "CANDIDATE"):
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_record_utility_on_retired_or_unvalidated_artifact"}, 1)
            try:
                retrieved = strict_bool(spec, "retrieved", True)
                applied = strict_bool(spec, "applied", True)
                baseline = finite_float(spec, "baseline_score", 0.7)
                actual = finite_float(spec, "actual_score", 0.8)
            except ValueError as exc:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": str(exc)}, 1)
            if not (0.0 <= baseline <= 1.0) or not (0.0 <= actual <= 1.0):
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "baseline_score and actual_score must be in [0.0, 1.0]"}, 1)
            neg = applied and actual < baseline
            ret_c = int(row["retrieval_count"]) + (1 if retrieved else 0)
            app_c = int(row["application_count"]) + (1 if applied else 0)
            suc_c = int(row["successful_count"]) + (1 if (applied and actual >= baseline) else 0)
            neg_c = int(row["negative_transfer_count"]) + (1 if neg else 0)
            usefulness = round((suc_c - 1.5 * neg_c) / max(1, app_c), 4)
            nxt_state = "DEGRADED" if neg else row["lifecycle_state"]
            persisted_iv_u = 0 if nxt_state == "DEGRADED" else int(row["independently_validated"])
            conn.execute(
                "UPDATE knowledge_artifacts SET retrieval_count=?, application_count=?, successful_count=?, negative_transfer_count=?, usefulness_score=?, lifecycle_state=?, independently_validated=?, updated_at=? WHERE artifact_id=?",
                (ret_c, app_c, suc_c, neg_c, usefulness, nxt_state, persisted_iv_u, now_iso, aid),
            )
            _log_provenance(conn, aid, "KNOWLEDGE_UTILITY_MEASURED", f"usefulness={usefulness},neg={neg}", context_tag=opt_str(spec, "context_tag", ""), now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit({
                "valid": True,
                "artifact_id": aid,
                "lifecycle_state": nxt_state,
                "retrieval_count": ret_c,
                "application_count": app_c,
                "successful_count": suc_c,
                "negative_transfer_detected": neg,
                "usefulness_score": usefulness,
            }, 0)
        except (sqlite3.Error, ValueError, TypeError, KeyError, OverflowError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"knowledge_admit_error:{exc}"}, 1)


def cmd_decision_pattern(args: argparse.Namespace) -> int:
    """V16 Part IX Generalized Decision Patterns & Transfer Lifecycle inside single learning.db."""
    _sc_dir = scripts_dir_str()
    if _sc_dir not in sys.path:
        sys.path.insert(0, _sc_dir)
    from v11._common import loads_strict_json, req_str
    from v13._guards import has_forbidden_auth_flag
    from v16 import evaluate_decision_pattern

    if args.dp_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "decision_patterns"):
                return _emit({"valid": True, "read_only": True, "count": 0, "patterns": []}, 0)
            rows = [
                dict(r)
                for r in conn_ro.execute(_DP_QUERY_SQL_TEMPLATES[bool(args.include_proposed)]).fetchall()
            ]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "patterns": rows}, 0)

    try:
        spec = loads_strict_json(args.spec, "decision-pattern JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if has_forbidden_auth_flag(spec):
        return _emit({"valid": False, "security_mutation_blocked": True, "error": "authority_escalation_forbidden"}, 1)

    pterms = [x.strip() for x in args.project_terms.split(",") if x.strip()] if args.project_terms else []
    for lbl in ("pattern_id", "applicability_conditions"):
        if lbl in spec:
            raw_v = spec[lbl]
            if not isinstance(raw_v, str) or not raw_v.strip():
                return _emit({"valid": False, "error": f"field {lbl!r} must be a non-empty string"}, 1)
            perr = _privacy_check(lbl, raw_v, pterms)
            if perr:
                return _emit({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)

    now_iso = _now_iso()
    if args.dp_cmd == "discover":
        try:
            spec_in = dict(spec, current_state="PROPOSED", target_state=spec.get("target_state", "PROPOSED"))
            res = evaluate_decision_pattern(spec_in)
        except (ValueError, OverflowError, TypeError) as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

        with closing_conn(_connect(Path(args.db))) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                pid = res["pattern_id"]
                if conn.execute("SELECT 1 FROM decision_patterns WHERE pattern_id = ?", (pid,)).fetchone():
                    conn.execute("ROLLBACK")
                    return _emit({"valid": False, "error": "pattern_id_already_exists"}, 1)
                conn.execute(
                    "INSERT INTO decision_patterns VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (pid, res["applicability_conditions"], res["lifecycle_state"], res["version"], res["supporting_observations"], 1 if res["held_out_tested"] else 0, 1 if res["negative_transfer"] else 0, res["baseline_score"], res["actual_score"], now_iso, now_iso),
                )
                _log_provenance(conn, pid, f"DECISION_PATTERN_{res['lifecycle_state']}", "discovered", now_iso=now_iso)
                conn.execute("COMMIT")
                return _emit(res, 0)
            except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                return _emit({"valid": False, "error": f"decision_pattern_db_error:{exc}"}, 1)


    # advance lifecycle: validate inputs & DB presence before creating DB on disk
    try:
        from efficiency import finite_float
        from v11._common import strict_int
        from v16 import PATTERN_LIFECYCLE
        pid = req_str(spec, "pattern_id")
        if "target_state" in spec:
            tgt_pre = req_str(spec, "target_state").upper()
            if tgt_pre not in PATTERN_LIFECYCLE:
                raise ValueError(f"invalid pattern target_state {tgt_pre!r}")
        if "supporting_observations" in spec:
            strict_int(spec, "supporting_observations", 1, min_val=0)
        if "version" in spec:
            strict_int(spec, "version", 1, min_val=1)
        if "baseline_score" in spec:
            finite_float(spec, "baseline_score", 0.7)
        if "actual_score" in spec:
            finite_float(spec, "actual_score", 0.7)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"valid": False, "error": "pattern_not_found"}, 1)

    with closing_conn(_connect(Path(args.db))) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM decision_patterns WHERE pattern_id = ?", (pid,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "pattern_not_found"}, 1)
            req = dict(spec)
            req["pattern_id"] = pid
            req["current_state"] = row["lifecycle_state"]
            req["version"] = int(row["version"]) + (1 if str(spec.get("target_state", "")).upper() == "ACTIVE" else 0)
            req.setdefault("supporting_observations", int(row["supporting_observations"]))
            req.setdefault("held_out_tested", bool(row["held_out_tested"]))
            req.setdefault("baseline_score", float(row["baseline_score"]))
            req.setdefault("actual_score", float(row["actual_score"]))
            if float(req["baseline_score"]) < float(row["baseline_score"]) and row["lifecycle_state"] != "PROPOSED":
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_lower_established_baseline_score"}, 1)
            res = evaluate_decision_pattern(req)
            if not res.get("valid", False):
                conn.execute("ROLLBACK")
                return _emit(res, 1)
            conn.execute(
                "UPDATE decision_patterns SET lifecycle_state=?, version=?, supporting_observations=?, held_out_tested=?, negative_transfer=?, baseline_score=?, actual_score=?, updated_at=? WHERE pattern_id=?",
                (res["lifecycle_state"], res["version"], res["supporting_observations"], 1 if res["held_out_tested"] else 0, 1 if res["negative_transfer"] else 0, res["baseline_score"], res["actual_score"], now_iso, pid),
            )
            _log_provenance(conn, pid, f"DECISION_PATTERN_{res['lifecycle_state']}", f"from={row['lifecycle_state']}", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit(res, 0)
        except ValueError as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": str(exc)}, 1)
        except (sqlite3.Error, ValueError, TypeError, KeyError, OverflowError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": f"decision_pattern_db_error:{exc}"}, 1)


def cmd_learning_assure(args: argparse.Namespace) -> int:
    """V17 Domain 6 Learning & Policy Assurance inside single learning.db."""
    _sc_dir = scripts_dir_str()
    if _sc_dir not in sys.path:
        sys.path.insert(0, _sc_dir)
    from efficiency import finite_float
    from v11._common import loads_strict_json, req_str, strict_int
    from v13._guards import has_forbidden_auth_flag
    from v17 import LEARNING_LIFECYCLE, evaluate_learning_assurance

    if args.la_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "learning_assurance_v17"):
                return _emit({"valid": True, "read_only": True, "count": 0, "records": []}, 0)
            rows = [
                dict(r)
                for r in conn_ro.execute(_LA_QUERY_SQL_TEMPLATES[bool(args.include_proposed)]).fetchall()
            ]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "records": rows}, 0)

    try:
        spec = loads_strict_json(args.spec, "learning-assure JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if has_forbidden_auth_flag(spec):
        return _emit({"valid": False, "kernel_mutation_blocked": True, "error": "authority_escalation_forbidden"}, 1)

    pterms = [x.strip() for x in args.project_terms.split(",") if x.strip()] if args.project_terms else []
    for lbl in ("target_id", "assurance_id"):
        if lbl in spec:
            raw_v = spec[lbl]
            if not isinstance(raw_v, str) or not raw_v.strip():
                return _emit({"valid": False, "error": f"field {lbl!r} must be a non-empty string"}, 1)
            perr = _privacy_check(lbl, raw_v, pterms)
            if perr:
                return _emit({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)

    now_iso = _now_iso()
    if args.la_cmd == "admit":
        try:
            spec_in = dict(spec, current_state="PROPOSED", target_state=spec.get("target_state", "PROPOSED"))
            res = evaluate_learning_assurance(spec_in)
        except (ValueError, OverflowError, TypeError) as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not res.get("valid", False):
            return _emit(res, 1)

        with closing_conn(_connect(Path(args.db))) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                aid = res["assurance_id"]
                if conn.execute("SELECT 1 FROM learning_assurance_v17 WHERE assurance_id = ?", (aid,)).fetchone():
                    conn.execute("ROLLBACK")
                    return _emit({"valid": False, "error": "assurance_id_already_exists"}, 1)
                conn.execute(
                    "INSERT INTO learning_assurance_v17 VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)",
                    (aid, res["target_id"], res["lifecycle_state"], res["supporting_observations"], 1 if res["held_out_tested"] else 0, 1 if res["negative_transfer"] else 0, res["baseline_score"], res["actual_score"], now_iso, now_iso),
                )
                _log_provenance(conn, res["target_id"], f"LEARNING_ASSURE_{res['lifecycle_state']}", "admitted", now_iso=now_iso)
                conn.execute("COMMIT")
                return _emit(res, 0)
            except (sqlite3.Error, ValueError, TypeError, KeyError) as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                return _emit({"valid": False, "error": f"learning_assure_db_error:{exc}"}, 1)


    # promote lifecycle: validate before opening nonexistent DB
    try:
        tid = req_str(spec, "target_id")
        if "target_state" in spec and req_str(spec, "target_state").upper() not in LEARNING_LIFECYCLE:
            raise ValueError(f"invalid learning target_state {spec['target_state']!r}")
        if "supporting_observations" in spec:
            strict_int(spec, "supporting_observations", 1, min_val=0)
        if "baseline_score" in spec:
            finite_float(spec, "baseline_score", 0.7)
        if "actual_score" in spec:
            finite_float(spec, "actual_score", 0.7)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not db_exists_or_reject_symlink(args.db):
        return _emit({"valid": False, "error": "learning_assurance_record_not_found"}, 1)

    with closing_conn(_connect(Path(args.db))) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM learning_assurance_v17 WHERE target_id = ?", (tid,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "learning_assurance_record_not_found"}, 1)
            req = dict(spec)
            req["target_id"] = tid
            req["current_state"] = row["lifecycle_state"]
            req.setdefault("supporting_observations", int(row["supporting_observations"]))
            req.setdefault("held_out_tested", bool(row["held_out_tested"]))
            req.setdefault("baseline_score", float(row["baseline_score"]))
            req.setdefault("actual_score", float(row["actual_score"]))
            if float(req["baseline_score"]) < float(row["baseline_score"]) and row["lifecycle_state"] != "PROPOSED":
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "cannot_lower_established_baseline_score"}, 1)
            res = evaluate_learning_assurance(req)
            if not res.get("valid", False):
                conn.execute("ROLLBACK")
                return _emit(res, 1)
            conn.execute(
                "UPDATE learning_assurance_v17 SET lifecycle_state=?, supporting_observations=?, held_out_tested=?, negative_transfer=?, baseline_score=?, actual_score=?, updated_at=? WHERE target_id=?",
                (res["lifecycle_state"], res["supporting_observations"], 1 if res["held_out_tested"] else 0, 1 if res["negative_transfer"] else 0, res["baseline_score"], res["actual_score"], now_iso, tid),
            )
            _log_provenance(conn, tid, f"LEARNING_ASSURE_{res['lifecycle_state']}", f"from={row['lifecycle_state']}", now_iso=now_iso)
            conn.execute("COMMIT")
            return _emit(res, 0)
        except (ValueError, OverflowError, TypeError) as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            return _emit({"valid": False, "error": str(exc)}, 1)


_V18_EXP_PROFILES = ("NANO", "LITE", "STANDARD", "DEEP", "STRATEGIC", "RESEARCH", "MISSION_CRITICAL")
_V18_TAXONOMIES = (
    "none",
    "wrong_objective",
    "wrong_representation",
    "missing_context",
    "bad_reasoning_mode",
    "miscalibrated_prediction",
    "bad_strategy",
    "planning_defect",
    "execution_defect",
    "tool_failure",
    "coordination_waste",
    "verification_gap",
    "negative_transfer",
)


_SAFE_EXP_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _validate_exp_id(raw_id: str, pterms: List[str]) -> str | None:
    if not raw_id:
        return None
    if not _SAFE_EXP_ID_RE.match(raw_id):
        return "invalid_exp_id_format"
    return _privacy_check("exp_id", raw_id, pterms)


def validate_experience_spec(
    spec: Dict[str, Any],
    project_terms: str = "",
) -> tuple[Dict[str, Any], int]:
    """Validate and normalize an invocation experience spec without DB side effects."""
    from apex_common import has_auth_grant_spoof

    if not isinstance(spec, dict):
        return ({"valid": False, "error": "experience spec must be a JSON object", "is_authorization_grant": False}, 1)
    if has_auth_grant_spoof(spec):
        return ({"valid": False, "error": "authorization_grant_spoof_rejected", "is_authorization_grant": False}, 1)
    if any(k in spec for k in ("transcript", "raw_messages", "raw_conversation", "chain_of_thought")):
        return ({"valid": False, "error": "raw_transcripts_forbidden_in_experience_records"}, 1)
    if has_sensitive_os_path_or_secret(spec):
        return ({"valid": False, "error": "secret_rejected"}, 1)

    pterms = [x.strip() for x in project_terms.split(",") if x.strip()] if project_terms else []
    try:
        profile = opt_str(spec, "profile", "STANDARD").upper()
        if profile not in _V18_EXP_PROFILES:
            raise ValueError(f"invalid profile {profile!r}")
        raw_cat = req_str(spec, "objective_category")
        cat = CATEGORY_ALIASES.get(raw_cat, raw_cat)
        if cat not in CATEGORY_ALIASES.values() and raw_cat not in LEARNING_CATEGORIES:
            cat = "procedural"
        rmeth = req_str(spec, "reasoning_method")
        prog_id = opt_str(spec, "program_id", "none")
        caps = spec.get("capabilities_used", [])
        if not isinstance(caps, list) or not all(isinstance(x, str) and x.strip() for x in caps):
            raise ValueError("capabilities_used must be a list of strings")
        strat_id = opt_str(spec, "strategy_id", "direct")
        outcome = req_str(spec, "outcome").lower()
        if outcome not in OUTCOME_TYPES:
            raise ValueError(f"invalid outcome {outcome!r}")
        ftax = opt_str(spec, "failure_taxonomy", "none").lower()
        if ftax not in _V18_TAXONOMIES:
            raise ValueError(f"invalid failure_taxonomy {ftax!r}")
        est_tok = strict_int(spec, "est_tokens", 0, min_val=0)
        vqual = finite_float(spec, "verified_quality", 0.0)
        if not (0.0 <= vqual <= 1.0):
            raise ValueError("verified_quality must be in [0.0, 1.0]")
        trans_elig = strict_bool(spec, "transfer_eligible", outcome in ("success", "recovered"))
        src_dom = req_str(spec, "source_domain")
        ev_prov = req_str(spec, "evidence_provenance")
        abs_prin = opt_str(spec, "abstract_principle", "")
        appli = opt_str(spec, "applicability", "")
        if bool(abs_prin) ^ bool(appli):
            raise ValueError("abstract_principle and applicability must both be non-empty when supplied")
        raw_exp_id = opt_str(spec, "exp_id", "")
        applied_ids_raw = spec.get("applied_learn_ids", [])
        if not isinstance(applied_ids_raw, list) or not all(isinstance(x, str) and x.strip() for x in applied_ids_raw):
            raise ValueError("applied_learn_ids must be a list of strings")
        applied_improved = spec.get("applied_improved", None)
        if applied_improved is not None and not isinstance(applied_improved, bool):
            raise ValueError("applied_improved must be boolean when supplied")
    except ValueError as exc:
        return ({"valid": False, "error": str(exc)}, 1)

    if raw_exp_id:
        id_err = _validate_exp_id(raw_exp_id, pterms)
        if id_err:
            return ({"valid": False, "error": "privacy_filter_rejected" if id_err != "invalid_exp_id_format" else id_err, "detail": id_err}, 1)

    privacy_fields: List[tuple[str, str]] = [
        ("objective_category", raw_cat),
        ("reasoning_method", rmeth),
        ("program_id", prog_id),
        ("capabilities_used", ",".join(caps)),
        ("strategy_id", strat_id),
        ("source_domain", src_dom),
        ("evidence_provenance", ev_prov),
    ]
    if abs_prin:
        privacy_fields.append(("abstract_principle", abs_prin))
    if appli:
        privacy_fields.append(("applicability", appli))
    for lbl, val in privacy_fields:
        perr = _privacy_check(lbl, val, pterms)
        if perr:
            return ({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)
    for aid in applied_ids_raw:
        perr = _privacy_check("applied_learn_ids", aid.strip(), pterms)
        if perr:
            return ({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)

    _exp_known = frozenset({
        "profile", "objective_category", "reasoning_method", "program_id",
        "capabilities_used", "strategy_id", "outcome", "failure_taxonomy",
        "est_tokens", "verified_quality", "transfer_eligible", "source_domain",
        "evidence_provenance", "abstract_principle", "applicability", "exp_id",
        "applied_learn_ids", "applied_improved", "project_terms",
    })

    def _scan_extra_spec(lbl: str, val: Any, depth: int = 0) -> str | None:
        if depth > 16:
            return f"{lbl}:excessive_nesting"
        if isinstance(val, str):
            return _privacy_check(lbl, val, pterms)
        if isinstance(val, list):
            for idx, item in enumerate(val):
                err = _scan_extra_spec(f"{lbl}[{idx}]", item, depth + 1)
                if err:
                    return err
        elif isinstance(val, dict):
            for sub_k, sub_v in val.items():
                k_err = _privacy_check(f"{lbl}.key", str(sub_k), pterms)
                if k_err:
                    return k_err
                v_err = _scan_extra_spec(f"{lbl}.{sub_k}", sub_v, depth + 1)
                if v_err:
                    return v_err
        return None

    for extra_k, extra_v in spec.items():
        if extra_k not in _exp_known:
            ex_err = _scan_extra_spec(f"extra.{extra_k}", extra_v)
            if ex_err:
                return ({"valid": False, "error": "privacy_filter_rejected", "detail": ex_err}, 1)

    return ({
        "valid": True,
        "profile": profile,
        "cat": cat,
        "rmeth": rmeth,
        "prog_id": prog_id,
        "caps": caps,
        "strat_id": strat_id,
        "outcome": outcome,
        "ftax": ftax,
        "est_tok": est_tok,
        "vqual": vqual,
        "trans_elig": trans_elig,
        "src_dom": src_dom,
        "ev_prov": ev_prov,
        "abs_prin": abs_prin,
        "appli": appli,
        "exp_id": raw_exp_id or f"exp_{uuid.uuid4().hex[:12]}",
        "applied_ids_raw": applied_ids_raw,
        "applied_improved": applied_improved,
    }, 0)


def record_experience(
    db_path: Path,
    spec: Dict[str, Any],
    project_terms: str = "",
) -> tuple[Dict[str, Any], int]:
    """Record compact privacy-filtered invocation experience separately from optional candidate lesson."""
    norm, vcode = validate_experience_spec(spec, project_terms=project_terms)
    if vcode != 0:
        return (norm, vcode)

    now_iso = _now_iso()
    profile = norm["profile"]
    cat = norm["cat"]
    rmeth = norm["rmeth"]
    prog_id = norm["prog_id"]
    caps = norm["caps"]
    strat_id = norm["strat_id"]
    outcome = norm["outcome"]
    ftax = norm["ftax"]
    est_tok = norm["est_tok"]
    vqual = norm["vqual"]
    trans_elig = norm["trans_elig"]
    src_dom = norm["src_dom"]
    ev_prov = norm["ev_prov"]
    abs_prin = norm["abs_prin"]
    appli = norm["appli"]
    exp_id = norm["exp_id"]
    applied_ids_raw = norm["applied_ids_raw"]
    applied_improved = norm["applied_improved"]

    if abs_prin or appli:
        early = _validate_after_action_inputs(
            outcome, abs_prin, appli, ev_prov, "", project_terms, False
        )
        if early is not None:
            return early

    learn_id = ""
    learn_status = "experience_only"
    applied_updated: List[str] = []
    with closing_conn(_connect(db_path)) as conn:
        with immediate_tx(conn):
            if conn.execute("SELECT 1 FROM invocation_experiences WHERE exp_id = ?", (exp_id,)).fetchone():
                conn.execute("ROLLBACK")
                return ({"valid": False, "error": "duplicate_exp_id", "exp_id": exp_id}, 1)
            if abs_prin or appli:
                aa_res = _record_after_action_in_conn(
                    conn,
                    outcome=outcome,
                    canonical_cat=CATEGORY_ALIASES.get(cat, cat),
                    principle=abs_prin,
                    applicability=appli,
                    evidence_summary=ev_prov,
                    limitations="",
                    contradicts="",
                    now_iso=now_iso,
                )
                learn_id = str(aa_res.get("learn_id", ""))
                learn_status = str(aa_res.get("status", "candidate"))
            tstat = "PRIVACY_VALIDATED" if learn_id else "OBSERVED"
            conn.execute(
                "INSERT INTO invocation_experiences VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', NULL, NULL, NULL, ?, ?, ?, ?, ?)",
                (
                    exp_id, profile, cat, rmeth, prog_id, json.dumps(caps, separators=(",", ":")),
                    strat_id, outcome, ftax, est_tok, round(vqual, 4), 1 if trans_elig else 0,
                    src_dom, tstat, ev_prov, learn_id, now_iso, now_iso,
                ),
            )
            for aid in applied_ids_raw:
                aid_s = aid.strip()
                if not _SAFE_EXP_ID_RE.match(aid_s):
                    continue
                row_eff = conn.execute("SELECT * FROM learning_effectiveness WHERE learn_id = ?", (aid_s,)).fetchone()
                apps = (int(row_eff["application_count"]) if row_eff else 0) + 1
                succ = (int(row_eff["successful_applications"]) if row_eff else 0) + (1 if applied_improved is True else 0)
                fail = (int(row_eff["failed_applications"]) if row_eff else 0) + (1 if applied_improved is False else 0)
                ret = (int(row_eff["retrieval_count"]) if row_eff else 0) + 1
                usefulness = round((succ - fail) / max(1, apps), 4)
                conn.execute(
                    """INSERT INTO learning_effectiveness (learn_id, retrieval_count, application_count, successful_applications, failed_applications, usefulness_score, last_validated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(learn_id) DO UPDATE SET
                         retrieval_count=excluded.retrieval_count,
                         application_count=excluded.application_count,
                         successful_applications=excluded.successful_applications,
                         failed_applications=excluded.failed_applications,
                         usefulness_score=excluded.usefulness_score,
                         last_validated_at=excluded.last_validated_at""",
                    (aid_s, ret, apps, succ, fail, usefulness, now_iso),
                )
                applied_updated.append(aid_s)
            _log_provenance(conn, exp_id, "EXPERIENCE_RECORDED", f"outcome={outcome};domain={src_dom}", context_tag=src_dom, now_iso=now_iso)
    return (
        {
            "valid": True,
            "exp_id": exp_id,
            "profile": profile,
            "objective_category": cat,
            "outcome": outcome,
            "verified_quality": round(vqual, 4),
            "transfer_eligible": trans_elig,
            "single_observation_global_law_blocked": True,
            "transcripts_excluded": True,
            "learn_id": learn_id,
            "learn_status": learn_status,
            "applied_feedback_recorded": applied_updated,
            "transfer_status": tstat,
        },
        0,
    )


def cmd_experience(args: argparse.Namespace) -> int:
    """V18 Plane E Unified Invocation Experience & Cross-Context Transfer Lifecycle."""
    if args.exp_cmd == "query":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "invocation_experiences"):
                return _emit({"valid": True, "read_only": True, "count": 0, "experiences": []}, 0)
            cat_q = CATEGORY_ALIASES.get(args.category.strip(), args.category.strip()) if args.category.strip() else ""
            rows = [
                dict(r)
                for r in conn_ro.execute(
                    _EXP_QUERY_SQL_TEMPLATES[(bool(args.transfer_only), bool(cat_q))],
                    (cat_q,) if cat_q else (),
                ).fetchall()
            ]
            return _emit({"valid": True, "read_only": True, "count": len(rows), "experiences": rows}, 0)

    try:
        spec = loads_strict_json(args.spec, "experience JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    if args.exp_cmd == "record":
        payload, code = record_experience(Path(args.db), spec, args.project_terms)
        return _emit(payload, code)

    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "experience spec must be a JSON object"}, 1)
    if any(k in spec for k in ("transcript", "raw_messages", "raw_conversation", "chain_of_thought")):
        return _emit({"valid": False, "error": "raw_transcripts_forbidden_in_experience_records"}, 1)
    if any_secret_text(spec) or has_sensitive_os_path_or_secret(spec):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)

    pterms = [x.strip() for x in args.project_terms.split(",") if x.strip()] if args.project_terms else []
    now_iso = _now_iso()

    # transfer-eval: cross-context held-out validation + negative-transfer detection
    try:
        src_dom = req_str(spec, "source_domain")
        tgt_dom = req_str(spec, "target_domain")
        if tgt_dom.lower() == src_dom.lower():
            raise ValueError("cross_context_transfer_requires_distinct_target_domain")
        base_r = finite_float(spec, "baseline_rate", 0.5)
        trans_r = finite_float(spec, "transfer_rate", 0.5)
        if not (0.0 <= base_r <= 1.0) or not (0.0 <= trans_r <= 1.0):
            raise ValueError("baseline_rate and transfer_rate must be finite in [0.0, 1.0]")
        sample_n = strict_int(spec, "sample_size", 1, min_val=1)
        exp_id = opt_str(spec, "exp_id", "")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    if exp_id:
        id_err = _validate_exp_id(exp_id, pterms)
        if id_err:
            return _emit({"valid": False, "error": "privacy_filter_rejected" if id_err != "invalid_exp_id_format" else id_err, "detail": id_err}, 1)
    for lbl, val in (("source_domain", src_dom), ("target_domain", tgt_dom)):
        perr = _privacy_check(lbl, val, pterms)
        if perr:
            return _emit({"valid": False, "error": "privacy_filter_rejected", "detail": perr}, 1)

    delta = round(trans_r - base_r, 4)
    neg = delta < -0.05
    if neg:
        tstat = "NEGATIVE_TRANSFER_ROLLED_BACK"
        admit = False
    elif sample_n < 3:
        tstat = "INSUFFICIENT_SAMPLE"
        admit = False
    elif delta > 0.02:
        tstat = "TRANSFER_VALIDATED"
        admit = True
    else:
        tstat = "NO_NET_TRANSFER_GAIN"
        admit = False

    if exp_id:
        if not db_exists_or_reject_symlink(args.db):
            return _emit({"valid": False, "error": "experience_record_not_found"}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT exp_id, learn_id FROM invocation_experiences WHERE exp_id = ?", (exp_id,)).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                return _emit({"valid": False, "error": "experience_record_not_found"}, 1)
            conn.execute(
                "UPDATE invocation_experiences SET target_domain=?, baseline_rate=?, transfer_rate=?, transfer_delta=?, transfer_status=?, transfer_eligible=?, updated_at=? WHERE exp_id=?",
                (tgt_dom, round(base_r, 4), round(trans_r, 4), delta, tstat, 0 if neg else (1 if admit else 0), now_iso, exp_id),
            )
            if neg and row["learn_id"]:
                conn.execute(
                    "UPDATE learnings SET eval_status='retired', calibration_state='retired', reviewed_at=? WHERE learn_id=?",
                    (now_iso, row["learn_id"]),
                )
            _log_provenance(conn, exp_id, f"TRANSFER_{tstat}", f"{src_dom}->{tgt_dom}:delta={delta}", context_tag=tgt_dom, now_iso=now_iso)
            conn.execute("COMMIT")

    return _emit(
        {
            "valid": True,
            "exp_id": exp_id or "ad_hoc",
            "source_domain": src_dom,
            "target_domain": tgt_dom,
            "sample_size": sample_n,
            "baseline_rate": round(base_r, 4),
            "transfer_rate": round(trans_r, 4),
            "transfer_delta": delta,
            "negative_transfer_detected": neg,
            "statistical_significance_claimed": sample_n >= 3,
            "transfer_validated": admit,
            "transfer_status": tstat,
        },
        0,
    )
