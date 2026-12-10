#!/usr/bin/env python3
"""Deterministic repository security, privacy, and artifact hygiene scanner."""
from __future__ import annotations

import argparse
import os
import re
import sys

TEXT_EXTENSIONS = {
    ".py", ".sh", ".md", ".json", ".yml", ".yaml",
    ".toml", ".cff", ".txt", ".ini", ".svg",
}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv"}

HOME_PATH_RE = re.compile(
    r"/(?:home|Users)/(?!user/|example_user/|alice/|bob/)[A-Za-z0-9._-]+/"
)
SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("openai_like_key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9]{24,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC |DSA )?PRIVATE KEY-----")),
]
SYNTHETIC_TEST_TOKEN_RE = re.compile(
    r"(?:ghp_1234567890[A-Za-z0-9]*|github_pat_1234567890[A-Za-z0-9_]*|sk-supersecretvalue[A-Za-z0-9]*)"
)
DB_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".sqlite-wal", ".sqlite-shm")


def is_binary_chunk(data: bytes) -> bool:
    return b"\x00" in data[:4096]


def scan_repo(root: str) -> list[str]:
    findings: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        for d in list(dirnames):
            if d in SKIP_DIRS:
                dirnames.remove(d)
                continue
            if ".bak-" in d:
                rel_d = os.path.relpath(os.path.join(dirpath, d), root)
                findings.append(f"backup_dir:{rel_d}")
        for fn in filenames:
            fp = os.path.join(dirpath, fn)
            rel = os.path.relpath(fp, root)
            if fn.endswith(DB_SUFFIXES):
                findings.append(f"db_or_wal_file:{rel}")
                continue
            _, ext = os.path.splitext(fn)
            if ext.lower() not in TEXT_EXTENSIONS:
                continue
            try:
                with open(fp, "rb") as fb:
                    raw = fb.read()
            except OSError as exc:
                findings.append(f"read_error:{rel}:{exc}")
                continue
            if is_binary_chunk(raw):
                continue
            text = raw.decode("utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                if HOME_PATH_RE.search(line):
                    findings.append(f"private_home_path:{rel}:{lineno}")
                for label, pat in SECRET_PATTERNS:
                    m = pat.search(line)
                    if m:
                        if rel.startswith("skills/apex-infinity/tests/eval-") and SYNTHETIC_TEST_TOKEN_RE.fullmatch(m.group(0)):
                            continue
                        findings.append(f"secret_{label}:{rel}:{lineno}")
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for private paths, secrets, DBs, and backups.")
    parser.add_argument("root", nargs="?", default=".", help="Directory root to scan (default: .)")
    args = parser.parse_args()
    findings = scan_repo(os.path.abspath(args.root))
    if findings:
        print("SECURITY_SCAN_FAIL:")
        for item in findings:
            print(f" - {item}")
        return 1
    print("SECURITY_SCAN_OK: 0 findings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
