"""The training story: the same robot at several moments of learning, on the same course, plus the learning curve.

``make_checkpoints`` runs a short CMA-ES search from the untrained controller (agentforge) and keeps the best controller of
chosen generations; the result ships as ``skills/checkpoints.json`` so a story needs no training at run time.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SKILL_DIR = Path(__file__).parent / "skills"
CHECKPOINTS = SKILL_DIR / "checkpoints.json"


def make_checkpoints(generations: int = 14, population: int = 24, seed: int = 0, path: Path = CHECKPOINTS) -> dict:
    import libs_path  # noqa: F401
    from agentforge.evolve.cma_es import CMAES

    from .controller import PARAM_DEFAULTS, params_from_unit, unit_from_params
    from .train_walk import rollout

    def fit(x):
        t, xf, yf, _ = rollout(x, seconds=12.0)
        return 12.0 + 3.0 * min(xf, 20.0) if t >= 12.0 else 0.6 * t + 0.5 * max(xf, 0.0)

    es = CMAES(unit_from_params(PARAM_DEFAULTS), sigma=0.25, bounds=(np.zeros(len(PARAM_DEFAULTS)), np.ones(len(PARAM_DEFAULTS))), population_size=population, seed=seed)
    history, best_x, best = [], None, -1e9
    for g in range(generations):
        pop = es.ask()
        fits = [fit(x) for x in pop]
        es.tell(pop, fits)
        i = int(np.argmax(fits))
        if fits[i] > best:
            best, best_x = fits[i], pop[i]
        history.append({"generation": g + 1, "best": float(max(fits)), "mean": float(np.mean(fits)), "params": params_from_unit(pop[i])})
    first, last = history[0], history[-1]
    mid = next((h for h in history if h["best"] >= 0.5 * last["best"] + 0.5 * first["best"]), history[len(history) // 2])
    data = {"curve": [{"generation": h["generation"], "best": h["best"], "mean": h["mean"]} for h in history],
            "checkpoints": [{"label": "First attempts", "generation": first["generation"], "fitness": first["best"], "params": first["params"]},
                            {"label": "Learning to balance", "generation": mid["generation"], "fitness": mid["best"], "params": mid["params"]},
                            {"label": "Trained walker", "generation": None, "fitness": None, "params": None}]}      # the last one is the shipped skill (walk.json)
    path.write_text(json.dumps(data, indent=1))
    return data


def load_checkpoints() -> dict:
    from .course import load_skill
    data = json.loads(CHECKPOINTS.read_text())
    for c in data["checkpoints"]:
        if c["params"] is None:
            c["params"] = load_skill()
    return data


if __name__ == "__main__":
    d = make_checkpoints()
    print([(c["label"], c["generation"], round(c["fitness"], 1) if c["fitness"] else None) for c in d["checkpoints"]])
