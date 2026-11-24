"""Courses for the humanoid: a track with a start line, waypoints to pass, and hostile terrain.

Arenas: ``straight``, ``turns``, ``slalom`` (gates on a flat floor), ``ruins`` (broken walls with gaps, rocks, rubble and low
steps) and ``debris`` (boxes and beams that fall out of the sky near the path at timed moments).

``build_arena`` returns the MJCF world fragment, the waypoints and the obstacle list; ``run_course`` drives the walk skill
along the waypoints with a heading-steering policy and records the trajectory for replay. Steering only ever sets the
walk controller's target heading (the robot is moved by its own joint torques); falling debris is the one scripted event:
a free body is released above the path at a set time and from then on obeys MuJoCo.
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
ARENAS = ("straight", "turns", "slalom", "ruins", "debris")
_SOLID = 'contype="1" conaffinity="2"'          # collides with the robot (contype 2) and is not pushed by it
_STONES = [(0.50, 0.48, 0.44), (0.58, 0.54, 0.47), (0.42, 0.40, 0.38), (0.62, 0.57, 0.50), (0.47, 0.44, 0.40)]


def load_skill(name: str = "walk") -> dict:
    p = SKILL_DIR / f"{name}.json"
    params = dict(PARAM_DEFAULTS)
    if p.exists():
        params.update(json.loads(p.read_text())["params"])
    return params


def _box(name, x, y, hz, hx, hy, yaw=0.0, rgba=(0.5, 0.48, 0.44), z0=0.0):
    return (f'<geom name="{name}" type="box" pos="{x:.3f} {y:.3f} {z0 + hz:.3f}" size="{hx:.3f} {hy:.3f} {hz:.3f}" '
            f'euler="0 0 {math.degrees(yaw):.1f}" {_SOLID} rgba="{rgba[0]:.2f} {rgba[1]:.2f} {rgba[2]:.2f} 1"/>')


def _rock(name, x, y, rx, ry, rz, yaw=0.0, rgba=(0.45, 0.42, 0.4)):
    return (f'<geom name="{name}" type="ellipsoid" pos="{x:.3f} {y:.3f} {rz * 0.62:.3f}" size="{rx:.3f} {ry:.3f} {rz:.3f}" '
            f'euler="0 0 {math.degrees(yaw):.1f}" {_SOLID} rgba="{rgba[0]:.2f} {rgba[1]:.2f} {rgba[2]:.2f} 1"/>')


def _wall(geoms, obstacles, rng, tag, x, gap_y, half_width=4.2, gap=2.2):
    """A broken wall across the course at ``x`` with a gap centred on ``gap_y``; the blocks are different heights."""
    y = -half_width
    i = 0
    while y <= half_width:
        if abs(y - gap_y) > gap / 2 + 0.36:
            h = float(rng.uniform(0.45, 1.7))
            yaw = float(rng.uniform(-0.12, 0.12))
            c = _STONES[int(rng.integers(len(_STONES)))]
            geoms.append(_box(f"{tag}_b{i}", x, y, h / 2, 0.28, 0.4, yaw, c))
            obstacles.append((x, y, 0.5))
            if h > 1.0 and rng.random() < 0.6:                       # a second course of bricks, broken off unevenly
                h2 = float(rng.uniform(0.25, 0.55))
                geoms.append(_box(f"{tag}_t{i}", x + float(rng.uniform(-0.04, 0.04)), y, h2 / 2, 0.26, 0.37, yaw + 0.1, c, z0=h))
        y += 0.8
        i += 1
    for k in range(3):                                                # rubble spilled beside the gap, never in it
        side = 1 if rng.random() < 0.5 else -1
        ry = gap_y + side * float(rng.uniform(1.25, 1.9))
        s = float(rng.uniform(0.07, 0.15))
        geoms.append(_box(f"{tag}_r{k}", x + float(rng.uniform(-1.1, 1.1)), ry, s, s * 1.4, s * 1.1, float(rng.uniform(0, 3)), _STONES[k]))


def _ruins(rng):
    g, obs = [], []
    walls = [(6.0, 0.6), (15.0, -0.4), (24.0, 0.5)]
    for k, (x, gy) in enumerate(walls):
        _wall(g, obs, rng, f"wall{k}", x, gy)
    rocks = [(10.2, -1.2, 0.55, 0.45, 0.42), (19.3, -1.3, 0.6, 0.5, 0.5), (29.4, 1.3, 0.55, 0.5, 0.45)]
    for k, (x, y, rx, ry, rz) in enumerate(rocks):
        g.append(_rock(f"rock{k}", x, y, rx, ry, rz, float(rng.uniform(0, 3)), _STONES[k]))
        obs.append((x, y, max(rx, ry) * 0.95))
    g.append(_box("step0", 12.6, 0.0, 0.03, 0.55, 4.0, 0.0, (0.6, 0.55, 0.46)))      # a 6 cm kerb
    g.append(_box("step1", 27.0, 0.0, 0.015, 0.5, 4.0, 0.0, (0.6, 0.55, 0.46)))      # a 3 cm kerb
    for k in range(10):                                               # loose rubble scattered about, away from the line of march
        x = float(rng.uniform(2, 32)); y = float(rng.choice([-1, 1])) * float(rng.uniform(2.0, 3.8))
        s = float(rng.uniform(0.1, 0.28))
        g.append(_box(f"loose{k}", x, y, s, s * 1.3, s, float(rng.uniform(0, 3)), _STONES[k % 5]))
        obs.append((x, y, s * 1.5))
    for k, (x, y, h) in enumerate([(-2.0, 3.2, 2.4), (8.0, -4.6, 1.9), (20.0, 4.8, 2.8), (31.0, -4.4, 2.2), (34.0, 3.8, 1.6)]):
        g.append(f'<geom name="pillar{k}" type="cylinder" pos="{x} {y} {h / 2:.2f}" size="0.32 {h / 2:.2f}" {_SOLID} rgba="0.55 0.52 0.47 1"/>')
        obs.append((x, y, 0.4))
    wps = [(4.4, 0.6, 0.6), (7.5, 0.6, 0.8), (10.5, 0.1, 1.0), (13.7, -0.4, 0.8), (16.5, -0.4, 0.8), (19.5, 0.0, 1.0), (22.5, 0.5, 0.8),
           (25.5, 0.5, 0.8), (29.0, 0.0, 1.0), (33.0, 0.0, 0.9)]
    return g, wps, obs, [], 33.0


def _debris(rng, seed):
    g, obs = [], []
    for k in range(8):                                                # the ruined street the debris falls into
        side = 1 if k % 2 == 0 else -1
        x = 3.0 + k * 4.4
        h = float(rng.uniform(1.0, 2.6))
        g.append(_box(f"edge{k}", x, side * float(rng.uniform(3.6, 4.4)), h / 2, 0.9, 0.35, float(rng.uniform(-0.1, 0.1)), _STONES[k % 5]))
        obs.append((x, side * 4.0, 0.9))
    for k in range(7):
        x = float(rng.uniform(3, 34)); y = float(rng.choice([-1, 1])) * float(rng.uniform(1.8, 3.0)); s = float(rng.uniform(0.08, 0.2))
        g.append(_box(f"old{k}", x, y, s, s * 1.4, s, float(rng.uniform(0, 3)), _STONES[k % 5]))
    wps = [(float(x), 0.0, 1.2) for x in (4.0, 8.0, 12.0, 16.0, 20.0, 24.0, 28.0)] + [(32.0, 0.0, 0.9)]
    # (release time s, metres ahead of the robot, lateral offset from the robot's line, half-size x, y, z)
    sched = [(2.0, 3.6, 0.0, 0.22, 0.22, 0.22), (5.0, 3.4, -0.55, 0.45, 0.12, 0.12), (7.5, 3.6, 0.15, 0.2, 0.2, 0.2),
             (10.0, 3.2, 0.7, 0.18, 0.5, 0.1), (12.5, 3.6, -0.1, 0.25, 0.25, 0.2), (15.0, 3.3, 0.5, 0.3, 0.15, 0.15)]
    debris = []
    for k, (t, ahead, lat, hx, hy, hz) in enumerate(sched):
        debris.append({"name": f"debris{k}", "t": t, "ahead": ahead, "lat": lat + float(rng.uniform(-0.1, 0.1)), "half": (hx, hy, hz),
                       "yaw": float(rng.uniform(0, 3)), "spin": [float(v) for v in rng.uniform(-3, 3, 3)],
                       "park": (-4.0 - 1.2 * k, 30.0 if k % 2 == 0 else -30.0), "rgba": _STONES[k % 5]})
    return g, wps, obs, debris, 32.0


def build_arena(kind: str = "straight", length: float = 18.0, seed: int = 0) -> dict:
    """Everything about an arena: static ``geoms`` (MJCF strings), ``wps`` as ``(x, y)``, per-waypoint ``tol``, circular
    ``obstacles`` (x, y, r) for steering, falling ``debris`` events, and the ``dynamic_xml`` of the debris free bodies."""
    rng = np.random.default_rng(seed)
    geoms = ['<geom name="floor" type="plane" size="120 120 0.1" contype="1" conaffinity="2" friction="1.0 0.02 0.002" rgba="0.55 0.5 0.42 1"/>' if kind in ("ruins", "debris")
             else '<geom name="floor" type="plane" size="120 120 0.1" contype="1" conaffinity="2" friction="1.0 0.02 0.002" rgba="0.55 0.57 0.6 1"/>']
    obstacles, debris, tol = [], [], None
    if kind == "slalom":
        wps = [(4.5 + 4.5 * i, (0.7 if i % 2 == 0 else -0.7)) for i in range(max(2, int(length // 4.5)))]
        wps.append((wps[-1][0] + 4.5, 0.0))
    elif kind == "turns":
        wps = [(5.0, 0.0), (10.0, 1.8), (15.0, 1.8), (20.0, 0.0), (25.0, 0.0)]
    elif kind == "ruins":
        g, w3, obstacles, debris, fin = _ruins(np.random.default_rng(1))     # one fixed ruin: the same difficulty for every seed
        geoms += g; wps = [(x, y) for x, y, _ in w3]; tol = [t for *_, t in w3]
    elif kind == "debris":
        g, w3, obstacles, debris, fin = _debris(rng, seed)
        geoms += g; wps = [(x, y) for x, y, _ in w3]; tol = [t for *_, t in w3]
    elif kind == "straight":
        wps = [(length, 0.0)]
    else:
        raise ValueError(f"arena must be one of {', '.join(ARENAS)}")
    tol = tol or [1.2] * len(wps)
    gate_ids = range(len(wps)) if kind in ("straight", "turns", "slalom") else [len(wps) - 1]
    for i in gate_ids:
        x, y = wps[i]
        for sgn in (-1, 1):
            geoms.append(f'<geom name="gate{i}_{sgn}" type="cylinder" pos="{x:.2f} {y + sgn * 1.0:.2f} 0.5" size="0.07 0.5" contype="1" conaffinity="2" rgba="0.95 0.45 0.1 1"/>')
    if kind in ("ruins", "debris"):                                  # waypoint pads: flat, non-colliding, so the route reads in the film
        for i, (x, y) in enumerate(wps[:-1]):
            geoms.append(f'<geom name="pad{i}" type="cylinder" pos="{x:.2f} {y:.2f} 0.004" size="0.35 0.004" contype="0" conaffinity="0" rgba="0.95 0.7 0.2 1"/>')
    geoms.append('<geom name="startline" type="box" pos="0 0 0.003" size="0.05 3 0.003" contype="0" conaffinity="0" rgba="1 1 1 1"/>')
    dyn = []
    for b in debris:
        hx, hy, hz = b["half"]; px, py = b["park"]
        dyn.append(f'<body name="{b["name"]}" pos="{px} {py} {hz + 0.01}"><freejoint name="{b["name"]}_j"/>'
                   f'<geom name="{b["name"]}" type="box" size="{hx} {hy} {hz}" density="450" contype="1" conaffinity="3" friction="1.0 0.02 0.002" '
                   f'rgba="{b["rgba"][0]} {b["rgba"][1]} {b["rgba"][2]} 1"/></body>')
    return {"kind": kind, "geoms": geoms, "wps": wps, "tol": tol, "obstacles": obstacles, "debris": debris,
            "dynamic_xml": "\n".join(dyn)}


def custom_arena(spec: dict, name: str = "custom") -> dict:
    """An arena from the user's ``references/arena_<name>.json``: waypoints to pass, plus blocks and rocks on a flat floor.

    ``{"waypoints": [[x, y], ...], "tolerance": 1.2, "floor": [r, g, b],
       "blocks": [{"pos": [x, y], "size": [half_x, half_y, half_z], "yaw": 0.3, "color": [r, g, b]}],
       "rocks": [{"pos": [x, y], "size": [rx, ry, rz]}]}`` in metres; the robot starts at the origin facing +x.
    Anything outside sensible limits raises ValueError saying which entry is wrong, so a typo is fixed, not silently simulated."""
    def num(v, what, lo, hi):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not (lo <= v <= hi):
            raise ValueError(f"{what} must be a number between {lo} and {hi}, got {v!r}")
        return float(v)

    def pair(v, what, lim=100.0):
        if not (isinstance(v, (list, tuple)) and len(v) == 2):
            raise ValueError(f"{what} must be [x, y]")
        return num(v[0], what + " x", -lim, lim), num(v[1], what + " y", -lim, lim)

    wps_in = spec.get("waypoints")
    if not (isinstance(wps_in, list) and 1 <= len(wps_in) <= 40):
        raise ValueError("waypoints must be a list of 1 to 40 [x, y] points")
    wps = [pair(w, f"waypoint {i + 1}") for i, w in enumerate(wps_in)]
    floor = spec.get("floor", [0.55, 0.57, 0.6])
    floor_rgb = " ".join(f"{num(c, 'floor colour', 0, 1):.2f}" for c in floor[:3])
    geoms = [f'<geom name="floor" type="plane" size="120 120 0.1" contype="1" conaffinity="2" friction="1.0 0.02 0.002" rgba="{floor_rgb} 1"/>']
    obstacles = []
    for i, b in enumerate(spec.get("blocks", [])[:200]):
        x, y = pair(b.get("pos"), f"block {i + 1} pos")
        hx, hy, hz = (num(v, f"block {i + 1} size", 0.02, 6.0) for v in (b.get("size") or [None] * 3))
        col = tuple(num(v, f"block {i + 1} colour", 0, 1) for v in b.get("color", (0.5, 0.48, 0.44)))
        geoms.append(_box(f"blk{i}", x, y, hz, hx, hy, num(b.get("yaw", 0.0), f"block {i + 1} yaw", -7, 7), col))
        obstacles.append((x, y, max(hx, hy) + 0.3))
    for i, r in enumerate(spec.get("rocks", [])[:200]):
        x, y = pair(r.get("pos"), f"rock {i + 1} pos")
        rx, ry, rz = (num(v, f"rock {i + 1} size", 0.05, 4.0) for v in (r.get("size") or [None] * 3))
        geoms.append(_rock(f"rock{i}", x, y, rx, ry, rz))
        obstacles.append((x, y, max(rx, ry) + 0.3))
    tol = num(spec.get("tolerance", 1.2), "tolerance", 0.3, 5.0)
    for i, (x, y) in enumerate(wps):
        for sgn in (-1, 1):
            geoms.append(f'<geom name="gate{i}_{sgn}" type="cylinder" pos="{x:.2f} {y + sgn * 1.0:.2f} 0.5" size="0.07 0.5" contype="1" conaffinity="2" rgba="0.95 0.45 0.1 1"/>')
    geoms.append('<geom name="startline" type="box" pos="0 0 0.003" size="0.05 3 0.003" contype="0" conaffinity="0" rgba="1 1 1 1"/>')
    return {"kind": name, "geoms": geoms, "wps": wps, "tol": [tol] * len(wps), "obstacles": obstacles, "debris": [], "dynamic_xml": ""}


def build_course(kind: str = "straight", length: float = 18.0, seed: int = 0):
    """World geoms (floor, lane markers, gates/obstacles) and waypoints ``[(x, y), ...]``."""
    a = build_arena(kind, length, seed)
    return "\n".join(a["geoms"]), a["wps"]


def static_geoms(model) -> list[dict]:
    """The visible world geoms (everything on body 0 but the floor plane) in the trajectory manifest's geom format."""
    import mujoco
    out = []
    kinds = {int(mujoco.mjtGeom.mjGEOM_BOX): "box", int(mujoco.mjtGeom.mjGEOM_SPHERE): "sphere", int(mujoco.mjtGeom.mjGEOM_ELLIPSOID): "ellipsoid",
             int(mujoco.mjtGeom.mjGEOM_CYLINDER): "cylinder", int(mujoco.mjtGeom.mjGEOM_CAPSULE): "capsule"}
    for gi in range(model.ngeom):
        k = kinds.get(int(model.geom_type[gi]))
        if model.geom_bodyid[gi] == 0 and k and model.geom_rgba[gi][3] > 0:
            out.append({"kind": k, "size": model.geom_size[gi].tolist(), "pos": model.geom_pos[gi].tolist(),
                        "quat": model.geom_quat[gi].tolist(), "rgba": model.geom_rgba[gi].tolist()})
    return out


def _unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n) if n > 1e-9 else (0.0, 0.0)


def steer_heading(pos, goal, obstacles, heading, reach=2.4):
    """Heading to walk: toward ``goal``, bent around any obstacle (x, y, r) within ``reach`` metres ahead.

    A potential field with a sideways component, so a rock dead ahead is passed on the side the robot is already on.
    """
    gx, gy = _unit((goal[0] - pos[0], goal[1] - pos[1]))
    hx, hy = math.cos(heading), math.sin(heading)
    ax, ay = gx, gy
    for ox, oy, r in obstacles:
        dx, dy = ox - pos[0], oy - pos[1]
        dist = math.hypot(dx, dy)
        clear = dist - r - 0.3
        if clear > reach or dist < 1e-6 or (dx * hx + dy * hy) < -0.2:
            continue
        ux, uy = dx / dist, dy / dist
        px, py = -uy, ux
        if px * gx + py * gy < 0 if abs(ux * gy - uy * gx) < 0.15 else (px * (-ux) + py * (-uy)) * 0 + (px * -dx + py * -dy) < 0:
            px, py = -px, -py
        wgt = min(1.6, max(0.0, (reach - clear) / reach) ** 1.5 * 2.2)
        ax += wgt * (0.35 * -ux + 0.95 * px)
        ay += wgt * (0.35 * -uy + 0.95 * py)
    return math.atan2(ay, ax)


def run_course(kind="straight", seconds=30.0, seed=0, skill="walk", fps=30, speed=1.0, params=None, arena=None, body_xml=""):
    import mujoco

    arena = arena or build_arena(kind, seed=seed)
    wps, tols = arena["wps"], arena["tol"]
    xml = humanoid_xml("\n".join(arena["geoms"]), body_xml=body_xml)
    if arena["dynamic_xml"]:
        xml = xml.replace("</worldbody>", arena["dynamic_xml"] + "\n  </worldbody>", 1)
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    w = Walker(m, params or load_skill(skill)); w.speed_scale = speed
    mujoco.mj_forward(m, d)
    dj = {}
    for b in arena["debris"]:
        j = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, b["name"] + "_j")
        dj[b["name"]] = (int(m.jnt_qposadr[j]), int(m.jnt_dofadr[j]), mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, b["name"]), b)
    released: list[str] = []
    stride = max(1, int(round(1.0 / fps / m.opt.timestep)))
    wp_i, fell_at = 0, None
    rec = TrajectoryRecorder(m)
    hit_at = []
    k = 0
    for k in range(int(seconds / m.opt.timestep)):
        t = k * m.opt.timestep
        pos = d.qpos[:2]
        for name, (qa, da, bid, b) in dj.items():          # scripted event: release a free body above the path
            if name not in released and t >= b["t"]:
                hd = w.heading
                px = pos[0] + b["ahead"] * math.cos(hd) - b["lat"] * math.sin(hd)
                py = pos[1] + b["ahead"] * math.sin(hd) + b["lat"] * math.cos(hd)
                d.qpos[qa:qa + 7] = [px, py, 5.5, math.cos(b["yaw"] / 2), 0, 0, math.sin(b["yaw"] / 2)]
                d.qvel[da:da + 6] = [0, 0, 0] + b["spin"]
                released.append(name)
        tx, ty = wps[wp_i]
        while wp_i < len(wps) - 1 and (math.hypot(tx - pos[0], ty - pos[1]) < tols[wp_i] or pos[0] > tx + 0.3):   # reached it, or walked past it
            wp_i += 1; tx, ty = wps[wp_i]
        obs = arena["obstacles"]
        if released:
            obs = obs + [(float(d.xpos[dj[n][2]][0]), float(d.xpos[dj[n][2]][1]), max(dj[n][3]["half"][:2]) * 1.35)
                         for n in released if d.xpos[dj[n][2]][2] < 1.5]
        w.target_heading = steer_heading(pos, (tx, ty), obs, w.heading)
        w.step(d); mujoco.mj_step(m, d)
        if k % stride == 0:
            rec.capture(d)
        if d.qpos[2] < 0.6:
            fell_at = k * m.opt.timestep; break
        if wp_i == len(wps) - 1 and math.hypot(wps[-1][0] - d.qpos[0], wps[-1][1] - d.qpos[1]) < 0.9:
            break
    traj = rec.finish(fps, camera="follow")
    traj["manifest"]["static"] = static_geoms(m)
    return {"trajectory": traj, "waypoints": wps, "arena": kind, "fell_at": fell_at,
            "progress": wp_i + 1.0 - min(1.0, math.hypot(wps[wp_i][0] - d.qpos[0], wps[wp_i][1] - d.qpos[1]) / max(1.0, math.hypot(*wps[wp_i]))),
            "gates": len(wps), "time": k * m.opt.timestep, "distance": float(d.qpos[0]),
            "finished": wp_i == len(wps) - 1 and fell_at is None, "debris_released": len(released)}
