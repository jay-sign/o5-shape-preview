"""Agent-based society: production, taxes, redistribution and a public-goods cooperation game.

Two rule sets can be run on identical populations (same seed) for a fair comparison.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np


@dataclass
class Rules:
    name: str = "baseline"
    tax_rate: float = 0.2            # flat income tax
    wealth_tax: float = 0.0          # annual-ish tax on wealth above median
    redistribution: str = "equal"    # 'equal' | 'needs' | 'none'
    public_good_mult: float = 1.6    # return on the public-goods pool
    punishment: float = 0.0          # fine imposed on defectors (peer sanction), paid to pool
    inheritance_tax: float = 0.0
    mobility: float = 0.1            # chance skill is re-drawn each generation (meritocracy)
    voting: str = "none"             # 'none' | 'majority' (majority sets next-round tax rate)


def gini(x: np.ndarray) -> float:
    x = np.sort(np.clip(x, 0, None)); n = len(x)
    if x.sum() <= 0:
        return 0.0
    return float((2 * np.arange(1, n + 1) - n - 1) @ x / (n * x.sum()))


def run(rules: Rules, n: int = 300, steps: int = 240, seed: int = 0, generation_len: int = 60) -> dict:
    rng = np.random.default_rng(seed)               # same population for any rules with same seed
    skill = rng.lognormal(0, 0.6, n)
    wealth = np.full(n, 10.0)
    coop = rng.random(n) < 0.5                       # cooperator? (strategy)
    tax = rules.tax_rate
    hist = {k: [] for k in ("gini", "mean_wealth", "median_wealth", "bottom20", "coop_rate", "output", "tax_rate")}
    for t in range(steps):
        rng_t = np.random.default_rng(seed * 10_000 + t)
        income = skill * rng_t.lognormal(0, 0.3, n) * 2.0
        # public-goods game: cooperators contribute 15% of income
        contrib = np.where(coop, 0.15 * income, 0.0)
        pool = contrib.sum() * rules.public_good_mult
        share = pool / n
        fines = np.where(~coop, rules.punishment * income * 0.15, 0.0)
        net = income - contrib + share - fines
        taxes = tax * net + rules.wealth_tax * np.clip(wealth - np.median(wealth), 0, None) * 0.01
        net_after = net - taxes
        revenue = taxes.sum() + fines.sum()
        if rules.redistribution == "equal":
            transfer = np.full(n, revenue / n)
        elif rules.redistribution == "needs":
            need = np.clip(np.median(wealth) - wealth, 0, None) + 1e-6
            transfer = revenue * need / need.sum()
        else:
            transfer = np.zeros(n)
        deadweight = 0.35 * tax ** 2                   # high taxes shrink the economy a bit
        wealth = wealth + (net_after + transfer) * (1 - deadweight) - 1.2   # living cost
        wealth = np.maximum(wealth, 0.0)
        payoff = net_after + transfer
        # imitation dynamics: copy a random better-off peer's strategy with prob ~ payoff gap
        peers = rng_t.integers(0, n, n)
        better = payoff[peers] > payoff
        switch = better & (rng_t.random(n) < np.clip((payoff[peers] - payoff) / (np.abs(payoff).mean() + 1e-9), 0, 1) * 0.3)
        coop = np.where(switch, coop[peers], coop)
        coop = np.where(rng_t.random(n) < 0.01, ~coop, coop)          # exploration noise
        if (t + 1) % generation_len == 0:
            redraw = rng_t.random(n) < rules.mobility
            skill = np.where(redraw, rng_t.lognormal(0, 0.6, n), skill)
            wealth = wealth * (1 - rules.inheritance_tax * 0.3)
        if rules.voting == "majority" and t % 30 == 29:
            below_median = (wealth < np.median(wealth)).mean()
            tax = float(np.clip(tax + (0.05 if below_median > 0.5 else -0.05), 0.0, 0.7))
        order = np.argsort(wealth)
        hist["gini"].append(gini(wealth)); hist["mean_wealth"].append(float(wealth.mean()))
        hist["median_wealth"].append(float(np.median(wealth)))
        hist["bottom20"].append(float(wealth[order[: n // 5]].mean()))
        hist["coop_rate"].append(float(coop.mean())); hist["output"].append(float(income.sum()))
        hist["tax_rate"].append(tax)
    last = slice(-20, None)
    summary = {k: float(np.mean(v[last])) for k, v in hist.items()}
    return {"rules": asdict(rules), "history": {k: np.array(v) for k, v in hist.items()}, "summary": summary,
            "final_wealth": wealth}


def replicate(rules: Rules, seeds=range(5), **kw) -> dict:
    """Run several seeds; return mean and std of each summary metric."""
    rows = [run(rules, seed=s, **kw)["summary"] for s in seeds]
    keys = rows[0].keys()
    return {k: (float(np.mean([r[k] for r in rows])), float(np.std([r[k] for r in rows]))) for k in keys}
