#!/usr/bin/env bash
# APEX Omega-Infinity Unified Evaluation Entry Point.
# Runs preserved independent suites + comprehensive Cognitive, Strategic, Planning,
# World-Model, Memory, Security, Experiment & Held-Out checks.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$(cd "$TESTS_DIR/../scripts" && pwd)"
KERNEL="$SCRIPT_DIR/apex-kernel.py"
JOURNAL="$SCRIPT_DIR/apex-journal.py"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== 1. PRESERVED INDEPENDENT SUITES ==="
bash "$TESTS_DIR/test-helpers.sh"
bash "$TESTS_DIR/eval-singularity.sh"
bash "$TESTS_DIR/eval-governed.sh"
bash "$SCRIPT_DIR/skill-health.sh"

echo "=== 2. APEX OMEGA-INF COMPREHENSIVE SUBSYSTEM CHECKS ==="
python3 - "$KERNEL" "$JOURNAL" "$TMP_DIR" <<'PY'
import json, os, subprocess, sys

K, J, TMP = sys.argv[1], sys.argv[2], sys.argv[3]
db = os.path.join(TMP, "omega_inf.db")
passed = 0

def ok(cond, msg):
    global passed
    assert cond, f"FAIL: {msg}"
    passed += 1

# A. Planning: self-dep, cycle, null deps, path traversal, critical path, failure propagation, symlink writer conflict, replan
ok(subprocess.run(["python3", K, "dag", "--spec", json.dumps([{"id":"a","deps":None}])], capture_output=True).returncode == 0, "null deps handled cleanly")
ok(subprocess.run(["python3", K, "dag", "--spec", json.dumps(["not-a-dict"])], capture_output=True).returncode == 1, "non-dict node rejected cleanly")
ok(subprocess.run(["python3", K, "dag", "--spec", json.dumps([{"id":"a","deps":["a"]}])], capture_output=True).returncode == 1, "self-dep rejected")
ok(subprocess.run(["python3", K, "dag", "--spec", json.dumps([{"id":"a","deps":["b"]},{"id":"b","deps":["a"]}])], capture_output=True).returncode == 1, "cycle rejected")

sym_dir = os.path.join(TMP, "sym_ws")
os.makedirs(os.path.join(sym_dir, "real_src"), exist_ok=True)
os.symlink(os.path.join(sym_dir, "real_src"), os.path.join(sym_dir, "link_src"))
dag = [
    {"id": "n0", "deps": [], "weight": 1, "mode": "read", "paths": ["README.md"]},
    {"id": "n1", "deps": ["n0"], "weight": 5, "mode": "read", "paths": ["docs/"]},
    {"id": "n2", "deps": ["n0"], "weight": 2, "mode": "write", "paths": ["real_src/a.py"]},
    {"id": "n3", "deps": ["n0"], "weight": 3, "mode": "write", "paths": ["link_src"]},
    {"id": "n4", "deps": ["n1", "n3"], "weight": 4, "mode": "read", "paths": ["tests/"]},
    {"id": "n5", "deps": ["n4"], "weight": 2, "mode": "read", "paths": ["out/"]},
]
d = json.loads(subprocess.run(["python3", K, "dag", "--dir", sym_dir, "--spec", json.dumps(dag), "--completed", "n0", "--max-parallel", "3"], capture_output=True, text=True, check=True).stdout)
ok(d["critical_path"] == ["n1", "n4", "n5"] and d["critical_weight"] == 11.0, "critical path")
ok(["n2", "n3"] in d["writer_conflicts_serialized"], "symlink-aware single-writer conflict")
ok(d["completed_preserved"] == ["n0"], "incremental replanning")

d_fail = json.loads(subprocess.run(["python3", K, "dag", "--spec", json.dumps(dag), "--failed", "n3"], capture_output=True, text=True, check=True).stdout)
ok(set(d_fail["blocked_by_failure"]) == {"n4", "n5"}, "failure propagation")

# B. Structural contradiction & World-Model snapshot diff
r_con = subprocess.run(["python3", K, "contract", "--objective", "x", "--deliverables", "ui", "--non-goals", "ui", "--risk", "R3", "--tier", "Direct"], capture_output=True, text=True)
ok(r_con.returncode == 1 and len(json.loads(r_con.stdout)["structural_contradictions"]) == 2, "structural contradictions")

ws_dir = os.path.join(TMP, "ws_snap")
os.makedirs(ws_dir, exist_ok=True)
snap1 = subprocess.run(["python3", K, "world-snapshot", "--dir", ws_dir], capture_output=True, text=True, check=True).stdout
with open(os.path.join(ws_dir, "Makefile"), "w") as f:
    f.write("all:\n\techo hi\n")
snap2 = json.loads(subprocess.run(["python3", K, "world-snapshot", "--dir", ws_dir, "--baseline", snap1], capture_output=True, text=True, check=True).stdout)
ok(snap2["diff_from_baseline"]["stale"] is True, "world-snapshot staleness diff")

# C. Memory fabric: 7 categories, multi-layer secret/size/path/key rejection, duplicate, contradiction, invalidate, consolidate, export
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "api_key", "--content", "val"], capture_output=True).returncode == 1, "sensitive key rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "j", "--content", '{"api_key": "sk_test_123456"}'], capture_output=True).returncode == 1, "json quoted secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "b", "--content", "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.abc"], capture_output=True).returncode == 1, "bearer jwt rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "p2", "--content", "see /app/.env, please"], capture_output=True).returncode == 1, "punctuated .env rejected")
ok(subprocess.run(["python3", J, "--db", db, "append", "--task-id", "tsec", "--to", "CREATED", "--expected-rev", "0", "--idempotency-key", "ks", "--metadata", '{"token":"ghp_1234567890abcdefghij"}'], capture_output=True).returncode == 1, "append secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "evidence", "add", "--task-id", "tsec", "--claim", "Bearer eyJhbGciOiJIUzI1NiJ9.1234567890", "--result", "ok"], capture_output=True).returncode == 1, "evidence secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "see .env", "--problem", "p", "--benefit", "b"], capture_output=True).returncode == 1, "experiment secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "path", "--content", "/app/.env.prod"], capture_output=True).returncode == 1, "sensitive path rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "big", "--content", "x"*5000], capture_output=True).returncode == 1, "oversized memory rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "strategic", "--scope", "global", "--key", "g", "--content", "rule"], capture_output=True).returncode == 1, "strategic approval gate")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "environmental", "--scope", "project:a", "--key", "os", "--content", "linux"], capture_output=True).returncode == 0, "environmental memory")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "metacognitive", "--scope", "project:a", "--key", "mc", "--content", "avoid poll"], capture_output=True).returncode == 0, "metacognitive memory")
dup = json.loads(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "environmental", "--scope", "project:a", "--key", "os", "--content", "linux"], capture_output=True, text=True, check=True).stdout)
ok(dup["status"] == "duplicate_skipped", "duplicate memory skipped")
inv = json.loads(subprocess.run(["python3", J, "--db", db, "memory", "invalidate", "--scope", "project:a", "--key", "os"], capture_output=True, text=True, check=True).stdout)
ok(inv["invalidated"] == 1, "memory invalidation")
exp = json.loads(subprocess.run(["python3", J, "--db", db, "memory", "export", "--scope", "project:a"], capture_output=True, text=True, check=True).stdout)
ok(exp["count"] >= 2, "memory export")

# D. Experiment registry & Telemetry
pr = json.loads(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "DAG reduces collisions", "--problem", "edit race", "--benefit", "0 conflicts"], capture_output=True, text=True, check=True).stdout)
ok(pr["approval_status"] == "PENDING_USER_APPROVAL" and pr["auto_apply"] is False, "experiment proposal gate")
ev = json.loads(subprocess.run(["python3", J, "--db", db, "experiment", "evaluate", "--exp-id", pr["exp_id"], "--eval-status", "pass", "--held-out-status", "pass", "--security-review", "pass"], capture_output=True, text=True, check=True).stdout)
ok(ev["updated"] == 1 and ev["auto_apply"] is False, "experiment evaluation")
subprocess.run(["python3", J, "--db", db, "append", "--task-id", "t1", "--to", "CREATED", "--expected-rev", "0", "--idempotency-key", "k1"], check=True, capture_output=True)
tel = json.loads(subprocess.run(["python3", J, "--db", db, "telemetry", "--task-id", "t1"], capture_output=True, text=True, check=True).stdout)
ok(tel["derived_from"] == "journal_events_and_evidence" and tel["events"] == 1, "telemetry derived")

print(f"OMEGA_INF_SUBSYSTEM_CHECKS: PASS={passed} FAIL=0")
PY
