(() => {
  "use strict";

  const PLANES = {
    control: {
      color: "#06b6d4",
      title: "1. Control & Assurance Plane",
      modules: ["scripts/apex-kernel.py", "scripts/v17/*", "scripts/apex_common.py"],
      boundary: "Authoritative deterministic gate; R0-R3 auth-fsm & 96 contracts (v7.0).",
      points: [
        "Enforces finite-state invocation lifecycles (cog-fsm and auth-fsm).",
        "Validates formal specifications, program manifests, and assurance graphs.",
        "Enforces read-only zero-DB-create invariants on non-mutating queries.",
        "Blocks unauthorized mutations and preserves bounded delegation containment."
      ]
    },
    world: {
      color: "#3b82f6",
      title: "2. World & Evidence Plane",
      modules: ["scripts/apex-journal.py", "scripts/v14/temporal_world.py", "scripts/v15/*"],
      boundary: "Append-only hash-chained provenance; no unverified claims promoted.",
      points: [
        "Records hash-chained audit events in SQLite with 0700/0600 permissions.",
        "Tracks temporal world state, epistemic gaps, and belief contradictions.",
        "Distinguishes verified observations from unsupported hypotheses."
      ]
    },
    strategic: {
      color: "#6366f1",
      title: "3. Strategic & Counterfactual Plane",
      modules: ["scripts/apex-kernel.py", "scripts/v16/*", "scripts/v14/causal_dynamics.py"],
      boundary: "Advisory decision analysis; never bypasses auth-fsm approval.",
      points: [
        "Computes Pareto frontiers and Minimax Regret across competing strategies.",
        "Evaluates Value of Information (VoI) and sensitivity before committing.",
        "Tracks counterfactual prediction error against observed outcomes."
      ]
    },
    agentic: {
      color: "#8b5cf6",
      title: "4. Adaptive Agentic Orchestration Plane",
      modules: ["agents/roles.json", "scripts/efficiency/optimizers.py", "scripts/v11/*", "scripts/v13/*"],
      boundary: "Default single-path bias; skill-local roles with bounded SQLite leases.",
      points: [
        "Runs cost-vs-gain checks (evaluate_agent_cost) before spawning subagents.",
        "Uses skill-local role manifests (repo-architect, research-specialist, quality-verifier).",
        "Enforces bounded SQLite leases and conflict detection across concurrent tasks."
      ]
    },
    learning: {
      color: "#10b981",
      title: "5. Persistent Learning & Calibration Plane",
      modules: ["scripts/apex-learn.py", "scripts/apex-ml.py", "37 SQLite indexes"],
      boundary: "Privacy-filtered storage; secrets, home paths, and raw transcripts blocked.",
      points: [
        "Separates raw invocation_experiences from vetted generalized learnings.",
        "Retrieves prior lessons via composite FTS5 BM25 + applicability + health ranking.",
        "Applies n/(n+4) empirical-Bayes shrinkage to prediction residuals and anti-bloat gates."
      ]
    },
    aciso: {
      color: "#f59e0b",
      title: "6. ACISO & Resource Economics Plane",
      modules: ["scripts/apex-cetie.py", "scripts/efficiency/profiles.py", "scripts/efficiency/token_budget.py"],
      boundary: "Internal ACISO subsystem; ASOS remains external and optional.",
      points: [
        "Selects from 7 execution profiles (NANO to MISSION_CRITICAL).",
        "Allocates 9/10-bucket ACISO token budgets and 4-tier context packing.",
        "Runs validated caching and stopping controllers to prevent context bloat."
      ]
    }
  };

  const LIFECYCLE_STAGES = [
    {
      name: "User Objective",
      summary: "Explicit manual /apex-infinity invocation enters SKILL.md (<= 2500B) with user intent and workspace scope."
    },
    {
      name: "Perception & Problem Modeling",
      summary: "Preflight inspects workspace constraints, complexity profile (NANO..MISSION_CRITICAL), and risk tier."
    },
    {
      name: "Belief & Cognitive State",
      summary: "cog-fsm initializes structured beliefs, open unknowns, and explicit assumptions under schema v7.0."
    },
    {
      name: "Memory & Knowledge",
      summary: "Read-only FTS5 BM25 + applicability + health ranking retrieves eligible generalized lessons (zero DB creation)."
    },
    {
      name: "Reasoning & Mathematical Analysis",
      summary: "Evaluates hypotheses, causal dependencies, counterfactuals, and UCB1 method priors."
    },
    {
      name: "Strategy Synthesis",
      summary: "Pareto frontier and Minimax Regret compare alternative solution paths under 10-bucket ACISO budgets."
    },
    {
      name: "Workflow Construction",
      summary: "Builds formal specifications, program manifests, and single-path vs. bounded delegation plans."
    },
    {
      name: "Governed Execution",
      summary: "auth-fsm enforces R0-R3 authorization gates before any mutating command or delegation lease."
    },
    {
      name: "Evidence & Verification",
      summary: "Independent checks, runtime invariants, and skill-health / security-scan gates validate outcomes."
    },
    {
      name: "Learning & Improvement",
      summary: "settle records compact experiences, filters secrets/paths, and updates n/(n+4) shrinkage calibration."
    }
  ];

  // Mobile nav toggle
  const navToggle = document.getElementById("nav-toggle");
  const navLinks = document.getElementById("nav-links");
  if (navToggle && navLinks) {
    navToggle.addEventListener("click", () => {
      const open = navLinks.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Architecture Explorer
  const planeButtons = document.querySelectorAll(".plane-btn");
  const detailTitle = document.getElementById("plane-detail-title");
  const detailBoundary = document.getElementById("plane-detail-boundary");
  const detailModules = document.getElementById("plane-detail-modules");
  const detailPoints = document.getElementById("plane-detail-points");

  const detailPanel = document.querySelector(".detail-panel");
  function selectPlane(key) {
    const data = PLANES[key];
    if (!data || !detailTitle) return;
    planeButtons.forEach((btn) => {
      btn.setAttribute("aria-selected", String(btn.dataset.plane === key));
    });
    if (detailPanel && data.color) {
      detailPanel.style.setProperty("--active-plane-color", data.color);
    }
    detailTitle.textContent = data.title;
    detailBoundary.textContent = data.boundary;
    detailModules.innerHTML = data.modules
      .map((m) => `<span class="chip">${m}</span>`)
      .join("");
    detailPoints.innerHTML = data.points.map((p) => `<li>${p}</li>`).join("");
  }

  planeButtons.forEach((btn) => {
    btn.addEventListener("click", () => selectPlane(btn.dataset.plane));
  });

  // Animated Lifecycle
  const stageNodes = document.querySelectorAll(".stage-node");
  const stageTitle = document.getElementById("lifecycle-stage-title");
  const stageSummary = document.getElementById("lifecycle-stage-summary");
  const progressFill = document.getElementById("lifecycle-progress-fill");
  const playBtn = document.getElementById("lifecycle-toggle");
  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let activeStage = 0;
  let timerId = null;

  function setStage(idx) {
    activeStage = idx % LIFECYCLE_STAGES.length;
    stageNodes.forEach((node, i) => {
      const active = i === activeStage;
      node.classList.toggle("is-active", active);
      node.setAttribute("aria-pressed", String(active));
    });
    const st = LIFECYCLE_STAGES[activeStage];
    if (stageTitle && stageSummary && st) {
      stageTitle.textContent = `Phase ${activeStage + 1}: ${st.name}`;
      stageSummary.textContent = st.summary;
    }
    if (progressFill) {
      progressFill.style.width = `${((activeStage + 1) / LIFECYCLE_STAGES.length) * 100}%`;
    }
  }

  function stopAutoPlay() {
    if (timerId !== null) {
      window.clearInterval(timerId);
      timerId = null;
    }
    if (playBtn) {
      playBtn.textContent = "Play demonstration";
      playBtn.setAttribute("aria-pressed", "false");
    }
  }

  function startAutoPlay() {
    if (prefersReduced) return;
    stopAutoPlay();
    timerId = window.setInterval(() => setStage(activeStage + 1), 2200);
    if (playBtn) {
      playBtn.textContent = "Pause demonstration";
      playBtn.setAttribute("aria-pressed", "true");
    }
  }

  stageNodes.forEach((node, idx) => {
    node.addEventListener("click", () => {
      stopAutoPlay();
      setStage(idx);
    });
  });

  const prevBtn = document.getElementById("lifecycle-prev");
  const nextBtn = document.getElementById("lifecycle-next");
  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      stopAutoPlay();
      setStage((activeStage - 1 + LIFECYCLE_STAGES.length) % LIFECYCLE_STAGES.length);
    });
  }
  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      stopAutoPlay();
      setStage(activeStage + 1);
    });
  }

  if (playBtn) {
    if (prefersReduced) {
      playBtn.textContent = "Manual step mode (reduced motion)";
      playBtn.disabled = true;
    } else {
      playBtn.addEventListener("click", () => {
        if (timerId !== null) {
          stopAutoPlay();
        } else {
          startAutoPlay();
        }
      });
      startAutoPlay();
    }
  }

  // Capability filter
  const capFilterBtns = document.querySelectorAll("[data-cap-filter]");
  const capCards = document.querySelectorAll(".cap-card");
  capFilterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const filter = btn.dataset.capFilter;
      capFilterBtns.forEach((b) =>
        b.setAttribute("aria-pressed", String(b === btn))
      );
      capCards.forEach((card) => {
        const show = filter === "all" || card.dataset.capGroup === filter;
        card.hidden = !show;
      });
    });
  });

  // Timeline filter
  const timelineFilterBtns = document.querySelectorAll("[data-timeline-filter]");
  const timelineItems = document.querySelectorAll(".timeline-item");
  timelineFilterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const filter = btn.dataset.timelineFilter;
      timelineFilterBtns.forEach((b) =>
        b.setAttribute("aria-pressed", String(b === btn))
      );
      timelineItems.forEach((item) => {
        const show = filter === "all" || item.dataset.status === filter;
        item.hidden = !show;
      });
    });
  });

  // Hero Constellation clicks jump to Architecture plane
  document.querySelectorAll(".constellation-node").forEach((node) => {
    node.addEventListener("click", () => {
      const planeKey = node.dataset.targetPlane;
      if (planeKey) {
        selectPlane(planeKey);
        const arch = document.getElementById("architecture");
        if (arch) arch.scrollIntoView({ behavior: prefersReduced ? "auto" : "smooth" });
      }
    });
  });

  // Copy quickstart commands
  const copyBtn = document.getElementById("copy-quickstart");
  const quickCode = document.getElementById("quickstart-code");
  if (copyBtn && quickCode && navigator.clipboard) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(quickCode.textContent.trim());
        copyBtn.textContent = "Copied!";
        window.setTimeout(() => {
          copyBtn.textContent = "Copy";
        }, 1600);
      } catch (_e) {
        copyBtn.textContent = "Copy";
      }
    });
  }

  // Scenario Simulator Presets (Illustrative Demonstration)
  const SCENARIOS = {
    simple: {
      profile: "NANO · R0",
      budget: "2,400 tokens (minimal)",
      math: "Single-path fast skip · 0 subagents",
      gate: "Read-only Zero-DB-Create",
      cli: "apex-cetie preflight --profile NANO -> 0 DB writes · fast pass (0.4ms)",
      phase: 3
    },
    feature: {
      profile: "BALANCED · R1",
      budget: "10-bucket ACISO · 4-tier cap",
      math: "UCB1 + FTS5 BM25+Health Top-3",
      gate: "cog-fsm + Skill Health Verified",
      cli: "apex-kernel reason --ucb1 -> top-3 lessons recalled · cog-fsm OK",
      phase: 5
    },
    critical: {
      profile: "MISSION_CRITICAL · R2",
      budget: "Full Spec + Bounded Lease",
      math: "Pareto + Minimax Regret + n/(n+4)",
      gate: "auth-fsm R2 + Assurance Graph",
      cli: "apex-kernel verify --auth R2 -> assurance graph + n/(n+4) settled",
      phase: 7
    }
  };

  const simButtons = document.querySelectorAll("[data-sim-preset]");
  const simProfile = document.getElementById("sim-profile");
  const simBudget = document.getElementById("sim-budget");
  const simMath = document.getElementById("sim-math");
  const simGate = document.getElementById("sim-gate");
  const simCli = document.getElementById("sim-cli-line");

  simButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const s = SCENARIOS[btn.dataset.simPreset];
      if (!s) return;
      simButtons.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      if (simProfile) simProfile.textContent = s.profile;
      if (simBudget) simBudget.textContent = s.budget;
      if (simMath) simMath.textContent = s.math;
      if (simGate) simGate.textContent = s.gate;
      if (simCli) simCli.textContent = s.cli;
      stopAutoPlay();
      setStage(s.phase);
    });
  });

  // Mouse-tracking spotlight hover (rAF throttled, disabled under reduced motion)
  if (!prefersReduced) {
    document.querySelectorAll(".spotlight-card").forEach((card) => {
      let rafId = null;
      card.addEventListener("pointermove", (e) => {
        if (rafId) return;
        rafId = window.requestAnimationFrame(() => {
          const rect = card.getBoundingClientRect();
          card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
          card.style.setProperty("--my", `${e.clientY - rect.top}px`);
          rafId = null;
        });
      });
    });
  }

  // Navbar scrollspy
  const sections = document.querySelectorAll("main section[id]");
  const navAnchors = document.querySelectorAll(".nav-links a[href^='#']");
  if ("IntersectionObserver" in window) {
    const spyObs = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const id = entry.target.getAttribute("id");
            navAnchors.forEach((a) => {
              a.classList.toggle("is-current", a.getAttribute("href") === `#${id}`);
            });
          }
        });
      },
      { rootMargin: "-35% 0px -55% 0px" }
    );
    sections.forEach((sec) => spyObs.observe(sec));
  }
  // Lightweight Hero Cognitive Particle Mesh (disabled under reduced motion)
  const canvas = document.getElementById("hero-canvas");
  if (canvas && !prefersReduced) {
    const ctx = canvas.getContext("2d");
    const heroEl = document.getElementById("top");
    let width = 0;
    let height = 0;
    let pointer = { x: -9999, y: -9999 };
    let isHeroVisible = true;
    let rafHandle = null;

    const palette = ["#06b6d4", "#3b82f6", "#8b5cf6", "#10b981"];
    const nodes = Array.from({ length: 34 }, (_, i) => ({
      x: Math.random(),
      y: Math.random(),
      vx: (Math.random() - 0.5) * 0.00055,
      vy: (Math.random() - 0.5) * 0.00055,
      r: 1.6 + (i % 3) * 0.65,
      color: palette[i % palette.length]
    }));

    function resizeCanvas() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth || 1200;
      height = canvas.clientHeight || 560;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    resizeCanvas();
    window.addEventListener("resize", resizeCanvas);

    if (heroEl) {
      heroEl.addEventListener("pointermove", (e) => {
        const rect = heroEl.getBoundingClientRect();
        pointer.x = e.clientX - rect.left;
        pointer.y = e.clientY - rect.top;
      });
      heroEl.addEventListener("pointerleave", () => {
        pointer.x = -9999;
        pointer.y = -9999;
      });
      if ("IntersectionObserver" in window) {
        new IntersectionObserver((entries) => {
          isHeroVisible = entries[0].isIntersecting;
        }).observe(heroEl);
      }
    }

    function tick() {
      if (isHeroVisible && width > 0 && height > 0) {
        ctx.clearRect(0, 0, width, height);
        for (let i = 0; i < nodes.length; i++) {
          const n = nodes[i];
          n.x += n.vx;
          n.y += n.vy;
          if (n.x < 0 || n.x > 1) n.vx *= -1;
          if (n.y < 0 || n.y > 1) n.vy *= -1;

          const px = n.x * width;
          const py = n.y * height;

          for (let j = i + 1; j < nodes.length; j++) {
            const m = nodes[j];
            const qx = m.x * width;
            const qy = m.y * height;
            const dx = px - qx;
            const dy = py - qy;
            const dist = Math.hypot(dx, dy);
            if (dist < 145) {
              ctx.strokeStyle = `rgba(56, 189, 248, ${(1 - dist / 145) * 0.22})`;
              ctx.lineWidth = 1;
              ctx.beginPath();
              ctx.moveTo(px, py);
              ctx.lineTo(qx, qy);
              ctx.stroke();
            }
          }

          const pd = Math.hypot(px - pointer.x, py - pointer.y);
          if (pd < 170) {
            ctx.strokeStyle = `rgba(139, 92, 246, ${(1 - pd / 170) * 0.38})`;
            ctx.lineWidth = 1.2;
            ctx.beginPath();
            ctx.moveTo(px, py);
            ctx.lineTo(pointer.x, pointer.y);
            ctx.stroke();
          }

          ctx.fillStyle = n.color;
          ctx.beginPath();
          ctx.arc(px, py, n.r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      rafHandle = window.requestAnimationFrame(tick);
    }

    rafHandle = window.requestAnimationFrame(tick);
  }
})();
