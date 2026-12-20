"""Skill routing, sensing, empirical outcome weighting, and V10 compiler/monitor handlers."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Set

_SCRIPTS_DIR = str(Path(__file__).resolve().parent.parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from apex_common import (
    closing_ro,
    finite_float as _finite_float,
    has_secret_text as _has_secret_text,
    is_sensitive_workspace_cwd,
    loads_strict_json as _loads_strict,
    strict_bool as _strict_bool,
    validate_safe_store_path,
)

from kernel.common_ops import (
    ALGORITHM_PORTFOLIO,
    SKILL_ROOT,
    _emit,
)

_RECURSIVE_ORCHESTRATORS = frozenset({"apex", "apex-infinity", "asos", "global-tooling-orchestrator"})
_SKILL_WAVE1 = frozenset({
    "feature-planning", "architecture-review", "scene-direction", "ui-ux-pro-max",
    "design-system", "creative-ui", "brand", "taste-design", "design",
    "tailwind-design-system", "firecrawl-search", "firecrawl-map",
    "firecrawl-developer-index", "firecrawl-research-index",
})
_SKILL_WAVE3 = frozenset({
    "playwright-qa", "webapp-testing", "playwright", "accessibility-audit",
    "animation-performance", "fixing-motion-performance", "web-design-guidelines",
    "code-review", "coderabbit-review", "pr-release-review", "verify-and-stop",
    "review-animations", "emil-design-eng",
})
_DESIGN_SUPPRESS_ON_BUGFIX_AUDIT = frozenset({
    "ui-ux-pro-max", "creative-ui", "design-ui", "frontend-design",
    "taste-design", "taste-default", "taste-skill", "banner-design",
})
_SKILL_OVERLAPS = (
    ("ui_design", 2, ("ui-ux-pro-max", "creative-ui", "design-ui", "frontend-design", "taste-design", "taste-default", "taste-skill")),
    ("ui_components", 2, ("ui-implementation", "ui-styling", "shadcn-ui", "shadcn")),
    ("browser_qa", 1, ("playwright-qa", "webapp-testing", "playwright")),
    ("code_review", 1, ("pr-release-review", "code-review", "coderabbit-review", "autofix")),
    ("firecrawl_web", 2, ("firecrawl", "firecrawl-search", "firecrawl-scrape", "firecrawl-developer-index", "firecrawl-research-index", "firecrawl-parse", "firecrawl-crawl", "firecrawl-map", "firecrawl-agent", "firecrawl-interact", "firecrawl-download", "firecrawl-monitor", "firecrawl-alexandria")),
)
_SKILL_AFFINITY_MAP = {
    "ui-ux-pro-max": ("ui", "ux", "frontend", "dashboard", "website", "landing", "design", "app"),
    "creative-ui": ("creative", "awwwards", "hero", "landing", "portfolio", "frontend", "website"),
    "design-ui": ("ui", "ux", "dashboard", "component", "shadcn", "magic ui", "aceternity"),
    "frontend-design": ("frontend", "aesthetic", "typography", "visual", "landing", "ui"),
    "design-system": ("design system", "tokens", "typography", "spacing", "scale", "brand"),
    "tailwind-design-system": ("tailwind", "design system", "tokens", "component library", "css"),
    "ui-implementation": ("ui", "component", "react", "frontend", "dashboard", "layout", "form"),
    "ui-styling": ("tailwind", "css", "styling", "theme", "dark", "shadcn", "modal"),
    "shadcn-ui": ("shadcn", "radix", "react", "component", "dialog", "table", "form"),
    "vercel-composition-patterns": ("composition", "compound component", "render props", "react 19", "provider"),
    "responsive-design": ("responsive", "mobile", "breakpoint", "viewport", "grid", "container query"),
    "interaction-design": ("microinteraction", "feedback", "transition", "loading", "hover", "focus"),
    "emil-design-eng": ("polish", "popover", "tooltip", "press", "drag", "clip-path", "emil"),
    "architecture-review": ("architecture", "monorepo", "boundary", "circular", "contract", "security"),
    "feature-planning": ("plan", "feature", "roadmap", "slice", "spec", "milestone", "greenfield"),
    "surgical-patch": ("bug", "fix", "error", "crash", "failing", "regression", "broken", "debug"),
    "threejs-react-three-fiber": ("3d", "r3f", "react three fiber", "three", "threejs", "webgl", "webgpu", "canvas", "scene"),
    "threejs-fundamentals": ("3d", "three", "threejs", "webgl", "webgpu", "camera", "scene"),
    "threejs-lighting": ("3d", "three", "lighting", "shadow", "hdri", "ibl"),
    "threejs-materials": ("3d", "three", "material", "pbr", "shader", "toon"),
    "threejs-animation": ("3d", "three", "gltf", "bone", "skeletal", "morph"),
    "threejs-interaction": ("3d", "three", "raycast", "orbitcontrols", "drag", "pick"),
    "threejs-postprocessing": ("3d", "three", "bloom", "postprocessing", "dof", "composer"),
    "threejs-performance": ("3d", "three", "instancing", "draw calls", "lod", "fps"),
    "scene-direction": ("3d", "webgl", "threejs", "r3f", "react three fiber", "scene", "interactive", "immersive", "landing"),
    "gsap-core": ("gsap", "tween", "easing", "matchmedia", "animation"),
    "gsap-react": ("react", "nextjs", "gsap", "scrolltrigger", "animation", "motion", "usegsap"),
    "gsap-scrolltrigger": ("gsap", "scrolltrigger", "parallax", "pin", "scrub", "scroll"),
    "gsap-timeline": ("gsap", "timeline", "sequence", "stagger"),
    "gsap-performance": ("gsap", "performance", "60fps", "jank", "will-change"),
    "awwwards-animations": ("awwwards", "gsap", "scroll", "parallax", "motion", "kinetic", "framer"),
    "animate": ("animate", "animation", "transition", "motion", "microinteraction"),
    "choreograph": ("stagger", "choreograph", "sequence", "animatepresence", "hero entrance"),
    "gestures": ("drag", "swipe", "sheet", "drawer", "fling", "vaul", "pull to refresh"),
    "playwright-qa": ("e2e", "browser", "playwright", "qa", "test", "website", "dashboard", "frontend", "ui", "verify"),
    "webapp-testing": ("e2e", "browser", "playwright", "webapp", "screenshot", "verify"),
    "accessibility-audit": ("accessibility", "a11y", "wcag", "contrast", "keyboard", "aria", "frontend", "ui"),
    "fixing-motion-performance": ("animation", "jank", "stutter", "fps", "compositor", "layout thrashing"),
    "web-design-guidelines": ("review ui", "audit design", "best practices", "guidelines"),
    "code-review": ("review", "audit", "pr", "diff", "security", "quality"),
    "pr-release-review": ("pr", "pull request", "release", "merge", "pre-merge"),
    "verify-and-stop": ("verify", "check", "test", "proof", "fix", "complete", "bug"),
    "token-efficiency": ("large", "token", "efficient", "optimize", "logs"),
    "ralph-loop": ("ralph", "prd", "autonomous loop", "long-horizon", "progress.txt"),
    "firecrawl-search": ("web", "search", "scrape", "crawl", "docs", "documentation", "article"),
    "firecrawl-developer-index": ("library", "sdk", "api", "upgrade", "version", "migration", "docs"),
    "firecrawl-parse": ("pdf", "docx", "xlsx", "local file", "parse"),
}


def _sense_project_stack(cwd: str) -> List[str]:
    """Bounded read-only manifest sensing for stack-aware skill routing (never executes code)."""
    if not cwd.strip():
        return []
    cwd_path = Path(cwd)
    if cwd_path.is_symlink() or is_sensitive_workspace_cwd(cwd_path):
        raise ValueError("cwd_sensitive_or_symlink_forbidden")
    root = cwd_path.resolve()
    if not root.is_dir():
        return []
    sensed: Set[str] = set()
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore")[:32768])
            if isinstance(data, dict):
                deps: Set[str] = set()
                for sec in ("dependencies", "devDependencies", "peerDependencies"):
                    blk = data.get(sec)
                    if isinstance(blk, dict):
                        deps.update(str(k).lower() for k in blk.keys())
                dep_blob = " ".join(deps)
                if "react" in deps or "react-dom" in deps or "next" in deps:
                    sensed.add("react")
                if "next" in deps:
                    sensed.add("nextjs")
                if "vite" in deps:
                    sensed.add("vite")
                if "vue" in deps or "nuxt" in deps:
                    sensed.add("vue")
                if "svelte" in deps or "@sveltejs/kit" in deps:
                    sensed.add("svelte")
                if "tailwindcss" in deps or "@tailwindcss/vite" in deps:
                    sensed.add("tailwind")
                if "@radix-ui/" in dep_blob or "class-variance-authority" in deps:
                    sensed.add("shadcn")
                if "gsap" in deps or "@gsap/react" in deps:
                    sensed.update(("gsap", "animation"))
                if "framer-motion" in deps or "motion" in deps:
                    sensed.update(("motion", "animation"))
                if "lenis" in deps:
                    sensed.add("lenis")
                if "three" in deps or "@react-three/fiber" in deps or "@react-three/drei" in deps:
                    sensed.update(("3d", "threejs"))
                if "@react-three/fiber" in deps:
                    sensed.add("r3f")
                if "playwright" in deps or "@playwright/test" in deps:
                    sensed.update(("playwright", "e2e"))
                if "graphql" in deps or "@apollo/client" in deps:
                    sensed.add("graphql")
                if any(x in deps for x in ("express", "fastify", "hono", "@nestjs/core")):
                    sensed.update(("backend", "api"))
        except (OSError, ValueError):
            pass
    for py_manifest in ("pyproject.toml", "requirements.txt"):
        pm = root / py_manifest
        if pm.is_file():
            try:
                txt = pm.read_text(encoding="utf-8", errors="ignore")[:16384].lower()
                sensed.add("python")
                for cue, tag in (("fastapi", "backend"), ("django", "backend"), ("flask", "backend"), ("numpy", "ml"), ("pandas", "ml"), ("torch", "ml"), ("scikit-learn", "ml"), ("playwright", "playwright"), ("pytest", "test")):
                    if cue in txt:
                        sensed.add(tag)
            except OSError:
                pass
    if (root / "Cargo.toml").is_file():
        sensed.add("rust")
    if (root / "go.mod").is_file():
        sensed.add("golang")
    if (root / "Chart.yaml").is_file():
        sensed.add("kubernetes")
    return sorted(sensed)


def _detect_skill_intent(q_low: str, q_tokens: Set[str]) -> str:
    has_redesign = any(t in q_tokens for t in ("redesign", "restyle", "aesthetic", "creative", "landing", "portfolio", "awwwards")) or "from scratch" in q_low
    has_bug = any(t in q_tokens for t in ("bug", "fix", "error", "broken", "crash", "exception", "regression", "failing", "debug", "500", "404"))
    has_audit = any(t in q_tokens for t in ("audit", "review", "security", "vulnerability", "wcag", "accessibility", "refactor", "boundary", "release"))
    if has_bug and not has_redesign and "build" not in q_tokens:
        return "bugfix"
    if has_audit and not has_redesign and "build" not in q_tokens:
        return "audit"
    if any(t in q_tokens for t in ("3d", "webgl", "webgpu", "three", "threejs", "r3f", "shader")):
        return "build_3d"
    if any(t in q_tokens for t in ("ui", "frontend", "react", "tailwind", "dashboard", "component", "landing", "website", "css")):
        return "build_frontend"
    if any(t in q_tokens for t in ("backend", "api", "database", "postgres", "sqlite", "fastapi", "django", "migration", "endpoint")):
        return "build_backend"
    if any(t in q_tokens for t in ("web", "scrape", "crawl", "docs", "documentation", "pdf")):
        return "research"
    if any(t in q_tokens for t in ("plan", "roadmap", "architecture", "spec")):
        return "planning"
    return "general"


def _query_skill_outcomes(ml_db: str) -> Dict[str, Dict[str, Any]]:
    """Read-only empirical skill outcome lookup from learning_outcomes (never creates empty DB)."""
    if not ml_db.strip():
        return {}
    p = validate_safe_store_path(ml_db, label="ml_db", check_sensitive=True)
    if not p.is_file():
        return {}
    import sqlite3

    out: Dict[str, Dict[str, Any]] = {}
    try:
        with closing_ro(p) as conn:
            if conn is None:
                return {}
            has_t = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='learning_outcomes'").fetchone()
            if not has_t:
                return {}
            rows = conn.execute(
                """
                SELECT strategy, COUNT(*) AS n,
                       AVG(CASE WHEN verify_passed = 1 AND accepted = 1 THEN 1.0 ELSE 0.0 END) AS succ
                FROM learning_outcomes
                WHERE strategy LIKE 'skill:%' OR strategy LIKE 'skill_combo:%'
                GROUP BY strategy
                """
            ).fetchall()
            for r in rows:
                strat = str(r["strategy"])
                n = int(r["n"] or 0)
                succ = float(r["succ"] or 0.0)
                out[strat] = {"samples": n, "success_rate": round(succ, 4)}
    except sqlite3.Error:
        return {}
    return out


_SKILL_NAME_RE = re.compile(r"(?m)^name:\s*(.+)$")
_SKILL_DESC_RE = re.compile(r"(?ms)^description:\s*(?:>[-+]?\s*\n(.*?)(?=\n[a-zA-Z0-9_-]+:|\n---)|\s*([^\n]+))")
_SKILL_TOKEN_RE = re.compile(r"[a-z0-9_+.-]+")


def _scan_skills_dir(skills_dir: Path) -> List[Dict[str, Any]]:
    if not skills_dir.is_dir():
        return []
    by_name: Dict[str, Dict[str, Any]] = {}
    for sub in sorted(skills_dir.iterdir()):
        if not sub.is_dir() or sub.name.startswith("."):
            continue
        sm = sub / "SKILL.md"
        if not sm.is_file():
            continue
        try:
            raw_bytes = sm.stat().st_size
            head = sm.read_text(encoding="utf-8", errors="ignore")[:2048]
        except OSError:
            continue
        m_name = _SKILL_NAME_RE.search(head)
        name = m_name.group(1).strip().strip("\"'") if m_name else sub.name
        m_desc = _SKILL_DESC_RE.search(head)
        desc = " ".join(((m_desc.group(1) or m_desc.group(2) or "") if m_desc else "").split())
        item = {"name": name, "description": desc[:400], "path": str(sm), "bytes": raw_bytes, "_exact": sub.name == name}
        if name not in by_name or (item["_exact"] and not by_name[name]["_exact"]):
            by_name[name] = item
    return [{k: v for k, v in it.items() if k != "_exact"} for it in sorted(by_name.values(), key=lambda x: x["name"])]


def route_skills(
    query: str,
    stack: str = "",
    skills_dir: str = "",
    catalog_json: str = "",
    profile: str = "STANDARD",
    risk: str = "R1",
    max_skills: int = 0,
    token_budget: int = 0,
    force: bool = False,
    cwd: str = "",
    ml_db: str = "",
) -> Dict[str, Any]:
    """V10.1 Autonomous Multi-Skill Cognitive Router: project-sensed, intent-triaged, empirically weighted & wave-DAG enforced."""
    if profile == "NANO" and not force:
        return {
            "valid": True,
            "query": query[:200],
            "profile": profile,
            "selection_mode": "NANO_BYPASS",
            "fast_path_skipped": True,
            "selected_skills": [],
            "multi_skill": False,
            "waves": {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []},
            "execution_dag": [],
            "est_skill_tokens": 0,
            "skill_bytes": 0,
            "token_measurement": "estimate_chars_div_4",
            "progressive_disclosure": "NANO task answered directly without external skill loads",
        }

    if catalog_json.strip():
        catalog = _loads_strict(catalog_json, "skills catalog JSON")
        if not isinstance(catalog, list):
            raise ValueError("catalog must be a JSON array")
    else:
        if skills_dir.strip():
            sdir_raw = Path(skills_dir)
            if sdir_raw.is_symlink() or is_sensitive_workspace_cwd(sdir_raw):
                raise ValueError("skills_dir_sensitive_or_symlink_forbidden")
            sdir = sdir_raw.resolve()
        else:
            sdir = SKILL_ROOT.parent
        catalog = _scan_skills_dir(sdir)

    sensed_stack = _sense_project_stack(cwd)
    q_low = (query + " " + stack + " " + " ".join(sensed_stack)).lower()
    q_tokens = set(_SKILL_TOKEN_RE.findall(q_low))
    intent = _detect_skill_intent(query.lower(), set(_SKILL_TOKEN_RE.findall(query.lower())))
    emp_stats = _query_skill_outcomes(ml_db)

    default_caps = {"NANO": 1, "LITE": 2, "STANDARD": 4, "RESEARCH": 4, "DEEP": 6, "STRATEGIC": 6, "MISSION_CRITICAL": 6}
    default_tok = {"NANO": 1000, "LITE": 1800, "STANDARD": 4200, "RESEARCH": 6000, "DEEP": 8000, "STRATEGIC": 8000, "MISSION_CRITICAL": 12000}
    limit_n = max_skills if max_skills > 0 else default_caps.get(profile, 4)
    tok_cap = token_budget if token_budget > 0 else default_tok.get(profile, 4200)

    excluded_conflicts: List[Dict[str, str]] = []
    empirical_warnings: List[Dict[str, Any]] = []
    scored: List[Dict[str, Any]] = []
    catalog_by_name: Dict[str, Dict[str, Any]] = {}

    has_react = any(t in q_tokens for t in ("react", "nextjs", "next.js", "vite", "r3f", "shadcn"))
    has_vue_svelte = any(t in q_tokens for t in ("vue", "nuxt", "svelte", "sveltekit"))
    has_3d = any(t in q_tokens for t in ("3d", "webgl", "webgpu", "three", "threejs", "r3f", "shader", "mesh", "canvas"))
    has_motion = any(t in q_tokens for t in ("gsap", "animation", "motion", "tween", "scrolltrigger", "parallax", "awwwards", "animate", "kinetic"))
    has_slides = any(t in q_tokens for t in ("slide", "slides", "deck", "pitch", "presentation"))
    has_banner = any(t in q_tokens for t in ("banner", "poster", "thumbnail", "social"))
    has_web_search = any(t in q_tokens for t in ("web", "scrape", "crawl", "firecrawl", "url", "website", "pdf", "docx"))
    has_pr_thread = any(t in q_low for t in ("coderabbit", "review thread", "pr comment"))
    has_gsd = "gsd" in q_tokens

    for entry in catalog:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        desc = str(entry.get("description", "")).strip()
        if not name:
            continue
        catalog_by_name[name] = entry
        if name in _RECURSIVE_ORCHESTRATORS:
            excluded_conflicts.append({"skill": name, "reason": "recursive_orchestrator_blocked"})
            continue
        if name.startswith("gsd-") and not has_gsd:
            continue
        if name == "gsap-frameworks" and not has_vue_svelte:
            if has_motion or has_react:
                excluded_conflicts.append({"skill": name, "reason": "stack_mismatch_not_vue_or_svelte"})
            continue
        if (name.startswith("threejs-") or name == "scene-direction") and not has_3d:
            continue
        if (name.startswith("gsap-") or name == "awwwards-animations") and not has_motion:
            continue
        if name == "slides" and not has_slides:
            continue
        if name == "banner-design" and not has_banner:
            continue
        if name == "autofix" and not has_pr_thread:
            continue
        if name.startswith("firecrawl") and not has_web_search:
            continue
        if intent in ("bugfix", "audit") and name in _DESIGN_SUPPRESS_ON_BUGFIX_AUDIT:
            excluded_conflicts.append({"skill": name, "reason": f"suppressed_for_intent:{intent}"})
            continue

        d_tokens = set(_SKILL_TOKEN_RE.findall((name.replace("-", " ") + " " + desc).lower()))
        overlap = len((q_tokens & d_tokens) - {"the", "and", "for", "with", "use", "when", "this", "that", "from"})
        aff = _SKILL_AFFINITY_MAP.get(name, ())
        aff_hits = sum(1 for kw in aff if kw in q_tokens or kw in q_low)
        name_hit = 3 if name in q_low else 0
        raw_score = overlap + (3 * aff_hits) + name_hit
        if intent == "bugfix" and name in ("surgical-patch", "verify-and-stop"):
            raw_score += 4
        if intent == "audit" and name in ("code-review", "pr-release-review", "accessibility-audit", "architecture-review", "verify-and-stop"):
            raw_score += 4
        if raw_score <= 0:
            continue

        emp_row = emp_stats.get(f"skill:{name}")
        emp_status = "UNRATED"
        if emp_row and emp_row["samples"] >= 5:
            if emp_row["success_rate"] >= 0.85:
                raw_score += 3
                emp_status = "RELIABLE_WITHIN_SCOPE"
            elif emp_row["success_rate"] < 0.50:
                raw_score -= 4
                emp_status = "DEGRADED"
                empirical_warnings.append({"skill": name, "samples": emp_row["samples"], "success_rate": emp_row["success_rate"], "frontier_level": "DEGRADED"})
            else:
                emp_status = "VALIDATED_WITHIN_SCOPE"

        if raw_score <= 0:
            continue
        s_bytes = int(entry.get("bytes", len(desc.encode("utf-8")) or 1200))
        wave = "wave_1_direction" if name in _SKILL_WAVE1 else ("wave_3_verification" if name in _SKILL_WAVE3 else "wave_2_implementation")
        scored.append({
            "name": name,
            "score": raw_score,
            "wave": wave,
            "bytes": s_bytes,
            "est_tokens": max(1, (s_bytes + 3) // 4),
            "path": str(entry.get("path", "")),
            "directive": desc[:140],
            "empirical_status": emp_status,
        })

    scored.sort(key=lambda x: (0 if x.get("empirical_status") == "DEGRADED" else 1, x["score"], -x["est_tokens"]), reverse=True)

    # Overlap group deduplication
    by_name = {s["name"]: s for s in scored}
    excluded_overlaps: List[Dict[str, str]] = []
    removed_names: Set[str] = set()
    for grp_name, keep_max, members in _SKILL_OVERLAPS:
        present = sorted([by_name[m] for m in members if m in by_name], key=lambda x: (0 if x.get("empirical_status") == "DEGRADED" else 1, x["score"], -members.index(x["name"])), reverse=True)
        for drop in present[keep_max:]:
            removed_names.add(drop["name"])
            excluded_overlaps.append({"skill": drop["name"], "reason": f"overlap_group:{grp_name}"})

    filtered = [s for s in scored if s["name"] not in removed_names]
    selected: List[Dict[str, Any]] = []
    sel_names: Set[str] = set()
    used_tok = 0

    def _try_add(cand: Dict[str, Any], force_fit: bool = False) -> bool:
        nonlocal used_tok
        if cand["name"] in sel_names or len(selected) >= limit_n:
            return False
        if not force_fit and selected and (used_tok + cand["est_tokens"]) > tok_cap:
            return False
        selected.append(cand)
        sel_names.add(cand["name"])
        used_tok += cand["est_tokens"]
        return True

    if limit_n >= 3:
        for wname in ("wave_1_direction", "wave_2_implementation", "wave_3_verification"):
            best_w = next((s for s in filtered if s["wave"] == wname), None)
            if best_w:
                _try_add(best_w)
    for s in filtered:
        _try_add(s)

    has_w3 = any(s["wave"] == "wave_3_verification" for s in selected)
    need_verify_guard = risk in ("R2", "R3") or bool(empirical_warnings)
    if selected and not has_w3 and ("verify-and-stop" in catalog_by_name or need_verify_guard):
        w3_cand = by_name.get("verify-and-stop") or next((s for s in filtered if s["wave"] == "wave_3_verification"), None)
        if w3_cand is None and "verify-and-stop" in catalog_by_name:
            ve = catalog_by_name["verify-and-stop"]
            vb = int(ve.get("bytes", 800))
            w3_cand = {
                "name": "verify-and-stop", "score": 1, "wave": "wave_3_verification",
                "bytes": vb, "est_tokens": max(1, (vb + 3) // 4),
                "path": str(ve.get("path", "")),
                "directive": str(ve.get("description", ""))[:140],
                "empirical_status": "UNRATED",
            }
        if w3_cand and w3_cand["name"] not in sel_names:
            if len(selected) >= limit_n:
                selected[-1] = w3_cand
            else:
                selected.append(w3_cand)

    waves: Dict[str, List[str]] = {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []}
    by_wave_items: Dict[str, List[Dict[str, Any]]] = {"wave_1_direction": [], "wave_2_implementation": [], "wave_3_verification": []}
    for s in selected:
        waves[s["wave"]].append(s["name"])
        by_wave_items[s["wave"]].append(s)

    wave_meta = {
        "wave_1_direction": ("Design, planning & architectural contracts locked before edits", "Confirm direction/architecture constraints & plan align"),
        "wave_2_implementation": ("All implementation changes verified before QA wave", "Verify modified modules stay within contract & stack rules"),
        "wave_3_verification": ("Final evidence verification & compliance audit complete", "All tests, accessibility/security checks & skill-audit pass"),
    }
    execution_dag: List[Dict[str, Any]] = []
    for idx, wname in enumerate(("wave_1_direction", "wave_2_implementation", "wave_3_verification"), start=1):
        items_w = by_wave_items[wname]
        if not items_w:
            continue
        bar, gate = wave_meta[wname]
        execution_dag.append({
            "wave": wname,
            "stage_index": idx,
            "parallel_safe": len(items_w) > 1 and wname == "wave_2_implementation",
            "barrier_after": bar,
            "verification_gate": gate,
            "skills": [
                {
                    "name": s["name"],
                    "skill_md": s["path"],
                    "must_read_before_apply": True,
                    "est_tokens": s["est_tokens"],
                    "empirical_status": s.get("empirical_status", "UNRATED"),
                    "key_directive": s.get("directive", ""),
                }
                for s in items_w
            ],
        })

    external_tech_cues = {
        "rust": ("rust", "cargo", "axum", "tokio"),
        "go": ("golang", "go.mod", "go-gin", "gofiber"),
        "kubernetes": ("kubernetes", "k8s", "helm"),
        "terraform": ("terraform", "opentofu"),
        "graphql": ("graphql", "apollo"),
        "mobile": ("flutter", "swiftui", "react-native", "expo"),
    }
    missing_caps = [tech for tech, cues in external_tech_cues.items() if any(c in q_tokens for c in cues) and not any(tech in s["name"] for s in selected)]
    tot_bytes = sum(s["bytes"] for s in selected)
    tot_tok = sum(s["est_tokens"] for s in selected)
    sel_mode = "MULTI_SKILL_WAVE_DAG" if len(selected) > 1 else ("SINGLE_SKILL_DIRECT" if len(selected) == 1 else "NONE_MATCHED")
    return {
        "valid": True,
        "query": query[:200],
        "profile": profile,
        "selection_mode": sel_mode,
        "detected_intent": intent,
        "sensed_stack": sensed_stack,
        "catalog_scanned": len(catalog),
        "selected_skills": [s["name"] for s in selected],
        "multi_skill": len(selected) > 1,
        "waves": waves,
        "execution_dag": execution_dag,
        "excluded_overlaps": excluded_overlaps,
        "excluded_conflicts": excluded_conflicts,
        "empirical_warnings": empirical_warnings,
        "missing_capabilities": missing_caps,
        "fallbacks": ["read_file", "context7", "search_web"] if missing_caps else [],
        "skill_bytes": tot_bytes,
        "est_skill_tokens": tot_tok,
        "token_measurement": "estimate_chars_div_4",
        "progressive_disclosure": "Read each active wave SKILL.md before applying; verify via skill-audit",
    }


def cmd_skill_route(args: argparse.Namespace) -> int:
    try:
        res = route_skills(
            args.query, args.stack, args.skills_dir, args.catalog,
            args.profile, args.risk, args.max_skills, args.token_budget, args.force,
            getattr(args, "cwd", ""), getattr(args, "ml_db", ""),
        )
        return _emit(res, 0 if res.get("valid", False) else 1)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)


def cmd_skill_audit(args: argparse.Namespace) -> int:
    """Enforce read-before-apply, no-silent-skip, R2/R3 verify lock, and wave-barrier order for selected skills."""
    sel = [x.strip() for x in args.selected.split(",") if x.strip()]
    if not sel:
        return _emit({"valid": False, "compliant": False, "error": "selected skills list required"}, 1)
    read_s = {x.strip() for x in args.read.split(",") if x.strip()}
    app_list = [x.strip() for x in args.applied.split(",") if x.strip()]
    app_s = set(app_list)
    skip_list = [x.strip() for x in args.skipped.split(",") if x.strip()]
    skip_s = set(skip_list)

    unread_applied = [s for s in app_list if s not in read_s]
    if unread_applied:
        return _emit({"valid": False, "compliant": False, "error": "skill_applied_without_reading_skill_md", "skills": unread_applied}, 1)

    unaccounted = [s for s in sel if s not in app_s and s not in skip_s]
    if unaccounted:
        return _emit({"valid": False, "compliant": False, "error": "selected_skill_skipped_without_justification", "skills": unaccounted}, 1)
    if skip_list and not args.skip_reason.strip():
        return _emit({"valid": False, "compliant": False, "error": "skip_reason_required_for_skipped_skills", "skills": skip_list}, 1)

    if args.risk in ("R2", "R3") and not args.allow_verify_waiver:
        blocked_ver = [s for s in skip_list if s in _SKILL_WAVE3]
        if blocked_ver:
            return _emit({"valid": False, "compliant": False, "error": "r2_r3_verification_skill_cannot_be_silently_skipped", "skills": blocked_ver}, 1)

    order = [x.strip() for x in args.execution_order.split(",") if x.strip()] if args.execution_order.strip() else app_list
    if args.execution_order.strip() and set(order) != app_s:
        return _emit({"valid": False, "compliant": False, "error": "execution_order_must_match_applied_skills", "applied": app_list, "execution_order": order}, 1)
    def _wrank(name: str) -> int:
        if name in _SKILL_WAVE1:
            return 1
        if name in _SKILL_WAVE3:
            return 3
        return 2
    max_rank = 0
    for sk in order:
        rk = _wrank(sk)
        if rk < max_rank:
            return _emit({"valid": False, "compliant": False, "error": "wave_barrier_order_violation", "skill": sk, "execution_order": order}, 1)
        max_rank = rk

    return _emit(
        {
            "valid": True,
            "compliant": True,
            "compliance_mode": "MULTI_SKILL_WAVE_DAG" if len(sel) > 1 else "SINGLE_SKILL_DIRECT",
            "selected_count": len(sel),
            "applied_count": len(app_list),
            "skipped": skip_list,
            "read_before_apply_verified": True,
            "barrier_order_verified": True,
        },
        0,
    )


def cmd_compile_objective(args: argparse.Namespace) -> int:
    """V10 Domain 1 Cognitive Compiler: NL objective -> typed requirements, ambiguity triage & verification plan."""
    try:
        spec = _loads_strict(args.spec, "compiler spec JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be a JSON object"}, 1)
    if _has_secret_text(json.dumps(spec, sort_keys=True, allow_nan=False)):
        return _emit({"valid": False, "error": "secret_rejected"}, 1)
    obj = str(spec.get("objective", "")).strip()
    end_state = str(spec.get("desired_end_state", "")).strip()
    reqs_raw = spec.get("explicit_requirements", [])
    reqs = [str(r).strip() for r in reqs_raw if isinstance(r, str) and r.strip()] if isinstance(reqs_raw, list) else []
    if not obj or not end_state or not reqs or len(reqs) != len(reqs_raw):
        return _emit({"valid": False, "error": "unverifiable_or_incomplete_objective", "requires": ["objective", "desired_end_state", "explicit_requirements"]}, 1)

    conflicts = spec.get("conflicting_requirements", [])
    if conflicts:
        return _emit({"valid": False, "error": "conflicting_requirements_detected", "conflicts": conflicts}, 1)
    try:
        if _strict_bool(spec, "scope_expanded_unapproved", False):
            return _emit({"valid": False, "error": "unapproved_scope_expansion_rejected"}, 1)
        rev = _strict_bool(spec, "reversibility", True)
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)

    amb_type = str(spec.get("ambiguity_severity", "nonessential"))
    if amb_type not in ("nonessential", "material", "safety_critical"):
        return _emit({"valid": False, "error": f"invalid ambiguity_severity: {amb_type!r}"}, 1)
    if amb_type == "safety_critical":
        amb_action = "block_safety_critical"
        valid_out = False
    elif amb_type == "material":
        amb_action = "investigate_or_clarify"
        valid_out = True
    else:
        amb_action = "proceed_with_documented_assumptions"
        valid_out = True

    task_type = str(spec.get("task_type", "code"))
    ver_map = {
        "code": "run_relevant_unit_and_integration_tests",
        "config": "inspect_actual_config_and_state",
        "research": "verify_sources_provenance_and_freshness",
        "strategy": "evaluate_explicit_decision_criteria_and_regret",
        "math": "reproducible_numeric_or_symbolic_calculation",
    }
    ver_plan = str(spec.get("verification_plan", "")).strip() or ver_map.get(task_type, "observed_evidence_verification")
    trace = []
    for idx, r in enumerate(reqs):
        rid = f"REQ-{idx+1}"
        trace.append({
            "req_id": rid,
            "requirement": r,
            "plan_step": f"step_{idx+1}",
            "verification_obligation": ver_plan,
        })
    import uuid

    return _emit(
        {
            "valid": valid_out,
            "objective_id": str(spec.get("objective_id") or str(uuid.uuid4())[:10]),
            "objective": obj,
            "desired_end_state": end_state,
            "explicit_requirements": reqs,
            "implicit_constraints": spec.get("implicit_constraints", []),
            "assumptions": spec.get("assumptions", []),
            "unknowns": spec.get("unknowns", []),
            "ambiguity_level": amb_type,
            "ambiguity_action": amb_action,
            "verification_first_plan": ver_plan,
            "verification_plan": ver_plan,
            "traceability_matrix": trace,
            "risk": str(spec.get("risk", "R1")),
            "reversibility": rev,
        },
        0 if valid_out else 1,
    )


def cmd_distribution_shift(args: argparse.Namespace) -> int:
    """V10 Domain 2.3 Distribution-Shift Detector across domain, env, constraints, & evidence."""
    try:
        spec = _loads_strict(args.spec, "shift spec JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(spec, dict):
        return _emit({"valid": False, "error": "spec must be JSON object"}, 1)
    dims = ("domain_changed", "env_changed", "constraints_changed", "operating_conditions_changed", "evidence_degraded", "knowledge_stale")
    try:
        mismatches = [d for d in dims if _strict_bool(spec, d, False)]
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    score = round(len(mismatches) / len(dims), 4)
    shifted = len(mismatches) >= 1
    return _emit(
        {
            "valid": True,
            "shift_detected": shifted,
            "shift_score": score,
            "mismatched_dimensions": mismatches,
            "recommended_reliance": "reduce_reliance_evaluate_alternatives_and_extra_verify" if shifted else "normal_validated_scope",
            "confidence_penalty": round(min(0.5, score * 0.6), 4),
        },
        0,
    )


def cmd_active_discover(args: argparse.Namespace) -> int:
    """V10 Domain 3 Active Discovery & Info Acquisition Planner with justified entropy check."""
    try:
        actions = _loads_strict(args.actions, "discovery actions JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(actions, list) or not actions:
        return _emit({"valid": False, "error": "actions must be non-empty JSON list"}, 1)

    entropy_bits = None
    entropy_model = "not_defensible_qualitative_only"
    if args.probs.strip():
        try:
            ps = _loads_strict(args.probs, "probs JSON")
        except ValueError as exc:
            return _emit({"valid": False, "error": str(exc)}, 1)
        if not isinstance(ps, list) or not ps or any((not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(float(x)) or x < 0.0) for x in ps) or abs(sum(ps) - 1.0) > 0.02:
            return _emit({"valid": False, "error": "probs must be normalized probability distribution summing to ~1.0"}, 1)
        entropy_bits = round(-sum(p * math.log2(p) for p in ps if p > 0.0), 4)
        entropy_model = "shannon_discrete"

    if args.criteria_satisfied:
        return _emit({"valid": True, "decision": "STOP_EVIDENCE_SUFFICIENT", "selected_action": None, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)
    if args.budget_exhausted:
        return _emit({"valid": True, "decision": "STOP_BUDGET_EXHAUSTED_DISCLOSE_UNCERTAINTY", "selected_action": None, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)

    ranked = []
    try:
        for act in actions:
            if not isinstance(act, dict):
                return _emit({"valid": False, "error": "each action must be an object"}, 1)
            imp = _finite_float(act, "decision_improvement", 0.5)
            prob_ok = _finite_float(act, "prob_useful", 0.7)
            cost = _finite_float(act, "cost", 0.3)
            risk_c = _finite_float(act, "risk", 0.1)
            changes_dec = _strict_bool(act, "can_change_decision", True)
            net = round((imp * prob_ok) - cost - (0.5 * risk_c), 4) if changes_dec else -1.0
            ranked.append({"action": str(act.get("action", "inspect_file")), "net_utility": net, "changes_decision": changes_dec, "cost": cost})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    ranked.sort(key=lambda x: x["net_utility"], reverse=True)
    best = ranked[0]
    if best["net_utility"] <= 0.0 or not best["changes_decision"]:
        return _emit({"valid": True, "decision": "STOP_NEGATIVE_NET_VALUE", "selected_action": None, "candidates": ranked, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)
    return _emit({"valid": True, "decision": "ACQUIRE", "selected_action": best["action"], "net_utility": best["net_utility"], "candidates": ranked, "entropy_bits": entropy_bits, "entropy_model": entropy_model}, 0)


def cmd_contingent_strategy(args: argparse.Namespace) -> int:
    """V10 Domain 6 Belief-Space Contingent Planning with uncertainty branch & real-options deferral."""
    try:
        branches = _loads_strict(args.branches, "branches JSON")
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    if not isinstance(branches, list) or not branches:
        return _emit({"valid": False, "error": "branches must be non-empty JSON list"}, 1)
    if args.uncertainty_excessive:
        return _emit(
            {
                "valid": True,
                "selected_policy": "ACQUIRE_EVIDENCE_FIRST_REAL_OPTION",
                "uncertainty_excessive": True,
                "contingent_plan": [{"if": "uncertainty >= threshold", "then": "acquire_evidence_before_irreversible_commit"}],
                "option_value_preserved": True,
            },
            0,
        )
    evaluated = []
    try:
        for br in branches:
            if not isinstance(br, dict):
                return _emit({"valid": False, "error": "each branch must be an object"}, 1)
            cond = str(br.get("if", "default"))
            strat = str(br.get("strategy", "baseline"))
            eu = round(_finite_float(br, "expected_utility", 0.5) - _finite_float(br, "risk", 0.2) + (0.3 * _finite_float(br, "reversibility", 0.5)), 4)
            evaluated.append({"if": cond, "then": strat, "risk_adjusted_utility": eu})
    except (ValueError, OverflowError, TypeError) as exc:
        return _emit({"valid": False, "error": str(exc)}, 1)
    evaluated.sort(key=lambda x: x["risk_adjusted_utility"], reverse=True)
    return _emit({"valid": True, "selected_policy": evaluated[0]["then"], "contingent_plan": evaluated, "uncertainty_aware": True}, 0)


def cmd_select_algorithm(args: argparse.Namespace) -> int:
    """V10 Domain 7 Problem-Solving Algorithm Portfolio Selector with admissibility & stagnation check."""
    if args.stagnated:
        alg_s = "counterexample" if args.problem_class in ("csp", "causal", "optimization") else "branch_and_bound"
        reason_s = "Switched away from stagnating search strategy"
        return _emit(
            {
                "valid": True,
                "problem_class": args.problem_class,
                "selected_algorithm": alg_s,
                "selection_reason": reason_s,
                "reason": reason_s,
                "stagnation_switch": True,
                "complexity_cost": "bounded",
                "verification_difficulty": "deterministic",
            },
            0,
        )
    mapping = {
        "graph": ("bfs" if args.space_small else ("a_star" if args.admissible_heuristic else "best_first")),
        "optimization": ("dp" if args.space_small else ("linear" if args.linear else "branch_and_bound")),
        "search": ("dfs" if args.space_small else ("a_star" if args.admissible_heuristic else "beam")),
        "csp": "csp",
        "causal": "causal",
        "sequential_decision": "htn_contingent",
        "multi_objective": "pareto",
        "strategic_interaction": "pareto",
        "knowledge_discovery": "probabilistic",
        "architecture_systems": "symbolic",
    }
    alg = mapping.get(args.problem_class, "direct_lookup")
    if args.prefer_simple and args.space_small:
        alg = "direct_lookup" if args.problem_class in ("knowledge_discovery", "architecture_systems") else alg
    if args.requested_algorithm:
        if args.requested_algorithm not in ALGORITHM_PORTFOLIO:
            return _emit({"valid": False, "error": f"unknown algorithm: {args.requested_algorithm!r}"}, 1)
        if args.requested_algorithm == "a_star" and not args.admissible_heuristic:
            return _emit({"valid": False, "error": "a_star_requires_admissible_heuristic"}, 1)
        alg = args.requested_algorithm
    return _emit(
        {
            "valid": True,
            "problem_class": args.problem_class,
            "selected_algorithm": alg,
            "selection_reason": "simple_sufficient" if args.space_small else f"matched_{args.problem_class}",
            "admissible_heuristic": bool(args.admissible_heuristic),
            "complexity_cost": "low" if alg in ("direct_lookup", "bfs", "dfs") else "moderate_bounded",
            "verification_difficulty": "deterministic" if alg not in ("probabilistic",) else "calibrated",
        },
        0,
    )


def cmd_runtime_monitor(args: argparse.Namespace) -> int:
    """V10 Domain 9 Cognitive Execution Runtime Monitor: action issued != proof of effect."""
    mismatch = (args.expected_state != args.observed_state) or args.constraint_violated or args.budget_exceeded or not args.authorized
    if not args.authorized:
        decision = "BLOCK_UNAUTHORIZED"
        code = 1
    elif mismatch:
        decision = "STOP_AND_REPLAN"
        code = 1
    elif not args.verify_passed:
        decision = "UNVERIFIED_ACTION_ISSUED_ONLY"
        code = 1
    else:
        decision = "CONTINUE_VERIFIED"
        code = 0
    return _emit(
        {
            "valid": code == 0,
            "decision": decision,
            "state_matches_expected": args.expected_state == args.observed_state,
            "action_issued_not_proof_of_effect": True,
            "verify_passed": bool(args.verify_passed),
            "idempotency_key": args.idempotency_key or "none",
            "recovery_action": args.compensation if mismatch else "none",
        },
        code,
    )


def cmd_replan_check(args: argparse.Namespace) -> int:
    """V9 Layer 8 Adaptive Replanning Gate: prevent thrashing on minor noise while reacting to real invalidation."""
    triggers = []
    if args.preconditions_invalid:
        triggers.append("preconditions_invalid")
    if args.dependency_failed:
        triggers.append("dependency_failed")
    if args.budget_exceeded:
        triggers.append("budget_exceeded")
    if args.objective_changed:
        triggers.append("objective_changed")
    if args.prediction_contradiction:
        triggers.append("prediction_contradiction")
    should_replan = len(triggers) > 0
    return _emit({"valid": True, "decision": "REPLAN" if should_replan else "CONTINUE_IGNORE_MINOR_NOISE", "should_replan": should_replan, "triggers": triggers, "prevents_thrashing": not should_replan}, 0)


