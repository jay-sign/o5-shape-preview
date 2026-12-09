"""Evolve slimes: species-protected mu+lambda over the morphology and the muscle clock."""
from __future__ import annotations

import multiprocessing as mp
import sys
from dataclasses import dataclass, field

import numpy as np

from . import engine as E

_C = None


def _init(course):
    global _C
    _C = course


def _eval(g):
    r = E.simulate(g, _C)
    return r["fitness"], r["progress"], r["finished"], r["time"]


@dataclass
class SlimeStudy:
    course: E.Course
    params: dict
    creatures: dict = field(default_factory=dict)
    generations: list = field(default_factory=list)
    champion: int = -1

    def lineage(self, cid):
        out = []
        while cid is not None and cid >= 0:
            out.append(cid)
            cid = self.creatures[cid]["parent"]
        return out[::-1]


def evolve_slimes(generations=200, population=96, seed=7, course=None, top_k=8, workers=2, progress=None, check=None, seeds=None) -> SlimeStudy:
    rng = np.random.default_rng(seed)
    course = course or E.build_sdf(E.make_course())
    if course.sdf is None:
        E.build_sdf(course)
    study = SlimeStudy(course=course, params=dict(generations=generations, population=population, seed=seed, top_k=top_k))
    ctx = mp.get_context("spawn" if sys.platform == "win32" else "fork")
    pool = ctx.Pool(workers, initializer=_init, initargs=(course,)) if workers > 1 else None
    if not pool:
        _init(course)
    nid = 0
    record = 0.0

    def new(g, parent, gen):
        nonlocal nid
        study.creatures[nid] = dict(genome=g, parent=parent, gen=gen, species=E.species_of(g), fitness=0.0, progress=0.0, finished=False, cells=E.n_cells(g))
        nid += 1
        return nid - 1

    def score(ids):
        gs = [study.creatures[i]["genome"] for i in ids]
        res = pool.map(_eval, gs, chunksize=2) if pool else [_eval(g) for g in gs]
        for i, (f, p, fin, t) in zip(ids, res):
            c = study.creatures[i]
            c["fitness"], c["progress"], c["finished"] = float(f), float(p), bool(fin)

    if seeds:
        pop = [new(E.copy_g(g), None, 0) for g in seeds[:population]]
        while len(pop) < population:
            pop.append(new(E.mutate(seeds[int(rng.integers(len(seeds)))], rng, 1.0), None, 0))
    else:
        pop = [new(E.random_genome(rng), None, 0) for _ in range(population)]
    for gen in range(generations):
        if gen:
            elites = []
            for sp in range(5):
                m = sorted([i for i in cur if study.creatures[i]["species"] == sp], key=lambda i: -study.creatures[i]["fitness"])
                elites += m[:2]
            elites = sorted(set(elites), key=lambda i: -study.creatures[i]["fitness"])[: population // 4]
            nxt = list(elites)
            kids = []
            while len(nxt) + len(kids) < population - 3:
                def pick():
                    cand = rng.choice(cur, 3)
                    return max(cand, key=lambda i: study.creatures[i]["fitness"])
                a = pick()
                ga = study.creatures[a]["genome"]
                if rng.random() < 0.22:
                    b = pick()
                    g = E.crossover(ga, study.creatures[b]["genome"], rng)
                    g = E.mutate(g, rng, 0.5)
                else:
                    g = E.mutate(ga, rng, float(rng.choice([0.5, 1.0, 1.8])))
                kids.append(new(g, int(a), gen))
            kids += [new(E.random_genome(rng), None, gen) for _ in range(3)]
            score(kids)
            cur = nxt + kids
        else:
            score(pop)
            cur = pop
        order = sorted(cur, key=lambda i: -study.creatures[i]["fitness"])
        best = study.creatures[order[0]]
        record = max(record, best["progress"])
        sp = [0] * 5
        for i in cur:
            sp[study.creatures[i]["species"]] += 1
        # the strongest of each species first, so the race shows variety
        show, seen = [], set()
        for i in order:
            s = study.creatures[i]["species"]
            if s not in seen and len(show) < 3:
                show.append(i); seen.add(s)
        for i in order:
            if i not in show and len(show) < top_k:
                show.append(i)
        show = sorted(show, key=lambda i: -study.creatures[i]["fitness"])
        study.generations.append(dict(ids=show, best=best["fitness"], mean=float(np.mean([study.creatures[i]["fitness"] for i in cur])), record=record, species=sp,
                                      progress=[study.creatures[i]["progress"] for i in show]))
        study.champion = order[0]
        if progress and (gen % 5 == 0 or gen == generations - 1):
            progress(f"generation {gen + 1}/{generations}: best {best['progress']:.2f} m, record {record:.2f} m, species {sp}")
        if check:
            check(study)
    if pool:
        pool.close()
        pool.join()
    # keep only what the page needs
    keep = set()
    for g in study.generations:
        for i in g["ids"]:
            c = i
            while c is not None and c not in keep:
                keep.add(c)
                c = study.creatures[c]["parent"]
    study.creatures = {i: c for i, c in study.creatures.items() if i in keep}
    return study
