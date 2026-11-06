"""Measurement helpers for experiment hooks (step / metrics)."""
from __future__ import annotations
import mujoco
import numpy as np


def body_id(model, name):
    return mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, name)


def body_pos(model, data, name):
    return data.xpos[body_id(model, name)].copy()


def tilt_deg(model, data, name):
    """Angle between the body's local z axis and world z (0 = upright, 90 = lying down)."""
    zax = data.xmat[body_id(model, name)].reshape(3, 3)[:, 2]
    return float(np.degrees(np.arccos(np.clip(zax[2], -1, 1))))


def fallen(model, data, name, threshold_deg=60.0):
    return tilt_deg(model, data, name) > threshold_deg


def joint_value(model, data, name):
    j = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
    return float(data.qpos[model.jnt_qposadr[j]])


def kick(model, data, name, velocity):
    """Give a free body an initial linear velocity (call from setup)."""
    b = body_id(model, name); adr = model.body_dofadr[b]
    data.qvel[adr:adr + 3] = velocity


def speed(model, data, name):
    b = body_id(model, name); return float(np.linalg.norm(data.cvel[b][3:6]))


def sensor_value(model, data, name):
    s = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, name)
    a, d = model.sensor_adr[s], model.sensor_dim[s]
    return data.sensordata[a:a + d].copy()


class Peak:
    """Track the running maximum of a scalar. Impact peaks are short, so experiments that need them should set CHECK_DT equal to the
    model timestep (the harness then calls step() after every physics step)."""
    def __init__(self):
        self.value, self.t = -np.inf, None

    def update(self, v, t):
        if v > self.value:
            self.value, self.t = float(v), float(t)
        return self.value


def max_contact_force(model, data, body_names=None):
    """Largest contact force magnitude (N) in this step, optionally restricted to contacts that involve the given bodies."""
    ids = None if body_names is None else {body_id(model, n) for n in body_names}
    best = 0.0; f6 = np.zeros(6)
    for i in range(data.ncon):
        c = data.contact[i]
        if ids is not None and model.geom_bodyid[c.geom1] not in ids and model.geom_bodyid[c.geom2] not in ids:
            continue
        mujoco.mj_contactForce(model, data, i, f6)
        best = max(best, float(np.linalg.norm(f6[:3])))
    return best


def ground_z(spec, xs, ys, z_from=200.0):
    """Terrain height under (xs, ys) of the WORLD in `spec` (ray cast down on a compiled copy). Use it to place things on a heightfield."""
    m = spec.copy().compile(); d = mujoco.MjData(m); mujoco.mj_forward(m, d)
    out = []
    gid = np.zeros(1, dtype=np.int32)
    for x, y in zip(np.atleast_1d(xs), np.atleast_1d(ys)):
        dist = mujoco.mj_ray(m, d, np.array([x, y, z_from]), np.array([0, 0, -1.0]), None, 1, -1, gid)
        out.append(z_from - dist if dist >= 0 else np.nan)
    return np.array(out)
