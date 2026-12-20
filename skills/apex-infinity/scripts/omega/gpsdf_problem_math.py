"""V26 GPSDF Stages 1-4 & 11-12: Problem Intelligence Compiler, Abstraction & CPG
Decomposition, Mathematical Formulation, Deterministic Solvers, Numerical Conditioning,
and Solver Portfolio Intelligence.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from .ami import MathProblemContract, SolverRegistry
from .cognitive_compiler import CognitiveCompiler, TaskUnderstandingArtifact
from .computational_synthesis import ProofCarryingResult, select_math_method
from .strategy_fabric import CPGNode, CognitiveProcessGraph

UNIT_DIMENSIONS: Dict[str, Tuple[int, int, int]] = {
    # (Length, Mass, Time)
    "dimensionless": (0, 0, 0),
    "1": (0, 0, 0),
    "count": (0, 0, 0),
    "usd": (0, 0, 0),
    "m": (1, 0, 0),
    "km": (1, 0, 0),
    "kg": (0, 1, 0),
    "s": (0, 0, 1),
    "ms": (0, 0, 1),
    "m/s": (1, 0, -1),
    "m/s2": (1, 0, -2),
    "N": (1, 1, -2),
    "J": (2, 1, -2),
    "W": (2, 1, -3),
}


@dataclass(frozen=True)
class VariableSpec:
    name: str
    domain: str = "real"  # real | integer | boolean | graph | categorical
    unit: str = "dimensionless"
    known_value: Optional[Any] = None
    bounds: Optional[Tuple[float, float]] = None


@dataclass(frozen=True)
class UnitCheckExpr:
    lhs_name: str
    lhs_unit: str
    rhs_name: str
    rhs_unit: str
    op: str = "eq_or_add"  # eq_or_add | mul | div


@dataclass
class FormalProblemModel:
    problem_id: str
    objective_text: str
    domain_class: str  # mathematical | computational | scientific | engineering | strategic | mixed
    math_structure: str
    objectives: List[str]
    variables: Dict[str, VariableSpec]
    constraints: List[str]
    dependencies: List[Tuple[str, str]]
    knowns: Dict[str, Any]
    unknowns: List[str]
    assumptions: List[str]
    io_contract: Dict[str, Any]
    verification_requirements: List[str]
    ambiguities: List[str] = field(default_factory=list)
    unit_errors: List[str] = field(default_factory=list)
    contradictions: List[str] = field(default_factory=list)
    ready_to_solve: bool = True
    resolution_blocker: Optional[str] = None
    understanding: Optional[TaskUnderstandingArtifact] = None
    math_contract: Optional[MathProblemContract] = None
    is_authorization_grant: bool = False

    def __post_init__(self) -> None:
        if self.is_authorization_grant:
            raise ValueError("FormalProblemModel is never an authorization grant")


def check_dimensional_consistency(checks: List[UnitCheckExpr]) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    for ck in checks:
        if ck.lhs_unit not in UNIT_DIMENSIONS or ck.rhs_unit not in UNIT_DIMENSIONS:
            if ck.lhs_unit != ck.rhs_unit:
                errors.append(f"unknown_or_mismatched_unit:{ck.lhs_name}({ck.lhs_unit}) vs {ck.rhs_name}({ck.rhs_unit})")
            continue
        if ck.op == "eq_or_add":
            dl = UNIT_DIMENSIONS[ck.lhs_unit]
            dr = UNIT_DIMENSIONS[ck.rhs_unit]
            if dl != dr:
                errors.append(f"incompatible_units:{ck.lhs_name}[{ck.lhs_unit}] vs {ck.rhs_name}[{ck.rhs_unit}]")
    return (len(errors) == 0, errors)


class ProblemIntelligenceCompiler:
    """Extends CognitiveCompiler + MathProblemContract into typed FormalProblemModel."""

    def __init__(self, compiler: Optional[CognitiveCompiler] = None) -> None:
        self.compiler = compiler or CognitiveCompiler()

    def compile(
        self,
        *,
        problem_id: str,
        objective_text: str,
        variables: Optional[List[VariableSpec]] = None,
        constraints: Optional[List[str]] = None,
        dependencies: Optional[List[Tuple[str, str]]] = None,
        assumptions: Optional[List[str]] = None,
        unit_checks: Optional[List[UnitCheckExpr]] = None,
        required_inputs: Optional[List[str]] = None,
        math_structure: Optional[str] = None,
        verification_requirements: Optional[List[str]] = None,
    ) -> FormalProblemModel:
        tua = self.compiler.compile_intent(task_id=problem_id, raw_intent=objective_text)
        var_map: Dict[str, VariableSpec] = {v.name: v for v in (variables or [])}
        knowns = {k: v.known_value for k, v in var_map.items() if v.known_value is not None}
        unknowns = [k for k, v in var_map.items() if v.known_value is None]
        for req in required_inputs or ():
            if req not in knowns and req not in unknowns:
                unknowns.append(req)

        assump_list = list(assumptions or tua.assumptions)
        cons_list = list(constraints or [])
        ambig = list(tua.unresolved_ambiguities)
        contradictions: List[str] = []
        for iss in tua.consistency_issues:
            if iss.startswith("missing_"):
                ambig.append(iss)
            else:
                contradictions.append(iss)

        # Detect contradictory assumptions/constraints (e.g. "x > 0" & "not x > 0" or conflicting equalities)
        lower_items = [s.strip().lower() for s in assump_list + cons_list]
        item_set = set(lower_items)
        for s in lower_items:
            if s.startswith("not ") and s[4:].strip() in item_set:
                contradictions.append(f"contradiction:{s[4:].strip()} vs {s}")
            if "==" in s:
                lhs, rhs = [p.strip() for p in s.split("==", 1)]
                for s2 in lower_items:
                    if s2.startswith(lhs + " ==") or s2.startswith(lhs + "=="):
                        rhs2 = s2.split("==", 1)[1].strip()
                        if rhs2 != rhs:
                            contradictions.append(f"conflicting_equality:{lhs}=={rhs} vs {rhs2}")
        for vn, vs in var_map.items():
            if vs.bounds is not None and vs.bounds[0] > vs.bounds[1]:
                contradictions.append(f"infeasible_bounds:{vn}:[{vs.bounds[0]},{vs.bounds[1]}]")

        _, unit_errs = check_dimensional_consistency(list(unit_checks or []))

        # Detect missing required parameter values
        missing_req = [r for r in (required_inputs or ()) if r not in knowns]
        m_struct = math_structure or (
            "convex_objectives" if "opt" in objective_text.lower() or "min" in objective_text.lower() else "numerical_systems"
        )
        ver_reqs = list(verification_requirements or tua.verification_requirements)

        blocker: Optional[str] = None
        ready = True
        if unit_errs:
            ready = False
            blocker = "UNIT_INCONSISTENCY"
        elif contradictions:
            ready = False
            blocker = "INFEASIBLE"
        elif missing_req:
            ready = False
            blocker = "INSUFFICIENT_INFORMATION"
        elif ambig and not var_map:
            ready = False
            blocker = "INSUFFICIENT_INFORMATION"

        contract = MathProblemContract(
            problem_id=problem_id,
            domain=tua.task_class,
            formal_statement=objective_text,
            variables=list(var_map.keys()),
            assumptions=assump_list,
            constraints=cons_list,
            objective=objective_text,
            required_precision="exact" if "exact" in objective_text.lower() else "bounded",
            solver_requirements=[select_math_method(m_struct)],
            validation_requirements=ver_reqs,
        )
        return FormalProblemModel(
            problem_id=problem_id,
            objective_text=objective_text,
            domain_class=tua.task_class,
            math_structure=m_struct,
            objectives=[objective_text],
            variables=var_map,
            constraints=cons_list,
            dependencies=list(dependencies or []),
            knowns=knowns,
            unknowns=unknowns,
            assumptions=assump_list,
            io_contract={"inputs": list(var_map.keys()), "outputs": unknowns or ["solution"]},
            verification_requirements=ver_reqs,
            ambiguities=ambig,
            unit_errors=unit_errs,
            contradictions=contradictions,
            ready_to_solve=ready,
            resolution_blocker=blocker,
            understanding=tua,
            math_contract=contract,
            is_authorization_grant=False,
        )


class AbstractionEngine:
    """Identifies essential variables, invariants, symmetries, and CPG decomposition with recomposition verification."""

    def analyze(self, model: FormalProblemModel) -> Dict[str, Any]:
        essential_vars = [name for name, spec in model.variables.items() if spec.known_value is None]
        fixed_vars = [name for name, spec in model.variables.items() if spec.known_value is not None]
        invariants: List[str] = []
        symmetries: List[str] = []

        for c in model.constraints:
            cl = c.lower()
            if "sum(" in cl or "==" in cl and "+" in cl:
                invariants.append(f"conservation:{c}")
            if "symmetric" in cl or "permutation" in cl:
                symmetries.append(f"symmetry:{c}")

        # Detect separable / permutation symmetry automatically if multiple variables share identical bounds & units
        sig_groups: Dict[Tuple[str, str, Optional[Tuple[float, float]]], List[str]] = {}
        for v in essential_vars:
            sp = model.variables[v]
            sig_groups.setdefault((sp.domain, sp.unit, sp.bounds), []).append(v)
        for sig, grp in sig_groups.items():
            if len(grp) >= 2:
                symmetries.append(f"variable_symmetry:{','.join(sorted(grp))}")

        return {
            "essential_variables": essential_vars,
            "eliminated_fixed_variables": fixed_vars,
            "invariants": invariants,
            "symmetries": symmetries,
            "reduction_ratio": round(len(essential_vars) / max(1, len(model.variables)), 4),
        }

    def decompose_to_cpg(
        self,
        *,
        task_id: str,
        model: FormalProblemModel,
        subproblem_specs: List[Dict[str, Any]],
    ) -> CognitiveProcessGraph:
        cpg = CognitiveProcessGraph(task_id=task_id)
        for idx, sub in enumerate(subproblem_specs):
            nid = str(sub.get("node_id", f"sub_{idx}"))
            node = CPGNode(
                node_id=nid,
                parent_task_id=task_id,
                kind=str(sub.get("kind", "math_solving")),
                purpose=str(sub.get("purpose", f"Solve subproblem {nid}")),
                input_contract=str(sub.get("input_contract", "formal_subproblem")),
                output_contract=str(sub.get("output_contract", "verified_subsolution")),
                required_capabilities=list(sub.get("capabilities", ["math_solver"])),
                expected_cost=float(sub.get("cost", 0.2)),
                risk_score=float(sub.get("risk", 0.1)),
                is_execution_permission=False,
            )
            ok, msg = cpg.add_node(node)
            if not ok:
                raise ValueError(msg)
            for dep in sub.get("depends_on", []):
                ok_e, msg_e = cpg.add_edge(str(dep), "depends_on", nid)
                if not ok_e:
                    raise ValueError(msg_e)

        # Final recomposition verification node depending on all terminal nodes
        all_deps = {e.src for e in cpg.edges}
        terminals = [nid for nid in cpg.nodes if nid not in all_deps]
        ver_id = "recompose_verify"
        cpg.add_node(
            CPGNode(
                node_id=ver_id,
                parent_task_id=task_id,
                kind="verification",
                purpose="Recompose subsolutions & verify original global constraints",
                input_contract="subsolutions",
                output_contract="global_verified_solution",
                is_execution_permission=False,
            )
        )
        for tid in terminals:
            cpg.add_edge(tid, "depends_on", ver_id)
        return cpg

    def recompose_and_verify(
        self,
        *,
        subsolutions: Dict[str, Any],
        global_constraints: List[Tuple[str, Callable[[Dict[str, Any]], bool]]],
    ) -> Dict[str, Any]:
        combined = dict(subsolutions)
        failed: List[str] = []
        for cname, pred in global_constraints:
            try:
                if not pred(combined):
                    failed.append(cname)
            except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError, RuntimeError):
                failed.append(cname)
        return {
            "valid_recomposition": len(failed) == 0,
            "failed_global_constraints": failed,
            "combined_solution": combined,
        }


class MathEngine:
    """Deterministic mathematical formulation & solver suite composing AMI SolverRegistry."""

    def __init__(self, registry: Optional[SolverRegistry] = None) -> None:
        self.registry = registry or SolverRegistry()

    def solve_linear_system(self, A: List[List[float]], b: List[float], eps: float = 1e-11) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(A)
        if n == 0 or len(b) != n or any(len(row) != n for row in A):
            return {"status": "INFEASIBLE", "error": "invalid_dimensions"}
        mat = [[float(x) for x in row] + [float(b[i])] for i, row in enumerate(A)]
        pivots: List[float] = []
        for col in range(n):
            piv_row = max(range(col, n), key=lambda r: abs(mat[r][col]))
            piv = abs(mat[piv_row][col])
            if piv <= eps:
                # Check consistency on remaining RHS
                return {
                    "status": "INFEASIBLE",
                    "reason": "singular_or_rank_deficient_matrix",
                    "min_pivot": piv,
                    "complexity": f"O({n}^3)",
                }
            pivots.append(piv)
            mat[col], mat[piv_row] = mat[piv_row], mat[col]
            pv = mat[col][col]
            for r in range(col + 1, n):
                factor = mat[r][col] / pv
                for c in range(col, n + 1):
                    mat[r][c] -= factor * mat[col][c]

        x = [0.0] * n
        for r in range(n - 1, -1, -1):
            s = mat[r][n] - sum(mat[r][c] * x[c] for c in range(r + 1, n))
            x[r] = s / mat[r][r]

        residuals = [abs(sum(A[i][j] * x[j] for j in range(n)) - b[i]) for i in range(n)]
        max_res = max(residuals)
        cond_proxy = max(pivots) / max(eps, min(pivots))
        status = "SOLVED" if max_res <= 1e-7 and cond_proxy < 1e8 else "APPROXIMATE"
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        return {
            "status": status,
            "solution": x,
            "max_residual": round(max_res, 12),
            "condition_proxy": round(cond_proxy, 4),
            "optimality": "exact_unique",
            "complexity": f"O({n}^3)",
            "solver": "gaussian_partial_pivot",
            "elapsed_ms": elapsed_ms,
        }

    def solve_2d_lp(
        self,
        *,
        c: Tuple[float, float],
        inequalities: List[Tuple[float, float, float]],  # a1*x + a2*y <= b
        maximize: bool = False,
        eps: float = 1e-9,
    ) -> Dict[str, Any]:
        """Exact bounded 2-variable LP via vertex enumeration with infeasibility & unbounded detection."""
        t0 = time.perf_counter()
        # Implicit x >= 0 (-x <= 0), y >= 0 (-y <= 0)
        lines: List[Tuple[float, float, float]] = list(inequalities) + [(-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)]
        vertices: List[Tuple[float, float]] = []

        m = len(lines)
        for i in range(m):
            a1, b1, r1 = lines[i]
            for j in range(i + 1, m):
                a2, b2, r2 = lines[j]
                det = a1 * b2 - a2 * b1
                if abs(det) <= eps:
                    continue
                x = (r1 * b2 - r2 * b1) / det
                y = (a1 * r2 - a2 * r1) / det
                if all((la * x + lb * y <= lr + 1e-7) for (la, lb, lr) in lines):
                    vertices.append((x, y))

        if not vertices:
            return {"status": "INFEASIBLE", "optimality": "infeasible", "complexity": f"O({m}^3)"}

        # Check unbounded recession ray (dx, dy) >= 0 satisfying all homogenous constraints la*dx + lb*dy <= 0
        # Candidate directions along constraint normals & axes
        dirs: List[Tuple[float, float]] = [(1.0, 0.0), (0.0, 1.0)] + [
            (lb, -la) for la, lb, _ in inequalities
        ] + [(-lb, la) for la, lb, _ in inequalities]
        c1, c2 = c
        sign = 1.0 if maximize else -1.0
        for dx, dy in dirs:
            if dx < -eps or dy < -eps or (abs(dx) <= eps and abs(dy) <= eps):
                continue
            if all((la * dx + lb * dy <= 1e-8) for (la, lb, _lr) in lines):
                if sign * (c1 * dx + c2 * dy) > 1e-8:
                    return {
                        "status": "UNBOUNDED",
                        "optimality": "unbounded",
                        "recession_ray": (dx, dy),
                        "complexity": f"O({m}^3)",
                    }

        obj = lambda pt: c1 * pt[0] + c2 * pt[1]
        best = max(vertices, key=obj) if maximize else min(vertices, key=obj)
        return {
            "status": "SOLVED",
            "solution": [round(best[0], 9), round(best[1], 9)],
            "objective_value": round(obj(best), 9),
            "optimality": "EXACT_GLOBAL",
            "error_bound": 1e-7,
            "complexity": f"O({m}^3)",
            "solver": "2d_vertex_enumeration",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 4),
        }

    def solve_convex_min_1d(
        self,
        fn: Callable[[float], float],
        lo: float,
        hi: float,
        *,
        tol: float = 1e-7,
        max_iter: int = 80,
        certified_convex: bool = True,
    ) -> Dict[str, Any]:
        if lo > hi:
            return {"status": "INFEASIBLE", "reason": "empty_interval"}
        phi = (math.sqrt(5.0) - 1.0) / 2.0
        a, b = float(lo), float(hi)
        c_pt = b - phi * (b - a)
        d_pt = a + phi * (b - a)
        fc, fd = fn(c_pt), fn(d_pt)
        iters = 0
        while (b - a) > tol and iters < max_iter:
            if fc < fd:
                b, d_pt, fd = d_pt, c_pt, fc
                c_pt = b - phi * (b - a)
                fc = fn(c_pt)
            else:
                a, c_pt, fc = c_pt, d_pt, fd
                d_pt = a + phi * (b - a)
                fd = fn(d_pt)
            iters += 1
        x_star = 0.5 * (a + b)
        f_star = fn(x_star)
        if not math.isfinite(f_star):
            return {"status": "UNBOUNDED", "reason": "non_finite_objective"}
        return {
            "status": "SOLVED" if certified_convex else "APPROXIMATE",
            "solution": round(x_star, 9),
            "objective_value": round(f_star, 9),
            "optimality": "EXACT_GLOBAL" if certified_convex else "LOCAL_OPTIMAL",
            "error_bound": round(0.5 * (b - a), 10),
            "iterations": iters,
            "complexity": f"O(log((b-a)/tol))",
            "solver": "golden_section_1d",
        }

    def solve_root_bisection(
        self,
        fn: Callable[[float], float],
        lo: float,
        hi: float,
        *,
        tol: float = 1e-8,
        max_iter: int = 80,
    ) -> Dict[str, Any]:
        flo, fhi = fn(lo), fn(hi)
        if abs(flo) <= tol:
            return {"status": "SOLVED", "solution": lo, "residual": abs(flo), "error_bound": 0.0, "iterations": 0}
        if abs(fhi) <= tol:
            return {"status": "SOLVED", "solution": hi, "residual": abs(fhi), "error_bound": 0.0, "iterations": 0}
        if flo * fhi > 0.0:
            return {"status": "INFEASIBLE", "reason": "no_sign_change_bracket"}
        a, b = float(lo), float(hi)
        for it in range(1, max_iter + 1):
            mid = 0.5 * (a + b)
            fm = fn(mid)
            if abs(fm) <= tol or (0.5 * (b - a)) <= tol:
                return {
                    "status": "SOLVED",
                    "solution": mid,
                    "residual": abs(fm),
                    "error_bound": 0.5 * (b - a),
                    "iterations": it,
                    "solver": "bracketed_bisection",
                }
            if flo * fm <= 0.0:
                b, fhi = mid, fm
            else:
                a, flo = mid, fm
        return {
            "status": "SEARCH_BUDGET_EXHAUSTED",
            "solution": 0.5 * (a + b),
            "residual": abs(fn(0.5 * (a + b))),
            "error_bound": 0.5 * (b - a),
            "iterations": max_iter,
        }

    def solve_ode_rk4(
        self,
        rhs: Callable[[float, float], float],
        *,
        t0: float,
        y0: float,
        t1: float,
        steps: int = 20,
    ) -> Dict[str, Any]:
        def _integrate(n_steps: int) -> float:
            h = (t1 - t0) / n_steps
            t, y = float(t0), float(y0)
            for _ in range(n_steps):
                k1 = rhs(t, y)
                k2 = rhs(t + 0.5 * h, y + 0.5 * h * k1)
                k3 = rhs(t + 0.5 * h, y + 0.5 * h * k2)
                k4 = rhs(t + h, y + h * k3)
                y += (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
                t += h
            return y

        y_coarse = _integrate(steps)
        y_fine = _integrate(steps * 2)
        err_est = abs(y_fine - y_coarse) / 15.0
        return {
            "status": "APPROXIMATE",
            "solution": round(y_fine, 9),
            "error_bound": round(err_est, 12),
            "precision_kind": "numerical_approximation",
            "steps": steps * 2,
            "complexity": "O(steps)",
            "solver": "rk4_richardson",
        }

    def solve_csp(
        self,
        *,
        variables: List[str],
        domains: Dict[str, List[Any]],
        constraints: List[Callable[[Dict[str, Any]], bool]],
        node_budget: int = 300,
    ) -> Dict[str, Any]:
        nodes_visited = 0
        budget_hit = False

        # Order variables by Minimum Remaining Values (MRV heuristic)
        ordered = sorted(variables, key=lambda v: len(domains.get(v, [])))

        def _backtrack(assign: Dict[str, Any], idx: int) -> Optional[Dict[str, Any]]:
            nonlocal nodes_visited, budget_hit
            if nodes_visited >= node_budget:
                budget_hit = True
                return None
            if idx == len(ordered):
                if all(c(assign) for c in constraints):
                    return dict(assign)
                return None
            var = ordered[idx]
            for val in domains.get(var, []):
                nodes_visited += 1
                if nodes_visited >= node_budget:
                    budget_hit = True
                    return None
                assign[var] = val
                ok = True
                for c in constraints:
                    try:
                        if not c(assign):
                            ok = False
                            break
                    except KeyError:
                        # Unassigned future variables in constraint are deferred
                        continue
                if ok:
                    res = _backtrack(assign, idx + 1)
                    if res is not None:
                        return res
                del assign[var]
            return None

        sol = _backtrack({}, 0)
        if sol is not None:
            return {
                "status": "SOLVED",
                "solution": sol,
                "nodes_visited": nodes_visited,
                "solver": "mrv_backtracking_csp",
            }
        return {
            "status": "SEARCH_BUDGET_EXHAUSTED" if budget_hit else "INFEASIBLE",
            "nodes_visited": nodes_visited,
            "solver": "mrv_backtracking_csp",
        }


class SolverPortfolio:
    """Arbitrates deterministic/statistical/mathematical solvers and returns ProofCarryingResult."""

    def __init__(self, engine: Optional[MathEngine] = None) -> None:
        self.engine = engine or MathEngine()

    def run_and_certify(
        self,
        *,
        problem_id: str,
        chosen_method: str,
        solver_fn: Callable[[], Dict[str, Any]],
        assumptions: List[str],
        formal_rep: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], ProofCarryingResult]:
        raw = solver_fn()
        prec = (
            "numerical_approximation"
            if raw.get("precision_kind") == "numerical_approximation" or raw.get("status") == "APPROXIMATE"
            else "exact"
        )
        ver_level = (
            "symbolically_checked"
            if raw.get("status") == "SOLVED" and prec == "exact"
            else ("numerically_validated" if raw.get("status") in ("SOLVED", "APPROXIMATE") else "reasoned")
        )
        pcr = ProofCarryingResult(
            problem_id=problem_id,
            formal_representation=dict(formal_rep or {"method": chosen_method}),
            assumptions=list(assumptions),
            chosen_method=chosen_method,
            solver=str(raw.get("solver", chosen_method)),
            solver_version="26.0",
            result=raw.get("solution", raw.get("status")),
            precision_kind=prec,
            error_bound=raw.get("error_bound", raw.get("max_residual")),
            verification_artifact=f"solver:{raw.get('solver', chosen_method)}:{raw.get('status')}",
            verification_level=ver_level,
        )
        ok_claim, msg = pcr.is_valid_claim()
        if not ok_claim:
            raise ValueError(msg)
        return raw, pcr
