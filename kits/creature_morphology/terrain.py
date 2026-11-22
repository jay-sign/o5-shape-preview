"""Rough-terrain, variable-gravity locomotion for agentforge morphology genomes (MuJoCo).

agentforge's own evaluator walks on a flat plane at 9.81 m/s^2. This module keeps its genome (`MorphologyGenome`), its
MJCF compiler and its oscillator gait, and swaps the floor for a heightfield and the gravity for the chosen planet's.
The search vector is the genome vector plus three gait genes (frequency, knee phase, left/right phase).
"""
from __future__ import annotations

import math

import numpy as np

import libs_path  # noqa: F401

START_X = -9.0           # spawn point on the 24 m long field; the first third is flat so creatures can stand first
FIELD_HALF_X, FIELD_HALF_Y = 12.0, 3.0
GAIT_LOW = (1.0, 0.0, 0.0)    # oscillator frequency (Hz), knee phase lead (rad), left/right phase offset (rad)
GAIT_HIGH = (4.0, 6.283, 3.1416)
GENE_LABELS = ["trunk_length", "trunk_radius", "num_limbs", "limb_length_1", "limb_length_2", "limb_radius",
               "joint_range", "joint_damping", "gear", "gait_hz", "knee_phase", "side_phase"]


def bounds() -> tuple[np.ndarray, np.ndarray]:
    from agentforge.evolve.morphology import MorphologyGenome
    low, high = MorphologyGenome.get_bounds()
    return np.concatenate([low, GAIT_LOW]), np.concatenate([high, GAIT_HIGH])


def split(vec) -> tuple["MorphologyGenome", tuple[float, float, float]]:
    from agentforge.evolve.morphology import MorphologyGenome
    v = np.asarray(vec, float)
    return MorphologyGenome.from_vector(v[:9]), (float(v[9]), float(v[10]), float(v[11]))


def terrain_heights(roughness: float, seed: int, n: int = 64) -> np.ndarray:
    """Heightfield in metres: value noise, flat for the first ~12 percent of the length."""
    from kernel.lab.creature import terrain_data
    return terrain_data(roughness, n=n, seed=seed)


def build_xml(genome, roughness: float, gravity: float) -> str:
    """The genome's own MJCF with the floor replaced by a heightfield and gravity set."""
    xml = genome.to_mjcf("creature")
    relief = max(roughness, 0.01)
    xml = xml.replace('gravity="0 0 -9.81"', f'gravity="0 0 -{gravity:.3f}"')
    xml = xml.replace('<worldbody>', f'<asset><hfield name="terrain" nrow="64" ncol="64" '
                      f'size="{FIELD_HALF_X} {FIELD_HALF_Y} {relief:.3f} 0.2"/></asset>\n  <worldbody>', 1)
    xml = xml.replace('<geom name="floor" type="plane" size="50 10 0.1" pos="0 0 0"/>',
                      '<geom name="floor" type="hfield" hfield="terrain" pos="0 0 0" rgba="0.55 0.5 0.42 1"/>')
    spawn = genome.limb_length_1 + genome.limb_length_2 + genome.trunk_radius + 0.1
    xml = xml.replace(f'<body name="torso" pos="0 0 {spawn:.3f}">',
                      f'<body name="torso" pos="{START_X} 0 {spawn + 0.05:.3f}">', 1)
    return xml


def _height_at(hf: np.ndarray, x: float, y: float) -> float:
    n = hf.shape[0]
    cx = int(np.clip((x + FIELD_HALF_X) / (2 * FIELD_HALF_X) * (n - 1), 0, n - 1))
    cy = int(np.clip((y + FIELD_HALF_Y) / (2 * FIELD_HALF_Y) * (n - 1), 0, n - 1))
    return float(hf[cy, cx])


def rollout(vec, roughness: float, gravity: float, seed: int, seconds: float = 6.0, record: bool = False,
            every: int = 2) -> dict:
    """Walk one creature on one terrain. Returns distance, energy, fell, steps and optionally a trajectory."""
    import mujoco
    genome, (hz, knee_ph, side_ph) = split(vec)
    model = mujoco.MjModel.from_xml_string(build_xml(genome, roughness, gravity))
    hf = terrain_heights(roughness, seed)
    model.hfield_data[:] = hf.ravel()
    data = mujoco.MjData(model)
    rec = None
    if record:
        from kernel.lab.trajectory import TrajectoryRecorder
        rec = TrajectoryRecorder(model)
    mujoco.mj_forward(model, data)
    if rec is not None:
        rec.capture(data)
    dt = float(model.opt.timestep)
    steps = int(seconds / dt)
    x0, energy, fell, leg = float(data.qpos[0]), 0.0, False, genome.limb_length_1 + genome.limb_length_2
    done_at = steps
    for k in range(steps):
        t = k * dt
        for a in range(model.nu):
            c = math.sin(2 * math.pi * hz * t + (a % 2) * knee_ph + ((a // 2) % 2) * side_ph)
            data.ctrl[a] = c
            energy += c * c
        mujoco.mj_step(model, data)
        if rec is not None and (k + 1) % every == 0:
            rec.capture(data)
        x, y, z = float(data.qpos[0]), float(data.qpos[1]), float(data.qpos[2])
        if not np.all(np.isfinite(data.qpos)):
            fell, done_at = True, k
            break
        qw, qx, qy, qz = data.qpos[3:7]
        up_z = 1 - 2 * (qx * qx + qy * qy)
        if z - _height_at(hf, x, y) < leg * 0.25 or up_z < 0.2 or abs(y) > FIELD_HALF_Y - 0.2:
            fell, done_at = True, k
            break
        if x > FIELD_HALF_X - 1.0:
            done_at = k
            break
    out = {"distance": float(data.qpos[0]) - x0, "energy": energy / max(done_at, 1), "fell": fell,
           "seconds": done_at * dt, "mass": float(np.sum(model.body_mass)), "limbs": genome.num_limbs}
    if rec is not None:
        out["trajectory"] = rec.finish(1.0 / (dt * every))
    return out


def fitness(vec, roughness: float, gravity: float, seeds, seconds: float = 6.0) -> tuple[float, dict]:
    """Mean over terrains of distance walked, minus a penalty for falling and a small energy cost."""
    rs = [rollout(vec, roughness, gravity, sd, seconds) for sd in seeds]
    score = float(np.mean([r["distance"] - (1.5 if r["fell"] else 0.0) - 0.05 * r["energy"] for r in rs]))
    return score, {"distance": float(np.mean([r["distance"] for r in rs])), "falls": int(sum(r["fell"] for r in rs)),
                   "mass": rs[0]["mass"], "limbs": rs[0]["limbs"]}
