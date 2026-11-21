"""Courses for the humanoid: a track with a start line, gates to pass, and optional walls or boxes.

``build_course`` returns the MJCF world fragment plus the waypoint list; ``run_course`` drives the walk skill
along the waypoints with a heading-steering policy and records the trajectory for replay.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .controller import Walker, PARAM_DEFAULTS
from .humanoid import humanoid_xml
from kernel.lab.trajectory import TrajectoryRecorder

SKILL_DIR = Path(__file__).parent / "skills"


def load_skill(name: str = "walk") -> dict:
    p = SKILL_DIR / f"{name}.json"
    params = dict(PARAM_DEFAULTS)
    if p.exists():
        params.update(json.loads(p.read_text())["params"])
    return params


def build_course(kind: str = "straight", length: float = 18.0, seed: int = 0):
    """World geoms (floor, lane markers, gates/obstacles) and waypoints ``[(x, y), ...]``."""
    rng = np.random.default_rng(seed)
    geoms = ['<geom name="floor" type="plane" size="120 120 0.1" contype="1" conaffinity="2" friction="1.0 0.02 0.002" rgba="0.55 0.57 0.6 1"/>']
    if kind == "slalom":
        wps = [(4.5 + 4.5 * i, (0.7 if i % 2 == 0 else -0.7)) for i in range(max(2, int(length // 4.5)))]
        wps.append((wps[-1][0] + 4.5, 0.0))
    elif kind == "turns":
        wps = [(5.0, 0.0), (10.0, 1.8), (15.0, 1.8), (20.0, 0.0), (25.0, 0.0)]
    else:
        wps = [(length, 0.0)]
    for i, (x, y) in enumerate(wps):
        for sgn in (-1, 1):
            geoms.append(f'<geom name="gate{i}_{sgn}" type="cylinder" pos="{x:.2f} {y + sgn * 1.0:.2f} 0.5" size="0.07 0.5" contype="1" conaffinity="2" rgba="0.95 0.45 0.1 1"/>')
    geoms.append('<geom name="startline" type="box" pos="0 0 0.003" size="0.05 3 0.003" contype="0" conaffinity="0" rgba="1 1 1 1"/>')
    return "\n".join(geoms), wps


def run_course(kind="straight", seconds=30.0, seed=0, skill="walk", fps=30, speed=1.0, params=None):
    import mujoco

    world, wps = build_course(kind, seed=seed)
    m = mujoco.MjModel.from_xml_string(humanoid_xml(world))
    d = mujoco.MjData(m)
    w = Walker(m, params or load_skill(skill)); w.speed_scale = speed
    mujoco.mj_forward(m, d)
    stride = max(1, int(round(1.0 / fps / m.opt.timestep)))
    wp_i, fell_at = 0, None
    rec = TrajectoryRecorder(m)
    for k in range(int(seconds / m.opt.timestep)):
        pos = d.qpos[:2]
        tx, ty = wps[wp_i]
        if math.hypot(tx - pos[0], ty - pos[1]) < 1.2 and wp_i < len(wps) - 1:
            wp_i += 1; tx, ty = wps[wp_i]
        desired = math.atan2(ty - pos[1], tx - pos[0])
        w.target_heading = desired
        w.step(d); mujoco.mj_step(m, d)
        if k % stride == 0:
            rec.capture(d)
        if d.qpos[2] < 0.6:
            fell_at = k * m.opt.timestep; break
        if wp_i == len(wps) - 1 and math.hypot(wps[-1][0] - d.qpos[0], wps[-1][1] - d.qpos[1]) < 0.9:
            break
    return {"trajectory": rec.finish(fps, camera="follow"), "waypoints": wps,
            "fell_at": fell_at, "progress": wp_i + 1.0 - min(1.0, math.hypot(wps[wp_i][0] - d.qpos[0], wps[wp_i][1] - d.qpos[1]) / max(1.0, math.hypot(*wps[wp_i]))), "time": k * m.opt.timestep, "distance": float(d.qpos[0]), "finished": wp_i == len(wps) - 1 and fell_at is None}
