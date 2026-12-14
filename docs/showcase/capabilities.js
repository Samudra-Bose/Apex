import { CAPABILITIES } from "./data.js";

export function initCapabilityAtlas() {
  const tbody = document.getElementById("cap-atlas-body");
  const searchIn = document.getElementById("cap-search");
  const filterBtns = document.querySelectorAll("[data-atlas-filter]");
  if (!tbody) return;

  let activeStatus = "all";
  let query = "";

  function render() {
    const q = query.trim().toLowerCase();
    const rows = CAPABILITIES.filter((c) => {
      const statusOk = activeStatus === "all" || c.status === activeStatus;
      const textOk =
        !q ||
        c.name.toLowerCase().includes(q) ||
        c.summary.toLowerCase().includes(q) ||
        c.modules.toLowerCase().includes(q) ||
        c.version.toLowerCase().includes(q);
      return statusOk && textOk;
    });

    if (rows.length === 0) {
      tbody.innerHTML = `<tr><td colspan="5" style="color:var(--text-muted);">No matching capabilities found.</td></tr>`;
      return;
    }

    tbody.innerHTML = rows
      .map(
        (c) => `
        <tr>
          <td><strong>${c.name}</strong><br /><code style="font-size:0.75rem;color:var(--text-muted);">${c.modules}</code></td>
          <td><code>${c.version}</code></td>
          <td>${c.status === "public" ? '<span class="badge-pub">PUBLIC · VERIFIED</span>' : '<span class="badge-cand">CANDIDATE ONLY</span>'}</td>
          <td>${c.summary}</td>
          <td style="color:var(--text-secondary);font-size:0.84rem;">${c.limit}</td>
        </tr>`
      )
      .join("");
  }

  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      activeStatus = btn.dataset.atlasFilter;
      filterBtns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
      render();
    });
  });

  if (searchIn) {
    searchIn.addEventListener("input", () => {
      query = searchIn.value;
      render();
    });
  }

  render();
}
