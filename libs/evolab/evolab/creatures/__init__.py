"""Soft-body creatures: evolve bodies *and* brains from Python, then watch, record or play with the result.

    import petrilab as pt
    lab = pt.creatures.Lab(goal="run", grounds=["hills", "hurdles"], brain="explorer")
    lab.evolve(30)
    lab.video("evolution.mp4")           # champions of different generations racing
    lab.page("lab.html")                 # the interactive Gait Lab page
    lab.best.score("ice")                # how does the champion do somewhere new?

A creature is a 6x5 grid of square cells (gel, bone or muscle) joined by springs. Its brain is an open-loop rhythm or a
small neural network that reads senses (touch, balance, motion, height, vision, goal direction, a clock). The physics
lives in ``sim.js`` and runs under Node, in worker threads; Python only describes experiments and renders results.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence, Union

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GROUNDS = ["flat", "hills", "steps", "rubble", "sand", "ice", "slope", "hurdles", "pits"]
GOALS = {"run": "cover ground to the right", "back": "cover ground to the left", "jump": "raise the body as high as possible",
         "reach": "visit a series of flags to the left and right (needs the goal sense)"}
BRAINS = {"rhythm": "open-loop wave, no senses", "reactive": "neural net: touch, balance, motion, height",
          "rhythmic": "reactive + an internal clock", "explorer": "every sense + memory (needed for flags and tricky ground)"}
SENSES = ["touch", "tilt", "vel", "height", "vision", "goal", "clock"]


def _node_cmd() -> tuple[list[str], dict]:
    n = shutil.which("node")
    if n:
        return [n], dict(os.environ)
    for cand in (os.environ.get("O5_NODE_EXE"), sys.executable if "electron" in os.path.basename(sys.executable).lower() else None):
        if cand and os.path.isfile(cand):
            env = dict(os.environ)
            env["ELECTRON_RUN_AS_NODE"] = "1"
            return [cand], env
    raise RuntimeError("evolab.creatures needs Node.js (https://nodejs.org) or Electron runtime to execute soft-body physics.")


def _call(cmd: dict, on_progress=None) -> dict:
    argv, env = _node_cmd()
    p = subprocess.Popen([*argv, os.path.join(HERE, "_runner.js")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env)
    p.stdin.write(json.dumps(cmd)); p.stdin.close()
    result = None
    for line in p.stdout:
        line = line.strip()
        if not line:
            continue
        m = json.loads(line)
        if m["type"] == "progress" and on_progress:
            on_progress(m)
        elif m["type"] == "result":
            result = m
        elif m["type"] == "error":
            raise RuntimeError(m["message"])
    err = p.stderr.read(); p.wait()
    if result is None:
        raise RuntimeError("creature engine failed:\n" + err[-1500:])
    return result


@dataclass
class Ground:
    """A named terrain, optionally sculpted: ``Ground("hills", seed=2, sculpt=[(20, 1.2, 3)])`` raises a bump 1.2 high at x=20."""
    name: str = "flat"
    seed: int = 1
    sculpt: Sequence = ()
    friction: Optional[float] = None
    drag: Optional[float] = None

    def to_json(self) -> dict:
        d = {"name": self.name, "seed": self.seed, "sculpt": [list(s) for s in self.sculpt]}
        if self.friction is not None:
            d["mu"] = self.friction
        if self.drag is not None:
            d["drag"] = self.drag
        return d

    def __str__(self):
        return self.name


def _ground(g) -> Ground:
    if isinstance(g, Ground):
        return g
    if isinstance(g, str):
        if g not in GROUNDS:
            raise ValueError(f"unknown ground {g!r}; choose from {GROUNDS} or build a Ground(...)")
        return Ground(g)
    if isinstance(g, dict):
        return Ground(**g)
    raise TypeError("ground must be a name, a dict or a Ground")


def brain_spec(brain: Union[str, dict]) -> Union[str, dict]:
    """A preset name (``rhythm``, ``reactive``, ``rhythmic``, ``explorer``) or a custom spec ``dict(hidden=12, outputs=5, memory=True, senses=[...])``."""
    if isinstance(brain, str):
        if brain not in BRAINS:
            raise ValueError(f"unknown brain {brain!r}; choose from {list(BRAINS)} or pass a dict")
        return brain
    b = dict(brain)
    senses = set(b.get("senses", SENSES))
    bad = senses - set(SENSES)
    if bad:
        raise ValueError(f"unknown senses {sorted(bad)}; choose from {SENSES}")
    return {"type": "nn", "h": int(b.get("hidden", 8)), "k": int(b.get("outputs", 4)), "rec": bool(b.get("memory", False)),
            "sens": {s: int(s in senses) for s in SENSES}}


@dataclass
class Rollout:
    """A recorded run: node positions for every frame, the cells they belong to, and the ground it ran on."""
    data: dict

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, default=None):
        return self.data.get(k, default)

    @property
    def score(self) -> float:
        return self.data["score"]

    @property
    def distance(self) -> float:
        return self.data["progress"]

    @property
    def frames(self) -> int:
        return len(self.data["frames"])


@dataclass
class Creature:
    """One evolved body and brain (plain JSON underneath, so it can be saved and shared)."""
    genome: dict
    fitness: float = float("nan")
    gen: int = 0
    goal: str = "run"
    secs: float = 8.0
    gravity: float = 9.8
    friction: float = 1.0

    @property
    def brain(self) -> str:
        sp = self.genome.get("spec", {})
        return "rhythm (open loop)" if sp.get("type") == "cpg" else f"neural net, {sp.get('h')} hidden{' + memory' if sp.get('rec') else ''}"

    @property
    def cells(self) -> np.ndarray:
        return np.array(self.genome["cells"]).reshape(5, 6)

    def ascii(self) -> str:
        return "\n".join("".join(" gbm"[v] for v in row) for row in self.cells)  # g=gel b=bone m=muscle

    def rollout(self, ground="flat", secs: Optional[float] = None, goal: Optional[str] = None, fps: int = 30, view=(-4, 140)) -> Rollout:
        r = _call({"cmd": "rollout", "genome": self.genome, "ground": _ground(ground).to_json(), "goal": goal or self.goal, "secs": secs or self.secs,
                   "grav": self.gravity, "fric": self.friction, "fps": fps, "view": list(view)})
        return Rollout(r)

    def score(self, ground="flat", secs: Optional[float] = None) -> float:
        return self.rollout(ground, secs).score

    def scores(self, grounds: Iterable, secs: Optional[float] = None) -> dict:
        gs = [_ground(g) for g in grounds]
        r = _call({"cmd": "score", "genomes": [self.genome], "grounds": [g.to_json() for g in gs], "goal": self.goal, "secs": secs or self.secs,
                   "grav": self.gravity, "fric": self.friction})
        return {g.name: v for g, v in zip(gs, r["matrix"][0])}

    def to_json(self) -> dict:
        return {"genome": self.genome, "fitness": self.fitness, "gen": self.gen, "goal": self.goal, "secs": self.secs}

    @classmethod
    def from_json(cls, d: dict) -> "Creature":
        return cls(d["genome"], d.get("fitness", float("nan")), d.get("gen", 0), d.get("goal", "run"), d.get("secs", 8.0))

    def __repr__(self):
        return f"Creature(gen={self.gen}, fitness={self.fitness:.2f}, brain={self.brain!r}, cells={int((self.cells > 0).sum())})"


class Lab:
    """An evolution experiment on soft-body creatures.

    Parameters
        goal        ``run`` | ``back`` | ``jump`` | ``reach``
        grounds     one name or several (``["hills", "ice"]``) or ``Ground(...)`` objects. With several, each creature is scored on all of them.
        aggregate   ``mean`` (all-rounder) or ``min`` (weakest ground counts, so there are no soft spots)
        brain       preset name or a custom dict, see :func:`brain_spec`
        body        ``None`` (evolution invents bodies), a 5x6 array of 0/1/2/3 (gel, bone, muscle) to start from, with ``fixed_body`` to keep it
        pop, secs   population size and the length of each attempt in seconds
    """

    def __init__(self, goal: str = "run", grounds="flat", brain="rhythmic", *, pop: int = 240, secs: float = 8.0, seed: int = 1, aggregate: str = "mean",
                 gravity: float = 9.8, friction: float = 1.0, mutation: float = 1.0, crossover: float = 0.3, tournament: int = 4, body=None,
                 fixed_body: bool = False, workers: Optional[int] = None):
        if goal not in GOALS:
            raise ValueError(f"goal must be one of {list(GOALS)}")
        self.goal, self.secs, self.seed, self.pop = goal, secs, seed, pop
        self.grounds = [_ground(g) for g in ([grounds] if isinstance(grounds, (str, Ground, dict)) else grounds)]
        self.brain = brain_spec(brain)
        self.aggregate, self.gravity, self.friction = aggregate, gravity, friction
        self.mutation, self.crossover, self.tournament = mutation, crossover, tournament
        self.body = None if body is None else [int(v) for v in np.asarray(body).ravel()]
        self.fixed_body = fixed_body
        self.workers = workers or max(1, min(8, os.cpu_count() or 2))
        self.history: list = []
        self.records: list = []
        self.top: list = []
        self._seed_genome = None

    # ---- running -------------------------------------------------------------------------
    def evolve(self, generations: int = 30, *, verbose: bool = True, continue_from_best: bool = True) -> "Lab":
        """Evolve for ``generations`` generations. Calling it again continues from the current best creature."""
        cmd = {"cmd": "evolve", "goal": self.goal, "grounds": [g.to_json() for g in self.grounds], "brain": self.brain, "pop": self.pop, "secs": self.secs,
               "seed": self.seed + len(self.history), "gens": generations, "grav": self.gravity, "fric": self.friction, "mut": self.mutation, "xover": self.crossover,
               "tour": self.tournament, "agg": self.aggregate, "workers": self.workers, "lock": self.fixed_body}
        if self._seed_genome is not None and continue_from_best:
            cmd["seed_genome"] = self._seed_genome
        elif self.body is not None:
            cmd["seed_body"] = self.body

        def show(m):
            if verbose and (m["gen"] % max(1, generations // 10) == 0 or m["gen"] == generations):
                print(f"  gen {len(self.history) + m['gen']:>4}   best {m['best']:7.2f}   median {m['med']:7.2f}   records {m['records']:>2}   {m['sec']:.0f}s", flush=True)

        r = _call(cmd, show)
        off = len(self.history)
        for h in r["history"]:
            self.history.append({**h, "gen": h["gen"] + off})
        base = dict(goal=self.goal, secs=self.secs, gravity=self.gravity, friction=self.friction)
        self.records += [Creature(x["g"], x["fit"], x["gen"] + off, **base) for x in r["records"]]
        self.top = [Creature(x["g"], x["fit"], len(self.history), **base) for x in r["top"]]
        self._seed_genome = self.top[0].genome
        return self

    @property
    def best(self) -> Creature:
        if not self.top:
            raise RuntimeError("nothing evolved yet: call .evolve() first")
        return self.top[0]

    # ---- looking -------------------------------------------------------------------------
    def champions(self, n: int = 5) -> list:
        """Record-setting creatures spread across the run, oldest first (the first is the earliest record, the last is the best)."""
        rs = self.records
        if len(rs) <= n:
            return list(rs)
        idx = np.unique(np.linspace(0, len(rs) - 1, n).round().astype(int))
        return [rs[i] for i in idx]

    def evaluate(self, grounds: Iterable, creature: Optional[Creature] = None) -> dict:
        """Score ``creature`` (default: the best) on each ground. Great for testing generalisation."""
        return (creature or self.best).scores(grounds)

    def video(self, path: str, *, ground=None, creatures: Optional[Sequence[Creature]] = None, secs: Optional[float] = None, title: Optional[str] = None,
              subtitle: str = "", size=(1280, 720), theme: str = "paper", music: bool = True, intro: bool = True, labels=None):
        """Champions from different generations racing on one ground. Needs ffmpeg."""
        from .video import Panel, render_video
        cs = list(creatures) if creatures else self.champions(5)
        g = _ground(ground) if ground is not None else self.grounds[0]
        rolls = [c.rollout(g, secs) for c in cs]
        labs = labels or [f"gen {c.gen}" for c in cs]
        panel = Panel(rolls, labs, title or "", subtitle or "", highlight=len(cs) - 1)
        head = [("serif", title or "Evolution", 54), ("italic", subtitle or f"{GOALS[self.goal]} · {g.name} ground", 24)] if intro else None
        return render_video(path, [panel], size=size, theme=theme, music=music, intro=head, footer="petrilab")

    def plot(self, path: Optional[str] = None, theme: str = "light"):
        """Best, median and mean score by generation, with record-setters marked."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from ..theme import tokens
        tk = tokens(theme)
        fig, ax = plt.subplots(figsize=(6.6, 3.3), facecolor=tk["bg"])
        ax.set_facecolor(tk["bg"])
        g = [h["gen"] for h in self.history]
        ax.fill_between(g, [h["med"] for h in self.history], [h["best"] for h in self.history], color=tk["ink"], alpha=.06, lw=0)
        ax.plot(g, [h["best"] for h in self.history], color="#B4452A", lw=1.8, label="best")
        ax.plot(g, [h["med"] for h in self.history], color=tk["ink"], lw=1.1, label="median")
        ax.plot(g, [h["mean"] for h in self.history], color=tk["mute"], lw=1.0, ls=(0, (3, 2)), label="mean")
        for r in self.records:
            ax.plot([r.gen], [r.fitness], "o", ms=3, color="#B4452A")
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(tk["hair"])
        ax.tick_params(colors=tk["mute"], labelsize=8)
        ax.set_xlabel("generation", color=tk["mute"], fontsize=8)
        ax.set_ylabel("score", color=tk["mute"], fontsize=8)
        ax.legend(frameon=False, fontsize=8, labelcolor=tk["ink"])
        fig.tight_layout()
        if path:
            fig.savefig(path, dpi=200, facecolor=tk["bg"])
            plt.close(fig)
        return fig

    def page(self, path: str, *, title: str = "Gait Lab", ground=None) -> str:
        """Write the interactive Gait Lab (design, environment, training and playground in one panel). The page evolves in your browser;
        champions found here are available as a starting point through ``window.PETRILAB_SEEDS``."""
        return gait_page(path, title=title, seeds=[c.to_json() for c in self.champions(6)] or None)

    # ---- saving --------------------------------------------------------------------------
    def save(self, path: str):
        with open(path, "w") as f:
            json.dump({"goal": self.goal, "secs": self.secs, "grounds": [g.to_json() for g in self.grounds], "history": self.history,
                       "records": [c.to_json() for c in self.records], "top": [c.to_json() for c in self.top]}, f)

    @classmethod
    def load(cls, path: str) -> "Lab":
        d = json.load(open(path))
        lab = cls(d["goal"], [Ground(**{k: v for k, v in g.items() if k in ("name", "seed")}) for g in d["grounds"]], secs=d["secs"])
        lab.history = d["history"]
        lab.records = [Creature.from_json(x) for x in d["records"]]
        lab.top = [Creature.from_json(x) for x in d["top"]]
        lab._seed_genome = lab.top[0].genome if lab.top else None
        return lab


def gait_page(path: str, *, title: str = "Gait Lab", seeds=None) -> str:
    """Write the standalone Gait Lab page (one HTML file, no server)."""
    sim = open(os.path.join(HERE, "sim.js")).read()
    html = open(os.path.join(HERE, "gait_template.html")).read().replace("/*__SIM__*/", sim).replace("<title>Gait Lab</title>", f"<title>{title}</title>")
    if seeds:
        html = html.replace("<body>", "<body>\n<script>window.PETRILAB_SEEDS=" + json.dumps(seeds) + ";</script>", 1)
    with open(path, "w") as f:
        f.write(html)
    return path


def compare(creatures: dict, grounds: Iterable, *, goal: str = "run", secs: float = 8.0) -> "np.ndarray":
    """Score every creature on every ground. Returns (names, grounds, matrix) for plotting a generalisation heatmap."""
    gs = [_ground(g) for g in grounds]
    names = list(creatures)
    r = _call({"cmd": "score", "genomes": [creatures[n].genome for n in names], "grounds": [g.to_json() for g in gs], "goal": goal, "secs": secs})
    return names, [g.name for g in gs], np.array(r["matrix"])
