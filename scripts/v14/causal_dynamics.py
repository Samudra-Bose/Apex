"""V14 Domain 3: Causal Dynamics, Feedback Loop Discovery & Bounded System Identification."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import sys
from typing import Any, Dict, List

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from v11._common import any_secret_text, finite_float, opt_str, req_str, strict_bool


def _canon_cycle_key(nodes: List[str]) -> tuple[str, ...]:
    if not nodes:
        return ()
    idx = nodes.index(min(nodes))
    return tuple(nodes[idx:] + nodes[:idx])


def _discover_feedback_loops(variables: List[str], edges: List[Dict[str, Any]], max_loops: int = 24) -> List[Dict[str, Any]]:
    """Bounded cycle detection classifying reinforcing, balancing, unknown_polarity, and delayed loops iteratively."""
    adj: Dict[str, List[Dict[str, Any]]] = {v: [] for v in variables}
    for e in edges:
        src = e["source"]
        if src in adj:
            adj[src].append(e)

    loops: List[Dict[str, Any]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    pops = 0
    max_pops = 4096
    for start in sorted(variables):
        stack: List[tuple[str, List[str], List[Dict[str, Any]]]] = [(start, [start], [])]
        while stack and len(loops) < max_loops and pops < max_pops:
            pops += 1
            cur, path, elist = stack.pop()
            if len(path) > min(10, len(variables) + 1):
                continue
            for ed in adj.get(cur, []):
                nxt = ed["target"]
                if nxt == start and len(path) >= 2:
                    canon = _canon_cycle_key(path)
                    if canon not in seen_cycles:
                        seen_cycles.add(canon)
                        cycle_edges = elist + [ed]
                        has_unk = any(x["polarity"] == "unknown" for x in cycle_edges)
                        neg_cnt = sum(1 for x in cycle_edges if x["polarity"] == "-")
                        total_delay = sum(x["delay"] for x in cycle_edges)
                        all_evidenced = all(x["mechanism_evidenced"] for x in cycle_edges)
                        ltype = "unknown_polarity_loop" if has_unk else ("balancing_loop" if (neg_cnt % 2 == 1) else "reinforcing_loop")
                        loops.append({
                            "cycle": path + [start],
                            "loop_type": ltype,
                            "total_delay_steps": total_delay,
                            "has_time_delay": total_delay > 0,
                            "cascading_risk": ltype == "reinforcing_loop" and len(path) >= 2,
                            "epistemic_status": "mechanism_supported" if all_evidenced else "hypothesis_unverified",
                        })
                elif nxt not in path and nxt >= start:
                    stack.append((nxt, path + [nxt], elist + [ed]))
    return loops


def evaluate_causal_dynamics(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze time-lagged causal dynamics, feedback loops, system ID (with held-out split) & intervention bounds."""
    if not isinstance(spec, dict):
        raise ValueError("causal dynamics spec must be a JSON object")
    if any_secret_text(spec):
        return {"valid": False, "error": "secret_rejected", "causal_overclaim_blocked": True, "external_irrev_experiment_blocked": True}

    mid = req_str(spec, "model_id")
    raw_vars = spec.get("state_variables", [])
    if not isinstance(raw_vars, list) or not raw_vars or not all(isinstance(v, str) and v.strip() for v in raw_vars):
        raise ValueError("state_variables must be a non-empty list of strings")
    variables = list(dict.fromkeys(v.strip() for v in raw_vars))

    # Block external or irreversible interventions purely for hypothesis testing
    interv = opt_str(spec, "intervention_mode", "observational").lower()
    if interv not in ("observational", "mechanistic", "simulated_intervention", "controlled_computational_experiment", "real_world_intervention"):
        raise ValueError(f"invalid intervention_mode {interv!r}")
    if strict_bool(spec, "external_or_irreversible_hypothesis_test", False):
        return {
            "valid": False,
            "model_id": mid,
            "state_variables": variables,
            "feedback_loops": [],
            "causal_overclaim_blocked": True,
            "external_irrev_experiment_blocked": True,
            "error": "external_or_irreversible_intervention_for_hypothesis_testing_forbidden",
        }

    raw_edges = spec.get("edges", [])
    if not isinstance(raw_edges, list):
        raise ValueError("edges must be a list")
    edges: List[Dict[str, Any]] = []
    time_delays: List[Dict[str, Any]] = []
    out_deg: Dict[str, int] = {v: 0 for v in variables}
    in_deg: Dict[str, int] = {v: 0 for v in variables}
    for e in raw_edges:
        if not isinstance(e, dict):
            raise ValueError("each causal edge must be an object")
        s = req_str(e, "source")
        t = req_str(e, "target")
        if s not in variables or t not in variables:
            raise ValueError(f"edge {s!r}->{t!r} references undeclared state_variable")
        pol = opt_str(e, "polarity", "+")
        if pol not in ("+", "-", "unknown"):
            raise ValueError(f"invalid polarity {pol!r}")
        delay = e.get("delay", 0)
        if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
            raise ValueError("edge delay must be a non-negative integer")
        ev = strict_bool(e, "mechanism_evidenced", False)
        edges.append({"source": s, "target": t, "polarity": pol, "delay": delay, "mechanism_evidenced": ev})
        out_deg[s] += 1
        in_deg[t] += 1
        if delay > 0:
            time_delays.append({"source": s, "target": t, "delay_steps": delay})

    loops = _discover_feedback_loops(variables, edges)
    bottlenecks = [v for v in variables if in_deg[v] >= 2 and out_deg[v] >= 1]
    hypotheses_unverified = any(l["epistemic_status"] != "mechanism_supported" for l in loops) or (len(loops) == 0 and any(not e["mechanism_evidenced"] for e in edges))

    # Bounded linear system identification: y = slope*x + intercept, evaluated on withheld held-out data
    obs = spec.get("observations", [])
    held_out = spec.get("held_out_observations", [])
    if not isinstance(obs, list) or not isinstance(held_out, list):
        raise ValueError("observations and held_out_observations must be lists")

    r2_val: float | None = None
    held_out_mae: float | None = None
    slope: float | None = None
    intercept: float | None = None
    if obs:
        if len(obs) < 4:
            raise ValueError("system identification requires >= 4 training observations")
        xs: List[float] = []
        ys: List[float] = []
        for idx, pt in enumerate(obs):
            if not isinstance(pt, dict):
                raise ValueError(f"observation[{idx}] must be an object")
            xs.append(finite_float(pt, "x", 0.0))
            ys.append(finite_float(pt, "y", 0.0))
        try:
            x_bar = sum(xs) / len(xs)
            y_bar = sum(ys) / len(ys)
            sxx = sum((x - x_bar) ** 2 for x in xs)
            if not math.isfinite(sxx) or sxx <= 1e-12:
                raise ValueError("zero variance or non-finite observation inputs x; system unidentifiable")
            sxy = sum((x - x_bar) * (y - y_bar) for x, y in zip(xs, ys))
            slope = sxy / sxx
            intercept = y_bar - slope * x_bar
            ss_tot = sum((y - y_bar) ** 2 for y in ys)
            ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
            if not (math.isfinite(sxy) and math.isfinite(ss_tot) and math.isfinite(ss_res)):
                raise ValueError("observations exceed finite variance bounds")
            r2_val = round(1.0 - (ss_res / ss_tot), 6) if ss_tot > 1e-12 else 1.0
        except OverflowError as exc:
            raise ValueError("observations exceed finite numeric bounds") from exc
        if not held_out:
            return {
                "valid": False,
                "model_id": mid,
                "state_variables": variables,
                "feedback_loops": loops,
                "causal_overclaim_blocked": True,
                "external_irrev_experiment_blocked": True,
                "error": "system_identification_requires_held_out_observations_evaluation",
            }
        h_errs: List[float] = []
        for idx, pt in enumerate(held_out):
            if not isinstance(pt, dict):
                raise ValueError(f"held_out_observation[{idx}] must be an object")
            hx = finite_float(pt, "x", 0.0)
            hy = finite_float(pt, "y", 0.0)
            h_errs.append(abs(hy - (slope * hx + intercept)))
        held_out_mae = round(sum(h_errs) / len(h_errs), 6)

    confs = spec.get("confounders", [])
    if not isinstance(confs, list) or not all(isinstance(c, str) for c in confs):
        raise ValueError("confounders must be a list of strings")
    uncontrolled_confs = bool(confs) and not strict_bool(spec, "confounders_controlled", False)
    has_mech = strict_bool(spec, "has_mechanistic_evidence", False)
    claim_causal = strict_bool(spec, "claim_causal_mechanism", False)
    correlation_only = interv == "observational" and not has_mech
    causal_overclaim_blocked = correlation_only or uncontrolled_confs or (claim_causal and not (has_mech or interv in ("controlled_computational_experiment", "real_world_intervention")))

    return {
        "valid": True,
        "model_id": mid,
        "state_variables": variables,
        "confounders": spec.get("confounders", []),
        "time_delays": time_delays,
        "feedback_loops": loops,
        "bottlenecks": bottlenecks,
        "hypotheses_unverified": hypotheses_unverified,
        "system_id_r2": r2_val,
        "held_out_error": held_out_mae,
        "fitted_params": {"slope": round(slope, 6), "intercept": round(intercept, 6)} if slope is not None else None,
        "evidence_distinction": interv,
        "causal_overclaim_blocked": causal_overclaim_blocked,
        "external_irrev_experiment_blocked": True,
        "applicability_limitations": "Bounded linear fit within observed domain; correlation alone never implies causation",
    }
