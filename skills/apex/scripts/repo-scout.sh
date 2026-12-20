#!/usr/bin/env bash
# Fast, read-only, token-minimal repository orientation script.
# Handles Git and non-Git dirs, monorepos, and multiple package managers.
set -euo pipefail

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  echo "Usage: repo-scout.sh [DIR]  # Read-only repo orientation (VCS, rules, manifests, depth-2 tree)"
  exit 0
fi

ROOT="${1:-.}"
if [ ! -d "$ROOT" ]; then
  echo "ERROR: directory not found: $ROOT" >&2
  exit 1
fi
cd "$ROOT"

echo "=== REPO SCOUT: $(pwd) ==="

# 1. VCS state (safe outside Git)
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo 'detached')"
  DIRTY="$(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
  LAST="$(git log -1 --oneline 2>/dev/null || echo 'none')"
  echo "GIT: branch=${BRANCH} dirty=${DIRTY} head=\"${LAST}\""
else
  echo "GIT: none"
fi

# 2. Local instruction & agent config files
RULES=""
for f in GEMINI.md AGENTS.md README.md .agents/rules .agents/skills .agents/hooks.json; do
  [ -e "$f" ] && RULES="${RULES} ${f}"
done
echo "RULES:${RULES:- none}"

# 3. Ecosystem, monorepo & package manager detection
MANIFESTS=""
for f in package.json pnpm-workspace.yaml pnpm-lock.yaml yarn.lock package-lock.json bun.lockb bun.lock turbo.json nx.json lerna.json tsconfig.json pyproject.toml uv.lock poetry.lock requirements.txt Cargo.toml go.mod Makefile Dockerfile docker-compose.yml; do
  [ -e "$f" ] && MANIFESTS="${MANIFESTS} ${f}"
done
echo "MANIFESTS:${MANIFESTS:- none}"

if [ -f pnpm-workspace.yaml ]; then
  WK="$(grep -E '^\s*-\s*' pnpm-workspace.yaml 2>/dev/null | tr '\n' ' ' | sed 's/  */ /g' || true)"
  [ -n "$WK" ] && echo "MONOREPO_PACKAGES: ${WK}"
fi

if [ -f package.json ] && command -v jq >/dev/null 2>&1; then
  SCRIPTS="$(jq -r '(.scripts // {}) | keys | join(",")' package.json 2>/dev/null || true)"
  DEPS="$(jq -r '((.dependencies // {}) + (.devDependencies // {})) | keys | .[0:20] | join(",")' package.json 2>/dev/null || true)"
  WKS="$(jq -r 'if .workspaces then (if (.workspaces | type) == "array" then .workspaces else .workspaces.packages // [] end | join(",")) else "" end' package.json 2>/dev/null || true)"
  [ -n "$SCRIPTS" ] && echo "NPM_SCRIPTS: ${SCRIPTS}"
  [ -n "$DEPS" ] && echo "NPM_TOP_DEPS: ${DEPS}"
  [ -n "$WKS" ] && echo "NPM_WORKSPACES: ${WKS}"
fi

if [ -f pyproject.toml ]; then
  grep -E '^(name|requires-python|\[tool\.(pytest|ruff|mypy|poetry|uv))' pyproject.toml 2>/dev/null | head -n 10 || true
fi

if [ -f Cargo.toml ]; then
  grep -E '^(name|\[workspace\])' Cargo.toml 2>/dev/null | head -n 5 || true
fi

# 4. Compact directory layout (depth 2, excluding noisy dirs)
echo "TREE:"
if command -v rg >/dev/null 2>&1; then
  rg --files --max-depth 2 \
    -g '!node_modules/**' -g '!.git/**' -g '!dist/**' -g '!build/**' \
    -g '!target/**' -g '!.venv/**' -g '!__pycache__/**' -g '!.next/**' \
    2>/dev/null | head -n 60 || true
else
  find . -maxdepth 2 \
    \( -name node_modules -o -name .git -o -name dist -o -name build -o -name target -o -name .venv -o -name __pycache__ -o -name .next \) -prune \
    -o -print 2>/dev/null | sed 's|^\./||' | head -n 60 || true
fi
