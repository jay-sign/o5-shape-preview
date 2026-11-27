"""Studies: conditions x seeds, run in parallel, with honest uncertainty.

One run of an evolutionary system is an anecdote. A Study repeats it across seeds for each condition (for example
"evolving bodies" and "frozen bodies"), keeps a compact record of each run, and compares conditions with confidence
bands and bootstrap estimates of the difference.

    def build(seed, frozen=False):
        ...
        return pt.Experiment(...)            # mode="open"

    study = pt.Study(build, conditions={"evolving": {}, "frozen": {"frozen": True}}, seeds=range(5), steps=30000)
    study.run(workers=2)
    study.plot("cells", "cells.png")         # mean line, 95% band, thin line per seed
    print(study.compare("cells", species="Cell", window=(0.66, 1.0)))
"""
from __future__ import annotations

import multiprocessing as mp
import warnings
import pickle
import time
from typing import Callable, Dict, Iterable, Optional

import numpy as np

from . import theme

_JOB = {}


def _worker(args):
    cond, seed = args
    b = _JOB["build"]
    t0 = time.time()
    exp = b(seed=seed, **_JOB["conditions"][cond])
    sim = exp.run_open(_JOB["steps"], verbose=False)
    keep = []
    for e in sim.log:
        keep.append(dict(t=e["t"], n=dict(e["n"]), life=dict(e["life"]), morph=e["morph"], traits=e["traits"]))
    return cond, seed, dict(log=keep, births=sim.births, seconds=time.time() - t0)


class Study:
    """Run an open-ended experiment for every (condition, seed) pair and compare conditions."""

    def __init__(self, build: Callable, conditions: Dict[str, dict], seeds: Iterable[int] = range(5), steps: int = 20000,
                 epochs: Optional[list] = None, names: Optional[Dict[int, str]] = None):
        """
        build       ``build(seed=..., **condition_kwargs) -> Experiment`` (mode="open")
        conditions  ``{"label": {kwargs for build}}``
        epochs      ``[(step, "label")]`` drawn as hairlines on plots
        """
        self.build, self.conditions, self.seeds, self.steps = build, conditions, list(seeds), steps
        self.epochs = epochs or []
        self.runs: Dict[tuple, dict] = {}
        self.species: Dict[int, str] = names or {}

    # ------------------------------------------------------------------ running
    def run(self, workers: int = 2, verbose: bool = True):
        jobs = [(c, s) for s in self.seeds for c in self.conditions if (c, s) not in self.runs]
        _JOB.update(build=self.build, conditions=self.conditions, steps=self.steps)
        t0 = time.time()
        max_w = max(1, min(workers, len(jobs) or 1))
        if "fork" in mp.get_all_start_methods():
            ctx = mp.get_context("fork")
            with ctx.Pool(max_w) as pool:
                for k, (c, s, r) in enumerate(pool.imap_unordered(_worker, jobs), 1):
                    self.runs[(c, s)] = r
                    if verbose:
                        print(f"  [{k}/{len(jobs)}] {c} seed {s}  ({r['seconds']:.0f}s, {time.time() - t0:.0f}s elapsed)", flush=True)
        else:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=max_w) as ex:
                for k, (c, s, r) in enumerate(ex.map(_worker, jobs), 1):
                    self.runs[(c, s)] = r
                    if verbose:
                        print(f"  [{k}/{len(jobs)}] {c} seed {s}  ({r['seconds']:.0f}s, {time.time() - t0:.0f}s elapsed)", flush=True)
        if not self.species:
            exp = self.build(seed=self.seeds[0], **next(iter(self.conditions.values())))
            self.species = {sp.id: sp.name for sp in exp.world.species_list}
            self._colors = {sp.id: sp.color for sp in exp.world.species_list}
        return self

    def save(self, path: str):
        with open(path, "wb") as f:
            pickle.dump(dict(runs=self.runs, conditions=self.conditions, seeds=self.seeds, steps=self.steps, epochs=self.epochs,
                             species=self.species, colors=getattr(self, "_colors", {})), f)

    @classmethod
    def load(cls, path: str) -> "Study":
        with open(path, "rb") as f:
            d = pickle.load(f)
        s = cls(None, d["conditions"], d["seeds"], d["steps"], d["epochs"], d["species"])
        s.runs, s._colors = d["runs"], d["colors"]
        return s

    # ------------------------------------------------------------------ series
    def series(self, metric: str, species) -> Dict[str, tuple]:
        """``{condition: (times, matrix[seed, time])}`` for a metric: ``cells`` (population), ``life``, or any
        morphology summary name (``speed``, ``n_spikes``, ``defense`` ...) or trait name."""
        sid = self._sid(species)
        out = {}
        for c in self.conditions:
            rows = []
            for s in self.seeds:
                r = self.runs.get((c, s))
                if not r: continue
                ts = [e["t"] for e in r["log"]]
                if metric in ("cells", "n", "population"): v = [e["n"].get(sid, np.nan) for e in r["log"]]
                elif metric == "life": v = [e["life"].get(sid) if e["life"].get(sid) is not None else np.nan for e in r["log"]]
                else: v = [(e["morph"].get(sid) or e["traits"].get(sid) or {}).get(metric, (np.nan,))[0] for e in r["log"]]
                rows.append(np.array(v, float))
            if rows:
                m = min(len(x) for x in rows)
                out[c] = (np.array(ts[:m]), np.stack([x[:m] for x in rows]))
        return out

    def _sid(self, species):
        if isinstance(species, int): return species
        for k, v in self.species.items():
            if v == species: return k
        return next(iter(self.species)) if species is None else species

    # ------------------------------------------------------------------ statistics
    @staticmethod
    def _boot(a, b, rng, n=4000):
        """Bootstrap the difference of means (a - b) across seeds."""
        a, b = np.asarray(a), np.asarray(b)
        d = [rng.choice(a, len(a)).mean() - rng.choice(b, len(b)).mean() for _ in range(n)]
        return float(a.mean() - b.mean()), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))

    def compare(self, metric: str = "cells", species=None, window=(0.66, 1.0), baseline: Optional[str] = None) -> str:
        """Summarise each condition over a window of the run (fractions of its length) and, against ``baseline``
        (default: the last condition), a bootstrap 95% interval for the difference across seeds."""
        data = self.series(metric, species)
        base = baseline or list(self.conditions)[-1]
        vals = {}
        for c, (ts, M) in data.items():
            i0, i1 = int(window[0] * M.shape[1]), max(int(window[1] * M.shape[1]), int(window[0] * M.shape[1]) + 1)
            vals[c] = np.nanmean(M[:, i0:i1], 1)
        rng = np.random.default_rng(0)
        lines = [f"{metric} ({self.species.get(self._sid(species), species)}), steps {int(window[0] * self.steps):,} to {int(window[1] * self.steps):,}, {len(self.seeds)} seeds"]
        for c, v in vals.items():
            line = f"  {c:<12} {v.mean():8.2f}   seeds: " + " ".join(f"{x:.1f}" for x in v)
            if c != base and base in vals:
                d, lo, hi = self._boot(v, vals[base], rng)
                line += f"   vs {base}: {d:+.2f} [{lo:+.2f}, {hi:+.2f}]" + ("" if lo * hi > 0 else "  (interval spans 0)")
            lines.append(line)
        return "\n".join(lines)

    # ------------------------------------------------------------------ plots
    def plot(self, metric: str = "cells", path: Optional[str] = None, *, species=None, theme_name: str = "light", title: Optional[str] = None, size=(8.4, 3.8)):
        """Mean across seeds with a 95% band, thin lines for each seed, one colour per condition. Species is a name or id; ``None`` = all."""
        from .plots import _mpl, _finish
        plt, tk = _mpl(theme_name)
        sids = [self._sid(species)] if species is not None else list(self.species)
        fig, axes = plt.subplots(1, len(sids), figsize=(size[0] * (1 if len(sids) == 1 else .75) * len(sids) ** .9, size[1]), squeeze=False)
        cond_cols = self._cond_colors(tk)
        for sid, ax in zip(sids, axes[0]):
            for c, (ts, M) in self.series(metric, sid).items():
                col = cond_cols[c]
                k = max(1, M.shape[1] // 45)
                sm_ = lambda v: np.convolve(np.pad(v, (k // 2, k - 1 - k // 2), mode="edge"), np.ones(k) / k, "valid")
                S = np.stack([sm_(r) for r in M])
                for r in S: ax.plot(ts, r, color=col, lw=.8, alpha=.28)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    m = np.nanmean(S, 0)
                    se = np.nanstd(S, 0, ddof=1) / np.sqrt(max(1, len(S))) if len(S) > 1 else np.zeros(S.shape[1])
                lo = m - 1.96 * se
                if metric in ("cells", "n", "population", "life"): lo = np.maximum(lo, 0)
                ax.fill_between(ts, lo, m + 1.96 * se, color=col, alpha=.18, lw=0)
                ax.plot(ts, m, color=col, lw=2.4)
                ax.annotate(c, (ts[-1], m[-1]), xytext=(8, 0), textcoords="offset points", color=col, fontsize=9.5, weight="bold", va="center")
            for et, el in self.epochs:
                if et > 0:
                    ax.axvline(et, color=tk["mute"], lw=.8, ls=(0, (2, 3)), alpha=.8); ax.text(et, ax.get_ylim()[1], " " + el, fontsize=8, color=tk["mute"], va="bottom")
            if metric in ("cells", "n", "population", "life"): ax.set_ylim(bottom=0)
            ax.set_title(f"{self.species.get(sid, sid)}: {metric}", fontsize=11); ax.set_xlabel("step", labelpad=6)
        fig.subplots_adjust(right=.9, wspace=.35, bottom=.24)
        fig.text(.02, .02, f"{len(self.seeds)} seeds per condition; band is the 95% interval of the mean, thin lines are single runs",
                 fontsize=7.8, color=tk["mute"])
        return _finish(fig, path)

    def _cond_colors(self, tk):
        pal = ["#2A6FDB", "#D9822B", "#2E9E6B", "#8A5CC2", "#C2475C"]
        if len(self.conditions) == 2:                      # a treatment and its control: strong colour, quiet grey
            names = list(self.conditions)
            return {names[0]: pal[0], names[1]: theme.mix(tk["mute"], tk["ink"], .25)}
        return {c: pal[i % len(pal)] for i, c in enumerate(self.conditions)}

    def plot_effects(self, metrics, path: Optional[str] = None, *, species=None, window=(0.66, 1.0), baseline=None, theme_name: str = "light"):
        """Forest plot: for each metric, how far each condition sits from the baseline (95% bootstrap interval across seeds)."""
        from .plots import _mpl, _finish
        plt, tk = _mpl(theme_name)
        base = baseline or list(self.conditions)[-1]
        others = [c for c in self.conditions if c != base]
        rng = np.random.default_rng(0)
        rows = []
        for sid in ([self._sid(species)] if species is not None else list(self.species)):
            for m in metrics:
                data = self.series(m, sid)
                if base not in data: continue
                get = lambda M: np.nanmean(M[:, int(window[0] * M.shape[1]):max(int(window[1] * M.shape[1]), int(window[0] * M.shape[1]) + 1)], 1)
                for c in others:
                    if c in data:
                        a, b = get(data[c][1]), get(data[base][1])
                        sd = np.nanstd(np.concatenate([a, b])) or 1.0
                        d, lo, hi = self._boot(a, b, rng)
                        rows.append((f"{self.species.get(sid, sid)} · {m}", d / sd, lo / sd, hi / sd))
        fig, ax = plt.subplots(figsize=(7, .42 * len(rows) + 1.4))
        ax.grid(True, axis="x"); ax.grid(False, axis="y")
        for i, (lab, d, lo, hi) in enumerate(rows[::-1]):
            sig = lo * hi > 0
            ax.plot([lo, hi], [i, i], color="#2A6FDB" if sig else tk["mute"], lw=2.4, alpha=1 if sig else .6, solid_capstyle="round")
            ax.plot([d], [i], "o", color="#2A6FDB" if sig else tk["mute"], ms=6)
            ax.text(-.01, i, lab, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=9, color=tk["ink"])
        ax.axvline(0, color=tk["ink"], lw=1); ax.set_yticks([]); ax.set_ylim(-.7, len(rows) - .3)
        ax.set_xlabel(f"difference from {base}, in units of the spread across runs", labelpad=8)
        ax.set_title("Effect of the condition", loc="left")
        fig.subplots_adjust(left=.32)
        return _finish(fig, path)
