---
name: apex-infinity
description: >-
  APEX INFINITY V18 — Recursive Adaptive Intelligence, Persistent Meta-Learning & Proof-Carrying Assurance (/apex-infinity only).
  Single-shot CETIE preflight/settle, cross-invocation experience/transfer, formal specs, program manifests,
  assurance graphs, delegation contracts & recalibrated decision intelligence; zero ASOS/hooks.
---

# APEX INFINITY V18

**Boundary**: Manual `/apex-infinity` only inside `~/.gemini/config/skills/apex-infinity/` (`0` global hooks/ASOS deps). Distinguishes formal deterministic checks from empirical LLM/statistical evidence; efficiency never bypasses `R2/R3` auth or assurance.

## 1. Assured Decision & Discovery Lifecycle (`96` Contracts)

0. **NANO Fast Path (trivial/read-only)**: Answer directly with targeted search + bounded reads; skip APEX CLIs.
1. **Preflight & Skill DAG** (`-c`): `python3 ./scripts/apex-cetie.py -c preflight --cwd . --complexity <simple|moderate|complex> --risk <R0..R3> --discover-skills --query "<keywords>"`
   Read active wave `SKILL.md` **before applying** (`wave_1 -> barrier -> wave_2 -> barrier -> wave_3`); never apply unread skills.
2. **Specify, Assure, Decide & Verify** (`-c`): [apex-kernel.py](./scripts/apex-kernel.py) (`formal-spec|program-manifest|assurance-graph|delegation-assure|invariant-monitor|assurance-case|context-pack --max-context-tier|reason|strategy|v17-route|cog-fsm`), [apex-cetie.py](./scripts/apex-cetie.py) (`budget --aciso|aciso-metacog|cache-check|assurance-budget`), [apex-eval.py](./scripts/apex-eval.py) (`bench v17-vs-v18|adversarial`), pipe noisy output to `compress-output`.
3. **Settle**: `python3 ./scripts/apex-cetie.py -c settle --profile <P> --risk <R> --est-tokens <N> --verified-passed --record-experience --skills-used "<a,b>" [--ml-db <p> --learn-db <p> --category <cat> --principle "<abstract>" --applicability "<when>" | --no-lesson]`

## 2. Persistence & Docs

- **CLIs & DBs** (`-c`, `--format json|human`): [apex-journal.py](./scripts/apex-journal.py) (`assurance-event|decision-state|knowledge`) | [apex-learn.py](./scripts/apex-learn.py) (`experience|learning-assure|decision-pattern|knowledge-admit`) | [apex-ml.py](./scripts/apex-ml.py) (`predict-method|meta-assurance-govern|meta-decision-govern`).
- **Docs & Lab**: [`./references/`](./references/APEX_ARCHITECTURE.md) | `bash ./tests/eval-lab.sh`.
