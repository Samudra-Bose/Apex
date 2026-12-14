import { CAPABILITIES } from "./data.js";

export function initCapabilityAtlas() {
  const listEl = document.getElementById("cap-atlas-list");
  const countEl = document.getElementById("cap-count");
  const searchIn = document.getElementById("cap-search");
  const statusBtns = document.querySelectorAll("[data-atlas-filter]");
  const catBtns = document.querySelectorAll("[data-cap-cat]");

  const dName = document.getElementById("cap-det-name");
  const dBadge = document.getElementById("cap-det-badge");
  const dVer = document.getElementById("cap-det-ver");
  const dSum = document.getElementById("cap-det-summary");
  const dMod = document.getElementById("cap-det-modules");
  const dDeps = document.getElementById("cap-det-deps");
  const dLim = document.getElementById("cap-det-limit");
  const dDoc = document.getElementById("cap-det-doc");

  if (!listEl || !dName) return;

  const byId = Object.fromEntries(CAPABILITIES.map((c) => [c.id, c]));
  let activeStatus = "all";
  let activeCat = "all";
  let query = "";
  let selectedId = CAPABILITIES[0].id;

  function renderInspector(cap) {
    if (!cap) return;
    selectedId = cap.id;
    dName.textContent = cap.name;
    if (dVer) dVer.textContent = `${cap.version} · ${cap.category.toUpperCase()}`;
    if (dBadge) {
      dBadge.className = cap.status === "public" ? "badge-pub" : "badge-cand";
      dBadge.textContent = cap.status === "public" ? "PUBLIC · VERIFIED" : "CANDIDATE ONLY (NOT RELEASED)";
    }
    if (dSum) dSum.textContent = cap.summary;
    if (dMod) dMod.textContent = cap.modules;
    if (dLim) dLim.textContent = cap.limit;
    if (dDoc) {
      dDoc.textContent = `Open ${cap.docLabel} ->`;
      dDoc.setAttribute("href", cap.docHref);
    }
    if (dDeps) {
      if (!cap.dependsOn || cap.dependsOn.length === 0) {
        dDeps.innerHTML = `<span style="color:var(--text-muted);font-size:0.82rem;">Standalone foundation (no internal prerequisite)</span>`;
      } else {
        dDeps.innerHTML = cap.dependsOn
          .map((depId) => {
            const target = byId[depId];
            return target
              ? `<button class="pill-btn" type="button" data-jump-cap="${depId}">${target.name}</button>`
              : "";
          })
          .join("");
        dDeps.querySelectorAll("[data-jump-cap]").forEach((btn) => {
          btn.addEventListener("click", () => {
            const targetCap = byId[btn.dataset.jumpCap];
            if (targetCap) {
              activeCat = "all";
              activeStatus = "all";
              catBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.capCat === "all")));
              statusBtns.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.atlasFilter === "all")));
              renderInspector(targetCap);
              renderList();
            }
          });
        });
      }
    }
  }

  function renderList() {
    const q = query.trim().toLowerCase();
    const rows = CAPABILITIES.filter((c) => {
      const statusOk = activeStatus === "all" || c.status === activeStatus;
      const catOk = activeCat === "all" || c.category === activeCat;
      const textOk =
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.summary.toLowerCase().includes(q) ||
        c.modules.toLowerCase().includes(q) ||
        c.version.toLowerCase().includes(q);
      return statusOk && catOk && textOk;
    });

    if (countEl) {
      countEl.textContent = `Showing ${rows.length} of ${CAPABILITIES.length}`;
    }

    if (rows.length === 0) {
      listEl.innerHTML = `<div style="padding:1rem;color:var(--text-muted);font-size:0.9rem;">No matching capabilities found.</div>`;
      return;
    }

    if (!rows.some((r) => r.id === selectedId)) {
      renderInspector(rows[0]);
    }

    listEl.innerHTML = rows
      .map(
        (c) => `
        <button class="atlas-row" type="button" data-cap-id="${c.id}" aria-selected="${c.id === selectedId}">
          <div class="atlas-row-top">
            <strong>${c.name}</strong>
            <span class="${c.status === "public" ? "badge-pub" : "badge-cand"}">${c.status === "public" ? c.version : "CANDIDATE"}</span>
          </div>
          <div class="atlas-row-sub">
            <code>${c.modules.split(",")[0]}</code>
          </div>
        </button>`
      )
      .join("");

    listEl.querySelectorAll("[data-cap-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        renderInspector(byId[btn.dataset.capId]);
        renderList();
      });
    });
  }

  statusBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeStatus = btn.dataset.atlasFilter;
      statusBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      renderList();
    });
  });

  catBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeCat = btn.dataset.capCat;
      catBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      renderList();
    });
  });

  if (searchIn) {
    searchIn.addEventListener("input", () => {
      query = searchIn.value;
      renderList();
    });
  }

  renderInspector(CAPABILITIES[0]);
  renderList();
}
