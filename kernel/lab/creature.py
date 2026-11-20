"""Parametric legged creatures compiled to MuJoCo, plus a locomotion environment.

A `Morphology` is a small genome (body size, number of legs, segment lengths, motor strength,
gait parameters). `build_xml` turns it into valid MJCF. `LocomotionEnv` wraps the model for
open-loop (CPG gait) or closed-loop (learned policy) control over optionally rugged terrain.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict, fields
import math

import numpy as np
import mujoco

# genome vector layout: name, low, high
GENES = [
    ("n_legs", 2, 6), ("body_len", 0.25, 0.8), ("body_wid", 0.15, 0.5), ("body_hgt", 0.05, 0.2),
    ("thigh", 0.1, 0.5), ("shin", 0.1, 0.5), ("leg_thick", 0.015, 0.06), ("gear", 10.0, 80.0),
    ("freq", 0.8, 3.5), ("amp_hip", 0.2, 1.0), ("amp_knee", 0.2, 1.1), ("phase_off", 0.0, 3.1416),
]
GENE_NAMES = [g[0] for g in GENES]


@dataclass
class Morphology:
    n_legs: int = 4
    body_len: float = 0.5
    body_wid: float = 0.3
    body_hgt: float = 0.1
    thigh: float = 0.25
    shin: float = 0.25
    leg_thick: float = 0.03
    gear: float = 40.0
    freq: float = 2.0
    amp_hip: float = 0.5
    amp_knee: float = 0.6
    phase_off: float = 1.57

    @classmethod
    def from_dict(cls, d: dict) -> "Morphology":
        """Build from a dict such as `describe()` output; derived keys (est_mass_kg, leg_span_m) are ignored."""
        valid = {f.name for f in fields(cls)}
        unknown = sorted(set(d) - valid - {"est_mass_kg", "leg_span_m"})
        if unknown:
            raise ValueError(f"unknown morphology fields {unknown}; valid: {sorted(valid)}")
        return cls(**{k: d[k] for k in d if k in valid})

    @classmethod
    def from_vector(cls, x) -> "Morphology":
        """Decode a vector in [0,1]^12 into a legal morphology."""
        x = np.clip(np.asarray(x, float), 0, 1)
        vals = {}
        for (name, lo, hi), u in zip(GENES, x):
            v = lo + (hi - lo) * u
            vals[name] = int(round(v)) if name == "n_legs" else float(v)
        return cls(**vals)

    def to_vector(self) -> np.ndarray:
        return np.array([(getattr(self, n) - lo) / (hi - lo) for n, lo, hi in GENES])

    def mass_estimate(self) -> float:
        body = 400 * self.body_len * self.body_wid * self.body_hgt * 8
        legs = self.n_legs * 400 * math.pi * self.leg_thick ** 2 * (self.thigh + self.shin)
        return body + legs

    def describe(self) -> dict:
        d = asdict(self)
        d["est_mass_kg"] = round(self.mass_estimate(), 2)
        d["leg_span_m"] = round(self.thigh + self.shin, 3)
        return d


def leg_mounts(m: Morphology):
    """(x, y, side) anchor points distributed along both sides of the torso."""
    n = m.n_legs
    pairs = max(1, math.ceil(n / 2))
    xs = np.linspace(m.body_len * 0.8, -m.body_len * 0.8, pairs) if pairs > 1 else np.array([0.0])
    mounts = []
    for i in range(n):
        side = 1 if i % 2 == 0 else -1
        mounts.append((float(xs[min(i // 2, pairs - 1)]), side * m.body_wid, side))
    return mounts


def terrain_data(roughness: float, n: int = 64, seed: int = 0) -> np.ndarray:
    """Heightfield in [0,1]. Flat near the start (x<0.15) so creatures can stand first."""
    rng = np.random.default_rng(seed)
    coarse = rng.random((9, 9))
    xs = np.linspace(0, 8, n)
    ix = np.floor(xs).astype(int).clip(0, 7); fx = xs - ix
    rows = coarse[ix][:, :] * (1 - fx)[:, None] + coarse[ix + 1] * fx[:, None]
    iy = ix
    data = rows[:, iy] * (1 - fx)[None, :] + rows[:, iy + 1] * fx[None, :]
    data = (data - data.min()) / max(np.ptp(data), 1e-9)
    ramp = np.clip((np.linspace(0, 1, n) - 0.12) / 0.1, 0, 1)
    return data * ramp[None, :] * roughness


def build_xml(m: Morphology, rough: float = 0.0, gravity: float = 9.81) -> str:
    z0 = m.thigh + m.shin + m.body_hgt + 0.05
    legs, acts = [], []
    for i, (px, py, side) in enumerate(leg_mounts(m)):
        legs.append(f"""
      <body name="leg{i}" pos="{px:.3f} {py:.3f} 0">
        <joint name="hip{i}" type="hinge" axis="0 1 0" range="-1.2 1.2" damping="0.6"/>
        <geom type="capsule" fromto="0 0 0 0 0 {-m.thigh:.3f}" size="{m.leg_thick:.3f}" rgba="0.85 0.55 0.2 1"/>
        <body name="shin{i}" pos="0 0 {-m.thigh:.3f}">
          <joint name="knee{i}" type="hinge" axis="0 1 0" range="-1.6 0.1" damping="0.4"/>
          <geom type="capsule" fromto="0 0 0 0 0 {-m.shin:.3f}" size="{m.leg_thick * 0.85:.3f}" rgba="0.95 0.75 0.3 1" friction="1.2 0.02 0.001"/>
        </body>
      </body>""")
        acts.append(f'<motor name="mhip{i}" joint="hip{i}" gear="{m.gear:.1f}" ctrlrange="-1 1"/>'
                    f'<motor name="mknee{i}" joint="knee{i}" gear="{m.gear:.1f}" ctrlrange="-1 1"/>')
    hf_asset = f'<hfield name="terrain" nrow="64" ncol="64" size="12 3 {max(rough, 0.01):.3f} 0.2"/>'
    hf_geom = '<geom name="terrain" type="hfield" hfield="terrain" pos="0 0 0" rgba="0.55 0.5 0.42 1" friction="1.0 0.02 0.001"/>'
    return f"""<mujoco model="creature">
  <compiler angle="radian"/>
  <option timestep="0.004" integrator="implicitfast" gravity="0 0 -{gravity:.3f}"/>
  <visual><global offwidth="1280" offheight="720"/><quality shadowsize="8192"/><map shadowclip="1.5" znear="0.02"/><headlight ambient="0.45 0.45 0.45" diffuse="0.8 0.8 0.8"/></visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.55 0.7 0.9" rgb2="0.1 0.12 0.2" width="256" height="256"/>
    {hf_asset}
  </asset>
  <worldbody>
    <light pos="2 -3 6" dir="-0.3 0.5 -1" directional="true" diffuse="0.9 0.9 0.85"/>
    {hf_geom}
    <body name="torso" pos="-9 0 {z0:.3f}">
      <freejoint name="root"/>
      <geom name="torso_geom" type="box" size="{m.body_len:.3f} {m.body_wid:.3f} {m.body_hgt:.3f}" rgba="0.2 0.5 0.8 1" mass="{max(m.mass_estimate() * 0.5, 0.5):.2f}"/>
      <site name="imu" pos="0 0 0"/>
      {''.join(legs)}
    </body>
  </worldbody>
  <actuator>{''.join(acts)}</actuator>
  <sensor><framepos name="pos" objtype="body" objname="torso"/><framequat name="quat" objtype="body" objname="torso"/></sensor>
</mujoco>"""


class LocomotionEnv:
    """Gym-like env. action = normalised joint targets (2 per leg). obs = proprioception."""

    def __init__(self, morph: Morphology, rough: float = 0.0, seed: int = 0, horizon_s: float = 8.0,
                 control_dt: float = 0.02, gravity: float = 9.81):
        self.m = morph
        self.rough = rough
        self.model = mujoco.MjModel.from_xml_string(build_xml(morph, rough, gravity))
        self.model.hfield_data[:] = terrain_data(rough, seed=seed).ravel()
        self.data = mujoco.MjData(self.model)
        self.sub = max(1, int(round(control_dt / self.model.opt.timestep)))
        self.horizon = int(horizon_s / (self.sub * self.model.opt.timestep))
        self.n_act = self.model.nu
        self.obs_dim = len(self._obs())
        self.t = 0
        self.x0 = 0.0

    def _obs(self):
        d = self.data
        q = d.qpos; v = d.qvel
        quat = q[3:7]
        w, x, y, z = quat
        up = np.array([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)])
        return np.concatenate([q[7:], v[6:] * 0.1, up, v[:3] * 0.5, v[3:6] * 0.1])

    def reset(self):
        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        for _ in range(100):
            mujoco.mj_step(self.model, self.data)
        self.t = 0
        self.x0 = float(self.data.qpos[0])
        return self._obs()

    def step(self, action):
        a = np.clip(action, -1, 1)
        self.data.ctrl[:] = a
        for _ in range(self.sub):
            mujoco.mj_step(self.model, self.data)
        self.t += 1
        d = self.data
        vx = float(d.qvel[0])
        up_z = float(self._obs()[2 * self.n_act + 2])
        energy = float(np.mean(a ** 2))
        reward = vx - 0.05 * energy + 0.02 * up_z
        fallen = up_z < 0.3 or not np.all(np.isfinite(d.qpos)) or d.qpos[2] < 0.04
        done = fallen or self.t >= self.horizon or d.qpos[0] > 11.0
        return self._obs(), reward, done, {"x": float(d.qpos[0]), "fallen": fallen, "energy": energy}

    # ---- open-loop gait (central pattern generator) ---------------------------------------
    def gait_action(self, t: float) -> np.ndarray:
        m = self.m
        a = np.zeros(self.n_act)
        for i, (_, _, side) in enumerate(leg_mounts(m)):
            ph = 2 * math.pi * m.freq * t + (0.0 if (i // 2 + (i % 2)) % 2 == 0 else m.phase_off)
            a[2 * i] = m.amp_hip * math.sin(ph)
            a[2 * i + 1] = m.amp_knee * math.sin(ph + math.pi / 2 + 0.6)
        return a

    def rollout_gait(self, record: bool = False, width: int = 800, height: int = 450, every: int = 2, label: str = "",
                     record_traj: bool = False, max_seconds: float | None = None):
        obs = self.reset()
        frames, xs = [], []
        trec = None
        if record_traj:
            from .trajectory import TrajectoryRecorder
            trec = TrajectoryRecorder(self.model); trec.capture(self.data)
        rec = None
        if record:
            from .cinema import Recorder
            rec = Recorder(self.model, width, height, label=label)
        total_energy, done, info, k = 0.0, False, {"x": 0.0, "fallen": False}, 0
        step_dt = self.sub * self.model.opt.timestep
        while not done:
            if max_seconds is not None and k * step_dt >= max_seconds:
                break
            obs, r, done, info = self.step(self.gait_action(self.t * self.sub * self.model.opt.timestep))
            total_energy += info["energy"]
            xs.append(info["x"])
            if trec is not None and (k + 1) % every == 0:
                trec.capture(self.data)
            if record and k % every == 0:
                frames.append(rec.frame(self.data, self.x0, self.horizon // every))
            k += 1
        if rec:
            rec.close()
        dist = info["x"] - self.x0
        if frames:
            from .cinema import wrap_clip, rollout_outcome
            ok, head, detail = rollout_outcome(info, dist, k * step_dt)
            frames = wrap_clip(frames, ok, head, detail, fps=int(round(1.0 / (step_dt * every))))
        out = {"distance": dist, "fallen": info["fallen"], "energy": total_energy / max(k, 1),
               "steps": k, "frames": frames, "xs": xs}
        if trec is not None:
            out["trajectory"] = trec.finish(1.0 / (step_dt * every))
        return out
