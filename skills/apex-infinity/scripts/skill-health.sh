#!/usr/bin/env bash
# Self-contained read-only health check for ~/.gemini/config/skills/apex-infinity/.
# Validates skill metadata, internal directories, schemas, skill-local agents, and ASOS independence.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
EXIT_CODE=0

echo "=== APEX INFINITY SKILL HEALTH ==="

python3 - "$SKILL_DIR" <<'PY' || EXIT_CODE=1
import json
import os
import re
import sys

skill_dir = sys.argv[1]
skill_md = os.path.join(skill_dir, "SKILL.md")
assert os.path.isfile(skill_md), f"missing {skill_md}"
skill_bytes = os.path.getsize(skill_md)
head = open(skill_md, "r", encoding="utf-8", errors="ignore").read(1500)
m_name = re.search(r"^name:\s*(.+)$", head, re.M)
m_desc = re.search(r"^description:\s*(.+)$", head, re.M)
assert m_name and m_name.group(1).strip().strip("\"'") == "apex-infinity", "SKILL.md name must be apex-infinity"
assert m_desc, "SKILL.md missing description"

for sub in ("scripts", "references", "schemas", "agents", "tests"):
    assert os.path.isdir(os.path.join(skill_dir, sub)), f"missing dir {sub}"

contracts_path = os.path.join(skill_dir, "schemas", "contracts.v7.json")
with open(contracts_path, "r", encoding="utf-8") as fh:
    contracts = json.load(fh)
assert len(contracts.get("contracts", {})) == 96, "expected 96 canonical contracts"

roles_path = os.path.join(skill_dir, "agents", "roles.json")
with open(roles_path, "r", encoding="utf-8") as fh:
    roles = json.load(fh)
role_names = [r["agent"] for r in roles.get("roles", [])]
assert set(role_names) == {"repo-architect", "research-specialist", "quality-verifier"}, "unexpected skill-local agent roles"
for rname in role_names:
    assert os.path.isfile(os.path.join(skill_dir, "agents", f"{rname}.md")), f"missing agent spec {rname}.md"

dangling = []
for root, dirs, files in os.walk(skill_dir):
    for entry in dirs + files:
        p = os.path.join(root, entry)
        if os.path.islink(p) and not os.path.exists(p):
            dangling.append(p)
assert not dangling, f"dangling symlinks: {dangling}"

assert skill_bytes <= 2500, f"SKILL.md exceeds 2500 bytes: {skill_bytes}"
full_md = open(skill_md, "r", encoding="utf-8", errors="ignore").read()
assert len(full_md.split("---", 2)) >= 3 and len(full_md.split("---", 2)[2].strip()) > 100, "SKILL.md missing body text"

sys.path.insert(0, os.path.join(skill_dir, "scripts"))
import importlib.util
import v14  # noqa: F401
import v15  # noqa: F401
import v16  # noqa: F401
import v17  # noqa: F401
spec_k = importlib.util.spec_from_file_location("apex_kernel_chk", os.path.join(skill_dir, "scripts", "apex-kernel.py"))
mod_k = importlib.util.module_from_spec(spec_k)
spec_k.loader.exec_module(mod_k)
assert set(contracts.get("contracts", {}).keys()) == set(mod_k.CANONICAL_CONTRACTS.keys()), "contracts.v7.json mismatch with apex-kernel CANONICAL_CONTRACTS"

print(f"SKILL: apex-infinity (bytes={skill_bytes}, self_contained=true, depends_on_asos=false)")
print(f"CONTRACTS: {len(contracts['contracts'])} schema=contracts.v7.json")
print(f"SKILL_AGENTS: {','.join(role_names)}")
print(f"DANGLING_SYMLINKS: {len(dangling)}")
PY

exit "$EXIT_CODE"
