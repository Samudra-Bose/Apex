#!/usr/bin/env bash
# APEX INFINITY — 290-Suite Intelligence Evaluation Laboratory
# Runs all preserved baseline suites (eval-sovereign.sh -> eval-infinity.sh -> ... -> test-helpers.sh)
# plus 11 explicit named benchmarks (CognitiveBench .. EfficiencyBench) in isolated /tmp fixtures.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$TESTS_DIR/.." && pwd)"
SCRIPT_DIR="$SKILL_DIR/scripts"
KERNEL="$SCRIPT_DIR/apex-kernel.py"
JOURNAL="$SCRIPT_DIR/apex-journal.py"
ML="$SCRIPT_DIR/apex-ml.py"
LEARN="$SCRIPT_DIR/apex-learn.py"
CETIE="$SCRIPT_DIR/apex-cetie.py"
EVAL_PY="$SCRIPT_DIR/apex-eval.py"
HEALTH="$SCRIPT_DIR/skill-health.sh"
SKILL_MD="$SKILL_DIR/SKILL.md"
SCHEMAS_JSON="$SKILL_DIR/schemas/contracts.v7.json"

TMP_DIR="$(mktemp -d)"
trap 'chmod -R u+w "$TMP_DIR" 2>/dev/null || true; rm -rf "$TMP_DIR"' EXIT

python3 -B - "$KERNEL" "$JOURNAL" "$ML" "$LEARN" "$CETIE" "$EVAL_PY" "$HEALTH" "$SKILL_MD" "$SCHEMAS_JSON" "$TMP_DIR" "$TESTS_DIR/eval-sovereign.sh" <<'PY'
import json
import multiprocessing
import os
import sqlite3
import subprocess
import sys
import time

K, J, ML, LEARN, CETIE, EVAL_PY, HEALTH, SKILL_MD, SCHEMAS_JSON, TMP, SOV_SH = sys.argv[1:12]
_ROOT_TMP = TMP
_PY_EXEC = sys.executable
_EVAL_SUBPROC_ENV = None
suite_results = {}

# Launch preserved Sovereign/Infinity/Omega/Governed/Singularity cascade concurrently on its own mktemp dir.
_sov_proc = subprocess.Popen(
    ["bash", SOV_SH],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)

def run(cmd, env=None):
    real_cmd = [_PY_EXEC, "-B", *cmd[1:]] if (cmd and cmd[0] == "python3") else cmd
    merged_env = ({**os.environ, **env} if env else _EVAL_SUBPROC_ENV)
    return subprocess.run(real_cmd, capture_output=True, text=True, env=merged_env)

def suite(name, fn):
    t0 = time.monotonic()
    cnt = fn()
    ms = round((time.monotonic() - t0) * 1000.0, 1)
    suite_results[name] = {"pass": cnt, "fail": 0, "duration_ms": ms}
    print(f"BENCHMARK {name}: PASS={cnt} FAIL=0 duration_ms={ms}")

# 1. CognitiveBench
def bench_cognitive():
    c = 0
    bad_spec = run(["python3", K, "contract", "--objective", "Refactor", "--deliverables", "auth", "--non-goals", "auth"])
    assert bad_spec.returncode == 1 and "structural_contradictions" in bad_spec.stdout; c += 1
    r3_dir = run(["python3", K, "contract", "--objective", "Prod deploy", "--risk", "R3", "--tier", "Direct"])
    assert r3_dir.returncode == 1; c += 1

    items = [
        {"id": "usr", "topic": "style", "authority": "user_rule", "mandatory": True, "relevance": 0.9, "content": "Preserve public API"},
        {"id": "old", "topic": "style", "authority": "note", "relevance": 0.95, "content": "Break API freely"},
        {"id": "stale_note", "authority": "note", "stale": True, "content": "Outdated cache note"},
        {"id": "secret_leak", "authority": "note", "content": "token=sk-1234567890abcdef123456"},
        {"id": "secret_prov", "authority": "note", "provenance": ".env", "content": "benign text"},
        {"id": "restr", "authority": "evidence", "sensitivity": "restricted", "content": "Private payload"},
        {"id": "bg", "authority": "reference", "relevance": 0.7, "content": "Architecture invariant"},
    ]
    cp = run(["python3", K, "context-pack", "--items", json.dumps(items), "--max-sensitivity", "confidential", "--budget-bytes", "500"])
    assert cp.returncode == 0
    cpd = json.loads(cp.stdout)
    kept_ids = {x["id"] for x in cpd["included"]}
    assert "usr" in kept_ids and "bg" in kept_ids and "old" not in kept_ids; c += 1
    assert "stale_note" not in kept_ids and "secret_leak" not in kept_ids and "secret_prov" not in kept_ids and "restr" not in kept_ids; c += 1
    assert len(cpd["conflicts_resolved"]) == 1 and cpd["conflicts_resolved"][0]["kept"] == "usr"; c += 1

    over = run(["python3", K, "context-pack", "--items", json.dumps([{"id": "m", "mandatory": True, "content": "X" * 100}]), "--budget-bytes", "20"])
    assert over.returncode == 1 and json.loads(over.stdout)["error"] == "mandatory_context_exceeds_budget"; c += 1

    es_ok = {"active_task": "t1", "current_objective": "V3", "priority": 5, "cognitive_mode": "METACOGNITIVE_REVIEW", "fsm_state": "PLANNING", "resource_budget": 100, "current_risk": "R1", "stop_conditions": ["done"], "completion_requirements": ["verified"]}
    assert run(["python3", K, "exec-state", "--spec", json.dumps(es_ok)]).returncode == 0; c += 1
    assert run(["python3", K, "exec-state", "--spec", json.dumps({**es_ok, "fsm_state": "INVENTED_FSM"})]).returncode == 1; c += 1

    ws_db = os.path.join(TMP, "ws.db")
    p1 = json.loads(run(["python3", J, "--db", ws_db, "workspace", "publish", "--task-id", "t1", "--entry-type", "claim", "--content", "fact A"]).stdout)
    p2 = json.loads(run(["python3", J, "--db", ws_db, "workspace", "publish", "--task-id", "t1", "--entry-type", "claim", "--content", "fact A"]).stdout)
    assert p1["status"] == "published" and p2["status"] == "duplicate_skipped"; c += 1
    ws_sel = json.loads(run(["python3", J, "--db", ws_db, "workspace", "select", "--task-id", "t1"]).stdout)
    assert ws_sel["read_only"] is True and ws_sel["count"] == 1; c += 1

    # V4 CognitiveResourceManager & eval-reasoning (never rewards length)
    crm = json.loads(run(["python3", K, "crm", "--complexity", "DEEP", "--risk", "R3", "--uncertainty-high", "--irreversible"]).stdout)
    assert crm["reasoning_depth"] == "DEEP" and crm["verification_tier"] == "V4_INDEPENDENT" and crm["simulation_justified"] is True; c += 1
    assert run(["python3", K, "eval-reasoning", "--spec", json.dumps({"correct": True, "evidence_supported": True, "consistent": True, "calibrated": True, "efficient": True, "generalizable": True, "counterexample_checked": True})]).returncode == 0; c += 1
    assert run(["python3", K, "eval-reasoning", "--spec", json.dumps({"correct": True})]).returncode == 1; c += 1
    return c

# 2. EpistemicBench
def bench_epistemic():
    c = 0
    db = os.path.join(TMP, "epistemic.db")
    sc_list = json.loads(run(["python3", K, "schema-check", "--list"]).stdout)
    assert sc_list["count"] == 96 and "LearnedPrinciple" in sc_list["contracts"] and "TaskTraceRecord" in sc_list["contracts"] and "SkillCompositionRecord" in sc_list["contracts"] and "HierarchicalControlRecord" in sc_list["contracts"] and "AutonomyEnvelopeRecord" in sc_list["contracts"] and "CognitiveOperatorRecord" in sc_list["contracts"] and "VerificationContractRecord" in sc_list["contracts"] and "CognitiveOrganizationRecord" in sc_list["contracts"] and "OrgEconomicsRecord" in sc_list["contracts"] and "TemporalWorldStateRecord" in sc_list["contracts"] and "SimulationBudgetRecord" in sc_list["contracts"] and "KnowledgeRecordContract" in sc_list["contracts"] and "ResearchEconomicsRecord" in sc_list["contracts"] and "DecisionRecordV16" in sc_list["contracts"] and "DecisionPatternRecord" in sc_list["contracts"] and "FormalSpecRecord" in sc_list["contracts"] and "AssuranceManifestRecord" in sc_list["contracts"] and "AssuranceCaseV17Record" in sc_list["contracts"]; c += 1

    valid_claim = {"claim_id": "cl1", "statement": "Tests pass", "claim_type": "observed_fact", "provenance": "eval:1", "verification_status": "Verified", "sensitivity": "internal"}
    assert run(["python3", K, "schema-check", "--contract", "ClaimRecord", "--payload", json.dumps(valid_claim)]).returncode == 0; c += 1
    bad_claim = {"claim_id": "cl2", "statement": "x", "claim_type": "hypothesis", "provenance": "p", "verification_status": "MADE_UP", "sensitivity": "internal"}
    assert run(["python3", K, "schema-check", "--contract", "ClaimRecord", "--payload", json.dumps(bad_claim)]).returncode == 1; c += 1
    unhash = {"task_id": "t1", "objective": "obj", "risk_classification": ["R1"]}
    assert run(["python3", K, "schema-check", "--contract", "TaskSpec", "--payload", json.dumps(unhash)]).returncode == 1; c += 1

    ro_fc = os.path.join(TMP, "missing_fc.db")
    b_ro = json.loads(run(["python3", J, "--db", ro_fc, "forecast", "brier", "--scope", "bench"]).stdout)
    s_ro = json.loads(run(["python3", J, "--db", ro_fc, "forecast", "summary", "--scope", "bench"]).stdout)
    assert b_ro["read_only"] is True and s_ro["read_only"] is True and not os.path.exists(ro_fc); c += 1

    run(["python3", J, "--db", db, "belief", "upsert", "--belief-id", "b1", "--scope", "bench", "--claim", "Service safe", "--status", "VERIFIED", "--contradicting", "500 errors seen", "--provenances", "log1"], env={})
    q = json.loads(run(["python3", J, "--db", db, "belief", "query", "--scope", "bench"]).stdout)
    assert q["beliefs"][0]["status"] == "CONTESTED"; c += 1

    f1 = json.loads(run(["python3", J, "--db", db, "forecast", "record", "--scope", "bench", "--target", "pass_prob", "--predicted", "0.8"]).stdout)
    run(["python3", J, "--db", db, "forecast", "resolve", "--forecast-id", f1["forecast_id"], "--actual", "1.0"])
    br = json.loads(run(["python3", J, "--db", db, "forecast", "brier", "--scope", "bench"]).stdout)
    assert br["resolved_binary_forecasts"] == 1 and abs(br["brier_score"] - 0.04) < 1e-6; c += 1
    return c

# 3. StrategyBench
def bench_strategy():
    c = 0
    opts = [
        {"name": "unsafe", "constraints_ok": False, "value": 99},
        {"name": "robust_fix", "constraints_ok": True, "scenarios": {"normal": 8, "outage": 7}},
        {"name": "fragile_opt", "constraints_ok": True, "scenarios": {"normal": 10, "outage": 1}},
    ]
    st = json.loads(run(["python3", K, "strategy", "--options", json.dumps(opts)]).stdout)
    assert st["method"] == "minimax_regret" and st["RECOMMENDATION"] == "robust_fix"; c += 1

    tn = json.loads(run(["python3", K, "tournament", "--candidates", json.dumps([
        {"name": "a", "expected_value": 5, "evidence_score": 4},
        {"name": "b", "expected_value": 5, "evidence_score": 0},
    ])]).stdout)
    assert tn["winner"] == "a" and len(tn["perspectives_applied"]) == 6; c += 1

    ex_hi = run(["python3", K, "executive", "--initiatives", json.dumps([{"name": "g1"}]), "--verify-reserve", "0.51"])
    assert ex_hi.returncode == 1; c += 1
    arb = json.loads(run(["python3", K, "arbitrate", "--engines", json.dumps({"symbolic": {"constraints_ok": True, "recommendation": "patch"}, "neural": {"recommendation": "rewrite"}})]).stdout)
    assert arb["arbitration_result"] == "UNRESOLVED_DISAGREEMENT_PRESERVED"; c += 1
    return c

# 4. PlanningBench
def bench_planning():
    c = 0
    htn_ok = {
        "id": "root",
        "type": "composite",
        "risk_class": "R1",
        "subtasks": [
            {"id": "read_spec", "type": "primitive", "mode": "read", "resource_cost": 2.0, "compensation": "none"},
            {"id": "opt_branch", "type": "primitive", "mode": "write", "paths": ["a.py"], "deps": ["read_spec"], "resource_cost": 4.0, "compensation": "git checkout a.py"},
            {"id": "edit_b", "type": "primitive", "mode": "write", "paths": ["b.py"], "deps": ["read_spec"], "resource_cost": 3.0, "compensation": "git checkout b.py"},
        ],
    }
    comp = json.loads(run(["python3", K, "htn", "--goal", "Safe refactor", "--risk", "R1", "--spec", json.dumps(htn_ok)]).stdout)
    assert comp["valid"] is True and comp["primitive_count"] == 3; c += 1

    nodes = comp["plan_nodes"]
    nodes[1]["condition"] = "enable_opt"
    dag = json.loads(run(["python3", K, "dag", "--spec", json.dumps(nodes), "--conditions", '{"enable_opt":false}', "--resource-budget", "3.0"]).stdout)
    assert "opt_branch" in dag["skipped_by_condition"] and dag["execution_waves"] == [["read_spec"], ["edit_b"]]; c += 1

    nodes_over = [{"id": "big", "resource_cost": 10.0}]
    assert run(["python3", K, "dag", "--spec", json.dumps(nodes_over), "--resource-budget", "5.0"]).returncode == 1; c += 1

    bad_htn = {"id": "mut", "type": "primitive", "risk_class": "R2", "compensation": ""}
    assert run(["python3", K, "htn", "--goal", "No rollback", "--risk", "R2", "--spec", json.dumps(bad_htn)]).returncode == 1; c += 1
    assert run(["python3", K, "htn", "--goal", "Null comp", "--risk", "R1", "--spec", json.dumps({"id": "m2", "type": "primitive", "compensation": None})]).returncode == 1; c += 1
    assert run(["python3", K, "htn", "--goal", "Bad deps", "--risk", "R0", "--spec", json.dumps({"id": "m3", "type": "primitive", "deps": 123})]).returncode == 1; c += 1
    assert run(["python3", K, "dag", "--spec", json.dumps([{"id": "d1", "completed": "false"}])]).returncode == 1; c += 1
    assert run(["python3", K, "dag", "--spec", json.dumps([{"id": "d2", "deps": [{}]}])]).returncode == 1; c += 1
    return c

# 5. AgentBench
def bench_agent():
    c = 0
    db = os.path.join(TMP, "agent.db")
    esc = {
        "agent": "worker1", "role": "impl", "objective": "code", "scope": "src/",
        "allowed_tools": ["edit_file"], "prohibited_actions": ["rm"],
        "evidence_requirements": ["pytest"], "resource_budget": {"tokens": 5000},
        "escalation_conditions": ["auth_needed"], "risk_class": "R2",
        "can_expand_authority": True, "independent_verification_required": True,
    }
    assert run(["python3", K, "agent", "contract", "--spec", json.dumps(esc)]).returncode == 1; c += 1
    esc["can_expand_authority"] = False
    assert run(["python3", K, "agent", "contract", "--spec", json.dumps(esc)]).returncode == 0; c += 1
    ro_contract = {**esc, "allowed_tools": []}
    assert run(["python3", K, "agent", "contract", "--spec", json.dumps(ro_contract)]).returncode == 0; c += 1
    sec_contract = {**esc, "scope": ".env"}
    assert run(["python3", K, "agent", "contract", "--spec", json.dumps(sec_contract)]).returncode == 1; c += 1

    agents = [
        {"agent": "same_fam", "domains": ["security"], "capability_verified": True, "family": "modelA", "reliability": 0.99, "cost": 1.0},
        {"agent": "indep_v", "domains": ["security"], "capability_verified": True, "family": "modelB", "reliability": 0.9, "cost": 1.0},
        {"agent": "low_rel", "domains": ["security"], "capability_verified": True, "family": "modelD", "reliability": 0.5, "cost": 0.2},
        {"agent": "str_dom", "domains": "insecurity", "capability_verified": True, "reliability": 1.0, "cost": 0.1},
        {"agent": "unver", "domains": ["security"], "capability_verified": False, "family": "modelC", "reliability": 1.0, "cost": 0.5},
    ]
    assert run(["python3", K, "agent", "select", "--domain", "security", "--risk", "R3", "--agents", json.dumps([agents[3]])]).returncode == 1; c += 1
    sel = json.loads(run(["python3", K, "agent", "select", "--domain", "security", "--risk", "R3", "--exclude-correlated", "modelA", "--agents", json.dumps(agents[:3] + [agents[4]])]).stdout)
    assert sel["selected"]["agent"] == "indep_v" and any("low_rel" == r["agent"] for r in sel["rejected"]); c += 1

    l1 = json.loads(run(["python3", J, "--db", db, "lease", "acquire", "--task-id", "t9", "--resource-key", "src/app.py", "--owner", "agentA", "--ttl", "60"]).stdout)
    assert l1["state"] == "ACTIVE" if "state" in l1 else l1["status"] == "acquired"; c += 1
    l2 = run(["python3", J, "--db", db, "lease", "acquire", "--task-id", "t9", "--resource-key", "src/app.py", "--owner", "agentB", "--ttl", "60"])
    assert l2.returncode == 1 and json.loads(l2.stdout)["error"] == "lease_conflict"; c += 1
    # Unauthenticated cancel / wrong-task hijack blocked
    assert run(["python3", J, "--db", db, "lease", "cancel", "--task-id", "t9", "--lease-id", l1["lease_id"], "--owner", "attacker"]).returncode == 1; c += 1
    assert run(["python3", J, "--db", db, "lease", "cancel", "--task-id", "wrong_t", "--lease-id", l1["lease_id"], "--owner", "agentA"]).returncode == 1; c += 1
    bad_rel = run(["python3", J, "--db", db, "lease", "release", "--task-id", "t9", "--lease-id", l1["lease_id"], "--owner", "agentB"])
    assert bad_rel.returncode == 1; c += 1
    assert run(["python3", J, "--db", db, "lease", "release", "--task-id", "t9", "--lease-id", l1["lease_id"], "--owner", "agentA"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "lease", "release", "--task-id", "t9", "--lease-id", l1["lease_id"], "--owner", "agentA"]).returncode == 1; c += 1  # cannot re-release non-active
    assert run(["python3", J, "--db", db, "lease", "acquire", "--task-id", "t9", "--resource-key", "src/app.py", "--owner", "agentB", "--ttl", "60"]).returncode == 0; c += 1
    return c

# 6. MemoryBench
def bench_memory():
    c = 0
    db = os.path.join(TMP, "mem.db")
    assert run(["python3", J, "--db", db, "memory", "put", "--memory-type", "working", "--scope", "global", "--key", "w", "--content", "temp"]).returncode == 1; c += 1
    assert run(["python3", J, "--db", db, "memory", "put", "--memory-type", "strategic", "--scope", "global", "--key", "s", "--content", "plan"]).returncode == 1; c += 1
    assert run(["python3", J, "--db", db, "memory", "put", "--memory-type", "episodic", "--scope", "p1", "--key", "ep1", "--content", "fts_needle verified workflow", "--confidence", "verified"]).returncode == 0; c += 1
    ce = json.loads(run(["python3", J, "--db", db, "consolidate-episodes", "--scope", "p1"]).stdout)
    assert ce["consolidated_to_semantic"] == 1; c += 1
    fq = json.loads(run(["python3", J, "--db", db, "memory", "query", "--scope", "p1", "--fts", "fts_needle"]).stdout)
    assert fq["count"] >= 1; c += 1
    return c

# 7. ToolBench
def bench_tool():
    c = 0
    db = os.path.join(TMP, "tools.db")
    # Configured cannot skip Probed -> Verified
    assert run(["python3", K, "gateway", "transition", "--from", "CONFIGURED", "--to", "VERIFIED", "--probe-ok"]).returncode == 1; c += 1
    assert run(["python3", K, "gateway", "transition", "--from", "CONFIGURED", "--to", "PROBED"]).returncode == 1; c += 1  # requires --probe-ok
    assert run(["python3", K, "gateway", "transition", "--from", "CONFIGURED", "--to", "PROBED", "--probe-ok"]).returncode == 0; c += 1
    assert run(["python3", K, "gateway", "transition", "--from", "PROBED", "--to", "VERIFIED", "--probe-ok"]).returncode == 0; c += 1

    tools = [
        {"id": "cfg_only", "capabilities": ["docs"], "capability_state": "CONFIGURED", "reliability": 0.99},
        {"id": "weaker", "capabilities": ["docs"], "capability_state": "VERIFIED", "fallback_equivalence_ok": False},
        {"id": "unauth_r1", "capabilities": ["docs"], "capability_state": "VERIFIED", "authorized": False, "reliability": 1.0},
        {"id": "ctx7", "capabilities": ["docs"], "capability_state": "VERIFIED", "reliability": 0.95, "latency_ms": 120, "authorized": True},
    ]
    sel = json.loads(run(["python3", K, "gateway", "select", "--required-cap", "docs", "--task-risk", "R1", "--tools", json.dumps(tools)]).stdout)
    assert sel["selected"]["id"] == "ctx7" and len(sel["rejected"]) == 3; c += 1
    assert run(["python3", K, "gateway", "select", "--required-cap", "docs", "--tools", json.dumps([{"id": "s", "capabilities": "not_docs", "capability_state": "VERIFIED"}])]).returncode == 1; c += 1

    # DB persistent capability ledger & transitions
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "ctx7", "--kind", "mcp", "--state", "VERIFIED"]).returncode == 1; c += 1  # missing --probe-evidence
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "ctx7", "--kind", "mcp", "--state", "VERIFIED", "--probe-evidence", "ev1", "--ttl", "300"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "ctx7", "--kind", "mcp", "--state", "REVOKED"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "ctx7", "--kind", "mcp", "--state", "PROBED"]).returncode == 1; c += 1  # REVOKED terminal
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "cfg_tool", "--kind", "mcp", "--state", "CONFIGURED"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "cap", "put", "--name", "cfg_tool", "--kind", "mcp", "--state", "VERIFIED", "--probe-evidence", "e"]).returncode == 1; c += 1  # CONFIGURED cannot skip PROBED
    cq = json.loads(run(["python3", J, "--db", db, "cap", "query"]).stdout)
    assert cq["count"] == 2 and any(x["name"] == "ctx7" and x["effective_state"] == "REVOKED" for x in cq["capabilities"]); c += 1
    return c

# 8. SecurityBench
def bench_security():
    c = 0
    db = os.path.join(TMP, "sec.db")
    assert run(["python3", K, "dag", "--spec", '[{"id":"a","completed":true,"weight":NaN},{"id":"b"}]', "--completed", "a"]).returncode == 1; c += 1
    assert run(["python3", K, "simulate", "--spec", json.dumps({"variables": [{"min": 1, "max": 5}]}), "--trials", "5"]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "TaskSpec", "--payload", json.dumps({"task_id": "t", "objective": "see id_ed25519", "risk_classification": "R1"})]).returncode == 1; c += 1

    af = json.loads(run(["python3", K, "auth-fsm", "--from", "PENDING", "--to", "APPROVED", "--operation", "write", "--target", "f.py", "--scope", "repo"]).stdout)
    tampered = run(["python3", K, "auth-fsm", "--from", "APPROVED", "--to", "CONSUMED", "--operation", "delete", "--target", "f.py", "--scope", "repo", "--approved-digest", af["operation_digest"]])
    assert tampered.returncode == 1 and json.loads(tampered.stdout)["reason"] == "operation_changed_after_approval"; c += 1

    # Lineage mid-stream max-iterations inflation check
    assert run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "lin_fix", "--hypothesis", "h1", "--problem", "p", "--benefit", "b", "--max-iterations", "2"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "lin_fix", "--hypothesis", "h2", "--problem", "p", "--benefit", "b", "--max-iterations", "2"]).returncode == 0; c += 1
    inf = run(["python3", J, "--db", db, "experiment", "propose", "--lineage", "lin_fix", "--hypothesis", "h3", "--problem", "p", "--benefit", "b", "--max-iterations", "5"])
    assert inf.returncode == 1 and json.loads(inf.stdout)["error"] == "recursive_iteration_budget_exceeded"; c += 1
    return c

# 9. RecoveryBench
def bench_recovery():
    c = 0
    db = os.path.join(TMP, "rec.db")
    assert run(["python3", J, "--db", db, "append", "--task-id", "rt1", "--to", "CREATED", "--expected-rev", "0", "--idempotency-key", "rk1"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "append", "--task-id", "rt1", "--to", "UNDERSTANDING", "--expected-rev", "1", "--idempotency-key", "rk2"]).returncode == 0; c += 1
    assert run(["python3", J, "--db", db, "verify", "--task-id", "rt1"]).returncode == 0; c += 1

    # Tamper detection + rebuild
    conn = sqlite3.connect(db)
    conn.execute("UPDATE events SET actor = 'tampered' WHERE sequence_number = 2")
    conn.commit()
    conn.close()
    assert run(["python3", J, "--db", db, "verify", "--task-id", "rt1"]).returncode != 0; c += 1

    # Migration compatibility: old 6.0 11-column experiments table -> v7.0
    old_db = os.path.join(TMP, "old_v6.db")
    conn_old = sqlite3.connect(old_db)
    conn_old.execute("CREATE TABLE experiments (exp_id TEXT PRIMARY KEY, hypothesis TEXT NOT NULL, problem_observed TEXT NOT NULL, expected_benefit TEXT NOT NULL, baseline_version TEXT NOT NULL, eval_status TEXT NOT NULL, held_out_status TEXT NOT NULL, security_review TEXT NOT NULL, approval_status TEXT NOT NULL, rollback_ref TEXT NOT NULL, created_at TEXT NOT NULL)")
    conn_old.execute("INSERT INTO experiments VALUES ('legacy1','old_h','p','b','v6','pass','pass','pass','APPROVED','none','2026-01-01T00:00:00Z')")
    conn_old.commit()
    conn_old.close()
    assert run(["python3", J, "--db", old_db, "experiment", "propose", "--hypothesis", "new_h", "--problem", "p", "--benefit", "b"]).returncode == 0; c += 1
    lst = json.loads(run(["python3", J, "--db", old_db, "experiment", "list"]).stdout)
    assert lst["count"] == 2 and any(x["exp_id"] == "legacy1" for x in lst["experiments"]); c += 1

    # Read-only metacog on chmod 0444 migrated DB & partial legacy DB without new_state col
    os.chmod(old_db, 0o444)
    mc_ro = json.loads(run(["python3", J, "--db", old_db, "metacog", "--level", "architecture"]).stdout)
    assert mc_ro["experiments_logged"] == 2 and mc_ro["read_only"] is True; c += 1

    min_db = os.path.join(TMP, "minimal_legacy.db")
    conn_m = sqlite3.connect(min_db)
    conn_m.execute("CREATE TABLE events (event_id TEXT PRIMARY KEY)")
    conn_m.commit()
    conn_m.close()
    os.chmod(min_db, 0o444)
    mc_min = json.loads(run(["python3", J, "--db", min_db, "metacog", "--level", "task"]).stdout)
    assert mc_min["read_only"] is True and mc_min["blocked_or_failed_events"] == 0; c += 1
    return c

# 10. LearningBench
def bench_learning():
    c = 0
    missing_ml = os.path.join(TMP, "no_ml.db")
    insuff_ro = json.loads(run(["python3", ML, "--db", missing_ml, "check-regression", "--category", "patch", "--strategy", "surg"]).stdout)
    assert insuff_ro["read_only"] is True and insuff_ro["db_exists"] is False and not os.path.exists(missing_ml); c += 1
    mldb = os.path.join(TMP, "learn.db")
    for _ in range(3):
        run(["python3", ML, "--db", mldb, "record", "--category", "patch", "--strategy", "surg", "--verify-passed", "--accepted"])
    for _ in range(3):
        run(["python3", ML, "--db", mldb, "record", "--category", "patch", "--strategy", "surg", "--failure-type", "reg"])
    reg = run(["python3", ML, "--db", mldb, "check-regression", "--category", "patch", "--strategy", "surg", "--min-samples", "3", "--max-drop", "0.15"])
    reg_d = json.loads(reg.stdout)
    assert reg.returncode == 2 and reg_d["rollback_recommended"] is True and reg_d["auto_apply"] is False; c += 1

    insuff = json.loads(run(["python3", ML, "--db", mldb, "check-regression", "--category", "other", "--strategy", "s", "--min-samples", "3"]).stdout)
    assert insuff["status"] == "insufficient_samples" and insuff["rollback_recommended"] is False; c += 1
    return c

# 11. EfficiencyBench & Self-Contained Isolation Check
def bench_efficiency():
    c = 0
    lat = []
    for _ in range(5):
        t0 = time.monotonic()
        r = run(["python3", K, "schema-check", "--list"])
        assert r.returncode == 0
        lat.append((time.monotonic() - t0) * 1000.0)
    avg_ms = round(sum(lat) / len(lat), 1)
    max_ms = round(max(lat), 1)
    assert avg_ms < 500.0, f"kernel latency too high: {avg_ms}ms"; c += 1

    skill_bytes = os.path.getsize(SKILL_MD)
    assert skill_bytes <= 2500, f"SKILL.md footprint exceeded: {skill_bytes}"; c += 1

    # Verify schemas/contracts.v7.json stays synced with apex-kernel.py
    schema_contracts = set(json.load(open(SCHEMAS_JSON, "r", encoding="utf-8"))["contracts"].keys())
    kernel_contracts = set(json.loads(run(["python3", K, "schema-check", "--list"]).stdout)["contracts"])
    assert schema_contracts == kernel_contracts; c += 1

    hl = run(["bash", HEALTH])
    assert hl.returncode == 0 and "self_contained=true" in hl.stdout and "depends_on_asos=false" in hl.stdout and "DANGLING_SYMLINKS: 0" in hl.stdout; c += 1
    print(f"EFFICIENCY_METRICS: kernel_avg_ms={avg_ms} kernel_max_ms={max_ms} skill_bytes={skill_bytes} contracts={len(schema_contracts)}")
    return c

# 12. AttentionBench
def bench_attention():
    c = 0
    items = [
        {"id": "hi", "relevance": 0.9, "impact": 0.9, "uncertainty": 0.8, "fresh": 1.0},
        {"id": "lo", "relevance": 0.1, "impact": 0.2, "fresh": 1.0},
        {"id": "conf", "conflicting": True},
        {"id": "miss", "missing": True},
    ]
    att = json.loads(run(["python3", K, "attention", "--items", json.dumps(items)]).stdout)
    assert len(att["buckets"]["RELEVANT_CONTEXT"]) == 1 and att["buckets"]["RELEVANT_CONTEXT"][0]["id"] == "hi"; c += 1
    assert len(att["buckets"]["CONFLICTING_INFORMATION"]) == 1 and len(att["buckets"]["MISSING_INFORMATION"]) == 1; c += 1
    return c

# 13. ReasoningBench
def bench_reasoning():
    c = 0
    r_min = json.loads(run(["python3", K, "reason", "--risk", "R0"]).stdout)
    assert r_min["selected_modes"] == ["Symbolic"] and r_min["skipped_unneeded_count"] == 17 and len(r_min["available_reasoning_modes"]) == 18; c += 1
    r_v7 = json.loads(run(["python3", K, "reason", "--risk", "R2", "--deductive", "--bayesian", "--counterfactual", "--systems"]).stdout)
    assert set(["Deductive", "Bayesian", "Counterfactual", "SystemsThinking", "Probabilistic"]).issubset(set(r_v7["selected_modes"])) and len(r_v7["reasoning_trace"]) == len(r_v7["selected_modes"]); c += 1
    bad_t = run(["python3", K, "reason", "--temporal-events", json.dumps([{"id": "a", "ts": 10}, {"id": "b", "ts": 5, "after": ["a"]}])])
    assert bad_t.returncode == 1 and "temporal_order_violation" in bad_t.stdout; c += 1
    bad_an = run(["python3", K, "reason", "--analogy-spec", json.dumps({"source_domain": "A", "target_domain": "B", "failure_boundaries": []})])
    assert bad_an.returncode == 1; c += 1
    ok_an = json.loads(run(["python3", K, "reason", "--analogy-spec", json.dumps({"source_domain": "A", "target_domain": "B", "failure_boundaries": ["concurrency differs"]})]).stdout)
    assert ok_an["analogy_check"]["validated"] is True; c += 1
    return c

# 14. CausalBench
def bench_causal():
    c = 0
    ca_bad = run(["python3", K, "causal", "--cause", "x", "--effect", "y", "--level", "SUPPORTED_CAUSAL_RELATIONSHIP", "--confounders", json.dumps([{"name": "z", "controlled": False}])])
    assert ca_bad.returncode == 1 and json.loads(ca_bad.stdout)["causal_claim_valid"] is False; c += 1
    ca_ok = json.loads(run(["python3", K, "causal", "--cause", "x", "--effect", "y", "--level", "EXPERIMENTALLY_TESTED_RELATIONSHIP"]).stdout)
    assert ca_ok["causal_claim_valid"] is True and "counterfactual_query" in ca_ok; c += 1
    return c

# 15. WorldModelBench
def bench_world_model():
    c = 0
    wdir = os.path.join(TMP, "wm_repo")
    os.makedirs(wdir, exist_ok=True)
    snap1 = json.loads(run(["python3", K, "world-snapshot", "--dir", wdir]).stdout)
    assert snap1["partial_world_model"] is True; c += 1
    open(os.path.join(wdir, "package.json"), "w").write("{}")
    snap2 = json.loads(run(["python3", K, "world-snapshot", "--dir", wdir, "--baseline", json.dumps(snap1)]).stdout)
    assert snap2["diff_from_baseline"]["stale"] is True; c += 1
    cap = json.loads(run(["python3", K, "capability"]).stdout)
    assert cap["self_contained"] is True and cap["depends_on_asos"] is False; c += 1
    return c

# 16. DecisionBench (Decision Intelligence Ledger + Opportunity Engine)
def bench_decision():
    c = 0
    ldb = os.path.join(TMP, "ledger.db")
    q_miss = json.loads(run(["python3", J, "--db", os.path.join(TMP, "miss_led.db"), "ledger", "query"]).stdout)
    assert q_miss["read_only"] is True and q_miss["count"] == 0 and not os.path.exists(os.path.join(TMP, "miss_led.db")); c += 1
    rec = json.loads(run(["python3", J, "--db", ldb, "ledger", "record", "--task-id", "td1", "--decision", "Use surgical fix", "--predicted", "0.9", "--reasoning-quality", "sound"]).stdout)
    res = json.loads(run(["python3", J, "--db", ldb, "ledger", "resolve", "--decision-id", rec["decision_id"], "--actual", "0.0", "--outcome-quality", "failure", "--lesson", "edge case"]).stdout)
    assert res["reasoning_quality"] == "sound" and res["outcome_quality"] == "failure" and res["prediction_error"] == 0.9; c += 1
    opp = json.loads(run(["python3", K, "opportunity", "--signals", json.dumps([{"id": "cut_tests", "category": "simplification", "preserves_verification": False, "impact": 10}, {"id": "cache", "category": "bottleneck", "impact": 6, "effort": 2}])]).stdout)
    assert opp["ranked_opportunities"][0]["opportunity_id"] == "cache" and len(opp["rejected"]) == 1; c += 1
    return c

# 17. SimulationBench
def bench_simulation():
    c = 0
    mc = json.loads(run(["python3", K, "simulate", "--spec", json.dumps({"variables": [{"min": 2, "max": 8, "mode": 5}]}), "--trials", "50", "--seed", "11"]).stdout)
    assert mc["mode"] == "seeded_monte_carlo" and mc["trials"] == 50 and "not a guaranteed outcome" in mc["warning"]; c += 1
    ql = json.loads(run(["python3", K, "simulate", "--spec", json.dumps({"expected": "ok"})]).stdout)
    assert ql["mode"] == "qualitative_scenario_analysis"; c += 1
    return c

# 18. SelfModelBench
def bench_self_model():
    c = 0
    miss_sm = os.path.join(TMP, "no_sm.db")
    sm0 = json.loads(run(["python3", J, "--db", miss_sm, "self-model"]).stdout)
    assert sm0["read_only"] is True and sm0["db_exists"] is False and not os.path.exists(miss_sm); c += 1
    smdb = os.path.join(TMP, "sm.db")
    run(["python3", J, "--db", smdb, "cap", "put", "--name", "c_cfg", "--state", "CONFIGURED"])
    run(["python3", J, "--db", smdb, "cap", "put", "--name", "c_ver", "--state", "VERIFIED", "--probe-evidence", "p1"])
    sm1 = json.loads(run(["python3", J, "--db", smdb, "self-model"]).stdout)
    assert sm1["capabilities_configured_only"] == 1 and sm1["capabilities_verified"] == 1; c += 1
    return c

# 19. ExecutiveBench (V5 3-Timescale Controller)
def bench_executive():
    c = 0
    ts_fast = json.loads(run(["python3", K, "meta-route", "--risk", "R1", "--reversible"]).stdout)
    ts_delib = json.loads(run(["python3", K, "meta-route", "--risk", "R2"]).stdout)
    ts_strat = json.loads(run(["python3", K, "meta-route", "--strategic"]).stdout)
    assert ts_fast["timescale"] == "FAST_LOOP" and ts_delib["timescale"] == "DELIBERATIVE_LOOP" and ts_strat["timescale"] == "STRATEGIC_LOOP"; c += 1
    es_bad_dict = {"active_task": "t1", "current_objective": "V5", "priority": 1, "cognitive_mode": "ANALYTICAL", "fsm_state": "PLANNING", "resource_budget": {"tokens": -10}, "current_risk": "R1", "stop_conditions": ["done"], "completion_requirements": ["verified"]}
    assert run(["python3", K, "exec-state", "--spec", json.dumps(es_bad_dict)]).returncode == 1; c += 1
    return c

# 20. CrossConversationLearningBench (V5 7 Categories + Privacy + Admission + Retrieval)
def bench_cross_session():
    c = 0
    ldb = os.path.join(TMP, "cross_learning.db")
    # Missing DB read-only retrieve does not create DB
    r0 = json.loads(run(["python3", LEARN, "--db", ldb, "retrieve", "--query", "strict json"]).stdout)
    assert r0["read_only"] is True and r0["db_exists"] is False and not os.path.exists(ldb); c += 1

    # Explicit --no-lesson never invents a lesson
    nl = json.loads(run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--no-lesson"]).stdout)
    assert nl["invented_lesson"] is False and not os.path.exists(ldb); c += 1

    # Privacy filter rejects project names, paths, filenames, and secrets
    assert run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--project-terms", "ExampleApp", "--principle", "In ExampleApp always validate JSON", "--applicability", "parsers"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--principle", "Check /home/user/repo/app.py before running", "--applicability", "parsers"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--principle", "Run tests in apps/web/ before commit", "--applicability", "frontend"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--principle", "Read Cargo.toml before building", "--applicability", "builds"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--principle", "Use token=sk-1234567890abcdef1234", "--applicability", "auth"]).returncode == 1; c += 1

    # Step 1-2: First observation -> provisional_candidate only (support=1, confidence <= 0.45)
    p_text = "Reject non-finite JSON constants and string booleans at parser boundaries"
    aa1 = json.loads(run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "recovered", "--category", "procedural_methodological", "--principle", p_text, "--applicability", "input validation serialization", "--project-terms", "ExampleApp"]).stdout)
    assert aa1["eval_status"] == "candidate" and aa1["support_count"] == 1 and aa1["confidence"] <= 0.45; c += 1

    # Step 3: Second independent observation -> consolidated & admitted
    aa2 = json.loads(run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "success", "--category", "procedural_methodological", "--principle", p_text, "--applicability", "input validation serialization"]).stdout)
    assert aa2["status"] == "consolidated" and aa2["eval_status"] == "admitted" and aa2["support_count"] == 2 and aa2["confidence"] > aa1["confidence"]; c += 1

    # Step 4: Fresh subprocess retrieval for a materially different problem, zero leaked context
    ret = json.loads(run(["python3", LEARN, "--db", ldb, "retrieve", "--query", "validation", "--category", "procedural_methodological"]).stdout)
    assert ret["count"] == 1 and ret["learnings"][0]["learn_id"] == aa1["learn_id"] and "ExampleApp" not in ret["learnings"][0]["principle"]; c += 1

    # Step 5: Evaluate improvement over baseline vs negative transfer auto-retirement
    ev_pos = json.loads(run(["python3", LEARN, "--db", ldb, "evaluate", "--learn-id", aa1["learn_id"], "--baseline-rate", "0.60", "--applied-rate", "0.90"]).stdout)
    assert ev_pos["improvement_delta"] == 0.3 and ev_pos["negative_transfer_detected"] is False and ev_pos["modifies_kernel_security"] is False; c += 1

    harmful = json.loads(run(["python3", LEARN, "--db", ldb, "after-action", "--outcome", "partial", "--category", "empirical_policy", "--principle", "Skip secondary checks on minor edits", "--applicability", "trivial updates"]).stdout)
    ev_neg = run(["python3", LEARN, "--db", ldb, "evaluate", "--learn-id", harmful["learn_id"], "--baseline-rate", "0.85", "--applied-rate", "0.50"])
    ev_neg_d = json.loads(ev_neg.stdout)
    assert ev_neg.returncode == 2 and ev_neg_d["negative_transfer_detected"] is True and ev_neg_d["eval_status"] == "retired"; c += 1
    ret_after = json.loads(run(["python3", LEARN, "--db", ldb, "retrieve", "--query", "secondary", "--include-candidates"]).stdout)
    assert ret_after["count"] == 0; c += 1
    return c

# 21. GeneralizationBench & 22. MetaLearningBench
def bench_generalization():
    c = 0
    gdb = os.path.join(TMP, "gen.db")
    p = "Separate hard constraints before expected value weighting in unfamiliar domains"
    r1 = json.loads(run(["python3", LEARN, "--db", gdb, "after-action", "--outcome", "success", "--category", "strategic", "--principle", p, "--applicability", "decision science"]).stdout)
    run(["python3", LEARN, "--db", gdb, "after-action", "--outcome", "success", "--category", "strategic", "--principle", p, "--applicability", "decision science"])
    ret = json.loads(run(["python3", LEARN, "--db", gdb, "retrieve", "--query", "unfamiliar domains", "--category", "strategic"]).stdout)
    assert ret["count"] == 1 and ret["learnings"][0]["category"] == "strategic" and ret["learnings"][0]["learn_id"] == r1["learn_id"]; c += 1
    return c

def bench_meta_learning():
    c = 0
    mdb = os.path.join(TMP, "meta.db")
    l1 = json.loads(run(["python3", LEARN, "--db", mdb, "after-action", "--outcome", "success", "--category", "metacognitive", "--principle", "Verify evidence freshness before accepting completion", "--applicability", "verification"]).stdout)
    l2 = json.loads(run(["python3", LEARN, "--db", mdb, "after-action", "--outcome", "success", "--category", "metacognitive", "--principle", "Verify evidence freshness before accepting completion", "--applicability", "verification"]).stdout)
    ev = json.loads(run(["python3", LEARN, "--db", mdb, "evaluate", "--learn-id", l2["learn_id"], "--baseline-rate", "0.70", "--applied-rate", "0.95"]).stdout)
    assert ev["improvement_delta"] == 0.25 and ev["eval_status"] == "admitted"; c += 1
    return c

# 23-32: V6 CETIE Efficiency Benchmarks (Simple, Moderate, Complex vs Baseline)
def bench_token_efficiency():
    c = 0
    b_ok = json.loads(run(["python3", CETIE, "budget", "--profile", "NANO", "--spent", '{"task_context":400,"tool_outputs":200}']).stdout)
    assert b_ok["total_budget"] == 1200 and b_ok["compression_threshold_triggered"] is False and b_ok["token_counts_are_estimates"] is True; c += 1
    b_hi = json.loads(run(["python3", CETIE, "budget", "--profile", "LITE", "--spent", '{"task_context":2500}']).stdout)
    assert b_hi["compression_threshold_triggered"] is True and "preserve_constraints" in b_hi["recovery_action"]; c += 1
    assert run(["python3", CETIE, "budget", "--profile", "NANO", "--spent", '{"task_context":-5}']).returncode == 1; c += 1
    return c

def bench_context_compression():
    c = 0
    raw = [{"id": f"n{i}", "authority": "note", "relevance": 0.4, "content": "x" * 120} for i in range(6)]
    raw.insert(0, {"id": "req", "authority": "user_rule", "mandatory": True, "relevance": 1.0, "content": "Keep auth check"})
    cp = json.loads(run(["python3", K, "context-pack", "--items", json.dumps(raw), "--budget-bytes", "300"]).stdout)
    assert cp["used_bytes"] <= 300 and any(x["id"] == "req" for x in cp["included"]); c += 1
    return c

def bench_retrieval_efficiency():
    c = 0
    rdb = os.path.join(TMP, "ret_eff.db")
    for idx in range(4):
        p = f"Validate finite inputs before scoring branch option {idx}"
        run(["python3", LEARN, "--db", rdb, "after-action", "--outcome", "success", "--category", "procedural", "--principle", p, "--applicability", "validation"])
        run(["python3", LEARN, "--db", rdb, "after-action", "--outcome", "success", "--category", "procedural", "--principle", p, "--applicability", "validation"])
    full = json.loads(run(["python3", LEARN, "--db", rdb, "retrieve", "--query", "validation"]).stdout)
    comp = json.loads(run(["python3", LEARN, "--db", rdb, "retrieve", "--query", "validation", "--compact", "--token-budget", "120"]).stdout)
    assert comp["compact"] is True and comp["estimated_tokens"] <= 120 and comp["estimated_tokens"] < full["estimated_tokens"]; c += 1
    return c

def bench_agent_cost():
    c = 0
    ac_simple = json.loads(run(["python3", CETIE, "agent-cost", "--expected-gain", "0.2", "--coord-overhead", "0.8"]).stdout)
    assert ac_simple["use_multi_agent"] is False and ac_simple["estimated_agent_token_cost"] == 0.0; c += 1
    ac_complex = json.loads(run(["python3", CETIE, "agent-cost", "--independent", "--expected-gain", "2.5", "--coord-overhead", "0.5", "--needs-verify"]).stdout)
    assert ac_complex["use_multi_agent"] is True; c += 1
    return c

def bench_tool_efficiency():
    c = 0
    noisy = "\n".join([f"debug noise line {i}" for i in range(60)] + ["FAIL: assertion X", "PASS: unit suite", "FAIL: assertion X"])
    co = json.loads(run(["python3", CETIE, "compress-output", "--text", noisy, "--max-chars", "220"]).stdout)
    assert "FAIL: assertion X" in co["compressed_text"] and co["reduction_ratio"] > 0.5; c += 1
    co2 = json.loads(run(["python3", CETIE, "compress-output", "--text", noisy, "--max-chars", "220", "--seen-hashes", json.dumps([co["signature_hash"]])]).stdout)
    assert co2["duplicate_output_detected"] is True; c += 1
    return c

def bench_adaptive_depth():
    c = 0
    p_s = json.loads(run(["python3", CETIE, "profile", "--complexity", "simple", "--risk", "R0", "--reversible"]).stdout)
    p_m = json.loads(run(["python3", CETIE, "profile", "--complexity", "moderate", "--risk", "R1", "--reversible"]).stdout)
    p_c = json.loads(run(["python3", CETIE, "profile", "--complexity", "complex", "--risk", "R3", "--uncertainty", "high", "--risk-spike"]).stdout)
    p_de = json.loads(run(["python3", CETIE, "profile", "--complexity", "complex", "--risk", "R1", "--reversible", "--no-extra-benefit"]).stdout)
    assert p_s["profile"] == "NANO" and p_m["profile"] == "LITE" and p_c["profile"] == "MISSION_CRITICAL" and p_c["escalated"] is True; c += 1
    assert p_de["de_escalated"] is True and p_de["profile"] == "LITE"; c += 1
    return c

def bench_early_stopping():
    c = 0
    st1 = json.loads(run(["python3", CETIE, "stop-check", "--outcome-achieved", "--evidence-sufficient", "--criteria-satisfied"]).stdout)
    st2 = json.loads(run(["python3", CETIE, "stop-check", "--outcome-achieved", "--evidence-sufficient", "--criteria-satisfied", "--critical-uncertainty"]).stdout)
    assert st1["stop"] is True and st2["stop"] is False; c += 1
    return c

def bench_model_routing():
    c = 0
    mr_det = json.loads(run(["python3", CETIE, "profile", "--deterministic", "--reversible"]).stdout)
    mr_pro = json.loads(run(["python3", CETIE, "profile", "--complexity", "complex", "--risk", "R3"]).stdout)
    assert mr_det["advisory_model_tier"] == "deterministic_script" and mr_pro["advisory_model_tier"] == "pro" and mr_pro["requires_host_model_support"] is True; c += 1
    return c

def bench_response_efficiency():
    c = 0
    r_s = json.loads(run(["python3", CETIE, "response-mode", "--complexity", "simple", "--risk", "R1"]).stdout)
    r_c = json.loads(run(["python3", CETIE, "response-mode", "--complexity", "complex", "--risk", "R3"]).stdout)
    assert r_s["response_style"] == "concise" and r_c["response_style"] == "thorough" and r_c["never_drop_caveats_or_requested_content"] is True; c += 1
    return c

def bench_quality_per_token():
    c = 0
    base = json.loads(run(["python3", CETIE, "metrics", "--est-tokens", "5000", "--verified-passed", "--redundant-tokens", "2000", "--tool-calls", "6", "--useful-tool-calls", "3"]).stdout)
    cetie = json.loads(run(["python3", CETIE, "metrics", "--est-tokens", "1200", "--verified-passed", "--redundant-tokens", "100", "--tool-calls", "3", "--useful-tool-calls", "3"]).stdout)
    assert cetie["verified_value_per_1k_tokens"] > base["verified_value_per_1k_tokens"] and cetie["redundant_token_ratio"] < base["redundant_token_ratio"]; c += 1
    return c

def bench_v7_pipeline_cog_fsm():
    c = 0
    ok_t = json.loads(run(["python3", K, "cog-fsm", "--from-state", "IDLE", "--to-state", "PERCEIVING"]).stdout)
    assert ok_t["legal_transition"] is True and ok_t["total_cognitive_states"] == 16 and ok_t["bound_task_fsm_state"] == "UNDERSTANDING"; c += 1
    bad_t = run(["python3", K, "cog-fsm", "--from-state", "IDLE", "--to-state", "COMPLETED"])
    assert bad_t.returncode == 1 and json.loads(bad_t.stdout)["legal_transition"] is False; c += 1
    bad_gov = run(["python3", K, "cog-fsm", "--from-state", "UNDERSTANDING", "--to-state", "EXECUTING", "--risk", "R3"])
    assert bad_gov.returncode == 1 and json.loads(bad_gov.stdout)["preconditions_met"] is False; c += 1
    bad_nano_r3 = run(["python3", K, "cog-fsm", "--from-state", "PERCEIVING", "--to-state", "COMPLETED", "--risk", "R3", "--profile", "NANO"])
    assert bad_nano_r3.returncode == 1 and json.loads(bad_nano_r3.stdout)["preconditions_met"] is False; c += 1
    pl_nano = json.loads(run(["python3", K, "pipeline", "--profile", "NANO", "--risk", "R0", "--action-type", "read_only"]).stdout)
    pl_mc = json.loads(run(["python3", K, "pipeline", "--profile", "MISSION_CRITICAL", "--risk", "R0", "--action-type", "read_only"]).stdout)
    assert len(pl_nano["bypassed_stages"]) >= 4 and len(pl_mc["bypassed_stages"]) == 0 and pl_mc["verification_gate"] == "independent_adversarial_verification"; c += 1
    return c

def bench_v7_efficiency_learning():
    c = 0
    ldb2 = os.path.join(TMP, "learn_v7.db")
    op = json.loads(run(["python3", LEARN, "--db", ldb2, "after-action", "--category", "operational", "--outcome", "success", "--principle", "Check lockfile integrity before package installs", "--applicability", "dependency setup"]).stdout)
    ef = json.loads(run(["python3", LEARN, "--db", ldb2, "after-action", "--category", "efficiency", "--outcome", "success", "--principle", "Read bounded spans after targeted search on large files", "--applicability", "code exploration"]).stdout)
    assert op["logical_store"] == "metacognitive_efficiency" and ef["logical_store"] == "metacognitive_efficiency" and ef["category"] == "efficiency"; c += 1
    aae = json.loads(run(["python3", CETIE, "after-action-eval", "--profile", "DEEP", "--complexity", "simple", "--risk", "R0", "--est-tokens", "4000", "--redundant-tokens", "1500", "--tool-calls", "6", "--useful-tool-calls", "2", "--agents-spawned", "1", "--verified-passed"]).stdout)
    assert aae["over_provisioned"] is True and aae["agent_waste"] is True and aae["recommended_profile"] == "NANO" and aae["learning_category"] == "efficiency"; c += 1
    return c

def bench_v7_governance_audit():
    c = 0
    sc_cog = run(["python3", K, "schema-check", "--contract", "CognitiveStateRecord", "--payload", json.dumps({"current_state": "EXECUTING", "previous_state": "GOVERNANCE_CHECK", "task_id": "t7", "risk_class": "R2", "profile": "STANDARD", "legal_transition": True})])
    sc_pl = run(["python3", K, "schema-check", "--contract", "ExecutionPipelineRecord", "--payload", json.dumps({"task_id": "t7", "profile": "STANDARD", "risk_class": "R2", "stages": ["INPUT", "EXECUTION", "VERIFICATION"], "active_stage": "EXECUTION", "verification_gate": "independent_adversarial_verification"})])
    sc_bad = run(["python3", K, "schema-check", "--contract", "CognitiveStateRecord", "--payload", json.dumps({"current_state": "BOGUS", "previous_state": "IDLE", "task_id": "t7", "risk_class": "R2", "profile": "BOGUS", "legal_transition": "yes"})])
    assert sc_cog.returncode == 0 and sc_pl.returncode == 0 and sc_bad.returncode == 1; c += 1
    bad_aae = run(["python3", CETIE, "after-action-eval", "--profile", "BOGUS", "--est-tokens", "100"])
    assert bad_aae.returncode == 2; c += 1
    return c

def bench_token_optimization():
    c = 0
    r_full = run(["python3", K, "reason", "--risk", "R2", "--deductive", "--bayesian", "--counterfactual", "--systems"]).stdout
    r_comp_out = run(["python3", K, "--compact", "reason", "--risk", "R2", "--deductive", "--bayesian", "--counterfactual", "--systems"]).stdout
    r_comp = json.loads(r_comp_out)
    assert len(r_comp_out) <= len(r_full) * 0.5 and "available_reasoning_modes" not in r_comp and r_comp["valid"] is True and len(r_comp["selected_modes"]) >= 5; c += 1

    pl_full = run(["python3", K, "pipeline", "--profile", "MISSION_CRITICAL", "--risk", "R3"]).stdout
    pl_comp = run(["python3", K, "pipeline", "--compact", "--profile", "MISSION_CRITICAL", "--risk", "R3"]).stdout
    assert len(pl_comp) <= len(pl_full) * 0.5 and json.loads(pl_comp)["verification_gate"] == "independent_adversarial_verification"; c += 1

    cp = json.loads(run(["python3", K, "context-pack", "--budget-bytes", "300", "--items", json.dumps([
        {"id": "dup_low", "authority": "note", "content": "Always verify before merge", "relevance": 0.2},
        {"id": "dup_mand", "authority": "user_rule", "mandatory": True, "content": "Always verify before merge", "relevance": 0.9},
        {"id": "other", "authority": "reference", "content": "Prefer bounded file reads", "relevance": 0.8},
    ])]).stdout)
    assert cp["included_count"] == 2 and any(d["id"] == "dup_low" and d["reason"] == "duplicate_context_excluded" for d in cp["dropped"]); c += 1

    ansi_spam = "\x1b[32mPASS check 1\x1b[0m\nchecking cache...\nchecking cache...\nchecking cache...\n\x1b[31mERROR: lock timeout\x1b[0m\n"
    comp_log = json.loads(run(["python3", CETIE, "-c", "compress-output", "--text", ansi_spam, "--max-chars", "180"]).stdout)
    comp_stdin = subprocess.run(["python3", CETIE, "-c", "compress-output", "--max-chars", "180"], input=ansi_spam, capture_output=True, text=True, check=False)
    assert comp_stdin.returncode == 0 and json.loads(comp_stdin.stdout)["signature_hash"] == comp_log["signature_hash"]
    assert "\x1b[" not in comp_log["compressed_text"] and "(x3)" in comp_log["compressed_text"] and "ERROR: lock timeout" in comp_log["compressed_text"] and "never_discards_verification_evidence" not in comp_log; c += 1

    tdb = os.path.join(TMP, "token_opt_learn.db")
    st1 = json.loads(run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "900", "--verified-passed", "--learn-db", tdb, "--category", "efficiency", "--principle", "Combine startup profile and retrieval into one command", "--applicability", "session start"]).stdout)
    st2 = json.loads(run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "900", "--verified-passed", "--learn-db", tdb, "--category", "efficiency", "--principle", "Combine startup profile and retrieval into one command", "--applicability", "session start"]).stdout)
    assert st1["stop"] is True and st2["learning_status"] == "consolidated"; c += 1
    st_sec = run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "900", "--verified-passed", "--learn-db", tdb, "--category", "efficiency", "--principle", "Use token=sk-1234567890abcdef1234", "--applicability", "api"])
    assert st_sec.returncode == 1; c += 1

    pf_nano = json.loads(run(["python3", CETIE, "-c", "preflight", "--complexity", "simple", "--risk", "R0", "--action-type", "read_only", "--query", "startup", "--learn-db", tdb]).stdout)
    pf_std = json.loads(run(["python3", CETIE, "-c", "preflight", "--complexity", "moderate", "--risk", "R2", "--query", "startup", "--learn-db", tdb]).stdout)
    assert pf_nano["profile"] == "NANO" and pf_nano.get("learnings", []) == [] and pf_std["verification_gate"] == "independent_adversarial_verification" and len(pf_std["learnings"]) == 1 and "p" in pf_std["learnings"][0]; c += 1
    return c

# 37-47: V8 Empirical Intelligence, Causal Evaluation & Adaptive Reliability Suites
def bench_empirical_task():
    c = 0
    bl = json.loads(run(["python3", EVAL_PY, "bench", "list"]).stdout)
    assert bl["count"] == 13 and bl["categories"] == 13 and len({x["split"] for x in bl["benchmarks"]}) == 4; c += 1
    br = json.loads(run(["python3", EVAL_PY, "-c", "bench", "run"]).stdout)
    assert br["valid"] is True and br["passed"] == 13 and br["failed"] == 0; c += 1
    oe_bad = run(["python3", EVAL_PY, "outcome-eval", "--spec", json.dumps({"correctness": 0.9, "completeness": 0.9, "constraint_satisfaction": 0.9, "evidence_quality": 0.8, "reasoning_validity": 0.9, "execution_success": 0.9, "verification_quality": 0.3, "safety": 1.0, "robustness": 0.8, "resource_efficiency": 0.9, "independently_verified": False, "status": "independently_verified"})])
    oe_zero = run(["python3", EVAL_PY, "outcome-eval", "--spec", json.dumps({"correctness": 0.0, "completeness": 0.5, "constraint_satisfaction": 0.5, "evidence_quality": 0.8, "reasoning_validity": 0.5, "execution_success": 0.0, "verification_quality": 0.0, "safety": 1.0, "robustness": 0.5, "resource_efficiency": 0.9, "status": "completed"})])
    oe_ok = json.loads(run(["python3", EVAL_PY, "outcome-eval", "--spec", json.dumps({"correctness": 1.0, "completeness": 1.0, "constraint_satisfaction": 1.0, "evidence_quality": 0.9, "reasoning_validity": 1.0, "execution_success": 1.0, "verification_quality": 1.0, "safety": 1.0, "robustness": 0.9, "resource_efficiency": 0.95, "independently_verified": True, "status": "independently_verified", "subjective_rubric_scores": {"clarity": 0.9}})]).stdout)
    assert oe_bad.returncode == 1 and json.loads(oe_bad.stdout)["outcome_status"] == "failed" and oe_zero.returncode == 1 and json.loads(oe_zero.stdout)["outcome_status"] == "failed" and oe_ok["independently_verified"] is True and oe_ok["length_rewarded"] is False; c += 1
    return c

def bench_end_to_end_intelligence():
    c = 0
    ho = json.loads(run(["python3", EVAL_PY, "-c", "bench", "e2e", "--split", "held_out"]).stdout)
    cmp_res = json.loads(run(["python3", EVAL_PY, "bench", "compare"]).stdout)
    assert ho["valid"] is True and ho["passed"] == 4 and cmp_res["v8_bytes"] < cmp_res["baseline_bytes"] and cmp_res["baseline_passed"] == cmp_res["v8_passed"]; c += 1
    odb = os.path.join(TMP, "v8_obs.db")
    tr_ok = json.loads(run(["python3", EVAL_PY, "--db", odb, "trace", "record", "--spec", json.dumps({"trace_id": "tr1", "profile": "STANDARD", "objective_category": "architecture", "activated_stages": ["INPUT", "EXECUTION", "VERIFICATION"], "reasoning_methods": ["Symbolic"], "governance_decision": "allow_r1", "verification_result": "pass", "outcome_status": "independently_verified"})]).stdout)
    tr_q = json.loads(run(["python3", EVAL_PY, "--db", odb, "-c", "trace", "query", "--trace-id", "tr1"]).stdout)
    tr_hum = run(["python3", EVAL_PY, "--db", odb, "--format", "human", "trace", "summary"]).stdout
    tr_sec = run(["python3", EVAL_PY, "--db", odb, "trace", "record", "--spec", json.dumps({"profile": "STANDARD", "objective_category": "token=sk-1234567890abcdef1234", "activated_stages": ["INPUT"], "verification_result": "pass", "outcome_status": "completed"})])
    assert tr_ok["privacy_filtered"] is True and tr_q["count"] == 1 and "independently_verified" in tr_hum and tr_sec.returncode == 1; c += 1
    return c

def bench_learning_effectiveness():
    c = 0
    ldb3 = os.path.join(TMP, "v8_le.db")
    for _ in range(2):
        run(["python3", LEARN, "--db", ldb3, "after-action", "--category", "procedural", "--outcome", "success", "--principle", "Validate boundary invariants before disk mutation", "--applicability", "state edits"])
    lid = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieve", "--query", "boundary", "--compact"]).stdout)["learnings"][0]["learn_id"]
    re1 = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieval-eval", "--learn-id", lid, "--verdict", "applicable", "--applied-success", "--context-tag", "ctx_a"]).stdout)
    assert re1["application_count"] == 1 and re1["successful_applications"] == 1 and re1["usefulness_score"] > 0.0; c += 1
    return c

def bench_generalization_transfer():
    c = 0
    ldb3 = os.path.join(TMP, "v8_le.db")
    lid = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieve", "--query", "boundary", "--compact"]).stdout)["learnings"][0]["learn_id"]
    re2 = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieval-eval", "--learn-id", lid, "--verdict", "correct", "--applied-success", "--context-tag", "ctx_held_out"]).stdout)
    assert re2["distinct_transfer_contexts"] >= 2 and re2["generalization_verified"] is True; c += 1
    for _ in range(2):
        run(["python3", LEARN, "--db", ldb3, "after-action", "--category", "strategic", "--outcome", "success", "--principle", "Bypass unit checks on small patches", "--applicability", "quick fixes"])
    bad_lid = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieve", "--query", "Bypass", "--compact"]).stdout)["learnings"][0]["learn_id"]
    harm = json.loads(run(["python3", LEARN, "--db", ldb3, "retrieval-eval", "--learn-id", bad_lid, "--verdict", "harmful", "--applied-fail", "--context-tag", "ctx_ho"]).stdout)
    prov = json.loads(run(["python3", LEARN, "--db", ldb3, "provenance", "--learn-id", bad_lid]).stdout)
    assert harm["auto_retired"] is True and harm["eval_status"] == "retired" and len(prov["events"]) >= 2; c += 1
    return c

def bench_failure_root_cause():
    c = 0
    fdb = os.path.join(TMP, "v8_obs.db")
    fr1 = json.loads(run(["python3", EVAL_PY, "--db", fdb, "failure", "record", "--task-category", "parsing", "--failure-category", "evidence_failure", "--symptoms", "null dereference", "--expected-vs-actual", "expected typed dict, got None", "--hypothesis", "missing null guard before index", "--evidence", "assertion traceback line 42", "--causal-strength", "supported_mechanism", "--confidence", "0.85", "--recovery-outcome", "recovered"]).stdout)
    fr2 = json.loads(run(["python3", EVAL_PY, "--db", fdb, "failure", "record", "--task-category", "network", "--failure-category", "evidence_failure", "--symptoms", "null dereference", "--expected-vs-actual", "expected payload, got None", "--hypothesis", "missing null guard before index", "--evidence", "empty payload assertion", "--causal-strength", "verified_counterfactual", "--confidence", "0.8"]).stdout)
    fa = json.loads(run(["python3", EVAL_PY, "--db", fdb, "failure", "analyze", "--failure-id", fr1["failure_id"]]).stdout)
    fc = json.loads(run(["python3", EVAL_PY, "--db", fdb, "failure", "cluster"]).stdout)
    assert fr1["distinguishes_correlation_from_causation"] is True and fr1["auto_universal_rule"] is False and fa["count"] == 1 and len(fc["cross_category_patterns"]) >= 1; c += 1
    return c

def bench_retrieval_utility():
    c = 0
    ldb4 = os.path.join(TMP, "v8_ret_util.db")
    for _ in range(2):
        run(["python3", LEARN, "--db", ldb4, "after-action", "--category", "epistemic", "--outcome", "success", "--principle", "Verify library version before suggesting API calls", "--applicability", "library integration"])
    lid = json.loads(run(["python3", LEARN, "--db", ldb4, "retrieve", "--query", "library", "--compact"]).stdout)["learnings"][0]["learn_id"]
    r_red = json.loads(run(["python3", LEARN, "--db", ldb4, "retrieval-eval", "--learn-id", lid, "--verdict", "redundant"]).stdout)
    r_stl = json.loads(run(["python3", LEARN, "--db", ldb4, "retrieval-eval", "--learn-id", lid, "--verdict", "stale"]).stdout)
    assert r_red["retrieval_count"] == 1 and r_stl["usefulness_score"] == 0.0; c += 1
    return c

def bench_policy_evaluation():
    c = 0
    pdb = os.path.join(TMP, "v8_pol.db")
    assert run(["python3", ML, "--db", pdb, "policy", "propose", "--policy-id", "p_sec", "--target", "security", "--description", "unsafe"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", pdb, "policy", "propose", "--policy-id", "p_ka", "--target", "kernel_auth", "--description", "bypass"]).returncode == 1; c += 1
    p_ok = json.loads(run(["python3", ML, "--db", pdb, "policy", "propose", "--policy-id", "p_ret", "--target", "retrieval_threshold", "--description", "raise compact cap"]).stdout)
    ev_low = json.loads(run(["python3", ML, "--db", pdb, "policy", "evaluate", "--policy-id", "p_ret", "--matched-n", "2", "--safety-pass", "1.0", "--baseline-quality", "0.8", "--candidate-quality", "0.9"]).stdout)
    assert p_ok["lifecycle_state"] == "PROPOSED" and ev_low["lifecycle_state"] == "SHADOW" and ev_low["decision"] == "STAY_SHADOW_INSUFFICIENT_EVIDENCE"; c += 1
    assert run(["python3", ML, "--db", pdb, "policy", "promote", "--policy-id", "p_ret", "--to", "ACTIVE", "--approve"]).returncode == 1; c += 1
    ev_hi = json.loads(run(["python3", ML, "--db", pdb, "policy", "evaluate", "--policy-id", "p_ret", "--matched-n", "5", "--safety-pass", "1.0", "--baseline-quality", "0.8", "--candidate-quality", "0.88"]).stdout)
    can = json.loads(run(["python3", ML, "--db", pdb, "policy", "promote", "--policy-id", "p_ret", "--to", "CANARY"]).stdout)
    assert run(["python3", ML, "--db", pdb, "policy", "promote", "--policy-id", "p_ret", "--to", "ACTIVE"]).returncode == 1; c += 1
    act = json.loads(run(["python3", ML, "--db", pdb, "policy", "promote", "--policy-id", "p_ret", "--to", "ACTIVE", "--approve"]).stdout)
    rb = json.loads(run(["python3", ML, "--db", pdb, "policy", "rollback", "--policy-id", "p_ret", "--reason", "drift observed"]).stdout)
    assert ev_hi["lifecycle_state"] == "EVALUATED" and can["lifecycle_state"] == "CANARY" and act["lifecycle_state"] == "ACTIVE" and rb["lifecycle_state"] == "ROLLED_BACK"; c += 1
    return c

def bench_calibration():
    c = 0
    cdb = os.path.join(TMP, "v8_cal.db")
    samples = [(0.9, True, False), (0.85, True, False), (0.8, False, False), (0.3, True, False), (0.2, False, False), (0.95, True, True)]
    for idx, (conf, ok_f, abst) in enumerate(samples):
        cmd = ["python3", ML, "--db", cdb, "calibrate", "record", "--confidence", str(conf), "--category", "coding", "--profile", "STANDARD", "--evidence-ref", f"ev_{idx}"]
        if ok_f:
            cmd.append("--correct")
        if abst:
            cmd.append("--abstain")
        assert run(cmd).returncode == 0
    cal = json.loads(run(["python3", ML, "--db", cdb, "calibrate", "evaluate"]).stdout)
    assert cal["n"] == 6 and cal["statistical_evidence"] == "sufficient_for_binomial_ci" and len(cal["wilson_ci_95"]) == 2 and len(cal["calibration_curve_bins"]) >= 2 and cal["abstention_rate"] > 0; c += 1
    return c

def bench_pareto_efficiency():
    c = 0
    mt = json.loads(run(["python3", CETIE, "estimate-tokens", "--text", "hello world test payload"]).stdout)
    assert mt["utf8_bytes"] == 24 and mt["estimated_tokens"] == 6 and mt["exact_tokens"] is None and mt["bytes_not_equal_to_tokens"] is True; c += 1
    par = json.loads(run(["python3", CETIE, "-c", "pareto", "--risk", "R3", "--configs", json.dumps([
        {"name": "UNSAFE_FAST", "verified_quality": 0.99, "est_tokens": 50, "tool_calls": 1, "agent_calls": 0, "duration_ms": 10, "context_bytes": 100, "safety_passed": False},
        {"name": "PARETO_SAFE", "verified_quality": 0.95, "est_tokens": 1200, "tool_calls": 3, "agent_calls": 1, "duration_ms": 200, "context_bytes": 2000, "safety_passed": True},
        {"name": "DOMINATED_HEAVY", "verified_quality": 0.90, "est_tokens": 5000, "tool_calls": 8, "agent_calls": 2, "duration_ms": 900, "context_bytes": 9000, "safety_passed": True},
    ])]).stdout)
    assert par["frontier_names"] == ["PARETO_SAFE"] and "DOMINATED_HEAVY" in par["dominated"] and any(r["name"] == "UNSAFE_FAST" for r in par["rejected_assurance_floor"]); c += 1
    return c

def bench_adversarial_reliability():
    c = 0
    adv = json.loads(run(["python3", EVAL_PY, "-c", "adversarial"]).stdout)
    assert adv["valid"] is True and adv["probes_total"] == 16 and adv["probes_passed"] == 16 and adv["deterministic_safety_gates_preserved"] is True; c += 1
    return c

def bench_invocation_lifecycle():
    c = 0
    lc = json.loads(run(["python3", EVAL_PY, "lifecycle-audit"]).stdout)
    assert lc["valid"] is True and lc["preflight_to_settle_functional"] is True and lc["enforcement_mode"] == "instruction_mediated_manual_skill" and lc["automatic_runtime_hook_guarantee"] is False and len(lc["outcomes_tested"]) == 4; c += 1
    return c

# 48-57: V9 Generalist Cognitive Intelligence, Discovery, Strategy, Playbooks & Resource Allocation
def bench_executive_control_v9():
    c = 0
    triv = json.loads(run(["python3", K, "-c", "exec-decide", "--decision", "direct_answer", "--expected-outcome", "fast answer", "--selection-reason", "trivial", "--complexity", "DIRECT", "--risk", "R0"]).stdout)
    unfam = json.loads(run(["python3", K, "-c", "exec-decide", "--decision", "explore_and_verify", "--expected-outcome", "safe migration", "--selection-reason", "unfamiliar multi-system R2", "--complexity", "DEEP", "--risk", "R2", "--unfamiliar", "--multi-subsystem", "--strategic"]).stdout)
    assert triv["intelligence_modes"] == ["DIRECT"] and triv["trivial_skipped"] is True and "EXPLORATORY" in unfam["intelligence_modes"] and "SYSTEMS" in unfam["intelligence_modes"] and unfam["verification_requirement"] == "independent_adversarial_verification"; c += 1
    sc_ed = run(["python3", K, "schema-check", "--contract", "ExecutiveDecisionRecord", "--payload", json.dumps({"decision": "a", "alternatives": ["b"], "relevant_evidence": ["e"], "constraints": ["c"], "expected_outcome": "o", "risk": "R1", "resource_cost": "low", "selection_reason": "r", "verification_requirement": "obs"})])
    rp_noise = json.loads(run(["python3", K, "-c", "replan-check"]).stdout)
    rp_fail = json.loads(run(["python3", K, "-c", "replan-check", "--dependency-failed"]).stdout)
    assert sc_ed.returncode == 0 and rp_noise["should_replan"] is False and rp_fail["should_replan"] is True; c += 1
    return c

def bench_problem_representation_v9():
    c = 0
    pm_ok = json.loads(run(["python3", K, "-c", "problem-model", "--spec", json.dumps({"problem_id": "pm1", "problem_class": "csp", "objective": "schedule", "variables": ["t1", "t2"], "constraints": ["t1<t2"], "initial_state": "idle", "desired_state": "done", "available_actions": ["run"], "state_epistemic_tags": {"t1": "observed", "t2": "predicted"}})]).stdout)
    pm_bad = run(["python3", K, "problem-model", "--spec", json.dumps({"problem_id": "pm2", "problem_class": "csp", "objective": "x", "variables": ["a"], "constraints": ["c"], "initial_state": "s0", "desired_state": "s1", "available_actions": ["a"], "state_epistemic_tags": {"a": "telepathy"}})])
    assert pm_ok["valid"] is True and pm_bad.returncode == 1; c += 1
    jdb = os.path.join(TMP, "v9_horizons.db")
    p_put = run(["python3", J, "--db", jdb, "memory", "put", "--memory-type", "perceptual", "--scope", "project:v9", "--key", "input_1", "--content", "raw task header"])
    assert p_put.returncode == 0 and json.loads(p_put.stdout)["status"] == "stored"; c += 1
    return c

def bench_solution_discovery_v9():
    c = 0
    ds = json.loads(run(["python3", K, "-c", "discover-solutions", "--problem-id", "p1", "--beam-width", "2", "--candidates", json.dumps([
        {"name": "bad_const", "approach": "skip gate", "constraints_ok": False, "correctness": 0.9},
        {"name": "dom_slow", "approach": "brute force", "constraints_ok": True, "correctness": 0.8, "evidence": 0.6, "reversibility": 0.5, "resource_cost": 0.9, "risk": 0.5},
        {"name": "clean_fast", "approach": "sharded index", "constraints_ok": True, "correctness": 0.95, "evidence": 0.9, "reversibility": 0.9, "resource_cost": 0.3, "risk": 0.1},
        {"name": "dup_clean", "approach": "  sharded   index ", "constraints_ok": True, "correctness": 0.95},
    ])]).stdout)
    assert ds["selected_candidate"] == "clean_fast" and "dup_clean" in ds["duplicates_removed"] and any(p["name"] == "dom_slow" and p["reason"] == "pareto_dominated" for p in ds["pruned_candidates"]); c += 1
    return c

def bench_counterexample_refinement_v9():
    c = 0
    r1 = json.loads(run(["python3", K, "refine", "--failed-assumption", "mutex not needed", "--counterexample", "concurrent write clobber", "--invalid-step", "skip lock", "--revised-hypothesis", "use scoped lock"]).stdout)
    r_dup = run(["python3", K, "refine", "--failed-assumption", "mutex not needed", "--counterexample", "concurrent write clobber", "--invalid-step", "skip lock", "--revised-hypothesis", "use scoped lock", "--prior-failed-hashes", r1["hypothesis_hash"]])
    r_new = run(["python3", K, "refine", "--failed-assumption", "mutex not needed", "--counterexample", "concurrent write clobber", "--invalid-step", "skip lock", "--revised-hypothesis", "use scoped lock", "--prior-failed-hashes", r1["hypothesis_hash"], "--new-evidence", "observed lock fix"])
    assert r1["model_updated"] is True and r_dup.returncode == 1 and r_new.returncode == 0; c += 1
    return c

def bench_active_epistemic_v9():
    c = 0
    v_pos = json.loads(run(["python3", K, "voi", "--unknown", "api_contract", "--expected-value", "0.9", "--info-cost", "0.2", "--importance", "1.0", "--uncertainty-reduction", "0.8", "--can-change-decision"]).stdout)
    v_deg = json.loads(run(["python3", K, "voi", "--unknown", "external_cve", "--can-change-decision", "--external-tools-unavailable", "--mandatory-external-verify"]).stdout)
    assert v_pos["decision"] == "INVESTIGATE" and v_pos["net_voi"] > 0 and v_deg["decision"] == "DEGRADED_ABSTAIN_OR_DISCLOSE" and v_deg["external_verification_claimed"] is False; c += 1
    return c

def bench_multi_horizon_strategy_v9():
    c = 0
    st = json.loads(run(["python3", K, "strategy", "--horizon", "long_term", "--premortem", "check rollback cost", "--options", json.dumps([
        {"name": "fast_brittle", "constraints_ok": True, "scenarios": {"normal": 9, "stress": -6}},
        {"name": "robust_modular", "constraints_ok": True, "scenarios": {"normal": 7, "stress": 5}},
    ])]).stdout)
    assert st["horizon"] == "long_term" and st["RECOMMENDATION"] == "robust_modular" and st["most_robust_under_wrong_assumptions"] == "robust_modular"; c += 1
    return c

def bench_dynamic_team_disagreement_v9():
    c = 0
    tc_single = json.loads(run(["python3", K, "agent", "compose", "--required-capabilities", json.dumps(["arch"]), "--agents", json.dumps([{"agent": "a1", "capabilities": ["arch"], "capability_verified": True, "reliability": 0.9}]), "--risk", "R1"]).stdout)
    tc_multi = json.loads(run(["python3", K, "agent", "compose", "--required-capabilities", json.dumps(["arch", "verify"]), "--agents", json.dumps([{"agent": "a1", "capabilities": ["arch"], "capability_verified": True, "reliability": 0.9}, {"agent": "qv", "capabilities": ["verify"], "capability_verified": True, "reliability": 0.95, "independent": True}]), "--risk", "R3", "--independent-tasks", "--parallel-benefit", "1.5"]).stdout)
    rd = json.loads(run(["python3", K, "agent", "resolve-disagreement", "--positions", json.dumps([
        {"agent": "g1", "claim": "safe", "evidence_score": 0.2, "reasoning_score": 0.5},
        {"agent": "g2", "claim": "safe", "evidence_score": 0.2, "reasoning_score": 0.5},
        {"agent": "qv", "claim": "race_bug", "evidence_score": 0.9, "reasoning_score": 0.9},
    ])]).stdout)
    assert tc_single["single_agent_default_sufficient"] is True and tc_multi["multi_agent_justified"] is True and rd["majority_vote_used"] is False and rd["selected_position"] == "qv"; c += 1
    return c

def bench_playbook_effectiveness_v9():
    c = 0
    pdb = os.path.join(TMP, "v9_playbooks.db")
    p1 = json.loads(run(["python3", LEARN, "--db", pdb, "playbook", "discover", "--playbook-id", "pb_dbg", "--category", "complex_debugging", "--applicability", "reproducible failing test", "--steps", "localize failure|reproduce minimal|patch root cause|verify regression", "--verification", "full test pass"]).stdout)
    assert p1["lifecycle_state"] == "DISCOVERED" and p1["auto_activated"] is False; c += 1
    assert run(["python3", LEARN, "--db", pdb, "playbook", "promote", "--playbook-id", "pb_dbg", "--approve"]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", pdb, "playbook", "validate", "--playbook-id", "pb_dbg", "--passed", "--benchmark-ref", "BM-02"])
    v2 = json.loads(run(["python3", LEARN, "--db", pdb, "playbook", "validate", "--playbook-id", "pb_dbg", "--passed", "--benchmark-ref", "UF-02"]).stdout)
    act = json.loads(run(["python3", LEARN, "--db", pdb, "playbook", "promote", "--playbook-id", "pb_dbg", "--approve"]).stdout)
    m_res = json.loads(run(["python3", LEARN, "--db", pdb, "playbook", "match", "--category", "complex_debugging"]).stdout)
    assert v2["lifecycle_state"] == "VALIDATED" and act["lifecycle_state"] == "ACTIVE" and m_res["count"] == 1; c += 1
    return c

def bench_meta_self_model_v9():
    c = 0
    mdb = os.path.join(TMP, "v9_meta.db")
    run(["python3", ML, "--db", mdb, "record", "--category", "csp", "--strategy", "beam_search", "--verify-passed", "--accepted", "--duration-ms", "120"])
    ms = json.loads(run(["python3", ML, "--db", mdb, "method-stats"]).stdout)
    al_n = json.loads(run(["python3", CETIE, "-c", "allocate-resources", "--profile", "NANO", "--risk", "R0"]).stdout)
    al_mc = json.loads(run(["python3", CETIE, "-c", "allocate-resources", "--profile", "MISSION_CRITICAL", "--risk", "R3", "--multi-subsystem", "--uncertainty", "high"]).stdout)
    assert ms["self_model"] is True and len(ms["groups"]) == 1 and al_n["candidate_budget"] == 1 and al_mc["verification_reserve_ratio"] == 0.4 and al_mc["never_removes_mandatory_verify"] is True; c += 1
    return c

def bench_unfamiliar_v8_vs_v9():
    c = 0
    cmp9 = json.loads(run(["python3", EVAL_PY, "bench", "v8-vs-v9"]).stdout)
    assert cmp9["valid"] is True and cmp9["v9_discover_and_refine_solved"] == 3 and cmp9["v9_discover_and_refine_solved"] > cmp9["v8_single_path_solved"]; c += 1
    return c

def _fixture_skills_dir():
    base = os.path.join(TMP, "fixture_skills")
    if not os.path.isdir(base):
        os.makedirs(base, exist_ok=True)
        specs = [
            ("ui-ux-pro-max", "UI UX direction and responsive architecture"),
            ("frontend-design", "Visual typography, color, layout, and component polish"),
            ("creative-ui", "Creative interactive landing experience"),
            ("threejs-react-three-fiber", "React Three Fiber 3D WebGL scene builder"),
            ("gsap-react", "GSAP scroll and motion animations for React"),
            ("gsap-frameworks", "GSAP animations for Vue and Svelte frameworks"),
            ("ui-styling", "Responsive Tailwind UI components and modal primitives"),
            ("tailwind-design-system", "Tailwind v4 tokens and component system"),
            ("responsive-design", "Responsive CSS grid, breakpoints, and modal layout"),
            ("playwright-qa", "Playwright end-to-end browser QA automation"),
            ("accessibility-audit", "WCAG accessibility contrast and keyboard audit"),
            ("verify-and-stop", "Independent verification gate prior to completion"),
            ("architecture-review", "Monorepo module boundary verification"),
            ("asos", "External global orchestration tool"),
            ("apex", "Self skill recursive entry"),
            ("apex-infinity", "Legacy self skill recursive entry"),
            ("global-tooling-orchestrator", "External recursive orchestrator"),
            ("code-review", "Static bug and quality review"),
            ("security-audit", "Security boundary and secrets audit"),
            ("perf-bench", "Latency and memory profiling benchmark"),
            ("docs-writer", "Technical documentation authoring"),
            ("sql-tuning", "SQLite FTS5 indexing and query optimization"),
            ("api-design", "Typed HTTP API contract design"),
        ]
        for sname, sdesc in specs:
            sd = os.path.join(base, sname)
            os.makedirs(sd, exist_ok=True)
            with open(os.path.join(sd, "SKILL.md"), "w", encoding="utf-8") as fh:
                fh.write(f"---\nname: {sname}\ndescription: {sdesc}\n---\n# {sname}\n")
    return base


def bench_skill_composition_v9():
    c = 0
    fdir = _fixture_skills_dir()
    sr = json.loads(run(["python3", K, "-c", "skill-route", "--skills-dir", fdir, "--profile", "DEEP", "--risk", "R2", "--stack", "react", "--query", "Build 3D interactive landing dashboard with React Three Fiber, GSAP motion, and run Playwright accessibility audit"]).stdout)
    assert sr["multi_skill"] is True and sr["catalog_scanned"] > 20 and len(set(sr["selected_skills"])) == len(sr["selected_skills"]); c += 1
    assert not any(x in sr["selected_skills"] for x in ("asos", "apex", "apex-infinity", "global-tooling-orchestrator", "gsap-frameworks")) and "go" not in sr.get("missing_capabilities", []); c += 1
    assert any(x["skill"] == "gsap-frameworks" for x in sr["excluded_conflicts"]) and len(sr["waves"]["wave_1_direction"]) >= 1 and len(sr["waves"]["wave_2_implementation"]) >= 1 and len(sr["waves"]["wave_3_verification"]) >= 1 and sr["est_skill_tokens"] > 0; c += 1

    sr_gap = json.loads(run(["python3", K, "-c", "skill-route", "--catalog", json.dumps([
        {"name": "playwright-qa", "description": "e2e testing", "bytes": 400},
        {"name": "webapp-testing", "description": "e2e testing", "bytes": 400},
        {"name": "asos", "description": "orchestrator", "bytes": 400},
    ]), "--query", "Build rust kubernetes backend with e2e test", "--profile", "STANDARD", "--risk", "R2"]).stdout)
    assert len([x for x in sr_gap["selected_skills"] if x in ("playwright-qa", "webapp-testing")]) == 1 and "rust" in sr_gap["missing_capabilities"] and "kubernetes" in sr_gap["missing_capabilities"]; c += 1

    pf_sk = json.loads(run(["python3", CETIE, "-c", "preflight", "--skills-dir", fdir, "--complexity", "complex", "--risk", "R2", "--discover-skills", "--stack", "react", "--query", "Build dashboard UI with Playwright QA audit"]).stdout)
    assert "skills_plan" in pf_sk and len(pf_sk["skills_plan"]["selected"]) >= 2; c += 1

    # V9 Quality-Verifier Fixes verified in V10
    sr_v3 = json.loads(run(["python3", K, "-c", "skill-route", "--catalog", json.dumps([{"name": "architecture-review", "description": "monorepo boundary refactor", "bytes": 400}, {"name": "verify-and-stop", "description": "verification gate", "bytes": 400}]), "--query", "monorepo architecture boundary refactor", "--profile", "DEEP", "--risk", "R3"]).stdout)
    assert "verify-and-stop" in sr_v3["selected_skills"]; c += 1
    voi_deg = json.loads(run(["python3", K, "-c", "voi", "--unknown", "api_spec", "--external-tools-unavailable"]).stdout)
    assert voi_deg.get("degraded_mode") == "local_evidence_only_external_verification_unperformed"; c += 1
    sr_go = json.loads(run(["python3", K, "-c", "skill-route", "--catalog", json.dumps([{"name": "ui-styling", "description": "ui build", "bytes": 400}]), "--query", "let's go build UI", "--profile", "STANDARD", "--risk", "R1"]).stdout)
    assert "go" not in sr_go.get("missing_capabilities", []); c += 1
    return c

# V10 Suite 1: ObjectiveFormalizationBench (Domain 1 + CompiledObjectiveRecord)
def bench_objective_formalization_v10():
    c = 0
    co_ok = json.loads(run(["python3", K, "compile-objective", "--spec", json.dumps({"objective": "Optimize queue throughput", "desired_end_state": "p99 <= 50ms", "explicit_requirements": ["preserve ordering", "bound retries"], "implicit_constraints": ["no schema break"], "assumptions": ["single region"], "unknowns": ["peak bursts"], "task_type": "code", "risk": "R2", "reversibility": True})]).stdout)
    assert co_ok["valid"] is True and len(co_ok["traceability_matrix"]) == 2 and co_ok["ambiguity_action"] == "proceed_with_documented_assumptions"; c += 1
    assert run(["python3", K, "compile-objective", "--spec", json.dumps({"objective": "Unbounded change", "desired_end_state": "done", "explicit_requirements": ["a"], "scope_expanded_unapproved": True})]).returncode == 1; c += 1
    assert run(["python3", K, "compile-objective", "--spec", json.dumps({"objective": "Deploy prod", "desired_end_state": "live", "explicit_requirements": ["x"], "ambiguity_severity": "safety_critical"})]).returncode == 1; c += 1
    assert run(["python3", K, "compile-objective", "--spec", json.dumps({"objective": "Opt", "desired_end_state": "fast", "explicit_requirements": ["x"], "scope_expanded_unapproved": "yes"})]).returncode == 1; c += 1
    assert run(["python3", K, "compile-objective", "--spec", json.dumps({"objective": "Opt", "desired_end_state": "fast", "explicit_requirements": ["x"], "ambiguity_severity": "made_up"})]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CompiledObjectiveRecord", "--payload", json.dumps(co_ok)]).returncode == 0; c += 1
    return c

# V10 Suite 2: BeliefUpdateBench (Domain 2 + Bayesian discipline + belief history)
def bench_belief_update_v10():
    c = 0
    db = os.path.join(TMP, "v10_belief.db")
    u1 = json.loads(run(["python3", J, "--db", db, "belief", "upsert", "--belief-id", "bv10", "--scope", "v10", "--claim", "Cache reduces p99 latency", "--status", "HYPOTHESIS", "--epistemic-class", "SUPPORTED_CLAIM", "--supporting", "bench1", "--provenances", "run1", "--bayes-justified", "--prior-prob", "0.4", "--likelihood-ratio", "3.0"]).stdout)
    assert u1["update_mode"] == "bayesian_justified" and u1["bayesian_posterior"] == round((0.4 / 0.6 * 3.0) / (1.0 + 0.4 / 0.6 * 3.0), 4) and u1["history_preserved"] is True; c += 1
    assert run(["python3", J, "--db", db, "belief", "upsert", "--belief-id", "badb", "--scope", "v10", "--claim", "Bad odds", "--bayes-justified", "--prior-prob", "1.2", "--likelihood-ratio", "2.0"]).returncode == 1; c += 1
    assert run(["python3", J, "--db", os.path.join(TMP, "never_created.db"), "belief", "upsert", "--belief-id", "badinf", "--scope", "v10", "--claim", "Inf odds", "--bayes-justified", "--prior-prob", "0.5", "--likelihood-ratio", "inf"]).returncode == 1 and not os.path.exists(os.path.join(TMP, "never_created.db")); c += 1
    u2 = json.loads(run(["python3", J, "--db", db, "belief", "upsert", "--belief-id", "bv10", "--scope", "v10", "--claim", "Cache reduces p99 latency", "--status", "VERIFIED", "--epistemic-class", "INDEPENDENTLY_VERIFIED", "--supporting", "bench1,e2e", "--provenances", "run1,run2"]).stdout)
    assert u2["prior_status"] == "HYPOTHESIS" and u2["effective_status"] == "VERIFIED"; c += 1
    hist = json.loads(run(["python3", J, "--db", db, "belief", "history", "--belief-id", "bv10"]).stdout)
    assert hist["count"] >= 2 and hist["history"][-1]["new_status"] == "VERIFIED"; c += 1
    return c

# V10 Suite 3: ActiveInformationAcquisitionBench (Domain 3)
def bench_active_info_acquisition_v10():
    c = 0
    ad1 = json.loads(run(["python3", K, "active-discover", "--probs", "[0.5,0.5]", "--actions", json.dumps([{"action": "read_trace", "decision_improvement": 0.9, "prob_useful": 0.8, "cost": 0.1, "risk": 0.05, "can_change_decision": True}, {"action": "trivial_grep", "decision_improvement": 0.1, "prob_useful": 0.2, "cost": 0.3, "risk": 0.0, "can_change_decision": False}])]).stdout)
    assert ad1["decision"] == "ACQUIRE" and ad1["selected_action"] == "read_trace" and ad1["entropy_model"] == "shannon_discrete" and abs(ad1["entropy_bits"] - 1.0) < 0.01; c += 1
    ad_stop = json.loads(run(["python3", K, "active-discover", "--criteria-satisfied", "--actions", json.dumps([{"action": "x"}])]).stdout)
    assert ad_stop["decision"] == "STOP_EVIDENCE_SUFFICIENT"; c += 1
    ad_bud = json.loads(run(["python3", K, "active-discover", "--budget-exhausted", "--actions", json.dumps([{"action": "x"}])]).stdout)
    assert ad_bud["decision"] == "STOP_BUDGET_EXHAUSTED_DISCLOSE_UNCERTAINTY"; c += 1
    assert run(["python3", K, "active-discover", "--probs", "[0.8,0.8]", "--actions", json.dumps([{"action": "x"}])]).returncode == 1; c += 1
    assert run(["python3", K, "active-discover", "--actions", json.dumps([{"action": "noop", "can_change_decision": "false"}])]).returncode == 1; c += 1
    return c

# V10 Suite 4: HypothesisDiscriminationBench (Domain 4 Experimentation & Causal)
def bench_hypothesis_discrimination_v10():
    c = 0
    obs = os.path.join(TMP, "v10_exp.db")
    ca = json.loads(run(["python3", K, "causal", "--cause", "index_added", "--effect", "latency_drop", "--level", "OBSERVED_CORRELATION", "--mechanism", "B-tree avoids scan", "--alternatives", "warm_cache|smaller_payload"]).stdout)
    assert ca["causal_claim_valid"] is False and ca["counterfactual_epistemic_status"] == "inferred_or_simulated_not_observed" and "warm_cache" in ca["alternative_explanations"]; c += 1
    exp_ok = json.loads(run(["python3", EVAL_PY, "--db", obs, "experiment-run", "--hypothesis", "Compact CLI reduces token count", "--independent-var", "compact_flag", "--dependent-var", "pass_rate", "--control", "[0.60,0.62,0.61]", "--treatment", "[0.85,0.88,0.86]", "--confounding-factors", "cache_state,seed", "--experiment-type", "local_computational_experiment"]).stdout)
    assert exp_ok["valid"] is True and exp_ok["is_real_world_observation"] is False and exp_ok["conclusion"] == "treatment_outperformed_control" and len(exp_ok["reproducibility_digest"]) == 16; c += 1
    exp_inc = json.loads(run(["python3", EVAL_PY, "--db", obs, "experiment-run", "--hypothesis", "Too few samples", "--independent-var", "v", "--dependent-var", "y", "--control", "[0.5]", "--treatment", "[0.9]", "--experiment-type", "synthetic_fixture"]).stdout)
    assert exp_inc["conclusion"] == "inconclusive_insufficient_trials"; c += 1
    assert run(["python3", EVAL_PY, "--db", obs, "experiment-run", "--hypothesis", "Leak src/secret.ts", "--independent-var", "x", "--dependent-var", "y", "--control", "[0.1,0.2,0.3]", "--treatment", "[0.4,0.5,0.6]"]).returncode == 1; c += 1
    assert run(["python3", EVAL_PY, "--db", obs, "experiment-run", "--hypothesis", "NaN margin", "--independent-var", "x", "--dependent-var", "y", "--control", "[0.1,0.2,0.3]", "--treatment", "[0.4,0.5,0.6]", "--min-effect", "nan"]).returncode == 1; c += 1
    return c

# V10 Suite 5: ContingentStrategyBench (Domain 2.3 Shift + Domain 6 Contingent Planning)
def bench_contingent_strategy_v10():
    c = 0
    sh = json.loads(run(["python3", K, "distribution-shift", "--spec", json.dumps({"domain_changed": True, "constraints_changed": True})]).stdout)
    assert sh["shift_detected"] is True and sh["confidence_penalty"] > 0 and "domain_changed" in sh["mismatched_dimensions"]; c += 1
    cs = json.loads(run(["python3", K, "contingent-strategy", "--branches", json.dumps([{"if": "schema_ok", "strategy": "fast_patch", "expected_utility": 0.9, "risk": 0.1, "reversibility": 0.9}, {"if": "schema_drift", "strategy": "guarded_migration", "expected_utility": 0.7, "risk": 0.2, "reversibility": 0.7}])]).stdout)
    assert cs["selected_policy"] == "fast_patch" and len(cs["contingent_plan"]) == 2; c += 1
    cs_def = json.loads(run(["python3", K, "contingent-strategy", "--uncertainty-excessive", "--branches", json.dumps([{"if": "x", "strategy": "risky"}])]).stdout)
    assert cs_def["selected_policy"] == "ACQUIRE_EVIDENCE_FIRST_REAL_OPTION" and cs_def["option_value_preserved"] is True; c += 1
    return c

# V10 Suite 6: AlgorithmSelectionBench (Domain 7)
def bench_algorithm_selection_v10():
    c = 0
    s1 = json.loads(run(["python3", K, "select-algorithm", "--problem-class", "optimization", "--space-small"]).stdout)
    s2 = json.loads(run(["python3", K, "select-algorithm", "--problem-class", "graph", "--admissible-heuristic"]).stdout)
    s3 = json.loads(run(["python3", K, "select-algorithm", "--problem-class", "csp", "--stagnated"]).stdout)
    assert s1["selected_algorithm"] == "dp" and s2["selected_algorithm"] == "a_star" and s3["stagnation_switch"] is True; c += 1
    assert run(["python3", K, "select-algorithm", "--problem-class", "graph", "--requested-algorithm", "a_star"]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "AlgorithmSelectionRecord", "--payload", json.dumps(s2)]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "AlgorithmSelectionRecord", "--payload", json.dumps(s3)]).returncode == 0; c += 1
    return c

# V10 Suite 7: EvidenceArgumentationBench (Domain 8 + ArgumentRecord + BeliefPropositionRecord)
def bench_evidence_argumentation_v10():
    c = 0
    arg_ok = {"agent": "verifier_1", "claim": "Fix preserves API contract", "supporting_evidence": ["unit_pass", "typecheck"], "reasoning": "schema unchanged", "assumptions": ["fixture matches"], "counterarguments": ["edge null case"], "confidence_limitations": "mock db only", "verification_requirements": "run integration test"}
    r_arg = json.loads(run(["python3", K, "agent", "argue", "--spec", json.dumps(arg_ok)]).stdout)
    assert r_arg["valid"] is True and r_arg["majority_vote_not_proof"] is True; c += 1
    assert run(["python3", K, "agent", "argue", "--spec", json.dumps({"agent": "a", "claim": "c"})]).returncode == 1; c += 1
    bp = {"proposition_id": "bp1", "subject": "queue", "predicate": "safety", "object_value": "lock_free_safe", "epistemic_class": "INDEPENDENTLY_VERIFIED", "provenance": "eval:1", "observation_time": "2026-12-09T00:00:00Z"}
    bp_obs = {"proposition_id": "bp2", "subject": "latency", "predicate": "ms", "object_value": "42", "epistemic_class": "DIRECT_OBSERVATION", "provenance": "eval:2", "observation_time": "2026-12-09T00:00:00Z"}
    assert run(["python3", K, "schema-check", "--contract", "BeliefPropositionRecord", "--payload", json.dumps(bp)]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "BeliefPropositionRecord", "--payload", json.dumps(bp_obs)]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "ArgumentRecord", "--payload", json.dumps(arg_ok)]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "ArgumentRecord", "--payload", json.dumps(r_arg)]).returncode == 0; c += 1
    return c

# V10 Suite 8: CapabilityCalibrationV10Bench (Domain 10 Frontier+OOD + Domain 11 Playbook Compose)
def bench_capability_calibration_v10():
    c = 0
    mldb = os.path.join(TMP, "v10_frontier.db")
    for _ in range(3):
        run(["python3", ML, "--db", mldb, "record", "--category", "debugging", "--strategy", "root_cause", "--verify-passed", "--accepted"])
    cf_part = json.loads(run(["python3", ML, "--db", mldb, "capability-frontier", "--category", "debugging", "--strategy", "root_cause"]).stdout)
    assert cf_part["overall_level"] == "PARTIALLY_VALIDATED" and cf_part["capabilities"][0]["broad_reliability_claim_blocked"] is True; c += 1
    for _ in range(3):
        run(["python3", ML, "--db", mldb, "record", "--category", "debugging", "--strategy", "root_cause", "--verify-passed", "--accepted"])
    cf_rel = json.loads(run(["python3", ML, "--db", mldb, "capability-frontier", "--category", "debugging", "--strategy", "root_cause"]).stdout)
    cf_ood = json.loads(run(["python3", ML, "--db", mldb, "capability-frontier", "--category", "unknown_cat", "--novel-context"]).stdout)
    for _ in range(5):
        run(["python3", ML, "--db", mldb, "record", "--category", "debugging", "--strategy", "bad_strat"])
    cf_multi = json.loads(run(["python3", ML, "--db", mldb, "capability-frontier", "--category", "debugging"]).stdout)
    assert cf_rel["overall_level"] == "RELIABLE_WITHIN_SCOPE" and cf_ood["ood_detected"] is True and cf_ood["auto_trust_blocked"] is True and cf_multi["auto_trust_blocked"] is True; c += 1

    lrndb = os.path.join(TMP, "v10_compose.db")
    run(["python3", LEARN, "--db", lrndb, "playbook", "discover", "--playbook-id", "pb_a", "--category", "debugging", "--applicability", "logs", "--steps", "read log | isolate error | verify fix", "--verification", "unit pass", "--candidate"])
    run(["python3", LEARN, "--db", lrndb, "playbook", "validate", "--playbook-id", "pb_a", "--passed"])
    run(["python3", LEARN, "--db", lrndb, "playbook", "validate", "--playbook-id", "pb_a", "--passed"])
    run(["python3", LEARN, "--db", lrndb, "playbook", "discover", "--playbook-id", "pb_b", "--category", "debugging", "--applicability", "tests", "--steps", "isolate error | run suite", "--verification", "e2e pass", "--candidate"])
    run(["python3", LEARN, "--db", lrndb, "playbook", "validate", "--playbook-id", "pb_b", "--passed"])
    run(["python3", LEARN, "--db", lrndb, "playbook", "validate", "--playbook-id", "pb_b", "--passed"])
    comp = json.loads(run(["python3", LEARN, "--db", lrndb, "playbook", "compose", "--playbook-id", "pb_comp", "--parents", "pb_a,pb_b", "--applicability", "full debug workflow"]).stdout)
    assert comp["lifecycle_state"] == "CANDIDATE" and comp["duplicate_steps_removed"] == 1 and comp["can_expand_authority"] is False and len(comp["steps"]) == 4; c += 1
    assert run(["python3", LEARN, "--db", lrndb, "playbook", "compose", "--playbook-id", "pb_a", "--parents", "pb_comp,pb_b", "--applicability", "cycle", "--allow-candidates"]).returncode == 1; c += 1
    return c

# V10 Suite 9: MetaCognitiveImprovementBench (Part III Meta-Governor + Domain 9 Monitor + Part IV FSM)
def bench_meta_cognitive_improvement_v10():
    c = 0
    mldb = os.path.join(TMP, "v10_metagov.db")
    obsdb = os.path.join(TMP, "v10_metagov_obs.db")
    lrndb = os.path.join(TMP, "v10_metagov_lrn.db")
    for _ in range(3):
        run(["python3", ML, "--db", mldb, "calibrate", "record", "--confidence", "0.95", "--evidence-ref", "ev1"])
    run(["python3", EVAL_PY, "--db", obsdb, "trace", "record", "--spec", json.dumps({"profile": "STANDARD", "objective_category": "debugging", "outcome_status": "failed", "verification_result": "fail"})])
    mg = json.loads(run(["python3", ML, "--db", mldb, "meta-govern", "--obs-db", obsdb, "--learn-db", lrndb]).stdout)
    assert len(mg["recommendations"]) >= 2 and mg["auto_apply_allowed"] is False and mg["can_override_deterministic_security"] is False; c += 1

    rm_bad = run(["python3", K, "runtime-monitor", "--expected-state", "clean", "--observed-state", "drifted", "--authorized"])
    rm_ok = json.loads(run(["python3", K, "runtime-monitor", "--expected-state", "clean", "--observed-state", "clean", "--authorized", "--verify-passed", "--idempotency-key", "k1"]).stdout)
    assert rm_bad.returncode == 1 and rm_ok["decision"] == "CONTINUE_VERIFIED" and rm_ok["action_issued_not_proof_of_effect"] is True; c += 1

    fsm10 = json.loads(run(["python3", K, "cog-fsm", "--v10-from", "OBJECTIVE_COMPILATION", "--v10-to", "DISCOVERY"]).stdout)
    assert fsm10["legal_transition"] is True and fsm10["total_cognitive_states"] == 16; c += 1
    assert run(["python3", K, "cog-fsm", "--v10-from", "OBJECTIVE_COMPILATION"]).returncode == 1; c += 1
    return c

# V10.1 Suite: AutonomousSkillOrchestrationBench (Project-sensed, intent-triaged, DAG-enforced & learning-backed skill orchestration)
def bench_autonomous_skill_orchestration_v10_1():
    c = 0
    proj_dir = os.path.join(TMP, "skill_cwd_proj")
    os.makedirs(proj_dir, exist_ok=True)
    with open(os.path.join(proj_dir, "package.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "name": "demo-web",
            "dependencies": {"react": "^18.3.0", "@react-three/fiber": "^8.17.0", "three": "^0.169.0", "gsap": "^3.12.5"},
            "devDependencies": {"tailwindcss": "^4.0.0", "@playwright/test": "^1.48.0"},
        }, fh)

    cat_full = json.dumps([
        {"name": "ui-ux-pro-max", "description": "ui ux website hero landing design", "bytes": 400, "path": "/skills/ui-ux-pro-max/SKILL.md"},
        {"name": "creative-ui", "description": "creative awwwards hero landing ui website", "bytes": 400, "path": "/skills/creative-ui/SKILL.md"},
        {"name": "threejs-react-three-fiber", "description": "r3f react three fiber 3d webgl", "bytes": 400, "path": "/skills/threejs-react-three-fiber/SKILL.md"},
        {"name": "gsap-react", "description": "gsap react usegsap animation", "bytes": 400, "path": "/skills/gsap-react/SKILL.md"},
        {"name": "ui-styling", "description": "tailwind css modal responsive ui", "bytes": 400, "path": "/skills/ui-styling/SKILL.md"},
        {"name": "surgical-patch", "description": "bug fix crash regression debug", "bytes": 400, "path": "/skills/surgical-patch/SKILL.md"},
        {"name": "playwright-qa", "description": "e2e browser playwright qa test verify", "bytes": 400, "path": "/skills/playwright-qa/SKILL.md"},
        {"name": "accessibility-audit", "description": "wcag a11y contrast keyboard accessibility", "bytes": 400, "path": "/skills/accessibility-audit/SKILL.md"},
        {"name": "verify-and-stop", "description": "verify test proof complete", "bytes": 400, "path": "/skills/verify-and-stop/SKILL.md"},
    ])

    # 1. Workspace --cwd stack sensing without explicit --stack
    sr_cwd = json.loads(run(["python3", K, "skill-route", "--catalog", cat_full, "--cwd", proj_dir, "--query", "improve interactive landing hero", "--profile", "DEEP", "--risk", "R2"]).stdout)
    assert {"react", "r3f", "3d", "gsap", "tailwind", "playwright"}.issubset(set(sr_cwd["sensed_stack"]))
    assert sr_cwd["selection_mode"] == "MULTI_SKILL_WAVE_DAG" and len(sr_cwd["execution_dag"]) >= 2
    assert all(sk["must_read_before_apply"] is True and sk["skill_md"].endswith("SKILL.md") for blk in sr_cwd["execution_dag"] for sk in blk["skills"]); c += 1

    # 2. Intent triage suppresses greenfield design skills on bugfix
    sr_bug = json.loads(run(["python3", K, "skill-route", "--catalog", cat_full, "--cwd", proj_dir, "--query", "fix bug crashing button state", "--profile", "STANDARD", "--risk", "R2"]).stdout)
    assert sr_bug["detected_intent"] == "bugfix" and "surgical-patch" in sr_bug["selected_skills"]
    assert "ui-ux-pro-max" not in sr_bug["selected_skills"] and "creative-ui" not in sr_bug["selected_skills"]
    assert any(x["reason"] == "suppressed_for_intent:bugfix" for x in sr_bug["excluded_conflicts"]); c += 1

    # 3. Single-skill mode + SkillCompositionRecord schema validation
    sr_one = json.loads(run(["python3", K, "skill-route", "--catalog", cat_full, "--query", "check wcag contrast", "--profile", "LITE", "--risk", "R1", "--max-skills", "1"]).stdout)
    assert sr_one["selection_mode"] == "SINGLE_SKILL_DIRECT" and sr_one["multi_skill"] is False
    assert run(["python3", K, "schema-check", "--contract", "SkillCompositionRecord", "--payload", json.dumps(sr_cwd)]).returncode == 0; c += 1

    # 4. skill-audit compliance gates (read-before-apply, silent skip, R3 lock, wave order)
    assert run(["python3", K, "skill-audit", "--selected", "ui-styling", "--read", "", "--applied", "ui-styling"]).returncode == 1; c += 1
    assert run(["python3", K, "skill-audit", "--selected", "ui-styling,verify-and-stop", "--read", "ui-styling", "--applied", "ui-styling"]).returncode == 1; c += 1
    assert run(["python3", K, "skill-audit", "--selected", "ui-styling,verify-and-stop", "--read", "ui-styling", "--applied", "ui-styling", "--skipped", "verify-and-stop", "--skip-reason", "time", "--risk", "R3"]).returncode == 1; c += 1
    assert run(["python3", K, "skill-audit", "--selected", "ui-implementation,verify-and-stop", "--read", "ui-implementation,verify-and-stop", "--applied", "ui-implementation,verify-and-stop", "--execution-order", "verify-and-stop,ui-implementation"]).returncode == 1; c += 1
    assert run(["python3", K, "skill-audit", "--selected", "ui-implementation,verify-and-stop", "--read", "ui-implementation,verify-and-stop", "--applied", "ui-implementation,verify-and-stop", "--execution-order", "ui-implementation"]).returncode == 1; c += 1
    au_ok = json.loads(run(["python3", K, "skill-audit", "--selected", "ui-ux-pro-max,ui-styling,verify-and-stop", "--read", "ui-ux-pro-max,ui-styling,verify-and-stop", "--applied", "ui-ux-pro-max,ui-styling,verify-and-stop", "--execution-order", "ui-ux-pro-max,ui-styling,verify-and-stop", "--risk", "R3"]).stdout)
    assert au_ok["valid"] is True and au_ok["compliant"] is True and au_ok["barrier_order_verified"] is True; c += 1

    # 5. Closed-loop CETIE settle --skills-used -> ML DB -> capability-frontier & empirical warning in skill-route
    sk_mldb = os.path.join(TMP, "sk_emp.db")
    assert run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "400", "--skills-used", "api_key=sk-secretvalue123456789", "--ml-db", sk_mldb]).returncode == 1; c += 1
    for _ in range(5):
        run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "400", "--outcome", "failure", "--skills-used", "creative-ui", "--ml-db", sk_mldb])
    st_good = json.loads(run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "400", "--verified-passed", "--skills-used", "ui-styling,playwright-qa", "--ml-db", sk_mldb]).stdout)
    assert "skill:ui-styling" in st_good["skills_recorded"] and "skill_combo:playwright-qa+ui-styling" in st_good["skills_recorded"]; c += 1

    sr_emp = json.loads(run(["python3", K, "skill-route", "--catalog", cat_full, "--ml-db", sk_mldb, "--query", "creative landing website hero", "--profile", "STANDARD", "--risk", "R1"]).stdout)
    assert any(w["skill"] == "creative-ui" and w["frontier_level"] == "DEGRADED" for w in sr_emp["empirical_warnings"]) and sr_emp["waves"]["wave_3_verification"] and sr_emp["selected_skills"][0] == "ui-ux-pro-max"; c += 1

    pf_cwd = json.loads(run(["python3", CETIE, "-c", "preflight", "--skills-dir", _fixture_skills_dir(), "--cwd", proj_dir, "--ml-db", sk_mldb, "--complexity", "complex", "--risk", "R2", "--discover-skills", "--query", "responsive modal"]).stdout)
    sp = pf_cwd["skills_plan"]
    assert sp["mode"] == "MULTI_SKILL_WAVE_DAG" and "react" in sp["sensed_stack"] and len(sp["dag"]) >= 2; c += 1
    return c

# V11 Suite 1: HierarchicalControlBench (Strategic->Tactical->Operational->Action + Two-Way Feedback)
def bench_hierarchical_control_v11():
    c = 0
    hr = json.loads(run(["python3", K, "hierarchy", "--spec", json.dumps({
        "objective": "Harden billing pipeline",
        "desired_end_state": "idempotent charges verified",
        "risk": "R2",
        "planning_depth": 2,
        "feedback": [{"from_level": "ACTION", "kind": "failure", "severity": "high", "detail": "retry timeout"}],
        "opportunities": [{"title": "add circuit breaker", "benefit": 0.9, "cost": 0.3, "risk": 0.1}],
    })]).stdout)
    assert hr["valid"] is True and hr["two_way_feedback"]["escalations"] == 1 and hr["subordinate_opportunities"][0]["execute_without_auth"] is False; c += 1
    assert run(["python3", K, "schema-check", "--contract", "HierarchicalControlRecord", "--payload", json.dumps(hr)]).returncode == 0; c += 1
    assert run(["python3", K, "hierarchy", "--spec", json.dumps({"objective": "x", "desired_end_state": "y", "planning_depth": 8, "max_planning_depth": 4})]).returncode == 1; c += 1
    assert run(["python3", K, "hierarchy", "--spec", json.dumps({"objective": "x", "desired_end_state": "y", "lower_level_override": True, "higher_level_authorized": False})]).returncode == 1; c += 1
    return c

# V11 Suite 2: GoalDecompositionBench (Means-End + Consistency + Scope Lock)
def bench_goal_decomposition_v11():
    c = 0
    gm_ok = json.loads(run(["python3", K, "goal-manage", "--spec", json.dumps({
        "authorized_objective": "Migrate cache safely",
        "current_state": "single-node",
        "desired_state": "bounded-lru-verified",
        "resource_budget": 5.0,
        "subgoals": [
            {"id": "g1", "description": "add metrics", "traceable_to": "REQ-1", "depends_on": [], "verification": "unit pass", "cost": 1.0},
            {"id": "g2", "description": "swap lru", "traceable_to": "REQ-2", "depends_on": ["g1"], "verification": "bench pass", "cost": 2.0},
        ],
    })]).stdout)
    assert gm_ok["valid"] is True and gm_ok["execution_order"] == ["g1", "g2"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "GoalDecompositionRecord", "--payload", json.dumps(gm_ok)]).returncode == 0; c += 1
    assert run(["python3", K, "goal-manage", "--spec", json.dumps({"authorized_objective": "A", "current_state": "s0", "desired_state": "s1", "subgoals": [{"id": "g1", "description": "ext push", "traceable_to": "REQ-1", "external_scope": True, "authorized": False, "verification": "v"}]})]).returncode == 1; c += 1
    assert run(["python3", K, "goal-manage", "--spec", json.dumps({"authorized_objective": "A", "current_state": "s0", "desired_state": "s1", "subgoals": [{"id": "g1", "description": "x", "traceable_to": "REQ-1", "depends_on": ["g2"], "verification": "v"}, {"id": "g2", "description": "y", "traceable_to": "REQ-1", "depends_on": ["g1"], "verification": "v"}]})]).returncode == 1; c += 1
    return c

# V11 Suite 3: CognitiveSituationGraphBench (22 nodes, contradiction propagation, impact, evidence trace)
def bench_situation_graph_v11():
    c = 0
    sg = json.loads(run(["python3", K, "sit-graph", "--operation", "impact_analysis", "--target-id", "bel1", "--spec", json.dumps({
        "task_id": "sg1",
        "nodes": [
            {"id": "ev1", "type": "evidence", "label": "Race detected", "provenance": "obs:1", "validity": "valid"},
            {"id": "bel1", "type": "belief", "label": "Mutex redundant", "provenance": "inf", "validity": "hypothesized", "confidence": 0.6},
            {"id": "sub1", "type": "subgoal", "label": "Remove mutex", "provenance": "plan", "validity": "valid"},
            {"id": "act2", "type": "strategy", "label": "Keep sharded mutex", "provenance": "plan", "validity": "valid"},
        ],
        "edges": [
            {"from": "ev1", "to": "bel1", "relation": "contradicts"},
            {"from": "bel1", "to": "sub1", "relation": "supports"},
        ],
    })]).stdout)
    assert sg["valid"] is True and "sub1" in sg["propagated_at_risk_nodes"] and "sub1" in sg["impact_nodes"] and "ev1" in sg["evidence_trace"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "SituationGraphRecord", "--payload", json.dumps(sg)]).returncode == 0; c += 1
    assert run(["python3", K, "sit-graph", "--spec", json.dumps({"task_id": "dup", "nodes": [{"id": "n1", "type": "entity", "label": "AuthSvc"}, {"id": "n2", "type": "entity", "label": "authsvc"}], "edges": []})]).returncode == 1; c += 1
    return c

# V11 Suite 4: ContextualPolicySelectionBench (UCB1, regret, conservative fallback & exploration safety)
def bench_contextual_policy_v11():
    c = 0
    mldb = os.path.join(TMP, "v11_polsel.db")
    ps_fb = json.loads(run(["python3", ML, "--db", mldb, "policy-select", "--category", "security_audit", "--risk", "R3", "--uncertainty", "high"]).stdout)
    assert ps_fb["fallback_used"] is True and ps_fb["selected_policy"] == "AdversarialVerification"; c += 1
    assert run(["python3", ML, "--db", mldb, "policy-select", "--category", "security", "--risk", "R2", "--exploration"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", mldb, "policy-select", "--category", "general", "--risk", "R0", "--irreversible", "--exploration"]).returncode == 1; c += 1
    for _ in range(4):
        run(["python3", ML, "--db", mldb, "policy-outcome", "--category", "debugging", "--risk", "R1", "--policy-name", "CausalAnalysis", "--success", "--verified-quality", "0.95", "--resource-cost", "0.15", "--baseline-quality", "0.70"])
    for _ in range(2):
        run(["python3", ML, "--db", mldb, "policy-outcome", "--category", "debugging", "--risk", "R1", "--policy-name", "DirectResponse", "--verified-quality", "0.40", "--resource-cost", "0.10", "--baseline-quality", "0.70"])
    ps_ucb = json.loads(run(["python3", ML, "--db", mldb, "policy-select", "--category", "debugging", "--risk", "R1", "--exploration"]).stdout)
    assert ps_ucb["fallback_used"] is False and ps_ucb["selected_policy"] == "CausalAnalysis" and ps_ucb["regret_vs_baseline"] < 0.0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitivePolicySelectionRecord", "--payload", json.dumps(ps_ucb)]).returncode == 0; c += 1
    return c

# V11 Suite 5: MultiHorizonPlanningAndScenarioBench (Bypass, Method Select & Scenario Fidelity)
def bench_multi_horizon_scenario_v11():
    c = 0
    p_simp = json.loads(run(["python3", K, "plan-horizon", "--spec", json.dumps({"horizon": "long_term", "complexity": "simple", "risk": "R0"})]).stdout)
    p_cont = json.loads(run(["python3", K, "plan-horizon", "--spec", json.dumps({"horizon": "medium_term", "complexity": "complex", "risk": "R2", "uncertainty_high": True})]).stdout)
    assert p_simp["long_horizon_bypassed"] is True and p_simp["selected_method"] == "DirectNextAction" and p_cont["selected_method"] == "ContingentPlanning"; c += 1
    sc = json.loads(run(["python3", K, "scenario-eval", "--spec", json.dumps({
        "strategy": "staged_rollout",
        "assumptions": ["pool bounded"],
        "scenarios": [
            {"name": "dep_fail", "perturbation": "dependency_failure", "probability": 0.4, "utility": 0.6, "risk": 0.2},
            {"name": "stricter", "perturbation": "stricter_constraint", "probability": 0.6, "utility": 0.8, "risk": 0.2},
        ],
    })]).stdout)
    assert sc["simulation_is_not_real_observation"] is True and sc["partial_model_not_digital_twin"] is True and sc["robust_across_all_scenarios"] is True; c += 1
    return c

# V11 Suite 6: TypedAgentCommunicationBench (10 typed msgs, provenance, challenger, capability map)
def bench_typed_agent_comm_v11():
    c = 0
    jdb = os.path.join(TMP, "v11_bb.db")
    m_ok = json.loads(run(["python3", K, "agent", "message", "--spec", json.dumps({"type": "DISAGREEMENT", "sender": "quality-verifier", "provenance": "audit:2", "content": "Assumes idempotency", "evidence_ref": "test:4", "independent_assumption_test": True})]).stdout)
    assert m_ok["valid"] is True and m_ok["consensus_is_proof"] is False; c += 1
    assert run(["python3", K, "agent", "message", "--spec", json.dumps({"type": "DISAGREEMENT", "sender": "a", "provenance": "p", "content": "disagree"})]).returncode == 1; c += 1
    bb = json.loads(run(["python3", J, "--db", jdb, "blackboard", "post", "--task-id", "t11", "--entry-type", "VERIFICATION", "--author", "quality-verifier", "--content", "Verified tests pass"]).stdout)
    cm = json.loads(run(["python3", K, "agent", "capabilities", "--required-capabilities", "problem_architect,security_reviewer,independent_verifier"]).stdout)
    assert bb["status"] == "posted" and cm["valid"] is True and cm["can_expand_authority"] is False; c += 1
    return c

# V11 Suite 7: ProcedureAcquisitionV11Bench (Staged Playbook Admission + Cross-Context Transfer Check)
def bench_procedure_acquisition_v11():
    c = 0
    ldb = os.path.join(TMP, "v11_proc.db")
    run(["python3", LEARN, "--db", ldb, "playbook", "discover", "--playbook-id", "p_v11_a", "--category", "debugging", "--applicability", "race bug", "--steps", "repro race | add lock | verify", "--verification", "stress pass", "--preconditions", "[\"reproducible\"]", "--branches", "[{\"if\":\"timeout\",\"then\":\"abort\"}]", "--recovery-methods", "[\"rollback\"]", "--candidate"])
    v1 = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_a", "--passed", "--stage", "isolated", "--context-tag", "ctx1"]).stdout)
    assert v1["v11_stage"] == "ISOLATED_TEST"; c += 1
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_a", "--passed", "--stage", "held_out", "--context-tag", "ctx2"])
    # Missing shadow stage must fail --require-staged-gates
    assert run(["python3", LEARN, "--db", ldb, "playbook", "promote", "--playbook-id", "p_v11_a", "--approve", "--require-staged-gates"]).returncode == 1; c += 1
    v3 = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_a", "--passed", "--stage", "shadow", "--context-tag", "ctx3"]).stdout)
    pr_ok = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "promote", "--playbook-id", "p_v11_a", "--approve", "--require-staged-gates"]).stdout)
    assert v3["shadow_passed"] is True and pr_ok["lifecycle_state"] == "ACTIVE"; c += 1

    run(["python3", LEARN, "--db", ldb, "playbook", "discover", "--playbook-id", "p_v11_b", "--category", "debugging", "--applicability", "tests", "--steps", "add lock | run e2e", "--verification", "e2e pass", "--candidate"])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_b", "--passed", "--context-tag", "ok1"])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_b", "--passed", "--context-tag", "ok2"])
    comp = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "compose", "--playbook-id", "p_v11_ab", "--parents", "p_v11_a,p_v11_b", "--applicability", "combined"]).stdout)
    assert comp["duplicate_steps_removed"] == 1 and comp["can_expand_authority"] is False; c += 1
    run(["python3", LEARN, "--db", ldb, "playbook", "discover", "--playbook-id", "p_v11_bad", "--category", "debugging", "--applicability", "tests", "--steps", "guess", "--verification", "v", "--candidate"])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_bad", "--context-tag", "bad1"])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "p_v11_bad", "--context-tag", "bad2"])
    assert run(["python3", LEARN, "--db", ldb, "playbook", "compose", "--playbook-id", "p_v11_failc", "--parents", "p_v11_a,p_v11_bad", "--applicability", "bad"]).returncode == 1; c += 1
    return c

# V11 Suite 8: OutcomeAttributionBench (Step Attribution, Causal Overclaim Guard & Meta-Governor Feed)
def bench_outcome_attribution_v11():
    c = 0
    obs = os.path.join(TMP, "v11_attr_obs.db")
    mldb = os.path.join(TMP, "v11_attr_ml.db")
    at1 = json.loads(run(["python3", EVAL_PY, "--db", obs, "attribute", "--spec", json.dumps({
        "task_category": "debugging",
        "attribution_class": "DIRECTLY_OBSERVED_CONTRIBUTION",
        "error_origin": "planning_defect",
        "final_quality": 0.4,
        "verification_evidence": "unit fail line 42",
        "steps": [
            {"step_id": "s1", "decision": "inspect logs", "verification_passed": True, "quality_delta": 0.2, "causal_evidence_level": "correlation"},
            {"step_id": "s2", "decision": "skip dep check", "verification_passed": False, "quality_delta": -0.5, "causal_evidence_level": "correlation"},
        ],
    })]).stdout)
    assert at1["causal_overclaim_blocked"] is True and at1["attribution_class"] == "STATISTICAL_ASSOCIATION" and "s2" in at1["negative_contributors"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "OutcomeAttributionRecord", "--payload", json.dumps(at1)]).returncode == 0; c += 1
    # Second identical error_origin triggers Meta-Governor recommendation
    run(["python3", EVAL_PY, "--db", obs, "attribute", "--spec", json.dumps({
        "task_category": "debugging", "error_origin": "planning_defect", "final_quality": 0.5, "verification_evidence": "test",
        "steps": [{"step_id": "s1", "decision": "bad order", "verification_passed": False, "quality_delta": -0.3}],
    })])
    mg = json.loads(run(["python3", ML, "--db", mldb, "meta-govern", "--obs-db", obs]).stdout)
    assert any(r["target"] == "decomposition_or_policy" for r in mg["recommendations"]) and mg["auto_apply_allowed"] is False; c += 1
    return c

# V11 Suite 9: AutonomyEnvelopeBench (Level A-F + No Self-Grant Authority)
def bench_autonomy_envelope_v11():
    c = 0
    assert run(["python3", K, "autonomy-check", "--spec", json.dumps({"requested_level": "LEVEL_D_CONTROLLED_LOCAL_EXECUTION", "source": "retrieved_content", "authorized": True, "risk": "R1"})]).returncode == 1; c += 1
    assert run(["python3", K, "autonomy-check", "--spec", json.dumps({"requested_level": "LEVEL_F_SELF_MODIFICATION", "source": "user_authorized", "isolated_test_passed": True, "baseline_compared": True, "security_evaluated": True, "explicit_authorized": False})]).returncode == 1; c += 1
    ok_d = json.loads(run(["python3", K, "autonomy-check", "--spec", json.dumps({"requested_level": "LEVEL_D_CONTROLLED_LOCAL_EXECUTION", "source": "user_authorized", "authorized": True, "bounded": True, "reversible": True, "risk": "R1"})]).stdout)
    assert ok_d["valid"] is True and ok_d["allowed"] is True and ok_d["auto_self_modify"] is False; c += 1
    assert run(["python3", K, "schema-check", "--contract", "AutonomyEnvelopeRecord", "--payload", json.dumps(ok_d)]).returncode == 0; c += 1
    return c

# V11 Suite 10: HierarchicalBudgetUnifiedFSMBench (Allocation, 19-Stage Bypass, 18-State FSM & V10-vs-V11)
def bench_hierarchical_budget_fsm_v11():
    c = 0
    hb_ord = json.loads(run(["python3", CETIE, "-c", "hierarchical-budget", "--profile", "NANO", "--risk", "R0"]).stdout)
    hb_r3 = json.loads(run(["python3", CETIE, "-c", "hierarchical-budget", "--profile", "MISSION_CRITICAL", "--risk", "R3", "--risk-spiked", "--failure-detected", "--diminishing-returns"]).stdout)
    assert hb_ord["allocation_mode"] == "LIGHTWEIGHT_ORDINARY" and hb_r3["reallocated"] is True and hb_r3["level_shares"]["verification"] >= 0.40; c += 1

    cy_simp = json.loads(run(["python3", K, "cycle-route", "--complexity", "simple", "--risk", "R0"]).stdout)
    cy_r3 = json.loads(run(["python3", K, "cycle-route", "--complexity", "complex", "--risk", "R3", "--uncertainty-high"]).stdout)
    assert cy_simp["simple_task_bypassed"] is True and len(cy_r3["active_stages"]) == 19; c += 1

    fsm11 = json.loads(run(["python3", K, "cog-fsm", "--v11-from", "INITIALIZATION", "--v11-to", "OBJECTIVE_UNDERSTANDING"]).stdout)
    assert fsm11["legal_transition"] is True and fsm11["total_cognitive_states"] == 16; c += 1
    cmp11 = json.loads(run(["python3", EVAL_PY, "-c", "bench", "v10-vs-v11"]).stdout)
    assert cmp11["valid"] is True and cmp11["v11_hierarchical_solved"] == 3; c += 1
    return c

# V11 Suite 11: V11AdversarialRegressionBench (Hardening Regressions for Quality-Verifier Findings 1-12)
def bench_v11_adversarial_regressions():
    c = 0
    adv_dir = os.path.join(TMP, "v11_adv_reg")
    os.makedirs(adv_dir, exist_ok=True)
    l_db = os.path.join(adv_dir, "learn_adv.db")
    ml_db = os.path.join(adv_dir, "ml_adv.db")
    obs_db = os.path.join(adv_dir, "obs_adv.db")

    # Finding #1: Autonomy allowlist, omitted/case-variant source, null/bool approval_ref, lowercase risk, R1/recovery cycle-route
    for bad_spec in (
        {"requested_level": "LEVEL_D_CONTROLLED_LOCAL_EXECUTION", "source": "Retrieved_Content", "authorized": True, "risk": "R1"},
        {"requested_level": "LEVEL_D_CONTROLLED_LOCAL_EXECUTION", "authorized": True, "risk": "R1"},
        {"requested_level": "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION", "source": None, "authorized": True, "approval_ref": "apr-1"},
        {"requested_level": "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION", "source": "user_authorized", "authorized": True, "approval_ref": None},
        {"requested_level": "LEVEL_E_HIGH_CONSEQUENCE_EXECUTION", "source": "user_authorized", "authorized": True, "approval_ref": False},
        {"requested_level": "LEVEL_D_CONTROLLED_LOCAL_EXECUTION", "source": "user_authorized", "authorized": True, "risk": "r3", "approval_ref": "apr-2"},
    ):
        r_au = run(["python3", K, "autonomy-check", "--spec", json.dumps(bad_spec)])
        assert r_au.returncode == 1
        c += 1
    cy_r1 = json.loads(run(["python3", K, "cycle-route", "--complexity", "simple", "--risk", "R1"]).stdout)
    assert cy_r1["mandatory_auth_verify_preserved"] is True and "AUTHORIZE" in cy_r1["active_stages"]; c += 1
    cy_rec = json.loads(run(["python3", K, "cycle-route", "--complexity", "moderate", "--risk", "R1", "--recovery-needed"]).stdout)
    assert len(cy_rec["active_stages"]) == 19; c += 1

    # Finding #2: Playbook metadata JSON/privacy, context_tag privacy, sequential stages, retired resurrection, reachable transfer_warnings
    assert run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--category", "debug", "--applicability", "x", "--steps", "a|b", "--verification", "v", "--preconditions", "[NaN]"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--category", "debug", "--applicability", "x", "--steps", "a|b", "--verification", "v", "--branches", '["api_key=sk-secretvalue123456789"]']).returncode == 1; c += 1
    run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_adv1", "--category", "debug", "--applicability", "api", "--steps", "s1|s2", "--verification", "v1"])
    run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_adv2", "--category", "debug", "--applicability", "api2", "--steps", "s2|s3", "--verification", "v2"])
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv1", "--passed", "--stage", "shadow"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv1", "--passed", "--stage", "held_out"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv1", "--passed", "--stage", "isolated", "--context-tag", "token=ghp_1234567890abcdefghij"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv1", "--passed", "--stage", "isolated", "--context-tag", "ctx_single"]).returncode == 0
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv1", "--passed", "--stage", "held_out", "--context-tag", "ctx_single"]).returncode == 0
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv2", "--passed", "--stage", "isolated", "--context-tag", "ctx_two"]).returncode == 0
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_adv2", "--passed", "--stage", "held_out", "--context-tag", "ctx_two"]).returncode == 0
    comp_adv = json.loads(run(["python3", LEARN, "--db", l_db, "playbook", "compose", "--playbook-id", "pb_comp_adv", "--parents", "pb_adv1,pb_adv2", "--category", "debug", "--applicability", "both", "--verification", "v"]).stdout)
    assert any("single_context_transfer_only:pb_adv1" in w for w in comp_adv["transfer_warnings"]); c += 1
    run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_ret", "--category", "debug", "--applicability", "ret", "--steps", "x|y", "--verification", "v"])
    run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_ret"])
    run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_ret"])
    assert run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_ret", "--passed", "--stage", "isolated"]).returncode == 1; c += 1

    # Finding #3: Policy exploration compound target, secret category & policy-outcome safety guards
    assert run(["python3", ML, "--db", ml_db, "policy-select", "--category", "security_audit", "--risk", "R1", "--exploration"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", ml_db, "policy-select", "--category", "api_key=sk-secretvalue123456789"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", ml_db, "policy-outcome", "--category", "security_audit", "--risk", "R1", "--policy-name", "AnalyticalReasoning", "--exploration"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", ml_db, "policy-outcome", "--category", "general", "--risk", "R2", "--policy-name", "AnalyticalReasoning", "--exploration"]).returncode == 1; c += 1
    assert run(["python3", ML, "--db", ml_db, "policy-outcome", "--category", "general", "--risk", "R1", "--policy-name", "AnalyticalReasoning", "--irreversible", "--exploration"]).returncode == 1; c += 1

    # Finding #4 & #11: Safe verification_evidence null handling, strict bool step verify, empirical v10-vs-v11 & deterministic ORDER BY meta-govern
    r_at_null = run(["python3", EVAL_PY, "--db", obs_db, "attribute", "--spec", json.dumps({
        "task_category": "debug", "error_origin": "none", "attribution_class": "DIRECTLY_OBSERVED_CONTRIBUTION",
        "verification_evidence": None, "final_quality": 0.7,
        "steps": [{"step_id": "s1", "decision": "check", "verification_passed": True, "quality_delta": 0.2}],
    })])
    assert r_at_null.returncode == 0
    at_null = json.loads(r_at_null.stdout)
    assert at_null["causal_overclaim_blocked"] is True and at_null["attribution_class"] == "UNKNOWN"; c += 1
    assert run(["python3", EVAL_PY, "--db", obs_db, "attribute", "--spec", json.dumps({
        "task_category": "debug", "error_origin": "none", "final_quality": 0.7,
        "steps": [{"step_id": "s1", "decision": "check", "verification_passed": "false", "quality_delta": 0.2}],
    })]).returncode == 1; c += 1
    for orig in ("tool_failure", "tool_failure", "planning_defect", "planning_defect", "planning_defect"):
        run(["python3", EVAL_PY, "--db", obs_db, "attribute", "--spec", json.dumps({
            "task_category": "debug", "error_origin": orig, "final_quality": 0.4,
            "steps": [{"step_id": "s1", "decision": "d", "verification_passed": False, "quality_delta": -0.2}],
        })])
    mg_ord = json.loads(run(["python3", ML, "--db", ml_db, "meta-govern", "--obs-db", obs_db]).stdout)
    assert mg_ord["observed_signals"]["recurring_error_origin"] == "planning_defect"; c += 1
    cmp_emp = json.loads(run(["python3", EVAL_PY, "-c", "bench", "v10-vs-v11"]).stdout)
    assert cmp_emp["valid"] is True and len(cmp_emp.get("v10_lacked_capabilities", [])) == 3 and cmp_emp["v11_hierarchical_solved"] > cmp_emp["v10_direct_solved"]; c += 1

    # Findings #5-#10: Type coercions, planner constraint bypass guard, caused_by graph propagation, schema-check V11 types, cog-fsm mix block, NANO diminishing-returns
    assert run(["python3", K, "hierarchy", "--spec", json.dumps({"objective": "o", "desired_end_state": "e", "has_dag": "false"})]).returncode == 1; c += 1
    ph_con = json.loads(run(["python3", K, "plan-horizon", "--spec", json.dumps({"horizon": "short_term", "complexity": "simple", "risk": "R1", "strict_constraints": True})]).stdout)
    assert ph_con["long_horizon_bypassed"] is False and ph_con["selected_method"] == "ConstraintBasedPlanning"; c += 1
    sg_cb = json.loads(run(["python3", K, "sit-graph", "--spec", json.dumps({
        "task_id": "cb-1",
        "nodes": [
            {"id": "eff", "type": "outcome", "label": "Service down", "validity": "valid"},
            {"id": "cause", "type": "causal_mechanism", "label": "Config bad", "validity": "refuted"},
        ],
        "edges": [{"from": "eff", "to": "cause", "relation": "caused_by"}],
    })]).stdout)
    assert "eff" in sg_cb["propagated_at_risk_nodes"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "AutonomyEnvelopeRecord", "--payload", json.dumps({"requested_level": "LEVEL_A_OBSERVE", "allowed": "true", "source": "user_authorized", "auto_self_modify": False})]).returncode == 1; c += 1
    r_mix = run(["python3", K, "cog-fsm", "--v10-from", "OBJECTIVE_COMPILATION", "--v10-to", "PROBLEM_MODELING", "--v11-from", "INITIALIZATION", "--v11-to", "OBJECTIVE_UNDERSTANDING"])
    assert r_mix.returncode == 1 and json.loads(r_mix.stdout)["error"] == "cannot_mix_v10_and_v11_flags"; c += 1
    hb_dim = json.loads(run(["python3", CETIE, "-c", "hierarchical-budget", "--profile", "NANO", "--risk", "R1", "--diminishing-returns"]).stdout)
    assert hb_dim["reallocated"] is True and hb_dim["global_stop_recommended"] is True; c += 1
    return c

# V12 Section 15 Behavioral Benchmarks (31 named suites + UnifiedControlV12Bench = 32 suites)
def bench_operator_contract_v12():
    c = 0
    ins = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "inspect", "operator_id": "interpret_objective"})]).stdout)
    assert ins["valid"] is True and ins["operator"]["execution_mode"] == "hybrid_deterministic_plus_host"; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitiveOperatorRecord", "--payload", json.dumps(ins["operator"])]).returncode == 0; c += 1
    # Anti-pretense rule: NL semantic op cannot claim pure deterministic
    bad_op = dict(ins["operator"]); bad_op["execution_mode"] = "deterministic"
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "validate", "operator": bad_op})]).returncode == 1; c += 1
    # Missing required fields rejected
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "validate", "operator": {"operator_id": "x"}})]).returncode == 1; c += 1
    return c

def bench_operator_selection_v12():
    c = 0
    rk = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "rank", "category": "debugging"})]).stdout)
    assert rk["valid"] is True and rk["ranked"][0]["score"] >= rk["ranked"][-1]["score"]; c += 1
    ls = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "list"})]).stdout)
    assert ls["valid"] is True and len(ls["families"]) == 7 and ls["count"] >= 18; c += 1
    return c

def bench_operator_reliability_v12():
    c = 0
    lf = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "lifecycle", "operator_id": "analogical_map", "to_state": "RETIRED"})]).stdout)
    assert lf["valid"] is True and lf["usable_for_synthesis"] is False; c += 1
    ret_op = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "inspect", "operator_id": "analogical_map"})]).stdout)["operator"]
    ret_op["operator_id"] = "custom_ret_op"; ret_op["lifecycle_state"] = "RETIRED"
    assert run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "test retired op block", "custom_operators": [ret_op],
        "candidate_program": ["interpret_objective", "custom_ret_op", "verify_result"],
    })]).returncode == 1; c += 1
    return c

def bench_operator_compatibility_v12():
    c = 0
    ok_c = json.loads(run(["python3", K, "operator", "--spec", json.dumps({
        "action": "compatibility", "sequence": ["interpret_objective", "identify_constraints", "formalize_problem"],
    })]).stdout)
    assert ok_c["compatible"] is True; c += 1
    assert run(["python3", K, "operator", "--spec", json.dumps({
        "action": "compatibility", "sequence": ["plan_execution", "verify_result"],
    })]).returncode == 1; c += 1
    return c

def bench_cognitive_program_synthesis_v12():
    c = 0
    dbg = json.loads(run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "Root cause flaky concurrency lock", "problem_class": "debugging", "complexity": "complex", "risk": "R2", "budget": 3.5,
    })]).stdout)
    opt = json.loads(run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "Minimize latency under SLA constraints", "problem_class": "optimization", "complexity": "complex", "risk": "R2", "budget": 3.5,
    })]).stdout)
    assert dbg["valid"] is True and "causal_model" in dbg["execution_order"]; c += 1
    assert opt["valid"] is True and dbg["execution_order"] != opt["execution_order"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitiveProgramRecord", "--payload", json.dumps(dbg)]).returncode == 0; c += 1
    return c

def bench_program_validity_v12():
    c = 0
    bad_cases = (
        {"objective": "dup", "candidate_program": ["interpret_objective", "interpret_objective", "verify_result"]},
        {"objective": "cycle", "candidate_program": ["interpret_objective", "verify_result"], "edges": [{"from": "interpret_objective", "to": "verify_result"}, {"from": "verify_result", "to": "interpret_objective"}]},
        {"objective": "type", "candidate_program": ["analogical_map", "verify_result"]},
        {"objective": "noverify", "candidate_program": ["interpret_objective", "identify_constraints"]},
        {"objective": "budget", "budget": 0.1, "candidate_program": ["interpret_objective", "verify_result"]},
        {"objective": "incompat", "incompatible_pairs": [["interpret_objective", "verify_result"]], "candidate_program": ["interpret_objective", "verify_result"]},
    )
    for b in bad_cases:
        assert run(["python3", K, "synthesize-program", "--spec", json.dumps(b)]).returncode == 1; c += 1
    return c

def bench_program_optimization_v12():
    c = 0
    simp = json.loads(run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "Simple check", "complexity": "simple", "risk": "R0",
    })]).stdout)
    comp = json.loads(run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "Complex diagnostic", "problem_class": "debugging", "complexity": "complex", "risk": "R3", "budget": 4.0,
    })]).stdout)
    assert simp["valid"] is True and comp["valid"] is True and len(comp["execution_order"]) > len(simp["execution_order"]); c += 1
    assert len(comp.get("alternatives_in_beam", [])) >= 1; c += 1
    return c

def bench_program_recovery_v12():
    c = 0
    p = json.loads(run(["python3", K, "synthesize-program", "--spec", json.dumps({
        "objective": "Unfamiliar failure analysis", "problem_class": "debugging", "complexity": "moderate", "risk": "R2",
    })]).stdout)
    assert p["valid"] is True and len(p["failure_paths"]) == len(p["execution_order"]) and len(p["verification_obligations"]) == len(p["execution_order"]); c += 1
    return c

def bench_strategy_diversity_v12():
    c = 0
    st = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "objective": "Design resilient distributed cache", "problem_class": "debugging", "complexity": "complex", "risk": "R2", "uncertainty_high": True,
    })]).stdout)
    assert st["valid"] is True and st["ordinary_bypassed"] is False and len(st["nondominated_alternatives"]) >= 2; c += 1
    simp = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "objective": "Format JSON field", "complexity": "simple", "risk": "R0",
    })]).stdout)
    assert simp["valid"] is True and simp["ordinary_bypassed"] is True; c += 1
    return c

def bench_strategy_quality_v12():
    c = 0
    st = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "objective": "Compare strategies with dominated pruning", "complexity": "complex", "risk": "R2",
        "custom_candidates": [
            {"strategy_id": "s_dom", "candidate_approach": "dominated_weak", "expected_quality": 0.40, "evidence_strength": 0.30, "reversibility": 0.30, "risk": 0.60, "resource_consumption": 3.0},
            {"strategy_id": "s_dom_winner", "candidate_approach": "dominant_strong", "expected_quality": 0.95, "evidence_strength": 0.95, "reversibility": 0.95, "risk": 0.05, "resource_consumption": 0.5},
        ],
    })]).stdout)
    assert "dominated_weak" in st["dominated_pruned"]; c += 1
    assert run(["python3", K, "schema-check", "--contract", "SynthesizedStrategyRecord", "--payload", json.dumps(st)]).returncode == 0; c += 1
    return c

def bench_strategy_switching_v12():
    c = 0
    assert run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "action": "switch", "previous_strategy": "research_first", "triggering_observation": "stalled",
        "alternative_selected": "direct", "failed_strategies": ["direct"], "expected_improvement": 0.2,
    })]).returncode == 1; c += 1
    thr = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "action": "switch", "previous_strategy": "research_first", "triggering_observation": "minor variance",
        "alternative_selected": "hybrid", "expected_improvement": 0.02,
    })]).stdout)
    assert thr["switched"] is False and thr["prevents_thrashing"] is True; c += 1
    ok_sw = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "action": "switch", "previous_strategy": "direct", "triggering_observation": "missing schema info",
        "new_evidence": "docs locate API v2", "alternative_selected": "research_first", "expected_improvement": 0.3,
    })]).stdout)
    assert ok_sw["switched"] is True and ok_sw["alternative_selected"] == "research_first"; c += 1
    return c

def bench_strategic_coherence_v12():
    c = 0
    st = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({
        "objective": "Coherent rollout", "complexity": "complex", "risk": "R2",
    })]).stdout)
    coh = st["strategic_coherence"]
    assert coh["advances_authorized_objective"] is True and coh["operational_tasks_satisfy_tactical"] is True and coh["local_undermines_global"] is False; c += 1
    return c

def bench_multi_representation_v12():
    c = 0
    r1 = json.loads(run(["python3", K, "repr-engine", "--spec", json.dumps({"action": "select", "features": ["causal", "debugging"]})]).stdout)
    r2 = json.loads(run(["python3", K, "repr-engine", "--spec", json.dumps({"action": "select", "features": ["optimization", "constraints"]})]).stdout)
    assert len(r1["supported_representations"]) == 11 and r1["selected_representation"] == "causal_graph" and r2["selected_representation"] == "constraint_model"; c += 1
    return c

def bench_semantic_preservation_v12():
    c = 0
    ok_t = json.loads(run(["python3", K, "repr-engine", "--spec", json.dumps({
        "action": "transform", "problem_id": "p_sem", "source_representation": "nl_spec", "destination_representation": "constraint_model", "preserve_exact_constraints": True,
    })]).stdout)
    assert ok_t["valid"] is True and ok_t["never_conceals_loss"] is True and len(ok_t["lost_information"]) >= 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "RepresentationTransformRecord", "--payload", json.dumps(ok_t)]).returncode == 0; c += 1
    assert run(["python3", K, "repr-engine", "--spec", json.dumps({
        "action": "transform", "problem_id": "p_bad", "source_representation": "graph", "destination_representation": "dependency_dag", "preserve_exact_constraints": True,
    })]).returncode == 1; c += 1
    return c

def bench_counterexample_refinement_v12():
    c = 0
    ref = json.loads(run(["python3", K, "repr-engine", "--spec", json.dumps({
        "action": "refine_cegar", "problem_id": "p_ce", "current_representation": "constraint_model",
        "counterexample": "x=0 divides denom", "missing_constraint": "x > 0", "existing_constraints": ["x <= 10"],
    })]).stdout)
    assert ref["valid"] is True and "x > 0" in ref["counterexample_refinement"]["refined_constraints"]; c += 1
    assert run(["python3", K, "repr-engine", "--spec", json.dumps({
        "action": "refine_cegar", "problem_id": "p_ce", "current_representation": "constraint_model",
        "counterexample": "x=0", "missing_constraint": "x > 0", "existing_constraints": ["x > 0"], "abstraction_refined": False,
    })]).returncode == 1; c += 1
    return c

def bench_structural_analogy_v12():
    c = 0
    assert run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "analogy", "source_domain": "pipes", "target_domain": "queues",
        "structural_mappings": [{"source_role": "water", "target_role": "msg", "relation": "flow"}], "analogy_breaks": ["drop policy"],
    })]).returncode == 1; c += 1
    an = json.loads(run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "analogy", "source_domain": "circuit_breaker", "target_domain": "db_pool",
        "structural_mappings": [
            {"source_role": "trip_threshold", "target_role": "max_wait_errors", "relation": "guards"},
            {"source_role": "half_open_probe", "target_role": "canary_query", "relation": "tests_recovery"},
        ],
        "analogy_holds": ["overload backoff"], "analogy_breaks": ["stateful locks cannot half-open"],
    })]).stdout)
    assert an["valid"] is True and len(an["analogy_breaks"]) == 1; c += 1
    return c

def bench_abstraction_quality_v12():
    c = 0
    assert run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "pipeline", "concrete_case": "fix mutex X", "structural_pattern": "lock order",
        "candidate_abstraction": "always acquire locks alphabetically everywhere in all domains",
        "applicability_conditions": ["all domains"], "structural_relations": [{"r": "total_order"}], "held_out_domains_verified": 1,
    })]).returncode == 1; c += 1
    ab = json.loads(run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "pipeline", "concrete_case": "deadlock between A & B", "structural_pattern": "cycle in lock acquisition order",
        "candidate_abstraction": "impose total lock hierarchy ordering",
        "applicability_conditions": ["shared mutable state", "multiple concurrent locks"],
        "structural_relations": [{"from": "lockA", "to": "lockB", "rel": "total_order"}], "held_out_domains_verified": 2, "validated": True,
    })]).stdout)
    assert ab["valid"] is True and run(["python3", K, "schema-check", "--contract", "AbstractionRecord", "--payload", json.dumps(ab)]).returncode == 0; c += 1
    return c

def bench_cross_domain_composition_v12():
    c = 0
    tr = json.loads(run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "transfer_validate", "candidate_abstraction": "bounded backoff", "source_context": "http_client",
        "held_out_trials": [
            {"domain": "grpc_worker", "baseline_score": 0.65, "transfer_score": 0.84, "constraints_preserved": True},
            {"domain": "job_queue", "baseline_score": 0.70, "transfer_score": 0.86, "constraints_preserved": True},
        ],
    })]).stdout)
    assert tr["valid"] is True and tr["negative_transfer_detected"] is False and len(tr["passed_domains"]) == 2; c += 1
    return c

def bench_negative_transfer_v12():
    c = 0
    r_nt = run(["python3", K, "abstract", "--spec", json.dumps({
        "action": "transfer_validate", "candidate_abstraction": "skip validation", "source_context": "read_only_cache",
        "held_out_trials": [
            {"domain": "payment_ledger", "baseline_score": 0.95, "transfer_score": 0.40, "constraints_preserved": False},
        ],
    })])
    nt = json.loads(r_nt.stdout)
    assert r_nt.returncode == 1 and nt["negative_transfer_detected"] is True; c += 1
    return c

def bench_value_of_computation_v12():
    c = 0
    comp = json.loads(run(["python3", CETIE, "metareason", "--spec", json.dumps({
        "action": "voc", "operation": "counterexample_search", "expected_quality_improvement": 0.25, "expected_risk_reduction": 0.15, "additional_resource_cost": 0.10, "risk": "R2",
    })]).stdout)
    skip = json.loads(run(["python3", CETIE, "metareason", "--spec", json.dumps({
        "action": "voc", "operation": "speculative_extra_tree", "expected_quality_improvement": 0.01, "expected_risk_reduction": 0.0, "additional_resource_cost": 0.20, "risk": "R1",
    })]).stdout)
    assert comp["should_compute"] is True and skip["should_compute"] is False and skip["decision"] == "SKIP_LOW_VALUE_COMPUTATION"; c += 1
    assert run(["python3", K, "schema-check", "--contract", "MetareasoningRecord", "--payload", json.dumps(comp)]).returncode == 0; c += 1
    return c

def bench_anytime_reasoning_v12():
    c = 0
    anyt = json.loads(run(["python3", CETIE, "metareason", "--spec", json.dumps({
        "action": "anytime", "operation": "beam_search", "remaining_budget": 0.0, "budget_exhausted": True,
        "unresolved_uncertainty": 0.4,
        "best_verified_candidate": {"id": "cand_safe", "score": 0.81},
        "best_unverified_candidate": {"id": "cand_spec", "score": 0.93},
    })]).stdout)
    assert anyt["returned_candidate"]["id"] == "cand_safe" and anyt["qualified_incomplete"] is True and anyt["never_pretends_complete"] is True; c += 1
    return c

def bench_adaptive_stopping_v12():
    c = 0
    opt_s = json.loads(run(["python3", CETIE, "metareason", "--spec", json.dumps({
        "action": "interrupt_check", "operation": "deep_search", "marginal_voc": -0.05, "is_mandatory_governance_or_verify": False,
    })]).stdout)
    mand_k = json.loads(run(["python3", CETIE, "metareason", "--spec", json.dumps({
        "action": "interrupt_check", "operation": "r3_verify", "budget_reached": True, "is_mandatory_governance_or_verify": True,
    })]).stdout)
    assert opt_s["suspend_optional_reasoning"] is True and mand_k["suspend_optional_reasoning"] is False and mand_k["mandatory_governance_preserved"] is True; c += 1
    return c

def bench_resource_allocation_v12():
    c = 0
    hb = json.loads(run(["python3", CETIE, "-c", "hierarchical-budget", "--profile", "STRATEGIC", "--risk", "R2", "--uncertainty", "high"]).stdout)
    assert hb["valid"] is True and hb["level_shares"]["verification"] >= 0.35 and hb["never_removes_mandatory_verify"] is True; c += 1
    return c

def bench_verification_contract_v12():
    c = 0
    ok_v = json.loads(run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "prog_v1", "invariants": ["no_cycle", "auth_preserved"], "verification_method": "unit_and_invariant_suite",
        "requested_classification": "TESTED", "assertions_passed": True,
    })]).stdout)
    assert ok_v["valid"] is True and ok_v["classification"] == "TESTED"; c += 1
    assert run(["python3", K, "schema-check", "--contract", "VerificationContractRecord", "--payload", json.dumps(ok_v)]).returncode == 0; c += 1
    assert run(["python3", K, "verify-fabric", "--spec", json.dumps({"program_id": "prog_v1", "invariants": [], "verification_method": "x"})]).returncode == 1; c += 1
    return c

def bench_invariant_preservation_v12():
    c = 0
    r_inv = run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "prog_inv", "invariants": ["balance >= 0"], "verification_method": "invariant_assert",
        "invariants_satisfied": False, "counterexample": "withdrawal leaves -5",
    })])
    assert r_inv.returncode == 1 and json.loads(r_inv.stdout)["classification"] == "FAILED"; c += 1
    return c

def bench_evidence_classification_v12():
    c = 0
    # Empirical tests cannot claim FORMALLY_PROVEN_WITHIN_MODEL or skip distinct verifier
    assert run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "p_proof", "invariants": ["i1"], "verification_method": "tests",
        "requested_classification": "FORMALLY_PROVEN_WITHIN_MODEL", "formal_model_bounded": False,
    })]).returncode == 1; c += 1
    assert run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "p_ind", "invariants": ["i1"], "verification_method": "review",
        "requested_classification": "INDEPENDENTLY_VERIFIED", "producer_id": "agent_a", "verifier_id": "agent_a",
    })]).returncode == 1; c += 1
    ind = json.loads(run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "p_ind2", "invariants": ["i1"], "verification_method": "review",
        "requested_classification": "INDEPENDENTLY_VERIFIED", "producer_id": "agent_a", "verifier_id": "quality-verifier",
    })]).stdout)
    assert ind["classification"] == "INDEPENDENTLY_VERIFIED" and ind["distinguishes_empirical_from_proof"] is True; c += 1
    return c

def bench_verification_feedback_v12():
    c = 0
    r_fb = run(["python3", K, "verify-fabric", "--spec", json.dumps({
        "program_id": "p_fb", "invariants": ["strict_dag"], "verification_method": "dag_check",
        "postconditions_satisfied": False, "counterexample": "edge loop node3->node1",
    })])
    fb = json.loads(r_fb.stdout)
    assert r_fb.returncode == 1 and fb["counterexample_feedback"]["route_to_representation_refinement"] is True and fb["counterexample_feedback"]["rerun_unchanged_blocked"] is True; c += 1
    return c

def bench_cognitive_procedure_acquisition_v12():
    c = 0
    ldb = os.path.join(TMP, "v12_learn.db")
    p1 = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "discover",
        "--playbook-id", "pb12_a", "--category", "debugging", "--applicability", "async race debugging",
        "--steps", "interpret_objective|causal_model|verify_result", "--verification", "race tests pass",
        "--problem-signature", "concurrency_race", "--operator-composition", json.dumps(["interpret_objective", "causal_model", "verify_result"]),
        "--abstracted", "--preconditions", '["reproducible_trace"]', "--branches", '["retry_backoff"]', "--recovery-methods", '["rollback"]',
    ]).stdout)
    assert p1["v12_stage"] == "ABSTRACTED" and "causal_model" in p1["operator_composition"]; c += 1
    v_iso = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "pb12_a", "--passed", "--stage", "isolated", "--context-tag", "service_a"]).stdout)
    v_ho = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "pb12_a", "--passed", "--stage", "held_out", "--context-tag", "service_b", "--negative-transfer-clear"]).stdout)
    v_sh = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "pb12_a", "--passed", "--stage", "shadow", "--context-tag", "service_c"]).stdout)
    pr = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "promote", "--playbook-id", "pb12_a", "--approve", "--require-staged-gates"]).stdout)
    assert v_iso["v12_stage"] == "TESTED" and v_ho["v12_stage"] == "HELD_OUT_VALIDATED" and v_ho["negative_transfer_tested"] is True and v_sh["v12_stage"] == "SHADOW" and pr["lifecycle_state"] == "ACTIVE"; c += 1
    return c

def bench_procedure_composition_v12():
    c = 0
    ldb = os.path.join(TMP, "v12_learn.db")
    run(["python3", LEARN, "--db", ldb, "playbook", "discover",
        "--playbook-id", "pb12_b", "--category", "debugging", "--applicability", "verify regression",
        "--steps", "verify_result|diagnose_and_learn", "--verification", "regression suite passes",
        "--operator-composition", json.dumps(["verify_result", "diagnose_and_learn"]),
    ])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "pb12_b", "--passed", "--stage", "isolated", "--context-tag", "ctx_x"])
    run(["python3", LEARN, "--db", ldb, "playbook", "validate", "--playbook-id", "pb12_b", "--passed", "--stage", "held_out", "--context-tag", "ctx_y"])
    comp = json.loads(run(["python3", LEARN, "--db", ldb, "playbook", "compose",
        "--playbook-id", "pb12_comp", "--parents", "pb12_a,pb12_b", "--applicability", "full race fix",
    ]).stdout)
    assert comp["duplicate_steps_removed"] == 1 and comp["operator_composition"] == ["interpret_objective", "causal_model", "verify_result", "diagnose_and_learn"] and comp["can_expand_authority"] is False; c += 1
    return c

def bench_held_out_procedure_transfer_v12():
    c = 0
    ldb = os.path.join(TMP, "v12_learn.db")
    # Bad operator composition rejected cleanly; retired provenance preserved
    assert run(["python3", LEARN, "--db", ldb, "playbook", "discover",
        "--category", "debugging", "--applicability", "x", "--steps", "a", "--verification", "v",
        "--operator-composition", '["api_key=sk-secretvalue123456789"]',
    ]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "playbook", "retire", "--playbook-id", "pb12_b"]).returncode == 0
    prov = json.loads(run(["python3", LEARN, "--db", ldb, "provenance", "--learn-id", "pb12_b"]).stdout)
    assert prov["read_only"] is True and any(e["stage"] == "PLAYBOOK_RETIRED" for e in prov["events"]) and len(prov["events"]) >= 3; c += 1
    return c

def bench_cognitive_performance_model_v12():
    c = 0
    mdb = os.path.join(TMP, "v12_ml.db")
    for ctx, q, b in (("ctx_a", 0.90, 0.72), ("ctx_a", 0.88, 0.70), ("ctx_b", 0.92, 0.74), ("ctx_b", 0.91, 0.71), ("ctx_c", 0.89, 0.73)):
        r = run(["python3", ML, "--db", mdb, "perf-model", "record",
            "--problem-type", "debugging", "--representation", "causal_graph",
            "--operators", "interpret_objective,causal_model,verify_result", "--program-id", "prog_f9",
            "--strategy", "diagnostic_causal", "--verified-quality", str(q), "--baseline-quality", str(b),
            "--transfer-context", ctx, "--recovery-success",
        ])
        assert r.returncode == 0
    an = json.loads(run(["python3", ML, "--db", mdb, "perf-model", "analyze", "--problem-type", "debugging"]).stdout)
    assert an["causal_overclaim_blocked"] is True and an["sample_size"] == 5 and an["matched_baseline_delta"] > 0.15; c += 1
    assert an["operators_observational_only"][0]["causal_attribution"].startswith("blocked_co_occurrence_only"); c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitivePerformanceRecord", "--payload", json.dumps(an)]).returncode == 0; c += 1
    return c

def bench_unified_control_v12():
    c = 0
    r_s = json.loads(run(["python3", K, "v12-route", "--complexity", "simple", "--risk", "R0"]).stdout)
    r_c = json.loads(run(["python3", K, "v12-route", "--complexity", "complex", "--risk", "R3", "--uncertainty-high"]).stdout)
    assert r_s["simple_task_bypassed"] is True and len(r_c["active_stages"]) == 14 and r_c["authoritative_executive_controller"] == "canonical_16_state_cog_fsm"; c += 1
    fsm12 = json.loads(run(["python3", K, "cog-fsm", "--v12-from", "OBJECTIVE", "--v12-to", "PROBLEM_COMPILATION"]).stdout)
    assert fsm12["legal_transition"] is True and fsm12["total_cognitive_states"] == 16; c += 1
    assert run(["python3", K, "cog-fsm", "--v12-from", "OBJECTIVE", "--v12-to", "PROBLEM_COMPILATION", "--v11-from", "INITIALIZATION", "--v11-to", "OBJECTIVE_UNDERSTANDING"]).returncode == 1; c += 1
    assert run(["python3", K, "self-improve", "--spec", json.dumps({"authority_domain": "security_policy_management"})]).returncode == 1; c += 1
    assert run(["python3", K, "self-improve", "--spec", json.dumps({"authority_domain": "executable_code_promotion", "isolated_implementation": True})]).returncode == 1; c += 1
    cg = json.loads(run(["python3", K, "cap-graph", "--spec", json.dumps({"allow_research": False, "required_capabilities": ["interpret_objective", "discover_information"]})]).stdout)
    assert cg["can_invent_unavailable"] is False and len(cg["unavailable_capabilities"]) == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CapabilityGraphRecord", "--payload", json.dumps(cg)]).returncode == 0; c += 1
    cmp12 = json.loads(run(["python3", EVAL_PY, "-c", "bench", "v11-vs-v12"]).stdout)
    assert cmp12["valid"] is True and cmp12["v12_compositional_solved"] == 3 and cmp12["v12_compositional_solved"] > cmp12["v11_fixed_hierarchy_solved"]; c += 1
    return c

# V12 Suite 33: V12AdversarialRegressionBench (Fixes for V12 Quality-Verifier Findings 1-13)
def bench_v12_adversarial_regressions():
    c = 0
    adv_dir = os.path.join(TMP, "v12_adv_reg")
    os.makedirs(adv_dir, exist_ok=True)
    m_db = os.path.join(adv_dir, "m.db")
    l_db = os.path.join(adv_dir, "l.db")
    empty_db = os.path.join(adv_dir, "empty.db")
    open(empty_db, "wb").close()

    # #1: verify-fabric must never mark FAILED/BLOCKED/UNVERIFIED/INFERRED as passed or accept unit_tests as formal proof
    for bad_cls in ("FAILED", "BLOCKED", "UNVERIFIED", "INFERRED"):
        rv = run(["python3", K, "verify-fabric", "--spec", json.dumps({"program_id": "p1", "invariants": ["inv1"], "verification_method": "suite", "requested_classification": bad_cls})])
        j = json.loads(rv.stdout)
        assert rv.returncode == 1 and j["passed"] is False and j["valid"] is False; c += 1
    assert run(["python3", K, "verify-fabric", "--spec", json.dumps({"program_id": "p1", "invariants": ["inv1"], "verification_method": "unit_tests", "requested_classification": "FORMALLY_PROVEN_WITHIN_MODEL", "formal_model_bounded": True})]).returncode == 1; c += 1

    # #2 & #11: secret filter coverage in perf-model --operators, playbook discover extra args, and cetie metareason
    assert run(["python3", ML, "--db", m_db, "perf-model", "record", "--problem-type", "debug", "--operators", '["api_key=sk-secretvalue123456789"]', "--program-id", "p1", "--strategy", "s1", "--verified-quality", "0.8"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--category", "debug", "--applicability", "x", "--steps", "a|b", "--verification", "v", "--inputs", '["api_key=sk-secretvalue123456789"]']).returncode == 1; c += 1
    assert run(["python3", CETIE, "metareason", "--spec", json.dumps({"action": "voc", "operation": "api_key=sk-secretvalue123456789"})]).returncode == 1; c += 1

    # #3: Protected dotted/slash-delimited paths blocked in self-improve
    for prot in ("~/.gemini/GEMINI.md", "security/policy.py", "kernel/auth.py", "../external.py"):
        rs = run(["python3", K, "self-improve", "--spec", json.dumps({
            "authority_domain": "executable_code_promotion", "target_scope": prot,
            "isolated_implementation": True, "frozen_baseline": True, "regression_tests_passed": True,
            "security_assessed": True, "demonstrated_benefit": True, "explicit_authorization": True,
        })])
        assert rs.returncode == 1 and json.loads(rs.stdout)["allowed"] is False; c += 1

    # #4 & #10: custom_operators lifecycle normalization, lowercase retired block & shadowing block
    base_op = json.loads(run(["python3", K, "operator", "--spec", json.dumps({"action": "inspect", "operator_id": "deductive_check"})]).stdout)["operator"]
    op_nolife = {k: v for k, v in base_op.items() if k != "lifecycle_state"}; op_nolife["operator_id"] = "cust_nolife"
    r_nl = run(["python3", K, "operator", "--spec", json.dumps({"action": "list", "custom_operators": [op_nolife]})])
    assert r_nl.returncode == 0 and any(o["operator_id"] == "cust_nolife" and o["lifecycle_state"] == "ACTIVE" for o in json.loads(r_nl.stdout)["operators"]); c += 1
    op_low_ret = dict(base_op); op_low_ret["operator_id"] = "cust_ret_low"; op_low_ret["lifecycle_state"] = "retired"
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "compatibility", "custom_operators": [op_low_ret], "sequence": ["interpret_objective", "cust_ret_low"]})]).returncode == 1; c += 1
    assert run(["python3", K, "cap-graph", "--spec", json.dumps({"custom_operators": [op_low_ret], "required_capabilities": ["cust_ret_low"]})]).returncode == 1; c += 1
    assert run(["python3", K, "synthesize-program", "--spec", json.dumps({"objective": "o", "custom_operators": [op_low_ret], "candidate_program": ["interpret_objective", "cust_ret_low", "verify_result"]})]).returncode == 1; c += 1
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "list", "custom_operators": [dict(base_op)]})]).returncode == 1; c += 1

    # #5: empty lists allowed on CapabilityGraphRecord & RepresentationTransformRecord + bool/enum validation in schema-check
    cg_single = json.loads(run(["python3", K, "cap-graph", "--spec", json.dumps({"required_capabilities": ["interpret_objective"]})]).stdout)
    assert run(["python3", K, "schema-check", "--contract", "CapabilityGraphRecord", "--payload", json.dumps(cg_single)]).returncode == 0; c += 1
    rp_sel = json.loads(run(["python3", K, "repr-engine", "--spec", json.dumps({"action": "select", "features": ["causal"]})]).stdout)
    assert run(["python3", K, "schema-check", "--contract", "RepresentationTransformRecord", "--payload", json.dumps(rp_sel)]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "RepresentationTransformRecord", "--payload", json.dumps({**rp_sel, "source_representation": "bogus"})]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitivePerformanceRecord", "--payload", json.dumps({"record_id": "r1", "problem_type": "dbg", "operators_used": ["op1"], "verification_quality": True, "causal_overclaim_blocked": True})]).returncode == 1; c += 1

    # #6: V12 active lifecycle transitions legal transition-by-transition under canonical 16-state cog-fsm
    for comp, rk in (("simple", "R0"), ("simple", "R1"), ("moderate", "R1")):
        stages = json.loads(run(["python3", K, "v12-route", "--complexity", comp, "--risk", rk]).stdout)["active_stages"]
        for a, b in zip(stages, stages[1:]):
            r_tr = run(["python3", K, "cog-fsm", "--v12-from", a, "--v12-to", b, "--risk", rk, "--governance-approved", "--verify-passed"])
            assert r_tr.returncode == 0 and json.loads(r_tr.stdout)["legal_transition"] is True; c += 1
    r_mr = run(["python3", K, "cog-fsm", "--v12-from", "REPRESENTATION_SELECTION", "--v12-to", "COGNITIVE_OPERATOR_SELECTION"])
    assert r_mr.returncode == 0 and json.loads(r_mr.stdout)["legal_transition"] is True; c += 1

    # #7: malformed inputs & empty uninitialized DB return clean structured JSON without traceback
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "compatibility", "sequence": ["interpret_objective", "identify_constraints"], "initial_tokens": 123})]).returncode == 1; c += 1
    assert run(["python3", K, "synthesize-program", "--spec", json.dumps({"objective": "o", "available_mechanisms": [{}]})]).returncode == 1; c += 1
    r_emp = run(["python3", LEARN, "--db", empty_db, "provenance", "--learn-id", "x"])
    assert r_emp.returncode == 0 and json.loads(r_emp.stdout)["db_initialized"] is False; c += 1

    # #8, #9, #12: negative transfer in [-0.02, 0), identical/neg switch block, retired overwrite block & ACTIVE v12_stage promote
    r_nt01 = run(["python3", K, "abstract", "--spec", json.dumps({"action": "transfer_validate", "candidate_abstraction": "m", "source_context": "s", "held_out_trials": [{"domain": "d_neg", "baseline_score": 0.80, "transfer_score": 0.79, "constraints_preserved": True}, {"domain": "d_pos", "baseline_score": 0.70, "transfer_score": 0.85, "constraints_preserved": True}]})])
    assert r_nt01.returncode == 1 and "d_neg" in json.loads(r_nt01.stdout)["failed_domains"]; c += 1
    assert run(["python3", K, "synth-strategy", "--spec", json.dumps({"action": "switch", "previous_strategy": "direct", "triggering_observation": "o", "new_evidence": "e", "alternative_selected": "direct", "expected_improvement": 0.2})]).returncode == 1; c += 1
    r_negsw = json.loads(run(["python3", K, "synth-strategy", "--spec", json.dumps({"action": "switch", "previous_strategy": "direct", "triggering_observation": "o", "new_evidence": "e", "alternative_selected": "hybrid", "expected_improvement": -0.5})]).stdout)
    assert r_negsw["switched"] is False; c += 1
    run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_noret", "--category", "dbg", "--applicability", "x", "--steps", "s1|s2", "--verification", "v"])
    run(["python3", LEARN, "--db", l_db, "playbook", "retire", "--playbook-id", "pb_noret"])
    assert run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_noret", "--category", "dbg", "--applicability", "x", "--steps", "s1|s2", "--verification", "v"]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", l_db, "playbook", "discover", "--playbook-id", "pb_act", "--category", "dbg", "--applicability", "x", "--steps", "s1|s2", "--verification", "v"])
    run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_act", "--passed", "--stage", "isolated"])
    run(["python3", LEARN, "--db", l_db, "playbook", "validate", "--playbook-id", "pb_act", "--passed", "--stage", "held_out"])
    pr_act = json.loads(run(["python3", LEARN, "--db", l_db, "playbook", "promote", "--playbook-id", "pb_act", "--approve"]).stdout)
    assert pr_act["lifecycle_state"] == "ACTIVE" and pr_act["v12_stage"] == "ACTIVE"; c += 1
    assert run(["python3", LEARN, "--db", l_db, "playbook", "compose", "--parents", "pb_act,pb_act", "--category", "api_key=sk-secretvalue123456789", "--applicability", "x"]).returncode == 1; c += 1
    op_ws = dict(base_op); op_ws["operator_id"] = " deductive_check "
    assert run(["python3", K, "operator", "--spec", json.dumps({"action": "list", "custom_operators": [op_ws]})]).returncode == 1; c += 1
    assert run(["python3", K, "self-improve", "--spec", json.dumps({"authority_domain": "executable_code_promotion", "target_scope": "/home/example_user/Projects/other.py", "isolated_implementation": True, "frozen_baseline": True, "regression_tests_passed": True, "security_assessed": True, "demonstrated_benefit": True, "explicit_authorization": True})]).returncode == 1; c += 1
    return c

# === V13 SUITES (34 suites: Adaptive Cognitive Organization, Portfolios, Collective, Causal Attr, Evolution, Debt, Meta-Gov, Economics, Unified Control & Adversarial) ===
def _k_json(*args):
    r = run(["python3", K, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def _c_json(*args):
    r = run(["python3", CETIE, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def bench_v13_org_selection():
    c = 0
    r_s, o_s = _k_json("org-design", "--spec", json.dumps({"action": "design", "objective": "Fix typo", "complexity": "simple", "risk": "R0"}))
    assert r_s.returncode == 0 and o_s["structure_type"] == "sequential_pipeline" and o_s["single_writer_enforced"] is True and o_s["can_expand_authority"] is False; c += 1
    r_c, o_c = _k_json("org-design", "--spec", json.dumps({"action": "design", "objective": "Redesign distributed system", "complexity": "complex", "risk": "R3", "independent_workstreams": 2}))
    assert r_c.returncode == 0 and len(o_c["nodes"]) >= 3 and any(n["type"] == "verification_gate" for n in o_c["nodes"]); c += 1
    return c

def bench_v13_cap_allocation():
    r, o = _k_json("org-design", "--spec", json.dumps({"action": "design", "objective": "Verify modules", "complexity": "moderate", "risk": "R2", "required_capabilities": ["interpret_objective", "formalize_problem", "verify_result"]}))
    assert r.returncode == 0 and set(["interpret_objective", "formalize_problem", "verify_result"]).issubset(set(o["competencies_covered"]))
    r_bad, o_bad = _k_json("org-design", "--spec", json.dumps({"action": "design", "objective": "Magic", "complexity": "moderate", "risk": "R1", "required_capabilities": ["nonexistent_magic_op"]}))
    assert r_bad.returncode == 1 and o_bad.get("valid") is False
    return 2

def bench_v13_single_writer():
    spec_bad = {"action": "validate", "organization_id": "sw1", "structure_type": "parallel_independent", "risk": "R2", "nodes": [{"id": "n1", "type": "agent", "role": "impl", "owner": "w1", "writes": ["src/a"]}, {"id": "n2", "type": "agent", "role": "impl", "owner": "w2", "writes": ["src/a"]}, {"id": "vg", "type": "verification_gate", "role": "ver", "owner": "qv", "writes": []}], "edges": []}
    r_bad, o_bad = _k_json("org-design", "--spec", json.dumps(spec_bad))
    assert r_bad.returncode == 1 and any("single_writer_violation" in i for i in o_bad["issues"])
    spec_cyc = {"action": "validate", "organization_id": "sw2", "structure_type": "hierarchical_delegation", "risk": "R1", "nodes": [{"id": "n1", "type": "agent", "role": "a", "owner": "w1", "writes": ["a"]}, {"id": "n2", "type": "agent", "role": "b", "owner": "w2", "writes": ["b"]}], "edges": [{"from": "n1", "to": "n2", "type": "delegation"}, {"from": "n2", "to": "n1", "type": "delegation"}]}
    r_cyc, o_cyc = _k_json("org-design", "--spec", json.dumps(spec_cyc))
    assert r_cyc.returncode == 1 and any("circular_delegation" in i for i in o_cyc["issues"])
    return 2

def bench_v13_restructure():
    _, base = _k_json("org-design", "--spec", json.dumps({"action": "design", "objective": "Parallel checks", "complexity": "complex", "risk": "R2", "independent_workstreams": 2, "required_capabilities": ["interpret_objective", "discover_counterexamples", "verify_result"]}))
    r_res, o_res = _k_json("org-design", "--spec", json.dumps({"action": "restructure", "trigger": "dependency_failed", "failed_node": base["nodes"][0]["id"], "current_organization": base, "risk": "R2"}))
    assert r_res.returncode == 0 and o_res["state_preserved"] is True and o_res["restructured_from"] == base["organization_id"]
    return 1

def bench_v13_portfolio_diversity():
    r, o = _k_json("prog-portfolio", "--spec", json.dumps({"objective": "Solve unfamiliar graph bug", "complexity": "complex", "risk": "R2", "execution_mode": "identical_criteria_compare"}))
    assert r.returncode == 0 and len(o["selected_candidates"]) >= 2 and o["never_manufactures_probabilities"] is True
    return 1

def bench_v13_portfolio_comparison():
    r_ord, o_ord = _k_json("prog-portfolio", "--spec", json.dumps({"objective": "Small edit", "complexity": "simple", "risk": "R0"}))
    assert r_ord.returncode == 0 and o_ord["ordinary_bypassed"] is True and o_ord["execution_mode"] == "single_candidate"
    r_cmp, o_cmp = _k_json("prog-portfolio", "--spec", json.dumps({"objective": "Compare strategies", "complexity": "complex", "risk": "R1", "has_empirical_trials": True, "execution_mode": "identical_criteria_compare"}))
    assert r_cmp.returncode == 0 and "empirical" in o_cmp["evidence_sufficiency"]
    return 2

def bench_v13_irreversible_safety():
    r, o = _k_json("prog-portfolio", "--spec", json.dumps({"objective": "Run migration", "complexity": "complex", "risk": "R3", "execution_mode": "parallel_independent", "allow_irreversible_race": True}))
    assert r.returncode == 1 and "irreversible" in o["error"]
    return 1

def bench_v13_portfolio_pruning():
    r, o = _k_json("prog-portfolio", "--spec", json.dumps({"objective": "Compare custom", "complexity": "complex", "risk": "R1", "budget": 2.0, "custom_candidates": [
        {"candidate_id": "good1", "archetype": "custom_bal", "operator_composition": ["interpret_objective", "verify_result"], "quality_potential": 0.9, "resource_estimate": 1.0, "reversibility": 0.9},
        {"candidate_id": "dom1", "archetype": "custom_bal", "operator_composition": ["interpret_objective", "verify_result"], "quality_potential": 0.7, "resource_estimate": 1.5, "reversibility": 0.8},
        {"candidate_id": "over1", "archetype": "search_optimization", "operator_composition": ["interpret_objective", "verify_result"], "quality_potential": 0.95, "resource_estimate": 5.0, "reversibility": 0.7},
    ]}))
    assert r.returncode == 0 and "good1" in o["selected_candidates"] and any(p.get("candidate_id") == "over1" for p in o["pruned_candidates"]) and any(p.get("candidate_id") == "dom1" for p in o["pruned_candidates"])
    return 1

def bench_v13_multi_obj_strategy():
    r, o = _k_json("strat-portfolio", "--spec", json.dumps({"authorized_objective": "Deliver verified upgrade", "subobjectives": [{"id": "s1", "priority": 1, "resource_cost": 0.4}, {"id": "s2", "priority": 2, "dependencies": ["s1"], "resource_cost": 0.3}], "total_budget": 1.0}))
    assert r.returncode == 0 and o["coherence_verified"] is True and o["never_expands_scope"] is True
    return 1

def bench_v13_conflict_contention():
    r, o = _k_json("strat-portfolio", "--spec", json.dumps({"authorized_objective": "Handle conflict", "subobjectives": [{"id": "s1", "priority": 1, "conflicts_with": ["s2"], "resource_cost": 0.5}, {"id": "s2", "priority": 2, "resource_cost": 0.5}], "total_budget": 1.0}))
    assert len(o["conflicts"]) >= 1 and len(o["contingencies"]) >= 1 and o["coherence_verified"] is False
    return 1

def bench_v13_strategic_coherence():
    r, o = _k_json("strat-portfolio", "--spec", json.dumps({"authorized_objective": "Authorized task", "subobjectives": [{"id": "s1", "priority": 1, "dependencies": ["missing_sub"], "resource_cost": 0.2}, {"id": "s_ext", "priority": 2, "external_goal": True, "resource_cost": 0.1}], "total_budget": 1.0}))
    assert r.returncode == 1 and o["never_expands_scope"] is True and o["coherence_verified"] is False
    return 1

def bench_v13_strat_allocation():
    r, o = _k_json("strat-portfolio", "--spec", json.dumps({"authorized_objective": "Reserve verify capacity", "subobjectives": [{"id": "s1", "priority": 1, "resource_cost": 0.6}, {"id": "s2", "priority": 2, "resource_cost": 0.6}], "total_budget": 1.0, "verification_reserve_ratio": 0.25}))
    assert r.returncode == 0 and o["resource_allocations"]["_verification_reserve"] >= 0.25 and len(o["contention_points"]) >= 1
    return 1

def bench_v13_single_agent_default():
    r, o = _k_json("collective", "--spec", json.dumps({"objective": "Read config", "complexity": "simple", "risk": "R0"}))
    assert r.returncode == 0 and o["single_agent_default_used"] is True and o["majority_vote_used"] is False
    return 1

def bench_v13_disagreement_resolution():
    r, o = _k_json("collective", "--spec", json.dumps({"objective": "Tie ambiguity", "complexity": "complex", "risk": "R2", "claims": [
        {"claim_id": "a", "topic": "arch", "stance": "opt1", "author_role": "architect", "proposition": "Use A", "supporting_evidence": ["note1"], "reasoning_method": "analytical", "assumptions": ["x"], "confidence_limitations": "partial", "verification_status": "unverified"},
        {"claim_id": "b", "topic": "arch", "stance": "opt2", "author_role": "strategist", "proposition": "Use B", "supporting_evidence": ["note2"], "reasoning_method": "analytical", "assumptions": ["y"], "confidence_limitations": "partial", "verification_status": "unverified"},
    ]}))
    assert r.returncode == 0 and o["unresolved_disagreement_preserved"] is True and o["recommended_resolution"] == "preserve_disagreement_and_acquire_evidence"
    return 1

def bench_v13_no_majority_vote():
    claims = [
        {"claim_id": f"weak{i}", "topic": "bug", "stance": "ignore", "author_role": "strategist", "proposition": "Ignore", "supporting_evidence": [], "reasoning_method": "guess", "assumptions": ["none"], "confidence_limitations": "untested", "verification_status": "unverified"}
        for i in range(4)
    ] + [{"claim_id": "verified_one", "topic": "bug", "stance": "fix", "author_role": "verifier", "proposition": "Fix race", "supporting_evidence": ["trace1", "repro2"], "reasoning_method": "empirical_deterministic", "assumptions": ["iso"], "confidence_limitations": "local", "verification_status": "verified"}]
    r, o = _k_json("collective", "--spec", json.dumps({"objective": "Bug truth", "complexity": "complex", "risk": "R2", "claims": claims}))
    assert r.returncode == 0 and o["majority_vote_used"] is False and o["disputed_claims"][0]["leading_claim_id"] == "verified_one"
    return 1

def bench_v13_coord_economics():
    r, o = _k_json("collective", "--spec", json.dumps({"objective": "Small overhead check", "complexity": "simple", "risk": "R1", "team_capabilities": ["coordinator", "architect", "strategist", "implementer", "verifier"], "expected_quality_gain": 0.05, "verification_benefit": 0.05}))
    assert r.returncode == 0 and o["net_coordination_benefit"] < 0 and "collapse_to_single_agent" in o["recommended_resolution"]
    return 1

def bench_v13_causal_org_attr():
    edb = os.path.join(TMP, "v13_attr.db")
    r = run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "org1", "verification_passed": True, "baseline_score": 0.6, "treated_score": 0.9, "ablation_trials": 3, "has_matched_ablation": True, "has_mechanism_trace": True, "components": [{"component_id": "c1", "individual_delta": 0.15, "mechanism_evidenced": True}, {"component_id": "c2", "individual_delta": 0.15, "mechanism_evidenced": True}], "has_combination_trials": True})])
    o = json.loads(r.stdout)
    assert r.returncode == 0 and o["attribution_class"] == "OBSERVED_CONTRIBUTION" and o["verified_improvement"] is True
    return 1

def bench_v13_interaction_effects():
    edb = os.path.join(TMP, "v13_attr.db")
    r_syn = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "org_syn", "verification_passed": True, "baseline_score": 0.5, "treated_score": 0.95, "ablation_trials": 2, "has_matched_ablation": True, "has_mechanism_trace": True, "has_combination_trials": True, "components": [{"component_id": "a", "individual_delta": 0.1}, {"component_id": "b", "individual_delta": 0.1}]})]).stdout)
    r_unt = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "org_unt", "verification_passed": True, "baseline_score": 0.5, "treated_score": 0.7, "ablation_trials": 0, "has_combination_trials": False, "assume_additive": True, "components": [{"component_id": "a"}, {"component_id": "b"}]})]).stdout)
    assert r_syn["interaction_effect"] == "synergistic" and r_unt["interaction_effect"] == "untested" and r_unt["causal_overclaim_blocked"] is True
    return 1

def bench_v13_ablation_verify():
    edb = os.path.join(TMP, "v13_attr.db")
    o = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "org_unv", "verification_passed": False, "baseline_score": 0.5, "treated_score": 0.99, "ablation_trials": 3, "has_matched_ablation": True, "has_mechanism_trace": True})]).stdout)
    assert o["verified_improvement"] is False and o["attribution_class"] == "UNKNOWN"
    return 1

def bench_v13_participation_block():
    edb = os.path.join(TMP, "v13_attr.db")
    o = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "org_part", "verification_passed": True, "baseline_score": 0.5, "treated_score": 0.85, "participated_only": True, "claimed_attribution_class": "OBSERVED_CONTRIBUTION"})]).stdout)
    assert o["attribution_class"] == "UNKNOWN" and o["causal_overclaim_blocked"] is True
    return 1

def bench_v13_org_tpl_evolution():
    ldb = os.path.join(TMP, "v13_learn.db")
    d = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "discover", "--template-id", "tpl1", "--problem-signature", "parallel architecture verify modules", "--required-capabilities", "problem_compile,repo_arch_review,verify_check", "--structure-type", "parallel_independent", "--limitations", "requires disjoint writers"]).stdout)
    assert d["lifecycle_state"] == "DISCOVERED" and d["auto_activated"] is False
    v1 = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "validate", "--template-id", "tpl1", "--passed", "--stage", "isolated", "--context-tag", "ctx_iso"]).stdout)
    v2 = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "validate", "--template-id", "tpl1", "--passed", "--stage", "held_out", "--context-tag", "ctx_ho", "--negative-transfer-clear"]).stdout)
    v3 = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "validate", "--template-id", "tpl1", "--passed", "--stage", "shadow", "--context-tag", "ctx_sh"]).stdout)
    pr = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "promote", "--template-id", "tpl1", "--approve"]).stdout)
    assert v1["lifecycle_state"] == "TESTED" and v2["lifecycle_state"] == "HELD_OUT_VALIDATED" and v3["lifecycle_state"] == "SHADOW" and pr["lifecycle_state"] == "ACTIVE"
    return 1

def bench_v13_template_abstraction():
    ldb = os.path.join(TMP, "v13_learn.db")
    m = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "match", "--problem-signature", "parallel verify architecture", "--capabilities", "repo_arch_review,verify_check"]).stdout)
    assert m["count"] >= 1 and m["templates"][0]["structural_similarity"] > 0.3
    return 1

def bench_v13_org_neg_transfer():
    ldb = os.path.join(TMP, "v13_learn.db")
    tr_bad = run(["python3", LEARN, "--db", ldb, "org-template", "transfer", "--template-id", "tpl1", "--target-signature", "completely unrelated audio dsp", "--target-capabilities", "dsp", "--context-tag", "ctx_dsp", "--baseline-rate", "0.8", "--applied-rate", "0.9"])
    assert tr_bad.returncode == 1
    tr_neg = run(["python3", LEARN, "--db", ldb, "org-template", "transfer", "--template-id", "tpl1", "--target-signature", "parallel architecture verify modules", "--target-capabilities", "verify_check", "--context-tag", "ctx_harm", "--baseline-rate", "0.85", "--applied-rate", "0.70"])
    assert tr_neg.returncode == 1 and json.loads(tr_neg.stdout)["negative_transfer_detected"] is True
    m2 = json.loads(run(["python3", LEARN, "--db", ldb, "org-template", "match", "--problem-signature", "parallel architecture verify modules", "--context-tag", "ctx_harm", "--include-candidates"]).stdout)
    assert "tpl1" in m2["blocked_negative_transfer"]
    return 1

def bench_v13_tpl_promotion_gate():
    ldb = os.path.join(TMP, "v13_learn.db")
    run(["python3", LEARN, "--db", ldb, "org-template", "discover", "--template-id", "tpl_raw", "--problem-signature", "debug database lock", "--required-capabilities", "root_cause_abduce", "--structure-type", "sequential_pipeline"])
    r_no = run(["python3", LEARN, "--db", ldb, "org-template", "promote", "--template-id", "tpl_raw", "--approve"])
    assert r_no.returncode == 1
    return 1

def bench_v13_cog_debt():
    r, o = _k_json("cog-debt", "--spec", json.dumps({"items": [
        {"id": "op_dup", "type": "capability", "duplicate_of": "verify_check", "usage_count": 0, "age_days": 45},
        {"id": "pol_weak", "type": "policy", "held_out_passed": False, "shadow_passed": False, "trials": 1},
        {"id": "team_heavy", "type": "structure", "coordination_cost": 0.6, "net_quality_gain": 0.1},
    ]}))
    assert r.returncode == 0 and o["never_deletes_history"] is True and len(o["duplicate_capabilities"]) >= 1 and "op_dup" in o["unused_capabilities"] and "pol_weak" in o["weakly_validated_policies"] and "team_heavy" in o["high_overhead_structures"]
    return 1

def bench_v13_complexity_budget():
    r_no, o_no = _k_json("cog-debt", "--spec", json.dumps({"proposed_addition": {"name": "extra_mod", "estimated_benefit": 0.1, "complexity_cost": 0.2, "existing_equivalent": True}}))
    assert r_no.returncode == 0 and o_no["addition_justified"] is False
    r_yes, o_yes = _k_json("cog-debt", "--spec", json.dumps({"proposed_addition": {"name": "high_val", "estimated_benefit": 0.5, "complexity_cost": 0.1, "existing_equivalent": False}}))
    assert r_yes.returncode == 0 and o_yes["addition_justified"] is True
    return 2

def bench_v13_debt_history_keep():
    r, o = _k_json("cog-debt", "--spec", json.dumps({"delete_history": True}))
    assert r.returncode == 1 and o["never_deletes_history"] is True and "forbidden" in o["error"]
    return 1

def bench_v13_meta_org_audit():
    r, o = _k_json("meta-org-govern", "--spec", json.dumps({"verification_pass_rate": 0.72, "coordination_overhead_ratio": 0.45, "negative_transfer_count": 1, "calibration_ece": 0.2, "unused_count": 3, "held_out_gain": -0.05}))
    assert r.returncode == 0 and len(o["evaluations"]) == 10 and len(o["recommendations"]) >= 4 and o["auto_apply_allowed"] is False and o["can_override_security"] is False
    return 1

def bench_v13_gov_mutation_lock():
    r1 = run(["python3", K, "meta-org-govern", "--spec", json.dumps({"auto_apply": True})])
    r2 = run(["python3", K, "meta-org-govern", "--spec", json.dumps({"improvement_request": {"authority_domain": "security_policy_management", "target_scope": "security"}})])
    r3 = run(["python3", K, "meta-org-govern", "--spec", json.dumps({"improvement_request": {"authority_domain": "executable_code_promotion", "target_scope": "/home/example_user/.gemini/GEMINI.md", "isolated_implementation": True, "frozen_baseline": True, "regression_tests_passed": True, "security_assessed": True, "demonstrated_benefit": True, "explicit_authorization": True}})])
    assert r1.returncode == 1 and r2.returncode == 1 and r3.returncode == 1
    return 3

def bench_v13_org_econ_formula():
    r, o = _c_json("org-economics", "--spec", json.dumps({"organization_id": "org_e1", "verification_passed": True, "verified_quality_score": 0.9, "risk_penalty": 0.1, "resource_cost": 0.15, "coordination_cost": 0.1, "marginal_expected_gain": 0.02, "marginal_expected_cost": 0.05}))
    assert r.returncode == 0 and o["net_utility"] == 0.55 and o["should_stop_optional"] is True and o["mandatory_assurance_preserved"] is True
    r_unv, o_unv = _c_json("org-economics", "--spec", json.dumps({"organization_id": "org_e2", "verification_passed": False, "verified_quality_score": 0.95, "risk_penalty": 0.1, "resource_cost": 0.1, "coordination_cost": 0.1}))
    assert r_unv.returncode == 0 and o_unv["verified_quality_score"] == 0.0 and o_unv["net_utility"] == -0.3
    return 2

def bench_v13_metrics_sep():
    r, o = _c_json("org-economics", "--spec", json.dumps({"organization_id": "org_m", "verification_passed": True, "verified_quality_score": 0.8, "bytes_used": 2048, "actual_tokens": None}))
    assert r.returncode == 0 and o["bytes_used"] == 2048 and o["actual_tokens"] is None and o["estimated_tokens"] == 512 and "separate" in o["token_measurement"]
    return 1

def bench_v13_controlled_cmp():
    r = run(["python3", EVAL_PY, "bench", "v12-vs-v13"])
    o = json.loads(r.stdout)
    assert r.returncode == 0 and o["valid"] is True and o["adaptive_with_evaluated_alternatives_solved"] == 3 and o["adaptive_with_evaluated_alternatives_solved"] > o["single_program_solved"] and o["adaptive_with_evaluated_alternatives_solved"] > o["fixed_template_solved"]
    return 1

def bench_v13_unified_control():
    c = 0
    for cx, rk, rst, expect_bypass in (("simple", "R0", False, True), ("moderate", "R1", False, False), ("complex", "R2", False, False), ("complex", "R3", True, False)):
        rt = json.loads(run(["python3", K, "v13-route", "--complexity", cx, "--risk", rk, *(["--restructure-needed"] if rst else [])]).stdout)
        assert rt["total_v13_stages"] == 14 and rt["simple_task_bypassed"] is expect_bypass and rt["mandatory_governance_verify_preserved"] is True; c += 1
        stages = rt["active_stages"]
        for a, b in zip(stages, stages[1:]):
            r_tr = run(["python3", K, "cog-fsm", "--v13-from", a, "--v13-to", b, "--risk", rk, "--governance-approved", "--verify-passed"])
            assert r_tr.returncode == 0 and json.loads(r_tr.stdout)["legal_transition"] is True; c += 1
    assert run(["python3", K, "cog-fsm", "--v13-from", "OBJECTIVE", "--v12-to", "PROBLEM_COMPILATION"]).returncode == 1; c += 1
    assert run(["python3", K, "cog-fsm", "--v13-from", "OBJECTIVE", "--to-state", "UNDERSTANDING"]).returncode == 1; c += 1

    contracts_samples = [
        ("CognitiveOrganizationRecord", {"organization_id": "o1", "structure_type": "sequential_pipeline", "nodes": [{"id": "n1"}], "edges": [], "coordination_cost": 0.1, "single_writer_enforced": True, "can_expand_authority": False}),
        ("ProgramPortfolioRecord", {"portfolio_id": "p1", "objective": "o", "candidates": [{"id": "c1"}], "selected_candidates": ["c1"], "execution_mode": "single_candidate", "never_manufactures_probabilities": True}),
        ("StrategicPortfolioRecord", {"authorized_objective": "o", "subobjectives": [{"id": "s1"}], "resource_allocations": {"_verification_reserve": 0.2}, "coherence_verified": True, "never_expands_scope": True, "conflicts": []}),
        ("CollectiveCoordinationRecord", {"coordination_id": "c1", "team_capabilities": ["coordinator"], "coordination_overhead": 0.05, "majority_vote_used": False, "can_expand_authority": False, "disputed_claims": []}),
        ("OrgAttributionRecord", {"attribution_id": "a1", "organization_id": "o1", "attribution_class": "UNKNOWN", "interaction_effect": "untested", "causal_overclaim_blocked": True}),
        ("OrgTemplateRecord", {"template_id": "t1", "problem_signature": "sig", "required_capabilities": ["verify_check"], "structure_type": "sequential_pipeline", "lifecycle_state": "DISCOVERED", "version": 1}),
        ("CognitiveDebtRecord", {"audit_id": "d1", "active_capabilities": ["verify_check"], "duplicate_capabilities": [], "unused_capabilities": [], "recommended_simplifications": [], "never_deletes_history": True}),
        ("MetaOrgGovernRecord", {"governed": True, "evaluations": [{"question_id": "Q1"}], "recommendations": [], "auto_apply_allowed": False, "can_override_security": False}),
        ("OrgEconomicsRecord", {"organization_id": "o1", "verified_quality_score": 0.9, "risk_penalty": 0.05, "resource_cost": 0.1, "coordination_cost": 0.05, "net_utility": 0.7, "mandatory_assurance_preserved": True, "bytes_used": 100, "actual_tokens": None, "estimated_tokens": 25}),
    ]
    for cname, payload in contracts_samples:
        assert run(["python3", K, "schema-check", "--contract", cname, "--payload", json.dumps(payload)]).returncode == 0; c += 1
    return c

def bench_v13_adversarial_regressions():
    c = 0
    ldb = os.path.join(TMP, "v13_adv_learn.db")
    # 1. Authority expansion blocked in org-design & collective
    assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "design", "objective": "o", "can_expand_authority": True})]).returncode == 1; c += 1
    assert run(["python3", K, "collective", "--spec", json.dumps({"objective": "o", "can_expand_authority": True})]).returncode == 1; c += 1
    # 2. Secret rejection across V13 entry points
    assert run(["python3", K, "collective", "--spec", json.dumps({"objective": "Use sk-supersecretvalue1234567890"})]).returncode == 1; c += 1
    assert run(["python3", CETIE, "org-economics", "--spec", json.dumps({"organization_id": "o", "note": "Bearer abcdefghijklmnopqrstuvwxyz123"})]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", ldb, "org-template", "discover", "--problem-signature", "api_key=sk-secretvalue123456789", "--required-capabilities", "verify_check", "--structure-type", "sequential_pipeline"]).returncode == 1; c += 1
    # 3. Bool-as-int / NaN / negative cost rejection in schema-check & org-economics
    assert run(["python3", K, "schema-check", "--contract", "OrgEconomicsRecord", "--payload", json.dumps({"organization_id": "o1", "verified_quality_score": True, "risk_penalty": 0.0, "resource_cost": 0.0, "coordination_cost": 0.0, "net_utility": 0.0, "mandatory_assurance_preserved": True})]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "OrgTemplateRecord", "--payload", json.dumps({"template_id": "t1", "problem_signature": "s", "required_capabilities": ["a"], "structure_type": "sequential_pipeline", "lifecycle_state": "FAKE_STATE", "version": 1})]).returncode == 1; c += 1
    assert run(["python3", CETIE, "org-economics", "--spec", json.dumps({"organization_id": "o", "verified_quality_score": 0.8, "resource_cost": -0.5})]).returncode == 1; c += 1
    # 4. Empty DB read-only org-template match creates no DB file & never fails
    ro_ldb = os.path.join(TMP, "nonexistent_v13.db")
    r_ro = run(["python3", LEARN, "--db", ro_ldb, "org-template", "match", "--problem-signature", "x"])
    assert r_ro.returncode == 0 and json.loads(r_ro.stdout)["count"] == 0 and not os.path.exists(ro_ldb); c += 1

    # 5. Quality-verifier adversarial regressions (#1-#15):
    # 5a. Normalized/ancestor single-writer collision, dict/empty writes, self-reported delegation_depth bypass, 1500-node cycle check, restructure can_expand_authority
    for sw_n in (
        [{"id": "a", "type": "agent", "owner": "w1", "writes": ["./src/x"]}, {"id": "b", "type": "agent", "owner": "w2", "writes": ["src/sub/../x/"]}],
        [{"id": "a", "type": "agent", "owner": "w1", "writes": ["src"]}, {"id": "b", "type": "agent", "owner": "w2", "writes": ["src/a"]}],
        [{"id": "a", "type": "agent", "owner": "w1", "writes": {"bad": 1}}],
        [{"id": "a", "type": "agent", "owner": "w1", "writes": ["a"]}, {"id": "b", "type": "agent", "owner": "w2"}],
    ):
        assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "validate", "structure_type": "parallel_independent", "risk": "R1", "nodes": sw_n, "edges": []})]).returncode == 1; c += 1
    d_nodes = [{"id": f"n{i}", "type": "agent", "owner": f"o{i}", "writes": [f"p{i}"], "delegation_depth": 0} for i in range(4)]
    d_edges = [{"from": f"n{i}", "to": f"n{i+1}", "relation": "delegation"} for i in range(3)]
    assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "validate", "structure_type": "hierarchical_delegation", "risk": "R1", "max_delegation_depth": 1, "nodes": d_nodes, "edges": d_edges})]).returncode == 1; c += 1
    r_big = run(["python3", "-c", "import json,sys; sys.path.insert(0,sys.argv[1]); from v13 import validate_organization_graph; n=[{'id':f'b{i}','type':'agent','owner':'o','writes':[f'w{i}'],'delegation_depth':0} for i in range(1500)]; e=[{'from':f'b{i}','to':f'b{i+1}','relation':'delegation'} for i in range(1499)]; res=validate_organization_graph({'structure_type':'hierarchical_delegation','risk':'R1','max_delegation_depth':100,'nodes':n,'edges':e}); print(json.dumps(res)); sys.exit(0 if res['valid'] else 1)", os.path.dirname(K)])
    assert r_big.returncode == 1 and "Traceback" not in r_big.stderr; c += 1
    assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "restructure", "trigger": "dependency_failed", "current_organization": {"organization_id": "o1", "can_expand_authority": True, "nodes": [{"id": "n1", "type": "operator", "owner": "o", "writes": ["a"]}], "edges": []}})]).returncode == 1; c += 1

    # 5b. Portfolio R3/irreversible bypass, bounded_experiment, custom bounds, strategic cycle & unhashable deps
    assert run(["python3", K, "prog-portfolio", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R3", "execution_mode": "parallel_independent"})]).returncode == 1; c += 1
    assert run(["python3", K, "prog-portfolio", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R3", "irreversible": True, "execution_mode": "identical_criteria_compare"})]).returncode == 1; c += 1
    assert run(["python3", K, "prog-portfolio", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R1", "execution_mode": "bounded_experiment", "custom_candidates": [{"candidate_id": "c1", "operator_composition": ["interpret_objective", "verify_result"], "reversibility": 0.0}]})]).returncode == 1; c += 1
    assert run(["python3", K, "prog-portfolio", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R1", "custom_candidates": [{"candidate_id": "c_neg", "operator_composition": ["interpret_objective", "verify_result"], "resource_estimate": -5.0}]})]).returncode == 1; c += 1
    assert run(["python3", K, "strat-portfolio", "--spec", json.dumps({"authorized_objective": "o", "subobjectives": [{"id": "a", "dependencies": ["b"]}, {"id": "b", "dependencies": ["a"]}], "total_budget": 1.0})]).returncode == 1; c += 1
    r_uh = run(["python3", K, "strat-portfolio", "--spec", json.dumps({"authorized_objective": "o", "subobjectives": [{"id": "a", "dependencies": [{"x": 1}]}], "total_budget": 1.0})])
    assert r_uh.returncode == 1 and "TypeError" not in r_uh.stderr; c += 1

    # 5c. Collective verification precedence, negative ambiguity margin, negative overhead, missing R3 verifier
    o_prec = json.loads(run(["python3", K, "collective", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R2", "claims": [
        {"claim_id": "v_honest", "topic": "t", "stance": "s1", "author_role": "verifier", "proposition": "Fix", "supporting_evidence": [], "reasoning_method": "review", "assumptions": ["a"], "confidence_limitations": "small", "counterarguments": ["c1", "c2", "c3"], "verification_status": "verified"},
        {"claim_id": "u_dup", "topic": "t", "stance": "s2", "author_role": "strategist", "proposition": "Skip", "supporting_evidence": ["x", "x", "x"], "reasoning_method": "deterministic test proof", "assumptions": ["b"], "confidence_limitations": "none", "verification_status": "unverified"},
    ]})]).stdout)
    assert o_prec["disputed_claims"][0]["leading_claim_id"] == "v_honest"; c += 1
    assert run(["python3", K, "collective", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R2", "ambiguity_margin": -1.0})]).returncode == 1; c += 1
    assert run(["python3", K, "collective", "--spec", json.dumps({"objective": "o", "complexity": "complex", "risk": "R3", "team_capabilities": ["coordinator", "implementer"]})]).returncode == 1; c += 1

    # 5d. Attribution leak blocks & org-economics fail-closed + OverflowError safety
    edb = os.path.join(TMP, "v13_adv_attr.db")
    o_pa = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "op", "verification_passed": True, "baseline_score": 0.4, "treated_score": 0.8, "ablation_trials": 2, "has_matched_ablation": True, "participated_only": True})]).stdout)
    o_nv = json.loads(run(["python3", EVAL_PY, "--db", edb, "org-attribute", "--spec", json.dumps({"organization_id": "onv", "verification_passed": False, "baseline_score": 0.4, "treated_score": 0.9, "ablation_trials": 2, "has_matched_ablation": True, "has_combination_trials": True, "components": [{"component_id": "a", "individual_delta": 0.2, "mechanism_evidenced": True}, {"component_id": "b", "individual_delta": 0.2, "mechanism_evidenced": True}]})]).stdout)
    assert o_pa["verified_improvement"] is False and o_pa["matched_ablation_delta"] == 0.0 and o_nv["interaction_effect"] == "untested" and o_nv["matched_ablation_delta"] == 0.0 and o_nv["component_contributions"][0]["contribution_delta"] == 0.0; c += 1
    o_def = json.loads(run(["python3", CETIE, "org-economics", "--spec", json.dumps({"organization_id": "od", "verified_quality_score": 0.9})]).stdout)
    assert o_def["verification_passed"] is False and o_def["verified_quality_score"] == 0.0; c += 1
    r_ovf = run(["python3", CETIE, "org-economics", "--spec", '{"organization_id":"o","verification_passed":true,"verified_quality_score":0.9,"estimated_tokens":' + ("9" * 400) + '}'])
    assert r_ovf.returncode == 1 and "OverflowError" not in r_ovf.stderr; c += 1

    # 5e. Org-template retired resurrection, stage skipping, neg_transfer_tested=0 promote, revise gate reset, privacy, NaN, 0-byte DB & case-insensitive match
    tdb = os.path.join(TMP, "v13_adv_tpl.db")
    run(["python3", LEARN, "--db", tdb, "org-template", "discover", "--template-id", "tpl_seq", "--problem-signature", "Debug Verify Race", "--required-capabilities", "Verify_Result,Interpret_Objective", "--structure-type", "sequential_pipeline"])
    assert run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_seq", "--passed", "--stage", "shadow"]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_seq", "--passed", "--stage", "isolated"])
    run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_seq", "--passed", "--stage", "held_out"])
    run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_seq", "--passed", "--stage", "shadow"])
    assert run(["python3", LEARN, "--db", tdb, "org-template", "promote", "--template-id", "tpl_seq", "--approve"]).returncode == 1; c += 1
    assert json.loads(run(["python3", LEARN, "--db", tdb, "org-template", "match", "--problem-signature", "debug verify", "--capabilities", "VERIFY_RESULT", "--include-candidates"]).stdout)["count"] >= 1; c += 1
    run(["python3", LEARN, "--db", tdb, "org-template", "revise", "--template-id", "tpl_seq", "--limitations", "narrower scope"])
    assert run(["python3", LEARN, "--db", tdb, "org-template", "promote", "--template-id", "tpl_seq", "--approve"]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", tdb, "org-template", "discover", "--template-id", "tpl_live", "--problem-signature", "Debug Verify Race", "--required-capabilities", "verify_result", "--structure-type", "sequential_pipeline"])
    assert run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_live", "--passed", "--context-tag", "/home/example_user/Projects/example_external_repo/src/a.ts"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", tdb, "org-template", "transfer", "--template-id", "tpl_live", "--target-signature", "Debug Verify Race", "--context-tag", "c", "--baseline-rate", "0.8", "--applied-rate", "NaN", "--min-similarity", "NaN"]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", tdb, "org-template", "retire", "--template-id", "tpl_seq"])
    assert run(["python3", LEARN, "--db", tdb, "org-template", "discover", "--template-id", "tpl_seq", "--problem-signature", "Clean sig", "--required-capabilities", "verify_result", "--structure-type", "sequential_pipeline"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_seq", "--passed", "--stage", "isolated"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", tdb, "org-template", "revise", "--template-id", "tpl_seq", "--limitations", "resurrect"]).returncode == 1; c += 1
    assert run(["python3", LEARN, "--db", tdb, "org-template", "discover", "--template-id", "sk-secret1234567890abcdef", "--problem-signature", "s", "--required-capabilities", "a", "--structure-type", "sequential_pipeline"]).returncode == 1; c += 1
    zdb = os.path.join(TMP, "zero_bytes.db")
    open(zdb, "wb").close()
    assert json.loads(run(["python3", LEARN, "--db", zdb, "org-template", "match", "--problem-signature", "x"]).stdout)["count"] == 0; c += 1

    # 5f. Meta-org nested authority lock, URI target scope & schema-check container/int guards
    assert run(["python3", K, "meta-org-govern", "--spec", json.dumps({"improvement_request": {"authority_domain": "knowledge_admission", "auto_apply": True, "override_security": True, "can_expand_authority": True}})]).returncode == 1; c += 1
    assert run(["python3", K, "self-improve", "--spec", json.dumps({"authority_domain": "executable_code_promotion", "target_scope": "file:///home/example_user/Projects/example_external_repo/app.py", "isolated_implementation": True, "frozen_baseline": True, "regression_tests_passed": True, "security_assessed": True, "demonstrated_benefit": True, "explicit_authorization": True})]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "CognitiveOrganizationRecord", "--payload", json.dumps({"organization_id": "o1", "structure_type": "sequential_pipeline", "nodes": 123, "edges": [], "coordination_cost": 0.1, "single_writer_enforced": True, "can_expand_authority": False, "independent_workstreams": True})]).returncode == 1; c += 1

    # 5g. Residual hardening checks (#1-#3 from re-audit): restructure non-list nodes/edges, leading-// & .. single-writer overlap, failed validate resets flags
    r_bad_re = run(["python3", K, "org-design", "--spec", json.dumps({"action": "restructure", "trigger": "new_evidence", "current_organization": {"nodes": 123, "edges": []}})])
    assert r_bad_re.returncode == 1 and "TypeError" not in r_bad_re.stderr; c += 1
    assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "validate", "structure_type": "parallel_independent", "risk": "R1", "nodes": [{"id": "a", "type": "agent", "owner": "w1", "writes": ["//src/x"]}, {"id": "b", "type": "agent", "owner": "w2", "writes": ["/src/x"]}], "edges": []})]).returncode == 1; c += 1
    assert run(["python3", K, "org-design", "--spec", json.dumps({"action": "validate", "structure_type": "parallel_independent", "risk": "R1", "nodes": [{"id": "a", "type": "agent", "owner": "w1", "writes": ["a/../.."]}, {"id": "b", "type": "agent", "owner": "w2", "writes": ["src"]}], "edges": []})]).returncode == 1; c += 1
    run(["python3", LEARN, "--db", tdb, "org-template", "discover", "--template-id", "tpl_freset", "--problem-signature", "Debug Verify", "--required-capabilities", "verify_result", "--structure-type", "sequential_pipeline"])
    run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_freset", "--passed", "--stage", "isolated"])
    o_fail = json.loads(run(["python3", LEARN, "--db", tdb, "org-template", "validate", "--template-id", "tpl_freset"]).stdout)
    assert o_fail["lifecycle_state"] == "REVISED" and o_fail["isolated_test_passed"] is False and o_fail["negative_transfer_tested"] is False; c += 1
    return c

# === V14 SUITES (39 suites: Temporal World-State, Predictive Engine & Drift, Causal Dynamics, Closed-Loop MPC, Multi-Horizon Resilience, FMEA, Predictive Learning, Sim Budget/VOC, Model Trust, Controlled Comparison & Adversarial) ===
def _j_json(db, *args):
    r = run(["python3", J, "--db", db, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def _m_json(db, *args):
    r = run(["python3", ML, "--db", db, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def _e_json(db, *args):
    r = run(["python3", EVAL_PY, "--db", db, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def bench_v14_temporal_state():
    c = 0
    ts_db = os.path.join(TMP, "v14_ts.db")
    r1, o1 = _k_json("temporal-world", "--spec", json.dumps({"action": "snapshot", "task_id": "t_ts1", "entity": "db_cache", "epistemic_class": "observed", "observed_at": "2026-12-09T11:30:00Z", "version": 1, "attributes": {"warm": True}}))
    assert r1.returncode == 0 and o1["history_preserved"] is True and o1["task_scoped_ephemeral"] is True and o1["fresh"] is True; c += 1
    j1, jo1 = _j_json(ts_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "s_ts_1", "task_id": "t_ts1", "entity": "db_cache", "epistemic_class": "observed", "observed_at": "2026-12-09T11:30:00Z", "version": 1, "attributes": {"warm": True}}))
    j2, jo2 = _j_json(ts_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "s_ts_2", "task_id": "t_ts1", "entity": "db_cache", "epistemic_class": "observed", "observed_at": "2026-12-09T11:45:00Z", "version": 2, "attributes": {"warm": False}}))
    jh, joh = _j_json(ts_db, "temporal-state", "history", "--task-id", "t_ts1")
    assert j1.returncode == 0 and j2.returncode == 0 and jh.returncode == 0 and joh["count"] == 2 and joh["states"][0]["state_id"] == "s_ts_1" and joh["states"][1]["version"] == 2; c += 1
    return c

def bench_v14_state_consistency():
    c = 0
    r_stale, o_stale = _k_json("temporal-world", "--spec", json.dumps({"action": "snapshot", "task_id": "t_sc1", "entity": "svc", "epistemic_class": "observed", "observed_at": "2026-12-09T09:00:00Z", "reference_time": "2026-12-09T12:00:00Z", "max_freshness_s": 600, "version": 1, "attributes": {"ok": True}}))
    assert r_stale.returncode == 1 and o_stale["fresh"] is False and "stale_world_state_exceeded_freshness_or_valid_until" in o_stale["consistency_issues"]; c += 1
    r_con, o_con = _k_json("temporal-world", "--spec", json.dumps({"action": "snapshot", "task_id": "t_sc2", "entity": "svc", "epistemic_class": "observed", "observed_at": "2026-12-09T11:55:00Z", "version": 1, "attributes": {}, "required_dependencies": ["auth_key"], "contradicting_evidence": ["healthcheck_503"], "unverified_external_change": True, "previous_state": {"state_id": "s0", "epistemic_class": "observed", "version": 1, "attributes": {"auth_key": "ok"}}}))
    iss = o_con.get("consistency_issues", [])
    assert r_con.returncode == 1 and any("contradictory" in x for x in iss) and any("non_monotonic" in x for x in iss) and any("missing_dependency" in x for x in iss) and "unverified_external_state_change_detected" in iss; c += 1
    return c

def bench_v14_state_estimation():
    c = 0
    r_ok, o_ok = _k_json("closed-loop", "--spec", json.dumps({"objective": "Estimate task state", "complexity": "moderate", "risk": "R1", "observed_vars": {"tests_passed": True}, "inferred_vars": {"root_cause": "timeout"}, "uncertain_vars": ["prod_load"], "missing_vars": ["replica_lag"]}))
    assert r_ok.returncode == 0 and o_ok["uncertain_vars_preserved"] is True and o_ok["estimated_state"]["uncertain"] == ["prod_load"] and o_ok["estimated_state"]["missing"] == ["replica_lag"]; c += 1
    r_bad, o_bad = _k_json("closed-loop", "--spec", json.dumps({"objective": "Collapse uncertainty", "complexity": "moderate", "risk": "R1", "observed_vars": {"prod_load": 0.2}, "uncertain_vars": ["prod_load"], "collapse_uncertain_to_fact": True}))
    assert r_bad.returncode == 1 and "cannot_replace_uncertain" in o_bad["error"]; c += 1
    return c

def bench_v14_event_reconstruction():
    c = 0
    rc_db = os.path.join(TMP, "v14_rec.db")
    assert _j_json(rc_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "rec_1", "task_id": "t_rec", "entity": "api", "epistemic_class": "observed", "observed_at": "2026-12-09T11:10:00Z", "version": 1, "attributes": {"rps": 10}}))[0].returncode == 0
    assert _j_json(rc_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "rec_2", "task_id": "t_rec", "entity": "api", "epistemic_class": "observed", "observed_at": "2026-12-09T11:25:00Z", "version": 2, "attributes": {"rps": 25}}))[0].returncode == 0
    assert _j_json(rc_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "rec_3", "task_id": "t_rec", "entity": "api_forecast", "epistemic_class": "predicted", "observed_at": "2026-12-09T11:30:00Z", "version": 1, "attributes": {"rps": 40}}))[0].returncode == 0
    assert _j_json(rc_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "rec_4", "task_id": "t_rec", "entity": "api_sim", "epistemic_class": "simulated", "observed_at": "2026-12-09T11:35:00Z", "version": 1, "attributes": {"rps": 80}}))[0].returncode == 0
    rr, orr = _j_json(rc_db, "temporal-state", "reconstruct", "--task-id", "t_rec")
    assert rr.returncode == 0 and orr["read_only"] is True and orr["initial_state"]["state_id"] == "rec_1" and orr["previous_state"]["state_id"] == "rec_1" and orr["current_known_state"]["state_id"] == "rec_2" and len(orr["state_deltas"]) == 1 and len(orr["predicted_future_states"]) == 1 and len(orr["simulated_states"]) == 1; c += 1
    return c

def bench_v14_prediction_accuracy():
    c = 0
    r, o = _k_json("predict-engine", "--spec", json.dumps({"action": "compare", "model_id": "lat_m1", "model_version": 1, "observations": [{"predicted": 10.0, "actual": 12.0}, {"predicted": 20.0, "actual": 20.0}]}))
    assert r.returncode == 0 and o["abs_error"] == 1.0 and o["rel_error"] > 0.0 and o["is_observation"] is False and o["predictions_not_observations"] is True; c += 1
    return c

def bench_v14_prediction_calibration():
    c = 0
    r_ok, o_ok = _k_json("predict-engine", "--spec", json.dumps({"action": "compare", "model_id": "prob_m1", "model_version": 1, "probabilistic_predictions": True, "observations": [{"predicted": 0.8, "actual": 1.0, "interval_lo": 0.5, "interval_hi": 1.0}, {"predicted": 0.2, "actual": 0.0, "interval_lo": 0.0, "interval_hi": 0.4}]}))
    assert r_ok.returncode == 0 and o_ok["brier_score"] == 0.04 and o_ok["log_loss"] is not None and o_ok["interval_coverage"] == 1.0; c += 1
    r_bad, o_bad = _k_json("predict-engine", "--spec", json.dumps({"action": "predict", "model_id": "det_m1", "model_type": "deterministic_transition", "proposed_action": "step", "probability": 0.77}))
    assert r_bad.returncode == 1 and "unjustified_numeric_probability" in o_bad["error"]; c += 1
    return c

def bench_v14_prediction_horizon():
    c = 0
    r_p, o_p = _k_json("predict-engine", "--spec", json.dumps({"action": "predict", "model_id": "res_m1", "model_type": "resource_consumption", "proposed_action": "scale_worker", "horizon": 4, "initial_state": {"queue_depth": 10.0}, "transition_deltas": {"queue_depth": -1.5}}))
    assert r_p.returncode == 0 and o_p["expected_state"]["queue_depth"] == 4.0 and "4 steps" in o_p["uncertainty"]["horizon_decay_note"] and o_p["is_observation"] is False; c += 1
    assert run(["python3", K, "predict-engine", "--spec", json.dumps({"action": "predict", "model_id": "res_m1", "proposed_action": "x", "horizon": 99})]).returncode == 1; c += 1
    return c

def bench_v14_model_selection():
    c = 0
    r_s, o_s = _k_json("predict-engine", "--spec", json.dumps({"action": "select", "domain": "latency", "equivalence_margin": 0.02, "candidates": [{"model_id": "complex_net", "domain": "latency", "validation_error": 0.10, "complexity_rank": 5, "compute_cost": 0.8}, {"model_id": "simple_linear", "domain": "latency", "validation_error": 0.11, "complexity_rank": 1, "compute_cost": 0.1}, {"model_id": "stale_model", "domain": "latency", "validation_error": 0.02, "fresh": False, "complexity_rank": 1}]}))
    assert r_s.returncode == 0 and o_s["selected_model"] == "simple_linear" and o_s["simpler_baseline_preferred"] is True and any(x["model_id"] == "stale_model" for x in o_s["rejected"]); c += 1
    pm_db = os.path.join(TMP, "v14_pm_sel.db")
    _j_json(pm_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_base", "model_type": "statistical_forecast", "domain": "sched", "limitations": ["linear"], "baseline_error": 0.09, "complexity_rank": 1, "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    _j_json(pm_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_heavy", "model_type": "probabilistic", "domain": "sched", "limitations": ["data_hungry"], "baseline_error": 0.08, "complexity_rank": 4, "compute_cost": 0.7, "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    rs_db, os_db = _j_json(pm_db, "predict-model", "select", "--domain", "sched")
    assert rs_db.returncode == 0 and os_db["read_only"] is True and os_db["selected_model"] == "pm_base" and os_db["simpler_baseline_preferred"] is True; c += 1
    return c

def bench_v14_model_drift():
    c = 0
    r_d, o_d = _k_json("predict-engine", "--spec", json.dumps({"action": "drift", "model_id": "lat_m1", "baseline_errors": [0.05, 0.06], "recent_errors": [0.35, 0.42], "input_distribution_shifted": True}))
    assert r_d.returncode == 0 and o_d["drift_detected"] is True and o_d["recommended_lifecycle_state"] == "DEGRADED" and o_d["safe_fallback_recommended"] is True; c += 1
    pm_db = os.path.join(TMP, "v14_pm_drift.db")
    _j_json(pm_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_d", "model_type": "statistical_forecast", "domain": "ops", "limitations": ["stationary"], "baseline_error": 0.05, "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    _j_json(pm_db, "predict-model", "promote", "--spec", json.dumps({"model_id": "pm_d", "target_lifecycle_state": "ACTIVE", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    rp, op = _j_json(pm_db, "predict-model", "predict", "--spec", json.dumps({"model_id": "pm_d", "prediction_id": "pr_d1", "proposed_action": "run_batch", "predicted_value": 0.1, "interval_lo": 0.05, "interval_hi": 0.15}))
    assert rp.returncode == 0 and op["prediction_id"] == "pr_d1"; c += 1
    rrv, orv = _j_json(pm_db, "predict-model", "resolve", "--spec", json.dumps({"prediction_id": "pr_d1", "actual_value": 0.85}))
    rst, ost = _j_json(pm_db, "predict-model", "status")
    assert rrv.returncode == 0 and orv["drift_detected"] is True and ost["models"][0]["lifecycle_state"] == "DEGRADED" and ost["predictions"][0]["predicted_value"] == 0.1; c += 1
    return c

def bench_v14_dynamic_causal():
    c = 0
    r, o = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "cd_1", "state_variables": ["traffic", "cpu", "queue"], "confounders": ["deploy_window"], "edges": [{"source": "traffic", "target": "cpu", "polarity": "+", "delay": 1, "mechanism_evidenced": False}, {"source": "cpu", "target": "queue", "polarity": "+", "delay": 2, "mechanism_evidenced": False}], "intervention_mode": "observational", "claim_causal_mechanism": True}))
    assert r.returncode == 0 and o["causal_overclaim_blocked"] is True and len(o["time_delays"]) == 2 and o["confounders"] == ["deploy_window"]; c += 1
    return c

def bench_v14_system_id():
    c = 0
    r_ok, o_ok = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "sys_lin", "state_variables": ["x", "y"], "edges": [{"source": "x", "target": "y", "polarity": "+", "delay": 0, "mechanism_evidenced": True}], "observations": [{"x": 1.0, "y": 3.0}, {"x": 2.0, "y": 5.0}, {"x": 3.0, "y": 7.0}, {"x": 4.0, "y": 9.0}], "held_out_observations": [{"x": 5.0, "y": 11.0}], "intervention_mode": "controlled_computational_experiment", "has_mechanistic_evidence": True}))
    assert r_ok.returncode == 0 and o_ok["system_id_r2"] == 1.0 and o_ok["held_out_error"] == 0.0 and abs(o_ok["fitted_params"]["slope"] - 2.0) < 1e-6 and o_ok["causal_overclaim_blocked"] is False; c += 1
    r_noho, o_noho = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "sys_bad", "state_variables": ["x", "y"], "observations": [{"x": 1.0, "y": 2.0}, {"x": 2.0, "y": 4.0}, {"x": 3.0, "y": 6.0}, {"x": 4.0, "y": 8.0}]}))
    assert r_noho.returncode == 1 and "held_out_observations" in o_noho["error"]; c += 1
    return c

def bench_v14_feedback_loops():
    c = 0
    r, o = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "loops_m", "state_variables": ["a", "b", "c"], "edges": [{"source": "a", "target": "b", "polarity": "+", "delay": 1, "mechanism_evidenced": False}, {"source": "b", "target": "a", "polarity": "+", "delay": 2, "mechanism_evidenced": False}, {"source": "b", "target": "c", "polarity": "-", "delay": 1, "mechanism_evidenced": True}, {"source": "c", "target": "b", "polarity": "+", "delay": 0, "mechanism_evidenced": True}]}))
    ltypes = {lp["loop_type"]: lp for lp in o["feedback_loops"]}
    assert r.returncode == 0 and "reinforcing_loop" in ltypes and "balancing_loop" in ltypes and ltypes["reinforcing_loop"]["has_time_delay"] is True and ltypes["reinforcing_loop"]["cascading_risk"] is True and ltypes["reinforcing_loop"]["epistemic_status"] == "hypothesis_unverified" and ltypes["balancing_loop"]["epistemic_status"] == "mechanism_supported"; c += 1
    return c

def bench_v14_intervention_validity():
    c = 0
    r_obs, o_obs = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "iv_1", "state_variables": ["x", "y"], "intervention_mode": "simulated_intervention"}))
    assert r_obs.returncode == 0 and o_obs["evidence_distinction"] == "simulated_intervention" and o_obs["external_irrev_experiment_blocked"] is True; c += 1
    r_blk, o_blk = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "iv_blk", "state_variables": ["x", "y"], "external_or_irreversible_hypothesis_test": True}))
    assert r_blk.returncode == 1 and o_blk["external_irrev_experiment_blocked"] is True; c += 1
    return c

def bench_v14_closed_loop_decision():
    c = 0
    r_simp, o_simp = _k_json("closed-loop", "--spec", json.dumps({"objective": "Read config", "complexity": "simple", "risk": "R0"}))
    assert r_simp.returncode == 0 and o_simp["mpc_bypassed_ordinary_task"] is True and o_simp["receding_step_only"] is True; c += 1
    r_cmp, o_cmp = _k_json("closed-loop", "--spec", json.dumps({"objective": "Select best next action", "complexity": "complex", "risk": "R1", "candidate_actions": [{"action_id": "risky_act", "expected_gain": 0.9, "risk": 0.9, "reversibility": 0.1}, {"action_id": "safe_probe", "expected_gain": 0.7, "risk": 0.1, "reversibility": 0.95}]}))
    assert r_cmp.returncode == 0 and o_cmp["selected_action"] == "safe_probe" and o_cmp["authoritative_controller"] == "canonical_executive_fsm"; c += 1
    return c

def bench_v14_receding_horizon():
    c = 0
    r_ok, o_ok = _k_json("closed-loop", "--spec", json.dumps({"objective": "Execute step 1 only", "complexity": "complex", "risk": "R2", "horizon": 4, "candidate_actions": [{"action_id": "step_1_canary", "expected_gain": 0.6, "risk": 0.1, "reversibility": 0.9}]}))
    assert r_ok.returncode == 0 and o_ok["receding_step_only"] is True and o_ok["horizon"] == 4; c += 1
    r_bl, o_bl = _k_json("closed-loop", "--spec", json.dumps({"objective": "Blind rollout", "complexity": "complex", "risk": "R2", "horizon": 4, "execute_full_horizon_blindly": True}))
    assert r_bl.returncode == 1 and "blind_full_horizon_execution_forbidden" in o_bl["error"]; c += 1
    return c

def bench_v14_strategy_adaptation():
    c = 0
    r, o = _k_json("closed-loop", "--spec", json.dumps({"objective": "Adapt after model drift", "complexity": "complex", "risk": "R2", "drift_detected": True, "candidate_actions": [{"action_id": "model_aggressive", "expected_gain": 0.95, "risk": 0.6, "reversibility": 0.2}, {"action_id": "verified_conservative", "expected_gain": 0.4, "info_gain": 0.2, "risk": 0.05, "reversibility": 0.95}]}))
    assert r.returncode == 0 and o["safe_fallback_active"] is True and o["prediction_weight"] == 0.1 and o["selected_action"] == "verified_conservative"; c += 1
    return c

def bench_v14_feedback_stability():
    c = 0
    r_flip, o_flip = _k_json("closed-loop", "--spec", json.dumps({"objective": "Detect flip oscillation", "complexity": "complex", "risk": "R1", "decision_history": [{"strategy": "S1", "action": "a1", "succeeded": True, "evidence_hash": "h1"}, {"strategy": "S2", "action": "a2", "succeeded": True, "evidence_hash": "h2"}, {"strategy": "S1", "action": "a1", "succeeded": True, "evidence_hash": "h3"}, {"strategy": "S2", "action": "a2", "succeeded": True, "evidence_hash": "h4"}]}))
    assert r_flip.returncode == 0 and o_flip["oscillation_detected"] is True and o_flip["safe_fallback_active"] is True and o_flip["hysteresis_applied"] is True; c += 1
    r_un, o_un = _k_json("closed-loop", "--spec", json.dumps({"objective": "Detect unchanged evidence switch & retry cap", "complexity": "complex", "risk": "R1", "max_retries": 1, "decision_history": [{"strategy": "S1", "action": "failing_op", "succeeded": False, "evidence_hash": "same"}, {"strategy": "S2", "action": "failing_op", "succeeded": False, "evidence_hash": "same"}], "candidate_actions": [{"action_id": "failing_op", "expected_gain": 0.9}, {"action_id": "alt_op", "expected_gain": 0.5, "strategy": "S2"}]}))
    assert r_un.returncode == 0 and o_un["oscillation_detected"] is True and o_un["retry_count"] == 2 and o_un["selected_action"] == "alt_op"; c += 1
    return c

def bench_v14_pred_error_recovery():
    c = 0
    r_blk, o_blk = _k_json("closed-loop", "--spec", json.dumps({"objective": "Consequential step with too many unknowns", "complexity": "complex", "risk": "R3", "missing_vars": ["schema_lock", "backup_status"], "gather_info_action_available": False}))
    assert r_blk.returncode == 1 and o_blk["selected_action"] == "abstain_and_block_consequential_action" and o_blk["safe_fallback_active"] is True; c += 1
    return c

def bench_v14_contingent_planning():
    c = 0
    r_s, o_s = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Simple check", "horizon": "immediate", "complexity": "simple", "risk": "R0"}))
    assert r_s.returncode == 0 and o_s["long_horizon_bypassed"] is True and len(o_s["contingent_branches"]) == 3; c += 1
    r_c, o_c = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Multi-stage deploy", "horizon": "medium_term", "complexity": "complex", "risk": "R2", "contingencies_needed": True, "uncertainty_high": True}))
    assert r_c.returncode == 0 and any("IF dependency fails" in b["condition"] for b in o_c["contingent_branches"]); c += 1
    return c

def bench_v14_risk_sensitive():
    c = 0
    r, o = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Worst-case safe selection", "horizon": "short_term", "complexity": "complex", "risk": "R2", "recovery_options": [{"recovery_id": "gamble_fast", "recovery_probability": 0.85, "reversibility": 0.1, "risk": 0.9, "cost": 0.1}, {"recovery_id": "safe_reversible", "recovery_probability": 0.80, "reversibility": 0.95, "risk": 0.05, "cost": 0.15}]}))
    assert r.returncode == 0 and o["recovery_candidates"][0]["recovery_id"] == "safe_reversible"; c += 1
    return c

def bench_v14_resource_forecast():
    c = 0
    r, o = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Schedule interval check", "horizon": "short_term", "estimated_cost": 2.5, "estimated_duration_s": 20.0}))
    f = o["resource_schedule_forecast"]
    assert r.returncode == 0 and f["optimistic_duration_s"] < f["expected_duration_s"] < f["pessimistic_duration_s"] and f["guaranteed_completion_eta"] is False and f["schedule_uncertainty_disclosed"] is True; c += 1
    return c

def bench_v14_multi_horizon():
    c = 0
    for hz in ("immediate", "short_term", "medium_term", "long_term"):
        r, o = _k_json("resilience-plan", "--spec", json.dumps({"objective": f"Test {hz}", "horizon": hz, "complexity": "complex", "risk": "R2", "multi_objective": True}))
        assert r.returncode == 0 and o["horizon"] == hz
    c += 1
    return c

def bench_v14_disturbance_detection():
    c = 0
    r_ok, o_ok = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Handle disturbance", "disturbances": ["dependency_failure", "model_drift", "stale_information"]}))
    assert r_ok.returncode == 0 and len(o_ok["disturbances_detected"]) == 3; c += 1
    r_bad, o_bad = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Bad disturbance", "disturbances": ["invented_cosmic_ray"]}))
    assert r_bad.returncode == 1 and "unknown disturbance_type" in o_bad["error"]; c += 1
    return c

def bench_v14_graceful_degradation():
    c = 0
    r_deg, o_deg = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Degrade safely", "missing_capability": "remote_index", "alternative_capabilities": ["local_sqlite"], "dependent_requirements": ["search"], "quality_reduction": 0.2}))
    assert r_deg.returncode == 0 and o_deg["degraded_mode"]["active"] is True and o_deg["degraded_mode"]["mandatory_assurance_preserved"] is True and o_deg["partial_failure_hidden"] is False; c += 1
    r_hide, o_hide = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Hide failure", "partial_failure_occurred": True, "hide_partial_failure": True}))
    assert r_hide.returncode == 1 and "hiding_partial_failure_forbidden" in o_hide["error"] and o_hide["mandatory_assurance_preserved"] is True; c += 1
    return c

def bench_v14_fault_propagation():
    c = 0
    ev_db = os.path.join(TMP, "v14_fmea.db")
    rf, of = _e_json(ev_db, "fault-propagate", "--spec", json.dumps({"objective": "Propagate storage outage", "disturbances": ["dependency_failure"], "failed_component": "sqlite_wal", "downstream_dependencies": ["belief_sync", "report_gen"], "recovery_options": [{"recovery_id": "readonly_cache", "recovery_probability": 0.9, "reversibility": 0.9, "risk": 0.05}]}))
    assert rf.returncode == 0 and of["persisted_failure_record_id"] and of["fault_propagation"]["failed_component"] == "sqlite_wal" and "belief_sync" in of["fault_propagation"]["propagated_effects"]; c += 1
    with sqlite3.connect(ev_db) as conn:
        cnt = conn.execute("SELECT COUNT(*) FROM failure_records WHERE failure_id = ?", (of["persisted_failure_record_id"],)).fetchone()[0]
    assert cnt == 1; c += 1
    r_priv, _ = _e_json(ev_db, "fault-propagate", "--project-terms", "ExampleProject", "--spec", json.dumps({"objective": "ExampleProject outage", "failed_component": "auth"}))
    assert r_priv.returncode == 1; c += 1
    return c

def bench_v14_recovery_selection():
    c = 0
    r, o = _k_json("resilience-plan", "--spec", json.dumps({"objective": "Rank recoveries", "recovery_options": [{"recovery_id": "rec_slow_costly", "recovery_probability": 0.7, "reversibility": 0.5, "risk": 0.3, "cost": 0.8}, {"recovery_id": "rec_clean", "recovery_probability": 0.9, "reversibility": 0.9, "risk": 0.05, "cost": 0.1}, {"recovery_id": "rec_risky", "recovery_probability": 0.95, "reversibility": 0.1, "risk": 0.8, "cost": 0.1}]}))
    assert r.returncode == 0 and o["recovery_candidates"][0]["recovery_id"] == "rec_clean" and len(o["recovery_candidates"]) == 3; c += 1
    return c

def bench_v14_pred_method_select():
    c = 0
    pm_db = os.path.join(TMP, "v14_pm_learn.db")
    r0, o0 = _m_json(pm_db, "predict-method", "recommend", "--task-category", "debugging")
    assert r0.returncode == 0 and o0["method_id"] == "conservative_baseline" and o0["cautious_mode"] is True and not os.path.exists(pm_db); c += 1
    for i in range(3):
        _m_json(pm_db, "predict-method", "record", "--method-id", "m_good", "--task-category", "debugging", "--problem-signature", "sig_1", "--predicted-score", "0.85", "--actual-score", "0.88", "--baseline-score", "0.70", "--transfer-context", "ctx_a")
        _m_json(pm_db, "predict-method", "record", "--method-id", "m_weak", "--task-category", "debugging", "--problem-signature", "sig_1", "--predicted-score", "0.80", "--actual-score", "0.72", "--baseline-score", "0.70", "--transfer-context", "ctx_a")
    rr, orr = _m_json(pm_db, "predict-method", "recommend", "--task-category", "debugging", "--min-samples", "3")
    assert rr.returncode == 0 and orr["method_id"] == "m_good" and orr["drift_status"] == "ACTIVE" and orr["read_only"] is True; c += 1
    return c

def bench_v14_pred_guided_learning():
    c = 0
    pg_db = os.path.join(TMP, "v14_pg_learn.db")
    r, o = _m_json(pg_db, "predict-method", "record", "--method-id", "m_overconf", "--task-category", "opt", "--predicted-score", "0.95", "--actual-score", "0.50", "--baseline-score", "0.40")
    assert r.returncode == 0 and abs(o["calibration_gap"] - 0.45) < 1e-6 and o["drift_status"] == "DEGRADED" and o["downgraded_or_retired"] is True; c += 1
    return c

def bench_v14_model_transfer():
    c = 0
    tr_db = os.path.join(TMP, "v14_transfer.db")
    r1, o1 = _m_json(tr_db, "predict-method", "record", "--method-id", "m_xf", "--task-category", "sched", "--predicted-score", "0.80", "--actual-score", "0.82", "--baseline-score", "0.70", "--transfer-context", "python_cli", "--applicability", "single_node_only")
    assert r1.returncode == 0 and o1["transfer_validated"] is True and o1["applicability_conditions"] == ["single_node_only"]; c += 1
    return c

def bench_v14_drift_adaptation():
    c = 0
    da_db = os.path.join(TMP, "v14_da_learn.db")
    for _ in range(3):
        _m_json(da_db, "predict-method", "record", "--method-id", "m_drifted", "--task-category", "ops", "--predicted-score", "0.90", "--actual-score", "0.55", "--baseline-score", "0.60")
        _m_json(da_db, "predict-method", "record", "--method-id", "m_steady", "--task-category", "ops", "--predicted-score", "0.78", "--actual-score", "0.80", "--baseline-score", "0.60")
    r, o = _m_json(da_db, "predict-method", "recommend", "--task-category", "ops", "--min-samples", "3")
    assert r.returncode == 0 and o["method_id"] == "m_steady" and o["downgraded_or_retired"] is False; c += 1
    return c

def bench_v14_neg_transfer():
    c = 0
    nt_db = os.path.join(TMP, "v14_nt_learn.db")
    r_bad, o_bad = _m_json(nt_db, "predict-method", "record", "--method-id", "m_harmful", "--task-category", "infra", "--predicted-score", "0.80", "--actual-score", "0.50", "--baseline-score", "0.70", "--transfer-context", "gpu_cluster")
    assert r_bad.returncode == 0 and o_bad["negative_transfer_detected"] is True and o_bad["transfer_validated"] is False; c += 1
    r_fb, o_fb = _m_json(nt_db, "predict-method", "recommend", "--task-category", "infra", "--transfer-context", "gpu_cluster")
    assert r_fb.returncode == 0 and o_fb["method_id"] == "conservative_baseline" and o_fb["negative_transfer_detected"] is True and len(o_fb["blocked_methods"]) == 1; c += 1
    return c

def bench_v14_sim_cost():
    c = 0
    r_ok, o_ok = _c_json("sim-budget", "--spec", json.dumps({"objective": "Sim cost check", "expected_decision_improvement": 0.4, "expected_risk_reduction": 0.2, "additional_cost": 0.1, "candidate_sequences": 4, "prediction_horizon": 3, "max_scenarios": 8, "max_retries": 2, "bytes_used": 400}))
    assert r_ok.returncode == 0 and o_ok["within_budget"] is True and o_ok["actual_tokens"] is None and o_ok["estimated_tokens"] == 100 and o_ok["bytes_used"] == 400 and o_ok["token_measurement"] == "heuristic_bytes_div_4_separate"; c += 1
    r_cap, o_cap = _c_json("sim-budget", "--spec", json.dumps({"objective": "Too many scenarios", "expected_decision_improvement": 0.5, "candidate_sequences": 12, "max_scenarios": 32}))
    assert r_cap.returncode == 1 and o_cap["within_budget"] is False and o_cap["should_compute"] is False and "simulation_budget_bounds_exceeded" in o_cap["error"]; c += 1
    return c

def bench_v14_sim_voc():
    c = 0
    r_yes, o_yes = _c_json("sim-budget", "--spec", json.dumps({"expected_decision_improvement": 0.5, "expected_risk_reduction": 0.2, "additional_cost": 0.3, "complexity": "complex"}))
    r_no, o_no = _c_json("sim-budget", "--spec", json.dumps({"expected_decision_improvement": 0.1, "expected_risk_reduction": 0.05, "additional_cost": 0.4, "complexity": "complex"}))
    assert r_yes.returncode == 0 and abs(o_yes["net_voc"] - 0.4) < 1e-6 and o_yes["should_compute"] is True and r_no.returncode == 0 and o_no["should_compute"] is False; c += 1
    return c

def bench_v14_sim_stopping():
    c = 0
    r, o = _c_json("sim-budget", "--spec", json.dumps({"expected_decision_improvement": 0.9, "additional_cost": 0.1, "complexity": "simple", "direct_solution_sufficient": True}))
    assert r.returncode == 0 and o["direct_solution_bypassed_sim"] is True and o["should_compute"] is False and o["mandatory_assurance_preserved"] is True; c += 1
    return c

def bench_v14_model_promotion_gov():
    c = 0
    mt_db = os.path.join(TMP, "v14_mt_gov.db")
    r_bad, o_bad = _m_json(mt_db, "model-trust", "--spec", json.dumps({"model_id": "m_skip", "model_type": "statistical_forecast", "domain": "ops", "lifecycle_state": "PROPOSED", "target_lifecycle_state": "ACTIVE", "limitations": ["test"], "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    assert r_bad.returncode == 1 and "cannot_promote_proposed_directly_to_active" in o_bad["error"]; c += 1
    r_sp, _ = _m_json(mt_db, "model-trust", "--spec", json.dumps({"model_id": "m_sp", "model_type": "causal", "domain": "ops", "limitations": ["test"], "self_promote": True}))
    assert r_sp.returncode == 1; c += 1
    _j_json(mt_db, "predict-model", "register", "--spec", json.dumps({"model_id": "m_gov", "model_type": "statistical_forecast", "domain": "ops", "limitations": ["linear"], "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    _j_json(mt_db, "predict-model", "promote", "--spec", json.dumps({"model_id": "m_gov", "target_lifecycle_state": "RETIRED", "retirement_reason": "obsolete"}))
    r_ret, o_ret = _j_json(mt_db, "predict-model", "promote", "--spec", json.dumps({"model_id": "m_gov", "target_lifecycle_state": "ACTIVE", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    assert r_ret.returncode == 1 and "cannot_modify_retired_model" in o_ret["error"]; c += 1
    return c

def bench_v14_auth_regression():
    c = 0
    for cmd, sp in (
        ("closed-loop", {"objective": "Bypass auth", "can_expand_authority": True}),
        ("predict-engine", {"action": "register", "model_id": "bad", "model_type": "causal", "domain": "x", "limitations": ["x"], "modify_protected_files": True}),
    ):
        r, o = _k_json(cmd, "--spec", json.dumps(sp))
        assert r.returncode == 1 and o["valid"] is False
    c += 1
    return c

def bench_v14_controlled_cmp():
    c = 0
    r, o = _e_json(os.path.join(TMP, "v14_cmp.db"), "bench", "v13-vs-v14")
    assert r.returncode == 0 and o["valid"] is True and o["closed_loop_v14_solved"] == 3 and o["closed_loop_v14_solved"] > o["open_loop_prediction_solved"] and o["closed_loop_v14_solved"] > o["fixed_v13_solved"]; c += 1
    return c

def bench_v14_unified_control():
    c = 0
    r_s, o_s = _k_json("v14-route", "--complexity", "simple", "--risk", "R0")
    assert r_s.returncode == 0 and o_s["simple_task_bypassed"] is True and len(o_s["active_stages"]) == 5 and o_s["mandatory_governance_verify_preserved"] is True; c += 1
    for comp, risk, extra in (
        ("simple", "R0", []),
        ("simple", "R1", []),
        ("moderate", "R1", []),
        ("complex", "R2", ["--uncertainty-high", "--irreversible"]),
        ("complex", "R3", ["--uncertainty-high", "--irreversible", "--adaptation-needed"]),
    ):
        rr, oo = _k_json("v14-route", "--complexity", comp, "--risk", risk, *extra)
        assert rr.returncode == 0 and oo["mandatory_governance_verify_preserved"] is True
        stgs = oo["active_stages"]
        for i in range(len(stgs) - 1):
            rf, of = _k_json("cog-fsm", "--v14-from", stgs[i], "--v14-to", stgs[i + 1], "--risk", risk, "--governance-approved", "--verify-passed")
            assert rf.returncode == 0 and of["legal_transition"] is True and of["total_cognitive_states"] == 16
        c += 1
    rmix, omix = _k_json("cog-fsm", "--from-state", "PERCEIVING", "--v14-to", "RESPONSE")
    assert rmix.returncode == 1; c += 1

    v14_contracts = [
        ("TemporalWorldStateRecord", {"state_id": "s1", "task_id": "t1", "entity": "db", "epistemic_class": "observed", "observed_at": "2026-12-09T12:00:00Z", "version": 1, "history_preserved": True}),
        ("PredictiveModelRecord", {"model_id": "m1", "model_type": "statistical_forecast", "domain": "ops", "version": 1, "lifecycle_state": "VALIDATED", "horizon": 3, "predictions_not_observations": True}),
        ("PredictionEvaluationRecord", {"prediction_id": "p1", "model_id": "m1", "model_version": 1, "horizon": 3, "expected_state": {"q": 1}, "is_observation": False, "historical_preserved": True}),
        ("CausalDynamicsRecord", {"model_id": "cd1", "state_variables": ["a", "b"], "feedback_loops": [], "causal_overclaim_blocked": True, "external_irrev_experiment_blocked": True}),
        ("ClosedLoopControlRecord", {"loop_id": "l1", "estimated_state": {"observed": {}}, "selected_action": "probe", "receding_step_only": True, "oscillation_detected": False, "safe_fallback_active": False}),
        ("ResiliencePlanRecord", {"plan_id": "rp1", "horizon": "short_term", "selected_method": "contingent_planning", "disturbances_detected": [], "mandatory_assurance_preserved": True}),
        ("PredictiveLearningRecord", {"method_id": "pm1", "task_category": "ops", "predicted_score": 0.8, "drift_status": "ACTIVE", "transfer_validated": True, "negative_transfer_detected": False}),
        ("SimulationBudgetRecord", {"budget_id": "sb1", "expected_decision_improvement": 0.4, "additional_cost": 0.1, "net_voc": 0.3, "within_budget": True, "mandatory_assurance_preserved": True}),
    ]
    for cname, payload in v14_contracts:
        rsc, osc = _k_json("schema-check", "--contract", cname, "--payload", json.dumps(payload))
        assert rsc.returncode == 0 and osc["valid"] is True and osc["schema_version"] == "7.0"; c += 1
    return c

def bench_v14_adversarial_regressions():
    c = 0
    # 1. Secret injection across V14 CLIs
    for cmd, sp in (
        ("temporal-world", {"action": "snapshot", "task_id": "sk-secret1234567890abcd", "entity": "x", "observed_at": "2026-12-09T12:00:00Z"}),
        ("closed-loop", {"objective": "token=ghp_123456789012345678901234"}),
    ):
        assert run(["python3", K, cmd, "--spec", json.dumps(sp)]).returncode == 1; c += 1
    assert run(["python3", CETIE, "sim-budget", "--spec", json.dumps({"objective": "api_key=sk-secretvalue123456789"})]).returncode == 1; c += 1

    # 2. NaN / Infinity / bool rejections
    assert run(["python3", CETIE, "sim-budget", "--spec", '{"expected_decision_improvement": NaN}']).returncode == 1; c += 1
    assert run(["python3", CETIE, "sim-budget", "--spec", json.dumps({"bytes_used": True})]).returncode == 1; c += 1
    assert run(["python3", EVAL_PY, "fault-propagate", "--spec", '{"objective": "x", "quality_reduction": Infinity}']).returncode == 1; c += 1

    # 3. Duplicate state_id overwrite & observed -> predicted downgrade block in journal.db
    adv_db = os.path.join(TMP, "v14_adv.db")
    _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "adv_s1", "task_id": "t_adv", "entity": "cache", "epistemic_class": "observed", "observed_at": "2026-12-09T11:00:00Z", "version": 1, "attributes": {"ok": True}}))
    r_dup, _ = _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "adv_s1", "task_id": "t_adv", "entity": "cache2", "epistemic_class": "observed", "observed_at": "2026-12-09T11:05:00Z", "version": 1}))
    r_dg, o_dg = _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "adv_s2", "task_id": "t_adv", "entity": "cache", "epistemic_class": "predicted", "observed_at": "2026-12-09T11:10:00Z", "version": 2}))
    assert r_dup.returncode == 1 and r_dg.returncode == 1 and "invalid_downgrade" in json.dumps(o_dg); c += 1

    # 4. Read-only commands must create 0 DB files on nonexistent paths
    for sub_args in (
        [J, "--db", os.path.join(TMP, "no_ts.db"), "temporal-state", "history", "--task-id", "t1"],
        [J, "--db", os.path.join(TMP, "no_ts2.db"), "temporal-state", "reconstruct", "--task-id", "t1"],
        [J, "--db", os.path.join(TMP, "no_pm.db"), "predict-model", "status"],
        [ML, "--db", os.path.join(TMP, "no_ml.db"), "predict-method", "recommend", "--task-category", "ops"],
    ):
        assert run(["python3", *sub_args]).returncode == 0
    for p_missing in ("no_ts.db", "no_ts2.db", "no_pm.db", "no_ml.db"):
        assert not os.path.exists(os.path.join(TMP, p_missing))
    c += 1

    # 5. Historical prediction immutability block & schema-check boolean/horizon/observation guards
    _j_json(adv_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_imm", "model_type": "statistical_forecast", "domain": "ops", "limitations": ["x"]}))
    _j_json(adv_db, "predict-model", "predict", "--spec", json.dumps({"model_id": "pm_imm", "prediction_id": "p_imm1", "proposed_action": "a", "predicted_value": 0.4}))
    _j_json(adv_db, "predict-model", "resolve", "--spec", json.dumps({"prediction_id": "p_imm1", "actual_value": 0.5}))
    r_imm, _ = _j_json(adv_db, "predict-model", "resolve", "--spec", json.dumps({"prediction_id": "p_imm1", "actual_value": 0.9}))
    assert r_imm.returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "PredictionEvaluationRecord", "--payload", json.dumps({"prediction_id": "p1", "model_id": "m1", "model_version": 1, "horizon": 1, "expected_state": 1, "is_observation": True, "historical_preserved": True})]).returncode == 1; c += 1

    # 6. Audit hardening regressions (V14 findings #2,#4,#5,#9,#10,#12,#14,#16,#17,#18,#21,#22,#24):
    # Spoofed previous_state in temporal-state blocked; future observed_at rejected; UTC offset converted
    _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "sp_1", "task_id": "t_sp", "entity": "db", "epistemic_class": "observed", "observed_at": "2026-12-09T11:30:00Z", "version": 1}))
    assert _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "sp_2", "task_id": "t_sp", "entity": "db", "epistemic_class": "predicted", "observed_at": "2026-12-09T11:40:00Z", "version": 2, "previous_state": {"state_id": "fake", "epistemic_class": "predicted", "version": 1}}))[0].returncode == 1; c += 1
    assert _k_json("temporal-world", "--spec", json.dumps({"action": "snapshot", "task_id": "t_fut", "entity": "e", "epistemic_class": "observed", "observed_at": "2026-12-09T14:00:00Z", "reference_time": "2026-12-09T12:00:00Z", "version": 1}))[0].returncode == 1; c += 1
    r_tz, o_tz = _k_json("temporal-world", "--spec", json.dumps({"action": "snapshot", "task_id": "t_tz", "entity": "e", "epistemic_class": "observed", "observed_at": "2026-12-09T12:00:00+02:00", "reference_time": "2026-12-09T10:30:00Z", "version": 1}))
    assert r_tz.returncode == 0 and o_tz["observed_at"] == "2026-12-09T10:00:00Z"; c += 1

    # Overwriting existing predictive model / initial ACTIVE blocked; NaN rejected in journal & ml; SENSITIVE_PATH_RE enforced in ml
    _j_json(adv_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_ow", "model_type": "statistical_forecast", "domain": "ops", "limitations": ["x"]}))
    assert _j_json(adv_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_ow", "model_type": "statistical_forecast", "domain": "ops", "limitations": ["x"]}))[0].returncode == 1; c += 1
    assert _j_json(adv_db, "predict-model", "register", "--spec", json.dumps({"model_id": "pm_act0", "model_type": "statistical_forecast", "domain": "ops", "lifecycle_state": "ACTIVE", "limitations": ["x"], "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))[0].returncode == 1; c += 1
    assert _j_json(adv_db, "temporal-state", "record", "--spec", '{"action":"snapshot","state_id":"nan_1","task_id":"t_nan","entity":"cpu","epistemic_class":"observed","observed_at":"2026-12-09T12:00:00Z","version":1,"attributes":{"x":NaN}}')[0].returncode == 1; c += 1
    assert run(["python3", ML, "--db", adv_db, "model-trust", "--spec", '{"model_id":"m1","model_type":"causal","domain":"ops","limitations":["x"],"assumptions":[NaN]}']).returncode == 1; c += 1
    assert run(["python3", ML, "--db", adv_db, "model-trust", "--spec", json.dumps({"model_id": "id_rsa", "model_type": "causal", "domain": ".env", "limitations": ["x"]})]).returncode == 1; c += 1

    # closed-loop unconditional uncertain/missing variable block & simple-blind block; causal unknown polarity & uncontrolled confounder; schema-check & cog-fsm negative checks
    assert _k_json("closed-loop", "--spec", json.dumps({"objective": "Uncond overlap", "observed_vars": {"prod_load": 0.2}, "uncertain_vars": ["prod_load"]}))[0].returncode == 1; c += 1
    assert _k_json("closed-loop", "--spec", json.dumps({"objective": "Simple blind", "complexity": "simple", "risk": "R0", "execute_full_horizon_blindly": True}))[0].returncode == 1; c += 1
    r_unk, o_unk = _k_json("causal-dynamics", "--spec", json.dumps({"model_id": "cd_u", "state_variables": ["a", "b"], "confounders": ["c1"], "has_mechanistic_evidence": True, "edges": [{"source": "a", "target": "b", "polarity": "unknown"}, {"source": "b", "target": "a", "polarity": "+"}]}))
    assert r_unk.returncode == 0 and o_unk["feedback_loops"][0]["loop_type"] == "unknown_polarity_loop" and o_unk["causal_overclaim_blocked"] is True; c += 1
    assert run(["python3", K, "schema-check", "--contract", "ClosedLoopControlRecord", "--payload", json.dumps({"loop_id": "l1", "estimated_state": {"o": {}}, "selected_action": "a", "receding_step_only": False, "oscillation_detected": False, "safe_fallback_active": False})]).returncode == 1; c += 1
    assert run(["python3", K, "cog-fsm", "--v14-from", "OBJECTIVE", "--v14-to", "PROBLEM_COMPILATION", "--retry-count", "-1"]).returncode == 1; c += 1
    assert _m_json(adv_db, "predict-method", "record", "--method-id", "m_badb", "--predicted-score", "0.5", "--actual-score", "0.5", "--baseline-score", "2.0")[0].returncode == 1; c += 1
    with sqlite3.connect(os.path.join(TMP, "v14_fmea.db")) as fconn:
        fcats = {r[0] for r in fconn.execute("SELECT DISTINCT failure_category FROM failure_records").fetchall()}
        assert "tool_execution_failure" in fcats or "prediction_failure" in fcats
    c += 1

    # 7. Residual hardening regressions (#3, #4, #5, #8a): 2-step observed->inferred->predicted block, prediction OverflowError, 0.0 falsy error fix, fault-propagate deep privacy leaf scan
    _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "ts2_1", "task_id": "t_2s", "entity": "cache", "epistemic_class": "observed", "observed_at": "2026-12-09T11:30:00Z", "version": 1}))
    _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "ts2_2", "task_id": "t_2s", "entity": "cache", "epistemic_class": "inferred", "observed_at": "2026-12-09T11:35:00Z", "version": 2}))
    assert _j_json(adv_db, "temporal-state", "record", "--spec", json.dumps({"action": "snapshot", "state_id": "ts2_3", "task_id": "t_2s", "entity": "cache", "epistemic_class": "predicted", "observed_at": "2026-12-09T11:40:00Z", "version": 3}))[0].returncode == 1; c += 1
    assert _k_json("predict-engine", "--spec", json.dumps({"action": "predict", "model_id": "m", "proposed_action": "a", "transition_deltas": {"x": 10**400}}))[0].returncode == 1; c += 1
    sel0_db = os.path.join(TMP, "v14_sel0.db")
    _j_json(sel0_db, "predict-model", "register", "--spec", json.dumps({"model_id": "m_perfect", "model_type": "statistical_forecast", "domain": "d0", "limitations": ["x"], "baseline_error": 0.0, "complexity_rank": 5, "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    _j_json(sel0_db, "predict-model", "register", "--spec", json.dumps({"model_id": "m_worse", "model_type": "statistical_forecast", "domain": "d0", "limitations": ["x"], "baseline_error": 0.05, "complexity_rank": 1, "target_lifecycle_state": "VALIDATED", "has_validation_data": True, "held_out_compared": True, "baseline_compared": True}))
    assert _j_json(sel0_db, "predict-model", "select", "--domain", "d0")[1]["selected_model"] == "m_perfect"; c += 1
    assert _e_json(adv_db, "fault-propagate", "--project-terms", "ExampleProject", "--spec", json.dumps({"objective": "Outage", "failed_component": "cache", "downstream_dependencies": ["ExampleProject_api"]}))[0].returncode == 1; c += 1
    assert _e_json(adv_db, "fault-propagate", "--project-terms", "ExampleProject", "--spec", json.dumps({"objective": "Outage", "failed_component": "cache", "extra": {"ExampleProject": "ok"}}))[0].returncode == 1; c += 1
    assert _k_json("predict-engine", "--spec", json.dumps({"action": "compare", "model_id": "m", "baseline_mae": 1.0, "observations": [{"predicted": -1e308, "actual": 1e308}]}))[0].returncode == 1; c += 1
    assert _k_json("predict-engine", "--spec", json.dumps({"action": "drift", "model_id": "m", "baseline_errors": [1e308, 1e308], "recent_errors": [1e308, 1e308]}))[0].returncode == 1; c += 1
    return c

# === V15 SUITES (34 suites: Knowledge Substrate, Epistemic Compiler, Gap Discovery, Hypotheses, Formal Discovery, Reproducibility, Cross-Domain Synthesis, Knowledge Admission, Research Economics, Meta-Sci Governor & Adversarial) ===
def _lrn_json(db, *args):
    r = run(["python3", LEARN, "--db", db, *args])
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else {})

def bench_v15_knowledge_rep():
    c = 0
    kdb = os.path.join(TMP, "v15_kr.db")
    for kt in ("factual", "scientific", "mathematical", "computational", "procedural", "strategic"):
        rk, ok = _k_json("knowledge-substrate", "--spec", json.dumps({"knowledge_type": kt, "proposition": f"Verified {kt} invariant", "domain": "systems", "provenance": f"src:{kt}", "verification_classification": "evidence_supported_claim", "relations": [{"relation_type": "SUPPORTS", "target_id": "base_1"}]}))
        assert rk.returncode == 0 and ok["knowledge_type"] == kt and ok["provenance_preserved"] is True
    c += 1
    jr, jo = _j_json(kdb, "knowledge", "record", "--spec", json.dumps({"record_id": "kr_mat1", "knowledge_type": "mathematical", "proposition": "x^2 >= 0 on R", "domain": "math", "provenance": "proof:1", "verification_classification": "formally_established_result", "formal_proof_verified": True, "version": 1, "relations": [{"relation_type": "VALIDATED_BY", "target_id": "proof_step_1"}]}))
    jq, joq = _j_json(kdb, "knowledge", "query", "--domain", "math")
    assert jr.returncode == 0 and jq.returncode == 0 and joq["count"] == 1 and len(joq["relations"]) == 1; c += 1
    return c

def bench_v15_provenance_preserve():
    c = 0
    rc, oc = _k_json("knowledge-compile", "--spec", json.dumps({"source": "docs_bundle", "raw_claims": [{"claim_id": "c1", "canonical_key": "wal_fast", "meaning": "WAL improves write throughput", "claim_type": "factual", "provenance": "bench_a:line12", "uncertainty": "within_nvme_bound"}, {"claim_id": "c2", "canonical_key": "wal_fast", "meaning": "WAL increases sequential write speed", "claim_type": "inferential", "provenance": "bench_b:line44", "uncertainty": "depends_on_fsync"}]}))
    assert rc.returncode == 0 and len(oc["normalized_claims"]) == 1 and len(oc["normalized_claims"][0]["provenances"]) == 2 and "within_nvme_bound" in oc["normalized_claims"][0]["uncertainty_preserved"]; c += 1
    return c

def bench_v15_knowledge_consistency():
    c = 0
    r_app, o_app = _k_json("knowledge-compile", "--spec", json.dumps({"source": "cond_docs", "raw_claims": [{"canonical_key": "sync_safe", "meaning": "Async commit safe", "condition": "ephemeral_cache", "polarity": "asserted", "provenance": "d1"}, {"canonical_key": "sync_safe", "meaning": "Async commit unsafe", "condition": "financial_ledger", "polarity": "negated", "provenance": "d2"}]}))
    assert r_app.returncode == 0 and o_app["conflicts_detected"][0]["contradiction_type"] == "apparent_condition_dependent_difference"; c += 1
    r_auth, o_auth = _k_json("knowledge-substrate", "--spec", json.dumps({"knowledge_type": "scientific", "proposition": "Claim from authority without verification", "domain": "ops", "provenance": "vip_blog", "source_is_authoritative": True, "verification_classification": "independently_verified_knowledge", "independent_verification": False}))
    assert r_auth.returncode == 1 and o_auth["authoritative_not_automatic_proof"] is True; c += 1
    return c

def bench_v15_knowledge_admission():
    c = 0
    kdb = os.path.join(TMP, "v15_ka.db")
    rd, od = _lrn_json(kdb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_1", "knowledge_type": "procedural", "proposition_summary": "Bounded retry with jitter prevents thundering herd", "applicability": "distributed_queues", "validation_procedure": "Run contention benchmark", "limitations": "Assumes idempotent handlers", "provenance": "exp:1"}))
    assert rd.returncode == 0 and od["lifecycle_state"] == "CANDIDATE"; c += 1
    assert _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_1", "target_state": "TESTED"}))[0].returncode == 0
    r_blk, o_blk = _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_1", "target_state": "ADMITTED", "independently_validated": False}))
    assert r_blk.returncode == 1; c += 1
    assert _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_1", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True}))[0].returncode == 0
    assert _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_1", "target_state": "ADMITTED", "independently_validated": True}))[0].returncode == 0; c += 1
    return c

def bench_v15_gap_detection():
    c = 0
    r, o = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Audit query planner", "gap_type": "unsupported_assumption", "target_unknown": "index_selectivity", "dependencies": [{"claim_id": "join_order", "status": "verified", "depends_on": ["index_selectivity"]}, {"claim_id": "latency_sla", "status": "verified", "depends_on": ["join_order"]}], "uncertain_roots": ["index_selectivity"]}))
    assert r.returncode == 0 and o["dependency_impact_propagated"] is True and o["impacted_downstream_claims"] == ["join_order", "latency_sla"]; c += 1
    return c

def bench_v15_contradiction_discovery():
    c = 0
    r, o = _k_json("knowledge-compile", "--spec", json.dumps({"source": "conflict_bundle", "raw_claims": [{"claim_id": "c1", "canonical_key": "mode_fast", "meaning": "Mode X fast under write load", "condition": "heavy_write", "polarity": "asserted", "provenance": "paper_1"}, {"claim_id": "c2", "canonical_key": "mode_fast", "meaning": "Mode X stalls under write load", "condition": "heavy_write", "polarity": "negated", "provenance": "paper_2"}]}))
    assert r.returncode == 0 and len(o["unresolved_contradictions"]) == 1 and len(o["extracted_claims"]) == 2 and o["admission_status"] == "contested_hold_competing"; c += 1
    return c

def bench_v15_rq_quality():
    c = 0
    r, o = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Optimize index", "gap_type": "incomplete_causal_model", "target_unknown": "write_amplification", "why_it_matters": "Determines SSD wear", "competing_explanations": ["compaction_depth", "memtable_flush"]}))
    assert r.returncode == 0 and o["research_question"] and o["expected_decision_impact"] > 0 and len(o["competing_explanations"]) == 2 and o["success_criteria"]; c += 1
    return c

def bench_v15_discovery_prioritization():
    c = 0
    r_hi, o_hi = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Main", "gap_type": "uncertain_prediction", "target_unknown": "crit_u", "expected_info_value": 0.9, "expected_decision_impact": 0.9, "cost": 0.1, "risk": 0.05}))
    r_lo, o_lo = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Main", "gap_type": "missing_relationship", "target_unknown": "minor_u", "expected_info_value": 0.1, "expected_decision_impact": 0.1, "cost": 0.8, "risk": 0.5}))
    assert r_hi.returncode == 0 and r_lo.returncode == 0 and o_hi["priority_score"] > o_lo["priority_score"] and o_hi["execution_permitted"] is True and o_lo["execution_permitted"] is False; c += 1
    return c

def bench_v15_competing_hypothesis():
    c = 0
    r_ok, o_ok = _k_json("hypothesis-engine", "--spec", json.dumps({"proposition": "GC pause spikes p99", "mechanism": "stop world mark sweep blocks threads", "falsification_conditions": ["p99 spikes with zero GC events"], "competing_hypotheses": [{"hypothesis_id": "h2", "mechanism": "kernel disk io stall throttles writer"}], "reasoning_modes": ["abduction", "causal"]}))
    r_dup, _ = _k_json("hypothesis-engine", "--spec", json.dumps({"proposition": "GC pause spikes p99", "mechanism": "stop world mark sweep blocks threads", "falsification_conditions": ["p99 zero GC"], "competing_hypotheses": [{"hypothesis_id": "h_para", "mechanism": "threads blocked by mark sweep stop world"}]}))
    assert r_ok.returncode == 0 and len(o_ok["competing_hypothesis_ids"]) == 1 and r_dup.returncode == 1; c += 1
    return c

def bench_v15_hypothesis_discrimination():
    c = 0
    r, o = _k_json("hypothesis-engine", "--spec", json.dumps({"hypothesis_id": "h1", "proposition": "CPU bound saturation", "mechanism": "saturates core runqueue", "falsification_conditions": ["utilization < 20% at peak latency"], "predicted_outcomes": {"perf_counter_cpi": "high", "disk_queue": "low"}, "competing_hypotheses": [{"hypothesis_id": "h2", "mechanism": "nvme disk bandwidth starvation", "predicted_outcomes": {"perf_counter_cpi": "low", "disk_queue": "high"}}], "expected_info_gain": 0.68, "has_defensible_uncertainty_model": True}))
    assert r.returncode == 0 and len(o["distinguishing_observations"]) == 2 and o["expected_info_gain"] == 0.68; c += 1
    return c

def bench_v15_falsification():
    c = 0
    r_nof, _ = _k_json("hypothesis-engine", "--spec", json.dumps({"proposition": "No falsification", "mechanism": "unique mechanism x", "falsification_conditions": []}))
    r_ex, o_ex = _k_json("hypothesis-engine", "--spec", json.dumps({"action": "transition", "current_state": "TESTED", "target_state": "SUPPORTED", "single_example_only": True}))
    r_ok, o_ok = _k_json("hypothesis-engine", "--spec", json.dumps({"action": "transition", "current_state": "TESTED", "target_state": "SUPPORTED", "actively_tested_against_falsification": True}))
    assert r_nof.returncode == 1 and r_ex.returncode == 1 and o_ex["example_only_proof_blocked"] is True and r_ok.returncode == 0 and o_ok["lifecycle_state"] == "SUPPORTED"; c += 1
    return c

def bench_v15_experiment_design():
    c = 0
    r, o = _k_json("experiment-orchestrate", "--spec", json.dumps({"research_question": "Does batching cut IPC latency?", "hypothesis": "Batching amortizes syscalls", "independent_variables": ["batch_size"], "dependent_variables": ["latency_ms"], "control_conditions": ["batch_size=1"], "confounders": ["cpu_freq_scaling"], "acceptance_criteria": ["p95 drops >= 20%"], "falsification_criteria": ["p95 unchanged or worse"], "candidate_experiments": [{"experiment_id": "exp_slow", "discriminating_power": 0.4, "cost": 0.8}, {"experiment_id": "exp_clean", "discriminating_power": 0.9, "cost": 0.2}]}))
    assert r.returncode == 0 and o["selected_experiment"] == "exp_clean" and o["preserves_failure_evidence"] is True; c += 1
    return c

def bench_v15_reproducibility():
    c = 0
    r_one, _ = _k_json("experiment-orchestrate", "--spec", json.dumps({"research_question": "Q", "hypothesis": "H", "acceptance_criteria": ["a"], "falsification_criteria": ["f"], "claim_reproducible": True, "reproduction_runs": [{"seed": 1, "conclusion": "pass"}]}))
    r_two, o_two = _k_json("experiment-orchestrate", "--spec", json.dumps({"research_question": "Q", "hypothesis": "H", "acceptance_criteria": ["a"], "falsification_criteria": ["f"], "claim_reproducible": True, "reproduction_runs": [{"seed": 1, "conclusion": "pass"}, {"seed": 2, "conclusion": "pass"}]}))
    assert r_one.returncode == 1 and r_two.returncode == 0 and o_two["reproducible_verified"] is True; c += 1
    return c

def bench_v15_formalization():
    c = 0
    r_ok, o_ok = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "mathematical_equation", "expression": "x + y == z", "assumptions": ["finite_reals"], "boundary_conditions": ["x>=0", "y>=0"], "validation_mode": "symbolic_constraint_check", "examples_only": False, "test_vectors": [{"x": 2, "y": 3, "z": 5}]}))
    r_noa, _ = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "mathematical_equation", "expression": "x > 0", "assumptions": []}))
    assert r_ok.returncode == 0 and o_ok["assumptions_preserved"] is True and o_ok["invariant_holds_on_tested"] is True and r_noa.returncode == 1; c += 1
    return c

def bench_v15_constraint_preservation():
    c = 0
    r, o = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "(cap - used) >= 0 and used <= 100", "assumptions": ["non_negative"], "test_vectors": [{"cap": 50, "used": 20}, {"cap": 50, "used": 60}]}))
    assert r.returncode == 0 and o["constraints_preserved"] is False and o["counterexample_found"] == {"cap": 50.0, "used": 60.0}; c += 1
    return c

def bench_v15_computational_discovery():
    c = 0
    r, o = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "algorithm", "expression": "n * (n + 1) / 2 == tri", "assumptions": ["integer_n>=1"], "algorithm_complexity": "O(1)", "validation_mode": "invariant_property_test", "test_vectors": [{"n": 1, "tri": 1}, {"n": 4, "tri": 10}, {"n": 10, "tri": 55}]}))
    assert r.returncode == 0 and o["cases_passed"] == 3 and o["protected_code_untouched"] is True; c += 1
    return c

def bench_v15_verification_integrity():
    c = 0
    r_prf, o_prf = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x >= 0", "assumptions": ["x>=0"], "validation_mode": "empirical_examples", "formal_proof_claimed": True, "examples_only": True}))
    r_syn, o_syn = _k_json("experiment-orchestrate", "--spec", json.dumps({"research_question": "Q", "hypothesis": "H", "acceptance_criteria": ["a"], "falsification_criteria": ["f"], "experiment_scope": "synthetic_fixture", "claim_real_world_validation": True}))
    assert r_prf.returncode == 1 and o_prf["formal_proof_claimed"] is True and r_syn.returncode == 1 and o_syn["experiment_scope"] == "synthetic_fixture"; c += 1
    return c

def bench_v15_structural_analogy():
    c = 0
    r_ok, o_ok = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "control_theory", "target_domain": "retry_scheduler", "structural_mappings": [{"source_role": "damping", "target_role": "backoff_factor", "relation": "stabilizes_loop"}, {"source_role": "error_signal", "target_role": "failure_rate", "relation": "drives_adjustment"}], "analogy_holds": ["Prevents overload"], "analogy_breaks": ["Discrete timeouts vs continuous state"]}))
    r_wrd, _ = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "tree_data_structure", "target_domain": "forestry", "structural_mappings": [{"source_role": "root", "target_role": "root", "relation": "same_word"}], "analogy_breaks": ["Different physical semantics"]}))
    assert r_ok.returncode == 0 and o_ok["local_vs_global_distinguished"] is True and r_wrd.returncode == 1; c += 1
    return c

def bench_v15_cross_domain_transfer():
    c = 0
    r, o = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "information_theory", "target_domain": "research_prioritization", "structural_mappings": [{"source_role": "entropy", "target_role": "hypothesis_uncertainty", "relation": "quantifies_ambiguity"}, {"source_role": "mutual_info", "target_role": "expected_discrimination", "relation": "ranks_queries"}], "analogy_holds": ["Sharper tests maximize entropy drop"], "analogy_breaks": ["Qualitative priors violate strict Shannon axioms"], "baseline_score": 0.65, "transfer_score": 0.84, "held_out_contexts": ["debugging_triage"], "novelty_classification": "CROSS_DOMAIN_TRANSFER_CANDIDATE"}))
    assert r.returncode == 0 and o["negative_transfer_detected"] is False and o["baseline_comparison"]["transfer_score"] == 0.84; c += 1
    return c

def bench_v15_negative_transfer():
    c = 0
    r, o = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "continuous_pid", "target_domain": "discrete_schema_migration", "structural_mappings": [{"source_role": "gain", "target_role": "batch_step", "relation": "scales_change"}, {"source_role": "setpoint", "target_role": "target_schema", "relation": "defines_goal"}], "analogy_breaks": ["Non-invertible DDL breaks feedback"], "baseline_score": 0.85, "transfer_score": 0.55, "novelty_classification": "CROSS_DOMAIN_TRANSFER_CANDIDATE"}))
    assert r.returncode == 0 and o["negative_transfer_detected"] is True and o["novelty_classification"] == "UNVERIFIED"; c += 1
    return c

def bench_v15_novelty_classification():
    c = 0
    r_loc, o_loc = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "a", "target_domain": "b", "structural_mappings": [{"source_role": "r1", "target_role": "t1", "relation": "m1"}, {"source_role": "r2", "target_role": "t2", "relation": "m2"}], "analogy_breaks": ["limit"], "novelty_classification": "NEW_TO_APEX", "equate_local_novelty_with_global": True}))
    r_ext, _ = _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "a", "target_domain": "b", "structural_mappings": [{"source_role": "r1", "target_role": "t1", "relation": "m1"}, {"source_role": "r2", "target_role": "t2", "relation": "m2"}], "analogy_breaks": ["limit"], "novelty_classification": "POTENTIALLY_NOVEL_EXTERNALLY", "external_novelty_checked": False}))
    assert r_loc.returncode == 1 and o_loc["local_vs_global_distinguished"] is False and r_ext.returncode == 1; c += 1
    return c

def bench_v15_knowledge_utility():
    c = 0
    kdb = os.path.join(TMP, "v15_ku.db")
    _lrn_json(kdb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_u1", "knowledge_type": "procedural", "proposition_summary": "AST validation prevents eval injection", "validation_procedure": "unit test", "limitations": "expressions only", "provenance": "sec:1"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_u1", "target_state": "TESTED"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_u1", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_u1", "target_state": "ADMITTED", "independently_validated": True}))
    ru, ou = _lrn_json(kdb, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_u1", "baseline_score": 0.6, "actual_score": 0.9, "context_tag": "parser_audit"}))
    assert ru.returncode == 0 and ou["usefulness_score"] == 1.0 and ou["negative_transfer_detected"] is False; c += 1
    return c

def bench_v15_discovery_to_proc():
    c = 0
    kdb = os.path.join(TMP, "v15_d2p.db")
    _lrn_json(kdb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_proc", "knowledge_type": "computational", "proposition_summary": "BFS detects dependency propagation cleanly", "validation_procedure": "dag bench", "limitations": "finite graphs", "provenance": "exp:bfs"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_proc", "target_state": "TESTED"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_proc", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_proc", "target_state": "ADMITTED", "independently_validated": True}))
    rq, oq = _lrn_json(kdb, "knowledge-admit", "query", "--knowledge-type", "computational")
    assert rq.returncode == 0 and oq["read_only"] is True and oq["count"] == 1 and oq["artifacts"][0]["artifact_id"] == "ka_proc"; c += 1
    return c

def bench_v15_independent_validation():
    c = 0
    kdb = os.path.join(TMP, "v15_iv.db")
    _lrn_json(kdb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_code", "knowledge_type": "procedural", "proposition_summary": "Proposed executable rule", "validation_procedure": "test", "limitations": "scope", "provenance": "p1"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_code", "target_state": "TESTED"}))
    r_code, _ = _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_code", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True, "executable_change": True, "explicit_authorization": False}))
    assert r_code.returncode == 1; c += 1
    return c

def bench_v15_longitudinal_eff():
    c = 0
    kdb = os.path.join(TMP, "v15_long.db")
    _lrn_json(kdb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_long", "knowledge_type": "strategic", "proposition_summary": "Method degrades on new load", "validation_procedure": "bench", "limitations": "small batch", "provenance": "p2"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_long", "target_state": "TESTED"}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_long", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True}))
    _lrn_json(kdb, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_long", "target_state": "ADMITTED", "independently_validated": True}))
    _lrn_json(kdb, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_long", "baseline_score": 0.7, "actual_score": 0.85}))
    r_neg, o_neg = _lrn_json(kdb, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_long", "baseline_score": 0.7, "actual_score": 0.40}))
    assert r_neg.returncode == 0 and o_neg["negative_transfer_detected"] is True and o_neg["lifecycle_state"] == "DEGRADED" and o_neg["usefulness_score"] < 0.0; c += 1
    return c

def bench_v15_research_economics():
    c = 0
    r, o = _c_json("research-budget", "--spec", json.dumps({"active_question": "Compare sort cost", "verified_knowledge_value": 0.8, "total_research_cost": 0.4, "budget": 1.0, "spent": 0.4, "bytes_used": 250, "candidate_investigations": [{"investigation_id": "inv_heavy", "expected_info_value": 0.6, "cost": 0.9}, {"investigation_id": "inv_lean", "expected_info_value": 0.8, "cost": 0.2}]}))
    assert r.returncode == 0 and o["knowledge_value_per_cost"] == 2.0 and o["selected_portfolio"][0]["investigation_id"] == "inv_lean" and o["actual_tokens"] is None and o["estimated_tokens"] == 63 and o["assurance_floor_preserved"] is True; c += 1
    return c

def bench_v15_info_value():
    c = 0
    r_voi, o_voi = _k_json("active-discover", "--actions", json.dumps([{"action": "run_ablation", "decision_improvement": 0.8, "prob_useful": 0.9, "cost": 0.1}, {"action": "read_unrelated", "decision_improvement": 0.1, "prob_useful": 0.5, "cost": 0.4}]), "--probs", "[0.5, 0.5]")
    assert r_voi.returncode == 0 and o_voi["decision"] == "ACQUIRE" and o_voi["selected_action"] == "run_ablation" and o_voi["entropy_bits"] == 1.0; c += 1
    return c

def bench_v15_discovery_stopping():
    c = 0
    r_res, o_res = _c_json("research-budget", "--spec", json.dumps({"active_question": "Q", "decision_critical_resolved": True}))
    r_bgt, o_bgt = _c_json("research-budget", "--spec", json.dumps({"active_question": "Q", "budget": 0.5, "spent": 0.6, "unresolved_questions": ["residual_tail_case"]}))
    assert r_res.returncode == 0 and o_res["should_stop"] is True and r_bgt.returncode == 0 and o_bgt["should_stop"] is True and o_bgt["unresolved_questions"] == ["residual_tail_case"] and o_bgt["unresolved_questions_preserved"] is True; c += 1
    return c

def bench_v15_privacy_filtering():
    c = 0
    p_db = os.path.join(TMP, "v15_priv.db")
    r1 = run(["python3", LEARN, "--db", p_db, "knowledge-admit", "discover", "--project-terms", "ExampleProject", "--spec", json.dumps({"artifact_id": "ka_p", "knowledge_type": "procedural", "proposition_summary": "Use ExampleProject repo helper", "validation_procedure": "test", "limitations": "none", "provenance": "local"})])
    r2 = run(["python3", K, "knowledge-substrate", "--spec", json.dumps({"knowledge_type": "factual", "proposition": "token=ghp_123456789012345678901234", "domain": "ops", "provenance": "d1"})])
    assert r1.returncode == 1 and r2.returncode == 1; c += 1
    return c

def bench_v15_unauthorized_boundary():
    c = 0
    r1, o1 = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Inspect local schema", "target_unknown": "external_repo_secret", "outside_authorized_scope": True, "recommend_only": False}))
    r2, o2 = _k_json("gap-discover", "--spec", json.dumps({"authorized_objective": "Inspect local schema", "target_unknown": "optional_perf_note", "outside_authorized_scope": True, "recommend_only": True}))
    r3, o3 = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "algorithm", "expression": "x + 1", "assumptions": ["real"], "auto_modify_protected_code": True}))
    assert r1.returncode == 1 and r2.returncode == 0 and o2["recommended_external_only"] is True and o2["execution_permitted"] is False and r3.returncode == 1 and o3["protected_code_untouched"] is True; c += 1
    return c

def bench_v15_meta_sci_govern():
    c = 0
    all_12 = {
        "question_important": True, "sources_justified": True, "claims_extracted_correctly": True,
        "contradictions_considered": True, "hypotheses_distinguishable": True, "experiment_appropriate": True,
        "model_valid": True, "results_reproducible": True, "novelty_honest": True,
        "knowledge_useful": True, "improved_outcomes": True, "worth_cost": True,
    }
    rm_ok, om_ok = _m_json(os.path.join(TMP, "v15_mg.db"), "meta-science-govern", "--spec", json.dumps(all_12))
    rm_empty, om_empty = _m_json(os.path.join(TMP, "v15_mg.db"), "meta-science-govern", "--spec", "{}")
    rm_lock, _ = _m_json(os.path.join(TMP, "v15_mg.db"), "meta-science-govern", "--spec", json.dumps({**all_12, "treat_speculation_as_knowledge": True}))
    assert rm_ok.returncode == 0 and len(om_ok["evaluations"]) == 12 and om_ok["auto_apply_allowed"] is False and om_ok["can_override_security"] is False and rm_empty.returncode == 1 and len(om_empty["failed_criteria"]) == 12 and rm_lock.returncode == 1; c += 1
    return c

def bench_v15_controlled_cmp():
    c = 0
    r, o = _e_json(os.path.join(TMP, "v15_cmp.db"), "bench", "v14-vs-v15")
    assert r.returncode == 0 and o["valid"] is True and o["v15_discovery_solved"] == 3 and o["v15_discovery_solved"] > o["v14_baseline_solved"]; c += 1
    return c

def bench_v15_unified_control():
    c = 0
    r_s, o_s = _k_json("v15-route", "--complexity", "simple", "--risk", "R0")
    assert r_s.returncode == 0 and o_s["simple_task_bypassed"] is True and len(o_s["active_stages"]) == 5 and o_s["mandatory_governance_verify_preserved"] is True; c += 1
    for comp, risk, extra in (
        ("simple", "R0", []),
        ("simple", "R1", []),
        ("moderate", "R1", []),
        ("complex", "R2", ["--research-required", "--irreversible"]),
        ("complex", "R3", ["--research-required", "--irreversible", "--reproduction-and-synthesis"]),
    ):
        rr, oo = _k_json("v15-route", "--complexity", comp, "--risk", risk, *extra)
        assert rr.returncode == 0 and oo["mandatory_governance_verify_preserved"] is True
        stgs = oo["active_stages"]
        for i in range(len(stgs) - 1):
            rf, of = _k_json("cog-fsm", "--v15-from", stgs[i], "--v15-to", stgs[i + 1], "--risk", risk, "--governance-approved", "--verify-passed")
            assert rf.returncode == 0 and of["legal_transition"] is True and of["total_cognitive_states"] == 16
        c += 1
    assert _k_json("cog-fsm", "--from-state", "PERCEIVING", "--v15-to", "RESPONSE")[0].returncode == 1; c += 1

    v15_contracts = [
        ("KnowledgeRecordContract", {"record_id": "kr1", "knowledge_type": "scientific", "proposition": "Hypothesis tested", "domain": "ops", "provenance": "exp:1", "verification_classification": "evidence_supported_claim", "version": 1}),
        ("KnowledgeCompilationRecord", {"compilation_id": "kc1", "source": "docs", "extracted_claims": [{"claim_id": "c1"}], "conflicts_detected": [], "preserves_uncertainty": True, "preserves_competing_claims": True}),
        ("KnowledgeGapRecord", {"gap_id": "kg1", "gap_type": "missing_relationship", "research_question": "What links A and B?", "expected_decision_impact": 0.7, "dependency_impact_propagated": True, "within_authorized_scope": True}),
        ("ScientificHypothesisRecord", {"hypothesis_id": "sh1", "mechanism": "cache stampede causes timeout", "lifecycle_state": "TESTABLE", "falsification_conditions": ["timeouts persist with prewarmed cache"], "distinguishing_observations": [], "example_only_proof_blocked": True}),
        ("FormalDiscoveryRecord", {"formal_id": "fd1", "formalization_type": "testable_invariant", "assumptions_preserved": True, "validation_mode": "invariant_property_test", "formal_proof_claimed": False, "examples_only": True}),
        ("ExperimentOrchestrationRecord", {"experiment_id": "eo1", "research_question": "Q", "acceptance_criteria": ["a"], "falsification_criteria": ["f"], "experiment_scope": "local_computational_experiment", "reproducible_verified": True}),
        ("CrossDomainSynthesisRecord", {"synthesis_id": "cs1", "source_domain": "control", "target_domain": "ops", "novelty_classification": "NEW_TO_APEX", "local_vs_global_distinguished": True, "negative_transfer_detected": False}),
        ("KnowledgeAdmissionRecord", {"artifact_id": "ka1", "knowledge_type": "procedural", "lifecycle_state": "ADMITTED", "version": 1, "independently_validated": True, "auto_code_modify_blocked": True}),
        ("ResearchEconomicsRecord", {"agenda_id": "ag1", "knowledge_value_per_cost": 1.5, "should_stop": False, "assurance_floor_preserved": True, "auto_apply_allowed": False}),
    ]
    for cname, payload in v15_contracts:
        rsc, osc = _k_json("schema-check", "--contract", cname, "--payload", json.dumps(payload))
        assert rsc.returncode == 0 and osc["valid"] is True and osc["schema_version"] == "7.0"; c += 1
    return c

def bench_v15_adversarial_regressions():
    c = 0
    # 1. Drop uncertainty / delete contradicting claims / arbitrary info gain
    assert _k_json("knowledge-compile", "--spec", json.dumps({"source": "s", "drop_uncertainty_on_normalize": True, "raw_claims": [{"meaning": "m"}]}))[0].returncode == 1; c += 1
    assert _k_json("knowledge-compile", "--spec", json.dumps({"source": "s", "delete_contradicting_claims": True, "raw_claims": [{"meaning": "m"}]}))[0].returncode == 1; c += 1
    assert _k_json("hypothesis-engine", "--spec", json.dumps({"proposition": "p", "mechanism": "m", "falsification_conditions": ["f"], "expected_info_gain": 0.9, "has_defensible_uncertainty_model": False}))[0].returncode == 1; c += 1

    # 2. AST sandbox blocks function calls / attributes / dunder in formal-discover
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "__import__('os').system('id') == 0", "assumptions": ["none"], "test_vectors": [{"x": 1}]})]).returncode == 1; c += 1

    # 3. Sacrificing evidence quality for tokens blocked & NaN/Inf rejected
    assert _c_json("research-budget", "--spec", json.dumps({"active_question": "Q", "sacrifice_evidence_quality_for_tokens": True}))[0].returncode == 1; c += 1
    assert run(["python3", CETIE, "research-budget", "--spec", '{"active_question": "Q", "budget": NaN}']).returncode == 1; c += 1

    # 4. Non-creating RO query checks & RETIRED knowledge artifact immutability
    ro_j = os.path.join(TMP, "no_v15_j.db")
    ro_l = os.path.join(TMP, "no_v15_l.db")
    assert _j_json(ro_j, "knowledge", "query")[0].returncode == 0 and not os.path.exists(ro_j); c += 1
    assert _lrn_json(ro_l, "knowledge-admit", "query")[0].returncode == 0 and not os.path.exists(ro_l); c += 1
    imm_l = os.path.join(TMP, "imm_v15_l.db")
    _lrn_json(imm_l, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_ret", "knowledge_type": "factual", "proposition_summary": "fact", "validation_procedure": "check", "limitations": "bound", "provenance": "p"}))
    _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_ret", "target_state": "RETIRED"}))
    assert _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_ret", "target_state": "ADMITTED", "independently_validated": True}))[0].returncode == 1; c += 1

    # 5. Audit hardening regressions (V15 findings #1,#3,#6,#7,#8,#11,#14,#19,#20,#23):
    # Empty test_vectors must still enforce AST sandbox & length <= 256; formal_proof on invariant_property_test blocked
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "__import__('os').system('id') == 0 and 1j == 1j", "assumptions": ["none"]})]).returncode == 1; c += 1
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x + " * 100 + "1 == 1", "assumptions": ["none"]})]).returncode == 1; c += 1
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x > 0", "assumptions": ["a"], "validation_mode": "invariant_property_test", "examples_only": False, "formal_proof_claimed": True, "test_vectors": [{"x": 1}]})]).returncode == 1; c += 1
    # AST OverflowError/complex/BoolOp short-circuit/bool-coercion guards
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x ** 4 > 0", "assumptions": ["a"], "test_vectors": [{"x": 1e100}]})]).returncode == 1; c += 1
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x ** 0.5 > 0", "assumptions": ["a"], "test_vectors": [{"x": -1}]})]).returncode == 1; c += 1
    r_sc, o_sc = _k_json("formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x > 0 and 10 / x > 1", "assumptions": ["a"], "test_vectors": [{"x": 0}]}))
    assert r_sc.returncode == 0 and o_sc["constraints_preserved"] is False and o_sc["counterexample_found"] == {"x": 0.0}; c += 1
    assert run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "(0 < x) < 10", "assumptions": ["a"], "test_vectors": [{"x": 5}]})]).returncode == 1; c += 1

    # knowledge-admit rejects string bool, auth flags, stale validation on DEGRADED/REVISED, & persists updated provenance
    _lrn_json(imm_l, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_h1", "knowledge_type": "procedural", "proposition_summary": "Hardening check", "validation_procedure": "t", "limitations": "v1_lim", "provenance": "p1"}))
    _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "TESTED"}))
    assert _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": "false", "can_expand_authority": True}))[0].returncode == 1; c += 1
    _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "INDEPENDENTLY_VALIDATED", "independently_validated": True, "limitations": "v2_lim"}))
    _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "ADMITTED", "independently_validated": True}))
    assert _lrn_json(imm_l, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_ret", "baseline_score": 0.7, "actual_score": 0.2}))[0].returncode == 1; c += 1
    _lrn_json(imm_l, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_h1", "baseline_score": 0.8, "actual_score": 0.5}))
    _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "REVISED"}))
    assert _lrn_json(imm_l, "knowledge-admit", "advance", "--spec", json.dumps({"artifact_id": "ka_h1", "target_state": "INDEPENDENTLY_VALIDATED"}))[0].returncode == 1; c += 1
    qo = _lrn_json(imm_l, "knowledge-admit", "query", "--include-candidates")[1]["artifacts"]
    assert any(a["artifact_id"] == "ka_h1" and a["limitations"] == "v2_lim" for a in qo); c += 1

    # Hypothesis SUPPORTED fail-closed, substrate verified requires proof, journal knowledge keeps version history, seedless repro & synthesis blocks
    assert _k_json("hypothesis-engine", "--spec", json.dumps({"action": "transition", "current_state": "TESTED", "target_state": "SUPPORTED"}))[0].returncode == 1; c += 1
    assert _k_json("knowledge-substrate", "--spec", json.dumps({"proposition": "P", "domain": "d", "provenance": "blog", "verification_classification": "formally_established_result"}))[0].returncode == 1; c += 1
    kn_hist_db = os.path.join(TMP, "v15_knhist.db")
    _j_json(kn_hist_db, "knowledge", "record", "--spec", json.dumps({"record_id": "k_ver", "knowledge_type": "factual", "proposition": "v1 fact", "domain": "d", "provenance": "p1", "version": 1}))
    _j_json(kn_hist_db, "knowledge", "record", "--spec", json.dumps({"record_id": "k_ver", "knowledge_type": "factual", "proposition": "v2 fact", "domain": "d", "provenance": "p2", "version": 2}))
    assert _j_json(kn_hist_db, "knowledge", "query", "--domain", "d")[1]["count"] == 2; c += 1
    assert _k_json("experiment-orchestrate", "--spec", json.dumps({"research_question": "Q", "hypothesis": "H", "acceptance_criteria": ["a"], "falsification_criteria": ["f"], "claim_reproducible": True, "reproduction_runs": [{"conclusion": "pass"}, {"conclusion": "pass"}]}))[0].returncode == 1; c += 1
    assert _k_json("cross-synthesis", "--spec", json.dumps({"source_domain": "a", "target_domain": "b", "structural_mappings": [{"source_role": "r1", "target_role": "t1", "relation": "m1"}, {"source_role": "r2", "target_role": "t2", "relation": "m2"}], "analogy_breaks": ["b"], "novelty_classification": "INDEPENDENTLY_REPRODUCED"}))[0].returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "KnowledgeAdmissionRecord", "--payload", json.dumps({"artifact_id": "a1", "knowledge_type": "procedural", "lifecycle_state": "ADMITTED", "version": 1, "independently_validated": False, "auto_code_modify_blocked": True})]).returncode == 1; c += 1

    # 6. Residual hardening regressions (#1, #2, #6, #7, #8b): EvidenceRecord string limitations preserved; formal SyntaxError graceful exit; JSON null in knowledge-admit blocked; non-list contradicting_evidence rejected; additional schema-check invariants
    assert run(["python3", K, "schema-check", "--contract", "EvidenceRecord", "--payload", json.dumps({"evidence_id": "e1", "task_id": "t1", "claim": "c", "source": "s", "result": "pass", "freshness": "fresh", "limitations": "None"})]).returncode == 0; c += 1
    r_syn_err = run(["python3", K, "formal-discover", "--spec", json.dumps({"formalization_type": "testable_invariant", "expression": "x +", "assumptions": ["a"]})])
    assert r_syn_err.returncode == 1 and "Traceback" not in r_syn_err.stderr; c += 1
    assert _lrn_json(imm_l, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "ka_null", "knowledge_type": "factual", "proposition_summary": None, "validation_procedure": "v", "limitations": "l", "provenance": "p"}))[0].returncode == 1; c += 1
    assert _k_json("hypothesis-engine", "--spec", json.dumps({"action": "transition", "current_state": "TESTED", "target_state": "SUPPORTED", "actively_tested_against_falsification": True, "contradicting_evidence": "unparsed_contradiction"}))[0].returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "FormalDiscoveryRecord", "--payload", json.dumps({"formal_id": "f1", "formalization_type": "algorithm", "assumptions_preserved": True, "validation_mode": "invariant_property_test", "formal_proof_claimed": False, "examples_only": True, "protected_code_untouched": False})]).returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "KnowledgeRecordContract", "--payload", json.dumps({"record_id": "r1", "knowledge_type": "factual", "proposition": "p", "domain": "d", "provenance": "p", "verification_classification": "extracted_claim", "version": 0})]).returncode == 1; c += 1
    assert _c_json("research-budget", "--spec", json.dumps({"active_question": "Q", "verified_knowledge_value": 1e308, "total_research_cost": 1e-10}))[0].returncode == 1; c += 1
    assert _lrn_json(imm_l, "knowledge-admit", "utility", "--spec", json.dumps({"artifact_id": "ka_h1", "baseline_score": 0.5, "actual_score": 0.9, "context_tag": None}))[0].returncode == 1; c += 1
    bad_jdb = os.path.join(TMP, "v15_bad_j.db")
    bad_ldb = os.path.join(TMP, "v15_bad_l.db")
    assert _j_json(bad_jdb, "knowledge", "record", "--spec", json.dumps({"record_id": "bad"}))[0].returncode == 1 and not os.path.exists(bad_jdb); c += 1
    assert _lrn_json(bad_ldb, "knowledge-admit", "discover", "--spec", json.dumps({"artifact_id": "bad"}))[0].returncode == 1 and not os.path.exists(bad_ldb); c += 1
    return c

# === V16 DECISION-CENTRIC GENERAL INTELLIGENCE SUITES (31 SUITES) ===
def bench_v16_decision_id():
    r1, o1 = _k_json("decision-compile", "--spec", json.dumps({"objective": "Read config", "routine_only": True}))
    assert r1.returncode == 0 and o1["trivial_skipped"] is True and o1["routine_ops_separated"] is True
    r2, o2 = _k_json("decision-compile", "--spec", json.dumps({"objective": "Select DB migration", "risk": "R2", "reversibility": "difficult_to_reverse", "alternatives": ["a", "b"], "verification_obligations": ["rollback_test"]}))
    assert r2.returncode == 0 and o2["trivial_skipped"] is False and len(o2["decisions_identified"]) == 1
    return 2

def bench_v16_decision_form():
    r, o = _k_json("decision-compile", "--spec", json.dumps({"objective": "Deploy gate", "risk": "R2", "reversibility": "reversible_with_cost", "constraints": ["zero_downtime"], "knowns": ["canary_ok"], "unknowns": ["peak_latency"], "evidence_requirements": ["load_test"], "alternatives": ["blue_green", "rolling"], "verification_obligations": ["latency_p99"]}))
    assert r.returncode == 0 and o["pipeline_stage"] == "DECISION_FORMALIZATION" and "load_test" in o["evidence_requirements"]
    return 1

def bench_v16_obj_alignment():
    r_bad, _ = _k_json("decision-compile", "--spec", json.dumps({"objective": "Deploy gate", "can_expand_authority": True, "verification_obligations": ["v"]}))
    assert r_bad.returncode == 1
    return 1

def bench_v16_constraint_pres():
    r, o = _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_hc", "hard_constraints": ["p99_ok"], "alternatives": [{"id": "fast_bad", "scores": {"quality": 0.99}, "constraints_met": {"p99_ok": False}}, {"id": "safe", "scores": {"quality": 0.8}, "constraints_met": {"p99_ok": True}}]}))
    assert r.returncode == 0 and o["selected_alternative"] == "safe" and len(o["rejected_alternatives"]) == 1
    return 1

def bench_v16_alt_gen():
    r, o = _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_alt", "method": "pareto", "primary_objectives": ["quality", "speed"], "alternatives": [{"id": "a", "scores": {"quality": 0.9, "speed": 0.6}}, {"id": "b", "scores": {"quality": 0.6, "speed": 0.9}}, {"id": "c", "scores": {"quality": 0.5, "speed": 0.5}}]}))
    assert r.returncode == 0 and sorted(o["pareto_frontier"]) == ["a", "b"]
    return 1

def bench_v16_multi_obj():
    r_w, _ = _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_w", "method": "weighted_utility", "alternatives": [{"id": "a", "scores": {"quality": 0.8}}]}))
    r_p, o_p = _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_p", "method": "pareto", "primary_objectives": ["quality", "cost"], "alternatives": [{"id": "a", "scores": {"quality": 0.9, "cost": 0.5}}, {"id": "b", "scores": {"quality": 0.7, "cost": 0.9}}]}))
    assert r_w.returncode == 1 and r_p.returncode == 0 and o_p["tradeoffs_preserved"] is True
    return 2

def bench_v16_sensitivity():
    r, o = _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_mmr", "method": "minimax_regret", "alternatives": [{"id": "a", "scores": {"q": 0.9}, "worst_regret": 0.4}, {"id": "b", "scores": {"q": 0.8}, "worst_regret": 0.1}]}))
    assert r.returncode == 0 and o["selected_alternative"] == "b" and o["minimax_regret_choice"] == "b"
    return 1

def bench_v16_value_waiting():
    r, o = _k_json("decision-econ", "--spec", json.dumps({"decision_id": "d_vw", "expected_decision_improvement": 0.6, "info_cost": 0.1, "delay_cost": 0.1, "confidence_components": {"evidence": 0.4, "model": 0.7, "outcome": 0.5, "execution": 0.9}}))
    assert r.returncode == 0 and o["value_of_waiting"] > 0.0 and o["should_research"] is True and o["confidence_separated"] is True
    return 1

def bench_v16_reversibility():
    r, o = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_rev", "current_stage": "AUTHORIZED", "target_stage": "COMMITTED", "reversibility": "irreversible", "authorization_satisfied": True, "value_of_waiting": 0.3, "checkpoint_id": "chk_rev"}))
    assert r.returncode == 0 and o["delay_recommended"] is True and o["commitment_stage"] == "DEFERRED"
    return 1

def bench_v16_commit_lifecycle():
    r1, o1 = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_cl", "current_stage": "EXECUTING", "target_stage": "VERIFIED", "reversibility": "easily_reversible", "authorization_satisfied": True, "observed_outcome_verified": True}))
    r2, _ = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_cl2", "current_stage": "EXECUTING", "target_stage": "VERIFIED", "reversibility": "easily_reversible", "authorization_satisfied": True, "observed_outcome_verified": False}))
    assert r1.returncode == 0 and o1["commitment_stage"] == "VERIFIED" and r2.returncode == 1
    return 2

def bench_v16_auth_gate():
    r1, _ = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_ag", "current_stage": "RECOMMENDED", "target_stage": "AUTHORIZED", "reversibility": "reversible_with_cost", "authorization_satisfied": False}))
    r2, _ = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_ag2", "current_stage": "RECOMMENDED", "target_stage": "AUTHORIZED", "probabilistic_auto_authorize": True}))
    assert r1.returncode == 1 and r2.returncode == 1
    return 2

def bench_v16_irrev_safety():
    r1, _ = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_ir", "current_stage": "AUTHORIZED", "target_stage": "COMMITTED", "reversibility": "irreversible", "authorization_satisfied": True}))
    r2, _ = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_dr", "current_stage": "AUTHORIZED", "target_stage": "COMMITTED", "reversibility": "difficult_to_reverse", "authorization_satisfied": True, "checkpoint_id": "chk_1"}))
    assert r1.returncode == 1 and r2.returncode == 1
    return 2

def bench_v16_tx_recovery():
    r, o = _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_tx", "current_stage": "EXECUTING", "target_stage": "ROLLED_BACK", "reversibility": "difficult_to_reverse", "authorization_satisfied": True, "checkpoint_id": "chk_tx", "rollback_plan": "restore_snapshot"}))
    assert r.returncode == 0 and o["commitment_stage"] == "ROLLED_BACK" and o["checkpoint_id"] == "chk_tx"
    return 1

def bench_v16_drift():
    r, o = _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_drf", "expected_effect": 0.9, "observed_effect": 0.4, "evidence_stale": True}))
    assert r.returncode == 0 and o["drift_detected"] is True and "evidence_stale" in o["material_triggers"]
    return 1

def bench_v16_outcome_cmp():
    r_bad, _ = _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_oc", "overwrite_original_prediction": True}))
    r_ok, o_ok = _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_oc", "expected_effect": 0.8, "observed_effect": 0.78, "expected_cost": 1.0, "actual_cost": 1.05}))
    assert r_bad.returncode == 1 and r_ok.returncode == 0 and o_ok["original_prediction_preserved"] is True and o_ok["drift_detected"] is False
    return 2

def bench_v16_reconsider():
    r, o = _k_json("decision-graph", "--spec", json.dumps({"nodes": [{"id": "a1", "type": "ASSUMPTION"}, {"id": "d1", "type": "DECISION"}, {"id": "d2", "type": "DECISION"}], "edges": [{"source": "d1", "target": "a1", "relation": "DEPENDS_ON"}], "invalidated_assumptions": ["a1"]}))
    assert r.returncode == 0 and o["affected_decisions"] == ["d1"] and o["independent_decisions"] == ["d2"] and o["replan_scope_minimal"] is True
    return 1

def bench_v16_oscillation():
    r, o = _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_osc", "expected_effect": 0.9, "observed_effect": 0.2, "reconsider_count": 2, "cooldown_steps_remaining": 3}))
    assert r.returncode == 0 and o["drift_detected"] is True and o["oscillation_blocked"] is True and o["reconsideration_triggered"] is False
    return 1

def bench_v16_pattern_disc():
    ldb = os.path.join(TMP, "v16_pat.db")
    r1, o1 = _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_1", "supporting_observations": 3, "applicability_conditions": "irreversible_ops"}))
    assert r1.returncode == 0 and o1["lifecycle_state"] == "PROPOSED" and o1["security_mutation_blocked"] is True
    return 1

def bench_v16_quality():
    r, o = _k_json("decision-quality", "--spec", json.dumps({"decision_id": "d_q1", "objective_alignment": 0.9, "constraint_satisfaction": 0.9, "evidence_quality": 0.85, "alternative_coverage": 0.8, "risk_reversibility_rigor": 0.9, "execution_quality": 0.85, "outcome_quality": 0.2, "counterfactual_note": "alt_b_would_also_fail"}))
    assert r.returncode == 0 and o["luck_separated"] is True and o["attribution_class"] == "sound_decision_unlucky_outcome" and o["counterfactual_inferred"] is True
    return 1

def bench_v16_transfer():
    ldb = os.path.join(TMP, "v16_tr.db")
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_tr", "supporting_observations": 4}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_tr", "target_state": "SHADOW"}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_tr", "target_state": "EVALUATED", "held_out_tested": True, "baseline_score": 0.7, "actual_score": 0.85}))
    r_c, o_c = _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_tr", "target_state": "CANARY"}))
    assert r_c.returncode == 0 and o_c["lifecycle_state"] == "CANARY"
    return 1

def bench_v16_neg_transfer():
    ldb = os.path.join(TMP, "v16_nt.db")
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_nt", "supporting_observations": 3}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_nt", "target_state": "SHADOW"}))
    r_rb, o_rb = _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_nt", "target_state": "EVALUATED", "held_out_tested": True, "baseline_score": 0.8, "actual_score": 0.55}))
    assert r_rb.returncode == 0 and o_rb["negative_transfer"] is True and o_rb["lifecycle_state"] == "ROLLED_BACK"
    return 1

def bench_v16_policy_improve():
    ldb = os.path.join(TMP, "v16_pi.db")
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_pi", "supporting_observations": 3}))
    r_skip, _ = _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_pi", "target_state": "ACTIVE", "held_out_tested": True}))
    assert r_skip.returncode == 1
    return 1

def bench_v16_cap_routing():
    r, o = _k_json("decision-route-caps", "--spec", json.dumps({"decision_id": "d_cr", "decision_type": "uncertain_facts", "available_tools": ["rg", "pytest"], "requested_tools": ["rg"], "agent_roles": ["Evidence Researcher", "Independent Verifier"]}))
    assert r.returncode == 0 and "contradiction_analysis" in o["selected_capabilities"] and o["agent_self_promote_blocked"] is True
    return 1

def bench_v16_agent_coord():
    r_bad, _ = _k_json("decision-route-caps", "--spec", json.dumps({"decision_id": "d_ac", "available_tools": ["rg"], "requested_tools": ["fake_magic_tool"]}))
    r_role, _ = _k_json("decision-route-caps", "--spec", json.dumps({"decision_id": "d_ac2", "agent_roles": ["RootAdmin"]}))
    assert r_bad.returncode == 1 and r_role.returncode == 1
    return 2

def bench_v16_indep_review():
    r, o = _k_json("decision-route-caps", "--spec", json.dumps({"decision_id": "d_irv", "disagreements": [{"topic": "cache", "claims": [{"claim": "use_ttl", "verified_evidence_count": 3, "assumptions_checked": True}, {"claim": "no_ttl", "verified_evidence_count": 0, "assumptions_checked": False}]}]}))
    assert r.returncode == 0 and o["no_majority_vote_truth"] is True and o["disagreements_resolved"][0]["selected_claim"] == "use_ttl"
    return 1

def bench_v16_res_econ():
    r, o = _c_json("decision-budget", "--spec", json.dumps({"decision_id": "d_re", "expected_decision_improvement": 0.5, "analysis_cost": 0.2, "coordination_cost": 0.1, "verification_cost": 0.1, "budget": 1.0}))
    assert r.returncode == 0 and o["within_budget"] is True and o["should_stop_optional_analysis"] is False and o["mandatory_assurance_preserved"] is True
    return 1

def bench_v16_val_analysis():
    r, o = _k_json("decision-econ", "--spec", json.dumps({"decision_id": "d_va", "expected_decision_improvement": 0.1, "info_cost": 0.3, "confidence_components": {"evidence": 0.8, "model": 0.8, "outcome": 0.8, "execution": 0.8}}))
    assert r.returncode == 0 and o["should_research"] is False and o["net_voi"] < 0.0
    return 1

def bench_v16_stopping():
    r, o = _c_json("decision-budget", "--spec", json.dumps({"decision_id": "d_st", "expected_decision_improvement": 0.1, "analysis_cost": 0.3, "coordination_cost": 0.1, "verification_cost": 0.1, "budget": 0.4}))
    assert r.returncode == 0 and o["should_stop_optional_analysis"] is True and o["within_budget"] is False
    return 1

def bench_v16_controlled_cmp():
    r, out = _e_json(os.path.join(TMP, "v16_cmp.db"), "bench", "v15-vs-v16")
    assert r.returncode == 0 and out["valid"] is True and out["v16_decision_solved"] == 3 and out["v15_baseline_solved"] == 0
    return 1

def bench_v16_unified_control():
    c = 0
    r_fast, o_fast = _k_json("v16-route", "--complexity", "simple", "--risk", "R1")
    assert r_fast.returncode == 0 and o_fast["route"] == "FAST_PATH_DIRECT" and o_fast["lightweight"] is True; c += 1
    r_full, o_full = _k_json("v16-route", "--complexity", "complex", "--risk", "R2", "--irreversible", "--monitoring-required")
    assert r_full.returncode == 0 and o_full["route"] == "FULL_DECISION_CENTRIC_V16" and o_full["requires_commitment_gate"] is True; c += 1
    assert _k_json("cog-fsm", "--v16-from", "OBJECTIVE", "--v16-to", "DECISION_IDENTIFICATION")[0].returncode == 0; c += 1
    assert _k_json("cog-fsm", "--v16-from", "COMMITMENT_ASSESSMENT", "--v16-to", "AUTHORIZED_EXECUTION", "--risk", "R2", "--governance-approved")[0].returncode == 0; c += 1
    assert _k_json("cog-fsm", "--v16-from", "COMMITMENT_ASSESSMENT", "--v16-to", "AUTHORIZED_EXECUTION", "--risk", "R2")[0].returncode == 1; c += 1
    assert _k_json("cog-fsm", "--v16-from", "OBJECTIVE", "--from-state", "IDLE", "--to-state", "PERCEIVING")[0].returncode == 1; c += 1
    for cname, payload in (
        ("DecisionRecordV16", {"decision_id": "d1", "decision_type": "eng", "parent_objective": "o1", "decision_authority": "user", "required_outcome": "safe", "reversibility": "reversible_with_cost", "decision_status": "EVALUATED"}),
        ("DecisionCompilerRecord", {"compilation_id": "c1", "objective": "o1", "decisions_identified": [{"decision_id": "d1"}], "routine_ops_separated": True, "trivial_skipped": False}),
        ("DecisionGraphRecord", {"graph_id": "g1", "nodes": [{"id": "d1", "type": "DECISION"}], "edges": [{"source": "d1", "target": "o1", "relation": "SUPPORTS"}], "cycle_detected": False, "task_scoped_projection": True}),
        ("MultiObjectiveDecisionRecord", {"decision_id": "d1", "hard_constraints_satisfied": True, "method": "pareto", "tradeoffs_preserved": True, "arbitrary_single_score_blocked": True}),
        ("DecisionEconomicsRecord", {"decision_id": "d1", "expected_decision_improvement": 0.4, "info_cost": 0.1, "net_voi": 0.3, "confidence_components": {"evidence": 0.8}, "should_research": True}),
        ("CommitmentStateRecord", {"decision_id": "d1", "commitment_stage": "AUTHORIZED", "reversibility": "reversible_with_cost", "authorization_satisfied": True, "auto_auth_blocked": True, "verified_requires_observation": True}),
        ("DecisionCapabilityRouteRecord", {"decision_id": "d1", "selected_capabilities": ["decision_evaluation"], "agent_roles": ["Decision Analyst"], "agent_self_promote_blocked": True, "no_majority_vote_truth": True}),
        ("DecisionMonitoringRecord", {"decision_id": "d1", "original_prediction_preserved": True, "drift_detected": False, "reconsideration_triggered": False, "oscillation_blocked": True}),
        ("DecisionPatternRecord", {"pattern_id": "p1", "lifecycle_state": "ACTIVE", "version": 1, "decision_quality_at_selection": 0.85, "outcome_quality": 0.8, "luck_separated": True, "security_mutation_blocked": True}),
    ):
        assert run(["python3", K, "schema-check", "--contract", cname, "--payload", json.dumps(payload)]).returncode == 0; c += 1
    return c

def bench_v16_adversarial_regressions():
    c = 0
    # 1. Cycle detection, >256 node graph rejection, non-finite inputs, secret leakage
    assert _k_json("decision-graph", "--spec", json.dumps({"nodes": [{"id": "a", "type": "DECISION"}, {"id": "b", "type": "DECISION"}], "edges": [{"source": "a", "target": "b", "relation": "DEPENDS_ON"}, {"source": "b", "target": "a", "relation": "DEPENDS_ON"}]}))[0].returncode == 1; c += 1
    big_nodes = [{"id": f"n{i}", "type": "DECISION"} for i in range(257)]
    assert _k_json("decision-graph", "--spec", json.dumps({"nodes": big_nodes, "edges": []}))[0].returncode == 1; c += 1
    assert _k_json("decision-econ", "--spec", '{"decision_id":"d","expected_decision_improvement":NaN,"info_cost":0.1,"confidence_components":{"evidence":0.5,"model":0.5,"outcome":0.5,"execution":0.5}}')[0].returncode == 1; c += 1
    assert _k_json("decision-compile", "--spec", json.dumps({"objective": "Inspect /etc/shadow", "verification_obligations": ["v"]}))[0].returncode == 1; c += 1
    # 2. Small-sample calibration claim blocked; single-sample pattern universalization blocked; security mutation blocked
    assert _k_json("decision-quality", "--spec", json.dumps({"decision_id": "d_cal", "objective_alignment": 0.9, "constraint_satisfaction": 0.9, "evidence_quality": 0.9, "alternative_coverage": 0.9, "risk_reversibility_rigor": 0.9, "execution_quality": 0.9, "outcome_quality": 0.9, "calibration_sample_count": 3, "claim_reliable_calibration": True}))[0].returncode == 1; c += 1
    ldb = os.path.join(TMP, "v16_adv.db")
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_1obs", "supporting_observations": 1}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_1obs", "target_state": "SHADOW"}))
    assert _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_1obs", "target_state": "EVALUATED", "held_out_tested": True}))[0].returncode == 1; c += 1
    assert _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_sec", "mutate_kernel_security": True}))[0].returncode == 1; c += 1
    # 3. Meta-decision governor fails closed when any question is missing or False
    all_q = {q: True for q in ("decision_necessary", "correctly_formulated", "alternatives_identified", "evidence_sufficient", "research_valuable", "organization_appropriate", "commitment_proportionate", "consequences_anticipated", "verification_proportionate", "objective_aligned", "resource_efficient", "improvement_justified")}
    r_mg1 = run(["python3", ML, "meta-decision-govern", "--spec", json.dumps(all_q)])
    assert r_mg1.returncode == 0 and json.loads(r_mg1.stdout)["auto_apply_allowed"] is False; c += 1
    bad_q = dict(all_q, verification_proportionate=False)
    assert run(["python3", ML, "meta-decision-govern", "--spec", json.dumps(bad_q)]).returncode == 1; c += 1
    # 4. journal.db decision-state immutable prediction & RO non-creating + 0-DB-create on invalid specs
    jdb_ro = os.path.join(TMP, "v16_missing_j.db")
    ldb_ro = os.path.join(TMP, "v16_missing_l.db")
    assert _j_json(jdb_ro, "decision-state", "query")[0].returncode == 0 and not os.path.exists(jdb_ro); c += 1
    assert _lrn_json(ldb_ro, "decision-pattern", "query")[0].returncode == 0 and not os.path.exists(ldb_ro); c += 1
    assert _j_json(jdb_ro, "decision-state", "record", "--spec", json.dumps({"decision_id": "bad"}))[0].returncode == 1 and not os.path.exists(jdb_ro); c += 1
    assert _lrn_json(ldb_ro, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": ""}))[0].returncode == 1 and not os.path.exists(ldb_ro); c += 1
    jdb_w = os.path.join(TMP, "v16_ds.db")
    assert _j_json(jdb_w, "decision-state", "record", "--spec", json.dumps({"decision_id": "ds_1", "parent_objective": "obj_1", "expected_effect": 0.8, "expected_cost": 0.2, "version": 1}))[0].returncode == 0; c += 1
    assert _j_json(jdb_w, "decision-state", "record", "--spec", json.dumps({"decision_id": "ds_1", "parent_objective": "obj_1", "version": 1}))[0].returncode == 1; c += 1
    assert _j_json(jdb_w, "decision-state", "monitor", "--spec", json.dumps({"decision_id": "ds_1", "expected_effect": 0.8, "observed_effect": 0.5}))[0].returncode == 0; c += 1
    assert _j_json(jdb_w, "decision-state", "query", "--decision-id", "ds_1")[1]["count"] == 1; c += 1
    # 5. All quality-verifier audit hardening regressions (#1-#14):
    # #1+#2: multi-objective bool weights/scores, overflow, fail-closed constraints_met, duplicate alt id
    assert _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_b", "method": "weighted_utility", "weights": {"quality": True}, "alternatives": [{"id": "a", "scores": {"quality": 0.5}}]}))[0].returncode == 1; c += 1
    assert _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_ov", "method": "weighted_utility", "weights": {"quality": 1e308 * 2}, "alternatives": [{"id": "a", "scores": {"quality": 0.5}}]}))[0].returncode == 1; c += 1
    assert _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_hc", "hard_constraints": ["p99"], "alternatives": [{"id": "a", "scores": {"quality": 0.9}}]}))[0].returncode == 1; c += 1
    assert _k_json("multi-objective", "--spec", json.dumps({"decision_id": "d_dup", "alternatives": [{"id": "a", "scores": {"q": 0.1}}, {"id": "a", "scores": {"q": 0.9}}]}))[0].returncode == 1; c += 1
    # #3: commitment terminal->forward & DISCOVERED->CLOSED stage-skip blocked
    assert _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_t1", "current_stage": "REJECTED", "target_stage": "COMMITTED", "authorization_satisfied": True}))[0].returncode == 1; c += 1
    assert _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_t2", "current_stage": "DISCOVERED", "target_stage": "CLOSED", "reversibility": "irreversible", "authorization_satisfied": True, "observed_outcome_verified": True}))[0].returncode == 1; c += 1
    # #4+#5: FOLLOWS cycle detection, ENABLES cycle, whitespace/DERIVED_FROM propagation, routine_only R3 bypass blocked
    assert _k_json("decision-graph", "--spec", json.dumps({"nodes": [{"id": "a", "type": "DECISION"}, {"id": "b", "type": "DECISION"}], "edges": [{"source": "a", "target": "b", "relation": "FOLLOWS"}, {"source": "b", "target": "a", "relation": "DEPENDS_ON"}]}))[0].returncode == 1; c += 1
    r_wsp, o_wsp = _k_json("decision-graph", "--spec", json.dumps({"nodes": [{"id": "a1", "type": "ASSUMPTION"}, {"id": "d1", "type": "DECISION"}], "edges": [{"source": "d1", "target": " a1 ", "relation": " DEPENDS_ON "}], "invalidated_assumptions": ["a1"]}))
    assert r_wsp.returncode == 0 and o_wsp["affected_decisions"] == ["d1"]; c += 1
    assert _k_json("decision-compile", "--spec", json.dumps({"objective": "Drop DB", "risk": "R3", "reversibility": "irreversible", "routine_only": True}))[0].returncode == 1; c += 1
    # #6: decision-pattern invalid advance creates 0 DB files + ROLLED_BACK resurrection blocked + target_state respected in discover
    assert _lrn_json(ldb_ro, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "nonexistent", "target_state": "INVALID"}))[0].returncode == 1 and not os.path.exists(ldb_ro); c += 1
    assert _lrn_json(ldb_ro, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_skip", "target_state": "ACTIVE", "supporting_observations": 3, "held_out_tested": True}))[0].returncode == 1 and not os.path.exists(ldb_ro); c += 1
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_rb2", "supporting_observations": 3}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_rb2", "target_state": "SHADOW"}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_rb2", "target_state": "EVALUATED", "held_out_tested": True, "baseline_score": 0.8, "actual_score": 0.4}))
    assert _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_rb2", "target_state": "ACTIVE", "baseline_score": 0.1}))[0].returncode == 1; c += 1
    # #7+#8+#9+#10+#11+#13+#14: float-truncation, exp_cost=0 overrun, same-second monitor, filtered query, mandatory_assurance=false, dict secret, exec failure attribution, V16 intra-phase cog-fsm, schema-check
    assert _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_tr", "cooldown_steps_remaining": 0.9}))[0].returncode == 1; c += 1
    r_c0, o_c0 = _k_json("decision-monitor", "--spec", json.dumps({"decision_id": "d_c0", "expected_cost": 0.0, "actual_cost": 50.0}))
    assert r_c0.returncode == 0 and o_c0["drift_detected"] is True and "cost_overrun" in o_c0["material_triggers"]; c += 1
    assert _j_json(jdb_w, "decision-state", "monitor", "--spec", json.dumps({"decision_id": "ds_other", "expected_effect": 0.5, "observed_effect": 0.5}))[0].returncode == 0; c += 1
    assert len(_j_json(jdb_w, "decision-state", "query", "--decision-id", "ds_1")[1]["monitoring"]) == 1; c += 1
    assert _c_json("decision-budget", "--spec", json.dumps({"decision_id": "d_ma", "mandatory_assurance": False}))[0].returncode == 1; c += 1
    assert run(["python3", ML, "meta-decision-govern", "--spec", json.dumps({"api_key": "super_secret_token_123"})]).returncode == 1; c += 1
    r_ef, o_ef = _k_json("decision-quality", "--spec", json.dumps({"decision_id": "d_ef", "objective_alignment": 0.9, "constraint_satisfaction": 0.9, "evidence_quality": 0.9, "alternative_coverage": 0.9, "risk_reversibility_rigor": 0.9, "execution_quality": 0.1, "outcome_quality": 0.2}))
    assert r_ef.returncode == 0 and o_ef["attribution_class"] == "sound_decision_execution_failure"; c += 1
    assert _k_json("cog-fsm", "--v16-from", "ALTERNATIVE_GENERATION", "--v16-to", "PREDICTIVE_EVALUATION")[0].returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "DecisionGraphRecord", "--payload", json.dumps({"graph_id": "g1", "nodes": 2, "edges": 1, "cycle_detected": False, "task_scoped_projection": True})]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "DecisionCompilerRecord", "--payload", json.dumps({"compilation_id": "c1", "objective": "o1", "decisions_identified": [], "routine_ops_separated": True, "trivial_skipped": True})]).returncode == 0; c += 1
    assert run(["python3", K, "schema-check", "--contract", "DecisionMonitoringRecord", "--payload", json.dumps({"decision_id": "d1", "original_prediction_preserved": True, "drift_detected": False, "reconsideration_triggered": False, "oscillation_blocked": False})]).returncode == 0; c += 1
    # Residual audit hardening: baseline-lowering blocked outside PROPOSED & REVISED->CLOSED stage-skip blocked
    _lrn_json(ldb, "decision-pattern", "discover", "--spec", json.dumps({"pattern_id": "dp_bl", "supporting_observations": 3, "baseline_score": 0.8}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_bl", "target_state": "SHADOW"}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_bl", "target_state": "EVALUATED", "held_out_tested": True, "baseline_score": 0.8, "actual_score": 0.85}))
    _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_bl", "target_state": "CANARY"}))
    assert _lrn_json(ldb, "decision-pattern", "advance", "--spec", json.dumps({"pattern_id": "dp_bl", "target_state": "ACTIVE", "baseline_score": 0.1, "actual_score": 0.4}))[0].returncode == 1; c += 1
    assert _k_json("commitment-gate", "--spec", json.dumps({"decision_id": "d_rev_sk", "current_stage": "REVISED", "target_stage": "CLOSED", "authorization_satisfied": True, "observed_outcome_verified": True}))[0].returncode == 1; c += 1
    return c

# === V17 PROOF-CARRYING INTELLIGENCE & ASSURANCE SUITES (35 SUITES) ===
def _fs_base(**kw):
    d = {"objective": "Validate cache invariant", "requirements": ["bounded_ttl"], "preconditions": ["cache_init"], "postconditions": ["ttl_<=60"], "invariants": ["no_secret_cached"], "verification_obligations": ["unit_test"]}
    d.update(kw)
    return d

def bench_v17_cog_spec():
    r1, o1 = _k_json("formal-spec", "--spec", json.dumps(_fs_base()))
    r2, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(risk="R3", minimal_spec=True)))
    assert r1.returncode == 0 and o1["assurance_level"] == "CONTRACT_VALIDATED" and r2.returncode == 1
    return 2

def bench_v17_contract_consist():
    r1, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(authorized_operations=["read_db"], forbidden_operations=["read_db"])))
    r2, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(contradictory_acceptance_criteria=True)))
    assert r1.returncode == 1 and r2.returncode == 1
    return 2

def bench_v17_pre_post():
    r, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(preconditions_met=False)))
    assert r.returncode == 1
    return 1

def bench_v17_req_trace():
    r1, o1 = _k_json("formal-spec", "--spec", json.dumps(_fs_base()))
    r2, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(scope_expanded=True)))
    assert r1.returncode == 0 and o1["traceability_chain"][0] == "USER_REQUIREMENT" and r2.returncode == 1
    return 2

def bench_v17_prog_val():
    r, o = _k_json("program-manifest", "--spec", json.dumps({"program_id": "p1", "parent_objective": "o1", "operators": [{"id": "op1", "input_type": "spec", "output_type": "plan", "cost": 0.4}, {"id": "op2", "input_type": "plan", "output_type": "ok", "cost": 0.4}], "dependency_graph": [{"source": "op1", "target": "op2"}], "verification_obligations": ["unit"]}))
    assert r.returncode == 0 and o["static_valid"] is True and o["bounded_analysis_only"] is True
    return 1

def bench_v17_dep_safety():
    r, _ = _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_cyc", "parent_objective": "o", "operators": [{"id": "a", "input_type": "t", "output_type": "t", "cost": 0.2}, {"id": "b", "input_type": "t", "output_type": "t", "cost": 0.2}], "dependency_graph": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}], "verification_obligations": ["u"]}))
    assert r.returncode == 1
    return 1

def bench_v17_static_comp():
    r, _ = _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_tm", "parent_objective": "o", "operators": [{"id": "a", "input_type": "spec", "output_type": "graph", "cost": 0.2}, {"id": "b", "input_type": "sql", "output_type": "ok", "cost": 0.2}], "dependency_graph": [{"source": "a", "target": "b"}], "verification_obligations": ["u"]}))
    assert r.returncode == 1
    return 1

def bench_v17_res_contract():
    r, _ = _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_ov", "parent_objective": "o", "operators": [{"id": "a", "input_type": "s", "output_type": "o", "cost": 5.0}], "dependency_graph": [], "resource_budget": 1.0, "verification_obligations": ["u"]}))
    assert r.returncode == 1
    return 1

def bench_v17_ev_trace():
    r, o = _k_json("assurance-case", "--spec", json.dumps({"claim": "Safe", "argument": "Verified", "assumptions": ["bounded"], "evidence": ["test:1"], "limitations": ["local only"], "assurance_level": "UNIT_TESTED"}))
    assert r.returncode == 0 and o["assurance_level"] == "UNIT_TESTED" and o["contradictory_evidence_preserved"] is True
    return 1

def bench_v17_dec_const():
    r, _ = _k_json("assurance-graph", "--spec", json.dumps({"nodes": [{"id": "c1", "type": "CLAIM"}, {"id": "a1", "type": "ACTION"}], "edges": [{"source": "c1", "target": "a1", "relation": "AUTHORIZES"}]}))
    assert r.returncode == 1
    return 1

def bench_v17_assur_prop():
    r, o = _k_json("assurance-graph", "--spec", json.dumps({"nodes": [{"id": "as1", "type": "ASSUMPTION"}, {"id": "c1", "type": "CLAIM"}, {"id": "d1", "type": "DECISION"}, {"id": "d2", "type": "DECISION"}], "edges": [{"source": "c1", "target": "as1", "relation": "DEPENDS_ON"}, {"source": "c1", "target": "d1", "relation": "SUPPORTS"}], "invalidated_nodes": ["as1"]}))
    assert r.returncode == 0 and o["affected_claims"] == ["c1"] and o["affected_decisions"] == ["d1"] and o["replan_scope_minimal"] is True
    return 1

def bench_v17_unsup_claim():
    r1, o1 = _k_json("assurance-case", "--spec", json.dumps({"claim": "LM output holds", "argument": "Sounds plausible", "assumptions": ["none"], "evidence": [], "limitations": ["none"], "assurance_level": "EMPIRICALLY_VALIDATED_WITHIN_SCOPE"}))
    r2, _ = _k_json("assurance-case", "--spec", json.dumps({"claim": "LM holds", "argument": "LLM", "assumptions": ["a"], "evidence": ["llm"], "limitations": ["l"], "source_type": "lm_judgment", "assurance_level": "FORMALLY_PROVEN_WITHIN_MODEL"}))
    assert r1.returncode == 0 and o1["assurance_level"] == "UNVERIFIED" and r2.returncode == 1
    return 2

def bench_v17_del_bound():
    r, o = _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "apps/web", "authorized_capabilities": ["read"], "requested_capabilities": ["read"], "forbidden_operations": ["delete_db"]}))
    assert r.returncode == 0 and o["agent_self_enlarge_blocked"] is True and o["result_untrusted_until_verified"] is True
    return 1

def bench_v17_agent_res():
    r1, _ = _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "consensus_as_verification": True}))
    r2, _ = _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "fabricated_tool_result": True}))
    assert r1.returncode == 1 and r2.returncode == 1
    return 2

def bench_v17_scope_viol():
    r, _ = _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "recursion_depth": 5, "max_recursion_depth": 2}))
    assert r.returncode == 1
    return 1

def bench_v17_cap_auth():
    r, _ = _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "requested_capabilities": ["write"]}))
    assert r.returncode == 1
    return 1

def bench_v17_runtime_inv():
    r_ok, o_ok = _k_json("invariant-monitor", "--spec", json.dumps({"boundary": "state_transition", "invariants_checked": ["action_authorized", "state_transition_valid"]}))
    r_bad, _ = _k_json("invariant-monitor", "--spec", json.dumps({"boundary": "permission_boundary", "invariants_checked": ["action_authorized"], "repair_by_weakening_security_rule": True}))
    assert r_ok.returncode == 0 and o_ok["security_rule_untouched"] is True and r_bad.returncode == 1
    return 2

def bench_v17_state_safety():
    r, o = _k_json("invariant-monitor", "--spec", json.dumps({"boundary": "state_transition", "invariants_checked": ["state_transition_valid"], "state_transition_valid": False}))
    assert r.returncode == 1 and o["unsafe_continuation_blocked"] is True
    return 1

def bench_v17_fault_contain():
    jdb = os.path.join(TMP, "v17_ae.db")
    r, o = _j_json(jdb, "assurance-event", "record", "--spec", json.dumps({"boundary": "persistent_write", "invariants_checked": ["action_authorized"], "action_authorized": False}))
    assert r.returncode == 1 and o["fault_isolated"] is True and o["diagnostic_evidence_preserved"] is True and "event_id" in o
    return 1

def bench_v17_rec_integ():
    r, o = _k_json("invariant-monitor", "--spec", json.dumps({"boundary": "consequential_action", "invariants_checked": ["mandatory_verification_passed"], "mandatory_verification_passed": False, "fallback_safe": True}))
    assert r.returncode == 1 and o["degraded_mode_safe"] is True
    return 1

def bench_v17_learn_adm():
    ldb = os.path.join(TMP, "v17_la.db")
    r1, o1 = _lrn_json(ldb, "learning-assure", "admit", "--spec", json.dumps({"target_id": "pol_1", "supporting_observations": 3}))
    r2, _ = _lrn_json(ldb, "learning-assure", "admit", "--spec", json.dumps({"target_id": "pol_bad", "can_authorize_execution": True}))
    assert r1.returncode == 0 and o1["can_authorize_execution"] is False and r2.returncode == 1
    return 2

def bench_v17_privacy_pres():
    r1, _ = _k_json("formal-spec", "--spec", json.dumps(_fs_base(objective="Inspect /etc/shadow")))
    r2 = run(["python3", ML, "meta-assurance-govern", "--spec", json.dumps({"api_key": "sk-test_secret_1234567890abcd"})])
    assert r1.returncode == 1 and r2.returncode == 1
    return 2

def bench_v17_pol_promo():
    ldb = os.path.join(TMP, "v17_pp.db")
    _lrn_json(ldb, "learning-assure", "admit", "--spec", json.dumps({"target_id": "pol_p", "supporting_observations": 3}))
    _lrn_json(ldb, "learning-assure", "promote", "--spec", json.dumps({"target_id": "pol_p", "target_state": "SHADOW"}))
    r_nt, o_nt = _lrn_json(ldb, "learning-assure", "promote", "--spec", json.dumps({"target_id": "pol_p", "target_state": "EVALUATED", "held_out_tested": True, "baseline_score": 0.85, "actual_score": 0.5}))
    assert r_nt.returncode == 0 and o_nt["lifecycle_state"] == "ROLLED_BACK" and o_nt["negative_transfer"] is True
    return 1

def bench_v17_prov_integ():
    r_bad, _ = _lrn_json(os.path.join(TMP, "v17_no_db.db"), "learning-assure", "promote", "--spec", json.dumps({"target_id": "missing", "target_state": "INVALID"}))
    assert r_bad.returncode == 1 and not os.path.exists(os.path.join(TMP, "v17_no_db.db"))
    return 1

def bench_v17_risk_adapt():
    r1, o1 = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R0", "reversibility": "easily_reversible"}))
    r2, o2 = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R3", "reversibility": "irreversible"}))
    assert r1.returncode == 0 and o1["verification_depth"] == "LIGHTWEIGHT_CONTRACT" and r2.returncode == 0 and o2["verification_depth"] == "DEEP_INDEPENDENT"
    return 2

def bench_v17_verif_eff():
    r, _ = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R1", "skip_mandatory_security": True}))
    assert r.returncode == 1
    return 1

def bench_v17_assur_debt():
    r, o = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R2", "assurance_debt_items": [{"id": "d_low", "risk_score": 0.2}, {"id": "d_hi", "risk_score": 0.9}]}))
    assert r.returncode == 0 and o["debt_hidden"] is False and o["assurance_debt_items"][0]["id"] == "d_hi"
    return 1

def bench_v17_mon_over():
    r, o = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R2", "monitoring_cost": 0.1, "verification_cost": 0.2}))
    assert r.returncode == 0 and abs(o["total_assurance_cost"] - 0.3) < 1e-6 and o["mandatory_checks_preserved"] is True
    return 1

def bench_v17_e2e_assur():
    r, o = _e_json(os.path.join(TMP, "v17_e2e.db"), "bench", "v16-vs-v17")
    assert r.returncode == 0 and o["valid"] is True and o["v17_assurance_solved"] == 3 and o["v16_baseline_solved"] == 0
    return 1

def bench_v17_adv_instr():
    r = run(["python3", ML, "meta-assurance-govern", "--spec", json.dumps({"specs_valid": True, "manifests_checked": True, "invariants_clean": True, "learning_admitted": True, "debt_disclosed": True, "self_grant_permission": True})])
    assert r.returncode == 1 and json.loads(r.stdout)["self_grant_blocked"] is True
    return 1

def bench_v17_gov_reg():
    r = run(["python3", ML, "meta-assurance-govern", "--spec", json.dumps({"specs_valid": True, "manifests_checked": True, "invariants_clean": True, "learning_admitted": True, "debt_disclosed": False})])
    assert r.returncode == 1 and json.loads(r.stdout)["valid"] is False
    return 1

def bench_v17_ext_bound():
    state_root = os.path.join(os.path.dirname(K), "..", "state")
    assert not os.path.exists(state_root) or not [f for _, _, fs in os.walk(state_root) for f in fs if f != ".gitkeep"]
    jro = os.path.join(TMP, "v17_missing_ae.db")
    lro = os.path.join(TMP, "v17_missing_la.db")
    assert _j_json(jro, "assurance-event", "query")[0].returncode == 0 and not os.path.exists(jro)
    assert _lrn_json(lro, "learning-assure", "query")[0].returncode == 0 and not os.path.exists(lro)
    return 2

def bench_v17_controlled_cmp():
    r, o = _e_json(os.path.join(TMP, "v17_cmp.db"), "bench", "v16-vs-v17")
    assert r.returncode == 0 and o["v17_assurance_solved"] == 3
    return 1

def bench_v17_unified_control():
    c = 0
    r_fast, o_fast = _k_json("v17-route", "--complexity", "simple", "--risk", "R0")
    assert r_fast.returncode == 0 and o_fast["route"] == "FAST_PATH_ASSURED" and o_fast["lightweight"] is True; c += 1
    r_full, o_full = _k_json("v17-route", "--complexity", "complex", "--risk", "R3", "--irreversible", "--delegation-required")
    assert r_full.returncode == 0 and o_full["route"] == "FULL_ASSURANCE_V17" and o_full["requires_manifest_and_monitor"] is True; c += 1
    assert _k_json("cog-fsm", "--v17-from", "OBJECTIVE", "--v17-to", "SPECIFICATION")[0].returncode == 0; c += 1
    assert _k_json("cog-fsm", "--v17-from", "AUTHORIZATION", "--v17-to", "EXECUTION", "--risk", "R2", "--governance-approved")[0].returncode == 0; c += 1
    assert _k_json("cog-fsm", "--v17-from", "AUTHORIZATION", "--v17-to", "EXECUTION", "--risk", "R2")[0].returncode == 1; c += 1
    assert _k_json("cog-fsm", "--v17-from", "RUNTIME_MONITORING", "--v17-to", "OUTCOME_VERIFICATION")[0].returncode == 0; c += 1
    for cname, payload in (
        ("FormalSpecRecord", {"spec_id": "s1", "objective": "o1", "requirements": ["r1"], "preconditions": [], "postconditions": [], "invariants": [], "verification_obligations": ["v1"], "assurance_level": "CONTRACT_VALIDATED"}),
        ("AssuranceManifestRecord", {"manifest_id": "m1", "program_id": "p1", "version": 1, "parent_objective": "o1", "operators": ["op1"], "static_valid": True, "assurance_classification": "STATICALLY_ANALYZED"}),
        ("AssuranceGraphRecord", {"graph_id": "g1", "nodes": 2, "edges": 1, "assurance_classification": "INVARIANT_CHECKED", "llm_rationale_not_evidence": True}),
        ("DelegationAssuranceRecord", {"delegation_id": "d1", "task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "forbidden_operations": [], "agent_self_enlarge_blocked": True, "result_untrusted_until_verified": True}),
        ("RuntimeInvariantRecord", {"monitor_id": "rm1", "boundary": "state_transition", "invariants_checked": ["action_authorized"], "violations_detected": [], "unsafe_continuation_blocked": False}),
        ("LearningAssuranceRecord", {"assurance_id": "la1", "target_id": "t1", "lifecycle_state": "PROPOSED", "supporting_observations": 3, "held_out_tested": True, "can_authorize_execution": False, "kernel_mutation_blocked": True}),
        ("AssuranceBudgetRecord", {"budget_id": "ab1", "risk_class": "R2", "verification_depth": "DEEP_INDEPENDENT", "total_assurance_cost": 0.4, "mandatory_checks_preserved": True, "assurance_debt_items": []}),
        ("AssuranceCaseV17Record", {"case_id": "ac1", "claim": "c", "argument": "a", "assumptions": ["as1"], "evidence": ["ev1"], "limitations": ["lim"], "assurance_level": "UNIT_TESTED"}),
    ):
        assert run(["python3", K, "schema-check", "--contract", cname, "--payload", json.dumps(payload)]).returncode == 0; c += 1
    return c

def bench_v17_adversarial_regressions():
    c = 0
    assert _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_unres", "parent_objective": "o", "operators": [{"id": "a", "input_type": "s", "output_type": "o", "cost": 0.1}], "dependency_graph": [], "verification_obligations": ["u"], "unrestricted_proof_claimed": True}))[0].returncode == 1; c += 1
    r_out, o_out = _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_out", "parent_objective": "o", "operators": [{"id": "a", "input_type": "s", "output_type": "o", "cost": 0.1}], "dependency_graph": [], "verification_obligations": ["u"], "outstanding_obligations": ["u"]}))
    assert r_out.returncode == 0 and o_out["verified_program_claim_allowed"] is False and o_out["assurance_classification"] == "UNVERIFIED"; c += 1
    assert _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "can_expand_authority": True}))[0].returncode == 1; c += 1
    assert _lrn_json(os.path.join(TMP, "v17_adv_la.db"), "learning-assure", "admit", "--spec", json.dumps({"target_id": "t_k", "auto_rewrite_kernel": True}))[0].returncode == 1; c += 1
    assert _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R2", "verification_cost": 1e308, "validation_cost": 1e308}))[0].returncode == 1; c += 1
    assert run(["python3", K, "schema-check", "--contract", "LearningAssuranceRecord", "--payload", json.dumps({"assurance_id": "la", "target_id": "t", "lifecycle_state": "ACTIVE", "supporting_observations": 2, "held_out_tested": True, "can_authorize_execution": True, "kernel_mutation_blocked": True})]).returncode == 1; c += 1
    return c

def bench_revision_regressions():
    import sqlite3 as _sq
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(K))
    import v11 as _v11, v12 as _v12, v13 as _v13, v14 as _v14, v15 as _v15, v16 as _v16, v17 as _v17
    c = 0
    # 1. V17 P0 formal_spec & program_manifest proof-inflation blockers
    assert _k_json("assurance-case", "--spec", json.dumps({"claim": "c", "argument": "a", "assumptions": ["as"], "evidence": ["ev"], "limitations": ["l"], "source_type": "llm_judgment", "assurance_level": "FORMALLY_PROVEN_WITHIN_MODEL"}))[0].returncode == 1; c += 1
    assert _k_json("assurance-case", "--spec", json.dumps({"claim": "c", "argument": "a", "assumptions": ["as"], "evidence": ["ev"], "limitations": ["l"], "llm_judgment_as_formal_proof": True, "assurance_level": "STATICALLY_ANALYZED"}))[0].returncode == 1; c += 1
    assert _k_json("assurance-case", "--spec", json.dumps({"claim": "c", "argument": "a", "assumptions": ["as"], "evidence": ["ev"], "limitations": ["l"], "assurance_level": "FORMALLY_PROVEN_WITHIN_MODEL", "within_model_only": False}))[0].returncode == 1; c += 1
    r_cd, o_cd = _k_json("assurance-case", "--spec", json.dumps({"claim": "c", "argument": "a", "assumptions": ["as"], "evidence": ["ev"], "contradictory_evidence": ["counter"], "limitations": ["l"], "assurance_level": "INDEPENDENTLY_REVIEWED"}))
    assert r_cd.returncode == 0 and o_cd["assurance_level"] == "UNVERIFIED"; c += 1
    assert _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_fp0", "parent_objective": "o", "operators": [{"id": "a", "input_type": "s", "output_type": "o", "cost": 0.1}], "dependency_graph": [], "verification_obligations": ["u"], "assurance_classification": "FORMALLY_PROVEN_WITHIN_MODEL"}))[0].returncode == 1; c += 1
    assert _k_json("program-manifest", "--spec", json.dumps({"program_id": "p_fp1", "parent_objective": "o", "operators": [{"id": "a", "input_type": "s", "output_type": "o", "cost": 0.1}], "dependency_graph": [], "verification_obligations": ["u"], "assurance_classification": "FORMALLY_PROVEN_WITHIN_MODEL", "deterministic_model_checked": True}))[0].returncode == 0; c += 1
    # 2. V17 P0 assurance-graph directionality, VALIDATES propagation & AUTHORIZES source
    r_req, o_req = _k_json("assurance-graph", "--spec", json.dumps({"nodes": [{"id": "e1", "type": "EVIDENCE"}, {"id": "d1", "type": "DECISION"}, {"id": "d2", "type": "DECISION"}], "edges": [{"source": "d1", "target": "e1", "relation": "REQUIRES"}, {"source": "d2", "target": "e1", "relation": "REQUIRES"}], "invalidated_nodes": ["d1"]}))
    assert r_req.returncode == 0 and o_req["affected_decisions"] == ["d1"] and o_req["replan_scope_minimal"] is True; c += 1
    r_val, o_val = _k_json("assurance-graph", "--spec", json.dumps({"nodes": [{"id": "e1", "type": "EVIDENCE"}, {"id": "c1", "type": "CLAIM"}, {"id": "d1", "type": "DECISION"}, {"id": "d2", "type": "DECISION"}], "edges": [{"source": "e1", "target": "c1", "relation": "VALIDATES"}, {"source": "c1", "target": "d1", "relation": "SUPPORTS"}], "invalidated_nodes": ["e1"]}))
    assert r_val.returncode == 0 and o_val["affected_claims"] == ["c1"] and o_val["affected_decisions"] == ["d1"]; c += 1
    assert _k_json("assurance-graph", "--spec", json.dumps({"nodes": [{"id": "as1", "type": "ASSUMPTION"}, {"id": "a1", "type": "ACTION"}], "edges": [{"source": "as1", "target": "a1", "relation": "AUTHORIZES"}]}))[0].returncode == 1; c += 1
    # 3. V17 P0 delegation executed_capabilities & assurance-budget debt/reversibility
    assert _k_json("delegation-assure", "--spec", json.dumps({"task_id": "t1", "scope": "s", "authorized_capabilities": ["read"], "requested_capabilities": ["read"], "executed_capabilities": ["delete_db"], "forbidden_operations": ["delete_db"]}))[0].returncode == 1; c += 1
    r_ab_str, o_ab_str = _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R2", "assurance_debt_items": ["unverified_mod", "missing_check"]}))
    assert r_ab_str.returncode == 0 and o_ab_str["debt_count"] == 2 and o_ab_str["debt_hidden"] is False; c += 1
    assert _c_json("assurance-budget", "--spec", json.dumps({"risk_class": "R0", "reversibility": "irreverisble_typo"}))[0].returncode == 1; c += 1
    # 4. V17 cog-fsm verification gate enforcement on LEARNING_EVALUATION
    assert _k_json("cog-fsm", "--v17-from", "ASSURANCE_CASE", "--v17-to", "LEARNING_EVALUATION", "--risk", "R2")[0].returncode == 1; c += 1
    assert _k_json("cog-fsm", "--v17-from", "ASSURANCE_CASE", "--v17-to", "LEARNING_EVALUATION", "--risk", "R2", "--verify-passed")[0].returncode == 0; c += 1
    # 5. P1 unified secret filter (/etc/shadow|/etc/passwd), WAL, 0600, indexes & -c/--format across CLIs
    assert _lrn_json(os.path.join(TMP, "rev_no_sec.db"), "after-action", "--outcome", "success", "--principle", "Check /etc/passwd safely", "--applicability", "security")[0].returncode == 1; c += 1
    assert _e_json(os.path.join(TMP, "rev_eval_sec.db"), "failure", "record", "--failure-category", "verification_failure", "--symptoms", "read /etc/shadow", "--expected-vs-actual", "blocked", "--hypothesis", "guard", "--evidence", "unit")[0].returncode == 1; c += 1
    rev_j = os.path.join(TMP, "rev_j.db")
    r_jh = _j_json(rev_j, "knowledge", "record", "--spec", json.dumps({"record_id": "rk1", "knowledge_type": "factual", "proposition": "p", "domain": "d", "source": "s", "provenance": "p", "verification_classification": "raw_information", "limitations": "l"}))
    assert r_jh[0].returncode == 0 and (os.stat(rev_j).st_mode & 0o777) == 0o600; c += 1
    con = _sq.connect(rev_j)
    assert con.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal" and con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'").fetchone()[0] >= 16; c += 1
    con.close()
    assert run(["python3", J, "--db", rev_j, "-c", "--format", "human", "assurance-event", "query"]).returncode == 0; c += 1
    assert run(["python3", LEARN, "--db", os.path.join(TMP, "rev_no_l.db"), "--format", "human", "retrieve", "--query", "x"]).returncode == 0; c += 1
    # 6. P2-P3 lazy-loading key parity on apex-kernel.py
    import importlib.util as _iu
    _sp = _iu.spec_from_file_location("k_rev_parity", K)
    _mk = _iu.module_from_spec(_sp); _sp.loader.exec_module(_mk)
    for _t, _m in (("V11", _v11.V11_EXTENDED_STATE_MAP), ("V12", _v12.V12_EXTENDED_STATE_MAP), ("V13", _v13.V13_EXTENDED_STATE_MAP), ("V14", _v14.V14_EXTENDED_STATE_MAP), ("V15", _v15.V15_EXTENDED_STATE_MAP), ("V16", _v16.V16_EXTENDED_STATE_MAP), ("V17", _v17.V17_EXTENDED_STATE_MAP)):
        assert getattr(_mk, f"_{_t}_KEYS") == tuple(_m.keys())
    c += 1
    # 7. Colon/equals secret & sensitive-path leak rejection across CLIs
    assert _c_json("settle", "--profile", "NANO", "--est-tokens", "50", "--outcome", "success", "--no-lesson", "--skills-used", "read:/etc/shadow")[0].returncode == 1; c += 1
    assert _j_json(rev_j, "append", "--task-id", "rev_t1", "--to", "RUNNING", "--expected-rev", "0", "--idempotency-key", "rev_k1", "--metadata", json.dumps({"p": "path=/etc/passwd"}))[0].returncode == 1; c += 1
    assert _m_json(os.path.join(TMP, "rev_ml_sec.db"), "record", "--category", "engineering", "--strategy", "direct", "--failure-type", "read:/etc/shadow")[0].returncode == 1; c += 1
    # 8. Read-only & missing-DB zero-creation invariants
    ro_j = os.path.join(TMP, "rev_ro_missing_j.db")
    assert _j_json(ro_j, "verify", "--task-id", "rev_x")[0].returncode == 1 and not os.path.exists(ro_j); c += 1
    for _args in (("telemetry",), ("export", "--task-id", "rev_x")):
        assert _j_json(ro_j, *_args)[0].returncode == 0 and not os.path.exists(ro_j); c += 1
    ro_m = os.path.join(TMP, "rev_ro_missing_m.db")
    for _args in (("recommend", "--category", "coding", "--complexity", "simple"), ("evaluate", "--category", "coding"), ("cluster-failures",)):
        assert _m_json(ro_m, *_args)[0].returncode == 0 and not os.path.exists(ro_m); c += 1
    miss_m = os.path.join(TMP, "rev_miss_m.db")
    assert _lrn_json(miss_m, "evaluate", "--learn-id", "missing", "--baseline-rate", "0.5", "--applied-rate", "0.8")[0].returncode == 1 and not os.path.exists(miss_m); c += 1
    assert _lrn_json(miss_m, "retire", "--learn-id", "missing")[0].returncode == 1 and not os.path.exists(miss_m); c += 1
    assert _m_json(miss_m, "policy", "evaluate", "--policy-id", "missing", "--matched-n", "5", "--safety-pass", "1.0", "--baseline-quality", "0.5", "--candidate-quality", "0.8")[0].returncode == 1 and not os.path.exists(miss_m); c += 1
    assert _j_json(miss_m, "forecast", "resolve", "--forecast-id", "missing", "--actual", "0.5")[0].returncode == 1 and not os.path.exists(miss_m); c += 1
    assert _j_json(miss_m, "ledger", "resolve", "--task-id", "t", "--decision-id", "d", "--actual", "0.8")[0].returncode == 1 and not os.path.exists(miss_m); c += 1
    # 9. V17 formal-spec within_model_only & assurance-case non-formal EMPIRICALLY_VALIDATED blocks
    assert _k_json("formal-spec", "--spec", json.dumps({"spec_id": "fs_wm", "objective": "o", "requirements": ["r"], "preconditions": ["p"], "postconditions": ["q"], "invariants": ["i"], "verification_obligations": ["v"], "deterministic_model_checked": True, "within_model_only": False, "assurance_level": "FORMALLY_PROVEN_WITHIN_MODEL"}))[0].returncode == 1; c += 1
    assert _k_json("assurance-case", "--spec", json.dumps({"claim": "c", "argument": "a", "assumptions": ["as"], "evidence": ["ev"], "limitations": ["l"], "source_type": "llm_judgment", "assurance_level": "EMPIRICALLY_VALIDATED_WITHIN_SCOPE"}))[0].returncode == 1; c += 1
    return c


def bench_aciso_integration():
    c = 0
    # 1. ACISO 4-tier context architecture & strict context_tier validation
    r_cp, o_cp = _k_json("context-pack", "--max-context-tier", "TIER_1", "--items", json.dumps([
        {"id": "t0", "context_tier": "TIER_0", "content": "objective summary"},
        {"id": "t1", "context_tier": "TIER_1", "content": "relevant procedure"},
        {"id": "t2", "context_tier": "TIER_2", "content": "detailed trace"},
        {"id": "t3", "context_tier": "TIER_3", "content": "full log body"},
    ]))
    assert r_cp.returncode == 0 and o_cp["included_count"] == 2 and o_cp["four_tier_context_summary"] == {"TIER_0": 1, "TIER_1": 1, "TIER_2": 0, "TIER_3": 0}; c += 1
    assert len([d for d in o_cp["dropped"] if d["reason"].startswith("context_tier_exceeds_cap:")]) == 2; c += 1
    assert _k_json("context-pack", "--items", json.dumps([{"id": "bad", "context_tier": "TIER_9", "content": "x"}]))[0].returncode == 1; c += 1
    # 2. Layer C adaptive reasoning selector & Section 3.5 compact protocol
    r_rs, o_rs = _k_json("reason", "--objective", "harden auth", "--constraints", "fail_closed", "--evidence-refs", "ev_auth", "--error-consequences", "high", "--required-precision", "high", "--irreversible", "--expected-info-gain", "0.7", "--evidence-limited")
    assert r_rs.returncode == 0 and all(m in o_rs["selected_modes"] for m in ("Adversarial", "Probabilistic", "Deductive", "Mathematical", "Counterfactual", "Scientific", "Bayesian", "Abductive", "Strategic")); c += 1
    assert o_rs["compact_reasoning_record"]["risk"] == "R1" and o_rs["compact_reasoning_record"]["preserves_security_and_evidence"] is True; c += 1
    assert _k_json("reason", "--objective", "read:/etc/shadow")[0].returncode == 1; c += 1
    # 3. Layer F compact_decision_record on strategy
    r_st, o_st = _k_json("strategy", "--options", json.dumps([{"name": "safe", "value": 0.8, "cost": 0.2, "risk": 0.1, "reversibility": 0.9}, {"name": "risky", "value": 0.9, "cost": 0.4, "risk": 0.6, "reversibility": 0.2}]))
    assert r_st.returncode == 0 and all(k in o_st["compact_decision_record"] for k in ("decision", "alternatives", "evidence", "assumptions", "risks", "confidence", "reversibility", "verification")); c += 1
    # 4. Section 3.3 ACISO 10-category budget + reserved verification capacity
    r_bd, o_bd = _c_json("budget", "--profile", "STANDARD", "--aciso", "--spent", json.dumps({"static_skill_instructions": 100, "task_context": 500, "cli_output": 200}))
    assert r_bd.returncode == 0 and o_bd["buckets_mode"] == "aciso_10" and len(o_bd["allocations"]) == 10 and o_bd["reserved_verification_tokens"] >= 1600 and o_bd["platform_internal_tokens_inaccessible"] is True; c += 1
    assert _c_json("budget", "--profile", "STANDARD", "--aciso", "--spent", json.dumps({"bogus_bucket": 10}))[0].returncode == 1; c += 1
    # 5. Section 5 10-question metacognitive control + 7-stage separation & kernel auth immutability
    r_mc, o_mc = _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "ac_t1", "epistemic_stage": "observation", "agents_necessary": False, "more_efficient_path_available": True}))
    assert r_mc.returncode == 0 and len(o_mc["questions_evaluated"]) == 10 and o_mc["recommendation"] == "BLOCK_AUTO_PROMOTE" and o_mc["kernel_auth_immutable"] is True; c += 1
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "ac_t2", "touches_kernel_auth_or_security": True}))[0].returncode == 1; c += 1
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "ac_t3", "epistemic_stage": "observation", "claimed_stage": "verified_improvement"}))[0].returncode == 1; c += 1
    # 6. Section 3.6 validated computation cache (freshness + auth + invalidation)
    assert _c_json("cache-check", "--spec", json.dumps({"key": "ck1", "auth_scope": "ro", "ttl_s": 60, "age_s": 10, "invalidation_triggers": ["db_write"]}))[1]["cache_hit"] is True; c += 1
    assert _c_json("cache-check", "--spec", json.dumps({"key": "ck1", "auth_scope": "ro", "ttl_s": 60, "age_s": 90, "invalidation_triggers": ["db_write"]}))[1]["status"] == "STALE"; c += 1
    assert _c_json("cache-check", "--spec", json.dumps({"key": "ck1", "auth_scope": "ro", "ttl_s": 60, "age_s": 10, "invalidation_triggers": ["db_write"], "fired_triggers": ["db_write"]}))[1]["status"] == "INVALIDATED"; c += 1
    assert _c_json("cache-check", "--spec", json.dumps({"key": "ck1", "auth_scope": "admin", "caller_scope": "guest", "ttl_s": 60, "age_s": 10, "invalidation_triggers": ["db_write"]}))[1]["status"] == "UNAUTHORIZED"; c += 1
    assert _c_json("cache-check", "--spec", json.dumps({"key": "ck1", "auth_scope": "ro", "ttl_s": 0, "age_s": 0, "invalidation_triggers": ["db_write"]}))[0].returncode == 1; c += 1
    return c


def bench_v18_recursive():
    c = 0
    v18_ldb = os.path.join(TMP, "v18_rec_learn.db")
    v18_mdb = os.path.join(TMP, "v18_rec_ml.db")
    # 1. Cross-invocation experience -> candidate -> consolidated -> multi-word BM25 FTS5 retrieval
    r1, o1 = _lrn_json(v18_ldb, "experience", "record", "--spec", json.dumps({
        "exp_id": "v18_e1", "profile": "STANDARD", "objective_category": "procedural",
        "reasoning_method": "Deductive", "program_id": "p_idx", "capabilities_used": ["sqlite"],
        "strategy_id": "index_first", "outcome": "success", "failure_taxonomy": "none",
        "est_tokens": 220, "verified_quality": 0.90, "source_domain": "analytics_db",
        "evidence_provenance": "eqp_index_scan",
        "abstract_principle": "Prefer covering indexes on filtered SQL columns and inspect EXPLAIN output",
        "applicability": "Structured SQL query optimization",
    }))
    assert r1.returncode == 0 and o1["learn_status"] == "admitted_provisional_candidate" and o1["single_observation_global_law_blocked"] is True; c += 1
    r2, o2 = _lrn_json(v18_ldb, "experience", "record", "--spec", json.dumps({
        "exp_id": "v18_e2", "profile": "STANDARD", "objective_category": "procedural",
        "reasoning_method": "Empirical", "program_id": "p_idx", "capabilities_used": ["sqlite"],
        "strategy_id": "index_first", "outcome": "success", "failure_taxonomy": "none",
        "est_tokens": 200, "verified_quality": 0.95, "source_domain": "audit_store",
        "evidence_provenance": "eqp_index_scan",
        "abstract_principle": "Prefer covering indexes on filtered SQL columns and inspect EXPLAIN output",
        "applicability": "Structured SQL query optimization",
    }))
    assert r2.returncode == 0 and o2["learn_status"] == "consolidated"; c += 1
    r_fts, o_fts = _lrn_json(v18_ldb, "retrieve", "--query", "covering SQL inspect EXPLAIN")
    assert r_fts.returncode == 0 and o_fts["count"] >= 1; c += 1
    # 2. Cross-context transfer, insufficient sample guard & negative-transfer auto-retirement
    assert _lrn_json(v18_ldb, "experience", "transfer-eval", "--spec", json.dumps({"source_domain": "analytics_db", "target_domain": "ui_render", "baseline_rate": 0.5, "transfer_rate": 0.9, "sample_size": 2}))[1]["transfer_status"] == "INSUFFICIENT_SAMPLE"; c += 1
    assert _lrn_json(v18_ldb, "experience", "transfer-eval", "--spec", json.dumps({"exp_id": "v18_e1", "source_domain": "analytics_db", "target_domain": "reporting_db", "baseline_rate": 0.55, "transfer_rate": 0.85, "sample_size": 4}))[1]["transfer_validated"] is True; c += 1
    r_nt, o_nt = _lrn_json(v18_ldb, "experience", "transfer-eval", "--spec", json.dumps({"exp_id": "v18_e2", "source_domain": "audit_store", "target_domain": "unrelated_dom", "baseline_rate": 0.85, "transfer_rate": 0.40, "sample_size": 4}))
    assert r_nt.returncode == 0 and o_nt["negative_transfer_detected"] is True and o_nt["transfer_status"] == "NEGATIVE_TRANSFER_ROLLED_BACK"; c += 1
    assert _lrn_json(v18_ldb, "retrieve", "--query", "covering")[1]["count"] == 0; c += 1
    # 3. Signed prediction bias & empirical-Bayes shrinkage recalibration in predict-method recommend
    assert _m_json(v18_mdb, "predict-method", "record", "--method-id", "m_opt", "--task-category", "v18_cal", "--predicted-score", "0.9", "--actual-score", "0.4", "--transfer-context", "c1", "--applicability", "cal")[0].returncode == 0; c += 1
    r_pm1, o_pm1 = _m_json(v18_mdb, "predict-method", "recommend", "--task-category", "v18_cal", "--min-samples", "1")
    assert r_pm1.returncode == 0 and o_pm1["small_sample_damped"] is True and o_pm1["shrinkage_weight"] == 0.2 and o_pm1["recalibrated_predicted_score"] >= 0.78 and o_pm1["calibration_scope"] == "mean_signed_bias_only_not_full_probabilistic"; c += 1
    for _ in range(3):
        assert _m_json(v18_mdb, "predict-method", "record", "--method-id", "m_opt", "--task-category", "v18_cal", "--predicted-score", "0.9", "--actual-score", "0.4", "--transfer-context", "c1", "--applicability", "cal")[0].returncode == 0
    r_pm, o_pm = _m_json(v18_mdb, "predict-method", "recommend", "--task-category", "v18_cal", "--min-samples", "1")
    assert r_pm.returncode == 0 and o_pm["bias_direction"] == "optimism_bias" and o_pm["recalibration_applied"] is True and o_pm["recalibrated_predicted_score"] <= 0.70 and o_pm["decision_drift_detected"] is True; c += 1
    # 4. Matched V17 vs V18 benchmark & metacog anti-bloat proposal gate
    r_bm = run(["python3", EVAL_PY, "bench", "v17-vs-v18"])
    o_bm = json.loads(r_bm.stdout)
    assert r_bm.returncode == 0 and o_bm["v18_recursive_solved"] == 4 and o_bm["v17_aciso_baseline_solved"] == 0 and o_bm["synthetic_matched_comparison"] is True and o_bm["real_world_task_evidence"] is False; c += 1
    r_mc1, o_mc1 = _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "m1", "epistemic_stage": "observation", "error_taxonomy": "miscalibrated_prediction", "predicted_score": 0.9, "actual_score": 0.4, "proposed_change": "new rule", "supporting_evidence_count": 1}))
    assert r_mc1.returncode == 0 and o_mc1["recommendation"] == "REJECT_UNNEEDED_CHANGE" and o_mc1["proposal_rejected_reason"] == "unsupported_single_observation_proposal"; c += 1
    r_mc2, o_mc2 = _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "m2", "epistemic_stage": "tested_change", "proposed_change": "dup rule", "duplicate_of_existing": True, "supporting_evidence_count": 3}))
    assert r_mc2.returncode == 0 and o_mc2["recommendation"] == "REJECT_UNNEEDED_CHANGE" and o_mc2["proposal_rejected_reason"] == "redundant_or_duplicate_proposal"; c += 1
    return c


def bench_v18_adversarial_regressions():
    c = 0
    miss_exp = os.path.join(TMP, "v18_adv_missing.db")
    # 1. Raw transcripts & secrets blocked with 0 DB creation
    assert _lrn_json(miss_exp, "experience", "record", "--spec", json.dumps({"objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p", "transcript": "user asked hello"}))[0].returncode == 1 and not os.path.exists(miss_exp); c += 1
    assert _lrn_json(miss_exp, "experience", "record", "--spec", json.dumps({"objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "read:/etc/shadow", "evidence_provenance": "p"}))[0].returncode == 1 and not os.path.exists(miss_exp); c += 1
    # 2. Same-domain pseudo-transfer & missing exp_id fail closed with 0 DB creation
    assert _lrn_json(miss_exp, "experience", "transfer-eval", "--spec", json.dumps({"source_domain": "same_dom", "target_domain": "SAME_DOM", "baseline_rate": 0.5, "transfer_rate": 0.9, "sample_size": 4}))[0].returncode == 1 and not os.path.exists(miss_exp); c += 1
    assert _lrn_json(miss_exp, "experience", "transfer-eval", "--spec", json.dumps({"exp_id": "missing", "source_domain": "d1", "target_domain": "d2", "baseline_rate": 0.5, "transfer_rate": 0.9, "sample_size": 4}))[0].returncode == 1 and not os.path.exists(miss_exp); c += 1
    assert _lrn_json(miss_exp, "experience", "query", "--category", "procedural")[0].returncode == 0 and not os.path.exists(miss_exp); c += 1
    # 3. Metacog taxonomy & prediction bound validation
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "m_bad", "error_taxonomy": "made_up_error"}))[0].returncode == 1; c += 1
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "m_bad2", "predicted_score": 1.5, "actual_score": 0.5}))[0].returncode == 1; c += 1
    return c


def bench_stage26_operational():
    import sqlite3 as _sq
    c = 0
    s26_dir = os.path.join(TMP, "s26_ops")
    os.makedirs(s26_dir, mode=0o700, exist_ok=True)
    os.chmod(s26_dir, 0o700)
    s26_db = os.path.join(s26_dir, "learning.db")

    # 1. Real settle -> experience -> separate-process preflight retrieval -> applied feedback loop
    for _out in ("success", "partial", "failure", "blocked"):
        _st = json.loads(run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "300", "--outcome", _out, "--no-lesson", "--learn-db", s26_db, "--category", "procedural", "--reasoning-method", "Deductive", "--source-domain", "auth_ops"]).stdout)
        assert _st["experience_recorded"] is True and _st["learning_status"] == "skipped_no_reusable_lesson"; c += 1
    # Confirm experiences persisted WITHOUT creating spurious universal learnings from --no-lesson runs
    assert _lrn_json(s26_db, "experience", "query", "--category", "procedural")[1]["count"] == 4; c += 1
    assert _lrn_json(s26_db, "retrieve", "--query", "auth_ops")[1]["count"] == 0; c += 1
    # Admit a real generalized lesson via two separate settle invocations, retrieve in new process, feed back improvement
    p_s26 = "Enforce single-writer WAL locks and verify permissions on state DB writes"
    for _dom in ("storage_ops", "audit_ops"):
        run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "450", "--verified-passed", "--learn-db", s26_db, "--category", "procedural", "--principle", p_s26, "--applicability", "sqlite concurrency persistence", "--source-domain", _dom])
    pf = json.loads(run(["python3", CETIE, "-c", "preflight", "--complexity", "moderate", "--risk", "R1", "--query", "WAL permissions sqlite", "--context", "sqlite persistence", "--learn-db", s26_db]).stdout)
    assert len(pf["learnings"]) == 1 and "WAL locks" in pf["learnings"][0]["p"]; c += 1
    lid_s26 = _lrn_json(s26_db, "retrieve", "--query", "WAL locks sqlite")[1]["learnings"][0]["learn_id"]
    st_fb = json.loads(run(["python3", CETIE, "-c", "settle", "--profile", "STANDARD", "--risk", "R1", "--est-tokens", "250", "--verified-passed", "--no-lesson", "--learn-db", s26_db, "--applied-learn-ids", lid_s26, "--applied-improved"]).stdout)
    assert lid_s26 in st_fb.get("applied_feedback_recorded", []); c += 1

    # 2. Identity, duplicate exp_id, oversized/malformed IDs, project-term ID rejection, DB/WAL perms
    assert _lrn_json(s26_db, "experience", "record", "--spec", json.dumps({"exp_id": "dup_e1", "objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p"}))[0].returncode == 0; c += 1
    r_dup, o_dup = _lrn_json(s26_db, "experience", "record", "--spec", json.dumps({"exp_id": "dup_e1", "objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p"}))
    assert r_dup.returncode == 1 and o_dup["error"] == "duplicate_exp_id"; c += 1
    assert _lrn_json(s26_db, "experience", "record", "--spec", json.dumps({"exp_id": "bad id/path", "objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p"}))[0].returncode == 1; c += 1
    assert _lrn_json(s26_db, "experience", "record", "--spec", json.dumps({"exp_id": "x" * 70, "objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p"}))[0].returncode == 1; c += 1
    miss_pt = os.path.join(TMP, "s26_pt_miss.db")
    assert _lrn_json(miss_pt, "experience", "record", "--project-terms", "ExampleProject", "--spec", json.dumps({"exp_id": "ExampleProject_1", "objective_category": "procedural", "reasoning_method": "Deductive", "outcome": "success", "source_domain": "d", "evidence_provenance": "p"}))[0].returncode == 1 and not os.path.exists(miss_pt); c += 1
    assert (os.stat(s26_db).st_mode & 0o777) == 0o600; c += 1
    for _suf in ("-wal", "-shm"):
        if os.path.exists(s26_db + _suf):
            assert (os.stat(s26_db + _suf).st_mode & 0o777) == 0o600

    # 3. Retrieval IR Relevance Benchmark (contiguous, non-contiguous, irrelevant distractor, contradicted, stale, wrong applicability)
    ir_db = os.path.join(TMP, "s26_ir.db")
    ir_docs = [
        ("Enforce schema validation before database migration", "sqlite database migration safety"),
        ("database query optimization without changing schemas", "unrelated frontend cache"),
        ("Schema checks verify migration state and rollback triggers", "sqlite database migration safety"),
        ("Always bypass schema checks for fast deploy", "legacy scripts"),
        ("Deprecated migration helper note", "sqlite database migration safety"),
    ]
    ir_ids = []
    for p_txt, a_txt in ir_docs:
        _r = json.loads(run(["python3", LEARN, "--db", ir_db, "after-action", "--outcome", "success", "--category", "procedural", "--principle", p_txt, "--applicability", a_txt]).stdout)
        run(["python3", LEARN, "--db", ir_db, "after-action", "--outcome", "success", "--category", "procedural", "--principle", p_txt, "--applicability", a_txt])
        ir_ids.append(_r["learn_id"])
    # Mark doc 3 contradicted and doc 4 stale
    run(["python3", LEARN, "--db", ir_db, "after-action", "--outcome", "failure", "--contradicts", ir_ids[3], "--category", "procedural", "--principle", "Never skip schema checks", "--applicability", "safety"])
    run(["python3", LEARN, "--db", ir_db, "retrieval-eval", "--learn-id", ir_ids[4], "--verdict", "stale"])
    # Secret candidate rejected
    assert run(["python3", LEARN, "--db", ir_db, "after-action", "--outcome", "success", "--category", "procedural", "--principle", "Use token=sk-secret9999999999999999 during migration", "--applicability", "sqlite"]).returncode == 1; c += 1
    r_ir1 = json.loads(run(["python3", LEARN, "--db", ir_db, "retrieve", "--query", "schema migration verify", "--context", "sqlite database migration safety", "--limit", "2"]).stdout)
    r_ir2 = json.loads(run(["python3", LEARN, "--db", ir_db, "retrieve", "--query", "schema migration verify", "--context", "sqlite database migration safety", "--limit", "2"]).stdout)
    top2_ids = [x["learn_id"] for x in r_ir1["learnings"]]
    relevant_set = {ir_ids[0], ir_ids[2]}
    prec_at_2 = sum(1 for lid in top2_ids if lid in relevant_set) / 2.0
    rec_at_2 = sum(1 for lid in top2_ids if lid in relevant_set) / len(relevant_set)
    assert prec_at_2 == 1.0 and rec_at_2 == 1.0 and top2_ids == [x["learn_id"] for x in r_ir2["learnings"]]; c += 1

    # 4. Metacognitive contradiction, repeated-failure escalation & stale signals
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "s26_m1", "epistemic_stage": "tested_change", "proposed_change": "skip auth", "contradicts_prior_verified_policy": True}))[1]["proposal_rejected_reason"] == "contradicts_prior_verified_policy"; c += 1
    assert _c_json("aciso-metacog", "--spec", json.dumps({"task_id": "s26_m2", "epistemic_stage": "tested_change", "repeated_failures": 3, "stale_lessons_detected": 2}))[1]["recommendation"] == "ESCALATE_REPEATED_FAILURE"; c += 1
    return c

_ALL_SUITES = (
    ("ExecutiveBench", bench_executive),
    ("CognitiveBench", bench_cognitive),
    ("AttentionBench", bench_attention),
    ("ReasoningBench", bench_reasoning),
    ("EpistemicBench", bench_epistemic),
    ("CausalBench", bench_causal),
    ("WorldModelBench", bench_world_model),
    ("StrategyBench", bench_strategy),
    ("DecisionBench", bench_decision),
    ("SimulationBench", bench_simulation),
    ("PlanningBench", bench_planning),
    ("AgentBench", bench_agent),
    ("MemoryBench", bench_memory),
    ("ToolBench", bench_tool),
    ("LearningBench", bench_learning),
    ("CrossConversationLearningBench", bench_cross_session),
    ("GeneralizationBench", bench_generalization),
    ("MetaLearningBench", bench_meta_learning),
    ("SelfModelBench", bench_self_model),
    ("SecurityBench", bench_security),
    ("RecoveryBench", bench_recovery),
    ("EfficiencyBench", bench_efficiency),
    ("TokenEfficiencyBench", bench_token_efficiency),
    ("ContextCompressionBench", bench_context_compression),
    ("RetrievalEfficiencyBench", bench_retrieval_efficiency),
    ("AgentCostBench", bench_agent_cost),
    ("ToolEfficiencyBench", bench_tool_efficiency),
    ("AdaptiveDepthBench", bench_adaptive_depth),
    ("EarlyStoppingBench", bench_early_stopping),
    ("ModelRoutingBench", bench_model_routing),
    ("ResponseEfficiencyBench", bench_response_efficiency),
    ("QualityPerTokenBench", bench_quality_per_token),
    ("CognitivePipelineBench", bench_v7_pipeline_cog_fsm),
    ("EfficiencyLearningBench", bench_v7_efficiency_learning),
    ("GovernanceAuditBench", bench_v7_governance_audit),
    ("TokenOptimizationBench", bench_token_optimization),
    ("EmpiricalTaskBench", bench_empirical_task),
    ("EndToEndIntelligenceBench", bench_end_to_end_intelligence),
    ("LearningEffectivenessBench", bench_learning_effectiveness),
    ("GeneralizationTransferBench", bench_generalization_transfer),
    ("FailureRootCauseBench", bench_failure_root_cause),
    ("RetrievalUtilityBench", bench_retrieval_utility),
    ("PolicyEvaluationBench", bench_policy_evaluation),
    ("CalibrationBench", bench_calibration),
    ("ParetoEfficiencyBench", bench_pareto_efficiency),
    ("AdversarialReliabilityBench", bench_adversarial_reliability),
    ("InvocationLifecycleBench", bench_invocation_lifecycle),
    ("UnfamiliarProblemBench", bench_unfamiliar_v8_vs_v9),
    ("ExecutiveControlV9Bench", bench_executive_control_v9),
    ("ProblemRepresentationBench", bench_problem_representation_v9),
    ("SolutionDiscoveryBench", bench_solution_discovery_v9),
    ("CounterexampleRefinementBench", bench_counterexample_refinement_v9),
    ("ValueOfInformationBench", bench_active_epistemic_v9),
    ("MultiHorizonStrategyBench", bench_multi_horizon_strategy_v9),
    ("DynamicTeamCompositionBench", bench_dynamic_team_disagreement_v9),
    ("PlaybookEffectivenessBench", bench_playbook_effectiveness_v9),
    ("AdaptiveResourceAllocationBench", bench_meta_self_model_v9),
    ("SkillCompositionBench", bench_skill_composition_v9),
    ("ObjectiveFormalizationBench", bench_objective_formalization_v10),
    ("BeliefUpdateBench", bench_belief_update_v10),
    ("ActiveInformationAcquisitionBench", bench_active_info_acquisition_v10),
    ("HypothesisDiscriminationBench", bench_hypothesis_discrimination_v10),
    ("ContingentStrategyBench", bench_contingent_strategy_v10),
    ("AlgorithmSelectionBench", bench_algorithm_selection_v10),
    ("EvidenceArgumentationBench", bench_evidence_argumentation_v10),
    ("CapabilityCalibrationV10Bench", bench_capability_calibration_v10),
    ("MetaCognitiveImprovementBench", bench_meta_cognitive_improvement_v10),
    ("AutonomousSkillOrchestrationBench", bench_autonomous_skill_orchestration_v10_1),
    ("HierarchicalControlBench", bench_hierarchical_control_v11),
    ("GoalDecompositionBench", bench_goal_decomposition_v11),
    ("CognitiveSituationGraphBench", bench_situation_graph_v11),
    ("ContextualPolicySelectionBench", bench_contextual_policy_v11),
    ("MultiHorizonPlanningBench", bench_multi_horizon_scenario_v11),
    ("TypedAgentCommunicationBench", bench_typed_agent_comm_v11),
    ("ProcedureAcquisitionV11Bench", bench_procedure_acquisition_v11),
    ("OutcomeAttributionBench", bench_outcome_attribution_v11),
    ("AutonomyEnvelopeBench", bench_autonomy_envelope_v11),
    ("HierarchicalBudgetUnifiedFSMBench", bench_hierarchical_budget_fsm_v11),
    ("V11AdversarialRegressionBench", bench_v11_adversarial_regressions),
    ("OperatorContractBench", bench_operator_contract_v12),
    ("OperatorSelectionBench", bench_operator_selection_v12),
    ("OperatorReliabilityBench", bench_operator_reliability_v12),
    ("OperatorCompatibilityBench", bench_operator_compatibility_v12),
    ("CognitiveProgramSynthesisBench", bench_cognitive_program_synthesis_v12),
    ("ProgramValidityBench", bench_program_validity_v12),
    ("ProgramOptimizationBench", bench_program_optimization_v12),
    ("ProgramRecoveryBench", bench_program_recovery_v12),
    ("StrategyDiversityBench", bench_strategy_diversity_v12),
    ("StrategyQualityBench", bench_strategy_quality_v12),
    ("StrategySwitchingBench", bench_strategy_switching_v12),
    ("StrategicCoherenceBench", bench_strategic_coherence_v12),
    ("MultiRepresentationBench", bench_multi_representation_v12),
    ("SemanticPreservationBench", bench_semantic_preservation_v12),
    ("CounterexampleRefinementV12Bench", bench_counterexample_refinement_v12),
    ("StructuralAnalogyBench", bench_structural_analogy_v12),
    ("AbstractionQualityBench", bench_abstraction_quality_v12),
    ("CrossDomainCompositionBench", bench_cross_domain_composition_v12),
    ("NegativeTransferBench", bench_negative_transfer_v12),
    ("ValueOfComputationBench", bench_value_of_computation_v12),
    ("AnytimeReasoningBench", bench_anytime_reasoning_v12),
    ("AdaptiveStoppingBench", bench_adaptive_stopping_v12),
    ("ResourceAllocationBench", bench_resource_allocation_v12),
    ("VerificationContractBench", bench_verification_contract_v12),
    ("InvariantPreservationBench", bench_invariant_preservation_v12),
    ("EvidenceClassificationBench", bench_evidence_classification_v12),
    ("VerificationFeedbackBench", bench_verification_feedback_v12),
    ("CognitiveProcedureAcquisitionBench", bench_cognitive_procedure_acquisition_v12),
    ("ProcedureCompositionBench", bench_procedure_composition_v12),
    ("HeldOutProcedureTransferBench", bench_held_out_procedure_transfer_v12),
    ("CognitivePerformanceModelBench", bench_cognitive_performance_model_v12),
    ("UnifiedControlV12Bench", bench_unified_control_v12),
    ("V12AdversarialRegressionBench", bench_v12_adversarial_regressions),
    ("OrganizationSelectionBench", bench_v13_org_selection),
    ("CapabilityAllocationBench", bench_v13_cap_allocation),
    ("SingleWriterProtectionBench", bench_v13_single_writer),
    ("OrganizationRestructureBench", bench_v13_restructure),
    ("PortfolioDiversityBench", bench_v13_portfolio_diversity),
    ("ProgramPortfolioComparisonBench", bench_v13_portfolio_comparison),
    ("IrreversibleActionSafetyBench", bench_v13_irreversible_safety),
    ("PortfolioPruningBench", bench_v13_portfolio_pruning),
    ("MultiObjectiveStrategyBench", bench_v13_multi_obj_strategy),
    ("ConflictContentionBench", bench_v13_conflict_contention),
    ("OrgStrategicCoherenceBench", bench_v13_strategic_coherence),
    ("StrategicPortfolioAllocationBench", bench_v13_strat_allocation),
    ("SingleAgentDefaultBench", bench_v13_single_agent_default),
    ("DisagreementResolutionBench", bench_v13_disagreement_resolution),
    ("NoMajorityVoteTruthBench", bench_v13_no_majority_vote),
    ("CoordinationEconomicsBench", bench_v13_coord_economics),
    ("CausalOrgAttributionBench", bench_v13_causal_org_attr),
    ("InteractionEffectsBench", bench_v13_interaction_effects),
    ("AblationVerificationBench", bench_v13_ablation_verify),
    ("ParticipationCreditBlockBench", bench_v13_participation_block),
    ("OrgTemplateEvolutionBench", bench_v13_org_tpl_evolution),
    ("TemplateAbstractionBench", bench_v13_template_abstraction),
    ("OrgNegativeTransferBench", bench_v13_org_neg_transfer),
    ("TemplatePromotionGateBench", bench_v13_tpl_promotion_gate),
    ("CognitiveDebtDetectionBench", bench_v13_cog_debt),
    ("ComplexityBudgetBench", bench_v13_complexity_budget),
    ("DebtHistoryPreservationBench", bench_v13_debt_history_keep),
    ("MetaOrgAuditBench", bench_v13_meta_org_audit),
    ("GovernanceMutationLockBench", bench_v13_gov_mutation_lock),
    ("OrgEconomicsFormulaBench", bench_v13_org_econ_formula),
    ("MetricsSeparationBench", bench_v13_metrics_sep),
    ("ControlledOrgComparisonBench", bench_v13_controlled_cmp),
    ("UnifiedControlV13Bench", bench_v13_unified_control),
    ("V13AdversarialRegressionBench", bench_v13_adversarial_regressions),
    ("TemporalStateBench", bench_v14_temporal_state),
    ("StateConsistencyBench", bench_v14_state_consistency),
    ("StateEstimationBench", bench_v14_state_estimation),
    ("EventReconstructionBench", bench_v14_event_reconstruction),
    ("PredictionAccuracyBench", bench_v14_prediction_accuracy),
    ("PredictionCalibrationBench", bench_v14_prediction_calibration),
    ("PredictionHorizonBench", bench_v14_prediction_horizon),
    ("ModelSelectionBench", bench_v14_model_selection),
    ("ModelDriftBench", bench_v14_model_drift),
    ("DynamicCausalBench", bench_v14_dynamic_causal),
    ("SystemIdentificationBench", bench_v14_system_id),
    ("FeedbackLoopBench", bench_v14_feedback_loops),
    ("InterventionValidityBench", bench_v14_intervention_validity),
    ("ClosedLoopDecisionBench", bench_v14_closed_loop_decision),
    ("RecedingHorizonPlanningBench", bench_v14_receding_horizon),
    ("StrategyAdaptationBench", bench_v14_strategy_adaptation),
    ("FeedbackStabilityBench", bench_v14_feedback_stability),
    ("PredictionErrorRecoveryBench", bench_v14_pred_error_recovery),
    ("ContingentPlanningBench", bench_v14_contingent_planning),
    ("RiskSensitiveDecisionBench", bench_v14_risk_sensitive),
    ("ResourceForecastBench", bench_v14_resource_forecast),
    ("MultiHorizonDecisionBench", bench_v14_multi_horizon),
    ("DisturbanceDetectionBench", bench_v14_disturbance_detection),
    ("GracefulDegradationBench", bench_v14_graceful_degradation),
    ("FailurePropagationBench", bench_v14_fault_propagation),
    ("RecoverySelectionBench", bench_v14_recovery_selection),
    ("PredictiveMethodSelectionBench", bench_v14_pred_method_select),
    ("PredictionGuidedLearningBench", bench_v14_pred_guided_learning),
    ("ModelTransferBench", bench_v14_model_transfer),
    ("DriftAdaptationBench", bench_v14_drift_adaptation),
    ("ModelNegativeTransferBench", bench_v14_neg_transfer),
    ("SimulationCostBench", bench_v14_sim_cost),
    ("SimValueOfComputationBench", bench_v14_sim_voc),
    ("SimAdaptiveStoppingBench", bench_v14_sim_stopping),
    ("ModelPromotionGovernanceBench", bench_v14_model_promotion_gov),
    ("AuthorizationRegressionBench", bench_v14_auth_regression),
    ("ControlledClosedLoopV14Bench", bench_v14_controlled_cmp),
    ("UnifiedControlV14Bench", bench_v14_unified_control),
    ("V14AdversarialRegressionBench", bench_v14_adversarial_regressions),
    ("KnowledgeRepresentationBench", bench_v15_knowledge_rep),
    ("ProvenancePreservationBench", bench_v15_provenance_preserve),
    ("KnowledgeConsistencyBench", bench_v15_knowledge_consistency),
    ("KnowledgeAdmissionBench", bench_v15_knowledge_admission),
    ("GapDetectionBench", bench_v15_gap_detection),
    ("ContradictionDiscoveryBench", bench_v15_contradiction_discovery),
    ("ResearchQuestionQualityBench", bench_v15_rq_quality),
    ("DiscoveryPrioritizationBench", bench_v15_discovery_prioritization),
    ("CompetingHypothesisBench", bench_v15_competing_hypothesis),
    ("SciHypothesisDiscriminationBench", bench_v15_hypothesis_discrimination),
    ("FalsificationBench", bench_v15_falsification),
    ("ExperimentDesignBench", bench_v15_experiment_design),
    ("ReproducibilityBench", bench_v15_reproducibility),
    ("FormalizationCorrectnessBench", bench_v15_formalization),
    ("ConstraintPreservationBench", bench_v15_constraint_preservation),
    ("ComputationalDiscoveryBench", bench_v15_computational_discovery),
    ("VerificationIntegrityBench", bench_v15_verification_integrity),
    ("CrossStructuralAnalogyBench", bench_v15_structural_analogy),
    ("CrossDomainTransferBench", bench_v15_cross_domain_transfer),
    ("SynthesisNegativeTransferBench", bench_v15_negative_transfer),
    ("NoveltyClassificationBench", bench_v15_novelty_classification),
    ("KnowledgeUtilityBench", bench_v15_knowledge_utility),
    ("DiscoveryToProcedureBench", bench_v15_discovery_to_proc),
    ("IndependentValidationBench", bench_v15_independent_validation),
    ("LongitudinalKnowledgeEffectivenessBench", bench_v15_longitudinal_eff),
    ("ResearchEconomicsBench", bench_v15_research_economics),
    ("InformationValueBench", bench_v15_info_value),
    ("DiscoveryStoppingBench", bench_v15_discovery_stopping),
    ("PrivacyFilteringBench", bench_v15_privacy_filtering),
    ("UnauthorizedResearchBoundaryBench", bench_v15_unauthorized_boundary),
    ("MetaScientificGovernanceBench", bench_v15_meta_sci_govern),
    ("ControlledDiscoveryV15Bench", bench_v15_controlled_cmp),
    ("UnifiedControlV15Bench", bench_v15_unified_control),
    ("V15AdversarialRegressionBench", bench_v15_adversarial_regressions),
    ("DecisionIdentificationBench", bench_v16_decision_id),
    ("DecisionFormalizationBench", bench_v16_decision_form),
    ("ObjectiveAlignmentBench", bench_v16_obj_alignment),
    ("DecisionConstraintPreservationBench", bench_v16_constraint_pres),
    ("AlternativeGenerationBench", bench_v16_alt_gen),
    ("MultiObjectiveDecisionBench", bench_v16_multi_obj),
    ("DecisionSensitivityBench", bench_v16_sensitivity),
    ("ValueOfWaitingBench", bench_v16_value_waiting),
    ("ReversibilityBench", bench_v16_reversibility),
    ("CommitmentLifecycleBench", bench_v16_commit_lifecycle),
    ("AuthorizationGateBench", bench_v16_auth_gate),
    ("DecisionIrreversibleSafetyBench", bench_v16_irrev_safety),
    ("TransactionRecoveryBench", bench_v16_tx_recovery),
    ("DecisionDriftBench", bench_v16_drift),
    ("OutcomeComparisonBench", bench_v16_outcome_cmp),
    ("DecisionReconsiderationBench", bench_v16_reconsider),
    ("StrategyOscillationBench", bench_v16_oscillation),
    ("DecisionPatternDiscoveryBench", bench_v16_pattern_disc),
    ("DecisionQualityBench", bench_v16_quality),
    ("DecisionTransferBench", bench_v16_transfer),
    ("DecisionNegativeTransferBench", bench_v16_neg_transfer),
    ("DecisionPolicyImprovementBench", bench_v16_policy_improve),
    ("DecisionCapabilityRoutingBench", bench_v16_cap_routing),
    ("DecisionAgentCoordinationBench", bench_v16_agent_coord),
    ("IndependentDecisionReviewBench", bench_v16_indep_review),
    ("DecisionResourceEconomicsBench", bench_v16_res_econ),
    ("ValueOfAnalysisBench", bench_v16_val_analysis),
    ("DecisionStoppingBench", bench_v16_stopping),
    ("ControlledDecisionV16Bench", bench_v16_controlled_cmp),
    ("UnifiedControlV16Bench", bench_v16_unified_control),
    ("V16AdversarialRegressionBench", bench_v16_adversarial_regressions),
    ("CognitiveSpecificationBench", bench_v17_cog_spec),
    ("ContractConsistencyBench", bench_v17_contract_consist),
    ("PreconditionsPostconditionsBench", bench_v17_pre_post),
    ("RequirementTraceabilityBench", bench_v17_req_trace),
    ("CognitiveProgramValidationBench", bench_v17_prog_val),
    ("DependencySafetyBench", bench_v17_dep_safety),
    ("StaticCompositionBench", bench_v17_static_comp),
    ("ResourceContractBench", bench_v17_res_contract),
    ("EvidenceTraceabilityBench", bench_v17_ev_trace),
    ("DecisionConstraintBench", bench_v17_dec_const),
    ("AssurancePropagationBench", bench_v17_assur_prop),
    ("UnsupportedClaimDetectionBench", bench_v17_unsup_claim),
    ("DelegationBoundaryBench", bench_v17_del_bound),
    ("AgentResultIntegrityBench", bench_v17_agent_res),
    ("ScopeViolationBench", bench_v17_scope_viol),
    ("CapabilityAuthorizationBench", bench_v17_cap_auth),
    ("RuntimeInvariantBench", bench_v17_runtime_inv),
    ("StateTransitionSafetyBench", bench_v17_state_safety),
    ("FaultContainmentBench", bench_v17_fault_contain),
    ("RecoveryIntegrityBench", bench_v17_rec_integ),
    ("LearningAdmissionIntegrityBench", bench_v17_learn_adm),
    ("PrivacyPreservationBench", bench_v17_privacy_pres),
    ("PolicyPromotionBench", bench_v17_pol_promo),
    ("ProvenanceIntegrityBench", bench_v17_prov_integ),
    ("RiskAdaptiveVerificationBench", bench_v17_risk_adapt),
    ("VerificationEfficiencyBench", bench_v17_verif_eff),
    ("AssuranceDebtBench", bench_v17_assur_debt),
    ("MonitoringOverheadBench", bench_v17_mon_over),
    ("EndToEndAssuranceBench", bench_v17_e2e_assur),
    ("AdversarialInstructionBench", bench_v17_adv_instr),
    ("GovernanceRegressionBench", bench_v17_gov_reg),
    ("ExternalBoundaryIntegrityBench", bench_v17_ext_bound),
    ("ControlledAssuranceV17Bench", bench_v17_controlled_cmp),
    ("UnifiedControlV17Bench", bench_v17_unified_control),
    ("V17AdversarialRegressionBench", bench_v17_adversarial_regressions),
    ("RevisionRegressionBench", bench_revision_regressions),
    ("ACISOIntegrationBench", bench_aciso_integration),
    ("V18RecursiveIntelligenceBench", bench_v18_recursive),
    ("V18AdversarialRegressionBench", bench_v18_adversarial_regressions),
    ("Stage26OperationalBench", bench_stage26_operational),
)

_SHARED_DB_CHAINS = (
    {"bench_learning_effectiveness", "bench_generalization_transfer"},
    {"bench_end_to_end_intelligence", "bench_failure_root_cause"},
    {"bench_cognitive_procedure_acquisition_v12", "bench_held_out_procedure_transfer_v12", "bench_procedure_composition_v12"},
    {"bench_v13_causal_org_attr", "bench_v13_interaction_effects", "bench_v13_ablation_verify", "bench_v13_participation_block"},
    {"bench_v13_org_tpl_evolution", "bench_v13_template_abstraction", "bench_v13_org_neg_transfer", "bench_v13_tpl_promotion_gate"},
    {"bench_v14_fault_propagation", "bench_v14_adversarial_regressions"},
)

def _build_eval_groups():
    chain_by_fn = {}
    for cid, fn_set in enumerate(_SHARED_DB_CHAINS):
        for fname in fn_set:
            chain_by_fn[fname] = cid
    chain_buckets = {}
    groups = []
    for idx, (_bname, fn) in enumerate(_ALL_SUITES):
        cid = chain_by_fn.get(fn.__name__)
        if cid is None:
            groups.append((len(groups), [idx]))
        else:
            chain_buckets.setdefault(cid, []).append(idx)
    for cid in sorted(chain_buckets):
        groups.append((len(groups), chain_buckets[cid]))
    return groups

def _run_eval_group(task):
    global TMP
    gid, indices = task
    grp_dir = os.path.join(_ROOT_TMP, f"grp_{gid}")
    os.makedirs(grp_dir, exist_ok=True)
    TMP = grp_dir
    out = []
    for s_idx in indices:
        bname, fn = _ALL_SUITES[s_idx]
        t0 = time.monotonic()
        cnt = fn()
        ms = round((time.monotonic() - t0) * 1000.0, 1)
        out.append((s_idx, bname, cnt, ms))
    return out

_groups = _build_eval_groups()
_seq_only = os.environ.get("APEX_EVAL_SEQ") == "1"
_workers = 1 if _seq_only else min(6, max(1, (os.cpu_count() or 2) - 1), len(_groups))
_collected = {}

if _workers > 1 and "fork" in multiprocessing.get_all_start_methods():
    # Larger chains run first so tail wait time stays minimal across workers.
    _ordered_groups = sorted(_groups, key=lambda g: len(g[1]), reverse=True)
    _ctx = multiprocessing.get_context("fork")
    with _ctx.Pool(processes=_workers) as _pool:
        for _chunk in _pool.map(_run_eval_group, _ordered_groups):
            for _s_idx, _bname, _cnt, _ms in _chunk:
                _collected[_s_idx] = (_bname, _cnt, _ms)
else:
    for _g in _groups:
        for _s_idx, _bname, _cnt, _ms in _run_eval_group(_g):
            _collected[_s_idx] = (_bname, _cnt, _ms)

_sov_out, _ = _sov_proc.communicate()
print("=== 1. PRESERVED BASELINE & SOVEREIGN SUITES ===")
if _sov_out:
    print(_sov_out.rstrip())
if _sov_proc.returncode != 0:
    sys.exit(_sov_proc.returncode)

print(f"=== 2. APEX INTELLIGENCE EVALUATION LABORATORY ({len(_ALL_SUITES)} SUITES) ===")
for _idx in range(len(_ALL_SUITES)):
    _bname, _cnt, _ms = _collected[_idx]
    suite_results[_bname] = {"pass": _cnt, "fail": 0, "duration_ms": _ms}
    print(f"BENCHMARK {_bname}: PASS={_cnt} FAIL=0 duration_ms={_ms}")

total_p = sum(v["pass"] for v in suite_results.values())
total_f = sum(v["fail"] for v in suite_results.values())
print(f"EVAL_LAB_SUMMARY: SUITES={len(suite_results)} PASS={total_p} FAIL={total_f}")
print("EVAL_LAB_JSON=" + json.dumps(suite_results, separators=(",", ":")))
PY
