"""Unified Logical Memory Interface & Store Adapters for APEX INFINITY Ω.

Preserves physical store ownership across learning.db, journal.db, and v8_eval.db.
Read-only queries NEVER create missing database files. Backups use sqlite3's
online backup API with 0700/0600 permissions.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from apex_common import (  # noqa: E402
    PATH_LEAK_RE,
    any_secret_text,
    closing_conn,
    connect_ro,
    ensure_private_dir,
    ensure_private_file,
    has_sensitive_os_path_or_secret,
    loads_strict_json,
)

LEARN_PY = SCRIPTS_DIR / "apex-learn.py"
JOURNAL_PY = SCRIPTS_DIR / "apex-journal.py"
EVAL_PY = SCRIPTS_DIR / "apex-eval.py"

_TABLE_COUNT_SQL: Dict[str, str] = {
    "apex_store_meta": 'SELECT COUNT(*) FROM "apex_store_meta"',
    "assurance_events_v17": 'SELECT COUNT(*) FROM "assurance_events_v17"',
    "autonomy_envelopes": 'SELECT COUNT(*) FROM "autonomy_envelopes"',
    "belief_history": 'SELECT COUNT(*) FROM "belief_history"',
    "beliefs": 'SELECT COUNT(*) FROM "beliefs"',
    "bitemporal_facts": 'SELECT COUNT(*) FROM "bitemporal_facts"',
    "blackboard": 'SELECT COUNT(*) FROM "blackboard"',
    "calibration_samples": 'SELECT COUNT(*) FROM "calibration_samples"',
    "capabilities": 'SELECT COUNT(*) FROM "capabilities"',
    "clof_policy_evaluations": 'SELECT COUNT(*) FROM "clof_policy_evaluations"',
    "clof_skill_templates": 'SELECT COUNT(*) FROM "clof_skill_templates"',
    "clof_traces": 'SELECT COUNT(*) FROM "clof_traces"',
    "cognitive_policy_stats": 'SELECT COUNT(*) FROM "cognitive_policy_stats"',
    "cognitive_program_stats": 'SELECT COUNT(*) FROM "cognitive_program_stats"',
    "cpg_checkpoints": 'SELECT COUNT(*) FROM "cpg_checkpoints"',
    "cpg_node_states": 'SELECT COUNT(*) FROM "cpg_node_states"',
    "cpg_snapshots": 'SELECT COUNT(*) FROM "cpg_snapshots"',
    "decision_envelopes": 'SELECT COUNT(*) FROM "decision_envelopes"',
    "decision_ledger": 'SELECT COUNT(*) FROM "decision_ledger"',
    "decision_monitoring_v16": 'SELECT COUNT(*) FROM "decision_monitoring_v16"',
    "decision_patterns": 'SELECT COUNT(*) FROM "decision_patterns"',
    "decision_records_v16": 'SELECT COUNT(*) FROM "decision_records_v16"',
    "events": 'SELECT COUNT(*) FROM "events"',
    "evidence": 'SELECT COUNT(*) FROM "evidence"',
    "execution_traces": 'SELECT COUNT(*) FROM "execution_traces"',
    "experiments": 'SELECT COUNT(*) FROM "experiments"',
    "experiments_v10": 'SELECT COUNT(*) FROM "experiments_v10"',
    "failure_records": 'SELECT COUNT(*) FROM "failure_records"',
    "forecasts": 'SELECT COUNT(*) FROM "forecasts"',
    "invocation_experiences": 'SELECT COUNT(*) FROM "invocation_experiences"',
    "kg_edges": 'SELECT COUNT(*) FROM "kg_edges"',
    "knowledge_artifacts": 'SELECT COUNT(*) FROM "knowledge_artifacts"',
    "knowledge_records": 'SELECT COUNT(*) FROM "knowledge_records"',
    "knowledge_relations": 'SELECT COUNT(*) FROM "knowledge_relations"',
    "learning_assurance_v17": 'SELECT COUNT(*) FROM "learning_assurance_v17"',
    "learning_effectiveness": 'SELECT COUNT(*) FROM "learning_effectiveness"',
    "learning_outcomes": 'SELECT COUNT(*) FROM "learning_outcomes"',
    "learning_provenance": 'SELECT COUNT(*) FROM "learning_provenance"',
    "learnings": 'SELECT COUNT(*) FROM "learnings"',
    "leases": 'SELECT COUNT(*) FROM "leases"',
    "memory": 'SELECT COUNT(*) FROM "memory"',
    "org_attributions": 'SELECT COUNT(*) FROM "org_attributions"',
    "org_templates": 'SELECT COUNT(*) FROM "org_templates"',
    "playbook_edges": 'SELECT COUNT(*) FROM "playbook_edges"',
    "playbook_meta_v11": 'SELECT COUNT(*) FROM "playbook_meta_v11"',
    "playbook_meta_v12": 'SELECT COUNT(*) FROM "playbook_meta_v12"',
    "playbooks": 'SELECT COUNT(*) FROM "playbooks"',
    "policies": 'SELECT COUNT(*) FROM "policies"',
    "policy_evaluations": 'SELECT COUNT(*) FROM "policy_evaluations"',
    "prediction_records": 'SELECT COUNT(*) FROM "prediction_records"',
    "predictive_method_stats": 'SELECT COUNT(*) FROM "predictive_method_stats"',
    "predictive_models": 'SELECT COUNT(*) FROM "predictive_models"',
    "step_attributions": 'SELECT COUNT(*) FROM "step_attributions"',
    "task_projections": 'SELECT COUNT(*) FROM "task_projections"',
    "temporal_states": 'SELECT COUNT(*) FROM "temporal_states"',
    "v22_schema_migrations": 'SELECT COUNT(*) FROM "v22_schema_migrations"',
}
_ALLOWED_TABLES: frozenset[str] = frozenset(_TABLE_COUNT_SQL.keys())


def count_table_rows(conn: sqlite3.Connection, table: str) -> int:
    """Count rows for a strictly allowlisted SQLite table using static SQL templates."""
    if not isinstance(table, str) or table not in _ALLOWED_TABLES:
        raise ValueError(f"disallowed_table:{table!r}")
    return int(conn.execute(_TABLE_COUNT_SQL[table]).fetchone()[0])


def run_json(cmd: List[str]) -> Dict[str, Any]:
    """Execute a subprocess command and decode its JSON stdout payload safely."""
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    out = proc.stdout.strip()
    if not out:
        return {"valid": False, "returncode": proc.returncode, "stderr": proc.stderr.strip()}
    try:
        return loads_strict_json(out, label="subprocess JSON")
    except ValueError:
        return {"valid": False, "returncode": proc.returncode, "raw": out[:500]}


class UnifiedMemoryRouter:
    """Single logical memory API routing to owned physical SQLite stores."""

    def __init__(
        self,
        learn_db: str | Path,
        journal_db: str | Path,
        eval_db: Optional[str | Path] = None,
        *,
        read_only: bool = False,
    ) -> None:
        self.learn_db = Path(learn_db)
        self.journal_db = Path(journal_db)
        self.eval_db = Path(eval_db) if eval_db else None
        self.read_only = bool(read_only)

    def _store_path(self, store: str) -> Optional[Path]:
        return {"learning": self.learn_db, "journal": self.journal_db, "eval": self.eval_db}.get(store)

    def record_experience(self, spec: Dict[str, Any]) -> Dict[str, Any]:
        if self.read_only:
            return {"valid": False, "error": "memory_router_read_only", "is_authorization_grant": False}
        if not isinstance(spec, dict) or has_sensitive_os_path_or_secret(spec):
            return {"valid": False, "error": "secret_or_sensitive_path_rejected", "is_authorization_grant": False}
        return run_json(
            [
                sys.executable,
                "-B",
                str(LEARN_PY),
                "--db",
                str(self.learn_db),
                "-c",
                "experience",
                "record",
                "--spec",
                json.dumps(spec),
            ]
        )

    def query_experiences(self, category: Optional[str] = None) -> Dict[str, Any]:
        if not self.learn_db.exists():
            return {"valid": True, "read_only": True, "count": 0, "experiences": [], "missing_db": True}
        cmd = [sys.executable, "-B", str(LEARN_PY), "--db", str(self.learn_db), "-c", "experience", "query"]
        if category:
            cmd.extend(["--category", category])
        return run_json(cmd)

    def retrieve_lessons(self, query: str, limit: int = 5) -> Dict[str, Any]:
        if not self.learn_db.exists():
            return {"valid": True, "read_only": True, "results": [], "missing_db": True}
        return run_json(
            [
                sys.executable,
                "-B",
                str(LEARN_PY),
                "--db",
                str(self.learn_db),
                "-c",
                "retrieve",
                "--query",
                query,
                "--limit",
                str(limit),
            ]
        )

    def inspect_store_metadata(self, store: str = "learning") -> Dict[str, Any]:
        target = self._store_path(store)
        if target is None or not target.exists():
            return {"valid": True, "exists": False, "store": store}
        try:
            with closing_conn(connect_ro(target)) as conn:
                if conn is None:
                    return {"valid": True, "exists": False, "store": store}
                integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
                tables = [
                    r[0]
                    for r in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%' ORDER BY name"
                    ).fetchall()
                ]
                counts: Dict[str, Optional[int]] = {}
                non_allowlisted: List[str] = []
                for t in tables:
                    if t in _TABLE_COUNT_SQL:
                        counts[t] = count_table_rows(conn, t)
                    elif (
                        t
                        and len(t) <= 64
                        and t.isascii()
                        and (t[0].isalpha() or t[0] == "_")
                        and t.replace("_", "").isalnum()
                    ):
                        counts[t] = None
                        non_allowlisted.append(t)
                    else:
                        raise ValueError(f"unsupported table count lookup: {t}")
                return {
                    "valid": integrity == "ok",
                    "integrity": integrity,
                    "exists": True,
                    "store": store,
                    "tables": counts,
                    "non_allowlisted_tables": non_allowlisted,
                }
        except sqlite3.DatabaseError as exc:
            return {"valid": False, "exists": True, "store": store, "error": f"corrupted_db:{exc}"}

    def backup_store(self, store: str, backup_dir: str | Path) -> Dict[str, Any]:
        if self.read_only:
            return {"valid": False, "error": "memory_router_read_only", "is_authorization_grant": False}
        target = self._store_path(store)
        if target is None or not target.exists():
            return {"valid": False, "error": f"store_missing:{store}"}
        out_dir = ensure_private_dir(backup_dir)
        dest = out_dir / target.name
        fd, tmp_name = tempfile.mkstemp(dir=str(out_dir), prefix=".bak-", suffix=".db")
        os.close(fd)
        tmp_path = Path(tmp_name)
        ensure_private_file(tmp_path)
        try:
            with closing_conn(connect_ro(target)) as src_conn:
                if src_conn is None:
                    if tmp_path.exists():
                        tmp_path.unlink()
                    return {"valid": False, "error": f"store_missing:{store}"}
                with closing_conn(sqlite3.connect(str(tmp_path), timeout=5.0)) as dst_conn:
                    assert dst_conn is not None
                    ensure_private_file(tmp_path)
                    src_conn.backup(dst_conn)
            for sc in (tmp_path, Path(f"{tmp_path}-wal"), Path(f"{tmp_path}-shm")):
                ensure_private_file(sc)
            os.replace(tmp_path, dest)
            for sc in (dest, Path(f"{dest}-wal"), Path(f"{dest}-shm")):
                ensure_private_file(sc)
        except sqlite3.DatabaseError as exc:
            if tmp_path.exists():
                tmp_path.unlink()
            return {"valid": False, "error": f"backup_failed:{exc}"}
        return {"valid": True, "store": store, "backup_path": str(dest)}

    def import_asos_telemetry_jsonl(self, jsonl_path: str | Path, dry_run: bool = True) -> Dict[str, Any]:
        src = Path(jsonl_path)
        if not src.is_file():
            return {"valid": False, "error": "telemetry_file_not_found"}
        records: List[Dict[str, Any]] = []
        malformed = 0
        seen_hashes: set[str] = set()
        for raw_line in src.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = loads_strict_json(line, label="telemetry")
                if not isinstance(obj, dict):
                    malformed += 1
                    continue
            except ValueError:
                malformed += 1
                continue
            tier = str(obj.get("tier", "T2"))[:16]
            retries = max(0, int(obj.get("retries", 0)))
            passed = bool(obj.get("passed", False))
            summary = f"Imported tier={tier} retries={retries}"
            if any_secret_text(obj) or has_sensitive_os_path_or_secret(obj) or PATH_LEAK_RE.search(json.dumps(obj)):
                malformed += 1
                continue
            digest = hashlib.sha256(f"{tier}|{retries}|{passed}|{obj.get('ts', '')}".encode("utf-8")).hexdigest()[:32]
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            records.append(
                {
                    "exp_id": f"asos_legacy_{digest}",
                    "objective_category": "procedural",
                    "source_domain": "asos_legacy_telemetry",
                    "task_type": tier,
                    "outcome": "success" if passed else "failure",
                    "reasoning_method": "asos_wave_dag",
                    "verification_status": "verified" if passed else "failed",
                    "evidence_provenance": "asos_jsonl_import",
                    "summary": summary,
                }
            )
        if dry_run:
            return {"valid": True, "dry_run": True, "candidate_records": len(records), "malformed_or_rejected": malformed}
        imported = 0
        duplicates = 0
        rejected = 0
        for spec in records:
            res = self.record_experience(spec)
            if res.get("valid"):
                imported += 1
            elif "duplicate_exp_id" in str(res.get("error", "")):
                duplicates += 1
            else:
                rejected += 1
        return {
            "valid": True,
            "dry_run": False,
            "imported": imported,
            "duplicates_skipped": duplicates,
            "rejected": rejected,
            "malformed_lines": malformed,
        }
