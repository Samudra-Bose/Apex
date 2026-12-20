#!/usr/bin/env python3
"""APEX INFINITY V6 — Cognitive Efficiency & Token Intelligence Engine (CETIE) CLI."""

from __future__ import annotations

import _sqlite3
import importlib
import os
import sys

TYPE_CHECKING = False
if TYPE_CHECKING:
    from typing import Any, Callable, Dict, Optional, Tuple

_CETIE_DIR = os.path.dirname(os.path.abspath(__file__))
if _CETIE_DIR not in sys.path:
    sys.path.insert(0, _CETIE_DIR)

from cli_lazy import cli_entry, parse_lazy_cli  # noqa: E402


def _opt() -> Any:
    return importlib.import_module("efficiency.optimizers")


def _emit(payload: Dict[str, Any], code: int = 0) -> int:
    return importlib.import_module("efficiency").emit(payload, code)


def _profiles() -> Any:
    return importlib.import_module("efficiency.profiles")


def _profile_choices() -> Any:
    return importlib.import_module("cli_backends.consts").PROFILES


def _loads_strict(raw: str, label: str) -> Any:
    return importlib.import_module("efficiency").loads_strict(raw, label)


def _run_spec_eval(raw_spec: str, label: str, mod_name: str, fn_name: str, *, recursive_secret: bool = False) -> int:
    import json as _json

    from apex_common import any_secret_text, has_secret_text

    mod = importlib.import_module(mod_name)
    try:
        spec = _loads_strict(raw_spec, label)
        has_sec = any_secret_text(spec) if recursive_secret else has_secret_text(_json.dumps(spec, sort_keys=True, allow_nan=False))
        if has_sec:
            return _emit({"valid": False, "error": "secret_rejected"}, 1)
        res = getattr(mod, fn_name)(spec)
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def _build_cetie_specs() -> Dict[str, Tuple[str, Callable[[Any, Optional[str]], None]]]:
    def _b_profile(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--complexity", default="simple", choices=["simple", "moderate", "complex"])
        sp.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--reversible", action="store_true")
        sp.add_argument("--deps-count", type=int, default=0)
        sp.add_argument("--needs-research", action="store_true")
        sp.add_argument("--strategic", action="store_true")
        sp.add_argument("--deterministic", action="store_true")
        sp.add_argument("--requested-depth", default="", choices=["", *_profile_choices()])
        sp.add_argument("--risk-spike", action="store_true")
        sp.add_argument("--no-extra-benefit", action="store_true")
        sp.set_defaults(func=lambda a: _emit(_profiles().select_profile(a.complexity, a.uncertainty, a.risk, a.reversible, a.deps_count, a.needs_research, a.strategic, a.deterministic, a.requested_depth, a.risk_spike, a.no_extra_benefit), 0))

    def _run_budget(a: Any) -> int:
        from efficiency.token_budget import evaluate_budget
        try:
            spent = _loads_strict(a.spent, "spent JSON")
            if not isinstance(spent, dict):
                return _emit({"error": "spent must be a JSON object"}, 1)
            return _emit(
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
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_budget(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--profile", default="STANDARD", choices=list(_profile_choices()))
        sp.add_argument("--spent", default="{}")
        sp.add_argument("--total-budget", type=int, default=0)
        sp.add_argument("--aciso", action="store_true", help="Use ACISO 10-category resource tracking + reserved verify capacity")
        sp.add_argument("--reserved-verify-ratio", type=float, default=0.0)
        sp.add_argument("--tokenizer-exact", action="store_true")
        sp.set_defaults(func=_run_budget)

    def _b_agent_cost(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--independent", action="store_true")
        sp.add_argument("--expected-gain", type=float, default=0.5)
        sp.add_argument("--coord-overhead", type=float, default=1.0)
        sp.add_argument("--needs-verify", action="store_true")
        sp.add_argument("--token-cost", type=float, default=1000.0)
        sp.set_defaults(func=lambda a: _emit(_opt().evaluate_agent_cost(a.independent, a.expected_gain, a.coord_overhead, a.needs_verify, a.token_cost), 0))

    def _run_comp(a: Any) -> int:
        try:
            raw = a.text if a.text else (sys.stdin.read() if not sys.stdin.isatty() else "")
            seen = _loads_strict(a.seen_hashes, "seen_hashes JSON") if a.seen_hashes else []
            if not isinstance(seen, list):
                return _emit({"error": "seen_hashes must be a JSON array"}, 1)
            return _emit(_opt().compress_tool_output(raw, a.max_chars, seen), 0)
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_compress(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--text", default="")
        sp.add_argument("--max-chars", type=int, default=1200)
        sp.add_argument("--seen-hashes", default="")
        sp.set_defaults(func=_run_comp)

    def _b_stop(sp: Any, _s: Optional[str]) -> None:
        for flag in (
            "--outcome-achieved", "--evidence-sufficient", "--criteria-satisfied",
            "--voi-low", "--uncertainty-acceptable", "--critical-uncertainty",
            "--high-risk-unverified",
        ):
            sp.add_argument(flag, action="store_true")
        sp.set_defaults(func=lambda a: _emit(_opt().check_stopping(a.outcome_achieved, a.evidence_sufficient, a.criteria_satisfied, a.voi_low, a.uncertainty_acceptable, a.critical_uncertainty, a.high_risk_unverified), 0))

    def _b_response_mode(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--requested-detail", default="auto")
        sp.set_defaults(func=lambda a: _emit(_opt().adapt_response(a.complexity, a.risk, a.requested_detail), 0))

    def _run_met(a: Any) -> int:
        try:
            return _emit(_opt().compute_metrics(a.est_tokens, a.verified_passed, a.redundant_tokens, a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls), 0)
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_metrics(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--est-tokens", type=int, required=True)
        sp.add_argument("--verified-passed", action="store_true")
        sp.add_argument("--redundant-tokens", type=int, default=0)
        sp.add_argument("--context-used", type=int, default=500)
        sp.add_argument("--context-budget", type=int, default=1000)
        sp.add_argument("--tool-calls", type=int, default=1)
        sp.add_argument("--useful-tool-calls", type=int, default=1)
        sp.set_defaults(func=_run_met)

    def _run_aae(a: Any) -> int:
        try:
            return _emit(
                _opt().evaluate_efficiency_reflection(
                    a.profile, a.complexity, a.risk, a.est_tokens, a.redundant_tokens,
                    a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls,
                    a.agents_spawned, a.verified_passed,
                ),
                0,
            )
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_aae(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--profile", required=True, choices=list(_profile_choices()))
        sp.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--est-tokens", type=int, required=True)
        sp.add_argument("--redundant-tokens", type=int, default=0)
        sp.add_argument("--context-used", type=int, default=500)
        sp.add_argument("--context-budget", type=int, default=1000)
        sp.add_argument("--tool-calls", type=int, default=1)
        sp.add_argument("--useful-tool-calls", type=int, default=1)
        sp.add_argument("--agents-spawned", type=int, default=0)
        sp.add_argument("--verified-passed", action="store_true")
        sp.set_defaults(func=_run_aae)

    def _run_pf(a: Any) -> int:
        try:
            payload, code = _opt().run_preflight(
                a.complexity, a.uncertainty, a.risk, not a.irreversible,
                a.action_type, a.query, a.learn_db, a.token_budget,
                a.deps_count, a.needs_research, a.strategic, a.deterministic,
                a.multi_subsystem, a.force_retrieve, a.discover_skills, a.stack, a.skills_dir,
                a.cwd, a.ml_db, a.context,
            )
            return _emit(payload, code)
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_preflight(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--complexity", default="simple", choices=["simple", "moderate", "complex"])
        sp.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--irreversible", action="store_true")
        sp.add_argument("--action-type", default="edit", choices=["read_only", "edit", "deploy", "irrev"])
        sp.add_argument("--query", default="")
        sp.add_argument("--learn-db", default="")
        sp.add_argument("--token-budget", type=int, default=200)
        sp.add_argument("--deps-count", type=int, default=0)
        sp.add_argument("--needs-research", action="store_true")
        sp.add_argument("--strategic", action="store_true")
        sp.add_argument("--deterministic", action="store_true")
        sp.add_argument("--multi-subsystem", action="store_true")
        sp.add_argument("--force-retrieve", action="store_true")
        sp.add_argument("--discover-skills", action="store_true")
        sp.add_argument("--stack", default="")
        sp.add_argument("--skills-dir", default="")
        sp.add_argument("--cwd", default="")
        sp.add_argument("--ml-db", default="")
        sp.add_argument("--context", default="", help="Applicability context keywords for retrieval ranking")
        sp.set_defaults(func=_run_pf)

    def _run_st(a: Any) -> int:
        try:
            app_imp = True if a.applied_improved else (False if a.applied_failed else None)
            payload, code = _opt().run_settle(
                a.profile, a.complexity, a.risk, a.est_tokens, a.redundant_tokens,
                a.context_used, a.context_budget, a.tool_calls, a.useful_tool_calls,
                a.agents_spawned, a.verified_passed, a.learn_db, a.outcome,
                a.category, a.principle, a.applicability, a.project_terms, a.no_lesson,
                a.skills_used, a.ml_db, a.record_experience, a.reasoning_method,
                a.source_domain, a.failure_taxonomy, a.applied_learn_ids, app_imp,
            )
            return _emit(payload, code)
        except (_sqlite3.Error, ValueError) as exc:
            return _emit({"valid": False, "error": str(exc), "is_authorization_grant": False}, 1)

    def _b_settle(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--profile", required=True, choices=list(_profile_choices()))
        sp.add_argument("--complexity", default="moderate", choices=["simple", "moderate", "complex"])
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--est-tokens", type=int, required=True)
        sp.add_argument("--redundant-tokens", type=int, default=0)
        sp.add_argument("--context-used", type=int, default=500)
        sp.add_argument("--context-budget", type=int, default=1000)
        sp.add_argument("--tool-calls", type=int, default=1)
        sp.add_argument("--useful-tool-calls", type=int, default=1)
        sp.add_argument("--agents-spawned", type=int, default=0)
        sp.add_argument("--verified-passed", action="store_true")
        sp.add_argument("--learn-db", default="")
        sp.add_argument("--outcome", default="success", choices=["success", "partial", "failure", "blocked", "recovered"])
        sp.add_argument("--category", default="efficiency")
        sp.add_argument("--principle", default="")
        sp.add_argument("--applicability", default="")
        sp.add_argument("--project-terms", default="")
        sp.add_argument("--no-lesson", action="store_true")
        sp.add_argument("--skills-used", default="")
        sp.add_argument("--ml-db", default="")
        sp.add_argument("--record-experience", action="store_true", help="Record compact privacy-filtered invocation experience into learning DB")
        sp.add_argument("--reasoning-method", default="adaptive")
        sp.add_argument("--source-domain", default="general")
        sp.add_argument("--failure-taxonomy", default="none")
        sp.add_argument("--applied-learn-ids", default="", help="Comma-separated learn_ids applied during this invocation")
        sp.add_argument("--applied-improved", action="store_true", help="Mark applied lessons as having improved the outcome")
        sp.add_argument("--applied-failed", action="store_true", help="Mark applied lessons as unhelpful/harmful")
        sp.set_defaults(func=_run_st)

    def _run_par(a: Any) -> int:
        try:
            cfgs = _loads_strict(a.configs, "configs JSON")
            res = _opt().evaluate_pareto(cfgs, a.risk)
            return _emit(res, 0 if res["valid"] else 1)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    def _b_pareto(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--configs", required=True)
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.set_defaults(func=_run_par)

    def _b_tok(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--text", default="")
        sp.add_argument("--tokenizer-id", default="")
        sp.set_defaults(func=lambda a: _emit(_opt().measure_text_footprint(a.text if a.text else (sys.stdin.read() if not sys.stdin.isatty() else ""), a.tokenizer_id), 0))

    def _b_alloc(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--profile", required=True, choices=list(_profile_choices()))
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
        sp.add_argument("--expected-value", type=float, default=0.7)
        sp.add_argument("--multi-subsystem", action="store_true")
        sp.set_defaults(func=lambda a: _emit(_opt().allocate_cognitive_resources(a.profile, a.risk, a.uncertainty, a.expected_value, a.multi_subsystem), 0))

    def _run_hb(a: Any) -> int:
        try:
            res = _opt().allocate_hierarchical_resources(
                a.profile, a.risk, a.uncertainty, a.risk_spiked, a.failure_detected,
                a.verification_error, a.diminishing_returns, a.verified_quality,
            )
            return _emit(res, 0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    def _b_hb(sp: Any, _s: Optional[str]) -> None:
        sp.add_argument("--profile", required=True, choices=list(_profile_choices()))
        sp.add_argument("--risk", default="R1", choices=["R0", "R1", "R2", "R3"])
        sp.add_argument("--uncertainty", default="low", choices=["low", "medium", "high"])
        sp.add_argument("--risk-spiked", action="store_true")
        sp.add_argument("--failure-detected", action="store_true")
        sp.add_argument("--verification-error", action="store_true")
        sp.add_argument("--diminishing-returns", action="store_true")
        sp.add_argument("--verified-quality", type=float, default=0.8)
        sp.set_defaults(func=_run_hb)

    def _spec_builder(label: str, mod_name: str, fn_name: str, *, recursive_secret: bool = False) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--spec", required=True)
            sp.set_defaults(func=lambda a: _run_spec_eval(a.spec, label, mod_name, fn_name, recursive_secret=recursive_secret))
        return _b

    def _direct_spec_builder(runner: Callable[[Any], int]) -> Callable[[Any, Optional[str]], None]:
        def _b(sp: Any, _s: Optional[str]) -> None:
            sp.add_argument("--spec", required=True)
            sp.set_defaults(func=runner)
        return _b

    def _run_aciso_mc(a: Any) -> int:
        try:
            return _emit(_opt().evaluate_aciso_metacog(_loads_strict(a.spec, "aciso-metacog JSON")), 0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    def _run_cache_chk(a: Any) -> int:
        from apex_common import evaluate_validated_cache
        try:
            return _emit(evaluate_validated_cache(_loads_strict(a.spec, "cache-check JSON")), 0)
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)

    _b_aciso_mc = _direct_spec_builder(_run_aciso_mc)
    _b_cache_chk = _direct_spec_builder(_run_cache_chk)

    return {
        "profile": ("Select least-expensive adaptive cognitive profile", _b_profile),
        "budget": ("Evaluate hierarchical 9-bucket or ACISO 10-bucket token budget", _b_budget),
        "agent-cost": ("Evaluate whether multi-agent spawning is justified", _b_agent_cost),
        "compress-output": ("Compress noisy tool output via --text or stdin while preserving evidence", _b_compress),
        "stop-check": ("Adaptive reasoning termination check", _b_stop),
        "response-mode": ("Select concise vs thorough response adaptation", _b_response_mode),
        "metrics": ("Compute multi-objective resource & token efficiency metrics", _b_metrics),
        "after-action-eval": ("V7 Domain 9.9 post-invocation efficiency learning reflection", _b_aae),
        "preflight": ("Single-shot compact startup: profile + pipeline + FTS5 + skill-route", _b_preflight),
        "settle": ("Single-shot teardown: efficiency reflection + stop gate + privacy-safe lesson & skill telemetry", _b_settle),
        "pareto": ("V8 multi-objective quality vs resource Pareto frontier evaluator", _b_pareto),
        "estimate-tokens": ("Separate UTF-8 byte measurements from token estimates", _b_tok),
        "allocate-resources": ("V9 decision-theoretic resource allocator", _b_alloc),
        "hierarchical-budget": ("V11 cross-hierarchy resource allocator & global stopping controller", _b_hb),
        "metareason": ("V12 Rational Metareasoning, Value-of-Computation & Anytime Control", _spec_builder("metareason JSON", "v12", "run_metareasoning")),
        "org-economics": ("V13 Unified Resource Economics & Stopping Controller", _spec_builder("org-economics JSON", "v13", "evaluate_org_economics")),
        "sim-budget": ("V14 Predictive Simulation Budget, VOC & Assurance Controller", _spec_builder("sim-budget JSON", "v14", "evaluate_simulation_budget")),
        "research-budget": ("V15 Domain 9 Research Agenda, Portfolio & Value/Cost Stopping Controller", _spec_builder("research-budget JSON", "v15", "evaluate_research_budget")),
        "decision-budget": ("V16 Part V/XIII Decision Analysis & Verification Economics Controller", _spec_builder("decision-budget JSON", "v16", "evaluate_decision_budget", recursive_secret=True)),
        "assurance-budget": ("V17 Domain 7 Risk-Adaptive Assurance & Debt Economics", _spec_builder("assurance-budget JSON", "v17", "evaluate_assurance_budget", recursive_secret=True)),
        "aciso-metacog": ("ACISO 10-question read-only metacognitive control & 7-stage separation", _b_aciso_mc),
        "cache-check": ("ACISO Section 3.6 validated computation cache (freshness + auth + invalidation)", _b_cache_chk),
    }


def main() -> int:
    args = parse_lazy_cli(
        prog="apex-cetie.py",
        description="APEX INFINITY V6 CETIE Resource & Token Intelligence",
        command_specs=_build_cetie_specs(),
        value_flags=frozenset({"--format"}),
        include_format=True,
    )
    compact_flag = bool(getattr(args, "compact", False))
    fmt_flag = str(getattr(args, "format", "json"))
    if compact_flag or fmt_flag != "json":
        eff = importlib.import_module("efficiency")
        eff.set_compact_mode(compact_flag)
        eff.set_format_mode(fmt_flag)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(cli_entry(main, schema_version="7.0"))
