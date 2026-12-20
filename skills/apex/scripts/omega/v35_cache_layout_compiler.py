"""APEX V35 CHRONOS-COMPRESS: Prefix-Cache Layout Compiler & Cost Economics.

Partitions agent prompts into immutable cache-friendly static prefixes
(system rules, skill kernel, verified ABI contracts) and volatile suffixes
(timestamps, run hashes, traces, diffs, episodic state), quarantining inline
volatile tokens so prefix caches stay intact while optimizing billed cost C_eff.

Pure Python stdlib only. Every decision explicitly sets
``is_authorization_grant = False``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import finite_float_val, strict_int_val  # noqa: E402


TIER_STATIC_SYSTEM = "STATIC_SYSTEM"
TIER_STATIC_SKILL = "STATIC_SKILL"
TIER_STATIC_ABI = "STATIC_ABI"
TIER_VOLATILE_TASK = "VOLATILE_TASK"
TIER_VOLATILE_DIFF = "VOLATILE_DIFF"
TIER_VOLATILE_TRACE = "VOLATILE_TRACE"
TIER_VOLATILE_EPISODIC = "VOLATILE_EPISODIC"
TIER_VOLATILE_EPHEMERAL = "VOLATILE_EPHEMERAL"

STATIC_TIERS = frozenset({TIER_STATIC_SYSTEM, TIER_STATIC_SKILL, TIER_STATIC_ABI})
VOLATILE_TIERS = frozenset(
    {
        TIER_VOLATILE_TASK,
        TIER_VOLATILE_DIFF,
        TIER_VOLATILE_TRACE,
        TIER_VOLATILE_EPISODIC,
        TIER_VOLATILE_EPHEMERAL,
    }
)

STATIC_TIER_ORDER: Dict[str, int] = {
    TIER_STATIC_SYSTEM: 0,
    TIER_STATIC_SKILL: 1,
    TIER_STATIC_ABI: 2,
}

VOLATILE_TIER_ORDER: Dict[str, int] = {
    TIER_VOLATILE_TASK: 10,
    TIER_VOLATILE_DIFF: 11,
    TIER_VOLATILE_TRACE: 12,
    TIER_VOLATILE_EPISODIC: 13,
    TIER_VOLATILE_EPHEMERAL: 14,
}


def canonical_sha256(text: str) -> str:
    """Return canonical UTF-8 SHA-256 hex digest with normalized line endings."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8", errors="replace")).hexdigest()


_TOKEN_CHUNK_RE = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]{0,15}|[0-9]+(?:\.[0-9]+)?|[^\sA-Za-z0-9_]+"
)

_ISO_TS_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b"
)
_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_KV_VOLATILE_RE = re.compile(
    r"(?i)(?:\b|[\"'{\s,(])(timestamp|ts|date|pid|tid|port|elapsed_ms|duration_ms|latency_ms|"
    r"run_id|request_id|session_id|trace_id|nonce|temp_hash|tmp_ref|"
    r"created_at|updated_at|epoch|build_id|git_sha|commit_sha|worker_id|correlation_id)[\"'`]?\s*([:=])\s*"
    r"(?!<(?:TS|UUID|EPHEMERAL)>)(?:\"([^\"]*)\"|'([^']*)'|([^\s,;\]\)\}\"']+))"
)


def _require_non_neg_int(name: str, val: Any) -> int:
    return strict_int_val(val, label=name, min_val=0)


def _require_finite_float(name: str, val: Any) -> float:
    return finite_float_val(val, label=name)


def estimate_tokens(text: str) -> int:
    """Deterministic stdlib token estimator calibrated for code & natural text.

    Contracts:
      - Empty string returns 0; any non-empty string returns >= 1.
      - Combines structural lexemes with BPE char-ratio heuristic for additivity.
    """
    if not text:
        return 0
    chunks = _TOKEN_CHUNK_RE.findall(text)
    if not chunks:
        return max(1, math.ceil(len(text) / 4.0))
    char_est = math.ceil(len(text) / 4.0)
    lex_est = math.ceil(len(chunks) * 0.85)
    return max(1, char_est, lex_est)


@dataclass(frozen=True)
class PromptSegment:
    """Single prompt component candidate for prefix/suffix layout partitioning."""

    segment_id: str
    content: str
    tier_hint: Optional[str] = None
    pinned: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "segment_id": self.segment_id,
            "content": self.content,
            "tier_hint": self.tier_hint,
            "pinned": self.pinned,
            "metadata": dict(self.metadata),
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class PartitionedSegment:
    """Classified segment with resolved tier, volatility extractions, and hash."""

    segment_id: str
    resolved_tier: str
    is_static: bool
    sanitized_content: str
    extracted_volatile_tokens: Tuple[str, ...]
    token_count: int
    content_hash: str
    pinned: bool
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class CachePartitionPlan:
    """Compiled prompt partition separating immutable prefix from volatile suffix."""

    prefix_segments: Tuple[PartitionedSegment, ...]
    suffix_segments: Tuple[PartitionedSegment, ...]
    prefix_text: str
    suffix_text: str
    prefix_tokens: int
    suffix_tokens: int
    prefix_hash: str
    quarantined_volatile_count: int
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    @property
    def total_tokens(self) -> int:
        return self.prefix_tokens + self.suffix_tokens

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prefix_segment_ids": [s.segment_id for s in self.prefix_segments],
            "suffix_segment_ids": [s.segment_id for s in self.suffix_segments],
            "prefix_tokens": self.prefix_tokens,
            "suffix_tokens": self.suffix_tokens,
            "total_tokens": self.total_tokens,
            "prefix_hash": self.prefix_hash,
            "quarantined_volatile_count": self.quarantined_volatile_count,
            "is_authorization_grant": False,
        }


@dataclass(frozen=True)
class PrefixStabilityReport:
    """Multi-turn prefix-cache stability and bust-attribution metrics."""

    turn_count: int
    exact_prefix_hits: int
    exact_hit_rate: float
    lcp_token_reuse_ratio: float
    mean_cache_hit_indicator: float
    per_turn_hit_indicators: Tuple[float, ...]
    bust_events: Tuple[Dict[str, Any], ...]
    meets_stability_target: bool
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class EffectiveCostBreakdown:
    """Exact C_eff(t) billed-token economics result."""

    t_pre: int
    h_t: float
    rho_cache: float
    t_dyn: int
    omega_out: float
    t_out: int
    c_comp: float
    c_eff: float
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)


@dataclass(frozen=True)
class CacheAdmissionDecision:
    """Fail-closed admission verdict blocking cache-busting or risky rewrites."""

    accepted: bool
    action: str
    reason: str
    prefix_intact: bool
    overflow_sla_active: bool
    risk_drop: float
    c_eff_baseline: float
    c_eff_candidate: float
    delta_c_eff: float
    net_savings_ratio: float
    candidate_plan: Optional[CachePartitionPlan] = None
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "is_authorization_grant", False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "accepted": self.accepted,
            "action": self.action,
            "reason": self.reason,
            "prefix_intact": self.prefix_intact,
            "overflow_sla_active": self.overflow_sla_active,
            "risk_drop": self.risk_drop,
            "c_eff_baseline": round(self.c_eff_baseline, 6),
            "c_eff_candidate": round(self.c_eff_candidate, 6),
            "delta_c_eff": round(self.delta_c_eff, 6),
            "net_savings_ratio": round(self.net_savings_ratio, 6),
            "plan": self.candidate_plan.to_dict() if self.candidate_plan else None,
            "is_authorization_grant": False,
        }


class VolatilityClassifier:
    """Classifies prompt segments into static vs volatile tiers and quarantines volatile inline tokens."""

    @staticmethod
    def infer_tier(segment: PromptSegment) -> str:
        hint = (segment.tier_hint or "").strip().upper()
        if hint in STATIC_TIERS or hint in VOLATILE_TIERS:
            return hint
        sid_tokens = set(t for t in re.split(r"[^a-z0-9]+", segment.segment_id.lower()) if t)
        body = segment.content[:512].lower()

        # Volatile signals ALWAYS take priority over static signals on ambiguous IDs
        if sid_tokens & {"diff", "patch", "hunk"} or "@@ -" in segment.content[:512]:
            return TIER_VOLATILE_DIFF
        if sid_tokens & {"trace", "error", "stderr", "log", "ddmin"} or "traceback" in body:
            return TIER_VOLATILE_TRACE
        if sid_tokens & {"episodic", "history", "checkpoint", "delta"}:
            return TIER_VOLATILE_EPISODIC
        if sid_tokens & {"ephemeral", "quarantine", "nonce", "ts"}:
            return TIER_VOLATILE_EPHEMERAL

        if sid_tokens & {"sys", "system", "rule", "rules", "invariant", "invariants"}:
            return TIER_STATIC_SYSTEM
        if "skill" in sid_tokens:
            return TIER_STATIC_SKILL
        if sid_tokens & {"abi", "contract", "contracts", "signature", "schema"}:
            return TIER_STATIC_ABI
        return TIER_VOLATILE_TASK

    def classify_and_quarantine(self, segment: PromptSegment) -> PartitionedSegment:
        tier = self.infer_tier(segment)
        is_static = tier in STATIC_TIERS
        raw = segment.content.replace("\r\n", "\n").replace("\r", "\n")
        extracted: List[str] = []
        sanitized = raw

        if is_static and not segment.pinned:
            # Extract multi-token timestamps and UUIDs first so KV matching never truncates them
            def _sub_ts(match: re.Match[str]) -> str:
                extracted.append(match.group(0))
                return "<TS>"

            sanitized = _ISO_TS_RE.sub(_sub_ts, sanitized)

            def _sub_uuid(match: re.Match[str]) -> str:
                extracted.append(match.group(0))
                return "<UUID>"

            sanitized = _UUID_RE.sub(_sub_uuid, sanitized)

            def _sub_kv(match: re.Match[str]) -> str:
                full = match.group(0)
                key = match.group(1)
                sep = match.group(2)
                raw_val = next((g for g in (match.group(3), match.group(4), match.group(5)) if g is not None), "")
                extracted.append(f"{key}={raw_val}")
                lead = full[: full.lower().find(key.lower())]
                return f"{lead}{key}{sep}<EPHEMERAL>"

            sanitized = _KV_VOLATILE_RE.sub(_sub_kv, sanitized)

        tok_count = estimate_tokens(sanitized)
        return PartitionedSegment(
            segment_id=segment.segment_id,
            resolved_tier=tier,
            is_static=is_static,
            sanitized_content=sanitized,
            extracted_volatile_tokens=tuple(extracted),
            token_count=tok_count,
            content_hash=canonical_sha256(sanitized),
            pinned=segment.pinned,
            is_authorization_grant=False,
        )


def _fast_lcp(a: str, b: str) -> str:
    """Return exact longest common prefix of strings ``a`` and ``b`` in stdlib Python."""
    limit = min(len(a), len(b))
    idx = 0
    step = 64
    while idx + step <= limit and a[idx : idx + step] == b[idx : idx + step]:
        idx += step
    while idx < limit and a[idx] == b[idx]:
        idx += 1
    return a[:idx]


class PrefixStabilityAnalyzer:
    """Computes multi-turn LCP token reuse, prefix hash stability, and cache-bust attribution."""

    def __init__(self, block_tokens: int = 64, stability_target: float = 0.95) -> None:
        bt = _require_non_neg_int("block_tokens", block_tokens)
        if bt < 1:
            raise ValueError("block_tokens must be >= 1")
        st = _require_finite_float("stability_target", stability_target)
        if not (0.0 < st <= 1.0):
            raise ValueError("stability_target must be in (0, 1]")
        self.block_tokens = bt
        self.stability_target = st

    def _aligned_hit(
        self,
        prev_text: str,
        cur_text: str,
        target_prefix_tokens: int,
        *,
        prefix_only: bool = False,
    ) -> Tuple[float, int, int]:
        if target_prefix_tokens <= 0 or not cur_text:
            return 0.0, 0, 0
        if prev_text == cur_text:
            return 1.0, target_prefix_tokens, len(cur_text)
        lcp = _fast_lcp(prev_text, cur_text)
        diff_offset = len(lcp)
        # Floor-based LCP token estimator avoids ceil() saturation on 1-char mutations
        lcp_complete = lcp
        if (
            diff_offset > 0
            and diff_offset < len(prev_text)
            and diff_offset < len(cur_text)
            and (prev_text[diff_offset - 1].isalnum() or prev_text[diff_offset - 1] == "_")
            and (prev_text[diff_offset].isalnum() or prev_text[diff_offset] == "_" or cur_text[diff_offset].isalnum() or cur_text[diff_offset] == "_")
        ):
            trim_i = diff_offset - 1
            while trim_i > 0 and (lcp[trim_i - 1].isalnum() or lcp[trim_i - 1] == "_"):
                trim_i -= 1
            lcp_complete = lcp[:trim_i]
        complete_chunks = _TOKEN_CHUNK_RE.findall(lcp_complete) if lcp_complete else []
        raw_lcp_toks = max(len(lcp_complete) // 4, int(len(complete_chunks) * 0.85))
        if prefix_only:
            lcp_toks = min(max(0, target_prefix_tokens - 1), raw_lcp_toks)
        else:
            lcp_toks = min(target_prefix_tokens, raw_lcp_toks)
            if raw_lcp_toks >= target_prefix_tokens:
                return 1.0, target_prefix_tokens, diff_offset
        if target_prefix_tokens >= self.block_tokens:
            aligned_toks = (lcp_toks // self.block_tokens) * self.block_tokens
        else:
            aligned_toks = 0 if lcp_toks < target_prefix_tokens else target_prefix_tokens
        ratio = min(1.0, max(0.0, aligned_toks / float(target_prefix_tokens)))
        return ratio, lcp_toks, diff_offset

    def evaluate_window(
        self,
        plans: Sequence[CachePartitionPlan],
    ) -> PrefixStabilityReport:
        n = len(plans)
        if n < 2:
            return PrefixStabilityReport(
                turn_count=n,
                exact_prefix_hits=0,
                exact_hit_rate=0.0,
                lcp_token_reuse_ratio=0.0,
                mean_cache_hit_indicator=0.0,
                per_turn_hit_indicators=(),
                bust_events=(),
                meets_stability_target=False,
                is_authorization_grant=False,
            )

        exact_hits = 0
        per_turn: List[float] = []
        lcp_ratios: List[float] = []
        busts: List[Dict[str, Any]] = []

        for t in range(1, n):
            prev = plans[t - 1]
            cur = plans[t]
            if cur.prefix_tokens > 0 and prev.prefix_hash == cur.prefix_hash:
                exact_hits += 1
                per_turn.append(1.0)
                lcp_ratios.append(1.0)
            else:
                h_t, lcp_toks, diff_off = self._aligned_hit(
                    prev.prefix_text, cur.prefix_text, cur.prefix_tokens, prefix_only=True
                )
                raw_ratio = (
                    min(1.0, lcp_toks / float(cur.prefix_tokens))
                    if cur.prefix_tokens > 0
                    else 0.0
                )
                per_turn.append(round(h_t, 6))
                lcp_ratios.append(round(raw_ratio, 6))
                busts.append(
                    {
                        "turn_index": t,
                        "reason": "zero_prefix" if cur.prefix_tokens == 0 else "prefix_mutation",
                        "prev_prefix_tokens": prev.prefix_tokens,
                        "cur_prefix_tokens": cur.prefix_tokens,
                        "lcp_tokens": lcp_toks,
                        "first_diff_offset": diff_off,
                        "snippet": cur.prefix_text[max(0, diff_off - 16) : diff_off + 32],
                    }
                )

        transitions = n - 1
        mean_hit = sum(per_turn) / float(transitions)
        mean_lcp = sum(lcp_ratios) / float(transitions)
        exact_rate = exact_hits / float(transitions)
        return PrefixStabilityReport(
            turn_count=n,
            exact_prefix_hits=exact_hits,
            exact_hit_rate=round(exact_rate, 6),
            lcp_token_reuse_ratio=round(mean_lcp, 6),
            mean_cache_hit_indicator=round(mean_hit, 6),
            per_turn_hit_indicators=tuple(per_turn),
            bust_events=tuple(busts),
            meets_stability_target=mean_hit >= self.stability_target,
            is_authorization_grant=False,
        )

    def evaluate_raw_prompts(
        self,
        prompts: Sequence[str],
        *,
        expected_prefix_tokens: int,
    ) -> PrefixStabilityReport:
        n = len(prompts)
        if n < 2 or expected_prefix_tokens <= 0:
            return PrefixStabilityReport(
                turn_count=n,
                exact_prefix_hits=0,
                exact_hit_rate=0.0,
                lcp_token_reuse_ratio=0.0,
                mean_cache_hit_indicator=0.0,
                per_turn_hit_indicators=(),
                bust_events=(),
                meets_stability_target=False,
                is_authorization_grant=False,
            )

        exact_hits = 0
        per_turn: List[float] = []
        lcp_ratios: List[float] = []
        busts: List[Dict[str, Any]] = []

        for t in range(1, n):
            prev_s = prompts[t - 1].replace("\r\n", "\n").replace("\r", "\n")
            cur_s = prompts[t].replace("\r\n", "\n").replace("\r", "\n")
            h_t, lcp_toks, diff_off = self._aligned_hit(prev_s, cur_s, expected_prefix_tokens)
            raw_ratio = min(1.0, lcp_toks / float(expected_prefix_tokens))
            if lcp_toks >= expected_prefix_tokens:
                exact_hits += 1
            else:
                busts.append(
                    {
                        "turn_index": t,
                        "reason": "raw_prefix_busted",
                        "expected_prefix_tokens": expected_prefix_tokens,
                        "lcp_tokens": lcp_toks,
                        "first_diff_offset": diff_off,
                        "snippet": cur_s[max(0, diff_off - 16) : diff_off + 32],
                    }
                )
            per_turn.append(round(h_t, 6))
            lcp_ratios.append(round(raw_ratio, 6))

        transitions = n - 1
        mean_hit = sum(per_turn) / float(transitions)
        mean_lcp = sum(lcp_ratios) / float(transitions)
        exact_rate = exact_hits / float(transitions)
        return PrefixStabilityReport(
            turn_count=n,
            exact_prefix_hits=exact_hits,
            exact_hit_rate=round(exact_rate, 6),
            lcp_token_reuse_ratio=round(mean_lcp, 6),
            mean_cache_hit_indicator=round(mean_hit, 6),
            per_turn_hit_indicators=tuple(per_turn),
            bust_events=tuple(busts),
            meets_stability_target=mean_hit >= self.stability_target,
            is_authorization_grant=False,
        )


class EffectiveCostCalculator:
    """Exact closed-form C_eff(t) billed-token economics calculator."""

    def compute(
        self,
        *,
        t_pre: int,
        h_t: float,
        rho_cache: float,
        t_dyn: int,
        omega_out: float,
        t_out: int,
        c_comp: float = 0.0,
    ) -> EffectiveCostBreakdown:
        t_pre_i = _require_non_neg_int("t_pre", t_pre)
        t_dyn_i = _require_non_neg_int("t_dyn", t_dyn)
        t_out_i = _require_non_neg_int("t_out", t_out)
        h_f = _require_finite_float("h_t", h_t)
        rho_f = _require_finite_float("rho_cache", rho_cache)
        omega_f = _require_finite_float("omega_out", omega_out)
        c_comp_f = _require_finite_float("c_comp", c_comp)

        if not (0.0 <= h_f <= 1.0):
            raise ValueError("h_t must lie in [0, 1]")
        if not (0.0 < rho_f <= 1.0):
            raise ValueError("rho_cache must lie in (0, 1]")
        if omega_f < 1.0:
            raise ValueError("omega_out must be >= 1.0")
        if c_comp_f < 0.0:
            raise ValueError("c_comp must be >= 0.0")

        prefix_cost = float(t_pre_i) * (h_f * rho_f + (1.0 - h_f))
        c_eff = prefix_cost + float(t_dyn_i) + omega_f * float(t_out_i) + c_comp_f
        return EffectiveCostBreakdown(
            t_pre=t_pre_i,
            h_t=h_f,
            rho_cache=rho_f,
            t_dyn=t_dyn_i,
            omega_out=omega_f,
            t_out=t_out_i,
            c_comp=c_comp_f,
            c_eff=c_eff,
            is_authorization_grant=False,
        )

    def break_even_turns(
        self,
        *,
        t_pre_old: int,
        t_pre_new: int,
        rho_cache: float,
        t_dyn_saved: float = 0.0,
    ) -> float:
        """Exact analytical turn count needed to amortize a one-time prefix rebuild."""
        old_i = _require_non_neg_int("t_pre_old", t_pre_old)
        new_i = _require_non_neg_int("t_pre_new", t_pre_new)
        rho_f = _require_finite_float("rho_cache", rho_cache)
        dyn_f = _require_finite_float("t_dyn_saved", t_dyn_saved)
        if not (0.0 < rho_f <= 1.0):
            raise ValueError("rho_cache must lie in (0, 1]")
        per_warm_turn_gain = (float(old_i) - float(new_i)) * rho_f + dyn_f
        if per_warm_turn_gain <= 0.0:
            return math.inf
        cold_miss_overhead = max(0.0, float(new_i) - float(old_i) * rho_f)
        if cold_miss_overhead == 0.0:
            return 1.0
        return 1.0 + cold_miss_overhead / per_warm_turn_gain


class CachePartitionCompiler:
    """Six-stage prefix-cache partitioner, economics comparator, and cache-bust admission governor."""

    def __init__(
        self,
        *,
        rho_cache: float = 0.10,
        omega_out: float = 4.0,
        block_tokens: int = 64,
        stability_target: float = 0.95,
    ) -> None:
        rho_f = _require_finite_float("rho_cache", rho_cache)
        omega_f = _require_finite_float("omega_out", omega_out)
        if not (0.0 < rho_f <= 1.0):
            raise ValueError("rho_cache must lie in (0, 1]")
        if omega_f < 1.0:
            raise ValueError("omega_out must be >= 1.0")
        self.rho_cache = rho_f
        self.omega_out = omega_f
        self.classifier = VolatilityClassifier()
        self.stability = PrefixStabilityAnalyzer(
            block_tokens=block_tokens,
            stability_target=stability_target,
        )
        self.cost_calc = EffectiveCostCalculator()

    def partition(self, segments: Sequence[PromptSegment]) -> CachePartitionPlan:
        prefix_rows: List[Tuple[int, int, PartitionedSegment]] = []
        suffix_rows: List[Tuple[int, int, PartitionedSegment]] = []
        quarantined_items: List[str] = []

        for idx, seg in enumerate(segments):
            part = self.classifier.classify_and_quarantine(seg)
            if part.extracted_volatile_tokens:
                for tok in part.extracted_volatile_tokens:
                    quarantined_items.append(f"{part.segment_id}:{tok}")
            if part.is_static:
                order_key = STATIC_TIER_ORDER.get(part.resolved_tier, 9)
                prefix_rows.append((order_key, idx, part))
            else:
                order_key = VOLATILE_TIER_ORDER.get(part.resolved_tier, 19)
                suffix_rows.append((order_key, idx, part))

        if quarantined_items:
            q_body = "Quarantined volatile metadata:\n" + "\n".join(quarantined_items)
            q_seg = PartitionedSegment(
                segment_id="__quarantined_volatile__",
                resolved_tier=TIER_VOLATILE_EPHEMERAL,
                is_static=False,
                sanitized_content=q_body,
                extracted_volatile_tokens=tuple(quarantined_items),
                token_count=estimate_tokens(q_body),
                content_hash=canonical_sha256(q_body),
                pinned=False,
                is_authorization_grant=False,
            )
            suffix_rows.append((VOLATILE_TIER_ORDER[TIER_VOLATILE_EPHEMERAL], len(segments), q_seg))

        prefix_rows.sort(key=lambda item: (item[0], item[1]))
        suffix_rows.sort(key=lambda item: (item[0], item[1]))

        prefix_segs = tuple(item[2] for item in prefix_rows)
        suffix_segs = tuple(item[2] for item in suffix_rows)
        prefix_text = "\n\n".join(s.sanitized_content for s in prefix_segs if s.sanitized_content)
        suffix_text = "\n\n".join(s.sanitized_content for s in suffix_segs if s.sanitized_content)

        return CachePartitionPlan(
            prefix_segments=prefix_segs,
            suffix_segments=suffix_segs,
            prefix_text=prefix_text,
            suffix_text=suffix_text,
            prefix_tokens=estimate_tokens(prefix_text),
            suffix_tokens=estimate_tokens(suffix_text),
            prefix_hash=canonical_sha256(prefix_text),
            quarantined_volatile_count=len(quarantined_items),
            is_authorization_grant=False,
        )

    def compile_and_admit(
        self,
        baseline_segments: Sequence[PromptSegment],
        candidate_segments: Sequence[PromptSegment],
        *,
        prior_prefix_hash: Optional[str] = None,
        t_out_baseline: int = 512,
        t_out_candidate: int = 512,
        c_comp: float = 0.0,
        risk_drop: float = 0.0,
        context_limit_tokens: Optional[int] = None,
    ) -> CacheAdmissionDecision:
        if isinstance(risk_drop, bool):
            raise ValueError("risk_drop must not be bool")
        if context_limit_tokens is not None and (isinstance(context_limit_tokens, bool) or not isinstance(context_limit_tokens, int)):
            raise ValueError("context_limit_tokens must be int or None")

        base_plan = self.partition(baseline_segments)
        cand_plan = self.partition(candidate_segments)
        ref_hash = prior_prefix_hash if prior_prefix_hash is not None else base_plan.prefix_hash
        prefix_intact = (
            cand_plan.prefix_hash == ref_hash
            and (prior_prefix_hash is not None or cand_plan.prefix_tokens == base_plan.prefix_tokens)
        )

        # Verify all pinned baseline segments survive in candidate with identical sanitized content_hash
        cand_by_id = {
            seg.segment_id: seg
            for seg in (cand_plan.prefix_segments + cand_plan.suffix_segments)
        }
        dropped_pinned: List[str] = []
        for bseg in base_plan.prefix_segments + base_plan.suffix_segments:
            if bseg.pinned:
                cseg = cand_by_id.get(bseg.segment_id)
                if cseg is None or cseg.content_hash != bseg.content_hash:
                    dropped_pinned.append(bseg.segment_id)

        h_t_base = 1.0 if (base_plan.prefix_tokens > 0 and base_plan.prefix_hash == ref_hash) else 0.0

        if prefix_intact and cand_plan.prefix_tokens > 0:
            h_t_cand = 1.0
        elif cand_plan.prefix_tokens == 0:
            h_t_cand = 0.0
        elif prior_prefix_hash is not None and base_plan.prefix_hash != prior_prefix_hash:
            h_t_cand = 0.0
        else:
            ref_plan = base_plan
            h_t_cand = self.stability.evaluate_window([ref_plan, cand_plan]).mean_cache_hit_indicator

        base_cost = self.cost_calc.compute(
            t_pre=base_plan.prefix_tokens,
            h_t=h_t_base,
            rho_cache=self.rho_cache,
            t_dyn=base_plan.suffix_tokens,
            omega_out=self.omega_out,
            t_out=t_out_baseline,
            c_comp=0.0,
        )
        cand_cost = self.cost_calc.compute(
            t_pre=cand_plan.prefix_tokens,
            h_t=h_t_cand,
            rho_cache=self.rho_cache,
            t_dyn=cand_plan.suffix_tokens,
            omega_out=self.omega_out,
            t_out=t_out_candidate,
            c_comp=c_comp,
        )

        delta_c_eff = cand_cost.c_eff - base_cost.c_eff
        denom = max(1e-9, base_cost.c_eff)
        savings_ratio = (base_cost.c_eff - cand_cost.c_eff) / denom
        overflow_sla = (
            context_limit_tokens is not None
            and context_limit_tokens > 0
            and base_plan.total_tokens > context_limit_tokens
            and cand_plan.total_tokens <= context_limit_tokens
        )

        if dropped_pinned:
            return CacheAdmissionDecision(
                accepted=False,
                action="REJECT_PINNED_DROP",
                reason=f"pinned_segments_dropped_or_mutated:{','.join(dropped_pinned)}",
                prefix_intact=prefix_intact,
                overflow_sla_active=overflow_sla,
                risk_drop=float(len(dropped_pinned)) if not math.isfinite(float(risk_drop)) else max(float(risk_drop), float(len(dropped_pinned))),
                c_eff_baseline=base_cost.c_eff,
                c_eff_candidate=cand_cost.c_eff,
                delta_c_eff=delta_c_eff,
                net_savings_ratio=savings_ratio,
                candidate_plan=cand_plan,
                is_authorization_grant=False,
            )

        if not math.isfinite(float(risk_drop)) or float(risk_drop) != 0.0:
            return CacheAdmissionDecision(
                accepted=False,
                action="REJECT_RISK_DROP",
                reason=f"non_zero_or_invalid_risk_drop:{risk_drop}",
                prefix_intact=prefix_intact,
                overflow_sla_active=overflow_sla,
                risk_drop=float(risk_drop) if math.isfinite(float(risk_drop)) else math.inf,
                c_eff_baseline=base_cost.c_eff,
                c_eff_candidate=cand_cost.c_eff,
                delta_c_eff=delta_c_eff,
                net_savings_ratio=savings_ratio,
                candidate_plan=cand_plan,
                is_authorization_grant=False,
            )

        if not prefix_intact and not overflow_sla:
            return CacheAdmissionDecision(
                accepted=False,
                action="REJECT_CACHE_BUST",
                reason="static_prefix_hash_mutated_without_overflow_sla",
                prefix_intact=False,
                overflow_sla_active=False,
                risk_drop=0.0,
                c_eff_baseline=base_cost.c_eff,
                c_eff_candidate=cand_cost.c_eff,
                delta_c_eff=delta_c_eff,
                net_savings_ratio=savings_ratio,
                candidate_plan=cand_plan,
                is_authorization_grant=False,
            )

        if delta_c_eff >= 0.0 and not overflow_sla:
            return CacheAdmissionDecision(
                accepted=False,
                action="REJECT_COST_INCREASE",
                reason=f"delta_c_eff_non_negative:{delta_c_eff:.4f}",
                prefix_intact=prefix_intact,
                overflow_sla_active=False,
                risk_drop=0.0,
                c_eff_baseline=base_cost.c_eff,
                c_eff_candidate=cand_cost.c_eff,
                delta_c_eff=delta_c_eff,
                net_savings_ratio=savings_ratio,
                candidate_plan=cand_plan,
                is_authorization_grant=False,
            )

        if overflow_sla:
            return CacheAdmissionDecision(
                accepted=True,
                action="ADMIT_OVERFLOW_SLA",
                reason="context_limit_overflow_sla_resolved_with_zero_risk_drop",
                prefix_intact=prefix_intact,
                overflow_sla_active=True,
                risk_drop=0.0,
                c_eff_baseline=base_cost.c_eff,
                c_eff_candidate=cand_cost.c_eff,
                delta_c_eff=delta_c_eff,
                net_savings_ratio=savings_ratio,
                candidate_plan=cand_plan,
                is_authorization_grant=False,
            )

        return CacheAdmissionDecision(
            accepted=True,
            action="ADMIT_COMPRESSED",
            reason="prefix_preserved_c_eff_strictly_reduced",
            prefix_intact=True,
            overflow_sla_active=False,
            risk_drop=0.0,
            c_eff_baseline=base_cost.c_eff,
            c_eff_candidate=cand_cost.c_eff,
            delta_c_eff=delta_c_eff,
            net_savings_ratio=savings_ratio,
            candidate_plan=cand_plan,
            is_authorization_grant=False,
        )
