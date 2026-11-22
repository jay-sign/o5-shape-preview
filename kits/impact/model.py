"""A vehicle block driven into a wall through an absorber made of nested crush cells (MuJoCo rigid-body physics).

Each cell is a plate on a slide joint nested in the previous one, so cells act in series.
 - foam:    each cell is a spring plus a damper (stiffness / damping per cell)
 - crumple: each cell crushes at a constant force (joint dry friction), like a honeycomb plateau; force may rise cell to cell
 - none:    the block meets the wall directly
Nothing is pushed by script: the block starts with an initial velocity and contacts do the rest.
"""

from __future__ import annotations

import mujoco
import numpy as np

from kernel.lab.trajectory import TrajectoryRecorder

G = 9.81
BLOCK = (0.5, 0.45, 0.3)          # half extents (m)
DEPTH_DEFAULT = 0.7


def design(kind: str, mass: float, speed: float, depth: float = DEPTH_DEFAULT, strength: float = 1.0, cells: int = 7, progressive: float = 0.0) -> dict:
    """Parameters for an absorber. `strength` scales around the ideal constant-force stop (F = m v^2 / 2 depth)."""
    ideal = mass * speed ** 2 / (2 * depth * 0.9)
    d = {"kind": kind, "mass": mass, "speed": speed, "depth": depth, "cells": cells if kind != "none" else 0, "strength": strength, "ideal_force": ideal}
    if kind == "foam":
        # series springs: effective stiffness k/cells; sized so the ideal force is reached at full stroke
        d["stiffness"] = strength * ideal / (0.9 * depth) * cells
        k_eff = d["stiffness"] / cells                      # series springs
        d["damping"] = 0.3 * 2.0 * (k_eff * mass) ** 0.5 * cells   # damping ratio ~0.3: foam mostly keeps what it absorbs
    elif kind == "crumple":
        d["forces"] = [strength * ideal * (1 + progressive * (i / max(1, cells - 1) - 0.5)) for i in range(cells)]
    return d


def build(d: dict) -> mujoco.MjModel:
    n = d["cells"]
    depth = d["depth"]
    cell = depth / n if n else 0.0
    plates = ""
    if n:
        inner = ""
        for i in range(n, 0, -1):
            kind = d["kind"]
            if kind == "foam":
                jnt = f'<joint name="c{i}" type="slide" axis="1 0 0" range="{-0.9 * cell:.4f} 0" limited="true" stiffness="{d["stiffness"]:.2f}" damping="{d["damping"]:.2f}"/>'
            else:
                jnt = f'<joint name="c{i}" type="slide" axis="1 0 0" range="{-0.9 * cell:.4f} 0" limited="true" damping="0"/>'
            inner = (f'<body name="cell{i}" pos="{cell:.4f} 0 0">{jnt}'
                     f'<geom name="plate{i}" type="box" size="0.012 0.5 0.35" mass="3" rgba="{0.95 - 0.08 * i:.2f} {0.55 + 0.04 * i:.2f} 0.2 1" friction="0.1"/>{inner}</body>')
        plates = f'<body name="absorber" pos="0 0 0.35">{inner}</body>'
    acts = ""
    if n and d["kind"] == "crumple":
        acts = "<actuator>" + "".join(f'<velocity name="crush{i}" joint="c{i}" kv="2e6" ctrlrange="0 0" forcerange="-{d["forces"][i - 1]:.1f} {d["forces"][i - 1]:.1f}"/>' for i in range(1, n + 1)) + "</actuator>"
    x0 = depth + 0.012 + BLOCK[0] + 0.15 + 0.02
    xml = f"""<mujoco><option timestep="0.00025" integrator="implicitfast" gravity="0 0 -9.81"/>
    <default><geom solref="0.004 1" solimp="0.95 0.99 0.001" friction="0.4"/></default>
    <worldbody>
      <geom name="floor" type="plane" size="30 6 0.1" rgba="0.55 0.57 0.6 1"/>
      <geom name="wall" type="box" pos="-0.25 0 1.0" size="0.25 3 1.0" rgba="0.35 0.36 0.4 1"/>
      {plates}
      <body name="block" pos="{x0:.4f} 0 {BLOCK[2] + 0.05:.3f}"><freejoint name="blockj"/>
        <geom name="block" type="box" size="{BLOCK[0]} {BLOCK[1]} {BLOCK[2]}" mass="{d['mass']:.1f}" rgba="0.2 0.45 0.85 1" friction="0.1"/>
        <geom name="cabin" type="box" pos="-0.05 0 {BLOCK[2] + 0.12}" size="0.3 0.38 0.12" contype="0" conaffinity="0" mass="0.01" rgba="0.75 0.85 0.95 1"/>
      </body>
    </worldbody>{acts}</mujoco>"""
    m = mujoco.MjModel.from_xml_string(xml)
    return m


def run(d: dict, record: bool = False, capture_fps: float = 300.0, max_seconds: float = 0.6) -> dict:
    """Simulate one impact; returns peak deceleration, stopping distance, energy absorbed and (optionally) a trajectory recorder."""
    m = build(d)
    data = mujoco.MjData(m)
    bj = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "block")
    adr = m.jnt_dofadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "blockj")]
    data.qvel[adr] = -d["speed"]
    mujoco.mj_forward(m, data)
    dt = m.opt.timestep
    rec = TrajectoryRecorder(m) if record else None
    cap_every = max(1, int(round(1.0 / capture_fps / dt)))
    ts, vx, xs = [], [], []
    cell_names = [f"c{i}" for i in range(1, d["cells"] + 1)]
    cell_adr = [m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in cell_names]
    stroke = np.zeros(len(cell_adr))
    x_start = float(data.xpos[bj][0])
    t_contact = None
    x_contact = None
    for k in range(int(max_seconds / dt)):
        mujoco.mj_step(m, data)
        if rec is not None and k % cap_every == 0:
            rec.capture(data)
        ts.append(data.time); vx.append(float(data.qvel[adr])); xs.append(float(data.xpos[bj][0]))
        if cell_adr:
            stroke = np.maximum(stroke, -np.array([data.qpos[a] for a in cell_adr]))
        if t_contact is None and vx[-1] > -d["speed"] * 0.995:
            t_contact = data.time
            x_contact = float(data.xpos[bj][0])
        if t_contact is not None and abs(vx[-1]) < 0.05 and k % 20 == 0 and data.time - t_contact > 0.02:
            break
    ts, vx = np.array(ts), np.array(vx)
    # deceleration filtered over 4 ms (the cabin cannot feel microsecond spikes)
    w = max(1, int(0.004 / dt))
    vs = np.convolve(vx, np.ones(w) / w, mode="same")
    acc = np.gradient(vs, ts)
    peak_g = float(np.max(acc) / G)
    final_v = float(vx[-1])
    ke0 = 0.5 * d["mass"] * d["speed"] ** 2
    ke1 = 0.5 * d["mass"] * final_v ** 2
    x_end = float(data.xpos[bj][0])
    limit = 0.9 * d["depth"] / max(1, d["cells"]) if d["cells"] else 0
    used = float(stroke.sum() / (limit * d["cells"])) if d["cells"] else 1.0
    bottomed = bool(d["cells"] and (stroke >= limit * 0.985).all() and peak_g > 3 * (d["speed"] ** 2 / (2 * d["depth"]) / G))
    out = {"kind": d["kind"], "peak_g": peak_g, "stop_distance_m": float(max(0.0, (x_contact if x_contact is not None else x_start) - float(np.min(xs)))),
           "energy_kj": ke0 / 1000.0, "absorbed_pct": float(100 * (ke0 - ke1) / ke0), "residual_speed_m_s": abs(final_v),
           "absorber_used_pct": 100 * used, "bottomed_out": bottomed, "stopped_at_s": float(ts[-1]), "t_contact_s": t_contact,
           "times": ts[::20].tolist(), "decel_g": (acc[::20] / G).tolist(), "sim_s": float(data.time)}
    if rec is not None:
        out["recorder"] = rec
    return out
