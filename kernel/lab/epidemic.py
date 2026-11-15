"""Outbreak models: compartmental SEIR, a contact-network agent model, and curve fitting."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import least_squares


@dataclass
class SEIRParams:
    beta: float = 0.5          # transmissions per infectious person per day
    sigma: float = 1 / 3.0     # 1 / latent period (days)
    gamma: float = 1 / 5.0     # 1 / infectious period (days)
    n: float = 100_000.0
    i0: float = 10.0
    e0: float = 0.0
    ifr: float = 0.005         # infection fatality ratio

    @property
    def r0(self) -> float:
        return self.beta / self.gamma


def seir(params: SEIRParams, days: int = 180, beta_of_t: Callable[[float], float] | None = None,
         vaccinated_frac: float = 0.0, dt_out: float = 1.0) -> dict:
    """Deterministic SEIR. `beta_of_t` lets interventions change transmission over time."""
    n = params.n
    s0 = n * (1 - vaccinated_frac) - params.i0 - params.e0
    y0 = [max(s0, 0.0), params.e0, params.i0, n - max(s0, 0.0) - params.e0 - params.i0]

    def rhs(t, y):
        s, e, i, r = y
        b = beta_of_t(t) if beta_of_t else params.beta
        inf = b * s * i / n
        return [-inf, inf - params.sigma * e, params.sigma * e - params.gamma * i, params.gamma * i]

    t = np.arange(0, days + dt_out, dt_out)
    sol = solve_ivp(rhs, (0, days), y0, t_eval=t, rtol=1e-6, atol=1e-6, max_step=1.0)
    s, e, i, r = sol.y
    return _summarize(sol.t, s, e, i, r, params)


def _summarize(t, s, e, i, r, params: SEIRParams) -> dict:
    n = params.n
    # people who were vaccinated up-front start in R and must not be counted as infected
    infected = float(s[0] - s[-1] + params.e0 + params.i0)
    attack = infected / n
    peak_idx = int(np.argmax(i))
    return {
        "t": t, "S": s, "E": e, "I": i, "R": r,
        "peak_infectious": float(i[peak_idx]),
        "peak_day": float(t[peak_idx]),
        "attack_rate": attack,
        "total_infected": infected,
        "deaths": infected * params.ifr,
        "r0": params.r0,
    }


def intervention_beta(params: SEIRParams, kind: str, start_day: float, strength: float,
                      duration: float | None = None) -> Callable[[float], float]:
    """Piecewise transmission multiplier. strength = fractional reduction (0..1)."""
    base = params.beta
    end = start_day + duration if duration else float("inf")

    def beta_of_t(t: float) -> float:
        return base * (1 - strength) if start_day <= t < end else base
    beta_of_t.kind = kind  # type: ignore[attr-defined]
    return beta_of_t


def fit_curve(observed: np.ndarray, base: SEIRParams, days: int | None = None,
              fit: tuple[str, ...] = ("beta", "i0")) -> dict:
    """Inverse problem: find parameters so the model's daily new infections match `observed`."""
    observed = np.asarray(observed, float)
    days = days or len(observed)

    def model_curve(theta):
        p = SEIRParams(**{**base.__dict__})
        for name, val in zip(fit, theta):
            setattr(p, name, float(val))
        out = seir(p, days=days)
        # prevalence of infectious people, sampled at daily resolution
        return out["I"][: len(observed)]

    x0 = np.array([getattr(base, f) for f in fit], float)
    lo = np.array([{"beta": 0.01, "i0": 0.1, "gamma": 0.02, "sigma": 0.05}.get(f, 1e-6) for f in fit])
    hi = np.array([{"beta": 5.0, "i0": base.n * 0.05, "gamma": 1.0, "sigma": 2.0}.get(f, 1e9) for f in fit])
    scale = np.maximum(observed.max(), 1.0)
    res = least_squares(lambda th: (model_curve(th) - observed) / scale, x0, bounds=(lo, hi))
    fitted = {f: float(v) for f, v in zip(fit, res.x)}
    p = SEIRParams(**{**base.__dict__, **fitted})
    pred = model_curve(res.x)
    ss_res = float(np.sum((observed - pred) ** 2))
    ss_tot = float(np.sum((observed - observed.mean()) ** 2)) or 1.0
    # approximate 95% interval from the Jacobian
    ci = {}
    try:
        jtj = res.jac.T @ res.jac
        cov = np.linalg.inv(jtj) * (2 * res.cost / max(len(observed) - len(fit), 1))
        se = np.sqrt(np.diag(cov))
        for f, v, s_ in zip(fit, res.x, se):
            ci[f] = (float(v - 1.96 * s_), float(v + 1.96 * s_))
    except np.linalg.LinAlgError:
        pass
    return {"params": fitted, "r0": p.r0, "r2": 1 - ss_res / ss_tot, "ci95": ci, "pred": pred}


@dataclass
class NetworkOutbreak:
    """Stochastic agent-based SEIR on a clustered contact network (households + workplaces + random)."""
    n: int = 2000
    seed: int = 0
    beta: float = 0.06           # per-contact per-day transmission probability
    latent_days: float = 3.0
    infectious_days: float = 5.0
    mean_degree: int = 10
    mask_effect: float = 0.0     # reduces transmission probability
    vax_frac: float = 0.0
    vax_efficacy: float = 0.9
    isolate_prob: float = 0.0    # chance a symptomatic agent self-isolates
    contact_reduction: float = 0.0
    window: tuple | None = None   # (start_day, end_day) during which mask/contact reduction apply
    adj: list = field(default_factory=list)

    def build(self):
        rng = np.random.default_rng(self.seed)
        n = self.n
        self.adj = [set() for _ in range(n)]
        # households of ~3
        order = rng.permutation(n)
        for k in range(0, n, 3):
            g = order[k:k + 3]
            for a in g:
                for b in g:
                    if a != b:
                        self.adj[a].add(int(b))
        # workplaces / schools of ~20 with sparse links
        order = rng.permutation(n)
        for k in range(0, n, 20):
            g = order[k:k + 20]
            for a in g:
                for b in rng.choice(g, size=min(4, len(g)), replace=False):
                    if a != b:
                        self.adj[a].add(int(b)); self.adj[int(b)].add(int(a))
        # long-range random contacts
        for a in range(n):
            for b in rng.integers(0, n, size=max(self.mean_degree // 5, 1)):
                if a != b:
                    self.adj[a].add(int(b)); self.adj[int(b)].add(a)
        return self

    def run(self, days: int = 120, seeds: int = 5) -> dict:
        rng = np.random.default_rng(self.seed + 1)
        if not self.adj:
            self.build()
        n = self.n
        S, E, I, R = 0, 1, 2, 3
        state = np.zeros(n, int)
        vaccinated = rng.random(n) < self.vax_frac
        for idx in rng.choice(n, size=seeds, replace=False):
            state[idx] = I
        timer = np.full(n, 1e9)
        timer[state == I] = rng.exponential(self.infectious_days, size=(state == I).sum())
        isolating = np.zeros(n, bool)
        series = {k: [] for k in "SEIR"}
        new_inf = []
        for _day in range(days):
            active = self.window is None or self.window[0] <= _day < self.window[1]
            keep = (1 - self.contact_reduction) if active else 1.0
            p_base = self.beta * ((1 - self.mask_effect) if active else 1.0)
            infectious = np.where((state == I) & ~isolating)[0]
            newly = set()
            for a in infectious:
                for b in self.adj[a]:
                    if state[b] != S or b in newly:
                        continue
                    p = p_base * keep
                    if vaccinated[b]:
                        p *= (1 - self.vax_efficacy)
                    if rng.random() < p:
                        newly.add(b)
            for b in newly:
                state[b] = E
                timer[b] = rng.exponential(self.latent_days)
            timer -= 1
            done = timer <= 0
            e_to_i = done & (state == E)
            state[e_to_i] = I
            timer[e_to_i] = rng.exponential(self.infectious_days)
            if self.isolate_prob > 0:
                isolating[e_to_i] = rng.random(e_to_i.sum()) < self.isolate_prob
            i_to_r = done & (state == I) & ~e_to_i
            state[i_to_r] = R
            isolating[i_to_r] = False
            new_inf.append(len(newly))
            for k, v in zip("SEIR", (S, E, I, R)):
                series[k].append(int((state == v).sum()))
        total = int(n - series["S"][-1])
        return {
            "series": {k: np.array(v) for k, v in series.items()},
            "new_infections": np.array(new_inf),
            "attack_rate": total / n,
            "peak_infectious": int(max(series["I"])),
            "peak_day": int(np.argmax(series["I"])),
        }
