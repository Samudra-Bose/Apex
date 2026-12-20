# Evaluation & Benchmarking

APEX INFINITY separates unit/contract checks, adversarial security probes, matched deterministic baselines, IR relevance metrics, and real-world evidence boundaries.

## Verification Commands (From Repository Root)

```bash
# Bytecode compile check
python3 -m compileall -q skills/apex-infinity/scripts

# Metadata, contract parity (96), skill-local roles, symlink & SKILL.md size gate (<= 2500B)
bash skills/apex-infinity/scripts/skill-health.sh

# Full Repository Suite: compile + health + installer lifecycle + 290 Evaluation Lab suites
bash tests/run-all.sh

# Unified facade benchmarks (REFLEX, 25-task calibration replay, 12-challenge SWE Arena)
python3 skills/apex-infinity/scripts/apex.py -c bench --suite all

# Static AST hygiene + circular-dependency audit (210 scripts)
python3 skills/apex-infinity/scripts/apex_ast_audit.py --fail-on-defects --summary-only

# Controlled matched comparisons
python3 skills/apex-infinity/scripts/apex-eval.py bench list
python3 skills/apex-infinity/scripts/apex-eval.py bench v16-vs-v17
python3 skills/apex-infinity/scripts/apex-eval.py bench v17-vs-v18
```

## Suite Breakdown (Verified Source Baseline)

- **Preserved Regression Suites** (`tests/eval-sovereign.sh` chain, `6` scripts): **`195/195`** passing (`test-helpers=9`, `eval-singularity=61`, `eval-governed=29`, `eval-omega-inf=28`, `eval-infinity=36`, `eval-sovereign=32`).
- **Evaluation Lab** (`tests/eval-lab.sh`): **`290` suites, `1026/1026` assertions passing (`FAIL=0`)**, including:
  - `RevisionRegressionBench` (`37/37`)
  - `ACISOIntegrationBench` (`17/17`)
  - `V18RecursiveIntelligenceBench` (`13/13`)
  - `V18AdversarialRegressionBench` (`7/7`)
  - `Stage26OperationalBench` (`18/18`)
- **Combined Observed Checks**: **`1221/1221` PASS, `FAIL=0`**.

## Evaluation Honesty & Methodological Limits

- `bench v17-vs-v18` evaluates 4 matched deterministic axes (`cross_invocation_memory_and_transfer`, `recalibrated_method_selection`, `delegation_economics`, `metacog_antibloat_and_bias`) in isolated `/tmp` fixtures and explicitly reports `synthetic_matched_comparison=true` and `real_world_task_evidence=false`.
- Passing deterministic benchmarks proves contract, invariant, ranking, calibration, and adversarial containment properties—it does **not** claim artificial general intelligence or underlying LLM weight improvement.
- Detailed benchmark timing records are maintained in [`references/APEX_EVALUATION.md`](../skills/apex-infinity/references/APEX_EVALUATION.md).
