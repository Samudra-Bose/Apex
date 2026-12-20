#!/usr/bin/env python3
"""APEX INFINITY Machine-Learning Optimization & Shadow-Mode Policy Router (stdlib only).

Implements progression L0 (deterministic baseline) -> L1 (rolling stats) ->
L2 (Beta-Binomial Bayesian posterior + UCB1 contextual policy recommendation) ->
L4 (governed held-out evaluation & calibration). Operates in shadow mode only;
never auto-promotes policies or modifies safety/kernel rules.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List

_ML_SCRIPTS = str(Path(__file__).resolve().parent.parent)
if _ML_SCRIPTS not in sys.path:
    sys.path.insert(0, _ML_SCRIPTS)

from apex_common import (
    closing_conn,
    connect_ro as _common_connect_ro,
    connect_rw as _common_connect_rw,
    db_exists_or_reject_symlink,
    emit_json,
    has_table as _has_table,
    immediate_tx,
    loads_strict_json as _loads_strict,
    now_iso as _now_iso,
    stamp_store_schema_meta,
    validate_payload_texts,
)
from cli_backends import ml_calibrate_empty_payload, resolve_connector, scripts_dir_str

SCHEMA_VERSION = "8.0"
MIN_SAMPLES_FOR_L2 = 5
MAX_FIELD_BYTES = 1024
_COMPACT_MODE = False
_FORMAT_MODE = "json"
POLICY_STATES = ("PROPOSED", "SHADOW", "EVALUATED", "CANARY", "ACTIVE", "ROLLED_BACK")
PROTECTED_POLICY_TARGETS = frozenset({"kernel", "authorization", "security", "auth", "safety_gates"})


def _validate_fields(*fields: str) -> str | None:
    return validate_payload_texts(*fields, max_bytes=MAX_FIELD_BYTES)


_ML_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS learning_outcomes (
    outcome_id TEXT PRIMARY KEY,
    task_category TEXT NOT NULL,
    complexity TEXT NOT NULL,
    strategy TEXT NOT NULL,
    model_tier TEXT NOT NULL,
    agent_count INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    verify_passed INTEGER NOT NULL,
    accepted INTEGER NOT NULL,
    failure_type TEXT NOT NULL,
    split TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    version INTEGER NOT NULL,
    target TEXT NOT NULL,
    baseline_policy TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL,
    description TEXT NOT NULL,
    approval_ref TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS policy_evaluations (
    eval_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    matched_n INTEGER NOT NULL,
    safety_pass REAL NOT NULL,
    baseline_quality REAL NOT NULL,
    candidate_quality REAL NOT NULL,
    quality_delta REAL NOT NULL,
    regression_detected INTEGER NOT NULL,
    non_inferior INTEGER NOT NULL,
    decision TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calibration_samples (
    sample_id TEXT PRIMARY KEY,
    confidence REAL NOT NULL,
    correct INTEGER NOT NULL,
    abstained INTEGER NOT NULL,
    task_category TEXT NOT NULL,
    reasoning_method TEXT NOT NULL,
    profile TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cognitive_policy_stats (
    stat_id TEXT PRIMARY KEY,
    task_category TEXT NOT NULL,
    risk_class TEXT NOT NULL,
    policy_name TEXT NOT NULL,
    success INTEGER NOT NULL,
    verified_quality REAL NOT NULL,
    resource_cost REAL NOT NULL,
    baseline_quality REAL NOT NULL,
    exploration INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cognitive_program_stats (
    record_id TEXT PRIMARY KEY,
    problem_type TEXT NOT NULL,
    representation TEXT NOT NULL,
    operators_json TEXT NOT NULL,
    program_id TEXT NOT NULL,
    strategy TEXT NOT NULL,
    agent_config TEXT NOT NULL,
    resource_budget REAL NOT NULL,
    verified_quality REAL NOT NULL,
    baseline_quality REAL NOT NULL,
    failure_category TEXT NOT NULL,
    transfer_context TEXT NOT NULL,
    recovery_success INTEGER NOT NULL,
    matched_experiment INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictive_method_stats (
    record_id TEXT PRIMARY KEY,
    method_id TEXT NOT NULL,
    task_category TEXT NOT NULL,
    problem_signature TEXT NOT NULL,
    predicted_score REAL NOT NULL,
    actual_score REAL NOT NULL,
    abs_error REAL NOT NULL,
    transfer_context TEXT NOT NULL,
    applicability_conditions TEXT NOT NULL,
    drift_status TEXT NOT NULL,
    negative_transfer INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_cat_split ON learning_outcomes(task_category, split, complexity);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_strat ON learning_outcomes(task_category, strategy, created_at);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_created ON learning_outcomes(created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_cat_created ON learning_outcomes(task_category, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_only_strat ON learning_outcomes(strategy, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_comp ON learning_outcomes(complexity, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_cat_comp_created ON learning_outcomes(task_category, complexity, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_strat_comp ON learning_outcomes(strategy, complexity, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_cat_strat_comp ON learning_outcomes(task_category, strategy, complexity, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_ml_outcomes_split ON learning_outcomes(split, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ml_policies_state ON policies(lifecycle_state, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_ml_policies_target ON policies(target, lifecycle_state);
CREATE INDEX IF NOT EXISTS idx_ml_policy_evals_pol ON policy_evaluations(policy_id, version);
CREATE INDEX IF NOT EXISTS idx_ml_policy_evals_dec ON policy_evaluations(decision, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ml_calib_cat ON calibration_samples(task_category, reasoning_method);
CREATE INDEX IF NOT EXISTS idx_ml_calib_created ON calibration_samples(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ml_cog_policy ON cognitive_policy_stats(task_category, risk_class, policy_name);
CREATE INDEX IF NOT EXISTS idx_ml_cog_prog ON cognitive_program_stats(problem_type, strategy);
CREATE INDEX IF NOT EXISTS idx_ml_cog_prog_type_rep ON cognitive_program_stats(problem_type, representation);
CREATE INDEX IF NOT EXISTS idx_ml_cog_prog_only_rep ON cognitive_program_stats(representation);
CREATE INDEX IF NOT EXISTS idx_ml_pred_method ON predictive_method_stats(method_id, task_category, created_at);
CREATE INDEX IF NOT EXISTS idx_ml_pred_cat ON predictive_method_stats(task_category, created_at);
"""


def _post_init_ml(conn: sqlite3.Connection) -> None:
    stamp_store_schema_meta(conn, "ml")


_FACADE: Any = None


def _direct_connect(db_path: Path) -> sqlite3.Connection:
    return _common_connect_rw(db_path, _ML_SCHEMA_SQL, post_init=_post_init_ml)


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
        drop_keys=("schema_version", "dataset_provenance"),
        keep_empty=("valid", "error", "status", "promotion_eligible", "auto_promote"),
    )


def cmd_record(args: argparse.Namespace) -> int:
    if not args.category.strip() or not args.strategy.strip():
        return _emit({"error": "category and strategy must be non-empty"}, 1)
    if args.agent_count < 0 or args.duration_ms < 0:
        return _emit({"error": "agent_count and duration_ms must be >= 0"}, 1)
    err = _validate_fields(args.category, args.complexity, args.strategy, args.model_tier, args.failure_type)
    if err:
        return _emit({"error": err}, 1)
    oid = str(uuid.uuid4())[:12]
    ts = _now_iso()
    with closing_conn(_connect(Path(args.db))) as conn:
        with immediate_tx(conn):
            conn.execute(
                "INSERT INTO learning_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (oid, args.category, args.complexity, args.strategy, args.model_tier, args.agent_count, args.duration_ms, 1 if args.verify_passed else 0, 1 if args.accepted else 0, args.failure_type, args.split, ts),
            )
    return _emit({"status": "recorded", "outcome_id": oid, "split": args.split}, 0)


def cmd_recommend(args: argparse.Namespace) -> int:
    min_req = max(1, args.min_samples)
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "learning_outcomes"):
            rows = []
        else:
            rows = conn_ro.execute(
                "SELECT strategy, verify_passed, accepted, duration_ms FROM learning_outcomes WHERE task_category = ? AND complexity = ? AND split = 'train'",
                (args.category, args.complexity),
            ).fetchall()

    total_n = len(rows)
    if total_n == 0 or total_n < min_req:
        return _emit(
            {
                "maturity_level": "L0_DETERMINISTIC_FALLBACK",
                "shadow_mode": True,
                "auto_promote": False,
                "samples": total_n,
                "min_required": min_req,
                "recommended_strategy": args.baseline_strategy,
                "reason": "insufficient_samples_fallback_to_L0",
            },
            0,
        )

    stats: Dict[str, Dict[str, float]] = {}
    for r in rows:
        s = r["strategy"]
        st = stats.setdefault(s, {"n": 0.0, "succ": 0.0, "dur_sum": 0.0})
        st["n"] += 1.0
        st["succ"] += 1.0 if (r["verify_passed"] and r["accepted"]) else 0.0
        st["dur_sum"] += float(r["duration_ms"])

    ranked: List[Dict[str, Any]] = []
    for s, st in stats.items():
        n = st["n"]
        alpha = 1.0 + st["succ"]
        beta = 1.0 + (n - st["succ"])
        post_mean = alpha / (alpha + beta)
        ucb = post_mean + math.sqrt(2.0 * math.log(max(total_n, 2)) / n)
        ranked.append(
            {
                "strategy": s,
                "samples": int(n),
                "posterior_mean_success": round(post_mean, 4),
                "ucb1_score": round(ucb, 4),
                "avg_duration_ms": round(st["dur_sum"] / n, 1),
            }
        )
    ranked.sort(key=lambda x: (x["ucb1_score"], x["posterior_mean_success"]), reverse=True)
    return _emit(
        {
            "maturity_level": "L2_BAYESIAN_SHADOW_POLICY",
            "shadow_mode": True,
            "auto_promote": False,
            "samples": total_n,
            "recommended_strategy": ranked[0]["strategy"],
            "l0_baseline": args.baseline_strategy,
            "candidates": ranked,
        },
        0,
    )


_EVALUATE_OUTCOMES_SQL_MAP: Dict[bool, str] = {
    False: "SELECT strategy, verify_passed, accepted FROM learning_outcomes WHERE task_category = ? AND split = ?",
    True: "SELECT strategy, verify_passed, accepted FROM learning_outcomes WHERE task_category = ? AND split = ? AND complexity = ?",
}

_FRONTIER_OUTCOMES_SQL_MAP: Dict[tuple[bool, bool, bool], str] = {
    (False, False, False): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes ORDER BY created_at ASC",
    (True, False, False): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE task_category = ? ORDER BY created_at ASC",
    (False, True, False): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE strategy = ? ORDER BY created_at ASC",
    (False, False, True): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE complexity = ? ORDER BY created_at ASC",
    (True, True, False): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE task_category = ? AND strategy = ? ORDER BY created_at ASC",
    (True, False, True): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE task_category = ? AND complexity = ? ORDER BY created_at ASC",
    (False, True, True): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE strategy = ? AND complexity = ? ORDER BY created_at ASC",
    (True, True, True): "SELECT task_category, strategy, verify_passed, accepted, created_at FROM learning_outcomes WHERE task_category = ? AND strategy = ? AND complexity = ? ORDER BY created_at ASC",
}

_COG_PROGRAM_STATS_SQL_MAP: Dict[tuple[bool, bool], str] = {
    (False, False): "SELECT * FROM cognitive_program_stats",
    (True, False): "SELECT * FROM cognitive_program_stats WHERE problem_type = ?",
    (False, True): "SELECT * FROM cognitive_program_stats WHERE representation = ?",
    (True, True): "SELECT * FROM cognitive_program_stats WHERE problem_type = ? AND representation = ?",
}

_PREDICT_METHOD_STATS_SQL_MAP: Dict[bool, str] = {
    False: "SELECT * FROM predictive_method_stats",
    True: "SELECT * FROM predictive_method_stats WHERE task_category = ?",
}


def cmd_evaluate(args: argparse.Namespace) -> int:
    min_req = max(1, args.min_samples)
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "learning_outcomes"):
            train, held = [], []
        else:
            comp = str(args.complexity or "")
            ev_sql = _EVALUATE_OUTCOMES_SQL_MAP[bool(comp)]
            tr_args = (args.category, "train", comp) if comp else (args.category, "train")
            hd_args = (args.category, "held_out", comp) if comp else (args.category, "held_out")
            train = conn_ro.execute(ev_sql, tr_args).fetchall()
            held = conn_ro.execute(ev_sql, hd_args).fetchall()

    if len(train) < min_req or not held:
        return _emit(
            {
                "status": "fallback_insufficient_data",
                "shadow_mode": True,
                "train_n": len(train),
                "held_out_n": len(held),
                "fallback_to": "L0_BASELINE",
                "auto_promote": False,
            },
            0,
        )

    posteriors: Dict[str, float] = {}
    counts: Dict[str, List[int]] = {}
    for r in train:
        c = counts.setdefault(r["strategy"], [0, 0])
        c[0] += 1 if (r["verify_passed"] and r["accepted"]) else 0
        c[1] += 1
    for s, (succ, tot) in counts.items():
        posteriors[s] = (1.0 + succ) / (2.0 + tot)

    brier_sum = 0.0
    train_rate = sum(1 for r in train if r["verify_passed"] and r["accepted"]) / len(train)
    held_succ = 0
    for r in held:
        y = 1.0 if (r["verify_passed"] and r["accepted"]) else 0.0
        p = posteriors.get(r["strategy"], 0.5)
        brier_sum += (p - y) ** 2
        held_succ += int(y)

    brier = round(brier_sum / len(held), 4)
    held_rate = round(held_succ / len(held), 4)
    drift = round(abs(held_rate - train_rate), 4)
    drift_alert = drift > 0.25

    return _emit(
        {
            "maturity_level": "L4_GOVERNED_EVALUATION",
            "shadow_mode": True,
            "auto_promote": False,
            "dataset_provenance": str(args.db),
            "train_n": len(train),
            "held_out_n": len(held),
            "train_success_rate": round(train_rate, 4),
            "held_out_success_rate": held_rate,
            "brier_calibration_score": brier,
            "drift_delta": drift,
            "drift_alert": drift_alert,
            "promotion_eligible": (len(held) >= 3) and (not drift_alert) and brier <= 0.25,
            "approval_required": True,
        },
        0,
    )


def cmd_cluster_failures(args: argparse.Namespace) -> int:
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "learning_outcomes"):
            rows = []
        else:
            rows = conn_ro.execute(
                """
                SELECT task_category, strategy, failure_type, COUNT(*) AS cnt, AVG(duration_ms) AS avg_ms
                FROM learning_outcomes
                WHERE failure_type != 'none' OR verify_passed = 0 OR accepted = 0
                GROUP BY task_category, strategy, failure_type
                ORDER BY cnt DESC LIMIT 15
                """
            ).fetchall()
    clusters = [
        {
            "task_category": r["task_category"],
            "strategy": r["strategy"],
            "failure_type": r["failure_type"],
            "occurrences": r["cnt"],
            "avg_duration_ms": round(float(r["avg_ms"] or 0.0), 1),
        }
        for r in rows
    ]
    return _emit({"clusters": clusters, "total_clusters": len(clusters)}, 0)


def cmd_check_regression(args: argparse.Namespace) -> int:
    """Detect post-deployment strategy regressions comparing baseline vs recent held-out outcomes."""
    min_req = max(1, args.min_samples)
    if not math.isfinite(args.max_drop) or not (0.0 <= args.max_drop <= 1.0):
        return _emit({"error": "max_drop must be within [0.0, 1.0]"}, 1)
    with closing_conn(_connect_ro(Path(args.db))) as conn:
        rows = (
            conn.execute(
                "SELECT verify_passed, accepted, created_at FROM learning_outcomes WHERE task_category = ? AND strategy = ? ORDER BY created_at ASC, rowid ASC",
                (args.category, args.strategy),
            ).fetchall()
            if _has_table(conn, "learning_outcomes") and conn is not None
            else []
        )

    total = len(rows)
    if total < (2 * min_req):
        return _emit(
            {
                "status": "insufficient_samples",
                "read_only": True,
                "db_exists": conn is not None,
                "rollback_recommended": False,
                "auto_apply": False,
                "samples": total,
                "min_required_total": 2 * min_req,
            },
            0,
        )

    split_idx = max(min_req, total // 2)
    base_rows = rows[:split_idx]
    recent_rows = rows[split_idx:]
    base_rate = sum(1 for r in base_rows if r["verify_passed"] and r["accepted"]) / len(base_rows)
    recent_rate = sum(1 for r in recent_rows if r["verify_passed"] and r["accepted"]) / len(recent_rows)
    delta = round(recent_rate - base_rate, 4)
    regressed = delta < -args.max_drop
    return _emit(
        {
            "status": "ROLLBACK_RECOMMENDED" if regressed else "STABLE",
            "category": args.category,
            "strategy": args.strategy,
            "baseline_n": len(base_rows),
            "recent_n": len(recent_rows),
            "baseline_success_rate": round(base_rate, 4),
            "recent_success_rate": round(recent_rate, 4),
            "delta": delta,
            "max_drop_threshold": args.max_drop,
            "rollback_recommended": regressed,
            "auto_apply": False,
        },
        2 if regressed else 0,
    )


def _is_protected_target(target: str) -> bool:
    norm = target.strip().lower()
    tokens = [t for t in re.split(r"[^a-z0-9]+", norm) if t]
    return (
        norm in PROTECTED_POLICY_TARGETS
        or any(t in PROTECTED_POLICY_TARGETS for t in tokens)
        or any(p in norm for p in PROTECTED_POLICY_TARGETS)
    )


def cmd_policy(args: argparse.Namespace) -> int:
    """V8 Causal Policy Evaluation & Controlled Lifecycle: PROPOSED->SHADOW->EVALUATED->CANARY->ACTIVE|ROLLED_BACK."""
    if args.p_cmd == "status":
        with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
            if conn_ro is None or not _has_table(conn_ro, "policies"):
                return _emit({"read_only": True, "policy": None, "evaluations": []}, 0)
            pol = conn_ro.execute("SELECT * FROM policies WHERE policy_id = ?", (args.policy_id,)).fetchone()
            evs = [dict(r) for r in conn_ro.execute("SELECT * FROM policy_evaluations WHERE policy_id = ? ORDER BY rowid ASC", (args.policy_id,)).fetchall()]
        return _emit({"read_only": True, "policy": dict(pol) if pol else None, "evaluations": evs}, 0)

    now_iso = _now_iso()
    if args.p_cmd == "propose":
        if not args.policy_id.strip() or not args.target.strip() or not args.description.strip():
            return _emit({"error": "policy_id, target, and description must be non-empty"}, 1)
        err = _validate_fields(args.policy_id, args.target, args.baseline, args.description)
        if err:
            return _emit({"error": err}, 1)
        if _is_protected_target(args.target):
            return _emit({"error": "protected_target_rejected", "detail": "Cannot propose automated policy changes to kernel, authorization, or security gates"}, 1)
        with closing_conn(_connect(Path(args.db))) as conn:
            with immediate_tx(conn):
                existing = conn.execute("SELECT version FROM policies WHERE policy_id = ?", (args.policy_id,)).fetchone()
                ver = (int(existing["version"]) + 1) if existing else 1
                state = "SHADOW" if args.shadow else "PROPOSED"
                conn.execute(
                    "INSERT OR REPLACE INTO policies VALUES (?, ?, ?, ?, ?, ?, '', ?, ?)",
                    (args.policy_id, ver, args.target.strip(), args.baseline.strip(), state, args.description.strip(), now_iso, now_iso),
                )
        return _emit({"status": "proposed", "policy_id": args.policy_id, "version": ver, "lifecycle_state": state, "modifies_kernel_security": False}, 0)

    if not db_exists_or_reject_symlink(args.db):
        return _emit({"error": "policy_not_found"}, 1)
    with closing_conn(_connect(Path(args.db))) as conn:
        conn.execute("BEGIN IMMEDIATE")
        pol = conn.execute("SELECT * FROM policies WHERE policy_id = ?", (args.policy_id,)).fetchone()
        if not pol:
            conn.execute("ROLLBACK")
            return _emit({"error": "policy_not_found"}, 1)

        if args.p_cmd == "evaluate":
            for nm, val in (("safety_pass", args.safety_pass), ("baseline_quality", args.baseline_quality), ("candidate_quality", args.candidate_quality)):
                if not math.isfinite(val) or not (0.0 <= val <= 1.0):
                    conn.execute("ROLLBACK")
                    return _emit({"error": f"{nm} must be finite in [0.0, 1.0]"}, 1)
            delta = round(args.candidate_quality - args.baseline_quality, 4)
            safety_ok = args.safety_pass >= 1.0
            non_inf = delta >= -args.non_inferiority_margin
            improved = delta >= args.min_improvement
            regressed = (not safety_ok) or (not non_inf)
            if args.matched_n < 3:
                decision = "STAY_SHADOW_INSUFFICIENT_EVIDENCE"
                next_state = "SHADOW"
            elif safety_ok and non_inf and improved:
                decision = "ELIGIBLE_FOR_CANARY"
                next_state = "EVALUATED"
            else:
                decision = "REJECTED_REGRESSION_OR_NO_GAIN"
                next_state = "SHADOW"
            ev_id = str(uuid.uuid4())[:12]
            conn.execute(
                "INSERT INTO policy_evaluations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ev_id, args.policy_id, pol["version"], args.matched_n, args.safety_pass, args.baseline_quality, args.candidate_quality, delta, 1 if regressed else 0, 1 if non_inf else 0, decision, now_iso),
            )
            conn.execute("UPDATE policies SET lifecycle_state = ?, updated_at = ? WHERE policy_id = ?", (next_state, now_iso, args.policy_id))
            conn.execute("COMMIT")
            return _emit(
                {
                    "eval_id": ev_id,
                    "policy_id": args.policy_id,
                    "lifecycle_state": next_state,
                    "matched_cases": args.matched_n,
                    "safety_passed": safety_ok,
                    "non_inferior": non_inf,
                    "quality_delta": delta,
                    "regression_detected": regressed,
                    "decision": decision,
                    "auto_promoted": False,
                },
                0,
            )

        if args.p_cmd == "promote":
            cur = pol["lifecycle_state"]
            target_st = args.to
            legal = (cur == "EVALUATED" and target_st == "CANARY") or (cur == "CANARY" and target_st == "ACTIVE") or (cur == "PROPOSED" and target_st == "SHADOW")
            if not legal:
                conn.execute("ROLLBACK")
                return _emit({"error": "illegal_policy_promotion", "current_state": cur, "requested_state": target_st}, 1)
            if target_st in ("CANARY", "ACTIVE"):
                last_ev = conn.execute("SELECT * FROM policy_evaluations WHERE policy_id = ? ORDER BY rowid DESC LIMIT 1", (args.policy_id,)).fetchone()
                if not last_ev or last_ev["decision"] != "ELIGIBLE_FOR_CANARY" or last_ev["regression_detected"]:
                    conn.execute("ROLLBACK")
                    return _emit({"error": "promotion_gate_failed", "detail": "Latest matched evaluation did not pass eligibility"}, 1)
            if target_st == "ACTIVE" and not args.approve:
                conn.execute("ROLLBACK")
                return _emit({"error": "explicit_approval_required_for_active"}, 1)
            conn.execute("UPDATE policies SET lifecycle_state = ?, approval_ref = ?, updated_at = ? WHERE policy_id = ?", (target_st, args.approval_ref or ("approved" if args.approve else ""), now_iso, args.policy_id))
            conn.execute("COMMIT")
            return _emit({"status": "promoted", "policy_id": args.policy_id, "previous_state": cur, "lifecycle_state": target_st}, 0)

        # rollback
        conn.execute("UPDATE policies SET lifecycle_state = 'ROLLED_BACK', updated_at = ? WHERE policy_id = ?", (now_iso, args.policy_id))
        conn.execute(
            "INSERT INTO policy_evaluations VALUES (?, ?, ?, 0, 0.0, 0.0, 0.0, 0.0, 1, 0, ?, ?)",
            (str(uuid.uuid4())[:12], args.policy_id, pol["version"], f"ROLLED_BACK:{args.reason[:80]}", now_iso),
        )
        conn.execute("COMMIT")
    return _emit({"status": "rolled_back", "policy_id": args.policy_id, "lifecycle_state": "ROLLED_BACK", "reason": args.reason}, 0)


def _wilson_ci(k: int, n: int) -> tuple[float, float] | None:
    if n < 5:
        return None
    z = 1.96
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def cmd_calibrate(args: argparse.Namespace) -> int:
    """V8 Calibration & Uncertainty Engine: Brier, 5-bin ECE, Wilson CI, and selective abstention."""
    if args.cal_cmd == "record":
        if not math.isfinite(args.confidence) or not (0.0 <= args.confidence <= 1.0):
            return _emit({"error": "confidence must be finite within [0.0, 1.0]"}, 1)
        if not args.evidence_ref.strip():
            return _emit({"error": "evidence_ref required; cannot record unsupported intuition confidence"}, 1)
        err = _validate_fields(args.category, args.reasoning_method, args.profile, args.evidence_ref)
        if err:
            return _emit({"error": err}, 1)
        sid = str(uuid.uuid4())[:12]
        with closing_conn(_connect(Path(args.db))) as conn:
            with immediate_tx(conn):
                conn.execute(
                    "INSERT INTO calibration_samples VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (sid, round(args.confidence, 4), 1 if args.correct else 0, 1 if args.abstain else 0, args.category, args.reasoning_method, args.profile, args.evidence_ref.strip(), _now_iso()),
                )
        return _emit({"status": "recorded", "sample_id": sid}, 0)

    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "calibration_samples"):
            return _emit(ml_calibrate_empty_payload(), 0)
        rows = [dict(r) for r in conn_ro.execute("SELECT * FROM calibration_samples").fetchall()]
    n = len(rows)
    if n == 0:
        return _emit(ml_calibrate_empty_payload(), 0)

    brier = round(sum((r["confidence"] - r["correct"]) ** 2 for r in rows) / n, 4)
    mean_conf = round(sum(r["confidence"] for r in rows) / n, 4)
    corr_sum = sum(r["correct"] for r in rows)
    acc = round(corr_sum / n, 4)
    diff = round(mean_conf - acc, 4)
    bias = "overconfident" if diff > 0.08 else ("underconfident" if diff < -0.08 else "well_calibrated")

    # 5-bin calibration curve + ECE
    bins_out: List[Dict[str, Any]] = []
    ece = 0.0
    for b_idx in range(5):
        lo, hi = b_idx * 0.2, (b_idx + 1) * 0.2
        in_bin = [r for r in rows if (lo <= r["confidence"] < hi) or (b_idx == 4 and r["confidence"] == 1.0)]
        if in_bin:
            bc = sum(r["confidence"] for r in in_bin) / len(in_bin)
            ba = sum(r["correct"] for r in in_bin) / len(in_bin)
            ece += (len(in_bin) / n) * abs(bc - ba)
            bins_out.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": len(in_bin), "mean_conf": round(bc, 4), "accuracy": round(ba, 4)})

    sel_rows = [r for r in rows if not r["abstained"]]
    abst_rate = round((n - len(sel_rows)) / n, 4)
    sel_acc = round(sum(r["correct"] for r in sel_rows) / len(sel_rows), 4) if sel_rows else None
    ci = _wilson_ci(corr_sum, n)

    by_profile: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        st = by_profile.setdefault(r["profile"], {"n": 0, "conf_sum": 0.0, "corr": 0})
        st["n"] += 1
        st["conf_sum"] += r["confidence"]
        st["corr"] += r["correct"]
    profile_stats = {k: {"n": v["n"], "brier_or_gap": round((v["conf_sum"] / v["n"]) - (v["corr"] / v["n"]), 4)} for k, v in by_profile.items()}

    return _emit(
        {
            "n": n,
            "brier_score": brier,
            "ece": round(ece, 4),
            "mean_confidence": mean_conf,
            "accuracy": acc,
            "calibration_bias": bias,
            "wilson_ci_95": list(ci) if ci else None,
            "calibration_reliable": n >= 20,
            "min_samples_for_reliable": 20,
            "statistical_evidence": "sufficient_for_binomial_ci" if ci else "insufficient_sample",
            "calibration_curve_bins": bins_out,
            "abstention_rate": abst_rate,
            "selective_accuracy": sel_acc,
            "by_profile": profile_stats,
        },
        0,
    )


def cmd_method_stats(args: argparse.Namespace) -> int:
    """V9 Layer 9 Empirical Self-Model: expected vs actual performance by category/strategy/tier/complexity."""
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        if conn_ro is None or not _has_table(conn_ro, "learning_outcomes"):
            return _emit({"read_only": True, "db_exists": False, "groups": []}, 0)
        rows = [
            dict(r)
            for r in conn_ro.execute(
                """
                SELECT task_category, complexity, strategy, model_tier,
                       COUNT(*) AS samples,
                       AVG(CASE WHEN verify_passed = 1 AND accepted = 1 THEN 1.0 ELSE 0.0 END) AS success_rate,
                       AVG(duration_ms) AS avg_duration_ms,
                       AVG(agent_count) AS avg_agents,
                       SUM(CASE WHEN failure_type != 'none' OR verify_passed = 0 THEN 1 ELSE 0 END) AS failures
                FROM learning_outcomes
                GROUP BY task_category, complexity, strategy, model_tier
                ORDER BY samples DESC, success_rate DESC LIMIT 30
                """
            ).fetchall()
        ]
    groups = [
        {
            "task_category": r["task_category"],
            "complexity": r["complexity"],
            "strategy": r["strategy"],
            "model_tier": r["model_tier"],
            "samples": r["samples"],
            "actual_success_rate": round(float(r["success_rate"] or 0.0), 4),
            "failure_rate": round(float(r["failures"] or 0) / max(1, int(r["samples"])), 4),
            "avg_duration_ms": round(float(r["avg_duration_ms"] or 0.0), 1),
            "avg_agents": round(float(r["avg_agents"] or 1.0), 2),
        }
        for r in rows
    ]
    return _emit({"read_only": True, "self_model": True, "groups": groups, "statistical_note": "Empirical aggregates; interpret cautiously when samples < 5"}, 0)


FRONTIER_LEVELS = (
    "UNTESTED",
    "EXPERIMENTAL",
    "PARTIALLY_VALIDATED",
    "VALIDATED_WITHIN_SCOPE",
    "RELIABLE_WITHIN_SCOPE",
    "DEGRADED",
    "RETIRED",
)


def _classify_frontier(samples: int, succ_rate: float, recent_delta: float | None, min_samples: int) -> str:
    if samples == 0:
        return "UNTESTED"
    fail_rate = 1.0 - succ_rate
    if samples >= min_samples and fail_rate >= 0.70:
        return "RETIRED"
    if (samples >= 6 and recent_delta is not None and recent_delta <= -0.20) or (samples >= min_samples and succ_rate < 0.50):
        return "DEGRADED"
    if samples < 3:
        return "EXPERIMENTAL"
    if samples < min_samples:
        return "PARTIALLY_VALIDATED"
    if succ_rate >= 0.85:
        return "RELIABLE_WITHIN_SCOPE"
    return "VALIDATED_WITHIN_SCOPE"


def cmd_capability_frontier(args: argparse.Namespace) -> int:
    """V10 Domain 10 Capability Frontier & OOD Self-Model."""
    min_req = max(3, int(args.min_samples))
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        rows: List[Dict[str, Any]] = []
        if conn_ro is not None and _has_table(conn_ro, "learning_outcomes"):
            cat_f = str(args.category or "")
            strat_f = str(args.strategy or "")
            comp_f = str(args.complexity or "")
            fr_sql = _FRONTIER_OUTCOMES_SQL_MAP[(bool(cat_f), bool(strat_f), bool(comp_f))]
            fr_params = [v for v in (cat_f, strat_f, comp_f) if v]
            rows = [dict(r) for r in conn_ro.execute(fr_sql, fr_params).fetchall()]

    unseen_target = bool((args.category or args.strategy) and len(rows) == 0)
    ood_detected = bool(args.novel_context or unseen_target)

    grouped: Dict[tuple[str, str], List[float]] = {}
    for r in rows:
        key = (str(r["task_category"]), str(r["strategy"]))
        ok = 1.0 if (r["verify_passed"] and r["accepted"]) else 0.0
        grouped.setdefault(key, []).append(ok)

    frontiers: List[Dict[str, Any]] = []
    for (cat, strat), outcomes in sorted(grouped.items()):
        n = len(outcomes)
        succ = sum(outcomes) / n
        recent_delta: float | None = None
        if n >= 6:
            mid = n // 2
            recent_delta = (sum(outcomes[mid:]) / (n - mid)) - (sum(outcomes[:mid]) / mid)
        lvl = _classify_frontier(n, succ, recent_delta, min_req)
        ci = _wilson_ci(int(sum(outcomes)), n)
        frontiers.append(
            {
                "category": cat,
                "strategy": strat,
                "samples": n,
                "success_rate": round(succ, 4),
                "wilson_ci_95": list(ci) if ci else None,
                "frontier_level": lvl,
                "scope_bounded": True,
                "broad_reliability_claim_blocked": n < min_req,
            }
        )

    overall_level = "UNTESTED" if not frontiers else frontiers[0]["frontier_level"] if (args.category and args.strategy and len(frontiers) == 1) else "MULTI_CAPABILITY_SUMMARY"
    blocked_levels = ("UNTESTED", "EXPERIMENTAL", "DEGRADED", "RETIRED")
    any_degraded_or_untested = (not frontiers) or any(f["frontier_level"] in blocked_levels for f in frontiers)
    auto_trust_blocked = bool(ood_detected or overall_level in blocked_levels or any_degraded_or_untested)
    return _emit(
        {
            "read_only": True,
            "frontier_taxonomy": list(FRONTIER_LEVELS),
            "overall_level": overall_level,
            "ood_detected": ood_detected,
            "unseen_distribution": unseen_target,
            "confidence_penalty": 0.35 if ood_detected else 0.0,
            "recommended_posture": "require_strict_verification_or_abstain" if auto_trust_blocked else "proceed_within_measured_scope",
            "auto_trust_blocked": auto_trust_blocked,
            "min_samples_for_validated_scope": min_req,
            "capabilities": frontiers,
        },
        0,
    )


def cmd_meta_govern(args: argparse.Namespace) -> int:
    """V10 Part III Meta-Cognitive Governor: observes empirical stats and emits bounded policy recommendations."""
    recommendations: List[Dict[str, Any]] = []
    signals: Dict[str, Any] = {}

    with closing_conn(_connect_ro(Path(args.db))) as ml_ro:
        if ml_ro is not None:
            if _has_table(ml_ro, "calibration_samples"):
                cal_rows = ml_ro.execute("SELECT confidence, correct, abstained FROM calibration_samples").fetchall()
                answered = [r for r in cal_rows if not r["abstained"]]
                if answered:
                    mean_c = sum(float(r["confidence"]) for r in answered) / len(answered)
                    acc = sum(int(r["correct"]) for r in answered) / len(answered)
                    bias = round(mean_c - acc, 4)
                    signals["calibration_answered"] = len(answered)
                    signals["calibration_bias"] = bias
                    if bias > 0.10:
                        recommendations.append(
                            {
                                "target": "confidence_thresholds",
                                "trigger": f"overconfidence_bias={bias}>0.10",
                                "recommended_change": "raise_selective_abstention_or_verify_floor",
                                "bounded": True,
                                "requires_evaluation_and_approval": True,
                            }
                        )
            if _has_table(ml_ro, "learning_outcomes"):
                lo = ml_ro.execute(
                    "SELECT COUNT(*) AS n, SUM(CASE WHEN verify_passed = 0 OR failure_type != 'none' THEN 1 ELSE 0 END) AS fails FROM learning_outcomes"
                ).fetchone()
                n_lo = int(lo["n"] or 0)
                fails_lo = int(lo["fails"] or 0)
                if n_lo >= 5 and (fails_lo / n_lo) > 0.30:
                    signals["outcome_failure_rate"] = round(fails_lo / n_lo, 4)
                    recommendations.append(
                        {
                            "target": "strategy_selection",
                            "trigger": f"outcome_failure_rate={round(fails_lo / n_lo, 4)}>0.30",
                            "recommended_change": "escalate_to_bounded_alternative_search_and_verification",
                            "bounded": True,
                            "requires_evaluation_and_approval": True,
                        }
                    )

    if args.obs_db:
        with closing_conn(_connect_ro(Path(args.obs_db))) as obs_ro:
            if obs_ro is not None:
                if _has_table(obs_ro, "execution_traces"):
                    tr = obs_ro.execute(
                        "SELECT COUNT(*) AS n, SUM(CASE WHEN outcome_status IN ('failed','blocked') THEN 1 ELSE 0 END) AS bad FROM execution_traces"
                    ).fetchone()
                    if tr and int(tr["n"] or 0) > 0:
                        bad_rate = int(tr["bad"] or 0) / int(tr["n"])
                        signals["trace_bad_rate"] = round(bad_rate, 4)
                        if bad_rate >= 0.25:
                            recommendations.append(
                                {
                                    "target": "budget_allocation",
                                    "trigger": f"trace_failure_or_block_rate={round(bad_rate, 4)}>=0.25",
                                    "recommended_change": "shift_compute_from_speculative_generation_to_verification_and_voi",
                                    "bounded": True,
                                    "requires_evaluation_and_approval": True,
                                }
                            )
                if _has_table(obs_ro, "step_attributions"):
                    attr_rows = obs_ro.execute(
                        "SELECT error_origin, COUNT(*) AS cnt FROM step_attributions WHERE error_origin != 'none' GROUP BY error_origin HAVING cnt >= 2 ORDER BY cnt DESC, error_origin ASC"
                    ).fetchall()
                    if attr_rows:
                        top_origin = dict(attr_rows[0])
                        signals["recurring_error_origin"] = top_origin["error_origin"]
                        recommendations.append(
                            {
                                "target": "decomposition_or_policy",
                                "trigger": f"recurring_error_origin={top_origin['error_origin']}(n={top_origin['cnt']})",
                                "recommended_change": "tighten_policy_selector_and_subgoal_verification_for_origin",
                                "bounded": True,
                                "requires_evaluation_and_approval": True,
                            }
                        )

    if args.learn_db:
        with closing_conn(_connect_ro(Path(args.learn_db))) as lrn_ro:
            if lrn_ro is not None and _has_table(lrn_ro, "learning_effectiveness"):
                le = lrn_ro.execute(
                    "SELECT SUM(harmful_count) AS h, SUM(stale_count) AS s FROM learning_effectiveness"
                ).fetchone()
                h_cnt = int((le["h"] if le else 0) or 0)
                s_cnt = int((le["s"] if le else 0) or 0)
                signals["harmful_learnings"] = h_cnt
                signals["stale_learnings"] = s_cnt
                if h_cnt > 0 or s_cnt >= 2:
                    recommendations.append(
                        {
                            "target": "retrieval_policy",
                            "trigger": f"harmful={h_cnt},stale={s_cnt}",
                            "recommended_change": "demote_stale_or_harmful_principles_and_require_fresh_transfer_evidence",
                            "bounded": True,
                            "requires_evaluation_and_approval": True,
                        }
                    )

    return _emit(
        {
            "read_only": True,
            "meta_governor": True,
            "observed_signals": signals,
            "recommendations": recommendations,
            "auto_apply_allowed": False,
            "can_override_deterministic_security": False,
            "can_relax_r2_r3_approval": False,
            "next_step": "Submit bounded changes through `apex-ml.py policy propose -> evaluate -> promote --approve`",
        },
        0,
    )


def cmd_policy_outcome(args: argparse.Namespace) -> int:
    """V11 Phase 4: Record outcome for Contextual Cognitive Policy Selection."""
    if not args.category.strip():
        return _emit({"valid": False, "error": "category must be non-empty"}, 1)
    err = _validate_fields(args.category, args.policy_name, args.risk)
    if err:
        return _emit({"valid": False, "error": err}, 1)
    if args.exploration and (args.risk in ("R2", "R3") or args.irreversible or _is_protected_target(args.category)):
        return _emit(
            {
                "valid": False,
                "safe_exploration_allowed": False,
                "error": "exploration_blocked_for_high_risk_irreversible_or_protected_target",
                "category": args.category,
                "risk": args.risk,
            },
            1,
        )
    for nm, val in (("verified_quality", args.verified_quality), ("resource_cost", args.resource_cost), ("baseline_quality", args.baseline_quality)):
        if not math.isfinite(val) or not (0.0 <= val <= 1.0):
            return _emit({"valid": False, "error": f"{nm} must be finite in [0, 1]"}, 1)
    sid = str(uuid.uuid4())[:12]
    ts = _now_iso()
    with closing_conn(_connect(Path(args.db))) as conn:
        with immediate_tx(conn):
            conn.execute(
                "INSERT INTO cognitive_policy_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, args.category, args.risk, args.policy_name, 1 if args.success else 0, round(args.verified_quality, 4), round(args.resource_cost, 4), round(args.baseline_quality, 4), 1 if args.exploration else 0, ts),
            )
    return _emit({"valid": True, "status": "recorded", "stat_id": sid, "policy_name": args.policy_name}, 0)


def cmd_policy_select(args: argparse.Namespace) -> int:
    """V11 Phase 4: Contextual Cognitive Policy Selector with UCB1, regret tracking & safe exploration guard."""
    err = _validate_fields(args.category, args.complexity, args.risk)
    if err:
        return _emit({"valid": False, "error": err}, 1)
    if args.exploration and (args.risk in ("R2", "R3") or args.irreversible or _is_protected_target(args.category)):
        return _emit(
            {
                "valid": False,
                "safe_exploration_allowed": False,
                "error": "exploration_blocked_for_high_risk_irreversible_or_protected_target",
                "category": args.category,
                "risk": args.risk,
            },
            1,
        )

    min_req = max(1, int(args.min_samples))
    if args.risk in ("R2", "R3") or args.irreversible or _is_protected_target(args.category):
        fallback = "AdversarialVerification"
    elif args.uncertainty == "high":
        fallback = "ScientificInvestigation" if args.complexity == "complex" else "CausalAnalysis"
    elif args.complexity == "simple":
        fallback = "DirectResponse"
    else:
        fallback = "AnalyticalReasoning"

    ctx = {
        "category": args.category,
        "complexity": args.complexity,
        "risk": args.risk,
        "uncertainty": args.uncertainty,
        "irreversible": bool(args.irreversible),
    }

    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        rows: List[Dict[str, Any]] = []
        if conn_ro is not None and _has_table(conn_ro, "cognitive_policy_stats"):
            rows = [
                dict(r)
                for r in conn_ro.execute(
                    "SELECT policy_name, success, verified_quality, resource_cost, baseline_quality FROM cognitive_policy_stats WHERE task_category = ? AND risk_class = ?",
                    (args.category, args.risk),
                ).fetchall()
            ]

    total_n = len(rows)
    if total_n < min_req:
        return _emit(
            {
                "valid": True,
                "read_only": True,
                "context": ctx,
                "selected_policy": fallback,
                "selection_mode": "CONSERVATIVE_CONTEXT_FALLBACK",
                "fallback_used": True,
                "empirical_samples": total_n,
                "min_samples": min_req,
                "regret_vs_baseline": 0.0,
                "safe_exploration_allowed": bool(args.exploration),
            },
            0,
        )

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(str(r["policy_name"]), []).append(r)

    ranked: List[Dict[str, Any]] = []
    for pname, grp in grouped.items():
        n = len(grp)
        succ = sum(int(x["success"]) for x in grp)
        post_mean = (1.0 + succ) / (2.0 + n)
        avg_q = sum(float(x["verified_quality"]) for x in grp) / n
        avg_cost = sum(float(x["resource_cost"]) for x in grp) / n
        avg_base = sum(float(x["baseline_quality"]) for x in grp) / n
        ucb = post_mean + math.sqrt(2.0 * math.log(max(total_n, 2)) / n)
        utility = round(avg_q + 0.5 * ucb - 0.3 * avg_cost, 4)
        ranked.append(
            {
                "policy": pname,
                "samples": n,
                "ucb1_score": round(ucb, 4),
                "utility_score": utility,
                "mean_quality": round(avg_q, 4),
                "mean_baseline": round(avg_base, 4),
                "regret_vs_baseline": round(avg_base - avg_q, 4),
            }
        )
    ranked.sort(key=lambda x: x["utility_score"], reverse=True)
    best = ranked[0]
    return _emit(
        {
            "valid": True,
            "read_only": True,
            "context": ctx,
            "selected_policy": best["policy"],
            "selection_mode": "CONTEXTUAL_EMPIRICAL_UCB1",
            "fallback_used": False,
            "ucb1_score": best["ucb1_score"],
            "empirical_samples": total_n,
            "regret_vs_baseline": best["regret_vs_baseline"],
            "outperforms_baseline": best["regret_vs_baseline"] <= 0.0,
            "safe_exploration_allowed": bool(args.exploration),
            "candidates": ranked[:5],
        },
        0,
    )


def cmd_perf_model(args: argparse.Namespace) -> int:
    """V12 Phase 8 Cognitive Performance Model: empirical tracking without correlation-as-causation claims."""
    if args.pm_cmd == "record":
        if not args.problem_type.strip() or not args.program_id.strip() or not args.strategy.strip():
            return _emit({"valid": False, "error": "problem_type, program_id, and strategy must be non-empty"}, 1)
        err = _validate_fields(args.problem_type, args.representation, args.operators, args.program_id, args.strategy, args.agent_config, args.failure_category, args.transfer_context)
        if err:
            return _emit({"valid": False, "error": err}, 1)
        for nm, val, hi in (("verified_quality", args.verified_quality, 1.0), ("baseline_quality", args.baseline_quality, 1.0), ("resource_budget", args.resource_budget, 1e6)):
            if not math.isfinite(val) or not (0.0 <= val <= hi):
                return _emit({"valid": False, "error": f"{nm} must be finite in [0, {hi}]"}, 1)
        raw_ops = args.operators.strip()
        if raw_ops.startswith("["):
            try:
                ops = _loads_strict(raw_ops, "operators JSON")
            except ValueError as exc:
                return _emit({"valid": False, "error": f"invalid operators JSON: {exc}"}, 1)
        else:
            ops = [x.strip() for x in raw_ops.split(",") if x.strip()]
        if not isinstance(ops, list) or not ops or not all(isinstance(x, str) and x.strip() for x in ops):
            return _emit({"valid": False, "error": "operators must be a non-empty list"}, 1)
        rid = str(uuid.uuid4())[:12]
        ts = _now_iso()
        with closing_conn(_connect(Path(args.db))) as conn:
            with immediate_tx(conn):
                conn.execute(
                    "INSERT INTO cognitive_program_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        rid, args.problem_type.strip(), args.representation.strip(),
                        json.dumps(ops, separators=(",", ":")), args.program_id.strip(),
                        args.strategy.strip(), args.agent_config.strip(), round(args.resource_budget, 4),
                        round(args.verified_quality, 4), round(args.baseline_quality, 4),
                        args.failure_category.strip(), args.transfer_context.strip(),
                        1 if args.recovery_success else 0, 1 if args.matched_experiment else 0, ts,
                    ),
                )
        return _emit(
            {
                "valid": True,
                "record_id": rid,
                "problem_type": args.problem_type.strip(),
                "representation": args.representation.strip(),
                "operators_used": ops,
                "program_id": args.program_id.strip(),
                "strategy": args.strategy.strip(),
                "verification_quality": round(args.verified_quality, 4),
                "matched_baseline_delta": round(args.verified_quality - args.baseline_quality, 4),
                "causal_overclaim_blocked": not bool(args.matched_experiment),
                "applicability_limits": "Single observational record unless replicated across >= min_samples and >= 2 contexts",
            },
            0,
        )

    # analyze (strictly read-only)
    min_req = max(1, int(args.min_samples))
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        rows: List[Dict[str, Any]] = []
        if conn_ro is not None and _has_table(conn_ro, "cognitive_program_stats"):
            ptype = args.problem_type.strip()
            rep = args.representation.strip()
            cp_sql = _COG_PROGRAM_STATS_SQL_MAP[(bool(ptype), bool(rep))]
            cp_params = [v for v in (ptype, rep) if v]
            rows = [dict(r) for r in conn_ro.execute(cp_sql, cp_params).fetchall()]

    if not rows:
        return _emit(
            {
                "valid": True,
                "read_only": True,
                "sample_size": 0,
                "min_samples_required": min_req,
                "insufficient_data": True,
                "causal_overclaim_blocked": True,
                "programs": [],
                "operators_observational_only": [],
                "applicability_limits": "No empirical observations recorded",
            },
            0,
        )

    by_prog: Dict[str, List[Dict[str, Any]]] = {}
    by_op: Dict[str, List[Dict[str, Any]]] = {}
    contexts = sorted({str(r["transfer_context"]) for r in rows if str(r["transfer_context"]).strip()})
    for r in rows:
        by_prog.setdefault(f"{r['program_id']}|{r['strategy']}|{r['representation']}", []).append(r)
        for o in json.loads(r["operators_json"] or "[]"):
            by_op.setdefault(str(o), []).append(r)

    prog_stats: List[Dict[str, Any]] = []
    for k, grp in by_prog.items():
        pid, strat, rep = k.split("|", 2)
        n = len(grp)
        matched_n = sum(int(x["matched_experiment"]) for x in grp)
        mq = round(sum(float(x["verified_quality"]) for x in grp) / n, 4)
        mb = round(sum(float(x["baseline_quality"]) for x in grp) / n, 4)
        delta = round(mq - mb, 4)
        ctxs = sorted({str(x["transfer_context"]) for x in grp})
        limits: List[str] = []
        if n < min_req:
            limits.append(f"low_sample_size:{n}<{min_req}")
        if len(ctxs) < 2:
            limits.append("single_transfer_context_only")
        if matched_n == 0:
            limits.append("observational_correlation_only_no_matched_ablation")
        prog_stats.append({
            "program_id": pid,
            "strategy": strat,
            "representation": rep,
            "sample_size": n,
            "matched_experiment_count": matched_n,
            "mean_verified_quality": mq,
            "matched_baseline_delta": delta,
            "mean_resource_budget": round(sum(float(x["resource_budget"]) for x in grp) / n, 4),
            "recovery_rate": round(sum(int(x["recovery_success"]) for x in grp) / n, 4),
            "transfer_contexts": ctxs,
            "causal_claim_level": "matched_experimental_delta" if matched_n >= min_req else "associational_only",
            "applicability_limits": limits,
        })
    prog_stats.sort(key=lambda x: (-x["matched_baseline_delta"], -x["sample_size"]))

    op_stats: List[Dict[str, Any]] = []
    for op_name, grp in sorted(by_op.items()):
        n = len(grp)
        mq = round(sum(float(x["verified_quality"]) for x in grp) / n, 4)
        op_stats.append({
            "operator_id": op_name,
            "co_occurrence_count": n,
            "mean_workflow_quality": mq,
            "causal_attribution": "blocked_co_occurrence_only_requires_ablation",
        })

    return _emit(
        {
            "valid": True,
            "read_only": True,
            "record_id": f"perf_{len(rows)}",
            "problem_type": args.problem_type.strip() or "all",
            "operators_used": [x["operator_id"] for x in op_stats],
            "verification_quality": round(sum(float(x["verified_quality"]) for x in rows) / len(rows), 4),
            "sample_size": len(rows),
            "min_samples_required": min_req,
            "distinct_transfer_contexts": contexts,
            "programs": prog_stats,
            "operators_observational_only": op_stats,
            "matched_baseline_delta": round(sum(float(x["verified_quality"]) - float(x["baseline_quality"]) for x in rows) / len(rows), 4),
            "causal_overclaim_blocked": True,
            "regression_detected": any(p["matched_baseline_delta"] < -0.05 and p["sample_size"] >= min_req for p in prog_stats),
            "applicability_limits": f"Evaluated across n={len(rows)} samples and {len(contexts)} contexts",
        },
        0,
    )


def cmd_predict_method(args: argparse.Namespace) -> int:
    """V14 Domain 7 Predictive Learning: historical performance memory & applicability-bounded selection."""
    _sc_dir = scripts_dir_str()
    if _sc_dir not in sys.path:
        sys.path.insert(0, _sc_dir)
    if args.pm14_cmd == "record":
        if not args.method_id.strip():
            return _emit({"valid": False, "error": "method_id must be a non-empty string"}, 1)
        err = _validate_fields(args.method_id, args.task_category, args.problem_signature, args.transfer_context, args.applicability)
        if err:
            return _emit({"valid": False, "error": err}, 1)
        for nm, v in (("predicted_score", args.predicted_score), ("actual_score", args.actual_score)):
            if not math.isfinite(v) or not (0.0 <= v <= 1.0):
                return _emit({"valid": False, "error": f"{nm} must be finite in [0.0, 1.0]"}, 1)
        if args.baseline_score is not None and (not math.isfinite(args.baseline_score) or not (0.0 <= args.baseline_score <= 1.0)):
            return _emit({"valid": False, "error": "baseline_score must be finite in [0.0, 1.0]"}, 1)
        ae = round(abs(args.actual_score - args.predicted_score), 6)
        neg = 1 if (args.baseline_score is not None and args.actual_score < args.baseline_score) else 0
        dstat = "DEGRADED" if (ae > 0.30 or neg == 1) else "ACTIVE"
        rid = str(uuid.uuid4())[:12]
        with closing_conn(_connect(Path(args.db))) as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "INSERT INTO predictive_method_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (rid, args.method_id.strip(), args.task_category.strip(), args.problem_signature.strip(), round(args.predicted_score, 4), round(args.actual_score, 4), ae, args.transfer_context.strip(), args.applicability.strip(), dstat, neg, _now_iso()),
                )
                conn.execute("COMMIT")
                return _emit({
                    "valid": True,
                    "record_id": rid,
                    "method_id": args.method_id.strip(),
                    "task_category": args.task_category.strip(),
                    "predicted_score": round(args.predicted_score, 4),
                    "actual_score": round(args.actual_score, 4),
                    "calibration_gap": round(abs(args.predicted_score - args.actual_score), 4),
                    "drift_status": dstat,
                    "transfer_validated": neg == 0,
                    "negative_transfer_detected": bool(neg),
                    "applicability_conditions": [args.applicability.strip()] if args.applicability.strip() else [],
                    "downgraded_or_retired": dstat != "ACTIVE",
                }, 0)
            except (sqlite3.Error, ValueError, TypeError, OverflowError) as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                return _emit({"valid": False, "error": f"predict_method_error:{exc}"}, 1)

    # recommend (strictly read-only, non-creating)
    min_req = max(1, int(args.min_samples))
    with closing_conn(_connect_ro(Path(args.db))) as conn_ro:
        rows: List[Dict[str, Any]] = []
        if conn_ro is not None and _has_table(conn_ro, "predictive_method_stats"):
            tcat = args.task_category.strip()
            pm_sql = _PREDICT_METHOD_STATS_SQL_MAP[bool(tcat)]
            rows = [dict(r) for r in conn_ro.execute(pm_sql, (tcat,) if tcat else ()).fetchall()]

    if not rows:
        return _emit({
            "valid": True, "read_only": True, "sample_size": 0,
            "method_id": "conservative_baseline", "task_category": args.task_category or "general",
            "predicted_score": 0.5, "drift_status": "INSUFFICIENT_DATA",
            "transfer_validated": False, "negative_transfer_detected": False,
            "cautious_mode": True,
        }, 0)

    by_m: Dict[str, List[Dict[str, Any]]] = {}
    ctx = args.transfer_context.strip()
    for r in rows:
        by_m.setdefault(r["method_id"], []).append(r)

    ranked: List[Dict[str, Any]] = []
    blocked: List[Dict[str, str]] = []
    for mid, grp in by_m.items():
        if (ctx and any(g["negative_transfer"] == 1 and g["transfer_context"] == ctx for g in grp)) or (not ctx and any(g["negative_transfer"] == 1 for g in grp)):
            blocked.append({"method_id": mid, "reason": "negative_transfer_detected"})
            continue
        n_grp = len(grp)
        residuals = [float(g["predicted_score"]) - float(g["actual_score"]) for g in grp]
        recent = grp[-min(5, n_grp):]
        avg_act = sum(float(g["actual_score"]) for g in grp) / n_grp
        avg_pred = sum(float(g["predicted_score"]) for g in grp) / n_grp
        avg_err = sum(float(g["abs_error"]) for g in recent) / len(recent)
        drifted = avg_err > 0.25 or any(g["drift_status"] == "DEGRADED" for g in recent[-2:])
        non_default_ctxs = {g["transfer_context"] for g in grp if g["negative_transfer"] == 0 and g["transfer_context"] and g["transfer_context"] != "default"}
        t_val = n_grp >= min_req and len(non_default_ctxs) >= 1 and not drifted
        mean_residual = round(sum(residuals) / n_grp, 4)
        bias_dir = "optimism_bias" if mean_residual > 0.10 else ("pessimism_bias" if mean_residual < -0.10 else "calibrated")
        shrink_w = round(n_grp / (n_grp + 4.0), 4)
        small_damped = n_grp < 3
        recal_pred = round(max(0.0, min(1.0, avg_pred - (shrink_w * mean_residual))), 4)
        res_var = sum((r - mean_residual) ** 2 for r in residuals) / (n_grp - 1) if n_grp >= 2 else None
        res_se = round(math.sqrt(res_var / n_grp), 4) if res_var is not None else None
        drift_flag = drifted or abs(mean_residual) > 0.15
        ranked.append({
            "method_id": mid,
            "sample_size": n_grp,
            "predicted_score": round(avg_pred, 4),
            "recalibrated_predicted_score": recal_pred,
            "actual_score": round(avg_act, 4),
            "calibration_gap": round(abs(avg_pred - avg_act), 4),
            "prediction_residual": mean_residual,
            "signed_bias": mean_residual,
            "bias_direction": bias_dir,
            "shrinkage_weight": shrink_w,
            "small_sample_damped": small_damped,
            "residual_std_error": res_se,
            "calibration_scope": "mean_signed_bias_only_not_full_probabilistic",
            "recalibration_applied": bias_dir != "calibrated",
            "decision_drift_detected": drift_flag,
            "recent_error": round(avg_err, 4),
            "drift_status": "DEGRADED" if drifted else ("CAUTIOUS_LOW_N" if n_grp < min_req else "ACTIVE"),
            "transfer_validated": t_val,
            "negative_transfer_detected": False,
            "downgraded_or_retired": drifted,
            "score": round(avg_act - 0.5 * avg_err - (0.3 if drifted else 0.0) - (0.15 if n_grp < min_req else 0.0), 4),
        })

    if not ranked:
        return _emit({
            "valid": True, "read_only": True, "method_id": "conservative_baseline",
            "task_category": args.task_category or "general", "predicted_score": 0.5,
            "drift_status": "FALLBACK_ALL_BLOCKED", "transfer_validated": False,
            "negative_transfer_detected": True, "blocked_methods": blocked,
        }, 0)

    ranked.sort(key=lambda x: (-x["score"], x["recent_error"], x["method_id"]))
    best = dict(ranked[0])
    best["valid"] = True
    best["read_only"] = True
    best["task_category"] = args.task_category or "general"
    best["blocked_methods"] = blocked
    best["alternatives_evaluated"] = len(ranked)
    return _emit(best, 0)


def _run_govern_spec(
    raw_spec: str,
    label: str,
    mod_name: str,
    fn_name: str,
    *,
    force_register: bool = False,
) -> int:
    import importlib

    _sc_dir = scripts_dir_str()
    if _sc_dir not in sys.path:
        sys.path.insert(0, _sc_dir)
    from apex_common import any_secret_text

    try:
        spec = _loads_strict(raw_spec, f"{label} JSON")
    except ValueError as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": f"{label} spec must be a JSON object"}, 1)
    if any_secret_text(spec):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)
    if force_register:
        spec = {**spec, "action": "register"}
    fn = getattr(importlib.import_module(mod_name), fn_name)
    try:
        res = fn(spec)
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def cmd_model_trust(args: argparse.Namespace) -> int:
    """V14 Part III Predictive Model Promotion & Isolation Governance Gate."""
    return _run_govern_spec(args.spec, "model-trust", "v14", "run_prediction_engine", force_register=True)


def cmd_meta_science_govern(args: argparse.Namespace) -> int:
    """V15 Part III Meta-Scientific Governance Auditor (no self-permissions or unverified promotion)."""
    return _run_govern_spec(args.spec, "meta-science-govern", "v15", "run_meta_scientific_audit")


def cmd_meta_decision_govern(args: argparse.Namespace) -> int:
    """V16 Part XI Meta-Decision Governor Auditor (no self-permissions or unverified promotion)."""
    return _run_govern_spec(args.spec, "meta-decision-govern", "v16", "run_meta_decision_audit")


def cmd_meta_assurance_govern(args: argparse.Namespace) -> int:
    """V17 Domain 7 Meta-Governor Assurance Consistency Auditor."""
    return _run_govern_spec(args.spec, "meta-assurance-govern", "v17", "run_meta_assurance_audit")
