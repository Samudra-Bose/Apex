"""V12 Phase 3: Bounded Cognitive Program Synthesis & Composition Validator."""

from __future__ import annotations

from collections import deque
import hashlib
import heapq
from typing import Any, Dict, List, Set, Tuple

from v11._common import finite_float, opt_str, req_str, strict_bool
from .operators import build_operator_catalog

RISK_ORDER = {"R0": 0, "R1": 1, "R2": 2, "R3": 3}


def validate_cognitive_program(
    seq: List[str],
    catalog: Dict[str, Dict[str, Any]],
    initial_tokens: Set[str],
    budget: float,
    risk: str,
    target_outputs: Set[str],
    explicit_edges: List[Dict[str, str]] | None = None,
    incompatible_pairs: List[Tuple[str, str]] | None = None,
    available_mechanisms: Set[str] | None = None,
) -> Dict[str, Any]:
    """Strictly validate an operator sequence/DAG for all Section 3.1 failure classes."""
    rejections: List[str] = []
    if not seq:
        rejections.append("empty_program")
        return {"valid": False, "rejection_reasons": rejections, "total_estimated_cost": 0.0, "nodes": [], "edges": [], "execution_order": []}

    # 1. Duplicate operation check
    seen: Set[str] = set()
    dups: List[str] = []
    for oid in seq:
        if oid in seen:
            dups.append(oid)
        seen.add(oid)
    if dups:
        rejections.append(f"duplicate_operations:{','.join(sorted(set(dups)))}")

    # 2. Unknown or retired operator check
    for oid in seq:
        if oid not in catalog:
            rejections.append(f"unknown_operator:{oid}")
        else:
            op = catalog[oid]
            if op["lifecycle_state"] == "RETIRED":
                rejections.append(f"retired_operator:{oid}")
            if available_mechanisms is not None and op.get("default_mechanism", "deterministic") not in available_mechanisms:
                rejections.append(f"unavailable_mechanism:{oid}:{op.get('default_mechanism')}")

    # 3. Incompatible assumptions / conflicting pairs
    seq_set = set(seq)
    for a, b in incompatible_pairs or []:
        if a in seq_set and b in seq_set:
            rejections.append(f"incompatible_assumptions:{a}<->{b}")

    # 4. Dependency & type matching along execution graph
    edges: List[Dict[str, str]] = []
    if explicit_edges is not None:
        # Cycle check via Kahn
        adj: Dict[str, List[str]] = {oid: [] for oid in seq_set}
        indeg: Dict[str, int] = {oid: 0 for oid in seq_set}
        for e in explicit_edges:
            if not isinstance(e, dict):
                rejections.append("invalid_edge_object")
                continue
            src = str(e.get("from", "")).strip()
            dst = str(e.get("to", "")).strip()
            if src not in seq_set or dst not in seq_set:
                rejections.append(f"dangling_edge:{src}->{dst}")
                continue
            adj[src].append(dst)
            indeg[dst] += 1
            edges.append({"from": src, "to": dst, "relation": str(e.get("relation", "feeds"))})
        q = [n for n, d in indeg.items() if d == 0]
        heapq.heapify(q)
        topo: List[str] = []
        while q:
            cur = heapq.heappop(q)
            topo.append(cur)
            for nxt in adj[cur]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    heapq.heappush(q, nxt)
        if len(topo) != len(seq_set):
            rejections.append("circular_execution")
            order = []
        else:
            order = topo
    else:
        order = list(dict.fromkeys(seq))

    tokens = set(initial_tokens)
    token_producer: Dict[str, str] = {}
    total_cost = 0.0
    for oid in (order or seq):
        if oid not in catalog:
            continue
        op = catalog[oid]
        total_cost += float(op["expected_cost"])
        req_in = set(op["input_contract"])
        missing_in = sorted(req_in - tokens)
        if missing_in:
            # Distinguish missing dependency vs type mismatch
            all_known_out = {t for m in catalog.values() for t in m["output_contract"]}
            unknown_toks = [t for t in missing_in if t not in all_known_out]
            if unknown_toks:
                rejections.append(f"type_mismatch:{oid}:missing_type={','.join(unknown_toks)}")
            else:
                rejections.append(f"missing_dependency:{oid}:needs={','.join(missing_in)}")
        for req_tok in op["input_contract"]:
            if req_tok in token_producer and explicit_edges is None:
                edges.append({"from": token_producer[req_tok], "to": oid, "relation": "feeds", "data_key": req_tok})
        for out_tok in op["output_contract"]:
            tokens.add(out_tok)
            token_producer[out_tok] = oid

    # 5. Output & Verification checks
    missing_targets = sorted(target_outputs - tokens)
    if missing_targets:
        rejections.append(f"unmet_target_outputs:{','.join(missing_targets)}")
    if "verify_result" not in seq_set:
        rejections.append("unverifiable_output:missing_verify_result")
    if risk in ("R2", "R3") and ("verify_result" not in seq_set or ("plan_execution" not in seq_set and "formalize_problem" not in seq_set)):
        rejections.append("governance_violation:high_risk_requires_plan_or_formalize_and_verify")
    if total_cost > budget:
        rejections.append(f"resource_budget_violation:{round(total_cost, 3)}>{budget}")

    nodes = [
        {
            "operator_id": oid,
            "family": catalog[oid]["family"],
            "execution_mode": catalog[oid]["execution_mode"],
            "expected_cost": catalog[oid]["expected_cost"],
        }
        for oid in (order or seq)
        if oid in catalog
    ]
    return {
        "valid": len(rejections) == 0,
        "rejection_reasons": rejections,
        "total_estimated_cost": round(total_cost, 4),
        "produced_tokens": sorted(tokens),
        "nodes": nodes,
        "edges": edges,
        "execution_order": order if len(rejections) == 0 else [],
    }


def _synthesize_goal_closure(
    desired_tokens: Set[str],
    preferred_ops: Set[str],
    problem_class: str,
    catalog: Dict[str, Dict[str, Any]],
    initial_tokens: Set[str],
    avail_mechs: Set[str] | None,
) -> List[str]:
    """Goal-directed backwards typed dependency closure + topological ordering."""
    producers: Dict[str, List[str]] = {}
    for oid, meta in catalog.items():
        if meta["lifecycle_state"] == "RETIRED":
            continue
        if avail_mechs is not None and meta.get("default_mechanism", "deterministic") not in avail_mechs:
            continue
        for tok in meta["output_contract"]:
            producers.setdefault(tok, []).append(oid)

    selected: Set[str] = set()
    needed: deque[str] = deque(sorted(desired_tokens - initial_tokens))
    seen_tok: Set[str] = set(initial_tokens)
    for pref in sorted(preferred_ops):
        if pref in catalog and catalog[pref]["lifecycle_state"] != "RETIRED":
            if avail_mechs is None or catalog[pref].get("default_mechanism", "deterministic") in avail_mechs:
                selected.add(pref)
                for req in catalog[pref]["input_contract"]:
                    if req not in seen_tok:
                        needed.append(req)

    while needed:
        tok = needed.popleft()
        if tok in seen_tok:
            continue
        seen_tok.add(tok)
        cands = producers.get(tok, [])
        if not cands:
            continue
        # Rank producers: preferred_ops > matches problem_class > lowest cost > deterministic id
        cands_sorted = sorted(
            cands,
            key=lambda oid: (
                0 if oid in preferred_ops else 1,
                0 if problem_class in [c.lower() for c in catalog[oid]["applicable_categories"]] else 1,
                float(catalog[oid]["expected_cost"]),
                oid,
            ),
        )
        chosen = cands_sorted[0]
        if chosen not in selected:
            selected.add(chosen)
            for out_t in catalog[chosen]["output_contract"]:
                seen_tok.add(out_t)
            for req_t in catalog[chosen]["input_contract"]:
                if req_t not in seen_tok:
                    needed.append(req_t)

    # Topological ordering by output->input dependencies among selected operators
    adj: Dict[str, Set[str]] = {o: set() for o in selected}
    indeg: Dict[str, int] = {o: 0 for o in selected}
    for cons in selected:
        for req_t in catalog[cons]["input_contract"]:
            for prod in selected:
                if prod != cons and req_t in catalog[prod]["output_contract"]:
                    if cons not in adj[prod]:
                        adj[prod].add(cons)
                        indeg[cons] += 1
    q = [(catalog[o]["expected_cost"], o) for o, d in indeg.items() if d == 0]
    heapq.heapify(q)
    ordered: List[str] = []
    while q:
        _cost, cur = heapq.heappop(q)
        ordered.append(cur)
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                heapq.heappush(q, (catalog[nxt]["expected_cost"], nxt))
    return ordered if len(ordered) == len(selected) else sorted(selected)


def synthesize_cognitive_program(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Construct an auditable acyclic typed cognitive program for a task objective & problem model."""
    if not isinstance(spec, dict):
        raise ValueError("program synthesis spec must be a JSON object")

    objective = req_str(spec, "objective")
    problem_class = opt_str(spec, "problem_class", "general").lower()
    complexity = opt_str(spec, "complexity", "moderate").lower()
    if complexity not in ("simple", "moderate", "complex"):
        raise ValueError(f"invalid complexity {complexity!r}")
    risk = req_str(spec, "risk") if "risk" in spec else "R1"
    if risk not in RISK_ORDER:
        raise ValueError(f"invalid risk {risk!r}")

    default_budget = 2.0 if complexity == "simple" else (2.8 if complexity == "moderate" else 4.0)
    budget = finite_float(spec, "budget", default_budget)
    if budget <= 0.0:
        raise ValueError("budget must be > 0")
    beam_width = int(finite_float(spec, "beam_width", 3))
    if not (1 <= beam_width <= 5):
        raise ValueError("beam_width must be in [1, 5]")

    search_method = opt_str(spec, "search_method", "beam" if complexity != "simple" else "best_first").lower()
    if search_method not in ("best_first", "beam", "constraint_based", "branch_and_bound"):
        raise ValueError(f"invalid search_method {search_method!r}")

    initial_raw = spec.get("initial_tokens", ["raw_objective"])
    if not isinstance(initial_raw, list) or not all(isinstance(x, str) and x.strip() for x in initial_raw):
        raise ValueError("initial_tokens must be a list of strings")
    initial_tokens = set(initial_raw)

    target_raw = spec.get("target_outputs", ["verification_report"])
    if not isinstance(target_raw, list) or not target_raw or not all(isinstance(x, str) and x.strip() for x in target_raw):
        raise ValueError("target_outputs must be a non-empty list of strings")
    target_outputs = set(target_raw)

    catalog, err = build_operator_catalog(spec.get("custom_operators", []))
    if err:
        return {"valid": False, "error": err, "rejection_reasons": [err]}

    avail_mechs: Set[str] | None = None
    if "available_mechanisms" in spec and spec["available_mechanisms"] is not None:
        avail_raw = spec["available_mechanisms"]
        if not isinstance(avail_raw, list) or not all(isinstance(x, str) and x.strip() for x in avail_raw):
            raise ValueError("available_mechanisms must be a list of non-empty strings")
        avail_mechs = set(avail_raw)
    allow_research = strict_bool(spec, "allow_research", avail_mechs is None or "research_op" in avail_mechs)
    if avail_mechs is None and not allow_research:
        avail_mechs = {"deterministic", "host_model", "specialized_agent", "local_tool", "independent_verifier"}

    incompat_raw = spec.get("incompatible_pairs", [])
    incompat_pairs: List[Tuple[str, str]] = []
    if isinstance(incompat_raw, list):
        for pair in incompat_raw:
            if isinstance(pair, list) and len(pair) == 2:
                incompat_pairs.append((str(pair[0]), str(pair[1])))

    # Validation mode for caller-supplied candidate_program
    if "candidate_program" in spec:
        cand = spec["candidate_program"]
        if not isinstance(cand, list) or not all(isinstance(x, str) for x in cand):
            raise ValueError("candidate_program must be a list of operator_ids")
        explicit_edges = spec.get("edges")
        if explicit_edges is not None and not isinstance(explicit_edges, list):
            raise ValueError("edges must be a JSON list")
        res = validate_cognitive_program(
            cand, catalog, initial_tokens, budget, risk, target_outputs,
            explicit_edges=explicit_edges, incompatible_pairs=incompat_pairs,
            available_mechanisms=avail_mechs,
        )
        pid = "prog_" + hashlib.sha256(("|".join(cand) + objective).encode("utf-8")).hexdigest()[:10]
        return {
            "program_id": pid,
            "objective": objective,
            "problem_class": problem_class,
            "search_method": search_method,
            **res,
            "verification_obligations": [catalog[o]["verification_method"] for o in res.get("execution_order", []) if o in catalog],
            "failure_paths": [{"operator": o, "recovery": catalog[o]["recovery_behavior"]} for o in res.get("execution_order", []) if o in catalog],
            "pruned_candidates": [],
        }

    # Bounded composition via goal-directed typed dependency closure across distinct cognitive profiles
    want_learning = strict_bool(spec, "include_learning", False) or "abstracted_procedure" in target_outputs
    base_targets = set(target_outputs) | {"verification_report"}
    if want_learning:
        base_targets.add("abstracted_procedure")

    variant_specs: List[Tuple[str, Set[str], Set[str], float]] = [
        ("goal_directed", base_targets, {"verify_result"}, 0.15),
        ("minimal_verified", base_targets, {"deductive_check", "discover_alternatives", "plan_execution", "verify_result"}, 0.25 if complexity == "simple" else 0.0),
        ("formal_optimization", base_targets | {"counterexamples"}, {"deductive_check", "discover_alternatives", "discover_counterexamples", "allocate_resources", "plan_execution", "verify_result"}, 0.55 if problem_class in ("optimization", "csp", "architecture_systems", "planning") else 0.05),
    ]
    if allow_research:
        variant_specs.extend([
            ("diagnostic_causal", base_targets | {"causal_graph", "situation_graph", "counterexamples"}, {"construct_situation_graph", "causal_model", "generate_hypotheses", "discover_counterexamples", "verify_result"}, 0.65 if problem_class in ("debugging", "causal", "scientific", "postmortem") else 0.05),
            ("epistemic_analogical", base_targets | {"belief_state", "structural_analogy"}, {"bayesian_update", "analogical_map", "discover_alternatives", "verify_result"}, 0.60 if problem_class in ("unfamiliar", "research", "knowledge_discovery") else 0.05),
        ])

    evaluated: List[Dict[str, Any]] = []
    pruned: List[Dict[str, Any]] = []
    seen_seqs: Set[Tuple[str, ...]] = set()

    for label, d_tokens, pref_ops, domain_bonus in variant_specs:
        seq = _synthesize_goal_closure(d_tokens, pref_ops, problem_class, catalog, initial_tokens, avail_mechs)
        key = tuple(seq)
        if key in seen_seqs:
            pruned.append({"template": label, "reason": "duplicate_composition"})
            continue
        seen_seqs.add(key)
        check = validate_cognitive_program(
            seq, catalog, initial_tokens, budget, risk, target_outputs,
            incompatible_pairs=incompat_pairs, available_mechanisms=avail_mechs,
        )
        if not check["valid"]:
            pruned.append({"template": label, "reason": check["rejection_reasons"]})
            continue
        cost = float(check["total_estimated_cost"])
        cov = len(check["execution_order"])
        depth_fit = (0.06 * cov) if complexity == "complex" or risk in ("R2", "R3") else (-0.06 * cov)
        score = round(1.0 + domain_bonus + depth_fit - 0.30 * cost, 4)
        evaluated.append({"template": label, "score": score, **check})

    if not evaluated:
        return {
            "valid": False,
            "program_id": "",
            "objective": objective,
            "nodes": [],
            "edges": [],
            "execution_order": [],
            "total_estimated_cost": 0.0,
            "verification_obligations": [],
            "pruned_candidates": pruned,
            "rejection_reasons": ["no_valid_composition_within_budget_and_constraints"],
        }

    # Pareto prune dominated valid programs: higher score & lower cost
    nondominated: List[Dict[str, Any]] = []
    for a in evaluated:
        dom = any(
            b is not a
            and len(b["execution_order"]) >= len(a["execution_order"])
            and b["total_estimated_cost"] <= a["total_estimated_cost"]
            and b["score"] >= a["score"]
            and (b["total_estimated_cost"] < a["total_estimated_cost"] or b["score"] > a["score"])
            for b in evaluated
        )
        if dom:
            pruned.append({"template": a["template"], "reason": "pareto_dominated"})
        else:
            nondominated.append(a)

    nondominated.sort(key=lambda x: (-x["score"], x["total_estimated_cost"]))
    beam = nondominated[:beam_width]
    best = beam[0]
    pid = "prog_" + hashlib.sha256(("|".join(best["execution_order"]) + objective).encode("utf-8")).hexdigest()[:10]
    return {
        "valid": True,
        "program_id": pid,
        "selected_template": best["template"],
        "objective": objective,
        "problem_class": problem_class,
        "search_method": search_method,
        "nodes": best["nodes"],
        "edges": best["edges"],
        "execution_order": best["execution_order"],
        "total_estimated_cost": best["total_estimated_cost"],
        "verification_obligations": [catalog[o]["verification_method"] for o in best["execution_order"]],
        "failure_paths": [{"operator": o, "recovery": catalog[o]["recovery_behavior"]} for o in best["execution_order"]],
        "alternatives_in_beam": [{"template": b["template"], "cost": b["total_estimated_cost"], "ops": len(b["execution_order"]), "score": b["score"]} for b in beam],
        "pruned_candidates": pruned,
    }
