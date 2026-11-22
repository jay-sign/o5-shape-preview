"""Domino chains on a path (straight, curve, ramp, stairs) ending in a bell, built and simulated with MuJoCo.

Everything is plain rigid-body physics: a ball rolls down a short launch ramp, hits the first domino, and the chain
either carries on to the bell or stalls. Nothing is pushed by script after the first step.
"""
from __future__ import annotations

import math

import mujoco
import numpy as np

from kernel.lab.trajectory import TrajectoryRecorder
from shape.parts.shapes import _qmul, _qyaw

PATHS = ("straight", "curve", "ramp", "stairs")


def _qpitch(a: float):
    return [math.cos(a / 2), 0.0, math.sin(a / 2), 0.0]


def waypoints(kind: str, length: float, height: float) -> tuple[list[tuple[float, float, float]], list[dict]]:
    """Polyline (x, y, z) the dominoes stand on, plus the slabs that hold them above the floor."""
    L = max(length, 6 * height)
    slabs: list[dict] = []
    if kind == "straight":
        return [(0, 0, 0), (L, 0, 0)], slabs
    if kind == "curve":
        n = 24
        pts = [(L * i / n, 0.35 * L * math.sin(2 * math.pi * i / n * 0.9) / 2.2, 0.0) for i in range(n + 1)]
        return pts, slabs
    if kind == "ramp":
        ang = math.radians(5.0)
        a, run = 0.25 * L, 0.45 * L
        rise = run * math.tan(ang)
        pts = [(0, 0, 0), (a, 0, 0), (a + run, 0, rise), (L, 0, rise)]
        slabs = [{"p0": pts[1], "p1": pts[2], "kind": "ramp"}, {"p0": pts[2], "p1": (pts[3][0] + 0.25, 0, rise), "kind": "block"}]
        return pts, slabs
    raise ValueError(f"path must be one of {PATHS}")


def _along(pts: np.ndarray, s: np.ndarray):
    """Positions, yaw and pitch at arc lengths ``s`` along a 3D polyline (extrapolated past the ends)."""
    seg = np.diff(pts, axis=0)
    ln = np.linalg.norm(seg, axis=1)
    keep = ln > 1e-9
    seg, ln, start = seg[keep], ln[keep], pts[:-1][keep]
    cum = np.concatenate([[0], np.cumsum(ln)])
    out = []
    for si in s:
        k = int(np.clip(np.searchsorted(cum, si, side="right") - 1, 0, len(ln) - 1))
        u = seg[k] / ln[k]
        p = start[k] + u * (si - cum[k])
        out.append((p, math.atan2(u[1], u[0]), math.asin(float(np.clip(u[2], -1, 1)))))
    return out, float(cum[-1])


def build_chain(kind: str = "straight", n: int = 24, height: float = 0.05, spacing_ratio: float = 0.7, launch_height: float = 0.07,
                ball_radius_ratio: float = 0.35, ball_mass: float = 0.02, bell: bool = True, jitter: float = 0.0, seed: int = 0,
                friction: float = 0.6):
    """Returns (model, info). ``spacing_ratio`` is centre-to-centre spacing divided by domino height."""
    if kind not in PATHS:
        raise ValueError(f"path must be one of {PATHS}")
    rng = np.random.default_rng(seed)
    H = float(height)
    w, t = H / 2, H / 6
    d = spacing_ratio * H
    s = np.arange(n) * d
    if kind == "stairs":                                    # treads of m dominoes, each tread a block 18% of a domino higher
        m, rise = 5, 0.18 * H
        place = [(np.array([si, 0.0, (i // m) * rise]), 0.0, 0.0) for i, si in enumerate(s)]
        top_k = (n - 1) // m
        slabs = [{"p0": (((k * m) - 0.5) * d, 0, k * rise), "p1": ((((k + 1) * m) - 0.5) * d if k < top_k else s[-1] + 0.3, 0, k * rise), "kind": "block"}
                 for k in range(1, top_k + 1)]
        total = float(s[-1])
        pts_list = [(0, 0, 0)]
    else:
        pts_list, slabs = waypoints(kind, (n - 1) * d + 0.001, H)
        pts = np.array(pts_list, float)
        _, total = _along(pts, np.array([0.0]))             # arc length is measured along the surface, so spacing is surface spacing
        if s[-1] > total:                                   # the path is shorter than the chain needs: carry straight on
            pts = np.vstack([pts, pts[-1] + (pts[-1] - pts[-2]) / np.linalg.norm(pts[-1] - pts[-2]) * (s[-1] - total + 6 * d)])
        place, total = _along(pts, s)

    spec = mujoco.MjSpec()
    spec.option.timestep = 0.001
    spec.option.gravity = [0, 0, -9.81]
    spec.worldbody.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[20, 20, 0.1], rgba=[0.86, 0.85, 0.82, 1],
                            friction=[0.8, 0.005, 0.0001])

    # slabs that lift the track (ramp, plateau, steps); each is a fixed body so replay can draw it
    for i, sl in enumerate(slabs):
        p0, p1 = np.array(sl["p0"], float), np.array(sl["p1"], float)
        if sl["kind"] == "ramp":
            mid, dvec = (p0 + p1) / 2, p1 - p0
            ln = float(np.linalg.norm(dvec)); a = math.asin(dvec[2] / ln)
            nrm = np.array([-math.sin(a), 0, math.cos(a)])
            th = 0.03
            b = spec.worldbody.add_body(name=f"slab{i}", pos=list(mid - nrm * th / 2), quat=_qpitch(-a))
            b.add_geom(name=f"slab{i}_g", type=mujoco.mjtGeom.mjGEOM_BOX, size=[ln / 2 + 0.02, 0.18 * max(1, H / 0.05), th / 2],
                       friction=[friction + 0.2, 0.005, 0.0001], rgba=[0.62, 0.55, 0.45, 1])
        else:                                                # block from the floor up to the surface height
            hz = p0[2]
            if hz < 1e-6:
                continue
            mid = (p0 + p1) / 2
            b = spec.worldbody.add_body(name=f"slab{i}", pos=[mid[0], mid[1], hz / 2])
            b.add_geom(name=f"slab{i}_g", type=mujoco.mjtGeom.mjGEOM_BOX, size=[abs(p1[0] - p0[0]) / 2 + 0.04, 0.18 * max(1, H / 0.05), hz / 2],
                       friction=[friction + 0.2, 0.005, 0.0001], rgba=[0.62, 0.55, 0.45, 1])
    names = []
    for i, (p, yaw, pitch) in enumerate(place):
        jy = rng.normal(0, jitter * d) if jitter else 0.0
        jx = rng.normal(0, jitter * d * 0.5) if jitter else 0.0
        c, sn = math.cos(yaw), math.sin(yaw)
        pos = [p[0] + jx * c - jy * sn, p[1] + jx * sn + jy * c, p[2] + H / 2 + 2e-4]
        q = _qmul(_qyaw(yaw), _qpitch(-pitch))
        pos[0] += math.sin(pitch) * 0.0
        b = spec.worldbody.add_body(name=f"dom{i}", pos=pos, quat=q)
        b.add_freejoint(name=f"dom{i}_free")
        import colorsys
        rgb = colorsys.hsv_to_rgb(0.02 + 0.55 * i / max(n - 1, 1), 0.7, 0.9)
        b.add_geom(name=f"dom{i}_g", type=mujoco.mjtGeom.mjGEOM_BOX, size=[t / 2, w / 2, H / 2], density=600.0,
                   friction=[friction, 0.005, 0.0001], rgba=[*rgb, 1])
        names.append(f"dom{i}")

    # trigger: a ball rolls down a short launch ramp into the first domino
    p0, yaw0, _ = place[0]
    u0 = np.array([math.cos(yaw0), math.sin(yaw0), 0.0])
    rb = ball_radius_ratio * H
    ang = math.radians(14.0)
    run = launch_height / math.tan(ang) + 4 * rb
    gap = 0.06 + rb
    end_c = p0 - u0 * (gap + t / 2)
    start_c = end_c - u0 * run
    mid = (start_c + end_c) / 2 + np.array([0, 0, launch_height / 2 - 0.01])
    lb = spec.worldbody.add_body(name="launch", pos=list(mid), quat=_qmul(_qyaw(yaw0), _qpitch(ang)))
    lb.add_geom(name="launch_g", type=mujoco.mjtGeom.mjGEOM_BOX, size=[run / math.cos(ang) / 2, 0.04, 0.01], friction=[0.9, 0.005, 0.0001],
                rgba=[0.45, 0.5, 0.58, 1])
    ball_pos = start_c + u0 * (rb * 1.2) + np.array([0, 0, launch_height + rb + 0.012 - 0.0])
    bb = spec.worldbody.add_body(name="trigger", pos=list(ball_pos)); bb.add_freejoint(name="trigger_free")
    bb.add_geom(name="trigger_g", type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[rb, 0, 0], mass=ball_mass, friction=[0.9, 0.005, 0.0001],
                rgba=[0.9, 0.25, 0.2, 1])

    info = {"names": names, "spacing_m": d, "height": H, "n": n, "path_length_m": float(total), "bell": False}
    if bell:
        pe, yawe, pite = place[-1]
        ue = np.array([math.cos(yawe), math.sin(yawe), 0.0])
        bh = 0.9 * H
        bell_r = 0.35 * H
        gap_b = 0.55 * d + bell_r
        pc = pe + ue * (gap_b + t / 2)
        pivot = [pc[0], pc[1], pe[2] + bh + 0.006 + 0.012]
        axis = (-math.sin(yawe), math.cos(yawe), 0.0)
        bb = spec.worldbody.add_body(name="bell", pos=pivot)
        j = bb.add_joint(name="bell_hinge", type=mujoco.mjtJoint.mjJNT_HINGE, axis=list(axis))
        j.damping = [2e-5, 0.0, 0.0] if hasattr(j.damping, "__len__") else 2e-5
        j.range = [-60.0, 60.0]; j.limited = mujoco.mjtLimited.mjLIMITED_TRUE
        bb.add_geom(name="bell_g", type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[bell_r, bh / 2, 0], pos=[0, 0, -bh / 2], mass=0.015,
                    friction=[0.5, 0.005, 0.0001], rgba=[0.92, 0.7, 0.18, 1])
        bb.add_site(name="bell_site", type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=[bell_r * 1.08, bh / 2 * 1.04, 0], pos=[0, 0, -bh / 2])
        spec.add_sensor(name="bell_touch", type=mujoco.mjtSensor.mjSENS_TOUCH, objtype=mujoco.mjtObj.mjOBJ_SITE, objname="bell_site")
        # stand: two posts and a bar, fixed bodies (visual only: they sit outside the swing path)
        for sgn in (-1, 1):
            off = np.array([-math.sin(yawe), math.cos(yawe), 0.0]) * sgn * (bell_r + 0.012)
            spec.worldbody.add_body(name=f"post{'L' if sgn < 0 else 'R'}", pos=[pivot[0] + off[0], pivot[1] + off[1], (pivot[2] + pe[2]) / 2]).add_geom(
                name=f"post{sgn}_g", type=mujoco.mjtGeom.mjGEOM_BOX, size=[0.006, 0.006, (pivot[2] - pe[2]) / 2], rgba=[0.3, 0.3, 0.34, 1], contype=0, conaffinity=0)
        info.update(bell=True, bell_pos=[float(v) for v in pivot])
    return spec.compile(), info


def simulate(model, info: dict, max_seconds: float | None = None, record: bool = False, capture_fps: float = 60.0,
             cancel=None) -> dict:
    """Run the chain. Returns timings per domino, bell contact / ring times and (optionally) a trajectory."""
    data = mujoco.MjData(model)
    n = info["n"]
    dom_bodies = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, f"dom{i}") for i in range(n)]
    hinge = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, "bell_hinge") if info["bell"] else -1
    h_adr = model.jnt_qposadr[hinge] if hinge >= 0 else 0
    touch_adr = model.sensor_adr[0] if info["bell"] else 0
    max_seconds = max_seconds or (1.5 + 0.12 * n)
    dt = model.opt.timestep
    rec = TrajectoryRecorder(model) if record else None
    cap_every = max(1, int(round(1.0 / capture_fps / dt)))
    topple = np.full(n, np.nan)
    z_up = np.ones(n)
    bell_hit = ring = None
    max_hinge = 0.0
    k, quiet_since = 0, None
    steps = int(max_seconds / dt)
    for k in range(steps):
        mujoco.mj_step(model, data)
        if rec is not None and k % cap_every == 0:
            rec.capture(data)
        if k % 5 == 0:
            xm = data.xmat[dom_bodies][:, 8]                       # z component of each local z axis
            tilt = np.degrees(np.arccos(np.clip(xm, -1, 1)))
            newly = (tilt > 35) & np.isnan(topple)
            topple[newly] = data.time
            if info["bell"]:
                if bell_hit is None and data.sensordata[touch_adr] > 0:
                    bell_hit = data.time
                a = abs(float(data.qpos[h_adr])); max_hinge = max(max_hinge, a)
                if ring is None and a > 0.12:
                    ring = data.time
            if k % 50 == 0:
                if cancel is not None and cancel():
                    break
                moving = float(np.abs(data.qvel).max()) > 0.02
                if data.time > 0.6 and not moving:
                    quiet_since = quiet_since if quiet_since is not None else data.time
                    if data.time - quiet_since > 0.4:
                        break
                else:
                    quiet_since = None
    fallen_n = int(np.sum(~np.isnan(topple)))
    first_missing = next((i for i in range(n) if np.isnan(topple[i])), None)
    out = {"fallen": fallen_n, "n": n, "fallen_fraction": fallen_n / n, "first_unfallen": first_missing,
           "completes": bool(ring is not None) if info["bell"] else bool(fallen_n == n),
           "bell_hit_s": bell_hit, "bell_ring_s": ring, "bell_max_angle_deg": math.degrees(max_hinge), "sim_s": float(data.time),
           "topple_times": [None if np.isnan(v) else float(v) for v in topple]}
    if fallen_n >= 2:
        ts = np.array([v for v in topple if not np.isnan(v)])
        span = ts.max() - ts.min()
        out["front_speed_m_s"] = float(info["spacing_m"] * (fallen_n - 1) / span) if span > 0 else None
    if rec is not None:
        out["recorder"] = rec
    return out
