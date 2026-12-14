import { initArchitectureUniverse } from "./architecture.js";
import { initLifecycleCircuit } from "./lifecycle.js";
import { initMathematicsLab } from "./mathlab.js";
import { initEvidenceExplorer } from "./evidence.js";
import { initCapabilityAtlas } from "./capabilities.js";

(() => {
  "use strict";

  // Mobile nav
  const navToggle = document.getElementById("nav-toggle");
  const navLinks = document.getElementById("nav-links");
  if (navToggle && navLinks) {
    navToggle.addEventListener("click", () => {
      const open = navLinks.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Initialize Computational Atlas subsystems
  const arch = initArchitectureUniverse();
  initLifecycleCircuit((nodeId) => {
    if (arch && nodeId) arch.selectNode(nodeId);
  });
  initMathematicsLab();
  initEvidenceExplorer();
  initCapabilityAtlas();

  // Scrollspy for sticky header
  const sections = document.querySelectorAll("main section[id]");
  const anchors = document.querySelectorAll(".nav-links a[href^='#']");
  if ("IntersectionObserver" in window) {
    const obs = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const id = entry.target.getAttribute("id");
            anchors.forEach((a) => {
              a.classList.toggle("is-current", a.getAttribute("href") === `#${id}`);
            });
          }
        });
      },
      { rootMargin: "-35% 0px -55% 0px" }
    );
    sections.forEach((s) => obs.observe(s));
  }
})();
