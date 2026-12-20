#!/usr/bin/env bash
# Installation verifier for an installed APEX INFINITY skill directory.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_DIR="${1:-}"

if [[ -z "$TARGET_DIR" ]]; then
  if [[ -d "${HOME}/.gemini/config/skills/apex-infinity" ]]; then
    TARGET_DIR="${HOME}/.gemini/config/skills/apex-infinity"
  elif [[ -d "${HOME}/.agents/skills/apex-infinity" ]]; then
    TARGET_DIR="${HOME}/.agents/skills/apex-infinity"
  else
    TARGET_DIR="$REPO_ROOT/skills/apex-infinity"
  fi
fi

if [[ -L "$TARGET_DIR" ]]; then
  echo "FAIL: refusing symlink target directory: $TARGET_DIR" >&2
  exit 1
fi
if [[ ! -d "$TARGET_DIR" ]]; then
  echo "FAIL: target directory does not exist: $TARGET_DIR" >&2
  exit 1
fi

for req in "SKILL.md" "scripts/apex.py" "scripts/omega/apex_facade.py" "scripts/omega/coordinator.py" "scripts/cli_lazy.py" "scripts/apex_ast_audit.py" "scripts/apex_bench_profile.py" "scripts/diff-digest.sh" "scripts/repo-scout.sh" "scripts/apex-kernel.py" "scripts/apex-cetie.py" "scripts/apex-learn.py" "scripts/apex-eval.py" "scripts/apex_common.py" "scripts/skill-health.sh" "schemas/contracts.v7.json" "agents/roles.json"; do
  if [[ ! -f "$TARGET_DIR/$req" ]]; then
    echo "FAIL: missing required file $TARGET_DIR/$req" >&2
    exit 1
  fi
done

python3 -B - "$TARGET_DIR/scripts" <<'PY'
import ast, pathlib, sys
scripts_root = pathlib.Path(sys.argv[1])
for py_file in sorted(scripts_root.rglob("*.py")):
    src = py_file.read_text(encoding="utf-8")
    ast.parse(src, filename=str(py_file))
PY
bash "$TARGET_DIR/scripts/skill-health.sh"
python3 -B "$TARGET_DIR/scripts/apex.py" -c health >/dev/null
python3 -B "$TARGET_DIR/scripts/omega/coordinator.py" -c registry >/dev/null
python3 -B "$TARGET_DIR/scripts/apex-kernel.py" -c schema-check --list >/dev/null
python3 -B "$TARGET_DIR/scripts/apex-cetie.py" -c preflight --complexity simple --risk R0 >/dev/null
python3 -B "$TARGET_DIR/scripts/apex-eval.py" bench v17-vs-v18 >/dev/null

echo "VERIFY_INSTALL_OK: $TARGET_DIR"
