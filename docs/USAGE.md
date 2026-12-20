# Usage Guide

## Unified Coding-Agent Facade (`scripts/apex.py`)

For day-to-day multi-file engineering, run the single unified entrypoint `skills/apex-infinity/scripts/apex.py` (with `-c` for compact JSON or `--format human` for terminal summaries):

```bash
# 1. Read-only system health + AST cycle verification (0 DB files created)
python3 skills/apex-infinity/scripts/apex.py health --check-cycles --format human

# 2. Prefix-cache-preserving Tier-0 context packing under strict token budget
python3 skills/apex-infinity/scripts/apex.py -c pack --cwd . --budget-tokens 800

# 3. Structural hotspot mapping (spectral context + AST symbols)
python3 skills/apex-infinity/scripts/apex.py -c map --cwd . --query "auth validate"

# 4. Adaptive routing (REFLEX fast path vs bridged verification/repair)
python3 skills/apex-infinity/scripts/apex.py -c auto \
  --cwd . --objective "fix integer overflow guard" --complexity moderate --risk R1

# 5. Formal verify & bounded SyGuS repair with Merkle PCPC (requires --authorized)
python3 skills/apex-infinity/scripts/apex.py -c verify \
  --source-file /path/to/mod.py --fn-name target_fn --authorized
python3 skills/apex-infinity/scripts/apex.py -c repair \
  --source-file /path/to/mod.py --fn-name target_fn --authorized \
  --spec '{"failing_inputs":[[0]],"passing_inputs":[[4]]}'

# 6. Deterministic REFLEX, calibration replay, and SWE Arena suites
python3 skills/apex-infinity/scripts/apex.py -c bench --suite all
```

## Manual Invocation Model

In Gemini CLI environments, APEX INFINITY is manually invoked via `/apex-infinity`. All behavior is self-contained inside [`SKILL.md`](../skills/apex-infinity/SKILL.md); no global hooks or background monitoring daemons exist.

Classic fine-grained lifecycle (run CLI commands from `skills/apex-infinity/`, or prefix `skills/apex-infinity/` from the repo root):
1. **NANO Fast Path**: Answer trivial read-only requests directly without CLI overhead.
2. **Preflight**: Select adaptive profile, pipeline stages, optional FTS5 lessons, and skill routing in one command:
   ```bash
   python3 scripts/apex-cetie.py -c preflight \
     --cwd . --complexity moderate --risk R1 \
     --query "sqlite WAL lock" --context "database concurrency"
   ```
3. **Specify, Reason, Strategize, Verify**:
   - **Formal Specification**: `python3 scripts/apex-kernel.py formal-spec --spec '<json>'`
   - **Program Manifest**: `python3 scripts/apex-kernel.py program-manifest --spec '<json>'`
   - **4-Tier Context Packing**: `python3 scripts/apex-kernel.py context-pack --max-context-tier TIER_1 --items '<json>'`
   - **Adaptive Reasoning Selector**:
     ```bash
     python3 scripts/apex-kernel.py reason \
       --objective "harden auth flow" --constraints "fail_closed" \
       --error-consequences high --required-precision high --irreversible
     ```
   - **Pareto / Minimax Strategy**:
     ```bash
     python3 scripts/apex-kernel.py strategy --options '[{"name":"safe","value":0.8,"cost":0.2,"risk":0.1,"reversibility":0.9},{"name":"fast","value":0.9,"cost":0.4,"risk":0.6,"reversibility":0.2}]'
     ```
   - **Noisy Tool Log Compression**: `<command> | python3 scripts/apex-cetie.py -c compress-output --max-chars 1200`
4. **Settle**:
   ```bash
   python3 scripts/apex-cetie.py -c settle \
     --profile STANDARD --risk R1 --est-tokens 450 --verified-passed \
     --record-experience --category procedural --reasoning-method Deductive \
     --source-domain db_ops --no-lesson
   ```

## Global Output Flags

Supported CLIs (`apex-kernel.py`, `apex-cetie.py`, `apex-eval.py`, `apex-ml.py`, `apex-learn.py`, `apex-journal.py`) accept:
- `-c` / `--compact`: Strip non-critical metadata to minimize token footprint while preserving errors and verification evidence.
- `--format json|human`: Switch between strict single-line JSON (`allow_nan=false`) and concise key-value text.

## Cross-Invocation Experience & Retrieval Examples

```bash
# Record compact experience without inventing a universal rule
python3 scripts/apex-learn.py --db /tmp/test_learn.db experience record \
  --spec '{"profile":"STANDARD","objective_category":"procedural","reasoning_method":"Deductive","outcome":"success","source_domain":"db_ops","evidence_provenance":"eqp_pass"}'

# Query experiences read-only (never creates DB if missing)
python3 scripts/apex-learn.py --db /tmp/test_learn.db experience query --category procedural

# Evaluate cross-context transfer (requires distinct target_domain and sample_size >= 3)
python3 scripts/apex-learn.py --db /tmp/test_learn.db experience transfer-eval \
  --spec '{"source_domain":"db_ops","target_domain":"reporting_ops","baseline_rate":0.6,"transfer_rate":0.88,"sample_size":4}'
```
