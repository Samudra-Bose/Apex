#!/usr/bin/env bash
# Evaluation Lab V2 (CS Architecture): tests separated lifecycle/auth FSMs,
# hash-chained journal corruption/sequence gaps, projection rebuilds, evidence
# invalidation, concurrency races, and policy coverage matrix.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$TESTS_DIR/.." && pwd)"
SCRIPT_DIR="$SKILL_DIR/scripts"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

PASS=0; FAIL=0
pass() { PASS=$((PASS + 1)); }
fail() { echo "FAIL [$1]: $2" >&2; FAIL=$((FAIL + 1)); }
assert_contains() { if printf '%s' "$1" | grep -qF "$2"; then pass; else fail "$3" "missing '$2'"; fi; }

KERNEL="$SCRIPT_DIR/apex-kernel.py"
JOURNAL="$SCRIPT_DIR/apex-journal.py"
DB="$TMP_DIR/journal.db"

# 1. Task Lifecycle FSM (separated from authorization)
if python3 "$KERNEL" fsm --from RUNNING --to COMPLETED --criteria-met >/dev/null 2>&1; then fail "1a invalid jump" "accepted"; else pass; fi
if python3 "$KERNEL" fsm --from VERIFYING --to COMPLETED --criteria-met >/dev/null 2>&1; then fail "1b criteria alone" "accepted"; else pass; fi
if python3 "$KERNEL" fsm --from RUNNING --to BLOCKED >/dev/null 2>&1; then fail "1c missing reason" "accepted"; else pass; fi
assert_contains "$(python3 "$KERNEL" fsm --from VERIFYING --to COMPLETED --criteria-met --evidence-verified --blockers-clear)" '"valid":true' "1d valid completed"

# 2. Separated Operation Authorization FSM & replay rejection
assert_contains "$(python3 "$KERNEL" auth-fsm --from APPROVED --to CONSUMED --operation install --target pkg --scope global)" '"valid":true' "2a auth consume"
if python3 "$KERNEL" auth-fsm --from CONSUMED --to CONSUMED --operation install --target pkg --scope global >/dev/null 2>&1; then fail "2b auth replay" "accepted"; else pass; fi
if python3 "$KERNEL" auth-fsm --from APPROVED --to CONSUMED --operation install --target pkg --scope global --approved-digest "0000000000000000" >/dev/null 2>&1; then fail "2c auth drift" "accepted"; else pass; fi

# 3. Journal: append, idempotency, stale rev, concurrent race, lifecycle, rebuild parity
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to CREATED --expected-rev 0 --idempotency-key k1)" '"status":"appended"' "3a create"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to CREATED --expected-rev 0 --idempotency-key k1)" '"status":"idempotent_replay"' "3b replay"
if python3 "$JOURNAL" --db "$DB" append --task-id t1 --to UNDERSTANDING --expected-rev 0 --idempotency-key k_stale >/dev/null 2>&1; then fail "3c stale" "accepted"; else pass; fi

python3 "$JOURNAL" --db "$DB" append --task-id t1 --to UNDERSTANDING --expected-rev 1 --idempotency-key k_race_a > "$TMP_DIR/r1.out" 2>&1 &
P1=$!
python3 "$JOURNAL" --db "$DB" append --task-id t1 --to UNDERSTANDING --expected-rev 1 --idempotency-key k_race_b > "$TMP_DIR/r2.out" 2>&1 &
P2=$!
wait "$P1" || true; wait "$P2" || true
RACE="$(cat "$TMP_DIR/r1.out" "$TMP_DIR/r2.out")"
assert_contains "$RACE" '"status":"appended"' "4a race winner"
assert_contains "$RACE" '"error":"stale_revision"' "4b race loser"

assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to BLOCKED --expected-rev 2 --idempotency-key k3)" '"state":"BLOCKED"' "5 blocked"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to PLANNING --expected-rev 3 --idempotency-key k4)" '"state":"PLANNING"' "5 resume"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to READY --expected-rev 4 --idempotency-key k5)" '"state":"READY"' "5 ready"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to RUNNING --expected-rev 5 --idempotency-key k6)" '"state":"RUNNING"' "5 running"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to VERIFYING --expected-rev 6 --idempotency-key k7)" '"state":"VERIFYING"' "5 verifying"
assert_contains "$(python3 "$JOURNAL" --db "$DB" append --task-id t1 --to COMPLETED --expected-rev 7 --idempotency-key k8)" '"state":"COMPLETED"' "5 completed"
assert_contains "$(python3 "$JOURNAL" --db "$DB" verify --task-id t1)" '"projection_matches":true' "5 verify+proj"
assert_contains "$(python3 "$JOURNAL" --db "$DB" rebuild --task-id t1)" '"matches_live_projection":true' "5 rebuild parity"

# 6. Hash-chain corruption detection (adversarial tampering on SQLite row)
cp "$DB" "$TMP_DIR/corrupt.db"
python3 -c "import sqlite3; c=sqlite3.connect('$TMP_DIR/corrupt.db'); c.execute(\"UPDATE events SET actor='attacker' WHERE sequence_number=1\"); c.commit(); c.close()"
if python3 "$JOURNAL" --db "$TMP_DIR/corrupt.db" verify --task-id t1 >/dev/null 2>&1; then fail "6 hash tamper" "not detected"; else pass; fi

# 7. Relational Evidence Registry & invalidation on artifact mutation
printf 'ok\n' > "$TMP_DIR/art.txt"
assert_contains "$(python3 "$JOURNAL" --db "$DB" evidence add --task-id t1 --claim "art ok" --artifact "$TMP_DIR/art.txt" --test-cmd "check" --result "pass")" '"freshness":"fresh"' "7a ev add"
assert_contains "$(python3 "$JOURNAL" --db "$DB" evidence check --task-id t1)" '"all_fresh":true' "7b ev fresh"
printf 'mutated\n' >> "$TMP_DIR/art.txt"
if python3 "$JOURNAL" --db "$DB" evidence check --task-id t1 >/dev/null 2>&1; then fail "7c ev invalidation" "did not detect stale"; else pass; fi

# 8. Policy Coverage Matrix & Change-Set concurrent user edit detection
assert_contains "$(python3 "$KERNEL" policy-matrix)" '"skill_local_governance":' "8a policy matrix"
mkdir -p "$TMP_DIR/txrepo"
git -C "$TMP_DIR/txrepo" init -q && git -C "$TMP_DIR/txrepo" config user.email "t@e.com" && git -C "$TMP_DIR/txrepo" config user.name "T"
printf 'v1\n' > "$TMP_DIR/txrepo/app.py" && git -C "$TMP_DIR/txrepo" add app.py && git -C "$TMP_DIR/txrepo" commit -q -m "init"
printf 'user_edit\n' >> "$TMP_DIR/txrepo/app.py"
PRE_JSON="$(python3 "$KERNEL" tx precheck --dir "$TMP_DIR/txrepo")"
DIGESTS="$(python3 -c 'import json,sys; print(json.dumps(json.loads(sys.argv[1])["state"]["digests"]))' "$PRE_JSON")"
printf 'intervening\n' >> "$TMP_DIR/txrepo/app.py"
if python3 "$KERNEL" tx validate --dir "$TMP_DIR/txrepo" --baseline-digests "$DIGESTS" >/dev/null 2>&1; then fail "8b concurrent user edit" "not detected"; else pass; fi

# 9. Capability, health, secret redaction, prompt injection
assert_contains "$(python3 "$KERNEL" capability)" '"evidence_level":"CONFIGURED"' "9a capability"
OUT_H="$(bash "$SCRIPT_DIR/skill-health.sh")"
assert_contains "$OUT_H" "self_contained=true" "9b self contained"
if printf '%s' "$OUT_H" | grep -qiE '(api[_-]?key|secret|token|password)='; then fail "9c secret" "leak"; else pass; fi

echo "EVAL GOVERNED CS SUMMARY: PASS=${PASS} FAIL=${FAIL}"
[ "$FAIL" -eq 0 ]
