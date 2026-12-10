#!/usr/bin/env python3
"""APEX INFINITY V6 — Cognitive Efficiency & Token Intelligence Engine (CETIE) CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from apex_common import evaluate_validated_cache
from efficiency import attach_compact_flag, emit, loads_strict, set_compact_mode, set_format_mode
from efficiency.optimizers import adapt_response, allocate_cognitive_resources, allocate_hierarchical_resources, check_stopping, compress_tool_output, compute_metrics, evaluate_aciso_metacog, evaluate_agent_cost, evaluate_efficiency_reflection, evaluate_pareto, measure_text_footprint, run_preflight, run_settle
from efficiency.profiles import PROFILES, select_profile
from efficiency.token_budget import evaluate_budget


def main() -> int:
    p = argparse.ArgumentParser(prog="apex-cetie.py", description="APEX INFINITY V6 CETIE Resource & Token Intelligence")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp_p = sub.add_parser("profile", help="Select least-expensive adaptive cognitive profile")
    sp_p.add_argument("--complexity", default="simple", choices=["simple", "moderate", "complex"])
    sp_p.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
    sp_p.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_p.add_argument("--reversible", action="store_true")
    sp_p.add_argument("--deps-count", type=int, default=0)
    sp_p.add_argument("--needs-research", action="store_true")
    sp_p.add_argument("--strategic", action="store_true")
    sp_p.add_argument("--deterministic", action="store_true")
    sp_p.add_argument("--requested-depth", default="", choices=["", *PROFILES])
    sp_p.add_argument("--risk-spike", action="store_true")
    sp_p.add_argument("--no-extra-benefit", action="store_true")
    sp_p.set_defaults(func=lambda a: emit(select_profile(a.complexity, a.uncertainty, a.risk, a.reversible, a.deps_count, a.needs_research, a.strategic, a.deterministic, a.requested_depth, a.risk_spike, a.no_extra_benefit), 0))

    def _run_budget(a: argparse.Namespace) -> int:
        try:
            spent = loads_strict(a.spent, "spent JSON")
            if not isinstance(spent, dict):
                return emit({"error": "spent must be a JSON object"}, 1)
            return emit(
                evaluate_budget(
                    a.profile,
                    spent,
                    a.total_budget,
                    aciso_mode=a.aciso,
                    reserved_verify_ratio=a.reserved_verify_ratio,
                    tokenizer_exact=a.tokenizer_exact,
                ),
                0,
            )
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_b = sub.add_parser("budget", help="Evaluate hierarchical 9-bucket or ACISO 10-bucket token budget")
    sp_b.add_argument("--profile", default="STANDARD", choices=list(PROFILES))
    sp_b.add_argument("--spent", default="{}")
    sp_b.add_argument("--total-budget", type=int, default=0)
    sp_b.add_argument("--aciso", action="store_true", help="Use ACISO 10-category resource tracking + reserved verify capacity")
    sp_b.add_argument("--reserved-verify-ratio", type=float, default=0.0)
    sp_b.add_argument("--tokenizer-exact", action="store_true")
    sp_b.set_defaults(func=_run_budget)

    sp_a = sub.add_parser("agent-cost", help="Evaluate whether multi-agent spawning is justified")
    sp_a.add_argument("--independent", action="store_true")
    sp_a.add_argument("--expected-gain", type=float, default=0.5)
    sp_a.add_argument("--coord-overhead", type=float, default=1.0)
    sp_a.add_argument("--needs-verify", action="store_true")
    sp_a.add_argument("--token-cost", type=float, default=1000.0)
    sp_a.set_defaults(func=lambda a: emit(evaluate_agent_cost(a.independent, a.expected_gain, a.coord_overhead, a.needs_verify, a.token_cost), 0))

    def _run_comp(a: argparse.Namespace) -> int:
        try:
            raw = a.text if a.text else (sys.stdin.read() if not sys.stdin.isatty() else "")
            seen = loads_strict(a.seen_hashes, "seen_hashes JSON") if a.seen_hashes else []
            if not isinstance(seen, list):
                return emit({"error": "seen_hashes must be a JSON array"}, 1)
            return emit(compress_tool_output(raw, a.max_chars, seen), 0)
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_c = sub.add_parser("compress-output", help="Compress noisy tool output via --text or stdin while preserving evidence")
    sp_c.add_argument("--text", default="")
    sp_c.add_argument("--max-chars", type=int, default=1200)
    sp_c.add_argument("--seen-hashes", default="")
    sp_c.set_defaults(func=_run_comp)

    sp_s = sub.add_parser("stop-check", help="Adaptive reasoning termination check")
    sp_s.add_argument("--outcome-achieved", action="store_true")
    sp_s.add_argument("--evidence-sufficient", action="store_true")
    sp_s.add_argument("--criteria-satisfied", action="store_true")
    sp_s.add_argument("--voi-low", action="store_true")
    sp_s.add_argument("--uncertainty-acceptable", action="store_true")
    sp_s.add_argument("--critical-uncertainty", action="store_true")
    sp_s.add_argument("--high-risk-unverified", action="store_true")
    sp_s.set_defaults(func=lambda a: emit(check_stopping(a.outcome_achieved, a.evidence_sufficient, a.criteria_satisfied, a.voi_low, a.uncertainty_acceptable, a.critical_uncertainty, a.high_risk_unverified), 0))

    sp_r = sub.add_parser("response-mode", help="Select concise vs thorough response adaptation")
    sp_r.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_r.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_r.add_argument("--requested-detail", default="auto")
    sp_r.set_defaults(func=lambda a: emit(adapt_response(a.complexity, a.risk, a.requested_detail), 0))

    def _run_met(a: argparse.Namespace) -> int:
        try:
            return emit(compute_metrics(a.est_tokens, a.verified_passed, a.redundant_tokens, a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls), 0)
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_m = sub.add_parser("metrics", help="Compute multi-objective resource & token efficiency metrics")
    sp_m.add_argument("--est-tokens", type=int, required=True)
    sp_m.add_argument("--verified-passed", action="store_true")
    sp_m.add_argument("--redundant-tokens", type=int, default=0)
    sp_m.add_argument("--context-used", type=int, default=500)
    sp_m.add_argument("--context-budget", type=int, default=1000)
    sp_m.add_argument("--tool-calls", type=int, default=1)
    sp_m.add_argument("--useful-tool-calls", type=int, default=1)
    sp_m.set_defaults(func=_run_met)

    def _run_aae(a: argparse.Namespace) -> int:
        try:
            return emit(
                evaluate_efficiency_reflection(
                    a.profile, a.complexity, a.risk, a.est_tokens, a.redundant_tokens,
                    a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls,
                    a.agents_spawned, a.verified_passed,
                ),
                0,
            )
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_aae = sub.add_parser("after-action-eval", help="V7 Domain 9.9 post-invocation efficiency learning reflection")
    sp_aae.add_argument("--profile", required=True, choices=list(PROFILES))
    sp_aae.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_aae.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_aae.add_argument("--est-tokens", type=int, required=True)
    sp_aae.add_argument("--redundant-tokens", type=int, default=0)
    sp_aae.add_argument("--context-used", type=int, default=500)
    sp_aae.add_argument("--context-budget", type=int, default=1000)
    sp_aae.add_argument("--tool-calls", type=int, default=1)
    sp_aae.add_argument("--useful-tool-calls", type=int, default=1)
    sp_aae.add_argument("--agents-spawned", type=int, default=0)
    sp_aae.add_argument("--verified-passed", action="store_true")
    sp_aae.set_defaults(func=_run_aae)

    def _run_pf(a: argparse.Namespace) -> int:
        try:
            payload, code = run_preflight(
                a.complexity, a.uncertainty, a.risk, not a.irreversible,
                a.action_type, a.query, a.learn_db, a.token_budget,
                a.deps_count, a.needs_research, a.strategic, a.deterministic,
                a.multi_subsystem, a.force_retrieve, a.discover_skills, a.stack, a.skills_dir,
                a.cwd, a.ml_db, a.context,
            )
            return emit(payload, code)
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_pf = sub.add_parser("preflight", help="Single-shot compact startup: profile + pipeline + FTS5 + skill-route")
    sp_pf.add_argument("--complexity", default="simple", choices=["simple", "moderate", "complex"])
    sp_pf.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
    sp_pf.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_pf.add_argument("--irreversible", action="store_true")
    sp_pf.add_argument("--action-type", default="edit", choices=["read_only", "edit", "deploy", "irrev"])
    sp_pf.add_argument("--query", default="")
    sp_pf.add_argument("--learn-db", default="")
    sp_pf.add_argument("--token-budget", type=int, default=200)
    sp_pf.add_argument("--deps-count", type=int, default=0)
    sp_pf.add_argument("--needs-research", action="store_true")
    sp_pf.add_argument("--strategic", action="store_true")
    sp_pf.add_argument("--deterministic", action="store_true")
    sp_pf.add_argument("--multi-subsystem", action="store_true")
    sp_pf.add_argument("--force-retrieve", action="store_true")
    sp_pf.add_argument("--discover-skills", action="store_true")
    sp_pf.add_argument("--stack", default="")
    sp_pf.add_argument("--skills-dir", default="")
    sp_pf.add_argument("--cwd", default="")
    sp_pf.add_argument("--ml-db", default="")
    sp_pf.add_argument("--context", default="", help="Applicability context keywords for retrieval ranking")
    sp_pf.set_defaults(func=_run_pf)

    def _run_st(a: argparse.Namespace) -> int:
        try:
            app_imp = True if a.applied_improved else (False if a.applied_failed else None)
            payload, code = run_settle(
                a.profile, a.complexity, a.risk, a.est_tokens, a.redundant_tokens,
                a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls,
                a.agents_spawned, a.verified_passed, a.learn_db, a.outcome,
                a.category, a.principle, a.applicability, a.project_terms, a.no_lesson,
                a.skills_used, a.ml_db, a.record_experience, a.reasoning_method,
                a.source_domain, a.failure_taxonomy, a.applied_learn_ids, app_imp,
            )
            return emit(payload, code)
        except ValueError as exc:
            return emit({"error": str(exc)}, 1)

    sp_st = sub.add_parser("settle", help="Single-shot teardown: efficiency reflection + stop gate + privacy-safe lesson & skill telemetry")
    sp_st.add_argument("--profile", required=True, choices=list(PROFILES))
    sp_st.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
    sp_st.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_st.add_argument("--est-tokens", type=int, required=True)
    sp_st.add_argument("--redundant-tokens", type=int, default=0)
    sp_st.add_argument("--context-used", type=int, default=500)
    sp_st.add_argument("--context-budget", type=int, default=1000)
    sp_st.add_argument("--tool-calls", type=int, default=1)
    sp_st.add_argument("--useful-tool-calls", type=int, default=1)
    sp_st.add_argument("--agents-spawned", type=int, default=0)
    sp_st.add_argument("--verified-passed", action="store_true")
    sp_st.add_argument("--learn-db", default="")
    sp_st.add_argument("--outcome", default="success", choices=["success", "partial", "failure", "blocked", "recovered"])
    sp_st.add_argument("--category", default="efficiency")
    sp_st.add_argument("--principle", default="")
    sp_st.add_argument("--applicability", default="")
    sp_st.add_argument("--project-terms", default="")
    sp_st.add_argument("--no-lesson", action="store_true")
    sp_st.add_argument("--skills-used", default="")
    sp_st.add_argument("--ml-db", default="")
    sp_st.add_argument("--record-experience", action="store_true", help="Record compact privacy-filtered invocation experience into learning DB")
    sp_st.add_argument("--reasoning-method", default="adaptive")
    sp_st.add_argument("--source-domain", default="general")
    sp_st.add_argument("--failure-taxonomy", default="none")
    sp_st.add_argument("--applied-learn-ids", default="", help="Comma-separated learn_ids applied during this invocation")
    sp_st.add_argument("--applied-improved", action="store_true", help="Mark applied lessons as having improved the outcome")
    sp_st.add_argument("--applied-failed", action="store_true", help="Mark applied lessons as unhelpful/harmful")
    sp_st.set_defaults(func=_run_st)

    def _run_par(a: argparse.Namespace) -> int:
        try:
            cfgs = loads_strict(a.configs, "configs JSON")
            res = evaluate_pareto(cfgs, a.risk)
            return emit(res, 0 if res["valid"] else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_par = sub.add_parser("pareto", help="V8 multi-objective quality vs resource Pareto frontier evaluator")
    sp_par.add_argument("--configs", required=True)
    sp_par.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_par.set_defaults(func=_run_par)

    def _run_tok(a: argparse.Namespace) -> int:
        raw = a.text if a.text else (sys.stdin.read() if not sys.stdin.isatty() else "")
        return emit(measure_text_footprint(raw, a.tokenizer_id), 0)

    sp_tok = sub.add_parser("estimate-tokens", help="Separate UTF-8 byte measurements from token estimates")
    sp_tok.add_argument("--text", default="")
    sp_tok.add_argument("--tokenizer-id", default="")
    sp_tok.set_defaults(func=_run_tok)

    sp_alloc = sub.add_parser("allocate-resources", help="V9 decision-theoretic resource allocator")
    sp_alloc.add_argument("--profile", required=True, choices=list(PROFILES))
    sp_alloc.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_alloc.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
    sp_alloc.add_argument("--expected-value", type=float, default=0.7)
    sp_alloc.add_argument("--multi-subsystem", action="store_true")
    sp_alloc.set_defaults(func=lambda a: emit(allocate_cognitive_resources(a.profile, a.risk, a.uncertainty, a.expected_value, a.multi_subsystem), 0))

    def _run_hb(a: argparse.Namespace) -> int:
        try:
            res = allocate_hierarchical_resources(
                a.profile, a.risk, a.uncertainty, a.risk_spiked, a.failure_detected,
                a.verification_error, a.diminishing_returns, a.verified_quality,
            )
            return emit(res, 0)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_hb = sub.add_parser("hierarchical-budget", help="V11 cross-hierarchy resource allocator & global stopping controller")
    sp_hb.add_argument("--profile", required=True, choices=list(PROFILES))
    sp_hb.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
    sp_hb.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
    sp_hb.add_argument("--risk-spiked", action="store_true")
    sp_hb.add_argument("--failure-detected", action="store_true")
    sp_hb.add_argument("--verification-error", action="store_true")
    sp_hb.add_argument("--diminishing-returns", action="store_true")
    sp_hb.add_argument("--verified-quality", type=float, default=0.8)
    sp_hb.set_defaults(func=_run_hb)

    def _run_meta(a: argparse.Namespace) -> int:
        import json as _json
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import has_secret_text
        from v12 import run_metareasoning
        try:
            spec = loads_strict(a.spec, "metareason JSON")
            if has_secret_text(_json.dumps(spec, sort_keys=True, allow_nan=False)):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = run_metareasoning(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_mr12 = sub.add_parser("metareason", help="V12 Rational Metareasoning, Value-of-Computation & Anytime Control")
    sp_mr12.add_argument("--spec", required=True)
    sp_mr12.set_defaults(func=_run_meta)

    def _run_org_econ(a: argparse.Namespace) -> int:
        import json as _json
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import has_secret_text
        from v13 import evaluate_org_economics
        try:
            spec = loads_strict(a.spec, "org-economics JSON")
            if has_secret_text(_json.dumps(spec, sort_keys=True, allow_nan=False)):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = evaluate_org_economics(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_oe13 = sub.add_parser("org-economics", help="V13 Unified Resource Economics & Stopping Controller")
    sp_oe13.add_argument("--spec", required=True)
    sp_oe13.set_defaults(func=_run_org_econ)

    def _run_sim_budget(a: argparse.Namespace) -> int:
        import json as _json
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import has_secret_text
        from v14 import evaluate_simulation_budget
        try:
            spec = loads_strict(a.spec, "sim-budget JSON")
            if has_secret_text(_json.dumps(spec, sort_keys=True, allow_nan=False)):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = evaluate_simulation_budget(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_sb14 = sub.add_parser("sim-budget", help="V14 Predictive Simulation Budget, VOC & Assurance Controller")
    sp_sb14.add_argument("--spec", required=True)
    sp_sb14.set_defaults(func=_run_sim_budget)

    def _run_research_budget(a: argparse.Namespace) -> int:
        import json as _json
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import has_secret_text
        from v15 import evaluate_research_budget
        try:
            spec = loads_strict(a.spec, "research-budget JSON")
            if has_secret_text(_json.dumps(spec, sort_keys=True, allow_nan=False)):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = evaluate_research_budget(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_rb15 = sub.add_parser("research-budget", help="V15 Domain 9 Research Agenda, Portfolio & Value/Cost Stopping Controller")
    sp_rb15.add_argument("--spec", required=True)
    sp_rb15.set_defaults(func=_run_research_budget)

    def _run_decision_budget(a: argparse.Namespace) -> int:
        import json as _json
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import any_secret_text
        from v16 import evaluate_decision_budget
        try:
            spec = loads_strict(a.spec, "decision-budget JSON")
            if any_secret_text(spec):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = evaluate_decision_budget(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_db16 = sub.add_parser("decision-budget", help="V16 Part V/XIII Decision Analysis & Verification Economics Controller")
    sp_db16.add_argument("--spec", required=True)
    sp_db16.set_defaults(func=_run_decision_budget)

    def _run_assurance_budget(a: argparse.Namespace) -> int:
        _sc_dir = str(Path(__file__).resolve().parent)
        if _sc_dir not in sys.path:
            sys.path.insert(0, _sc_dir)
        from efficiency import loads_strict
        from v11._common import any_secret_text
        from v17 import evaluate_assurance_budget
        try:
            spec = loads_strict(a.spec, "assurance-budget JSON")
            if any_secret_text(spec):
                return emit({"valid": False, "error": "secret_rejected"}, 1)
            res = evaluate_assurance_budget(spec)
            return emit(res, 0 if res.get("valid", False) else 1)
        except (ValueError, OverflowError, TypeError) as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_ab17 = sub.add_parser("assurance-budget", help="V17 Domain 7 Risk-Adaptive Assurance & Debt Economics")
    sp_ab17.add_argument("--spec", required=True)
    sp_ab17.set_defaults(func=_run_assurance_budget)

    def _run_aciso_mc(a: argparse.Namespace) -> int:
        try:
            spec = loads_strict(a.spec, "aciso-metacog JSON")
            res = evaluate_aciso_metacog(spec)
            return emit(res, 0)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_amc = sub.add_parser("aciso-metacog", help="ACISO 10-question read-only metacognitive control & 7-stage separation")
    sp_amc.add_argument("--spec", required=True)
    sp_amc.set_defaults(func=_run_aciso_mc)

    def _run_cache_chk(a: argparse.Namespace) -> int:
        try:
            spec = loads_strict(a.spec, "cache-check JSON")
            res = evaluate_validated_cache(spec)
            return emit(res, 0)
        except ValueError as exc:
            return emit({"valid": False, "error": str(exc)}, 1)

    sp_cchk = sub.add_parser("cache-check", help="ACISO Section 3.6 validated computation cache (freshness + auth + invalidation)")
    sp_cchk.add_argument("--spec", required=True)
    sp_cchk.set_defaults(func=_run_cache_chk)

    attach_compact_flag(p)
    args = p.parse_args()
    set_compact_mode(getattr(args, "compact", False))
    set_format_mode(getattr(args, "format", "json"))
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
