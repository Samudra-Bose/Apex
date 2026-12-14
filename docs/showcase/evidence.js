import { EVIDENCE_NODES } from "./data.js";

export function initEvidenceExplorer() {
  const rail = document.getElementById("evidence-rail");
  const titleEl = document.getElementById("ev-title");
  const typeEl = document.getElementById("ev-type");
  const supEl = document.getElementById("ev-supports");
  const valEl = document.getElementById("ev-validation");
  const limEl = document.getElementById("ev-limit");
  if (!rail || !titleEl) return;

  rail.innerHTML = EVIDENCE_NODES.map(
    (n, i) =>
      `<button class="ev-node" type="button" data-ev-idx="${i}" aria-selected="${i === 0}">
        <span style="font-family:var(--font-mono);font-size:0.72rem;color:#86efac;display:block;">GATE 0${n.step}</span>
        <strong style="font-size:0.86rem;">${n.title}</strong>
      </button>`
  ).join("");

  const btns = rail.querySelectorAll(".ev-node");

  function select(idx) {
    const n = EVIDENCE_NODES[idx];
    if (!n) return;
    btns.forEach((b, i) => b.setAttribute("aria-selected", String(i === idx)));
    titleEl.textContent = n.title;
    if (typeEl) typeEl.textContent = n.type;
    if (supEl) supEl.textContent = n.supports;
    if (valEl) valEl.textContent = n.validation;
    if (limEl) limEl.textContent = n.limit;
  }

  btns.forEach((btn, i) => btn.addEventListener("click", () => select(i)));
  select(0);
}
