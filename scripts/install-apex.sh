#!/usr/bin/env bash
# Safe, deterministic installer for APEX INFINITY (skills/apex-infinity/).
# Never modifies global GEMINI.md, ASOS, hooks, or unrelated agent configurations.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILL_SRC="$REPO_ROOT/skills/apex-infinity"
VERIFY_SCRIPT="$SCRIPT_DIR/verify-install.sh"

SCOPE="global"
TARGET_BASE=""
ACTION="install"
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: scripts/install-apex.sh [options]

Options:
  --scope <global|project>   Install scope (default: global)
  --target <skills_dir>      Explicit skills parent directory override
  --reinstall                Reinstall over existing apex-infinity (creates backup first)
  --upgrade                  Upgrade existing apex-infinity (creates backup first)
  --remove                   Remove installed apex-infinity (creates backup first)
  --dry-run                  Print planned actions without writing files
  -h, --help                 Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scope) SCOPE="$2"; shift 2 ;;
    --target) TARGET_BASE="$2"; shift 2 ;;
    --reinstall) ACTION="reinstall"; shift ;;
    --upgrade) ACTION="upgrade"; shift ;;
    --remove) ACTION="remove"; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [[ ! -f "$SKILL_SRC/SKILL.md" ]]; then
  echo "Error: skill source missing at $SKILL_SRC" >&2
  exit 1
fi

if [[ -z "$TARGET_BASE" ]]; then
  if [[ "$SCOPE" == "project" ]]; then
    if [[ -d ".gemini/config/skills" ]]; then
      TARGET_BASE=".gemini/config/skills"
    else
      TARGET_BASE=".agents/skills"
    fi
  else
    if [[ -d "${HOME}/.gemini/config/skills" ]]; then
      TARGET_BASE="${HOME}/.gemini/config/skills"
    else
      TARGET_BASE="${HOME}/.agents/skills"
    fi
  fi
fi

DEST_DIR="${TARGET_BASE%/}/apex-infinity"
TS="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="${DEST_DIR}.bak-${TS}"

echo "APEX INFINITY Installer"
echo "  Source: $SKILL_SRC"
echo "  Target: $DEST_DIR"
echo "  Action: $ACTION (scope=$SCOPE, dry_run=$DRY_RUN)"

if [[ "$ACTION" == "remove" ]]; then
  if [[ ! -e "$DEST_DIR" ]]; then
    echo "Nothing to remove at $DEST_DIR"
    exit 0
  fi
  if [[ ! -f "$DEST_DIR/SKILL.md" ]] || ! grep -q "name: apex-infinity" "$DEST_DIR/SKILL.md"; then
    echo "Refusing to remove $DEST_DIR: does not look like an apex-infinity skill directory" >&2
    exit 1
  fi
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] Would back up $DEST_DIR to $BACKUP_DIR and remove $DEST_DIR"
    exit 0
  fi
  cp -a "$DEST_DIR" "$BACKUP_DIR"
  rm -rf "$DEST_DIR"
  echo "Removed $DEST_DIR (backup preserved at $BACKUP_DIR)"
  exit 0
fi

if [[ -e "$DEST_DIR" ]]; then
  if [[ ! -f "$DEST_DIR/SKILL.md" ]] || ! grep -q "name: apex-infinity" "$DEST_DIR/SKILL.md"; then
    echo "Refusing to overwrite $DEST_DIR: existing directory is not apex-infinity" >&2
    exit 1
  fi
  if [[ "$ACTION" == "install" ]]; then
    echo "Existing apex-infinity detected at $DEST_DIR. Use --reinstall or --upgrade (a backup will be created)." >&2
    exit 1
  fi
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] Would ensure $TARGET_BASE exists"
  [[ -e "$DEST_DIR" ]] && echo "[dry-run] Would back up $DEST_DIR -> $BACKUP_DIR"
  echo "[dry-run] Would copy $SKILL_SRC -> $DEST_DIR (excluding runtime DBs and __pycache__)"
  echo "[dry-run] Would run $VERIFY_SCRIPT $DEST_DIR"
  exit 0
fi

mkdir -p "$TARGET_BASE"
if [[ -e "$DEST_DIR" ]]; then
  cp -a "$DEST_DIR" "$BACKUP_DIR"
  echo "Backed up existing installation to $BACKUP_DIR"
  # Preserve user state/*.db* across upgrade/reinstall if present
  TMP_STATE=""
  if [[ -d "$DEST_DIR/state" ]]; then
    TMP_STATE="$(mktemp -d)"
    cp -a "$DEST_DIR/state" "$TMP_STATE/state"
  fi
  rm -rf "$DEST_DIR"
fi

python3 - "$SKILL_SRC" "$DEST_DIR" <<'PY'
import shutil, sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copytree(
    src,
    dst,
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", "*.db-wal", "*.db-shm", "*.sqlite*"),
)
PY

if [[ -n "${TMP_STATE:-}" && -d "$TMP_STATE/state" ]]; then
  cp -a "$TMP_STATE/state/." "$DEST_DIR/state/"
  rm -rf "$TMP_STATE"
fi

bash "$VERIFY_SCRIPT" "$DEST_DIR"
echo "APEX INFINITY installed and verified at $DEST_DIR"
