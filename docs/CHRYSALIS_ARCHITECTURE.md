# APEX INFINITY — Master Unified Architecture Compendium (`V1–V40` / Project Chrysalis)

**Runtime & Packaging**: Pure Python standard library, acyclic `omega/` (`129` non-`__init__` modules, `210` total `.py` scripts scanned by `apex_ast_audit.py`, `0` Tarjan SCC cycles, `0` AST defects, `0` `security-scan.py` findings).  
**Canonical Entrypoint**: `skills/apex-infinity/SKILL.md` (`2115` bytes <= `2500B`, `self_contained=true`, `depends_on_asos=false`, `96` canonical contracts in `schemas/contracts.v7.json`).  
**Non-Authorization Invariant**: Every verdict, repair, merge certificate, statistical report, and CLI payload enforces `is_authorization_grant = False`.

---

## 1. Sovereign Single-Authority Spine (`ApexRuntimeContext`)

Project Chrysalis eliminates deep nested composition lookups (`v31.v30...`) and split-brain governance by binding legacy `V1–V18` contracts/assurance gates (`UnifiedArchitectureBridge`) and `V20–V40` Omega subsystems onto one flat dependency-injection bus (`skills/apex-infinity/scripts/omega/runtime_context.py`).

```mermaid
flowchart TD
    Skill["SKILL.md (2115B, /apex-infinity, zero ASOS/hooks)"]
    Facade["scripts/apex.py + omega/apex_facade.py (ApexSovereignFacade)"]
    Coord["OmegaCoordinator (omega/coordinator.py --v22..--v40 / --unified)"]
    Legacy["scripts/apex-*.py (kernel, cetie, journal, learn, ml, eval)"]
    Ctx["omega/runtime_context.py (ApexRuntimeContext: single store, ledger, memory, registry, governor, invariants)"]
    Bridge["omega/unified_bridge.py (UnifiedArchitectureBridge: V1-V18 <-> V19-V40)"]
    Reflex["try_fast_reflex_dispatch (O(1) R0/R1 reversible fast path)"]
    Engines["V33 AION + V34 OMEGA-SYNTHESIS + V35 CHRONOS-COMPRESS + V36..V40"]

    Skill --> Facade
    Facade --> Reflex
    Facade --> Bridge
    Facade --> Ctx
    Coord --> Ctx
    Bridge --> Ctx
    Bridge --> Legacy
    Facade --> Engines
    Coord --> Engines
```

### Shared Authorities Inside `ApexRuntimeContext`

| Authority Role | Single Owner Symbol & Module | Security & Persistence Contract |
|---|---|---|
| Runtime Bus & Fast REFLEX | `ApexRuntimeContext`, `ensure_runtime_context`, `try_fast_reflex_dispatch` (`omega/runtime_context.py`) | Zero parallel stores; fail-closed R2/R3 & secret guards; lazy layer resolution; optional `read_only=True` |
| Legacy-Omega Bridge | `UnifiedArchitectureBridge` (`omega/unified_bridge.py`) | Connects `96` V7 contracts, `cog-fsm`, `v16` commitment, `v17` assurance with `V19..V40` |
| Shared Validation & SQLite IO | `scripts/apex_common.py`, `scripts/cli_lazy.py` | Strict JSON (`NaN`/`Inf` rejected), `[:=]` secret/path filter, WAL `0o700/0o600`, `closing_conn`, `-c/--compact` |
| Operational Store | `V22OperationalStore` (`omega/v22_persistence.py`, Schema `3.0`) | Bi-temporal facts, CPG snapshots (`executemany`), checkpoints, cognitive telemetry, covering indexes |
| Evidence Ledger | `EvidenceLedger` (`omega/evidence_ledger.py`) | Append-only SHA-256 hash chain, tail cache, single-pass `verify_and_get_task_chain`, `0o600` file mode |
| Memory & Skill Library | `UnifiedMemoryRouter` (`omega/memory_api.py`), `UnifiedCognitiveMemory` (`omega/ricf_ml_memory_org.py`), `SkillTemplateLibrary` (`omega/clof_bayesian_skills.py`) | Static parameterized SQL, privacy rejection pre-write, `QUARANTINED_DRIFT` demotion |
| Capabilities, Governor & Invariants | `CapabilityRegistry` (`omega/registry.py`), `AutonomyGovernor` (`omega/v23_autonomy_execution.py`), `InvariantRegistry` (`omega/predictive_assurance.py`) | Capability scoping, fail-closed invariant suite (`INV-AUTH-01`..`INV-STATE-01`), zero self-grant |

---

## 2. End-to-End Execution & Verification Dataflow

```mermaid
flowchart LR
    Pack["1. Context Pack (v35_os: CachePartitionCompiler + ASTSkeletonSlicer + LosslessPinGuard Tier-0)"]
    Map["2. Repo Topology (v33_topo_spectral_context: WorldGraph + E-Graph + Heat-Kernel + Ollivier-Ricci + Betti)"]
    Diag["3. Causal Root Cause (v33_causal_shapley_debug: Do-Calculus PN/PS + Shapley + Active IDS)"]
    Synth["4. Repair & Swarm (v34_sygus_pcc + v34_assume_guarantee_swarm: SyGuS + VCG + 3-Way AST Merge)"]
    Verify["5. Formal Gate (v33_formal_dbm_dpllt: DBM Zones + DPLL(T) + CEGIS ddmin + Mutation/Oracle Guard)"]
    Cert["6. Certify & Settle (ProofCarryingPatchCompiler Merkle PCPC + EvidenceLedger + Calibration Replay)"]

    Pack --> Map --> Diag --> Synth --> Verify --> Cert
```

---

## 3. Unified Engine, Mathematical & Verification Index (`V1`–`V40`)

| Generation / Plane | Modules / Entrypoints | Key Capabilities |
|---|---|---|
| **V1–V10 Core Kernel & CETIE** | `apex-kernel.py` + `scripts/kernel/*`, `apex-cetie.py`, `scripts/efficiency/*` | Lazy two-phase CLI dispatch, `96` canonical schemas (`Schema 7.0`), `16`-state `cog-fsm`, `auth-fsm`, `preflight`/`settle`, `skill-route`, `skill-audit`, `arbitrate` |
| **V1–V18 Persistence Backends** | `apex-{journal,learn,ml,eval}.py` + `scripts/cli_backends/*` | Context-managed SQLite WAL stores (`journal.db`, `learning.db`, `v8_eval.db`), FTS5 retrieval, Brier/ECE calibration, empirical-Bayes shrinkage, `decision-state` auto-baseline check |
| **V11–V17 Structured Cognition** | `scripts/v11/` .. `scripts/v17/` | Hierarchical 4-level control, `22`-node `sit-graph`, `18` typed operators, org portfolios, temporal world state, AST discovery, `v16` decision economics & commitment gate, `v17` formal assurance |
| **V20–V32 Math, Control & ML** | `omega/v20_*.py` .. `omega/v32_*.py` | Simplex LP, Jacobi eigen, GP Cholesky, L-BFGS-AL, BnB MILP, LU-cached Kalman filter, Pearl SCM, Split Conformal, Page-Hinkley drift, `VCGAllocator`, `CognitiveCouncilOrchestrator`, Fisher EWC |
| **V33 AION Program Cognition** | `omega/v33_topo_spectral_context.py`, `v33_causal_shapley_debug.py`, `v33_formal_dbm_dpllt.py`, `v33_strategic_ids_mcts.py`, `v33_optimal_transport_pac.py`, `v33_os.py` | `TopoProgramWorldGraph`, Ollivier-Ricci curvature, simplicial Betti `0/1`, `TopoVersionedEGraphEngine`, `DoCalcBayesianLocalizer`, Causal Shapley, `ActiveIDSDiagnosticProber`, DBM Zones, Lazy `QF_IDL` DPLL(T), batched CEGIS `ddmin`, Mutable-Oracle/SCSC gate, EG-MCTS, `SW1`/PAC-Bayes/`CRC` |
| **V34 OMEGA-SYNTHESIS** | `omega/v34_sygus_pcc.py`, `v34_assume_guarantee_swarm.py`, `v34_memory_skill_distiller.py`, `v34_swe_arena.py`, `v34_os.py` | `SyGuSProgramSynthesizer`, Merkle `ProofCarryingPatchCompiler`, `ProofCarryingPatchVerifier`, `AssumeGuaranteeDecomposer`, `SemanticASTPatchMerger`, `HybridCognitiveMemoryRetriever` + `CertifiedPlaybookDistiller`, `ApexSWEArena` + Bradley-Terry/Wilcoxon/Holm-Bonferroni |
| **V35 CHRONOS-COMPRESS** | `omega/v35_cache_layout_compiler.py`, `v35_ast_skeleton_slicer.py`, `v35_trace_compactor.py`, `v35_compression_auditor.py`, `v35_os.py` | `CachePartitionCompiler` (`C_eff`), `ASTSkeletonSlicer` + `extract_module_invariants`, log folding, episodic state deltas, zero-loss `LosslessPinGuard` (`Tier-0` pins + module asserts) & rollback |
| **V36–V40 Omni Extensions** | `omega/v36_os.py` .. `omega/v40_os.py` + sibling math/inference modules | Lazy `@property` Singular/RKHS/Attention/Meta-Cognizer/Transcendent/Omni planes sharing `ApexRuntimeContext` and `try_fast_reflex_dispatch` |
| **Project Chrysalis Facade** | `scripts/apex.py`, `omega/apex_facade.py` (`ApexSovereignFacade`) | Single 9-command agent entrypoint (`auto`, `map`, `diagnose`, `strategize`, `verify`, `repair`, `pack`, `health`, `bench`) with multi-statement module SyGuS splice, `-c`/`--format` & zero-DB read-only parity |

---

## 4. Coding-Agent CLI Reference (`scripts/apex.py` & Legacy/Omega Entrypoints)

| Script | Purpose & Subcommands | Key Guarantees |
|---|---|---|
| `skills/apex-infinity/scripts/apex.py` | `auto \| map \| diagnose \| strategize \| verify \| repair \| pack \| health \| bench` | Default read-only zero-DB-create, lazy two-phase parse, `-c/--compact`, `--format json\|human`, `is_authorization_grant=False` |
| `skills/apex-infinity/scripts/omega/coordinator.py` | `plan`, `v22-status`, `v23-status`, `v33-goal-status`, `registry`, `--v22..--v40` (`v33-*`, `v34-*`, `v35-*`), `--unified` | Strict mutual exclusion across version modes, `--cwd` path confinement, `-c/--compact` + `--format` |
| `skills/apex-infinity/scripts/apex-{kernel,cetie,journal,learn,ml,eval}.py` | Domain governance, CETIE `preflight`/`settle`, journal/ledger, learning/playbooks, shadow ML, evals | Two-phase lazy dispatch, static parameterized SQL, `0o700/0o600` WAL, zero DB creation on RO/invalid inputs |

---

## 5. Verification, Hygiene & Packaging Toolchain

- **Static Hygiene & Cycle Gate**: `python3 skills/apex-infinity/scripts/apex_ast_audit.py --fail-on-defects --summary-only` (`210` files, `0` undefined names, `0` unused imports, `0` broad excepts, `0` unsafe SQL f-strings, `0` unclosed DB handles, `0` host paths, `0` Tarjan SCC cycles).
- **Security Scanner**: `python3 scripts/security-scan.py .` (`0` findings).
- **Skill Health & Installer**: `bash skills/apex-infinity/scripts/skill-health.sh` & `bash scripts/verify-install.sh` (`SKILL.md = 2115B <= 2500B`, `96` contracts, `0` dangling symlinks).
- **Evaluation Lab Runner**: `bash tests/run-all.sh` (`SUITES=290 PASS=1026 FAIL=0` + `195` preserved = `1221/1221`).
