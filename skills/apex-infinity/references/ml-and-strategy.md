# Cognitive, Strategic & Shadow-Mode ML Reference

Load this reference only when running deep strategic trade-offs, research verification, or shadow-mode ML policy evaluation.

## 1. Cognitive & Research Pipeline
- **Cognitive Depth**: `FAST | FOCUSED | DEEP | ADVERSARIAL | RESEARCH | MULTI-AGENT | VERIFIED`. Select via `apex-kernel.py cognition`; never stack repeated claims sharing one provenance as independent evidence.
- **External Research**: `QUESTION -> SEARCH STRATEGY -> SOURCE DISCOVERY -> SOURCE QUALITY -> EVIDENCE EXTRACTION -> CROSS-VERIFICATION -> SYNTHESIS -> UNCERTAINTY -> CONCLUSIONS`. Check authority, primary vs secondary, publication/event dates, version compatibility, and counterevidence.

## 2. Decision Science (`apex-kernel.py strategy`)
- Reject any option violating hard constraints (`AUTHORIZATION > SECURITY > CORRECTNESS > USER_OBJECTIVE > RELIABILITY > EFFICIENCY`).
- Eliminate dominated options via **Pareto frontier**; apply **Minimax Regret** when scenario payoffs exist, otherwise risk-adjusted utility; inspect `sensitivity_margin` and run a pre-mortem before high-impact actions.

## 3. Governed Statistical ML (`apex-ml.py`)
- **Maturity Progression**: `L0 Deterministic Baseline` -> `L1 Rolling Stats` -> `L2 Beta-Binomial Bayesian + UCB1 (shadow_mode=true)` -> `L4 Held-Out Brier Calibration & Drift Check`.
- Never store raw transcripts or secrets; require explicit user approval before promoting any learned policy beyond shadow mode.
