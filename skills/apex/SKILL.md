---
name: apex
description: >-
  APEX INFINITY kernel: `apex.py` facade, Tier-0 pack, causal debug,
  SyGuS+CEGIS, Merkle PCPC & AST merge.
---

# APEX (`/apex`)

`self_contained=true`, `depends_on_asos=false`, zero ASOS/hooks, `is_authorization_grant=false`.
`PYTHONPATH="$SKILL_DIR/scripts"`. Keep static prefix first; never fake checks, weaken tests, leak secrets/paths, bust `C_eff`, drop `Tier-0` proofs, or bypass `R2/R3` auth.

## Facade (`$SKILL_DIR/scripts/apex.py`)

Use `-c` (minified JSON; `--format human` or `--pretty` optional). Read-only creates zero DBs.
- `auto --objective "<goal>" --cwd "$REPO" [--authorized]`
- `map | diagnose | strategize | pack --budget-tokens 800 | health | bench`
- `verify --source-file <p> --fn-name <fn> --authorized` | `repair --authorized`

## Deep (`$SKILL_DIR/scripts/omega/coordinator.py`)

- `--v35`: `v35-pack|fold-trace|compact-history|audit-tokens`
- `--v33`: `v33-map|diagnose|strategize|verify|audit|goal-status`
- `--v34`: `v34-recall|repair|merge|certify|arena|autopilot`
- Also `--v22|--v23|--v30..--v40|--unified` (`96` contracts, Schema `7.0`).
