#!/usr/bin/env bash
# Unified repository test runner for APEX INFINITY.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILL_DIR="$REPO_ROOT/skills/apex-infinity"

echo "=== 1. PYTHON COMPILE & SKILL HEALTH ==="
python3 -B -m compileall -q "$SKILL_DIR/scripts"
bash "$SKILL_DIR/scripts/skill-health.sh"
bash "$REPO_ROOT/scripts/verify-install.sh" "$SKILL_DIR"

echo "=== 2. CLEAN INSTALLER LIFECYCLE SMOKE TEST (/tmp) ==="
TMP_INST="$(mktemp -d)"
trap 'rm -rf "$TMP_INST"' EXIT
bash "$REPO_ROOT/scripts/install-apex.sh" --target "$TMP_INST/skills"
bash "$REPO_ROOT/scripts/install-apex.sh" --target "$TMP_INST/skills" --upgrade
bash "$REPO_ROOT/scripts/install-apex.sh" --target "$TMP_INST/skills" --remove

echo "=== 3. FULL EVALUATION LAB (290 SUITES + 195 PRESERVED) ==="
bash "$SKILL_DIR/tests/eval-lab.sh"
