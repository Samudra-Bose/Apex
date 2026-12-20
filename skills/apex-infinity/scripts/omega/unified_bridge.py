"""Unifying Bridge (P-15): connects V1-V18 contracts/FSM/assurance gates with V19+ omega/ engines.

Operates strictly over a single flat ApexRuntimeContext (zero parallel databases, ledgers,
registries, or invariant authorities) with strict `is_authorization_grant = False`.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (  # noqa: E402
    has_auth_grant_spoof,
    has_sensitive_os_path_or_secret,
    load_sibling_module,
)
from kernel.common_ops import (  # noqa: E402
    CANONICAL_CONTRACTS,
    COG_STATES,
    COG_TO_TASK_FSM,
    COG_TRANSITIONS,
    TASK_TRANSITIONS,
)
from v16 import evaluate_commitment_gate, evaluate_decision_quality  # noqa: E402
from v17 import evaluate_delegation_assurance, evaluate_runtime_invariants  # noqa: E402

from .registry import CapabilityRegistry
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v31_ml_theory import PageHinkleyDriftMonitor, SplitConformalCalibrator


class UnifiedArchitectureBridge:
    """Single-context adapter unifying V1-V18 governance contracts with V19-V40 Omega solvers."""

    def __init__(
        self,
        *,
        ctx: Optional[ApexRuntimeContext] = None,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        registry: Optional[CapabilityRegistry] = None,
        read_only: bool = False,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
            registry=registry,
            read_only=read_only,
        )
        self.is_authorization_grant: bool = False

    def validate_canonical_contract(
        self,
        contract_name: str,
        payload: Mapping[str, Any],
    ) -> Dict[str, Any]:
        """Validate payload against the 96 canonical V7 contracts with secret & spoof guards."""
        if contract_name not in CANONICAL_CONTRACTS:
            return {
                "valid": False,
                "contract": contract_name,
                "schema_version": "7.0",
                "error": f"unknown_contract:{contract_name}",
                "missing_fields": [],
                "unknown_fields": [],
                "is_authorization_grant": False,
            }
        if not isinstance(payload, Mapping):
            return {
                "valid": False,
                "contract": contract_name,
                "schema_version": "7.0",
                "error": "payload_must_be_mapping",
                "missing_fields": [],
                "unknown_fields": [],
                "is_authorization_grant": False,
            }
        payload_dict = dict(payload)
        if has_auth_grant_spoof(payload_dict):
            return {
                "valid": False,
                "contract": contract_name,
                "schema_version": "7.0",
                "error": "authorization_grant_spoof_rejected",
                "missing_fields": [],
                "unknown_fields": [],
                "is_authorization_grant": False,
            }
        if has_sensitive_os_path_or_secret((contract_name, payload_dict)):
            return {
                "valid": False,
                "contract": contract_name,
                "schema_version": "7.0",
                "error": "secret_or_sensitive_path_rejected",
                "missing_fields": [],
                "unknown_fields": [],
                "is_authorization_grant": False,
            }

        spec = CANONICAL_CONTRACTS[contract_name]
        req = list(spec.get("required", ()))
        opt = set(spec.get("optional", ()))
        allowed = set(req) | opt
        missing = [
            k
            for k in req
            if k not in payload_dict
            or payload_dict[k] is None
            or (isinstance(payload_dict[k], str) and not payload_dict[k].strip())
        ]
        unknown = sorted(k for k in payload_dict if k not in allowed)
        return {
            "valid": len(missing) == 0,
            "contract": contract_name,
            "schema_version": "7.0",
            "missing_fields": missing,
            "unknown_fields": unknown,
            "is_authorization_grant": False,
        }

    def transition_cog_fsm(
        self,
        *,
        task_id: str,
        from_state: str,
        to_state: str,
        risk: str = "R1",
        authorized: bool = False,
        verify_passed: bool = False,
        record_ledger: bool = True,
    ) -> Dict[str, Any]:
        """Validate Cognitive FSM transition, bind Task FSM state, and record to shared ledger."""
        if has_sensitive_os_path_or_secret((task_id, from_state, to_state, risk)):
            return {
                "valid": False,
                "task_id": task_id,
                "reason": "secret_or_sensitive_path_rejected",
                "is_authorization_grant": False,
            }
        if from_state not in COG_STATES or to_state not in COG_STATES:
            return {
                "valid": False,
                "task_id": task_id,
                "from_state": from_state,
                "to_state": to_state,
                "reason": "unknown_cognitive_state",
                "is_authorization_grant": False,
            }
        allowed_next = COG_TRANSITIONS.get(from_state, set())
        if to_state not in allowed_next:
            return {
                "valid": False,
                "task_id": task_id,
                "from_state": from_state,
                "to_state": to_state,
                "reason": f"illegal_cog_transition:{from_state}->{to_state}",
                "is_authorization_grant": False,
            }
        if to_state == "EXECUTING" and risk in ("R2", "R3") and authorized is not True:
            return {
                "valid": False,
                "task_id": task_id,
                "from_state": from_state,
                "to_state": to_state,
                "reason": "r2_r3_executing_requires_explicit_authorization",
                "is_authorization_grant": False,
            }
        if from_state == "VERIFYING" and to_state in ("COMPLETED", "LEARNING") and not verify_passed:
            return {
                "valid": False,
                "task_id": task_id,
                "from_state": from_state,
                "to_state": to_state,
                "reason": "verifying_to_terminal_requires_verify_passed",
                "is_authorization_grant": False,
            }

        mapped_from = COG_TO_TASK_FSM[from_state]
        mapped_to = COG_TO_TASK_FSM[to_state]
        task_ok = mapped_to == mapped_from or mapped_to in TASK_TRANSITIONS.get(mapped_from, set())
        if not task_ok:
            return {
                "valid": False,
                "task_id": task_id,
                "from_state": from_state,
                "to_state": to_state,
                "mapped_task_from": mapped_from,
                "mapped_task_state": mapped_to,
                "reason": f"incompatible_task_fsm_mapping:{mapped_from}->{mapped_to}",
                "is_authorization_grant": False,
            }

        if record_ledger and not self.ctx.config.read_only and self.ctx.ledger is not None:
            self.ctx.ledger.append(
                task_id=task_id,
                event_type="unified_bridge_cog_fsm_transition",
                payload={
                    "from_state": from_state,
                    "to_state": to_state,
                    "mapped_task_from": mapped_from,
                    "mapped_task_state": mapped_to,
                    "risk": risk,
                    "is_authorization_grant": False,
                },
            )

        return {
            "valid": True,
            "task_id": task_id,
            "from_state": from_state,
            "to_state": to_state,
            "mapped_task_from": mapped_from,
            "mapped_task_state": mapped_to,
            "reason": "transition_valid",
            "is_authorization_grant": False,
        }

    def run_v16_v17_assurance_gate(
        self,
        *,
        task_id: str,
        risk: str = "R1",
        reversible: bool = True,
        authorized: bool = False,
        current_stage: str = "RECOMMENDED",
        target_stage: str = "AUTHORIZED",
        boundary: str = "consequential_action",
        delegation_spec: Optional[Mapping[str, Any]] = None,
        extra_invariant_context: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Compose V16 commitment gate + V17 runtime/delegation gates + Omega InvariantRegistry."""
        if has_sensitive_os_path_or_secret((task_id, risk, current_stage, target_stage, boundary, delegation_spec)):
            return {
                "accepted": False,
                "task_id": task_id,
                "block_reasons": ["secret_or_sensitive_path_rejected"],
                "is_authorization_grant": False,
            }

        blocks = []
        commit_spec = {
            "decision_id": f"dec_{task_id}",
            "current_stage": current_stage,
            "target_stage": target_stage,
            "reversibility": "easily_reversible" if reversible else "irreversible",
            "authorization_satisfied": bool(authorized),
        }
        try:
            v16_res = evaluate_commitment_gate(commit_spec)
        except (ValueError, TypeError) as exc:
            v16_res = {"valid": False, "error": str(exc), "schema_version": "7.0"}
        if not v16_res.get("valid"):
            blocks.append(f"v16_commitment_blocked:{v16_res.get('error', 'invalid')}")

        needs_auth = risk in ("R2", "R3") or not reversible
        inv_spec = {
            "monitor_id": f"mon_{task_id}",
            "boundary": boundary,
            "invariants_checked": list(self.ctx.invariants.list_ids()),
            "action_authorized": bool(authorized) if needs_auth else True,
            "mandatory_verification_passed": True,
            "protected_boundary_untouched": True,
            "governance_not_overridden": True,
        }
        try:
            v17_inv_res = evaluate_runtime_invariants(inv_spec)
        except (ValueError, TypeError) as exc:
            v17_inv_res = {"valid": False, "error": str(exc), "schema_version": "7.0"}
        if not v17_inv_res.get("valid"):
            blocks.append(f"v17_runtime_invariant_blocked:{v17_inv_res.get('error') or v17_inv_res.get('violations_detected')}")

        v17_del_res = None
        if delegation_spec is not None:
            try:
                v17_del_res = evaluate_delegation_assurance(dict(delegation_spec))
            except (ValueError, TypeError) as exc:
                v17_del_res = {"valid": False, "error": str(exc), "schema_version": "7.0"}
            if not v17_del_res.get("valid"):
                blocks.append(f"v17_delegation_blocked:{v17_del_res.get('error', 'unauthorized_capability')}")

        omega_ctx = {
            "authorized": bool(authorized) if needs_auth else True,
            "valid_transition": True,
            "claimed_verified": False,
            "within_scope": True,
            "cas_ok": True,
            "retrieved_has_policy_authority": False,
            "bounded_delegation": True,
            "prediction_separated": True,
            "within_budget": True,
            "injection_detected": False,
            "proposal_only": True,
            "allowlisted_no_shell": True,
        }
        if extra_invariant_context:
            omega_ctx.update(dict(extra_invariant_context))
        omega_inv_res = self.ctx.invariants.evaluate_all(omega_ctx)
        if not omega_inv_res.get("passed", False):
            blocks.append(f"omega_invariants_failed:{omega_inv_res.get('violations', [])}")

        accepted = len(blocks) == 0
        return {
            "accepted": accepted,
            "task_id": task_id,
            "v16_commitment": v16_res,
            "v17_runtime_invariants": v17_inv_res,
            "v17_delegation": v17_del_res,
            "omega_invariants": omega_inv_res,
            "block_reasons": blocks,
            "is_authorization_grant": False,
        }

    def run_bridged_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "moderate",
        risk: str = "R1",
        reversible: bool = True,
        authorized: bool = True,
        project_id: str = "default",
        contract_name: str = "TaskSpec",
        contract_payload: Optional[Mapping[str, Any]] = None,
        from_state: str = "IDLE",
        to_state: str = "PERCEIVING",
        delegation_spec: Optional[Mapping[str, Any]] = None,
        cg_spec: Optional[Dict[str, Any]] = None,
        pack_files: Optional[Mapping[str, str]] = None,
        token_budget: int = 1200,
        pinned_symbols: Sequence[str] = (),
    ) -> Dict[str, Any]:
        """Run unified V1-V18 contract/FSM/assurance -> V35 token pack + V40 Omega orchestration."""
        eff_payload = dict(
            contract_payload
            if contract_payload is not None
            else {"task_id": task_id, "objective": objective, "risk_classification": risk}
        )
        c_res = self.validate_canonical_contract(contract_name, eff_payload)
        if not c_res["valid"]:
            return {
                "accepted": False,
                "task_id": task_id,
                "contract_check": c_res,
                "block_reasons": ["canonical_contract_invalid"],
                "is_authorization_grant": False,
            }

        fsm_res = self.transition_cog_fsm(
            task_id=task_id,
            from_state=from_state,
            to_state=to_state,
            risk=risk,
            authorized=authorized,
            record_ledger=False,
        )
        if not fsm_res["valid"]:
            return {
                "accepted": False,
                "task_id": task_id,
                "contract_check": c_res,
                "cog_fsm_transition": fsm_res,
                "block_reasons": [str(fsm_res.get("reason", "cog_fsm_invalid"))],
                "is_authorization_grant": False,
            }

        assure_res = self.run_v16_v17_assurance_gate(
            task_id=task_id,
            risk=risk,
            reversible=reversible,
            authorized=authorized,
            delegation_spec=delegation_spec,
        )
        if not assure_res["accepted"]:
            return {
                "accepted": False,
                "task_id": task_id,
                "contract_check": c_res,
                "cog_fsm_transition": fsm_res,
                "v16_v17_assurance": assure_res,
                "block_reasons": assure_res["block_reasons"],
                "is_authorization_grant": False,
            }

        v39_kwargs = None
        if complexity != "simple" or cg_spec is not None:
            from .gpsdf_problem_math import VariableSpec

            v39_kwargs = {
                "v38_kwargs": {
                    "v37_kwargs": {
                        "v36_kwargs": {
                            "v35_kwargs": {
                                "v34_kwargs": {
                                    "v33_kwargs": {
                                        "v32_kwargs": {
                                            "v31_kwargs": {
                                                "v30_kwargs": {
                                                    "ucias_kwargs": {
                                                        "variables": [VariableSpec("unified_bridge_task", "real", "1")],
                                                        "solver_fn": lambda: {
                                                            "status": "SOLVED",
                                                            "bridge_assurance": "V16_V17_VERIFIED",
                                                            "has_cg_spec": cg_spec is not None,
                                                        },
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

        os40 = self.ctx.get_layer("v40")
        if os40 is None:
            from .v40_os import V40ApexOmniOS

            os40 = V40ApexOmniOS(ctx=self.ctx)
        omega_res = os40.orchestrate_v40(
            task_id=task_id,
            objective=objective,
            complexity=complexity,
            risk=risk,
            reversible=reversible,
            authorized=authorized,
            project_id=project_id,
            cg_spec=cg_spec,
            v39_kwargs=v39_kwargs,
        )

        pack_res = None
        if pack_files is not None:
            v35_tok = self.ctx.get_layer("v35-chronos")
            if v35_tok is None:
                from .v35_os import V35TokenEconomyOS

                v35_tok = V35TokenEconomyOS(ctx=self.ctx)
            pack_res = v35_tok.pack_context(
                files_by_path=pack_files,
                pinned_symbols=pinned_symbols,
                token_budget=token_budget,
            )

        accepted = bool(omega_res.get("accepted")) and (pack_res is None or bool(pack_res.get("accepted", pack_res.get("valid", True))))
        if accepted and not self.ctx.config.read_only and self.ctx.ledger is not None:
            self.ctx.ledger.append(
                task_id=task_id,
                event_type="unified_architecture_bridge_cycle",
                payload={
                    "contract": contract_name,
                    "cog_fsm": f"{from_state}->{to_state}",
                    "v40_accepted": bool(omega_res.get("accepted")),
                    "token_pack_present": pack_res is not None,
                    "is_authorization_grant": False,
                },
            )

        return {
            "accepted": accepted,
            "task_id": task_id,
            "contract_check": c_res,
            "cog_fsm_transition": fsm_res,
            "v16_v17_assurance": assure_res,
            "omega_orchestration": omega_res,
            "token_pack": pack_res,
            "is_authorization_grant": False,
        }

    def run_empirical_calibration_replay(
        self,
        *,
        episodes: Sequence[Mapping[str, Any]],
        ml_db_path: Optional[str | Path] = None,
        journal_db_path: Optional[str | Path] = None,
        conformal_split: int = 14,
        conformal_alpha: float = 0.15,
        require_reliable: bool = False,
    ) -> Dict[str, Any]:
        """Execute deterministic empirical replay closing ECE/Brier, conformal, drift & luck attribution."""
        if not isinstance(episodes, Sequence) or isinstance(episodes, (str, bytes)):
            return {
                "valid": False,
                "calibration_reliable": False,
                "error": "episodes_must_be_sequence",
                "is_authorization_grant": False,
            }
        if has_auth_grant_spoof(episodes) or has_sensitive_os_path_or_secret(episodes):
            return {
                "valid": False,
                "calibration_reliable": False,
                "error": "secret_or_auth_spoof_rejected",
                "is_authorization_grant": False,
            }
        n_total = len(episodes)
        if n_total == 0:
            return {
                "valid": False,
                "calibration_reliable": False,
                "total_tasks": 0,
                "error": "empty_episodes",
                "is_authorization_grant": False,
            }
        if not (0.0 < float(conformal_alpha) < 1.0):
            return {
                "valid": False,
                "calibration_reliable": False,
                "error": "conformal_alpha_out_of_range",
                "is_authorization_grant": False,
            }
        calibrated_reliable = n_total >= 20
        if require_reliable and not calibrated_reliable:
            return {
                "valid": False,
                "calibration_reliable": False,
                "total_tasks": n_total,
                "error": "insufficient_samples_for_reliable_calibration",
                "is_authorization_grant": False,
            }

        def _req_unit_float(val: Any, lbl: str) -> float:
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{lbl}_must_be_number")
            f = float(val)
            if not (math.isfinite(f) and 0.0 <= f <= 1.0):
                raise ValueError(f"{lbl}_out_of_unit_interval")
            return f

        try:
            validated: List[Dict[str, Any]] = []
            for idx, ep in enumerate(episodes):
                if not isinstance(ep, Mapping):
                    raise ValueError(f"episode_{idx}_must_be_mapping")
                conf = _req_unit_float(ep.get("confidence"), f"ep[{idx}].confidence")
                exec_q = _req_unit_float(ep.get("execution_quality", conf), f"ep[{idx}].execution_quality")
                out_q = _req_unit_float(ep.get("outcome_quality", 1.0 if ep.get("correct") else 0.0), f"ep[{idx}].outcome_quality")
                exp_eff = _req_unit_float(ep.get("expected_effect", conf), f"ep[{idx}].expected_effect")
                obs_eff = _req_unit_float(ep.get("observed_effect", out_q), f"ep[{idx}].observed_effect")
                sel_c = ep.get("selection_components") or {}
                if not isinstance(sel_c, Mapping):
                    raise ValueError(f"ep[{idx}].selection_components_must_be_mapping")
                norm_comp = {
                    k: _req_unit_float(sel_c.get(k, conf), f"ep[{idx}].{k}")
                    for k in (
                        "objective_alignment",
                        "constraint_satisfaction",
                        "evidence_quality",
                        "alternative_coverage",
                        "risk_reversibility_rigor",
                    )
                }
                validated.append({
                    "task_id": str(ep.get("task_id") or f"replay_{idx:03d}"),
                    "category": str(ep.get("category") or "general"),
                    "profile": str(ep.get("profile") or "STANDARD"),
                    "confidence": conf,
                    "correct": bool(ep.get("correct", False)),
                    "abstained": bool(ep.get("abstained", False)),
                    "evidence_ref": str(ep.get("evidence_ref") or f"ev_replay_{idx:03d}"),
                    "selection_components": norm_comp,
                    "execution_quality": exec_q,
                    "outcome_quality": out_q,
                    "expected_effect": exp_eff,
                    "observed_effect": obs_eff,
                })
        except ValueError as exc:
            return {
                "valid": False,
                "calibration_reliable": False,
                "error": str(exc),
                "is_authorization_grant": False,
            }

        # 1. Record & evaluate ECE/Brier via apex-ml.py when writable path provided
        ml_report: Dict[str, Any] = {}
        scripts_root = Path(_SCRIPTS_DIR)
        if ml_db_path is not None and not self.ctx.config.read_only:
            ml_mod = load_sibling_module("apex_ml_bridge", "apex-ml.py", scripts_root)
            ml_db_s = str(ml_db_path)
            for ep in validated:
                ns_rec = argparse.Namespace(
                    db=ml_db_s,
                    cal_cmd="record",
                    confidence=ep["confidence"],
                    correct=ep["correct"],
                    abstain=ep["abstained"],
                    category=ep["category"],
                    reasoning_method="Symbolic",
                    profile=ep["profile"],
                    evidence_ref=ep["evidence_ref"],
                    compact=False,
                    format="json",
                )
                with contextlib.redirect_stdout(io.StringIO()):
                    ml_mod.cmd_calibrate(ns_rec)
            buf_ml = io.StringIO()
            ns_eval = argparse.Namespace(db=ml_db_s, cal_cmd="evaluate", compact=False, format="json")
            with contextlib.redirect_stdout(buf_ml):
                ml_mod.cmd_calibrate(ns_eval)
            ml_report = json.loads(buf_ml.getvalue())

        # Compute direct in-distribution & overall Brier/ECE over continuous calibration stream
        def _brier_ece(subset: Sequence[Dict[str, Any]]) -> tuple[float, float]:
            if not subset:
                return 0.0, 0.0
            m = len(subset)
            br = sum((e["confidence"] - (1.0 if e["correct"] else 0.0)) ** 2 for e in subset) / m
            ece_val = 0.0
            for b_idx in range(5):
                lo, hi = b_idx * 0.2, (b_idx + 1) * 0.2
                in_b = [e for e in subset if (lo <= e["confidence"] < hi) or (b_idx == 4 and e["confidence"] == 1.0)]
                if in_b:
                    bc = sum(e["confidence"] for e in in_b) / len(in_b)
                    ba = sum((1.0 if e["correct"] else 0.0) for e in in_b) / len(in_b)
                    ece_val += (len(in_b) / m) * abs(bc - ba)
            return round(br, 6), round(ece_val, 6)

        in_dist_end = min(n_total, max(2, int(conformal_split) + 6))
        in_dist_brier, in_dist_ece = _brier_ece(validated[:in_dist_end])
        overall_brier, overall_ece = _brier_ece(validated)

        # 2. Split Conformal Prediction empirical coverage
        conformal_cov = 0.0
        conformal_summary: Dict[str, Any] = {}
        eff_split = max(2, min(int(conformal_split), n_total - 2)) if n_total >= 4 else 0
        if eff_split >= 2 and in_dist_end > eff_split:
            cal = SplitConformalCalibrator()
            y_cal = [e["outcome_quality"] for e in validated[:eff_split]]
            yh_cal = [e["confidence"] for e in validated[:eff_split]]
            conformal_summary = cal.calibrate(y_cal, yh_cal, alpha=float(conformal_alpha))
            held_sub = validated[eff_split:in_dist_end]
            ivs = cal.predict_intervals([e["confidence"] for e in held_sub])
            covered = sum(
                1 for e, iv in zip(held_sub, ivs) if iv["lower"] <= e["outcome_quality"] <= iv["upper"]
            )
            conformal_cov = round(covered / len(held_sub), 6)

        # 3. Sequential Page-Hinkley Drift Detection
        ph = PageHinkleyDriftMonitor(delta=0.02, threshold=0.60, min_samples=10)
        drift_detected = False
        drift_idx: Optional[int] = None
        for idx, ep in enumerate(validated):
            ph_res = ph.update(abs(ep["outcome_quality"] - ep["confidence"]))
            if ph_res["drift_detected"] and not drift_detected:
                drift_detected = True
                drift_idx = idx

        # 4. V16 Luck-Separated Quality Attribution across all resolved tasks
        attr_counts: Dict[str, int] = {}
        luck_gaps: List[float] = []
        for ep in validated:
            dq = evaluate_decision_quality({
                "decision_id": ep["task_id"],
                **ep["selection_components"],
                "execution_quality": ep["execution_quality"],
                "outcome_quality": ep["outcome_quality"],
                "calibration_sample_count": n_total,
                "claim_reliable_calibration": calibrated_reliable,
            })
            acls = str(dq["attribution_class"])
            attr_counts[acls] = attr_counts.get(acls, 0) + 1
            luck_gaps.append(float(dq["luck_gap"]))

        # 5. V16 Baseline Decision Monitoring cross-validation via apex-journal.py
        drift_caught = 0
        if journal_db_path is not None and not self.ctx.config.read_only:
            j_mod = load_sibling_module("apex_journal_bridge", "apex-journal.py", scripts_root)
            j_db_s = str(journal_db_path)
            for ep in validated[-4:]:
                ns_jr = argparse.Namespace(
                    db=j_db_s,
                    ds_cmd="record",
                    spec=json.dumps({
                        "decision_id": ep["task_id"],
                        "parent_objective": f"replay_{ep['category']}",
                        "expected_effect": ep["expected_effect"],
                        "expected_cost": 1.0,
                    }),
                    decision_id="",
                    compact=False,
                    format="json",
                )
                with contextlib.redirect_stdout(io.StringIO()):
                    j_mod.cmd_decision_state(ns_jr)

                buf_jm = io.StringIO()
                ns_jm = argparse.Namespace(
                    db=j_db_s,
                    ds_cmd="monitor",
                    spec=json.dumps({
                        "decision_id": ep["task_id"],
                        "observed_effect": ep["observed_effect"],
                        "actual_cost": 1.0,
                    }),
                    decision_id="",
                    compact=False,
                    format="json",
                )
                with contextlib.redirect_stdout(buf_jm):
                    j_mod.cmd_decision_state(ns_jm)
                jm_out = json.loads(buf_jm.getvalue())
                if jm_out.get("baseline_cross_validated") and jm_out.get("drift_detected"):
                    drift_caught += 1

        if not self.ctx.config.read_only and self.ctx.ledger is not None:
            self.ctx.ledger.append(
                task_id="empirical_calibration_replay",
                event_type="p17_empirical_calibration_replay",
                payload={
                    "total_tasks": n_total,
                    "calibration_reliable": calibrated_reliable,
                    "in_dist_brier": in_dist_brier,
                    "in_dist_ece": in_dist_ece,
                    "conformal_coverage": conformal_cov,
                    "drift_detected": drift_detected,
                    "drift_detected_at_index": drift_idx,
                    "is_authorization_grant": False,
                },
            )

        return {
            "valid": True,
            "total_tasks": n_total,
            "calibration_reliable": calibrated_reliable,
            "ml_report": ml_report,
            "in_dist_brier": in_dist_brier,
            "in_dist_ece": in_dist_ece,
            "overall_brier": overall_brier,
            "overall_ece": overall_ece,
            "conformal_summary": conformal_summary,
            "conformal_empirical_coverage": conformal_cov,
            "drift_detected": drift_detected,
            "drift_detected_at_index": drift_idx,
            "attribution_counts": attr_counts,
            "mean_luck_gap": round(sum(luck_gaps) / len(luck_gaps), 6),
            "journal_baseline_drift_caught": drift_caught,
            "is_authorization_grant": False,
        }
