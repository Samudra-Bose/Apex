// The APEX Mathematics Lab: 3 verified V1-V18 algorithms + 1 clearly labelled educational sandbox.

export function initMathematicsLab() {
  initShrinkageLab();
  initUcbLab();
  initParetoLab();
  initBayesEntropySandbox();
}

function initShrinkageLab() {
  const nIn = document.getElementById("eb-n");
  const pIn = document.getElementById("eb-pred");
  const rIn = document.getElementById("eb-res");
  const resetBtn = document.getElementById("eb-reset");
  const outEl = document.getElementById("eb-out");
  const svg = document.getElementById("eb-svg");
  if (!nIn || !svg) return;

  function update() {
    const n = Number(nIn.value);
    const pred = Number(pIn.value);
    const res = Number(rIn.value);
    const w = n / (n + 4.0);
    const recal = Math.max(0.0, Math.min(1.0, pred - w * res));

    document.getElementById("eb-n-val").textContent = String(n);
    document.getElementById("eb-pred-val").textContent = pred.toFixed(2);
    document.getElementById("eb-res-val").textContent = res.toFixed(2);

    outEl.textContent = `shrink_w = ${w.toFixed(4)} | recal_pred = ${recal.toFixed(4)} (raw=${pred.toFixed(2)})`;

    const pts = [];
    for (let k = 0; k <= 30; k++) {
      const x = 40 + (k / 30) * 340;
      const y = 150 - (k / (k + 4)) * 120;
      pts.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
    const cx = 40 + (n / 30) * 340;
    const cy = 150 - w * 120;

    svg.innerHTML = `
      <line x1="40" y1="150" x2="380" y2="150" stroke="#3f3f46" />
      <line x1="40" y1="20" x2="40" y2="150" stroke="#3f3f46" />
      <polyline points="${pts.join(" ")}" fill="none" stroke="#ff6b35" stroke-width="2.5" />
      <line x1="${cx.toFixed(1)}" y1="150" x2="${cx.toFixed(1)}" y2="${cy.toFixed(1)}" stroke="#f59e0b" stroke-dasharray="4 3" />
      <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="5" fill="#22c55e" />
      <text x="12" y="34" fill="#a1a1aa" font-family="ui-monospace" font-size="10">1.0</text>
      <text x="12" y="152" fill="#a1a1aa" font-family="ui-monospace" font-size="10">0.0</text>
      <text x="42" y="168" fill="#a1a1aa" font-family="ui-monospace" font-size="10">n=0</text>
      <text x="348" y="168" fill="#a1a1aa" font-family="ui-monospace" font-size="10">n=30</text>
    `;
  }

  [nIn, pIn, rIn].forEach((el) => el.addEventListener("input", update));
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      nIn.value = "4";
      pIn.value = "0.85";
      rIn.value = "0.25";
      update();
    });
  }
  update();
}

function initUcbLab() {
  const totIn = document.getElementById("ucb-N");
  const n1In = document.getElementById("ucb-n1");
  const m1In = document.getElementById("ucb-m1");
  const outEl = document.getElementById("ucb-out");
  const svg = document.getElementById("ucb-svg");
  if (!totIn || !svg) return;

  function update() {
    const totalN = Math.max(Number(totIn.value), 2);
    const n1 = Math.max(1, Number(n1In.value));
    const m1 = Number(m1In.value);

    const arms = [
      { name: "Method A (custom)", mean: m1, n: n1, color: "#ff6b35" },
      { name: "Method B (proven)", mean: 0.78, n: 18, color: "#22c55e" },
      { name: "Method C (untested)", mean: 0.65, n: 2, color: "#f59e0b" }
    ].map((a) => {
      const bonus = Math.sqrt((2.0 * Math.log(totalN)) / a.n);
      return { ...a, bonus, ucb: a.mean + bonus };
    });

    const winner = arms.reduce((best, cur) => (cur.ucb > best.ucb ? cur : best), arms[0]);
    document.getElementById("ucb-N-val").textContent = String(totalN);
    document.getElementById("ucb-n1-val").textContent = String(n1);
    document.getElementById("ucb-m1-val").textContent = m1.toFixed(2);
    outEl.textContent = `Selected: ${winner.name} (UCB1 = ${winner.ucb.toFixed(4)})`;

    svg.innerHTML = arms
      .map((a, idx) => {
        const y = 26 + idx * 48;
        const meanW = Math.min(240, a.mean * 180);
        const bonusW = Math.min(260 - meanW, a.bonus * 90);
        return `
          <text x="10" y="${y}" fill="#e4e4e7" font-family="ui-monospace" font-size="10.5">${a.name}</text>
          <rect x="10" y="${y + 7}" width="${meanW.toFixed(1)}" height="12" rx="3" fill="${a.color}" />
          <rect x="${(10 + meanW).toFixed(1)}" y="${y + 7}" width="${Math.max(2, bonusW).toFixed(1)}" height="12" rx="3" fill="${a.color}" fill-opacity="0.35" />
          <text x="285" y="${y + 17}" fill="#fafafa" font-family="ui-monospace" font-size="10.5">${a.ucb.toFixed(3)}</text>
        `;
      })
      .join("");
  }

  [totIn, n1In, m1In].forEach((el) => el.addEventListener("input", update));
  update();
}

function initParetoLab() {
  const qIn = document.getElementById("par-q");
  const cIn = document.getElementById("par-c");
  const rIn = document.getElementById("par-r");
  const outEl = document.getElementById("par-out");
  const svg = document.getElementById("par-svg");
  if (!qIn || !svg) return;

  function update() {
    const qA = Number(qIn.value);
    const cA = Number(cIn.value);
    const rA = Number(rIn.value);
    document.getElementById("par-q-val").textContent = qA.toFixed(2);
    document.getElementById("par-c-val").textContent = cA.toFixed(2);
    document.getElementById("par-r-val").textContent = rA.toFixed(2);

    const alts = [
      { id: "Alt A (editable)", quality: qA, cost: cA, regret: rA },
      { id: "Alt B (balanced)", quality: 0.76, cost: 0.35, regret: 0.18 },
      { id: "Alt C (fast)", quality: 0.55, cost: 0.15, regret: 0.34 },
      { id: "Alt D (thorough)", quality: 0.92, cost: 0.78, regret: 0.22 }
    ];

    const paretoIds = alts
      .filter(
        (a) =>
          !alts.some(
            (b) =>
              b.id !== a.id &&
              b.quality >= a.quality &&
              b.cost <= a.cost &&
              (b.quality > a.quality || b.cost < a.cost)
          )
      )
      .map((a) => a.id);

    const minimax = alts.reduce((best, cur) => (cur.regret < best.regret ? cur : best), alts[0]);
    outEl.textContent = `Pareto frontier: ${paretoIds.join(", ")} | Minimax Regret choice: ${minimax.id}`;

    svg.innerHTML = `
      <line x1="40" y1="150" x2="375" y2="150" stroke="#3f3f46" />
      <line x1="40" y1="20" x2="40" y2="150" stroke="#3f3f46" />
      <text x="170" y="170" fill="#a1a1aa" font-family="ui-monospace" font-size="10">Cost (lower better) -></text>
      <text x="8" y="25" fill="#a1a1aa" font-family="ui-monospace" font-size="10">Quality</text>
      ${alts
        .map((a) => {
          const cx = 40 + a.cost * 320;
          const cy = 150 - a.quality * 120;
          const onPareto = paretoIds.includes(a.id);
          return `
            <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${onPareto ? 6 : 4.5}" fill="${onPareto ? "#22c55e" : "#71717a"}" stroke="${a.id === minimax.id ? "#ff6b35" : "none"}" stroke-width="2" />
            <text x="${(cx + 8).toFixed(1)}" y="${(cy + 3).toFixed(1)}" fill="${onPareto ? "#fafafa" : "#71717a"}" font-family="ui-monospace" font-size="9.5">${a.id.split(" ")[1]}</text>
          `;
        })
        .join("")}
    `;
  }

  [qIn, cIn, rIn].forEach((el) => el.addEventListener("input", update));
  update();
}

function initBayesEntropySandbox() {
  const priorIn = document.getElementById("by-prior");
  const likIn = document.getElementById("by-lik");
  const fpIn = document.getElementById("by-fp");
  const outEl = document.getElementById("by-out");
  const svg = document.getElementById("by-svg");
  if (!priorIn || !svg) return;

  function entropy(p) {
    if (p <= 0 || p >= 1) return 0;
    return -(p * Math.log2(p) + (1 - p) * Math.log2(1 - p));
  }

  function update() {
    const pH = Number(priorIn.value);
    const pEH = Number(likIn.value);
    const pEnH = Number(fpIn.value);
    const pE = pEH * pH + pEnH * (1 - pH);
    const post = pE > 0 ? (pEH * pH) / pE : 0;
    const hPrior = entropy(pH);
    const hPost = entropy(post);

    document.getElementById("by-prior-val").textContent = pH.toFixed(2);
    document.getElementById("by-lik-val").textContent = pEH.toFixed(2);
    document.getElementById("by-fp-val").textContent = pEnH.toFixed(2);

    outEl.textContent = `Posterior P(H|E) = ${post.toFixed(4)} | Prior H(X) = ${hPrior.toFixed(3)} bits -> Posterior H(X) = ${hPost.toFixed(3)} bits`;

    const pw = (pH * 250).toFixed(1);
    const qw = (post * 250).toFixed(1);
    svg.innerHTML = `
      <text x="12" y="34" fill="#a1a1aa" font-family="ui-monospace" font-size="10.5">Prior P(H)</text>
      <rect x="115" y="22" width="250" height="14" rx="4" fill="#27272a" />
      <rect x="115" y="22" width="${pw}" height="14" rx="4" fill="#f59e0b" />
      <text x="12" y="76" fill="#fafafa" font-family="ui-monospace" font-size="10.5">Posterior P(H|E)</text>
      <rect x="115" y="64" width="250" height="14" rx="4" fill="#27272a" />
      <rect x="115" y="64" width="${qw}" height="14" rx="4" fill="#ff6b35" />
      <text x="12" y="118" fill="#a1a1aa" font-family="ui-monospace" font-size="10.5">Entropy H(X)</text>
      <rect x="115" y="106" width="250" height="14" rx="4" fill="#27272a" />
      <rect x="115" y="106" width="${(hPost * 250).toFixed(1)}" height="14" rx="4" fill="#38bdf8" />
    `;
  }

  [priorIn, likIn, fpIn].forEach((el) => el.addEventListener("input", update));
  update();
}
