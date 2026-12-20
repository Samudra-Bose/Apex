#!/usr/bin/env bash
# Transactional, deterministic installer for APEX INFINITY (skills/apex-infinity/).
# Never modifies global GEMINI.md, ASOS, hooks, or unrelated agent configurations.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILL_SRC="$REPO_ROOT/skills/apex-infinity"
VERIFY_SCRIPT="${APEX_VERIFY_SCRIPT:-$SCRIPT_DIR/verify-install.sh}"

SCOPE="global"
TARGET_BASE=""
ACTION="install"
ACTION_SET=0
DRY_RUN=0

STAGE_DIR=""
SWAP_OLD=""
DEST_DIR=""
BACKUP_DIR=""
ROLLBACK_ARMED=0

cleanup() {
  local rc=$?
  if [[ "$rc" -ne 0 && "$ROLLBACK_ARMED" -eq 1 && -n "$SWAP_OLD" && -d "$SWAP_OLD" ]]; then
    echo "Installation/replacement failed (rc=$rc); restoring previous installation to $DEST_DIR" >&2
    rm -rf "$DEST_DIR" 2>/dev/null || true
    mv "$SWAP_OLD" "$DEST_DIR" 2>/dev/null || true
  fi
  if [[ -n "$STAGE_DIR" && -d "$STAGE_DIR" ]]; then
    rm -rf "$STAGE_DIR" 2>/dev/null || true
  fi
  if [[ -n "$SWAP_OLD" && -d "$SWAP_OLD" ]]; then
    rm -rf "$SWAP_OLD" 2>/dev/null || true
  fi
  return "$rc"
}
trap cleanup EXIT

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

set_action() {
  local new_action="$1"
  if [[ "$ACTION_SET" -eq 1 ]]; then
    echo "Error: incompatible action options (--$ACTION and --$new_action cannot be combined)" >&2
    exit 2
  fi
  ACTION="$new_action"
  ACTION_SET=1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scope)
      if [[ $# -lt 2 || -z "${2:-}" || "${2:-}" == -* ]]; then
        echo "Error: --scope requires a value (global or project)" >&2
        exit 2
      fi
      SCOPE="$2"
      shift 2
      ;;
    --target)
      if [[ $# -lt 2 || -z "${2:-}" || "${2:-}" == -* ]]; then
        echo "Error: --target requires a directory path" >&2
        exit 2
      fi
      TARGET_BASE="$2"
      shift 2
      ;;
    --reinstall) set_action "reinstall"; shift ;;
    --upgrade) set_action "upgrade"; shift ;;
    --remove) set_action "remove"; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

case "$SCOPE" in
  global|project) ;;
  *)
    echo "Error: unsupported --scope '$SCOPE' (expected 'global' or 'project')" >&2
    exit 2
    ;;
esac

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

# Path & symlink hazard checks
while [[ "$TARGET_BASE" == */ && "$TARGET_BASE" != "/" ]]; do
  TARGET_BASE="${TARGET_BASE%/}"
done
if [[ -z "$TARGET_BASE" || "$TARGET_BASE" == "/" ]]; then
  echo "Error: unsafe target base '$TARGET_BASE'" >&2
  exit 2
fi
if [[ -L "$TARGET_BASE" ]]; then
  echo "Error: refusing symlink target base '$TARGET_BASE'" >&2
  exit 1
fi
_CHK_PARENT="$TARGET_BASE"
while [[ "$_CHK_PARENT" != "/" && "$_CHK_PARENT" != "." && -n "$_CHK_PARENT" ]]; do
  if [[ -L "$_CHK_PARENT" ]]; then
    echo "Error: refusing symlink ancestor '$_CHK_PARENT' in target base '$TARGET_BASE'" >&2
    exit 1
  fi
  _NEXT_PARENT="$(dirname "$_CHK_PARENT")"
  [[ "$_NEXT_PARENT" == "$_CHK_PARENT" ]] && break
  _CHK_PARENT="$_NEXT_PARENT"
done

DEST_DIR="${TARGET_BASE}/apex-infinity"
if [[ -L "$DEST_DIR" ]]; then
  echo "Error: refusing symlink destination '$DEST_DIR'" >&2
  exit 1
fi
if [[ -L "$DEST_DIR/state" ]]; then
  echo "Error: refusing symlink state directory '$DEST_DIR/state'" >&2
  exit 1
fi

TS="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="${DEST_DIR}.bak-${TS}"
if [[ -e "$BACKUP_DIR" ]]; then
  BACKUP_DIR="${DEST_DIR}.bak-${TS}-$$"
fi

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
  echo "[dry-run] Would stage copy $SKILL_SRC -> sibling temp dir (excluding runtime DBs and __pycache__)"
  [[ -e "$DEST_DIR" ]] && echo "[dry-run] Would preserve $DEST_DIR/state and back up $DEST_DIR -> $BACKUP_DIR"
  echo "[dry-run] Would verify staged installation via $VERIFY_SCRIPT before atomic swap"
  exit 0
fi

mkdir -p "$TARGET_BASE"
STAGE_DIR="$(mktemp -d "${TARGET_BASE}/.apex-infinity-stage.XXXXXX")"
STAGED_DEST="$STAGE_DIR/apex-infinity"

python3 -B - "$SKILL_SRC" "$STAGED_DEST" <<'PY'
import shutil, sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copytree(
    src,
    dst,
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.db", "*.db-wal", "*.db-shm", "*.sqlite*"),
)
PY

if [[ -L "$DEST_DIR/state" ]]; then
  echo "Error: refusing symlink state directory '$DEST_DIR/state'" >&2
  exit 1
fi
if [[ -e "$DEST_DIR" && -d "$DEST_DIR/state" ]]; then
  mkdir -p "$STAGED_DEST/state"
  cp -a "$DEST_DIR/state/." "$STAGED_DEST/state/"
fi

# Verify the staged installation BEFORE touching the active destination
bash "$VERIFY_SCRIPT" "$STAGED_DEST"

if [[ -e "$DEST_DIR" ]]; then
  cp -a "$DEST_DIR" "$BACKUP_DIR"
  echo "Backed up existing installation to $BACKUP_DIR"
  SWAP_OLD="${TARGET_BASE}/.apex-infinity-old.$$"
  rm -rf "$SWAP_OLD"
  mv "$DEST_DIR" "$SWAP_OLD"
  ROLLBACK_ARMED=1
fi

mv "$STAGED_DEST" "$DEST_DIR"
bash "$VERIFY_SCRIPT" "$DEST_DIR"
ROLLBACK_ARMED=0
if [[ -n "$SWAP_OLD" && -d "$SWAP_OLD" ]]; then
  rm -rf "$SWAP_OLD"
  SWAP_OLD=""
fi

echo "APEX INFINITY installed and verified at $DEST_DIR"
