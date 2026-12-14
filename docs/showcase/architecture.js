import { ARCH_NODES, REL_TYPES } from "./data.js";

export function initArchitectureUniverse() {
  const svg = document.getElementById("universe-svg");
  const mobileBar = document.getElementById("mobile-node-select");
  const legendEl = document.getElementById("rel-legend");
  const inspCode = document.getElementById("insp-code");
  const inspTitle = document.getElementById("insp-title");
  const inspResp = document.getElementById("insp-resp");
  const inspFile = document.getElementById("insp-file");
  const inspStages = document.getElementById("insp-stages");
  const inspFlows = document.getElementById("insp-flows");

  if (!svg || !inspTitle) return;

  const nodeById = Object.fromEntries(ARCH_NODES.map((n) => [n.id, n]));
  const edges = [];
  ARCH_NODES.forEach((n) => {
    n.outgoing.forEach((o) => {
      edges.push({ from: n.id, to: o.to, type: o.type, label: o.label });
    });
  });

  // Render legend
  if (legendEl) {
    legendEl.innerHTML = Object.entries(REL_TYPES)
      .map(
        ([, val]) =>
          `<span class="legend-item"><span class="legend-swatch" style="background:${val.color}"></span>${val.label}</span>`
      )
      .join("");
  }

  // Render SVG edges + nodes
  const ns = "http://www.w3.org/2000/svg";
  const edgeLayer = document.createElementNS(ns, "g");
  const nodeLayer = document.createElementNS(ns, "g");

  const edgeEls = edges.map((e) => {
    const a = nodeById[e.from];
    const b = nodeById[e.to];
    const line = document.createElementNS(ns, "line");
    line.setAttribute("x1", String(a.x));
    line.setAttribute("y1", String(a.y));
    line.setAttribute("x2", String(b.x));
    line.setAttribute("y2", String(b.y));
    line.setAttribute("stroke", REL_TYPES[e.type]?.color || "#a1a1aa");
    line.setAttribute("stroke-width", "1.6");
    line.setAttribute("class", "arch-edge");
    line.dataset.from = e.from;
    line.dataset.to = e.to;
    edgeLayer.appendChild(line);
    return line;
  });

  const nodeEls = {};
  ARCH_NODES.forEach((n) => {
    const g = document.createElementNS(ns, "g");
    g.setAttribute("class", "arch-node-group");
    g.setAttribute("tabindex", "0");
    g.setAttribute("role", "button");
    g.setAttribute("aria-label", `${n.name} (${n.file})`);
    g.dataset.nodeId = n.id;

    const rect = document.createElementNS(ns, "rect");
    rect.setAttribute("x", String(n.x - 66));
    rect.setAttribute("y", String(n.y - 24));
    rect.setAttribute("width", "132");
    rect.setAttribute("height", "48");
    rect.setAttribute("rx", "8");
    rect.setAttribute("fill", "#111114");
    rect.setAttribute("stroke", "#3f3f46");
    rect.setAttribute("stroke-width", "1.2");

    const code = document.createElementNS(ns, "text");
    code.setAttribute("x", String(n.x));
    code.setAttribute("y", String(n.y - 5));
    code.setAttribute("text-anchor", "middle");
    code.setAttribute("fill", "#fdba74");
    code.setAttribute("font-family", "ui-monospace, monospace");
    code.setAttribute("font-size", "10");
    code.setAttribute("font-weight", "700");
    code.textContent = n.code;

    const label = document.createElementNS(ns, "text");
    label.setAttribute("x", String(n.x));
    label.setAttribute("y", String(n.y + 12));
    label.setAttribute("text-anchor", "middle");
    label.setAttribute("fill", "#fafafa");
    label.setAttribute("font-family", "-apple-system, sans-serif");
    label.setAttribute("font-size", "11");
    label.setAttribute("font-weight", "600");
    label.textContent = n.name.split(" ")[0] + " " + (n.name.split(" ")[1] || "");

    g.appendChild(rect);
    g.appendChild(code);
    g.appendChild(label);
    g.addEventListener("click", () => selectNode(n.id));
    g.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectNode(n.id);
      }
    });
    nodeLayer.appendChild(g);
    nodeEls[n.id] = g;
  });

  svg.appendChild(edgeLayer);
  svg.appendChild(nodeLayer);

  if (mobileBar) {
    mobileBar.innerHTML = ARCH_NODES.map(
      (n) =>
        `<button class="pill-btn" type="button" data-mobile-node="${n.id}" aria-pressed="false">${n.code}</button>`
    ).join("");
    mobileBar.querySelectorAll("[data-mobile-node]").forEach((btn) => {
      btn.addEventListener("click", () => selectNode(btn.dataset.mobileNode));
    });
  }

  function selectNode(id) {
    const node = nodeById[id];
    if (!node) return;

    Object.entries(nodeEls).forEach(([nid, el]) => {
      el.classList.toggle("is-selected", nid === id);
    });
    if (mobileBar) {
      mobileBar.querySelectorAll("[data-mobile-node]").forEach((b) => {
        b.setAttribute("aria-pressed", String(b.dataset.mobileNode === id));
      });
    }

    edgeEls.forEach((line) => {
      const connected = line.dataset.from === id || line.dataset.to === id;
      line.classList.toggle("is-lit", connected);
      line.classList.toggle("is-dimmed", !connected);
    });

    if (inspCode) inspCode.textContent = node.code;
    inspTitle.textContent = node.name;
    if (inspResp) inspResp.textContent = node.responsibility;
    if (inspFile) inspFile.textContent = node.file;
    if (inspStages) {
      inspStages.textContent = node.stages.map((s) => `Stage ${String(s).padStart(2, "0")}`).join(" · ");
    }
    if (inspFlows) {
      const out = node.outgoing.map((o) => `-> ${nodeById[o.to]?.name} (${o.label})`);
      const inc = edges
        .filter((e) => e.to === id)
        .map((e) => `<- ${nodeById[e.from]?.name} (${e.label})`);
      inspFlows.innerHTML = [...inc, ...out].map((line) => `<li>${line}</li>`).join("");
    }
  }

  selectNode("kernel");
  return { selectNode };
}
