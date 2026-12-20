"""V36 Adversarial EXP3 Bandits, PAC-Bayes Generalization Bounds & Graph Heat Diffusion.

Pure stdlib frontier statistical learning & spectral diffusion engines (`is_authorization_grant = False`):
- AdversarialEXP3Bandit: Exponential-weight algorithm for Exploration & Exploitation
  against non-stationary/adversarial rewards with importance-weighted unbiased estimators.
- PACBayesGeneralizationBound: Exact McAllester PAC-Bayes KL bound R(Q) <= R_hat(Q) +
  sqrt((KL(Q || P) + ln(2*sqrt(n)/delta)) / (2*n)) certifying out-of-sample risk.
- GraphHeatKernelDiffuser: Exp(-t L) x truncated Chebyshev/Taylor heat diffusion over an
  undirected graph Laplacian for smooth belief/risk propagation across agent topologies.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Sequence, Tuple


class AdversarialEXP3Bandit:
    """Non-stationary adversarial multi-armed bandit with importance-weighted regret control."""

    def __init__(self, arms: Sequence[str], *, gamma: float = 0.08) -> None:
        self.arms = list(dict.fromkeys(str(a) for a in arms))
        if not self.arms:
            raise ValueError("empty_exp3_arms")
        g = float(gamma)
        if not (0.0 < g <= 1.0):
            raise ValueError("exp3_gamma_must_be_in_(0,1]")
        self.gamma = g
        self._weights: Dict[str, float] = {a: 1.0 for a in self.arms}
        self._steps: int = 0

    def probabilities(self) -> Dict[str, float]:
        k = len(self.arms)
        total_w = sum(self._weights.values()) or 1.0
        return {
            a: (1.0 - self.gamma) * (self._weights[a] / total_w) + (self.gamma / k)
            for a in self.arms
        }

    def recommend(self) -> Dict[str, Any]:
        probs = self.probabilities()
        best = max(self.arms, key=lambda a: (probs[a], -self.arms.index(a)))
        return {
            "selected_arm": best,
            "probabilities": {k: round(v, 6) for k, v in probs.items()},
            "steps": self._steps,
            "is_authorization_grant": False,
        }

    def update(self, arm: str, reward_01: float, *, verified: bool = True) -> Dict[str, Any]:
        if arm not in self._weights:
            raise ValueError(f"unknown_exp3_arm:{arm}")
        r = float(reward_01)
        if not verified or not math.isfinite(r) or r < 0.0 or r > 1.0:
            return {"updated": False, "reason": "unverified_or_out_of_range_reward", "is_authorization_grant": False}

        probs = self.probabilities()
        k = len(self.arms)
        x_hat = r / max(probs[arm], 1e-12)
        self._weights[arm] *= math.exp(min(15.0, (self.gamma * x_hat) / k))
        # Re-normalize to avoid floating-point overflow across long horizons
        max_w = max(self._weights.values()) or 1.0
        if max_w > 1e6:
            self._weights = {a: w / max_w for a, w in self._weights.items()}
        self._steps += 1
        return {
            "updated": True,
            "arm": arm,
            "importance_weighted_reward": round(x_hat, 6),
            "steps": self._steps,
            "is_authorization_grant": False,
        }


class PACBayesGeneralizationBound:
    """Computes McAllester PAC-Bayes generalization upper bound for stochastic policies."""

    @staticmethod
    def compute_bound(
        posterior_probs: Sequence[float],
        prior_probs: Sequence[float],
        *,
        empirical_risk: float,
        n_samples: int,
        delta: float = 0.05,
        risk_threshold: float = 0.30,
    ) -> Dict[str, Any]:
        if len(posterior_probs) != len(prior_probs) or not posterior_probs:
            raise ValueError("mismatched_posterior_prior")
        n = int(n_samples)
        r_hat = float(empirical_risk)
        d_val = float(delta)
        if n <= 0 or not (0.0 <= r_hat <= 1.0) or not (0.0 < d_val < 1.0):
            raise ValueError("invalid_pac_bayes_hyperparameters")

        q = [max(1e-12, float(x)) for x in posterior_probs]
        p = [max(1e-12, float(y)) for y in prior_probs]
        sq, sp = sum(q), sum(p)
        q = [x / sq for x in q]
        p = [y / sp for y in p]

        kl_qp = max(0.0, sum(qi * math.log(qi / pi) for qi, pi in zip(q, p)))
        complexity_term = (kl_qp + math.log((2.0 * math.sqrt(n)) / d_val)) / (2.0 * n)
        bound = min(1.0, r_hat + math.sqrt(max(0.0, complexity_term)))
        return {
            "empirical_risk": round(r_hat, 6),
            "kl_divergence": round(kl_qp, 6),
            "pac_bayes_upper_bound": round(bound, 6),
            "certified": bool(bound <= float(risk_threshold)),
            "delta": d_val,
            "n_samples": n,
            "is_authorization_grant": False,
        }


class GraphHeatKernelDiffuser:
    """Propagates continuous node signals via heat-kernel diffusion exp(-t L) x."""

    @staticmethod
    def diffuse(
        nodes: Sequence[str],
        edges: Sequence[Tuple[str, str]],
        initial_signal: Dict[str, float],
        *,
        diffusion_time: float = 0.4,
        taylor_order: int = 10,
    ) -> Dict[str, Any]:
        node_list = list(dict.fromkeys(str(n) for n in nodes))
        n = len(node_list)
        if n == 0:
            return {"diffused_signal": {}, "is_authorization_grant": False}
        t_val = float(diffusion_time)
        if not (math.isfinite(t_val) and t_val >= 0.0):
            raise ValueError("invalid_diffusion_time")

        idx = {name: i for i, name in enumerate(node_list)}
        adj = [[0.0] * n for _ in range(n)]
        for u, v in edges:
            su, sv = str(u), str(v)
            if su in idx and sv in idx and su != sv:
                iu, iv = idx[su], idx[sv]
                adj[iu][iv] = 1.0
                adj[iv][iu] = 1.0

        deg = [sum(adj[i]) for i in range(n)]
        lap = [[deg[i] if i == j else -adj[i][j] for j in range(n)] for i in range(n)]
        x0 = [float(initial_signal.get(name, 0.0)) for name in node_list]
        if not all(math.isfinite(v) for v in x0):
            raise ValueError("non_finite_initial_signal")

        # exp(-t L) x0 = sum_{k=0}^K ((-t)^k / k!) L^k x0
        term = x0[:]
        acc = x0[:]
        for k in range(1, max(1, int(taylor_order)) + 1):
            nxt = [sum(lap[i][j] * term[j] for j in range(n)) for i in range(n)]
            scale = -t_val / float(k)
            term = [scale * v for v in nxt]
            acc = [a + b for a, b in zip(acc, term)]

        return {
            "diffused_signal": {name: round(val, 6) for name, val in zip(node_list, acc)},
            "diffusion_time": t_val,
            "is_authorization_grant": False,
        }
