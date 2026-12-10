#!/usr/bin/env bash
# APEX INFINITY Sovereign Intelligence Evaluation Lab: preserves all historical suites
# and verifies Executive Portfolio, Multi-Engine Arbitration, 6-Perspective Tournament,
# Seeded Monte Carlo / Scenario Simulation, and Bounded 3-Level Metacognition.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$(cd "$TESTS_DIR/../scripts" && pwd)"
KERNEL="$SCRIPT_DIR/apex-kernel.py"
JOURNAL="$SCRIPT_DIR/apex-journal.py"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== 1. PRESERVED BASELINE SUITES (APEX INFINITY COS) ==="
bash "$TESTS_DIR/eval-infinity.sh"

echo "=== 2. SOVEREIGN INTELLIGENCE CHECKS ==="
python3 - "$KERNEL" "$JOURNAL" "$TMP_DIR" <<'PY'
import json, os, subprocess, sys

K, J, TMP = sys.argv[1], sys.argv[2], sys.argv[3]
db = os.path.join(TMP, "sovereign.db")
passed = 0

def ok(cond, msg):
    global passed
    assert cond, f"FAIL: {msg}"
    passed += 1

# 1. Executive Portfolio, Verification Budget Reserve, Divergence Interruption & Goal Gate
inits = [
    {"name": "invented_goal", "user_approved_goal": False, "importance": 10},
    {"name": "drifting_task", "active": True, "diverging": True},
    {"name": "high_value_fix", "active": True, "importance": 5, "urgency": 3, "benefit": 4, "risk": 1, "cost": 1},
    {"name": "low_prio", "active": False, "importance": 0.5, "urgency": 0, "benefit": 0.5, "risk": 2, "cost": 2},
]
ex = json.loads(subprocess.run(["python3", K, "executive", "--initiatives", json.dumps(inits), "--verify-reserve", "0.35"], capture_output=True, text=True, check=True).stdout)
ok(ex["budget_allocation"]["verification_reserved_ratio"] == 0.35, "verify budget reserved")
ok(ex["rejected"][0]["name"] == "invented_goal", "unapproved goal rejected")
ok("drifting_task" in ex["strategic_interruptions"], "divergence triggers strategic interruption")
ok(ex["portfolio"][0]["name"] == "high_value_fix" and ex["portfolio"][0]["portfolio_action"] == "ACCELERATE", "portfolio ranking")

# 2. Multi-Engine Arbitration (Symbolic overrides, divergence preserved)
arb_block = subprocess.run(["python3", K, "arbitrate", "--engines", json.dumps({"symbolic": {"constraints_ok": False, "reason": "auth_missing"}, "neural": {"recommendation": "deploy"}})], capture_output=True, text=True)
ok(arb_block.returncode == 1 and json.loads(arb_block.stdout)["arbitration_result"] == "BLOCKED_BY_SYMBOLIC_CONSTRAINTS", "symbolic blocks neural")
arb_div = json.loads(subprocess.run(["python3", K, "arbitrate", "--engines", json.dumps({"symbolic": {"constraints_ok": True, "recommendation": "A"}, "empirical": {"recommendation": "B"}})], capture_output=True, text=True, check=True).stdout)
ok(arb_div["arbitration_result"] == "UNRESOLVED_DISAGREEMENT_PRESERVED" and arb_div["artificial_consensus_forced"] is False, "divergence preserved")

# 3. 6-Perspective Adversarial Decision Tournament
cands = [
    {"name": "risky_hack", "red_team_fatal": True, "expected_value": 10},
    {"name": "clean_patch", "constraints_ok": True, "expected_value": 8, "worst_case": 6, "reversibility": 9, "critic_weaknesses": 0, "evidence_score": 2},
    {"name": "heavy_rewrite", "constraints_ok": True, "expected_value": 9, "worst_case": -2, "reversibility": 2, "critic_weaknesses": 3, "evidence_score": 0},
]
tn = json.loads(subprocess.run(["python3", K, "tournament", "--candidates", json.dumps(cands)], capture_output=True, text=True, check=True).stdout)
ok(tn["winner"] == "clean_patch" and len(tn["perspectives_applied"]) == 6, "tournament winner")
ok(any(r["name"] == "risky_hack" for r in tn["rejected_with_reasons"]), "red-team fatal rejected")

# 4. Seeded Monte Carlo & Qualitative Scenario Simulation
mc_spec = {"variables": [{"min": 10, "max": 30, "mode": 15}, {"min": 5, "max": 15}], "assumptions": ["independent stages"]}
sim_mc = json.loads(subprocess.run(["python3", K, "simulate", "--spec", json.dumps(mc_spec), "--trials", "100", "--seed", "7"], capture_output=True, text=True, check=True).stdout)
ok(sim_mc["mode"] == "seeded_monte_carlo" and sim_mc["p10_best_or_low"] <= sim_mc["p50_median"] <= sim_mc["p90_worst_or_high"], "seeded Monte Carlo percentiles")
sim_qual = json.loads(subprocess.run(["python3", K, "simulate", "--spec", json.dumps({"best_case": "clean"})], capture_output=True, text=True, check=True).stdout)
ok(sim_qual["mode"] == "qualitative_scenario_analysis", "qualitative scenario fallback")

# 5. 3-Level Read-Only Metacognition & Bounded Recursive Evolution
ro_db = os.path.join(TMP, "nonexistent_ro.db")
mc = json.loads(subprocess.run(["python3", J, "--db", ro_db, "metacog", "--level", "all"], capture_output=True, text=True, check=True).stdout)
ok(mc["schema_version"] == "7.0" and mc["db_exists"] is False and not os.path.exists(ro_db), "metacog read-only does not create missing DB")
ok("level1_task_reflection" in mc and "level2_strategy_reflection" in mc and "level3_architecture_reflection" in mc, "3-level metacog")
mc_t = json.loads(subprocess.run(["python3", J, "--db", ro_db, "metacog", "--level", "task"], capture_output=True, text=True, check=True).stdout)
ok("level1_task_reflection" in mc_t and "level2_strategy_reflection" not in mc_t, "metacog level filter")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "loop", "--problem", "p", "--benefit", "b", "--iteration", "4", "--max-iterations", "3"], capture_output=True).returncode == 1, "recursive loop cap enforced")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "loop", "--problem", "p", "--benefit", "b", "--iteration", "1", "--max-iterations", "3"], capture_output=True).returncode == 0, "valid iteration accepted")

# 6. Adversarial Regression & Boundary Validation Checks
ok(subprocess.run(["python3", K, "executive", "--initiatives", json.dumps([{"name": "x"}]), "--verify-reserve", "-0.5"], capture_output=True).returncode == 1, "executive rejects out-of-range verify-reserve")
ok(subprocess.run(["python3", K, "executive", "--initiatives", '[{"name":"x","user_approved_goal":NaN}]'], capture_output=True).returncode == 1, "executive rejects NaN JSON")
ok(subprocess.run(["python3", K, "executive", "--initiatives", '[{"name":"x","user_approved_goal":"false"}]'], capture_output=True).returncode == 1, "executive rejects string bool")
ok(subprocess.run(["python3", K, "arbitrate", "--engines", json.dumps({"symbolic": "bad"})], capture_output=True).returncode == 1, "arbitrate rejects non-dict engine")
arb_falsy = json.loads(subprocess.run(["python3", K, "arbitrate", "--engines", json.dumps({"symbolic": {"constraints_ok": True, "recommendation": 0}, "neural": {"recommendation": [1, 2]}})], capture_output=True, text=True, check=True).stdout)
ok(arb_falsy["arbitration_result"] == "UNRESOLVED_DISAGREEMENT_PRESERVED", "arbitrate compares falsy & structured recs")
tn_single = json.loads(subprocess.run(["python3", K, "tournament", "--candidates", json.dumps([{"name": "solo", "expected_value": 2}])], capture_output=True, text=True, check=True).stdout)
ok(len(tn_single["perspectives_applied"]) == 4 and "AlternativeStrategist" in tn_single["perspectives_not_applicable"], "tournament honors applicable perspectives")
tn_tie = json.loads(subprocess.run(["python3", K, "tournament", "--candidates", json.dumps([{"name": "a", "expected_value": 5}, {"name": "b", "expected_value": 5}])], capture_output=True, text=True, check=True).stdout)
ok(len(tn_tie["tied_winners"]) == 2 and tn_tie["rejected_with_reasons"][0]["reason"].startswith("tied_robust_score:"), "tournament reports ties accurately")
ok(subprocess.run(["python3", K, "tournament", "--candidates", '["not-a-dict"]'], capture_output=True).returncode == 1, "tournament rejects non-dict candidate")
ok(subprocess.run(["python3", K, "simulate", "--spec", json.dumps(mc_spec), "--trials", "0"], capture_output=True).returncode == 1, "simulate rejects zero trials with variables")
ok(subprocess.run(["python3", K, "simulate", "--spec", json.dumps({"variables": [{"min": 10, "max": 20, "mode": 25}]})], capture_output=True).returncode == 1, "simulate rejects out-of-bounds mode")
ok(subprocess.run(["python3", K, "simulate", "--spec", '{"variables":[{"min":1,"max":Infinity}]}'], capture_output=True).returncode == 1, "simulate rejects Infinity")
ok(subprocess.run(["python3", K, "strategy", "--options", '[{"name":"a","value":NaN}]'], capture_output=True).returncode == 1, "strategy rejects NaN")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "  ", "--problem", "p", "--benefit", "b"], capture_output=True).returncode == 1, "experiment rejects blank hypothesis")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--hypothesis", "h", "--problem", "p", "--benefit", "b", "--iteration", "0"], capture_output=True).returncode == 1, "experiment rejects non-positive iteration")
pr_cap1 = json.loads(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "cap_test", "--hypothesis", "h1", "--problem", "p", "--benefit", "b", "--max-iterations", "2"], capture_output=True, text=True, check=True).stdout)
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "cap_test", "--hypothesis", "h2", "--problem", "p", "--benefit", "b", "--max-iterations", "2"], capture_output=True).returncode == 0, "experiment lineage iter 2 accepted")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "cap_test", "--hypothesis", "h3", "--problem", "p", "--benefit", "b", "--max-iterations", "2"], capture_output=True).returncode == 1, "experiment persisted DB lineage cap enforced")
ok(subprocess.run(["python3", J, "--db", db, "experiment", "evaluate", "--exp-id", pr_cap1["exp_id"]], capture_output=True).returncode == 1, "experiment evaluate requires explicit statuses")

print(f"SOVEREIGN_CHECKS: PASS={passed} FAIL=0")
PY
