"""Optimise the walk skill's parameters with CMA-ES (agentforge). Writes kits/robot/skills/walk.json."""
from __future__ import annotations

import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import libs_path  # noqa: F401,E402

from agentforge.evolve.cma_es import CMAES  # noqa: E402
from kits.robot.controller import PARAM_DEFAULTS, params_from_unit, unit_from_params  # noqa: E402

ROLLOUT_S = 20.0
_M = None
COURSE_MODE = True
HEADINGS = [0.0, 0.5, -0.5, 0.3, -0.3]   # heading schedule (rad), a new one every 4 s


def _model():
    global _M
    if _M is None:
        import mujoco
        from kits.robot.humanoid import humanoid_xml
        world = '<geom name="floor" type="plane" size="80 80 0.1" contype="1" conaffinity="2" friction="1.0 0.02 0.002"/>'
        _M = mujoco.MjModel.from_xml_string(humanoid_xml(world))
    return _M


def rollout(x, speed=1.0, seconds=ROLLOUT_S):
    import mujoco
    from kits.robot.controller import Walker
    m = _model(); d = mujoco.MjData(m)
    w = Walker(m, params_from_unit(x)); w.speed_scale = speed
    mujoco.mj_forward(m, d)
    n = int(seconds / m.opt.timestep)
    t_fall = seconds
    for i in range(n):
        w.target_heading = HEADINGS[min(int(i * m.opt.timestep // 4.0), len(HEADINGS) - 1)]
        w.step(d); mujoco.mj_step(m, d)
        if d.qpos[2] < 0.6 or not np.isfinite(d.qpos[2]):
            t_fall = i * m.opt.timestep; break
    x_f, y_f = float(d.qpos[0]), float(d.qpos[1])
    return t_fall, x_f, y_f, w.steps_taken


def course_fitness(x):
    """Mean score over the three courses: waypoints reached, with a bonus for finishing quickly and staying up."""
    from kits.robot.course import run_course
    p = params_from_unit(x)
    total = 0.0
    for kind in ("straight", "turns", "slalom", "ruins", "debris"):
        r = run_course(kind, seconds=50.0, params=p, fps=5)
        n_wp = len(__import__("kits.robot.course", fromlist=["build_course"]).build_course(kind)[1])
        total += 10.0 * r["progress"] / n_wp + (10.0 + 5.0 * (1.0 - r["time"] / 50.0) if r["finished"] else 0.0) + (2.0 if r["fell_at"] is None else 0.0)
    return total / 5.0


def fitness(x):
    if COURSE_MODE:
        return course_fitness(x)
    t, xf, yf, steps = rollout(x)
    if t < ROLLOUT_S:
        return 0.6 * t + 0.5 * max(xf, 0.0)
    return ROLLOUT_S + 3.0 * min(xf, 30.0) 


def main(minutes=20.0, out=None, seed=0):
    out = Path(out or Path(__file__).parent / "skills" / "walk.json"); out.parent.mkdir(exist_ok=True)
    start = dict(PARAM_DEFAULTS)
    if out.exists():
        start.update(json.loads(out.read_text())["params"])
    es = CMAES(unit_from_params(start), sigma=0.12, bounds=(np.zeros(len(PARAM_DEFAULTS)), np.ones(len(PARAM_DEFAULTS))), population_size=24, seed=seed)
    t0 = time.time(); best = -1e9
    with Pool(2) as pool:
        while time.time() - t0 < minutes * 60:
            pop = es.ask(); fits = pool.map(fitness, pop); es.tell(pop, fits)
            if max(fits) > best:
                best = max(fits)
                bx = pop[int(np.argmax(fits))]
                out.write_text(json.dumps({"params": params_from_unit(bx), "fitness": best, "generation": es.generation}, indent=1))
            print(f"gen {es.generation} best {max(fits):.2f} mean {np.mean(fits):.2f} all-time {best:.2f} t={time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 20.0)
