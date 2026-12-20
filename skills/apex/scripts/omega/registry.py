"""Unified Capability Registry for APEX INFINITY Ω."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .contracts import RECURSIVE_ORCHESTRATORS, CapabilityEntry

OMEGA_DIR = Path(__file__).resolve().parent
SKILL_ROOT = OMEGA_DIR.parent.parent
SKILL_GRAPH_PATH = OMEGA_DIR / "skill_graph.json"

UNIFIED_SPECIALISTS: List[CapabilityEntry] = [
    CapabilityEntry(
        capability_id="repo-architect",
        category="specialist",
        description="Read-only repository architect (boundaries, DAGs, system contracts); consolidates asos-architect.",
        triggers=["architecture", "boundary", "schema", "contract", "design"],
        required_permissions="read_only",
        execution_mode="host_model",
        verification_method="contract_check",
        provenance="apex_native",
    ),
    CapabilityEntry(
        capability_id="research-specialist",
        category="specialist",
        description="Read-only documentation & codebase researcher; consolidates asos-researcher.",
        triggers=["research", "docs", "api", "context7", "explore"],
        required_permissions="read_only",
        execution_mode="host_model",
        verification_method="citation_check",
        provenance="apex_native",
    ),
    CapabilityEntry(
        capability_id="quality-verifier",
        category="specialist",
        description="Independent adversarial quality/security/test verifier (E0-E4); consolidates asos-reviewer.",
        triggers=["review", "audit", "security", "verify", "release"],
        required_permissions="read_only",
        execution_mode="host_model",
        verification_method="independent_verification",
        provenance="apex_native",
    ),
    CapabilityEntry(
        capability_id="asos-frontend",
        category="specialist",
        description="Frontend & UI/UX specialist (React, TypeScript, Tailwind, accessibility).",
        triggers=["frontend", "react", "tailwind", "ui", "ux", "shadcn"],
        required_permissions="workspace_write",
        execution_mode="host_model",
        verification_method="build_and_browser_qa",
        provenance="asos_local_specialist",
    ),
    CapabilityEntry(
        capability_id="asos-creative",
        category="specialist",
        description="Creative web, GSAP, ScrollTrigger, Lenis, Three.js / R3F motion specialist.",
        triggers=["gsap", "threejs", "r3f", "webgl", "shader", "awwwards"],
        required_permissions="workspace_write",
        execution_mode="host_model",
        verification_method="browser_render_qa",
        provenance="asos_local_specialist",
    ),
    CapabilityEntry(
        capability_id="asos-backend",
        category="specialist",
        description="Backend, API, auth & database implementation specialist.",
        triggers=["api", "backend", "auth", "database", "migration", "sqlite"],
        required_permissions="workspace_write",
        execution_mode="host_model",
        verification_method="integration_tests",
        provenance="asos_local_specialist",
    ),
    CapabilityEntry(
        capability_id="asos-aiml",
        category="specialist",
        description="AI & ML engineering specialist (Python, NumPy, Pandas, evaluation pipelines).",
        triggers=["ml", "ai", "python", "numpy", "pandas", "pipeline"],
        required_permissions="workspace_write",
        execution_mode="host_model",
        verification_method="reproducible_eval",
        provenance="asos_local_specialist",
    ),
    CapabilityEntry(
        capability_id="asos-qa-debugger",
        category="specialist",
        description="Testing, root-cause debugging & browser E2E QA specialist.",
        triggers=["bug", "debug", "e2e", "playwright", "regression", "qa"],
        required_permissions="workspace_read_and_test",
        execution_mode="host_model",
        verification_method="reproduction_proof",
        provenance="asos_local_specialist",
    ),
]

CORE_ADAPTERS: List[CapabilityEntry] = [
    CapabilityEntry(
        capability_id="omega-env-probe",
        category="adapter",
        description="Read-only bounded OS, git, lockfile, binary, and stack sensor.",
        triggers=["env", "probe", "stack", "lockfile"],
        required_permissions="read_only",
        execution_mode="deterministic",
        verification_method="schema_check",
        provenance="apex_omega_adapter",
    ),
    CapabilityEntry(
        capability_id="omega-stack-verify",
        category="adapter",
        description="Deterministic stack-aware verification runner with failure_kind diagnosis.",
        triggers=["verify", "test", "lint", "typecheck", "build"],
        required_permissions="validation",
        execution_mode="deterministic",
        verification_method="exit_code_and_output",
        provenance="apex_omega_adapter",
    ),
    CapabilityEntry(
        capability_id="omega-ralph-t4",
        category="adapter",
        description="Explicitly invoked bounded T4 PRD.md/progress.txt backpressure loop adapter.",
        triggers=["t4", "ralph", "long-horizon", "prd"],
        required_permissions="workspace_write",
        execution_mode="hybrid",
        verification_method="backpressure_gate",
        provenance="apex_omega_adapter",
    ),
]

# Duplicate role aliases mapped to authoritative consolidated specialists
SPECIALIST_ALIASES: Dict[str, str] = {
    "asos-architect": "repo-architect",
    "asos-researcher": "research-specialist",
    "asos-reviewer": "quality-verifier",
}


class CapabilityRegistry:
    """Authoritative registry combining skills, skill-graph clusters, specialists, adapters, and MCPs."""

    def __init__(
        self,
        skill_graph_path: Path = SKILL_GRAPH_PATH,
        agent_search_dirs: Optional[List[Path]] = None,
    ) -> None:
        self._entries: Dict[str, CapabilityEntry] = {}
        self.skill_graph: Dict[str, Any] = {}
        self.agent_search_dirs = agent_search_dirs or [
            SKILL_ROOT / "agents",
            Path.home() / ".gemini" / "config" / "agents",
        ]
        if skill_graph_path.is_file():
            self.skill_graph = json.loads(skill_graph_path.read_text(encoding="utf-8"))
        for entry in UNIFIED_SPECIALISTS + CORE_ADAPTERS:
            self.register(entry)
        self._load_cluster_skills()

    def _load_cluster_skills(self) -> None:
        for cluster_name, cluster in self.skill_graph.get("clusters", {}).items():
            waves = cluster.get("waves", {})
            for wave_skills in waves.values():
                for skill_name in wave_skills:
                    if skill_name in RECURSIVE_ORCHESTRATORS:
                        continue
                    if skill_name not in self._entries:
                        self.register(
                            CapabilityEntry(
                                capability_id=skill_name,
                                category="skill",
                                description=f"Curated cluster skill ({cluster_name})",
                                triggers=list(cluster.get("trigger_keywords", []))[:6],
                                required_permissions="read_only",
                                execution_mode="host_model",
                                verification_method="skill_read_before_apply",
                                provenance="skill_graph_cluster",
                            )
                        )

    def register(self, entry: CapabilityEntry) -> None:
        if entry.capability_id in RECURSIVE_ORCHESTRATORS:
            raise ValueError(f"Refusing recursive orchestrator capability: {entry.capability_id}")
        self._entries[entry.capability_id] = entry

    def get(self, capability_id: str) -> Optional[CapabilityEntry]:
        canonical = SPECIALIST_ALIASES.get(capability_id, capability_id)
        return self._entries.get(canonical)

    def resolve_specialist_definition(self, specialist_id: str) -> Dict[str, Any]:
        canonical = SPECIALIST_ALIASES.get(specialist_id, specialist_id)
        entry = self.get(canonical)
        if entry is None or entry.category != "specialist":
            return {"found": False, "specialist_id": specialist_id, "error": "unknown_specialist"}
        for d in self.agent_search_dirs:
            cand = d / f"{canonical}.md"
            if cand.is_file():
                return {
                    "found": True,
                    "specialist_id": canonical,
                    "alias_from": specialist_id if specialist_id != canonical else None,
                    "definition_path": str(cand),
                    "entry": entry.to_dict(),
                    "fallback": False,
                }
        return {
            "found": True,
            "specialist_id": canonical,
            "alias_from": specialist_id if specialist_id != canonical else None,
            "definition_path": None,
            "entry": entry.to_dict(),
            "fallback": True,
            "fallback_reason": "host_specialist_definition_unavailable_using_inline_contract",
        }

    def list_by_category(self, category: Optional[str] = None) -> List[CapabilityEntry]:
        if category is None:
            return list(self._entries.values())
        return [e for e in self._entries.values() if e.category == category]

    def match_clusters(self, query: str) -> List[Dict[str, Any]]:
        q_low = query.lower()
        matched: List[Dict[str, Any]] = []
        for name, cluster in self.skill_graph.get("clusters", {}).items():
            kws = cluster.get("trigger_keywords", [])
            hits = [k for k in kws if k.lower() in q_low]
            if hits:
                matched.append(
                    {
                        "cluster": name,
                        "intent": cluster.get("intent", ""),
                        "default_tier": cluster.get("default_tier", "T2"),
                        "hits": hits,
                        "waves": cluster.get("waves", {}),
                        "recommended_agents": [
                            SPECIALIST_ALIASES.get(a, a) for a in cluster.get("recommended_agents", [])
                        ],
                        "recommended_mcps": cluster.get("recommended_mcps", []),
                    }
                )
        matched.sort(key=lambda item: len(item["hits"]), reverse=True)
        return matched
