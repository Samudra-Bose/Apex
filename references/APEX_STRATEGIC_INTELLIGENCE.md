# APEX INFINITY — Strategic, Contingent & Opportunity Intelligence

## 1. Multi-Horizon Strategic Directorate
- **Hierarchy**: `Vision -> Strategic Themes -> Objectives -> Initiatives -> Projects -> Milestones -> Tasks -> Outcomes` (`Objective` & `StrategicPortfolio` contracts).
- **Portfolio Decisions** (`apex-kernel.py executive`): Ranks initiatives into `START | CONTINUE | ACCELERATE | DEFER | SIMPLIFY | STOP | RECONSIDER`, reserving `0.20–0.50` budget for verification and triggering strategic interruption on divergence.

## 2. Decision Science & Strategy Tournament
- **Strategy Engine** (`strategy | contingent-strategy`): Hard-constraint filter -> Pareto frontier -> multi-horizon Minimax Regret (`immediate..long_term` with `--premortem`) -> `sensitivity_margin`, plus belief-space contingent branching & real-options evidence deferral under excessive uncertainty (`contingent-strategy`).
- **Adversarial Tournament** (`tournament`): Scores survivors across `Proposer`, `Critic`, `RedTeam`, `AlternativeStrategist`, `EvidenceAnalyst`, and `Arbiter`, keeping ties and non-applicable perspectives explicit.
- **Scenario Simulation** (`simulate`): Seeded Monte Carlo (`10..2000` trials) when distributions exist, else qualitative scenarios.

## 3. Opportunity Intelligence Engine (`apex-kernel.py opportunity`)
- Discovers and ranks `bottleneck | unused_capability | repeated_manual | hidden_dep | unaddressed_risk | simplification` signals by `(impact * 1.5 + urgency) / max(effort, 0.5)`.
- **Invariant**: Any simplification/opportunity with `preserves_verification: false` is deterministically rejected.
