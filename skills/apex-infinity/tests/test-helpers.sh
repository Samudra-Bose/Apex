#!/usr/bin/env bash
# Regression tests for global-tooling-orchestrator helper scripts using isolated /tmp fixtures.
set -euo pipefail

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$(cd "$TESTS_DIR/../scripts" && pwd)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

PASS=0
FAIL=0

assert_contains() {
  local haystack="$1" needle="$2" label="$3"
  if printf '%s' "$haystack" | grep -qF "$needle"; then
    PASS=$((PASS + 1))
  else
    echo "FAIL [$label]: expected '$needle'" >&2
    FAIL=$((FAIL + 1))
  fi
}

# Fixture 1: Non-git directory
mkdir -p "$TMP_DIR/non-git/src"
touch "$TMP_DIR/non-git/README.md" "$TMP_DIR/non-git/src/app.py"
OUT1="$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/non-git")"
assert_contains "$OUT1" "GIT: none" "non-git vcs check"
assert_contains "$OUT1" "RULES: README.md" "non-git rules check"

OUT_DIFF_NONGIT="$(bash "$SCRIPT_DIR/diff-digest.sh" "$TMP_DIR/non-git")"
assert_contains "$OUT_DIFF_NONGIT" "Not a git repository." "non-git diff-digest"

# Fixture 2: Node/pnpm monorepo
mkdir -p "$TMP_DIR/monorepo/apps/web"
cat > "$TMP_DIR/monorepo/package.json" <<'JSON'
{"name":"mono","scripts":{"test":"vitest","build":"turbo build"},"dependencies":{"react":"19.0.0"}}
JSON
printf 'packages:\n  - "apps/*"\n' > "$TMP_DIR/monorepo/pnpm-workspace.yaml"
OUT2="$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/monorepo")"
assert_contains "$OUT2" "NPM_SCRIPTS: build,test" "monorepo scripts"
assert_contains "$OUT2" "MONOREPO_PACKAGES:" "monorepo workspace"

# Fixture 3: Python pyproject.toml
mkdir -p "$TMP_DIR/pyproj"
printf '[project]\nname = "demo"\n[tool.pytest.ini_options]\n' > "$TMP_DIR/pyproj/pyproject.toml"
OUT3="$(bash "$SCRIPT_DIR/repo-scout.sh" "$TMP_DIR/pyproj")"
assert_contains "$OUT3" "pyproject.toml" "python manifest"
assert_contains "$OUT3" "[tool.pytest" "python pytest tool"

# Fixture 4: Git repo with staged + unstaged diff
mkdir -p "$TMP_DIR/gitrepo"
git -C "$TMP_DIR/gitrepo" init -q
git -C "$TMP_DIR/gitrepo" config user.email "test@example.com"
git -C "$TMP_DIR/gitrepo" config user.name "Test"
printf 'line1\n' > "$TMP_DIR/gitrepo/a.txt"
git -C "$TMP_DIR/gitrepo" add a.txt
git -C "$TMP_DIR/gitrepo" commit -q -m "init"
printf 'line2\n' >> "$TMP_DIR/gitrepo/a.txt"
OUT4="$(bash "$SCRIPT_DIR/diff-digest.sh" "$TMP_DIR/gitrepo")"
assert_contains "$OUT4" "a.txt" "git diff-digest"

# Fixture 5: Skill health check runs cleanly
OUT5="$(bash "$SCRIPT_DIR/skill-health.sh")"
assert_contains "$OUT5" "=== APEX INFINITY SKILL HEALTH ===" "health header"

echo "TEST SUMMARY: PASS=${PASS} FAIL=${FAIL}"
[ "$FAIL" -eq 0 ]
