"""Creature evolution: bodies made of a few simple parts evolve, with their brains, to cross a hard course in real MuJoCo physics.

A creature is a chain of capsule segments (the spine) with pairs of jointed legs. Its brain is a small oscillator per joint plus two
reflexes (pitch and roll), so body and gait evolve together. The course is a run of obstacles along x (rolling ground, steps, a pit,
rubble, a ramp, boulders) that is the same across its width, which keeps every creature's trial fair and lets many be shown side by side.

    study = evolve_creatures(generations=40, population=48, seed=7)

The result keeps every generation, each creature's family tree, and recorded replays of the best of each generation (``CreatureStudy``).
"""
from __future__ import annotations

import copy
import math
import multiprocessing as mp
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import numpy as np

# ---------------------------------------------------------------------------------------------------------------- course


@dataclass
class Course:
    """The obstacle course: ground height ``h`` sampled every ``dx`` metres along x, the same across the width."""
    length: float = 48.0
    dx: float = 0.05
    h: np.ndarray = field(default_factory=lambda: np.zeros(0))
    zones: list = field(default_factory=list)          # [(name, x0, x1)]
    finish: float = 45.0
    base: float = 0.5

    def height(self, x):
        return np.interp(x, np.arange(len(self.h)) * self.dx, self.h)


def make_course(seed: int = 3, difficulty: float = 1.0, length: float = 36.0) -> Course:
    """Six obstacles in a row, easy to hard. ``difficulty`` scales their size."""
    rng = np.random.default_rng(seed)
    dx, L = 0.05, 48.0
    x = np.arange(0.0, L + dx / 2, dx)
    h = np.zeros_like(x)
    d = float(difficulty)
    zones = []

    def seg(a, b):
        return (x >= a) & (x < b)

    def smoothstep(t):
        t = np.clip(t, 0, 1)
        return t * t * (3 - 2 * t)

    # 0-5 meadow: flat start pad
    zones.append(("Meadow", 0.0, 5.0))
    # 5-11 rolling ground: gentle waves that grow
    m = seg(5, 11)
    amp = 0.03 + 0.06 * d * (x - 5) / 6.0
    h[m] += (amp * np.sin((x - 5) * 2 * math.pi / 3.2))[m] * smoothstep((x - 5) / 0.8)[m]
    zones.append(("Dunes", 5.0, 11.0))
    # 11-17 stairs up: four steps then a landing
    steps = [(11.0, .07), (12.2, .14), (13.4, .21), (14.6, .28)]
    base = np.zeros_like(x)
    for xs, hh in steps:
        base = np.maximum(base, np.where(x >= xs, hh * d, 0.0))
    base = np.where(x >= 20.0, 0.0, base)
    h = h + np.where((x >= 11) & (x < 20), base, 0.0)
    zones.append(("Steps", 11.0, 17.0))
    # 17-20 landing then the pit: a trench with a ramp on its far side
    pit0, pit1 = 18.2, 18.2 + 0.55 + 0.3 * d
    trench = (x >= pit0) & (x < pit1)
    if d <= 0.5:                                       # easy courses get a smooth dip instead of a trench
        dip = np.sin(np.clip((x - 17.5) / 2.2, 0, 1) * math.pi)
        h = np.where((x >= 17) & (x < 20.0), 0.28 * d - 0.3 * d * dip, h)
    else:
        h[trench] = -0.22 * d
        h = np.where((x >= 17) & (x < pit0), 0.28 * d, h)
        h = np.where((x >= pit1) & (x < 20.0), 0.28 * d, h)
    zones.append(("Pit", 17.0, 20.0))
    # 20-27 rubble: random blocks of stone
    m = seg(20.0, 27.0)
    cells = np.floor((x - 20.0) / 0.3).astype(int)
    heights = rng.uniform(0.0, 0.11 * d + 0.03, size=int(8 / 0.3) + 2)
    h = np.where(m, heights[np.clip(cells, 0, len(heights) - 1)] + 0.28 * d * smoothstep(1 - (x - 20.0) / 0.5), h)
    zones.append(("Rubble", 20.0, 27.0))
    # 27-34 the ramp: a long climb to a ridge
    m = seg(27.0, 34.0)
    climb = 0.7 * d * smoothstep((x - 27.0) / 5.5)
    h = np.where(m, climb, h)
    zones.append(("Ridge", 27.0, 34.0))
    # 34-40 down the far side with a few wide steps
    m = seg(34.0, 40.0)
    down = 0.7 * d * (1 - np.floor((x - 34.0) / 1.5 + 0.5) / 4.0)
    h = np.where(m, np.clip(down, 0.0, None), h)
    zones.append(("Descent", 34.0, 40.0))
    # 40-44 boulders: sharp ridges across the way
    m = seg(40.0, 44.0)
    ridges = 0.2 * d * np.clip(np.sin((x - 40.0) * 2 * math.pi / 1.4), 0, 1) ** 0.7
    h = np.where(m, ridges, h)
    zones.append(("Boulders", 40.0, 44.0))
    zones.append(("Finish", 44.0, 48.0))
    h = np.where(x >= 44.0, 0.0, h)
    # soften every edge a little so ground contact is stable
    k = np.ones(5) / 5.0
    h = np.convolve(np.pad(h, 2, mode="edge"), k, mode="valid")
    h = h - h.min()
    f = length / L                                     # the six obstacles are laid out on 48 m and squeezed to the length asked for
    xn = np.arange(0.0, length + dx / 2, dx)
    hn = np.interp(xn / f, x, h)
    return Course(length=length, dx=dx, h=hn, zones=[(n, a * f, b * f) for n, a, b in zones], finish=44.5 * f, base=0.0)


# ---------------------------------------------------------------------------------------------------------------- genome

ROWS = 5                                              # heightfield is extruded across 5 rows


def _clip(v, lo, hi):
    return float(min(max(v, lo), hi))


def random_genome(rng: np.random.Generator, legs: Optional[int] = None) -> dict:
    n_seg = int(rng.choice([1, 2, 3], p=[.35, .4, .25]))
    seg = [dict(len=float(rng.uniform(.22, .42)), rad=float(rng.uniform(.045, .085))) for _ in range(n_seg)]
    spine = [dict(axis=str(rng.choice(["yaw", "pitch"])), rng=float(rng.uniform(.3, .8)), A=float(rng.uniform(0, .8)), phi=float(rng.uniform(0, 2 * math.pi)),
                  bias=0.0) for _ in range(n_seg - 1)]
    pairs = int(rng.integers(0, 4)) if legs is None else legs
    leg_list = []
    for i in range(pairs):
        leg_list.append(new_leg(rng, int(rng.integers(0, n_seg)) if n_seg > 1 else 0))
    return dict(seg=seg, spine=spine, legs=leg_list, freq=float(rng.uniform(1.2, 2.8)), gear=float(rng.uniform(.8, 1.2)))


def new_leg(rng: np.random.Generator, at: int) -> dict:
    parts = int(rng.choice([2, 3], p=[.7, .3]))
    return dict(at=int(at), pos=float(rng.uniform(.15, .85)), splay=float(rng.uniform(.0, .6)),
                parts=[dict(len=float(rng.uniform(.12, .28)), rad=float(rng.uniform(.022, .04))) for _ in range(parts)],
                hip=dict(A=float(rng.uniform(.2, .8)), phi=float(rng.uniform(0, 2 * math.pi)), bias=float(rng.uniform(-.2, .2)), rng=float(rng.uniform(.5, 1.0))),
                knee=dict(A=float(rng.uniform(.2, .8)), phi=float(rng.uniform(0, 2 * math.pi)), bias=float(rng.uniform(-.4, 0)), rng=float(rng.uniform(.8, 1.3))),
                foot=dict(A=float(rng.uniform(0, .5)), phi=float(rng.uniform(0, 2 * math.pi)), bias=0.0, rng=.8),
                roll=dict(A=float(rng.uniform(0, .25)), phi=float(rng.uniform(0, 2 * math.pi)), rng=.35),
                side=float(rng.choice([math.pi, math.pi, 0.0])), reflex=float(rng.uniform(-.5, .5)))


def n_pairs(g: dict) -> int:
    return len(g["legs"])


def species_of(g: dict) -> int:
    return min(len(g["legs"]), 4)


SPECIES_NAMES = ["Serpent", "Hopper", "Walker", "Strider", "Crawler"]


def _jit(v, s, rng, lo, hi):
    return _clip(v + rng.normal(0, s), lo, hi)


def mutate(g: dict, rng: np.random.Generator, strength: float = 1.0, structural: float = 0.2) -> dict:
    """A child: a few small changes to the numbers, sometimes a change of body (a leg pair or segment added or removed)."""
    c = copy.deepcopy(g)
    s = strength
    for sg in c["seg"]:
        if rng.random() < .35:
            sg["len"] = _jit(sg["len"], .04 * s, rng, .16, .6)
        if rng.random() < .35:
            sg["rad"] = _jit(sg["rad"], .01 * s, rng, .035, .11)
    for sp in c["spine"]:
        if rng.random() < .5:
            sp["A"] = _jit(sp["A"], .15 * s, rng, 0, 1)
            sp["phi"] = (sp["phi"] + rng.normal(0, .5 * s)) % (2 * math.pi)
            sp["rng"] = _jit(sp["rng"], .1 * s, rng, .2, 1.0)
        if rng.random() < .05:
            sp["axis"] = "pitch" if sp["axis"] == "yaw" else "yaw"
    for lg in c["legs"]:
        if rng.random() < .5:
            lg["pos"] = _jit(lg["pos"], .08 * s, rng, .05, .95)
            lg["splay"] = _jit(lg["splay"], .1 * s, rng, -.2, .9)
            lg["side"] = (lg["side"] + (rng.normal(0, .4 * s) if rng.random() < .6 else 0)) % (2 * math.pi)
            lg["reflex"] = _jit(lg["reflex"], .15 * s, rng, -1.0, 1.0)
        for name in ("hip", "knee", "foot"):
            j = lg[name]
            if rng.random() < .55:
                j["A"] = _jit(j["A"], .12 * s, rng, 0, 1.0)
                j["phi"] = (j["phi"] + rng.normal(0, .45 * s)) % (2 * math.pi)
                j["bias"] = _jit(j["bias"], .1 * s, rng, -.8, .8)
                j["rng"] = _jit(j["rng"], .08 * s, rng, .3, 1.5)
        lg["roll"]["A"] = _jit(lg["roll"]["A"], .06 * s, rng, 0, .4) if rng.random() < .3 else lg["roll"]["A"]
        for pt in lg["parts"]:
            if rng.random() < .4:
                pt["len"] = _jit(pt["len"], .03 * s, rng, .08, .42)
                pt["rad"] = _jit(pt["rad"], .005 * s, rng, .016, .05)
    if rng.random() < .5:
        c["freq"] = _jit(c["freq"], .25 * s, rng, .7, 3.6)
    if rng.random() < .3:
        c["gear"] = _jit(c["gear"], .1 * s, rng, .6, 1.5)
    if rng.random() < structural:
        r = rng.random()
        if r < .35 and len(c["legs"]) < 5:
            c["legs"].append(new_leg(rng, int(rng.integers(0, len(c["seg"])))))
        elif r < .55 and len(c["legs"]) > 0:
            c["legs"].pop(int(rng.integers(0, len(c["legs"]))))
        elif r < .8 and len(c["seg"]) < 4:
            c["seg"].append(dict(len=float(rng.uniform(.2, .4)), rad=float(rng.uniform(.045, .08))))
            c["spine"].append(dict(axis=str(rng.choice(["yaw", "pitch"])), rng=float(rng.uniform(.3, .8)), A=float(rng.uniform(0, .6)), phi=float(rng.uniform(0, 2 * math.pi)), bias=0.0))
        elif len(c["seg"]) > 1:
            c["seg"].pop(); c["spine"].pop()
            for lg in c["legs"]:
                lg["at"] = min(lg["at"], len(c["seg"]) - 1)
        elif c["legs"]:
            lg = c["legs"][int(rng.integers(0, len(c["legs"])))]
            if len(lg["parts"]) < 3:
                lg["parts"].append(dict(len=float(rng.uniform(.1, .22)), rad=float(rng.uniform(.02, .035))))
            elif len(lg["parts"]) > 2:
                lg["parts"].pop()
    return c


def crossover(a: dict, b: dict, rng: np.random.Generator) -> dict:
    """Mix two creatures of the same body plan: each joint's rhythm comes from one parent or the other."""
    c = copy.deepcopy(a)
    if len(a["seg"]) != len(b["seg"]) or len(a["legs"]) != len(b["legs"]):
        return c
    c["freq"] = a["freq"] if rng.random() < .5 else b["freq"]
    for i, (la, lb) in enumerate(zip(a["legs"], b["legs"])):
        if rng.random() < .5:
            for k in ("hip", "knee", "foot", "roll", "side", "reflex"):
                c["legs"][i][k] = copy.deepcopy(lb[k])
    for i, (sa, sb) in enumerate(zip(a["spine"], b["spine"])):
        if rng.random() < .5:
            c["spine"][i] = copy.deepcopy(sb)
    return c


# ---------------------------------------------------------------------------------------------------------------- physics


class _Built:
    """A genome compiled to a MuJoCo model, with the arrays that drive its joints."""

    def __init__(self, g: dict, course: Course, lane: float = 0.0):
        import mujoco
        self.mujoco = mujoco
        self.g = g
        h = course.h
        elev = float(max(h.max(), 0.5)) * 1.0
        nx = len(h)
        parts = []
        acts = []
        ctl = []                                         # (kind, A, phi, bias, rng, reflex_pitch, reflex_roll)
        names = []
        seg = g["seg"]
        gear = g["gear"]
        legs_at = {}
        for i, lg in enumerate(g["legs"]):
            legs_at.setdefault(lg["at"], []).append((i, lg))

        def leg_xml(i, lg, seg_len, seg_rad):
            out = []
            for side, sgn in (("L", 1.0), ("R", -1.0)):
                ph = lg["side"] if sgn < 0 else 0.0
                x = lg["pos"] * seg_len
                y = sgn * (seg_rad + 0.012)
                sp = lg["splay"] * sgn
                # leg frame: rotated about x so that "down" splays outwards
                qw, qx = math.cos(-sp / 2), math.sin(-sp / 2)
                lines = [f'<body name="leg{i}{side}_0" pos="{x:.3f} {y:.3f} 0" quat="{qw:.4f} {qx:.4f} 0 0">']
                tmp_j = []
                # hip: pitch swing + roll
                hip = lg["hip"]
                roll = lg["roll"]
                nm = f"hip{i}{side}"
                tmp_j.append(self._j(nm, "0 1 0", hip["rng"], "hip", hip["A"], hip["phi"] + ph, hip["bias"], lg["reflex"], 0.0, gear))
                tmp_j.append(self._j(f"abd{i}{side}", "1 0 0", roll["rng"], "abd", roll["A"], roll["phi"] + ph, 0.0, 0.0, lg["reflex"] * .5, gear))
                for jx, ax in tmp_j:
                    lines.append(jx)
                    acts.append(ax)
                pl = lg["parts"]
                lines.append(f'<geom type="capsule" fromto="0 0 0 0 0 {-pl[0]["len"]:.3f}" size="{pl[0]["rad"]:.3f}" density="700" friction="1.4 0.05 0.01"/>')
                depth = 1
                for k in range(1, len(pl)):
                    lines.append(f'<body name="leg{i}{side}_{k}" pos="0 0 {-pl[k - 1]["len"]:.3f}">')
                    jn = lg["knee"] if k == 1 else lg["foot"]
                    kn = f"{'knee' if k == 1 else 'foot'}{i}{side}"
                    jx, ax = self._j(kn, "0 1 0", jn["rng"], "knee" if k == 1 else "foot", jn["A"], jn["phi"] + ph, jn["bias"], 0.0, 0.0, gear)
                    lines.append(jx)
                    acts.append(ax)
                    lines.append(f'<geom type="capsule" fromto="0 0 0 0 0 {-pl[k]["len"]:.3f}" size="{pl[k]["rad"] * 0.9:.3f}" density="700" friction="1.6 0.05 0.01"/>')
                    depth += 1
                lines.extend(["</body>"] * depth)
                out.append("\n".join(lines))
            return out

        self._ctl = ctl
        self._acts_dummy = acts
        # build spine
        body = []
        z0 = float(course.height(1.0)) + 0.55
        r0 = seg[0]["rad"]
        body.append(f'<body name="seg0" pos="1.0 {lane:.3f} {z0:.3f}"><freejoint name="root"/>')
        body.append(f'<geom type="capsule" fromto="0 0 0 {seg[0]["len"]:.3f} 0 0" size="{r0:.3f}" density="900"/>')
        for i, lg in legs_at.get(0, []):
            body.extend(leg_xml(i, lg, seg[0]["len"], r0))
        opened = 1
        for s in range(1, len(seg)):
            sp = g["spine"][s - 1]
            body.append(f'<body name="seg{s}" pos="{seg[s - 1]["len"]:.3f} 0 0">')
            ax = "0 0 1" if sp["axis"] == "yaw" else "0 1 0"
            jx, axx = self._j(f"spine{s}", ax, sp["rng"], "spine", sp["A"], sp["phi"], sp["bias"], 0.0, 0.0, gear)
            body.append(jx)
            acts.append(axx)
            body.append(f'<geom type="capsule" fromto="0 0 0 {seg[s]["len"]:.3f} 0 0" size="{seg[s]["rad"]:.3f}" density="900"/>')
            for i, lg in legs_at.get(s, []):
                body.extend(leg_xml(i, lg, seg[s]["len"], seg[s]["rad"]))
            opened += 1
        body.extend(["</body>"] * opened)
        xml = f"""<mujoco><compiler angle="radian"/><option timestep="0.005" gravity="0 0 -9.81" integrator="implicitfast"/>
<size memory="4M"/>
<asset><hfield name="course" nrow="{ROWS}" ncol="{nx}" size="{course.length / 2:.3f} 4.0 {elev:.3f} 0.3"/></asset>
<default><geom contype="1" conaffinity="1" friction="1.2 0.05 0.01"/></default>
<worldbody><geom name="ground" type="hfield" hfield="course" pos="{course.length / 2:.3f} 0 0"/>
{chr(10).join(body)}
</worldbody>
<actuator>{chr(10).join(acts)}</actuator></mujoco>"""
        self.xml = xml
        m = mujoco.MjModel.from_xml_string(xml)
        data = np.tile(np.clip(h / elev, 0.0, 1.0), ROWS).astype(np.float32)
        m.hfield_data[:] = data
        self.model = m

    def _j(self, name, axis, rng_, kind, A, phi, bias, rp, rr, gear):
        j = f'<joint name="{name}" type="hinge" axis="{axis}" range="{-rng_:.3f} {rng_:.3f}" damping="0.4" armature="0.01"/>'
        a = f'<position name="a_{name}" joint="{name}" kp="{45 * gear:.1f}" kv="{1.6 * gear:.2f}" ctrllimited="true" ctrlrange="{-rng_:.3f} {rng_:.3f}" forcelimited="true" forcerange="-{38 * gear:.1f} {38 * gear:.1f}"/>'
        self._ctl.append((kind, A, phi, bias, rng_, rp, rr))
        return j, a


def simulate(g: dict, course: Course, duration: float = 12.0, record_fps: float = 0.0, lane: float = 0.0) -> dict:
    """Run one creature across the course. Returns progress, time, state and (if asked) the recorded poses."""
    import mujoco
    b = _Built(g, course, lane)
    m = b.model
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    ctl = np.array([c[1:] for c in b._ctl], float).reshape(-1, 6) if b._ctl else np.zeros((0, 6))
    A, phi, bias, rng_, rp, rr = ctl[:, 0], ctl[:, 1], ctl[:, 2], ctl[:, 3], ctl[:, 4], ctl[:, 5]
    w = 2 * math.pi * g["freq"]
    dt = m.opt.timestep
    sub = 2
    steps = int(duration / (dt * sub))
    x0 = float(d.qpos[0])
    best = x0
    t_best = 0.0
    stuck_t = 0.0
    flipped_t = 0.0
    energy = 0.0
    finished_at = None
    rec = []
    rec_every = max(1, int(round(1.0 / (record_fps * dt * sub)))) if record_fps > 0 else 0
    nb = m.nbody - 1
    alive = True
    t = 0.0
    for k in range(steps):
        qw, qx, qy, qz = d.xquat[1]
        pitch = math.asin(max(-1.0, min(1.0, 2 * (qw * qy - qz * qx))))
        rollv = math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy))
        if m.nu:
            u = bias + A * np.sin(w * t + phi) + rp * pitch + rr * rollv
            ctrl = np.clip(u, -1.0, 1.0) * rng_
            d.ctrl[:] = ctrl
            energy += float(np.mean(np.abs(u)))
        mujoco.mj_step(m, d, nstep=sub)
        t += dt * sub
        x = float(d.qpos[0])
        if x > best + 0.02:
            best = x
            t_best = t
            stuck_t = 0.0
        else:
            stuck_t += dt * sub
        up = 1 - 2 * (qx * qx + qy * qy)
        flipped_t = flipped_t + dt * sub if up < -0.1 else 0.0
        if rec_every and k % rec_every == 0:
            rec.append(np.concatenate([d.xpos[1:].ravel(), d.xquat[1:].ravel()]).astype(np.float32))
        if best >= course.finish and finished_at is None:
            finished_at = t
        if finished_at is not None and t - finished_at > 1.0:
            break
        if stuck_t > 3.5 or flipped_t > 1.5 or not np.isfinite(d.qpos).all():
            alive = False
            break
        if float(d.xpos[1][2]) < float(course.height(x)) - 0.5:
            alive = False
            break
    progress = best - x0
    fit = progress - 0.04 * energy / max(steps, 1) * 10
    if finished_at is not None:
        fit += 6.0 + (duration - finished_at) * 0.6
    return dict(fitness=float(fit), progress=float(progress), x=float(best), time=float(t), finished=finished_at is not None, alive=alive, t_best=float(t_best),
                rec=np.array(rec, np.float32) if rec_every else None, nb=nb)


def describe(g: dict, course: Course) -> dict:
    """The shapes to draw, by body: ``[body, kind, pos, quat, size]`` for every geom, plus the head's size for the eyes."""
    import mujoco
    b = _Built(g, course)
    m = b.model
    geoms = []
    for i in range(m.ngeom):
        if m.geom_type[i] == mujoco.mjtGeom.mjGEOM_HFIELD:
            continue
        geoms.append([int(m.geom_bodyid[i]) - 1, int(m.geom_type[i]), [round(float(v), 4) for v in m.geom_pos[i]], [round(float(v), 5) for v in m.geom_quat[i]],
                      [round(float(v), 4) for v in m.geom_size[i]], int(m.geom_rbound[i] > 0)])
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    rest = np.concatenate([d.xpos[1:].ravel(), d.xquat[1:].ravel()])
    sg = g["seg"][0]
    return dict(geoms=geoms, nb=m.nbody - 1, mass=float(m.body_subtreemass[1]), head=[round(sg["len"], 4), round(sg["rad"], 4)], rest=[round(float(v), 4) for v in rest])


# ---------------------------------------------------------------------------------------------------------------- evolution


@dataclass
class CreatureStudy:
    course: Course
    params: dict
    creatures: dict                                  # id -> dict(genome, parent, gen, species, fitness, progress, finished, ...)
    generations: list                                # per generation: dict(ids (ranked), best, mean, record, species counts)
    replays: dict                                    # id -> float32 array (frames, nb*7)
    shapes: dict                                     # id -> describe()
    record_fps: float = 15.0

    def lineage(self, cid: int) -> list:
        out = []
        while cid is not None and cid in self.creatures:
            out.append(cid)
            cid = self.creatures[cid]["parent"]
        return out[::-1]

    @property
    def champion(self) -> int:
        return max(self.creatures, key=lambda i: (self.creatures[i]["fitness"], -i))


def _eval(args):
    g, course, duration = args
    try:
        r = simulate(g, course, duration)
    except Exception as exc:                          # a degenerate body the physics rejects is simply a failure
        return dict(fitness=-1.0, progress=0.0, x=0.0, time=0.0, finished=False, alive=False, t_best=0.0, rec=None, nb=0, error=str(exc)[:80])
    r["rec"] = None
    return r


def evolve_creatures(generations: int = 40, population: int = 48, seed: int = 7, duration: float = 12.0, course: Optional[Course] = None,
                     top_k: int = 8, record_fps: float = 15.0, workers: int = 2, progress: Optional[Callable] = None, check: Optional[Callable] = None) -> CreatureStudy:
    """Evolve creatures over ``generations``. Each generation keeps the best of every body plan, breeds the rest from tournament winners
    and adds a few newcomers, so new kinds of bodies can take hold without being crowded out."""
    rng = np.random.default_rng(seed)
    course = course or make_course()
    say = progress or (lambda *a: None)
    creatures: dict = {}
    gens: list = []
    next_id = [0]
    pool = mp.get_context("spawn" if sys.platform == "win32" else "fork").Pool(workers) if workers > 1 else None

    def new(g, parent, gen):
        i = next_id[0]
        next_id[0] += 1
        creatures[i] = dict(id=i, genome=g, parent=parent, gen=gen, species=species_of(g), fitness=None)
        return i

    def run(ids):
        todo = [i for i in ids if creatures[i]["fitness"] is None]
        jobs = [(creatures[i]["genome"], course, duration) for i in todo]
        res = pool.map(_eval, jobs, chunksize=2) if pool else [_eval(j) for j in jobs]
        for i, r in zip(todo, res):
            creatures[i].update({k: r[k] for k in ("fitness", "progress", "x", "finished", "alive", "t_best", "time")})

    pop = [new(random_genome(rng), None, 0) for _ in range(population)]
    try:
        for gen in range(generations):
            if check:
                check()
            run(pop)
            ranked = sorted(pop, key=lambda i: -creatures[i]["fitness"])
            fits = np.array([creatures[i]["fitness"] for i in ranked])
            sp_counts = [sum(1 for i in pop if creatures[i]["species"] == s) for s in range(5)]
            gens.append(dict(gen=gen, ids=ranked, best=float(fits[0]), mean=float(fits.mean()), progress=[float(creatures[i]["progress"]) for i in ranked],
                             species=sp_counts, record=float(max(creatures[i]["x"] for i in pop))))
            say(f"generation {gen + 1}/{generations}: best {fits[0]:.1f} m")
            if gen == generations - 1:
                break
            # next generation: the best of each body plan are kept, then tournament-bred children, then newcomers
            nxt = []
            by_sp: dict = {}
            for i in ranked:
                by_sp.setdefault(creatures[i]["species"], []).append(i)
            for s, lst in by_sp.items():
                nxt.extend(lst[:2 if len(lst) > 2 else 1])
            nxt = nxt[:max(8, population // 4)]
            for i in ranked[:3]:
                if i not in nxt:
                    nxt.append(i)
            n_new = 3
            elite_ids = list(nxt)
            weights = np.exp(-np.arange(len(ranked)) / (population / 3.0))
            weights /= weights.sum()

            def pick():
                cand = rng.choice(len(ranked), size=3, replace=False, p=None)
                return ranked[int(min(cand))]
            while len(nxt) < population - n_new:
                pa = pick()
                if rng.random() < .25:
                    pb = pick()
                    child = crossover(creatures[pa]["genome"], creatures[pb]["genome"], rng)
                else:
                    child = copy.deepcopy(creatures[pa]["genome"])
                strength = float(rng.choice([.4, .8, 1.4], p=[.4, .4, .2]))
                child = mutate(child, rng, strength, structural=.18)
                nxt.append(new(child, pa, gen + 1))
            for _ in range(n_new):
                nxt.append(new(random_genome(rng), None, gen + 1))
            pop = nxt
    finally:
        if pool:
            pool.close()
            pool.join()
    # record the best of each generation (a creature kept across generations is recorded once)
    replays: dict = {}
    shapes: dict = {}
    want = []
    for gd in gens:
        for i in gd["ids"][:top_k]:
            if i not in want:
                want.append(i)
    say(f"recording {len(want)} replays")
    for n, i in enumerate(want):
        if check:
            check()
        r = simulate(creatures[i]["genome"], course, duration, record_fps=record_fps)
        replays[i] = r["rec"]
        shapes[i] = describe(creatures[i]["genome"], course)
    params = dict(generations=generations, population=population, seed=seed, duration=duration, top_k=top_k, species=SPECIES_NAMES)
    return CreatureStudy(course=course, params=params, creatures=creatures, generations=gens, replays=replays, shapes=shapes, record_fps=record_fps)
