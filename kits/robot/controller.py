"""SIMBICON-style walking controller for the o5 humanoid.

A two-state machine (right leg on the ground, left leg on the ground) with PD joint control and
balance feedback on where the swing foot lands. It is the low-level "walk skill" the robot kit
builds on: speed and steering are inputs, the rest is balance.

Sign conventions follow :mod:`kits.robot.humanoid`: hip, knee and ankle pitch are positive for flexion.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict, fields
from typing import Any

import numpy as np

from .humanoid import JOINTS, force_limits

# ---------------------------------------------------------------------------
# parameters
# ---------------------------------------------------------------------------

PARAM_ORDER = [
    # (name, default, low, high)
    ("duration", 0.42, 0.28, 0.70),         # state length (s)
    ("min_swing", 0.18, 0.08, 0.35),        # earliest foot-strike transition (s)
    ("sw_hip", 0.42, 0.0, 0.9),             # swing hip flexion target (rad)
    ("sw_knee", 0.9, 0.2, 1.6),             # swing knee flexion
    ("sw_ankle", 0.15, -0.4, 0.6),          # swing ankle (toes up +)
    ("st_knee", 0.12, 0.0, 0.5),            # stance knee flexion
    ("st_ankle", 0.0, -0.4, 0.4),
    ("cd", 0.5, 0.0, 2.0),                  # sagittal: swing hip response to COM offset
    ("cv", 0.2, 0.0, 1.0),                  # sagittal: ... to COM velocity
    ("cd_c", 0.5, 0.0, 3.0),                # coronal
    ("cv_c", 0.2, 0.0, 1.5),
    ("hip_x0", 0.05, 0.0, 0.2),             # outward swing-leg bias
    ("torso_pitch", 0.08, -0.1, 0.3),       # desired forward lean
    ("kp_torso", 2.0, 0.0, 6.0),            # stance hip pitch response to torso lean
    ("kd_torso", 0.35, 0.0, 1.5),
    ("kp_roll", 1.8, 0.0, 6.0),
    ("kd_roll", 0.3, 0.0, 1.5),
    ("kp_ankle", 1.0, 0.0, 3.0),            # foot-flat feedback
    ("gain_scale", 1.0, 0.5, 1.6),          # overall PD stiffness
    ("kz", 0.4, 0.0, 1.2),                  # swing-hip yaw response to heading error (turning)
]
PARAM_NAMES = [p[0] for p in PARAM_ORDER]
PARAM_DEFAULTS = {p[0]: p[1] for p in PARAM_ORDER}
PARAM_LOW = np.array([p[2] for p in PARAM_ORDER], dtype=float)
PARAM_HIGH = np.array([p[3] for p in PARAM_ORDER], dtype=float)


def params_from_unit(x) -> dict[str, float]:
    x = np.clip(np.asarray(x, dtype=float), 0.0, 1.0)
    vals = PARAM_LOW + x * (PARAM_HIGH - PARAM_LOW)
    return {n: float(v) for n, v in zip(PARAM_NAMES, vals)}


def unit_from_params(p: dict[str, float]):
    v = np.array([p.get(n, PARAM_DEFAULTS[n]) for n in PARAM_NAMES], dtype=float)
    return (v - PARAM_LOW) / (PARAM_HIGH - PARAM_LOW)


# PD gains (kp N·m/rad, kd) for the joints the machine drives
_KP = {"hip_y": 480.0, "knee": 420.0, "ankle_y": 220.0, "hip_x": 400.0, "hip_z": 240.0, "abdomen": 280.0, "arm": 40.0}


class Walker:
    """The controller. Create it with a compiled model, call :meth:`step` once per physics step."""

    def __init__(self, model, params: dict[str, float] | None = None):
        import mujoco

        self.mj = mujoco
        self.m = model
        self.p = {**PARAM_DEFAULTS, **(params or {})}
        self.j_qpos = {n: model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in JOINTS}
        self.j_dof = {n: model.jnt_dofadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in JOINTS}
        self.u = {n: i for i, n in enumerate(JOINTS)}
        self.limit = force_limits()
        self.body = {n: mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, n) for n in ("pelvis", "torso", "right_foot", "left_foot")}
        self.geom_sole = {s: mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{s}_sole") for s in ("right", "left")}
        self.geom_floor = {mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "floor")}
        self.root = int(model.jnt_bodyid[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, "root")])   # the robot only, not other free bodies in the world
        self.reset()
        self.speed_scale = 1.0     # 0..1.3 scales stride (via swing hip / duration)
        self.target_heading = 0.0  # where to walk (rad, + = left)
        self.max_turn = 0.5        # rad/s
        self.heading = 0.0

    def reset(self, yaw: float = 0.0):
        self.target_heading = yaw
        self.stance = "right"
        self.t_state = 0.0
        self.heading = yaw
        self.steps_taken = 0

    # -- sensing -------------------------------------------------------------
    def _foot_contact(self, d, side: str) -> bool:
        g = self.geom_sole[side]
        for i in range(d.ncon):
            c = d.contact[i]
            if c.geom1 == g or c.geom2 == g:
                other = c.geom2 if c.geom1 == g else c.geom1
                if self.m.geom_bodyid[other] == 0 or self.m.geom_contype[other] == 1:
                    return True
        return False

    @staticmethod
    def _yaw_of(R):
        return math.atan2(R[1, 0], R[0, 0])

    def step(self, d, dt: float | None = None):
        mj, m, p = self.mj, self.m, self.p
        dt = dt if dt is not None else m.opt.timestep
        self.t_state += dt
        stance, swing = (("right", "left") if self.stance == "right" else ("left", "right"))

        mj.mj_subtreeVel(m, d)
        com = d.subtree_com[self.root].copy()
        vcom = d.subtree_linvel[self.root].copy()
        Rp = d.xmat[self.body["pelvis"]].reshape(3, 3)
        Rt = d.xmat[self.body["torso"]].reshape(3, 3)
        yaw = self._yaw_of(Rp)
        self.heading += float(np.clip(self.target_heading - self.heading, -self.max_turn * dt, self.max_turn * dt))
        yaw_err = (self.heading - yaw + math.pi) % (2 * math.pi) - math.pi
        # heading frame
        ch, sh = math.cos(self.heading), math.sin(self.heading)
        rot = np.array([[ch, sh], [-sh, ch]])

        foot_st = d.xpos[self.body[f"{stance}_foot"]]
        rel = rot @ (com[:2] - foot_st[:2])
        vel = rot @ vcom[:2]
        dx, dy = rel
        vx, vy = vel

        # torso attitude relative to the heading frame
        up = Rt[:, 2]
        upl = np.array([ch * up[0] + sh * up[1], -sh * up[0] + ch * up[1]])
        pitch = math.atan2(upl[0], up[2])
        roll = math.atan2(-upl[1], up[2])
        w = d.cvel[self.body["torso"]][:3]            # angular velocity (world)
        wl = np.array([ch * w[0] + sh * w[1], -sh * w[0] + ch * w[1], w[2]])
        pitch_rate, roll_rate = wl[1], -wl[0]

        # state transition
        if self.t_state > p["duration"] or (self.t_state > p["min_swing"] and self._foot_contact(d, swing)):
            self.stance, self.t_state = swing, 0.0
            self.steps_taken += 1
            stance, swing = swing, stance

        scale = p["gain_scale"]
        q = d.qpos
        qd = d.qvel
        ctrl = d.ctrl
        lim = self.limit

        def pd(name, target, kp, kd_ratio=0.09, extra=0.0):
            qi, di = self.j_qpos[name], self.j_dof[name]
            tau = kp * scale * (target - q[qi]) - kp * scale * kd_ratio * qd[di] + extra
            ctrl[self.u[name]] = max(-lim[name], min(lim[name], tau))

        sag = float(np.clip(p["sw_hip"] * self.speed_scale + p["cd"] * dx + p["cv"] * vx, -0.4, 1.3))
        sgn = 1.0 if swing == "left" else -1.0
        lat = float(np.clip(sgn * p["hip_x0"] + p["cd_c"] * dy + p["cv_c"] * vy, -0.45, 0.45))

        # --- swing leg
        pd(f"{swing}_hip_y", sag, _KP["hip_y"])
        pd(f"{swing}_knee", p["sw_knee"], _KP["knee"])
        pd(f"{swing}_ankle_y", p["sw_ankle"], _KP["ankle_y"])
        pd(f"{swing}_hip_x", lat, _KP["hip_x"])
        pd(f"{swing}_hip_z", float(np.clip(p["kz"] * yaw_err, -0.5, 0.5)), _KP["hip_z"])
        pd(f"{swing}_ankle_x", 0.0, 120.0)

        # --- stance leg: hold the torso upright through the hip
        hip_y_t = float(np.clip(p["st_knee"] * 0.0 - p["kp_torso"] * (pitch - p["torso_pitch"]) - p["kd_torso"] * pitch_rate, -0.8, 0.6))
        # (kp_torso is the stance hip's response to forward lean: more extension when leaning forward)
        pd(f"{stance}_hip_y", hip_y_t, _KP["hip_y"])
        pd(f"{stance}_knee", p["st_knee"], _KP["knee"])
        foot_R = d.xmat[self.body[f"{stance}_foot"]].reshape(3, 3)
        foot_pitch = math.atan2(-foot_R[2, 0], foot_R[2, 2]) if False else math.atan2(foot_R[0, 2] * 0 - foot_R[2, 0], foot_R[2, 2])
        pd(f"{stance}_ankle_y", p["st_ankle"] + p["kp_ankle"] * foot_pitch, _KP["ankle_y"])
        hip_x_t = float(np.clip(p["kp_roll"] * 0.0 + (p["kp_roll"] * roll + p["kd_roll"] * roll_rate) * 0.5, -0.4, 0.4))
        pd(f"{stance}_hip_x", hip_x_t, _KP["hip_x"])
        pd(f"{stance}_hip_z", 0.0, _KP["hip_z"])
        pd(f"{stance}_ankle_x", 0.0, 120.0)

        # --- trunk and arms
        pd("abdomen_y", 0.0, _KP["abdomen"])
        pd("abdomen_x", 0.0, _KP["abdomen"])
        pd("abdomen_z", 0.0, _KP["abdomen"])
        sw_arm = 0.25 if swing == "right" else -0.25
        for side, sg in (("right", sw_arm), ("left", -sw_arm)):
            pd(f"{side}_shoulder_y", sg * self.speed_scale, _KP["arm"])
            pd(f"{side}_shoulder_x", 0.12 if side == "left" else -0.12, _KP["arm"])
            pd(f"{side}_elbow", 0.35, _KP["arm"])
        return {"stance": stance, "dx": dx, "vx": vx, "pitch": pitch, "roll": roll}
