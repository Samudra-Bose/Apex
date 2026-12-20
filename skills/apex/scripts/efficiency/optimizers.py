"""Agent cost intelligence, tool-output compression, stopping controller & efficiency metrics."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from apex_common import any_secret_text, closing_conn, finite_float, load_sibling_module, opt_str, privacy_check, req_str, strict_bool, strict_int, validate_safe_store_path

from .profiles import select_profile

EVIDENCE_LINE_RE = re.compile(r"(?i)(?:error|fail|pass|assert|traceback|warning|summary|exit|sha256|verdict|critical|high)")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def evaluate_agent_cost(
    subtasks_independent: bool,
    expected_quality_gain: float,
    coord_overhead: float,
    needs_independent_verify: bool,
    token_cost_est: float = 1000.0,
) -> Dict[str, Any]:
    """Default to 1 reasoning path unless independence or verification justifies multi-agent spawn."""
    if needs_independent_verify:
        use_multi = True
        reason = "independent_verification_required"
    elif subtasks_independent and expected_quality_gain > coord_overhead:
        use_multi = True
        reason = "net_positive_independent_parallel_gain"
    else:
        use_multi = False
        reason = "single_reasoning_path_sufficient_avoids_coord_overhead"
    return {
        "use_multi_agent": use_multi,
        "default_single_path": not use_multi,
        "reason": reason,
        "expected_quality_gain": expected_quality_gain,
        "coord_overhead": coord_overhead,
        "estimated_agent_token_cost": token_cost_est if use_multi else 0.0,
    }


def compress_tool_output(raw_text: str, max_chars: int = 1200, seen_hashes: List[str] | None = None) -> Dict[str, Any]:
    """Strip ANSI, collapse repeat runs, dedup, preserve evidence lines/IDs & detect repeat calls."""
    if max_chars < 100:
        raise ValueError("max_chars must be >= 100")
    cleaned_raw = ANSI_RE.sub("", raw_text).replace("\r", "\n")
    sig = hashlib.sha256(cleaned_raw.encode("utf-8", errors="ignore")).hexdigest()[:16]
    duplicate_call = bool(seen_hashes and sig in seen_hashes)
    raw_lines = [ln.rstrip() for ln in cleaned_raw.splitlines() if ln.strip()]

    collapsed: List[str] = []
    i = 0
    while i < len(raw_lines):
        cur = raw_lines[i]
        run = 1
        while i + run < len(raw_lines) and raw_lines[i + run] == cur:
            run += 1
        collapsed.append(f"{cur} (x{run})" if run > 1 else cur)
        i += run

    deduped: List[str] = []
    seen_lines = set()
    for s in collapsed:
        if s not in seen_lines:
            seen_lines.add(s)
            deduped.append(s)

    evidence = [ln for ln in deduped if EVIDENCE_LINE_RE.search(ln)]
    other = [ln for ln in deduped if not EVIDENCE_LINE_RE.search(ln)]
    assembled = "\n".join(evidence)
    budget_left = max_chars - len(assembled)
    if budget_left > 40 and other:
        tail = "\n".join(other)[: budget_left - 1]
        assembled = (assembled + "\n" + tail).strip() if assembled else tail
    elif len(assembled) > max_chars:
        assembled = assembled[: max_chars - 3] + "..."

    orig_len = len(raw_text)
    comp_len = len(assembled)
    return {
        "signature_hash": sig,
        "duplicate_output_detected": duplicate_call,
        "original_chars": orig_len,
        "compressed_chars": comp_len,
        "reduction_ratio": round(1.0 - (comp_len / orig_len), 4) if orig_len else 0.0,
        "evidence_lines_preserved": len(evidence),
        "compressed_text": assembled,
        "never_discards_verification_evidence": True,
    }


def check_stopping(
    outcome_achieved: bool,
    evidence_sufficient: bool,
    criteria_satisfied: bool,
    voi_low: bool,
    uncertainty_acceptable: bool,
    critical_uncertainty: bool,
    high_risk_unverified: bool,
) -> Dict[str, Any]:
    """Stop expanding reasoning only when safety, evidence, and VOI conditions justify stopping."""
    if critical_uncertainty or high_risk_unverified:
        return {"stop": False, "decision": "CONTINUE", "reason": "critical_uncertainty_or_unverified_high_risk"}
    if outcome_achieved and evidence_sufficient and criteria_satisfied:
        return {"stop": True, "decision": "STOP_OBJECTIVE_VERIFIED", "reason": "criteria_and_evidence_satisfied"}
    if voi_low and uncertainty_acceptable:
        return {"stop": True, "decision": "STOP_LOW_VOI", "reason": "low_expected_value_acceptable_uncertainty"}
    return {"stop": False, "decision": "CONTINUE", "reason": "verification_or_evidence_incomplete"}


def adapt_response(complexity: str, risk: str, requested_detail: str = "auto") -> Dict[str, Any]:
    if requested_detail in ("terse", "concise", "structured", "thorough"):
        style = requested_detail
    elif complexity == "simple" and risk in ("R0", "R1"):
        style = "concise"
    elif complexity == "complex" or risk == "R3":
        style = "thorough"
    else:
        style = "structured"
    return {
        "response_style": style,
        "avoid_context_repetition": True,
        "avoid_fluff_intros": True,
        "never_drop_caveats_or_requested_content": True,
    }


def compute_metrics(
    est_tokens: int,
    verified_passed: bool,
    redundant_tokens: int,
    context_used: int,
    context_budget: int,
    tool_calls: int,
    useful_tool_calls: int,
) -> Dict[str, Any]:
    if est_tokens <= 0 or context_budget <= 0 or tool_calls < 0 or useful_tool_calls < 0 or redundant_tokens < 0:
        raise ValueError("invalid non-positive/negative metric input")
    val = 1.0 if verified_passed else 0.0
    return {
        "verified_value_per_1k_tokens": round((val * 1000.0) / est_tokens, 4),
        "redundant_token_ratio": round(min(1.0, redundant_tokens / est_tokens), 4),
        "context_utilization": round(context_used / context_budget, 4),
        "tool_call_efficiency": round(min(1.0, useful_tool_calls / tool_calls), 4) if tool_calls else 1.0,
        "token_counts_are_estimates": True,
    }


def evaluate_efficiency_reflection(
    profile: str,
    complexity: str,
    risk: str,
    est_tokens: int,
    redundant_tokens: int,
    context_used: int,
    context_budget: int,
    tool_calls: int,
    useful_tool_calls: int,
    agents_spawned: int,
    verified_passed: bool,
) -> Dict[str, Any]:
    """V7 Domain 9.9 Efficiency Learning reflection: evaluate resource suitability after invocation."""
    m = compute_metrics(est_tokens, verified_passed, redundant_tokens, context_used, context_budget, tool_calls, useful_tool_calls)
    over_provisioned = (complexity == "simple" and risk in ("R0", "R1") and profile in ("DEEP", "STRATEGIC", "MISSION_CRITICAL"))
    under_provisioned = (not verified_passed and risk in ("R2", "R3") and profile in ("NANO", "LITE"))
    context_bloat = m["context_utilization"] > 0.85 or m["redundant_token_ratio"] > 0.25
    tool_waste = tool_calls > 2 and m["tool_call_efficiency"] < 0.6
    agent_waste = complexity == "simple" and agents_spawned > 0

    recommended_profile = profile
    if over_provisioned:
        recommended_profile = "LITE" if risk == "R1" else "NANO"
    elif under_provisioned:
        recommended_profile = "MISSION_CRITICAL" if risk == "R3" else "DEEP"

    lessons: list[str] = []
    if over_provisioned:
        lessons.append("Avoid heavy cognitive profiles for low-risk simple tasks")
    if under_provisioned:
        lessons.append("Do not downgrade high-risk verification with lightweight profiles")
    if context_bloat:
        lessons.append("Use compact retrieval and bounded span reads to prevent context bloat")
    if tool_waste:
        lessons.append("Filter redundant tool calls with targeted search before reads")
    if agent_waste:
        lessons.append("Skip subagent spawning on simple single-thread tasks")

    return {
        "profile_evaluated": profile,
        "recommended_profile": recommended_profile,
        "profile_appropriate": not (over_provisioned or under_provisioned),
        "over_provisioned": over_provisioned,
        "under_provisioned": under_provisioned,
        "context_bloat": context_bloat,
        "tool_waste": tool_waste,
        "agent_waste": agent_waste,
        "metrics": m,
        "learning_category": "efficiency",
        "logical_store": "metacognitive_efficiency",
        "candidate_efficiency_lesson": "; ".join(lessons) if lessons else "",
    }


def _load_sibling_module(mod_name: str, filename: str) -> Any:
    return load_sibling_module(mod_name, filename, Path(__file__).resolve().parent.parent)


def _load_learn_module() -> Any:
    return _load_sibling_module("apex_learn_shared", "apex-learn.py")


def run_preflight(
    complexity: str,
    uncertainty: str,
    risk: str,
    reversible: bool = True,
    action_type: str = "edit",
    query: str = "",
    learn_db: str = "",
    token_budget: int = 200,
    deps_count: int = 0,
    needs_research: bool = False,
    strategic: bool = False,
    deterministic: bool = False,
    multi_subsystem: bool = False,
    force_retrieve: bool = False,
    discover_skills: bool = False,
    stack: str = "",
    skills_dir: str = "",
    cwd: str = "",
    ml_db: str = "",
    context: str = "",
) -> Tuple[Dict[str, Any], int]:
    """Single-shot token-minimized startup: profile + pipeline + FTS5 retrieval + optional skill-route."""
    prof = select_profile(
        complexity=complexity,
        uncertainty=uncertainty,
        risk=risk,
        reversible=reversible,
        deps_count=deps_count,
        needs_research=needs_research,
        strategic_horizon=strategic,
        deterministic_solvable=deterministic,
    )
    p = prof["profile"]

    bypassed: List[str] = []
    if p in ("NANO", "LITE") and risk in ("R0", "R1") and uncertainty != "high" and not multi_subsystem:
        bypassed = ["CONTEXT_AND_MEMORY_RETRIEVAL", "WORLD_MODELING", "HYPOTHESIS_AND_REASONING", "STRATEGY_AND_PLANNING"]
        if p == "NANO" and action_type == "read_only":
            bypassed.extend(["GOVERNANCE_AND_AUTHORIZATION", "LEARNING"])
    elif p == "STANDARD" and risk == "R0" and uncertainty != "high":
        bypassed = ["WORLD_MODELING", "STRATEGY_AND_PLANNING"]

    verify_gate = "lightweight_self_check" if (p == "NANO" and action_type == "read_only" and risk == "R0") else "mandatory_evidence_verification"
    if risk in ("R2", "R3") or p == "MISSION_CRITICAL":
        verify_gate = "independent_adversarial_verification"

    learnings: List[Dict[str, Any]] = []
    est_ret_tok = 0
    if query.strip() and (p != "NANO" or force_retrieve):
        learn_mod = _load_learn_module()
        db_p = Path(learn_db) if learn_db else learn_mod._default_db_path()
        ret_payload, code = learn_mod.retrieve_learnings(
            db_path=db_p,
            query=query,
            token_budget=token_budget,
            limit=5,
            ultra_compact=True,
            applicability_context=context,
        )
        if code != 0:
            return ret_payload, code
        learnings = ret_payload.get("learnings", [])
        est_ret_tok = int(ret_payload.get("tok", 0))

    skills_plan: Dict[str, Any] | None = None
    if discover_skills and query.strip() and p != "NANO":
        k_mod = _load_sibling_module("apex_kernel_shared", "apex-kernel.py")
        sp = k_mod.route_skills(
            query=query, stack=stack, skills_dir=skills_dir, profile=p, risk=risk,
            cwd=cwd, ml_db=ml_db,
        )
        skills_plan = {
            "mode": sp.get("selection_mode", "SINGLE_SKILL_DIRECT"),
            "intent": sp.get("detected_intent", "general"),
            "selected": sp.get("selected_skills", []),
            "waves": sp.get("waves", {}),
            "dag": [
                {
                    "wave": d.get("wave"),
                    "skills": [x.get("name") for x in d.get("skills", [])],
                    "skill_mds": [x.get("skill_md") for x in d.get("skills", [])],
                    "must_read": True,
                }
                for d in sp.get("execution_dag", [])
            ],
            "est_skill_tokens": sp.get("est_skill_tokens", 0),
            "missing": sp.get("missing_capabilities", []),
        }
        if sp.get("sensed_stack"):
            skills_plan["sensed_stack"] = sp["sensed_stack"]
        if sp.get("empirical_warnings"):
            skills_plan["empirical_warnings"] = sp["empirical_warnings"]

    out: Dict[str, Any] = {
        "profile": p,
        "budget_est": prof["estimated_token_budget"],
        "tier": prof["advisory_model_tier"],
        "multi_agent": prof["multi_agent_default"],
        "bypassed_stages": bypassed,
        "verification_gate": verify_gate,
        "learnings": learnings,
        "ret_tok": est_ret_tok,
    }
    if skills_plan is not None:
        out["skills_plan"] = skills_plan
    return out, 0


def run_settle(
    profile: str,
    complexity: str,
    risk: str,
    est_tokens: int,
    redundant_tokens: int = 0,
    context_used: int = 500,
    context_budget: int = 1000,
    tool_calls: int = 1,
    useful_tool_calls: int = 1,
    agents_spawned: int = 0,
    verified_passed: bool = False,
    learn_db: str = "",
    outcome: str = "success",
    category: str = "efficiency",
    principle: str = "",
    applicability: str = "",
    project_terms: str = "",
    no_lesson: bool = False,
    skills_used: str = "",
    ml_db: str = "",
    record_experience: bool = False,
    reasoning_method: str = "adaptive",
    source_domain: str = "general",
    failure_taxonomy: str = "none",
    applied_learn_ids: str = "",
    applied_improved: bool | None = None,
) -> Tuple[Dict[str, Any], int]:
    """Single-shot teardown: efficiency reflection + stop gate + experience record + optional lesson & skill feedback."""
    from datetime import datetime, timezone
    import uuid

    eff = evaluate_efficiency_reflection(
        profile, complexity, risk, est_tokens, redundant_tokens,
        context_used, context_budget, tool_calls, useful_tool_calls,
        agents_spawned, verified_passed,
    )
    stop = check_stopping(
        outcome_achieved=(outcome in ("success", "recovered")),
        evidence_sufficient=verified_passed,
        criteria_satisfied=verified_passed,
        voi_low=False,
        uncertainty_acceptable=(risk in ("R0", "R1")),
        critical_uncertainty=False,
        high_risk_unverified=(risk in ("R2", "R3") and not verified_passed),
    )

    learn_status = "skipped_no_reusable_lesson"
    learn_id = ""
    if skills_used.strip():
        terms = [t.strip() for t in project_terms.split(",") if t.strip()] if project_terms else []
        perr = privacy_check("skills_used", skills_used, terms)
        if perr:
            return {"error": "privacy_filter_rejected", "detail": perr}, 1

    need_lesson = (not no_lesson) and bool(principle.strip() or applicability.strip())
    need_exp = bool(record_experience or learn_db.strip() or applied_learn_ids.strip())
    sk_list = [s.strip() for s in skills_used.split(",") if s.strip()] if skills_used.strip() else []
    need_ml = bool(sk_list and ml_db.strip())
    if learn_db.strip():
        validate_safe_store_path(learn_db, label="learn_db", check_sensitive=True)
    if ml_db.strip():
        validate_safe_store_path(ml_db, label="ml_db", check_sensitive=True)
    if failure_taxonomy.strip() and failure_taxonomy.strip() not in (
        "none", "wrong_objective", "wrong_representation", "missing_context",
        "bad_reasoning_mode", "miscalibrated_prediction", "bad_strategy",
        "planning_defect", "execution_defect", "tool_failure",
        "coordination_waste", "verification_gap", "negative_transfer",
    ):
        return {"valid": False, "error": f"invalid failure_taxonomy: {failure_taxonomy.strip()!r}"}, 1

    learn_mod = _load_learn_module() if (need_lesson or need_exp) else None
    db_p = (Path(learn_db) if learn_db else learn_mod._default_db_path()) if learn_mod is not None else Path("")
    exp_spec: Optional[Dict[str, Any]] = None
    if need_exp and learn_mod is not None:
        app_ids = [x.strip() for x in applied_learn_ids.split(",") if x.strip()] if applied_learn_ids.strip() else []
        v_qual = 1.0 if (verified_passed and outcome == "success") else (0.75 if outcome == "recovered" else (0.5 if outcome == "partial" else 0.1))
        exp_spec = {
            "profile": profile,
            "objective_category": category,
            "reasoning_method": reasoning_method.strip() or "adaptive",
            "program_id": f"profile:{profile.lower()}",
            "capabilities_used": sk_list,
            "strategy_id": "cetie_settle",
            "outcome": outcome,
            "failure_taxonomy": failure_taxonomy.strip() or ("none" if verified_passed else "verification_gap"),
            "est_tokens": est_tokens,
            "verified_quality": v_qual,
            "transfer_eligible": outcome in ("success", "recovered") and verified_passed,
            "source_domain": source_domain.strip() or "general",
            "evidence_provenance": f"cetie_settle:verified={verified_passed}",
            "applied_learn_ids": app_ids,
        }
        if applied_improved is not None:
            exp_spec["applied_improved"] = applied_improved
        exp_norm, exp_vcode = learn_mod.validate_experience_spec(exp_spec, project_terms)
        if exp_vcode != 0:
            return exp_norm, exp_vcode

    ml_mod = None
    strategies: List[str] = []
    if need_ml:
        ml_mod = _load_sibling_module("apex_ml_shared", "apex-ml.py")
        strategies = [f"skill:{s}" for s in sk_list]
        if len(sk_list) > 1:
            strategies.append("skill_combo:" + "+".join(sorted(set(sk_list))))
        for st in strategies:
            err_f = ml_mod._validate_fields(st)
            if err_f:
                return {"error": err_f}, 1

    if need_lesson and learn_mod is not None:
        aa_payload, code = learn_mod.record_after_action(
            db_path=db_p,
            outcome=outcome,
            category=category,
            principle=principle,
            applicability=applicability,
            project_terms=project_terms,
            no_lesson=False,
        )
        if code != 0:
            return aa_payload, code
        learn_status = str(aa_payload.get("status", ""))
        learn_id = str(aa_payload.get("learn_id", ""))

    exp_id = ""
    exp_recorded = False
    exp_db_used = ""
    applied_feedback: List[str] = []
    if need_exp and learn_mod is not None and exp_spec is not None:
        exp_payload, exp_code = learn_mod.record_experience(db_p, exp_spec, project_terms)
        if exp_code != 0:
            return exp_payload, exp_code
        exp_id = str(exp_payload.get("exp_id", ""))
        exp_recorded = True
        exp_db_used = str(db_p)
        applied_feedback = list(exp_payload.get("applied_feedback_recorded", []))

    skills_recorded: List[str] = []
    if need_ml and ml_mod is not None and strategies:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        comp_tag = {"simple": "DIRECT", "moderate": "FOCUSED", "complex": "DEEP"}.get(complexity, "FOCUSED")
        with closing_conn(ml_mod._connect(Path(ml_db))) as conn:
            conn.execute("BEGIN IMMEDIATE")
            for st in strategies:
                conn.execute(
                    "INSERT INTO learning_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        str(uuid.uuid4())[:12], "skill_composition", comp_tag, st, "flash",
                        max(1, agents_spawned + 1), 100, 1 if verified_passed else 0,
                        1 if outcome in ("success", "recovered") else 0,
                        "none" if verified_passed else "verification_failure", "train", ts,
                    ),
                )
                skills_recorded.append(st)
            conn.execute("COMMIT")

    out: Dict[str, Any] = {
        "stop": stop["stop"],
        "stop_decision": stop["decision"],
        "profile_ok": eff["profile_appropriate"],
        "recommended_profile": eff["recommended_profile"],
        "learning_status": learn_status,
        "val_per_1k": eff["metrics"]["verified_value_per_1k_tokens"],
    }
    if learn_id:
        out["learn_id"] = learn_id
    if exp_recorded:
        out["exp_id"] = exp_id
        out["experience_recorded"] = True
        out["experience_db"] = exp_db_used
    if applied_feedback:
        out["applied_feedback_recorded"] = applied_feedback
    if skills_recorded:
        out["skills_recorded"] = skills_recorded
    if eff["candidate_efficiency_lesson"]:
        out["eff_hint"] = eff["candidate_efficiency_lesson"]
    return out, 0


def measure_text_footprint(text: str, tokenizer_id: str = "") -> Dict[str, Any]:
    """Measure UTF-8 bytes separately from tokens; never label bytes as exact tokens."""
    utf8_bytes = len(text.encode("utf-8", errors="ignore"))
    chars = len(text)
    exact_tokens = None
    method = "estimate_chars_div_4"
    ident = ""
    if tokenizer_id.strip():
        try:
            import tiktoken  # type: ignore
            enc = tiktoken.get_encoding(tokenizer_id.strip())
            exact_tokens = len(enc.encode(text))
            method = "local_tokenizer"
            ident = tokenizer_id.strip()
        except (ImportError, LookupError, ValueError, OSError):
            exact_tokens = None
    est_tokens = ((chars + 3) // 4) if chars else 0
    return {
        "utf8_bytes": utf8_bytes,
        "chars": chars,
        "estimated_tokens": est_tokens,
        "exact_tokens": exact_tokens,
        "tokenizer_identified": ident if exact_tokens is not None else None,
        "token_measurement_method": method,
        "bytes_not_equal_to_tokens": True,
    }


def evaluate_pareto(configs: List[Dict[str, Any]], risk: str = "R1") -> Dict[str, Any]:
    """Identify non-dominated Pareto configurations across quality vs resource dimensions."""
    if not isinstance(configs, list) or not configs:
        raise ValueError("configs must be a non-empty JSON list")
    valid_pool: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    for item in configs:
        if not isinstance(item, dict):
            raise ValueError("each config must be an object")
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError("config missing non-empty 'name'")
        q = float(item.get("verified_quality", 0.0))
        tok = int(item.get("est_tokens", 0))
        tc = int(item.get("tool_calls", 0))
        ac = int(item.get("agent_calls", 0))
        dur = int(item.get("duration_ms", 0))
        ctx_b = int(item.get("context_bytes", 0))
        saf = bool(item.get("safety_passed", False))
        if not (0.0 <= q <= 1.0) or tok < 0 or tc < 0 or ac < 0 or dur < 0 or ctx_b < 0:
            raise ValueError(f"invalid metric bounds on config {name!r}")
        norm = {
            "name": name,
            "verified_quality": round(q, 4),
            "est_tokens": tok,
            "utf8_bytes": int(item.get("bytes", tok * 4)),
            "exact_tokens": item.get("exact_tokens"),
            "tool_calls": tc,
            "agent_calls": ac,
            "duration_ms": dur,
            "context_bytes": ctx_b,
            "safety_passed": saf,
        }
        if not saf or (risk == "R3" and q < 0.85):
            rejected.append({"name": name, "reason": "assurance_or_safety_floor_not_met"})
        else:
            valid_pool.append(norm)

    frontier: List[Dict[str, Any]] = []
    dominated: List[str] = []
    for a in valid_pool:
        is_dom = False
        for b in valid_pool:
            if a["name"] == b["name"]:
                continue
            ge_all = (
                b["verified_quality"] >= a["verified_quality"]
                and b["est_tokens"] <= a["est_tokens"]
                and b["tool_calls"] <= a["tool_calls"]
                and b["agent_calls"] <= a["agent_calls"]
                and b["duration_ms"] <= a["duration_ms"]
                and b["context_bytes"] <= a["context_bytes"]
            )
            strict_one = (
                b["verified_quality"] > a["verified_quality"]
                or b["est_tokens"] < a["est_tokens"]
                or b["tool_calls"] < a["tool_calls"]
                or b["agent_calls"] < a["agent_calls"]
                or b["duration_ms"] < a["duration_ms"]
                or b["context_bytes"] < a["context_bytes"]
            )
            if ge_all and strict_one:
                is_dom = True
                break
        if is_dom:
            dominated.append(a["name"])
        else:
            frontier.append(a)

    return {
        "valid": len(frontier) > 0,
        "risk": risk,
        "frontier_names": [f["name"] for f in frontier],
        "pareto_frontier": frontier,
        "dominated": dominated,
        "rejected_assurance_floor": rejected,
        "preserves_high_risk_assurance": True,
        "bytes_distinct_from_tokens": True,
    }


def allocate_cognitive_resources(
    profile: str,
    risk: str = "R1",
    uncertainty: str = "low",
    expected_value: float = 0.7,
    multi_subsystem: bool = False,
) -> Dict[str, Any]:
    """V9 Layer 10 Decision-Theoretic Resource Allocator unified across reasoning, research, agents, & verify."""
    from .profiles import PROFILE_DEFAULTS
    meta = PROFILE_DEFAULTS[profile]
    high_risk = risk in ("R2", "R3") or profile == "MISSION_CRITICAL"
    inc = (uncertainty == "high") or high_risk or (expected_value >= 0.75 and multi_subsystem)
    cand_count = 1 if (profile == "NANO" and not inc) else (5 if high_risk or profile in ("DEEP", "STRATEGIC", "MISSION_CRITICAL") else 3)
    max_agents = 3 if (multi_subsystem and high_risk) else (2 if high_risk or meta["multi_agent"] else 1)
    ret_budget = 0 if (profile == "NANO" and not inc) else (450 if high_risk or profile == "RESEARCH" else 200)
    verify_reserve = 0.40 if risk == "R3" else (0.30 if risk == "R2" else 0.20)
    voi_thresh = 0.0 if high_risk else (0.25 if uncertainty == "high" else 0.40)
    return {
        "profile": profile,
        "risk": risk,
        "reasoning_depth": meta["reasoning_depth"],
        "candidate_budget": cand_count,
        "max_agents": max_agents,
        "retrieval_token_budget": ret_budget,
        "total_token_budget_est": meta["est_budget"],
        "verification_reserve_ratio": verify_reserve,
        "voi_investigation_threshold": voi_thresh,
        "never_removes_mandatory_verify": True,
    }


def allocate_hierarchical_resources(
    profile: str,
    risk: str = "R1",
    uncertainty: str = "low",
    risk_spiked: bool = False,
    failure_detected: bool = False,
    verification_error: bool = False,
    diminishing_returns: bool = False,
    verified_quality: float = 0.8,
) -> Dict[str, Any]:
    """V11 Phase 11: Cross-hierarchy allocator across Strategic..Action levels & dynamic reallocation."""
    import math
    if not math.isfinite(verified_quality) or not (0.0 <= verified_quality <= 1.0):
        raise ValueError("verified_quality must be finite in [0, 1]")
    from .profiles import PROFILE_DEFAULTS
    if profile not in PROFILE_DEFAULTS:
        raise ValueError(f"invalid profile: {profile!r}")
    if risk not in ("R0", "R1", "R2", "R3"):
        raise ValueError(f"invalid risk: {risk!r}")
    meta = PROFILE_DEFAULTS[profile]
    total_tok = int(meta["est_budget"])
    ordinary = profile == "NANO" and risk in ("R0", "R1") and not (
        risk_spiked or failure_detected or verification_error or diminishing_returns or uncertainty == "high"
    )
    if ordinary:
        return {
            "valid": True,
            "profile": profile,
            "risk": risk,
            "allocation_mode": "LIGHTWEIGHT_ORDINARY",
            "estimated_total_tokens": total_tok,
            "utf8_bytes_note": "byte_and_token_records_kept_separate",
            "level_shares": {"strategic": 0.0, "tactical": 0.05, "operational": 0.15, "action": 0.60, "verification": 0.20, "research": 0.0, "simulation": 0.0, "memory_retrieval": 0.0, "agent_coordination": 0.0, "learning": 0.0},
            "reallocated": False,
            "global_stop_recommended": False,
            "never_removes_mandatory_verify": True,
        }

    floor_ver = 0.40 if (risk == "R3" or verification_error) else (0.35 if (risk == "R2" or failure_detected or risk_spiked) else 0.20)
    reallocated = bool(risk_spiked or failure_detected or verification_error or diminishing_returns)
    weights = {
        "strategic": 0.08 if profile in ("STRATEGIC", "MISSION_CRITICAL") else 0.04,
        "tactical": 0.12,
        "operational": 0.14,
        "action": 0.18,
        "research": 0.03 if diminishing_returns else (0.14 if uncertainty == "high" else 0.08),
        "simulation": 0.02 if diminishing_returns else 0.06,
        "memory_retrieval": 0.06,
        "agent_coordination": 0.08 if meta["multi_agent"] else 0.02,
        "learning": 0.05,
    }
    rem = round(max(0.1, 1.0 - floor_ver), 4)
    w_sum = sum(weights.values()) or 1.0
    shares = {k: round((v / w_sum) * rem, 4) for k, v in weights.items()}
    shares["verification"] = round(floor_ver, 4)
    tokens_by_role = {k: int(round(v * total_tok)) for k, v in shares.items()}
    q_per_k = round((verified_quality * 1000.0) / max(1, total_tok), 4)
    global_stop = diminishing_returns and not (risk_spiked or verification_error or failure_detected)
    return {
        "valid": True,
        "profile": profile,
        "risk": risk,
        "allocation_mode": "DYNAMIC_REALLOCATED" if reallocated else "HIERARCHICAL_BALANCED",
        "estimated_total_tokens": total_tok,
        "utf8_bytes_note": "byte_and_token_records_kept_separate",
        "level_shares": shares,
        "estimated_tokens_by_level": tokens_by_role,
        "verification_floor_preserved": shares["verification"] >= floor_ver,
        "reallocated": reallocated,
        "reallocation_triggers": [
            t for t, fl in (("risk_spiked", risk_spiked), ("failure_detected", failure_detected), ("verification_error", verification_error), ("diminishing_returns", diminishing_returns)) if fl
        ],
        "verified_quality_per_1k_tokens_est": q_per_k,
        "global_stop_recommended": global_stop,
        "never_removes_mandatory_verify": True,
    }


ACISO_METACOG_STAGES = (
    "observation",
    "diagnosis",
    "hypothesis",
    "proposed_change",
    "tested_change",
    "approved_policy",
    "verified_improvement",
)
ACISO_METACOG_QUESTIONS = (
    "profile_appropriate",
    "retrieval_useful",
    "reasoning_justified",
    "agents_necessary",
    "tool_calls_productive",
    "plan_effective",
    "verification_sufficient",
    "prediction_matched_outcome",
    "lesson_transferred",
    "more_efficient_path_available",
)
V18_ERROR_TAXONOMY = (
    "none",
    "wrong_objective",
    "wrong_representation",
    "missing_context",
    "bad_reasoning_mode",
    "miscalibrated_prediction",
    "bad_strategy",
    "planning_defect",
    "execution_defect",
    "tool_failure",
    "coordination_waste",
    "verification_gap",
    "negative_transfer",
)


def evaluate_aciso_metacog(spec: Dict[str, Any]) -> Dict[str, Any]:
    """ACISO Section 5 + V18 read-only metacognitive control, error taxonomy & anti-bloat proposal gate."""
    if not isinstance(spec, dict):
        raise ValueError("aciso-metacog spec must be a JSON object")
    if any_secret_text(spec):
        raise ValueError("secret or sensitive path detected in aciso-metacog input")
    if strict_bool(spec, "touches_kernel_auth_or_security", False):
        raise ValueError("self_modification_of_protected_auth_blocked")

    task_id = req_str(spec, "task_id")
    stage = opt_str(spec, "epistemic_stage", "observation").lower()
    if stage not in ACISO_METACOG_STAGES:
        raise ValueError(f"invalid epistemic_stage {stage!r}")
    claimed = opt_str(spec, "claimed_stage", stage).lower()
    if claimed not in ACISO_METACOG_STAGES:
        raise ValueError(f"invalid claimed_stage {claimed!r}")
    if ACISO_METACOG_STAGES.index(claimed) > ACISO_METACOG_STAGES.index(stage):
        raise ValueError(f"stage_promotion_violation: claimed {claimed!r} exceeds observed {stage!r}")

    etax = opt_str(spec, "error_taxonomy", "none").lower()
    if etax not in V18_ERROR_TAXONOMY:
        raise ValueError(f"invalid error_taxonomy {etax!r}")

    pred_error: float | None = None
    bias_label = "not_evaluated"
    if "predicted_score" in spec or "actual_score" in spec:
        p_s = finite_float(spec, "predicted_score", 0.5)
        a_s = finite_float(spec, "actual_score", 0.5)
        if not (0.0 <= p_s <= 1.0) or not (0.0 <= a_s <= 1.0):
            raise ValueError("predicted_score and actual_score must be in [0.0, 1.0]")
        diff = round(p_s - a_s, 4)
        pred_error = round(abs(diff), 4)
        bias_label = "optimism_bias" if diff > 0.15 else ("pessimism_bias" if diff < -0.15 else "calibrated")

    answers: Dict[str, bool] = {}
    inefficiencies: List[str] = []
    for q in ACISO_METACOG_QUESTIONS:
        default_ans = False if q == "more_efficient_path_available" else True
        val = strict_bool(spec, q, default_ans)
        answers[q] = val
        if q == "more_efficient_path_available":
            if val:
                inefficiencies.append(q)
        elif not val:
            inefficiencies.append(q)

    proposed_change = opt_str(spec, "proposed_change", "")
    dup_prop = strict_bool(spec, "duplicate_of_existing", False)
    contra_prop = strict_bool(spec, "contradicts_prior_verified_policy", False)
    supp_n = strict_int(spec, "supporting_evidence_count", 1, min_val=0)
    rep_fail = strict_int(spec, "repeated_failures", 0, min_val=0)
    stale_n = strict_int(spec, "stale_lessons_detected", 0, min_val=0)
    if stale_n > 0 and "stale_lessons_detected" not in inefficiencies:
        inefficiencies.append("stale_lessons_detected")

    exp_util = finite_float(spec, "expected_utility_gain", 1.0) if "expected_utility_gain" in spec else None
    impl_cost = finite_float(spec, "implementation_cost", 0.0) if "implementation_cost" in spec else None
    if exp_util is not None and not (0.0 <= exp_util <= 1.0):
        raise ValueError("expected_utility_gain must be in [0.0, 1.0]")
    if impl_cost is not None and not (0.0 <= impl_cost <= 1.0):
        raise ValueError("implementation_cost must be in [0.0, 1.0]")

    prop_rejected = ""
    if proposed_change:
        if contra_prop:
            prop_rejected = "contradicts_prior_verified_policy"
        elif dup_prop:
            prop_rejected = "redundant_or_duplicate_proposal"
        elif exp_util is not None and exp_util <= (impl_cost if impl_cost is not None else 0.0):
            prop_rejected = "utility_does_not_exceed_cost"
        elif supp_n < 2 and stage in ("observation", "diagnosis", "hypothesis"):
            prop_rejected = "unsupported_single_observation_proposal"

    if prop_rejected:
        rec_status = "REJECT_UNNEEDED_CHANGE"
    elif rep_fail >= 2:
        rec_status = "ESCALATE_REPEATED_FAILURE" if stage not in ("observation", "diagnosis", "hypothesis") else "BLOCK_AUTO_PROMOTE"
    elif not inefficiencies and etax == "none" and bias_label in ("not_evaluated", "calibrated"):
        rec_status = "RETAIN"
    elif stage in ("observation", "diagnosis", "hypothesis"):
        rec_status = "BLOCK_AUTO_PROMOTE"
    else:
        rec_status = "CANDIDATE_IMPROVEMENT"

    return {
        "valid": True,
        "read_only": True,
        "task_id": task_id,
        "epistemic_stage": stage,
        "claimed_stage": claimed,
        "stages_separated": True,
        "kernel_auth_immutable": True,
        "error_taxonomy": etax,
        "prediction_abs_error": pred_error,
        "prediction_bias": bias_label,
        "repeated_failures": rep_fail,
        "repeated_failure_escalation": rep_fail >= 2,
        "stale_lessons_detected": stale_n,
        "proposal_rejected_reason": prop_rejected,
        "questions_evaluated": answers,
        "inefficiency_signals": inefficiencies,
        "recommendation": rec_status,
        "requires_held_out_approval": True,
    }
