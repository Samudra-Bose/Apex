"""V38 Empirical-Bayes Hierarchical Pooling & Autonomous Adversarial Red-Team Critic.

Pure stdlib hierarchical statistics & adversarial stress-testing (`is_authorization_grant = False`):
- EmpiricalBayesHierarchicalPooler: James-Stein / Beta-Binomial Empirical Bayes shrinkage
  borrowing statistical strength across related capability families using global mean
  and between-family heterogeneity variance tau^2.
- AdversarialRedTeamCritic: Stress-tests candidate plans across worst-case confidence shock,
  single-point failure cascade, and budget compression; vetoes fragile plans cleanly.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Tuple


class EmpiricalBayesHierarchicalPooler:
    """James-Stein / Empirical-Bayes shrinkage across capability family success rates."""

    @staticmethod
    def pool(family_stats: Mapping[str, Tuple[int, int]]) -> Dict[str, Any]:
        if not family_stats:
            raise ValueError("empty_family_stats")
        parsed: Dict[str, Tuple[int, int, float]] = {}
        rates: List[float] = []
        for name, pair in family_stats.items():
            succ, trials = int(pair[0]), int(pair[1])
            if trials <= 0 or succ < 0 or succ > trials:
                raise ValueError(f"invalid_binomial_counts:{name}")
            p_i = succ / float(trials)
            parsed[str(name)] = (succ, trials, p_i)
            rates.append(p_i)

        mu_global = sum(rates) / float(len(rates))
        k = len(rates)
        if k > 1:
            emp_var = sum((r - mu_global) ** 2 for r in rates) / float(k - 1)
            mean_within = sum(
                max(1e-6, r * (1.0 - r)) / float(parsed[name][1])
                for name, (_, _, r) in parsed.items()
            ) / float(k)
            tau2 = max(1e-4, emp_var - mean_within)
        else:
            tau2 = 0.05

        pooled: Dict[str, Dict[str, float]] = {}
        for name, (succ, trials, p_i) in parsed.items():
            var_i = max(1e-6, (p_i * (1.0 - p_i)) / float(trials)) if trials > 1 else 0.25
            weight_data = tau2 / (tau2 + var_i)
            shrunk = weight_data * p_i + (1.0 - weight_data) * mu_global
            pooled[name] = {
                "empirical_rate": round(p_i, 6),
                "shrunk_posterior_mean": round(shrunk, 6),
                "shrinkage_weight_toward_global": round(1.0 - weight_data, 6),
                "trials": float(trials),
            }

        return {
            "global_mean": round(mu_global, 6),
            "between_family_tau2": round(tau2, 6),
            "families": pooled,
            "is_authorization_grant": False,
        }


class AdversarialRedTeamCritic:
    """Autonomous stress-tester checking candidate plan margin under 3 worst-case shocks."""

    @staticmethod
    def evaluate(
        *,
        base_confidence: float,
        dependency_count: int,
        budget_utilization: float,
        reversible: bool,
        min_robust_margin: float = 0.25,
    ) -> Dict[str, Any]:
        conf = max(0.0, min(1.0, float(base_confidence)))
        deps = max(0, int(dependency_count))
        util = max(0.0, min(1.0, float(budget_utilization)))
        if not (math.isfinite(conf) and math.isfinite(util)):
            raise ValueError("non_finite_red_team_inputs")

        # Scenario 1: -0.20 adversarial confidence shock
        s_conf_shock = conf - 0.20
        # Scenario 2: cascading dependency risk penalty (0.04 per unhedged dependency, capped at 0.35)
        s_dep_failure = conf - min(0.35, 0.04 * deps) - (0.15 if not reversible else 0.0)
        # Scenario 3: 30% resource/budget tightening
        s_budget_squeeze = conf - max(0.0, (util - 0.50) * 0.45)

        worst_case = min(s_conf_shock, s_dep_failure, s_budget_squeeze)
        fragile = worst_case < float(min_robust_margin)
        return {
            "passed": not fragile,
            "verdict": "BLOCKED_FRAGILE_UNDER_STRESS" if fragile else "ROBUST_UNDER_ADVERSARIAL_STRESS",
            "worst_case_margin": round(worst_case, 6),
            "scenarios": {
                "confidence_shock": round(s_conf_shock, 6),
                "dependency_cascade": round(s_dep_failure, 6),
                "budget_squeeze": round(s_budget_squeeze, 6),
            },
            "is_authorization_grant": False,
        }
