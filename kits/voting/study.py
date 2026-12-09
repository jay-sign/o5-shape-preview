"""The experiment: many elections per society, every system on identical elections, honest numbers with error bars.

Design (why the results can be trusted):
* **Paired.** All eight systems are scored on the *same* voters, candidates and tie-breaks, so differences between
  systems carry almost none of the sampling noise that differences between separate experiments would.
* **Adaptive.** Elections are drawn in batches until every system's honest VSE has a 95% interval narrower than
  ``precision`` (or ``max_elections`` is reached). Batch ``i`` of a society always uses the same random stream, so a run
  is reproducible and stopping earlier or later only adds or removes whole batches.
* **Fresh societies.** Each election jitters the blocs (positions, spreads, shares) and re-draws voters and candidates.
* **Measured, not assumed.** VSE (Voter Satisfaction Efficiency) is the ratio of sums of
  ``(utility of winner - utility of a random candidate)`` to ``(utility of the best candidate - utility of a random
  candidate)``: 0% is as good as drawing a name from a hat, 100% is always electing the candidate who makes the
  electorate happiest. Its standard error is the delta-method error of that ratio.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from . import systems as S
from .electorate import Electorate, UTILITY_MODELS, sample_batch, utilities

Z95 = 1.959964


@dataclass
class Settings:
    voters: int = 1001
    candidates: int = 5
    utility: str = "linear"
    levels: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0)     # share of voters who vote tactically
    headline_level: float = 0.25                          # the "realistic mix" the headline numbers use
    stress_level: float = 1.0                             # everybody votes tactically: the manipulation stress test
    min_elections: int = 400
    max_elections: int = 3000
    batch: int = 100
    precision: float = 0.02                               # target half-width of every system's 95% interval on VSE
    rank_precision: float = 0.004                         # ... and of the paired gap between the two best systems
    poll_noise: float = 0.03
    clones: bool = True
    clone_distance: float = 0.75                          # metres between a candidate and its clone
    seed: int = 0

    def check(self) -> None:
        if self.utility not in UTILITY_MODELS:
            raise ValueError(f"utility must be one of {UTILITY_MODELS}")
        if not 3 <= self.candidates <= 9 or not 51 <= self.voters <= 5001 or self.voters % 2 == 0:
            raise ValueError("use 3-9 candidates and an odd number of voters between 51 and 5001")
        if any(x not in self.levels for x in (0.0, self.headline_level, self.stress_level)):
            raise ValueError("levels must include 0 (honest), the headline level and the stress level")


@dataclass
class SocietyResult:
    name: str
    n: int = 0
    b: np.ndarray = None                      # (n,) utility of best minus random candidate
    d: dict = field(default_factory=dict)     # level -> system -> (n,) utility of winner minus random
    win: dict = field(default_factory=dict)   # level -> system -> (n,) winner index
    cw: np.ndarray = None
    cl: np.ndarray = None
    best: np.ndarray = None
    clone: dict = field(default_factory=dict)  # system -> (n,) bool violation
    halfwidth: list = field(default_factory=list)   # (elections so far, worst honest half-width)
    stopped: str = ""


# ---------------------------------------------------------------- statistics
def vse(d: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Ratio of sums and its delta-method standard error."""
    r = d.sum() / b.sum()
    n = len(d)
    se = float(np.std(d - r * b, ddof=1) / (np.sqrt(n) * b.mean())) if n > 2 else float("nan")
    return float(r), se


def vse_diff(d1: np.ndarray, d2: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """Paired difference of two systems' VSE on the same elections, with its standard error."""
    r = (d1.sum() - d2.sum()) / b.sum()
    n = len(b)
    return float(r), float(np.std((d1 - d2) - r * b, ddof=1) / (np.sqrt(n) * b.mean()))


def bootstrap_vse(d: np.ndarray, b: np.ndarray, rng: np.random.Generator, reps: int = 600) -> np.ndarray:
    """``(reps, systems)`` VSE of resampled election sets; every system sees the same resamples (paired)."""
    n = len(b)
    out = np.empty((reps, d.shape[1]))
    for i in range(reps):
        idx = rng.integers(0, n, n)
        out[i] = d[idx].sum(0) / b[idx].sum()
    return out


# ---------------------------------------------------------------- one batch of elections
def _rng(seed: int, name: str, batch: int, tag: int = 0) -> np.random.Generator:
    return np.random.default_rng([int(seed) & 0xFFFFFFFF, zlib.crc32(name.encode()), int(batch), tag])


def _distances(v: np.ndarray, c: np.ndarray) -> np.ndarray:
    return np.sqrt(((v[:, :, None, :] - c[:, None, :, :]) ** 2).sum(-1))


def run_batch(el: Electorate, st: Settings, batch_index: int, E: int | None = None, levels=None, clones=None) -> dict:
    E = E or st.batch
    levels = st.levels if levels is None else levels
    clones = st.clones if clones is None else clones
    rng = _rng(st.seed, el.name, batch_index)
    C, V = st.candidates, st.voters
    voters = sample_batch(el, rng, E, V)
    cands = sample_batch(el, rng, E, C)
    clone_of = rng.integers(0, C, E)
    clone_pos = np.clip(cands[np.arange(E), clone_of] + rng.normal(0, st.clone_distance, (E, 2)), 0, [el.width, el.height])
    tb = rng.random((E, C + 1))
    u_strat = rng.random((E, V))
    U = utilities(_distances(voters, cands), st.utility, el)
    ubar = U.mean(1)
    best_val, rand_val = ubar.max(1), ubar.mean(1)
    pw = S.pairwise(U)
    cw, cl = S.condorcet_winner_loser(pw)
    front = S.poll_leaders(U, rng, st.poll_noise)
    out = {"b": best_val - rand_val, "cw": cw, "cl": cl, "best": ubar.argmax(1), "d": {}, "win": {}}
    for lv in levels:
        f = S.Field(U, u_strat < lv, front, tb[:, :C])
        out["d"][lv], out["win"][lv] = {}, {}
        for name in S.SYSTEMS:
            w = S.winners(name, f)
            out["win"][lv][name] = w
            out["d"][lv][name] = ubar[np.arange(E), w] - rand_val
    if clones:
        U2 = utilities(_distances(voters, np.concatenate([cands, clone_pos[:, None, :]], 1)), st.utility, el)
        f2 = S.Field(U2, np.zeros((E, V), bool), front, tb)
        base = out["win"][0.0]
        out["clone"] = {}
        for name in S.SYSTEMS:
            w2, w1 = S.winners(name, f2), base[name]
            in_set = (w2 == clone_of) | (w2 == C)
            out["clone"][name] = np.where(in_set, w1 != clone_of, w2 != w1)
    return out


def _append(res: SocietyResult, bt: dict) -> None:
    cat = lambda a, b_: b_ if a is None else np.concatenate([a, b_])
    res.b, res.cw, res.cl, res.best = cat(res.b, bt["b"]), cat(res.cw, bt["cw"]), cat(res.cl, bt["cl"]), cat(res.best, bt["best"])
    for lv, per in bt["d"].items():
        for name, arr in per.items():
            res.d.setdefault(lv, {})[name] = cat(res.d.get(lv, {}).get(name), arr)
            res.win.setdefault(lv, {})[name] = cat(res.win.get(lv, {}).get(name), bt["win"][lv][name])
    for name, arr in bt.get("clone", {}).items():
        res.clone[name] = cat(res.clone.get(name), arr)
    res.n = len(res.b)


def worst_halfwidth(res: SocietyResult, level: float = 0.0) -> float:
    return max(Z95 * vse(res.d[level][s], res.b)[1] for s in S.SYSTEMS)


def top_gap_halfwidth(res: SocietyResult, level: float = 0.0) -> float:
    """95% half-width of the paired VSE gap between the two best systems (honest voters)."""
    v = sorted(((vse(res.d[level][s], res.b)[0], s) for s in S.SYSTEMS), reverse=True)
    return Z95 * vse_diff(res.d[level][v[0][1]], res.d[level][v[1][1]], res.b)[1]


def run_society(el: Electorate, st: Settings, progress: Callable[[int, int], None] | None = None,
                cancel: Callable[[], None] | None = None) -> SocietyResult:
    st.check()
    res = SocietyResult(el.name)
    i = 0
    while True:
        if cancel:
            cancel()
        _append(res, run_batch(el, st, i))
        i += 1
        hw = worst_halfwidth(res) if res.n > 30 else float("inf")
        gap = top_gap_halfwidth(res) if res.n > 30 else float("inf")
        res.halfwidth.append((res.n, hw))
        if progress:
            progress(res.n, st.max_elections)
        if res.n >= st.min_elections and hw <= st.precision and gap <= st.rank_precision:
            res.stopped = f"reached the target precision after {res.n} elections"
            break
        if res.n >= st.max_elections:
            res.stopped = (f"hit the cap of {st.max_elections} elections (worst 95% half-width {hw * 100:.1f} points, "
                           f"gap between the top two {gap * 100:.1f} points)")
            break
    return res


# ---------------------------------------------------------------- the whole study
@dataclass
class StudyResult:
    settings: Settings
    societies: dict[str, SocietyResult]
    sensitivity: dict = field(default_factory=dict)       # config label -> {system: honest VSE, ...}


def run_study(electorates: list[Electorate], st: Settings, progress=None, cancel=None) -> StudyResult:
    out = {}
    for k, el in enumerate(electorates):
        base = k / len(electorates)

        def prog(n, cap, base=base):
            if progress:
                progress(base + (min(n, cap) / cap) / len(electorates), f"{el.label or el.name}: {n} elections")
        out[el.name] = run_society(el, st, prog, cancel)
    return StudyResult(st, out)


def pooled_vse(study: StudyResult, level: float) -> dict[str, tuple[float, float]]:
    """VSE per system, society-equal-weight average, with its standard error."""
    k = len(study.societies)
    res = {}
    for s in S.SYSTEMS:
        vals = [vse(r.d[level][s], r.b) for r in study.societies.values()]
        res[s] = (float(np.mean([v[0] for v in vals])), float(np.sqrt(sum(v[1] ** 2 for v in vals)) / k))
    return res


def society_vse(study: StudyResult, level: float) -> dict[str, dict[str, float]]:
    return {n: {s: vse(r.d[level][s], r.b)[0] for s in S.SYSTEMS} for n, r in study.societies.items()}


def rank_probabilities(study: StudyResult, level: float, reps: int = 600, seed: int = 0) -> np.ndarray:
    """``(systems, ranks)``: probability each system finishes 1st, 2nd, ... in pooled VSE under resampling."""
    rng = np.random.default_rng(seed)
    pooled = None
    for r in study.societies.values():
        d = np.stack([r.d[level][s] for s in S.SYSTEMS], 1)
        bs = bootstrap_vse(d, r.b, rng, reps)
        pooled = bs if pooled is None else pooled + bs
    order = np.argsort(-pooled, 1)
    ranks = np.empty_like(order)
    np.put_along_axis(ranks, order, np.arange(len(S.SYSTEMS))[None, :].repeat(reps, 0), 1)
    return np.stack([(ranks == r).mean(0) for r in range(len(S.SYSTEMS))], 1)


def condorcet_stats(study: StudyResult, level: float = 0.0) -> dict[str, dict]:
    """Per system: Condorcet efficiency, Condorcet-loser rate, how often it elects the utilitarian best, and the CW existence rate."""
    out = {s: {"ce": [], "cl": [], "best": []} for s in S.SYSTEMS}
    exists = []
    for r in study.societies.values():
        has_cw, has_cl = r.cw >= 0, r.cl >= 0
        exists.append(float(has_cw.mean()))
        for s in S.SYSTEMS:
            w = r.win[level][s]
            out[s]["ce"].append(float((w[has_cw] == r.cw[has_cw]).mean()) if has_cw.any() else float("nan"))
            out[s]["cl"].append(float((w[has_cl] == r.cl[has_cl]).mean()) if has_cl.any() else 0.0)
            out[s]["best"].append(float((w == r.best).mean()))
    res = {s: {k: float(np.nanmean(v)) for k, v in d.items()} for s, d in out.items()}
    for s in res:
        res[s]["cw_exists"] = float(np.mean(exists))
    return res


def clone_stats(study: StudyResult) -> dict[str, float]:
    if not all(r.clone for r in study.societies.values()):
        return {}
    return {s: float(np.mean([r.clone[s].mean() for r in study.societies.values()])) for s in S.SYSTEMS}


def regret(study: StudyResult, level: float) -> dict[str, float]:
    """Mean extra 'distance' (utility units) the electorate pays compared with the best candidate; metres when utility is linear."""
    return {s: float(np.mean([(r.b - r.d[level][s]).mean() for r in study.societies.values()])) for s in S.SYSTEMS}


def agreement(study: StudyResult, level: float = 0.0) -> np.ndarray:
    """Share of elections in which two systems elect the same candidate, pooled over societies."""
    names = S.SYSTEMS
    M = np.zeros((len(names), len(names)))
    tot = 0
    for r in study.societies.values():
        W = np.stack([r.win[level][s] for s in names], 1)
        M += (W[:, :, None] == W[:, None, :]).sum(0)
        tot += len(W)
    return M / tot


# ---------------------------------------------------------------- scorecard
CRITERIA = ("vse", "vse_tactical", "vse_stress", "condorcet", "clone")
CRITERIA_LABEL = {"vse": "Voter satisfaction (honest voters)", "vse_tactical": "Satisfaction with some tactical voters",
                  "vse_stress": "Satisfaction if everyone is tactical", "condorcet": "Elects the Condorcet winner",
                  "clone": "Clone and spoiler resistance"}
CRITERIA_SHORT = {"vse": "Honest", "vse_tactical": "Some tactics", "vse_stress": "All tactical", "condorcet": "Condorcet", "clone": "Clones"}


def scorecard(study: StudyResult) -> dict[str, dict[str, float]]:
    st = study.settings
    honest, tact, stress = pooled_vse(study, 0.0), pooled_vse(study, st.headline_level), pooled_vse(study, st.stress_level)
    cs, cl = condorcet_stats(study, 0.0), clone_stats(study)
    return {s: {"vse": honest[s][0], "vse_tactical": tact[s][0], "vse_stress": stress[s][0], "condorcet": cs[s]["ce"],
                "clone": 1 - cl[s] if cl else float("nan"), "loser_rate": cs[s]["cl"]} for s in S.SYSTEMS}


def composite(card: dict, weights: dict[str, float] | None = None) -> dict[str, float]:
    w = np.array([(weights or {}).get(c, 1.0) for c in CRITERIA], float)
    w = w / w.sum()
    return {s: float(np.nansum([card[s][c] * wi for c, wi in zip(CRITERIA, w)])) for s in card}


def weight_robustness(card: dict, draws: int = 10000, seed: int = 0) -> dict[str, float]:
    """Share of random value-weightings (Dirichlet over the criteria) under which each system ranks first overall."""
    rng = np.random.default_rng(seed)
    use = [c for c in CRITERIA if not any(np.isnan(card[s][c]) for s in card)]
    M = np.array([[card[s][c] for c in use] for s in S.SYSTEMS])
    W = rng.dirichlet(np.ones(len(use)), draws)
    top = (W @ M.T).argmax(1)
    return {s: float((top == i).mean()) for i, s in enumerate(S.SYSTEMS)}


def sensitivity_grid(electorates: list[Electorate], st: Settings, utilities_=UTILITY_MODELS, candidates=(3, 5, 7),
                     elections: int = 200, progress=None, cancel=None) -> dict:
    """Honest and tactical VSE for each (utility model, candidate count): does the ranking survive other assumptions?"""
    from dataclasses import replace
    grid, total, k = {}, len(utilities_) * len(candidates), 0
    for u in utilities_:
        for c in candidates:
            cfg = replace(st, utility=u, candidates=c, levels=(0.0, st.headline_level), stress_level=st.headline_level, clones=False, min_elections=elections,
                          max_elections=elections, precision=1.0, seed=st.seed + 17)
            sub = StudyResult(cfg, {})
            for el in electorates:
                if cancel:
                    cancel()
                sub.societies[el.name] = run_society(el, cfg)
            grid[f"{u} / {c} candidates"] = {"utility": u, "candidates": c,
                                            "honest": {s: v[0] for s, v in pooled_vse(sub, 0.0).items()},
                                            "tactical": {s: v[0] for s, v in pooled_vse(sub, st.headline_level).items()}}
            k += 1
            if progress:
                progress(k / total, f"sensitivity {k}/{total}")
    return grid
