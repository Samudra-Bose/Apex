#!/usr/bin/env bash
# APEX INFINITY Cognitive OS Evaluation Lab: preserves all historical suites and
# verifies Dual-Speed Meta-Controller, Attention, Causal/VOI, BeliefRecord, Blackboard,
# FTS5 lifecycle/escaping, Shadow ML + adversarial fixes.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$(cd "$TESTS_DIR/../scripts" && pwd)"
KERNEL="$SCRIPT_DIR/apex-kernel.py"
JOURNAL="$SCRIPT_DIR/apex-journal.py"
ML="$SCRIPT_DIR/apex-ml.py"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== 1. PRESERVED BASELINE SUITES (APEX OMEGA-INF) ==="
bash "$TESTS_DIR/eval-omega-inf.sh"

echo "=== 2. APEX INFINITY COGNITIVE OS & ADVERSARIAL CHECKS ==="
python3 - "$KERNEL" "$JOURNAL" "$ML" "$TMP_DIR" <<'PY'
import json, os, sqlite3, subprocess, sys

K, J, ML, TMP = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
db = os.path.join(TMP, "cos.db")
passed = 0

def ok(cond, msg):
    global passed
    assert cond, f"FAIL: {msg}"
    passed += 1

# 1. Cognition + invalid --claims guard
claims = [
    {"id": "c1", "status": "Supported", "provenance": "doc:react#v19"},
    {"id": "c2", "status": "Supported", "provenance": "doc:react#v19"},
    {"id": "c3", "status": "Contested", "provenance": "issue:12"},
]
cog = json.loads(subprocess.run(["python3", K, "cognition", "--risk", "R3", "--claims", json.dumps(claims)], capture_output=True, text=True, check=True).stdout)
ok(cog["recommended_depth"] == "ADVERSARIAL" and len(cog["claims_analysis"]["non_independent_clusters"]) == 1, "cognition")
ok(subprocess.run(["python3", K, "cognition", "--claims", '{"not":"list"}'], capture_output=True).returncode == 1, "invalid claims rejected")

# 2. Dual-Speed Meta-Controller (all 9 modes reachable), CPG, MPC-Step, Attention, Causal & VOI
mr_fast = json.loads(subprocess.run(["python3", K, "meta-route", "--risk", "R1", "--reversible"], capture_output=True, text=True, check=True).stdout)
mr_slow = json.loads(subprocess.run(["python3", K, "meta-route", "--risk", "R3"], capture_output=True, text=True, check=True).stdout)
ok(mr_fast["loop"] == "FAST_LOOP" and mr_fast["control_mode"] == "REACTIVE" and mr_slow["loop"] == "SLOW_LOOP" and mr_slow["control_mode"] == "ADVERSARIAL", "dual-speed + 9-mode meta-route")
seen_modes = {
    json.loads(subprocess.run(["python3", K, "meta-route", *flags], capture_output=True, text=True, check=True).stdout)["control_mode"]
    for flags in (
        ["--reversible"],
        ["--reversible", "--analytical"],
        ["--risk", "R2"],
        ["--uncertainty-high"],
        ["--risk", "R3"],
        ["--multi-subsystem"],
        ["--predictive"],
        ["--unexpected-failure"],
        ["--reflective"],
    )
}
ok(len(seen_modes) == 9, f"all 9 meta-route modes reachable (got {len(seen_modes)})")

cpg = json.loads(subprocess.run(["python3", K, "cpg", "--mode", "DELIBERATIVE"], capture_output=True, text=True, check=True).stdout)
ok(cpg["stage_count"] == 15 and cpg["supports_branches_and_recovery"] is True, "typed 15-stage CPG")

mpc_bad = subprocess.run(["python3", K, "mpc-step", "--action", "  ", "--scope", "src/", "--timeout-s", "0", "--postcondition", "tests pass", "--compensation", "git checkout", "--preconditions-met", "--authorized"], capture_output=True, text=True)
ok(mpc_bad.returncode == 1 and "action" in json.loads(mpc_bad.stdout)["missing"] and "positive_timeout_s" in json.loads(mpc_bad.stdout)["missing"], "mpc-step validates blank action & timeout")
mpc_ok = json.loads(subprocess.run(["python3", K, "mpc-step", "--action", "edit", "--scope", "src/", "--postcondition", "tests pass", "--compensation", "git checkout", "--preconditions-met", "--authorized"], capture_output=True, text=True, check=True).stdout)
ok(mpc_ok["eligible"] is True, "mpc-step authorized")

att = json.loads(subprocess.run(["python3", K, "attention", "--items", json.dumps([{"id":"a","relevance":0.9,"impact":0.8},{"id":"b","relevance":0.1},{"id":"c","conflicting":True}])], capture_output=True, text=True, check=True).stdout)
ok(len(att["buckets"]["RELEVANT_CONTEXT"]) == 1 and len(att["buckets"]["IRRELEVANT_INFORMATION"]) == 1 and len(att["buckets"]["CONFLICTING_INFORMATION"]) == 1, "attention buckets")

ca_bad = subprocess.run(["python3", K, "causal", "--cause", "deploy", "--effect", "spike", "--level", "SUPPORTED_CAUSAL_RELATIONSHIP", "--confounders", json.dumps([{"name":"traffic","controlled":False}])], capture_output=True, text=True)
ok(ca_bad.returncode == 1 and json.loads(ca_bad.stdout)["causal_claim_valid"] is False, "causal uncontrolled confounder blocked")
ca_ok = json.loads(subprocess.run(["python3", K, "causal", "--cause", "patch", "--effect", "fix", "--level", "EXPERIMENTALLY_TESTED_RELATIONSHIP"], capture_output=True, text=True, check=True).stdout)
ok(ca_ok["causal_claim_valid"] is True, "causal experimental valid")

voi_stop = json.loads(subprocess.run(["python3", K, "voi", "--unknown", "u", "--criteria-supported"], capture_output=True, text=True, check=True).stdout)
ok(voi_stop["decision"] == "STOP_CRITERIA_SUPPORTED", "voi stop rule")

# 3. Strategic Decision Science: Pareto + Minimax Regret
opts = [
    {"name": "unsafe", "constraints_ok": False, "scenarios": {"s1": 100, "s2": 100}},
    {"name": "balanced", "constraints_ok": True, "value": 9, "cost": 2, "risk": 2, "reversibility": 9, "scenarios": {"s1": 80, "s2": 75}},
    {"name": "brittle", "constraints_ok": True, "value": 8, "cost": 5, "risk": 6, "reversibility": 3, "scenarios": {"s1": 95, "s2": 20}},
]
strat = json.loads(subprocess.run(["python3", K, "strategy", "--options", json.dumps(opts)], capture_output=True, text=True, check=True).stdout)
ok(strat["RECOMMENDATION"] == "balanced" and strat["most_robust_under_wrong_assumptions"] == "balanced" and strat["rejected_hard_constraints"][0]["name"] == "unsafe", "strategy + robustness")

# 4. FTS5 punctuation safety, prune FTS sync, empty memory-type rejection, secret hardening
subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "procedural", "--scope", "project:a", "--key", "k1", "--content", "run apex-kernel.py test"], check=True, capture_output=True)
fts_punc = json.loads(subprocess.run(["python3", J, "--db", db, "memory", "query", "--scope", "project:a", "--fts", "apex-kernel.py"], capture_output=True, text=True, check=True).stdout)
ok(fts_punc["count"] == 1, "FTS5 punctuation safe")

subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "working", "--scope", "project:a", "--key", "w1", "--content", "ephemeral token"], check=True, capture_output=True)
subprocess.run(["python3", J, "--db", db, "memory", "prune"], check=True, capture_output=True)
c = sqlite3.connect(db)
fts_cnt = c.execute("SELECT COUNT(*) FROM memory_fts").fetchone()[0]
mem_cnt = c.execute("SELECT COUNT(*) FROM memory").fetchone()[0]
c.close()
ok(fts_cnt == mem_cnt, "memory prune syncs memory_fts")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "", "--scope", "project:a", "--key", "x", "--content", "y"], capture_output=True).returncode == 1, "empty memory_type rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "sk-1234567890abcdef1234", "--content", "y"], capture_output=True).returncode == 1, "secret key string rejected")
ok(subprocess.run(["python3", J, "--db", db, "append", "--task-id", "t1", "--to", "CREATED", "--expected-rev", "0", "--idempotency-key", "k1", "--actor", "Bearer eyJhbGciOiJIUzI1NiJ9.1234567890"], capture_output=True).returncode == 1, "append actor secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "belief", "upsert", "--belief-id", "sk-1234567890abcdef1234", "--scope", "project:a", "--claim", "c"], capture_output=True).returncode == 1, "belief_id secret rejected")
ok(subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "semantic", "--scope", "project:a", "--key", "g", "--content", "github_pat_1234567890abcdefghijkl"], capture_output=True).returncode == 1, "github_pat rejected")

# 5. BeliefRecord, Blackboard, Consolidate Episodes, Self-Model & KG
b = json.loads(subprocess.run(["python3", J, "--db", db, "belief", "upsert", "--scope", "project:a", "--claim", "API uses v2", "--status", "VERIFIED", "--contradicting", "404 on v2", "--provenances", "doc1,doc1"], capture_output=True, text=True, check=True).stdout)
ok(b["effective_status"] == "CONTESTED" and b["independent_sources"] == 1, "belief contested + independent sources")

bb = json.loads(subprocess.run(["python3", J, "--db", db, "blackboard", "post", "--task-id", "t_cos", "--entry-type", "finding", "--author", "repo-architect", "--content", "clean boundary"], capture_output=True, text=True, check=True).stdout)
ok(bb["status"] == "posted", "blackboard post")
ok(json.loads(subprocess.run(["python3", J, "--db", db, "blackboard", "read", "--task-id", "t_cos"], capture_output=True, text=True, check=True).stdout)["count"] == 1, "blackboard read")

subprocess.run(["python3", J, "--db", db, "memory", "put", "--memory-type", "episodic", "--scope", "project:a", "--key", "ep1", "--content", "pytest passes", "--confidence", "verified"], check=True, capture_output=True)
ce = json.loads(subprocess.run(["python3", J, "--db", db, "consolidate-episodes", "--scope", "project:a"], capture_output=True, text=True, check=True).stdout)
ok(ce["consolidated_to_semantic"] == 1, "episodic consolidation")

kg = json.loads(subprocess.run(["python3", J, "--db", db, "kg", "put", "--scope", "project:a", "--subject", "A", "--predicate", "uses", "--object", "B"], capture_output=True, text=True, check=True).stdout)
ok(kg["status"] == "edge_stored", "KG stored")

# 6. ML L0 fallback (even --min-samples 0), UCB1+Bayesian L2, L4 evaluate, cluster-failures, secret hardening
ok(json.loads(subprocess.run(["python3", ML, "--db", db, "recommend", "--category", "bugfix", "--min-samples", "0"], capture_output=True, text=True, check=True).stdout)["maturity_level"] == "L0_DETERMINISTIC_FALLBACK", "ML min-samples 0 safe")
ok(subprocess.run(["python3", ML, "--db", db, "record", "--category", "sk-1234567890abcdef1234", "--strategy", "s"], capture_output=True).returncode == 1, "ML raw token rejected")
ok(subprocess.run(["python3", ML, "--db", db, "record", "--category", "cat", "--strategy", "id_ed25519"], capture_output=True).returncode == 1, "ML id_ed25519 rejected")

for _ in range(6):
    subprocess.run(["python3", ML, "--db", db, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "surgical_patch", "--verify-passed", "--accepted", "--split", "train"], check=True, capture_output=True)
for _ in range(4):
    subprocess.run(["python3", ML, "--db", db, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "broad_rewrite", "--failure-type", "regression", "--split", "train"], check=True, capture_output=True)
for _ in range(3):
    subprocess.run(["python3", ML, "--db", db, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "surgical_patch", "--verify-passed", "--accepted", "--split", "held_out"], check=True, capture_output=True)
for _ in range(2):
    subprocess.run(["python3", ML, "--db", db, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "broad_rewrite", "--failure-type", "regression", "--split", "held_out"], check=True, capture_output=True)

rec = json.loads(subprocess.run(["python3", ML, "--db", db, "recommend", "--category", "bugfix", "--complexity", "FOCUSED"], capture_output=True, text=True, check=True).stdout)
ok(rec["recommended_strategy"] == "surgical_patch" and rec["auto_promote"] is False, "ML L2 UCB1+Bayesian")
ev = json.loads(subprocess.run(["python3", ML, "--db", db, "evaluate", "--category", "bugfix", "--complexity", "FOCUSED"], capture_output=True, text=True, check=True).stdout)
ok(ev["promotion_eligible"] is True and ev["drift_alert"] is False and ev["shadow_mode"] is True, "ML L4 matched evaluate")
# Skewed held-out distribution must trigger drift_alert and block promotion_eligible
db_drift = os.path.join(TMP, "drift.db")
for _ in range(5):
    subprocess.run(["python3", ML, "--db", db_drift, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "broad_rewrite", "--split", "train"], check=True, capture_output=True)
for _ in range(3):
    subprocess.run(["python3", ML, "--db", db_drift, "record", "--category", "bugfix", "--complexity", "FOCUSED", "--strategy", "surgical_patch", "--verify-passed", "--accepted", "--split", "held_out"], check=True, capture_output=True)
ev_d = json.loads(subprocess.run(["python3", ML, "--db", db_drift, "evaluate", "--category", "bugfix", "--complexity", "FOCUSED"], capture_output=True, text=True, check=True).stdout)
ok(ev_d["drift_alert"] is True and ev_d["promotion_eligible"] is False, "ML L4 drift detector catches skew")
cf = json.loads(subprocess.run(["python3", ML, "--db", db, "cluster-failures"], capture_output=True, text=True, check=True).stdout)
ok(cf["total_clusters"] == 1 and cf["clusters"][0]["failure_type"] == "regression", "ML cluster-failures")

sm = json.loads(subprocess.run(["python3", J, "--db", db, "self-model"], capture_output=True, text=True, check=True).stdout)
ok(sm["evidence_based_self_model"] is True and len(sm["observed_failure_modes"]) == 1, "self-model")

# 7. Predictive World Model Forecast Feedback Loop & Unified Event Types
fc = json.loads(subprocess.run(["python3", J, "--db", db, "forecast", "record", "--scope", "project:a", "--target", "duration_ms", "--predicted", "100"], capture_output=True, text=True, check=True).stdout)
fc_res = json.loads(subprocess.run(["python3", J, "--db", db, "forecast", "resolve", "--forecast-id", fc["forecast_id"], "--actual", "180", "--threshold", "50"], capture_output=True, text=True, check=True).stdout)
ok(fc_res["abs_error"] == 80.0 and fc_res["discrepancy_detected"] is True, "forecast discrepancy feedback")
fc_sum = json.loads(subprocess.run(["python3", J, "--db", db, "forecast", "summary", "--scope", "project:a"], capture_output=True, text=True, check=True).stdout)
ok(fc_sum["resolved_forecasts"] == 1 and fc_sum["discrepancies_flagged"] == 1, "forecast summary")
ok(subprocess.run(["python3", J, "--db", db, "forecast", "record", "--predicted", "nan"], capture_output=True).returncode == 1, "forecast nan rejected")
ok(subprocess.run(["python3", J, "--db", db, "append", "--task-id", "t_ev", "--event-type", "INTENT_COMPILED", "--to", "CREATED", "--expected-rev", "0", "--idempotency-key", "ev1"], capture_output=True).returncode == 0, "unified event type")

print(f"INFINITY_COS_CHECKS: PASS={passed} FAIL=0")
PY
