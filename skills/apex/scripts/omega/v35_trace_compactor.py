"""APEX V35 CHRONOS-COMPRESS: Trace Log Folding & Episodic State-Diff Checkpointer.

Implements:
  - T-09: TraceLogFolder structural template clustering (pattern_hash, count, sample_line)
  - T-10: Stacktrace deduplication + first/last/failing/diff anchor preservation
  - T-11: EpisodicDeltaCheckpointer cumulative state-diff checkpoints & exact replay
  - T-12: TraceAndHistoryCompactor unified >=70% reduction + 100% error/ddmin reconstruction

Pure Python stdlib only. Every decision/output explicitly sets is_authorization_grant = False.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from omega.v35_cache_layout_compiler import (
    _require_finite_float,
    _require_non_neg_int,
    canonical_sha256,
    estimate_tokens,
)


@dataclass(frozen=True)
class FoldedTemplateCluster:
    """Structural cluster of repeated repetitive log/build lines."""

    pattern_hash: str
    template: str
    sample_line: str
    count: int
    first_line_no: int
    last_line_no: int
    is_critical_anchor: bool = False
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class FoldedTraceResult:
    """Result of TraceLogFolder / stacktrace deduplication & anchor-preserving compaction."""

    rendered_text: str
    clusters: Tuple[FoldedTemplateCluster, ...]
    preserved_failing_anchors: Tuple[str, ...]
    preserved_diff_anchors: Tuple[str, ...]
    deduped_tracebacks: Tuple[Dict[str, Any], ...]
    raw_lines: int
    kept_lines: int
    original_tokens: int
    compacted_tokens: int
    token_reduction_ratio: float
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw_lines": self.raw_lines,
            "kept_lines": self.kept_lines,
            "original_tokens": self.original_tokens,
            "compacted_tokens": self.compacted_tokens,
            "token_reduction_ratio": round(self.token_reduction_ratio, 6),
            "cluster_count": len(self.clusters),
            "failing_anchor_count": len(self.preserved_failing_anchors),
            "diff_anchor_count": len(self.preserved_diff_anchors),
            "deduped_traceback_count": len(self.deduped_tracebacks),
            "rendered_text": self.rendered_text,
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class EpisodicStateSnapshot:
    """Canonical episodic state checkpoint at turn ``t``."""

    turn_id: int
    beliefs: Dict[str, float]
    active_errors: Dict[str, str]
    files: Dict[str, str]
    active_counterexamples: Dict[str, str]
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)
        if isinstance(self.turn_id, bool) or not isinstance(self.turn_id, int):
            raise ValueError("turn_id must be int")
        norm_beliefs = {
            str(k): (lambda x: 0.0 if x == 0.0 else x)(_require_finite_float(f"belief[{k}]", v))
            for k, v in dict(self.beliefs).items()
        }
        object.__setattr__(self, "beliefs", norm_beliefs)
        object.__setattr__(self, "active_errors", {str(k): str(v) for k, v in dict(self.active_errors).items()})
        object.__setattr__(self, "files", {str(k): str(v) for k, v in dict(self.files).items()})
        object.__setattr__(
            self,
            "active_counterexamples",
            {str(k): str(v) for k, v in dict(self.active_counterexamples).items()},
        )


@dataclass(frozen=True)
class EpisodicDeltaCheckpoint:
    """Forward state-diff checkpoint delta relative to previous state."""

    turn_id: int
    delta_belief: Dict[str, Optional[float]]
    delta_errors: Dict[str, Optional[str]]
    delta_files: Dict[str, Optional[str]]
    delta_counterexamples: Dict[str, Optional[str]]
    note: str = ""
    state_hash: str = ""
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)
        if isinstance(self.turn_id, bool) or not isinstance(self.turn_id, int):
            raise ValueError("turn_id must be int")
        norm_db: Dict[str, Optional[float]] = {}
        for k, v in dict(self.delta_belief).items():
            norm_db[str(k)] = None if v is None else _require_finite_float(f"delta_belief[{k}]", v)
        object.__setattr__(self, "delta_belief", norm_db)
        object.__setattr__(
            self,
            "delta_errors",
            {str(k): (None if v is None else str(v)) for k, v in dict(self.delta_errors).items()},
        )
        object.__setattr__(
            self,
            "delta_files",
            {str(k): (None if v is None else str(v)) for k, v in dict(self.delta_files).items()},
        )
        object.__setattr__(
            self,
            "delta_counterexamples",
            {str(k): (None if v is None else str(v)) for k, v in dict(self.delta_counterexamples).items()},
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "delta_belief": dict(self.delta_belief),
            "delta_errors": dict(self.delta_errors),
            "delta_files": dict(self.delta_files),
            "delta_counterexamples": dict(self.delta_counterexamples),
            "note": self.note,
            "state_hash": self.state_hash,
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class CompactHistoryResult:
    """Compacted trajectory pack and exact reconstruction integrity telemetry."""

    checkpoints: Tuple[EpisodicDeltaCheckpoint, ...]
    initial_state_hash: str
    final_state_hash: str
    replay_tokens: int
    compacted_tokens: int
    token_reduction_ratio: float
    exact_reconstruction_verified: bool
    rendered_text: str
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "checkpoint_count": len(self.checkpoints),
            "initial_state_hash": self.initial_state_hash,
            "final_state_hash": self.final_state_hash,
            "replay_tokens": self.replay_tokens,
            "compacted_tokens": self.compacted_tokens,
            "token_reduction_ratio": round(self.token_reduction_ratio, 6),
            "exact_reconstruction_verified": self.exact_reconstruction_verified,
            "checkpoints": [c.to_dict() for c in self.checkpoints],
            "is_authorization_grant": False,
        }


_LOG_TS_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
)
_LOG_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_LOG_HEX_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")
_LOG_DUR_RE = re.compile(r"\b\d+(?:\.\d+)?(?:ms|us|ns|s)\b")
_LOG_NUM_RE = re.compile(r"\d+(?:\.\d+)?")

_CRITICAL_LINE_RE = re.compile(
    r"(?i:^diff --git |^@@ -\d+|^\s*(?:FAILED\b|FAIL:)|ddmin|counterexample|security_violation|"
    r"\bTraceback \(most recent call last\):|\bFATAL\b|\bERROR\b|\bCRITICAL\b|\bUNSAT\b|tamper|^\s*assert\b|^\s*E\s{2,})|"
    r"(?<![A-Za-z0-9_])[A-Z][A-Za-z0-9_]*(?:Error|Exception)\b"
)
_TB_LINE_NO_RE = re.compile(r"(,\s*line\s+)\d+\b")
_TB_START_RE = re.compile(
    r"^([ \t]*)(?:\+\s*Exception Group\s+|\|\s*)*Traceback \(most recent call last\):$"
)
_TB_GROUP_CONT_RE = re.compile(r"^[ \t]*[\|\+][- ]")


def _mask_log_template(line: str) -> str:
    masked = _LOG_TS_RE.sub("<TS>", line.strip())
    masked = _LOG_UUID_RE.sub("<UUID>", masked)
    masked = _LOG_HEX_RE.sub("<HEX>", masked)
    masked = _LOG_DUR_RE.sub("<DUR>", masked)
    masked = _LOG_NUM_RE.sub("<N>", masked)
    return masked


def _traceback_signature(block: str) -> str:
    """Signature for traceback dedup: masks runtime jitter/line shifts while keeping file names & error values."""
    masked = _LOG_TS_RE.sub("<TS>", block.strip())
    masked = _LOG_UUID_RE.sub("<UUID>", masked)
    masked = _LOG_HEX_RE.sub("<HEX>", masked)
    masked = _LOG_DUR_RE.sub("<DUR>", masked)
    masked = _TB_LINE_NO_RE.sub(r"\1<LN>", masked)
    return canonical_sha256(masked)[:16]


_DIFF_HDR_PATH_RE = re.compile(
    r"^(?:---|\+\+\+)\s+(?!---|===|\*\*\*)(?:\S*(?:/|dev/null|\t)\S*|\S+\.[A-Za-z0-9]{1,8})(?:\s|$)"
)
_DIFF_PAIR_START_RE = re.compile(r"^---\s+(?!---|===|\*\*\*)[A-Za-z0-9_./~@-]\S*")
_DIFF_PAIR_END_RE = re.compile(r"^\+\+\+\s+(?!---|===|\*\*\*)[A-Za-z0-9_./~@-]\S*")
_HUNK_HDR_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@")


def _is_diff_header(line: str, next_line: str = "", prev_line: str = "") -> bool:
    if line.startswith(("diff --git ", "@@ -")):
        return True
    if _DIFF_HDR_PATH_RE.match(line):
        return True
    if _DIFF_PAIR_START_RE.match(line) and (
        _DIFF_PAIR_END_RE.match(next_line) or next_line.startswith("@@ -")
    ):
        return True
    if _DIFF_PAIR_END_RE.match(line) and (
        _DIFF_PAIR_START_RE.match(prev_line) or next_line.startswith("@@ -")
    ):
        return True
    return False


def _parse_hunk_counts(line: str) -> Optional[Tuple[int, int]]:
    m = _HUNK_HDR_RE.match(line)
    if not m:
        return None
    old_c = int(m.group(2)) if m.group(2) is not None else 1
    new_c = int(m.group(4)) if m.group(4) is not None else 1
    return old_c, new_c


class TraceLogFolder:
    """Folds repetitive build/test/tool output logs via templates while preserving failing/diff anchors."""

    def fold_logs(
        self,
        raw_log: str,
        *,
        head_lines: int = 3,
        tail_lines: int = 3,
    ) -> FoldedTraceResult:
        _ = _require_non_neg_int("head_lines", head_lines)
        _ = _require_non_neg_int("tail_lines", tail_lines)
        normalized = raw_log.replace("\r\n", "\n").replace("\r", "\n")
        orig_tokens = estimate_tokens(normalized)
        if not normalized.strip():
            return FoldedTraceResult(
                rendered_text="",
                clusters=(),
                preserved_failing_anchors=(),
                preserved_diff_anchors=(),
                deduped_tracebacks=(),
                raw_lines=0,
                kept_lines=0,
                original_tokens=orig_tokens,
                compacted_tokens=0,
                token_reduction_ratio=0.0,
                is_authorization_grant=False,
            )

        lines = normalized.splitlines()
        cluster_meta: Dict[str, Dict[str, Any]] = {}
        events: List[Tuple[str, Any]] = []  # ("critical"|"diff"|"cluster", payload)
        failing_anchors: List[str] = []
        diff_anchors: List[str] = []
        in_diff_hunk = False
        hunk_old_rem = 0
        hunk_new_rem = 0

        for line_no, raw_ln in enumerate(lines, start=1):
            stripped = raw_ln.rstrip()
            prev_s = lines[line_no - 2].rstrip() if line_no >= 2 else ""
            next_s = lines[line_no].rstrip() if line_no < len(lines) else ""
            if _is_diff_header(stripped, next_line=next_s, prev_line=prev_s):
                in_diff_hunk = True
                counts = _parse_hunk_counts(stripped)
                if counts is not None:
                    hunk_old_rem, hunk_new_rem = counts
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            if in_diff_hunk and raw_ln.startswith(("+", "-", " ", "\\")):
                if raw_ln.startswith("-"):
                    hunk_old_rem = max(0, hunk_old_rem - 1)
                elif raw_ln.startswith("+"):
                    hunk_new_rem = max(0, hunk_new_rem - 1)
                elif raw_ln.startswith(" "):
                    hunk_old_rem = max(0, hunk_old_rem - 1)
                    hunk_new_rem = max(0, hunk_new_rem - 1)
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            if in_diff_hunk and not stripped and (hunk_old_rem > 0 or hunk_new_rem > 0):
                hunk_old_rem = max(0, hunk_old_rem - 1)
                hunk_new_rem = max(0, hunk_new_rem - 1)
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            in_diff_hunk = False
            hunk_old_rem = 0
            hunk_new_rem = 0

            if _CRITICAL_LINE_RE.search(stripped):
                events.append(("critical", raw_ln))
                failing_anchors.append(raw_ln)
                continue

            if not stripped:
                continue

            tmpl = _mask_log_template(stripped)
            phash = canonical_sha256(tmpl)[:16]
            if phash not in cluster_meta:
                cluster_meta[phash] = {
                    "pattern_hash": phash,
                    "template": tmpl,
                    "sample_line": raw_ln,
                    "count": 0,
                    "first_line_no": line_no,
                    "last_line_no": line_no,
                }
                events.append(("cluster", phash))
            meta = cluster_meta[phash]
            meta["count"] += 1
            meta["last_line_no"] = line_no

        out_lines: List[str] = []
        clusters: List[FoldedTemplateCluster] = []
        seen_clusters: Set[str] = set()
        for kind, payload in events:
            if kind in ("critical", "diff"):
                out_lines.append(str(payload))
            elif kind == "cluster" and payload not in seen_clusters:
                seen_clusters.add(payload)
                meta = cluster_meta[payload]
                clusters.append(
                    FoldedTemplateCluster(
                        pattern_hash=meta["pattern_hash"],
                        template=meta["template"],
                        sample_line=meta["sample_line"],
                        count=meta["count"],
                        first_line_no=meta["first_line_no"],
                        last_line_no=meta["last_line_no"],
                        is_critical_anchor=False,
                        is_authorization_grant=False,
                    )
                )
                if meta["count"] == 1:
                    out_lines.append(meta["sample_line"])
                else:
                    out_lines.append(
                        f"[FOLDED x{meta['count']} hash={meta['pattern_hash'][:8]} L{meta['first_line_no']}-L{meta['last_line_no']}] {meta['sample_line']}"
                    )

        rendered = "\n".join(out_lines)
        comp_tokens = estimate_tokens(rendered)
        red = max(0.0, (orig_tokens - comp_tokens) / float(max(1, orig_tokens)))
        return FoldedTraceResult(
            rendered_text=rendered,
            clusters=tuple(clusters),
            preserved_failing_anchors=tuple(failing_anchors),
            preserved_diff_anchors=tuple(diff_anchors),
            deduped_tracebacks=(),
            raw_lines=len(lines),
            kept_lines=len(rendered.splitlines()) if rendered else 0,
            original_tokens=orig_tokens,
            compacted_tokens=comp_tokens,
            token_reduction_ratio=round(red, 6),
            is_authorization_grant=False,
        )

    def dedup_tracebacks_and_anchors(
        self,
        raw_log: str,
        *,
        head_lines: int = 3,
        tail_lines: int = 3,
    ) -> FoldedTraceResult:
        head_i = _require_non_neg_int("head_lines", head_lines)
        tail_i = _require_non_neg_int("tail_lines", tail_lines)
        normalized = raw_log.replace("\r\n", "\n").replace("\r", "\n")
        orig_tokens = estimate_tokens(normalized)
        if not normalized.strip():
            return FoldedTraceResult(
                rendered_text="",
                clusters=(),
                preserved_failing_anchors=(),
                preserved_diff_anchors=(),
                deduped_tracebacks=(),
                raw_lines=0,
                kept_lines=0,
                original_tokens=orig_tokens,
                compacted_tokens=0,
                token_reduction_ratio=0.0,
                is_authorization_grant=False,
            )

        lines = normalized.splitlines()
        n_lines = len(lines)

        # Identify head & tail non-empty indices
        non_empty_indices = [idx for idx, ln in enumerate(lines) if ln.strip()]
        head_indices = set(non_empty_indices[:head_i]) if head_i > 0 else set()
        tail_indices = set(non_empty_indices[-tail_i:]) if tail_i > 0 else set()
        anchor_indices = head_indices | tail_indices

        # Pass 1: Extract standard and indented/ExceptionGroup traceback blocks accurately
        tb_spans: List[Tuple[int, int, str]] = []  # (start_idx, end_idx_excl, sig)
        tb_meta: Dict[str, Dict[str, Any]] = {}
        i = 0
        line_in_tb: Set[int] = set()
        while i < n_lines:
            raw_hdr = lines[i].rstrip()
            m_tb = _TB_START_RE.match(raw_hdr)
            is_exc_group = raw_hdr.lstrip().startswith("+ Exception Group Traceback (most recent call last):")
            if m_tb or is_exc_group:
                start = i
                base_indent = len(lines[i]) - len(lines[i].lstrip())
                j = i + 1
                while j < n_lines:
                    ln = lines[j]
                    if not ln.strip():
                        # Exclude blank terminator so exc_line stays last real line (M-2)
                        break
                    ln_lst = ln.lstrip()
                    ln_ind = len(ln) - len(ln_lst)
                    if not is_exc_group and _TB_START_RE.match(ln.rstrip()):
                        break
                    if is_exc_group and (ln_ind > base_indent or _TB_GROUP_CONT_RE.match(ln)):
                        j += 1
                        continue
                    if not is_exc_group:
                        if ln_lst.startswith(("During handling", "The above exception")):
                            j += 1
                            continue
                        if ln_ind > base_indent:
                            j += 1
                            continue
                        if ln_ind == base_indent:
                            # Exception headline at same base indentation closes traceback cleanly
                            j += 1
                            break
                        break
                    break
                block_lines = [b for b in lines[start:j]]
                block = "\n".join(block_lines)
                non_empty_block = [b.strip() for b in block_lines if b.strip()]
                exc_line = non_empty_block[-1] if non_empty_block else ""
                sig = _traceback_signature(block)
                for k in range(start, j):
                    line_in_tb.add(k)
                if sig not in tb_meta:
                    tb_meta[sig] = {
                        "signature": sig,
                        "exception": exc_line,
                        "sample_block": block,
                        "count": 0,
                        "first_line": start + 1,
                        "last_line": j,
                    }
                    tb_spans.append((start, j, sig))
                tb_meta[sig]["count"] += 1
                tb_meta[sig]["last_line"] = j
                i = j
            else:
                i += 1

        # Pass 2: Fold non-traceback lines while checking diffs/critical lines BEFORE head/tail short-circuit
        cluster_meta: Dict[str, Dict[str, Any]] = {}
        events: List[Tuple[str, Any]] = []
        emitted_tb_sigs: Set[str] = set()
        failing_anchors: List[str] = []
        diff_anchors: List[str] = []
        in_diff_hunk = False
        hunk_old_rem = 0
        hunk_new_rem = 0

        idx = 0
        tb_start_map = {s: (e, sig) for s, e, sig in tb_spans}
        while idx < n_lines:
            in_active_diff_tb = in_diff_hunk and (
                hunk_old_rem > 0
                or hunk_new_rem > 0
                or lines[idx].startswith(("+", "-", " ", "\\"))
            )
            if idx in line_in_tb and not in_active_diff_tb:
                if idx in tb_start_map:
                    end_idx, sig = tb_start_map[idx]
                    if sig not in emitted_tb_sigs:
                        emitted_tb_sigs.add(sig)
                        events.append(("tb", sig))
                    idx = end_idx
                else:
                    idx += 1
                continue

            raw_ln = lines[idx]
            stripped = raw_ln.rstrip()
            prev_s = lines[idx - 1].rstrip() if idx > 0 else ""
            next_s = lines[idx + 1].rstrip() if (idx + 1) < n_lines else ""
            line_idx = idx
            idx += 1

            if _is_diff_header(stripped, next_line=next_s, prev_line=prev_s):
                in_diff_hunk = True
                counts = _parse_hunk_counts(stripped)
                if counts is not None:
                    hunk_old_rem, hunk_new_rem = counts
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            if in_diff_hunk and raw_ln.startswith(("+", "-", " ", "\\")):
                if raw_ln.startswith("-"):
                    hunk_old_rem = max(0, hunk_old_rem - 1)
                elif raw_ln.startswith("+"):
                    hunk_new_rem = max(0, hunk_new_rem - 1)
                elif raw_ln.startswith(" "):
                    hunk_old_rem = max(0, hunk_old_rem - 1)
                    hunk_new_rem = max(0, hunk_new_rem - 1)
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            if in_diff_hunk and not stripped and (hunk_old_rem > 0 or hunk_new_rem > 0):
                hunk_old_rem = max(0, hunk_old_rem - 1)
                hunk_new_rem = max(0, hunk_new_rem - 1)
                events.append(("diff", raw_ln))
                diff_anchors.append(raw_ln)
                continue
            in_diff_hunk = False
            hunk_old_rem = 0
            hunk_new_rem = 0

            if _CRITICAL_LINE_RE.search(stripped):
                events.append(("critical", raw_ln))
                failing_anchors.append(raw_ln)
                continue

            if line_idx in anchor_indices:
                events.append(("anchor", raw_ln))
                continue

            if not stripped:
                continue

            tmpl = _mask_log_template(stripped)
            phash = canonical_sha256(tmpl)[:16]
            if phash not in cluster_meta:
                cluster_meta[phash] = {
                    "pattern_hash": phash,
                    "template": tmpl,
                    "sample_line": raw_ln,
                    "count": 0,
                    "first_line_no": idx,
                    "last_line_no": idx,
                }
                events.append(("cluster", phash))
            cmeta = cluster_meta[phash]
            cmeta["count"] += 1
            cmeta["last_line_no"] = idx

        out_lines: List[str] = []
        clusters: List[FoldedTemplateCluster] = []
        seen_clusters: Set[str] = set()
        for kind, payload in events:
            if kind in ("anchor", "critical", "diff"):
                out_lines.append(str(payload))
            elif kind == "tb":
                tmeta = tb_meta[payload]
                out_lines.append(tmeta["sample_block"])
                if tmeta["exception"]:
                    failing_anchors.append(tmeta["exception"])
                if tmeta["count"] > 1:
                    out_lines.append(
                        f"[TRACEBACK_DEDUP x{tmeta['count']} sig={payload[:8]}] {tmeta['exception']}"
                    )
            elif kind == "cluster" and payload not in seen_clusters:
                seen_clusters.add(payload)
                cmeta = cluster_meta[payload]
                clusters.append(
                    FoldedTemplateCluster(
                        pattern_hash=cmeta["pattern_hash"],
                        template=cmeta["template"],
                        sample_line=cmeta["sample_line"],
                        count=cmeta["count"],
                        first_line_no=cmeta["first_line_no"],
                        last_line_no=cmeta["last_line_no"],
                        is_critical_anchor=False,
                        is_authorization_grant=False,
                    )
                )
                if cmeta["count"] == 1:
                    out_lines.append(cmeta["sample_line"])
                else:
                    out_lines.append(
                        f"[FOLDED x{cmeta['count']} hash={cmeta['pattern_hash'][:8]} L{cmeta['first_line_no']}-L{cmeta['last_line_no']}] {cmeta['sample_line']}"
                    )

        rendered = "\n".join(out_lines)
        comp_tokens = estimate_tokens(rendered)
        red = max(0.0, (orig_tokens - comp_tokens) / float(max(1, orig_tokens)))
        dedup_tb_summary = tuple(
            {
                "signature": v["signature"],
                "exception": v["exception"],
                "count": v["count"],
                "first_line": v["first_line"],
                "last_line": v["last_line"],
                "is_authorization_grant": False,
            }
            for v in tb_meta.values()
        )
        return FoldedTraceResult(
            rendered_text=rendered,
            clusters=tuple(clusters),
            preserved_failing_anchors=tuple(failing_anchors),
            preserved_diff_anchors=tuple(diff_anchors),
            deduped_tracebacks=dedup_tb_summary,
            raw_lines=n_lines,
            kept_lines=len(rendered.splitlines()) if rendered else 0,
            original_tokens=orig_tokens,
            compacted_tokens=comp_tokens,
            token_reduction_ratio=round(red, 6),
            is_authorization_grant=False,
        )


def _norm_delta_val(v: Any) -> Any:
    if isinstance(v, float) and v == 0.0:
        return 0.0
    return v


def _dict_delta(prev_d: Mapping[str, Any], next_d: Mapping[str, Any]) -> Dict[str, Any]:
    diff: Dict[str, Any] = {}
    for k, v in next_d.items():
        nv = _norm_delta_val(v)
        if k not in prev_d or type(prev_d[k]) is not type(nv) or prev_d[k] != nv:
            diff[k] = nv
    for k in prev_d:
        if k not in next_d:
            diff[k] = None
    return diff


def _apply_dict_delta(base_d: Dict[str, Any], diff_d: Mapping[str, Any]) -> Dict[str, Any]:
    out = dict(base_d)
    for k, v in diff_d.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = _norm_delta_val(v)
    return out


def canonical_state_hash(state: EpisodicStateSnapshot) -> str:
    payload = {
        "turn_id": state.turn_id,
        "beliefs": {
            str(k): (lambda x: 0.0 if x == 0.0 else x)(_require_finite_float(f"belief[{k}]", v))
            for k, v in state.beliefs.items()
        },
        "active_errors": dict(state.active_errors),
        "files": dict(state.files),
        "active_counterexamples": dict(state.active_counterexamples),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return canonical_sha256(raw)[:16]


class EpisodicDeltaCheckpointer:
    """Encodes multi-turn trajectories as reversible state-diff checkpoints with bit-exact replay."""

    def compute_delta(
        self,
        prev_state: EpisodicStateSnapshot,
        next_state: EpisodicStateSnapshot,
        *,
        note: str = "",
    ) -> EpisodicDeltaCheckpoint:
        for k, v in prev_state.beliefs.items():
            _require_finite_float(f"prev_belief[{k}]", v)
        for k, v in next_state.beliefs.items():
            _require_finite_float(f"next_belief[{k}]", v)
        return EpisodicDeltaCheckpoint(
            turn_id=next_state.turn_id,
            delta_belief=_dict_delta(prev_state.beliefs, next_state.beliefs),
            delta_errors=_dict_delta(prev_state.active_errors, next_state.active_errors),
            delta_files=_dict_delta(prev_state.files, next_state.files),
            delta_counterexamples=_dict_delta(
                prev_state.active_counterexamples, next_state.active_counterexamples
            ),
            note=note,
            state_hash=canonical_state_hash(next_state),
            is_authorization_grant=False,
        )

    def reconstruct_state(
        self,
        initial_state: EpisodicStateSnapshot,
        deltas: Sequence[EpisodicDeltaCheckpoint],
    ) -> EpisodicStateSnapshot:
        _ = canonical_state_hash(initial_state)
        cur_turn = initial_state.turn_id
        beliefs = dict(initial_state.beliefs)
        errors = dict(initial_state.active_errors)
        files = dict(initial_state.files)
        ces = dict(initial_state.active_counterexamples)

        for d in deltas:
            if not d.state_hash:
                raise ValueError(f"missing_state_delta_hash_turn_{d.turn_id}")
            cur_turn = d.turn_id
            beliefs = _apply_dict_delta(beliefs, d.delta_belief)
            errors = _apply_dict_delta(errors, d.delta_errors)
            files = _apply_dict_delta(files, d.delta_files)
            ces = _apply_dict_delta(ces, d.delta_counterexamples)
            snap = EpisodicStateSnapshot(
                turn_id=cur_turn,
                beliefs=beliefs,
                active_errors=errors,
                files=files,
                active_counterexamples=ces,
                is_authorization_grant=False,
            )
            if canonical_state_hash(snap) != d.state_hash:
                raise ValueError(f"state_delta_hash_mismatch_turn_{d.turn_id}")

        return EpisodicStateSnapshot(
            turn_id=cur_turn,
            beliefs=beliefs,
            active_errors=errors,
            files=files,
            active_counterexamples=ces,
            is_authorization_grant=False,
        )

    def compact_turns(
        self,
        states: Sequence[EpisodicStateSnapshot],
        *,
        raw_turn_transcripts: Optional[Sequence[str]] = None,
    ) -> CompactHistoryResult:
        if not states:
            empty_h = hashlib.sha256(b"empty").hexdigest()[:16]
            return CompactHistoryResult(
                checkpoints=(),
                initial_state_hash=empty_h,
                final_state_hash=empty_h,
                replay_tokens=0,
                compacted_tokens=0,
                token_reduction_ratio=0.0,
                exact_reconstruction_verified=True,
                rendered_text="",
                is_authorization_grant=False,
            )

        if raw_turn_transcripts is not None and len(raw_turn_transcripts) != len(states):
            raise ValueError("raw_turn_transcripts length must equal states length")

        init_s = states[0]
        final_s = states[-1]
        init_h = canonical_state_hash(init_s)
        final_h = canonical_state_hash(final_s)

        if raw_turn_transcripts is not None:
            replay_text = "\n\n".join(raw_turn_transcripts)
        else:
            replay_text = "\n\n".join(
                json.dumps(
                    {
                        "t": s.turn_id,
                        "beliefs": s.beliefs,
                        "errors": s.active_errors,
                        "files": s.files,
                        "ce": s.active_counterexamples,
                    },
                    sort_keys=True,
                )
                for s in states
            )
        replay_tokens = estimate_tokens(replay_text)

        deltas: List[EpisodicDeltaCheckpoint] = []
        delta_lines: List[str] = [
            f"INIT t={init_s.turn_id} h={init_h[:8]}"
        ]
        for idx in range(1, len(states)):
            d = self.compute_delta(states[idx - 1], states[idx])
            deltas.append(d)
            cp_row: Dict[str, Any] = {}
            if d.delta_belief:
                cp_row["b"] = d.delta_belief
            if d.delta_errors:
                cp_row["e"] = d.delta_errors
            if d.delta_files:
                cp_row["f"] = d.delta_files
            if d.delta_counterexamples:
                cp_row["c"] = d.delta_counterexamples
            delta_lines.append(f"d{d.turn_id}:" + json.dumps(cp_row, sort_keys=True, separators=(",", ":")))

        # Explicitly anchor current active errors & ddmin counterexamples losslessly
        active_tail = "TAIL " + json.dumps(
            {
                "e": final_s.active_errors,
                "c": final_s.active_counterexamples,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        delta_lines.append(active_tail)
        rendered = "\n".join(delta_lines)
        comp_tokens = estimate_tokens(rendered)

        replayed = self.reconstruct_state(init_s, deltas)
        exact_ok = canonical_state_hash(replayed) == final_h
        red = max(0.0, (replay_tokens - comp_tokens) / float(max(1, replay_tokens)))
        return CompactHistoryResult(
            checkpoints=tuple(deltas),
            initial_state_hash=init_h,
            final_state_hash=final_h,
            replay_tokens=replay_tokens,
            compacted_tokens=comp_tokens,
            token_reduction_ratio=round(red, 6),
            exact_reconstruction_verified=exact_ok,
            rendered_text=rendered,
            is_authorization_grant=False,
        )


class TraceAndHistoryCompactor:
    """Unified T-12 compactor joining log folding, stacktrace dedup, and episodic state deltas."""

    def __init__(self) -> None:
        self.folder = TraceLogFolder()
        self.checkpointer = EpisodicDeltaCheckpointer()

    def compact_trajectory(
        self,
        raw_logs: str,
        states: Sequence[EpisodicStateSnapshot],
        *,
        raw_turn_transcripts: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        folded = self.folder.dedup_tracebacks_and_anchors(raw_logs)
        hist = self.checkpointer.compact_turns(states, raw_turn_transcripts=raw_turn_transcripts)

        if states:
            reconstructed = self.checkpointer.reconstruct_state(states[0], hist.checkpoints)
            active_errors = dict(reconstructed.active_errors)
            active_counterexamples = dict(reconstructed.active_counterexamples)
        else:
            active_errors = {}
            active_counterexamples = {}

        combined_sections = [s for s in (folded.rendered_text, hist.rendered_text) if s.strip()]
        rendered = "\n\n".join(combined_sections)
        orig_toks = folded.original_tokens + hist.replay_tokens
        comp_toks = folded.compacted_tokens + hist.compacted_tokens
        red_ratio = max(0.0, (orig_toks - comp_toks) / float(max(1, orig_toks)))

        return {
            "folded_log": folded.to_dict(),
            "history": hist.to_dict(),
            "active_errors": active_errors,
            "active_counterexamples": active_counterexamples,
            "exact_reconstruction_verified": hist.exact_reconstruction_verified,
            "total_original_tokens": orig_toks,
            "total_compacted_tokens": comp_toks,
            "total_reduction_ratio": round(red_ratio, 6),
            "rendered_text": rendered,
            "is_authorization_grant": False,
        }
