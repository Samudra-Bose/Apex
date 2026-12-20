#!/usr/bin/env bash
# Unified repository test runner for APEX INFINITY.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SKILL_DIR="$REPO_ROOT/skills/apex-infinity"
INSTALLER="$REPO_ROOT/scripts/install-apex.sh"

echo "=== 1. PYTHON COMPILE & SKILL HEALTH ==="
bash "$REPO_ROOT/scripts/verify-install.sh" "$SKILL_DIR"

echo "=== 2. TRANSACTIONAL INSTALLER & STATE LIFECYCLE TESTS (/tmp) ==="
TMP_INST="$(mktemp -d)"
TMP_PROJ="$(mktemp -d)"
trap 'rm -rf "$TMP_INST" "$TMP_PROJ"' EXIT

# 2a. Argument & hazard validation (must fail closed with non-zero)
! bash "$INSTALLER" --scope bogus --target "$TMP_INST/skills" >/dev/null 2>&1
! bash "$INSTALLER" --scope >/dev/null 2>&1
! bash "$INSTALLER" --target >/dev/null 2>&1
! bash "$INSTALLER" --upgrade --remove --target "$TMP_INST/skills" >/dev/null 2>&1

# 2b. Unrelated existing directory & symlink hazard refusal
mkdir -p "$TMP_INST/unrelated/apex-infinity"
echo "unrelated" > "$TMP_INST/unrelated/apex-infinity/README.md"
! bash "$INSTALLER" --upgrade --target "$TMP_INST/unrelated" >/dev/null 2>&1
ln -s "$TMP_INST/unrelated" "$TMP_INST/symlink_base"
! bash "$INSTALLER" --target "$TMP_INST/symlink_base" >/dev/null 2>&1
mkdir -p "$TMP_INST/sym_dest_parent"
ln -s "$TMP_INST/unrelated/apex-infinity" "$TMP_INST/sym_dest_parent/apex-infinity"
! bash "$INSTALLER" --upgrade --target "$TMP_INST/sym_dest_parent" >/dev/null 2>&1
! bash "$REPO_ROOT/scripts/verify-install.sh" "$TMP_INST/sym_dest_parent/apex-infinity" >/dev/null 2>&1
mkdir -p "$TMP_INST/sym_state_parent/apex-infinity" "$TMP_INST/ext_state"
printf -- '---\nname: apex-infinity\n---\n' > "$TMP_INST/sym_state_parent/apex-infinity/SKILL.md"
ln -s "$TMP_INST/ext_state" "$TMP_INST/sym_state_parent/apex-infinity/state"
! bash "$INSTALLER" --upgrade --target "$TMP_INST/sym_state_parent" >/dev/null 2>&1

# 2c. Fresh install + refuse plain install over existing
bash "$INSTALLER" --target "$TMP_INST/skills"
! bash "$INSTALLER" --target "$TMP_INST/skills" >/dev/null 2>&1

# 2d. External-CWD invocation from unrelated directory
(
  cd "$TMP_PROJ"
  INSTALLED="$TMP_INST/skills/apex-infinity"
  python3 -B "$INSTALLED/scripts/apex-cetie.py" -c preflight --cwd . --complexity simple --risk R0 >/dev/null
  python3 -B "$INSTALLED/scripts/apex-kernel.py" -c schema-check --list >/dev/null
  python3 -B "$INSTALLED/scripts/apex-eval.py" bench v17-vs-v18 >/dev/null
)

# 2e. State preservation across upgrade & reinstall
INSTALLED="$TMP_INST/skills/apex-infinity"
LEARN_DB="$INSTALLED/state/learning/learning.db"
python3 -B "$INSTALLED/scripts/apex-learn.py" --db "$LEARN_DB" experience record \
  --spec '{"exp_id":"exp_portability_upgrade_01","objective_category":"procedural","source_domain":"installer","task_type":"installer_upgrade","outcome":"success","reasoning_method":"stage_verify_swap","verification_status":"verified","evidence_provenance":"isolated_test","summary":"Synthetic experience recorded before upgrade"}' >/dev/null

# Simulated pre-swap verification failure during upgrade must leave original install & state untouched
FAIL_VERIFY="$TMP_INST/fail-verify.sh"
printf '#!/usr/bin/env bash\nexit 42\n' > "$FAIL_VERIFY"
chmod +x "$FAIL_VERIFY"
! APEX_VERIFY_SCRIPT="$FAIL_VERIFY" bash "$INSTALLER" --target "$TMP_INST/skills" --upgrade >/dev/null 2>&1
test -f "$LEARN_DB"
python3 -B "$INSTALLED/scripts/apex-learn.py" --db "$LEARN_DB" experience query --category "procedural" | grep -q "exp_portability_upgrade_01"

# Simulated post-swap verification failure must trigger rollback and restore original install & state
POST_FAIL_VERIFY="$TMP_INST/post-fail-verify.sh"
cat > "$POST_FAIL_VERIFY" <<'EOF'
#!/usr/bin/env bash
if [[ "$1" == *".apex-infinity-stage."* ]]; then
  exit 0
fi
exit 43
EOF
chmod +x "$POST_FAIL_VERIFY"
! APEX_VERIFY_SCRIPT="$POST_FAIL_VERIFY" bash "$INSTALLER" --target "$TMP_INST/skills" --upgrade >/dev/null 2>&1
test -f "$LEARN_DB"
python3 -B "$INSTALLED/scripts/apex-learn.py" --db "$LEARN_DB" experience query --category "procedural" | grep -q "exp_portability_upgrade_01"

# Real upgrade & reinstall must preserve experience & create backups
bash "$INSTALLER" --target "$TMP_INST/skills" --upgrade
python3 -B "$INSTALLED/scripts/apex-learn.py" --db "$LEARN_DB" experience query --category "procedural" | grep -q "exp_portability_upgrade_01"
bash "$INSTALLER" --target "$TMP_INST/skills" --reinstall
python3 -B "$INSTALLED/scripts/apex-learn.py" --db "$LEARN_DB" experience query --category "procedural" | grep -q "exp_portability_upgrade_01"

# Remove must create backup
bash "$INSTALLER" --target "$TMP_INST/skills" --remove
ls -d "$TMP_INST/skills/apex-infinity.bak-"* >/dev/null
echo "INSTALLER_AND_STATE_TESTS_OK=1"

echo "=== 2b. SECURITY & PRIVACY SCANNER FIXTURE TESTS ==="
python3 -B "$REPO_ROOT/scripts/security-scan.py" "$REPO_ROOT"
python3 -B - "$REPO_ROOT/scripts/security-scan.py" <<'PY'
import importlib.util, os, subprocess, sys, tempfile
from pathlib import Path

scanner_path = sys.argv[1]
exts = [".py", ".sh", ".md", ".json", ".yml", ".yaml", ".toml", ".cff", ".txt", ".ini", ".svg"]
with tempfile.TemporaryDirectory() as td:
    bad_home = "/" + "home/" + "realuser/secret"
    bad_mac = "/" + "Users/" + "realdev/repo"
    bad_tok = "ghp_" + "9999999999abcdefghijklmnop"
    # 1. Verify every supported text extension catches a private path violation
    for ext in exts:
        sub = Path(td) / f"case_{ext.lstrip('.')}"
        sub.mkdir()
        (sub / f"sample{ext}").write_text(f"path={bad_home}\n", encoding="utf-8")
        rc = subprocess.run([sys.executable, "-B", scanner_path, str(sub)], capture_output=True, text=True)
        assert rc.returncode == 1, f"Scanner missed violation in {ext}"
    # 2. Verify hidden .github workflow files, DB/WAL/SHM, backup dirs, and secrets are caught
    hid = Path(td) / "hidden_case"
    (hid / ".github" / "workflows").mkdir(parents=True)
    (hid / ".github" / "workflows" / "ci.yml").write_text(f"run: {bad_mac}\n", encoding="utf-8")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(hid)], capture_output=True).returncode == 1
    for artifact in ["x.db", "x.db-wal", "x.db-shm"]:
        art_dir = Path(td) / f"art_{artifact}"
        art_dir.mkdir()
        (art_dir / artifact).write_bytes(b"sqlite")
        assert subprocess.run([sys.executable, "-B", scanner_path, str(art_dir)], capture_output=True).returncode == 1
    bak_dir = Path(td) / "bak_case" / "apex-infinity.bak-20261210"
    bak_dir.mkdir(parents=True)
    assert subprocess.run([sys.executable, "-B", scanner_path, str(bak_dir.parent)], capture_output=True).returncode == 1
    sec_dir = Path(td) / "sec_case"
    sec_dir.mkdir()
    (sec_dir / "cfg.toml").write_text(f'token = "{bad_tok}"\n', encoding="utf-8")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(sec_dir)], capture_output=True).returncode == 1
    # 3. Verify EOL /home/<user>, forbidden secret files, extensionless scripts, and symlinks are caught
    eol_dir = Path(td) / "eol_case"
    eol_dir.mkdir()
    (eol_dir / "eol.py").write_text(f'p = "{ "/" + "home/realuser" }"\n', encoding="utf-8")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(eol_dir)], capture_output=True).returncode == 1
    for fn in [".env", ".env.local", "cert.pem", "priv.key", "id_ed25519", "id_rsa", "store.p12"]:
        fd = Path(td) / f"forb_{fn}"
        fd.mkdir()
        (fd / fn).write_text("dummy\n", encoding="utf-8")
        assert subprocess.run([sys.executable, "-B", scanner_path, str(fd)], capture_output=True).returncode == 1, fn
    extless_dir = Path(td) / "extless_case"
    extless_dir.mkdir()
    (extless_dir / "run_helper").write_text(f"#!/bin/sh\necho {bad_home}\n", encoding="utf-8")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(extless_dir)], capture_output=True).returncode == 1
    sym_dir = Path(td) / "sym_case"
    sym_dir.mkdir()
    (sym_dir / "escape.py").symlink_to(Path(td) / "nonexistent_target")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(sym_dir)], capture_output=True).returncode == 1
    # 4. Verify binary files with NUL bytes are skipped safely
    bin_dir = Path(td) / "bin_case"
    bin_dir.mkdir()
    (bin_dir / "blob.txt").write_bytes(b"\x00\x01" + bad_home.encode("utf-8") + b"\x00")
    assert subprocess.run([sys.executable, "-B", scanner_path, str(bin_dir)], capture_output=True).returncode == 0
print("SECURITY_SCANNER_FIXTURES_OK=1")
PY

echo "=== 3. FULL EVALUATION LAB (290 SUITES + 195 PRESERVED) ==="
if [[ "${1:-}" == "--quick" ]]; then
  echo "(skipped eval-lab.sh due to --quick)"
  exit 0
fi
bash "$SKILL_DIR/tests/eval-lab.sh"
