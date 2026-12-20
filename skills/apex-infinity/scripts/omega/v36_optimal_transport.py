"""V36 Entropic Optimal Transport, Bayesian Online Changepoint Detection & Shapley Attribution.

Pure stdlib mathematical & multi-agent game-theoretic engines (`is_authorization_grant = False`):
- EntropicSinkhornTransport: Stabilized Sinkhorn-Knopp scaling solving entropic
  regularized Wasserstein Optimal Transport min_{P in U(a,b)} <P, C> - eps * H(P).
- BayesianOnlineChangepointDetector (BOCPD): Exact Adams-MacKay run-length posterior
  P(r_t | x_{1:t}) with conjugate Normal-Gamma Student-t predictive updates.
- ShapleyCoalitionAttributor: Exact Shapley value coalition credit assignment for n <= 8
  specialists and deterministic stratified Monte Carlo permutation fallback for n > 8.
"""
from __future__ import annotations

import itertools
import math
import random
from typing import Any, Callable, Dict, Iterable, List, Sequence, Tuple


class EntropicSinkhornTransport:
    """Computes Sinkhorn-Knopp optimal transport plan and regularized Wasserstein distance."""

    @staticmethod
    def solve(
        mu: Sequence[float],
        nu: Sequence[float],
        cost_matrix: Sequence[Sequence[float]],
        *,
        epsilon: float = 0.05,
        max_iter: int = 200,
        tol: float = 1e-7,
    ) -> Dict[str, Any]:
        if not mu or not nu or len(cost_matrix) != len(mu):
            raise ValueError("mismatched_transport_dimensions")
        m, n = len(mu), len(nu)
        eps = float(epsilon)
        if not (math.isfinite(eps) and eps > 0.0):
            raise ValueError("invalid_sinkhorn_epsilon")
        if not (math.isfinite(tol) and float(tol) > 0.0):
            raise ValueError("invalid_sinkhorn_tol")

        a = [float(x) for x in mu]
        b = [float(y) for y in nu]
        if any(not math.isfinite(x) or x < 0.0 for x in a) or any(not math.isfinite(y) or y < 0.0 for y in b):
            raise ValueError("negative_or_non_finite_measure")
        sum_a, sum_b = sum(a), sum(b)
        if sum_a <= 0.0 or sum_b <= 0.0:
            raise ValueError("zero_total_mass")
        a = [x / sum_a for x in a]
        b = [y / sum_b for y in b]

        cost: List[List[float]] = []
        for row in cost_matrix:
            if len(row) != n:
                raise ValueError("ragged_cost_matrix")
            crow = [float(c) for c in row]
            if not all(math.isfinite(c) and c >= 0.0 for c in crow):
                raise ValueError("invalid_cost_entry")
            cost.append(crow)

        def _logsumexp(vals: Sequence[float]) -> float:
            finite = [val for val in vals if val > -math.inf]
            if not finite:
                return -math.inf
            mv = max(finite)
            return mv + math.log(sum(math.exp(val - mv) for val in finite))

        def _plan_from_potentials(f_vec: Sequence[float], g_vec: Sequence[float]) -> List[List[float]]:
            out_p: List[List[float]] = []
            for i in range(m):
                row_p = [0.0] * n
                if a[i] > 0.0:
                    fi = f_vec[i]
                    for j in range(n):
                        if b[j] > 0.0:
                            exponent = (fi + g_vec[j] - cost[i][j]) / eps
                            if exponent > -745.0:
                                row_p[j] = math.exp(min(50.0, exponent))
                out_p.append(row_p)
            return out_p

        # Log-domain stabilized Sinkhorn-Knopp with epsilon-annealing warmstart for stiff cost/eps ratios
        log_a = [math.log(x) if x > 0.0 else -math.inf for x in a]
        log_b = [math.log(y) if y > 0.0 else -math.inf for y in b]
        f = [0.0 if a[i] > 0.0 else -math.inf for i in range(m)]
        g = [0.0 if b[j] > 0.0 else -math.inf for j in range(n)]

        def _sinkhorn_step(step_eps: float) -> None:
            for i in range(m):
                if a[i] <= 0.0:
                    f[i] = -math.inf
                    continue
                lse_j = _logsumexp([(g[j] - cost[i][j]) / step_eps for j in range(n) if b[j] > 0.0])
                f[i] = step_eps * (log_a[i] - lse_j)
            for j in range(n):
                if b[j] <= 0.0:
                    g[j] = -math.inf
                    continue
                lse_i = _logsumexp([(f[i] - cost[i][j]) / step_eps for i in range(m) if a[i] > 0.0])
                g[j] = step_eps * (log_b[j] - lse_i)

        max_c = max((c for row in cost for c in row), default=0.0)
        if max_c > 0.0 and (max_c / eps) > 20.0:
            for warm_eps in (max(eps * 2.0, max_c / 4.0), max(eps * 1.5, math.sqrt(eps * max_c))):
                for _ in range(8):
                    _sinkhorn_step(warm_eps)

        converged = False
        iters = 0
        plan = _plan_from_potentials(f, g)
        for it in range(1, max(1, int(max_iter)) + 1):
            iters = it
            _sinkhorn_step(eps)
            plan = _plan_from_potentials(f, g)
            row_err = max(abs(sum(plan[i]) - a[i]) for i in range(m))
            col_err = max(abs(sum(plan[i][j] for i in range(m)) - b[j]) for j in range(n))
            if (row_err + col_err) < tol:
                converged = True
                break

        ot_cost = sum(plan[i][j] * cost[i][j] for i in range(m) for j in range(n))
        return {
            "status": "CONVERGED" if converged else "MAX_ITER_REACHED",
            "wasserstein_distance": round(ot_cost, 6),
            "iterations": iters,
            "transport_plan": [[round(p, 6) for p in row] for row in plan],
            "is_authorization_grant": False,
        }


class BayesianOnlineChangepointDetector:
    """Adams & MacKay BOCPD with Normal-Gamma conjugate predictive Student-t density."""

    def __init__(
        self,
        *,
        hazard_rate: float = 0.05,
        mu0: float = 0.0,
        kappa0: float = 1.0,
        alpha0: float = 1.0,
        beta0: float = 0.5,
    ) -> None:
        h = float(hazard_rate)
        if not (0.0 < h < 1.0):
            raise ValueError("hazard_rate_must_be_in_open_unit_interval")
        self.hazard = h
        self.mu0 = float(mu0)
        self.kappa0 = float(kappa0)
        self.alpha0 = float(alpha0)
        self.beta0 = float(beta0)
        self._run_probs: List[float] = [1.0]
        self._params: List[Tuple[float, float, float, float]] = [
            (self.mu0, self.kappa0, self.alpha0, self.beta0)
        ]
        self._prev_map_run_length: int = 0

    @staticmethod
    def _student_t_pdf(x: float, mu: float, kappa: float, alpha: float, beta: float) -> float:
        df = 2.0 * alpha
        scale2 = (beta * (kappa + 1.0)) / max(alpha * kappa, 1e-12)
        z = (x - mu) ** 2 / max(df * scale2, 1e-12)
        coef = math.exp(math.lgamma(0.5 * (df + 1.0)) - math.lgamma(0.5 * df))
        denom = math.sqrt(df * math.pi * scale2)
        return max(1e-15, (coef / max(denom, 1e-15)) * ((1.0 + z) ** (-0.5 * (df + 1.0))))

    def update(self, x_val: float) -> Dict[str, Any]:
        x = float(x_val)
        if not math.isfinite(x):
            raise ValueError("non_finite_bocpd_observation")

        pred_probs = [
            self._student_t_pdf(x, mu, kap, alp, bet)
            for (mu, kap, alp, bet) in self._params
        ]
        growth_probs = [
            p_r * pi * (1.0 - self.hazard) for p_r, pi in zip(self._run_probs, pred_probs)
        ]
        cp_prob = sum(p_r * pi * self.hazard for p_r, pi in zip(self._run_probs, pred_probs))

        new_probs = [cp_prob] + growth_probs
        evidence = sum(new_probs) or 1e-15
        self._run_probs = [p / evidence for p in new_probs]

        # Conjugate Normal-Gamma posterior update
        new_params: List[Tuple[float, float, float, float]] = [
            (self.mu0, self.kappa0, self.alpha0, self.beta0)
        ]
        for mu, kap, alp, bet in self._params:
            kap_n = kap + 1.0
            mu_n = (kap * mu + x) / kap_n
            alp_n = alp + 0.5
            bet_n = bet + 0.5 * (kap * ((x - mu) ** 2)) / kap_n
            new_params.append((mu_n, kap_n, alp_n, bet_n))
        self._params = new_params

        map_run_length = max(range(len(self._run_probs)), key=lambda idx: self._run_probs[idx])
        changepoint_prob = round(self._run_probs[0] + (self._run_probs[1] if len(self._run_probs) > 1 else 0.0), 6)
        detected = len(self._run_probs) > 3 and map_run_length <= 1 and self._prev_map_run_length >= 2
        self._prev_map_run_length = int(map_run_length)
        return {
            "map_run_length": int(map_run_length),
            "changepoint_prob": changepoint_prob,
            "changepoint_detected": bool(detected),
            "is_authorization_grant": False,
        }


class ShapleyCoalitionAttributor:
    """Computes provably fair Shapley coalition values for cooperating specialist agents."""

    @staticmethod
    def attribute(
        agents: Sequence[str],
        coalition_value_fn: Callable[[Iterable[str]], float],
        *,
        mc_samples: int = 240,
        seed: int = 36,
    ) -> Dict[str, Any]:
        names = list(dict.fromkeys(str(a) for a in agents))
        n = len(names)
        if n == 0:
            return {"shapley_values": {}, "efficiency_sum": 0.0, "method": "EMPTY", "is_authorization_grant": False}

        phi: Dict[str, float] = {a: 0.0 for a in names}
        base_v = float(coalition_value_fn([]))
        if not math.isfinite(base_v):
            raise ValueError("non_finite_coalition_value")
        cache: Dict[frozenset[str], float] = {frozenset(): base_v}

        def val_of(subset: frozenset[str]) -> float:
            if subset not in cache:
                v = float(coalition_value_fn(subset))
                if not math.isfinite(v):
                    raise ValueError("non_finite_coalition_value")
                cache[subset] = v
            return cache[subset]

        if n <= 8:
            method = "EXACT_SHAPLEY"
            fact_n = math.factorial(n)
            for i_idx, agent in enumerate(names):
                others = [a for j, a in enumerate(names) if j != i_idx]
                acc = 0.0
                for size in range(len(others) + 1):
                    weight = math.factorial(size) * math.factorial(n - size - 1) / fact_n
                    for comb in itertools.combinations(others, size):
                        s = frozenset(comb)
                        acc += weight * (val_of(s | {agent}) - val_of(s))
                phi[agent] = round(acc, 6)
        else:
            method = "MONTE_CARLO_PERMUTATION"
            rng = random.Random(seed)
            samples = max(40, int(mc_samples))
            for _ in range(samples):
                perm = names[:]
                rng.shuffle(perm)
                cur: set[str] = set()
                prev_v = val_of(frozenset())
                for ag in perm:
                    cur.add(ag)
                    nxt_v = val_of(frozenset(cur))
                    phi[ag] += (nxt_v - prev_v) / float(samples)
                    prev_v = nxt_v
            phi = {k: round(v, 6) for k, v in phi.items()}

        grand_val = val_of(frozenset(names))
        return {
            "shapley_values": phi,
            "grand_coalition_value": round(grand_val, 6),
            "efficiency_sum": round(sum(phi.values()), 6),
            "method": method,
            "is_authorization_grant": False,
        }
