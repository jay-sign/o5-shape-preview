"""Train the driver with Evolution Strategies (ES).

Each generation:
  1. make K brand-new random worlds (new terrain, obstacles, start, goal, heading)
  2. make P perturbed copies of the current network (antithetic +/- noise)
  3. let every copy drive in every world, score it
  4. move the network towards the perturbations that scored best (Adam optimiser)
Because the worlds change every generation, memorising a path is impossible.
Training can be resumed with --resume <weights.npz>.
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

import numpy as np

from . import sim
from .model import MLP, load_model, save_model


def evaluate(net: MLP, theta, scen, max_steps=350, record=False):
    return sim.rollout(net.policy(theta), scen, P=1, max_steps=max_steps, record=record)


def train(generations: int = 250, pop: int = 96, worlds: int = 8, sigma: float = 0.08,
          lr: float = 0.03, seed: int = 0, out_dir: str = "runs/default", max_steps: int = 350,
          val_worlds: int = 150, val_every: int = 5, curriculum_frac: float = 0.5,
          init_theta: Optional[np.ndarray] = None, start_difficulty: float = 0.0, verbose: bool = True,
          resume: Optional[str] = None, chunk: Optional[int] = None,
          crash_penalty: float = 0.3, stretch: bool = False):
    """``generations`` is the TOTAL schedule. With ``resume`` (a last.npz) training continues from
    the saved generation, optimiser state included; ``chunk`` limits how many generations run now."""
    os.makedirs(out_dir, exist_ok=True)
    net = MLP()
    n = net.n_params
    g0, history, best_score = 0, [], -1e9
    if resume:
        d = np.load(resume)
        theta, m, v, g0 = d["theta"].copy(), d["m"].copy(), d["v"].copy(), int(d["gen"])
        hp = os.path.join(out_dir, "history.json")
        history = [r for r in json.load(open(hp)) if r["gen"] <= g0] if os.path.exists(hp) else []
        bp = os.path.join(out_dir, "best.npz")
        if os.path.exists(bp):
            best_score = float(np.load(bp)["val_success"])
    else:
        theta = net.init(np.random.default_rng(seed)) if init_theta is None else init_theta.copy()
        m, v = np.zeros(n), np.zeros(n)
    rng = np.random.default_rng(seed * 1000 + g0)
    val = sim.random_scenarios(val_worlds, sim.NORMAL, np.random.default_rng(12345))

    best_theta = theta.copy()
    t_prev = history[-1]["time"] if history else 0.0
    t0 = time.time()
    last_gen = generations if chunk is None else min(generations, g0 + chunk)

    def checkpoint(g):
        save_model(os.path.join(out_dir, "last.npz"), theta, net, gen=g, m=m, v=v)
        with open(os.path.join(out_dir, "history.json"), "w") as f:
            json.dump(history, f)

    for gen in range(g0 + 1, last_gen + 1):
        d = max(start_difficulty, min(1.0, gen / (curriculum_frac * generations)))
        diff = sim.Difficulty(12, 1.15, 8.0, 55.0) if (stretch and d >= 1.0) else sim.Difficulty.at(d)
        scen = sim.random_scenarios(worlds, diff, rng)

        eps = rng.normal(size=(pop // 2, n))
        eps = np.concatenate([eps, -eps])
        cand = theta[None, :] + sigma * eps
        s = sim.rollout(lambda o: net.forward(cand, o), scen, P=pop, max_steps=max_steps)
        fit = s.fitness(max_steps, crash_penalty).mean(1)

        ranks = np.empty(pop)
        ranks[np.argsort(fit)] = np.arange(pop)
        w = ranks / (pop - 1) - 0.5
        grad = (w[:, None] * eps).sum(0) / (pop * sigma) - 0.005 * theta
        m = 0.9 * m + 0.1 * grad
        v = 0.999 * v + 0.001 * grad ** 2
        lr_t = lr * (1.0 - 0.7 * gen / generations)
        theta = theta + lr_t * (m / (1 - 0.9 ** gen)) / (np.sqrt(v / (1 - 0.999 ** gen)) + 1e-8)

        rec = dict(gen=gen, difficulty=round(d, 3), pop_mean=float(fit.mean()), pop_best=float(fit.max()),
                   pop_success=float(s.success.mean()), time=t_prev + time.time() - t0)
        if gen % val_every == 0 or gen == generations:
            sv = evaluate(net, theta, val, max_steps)
            succ = float(sv.success.mean())
            vf = float(sv.fitness(max_steps).mean())
            score = succ + 0.01 * vf
            rec.update(val_success=succ, val_fitness=vf)
            if score > best_score and d >= 1.0:
                best_score, best_theta = score, theta.copy()
                save_model(os.path.join(out_dir, "best.npz"), best_theta, net, val_success=succ, gen=gen)
        history.append(rec)
        if verbose and (gen % val_every == 0 or gen == 1):
            vs = f" | VAL success {rec['val_success'] * 100:5.1f}%" if "val_success" in rec else ""
            print(f"gen {gen:3d}/{generations} diff {d:.2f} | pop mean {rec['pop_mean']:+.3f} "
                  f"best {rec['pop_best']:+.3f} pop-success {rec['pop_success'] * 100:5.1f}%{vs} "
                  f"| {rec['time']:.0f}s", flush=True)
        if gen % 5 == 0:
            checkpoint(gen)

    checkpoint(last_gen)
    return net, best_theta, history


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--generations", type=int, default=250)
    ap.add_argument("--pop", type=int, default=96)
    ap.add_argument("--worlds", type=int, default=8)
    ap.add_argument("--sigma", type=float, default=0.08)
    ap.add_argument("--lr", type=float, default=0.03)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="runs/default")
    ap.add_argument("--resume", default=None, help="path to last.npz to continue from")
    ap.add_argument("--chunk", type=int, default=None, help="run only this many generations now")
    ap.add_argument("--crash-penalty", type=float, default=0.3)
    ap.add_argument("--stretch", action="store_true", help="train on slightly harder worlds than NORMAL")
    a = ap.parse_args()
    train(a.generations, a.pop, a.worlds, a.sigma, a.lr, a.seed, a.out, resume=a.resume, chunk=a.chunk,
          crash_penalty=a.crash_penalty, stretch=a.stretch)
