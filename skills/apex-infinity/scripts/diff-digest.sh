#!/usr/bin/env bash
# Compact, token-bounded Git diff summary for code review and verification.
set -euo pipefail

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  echo "Usage: diff-digest.sh [DIR]  # Compact git status, --stat, and @@ hunk headers"
  exit 0
fi

ROOT="${1:-.}"
cd "$ROOT"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "Not a git repository."
  exit 0
fi

echo "=== GIT STATUS ==="
git status -sb

echo "=== DIFF STAT (unstaged) ==="
git diff --stat | head -n 40

echo "=== DIFF STAT (staged) ==="
git diff --cached --stat | head -n 40

echo "=== CHANGED HUNKS (function headers) ==="
git diff -U0 | grep -E '^(diff --git|@@)' | head -n 60 || true
