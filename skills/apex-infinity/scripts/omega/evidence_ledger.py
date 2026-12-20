"""Stage 3+ Evidence Ledger — Monotonic seq, hash-chained audit trail & anchored checkpoints."""
from __future__ import annotations

import datetime
import fcntl
import hashlib
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import ensure_private_dir, ensure_private_file, reject_durable_secret_or_os_path  # noqa: E402

_LEDGER_LOCKS_GUARD = threading.Lock()
_LEDGER_PATH_LOCKS: Dict[str, threading.RLock] = {}


def _get_thread_lock(ledger_path: Path) -> threading.RLock:
    key = str(ledger_path.resolve())
    with _LEDGER_LOCKS_GUARD:
        lock = _LEDGER_PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _LEDGER_PATH_LOCKS[key] = lock
        return lock


class EvidenceLedger:
    """Append-only hash-chained evidence ledger with monotonic sequence numbers."""

    def __init__(self, ledger_path: str | Path, *, read_only: bool = False) -> None:
        self.path = Path(ledger_path)
        self.read_only = bool(read_only)
        self._dir_verified_key: Optional[str] = None
        self._cached_tail: Optional[Tuple[int, str, int, int, int, int]] = None

    @property
    def head_hash(self) -> str:
        """Return the current head entry_hash of the ledger (or 'GENESIS' if empty/missing)."""
        _, entry_hash = self._tail_state(read_only=True)
        return entry_hash

    def _ensure_parent_private(self) -> None:
        parent = self.path.parent
        parent_str = str(parent)
        if self._dir_verified_key == parent_str:
            try:
                if (os.stat(parent).st_mode & 0o777) == 0o700:
                    return
            except OSError:
                pass
        ensure_private_dir(parent)
        self._dir_verified_key = parent_str

    def _tail_state(self, *, read_only: Optional[bool] = None) -> Tuple[int, str]:
        if self.path.is_symlink():
            raise PermissionError(f"ledger_symlink_forbidden:{self.path}")
        try:
            st = os.lstat(self.path)
        except FileNotFoundError:
            self._cached_tail = None
            return 0, "GENESIS"
        eff_ro = self.read_only if read_only is None else bool(read_only)
        if not eff_ro and (st.st_mode & 0o777) != 0o600:
            ensure_private_file(self.path)
        cached = self._cached_tail
        if cached is not None and (cached[2], cached[3], cached[4], cached[5]) == (
            st.st_size,
            st.st_mtime_ns,
            st.st_ctime_ns,
            st.st_ino,
        ):
            return cached[0], cached[1]
        if st.st_size == 0:
            self._cached_tail = (0, "GENESIS", 0, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
            return 0, "GENESIS"
        tail_chunk = 32768
        raw_text = ""
        if st.st_size <= tail_chunk:
            raw_text = self.path.read_text(encoding="utf-8")
        else:
            with open(self.path, "rb") as rf:
                rf.seek(st.st_size - tail_chunk)
                tail_bytes = rf.read()
            nl_idx = tail_bytes.find(b"\n")
            if nl_idx != -1 and tail_bytes[nl_idx + 1 :].strip():
                raw_text = tail_bytes[nl_idx + 1 :].decode("utf-8")
            else:
                raw_text = self.path.read_text(encoding="utf-8")
        last_line = ""
        for ln in reversed(raw_text.splitlines()):
            s = ln.strip()
            if s:
                last_line = s
                break
        if not last_line:
            return 0, "GENESIS"
        last = json.loads(last_line)
        seq = int(last.get("seq", 0))
        entry_hash = str(last.get("entry_hash", "GENESIS"))
        self._cached_tail = (seq, entry_hash, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
        return seq, entry_hash

    def _tail_state_from_fd(self, fd: int, st: os.stat_result) -> Tuple[int, str]:
        if st.st_size == 0:
            self._cached_tail = (0, "GENESIS", 0, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
            return 0, "GENESIS"
        tail_chunk = 32768
        start = max(0, st.st_size - tail_chunk)
        os.lseek(fd, start, os.SEEK_SET)
        chunks: List[bytes] = []
        while True:
            buf = os.read(fd, 65536)
            if not buf:
                break
            chunks.append(buf)
        tail_bytes = b"".join(chunks)
        raw_text = ""
        if start == 0:
            raw_text = tail_bytes.decode("utf-8")
        else:
            nl_idx = tail_bytes.find(b"\n")
            if nl_idx != -1 and tail_bytes[nl_idx + 1 :].strip():
                raw_text = tail_bytes[nl_idx + 1 :].decode("utf-8")
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                full_chunks: List[bytes] = []
                while True:
                    buf = os.read(fd, 65536)
                    if not buf:
                        break
                    full_chunks.append(buf)
                raw_text = b"".join(full_chunks).decode("utf-8")
        last_line = ""
        for ln in reversed(raw_text.splitlines()):
            s = ln.strip()
            if s:
                last_line = s
                break
        if not last_line:
            return 0, "GENESIS"
        last = json.loads(last_line)
        seq = int(last.get("seq", 0))
        entry_hash = str(last.get("entry_hash", "GENESIS"))
        self._cached_tail = (seq, entry_hash, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
        return seq, entry_hash

    def append(
        self,
        *,
        task_id: str,
        event_type: str,
        plan_id: str = "",
        execution_id: str = "",
        artifact_ref: str = "",
        verification_id: str = "",
        settlement_id: str = "",
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if self.read_only:
            raise PermissionError("EvidenceLedger opened read_only")
        if self.path.is_symlink():
            raise PermissionError(f"ledger_symlink_forbidden:{self.path}")
        reject_durable_secret_or_os_path(
            (task_id, event_type, plan_id, execution_id, artifact_ref, verification_id, settlement_id, payload)
        )
        if payload is not None:
            json.dumps(payload, separators=(",", ":"), allow_nan=False)
        self._ensure_parent_private()
        thread_lock = _get_thread_lock(self.path)
        with thread_lock:
            flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
            except OSError as exc:
                raise PermissionError(f"ledger_symlink_or_open_forbidden:{self.path}:{exc}") from exc
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                try:
                    st_pre = os.fstat(fd)
                    if (st_pre.st_mode & 0o777) != 0o600:
                        os.fchmod(fd, 0o600)
                    cached = self._cached_tail
                    if cached is not None and (cached[2], cached[3], cached[4], cached[5]) == (
                        st_pre.st_size,
                        st_pre.st_mtime_ns,
                        st_pre.st_ctime_ns,
                        st_pre.st_ino,
                    ):
                        last_seq, prev_hash = cached[0], cached[1]
                    else:
                        last_seq, prev_hash = self._tail_state_from_fd(fd, st_pre)
                    record = {
                        "seq": last_seq + 1,
                        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "task_id": task_id,
                        "event_type": event_type,
                        "plan_id": plan_id,
                        "execution_id": execution_id,
                        "artifact_ref": artifact_ref,
                        "verification_id": verification_id,
                        "settlement_id": settlement_id,
                        "payload": payload or {},
                        "prev_hash": prev_hash,
                    }
                    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
                    entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                    record["entry_hash"] = entry_hash
                    line_bytes = (json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
                    os.lseek(fd, 0, os.SEEK_END)
                    written = 0
                    while written < len(line_bytes):
                        written += os.write(fd, line_bytes[written:])
                    os.fsync(fd)
                    st_after = os.fstat(fd)
                    self._cached_tail = (
                        record["seq"],
                        entry_hash,
                        st_after.st_size,
                        st_after.st_mtime_ns,
                        st_after.st_ctime_ns,
                        st_after.st_ino,
                    )
                    return record
                finally:
                    fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def get_chain(self, task_id: str) -> List[Dict[str, Any]]:
        if not self.path.is_file():
            return []
        out: List[Dict[str, Any]] = []
        for ln in self.path.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            obj = json.loads(ln)
            if obj.get("task_id") == task_id:
                out.append(obj)
        return out

    def _scan_ledger(self, *, task_id: Optional[str] = None) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """Single-pass integrity verification with optional per-task chain extraction."""
        if not self.path.is_file():
            return True, "empty_ledger", []
        expected_prev = "GENESIS"
        expected_seq = 1
        chain: List[Dict[str, Any]] = []
        for idx, ln in enumerate(self.path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not ln.strip():
                continue
            try:
                obj = json.loads(ln)
            except (json.JSONDecodeError, TypeError, ValueError):
                return False, f"malformed_json_at_line_{idx}", []
            if not isinstance(obj, dict):
                return False, f"non_object_entry_at_line_{idx}", []
            try:
                seq_val = int(obj.get("seq", -1))
            except (TypeError, ValueError):
                return False, f"invalid_seq_at_line_{idx}", []
            if seq_val != expected_seq:
                return False, f"broken_seq_at_line_{idx}", []
            if obj.get("prev_hash") != expected_prev:
                return False, f"broken_prev_hash_at_line_{idx}", []
            stored_hash = obj.pop("entry_hash", "")
            try:
                canonical = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
            except (TypeError, ValueError):
                return False, f"malformed_json_at_line_{idx}", []
            calc = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if stored_hash != calc:
                return False, f"tampered_entry_hash_at_line_{idx}", []
            if task_id is not None and obj.get("task_id") == task_id:
                obj["entry_hash"] = stored_hash
                chain.append(obj)
            expected_prev = stored_hash
            expected_seq += 1
        return True, "ledger_integrity_ok", chain

    def verify_and_get_task_chain(self, task_id: str) -> Tuple[bool, str, List[Dict[str, Any]]]:
        """Verify full ledger integrity and extract entries for task_id in a single pass."""
        return self._scan_ledger(task_id=task_id)

    def verify_integrity(self) -> Tuple[bool, str]:
        ok, reason, _ = self._scan_ledger(task_id=None)
        return ok, reason

    def write_checkpoint(self, checkpoint_path: str | Path) -> Dict[str, Any]:
        if self.read_only:
            raise PermissionError("EvidenceLedger opened read_only")
        cp = Path(checkpoint_path)
        thread_lock = _get_thread_lock(self.path)
        with thread_lock:
            ok, reason = self.verify_integrity()
            if not ok:
                return {"valid": False, "error": reason}
            self._cached_tail = None
            seq, head_hash = self._tail_state(read_only=True)
            ensure_private_dir(cp.parent)
            data = {"seq": seq, "head_hash": head_hash, "ts": datetime.datetime.now(datetime.timezone.utc).isoformat()}
            fd, tmp_name = tempfile.mkstemp(dir=str(cp.parent), prefix=".ckpt-", suffix=".tmp")
            try:
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(json.dumps(data, indent=2, allow_nan=False))
                    fh.flush()
                    os.fsync(fh.fileno())
                ensure_private_file(tmp_name)
                os.replace(tmp_name, cp)
                ensure_private_file(cp)
            except OSError:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise
            return {"valid": True, "checkpoint": data}

    def verify_checkpoint(self, checkpoint_path: str | Path) -> Tuple[bool, str]:
        cp = Path(checkpoint_path)
        if not cp.is_file():
            return False, "missing_checkpoint"
        ok, reason = self.verify_integrity()
        if not ok:
            return False, reason
        try:
            saved = json.loads(cp.read_text(encoding="utf-8", errors="replace"))
        except (json.JSONDecodeError, TypeError, ValueError):
            return False, "malformed_checkpoint_json"
        if not isinstance(saved, dict):
            return False, "malformed_checkpoint_json"
        seq, head_hash = self._tail_state(read_only=True)
        try:
            saved_seq = int(saved.get("seq", 0))
        except (TypeError, ValueError):
            return False, "malformed_checkpoint_json"
        if seq < saved_seq:
            return False, "ledger_truncated_below_checkpoint"
        if seq == saved_seq and head_hash != saved.get("head_hash"):
            return False, "checkpoint_hash_mismatch"
        return True, "checkpoint_verified"
