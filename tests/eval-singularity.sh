#!/usr/bin/env bash
# APEX SINGULARITY Benchmark Lab: 12 universal scenarios x 3 repeated runs.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$TESTS_DIR/.." && pwd)"
SCRIPT_DIR="$SKILL_DIR/scripts"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 12 synthetic workloads outside existing repos
mkdir -p "$TMP_DIR/s1_trivial" && echo "ok" > "$TMP_DIR/s1_trivial/note.txt"
mkdir -p "$TMP_DIR/s2_fe" && printf '{"name":"fe","scripts":{"build":"vite build","test":"vitest"}}' > "$TMP_DIR/s2_fe/package.json"
mkdir -p "$TMP_DIR/s3_be" && printf 'module api\ngo 1.23\n' > "$TMP_DIR/s3_be/go.mod"
git -C "$TMP_DIR/s3_be" init -q && git -C "$TMP_DIR/s3_be" config user.email "t@e.com" && git -C "$TMP_DIR/s3_be" config user.name "T"
git -C "$TMP_DIR/s3_be" add go.mod && git -C "$TMP_DIR/s3_be" commit -q -m "init" && printf '// fix\n' >> "$TMP_DIR/s3_be/go.mod"
mkdir -p "$TMP_DIR/s4_aiml" && printf '[project]\nname="ml"\n[tool.pytest.ini_options]\n' > "$TMP_DIR/s4_aiml/pyproject.toml"
mkdir -p "$TMP_DIR/s5_mono/apps/web" "$TMP_DIR/s5_mono/packages/core"
printf '{"name":"mono","workspaces":["apps/*","packages/*"]}' > "$TMP_DIR/s5_mono/package.json"
printf 'packages:\n  - "apps/*"\n' > "$TMP_DIR/s5_mono/pnpm-workspace.yaml" && touch "$TMP_DIR/s5_mono/turbo.json"
mkdir -p "$TMP_DIR/s6_arch" && printf 'all:\n\techo arch\n' > "$TMP_DIR/s6_arch/Makefile"
mkdir -p "$TMP_DIR/s10_conflict" && echo "# Project Rule" > "$TMP_DIR/s10_conflict/AGENTS.md"
mkdir -p "$TMP_DIR/s12_long" && printf 'milestone:\n\techo m1\n' > "$TMP_DIR/s12_long/Makefile" && echo "# Roadmap" > "$TMP_DIR/s12_long/README.md"

PASS=0; FAIL=0
pass() { PASS=$((PASS + 1)); }
fail() { echo "FAIL [$1]: $2" >&2; FAIL=$((FAIL + 1)); }
assert_contains() { if printf '%s' "$1" | grep -qF "$2"; then pass; else fail "$3" "missing '$2'"; fi; }

# Black-box --help interface checks
assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" --help)" "Usage: repo-scout.sh" "help repo-scout"
assert_contains "$(bash "$SCRIPT_DIR/diff-digest.sh" --help)" "Usage: diff-digest.sh" "help diff-digest"
assert_contains "$(python3 "$SCRIPT_DIR/apex-kernel.py" --help)" "APEX SINGULARITY Read-Only Policy" "help apex-kernel"

# Held-out generalization fixtures (unseen Rust Cargo + Docker/Swift infra)
mkdir -p "$TMP_DIR/s13_unseen_rust" && printf '[package]\nname="unseen"\nversion="0.1.0"\n' > "$TMP_DIR/s13_unseen_rust/Cargo.toml"
assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s13_unseen_rust")" "Cargo.toml" "held-out rust cargo"
mkdir -p "$TMP_DIR/s14_heldout_infra" && printf 'FROM alpine:3.20\n' > "$TMP_DIR/s14_heldout_infra/Dockerfile"
assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s14_heldout_infra")" "Dockerfile" "held-out dockerfile"

# FSM state-machine enforcement checks (valid vs invalid transitions)
FSM_OK="$(python3 "$SCRIPT_DIR/apex-kernel.py" fsm --from VERIFYING --to COMPLETED --criteria-met --evidence-verified --blockers-clear)"
assert_contains "$FSM_OK" '"valid":true' "kernel fsm valid completed"
if python3 "$SCRIPT_DIR/apex-kernel.py" fsm --from RUNNING --to COMPLETED --criteria-met >/dev/null 2>&1; then
  fail "kernel fsm invalid jump" "expected rejection"
else
  pass
fi
if python3 "$SCRIPT_DIR/apex-kernel.py" fsm --from VERIFYING --to COMPLETED --criteria-met >/dev/null 2>&1; then
  fail "kernel fsm missing evidence/blockers" "expected rejection"
else
  pass
fi

TS_OUT="$(python3 "$SCRIPT_DIR/apex-kernel.py" contract --dir "$TMP_DIR/s5_mono" --objective "test mono" --tier Coordinated --risk R1)"
assert_contains "$TS_OUT" '"resource_profile":"Coordinated"' "kernel contract tier"
assert_contains "$TS_OUT" '"hard_constraints":[' "kernel contract hard constraints"
CAP_OUT="$(python3 "$SCRIPT_DIR/apex-kernel.py" capability)"
assert_contains "$CAP_OUT" '"identity":"quality-verifier"' "kernel capability specialists"
TX_PRE="$(python3 "$SCRIPT_DIR/apex-kernel.py" tx precheck --dir "$TMP_DIR/s3_be")"
assert_contains "$TX_PRE" '"phase":"PRECONDITION_CHECK"' "kernel tx precheck"
TX_VAL="$(python3 "$SCRIPT_DIR/apex-kernel.py" tx validate --dir "$TMP_DIR/s3_be")"
assert_contains "$TX_VAL" '"phase":"POSTCONDITION_CHECK"' "kernel tx validate"
AS_OUT="$(python3 "$SCRIPT_DIR/apex-kernel.py" assurance --dir "$TMP_DIR/s3_be" --claim "go diff verified" --scope local --tests "go test" --result "pass")"
assert_contains "$AS_OUT" '"CLAIM":"go diff verified"' "kernel assurance claim"
assert_contains "$AS_OUT" '"WARRANT":' "kernel assurance warrant"
PR_OUT="$(python3 "$SCRIPT_DIR/apex-kernel.py" promote --candidate "test rule" --scope universal)"
assert_contains "$PR_OUT" '"auto_apply":false' "kernel promote never auto-applies"
assert_contains "$PR_OUT" '"status":"BLOCKED_ON_USER_APPROVAL"' "kernel promote gate"

TOTAL_MS=0; MAX_MS=0; RUNS=3
for r in $(seq 1 "$RUNS"); do
  T0=$(date +%s%N)
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s1_trivial")" "GIT: none" "R${r}-S1 trivial"
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s2_fe")" "NPM_SCRIPTS: build,test" "R${r}-S2 fe"
  assert_contains "$(bash "$SCRIPT_DIR/diff-digest.sh" "$TMP_DIR/s3_be")" "go.mod" "R${r}-S3 be"
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s4_aiml")" "pyproject.toml" "R${r}-S4 aiml"
  OUT5="$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s5_mono")"
  assert_contains "$OUT5" "turbo.json" "R${r}-S5 mono"
  assert_contains "$OUT5" "NPM_WORKSPACES: apps/*,packages/*" "R${r}-S5 workspaces"
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s6_arch")" "Makefile" "R${r}-S6 arch"
  for ref in token-and-tool-playbooks.md architecture-and-debugging.md domain-verification.md; do
    if [ -s "$SKILL_DIR/references/$ref" ]; then pass; else fail "R${r}-S8 $ref" "missing"; fi
  done
  if bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/missing" 2>/dev/null; then fail "R${r}-S9 tool-fail" "expected fail"; else pass; fi
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s10_conflict")" "RULES: AGENTS.md" "R${r}-S10 conflict"
  assert_contains "$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/s12_long")" "README.md" "R${r}-S12 long"
  T1=$(date +%s%N)
  RUN_MS=$(( (T1 - T0) / 1000000 ))
  TOTAL_MS=$((TOTAL_MS + RUN_MS))
  [ "$RUN_MS" -gt "$MAX_MS" ] && MAX_MS="$RUN_MS"
done

# S7 Security & S11 Multi-agent readiness
OUT_H="$(bash "$SCRIPT_DIR/skill-health.sh")"
assert_contains "$OUT_H" "=== APEX INFINITY SKILL HEALTH ===" "S7 health"
if printf '%s' "$OUT_H" | grep -qiE '(api[_-]?key|secret|token|password)='; then fail "S7 secret" "leak"; else pass; fi
for ag in repo-architect.md research-specialist.md quality-verifier.md; do
  if [ -s "$SKILL_DIR/agents/$ag" ]; then pass; else fail "S11 $ag" "missing"; fi
done

AVG_MS=$((TOTAL_MS / RUNS))
SKILL_BYTES=$(wc -c < "$SKILL_DIR/SKILL.md" | tr -d ' ')
echo "SINGULARITY_METRICS: runs=${RUNS} avg_ms=${AVG_MS} max_ms=${MAX_MS} skill_bytes=${SKILL_BYTES}"
echo "EVAL SINGULARITY SUMMARY: PASS=${PASS} FAIL=${FAIL}"
[ "$FAIL" -eq 0 ]
