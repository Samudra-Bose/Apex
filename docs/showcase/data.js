// Verified public V1-V18 repository data for The APEX Computational Atlas.
// Candidate V20+ items are strictly isolated and explicitly marked non-released.

export const REL_TYPES = {
  coordination: { label: "Coordination", color: "#ff6b35" },
  state: { label: "State Transition", color: "#f59e0b" },
  information: { label: "Information Flow", color: "#38bdf8" },
  evidence: { label: "Evidence & Provenance", color: "#22c55e" },
  execution: { label: "Authorized Execution", color: "#f43f5e" },
  capability: { label: "Capability & Budget", color: "#eab308" }
};

export const ARCH_NODES = [
  {
    id: "skill",
    code: "ENTRY",
    name: "Manual Skill Entrypoint",
    file: "skills/apex-infinity/SKILL.md",
    x: 110,
    y: 165,
    responsibility: "Explicit /apex-infinity invocation boundary (<= 2,500 bytes). Captures user objective without background daemons or global hooks.",
    stages: [1, 2, 10],
    incoming: [],
    outgoing: [
      { to: "cetie", type: "information", label: "Objective & risk context" },
      { to: "kernel", type: "coordination", label: "Explicit invocation" }
    ]
  },
  {
    id: "cetie",
    code: "ACISO",
    name: "CETIE & ACISO Economics",
    file: "skills/apex-infinity/scripts/apex-cetie.py",
    x: 310,
    y: 75,
    responsibility: "Integrated ACISO subsystem: selects NANO..MISSION_CRITICAL profiles, 4-tier context caps, and 10-bucket token budgets.",
    stages: [2, 3, 4],
    incoming: [{ from: "skill", type: "information" }],
    outgoing: [
      { from: "cetie", to: "kernel", type: "capability", label: "Profile & token budget" },
      { from: "cetie", to: "learn", type: "information", label: "Top-k retrieval cap" }
    ]
  },
  {
    id: "kernel",
    code: "KERNEL",
    name: "Deterministic Control Plane",
    file: "skills/apex-infinity/scripts/apex-kernel.py",
    x: 310,
    y: 225,
    responsibility: "Authoritative executive controller enforcing cog-fsm, auth-fsm (R0-R3), 96 schema contracts (v7.0), and lazy v11-v17 dispatch.",
    stages: [2, 3, 4, 6, 7, 8, 9],
    incoming: [
      { from: "skill", type: "coordination" },
      { from: "cetie", type: "capability" },
      { from: "learn", type: "information" },
      { from: "ml", type: "capability" }
    ],
    outgoing: [
      { to: "strategic", type: "coordination", label: "Evaluate alternatives" },
      { to: "assurance", type: "execution", label: "Check R0-R3 & invariants" },
      { to: "journal", type: "evidence", label: "Append hash-chained event" }
    ]
  },
  {
    id: "learn",
    code: "FTS5",
    name: "Experience & Learning Store",
    file: "skills/apex-infinity/scripts/apex-learn.py",
    x: 110,
    y: 335,
    responsibility: "Separates raw invocation_experiences from vetted learnings. Ranks recall via BM25 + applicability + health; blocks secrets & paths.",
    stages: [5, 9, 10],
    incoming: [
      { from: "cetie", type: "information" },
      { from: "journal", type: "evidence" }
    ],
    outgoing: [
      { to: "kernel", type: "information", label: "Vetted prior lessons" }
    ]
  },
  {
    id: "ml",
    code: "ML/EB",
    name: "Empirical ML & Calibration",
    file: "skills/apex-infinity/scripts/apex-ml.py",
    x: 310,
    y: 365,
    responsibility: "UCB1 method selection, regret tracking, and empirical-Bayes n/(n+4) shrinkage calibration with anti-bloat regression gates.",
    stages: [4, 8, 9, 10],
    incoming: [{ from: "strategic", type: "information" }],
    outgoing: [{ to: "kernel", type: "capability", label: "UCB1 prior & calibrated score" }]
  },
  {
    id: "strategic",
    code: "V14-16",
    name: "Strategic, Causal & Epistemic",
    file: "skills/apex-infinity/scripts/v16/analysis.py",
    x: 540,
    y: 120,
    responsibility: "Pareto frontier filtering, Minimax Regret, Value of Information, temporal world state, and counterfactual prediction error.",
    stages: [3, 5, 6],
    incoming: [{ from: "kernel", type: "coordination" }],
    outgoing: [
      { to: "ml", type: "information", label: "Outcome & regret metrics" },
      { to: "assurance", type: "state", label: "Candidate strategy spec" }
    ]
  },
  {
    id: "assurance",
    code: "V17",
    name: "Assurance & Auth Gate",
    file: "skills/apex-infinity/scripts/v17/",
    x: 540,
    y: 265,
    responsibility: "Formal program manifests, assurance graphs, runtime invariant checks, and bounded skill-local delegation leases (roles.json).",
    stages: [6, 7, 8],
    incoming: [
      { from: "kernel", type: "execution" },
      { from: "strategic", type: "state" }
    ],
    outgoing: [{ to: "journal", type: "evidence", label: "Verification & gate proof" }]
  },
  {
    id: "journal",
    code: "LEDGER",
    name: "Hash-Chained Evidence Journal",
    file: "skills/apex-infinity/scripts/apex-journal.py",
    x: 540,
    y: 380,
    responsibility: "Append-only SQLite WAL (0700/0600) event provenance and read-only zero-DB-create enforcement.",
    stages: [8, 9, 10],
    incoming: [
      { from: "kernel", type: "evidence" },
      { from: "assurance", type: "evidence" }
    ],
    outgoing: [{ to: "learn", type: "evidence", label: "Verified outcome trace" }]
  }
];

export const LIFECYCLE_STAGES = [
  {
    id: 1,
    code: "01",
    name: "Task Intake",
    node: "skill",
    summary: "Explicit /apex-infinity invocation enters SKILL.md (<= 2,500 bytes). No background hooks or ambient interception.",
    evidence: "SKILL.md size and schema parity enforced by skill-health.sh.",
    boundary: "Read-only intake; zero SQLite files created."
  },
  {
    id: 2,
    code: "02",
    name: "Intent & Profile",
    node: "cetie",
    summary: "ACISO preflight classifies complexity (NANO..MISSION_CRITICAL), sets 4-tier context caps, and allocates 10-bucket token budgets.",
    evidence: "apex-cetie.py preflight produces deterministic budget envelope.",
    boundary: "Budget ceiling prevents context inflation."
  },
  {
    id: 3,
    code: "03",
    name: "Formal Spec & Plan",
    node: "kernel",
    summary: "cog-fsm initializes explicit task constraints, unknowns, and formal specification contracts under SCHEMA_VERSION 7.0.",
    evidence: "96 canonical contracts validated against schemas/contracts.v7.json.",
    boundary: "Invalid state transitions are rejected fail-closed."
  },
  {
    id: 4,
    code: "04",
    name: "Capability Selection",
    node: "ml",
    summary: "UCB1 bandit scoring and single-path cost-vs-gain checks select the reasoning method and decide whether delegation is justified.",
    evidence: "apex-ml.py cmd_recommend computes post_mean + sqrt(2*ln(N)/n).",
    boundary: "Default single-path bias avoids unnecessary subagent sprawl."
  },
  {
    id: 5,
    code: "05",
    name: "Evidence Recall",
    node: "learn",
    summary: "Composite FTS5 BM25 + applicability + health ranking retrieves eligible prior lessons from durable memory.",
    evidence: "apex-learn.py _connect_ro ensures read-only queries never create missing DBs.",
    boundary: "Zero-DB-Create invariant on all read-only queries."
  },
  {
    id: 6,
    code: "06",
    name: "Strategy & Assurance",
    node: "strategic",
    summary: "Pareto dominance filtering and Minimax Regret prune dominated options; v17 builds the assurance graph and program manifest.",
    evidence: "v16/analysis.py outputs pareto_frontier and minimax_regret_choice.",
    boundary: "Analytical recommendations never grant execution authority."
  },
  {
    id: 7,
    code: "07",
    name: "Authorized Execution",
    node: "assurance",
    summary: "auth-fsm checks R0-R3 risk tier before any workspace mutation or bounded SQLite delegation lease.",
    evidence: "roles.json constrains skill-local roles; R2/R3 require explicit gate.",
    boundary: "Blocked if authorization is missing or scope is violated."
  },
  {
    id: 8,
    code: "08",
    name: "Result Evaluation",
    node: "assurance",
    summary: "Runtime invariants, test suites, and security-scan.py verify the produced artifact against formal postconditions.",
    evidence: "1,221/1,221 verified checks across 290 Evaluation Lab suites.",
    boundary: "Unverified outputs cannot be promoted to trusted learnings."
  },
  {
    id: 9,
    code: "09",
    name: "State & Provenance",
    node: "journal",
    summary: "apex-journal.py records a hash-chained provenance entry under 0700/0600 SQLite WAL permissions.",
    evidence: "37 schema indexes and WAL integrity verified on disk.",
    boundary: "Secrets, private home paths, and raw transcripts are rejected."
  },
  {
    id: 10,
    code: "10",
    name: "Calibrated Settle",
    node: "learn",
    summary: "settle logs compact invocation_experiences and updates prediction residuals using n/(n+4) empirical-Bayes shrinkage.",
    evidence: "apex-ml.py shrinkage_weight = n / (n + 4.0) prevents small-sample bias.",
    boundary: "Anti-bloat metacognitive gates reject contradictory updates."
  }
];

export const EVIDENCE_NODES = [
  {
    id: "ev-intake",
    step: "1",
    title: "Explicit Invocation Contract",
    type: "Verified Boundary",
    supports: "SKILL.md (2,492 bytes <= 2,500B limit) & 96 contracts in contracts.v7.json.",
    validation: "Checked deterministically by scripts/skill-health.sh.",
    limit: "Governs the skill interface; does not constrain external host UIs."
  },
  {
    id: "ev-spec",
    step: "2",
    title: "Formal Spec & cog-fsm",
    type: "Deterministic State",
    supports: "Task constraints, preconditions, and finite-state transitions in apex-kernel.py.",
    validation: "Invalid JSON (NaN/Infinity) and invalid FSM transitions fail closed.",
    limit: "Verifies structural contract compliance, not semantic truth of natural language."
  },
  {
    id: "ev-auth",
    step: "3",
    title: "R0-R3 Authorization Gate",
    type: "Execution Boundary",
    supports: "auth-fsm separates read-only analysis (R0/R1) from mutating actions (R2/R3).",
    validation: "Enforced before execution; analytical results never auto-grant R2/R3.",
    limit: "Enforced within APEX CLI workflows; relies on host obeying SKILL.md."
  },
  {
    id: "ev-journal",
    step: "4",
    title: "Hash-Chained WAL Provenance",
    type: "Persistence Integrity",
    supports: "apex-journal.py appends structured events with 0700 dir / 0600 file permissions.",
    validation: "Read-only queries use _connect_ro and never create missing DB files.",
    limit: "Local tamper-evidence via hash chaining; not a distributed consensus ledger."
  },
  {
    id: "ev-privacy",
    step: "5",
    title: "Privacy & Secret Filter",
    type: "Sanitization Gate",
    supports: "Blocks AWS/GitHub/OpenAI key patterns, private OS home paths, and raw transcripts.",
    validation: "Verified by scripts/security-scan.py (0 findings) and fixture tests.",
    limit: "Pattern-based + structural rules; novel secret formats require new patterns."
  }
];

export const CAPABILITIES = [
  {
    id: "cap-kernel",
    name: "Deterministic Control Plane",
    category: "control",
    status: "public",
    version: "V1-V18",
    summary: "Single executive kernel enforcing cog-fsm, auth-fsm (R0-R3), 96 canonical contracts (v7.0), and lazy v11-v17 loading.",
    modules: "scripts/apex-kernel.py, schemas/contracts.v7.json",
    docLabel: "Architecture Guide",
    docHref: "ARCHITECTURE.md",
    dependsOn: ["cap-assurance"],
    limit: "Pure Python stdlib CLI; does not modify LLM model weights."
  },
  {
    id: "cap-aciso",
    name: "ACISO Token & Context Economics",
    category: "economics",
    status: "public",
    version: "V18",
    summary: "7 complexity profiles (NANO..MISSION_CRITICAL), 4-tier context packing, 10-bucket budgets, and aciso-metacog stopping.",
    modules: "scripts/apex-cetie.py, scripts/efficiency/*",
    docLabel: "ACISO Subsystem",
    docHref: "ACISO.md",
    dependsOn: ["cap-kernel"],
    limit: "Heuristic token estimation (optional tiktoken not bundled)."
  },
  {
    id: "cap-decision",
    name: "Pareto Frontier & Minimax Regret",
    category: "math",
    status: "public",
    version: "V16",
    summary: "Multi-objective dominance filtering, worst-case regret minimization, and Value of Information sensitivity checks.",
    modules: "scripts/v16/analysis.py",
    docLabel: "CLI Reference",
    docHref: "CLI_REFERENCE.md",
    dependsOn: ["cap-kernel"],
    limit: "Operates on finite scored alternatives supplied by the task."
  },
  {
    id: "cap-ml",
    name: "UCB1 Selection & Shrinkage Calibration",
    category: "math",
    status: "public",
    version: "V11-V18",
    summary: "Upper Confidence Bound method routing and empirical-Bayes n/(n+4) shrinkage on signed prediction residuals.",
    modules: "scripts/apex-ml.py",
    docLabel: "Learning System",
    docHref: "LEARNING.md",
    dependsOn: ["cap-fts5", "cap-decision"],
    limit: "Online tabular calibration; not gradient-based deep learning."
  },
  {
    id: "cap-fts5",
    name: "Privacy-Filtered FTS5 Learning",
    category: "memory",
    status: "public",
    version: "V18",
    summary: "Separates raw invocation_experiences from vetted learnings; ranks via BM25 + applicability + health across 37 SQLite indexes.",
    modules: "scripts/apex-learn.py",
    docLabel: "Learning System",
    docHref: "LEARNING.md",
    dependsOn: ["cap-assurance"],
    limit: "Lexical BM25 + metadata ranking; no external vector DB."
  },
  {
    id: "cap-assurance",
    name: "Proof-Carrying Assurance Graphs",
    category: "assurance",
    status: "public",
    version: "V17",
    summary: "Formal task specifications, program manifests, runtime invariant checks, and bounded skill-local delegation.",
    modules: "scripts/v17/*, agents/roles.json",
    docLabel: "Security Model",
    docHref: "SECURITY_MODEL.md",
    dependsOn: [],
    limit: "Verifies deterministic contracts; probabilistic reasoning remains empirical."
  },
  {
    id: "cap-causal",
    name: "Temporal World & Causal Dynamics",
    category: "math",
    status: "public",
    version: "V14-V15",
    summary: "Temporal state tracking, epistemic gap discovery, contradiction checks, and counterfactual error tracking.",
    modules: "scripts/v14/*, scripts/v15/*",
    docLabel: "Evaluation Lab",
    docHref: "EVALUATION.md",
    dependsOn: ["cap-kernel"],
    limit: "Structured state models; not a general physics simulator."
  },
  {
    id: "cap-omega",
    name: "Omega Cognitive, Synthesis & Token OS (V20–V40)",
    category: "candidate",
    status: "public",
    version: "V20–V40",
    summary: "Unified ApexRuntimeContext, V33 AION spectral/causal/formal engines, V34 SyGuS+PCPC & 3-way AST merge, V35 CHRONOS-COMPRESS, V36–V40 solvers, and apex.py facade.",
    modules: "scripts/apex.py, scripts/omega/*",
    docLabel: "Chrysalis Architecture",
    docHref: "CHRYSALIS_ARCHITECTURE.md",
    dependsOn: ["cap-kernel"],
    limit: "Offline deterministic stdlib benchmarks; does not fine-tune LLM weights."
  }
];
