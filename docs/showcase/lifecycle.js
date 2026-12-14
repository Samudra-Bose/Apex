import { LIFECYCLE_STAGES } from "./data.js";

export function initLifecycleCircuit(onStageChange) {
  const grid = document.getElementById("circuit-grid");
  const titleEl = document.getElementById("lc-title");
  const summaryEl = document.getElementById("lc-summary");
  const evidenceEl = document.getElementById("lc-evidence");
  const boundaryEl = document.getElementById("lc-boundary");
  const toggleBtn = document.getElementById("lc-toggle");
  const prevBtn = document.getElementById("lc-prev");
  const nextBtn = document.getElementById("lc-next");
  const invalidBtn = document.getElementById("lc-test-invalid");
  const invalidMsg = document.getElementById("lc-invalid-msg");

  if (!grid || !titleEl) return;

  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let idx = 0;
  let timer = null;

  grid.innerHTML = LIFECYCLE_STAGES.map(
    (st, i) =>
      `<button class="circuit-node" type="button" data-stage-idx="${i}" aria-pressed="false">
        <code>${st.code}</code>
        <strong>${st.name}</strong>
      </button>`
  ).join("");

  const buttons = grid.querySelectorAll(".circuit-node");

  function render(newIdx) {
    idx = (newIdx + LIFECYCLE_STAGES.length) % LIFECYCLE_STAGES.length;
    const st = LIFECYCLE_STAGES[idx];
    buttons.forEach((btn, i) => {
      const active = i === idx;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
    });
    titleEl.textContent = `${st.code}. ${st.name}`;
    if (summaryEl) summaryEl.textContent = st.summary;
    if (evidenceEl) evidenceEl.textContent = st.evidence;
    if (boundaryEl) boundaryEl.textContent = st.boundary;
    if (invalidMsg) invalidMsg.textContent = "";
    if (typeof onStageChange === "function") onStageChange(st.node);
  }

  function stop() {
    if (timer !== null) {
      window.clearInterval(timer);
      timer = null;
    }
    if (toggleBtn) {
      toggleBtn.textContent = "Play demonstration";
      toggleBtn.setAttribute("aria-pressed", "false");
    }
  }

  function start() {
    if (prefersReduced) return;
    stop();
    timer = window.setInterval(() => render(idx + 1), 2600);
    if (toggleBtn) {
      toggleBtn.textContent = "Pause demonstration";
      toggleBtn.setAttribute("aria-pressed", "true");
    }
  }

  buttons.forEach((btn, i) => {
    btn.addEventListener("click", () => {
      stop();
      render(i);
    });
  });

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      stop();
      render(idx - 1);
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      stop();
      render(idx + 1);
    });
  }

  if (invalidBtn && invalidMsg) {
    invalidBtn.addEventListener("click", () => {
      stop();
      invalidMsg.textContent =
        "BLOCKED (auth-fsm): Direct jump to R2/R3 mutation without formal spec & verification gate is rejected fail-closed.";
    });
  }

  if (toggleBtn) {
    if (prefersReduced) {
      toggleBtn.textContent = "Manual step mode (reduced motion)";
      toggleBtn.disabled = true;
    } else {
      toggleBtn.addEventListener("click", () => {
        if (timer !== null) stop();
        else start();
      });
    }
  }

  render(0);
}
