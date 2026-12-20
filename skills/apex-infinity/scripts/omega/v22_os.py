"""V22 Stage 13: V22CognitiveOS — Belief-Space Autonomous Strategic Intelligence System."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from apex_common import validate_cycle_auth_and_uncertainty  # noqa: E402
from .belief_control import (
    BeliefEntry,
    BeliefSpaceState,
    BeliefSpaceStrategicController,
    CandidateAction,
    DecisionContext,
)
from .collective_temporal import (
    CollectiveDeliberationEngine,
    SequentialInvestigator,
    StrategicResourceMarket,
    StructuredContribution,
)
from .contracts import TaskLifecycleState
from .csf_epistemic import CognitiveStateFabric, StateEvent
from .global_workspace import GlobalCognitiveWorkspace
from .situation_epistemic import HypothesisLifecycleManager, SituationModel
from .evidence_ledger import EvidenceLedger
from .runtime_context import ApexRuntimeContext, ensure_runtime_context
from .v21_os import V21CognitiveOS
from .v22_persistence import V22OperationalStore, now_utc_iso
from .v22_resilience_assurance import (
    BitemporalMemoryStore,
    MetacognitiveAdequacyGate,
    OffPolicyEvaluator,
    ReliableExecutionCoordinator,
    RuntimeActionShield,
    SafePolicyLifecycle,
)


class V22CognitiveOS:
    """Unified Belief-Space Autonomous Strategic Intelligence System over V21/V20/Omega."""

    def __init__(
        self,
        candidate_root: Optional[Path] = None,
        db_path: Optional[str | Path] = None,
        ledger_path: Optional[str | Path] = None,
        ctx: Optional[ApexRuntimeContext] = None,
    ) -> None:
        self.ctx = ensure_runtime_context(
            ctx,
            candidate_root=candidate_root,
            db_path=db_path,
            ledger_path=ledger_path,
        )
        self.ctx.register_layer("v22", self)
        self.v21 = V21CognitiveOS(candidate_root=candidate_root, ctx=self.ctx)
        self.bssce = BeliefSpaceStrategicController()
        self.deliberation = CollectiveDeliberationEngine()
        self.investigator = SequentialInvestigator()
        self.market = StrategicResourceMarket()
        self.ope = OffPolicyEvaluator()
        self.policy_lifecycle = SafePolicyLifecycle()
        self.exec_reliability = ReliableExecutionCoordinator()
        self.bitemporal = BitemporalMemoryStore()
        self.shield = RuntimeActionShield()
        self.adequacy = MetacognitiveAdequacyGate()

    @property
    def store(self) -> Optional[V22OperationalStore]:
        return self.ctx.store

    @store.setter
    def store(self, value: Optional[V22OperationalStore]) -> None:
        self.ctx.set_store(value)

    @property
    def ledger(self) -> Optional[EvidenceLedger]:
        return self.ctx.ledger

    @ledger.setter
    def ledger(self, value: Optional[EvidenceLedger]) -> None:
        self.ctx.set_ledger(value)

    def run_belief_space_cycle(
        self,
        *,
        task_id: str,
        objective: str,
        complexity: str = "simple",
        risk: str = "R0",
        uncertainty: float = 0.15,
        budget_units: int = 100,
        authorized: bool = True,
        project_id: str = "default",
        beliefs: Optional[List[BeliefEntry]] = None,
        candidates: Optional[List[CandidateAction]] = None,
        contributions: Optional[List[StructuredContribution]] = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        auth_unc_err = validate_cycle_auth_and_uncertainty(authorized, uncertainty, risk, task_id=task_id)
        if auth_unc_err is not None:
            auth_unc_err["elapsed_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
            return auth_unc_err

        # 1. Project GCW -> BeliefSpaceState
        ts = TaskLifecycleState(task_id=task_id, objective=objective, cwd=".", complexity=complexity, risk=risk)
        fab = CognitiveStateFabric(task_id=task_id)
        fab.apply_event(StateEvent(f"{task_id}-b0", task_id, task_id, 1, 0, "belief.init", "v22_os", {"obj": objective}))
        _, snap = GlobalCognitiveWorkspace().project(task_state=ts, fabric=fab, resource_budget=budget_units)
        sit = SituationModel(task_id=task_id, user_intent=objective)
        hlm = HypothesisLifecycleManager()
        bss = BeliefSpaceState.project(
            gcw_snap=snap,
            situation=sit,
            hypotheses=hlm,
            beliefs=list(beliefs or []),
            current_step=0,
        )

        # 2. BSSCE DecisionEnvelope
        cand_list = list(candidates or [CandidateAction("default_exec", 0.8, 0.1, 0.1, min(20, budget_units))])
        env = self.bssce.decide(
            decision_id=f"dec-{task_id}",
            context=DecisionContext(task_id, bss.revision, budget_units, risk_limit=0.7, required_verification="pytest"),
            belief_state=bss,
            candidates=cand_list,
        )
        if not env.selected_action:
            return {"accepted": False, "reason": "no_feasible_action", "envelope": env.to_dict(), "is_authorization_grant": False}

        # 3. Collective deliberation (when multiple contributions are provided)
        arb = self.deliberation.deliberate(contributions) if contributions else None

        # 4. RuntimeActionShield + MetacognitiveAdequacyGate
        shield_ok, shield_reasons = self.shield.validate(
            actor_id="v22_os",
            task_id=task_id,
            capability_id=env.selected_action,
            authorized=authorized,
            within_scope=True,
            within_budget=True,
            has_evidence=True,
        )
        w_ledger = self.ctx.writable_ledger
        w_store = self.ctx.writable_store
        if not shield_ok:
            if w_ledger is not None:
                w_ledger.append(
                    task_id=task_id,
                    event_type="runtime_shield_blocked",
                    artifact_ref=f"shield_{task_id}",
                    payload={"reasons": shield_reasons},
                )
            if w_store is not None:
                w_store.save_decision_envelope(
                    env,
                    evidence_refs=[f"shield_{task_id}"],
                    status="blocked",
                    idempotency_key=f"dec_idem_{env.decision_id}_blocked",
                )
            return {"accepted": False, "reason": "runtime_shield_blocked", "shield_reasons": shield_reasons, "envelope": env.to_dict(), "is_authorization_grant": False}

        adeq = self.adequacy.assess(
            situation_complete=True,
            assumptions_explicit=True,
            alternatives_considered=len(env.feasible_actions),
            proof_obligations_met=True,
        )

        # 5. Execute through V21/V20/InvariantRegistry governance
        v21_res = self.v21.run_adaptive_cycle(
            task_id=task_id,
            objective=objective,
            complexity=complexity,
            risk=risk,
            uncertainty=uncertainty,
            authorized=authorized,
        )
        if not v21_res.get("accepted"):
            return v21_res

        ev_refs: List[str] = [f"v22_cycle_{task_id}"]
        if w_ledger is not None:
            led_rec = w_ledger.append(
                task_id=task_id,
                event_type="v22_decision_recorded",
                artifact_ref=f"v22_cycle_{task_id}",
                payload={"decision_id": env.decision_id, "loop": v21_res["loop"]},
            )
            ev_refs = [led_rec["entry_hash"]]

        if w_store is not None:
            d_ok, d_msg = w_store.save_decision_envelope(
                env,
                evidence_refs=ev_refs,
                status="accepted",
                idempotency_key=f"dec_idem_{env.decision_id}",
            )
            if not d_ok:
                return {"accepted": False, "reason": f"decision_persist_failed:{d_msg}"}
            now_iso = now_utc_iso()
            w_store.insert_fact(
                fact_id=f"fact_{task_id}",
                project_id=project_id,
                entity=task_id,
                predicate="selected_action",
                claim_value=str(env.selected_action),
                valid_from=now_iso,
                evidence_refs=ev_refs,
                confidence=env.expected_utility,
                tx_from=now_iso,
                idempotency_key=f"fact_idem_{task_id}",
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return {
            "accepted": True,
            "task_id": task_id,
            "loop": v21_res["loop"],
            "envelope": env.to_dict(),
            "deliberation": arb,
            "adequacy": adeq,
            "invariants": v21_res["invariants"],
            "persisted": bool(w_store is not None),
            "elapsed_ms": elapsed_ms,
            "is_authorization_grant": False,
        }
