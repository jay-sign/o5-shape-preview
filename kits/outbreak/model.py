"""A SEIR epidemic over a cityflow city: agents with homes, workplaces/schools and leisure places; mixing happens in places."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

WORK_USES = ("office", "commercial", "industrial", "retail", "mixed", "civic")
LEISURE_USES = ("retail", "mixed", "commercial", "civic")
RESPONSES = ("close_schools", "close_workplaces", "lockdown", "masks", "vaccinate_hubs", "vaccinate_random", "isolate_cases")


@dataclass
class Population:
    xy_home: np.ndarray
    home: np.ndarray
    work: np.ndarray
    leisure: np.ndarray
    is_school: np.ndarray
    place_xy: np.ndarray                  # one row per building index
    n_places: int
    contacts: np.ndarray = field(default=None)     # relative number of daily contacts per agent (for targeting)


def build_population(city, n_agents: int, seed: int) -> Population:
    rng = np.random.default_rng(seed)
    bs = list(city.buildings.values())
    cent = np.array([b.centroid for b in bs])
    area = np.array([max(b.area * max(b.floors or 1, 1), 1.0) for b in bs])
    use = np.array([b.use for b in bs])
    res = np.flatnonzero(use == "residential")
    if len(res) == 0:
        res = np.flatnonzero(np.isin(use, ("mixed", "commercial")))
    if len(res) == 0:
        raise ValueError("this layout has no buildings people could live in; add residential buildings")
    work = np.flatnonzero(np.isin(use, WORK_USES))
    if len(work) == 0:
        work = res
    leis = np.flatnonzero(np.isin(use, LEISURE_USES))
    if len(leis) == 0:
        leis = work
    schools = np.flatnonzero(use == "civic")

    def pick(idx, n, power=1.0):
        w = area[idx] ** power
        return idx[rng.choice(len(idx), n, p=w / w.sum())]

    home_b = pick(res, n_agents)
    is_school = (rng.random(n_agents) < 0.2) & (len(schools) > 0)
    work_b = pick(work, n_agents, 1.3)
    if len(schools):
        work_b = np.where(is_school, pick(schools, n_agents, 1.0), work_b)
    leis_b = pick(leis, n_agents, 1.5)

    # places people mix in: neighbourhood cells (about 40 people each) for work, school and leisure; households of about 3
    lo, hi = cent.min(0), cent.max(0)
    side = float(np.sqrt(max((hi[0] - lo[0]) * (hi[1] - lo[1]), 1.0) / max(n_agents / 40.0, 1.0)))
    ncx = int((hi[0] - lo[0]) // side) + 1

    def cell_of(b_idx):
        c = ((cent[b_idx] - lo) // side).astype(int)
        return c[:, 1] * ncx + c[:, 0]
    wc, lc, hc = cell_of(work_b), cell_of(leis_b), cell_of(home_b)
    order = np.lexsort((rng.random(n_agents), hc))                  # households: chunks of 3 within a home cell
    hh = np.empty(n_agents, int)
    hh[order] = np.arange(n_agents) // 3
    n_cells = int(max(wc.max(), lc.max(), hc.max())) + 1
    n_hh = int(hh.max()) + 1
    # id spaces: households [0, n_hh), work cells next, leisure cells after (school and workplace share work cells by building type)
    work_id = n_hh + wc + np.where(is_school, n_cells, 0)
    leis_id = n_hh + 2 * n_cells + lc
    pop = Population(cent[home_b], hh, work_id, leis_id, is_school, cent, n_hh + 3 * n_cells)
    pop.contacts = (np.bincount(work_id, minlength=pop.n_places)[work_id] + np.bincount(leis_id, minlength=pop.n_places)[leis_id]).astype(float)
    return pop


def _pressure(places, state, n_places, weight):
    """Per-agent infection pressure from the infectious in the agent's place: share infectious, damped for big crowds."""
    inf = np.bincount(places[state == 2], minlength=n_places).astype(float)
    tot = np.bincount(places, minlength=n_places).astype(float)
    return weight * inf[places] / np.maximum(tot[places], 1.0) ** 0.5


def simulate(pop: Population, beta: float, days: int, seed: int, responses=(), latent_days: float = 3.0, infectious_days: float = 5.0,
             seed_cases: int = 10, record_every: int = 1) -> dict:
    rng = np.random.default_rng(seed + 1000)
    n = len(pop.home)
    state = np.zeros(n, np.int8)                  # 0 S, 1 E, 2 I, 3 R
    resp = set(responses)
    if "vaccinate_hubs" in resp or "vaccinate_random" in resp:
        k = int(0.3 * n)
        order = np.argsort(-pop.contacts) if "vaccinate_hubs" in resp else rng.permutation(n)
        state[order[:k]] = 3
    s0 = np.flatnonzero(state == 0)
    state[rng.choice(s0, min(seed_cases, len(s0)), replace=False)] = 2
    b = beta * (0.55 if "masks" in resp else 1.0)
    stay_home = np.zeros(n, bool)
    if "lockdown" in resp:
        stay_home |= rng.random(n) < 0.5
    series, frames = [], []
    detected = np.zeros(n, bool)
    for day in range(days):
        slots = []
        work_open = np.ones(n, bool)
        if "close_schools" in resp:
            work_open &= ~pop.is_school
        if "close_workplaces" in resp:
            work_open &= pop.is_school
        home_bound = stay_home | (detected & ("isolate_cases" in resp and True))
        wp = np.where(work_open & ~home_bound, pop.work, pop.home)
        lp = np.where(~home_bound, pop.leisure, pop.home)
        p = np.zeros(n)
        for places, weight in ((wp, 1.0), (lp, 0.7), (pop.home, 0.5)):
            p += _pressure(places, state, pop.n_places, weight)
        newly = (state == 0) & (rng.random(n) < 1 - np.exp(-b * p))
        prog_e = (state == 1) & (rng.random(n) < 1 / latent_days)
        prog_i = (state == 2) & (rng.random(n) < 1 / infectious_days)
        if "isolate_cases" in resp:
            detected |= (state == 2) & (rng.random(n) < 0.35)
        state[newly] = 1
        state[prog_e] = 2
        state[prog_i] = 3
        if day % record_every == 0:
            counts = np.bincount(state, minlength=4)
            series.append({"day": day, "S": int(counts[0]), "E": int(counts[1]), "I": int(counts[2]), "R": int(counts[3])})
            frames.append(np.flatnonzero(state == 2).astype(np.int32))
    sr = np.array([[r["S"], r["E"], r["I"], r["R"]] for r in series])
    peak_day = int(np.argmax(sr[:, 2]))
    vacc0 = int(0.3 * n) if ({"vaccinate_hubs", "vaccinate_random"} & resp) else 0
    return {"series": series, "peak_infectious": int(sr[:, 2].max()), "peak_day": peak_day, "attack_rate": float((n - sr[-1, 0] - vacc0) / n),
            "ever_infected": int(n - sr[-1, 0] - vacc0), "n": n, "infectious_frames": frames}


def calibrate_beta(pop: Population, r0: float, seed: int = 0, latent_days: float = 3.0, infectious_days: float = 5.0) -> float:
    """Find the per-contact rate whose early growth in this city gives R0 ~ r0 (bisection on the early reproduction number)."""
    def early_r(beta):
        vals = []
        for k in range(3):
            res = simulate(pop, beta, days=9, seed=seed + k, seed_cases=max(10, len(pop.home) // 400), latent_days=latent_days, infectious_days=infectious_days)
            sr = res["series"]
            e_end = sr[-1]["E"] + sr[-1]["I"] + sr[-1]["R"] - (sr[0]["E"] + sr[0]["I"] + sr[0]["R"])
            vals.append(e_end)
        return float(np.mean(vals))
    # target: new infections over the first 9 days ~ seeds * R0^(t/gen) with generation ~ latent + infectious/2
    gen = latent_days + infectious_days / 2
    seeds = max(10, len(pop.home) // 400)
    target = seeds * (r0 ** (9 / gen) - 1)
    lo, hi = 0.01, 12.0
    for _ in range(14):
        mid = (lo + hi) / 2
        (lo, hi) = (mid, hi) if early_r(mid) < target else (lo, mid)
    return (lo + hi) / 2
