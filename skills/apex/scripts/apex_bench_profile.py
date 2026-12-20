#!/usr/bin/env python3
"""Deterministic N=100 paired latency & memory profiler for APEX INFINITY CLIs and Omega OS."""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

SCRIPTS_DIR = Path(__file__).resolve().parent


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    n = len(sorted_vals)
    if n == 0:
        return 0.0
    if n == 1:
        return float(sorted_vals[0])
    pos = max(0.0, min(1.0, float(q))) * float(n - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - float(lo)
    return float(sorted_vals[lo]) * (1.0 - frac) + float(sorted_vals[hi]) * frac


def compute_stats(samples_ms: Sequence[float], *, warmup: int = 0) -> Dict[str, Any]:
    vals = [float(x) for x in samples_ms if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(float(x))]
    if not vals:
        return {
            "n": 0,
            "warmup": int(warmup),
            "min_ms": 0.0,
            "p25_ms": 0.0,
            "p50_ms": 0.0,
            "p75_ms": 0.0,
            "iqr_ms": 0.0,
            "p95_ms": 0.0,
            "max_ms": 0.0,
            "mean_ms": 0.0,
        }
    s = sorted(vals)
    p25 = _percentile(s, 0.25)
    p50 = _percentile(s, 0.50)
    p75 = _percentile(s, 0.75)
    p95 = _percentile(s, 0.95)
    return {
        "n": len(s),
        "warmup": int(warmup),
        "min_ms": round(s[0], 4),
        "p25_ms": round(p25, 4),
        "p50_ms": round(p50, 4),
        "p75_ms": round(p75, 4),
        "iqr_ms": round(max(0.0, p75 - p25), 4),
        "p95_ms": round(p95, 4),
        "max_ms": round(s[-1], 4),
        "mean_ms": round(statistics.fmean(s), 4),
    }


def _time_callable(fn: Callable[[], Any], *, n: int, warmup: int) -> Dict[str, Any]:
    for _ in range(max(0, int(warmup))):
        fn()
    samples: List[float] = []
    for _ in range(max(1, int(n))):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return compute_stats(samples, warmup=warmup)


def default_cli_targets(scripts_dir: Optional[Path] = None) -> Dict[str, List[str]]:
    sd = (scripts_dir or SCRIPTS_DIR).resolve()
    py = sys.executable
    return {
        "apex-kernel --help": [py, "-B", str(sd / "apex-kernel.py"), "--help"],
        "apex-kernel contract R0": [py, "-B", str(sd / "apex-kernel.py"), "contract", "--id", "R0"],
        "apex-eval --help": [py, "-B", str(sd / "apex-eval.py"), "--help"],
        "apex-journal --help": [py, "-B", str(sd / "apex-journal.py"), "--help"],
        "apex-learn --help": [py, "-B", str(sd / "apex-learn.py"), "--help"],
        "apex-ml --help": [py, "-B", str(sd / "apex-ml.py"), "--help"],
        "apex-cetie --help": [py, "-B", str(sd / "apex-cetie.py"), "--help"],
        "coordinator --help": [py, "-B", str(sd / "omega" / "coordinator.py"), "--help"],
    }


def profile_cli(
    targets: Optional[Dict[str, List[str]]] = None,
    *,
    n: int = 100,
    warmup: int = 10,
) -> Dict[str, Dict[str, Any]]:
    cmds = targets or default_cli_targets()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    results: Dict[str, Dict[str, Any]] = {}
    for label, cmd in cmds.items():
        script_path = Path(cmd[2]) if len(cmd) > 2 else None
        if script_path is not None and not script_path.exists():
            continue

        def _invoke(c: List[str] = cmd) -> None:
            subprocess.run(
                c,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

        results[label] = _time_callable(_invoke, n=n, warmup=warmup)
    return results


def profile_inprocess(*, n: int = 100, warmup: int = 10) -> Dict[str, Dict[str, Any]]:
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    from omega.v35_os import V35TokenEconomyOS  # noqa: E402
    from omega.v40_os import V40ApexOmniOS  # noqa: E402

    with tempfile.TemporaryDirectory() as td:
        db = str(Path(td) / "bench_v22.db")
        ld = str(Path(td) / "bench_ledger.jsonl")

        t0 = time.perf_counter()
        v35 = V35TokenEconomyOS(db_path=db, ledger_path=ld)
        v35_init_ms = (time.perf_counter() - t0) * 1000.0
        v34 = v35.v34

        t1 = time.perf_counter()
        v40 = V40ApexOmniOS(db_path=db, ledger_path=ld)
        v40_init_ms = (time.perf_counter() - t1) * 1000.0

        res = {
            "v34_reflex": _time_callable(
                lambda: v34.orchestrate_v34_synthesis(
                    task_id="bench-r0",
                    objective="ping",
                    complexity="simple",
                    risk="R0",
                    uncertainty=0.1,
                    reversible=True,
                    authorized=True,
                ),
                n=n,
                warmup=warmup,
            ),
            "v35_reflex": _time_callable(
                lambda: v35.execute_token_optimal_cycle(
                    task_id="bench-r0",
                    objective="ping",
                    complexity="simple",
                    risk="R0",
                    uncertainty=0.1,
                    reversible=True,
                    authorized=True,
                ),
                n=n,
                warmup=warmup,
            ),
            "v40_reflex": _time_callable(
                lambda: v40.orchestrate_v40(
                    task_id="bench-r0",
                    objective="ping",
                    complexity="simple",
                    risk="R0",
                    uncertainty=0.1,
                    reversible=True,
                    authorized=True,
                ),
                n=n,
                warmup=warmup,
            ),
            "v35_delib_pack": _time_callable(
                lambda: v35.pack_context(
                    files_by_path={"a.py": "def add(x: int, y: int) -> int:\n    return x + y\n"},
                    pinned_symbols=("a.py:add",),
                    token_budget=400,
                ),
                n=max(10, min(n, 25)),
                warmup=min(warmup, 3),
            ),
            "os_init": {
                "n": 1,
                "warmup": 0,
                "v35_init_ms": round(v35_init_ms, 4),
                "v40_init_ms": round(v40_init_ms, 4),
                "p50_ms": round(v35_init_ms + v40_init_ms, 4),
            },
        }
    return res


def compare_profiles(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    diff: Dict[str, Any] = {"cli": {}, "inproc": {}, "is_authorization_grant": False}
    for section in ("cli", "inproc"):
        b_sec = before.get(section, {})
        a_sec = after.get(section, {})
        if not isinstance(b_sec, dict) or not isinstance(a_sec, dict):
            continue
        for key, b_stats in b_sec.items():
            if key not in a_sec or not isinstance(b_stats, dict) or not isinstance(a_sec[key], dict):
                continue
            b_p50 = float(b_stats.get("p50_ms", 0.0))
            a_p50 = float(a_sec[key].get("p50_ms", 0.0))
            delta = a_p50 - b_p50
            pct = ((b_p50 - a_p50) / b_p50 * 100.0) if b_p50 > 0.0 else 0.0
            diff[section][key] = {
                "before_p50_ms": round(b_p50, 4),
                "after_p50_ms": round(a_p50, 4),
                "delta_ms": round(delta, 4),
                "speedup_pct": round(pct, 2),
            }
    return diff


def run_full_profile(
    *,
    n_cli: int = 100,
    warmup_cli: int = 10,
    n_inproc: int = 100,
    warmup_inproc: int = 10,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "ok": True,
        "python": sys.version.split()[0],
        "n_cli": int(n_cli),
        "warmup_cli": int(warmup_cli),
        "n_inproc": int(n_inproc),
        "warmup_inproc": int(warmup_inproc),
        "cli": profile_cli(n=n_cli, warmup=warmup_cli),
        "inproc": profile_inprocess(n=n_inproc, warmup=warmup_inproc),
        "is_authorization_grant": False,
    }
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="APEX INFINITY Deterministic Latency Profiler")
    ap.add_argument("--n-cli", type=int, default=100)
    ap.add_argument("--warmup-cli", type=int, default=10)
    ap.add_argument("--n-inproc", type=int, default=100)
    ap.add_argument("--warmup-inproc", type=int, default=10)
    ap.add_argument("--output", default="", help="Optional path to write JSON benchmark artifact")
    ap.add_argument("--compare-baseline", default="", help="Optional frozen baseline JSON for paired diff")
    ap.add_argument("--compact", "-c", action="store_true")
    args = ap.parse_args(argv)

    if args.n_cli < 1 or args.n_inproc < 1 or args.warmup_cli < 0 or args.warmup_inproc < 0:
        print(json.dumps({"ok": False, "error": "invalid_iteration_counts", "is_authorization_grant": False}))
        return 2

    out_p = Path(args.output) if args.output else None
    rep = run_full_profile(
        n_cli=args.n_cli,
        warmup_cli=args.warmup_cli,
        n_inproc=args.n_inproc,
        warmup_inproc=args.warmup_inproc,
        output_path=out_p,
    )
    if args.compare_baseline:
        bp = Path(args.compare_baseline)
        if not bp.is_file():
            print(json.dumps({"ok": False, "error": f"missing_baseline:{bp}", "is_authorization_grant": False}))
            return 2
        rep["paired_comparison"] = compare_profiles(json.loads(bp.read_text(encoding="utf-8")), rep)

    if args.compact:
        print(json.dumps(rep, separators=(",", ":")))
    else:
        print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
