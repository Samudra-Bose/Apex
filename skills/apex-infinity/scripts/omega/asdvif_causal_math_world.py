"""V29 ASD-VIF Pillars III, IV & V: Causal Discovery (Partial-Correlation + Backdoor ATE/CATE +
Confounder Sensitivity), Mathematical Discovery & OS Process-Isolated Sandbox (python3 -I + rlimits),
and Predictive Scientific World Models with Split Conformal Prediction Intervals.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import selectors
import subprocess
import sys
import time
from dataclasses import asdict
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from .clof_experiments_eval import SafePolicyPromotion
from .gpsdf_synthesis_proof import SandboxViolation, TheoremProofEngine, _validate_sandbox_ast
from .gwsif_world_dynamics import DynamicCausalWorld
from .pcif_situation_causal import PCIFCausalTemporalEngine

MATHEMATICAL_EPISTEMIC_STATUSES = frozenset({
    "CONJECTURE",
    "EMPIRICALLY_TESTED",
    "NUMERICALLY_VERIFIED",
    "MATHEMATICALLY_ESTABLISHED",
    "FORMALLY_CHECKED_PROOF",
    "DISPROVED_WITH_COUNTEREXAMPLE",
})


class CausalDiscoveryAssuranceEngine:
    """Constraint-based partial-corr discovery, stratified backdoor ATE/CATE & sensitivity analysis."""

    def __init__(self, pcif_causal: Optional[PCIFCausalTemporalEngine] = None) -> None:
        self.pcif_causal = pcif_causal or PCIFCausalTemporalEngine(DynamicCausalWorld())

    @staticmethod
    def _corr(xs: List[float], ys: List[float]) -> float:
        n = len(xs)
        if n < 3:
            return 0.0
        mx, my = sum(xs) / n, sum(ys) / n
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        vx = sum((x - mx) ** 2 for x in xs)
        vy = sum((y - my) ** 2 for y in ys)
        den = math.sqrt(vx * vy)
        return cov / den if den > 1e-12 else 0.0

    def discover_triad_pattern(
        self,
        *,
        samples: List[Dict[str, float]],
        x_var: str,
        y_var: str,
        z_var: str,
        indep_thresh: float = 0.15,
    ) -> Dict[str, Any]:
        """Distinguishes chain/fork (corr(X,Y|Z)~0) vs collider (corr(X,Y)~0, corr(X,Y|Z)!=0)."""
        xs = [float(s[x_var]) for s in samples]
        ys = [float(s[y_var]) for s in samples]
        zs = [float(s[z_var]) for s in samples]
        r_xy = self._corr(xs, ys)
        r_xz = self._corr(xs, zs)
        r_yz = self._corr(ys, zs)
        denom = math.sqrt(max(1e-12, (1.0 - r_xz ** 2) * (1.0 - r_yz ** 2)))
        r_xy_z = (r_xy - r_xz * r_yz) / denom

        if abs(r_xy) > indep_thresh and abs(r_xy_z) <= indep_thresh:
            structure = "CHAIN_OR_FORK"
        elif abs(r_xy) <= indep_thresh and abs(r_xy_z) > indep_thresh:
            structure = "COLLIDER"
        else:
            structure = "DIRECT_OR_UNRESOLVED"

        return {
            "structure": structure,
            "corr_xy": round(r_xy, 6),
            "partial_corr_xy_given_z": round(r_xy_z, 6),
            "note": "conditional_independence_suggests_topology_not_standalone_proof",
        }

    def estimate_stratified_ate(
        self,
        *,
        samples: List[Dict[str, Any]],
        treatment_var: str,
        outcome_var: str,
        confounder_var: Optional[str],
        backdoor_satisfied: bool,
        confounder_bias_gamma: float = 0.05,
    ) -> Dict[str, Any]:
        """Stratified backdoor ATE + CATE + sensitivity to unobserved confounding."""
        if not backdoor_satisfied or not samples:
            return {
                "identified": False,
                "status": "UNIDENTIFIABLE_CAUSAL_EFFECT",
                "reason": "backdoor_criterion_unmet_or_empty_samples",
            }

        strata: Dict[Any, List[Dict[str, Any]]] = {}
        for row in samples:
            key = row.get(confounder_var, "all") if confounder_var else "all"
            strata.setdefault(key, []).append(row)

        n_total = len(samples)
        weighted_ate = 0.0
        cate_by_stratum: Dict[str, float] = {}
        valid_strata = 0

        for sk, grp in strata.items():
            treated = [float(r[outcome_var]) for r in grp if int(r[treatment_var]) == 1]
            ctrl = [float(r[outcome_var]) for r in grp if int(r[treatment_var]) == 0]
            if not treated or not ctrl:
                continue
            cate = (sum(treated) / len(treated)) - (sum(ctrl) / len(ctrl))
            cate_by_stratum[str(sk)] = round(cate, 6)
            weighted_ate += (len(grp) / n_total) * cate
            valid_strata += 1

        if valid_strata == 0:
            return {"identified": False, "status": "UNIDENTIFIABLE_CAUSAL_EFFECT", "reason": "positivity_violated"}

        ate = round(weighted_ate, 6)
        lo_sens = round(ate - abs(confounder_bias_gamma), 6)
        hi_sens = round(ate + abs(confounder_bias_gamma), 6)
        sign_stable = (lo_sens * hi_sens) > 0.0
        return {
            "identified": True,
            "ate": ate,
            "cate_by_stratum": cate_by_stratum,
            "sensitivity_interval": (lo_sens, hi_sens),
            "robust_to_confounder_gamma": sign_stable,
            "identification_assumptions": ["positivity", "conditional_exchangeability_on_stratum"],
        }


class ProcessIsolatedSandbox:
    """Executes AST-validated functions inside an isolated python3 -I subprocess with OS rlimits."""

    def __init__(self, *, cpu_limit_s: int = 1, as_limit_mb: int = 256, timeout_s: float = 3.0) -> None:
        self.cpu_limit_s = max(1, cpu_limit_s)
        self.as_limit_bytes = max(64, as_limit_mb) * 1024 * 1024
        self.timeout_s = float(timeout_s)

    def execute(
        self,
        *,
        source_code: str,
        fn_name: str,
        inputs: List[Tuple[Any, ...]],
        authorized: bool = False,
    ) -> Dict[str, Any]:
        if authorized is not True:
            raise SandboxViolation("sandbox_execution_requires_explicit_authorization")
        # Step 1: Static AST allowlist pre-check
        _validate_sandbox_ast(source_code, fn_name)

        # Step 2: Run inside isolated python3 -I process with RLIMIT_CPU & RLIMIT_AS & empty env
        runner = (
            "import json, resource, sys\n"
            f"resource.setrlimit(resource.RLIMIT_CPU, ({self.cpu_limit_s}, {self.cpu_limit_s}))\n"
            f"resource.setrlimit(resource.RLIMIT_AS, ({self.as_limit_bytes}, {self.as_limit_bytes}))\n"
            "payload = json.loads(sys.stdin.read())\n"
            "safe_builtins = {'abs': abs, 'min': min, 'max': max, 'len': len, 'sum': sum, 'round': round, 'int': int, 'float': float, 'range': range}\n"
            "ns = {}\n"
            "exec(compile(payload['source'], '<isolated_sandbox>', 'exec'), {'__builtins__': safe_builtins}, ns)\n"
            "fn = ns[payload['fn_name']]\n"
            "outs = [fn(*args) for args in payload['inputs']]\n"
            "print(json.dumps({'ok': True, 'outputs': outs}))\n"
        )
        req = json.dumps({"source": source_code, "fn_name": fn_name, "inputs": inputs})
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-c", runner],
                input=req,
                capture_output=True,
                text=True,
                env={},
                timeout=self.timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            raise SandboxViolation("sandbox_process_timeout_exceeded") from exc

        if proc.returncode != 0:
            raise SandboxViolation(f"sandbox_process_failed:{proc.stderr.strip()[:200]}")
        data = json.loads(proc.stdout.strip())
        return {"process_isolated": True, "outputs": data["outputs"], "authorized_used": True}

    def execute_status(
        self,
        *,
        source_code: str,
        fn_name: str,
        inputs: List[Tuple[Any, ...]],
        authorized: bool = False,
    ) -> Dict[str, Any]:
        """Evaluate inputs inside one isolated python3 -I -S subprocess returning per-input {ok, output/error}."""
        if authorized is not True:
            raise SandboxViolation("sandbox_execution_requires_explicit_authorization")
        _validate_sandbox_ast(source_code, fn_name)

        runner = (
            "import json, resource, sys\n"
            f"resource.setrlimit(resource.RLIMIT_CPU, ({self.cpu_limit_s}, {self.cpu_limit_s}))\n"
            f"resource.setrlimit(resource.RLIMIT_AS, ({self.as_limit_bytes}, {self.as_limit_bytes}))\n"
            "payload = json.loads(sys.stdin.read())\n"
            "safe_builtins = {'abs': abs, 'min': min, 'max': max, 'len': len, 'sum': sum, 'round': round, 'int': int, 'float': float, 'range': range}\n"
            "ns = {}\n"
            "exec(compile(payload['source'], '<isolated_sandbox>', 'exec'), {'__builtins__': safe_builtins}, ns)\n"
            "fn = ns[payload['fn_name']]\n"
            "parts = []\n"
            "for args in payload['inputs']:\n"
            "    try:\n"
            "        val = fn(*args)\n"
            "        parts.append(json.dumps({'ok': True, 'output': val}))\n"
            "    except Exception as exc:\n"
            "        tb = exc.__traceback__\n"
            "        sb_line = None\n"
            "        while tb is not None:\n"
            "            if tb.tb_frame.f_code.co_filename == '<isolated_sandbox>':\n"
            "                sb_line = tb.tb_lineno\n"
            "            tb = tb.tb_next\n"
            "        msg = f'{type(exc).__name__}: {exc}'\n"
            "        if sb_line is not None:\n"
            "            msg = f'File \"<isolated_sandbox>\", line {sb_line}: {msg}'\n"
            "        parts.append(json.dumps({'ok': False, 'error': msg[:200]}))\n"
            "print('{\"ok\":true,\"results\":[' + ','.join(parts) + ']}')\n"
        )
        req = json.dumps({"source": source_code, "fn_name": fn_name, "inputs": inputs})
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", "-c", runner],
                input=req,
                capture_output=True,
                text=True,
                env={},
                timeout=self.timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            raise SandboxViolation("sandbox_process_timeout_exceeded") from exc

        if proc.returncode != 0:
            raise SandboxViolation(f"sandbox_process_failed:{proc.stderr.strip()[:200]}")
        data = json.loads(proc.stdout.strip())
        return {"process_isolated": True, "results": data["results"], "authorized_used": True}

    @staticmethod
    def _encode_wire(obj: Any) -> Any:
        if obj is None or isinstance(obj, (bool, int, str)):
            return obj
        if isinstance(obj, float):
            if math.isnan(obj):
                return {"__apex_t": "float", "v": "nan"}
            if math.isinf(obj):
                return {"__apex_t": "float", "v": "inf" if obj > 0 else "-inf"}
            return obj
        if isinstance(obj, tuple):
            return {"__apex_t": "tuple", "v": [ProcessIsolatedSandbox._encode_wire(x) for x in obj]}
        if isinstance(obj, set):
            return {"__apex_t": "set", "v": [ProcessIsolatedSandbox._encode_wire(x) for x in obj]}
        if isinstance(obj, list):
            return [ProcessIsolatedSandbox._encode_wire(x) for x in obj]
        if isinstance(obj, dict):
            return {str(k): ProcessIsolatedSandbox._encode_wire(v) for k, v in obj.items()}
        raise TypeError(f"unsupported_sandbox_wire_type:{type(obj).__name__}")

    @staticmethod
    def _decode_wire(obj: Any) -> Any:
        if isinstance(obj, dict):
            tag = obj.get("__apex_t")
            if tag == "float":
                return float(obj["v"])
            if tag == "tuple":
                return tuple(ProcessIsolatedSandbox._decode_wire(x) for x in obj["v"])
            if tag == "set":
                return {ProcessIsolatedSandbox._decode_wire(x) for x in obj["v"]}
            return {k: ProcessIsolatedSandbox._decode_wire(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [ProcessIsolatedSandbox._decode_wire(x) for x in obj]
        return obj

    @contextlib.contextmanager
    def open_callable(
        self,
        *,
        source_code: str,
        fn_name: str,
        authorized: bool = False,
        extended_builtins: bool = False,
    ) -> Iterator[Callable[..., Any]]:
        """Yield an isolated subprocess proxy callable guarded by rlimits and wall timeout."""
        if authorized is not True:
            raise SandboxViolation("sandbox_execution_requires_explicit_authorization")
        _validate_sandbox_ast(source_code, fn_name)

        runner = (
            "import json, math, resource, sys\n"
            f"resource.setrlimit(resource.RLIMIT_CPU, ({self.cpu_limit_s}, {self.cpu_limit_s}))\n"
            f"resource.setrlimit(resource.RLIMIT_AS, ({self.as_limit_bytes}, {self.as_limit_bytes}))\n"
            "def _enc(o):\n"
            "    if o is None or isinstance(o, (bool, int, str)): return o\n"
            "    if isinstance(o, float):\n"
            "        if math.isnan(o): return {'__apex_t': 'float', 'v': 'nan'}\n"
            "        if math.isinf(o): return {'__apex_t': 'float', 'v': 'inf' if o > 0 else '-inf'}\n"
            "        return o\n"
            "    if isinstance(o, tuple): return {'__apex_t': 'tuple', 'v': [_enc(x) for x in o]}\n"
            "    if isinstance(o, set): return {'__apex_t': 'set', 'v': [_enc(x) for x in o]}\n"
            "    if isinstance(o, list): return [_enc(x) for x in o]\n"
            "    if isinstance(o, dict): return {str(k): _enc(v) for k, v in o.items()}\n"
            "    raise TypeError(type(o).__name__)\n"
            "def _dec(o):\n"
            "    if isinstance(o, dict):\n"
            "        t = o.get('__apex_t')\n"
            "        if t == 'float': return float(o['v'])\n"
            "        if t == 'tuple': return tuple(_dec(x) for x in o['v'])\n"
            "        if t == 'set': return {_dec(x) for x in o['v']}\n"
            "        return {k: _dec(v) for k, v in o.items()}\n"
            "    if isinstance(o, list): return [_dec(x) for x in o]\n"
            "    return o\n"
            "safe_builtins = {'abs': abs, 'min': min, 'max': max, 'len': len, 'sum': sum, 'round': round, 'int': int, 'float': float, 'range': range}\n"
            "if " + ("True" if extended_builtins else "False") + ":\n"
            "    safe_builtins.update({'str': str, 'bool': bool, 'list': list, 'dict': dict, 'set': set, 'tuple': tuple, 'enumerate': enumerate, 'sorted': sorted, 'ValueError': ValueError, 'TypeError': TypeError, 'ZeroDivisionError': ZeroDivisionError})\n"
            "init_line = sys.stdin.readline()\n"
            "init = json.loads(init_line)\n"
            "ns = {}\n"
            "exec(compile(init['source'], '<isolated_sandbox>', 'exec'), {'__builtins__': safe_builtins}, ns)\n"
            "fn = ns[init['fn_name']]\n"
            "sys.stdout.write(json.dumps({'ready': True}) + '\\n')\n"
            "sys.stdout.flush()\n"
            "for raw in sys.stdin:\n"
            "    if not raw.strip(): continue\n"
            "    req = json.loads(raw)\n"
            "    try:\n"
            "        val = fn(*_dec(req.get('args', [])), **_dec(req.get('kwargs', {})))\n"
            "        sys.stdout.write(json.dumps({'ok': True, 'value': _enc(val)}, allow_nan=False) + '\\n')\n"
            "    except (ArithmeticError, LookupError, TypeError, ValueError, RuntimeError, AttributeError, NameError, RecursionError) as exc:\n"
            "        sys.stdout.write(json.dumps({'ok': False, 'exc': type(exc).__name__, 'msg': str(exc)[:200]}) + '\\n')\n"
            "    sys.stdout.flush()\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-u", "-c", runner],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={},
        )
        if proc.stdin is None or proc.stdout is None or proc.stderr is None:
            proc.kill()
            proc.wait()
            raise SandboxViolation("sandbox_pipe_init_failed")

        out_fd = proc.stdout.fileno()
        buf = bytearray()
        sel = selectors.DefaultSelector()
        sel.register(out_fd, selectors.EVENT_READ)

        def _read_json_line() -> Dict[str, Any]:
            deadline = time.monotonic() + self.timeout_s
            while True:
                nl = buf.find(b"\n")
                if nl >= 0:
                    line_bytes = bytes(buf[:nl])
                    del buf[: nl + 1]
                    return dict(json.loads(line_bytes.decode("utf-8")))
                rem = deadline - time.monotonic()
                if rem <= 0.0:
                    raise SandboxViolation("sandbox_process_timeout_exceeded")
                events = sel.select(timeout=rem)
                if not events:
                    raise SandboxViolation("sandbox_process_timeout_exceeded")
                chunk = os.read(out_fd, 65536)
                if not chunk:
                    err_txt = proc.stderr.read().decode("utf-8", errors="replace").strip()[:200] if proc.stderr else ""
                    raise SandboxViolation(f"sandbox_process_terminated:{err_txt}")
                buf.extend(chunk)

        _exc_map: Dict[str, type[Exception]] = {
            "ZeroDivisionError": ZeroDivisionError,
            "ValueError": ValueError,
            "TypeError": TypeError,
            "IndexError": IndexError,
            "KeyError": KeyError,
            "OverflowError": OverflowError,
            "RecursionError": RecursionError,
            "AttributeError": AttributeError,
            "NameError": NameError,
            "ArithmeticError": ArithmeticError,
            "LookupError": LookupError,
            "RuntimeError": RuntimeError,
        }

        try:
            init_bytes = (json.dumps({"source": source_code, "fn_name": fn_name}) + "\n").encode("utf-8")
            proc.stdin.write(init_bytes)
            proc.stdin.flush()
            ready_msg = _read_json_line()
            if not ready_msg.get("ready"):
                raise SandboxViolation("sandbox_worker_not_ready")

            def _proxy(*args: Any, **kwargs: Any) -> Any:
                try:
                    req_bytes = (
                        json.dumps(
                            {"args": self._encode_wire(list(args)), "kwargs": self._encode_wire(dict(kwargs))},
                            allow_nan=False,
                        )
                        + "\n"
                    ).encode("utf-8")
                    proc.stdin.write(req_bytes)
                    proc.stdin.flush()
                except (BrokenPipeError, OSError) as exc:
                    raise SandboxViolation(f"sandbox_write_failed:{exc}") from exc
                resp = _read_json_line()
                if resp.get("ok"):
                    return self._decode_wire(resp.get("value"))
                exc_cls = _exc_map.get(str(resp.get("exc", "RuntimeError")), RuntimeError)
                raise exc_cls(str(resp.get("msg", "sandbox_call_error")))

            yield _proxy
        finally:
            try:
                sel.unregister(out_fd)
            except (KeyError, ValueError):
                pass
            sel.close()
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
            if proc.poll() is None:
                proc.kill()
            proc.wait()


class MathematicalDiscoveryVerifier:
    """Extends TheoremProofEngine strictly separating Conjecture vs Empirical vs Formal Proof."""

    def __init__(self, prover: Optional[TheoremProofEngine] = None) -> None:
        self.prover = prover or TheoremProofEngine()

    def classify_finding(
        self,
        *,
        theorem_id: str,
        statement: str,
        mode: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if mode == "finite_exhaustive":
            res = self.prover.prove_finite_exhaustive(
                theorem_id=theorem_id,
                statement=statement,
                domain=payload["domain"],
                predicate=payload["predicate"],
            )
            ep_status = "DISPROVED_WITH_COUNTEREXAMPLE" if res.status == "DISPROVED" else "FORMALLY_CHECKED_PROOF"
            return {"epistemic_status": ep_status, "result": asdict(res)}
        if mode == "polynomial_identity":
            res = self.prover.prove_polynomial_identity(
                theorem_id=theorem_id,
                statement=statement,
                lhs_coeffs=payload["lhs"],
                rhs_coeffs=payload["rhs"],
            )
            ep_status = "DISPROVED_WITH_COUNTEREXAMPLE" if res.status == "DISPROVED" else "MATHEMATICALLY_ESTABLISHED"
            return {"epistemic_status": ep_status, "result": asdict(res)}
        if mode == "sample_check":
            res = self.prover.test_conjecture(
                theorem_id=theorem_id,
                statement=statement,
                samples=payload["samples"],
                predicate=payload["predicate"],
            )
            ep_status = "DISPROVED_WITH_COUNTEREXAMPLE" if res.status == "DISPROVED" else "EMPIRICALLY_TESTED"
            return {"epistemic_status": ep_status, "result": asdict(res)}
        return {"epistemic_status": "CONJECTURE", "result": {"statement": statement}}


class PredictiveScientificWorldEngine:
    """Distribution-free Split Conformal Prediction Intervals & governed model lifecycle."""

    def __init__(self, policy_id: str = "world_scientific_model", incumbent_version: str = "29.0") -> None:
        self.promotion = SafePolicyPromotion(policy_id=policy_id, incumbent_version=incumbent_version)

    @staticmethod
    def split_conformal_radius(cal_abs_residuals: List[float], alpha: float = 0.1) -> float:
        """Finite-sample valid split conformal quantile at ceil((n+1)*(1-alpha))/n."""
        if not cal_abs_residuals:
            raise ValueError("Calibration residuals required for conformal interval")
        sorted_r = sorted(float(abs(r)) for r in cal_abs_residuals)
        n = len(sorted_r)
        k = min(n, max(1, math.ceil((n + 1) * (1.0 - float(alpha)))))
        return round(sorted_r[k - 1], 6)

    def evaluate_conformal_coverage(
        self,
        *,
        cal_abs_residuals: List[float],
        y_true: List[float],
        y_pred: List[float],
        alpha: float = 0.1,
    ) -> Dict[str, Any]:
        radius = self.split_conformal_radius(cal_abs_residuals, alpha=alpha)
        covered = sum(1 for yt, yp in zip(y_true, y_pred) if (yp - radius) <= yt <= (yp + radius))
        cov = covered / max(1, len(y_true))
        return {
            "conformal_radius": radius,
            "target_coverage": round(1.0 - float(alpha), 4),
            "empirical_coverage": round(cov, 6),
            "n_test": len(y_true),
        }
