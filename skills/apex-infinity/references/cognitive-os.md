# APEX INFINITY — Unified Cognitive Intelligence Fabric Reference

Load this reference only when running multi-mode cognitive routing, CPG inspection, predictive world-model feedback, or BeliefState/Blackboard coordination.

## 1. Seven Cooperating Systems & Three Intelligence Forms
- **Intelligence Integration**: **Neural** (semantic understanding, hypotheses, abstraction) + **Symbolic** (`apex-kernel.py`: constraints, invariants, DAG, CPG, FSM, MPC step) + **Empirical** (`apex-ml.py` + `apex-journal.py`: historical stats, Brier calibration, forecasts, failures). No reasoning model overrides deterministic safety checks; no learned policy silently acquires authority.
- **9 Cognitive Control Modes** (`meta-route`): `REACTIVE | ANALYTICAL | DELIBERATIVE | INVESTIGATIVE | ADVERSARIAL | COLLABORATIVE | PREDICTIVE | RECOVERY | REFLECTIVE`.

## 2. Cognitive Processing Graph (`cpg`) & Predictive Execution (`mpc-step`)
- **Typed 15-Stage Graph**: `PERCEPTION -> ATTENTION -> INTENT_COMPILATION -> CONTEXT_CONSTRUCTION -> BELIEF_FORMATION -> HYPOTHESIS_GENERATION -> EVIDENCE_ACQUISITION -> REASONING -> STRATEGIC_EVALUATION -> PLANNING -> AUTHORIZATION -> EXECUTION -> VERIFICATION -> LEARNING -> MEMORY_CONSOLIDATION` (supports conditional branches, parallel investigations, and `RECOVERY`/`REFLECTIVE` edges).
- **Model Predictive Execution (`mpc-step`)**: Observe state -> predict outcome -> validate preconditions/auth/postconditions/compensation -> execute bounded step -> observe new state -> replan (no formal control-theoretic proof claimed).
- **Prediction Feedback (`apex-journal.py forecast`)**: Record predicted metric -> resolve actual measured value -> compute exact `abs_error` and discrepancy alerts.
