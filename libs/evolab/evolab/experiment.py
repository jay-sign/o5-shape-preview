"""Experiment: world + brain + selection -> trained populations you can inspect, render and play with."""
from __future__ import annotations

import math
import pickle
import sys
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

from .body import Body
from .brain import Brain, crossover
from .engine import OpenConfig, Sim
from .world import Species, World


@dataclass
class SpeciesRecord:
    success: float          # % of the species meeting every requirement
    alive: float            # % alive at the end of the generation
    helped: bool            # True when too few qualified and the closest agents were let through
    champion: np.ndarray    # genome of the top-ranked agent
    sample: np.ndarray      # 10 random genomes: what a *typical* agent looked like
    traits: Optional[dict] = None   # body trait mean/std over the whole population this generation


@dataclass
class Generation:
    gen: int
    species: dict           # species id -> SpeciesRecord

    def __getitem__(self, sp) -> SpeciesRecord:
        return self.species[sp.id if hasattr(sp, "id") else sp]


def _rank(score: np.ndarray, prefs, rng) -> np.ndarray:
    """Higher is better. Min-max normalise each measure, then weight it."""
    n = len(score)
    if not prefs or n < 2:
        return rng.random(n) * 0.01
    lo, hi = score.min(0), score.max(0)
    span = np.where(hi - lo == 0, 1, hi - lo)
    w = np.array([p.direction * p.weight for p in prefs])
    return ((score - lo) / span * w).sum(1)


class Experiment:
    """
        exp = Experiment(world, Brain(hidden=(12,)), steps=300)
        exp.train(40)
        exp.render("final.png")
    """

    def __init__(self, world: World, brain: Optional[Brain] = None, *, steps: int = 300, mutation: str = "normal",
                 help_closest: bool = True, mode: str = "generations", open: Optional[OpenConfig] = None,
                 seed: Optional[int] = None, on_step: Optional[Callable] = None, body: Optional[Body] = None,
                 world_sampler: Optional[Callable] = None, maps_per_gen: int = 1):
        if mode not in ("generations", "open"):
            raise ValueError("mode must be 'generations' or 'open'")
        if not world.species_list:
            raise ValueError("add at least one species with world.species(...)")
        self.world, self.brain = world, brain or Brain()
        if body is not None:
            self.brain.body = body
        self.steps, self.mutation, self.help_closest, self.mode = steps, mutation, help_closest, mode
        self.open = open or OpenConfig()
        if mode == "open" and not world.energy:
            world.energy = True
        self.on_step = on_step      # called as on_step(sim) after every step: move food, flip walls, apply events...
        self.seed = seed
        self.world_sampler, self.maps_per_gen = world_sampler, max(1, int(maps_per_gen))
        self.maps_seen = 0
        self.rng = np.random.default_rng(seed)
        self.history: list[Generation] = []
        self.population: dict = {}
        self.last_open: Optional[Sim] = None
        self._spec = None

    # ------------------------------------------------------------------ plumbing
    @property
    def spec(self):
        sp = self.brain.build(self.world)
        if self._spec is not None and self._spec.signature != sp.signature:
            self.history, self.population = [], {}          # brain changed: old genomes no longer fit
        self._spec = sp
        return sp

    def _sim(self, groups, steps=None, open_mode=False, world=None) -> Sim:
        return Sim(world or self.world, self.spec, groups, steps=steps or self.steps, mutation=self.mutation,
                   open_cfg=self.open if open_mode else None, rng=self.rng,
                   hooks=[self.on_step] if self.on_step else ())

    def _init_population(self):
        sp = self.spec
        self.population = {s.id: sp.random_genomes(s.count, self.rng) for s in self.world.species_list}

    # ------------------------------------------------------------------ training
    def train(self, generations: int = 40, *, verbose: bool = True, callback: Optional[Callable] = None):
        """Evolve for ``generations`` more generations. Returns the history list."""
        if self.mode == "open":
            raise RuntimeError("open-ended experiments don't train in generations; call run_open() instead")
        for s in self.world.species_list:
            if not s.requirements:
                print(f"note: {s.name} has no requirements, so every agent reproduces and nothing is selected.", file=sys.stderr)
        spec = self.spec
        if not self.population or any(len(self.population[s.id]) != s.count for s in self.world.species_list):
            self._init_population()
            self.history = []
        for _ in range(generations):
            groups = lambda w: [(sp, self.population[sp.id]) for sp in w.species_list]
            if self.world_sampler:                    # a fresh set of worlds every generation: no map is seen twice
                worlds = [self.world_sampler(self.rng) for _ in range(self.maps_per_gen)]
                self.maps_seen += len(worlds)
            else:
                worlds = [self.world]
            sims = [self._sim(groups(w), world=w) for w in worlds]
            for sim in sims:
                while sim.t < sim.max_steps and sim.alive_count > 0:
                    sim.step()
            self._last_sims = sims
            rec = self._evolve(sims)
            self.history.append(rec)
            if verbose: self._print(rec, generations)
            if callback: callback(rec)
        if verbose and sys.stderr.isatty(): print(file=sys.stderr)
        return self.history

    def _evolve(self, sims) -> Generation:
        """Select from one or several simulations of the same population (different maps): scores are averaged."""
        sims = sims if isinstance(sims, (list, tuple)) else [sims]
        sim = sims[0]
        rec = {}
        for s in self.world.species_list:
            js = [m.judge(m.world.species_list[[q.id for q in m.world.species_list].index(s.id)]) for m in sims]
            idx = js[0]["idx"]
            ok_each = np.stack([j["ok"] for j in js])
            ok = ok_each.mean(0) >= 0.5 if len(js) > 1 else ok_each[0]
            viol = np.mean([j["viol"] for j in js], 0); score = np.mean([j["score"] for j in js], 0)
            rank = _rank(score, s.preferences, self.rng)
            good = np.flatnonzero(ok)
            good = good[np.argsort(-rank[good], kind="stable")]
            bad = np.flatnonzero(~ok)
            bad = bad[np.lexsort((-rank[bad], viol[bad]))]
            n = s.count
            need = max(6, math.ceil(n * 0.25)) if self.help_closest else 2
            pool, helped = list(good), False
            if len(pool) < need:
                helped = True
                pool += list(bad[:need - len(pool)])
            G = sim.G[idx]
            top = max(3, math.ceil(len(pool) * 0.35))
            elite = G[pool[:2]]
            k = n - len(elite)
            a = G[np.array(pool[:top])[self.rng.integers(0, min(top, len(pool)), k)]]
            b = G[np.array(pool[:top])[self.rng.integers(0, min(top, len(pool)), k)]]
            kids = self.spec.mutate(crossover(a, b, self.rng), self.rng, self.mutation)
            self.population[s.id] = np.concatenate([elite, kids])[:n].astype(np.float32)
            rec[s.id] = SpeciesRecord(
                success=float(ok_each.mean() * 100), alive=float(np.mean([m.alive[idx].mean() for m in sims]) * 100), helped=helped,
                champion=G[pool[0]].copy(), sample=G[self.rng.integers(0, len(idx), 10)].copy(),
                traits=self._trait_stats(sim, idx))
        return Generation(len(self.history) + 1, rec)

    def _trait_stats(self, sim, idx):
        if not self.spec.n_genes:
            return None
        return {t.name: (float(sim.ph[idx, j].mean()), float(sim.ph[idx, j].std())) for j, t in enumerate(self.spec.body.traits)}

    def _print(self, rec: Generation, total: int):
        bars = "▁▂▃▄▅▆▇█"
        parts = []
        for s in self.world.species_list:
            if not s.requirements: continue
            ys = [g[s].success for g in self.history][-24:]
            spark = "".join(bars[min(7, int(v / 100 * 8))] for v in ys)
            parts.append(f"{s.name}  {spark:<24} {ys[-1]:3.0f}%")
        line = f"  gen {rec.gen:>3}   " + "     ".join(parts)
        if sys.stderr.isatty():
            sys.stderr.write("\r" + line + "   "); sys.stderr.flush()
        elif rec.gen % 10 == 0 or rec.gen == 1:
            print(line, file=sys.stderr)

    # ------------------------------------------------------------------ using trained brains
    def champions(self, gen: int = -1) -> dict:
        """The top genome per species at a generation (``-1`` = last)."""
        if not self.history:
            raise RuntimeError("train first")
        return {s: self.history[gen][s].champion for s in self.world.species_list}

    def simulate(self, gen: Optional[int] = -1, *, agents: Optional[int] = None, steps: Optional[int] = None,
                 source: str = "champion") -> Sim:
        """A fresh run of the world with trained brains (``gen=None`` for untrained).

        ``source``: ``"champion"`` clones the best brain, ``"typical"`` samples ordinary agents,
        ``"population"`` uses the live population from the last generation.
        """
        groups = []
        for s in self.world.species_list:
            n = agents or s.count
            if gen is None or not self.history:
                g = self.spec.random_genomes(n, self.rng)
            elif source == "champion":
                g = np.repeat(self.history[gen][s].champion[None], n, 0)
                g = np.concatenate([g[:1], self.spec.mutate(g[1:], self.rng, "gentle")]) if n > 1 else g
            elif source == "typical":
                smp = self.history[gen][s].sample
                g = smp[self.rng.integers(0, len(smp), n)]
            elif source == "population":
                pop = self.population[s.id]; g = pop[self.rng.integers(0, len(pop), n)]
            else:
                raise ValueError(source)
            groups.append((s, g))
        return self._sim(groups, steps)

    def evaluate(self, gen: Optional[int] = -1, *, agents: int = 40, steps: Optional[int] = None,
                 source: str = "typical") -> dict:
        """% of agents meeting their species' requirements, per species, for a given generation."""
        sim = self.simulate(gen, agents=agents, steps=steps, source=source)
        while sim.t < sim.max_steps and sim.alive_count > 0:
            sim.step()
        return {s.name: float(sim.judge(s)["ok"].mean() * 100) for s in self.world.species_list if s.requirements}

    def evaluate_maps(self, worlds, gen: Optional[int] = -1, *, source: str = "champion", agents: Optional[int] = None,
                      steps: Optional[int] = None, species=None) -> list:
        """Run the same brains on many different worlds. Returns, per world, the % of agents meeting the requirements."""
        sp = species or self.world.species_list[0]
        out = []
        for w in worlds:
            n = agents or sp.count
            if gen is None or not self.history: g = self.spec.random_genomes(n, self.rng)
            elif source == "champion": g = np.repeat(self.history[gen][sp].champion[None], n, 0)
            elif source == "population": g = self.population[sp.id][:n]
            else: g = self.history[gen][sp].sample[self.rng.integers(0, len(self.history[gen][sp].sample), n)]
            wsp = [q for q in w.species_list if q.id == sp.id][0]
            sim = self._sim([(wsp, g)], steps, world=w)
            while sim.t < sim.max_steps and sim.alive_count > 0: sim.step()
            out.append(float(sim.judge(wsp)["ok"].mean() * 100))
        return out

    def benchmark(self, *, agents: int = 40, points: int = 4) -> dict:
        """Untrained vs. typical agents across training vs. the final champions."""
        out = {"untrained": self.evaluate(None, agents=agents)}
        if self.history:
            n = len(self.history)
            for i in sorted(set(int(round(k)) for k in np.linspace(0, n - 1, points))):
                out[f"gen {i + 1}"] = self.evaluate(i, agents=agents)
            out["champions"] = self.evaluate(-1, agents=agents, source="champion")
        return out

    # ------------------------------------------------------------------ open-ended mode
    def run_open(self, steps: int = 20000, *, sim: Optional[Sim] = None, verbose: bool = True) -> Sim:
        """Continuous world: agents eat, reproduce when well fed, and die. Returns the Sim (see ``sim.log``)."""
        if self.mode != "open":
            raise RuntimeError("create the Experiment with mode='open'")
        sim = sim or self.last_open or self._sim([(s, self.spec.random_genomes(s.count, self.rng)) for s in self.world.species_list],
                                                 steps=10 ** 9, open_mode=True)
        for i in range(steps):
            sim.step()
            if verbose and i % 1000 == 999:
                sys.stderr.write(f"\r  step {sim.t:>6}  " + "  ".join(f"{s.name} {sim.log[-1]['n'][s.id]:>3}" for s in self.world.species_list) + "   ")
        if verbose: print(file=sys.stderr)
        self.last_open = sim
        return sim

    # ------------------------------------------------------------------ persistence
    def save(self, path: str):
        with open(path, "wb") as f:
            pickle.dump(dict(history=self.history, population=self.population, world=self.world, brain=self.brain,
                             steps=self.steps, mutation=self.mutation, help=self.help_closest, mode=self.mode, open=self.open), f)

    @classmethod
    def load(cls, path: str) -> "Experiment":
        with open(path, "rb") as f:
            d = pickle.load(f)
        e = cls(d["world"], d["brain"], steps=d["steps"], mutation=d["mutation"], help_closest=d["help"], mode=d["mode"], open=d["open"])
        e.history, e.population = d["history"], d["population"]
        e._spec = e.brain.build(e.world)
        return e

    # ------------------------------------------------------------------ visuals (thin wrappers)
    def render(self, path: Optional[str] = None, gen: Optional[int] = -1, *, steps: int = 120, **kw):
        from .render import render_sim
        sim = self.simulate(gen)
        for _ in range(steps): sim.step()
        return render_sim(sim, path, **kw)

    def gif(self, path: str, gen: Optional[int] = -1, *, steps: Optional[int] = None, every: Optional[int] = None, **kw):
        from .render import record_gif
        return record_gif(self.simulate(gen), path, steps=steps, every=every, **kw)

    def mp4(self, path: str, gen: Optional[int] = -1, *, steps: Optional[int] = None, every: Optional[int] = None, fps: int = 24, **kw):
        from .render import record_mp4
        return record_mp4(self.simulate(gen), path, steps=steps, every=every, fps=fps, **kw)

    def generations_frames(self, *, early_steps: int = 96, title: str = "", **kw) -> list:
        """Render a smooth multi-generation sequence: early/mid snapshots followed by the full final champion run."""
        from .render import render_sim_frames
        if not self.history or len(self.history) < 2:
            return render_sim_frames(self.simulate(-1), steps=None if not self.open_cfg else 300,
                                     title=title or None, subtitle="Final generation rollout", **kw)
        n = len(self.history)
        picks = [None]
        if n >= 4:
            picks.append(n // 2)
        picks.append(n - 1)
        seen, frames = set(), []
        for g in picks:
            key = -1 if g is None else g
            if key in seen:
                continue
            seen.add(key)
            is_final = (g == n - 1)
            gen_label = "Untrained (Gen 0)" if g is None else (f"Final Champion (Gen {n})" if is_final else f"Generation {g + 1}/{n}")
            if g is not None:
                recs = self.history[g]
                pcts = [f"{sp.name} {recs.species[sp.id].success:.0f}%" for sp in self.world.species_list if sp.id in recs.species]
                sub = f"{gen_label} - {', '.join(pcts)}" if pcts else gen_label
            else:
                sub = gen_label
            sim = self.simulate(g)
            seg = render_sim_frames(
                sim,
                steps=None if is_final else early_steps,
                every=None if is_final else 2,
                title=title or "Evolution over generations",
                subtitle=sub,
                **kw,
            )
            frames.extend(seg)
        return frames

    def replay(self, path: str, gen: Optional[int] = -1, *, steps: Optional[int] = None, every: Optional[int] = None, **kw):
        from .playground import export_replay
        return export_replay(self.simulate(gen), path, steps=steps, every=every, **kw)

    def plot_progress(self, path: Optional[str] = None, **kw):
        from .plots import plot_progress
        return plot_progress(self, path, **kw)

    def plot_brain(self, path: Optional[str] = None, gen: int = -1, species: Optional[Species] = None, **kw):
        from .plots import plot_brain
        return plot_brain(self, path, gen, species, **kw)

    def plot_open(self, path: Optional[str] = None, **kw):
        from .plots import plot_open
        return plot_open(self, path, **kw)

    def report(self, path: Optional[str] = None, **kw):
        """A single image: the world, the learning curve, what the brain attends to, and the before/after."""
        from .plots import report
        return report(self, path, **kw)

    def plot_traits(self, path: Optional[str] = None, **kw):
        """Mean ± sd of every body trait over the run."""
        from .plots import plot_traits
        return plot_traits(self, path, **kw)

    def portrait(self, path: Optional[str] = None, **kw):
        """The median individual at several moments, drawn from its genes: see the bodies evolve."""
        from .plots import plot_portrait
        return plot_portrait(self, path, **kw)

    def gallery(self, path: Optional[str] = None, **kw):
        """Real individuals, founders vs evolved, drawn from their genomes (morphology bodies)."""
        from .plots import plot_gallery
        return plot_gallery(self, path, **kw)

    def plot_organs(self, path: Optional[str] = None, **kw):
        """Organ counts and the abilities they add up to, over time."""
        from .plots import plot_organs
        return plot_organs(self, path, **kw)

    def plot_tradeoffs(self, path: Optional[str] = None, **kw):
        """Morphospace scatter (default speed vs defence), coloured by time."""
        from .plots import plot_tradeoffs
        return plot_tradeoffs(self, path, **kw)

    def plot_lineages(self, path: Optional[str] = None, **kw):
        """Muller-style plot of descent: which founders' families took over."""
        from .plots import plot_lineages
        return plot_lineages(self, path, **kw)

    def lab_report(self, path: str, **kw):
        """One self-contained HTML report for an open-ended run: numbers, changes, timeline, bodies, lineages, replay."""
        from .labreport import lab_report
        return lab_report(self, path, **kw)

    def plot_genotype(self, genome=None, species=None, path: Optional[str] = None, **kw):
        """One agent decoded: genes -> body -> trade-offs."""
        from .plots import plot_genotype
        return plot_genotype(self, genome, species, path, **kw)

    def playground(self, **kw):
        from .playground import serve
        return serve(self, **kw)
