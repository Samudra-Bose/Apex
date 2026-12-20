"""V20 Stage 4: Calibrated Memory Retrieval Scoring & Read-Only ArchitectureAnalyzer."""
from __future__ import annotations

import ast
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# --- 8.1 Calibrated Memory Retrieval Scoring ---

@dataclass(frozen=True)
class MemoryCandidate:
    item_id: str
    project_id: str
    memory_category: str  # runtime | task | project | long_term
    relevance: float      # [0, 1]
    confidence: float     # [0, 1]
    validity: float       # [0, 1] freshness/validity
    provenance_quality: float  # [0, 1]
    cost_normalized: float     # [0, 1]
    stale: bool = False
    contradicted: bool = False


@dataclass(frozen=True)
class RetrievalWeights:
    alpha_relevance: float = 0.40
    beta_confidence: float = 0.25
    gamma_validity: float = 0.20
    delta_provenance: float = 0.15
    lambda_cost: float = 0.10


class CalibratedMemoryScorer:
    """Project-isolated, provenance-preserving retrieval ranker S(m) = aR + bC + gV + dP - lK."""

    def score_item(self, m: MemoryCandidate, weights: Optional[RetrievalWeights] = None) -> float:
        w = weights or RetrievalWeights()
        stale_penalty = 0.35 if m.stale else 0.0
        raw = (
            w.alpha_relevance * m.relevance
            + w.beta_confidence * m.confidence
            + w.gamma_validity * m.validity
            + w.delta_provenance * m.provenance_quality
            - w.lambda_cost * m.cost_normalized
            - stale_penalty
        )
        return round(raw, 6)

    def rank(
        self,
        candidates: List[MemoryCandidate],
        active_project_id: str,
        top_k: int = 5,
        weights: Optional[RetrievalWeights] = None,
        exclude_stale: bool = False,
    ) -> List[Dict[str, Any]]:
        scoped = [
            c for c in candidates
            if (c.project_id == active_project_id or c.memory_category == "long_term")
            and (not exclude_stale or not c.stale)
        ]
        scored = [
            (self.score_item(c, weights), c.item_id, c)
            for c in scoped
        ]
        scored.sort(key=lambda t: (-t[0], t[1]))
        return [
            {
                "item_id": c.item_id,
                "score": s,
                "project_id": c.project_id,
                "category": c.memory_category,
                "contradicted": c.contradicted,
                "stale": c.stale,
            }
            for s, _, c in scored[: max(0, top_k)]
        ]

    @staticmethod
    def precision_recall_at_k(ranked_ids: List[str], relevant_ids: Set[str], k: int) -> Tuple[float, float]:
        top = ranked_ids[: max(1, k)]
        hits = sum(1 for rid in top if rid in relevant_ids)
        prec = round(hits / len(top), 6) if top else 0.0
        rec = round(hits / len(relevant_ids), 6) if relevant_ids else 1.0
        return prec, rec


# --- 8.2 Read-Only ArchitectureAnalyzer ---

@dataclass(frozen=True)
class ArchitectureProposal:
    proposal_id: str
    issue_kind: str
    affected_modules: List[str]
    evidence: str
    confidence: float
    expected_benefit: str
    regression_risk: str
    proposal_only: bool = True
    authorized: bool = False


class ReadOnlyArchitectureAnalyzer:
    """Strictly read-only AST dependency & gap analyzer isolated to candidate_root."""

    def __init__(self, candidate_root: Path) -> None:
        self.candidate_root = candidate_root.resolve()

    def _validate_target(self, target_dir: Path) -> Tuple[bool, str]:
        resolved = target_dir.resolve()
        try:
            resolved.relative_to(self.candidate_root)
        except ValueError:
            return False, f"protected_path_rejected:{resolved}"
        if not resolved.is_dir():
            return False, f"missing_directory:{resolved}"
        return True, "target_valid"

    def analyze_package(self, package_dir: Path) -> Dict[str, Any]:
        ok, reason = self._validate_target(package_dir)
        if not ok:
            return {"valid": False, "error": reason, "proposals": []}

        resolved_pkg = package_dir.resolve()
        py_files = sorted(p for p in resolved_pkg.glob("*.py") if p.name != "__init__.py")
        module_names = {p.stem for p in py_files}
        deps: Dict[str, Set[str]] = {m: set() for m in module_names}
        parse_errors: List[str] = []

        body_only_stmts = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.With, ast.AsyncWith)
        body_orelse_stmts = (ast.If, ast.For, ast.AsyncFor, ast.While)
        try_stmts = (ast.Try, ast.TryStar) if hasattr(ast, "TryStar") else (ast.Try,)
        match_stmts = (ast.Match,) if hasattr(ast, "Match") else ()

        for py_path in py_files:
            mod = py_path.stem
            try:
                tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            except SyntaxError as exc:
                parse_errors.append(f"{py_path.name}:{exc.lineno}")
                continue
            stack: List[ast.stmt] = list(tree.body)
            while stack:
                stmt = stack.pop()
                if isinstance(stmt, ast.ImportFrom):
                    if stmt.level >= 1 and stmt.module:
                        target = stmt.module.split(".")[0]
                        if target in module_names and target != mod:
                            deps[mod].add(target)
                elif isinstance(stmt, body_only_stmts):
                    stack.extend(stmt.body)
                elif isinstance(stmt, body_orelse_stmts):
                    stack.extend(stmt.body)
                    stack.extend(stmt.orelse)
                elif isinstance(stmt, try_stmts):
                    stack.extend(stmt.body)
                    for handler in stmt.handlers:
                        stack.extend(handler.body)
                    stack.extend(stmt.orelse)
                    stack.extend(stmt.finalbody)
                elif match_stmts and isinstance(stmt, match_stmts):
                    for case in stmt.cases:
                        stack.extend(case.body)

        cycles = self._find_cycles(deps)
        proposals: List[ArchitectureProposal] = []
        seen_keys: Set[str] = set()
        for idx, cyc in enumerate(cycles, 1):
            key = "cycle:" + "->".join(sorted(cyc))
            if key in seen_keys:
                continue
            seen_keys.add(key)
            proposals.append(
                ArchitectureProposal(
                    proposal_id=f"arch-prop-cycle-{idx}",
                    issue_kind="circular_dependency",
                    affected_modules=cyc,
                    evidence=f"AST import cycle detected: {' -> '.join(cyc)}",
                    confidence=0.95,
                    expected_benefit="Eliminate import coupling and improve testability",
                    regression_risk="low_with_interface_extraction",
                )
            )

        return {
            "valid": True,
            "read_only": True,
            "module_count": len(module_names),
            "dependency_graph": {k: sorted(v) for k, v in sorted(deps.items())},
            "cycles": cycles,
            "parse_errors": parse_errors,
            "proposals": [asdict(p) for p in proposals],
        }

    @staticmethod
    def _find_cycles(deps: Dict[str, Set[str]]) -> List[List[str]]:
        cycles: List[List[str]] = []
        state: Dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
        stack: List[str] = []

        def dfs(u: str) -> None:
            state[u] = 1
            stack.append(u)
            for v in sorted(deps.get(u, ())):
                if state.get(v, 0) == 1:
                    idx = stack.index(v)
                    cycles.append(stack[idx:] + [v])
                elif state.get(v, 0) == 0:
                    dfs(v)
            stack.pop()
            state[u] = 2

        for m in sorted(deps):
            if state.get(m, 0) == 0:
                dfs(m)
        return cycles
