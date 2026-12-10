# Token-Efficient Tooling & MCP Playbooks

Reference playbooks for `apex-infinity`. Load only when executing specialized discovery, MCP, browser, architecture, or profiling workflows.

## 1. Language-Agnostic Fast Discovery Templates

Use a single batched shell command or parallel `rg` calls to orient in a new repository with minimal output:

```bash
# 1. Project shape (depth 2, ignoring build/vendor dirs)
rg --files --max-depth 2 2>/dev/null || find . -maxdepth 2 -not -path '*/.*'

# 2. Git state & recent scope (compact)
git status -sb && git diff --stat
```

### Targeted Search Flags
- `rg -n -m 5 "pattern" path/` — cap per-file matches to prevent log floods.
- `rg -l "symbol"` — list matching filenames only before reading.
- `rg -c "pattern"` — count occurrences per file to gauge blast radius.
- `jq -r '.scripts | keys[]' package.json` — extract only needed keys instead of reading entire manifests.

## 2. MCP Optimization Rules

| MCP Server | Token-Efficient Usage | Avoid |
| :--- | :--- | :--- |
| **Context7** | `resolve-library-id` -> `query-docs` with a narrow `query` (e.g., `"middleware auth"`, `"useForm hook"`). | Broad library-wide queries without a focused question. |
| **Firecrawl** | `firecrawl_search` for URLs first; `firecrawl_scrape` with `onlyMainContent: true` and `formats: ["markdown"]`. | Full-site crawls (`firecrawl_crawl`) when 1-2 pages suffice. |
| **Playwright** | Use `browser_snapshot` (accessibility tree) for DOM/interaction verification; `browser_console_messages` / `browser_network_requests` for errors. | Taking full-page screenshots on every step; arbitrary sleeps. |
| **Chrome DevTools** | `list_console_messages`, `list_network_requests`, targeted `performance_start_trace` -> `performance_stop_trace` around the slow action. | Long idle traces or full heap snapshots unless diagnosing memory leaks. |

## 3. Noise-Free Test & Build Execution

Always preserve exit codes while suppressing progress bars and ANSI noise:

```bash
# Node / Vitest / Jest / Playwright
NO_COLOR=1 CI=true npm test -- --run <test-file> 2>&1 | tail -n 60; echo "EXIT=${PIPESTATUS[0]}"

# Python / Pytest
pytest -q --tb=short --no-header <test-file>

# Rust / Cargo
cargo test --quiet <test_name> -- --nocapture

# Go
go test -v -run <TestName> ./pkg/... | grep -E "FAIL|PASS|---"
```

## 4. Subagent Prompt Template (Low-Token Contract)

When invoking `invoke_subagent` (`research` or `self`):
- **Scope**: Exact directories/files or question.
- **Model**: `flash_lite` (grep/extraction), `flash` (bounded analysis/tests), `pro` (complex synthesis/debugging).
- **Output Contract**: `"Return only: (1) file:line references, (2) verified behavior/root cause, (3) blockers if any. Max 250 words. No preamble."`
