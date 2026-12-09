"""Authored footstep & two-link leg IK parkour solver on the Ruins Runner course (reworked from Ruins Runner).

Provides ``Track`` (smooth centerline + height/obstacle geometry from ``references/ruins_parkour/course_plan.json``),
``Rig`` + ``leg_ik`` (forward kinematics and sagittal/abduction two-link IK), ``solve()`` / ``make_parkour_animation()``,
and ``check_pose_qa()`` geometry penetration validation without requiring JAX or a 21 MB static .blend file.
"""
from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

RUINS_DIR = Path(__file__).resolve().parent / "references" / "ruins_parkour"

BODIES = [
    "pelvis", "torso", "right_upper_arm", "right_lower_arm", "left_upper_arm", "left_lower_arm",
    "right_thigh", "right_shin", "right_foot", "left_thigh", "left_shin", "left_foot",
]
L1 = L2 = 0.42
ANKLE_H = 0.062
HIP_Y = 0.09
HIP_DZ = -0.04
LEG_REACH = L1 + L2 - 0.004

FPS = 50
DT = 1.0 / FPS
V_RUN, V_JUMP, STEP_T, S_STOP = 2.5, 3.4, 0.33, 141.0
HOLD_START = 1.2
JUMP_APEX = 0.46
CROUCH = dict(h=0.58, lean=0.39, pitch=0.23)


def gsmooth(y: np.ndarray, sigma: float) -> np.ndarray:
    k = int(sigma * 4) + 1
    w = np.exp(-0.5 * (np.arange(-k, k + 1) / max(sigma, 1e-6)) ** 2)
    w /= w.sum()
    return np.convolve(np.pad(y, k, mode="edge"), w, mode="valid")


def sstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def bump(x):
    x = np.clip(np.abs(x), 0.0, 1.0)
    return 0.5 * (1.0 + np.cos(np.pi * x))


def Rax(axis, a: float) -> np.ndarray:
    x, y, z = axis
    c, s = math.cos(a), math.sin(a)
    C = 1.0 - c
    return np.array([
        [c + x * x * C, x * y * C - z * s, x * z * C + y * s],
        [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
        [z * x * C - y * s, z * y * C + x * s, c + z * z * C],
    ])


def Rz(a: float) -> np.ndarray:
    return Rax((0.0, 0.0, 1.0), a)


def Ry(a: float) -> np.ndarray:
    return Rax((0.0, 1.0, 0.0), a)


def Rx(a: float) -> np.ndarray:
    return Rax((1.0, 0.0, 0.0), a)


def quat_wxyz(R: np.ndarray) -> np.ndarray:
    t = float(np.trace(R))
    if t > 0:
        s = math.sqrt(t + 1.0) * 2.0
        q = [s / 4.0, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2.0
        q = [(R[2, 1] - R[1, 2]) / s, s / 4.0, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s]
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2.0
        q = [(R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, s / 4.0, (R[1, 2] + R[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2.0
        q = [(R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, s / 4.0]
    arr = np.array(q, float)
    return arr / np.linalg.norm(arr)


def R_from_quat(q) -> np.ndarray:
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


class Rig:
    """Humanoid skeleton kinematics & two-link leg IK derived from candidate_humanoid.xml."""

    def __init__(self, xml_path: Path | None = None):
        root = ET.parse(xml_path or (RUINS_DIR / "candidate_humanoid.xml")).getroot()
        self.names, self.parent, self.pos, self.R0, self.joints, self.geoms = [], [], [], [], [], []

        def f(s, d=None):
            return np.array([float(v) for v in s.split()]) if s else np.array(d, float)

        def walk(b, parent):
            i = len(self.names)
            self.names.append(b.get("name"))
            self.parent.append(parent)
            self.pos.append(f(b.get("pos"), [0, 0, 0]))
            self.R0.append(R_from_quat(f(b.get("quat"), [1, 0, 0, 0])))
            self.joints.append([(j.get("name"), f(j.get("axis")), tuple(map(float, j.get("range").split()))) for j in b.findall("joint")])
            for g in b.findall("geom"):
                t = g.get("type")
                sz = f(g.get("size"))
                self.geoms.append(dict(type=t, body=i, ft=f(g.get("fromto")) if g.get("fromto") else None, pos=f(g.get("pos"), [0, 0, 0]), size=sz))
            for c in b.findall("body"):
                walk(c, i)

        walk(root.find("worldbody").find("body"), -1)
        assert self.names == BODIES, self.names

    def fk(self, root_pos, root_R, q):
        n = len(self.names)
        P = np.zeros((n, 3))
        R = np.zeros((n, 3, 3))
        P[0], R[0] = root_pos, root_R
        for i in range(1, n):
            p = self.parent[i]
            P[i] = P[p] + R[p] @ self.pos[i]
            Ri = R[p] @ self.R0[i]
            for name, axis, rng in self.joints[i]:
                Ri = Ri @ Rax(axis, float(np.clip(q.get(name, 0.0), rng[0], rng[1])))
            R[i] = Ri
        return P, R

    def sole_points(self, P, R, side: str) -> np.ndarray:
        i = self.names.index(side + "_foot")
        c = np.array([0.055, 0.0, -0.035])
        h = np.array([0.135, 0.052, 0.025])
        return np.array([P[i] + R[i] @ (c + h * np.array([sx, sy, -1])) for sx in (-1, 1) for sy in (-1, 1)])


def leg_ik(hip_world, R_pelvis, ankle_world):
    v = R_pelvis.T @ (ankle_world - hip_world)
    dx, dy, dz = v
    dz = min(dz, -0.15)
    d = max(math.hypot(dy, dz), 1e-4)
    phi = math.atan2(dy, -dz)
    r = float(np.clip(math.hypot(dx, d), 0.05, LEG_REACH))
    err = max(0.0, math.hypot(dx, d) - LEG_REACH)
    th_k = math.pi - math.acos(float(np.clip((L1 * L1 + L2 * L2 - r * r) / (2 * L1 * L2), -1, 1)))
    alpha = math.atan2(dx, d)
    beta = math.atan2(L2 * math.sin(th_k), L1 + L2 * math.cos(th_k))
    return phi, alpha + beta, th_k, err


class Track:
    """Smooth centerline, surface height queries, and obstacle descriptors from course_plan.json."""

    DS = 0.05

    def __init__(self, ruins_dir: Path | None = None):
        base = ruins_dir or RUINS_DIR
        plan = json.loads((base / "course_plan.json").read_text(encoding="utf-8"))
        self.plan = plan
        c = np.array(plan["centerline"])
        arc = np.array(plan["arc_length"])
        self.length = float(arc[-1])
        self.s = np.arange(0, self.length + self.DS * 0.5, self.DS)
        self.x, self.y, self.z = [gsmooth(np.interp(self.s, arc, c[:, k]), 0.6 / self.DS) for k in range(3)]
        dx, dy = np.gradient(self.x, self.DS), np.gradient(self.y, self.DS)
        self.head = gsmooth(np.unwrap(np.arctan2(dy, dx)), 0.5 / self.DS)
        self.nx, self.ny = -np.sin(self.head), np.cos(self.head)
        self.boxes, self.over = [], []
        for o in plan["colliders"]:
            if o["kind"] == "box":
                b = dict(name=o["name"], c=np.array(o["pos"]), h=np.array(o["half_size"]), yaw=o["yaw"])
                self.boxes.append(b)
                if o["name"].startswith("low_gate"):
                    self.over.append(b)
        g = next(g for g in ET.parse(base / "candidate_on_course.xml").getroot().iter("geom") if g.get("name") == "fallen_tree")
        v = [float(t) for t in g.get("fromto").split()]
        self.trunk = dict(a=np.array(v[:3]), b=np.array(v[3:]), r=float(g.get("size")))
        ground = [b for b in self.boxes if not b["name"].startswith("low_gate")]
        self.gc = np.array([b["c"] for b in ground])
        self.gh = np.array([b["h"] for b in ground])
        self.gy = np.array([b["yaw"] for b in ground])

    def at(self, s, lat=0.0):
        s = np.asarray(s, float)
        x = np.interp(s, self.s, self.x)
        y = np.interp(s, self.s, self.y)
        z = np.interp(s, self.s, self.z)
        h = np.interp(s, self.s, self.head)
        return x - lat * np.sin(h), y + lat * np.cos(h), z, h

    def project(self, xy, near_s=None, window=10.0):
        d2 = (self.x - xy[0]) ** 2 + (self.y - xy[1]) ** 2
        if near_s is not None:
            d2 = np.where(np.abs(self.s - near_s) <= window, d2, np.inf)
        i = int(np.argmin(d2))
        return self.s[i], float((xy[0] - self.x[i]) * self.nx[i] + (xy[1] - self.y[i]) * self.ny[i])

    def height(self, x, y, fallback=None):
        x = np.atleast_1d(np.asarray(x, float))
        y = np.atleast_1d(np.asarray(y, float))
        dx = x[:, None] - self.gc[:, 0]
        dy = y[:, None] - self.gc[:, 1]
        c, s = np.cos(self.gy), np.sin(self.gy)
        lx = c * dx + s * dy
        ly = -s * dx + c * dy
        inside = (np.abs(lx) <= self.gh[:, 0]) & (np.abs(ly) <= self.gh[:, 1])
        top = np.where(inside, self.gc[:, 2] + self.gh[:, 2], -np.inf).max(axis=1)
        a, b, r = self.trunk["a"][:2], self.trunk["b"][:2], self.trunk["r"]
        ab = b - a
        t = np.clip(((x - a[0]) * ab[0] + (y - a[1]) * ab[1]) / (ab @ ab), 0, 1)
        d = np.hypot(x - (a[0] + t * ab[0]), y - (a[1] + t * ab[1]))
        zc = self.trunk["a"][2]
        top = np.maximum(top, np.where(d < r, zc + np.sqrt(np.maximum(r * r - d * d, 0)), -np.inf))
        return top if fallback is None else np.where(np.isfinite(top), top, fallback)

    def box_extent(self, name, near_s=None):
        b = next(b for b in self.boxes if b["name"] == name)
        cx, cy, cz = b["c"]
        hx, hy, hz = b["h"]
        ca, sa = math.cos(b["yaw"]), math.sin(b["yaw"])
        pts = [(cx + ca * sx * hx - sa * sy * hy, cy + sa * sx * hx + ca * sy * hy) for sx in (-1, 1) for sy in (-1, 1)]
        pr = [self.project(p, near_s) for p in pts]
        s_c, l_c = self.project((cx, cy), near_s)
        return dict(s=s_c, lat=l_c, s_lo=min(p[0] for p in pr), s_hi=max(p[0] for p in pr), lat_lo=min(p[1] for p in pr), lat_hi=max(p[1] for p in pr), top=cz + hz, z=cz)

    def obstacles(self):
        o = {}
        hint = {"wall": 32.0, "root": 119.85, "choice_G": 24.0, "choice_H": 63.0, "choice_I": 97.0, "low": 79.85}
        for n in ["wall_foothold0", "wall_foothold1", "wall_foothold2", "wall_foothold3", "root_step0", "root_step1", "root_step2", "choice_G", "choice_H", "choice_I", "low_gate_lintel"]:
            o[n] = self.box_extent(n, hint[n if n.startswith("choice") else n.split("_")[0]])
        a, b = self.trunk["a"], self.trunk["b"]
        sa, la = self.project(a[:2], 13.0)
        sb, lb = self.project(b[:2], 13.0)
        o["trunk"] = dict(s=(sa + sb) / 2, lat=(la + lb) / 2, s_lo=min(sa, sb), s_hi=max(sa, sb), a=(sa, la), b=(sb, lb))
        gap = self.plan["gap"]
        o["gap"] = dict(s=gap["center_s"], near=gap["center_s"] - gap["width_m"] / 2, far=gap["center_s"] + gap["width_m"] / 2)
        return o


def _build_motion(track: Track | None = None):
    tr = track or Track()
    o = tr.obstacles()
    s = tr.s
    sA = 13.0
    sB = (o["wall_foothold0"]["s"] + o["wall_foothold3"]["s"]) / 2
    sD = o["low_gate_lintel"]["s"]
    sE = (o["root_step0"]["s"] + o["root_step2"]["s"]) / 2
    gap = o["gap"]
    near, far = gap["near"], gap["far"]
    bumps = [(24.0, o["choice_G"]["lat_hi"] + 0.62, 5.5), (63.0, o["choice_H"]["lat_lo"] - 0.62, 5.5), (97.0, o["choice_I"]["lat_hi"] + 0.62, 5.5)]

    def lateral(ss):
        return sum(l * bump((np.asarray(ss) - c) / w) for c, l, w in bumps)

    v = np.full_like(s, V_RUN)
    v = np.minimum(v, np.sqrt(0.25 ** 2 + 2 * 1.2 * s))
    v = np.minimum(v, np.sqrt(2 * 1.4 * np.maximum(S_STOP - s, 0)) + 0.15)

    def dip(c, hw, vm, fall):
        return vm + (V_RUN - vm) * sstep(np.maximum(np.abs(s - c) - hw, 0) / fall)

    for c, hw, vm, fall in [(sA, 1.1, 1.3, 3.5), (sB, 1.5, 1.25, 3.5), (sE, 1.3, 1.7, 3.2), (sD, 1.8, 1.9, 3.0), (24.0, 0, 2.1, 3.5), (63.0, 0, 2.1, 3.5), (97.0, 0, 2.1, 3.5)]:
        v = np.minimum(v, dip(c, hw, vm, fall))
    boost = sstep((s - (near - 6.5)) / 5.0) * (1 - sstep((s - (far + 1.2)) / 3.5))
    v = np.where(boost > 1e-3, np.maximum(v, V_RUN + (V_JUMP - V_RUN) * boost), v)
    v = np.clip(gsmooth(v, 0.6 / tr.DS), 0.12, 4.0)
    keep = s <= S_STOP
    s_g, v_g = s[keep], v[keep]
    t_g = np.concatenate([[0], np.cumsum(tr.DS / (0.5 * (v_g[1:] + v_g[:-1])))])
    vf = lambda q: np.interp(q, s_g, v_g)
    px, py, _, _ = tr.at(s, lateral(s))
    psi_g = gsmooth(np.unwrap(np.arctan2(np.gradient(py, tr.DS), np.gradient(px, tr.DS))), 0.5 / tr.DS)
    kappa_g = gsmooth(np.gradient(psi_g, tr.DS), 0.8 / tr.DS)
    wall = [(o[f"wall_foothold{i}"]["s"], 0.18) for i in range(4)]
    steps = [(o[f"root_step{i}"]["s"], 0.2) for i in range(3)]
    auth = [
        dict(name="trunk", seq=[(sA - 1.0, 0.3), (sA, 0.2), (sA + 1.0, 0.3), (sA + 1.8, 0.3)]),
        dict(name="wall", seq=[(wall[0][0] - 0.85, 0.25)] + wall + [(wall[-1][0] + 0.75, 0.25), (wall[-1][0] + 1.5, 0.3)]),
        dict(name="gap", seq=[(near - 1.4, 0.3), (near - 0.32, 0.28), (far + 0.6, 0.25), (far + 1.35, 0.3)], jump=(1, 2)),
        dict(name="steps", seq=[(steps[0][0] - 0.85, 0.25)] + steps + [(steps[-1][0] + 0.8, 0.25), (steps[-1][0] + 1.55, 0.3)]),
    ]
    auth.sort(key=lambda a: a["seq"][0][0])
    plan = [dict(foot=1, s=0.0, a=0.10, auth=None), dict(foot=0, s=0.0, a=0.10, auth=None)]
    cur, ai, jump = 0.0, 0, None
    L = lambda q: float(np.clip(vf(q) * STEP_T, 0.30, 0.95))
    while cur < S_STOP - 1.0:
        foot = 1 - plan[-1]["foot"]
        if ai < len(auth) and cur + L(cur) > auth[ai]["seq"][0][0] - 0.5:
            first = auth[ai]["seq"][0][0]
            if first - cur > 1.25:
                nxt = max(cur + 0.3, min(cur + L(cur), first - 0.7))
                plan.append(dict(foot=foot, s=nxt, a=float(np.clip(0.38 * (nxt - cur), 0.06, 0.35)), auth=None))
                cur = nxt
                continue
            a_ = auth[ai]
            for j, (sf, a) in enumerate(a_["seq"]):
                plan.append(dict(foot=1 - plan[-1]["foot"], s=sf, a=a, auth=a_["name"], idx=j))
                cur = sf
            if "jump" in a_:
                jump = (len(plan) - len(a_["seq"]) + a_["jump"][0], len(plan) - len(a_["seq"]) + a_["jump"][1])
            ai += 1
            continue
        nxt = cur + (0.5 if len(plan) == 2 else L(cur))
        plan.append(dict(foot=foot, s=nxt, a=float(np.clip(0.38 * (nxt - cur), 0.06, 0.35)), auth=None))
        cur = nxt
    f = 1 - plan[-1]["foot"]
    plan.append(dict(foot=f, s=S_STOP - 0.1, a=0.04, auth=None))
    plan.append(dict(foot=1 - f, s=S_STOP + 0.02, a=0.04, auth=None))
    for p in plan:
        lat = float(lateral(p["s"])) + (0.10 if p["foot"] == 0 else -0.10)
        x, y, z, h = tr.at(p["s"], lat)
        p["xy"] = np.array([float(x), float(y)])
        p["yaw"] = float(h)
        p["z"] = float(tr.height(x, y, fallback=z)[0])
    feet = {}
    for fo in (0, 1):
        ps = [p for p in plan if p["foot"] == fo]
        feet[fo] = dict(td=np.array([p["s"] - p["a"] for p in ps]), lo=np.array([p["s"] + p["a"] for p in ps]), steps=ps)
    jump_win = None
    if jump:
        pa, pb = plan[jump[0]], plan[jump[1]]
        jump_win = (pa["s"] + pa["a"], pb["s"] - pb["a"])
    return dict(
        track=tr, obst=o, s_g=s_g, t_g=t_g, vf=vf, px=px, py=py,
        psi=lambda q: np.interp(q, s, psi_g), kappa=lambda q: np.interp(q, s, kappa_g),
        feet=feet, plan=plan, jump_win=jump_win,
        windows=dict(crouch=(sD - 3.2, sD - 1.4, sD + 1.5, sD + 3.3), trunk=(sA - 2.4, sA - 0.9, sA + 1.0, sA + 2.4), wall=(sB - 3.0, sB - 1.4, sB + 1.8, sB + 3.4), steps=(sE - 3.0, sE - 1.4, sE + 1.8, sE + 3.4)),
        v_run=V_RUN,
    )


def _foot_clear(g: float) -> float:
    return max(0.08 * math.sin(g) + 0.06 * math.cos(g), -0.19 * math.sin(g) + 0.06 * math.cos(g)) + 0.002


def _win(q, w) -> float:
    return float(sstep((q - w[0]) / (w[1] - w[0])) * (1 - sstep((q - w[2]) / (w[3] - w[2]))))


def _foot_state(m, fo: int, sp: float):
    F = m["feet"][fo]
    ps = F["steps"]
    i = int(np.searchsorted(F["td"], sp, side="right") - 1)
    tr = m["track"]
    if i < 0:
        p = ps[0]
        return np.array([*p["xy"], p["z"]]), 0.1, True, 0.0
    p = ps[i]
    if sp <= F["lo"][i] or i + 1 >= len(ps):
        u = float(np.clip((sp - F["td"][i]) / max(F["lo"][i] - F["td"][i], 1e-6), 0, 1))
        return np.array([*p["xy"], p["z"]]), 0.10 * (1 - u) - 0.55 * u ** 3, True, u
    q = ps[i + 1]
    u = float(np.clip((sp - F["lo"][i]) / max(F["td"][i + 1] - F["lo"][i], 1e-6), 0, 1))
    e = float(sstep(u))
    xy = p["xy"] + (q["xy"] - p["xy"]) * e
    z0 = p["z"] + (q["z"] - p["z"]) * e
    ts = np.linspace(0, 1, 17)
    sx = p["xy"][0] + (q["xy"][0] - p["xy"][0]) * sstep(ts)
    sy = p["xy"][1] + (q["xy"][1] - p["xy"][1]) * sstep(ts)
    ground = np.interp(np.interp(ts, [0, 1], [p["s"], q["s"]]), tr.s, tr.z)
    zl = p["z"] + (q["z"] - p["z"]) * sstep(ts)
    cy_, sy_ = math.cos(q["yaw"]), math.sin(q["yaw"])
    hh, ha, ht = [tr.height(sx + dx * cy_, sy + dx * sy_, fallback=ground) for dx in (-0.12, 0.0, 0.22)]
    sf = float(np.clip(m["vf"](sp) / 2.2, 0.3, 1.2))
    lift = max(0.08 + 0.07 * sf, float(np.max(np.maximum(hh, ha) - zl)) + 0.12, float(np.max(ht - zl)) + 0.24)
    if q["auth"] == "gap" and q["idx"] in (2, 3):
        lift = max(lift, 0.34)
    if q["auth"] == "gap" and q["idx"] == 1:
        lift = max(lift, 0.16)
    return np.array([*xy, z0 + lift * math.sin(math.pi * u)]), -0.55 + 0.65 * float(sstep(u * 1.25)), False, u


def solve_parkour(m=None, n_extra_s: float = 1.5) -> dict:
    """Solve full body + two-link IK trajectories across the Ruins Runner course."""
    m = m or _build_motion()
    rig = Rig()
    tr = m["track"]
    T = m["t_g"][-1] + n_extra_s
    n = int((T + HOLD_START) * FPS) + 1
    ts = np.arange(n) * DT
    sp = np.interp(ts - HOLD_START, m["t_g"], m["s_g"])
    vk = gsmooth(np.gradient(sp, DT), 0.08 / DT)
    data, zs, last_raw, alpha = [], None, 0.0, 1 - math.exp(-DT / 0.09)
    plan_td = np.array(sorted(p["s"] - p["a"] for p in m["plan"]))
    iv = sorted((p["s"] - p["a"], p["s"] + p["a"], p["z"]) for p in m["plan"])
    iv_td = np.array([x[0] for x in iv])
    iv_lo = np.array([x[1] for x in iv])
    iv_z = np.array([x[2] for x in iv])

    def support_height(s_, stance_z):
        if stance_z is not None:
            return stance_z
        prev = np.where(iv_lo <= s_)[0]
        nxt = np.where(iv_td >= s_)[0]
        if not len(prev) or not len(nxt):
            return last_raw
        i, j = prev[np.argmax(iv_lo[prev])], nxt[np.argmin(iv_td[nxt])]
        u = (s_ - iv_lo[i]) / max(iv_td[j] - iv_lo[i], 1e-6)
        return float(iv_z[i] + (iv_z[j] - iv_z[i]) * sstep(u))

    for k in range(n):
        s = float(sp[k])
        v = max(float(vk[k]), 0.0)
        st = {fo: _foot_state(m, fo, s) for fo in (0, 1)}
        sf = float(np.clip(v / 2.2, 0.3, 1.2))
        stance = [fo for fo in (0, 1) if st[fo][2]]
        raw = support_height(s, float(np.mean([st[fo][0][2] for fo in stance])) if stance else None)
        last_raw = raw
        zs = raw if zs is None else zs + (raw - zs) * alpha
        cw = _win(s, m["windows"]["crouch"])
        cl = max(_win(s, m["windows"][k_]) for k_ in ("trunk", "wall", "steps"))
        j = np.searchsorted(plan_td, s) - 1
        u_step = 0.0 if j < 0 or j + 1 >= len(plan_td) else float((s - plan_td[j]) / max(plan_td[j + 1] - plan_td[j], 1e-6))
        ds_ = s - m["jump_win"][1] if m["jump_win"] else -9.0
        land = 0.15 * float(sstep((ds_ + 0.3) / 0.3)) * math.exp(-max(ds_, 0.0) / 0.6)
        Hp = (0.94 - 0.10 * float(np.clip(v / 2.2, 0, 1))) * (1 - cw) + CROUCH["h"] * cw - 0.03 * cl - land
        zc = zs + Hp + 0.03 * (v / 2.5) ** 2 * (-math.cos(2 * math.pi * u_step)) * (1 - cw)
        data.append(dict(s=s, v=v, st=st, sf=sf, cw=cw, cl=cl, zc=zc, Hp=Hp))

    if m["jump_win"]:
        lo, td = m["jump_win"]
        ks = [k for k in range(n) if lo <= data[k]["s"] <= td]
        if ks:
            k0, k1 = ks[0], ks[-1]
            z0, z1 = data[k0]["zc"], data[k1]["zc"]
            for k in ks:
                u = (k - k0) / max(k1 - k0, 1)
                data[k]["zc"] = z0 + (z1 - z0) * u + 4 * JUMP_APEX * u * (1 - u)
                data[k]["jw"] = 1.0
            lo_k, hi_k = max(k0 - 8, 0), min(k1 + int(0.7 * FPS), n - 1)
            z_arr = np.array([d_["zc"] for d_ in data])
            z_s = gsmooth(z_arr, 3.0)
            for k in range(lo_k, hi_k + 1):
                w_ = float(sstep((k - lo_k) / 8.0) * (1 - sstep((k - (hi_k - 14)) / 14.0)))
                data[k]["zc"] = (1 - w_) * z_arr[k] + w_ * z_s[k]

    poses = np.zeros((n, len(BODIES), 7), np.float32)
    qlog, reach_err, pre = [], [], []
    for d in data:
        s, v = d["s"], d["v"]
        jw = d.get("jw", 0.0)
        if m["jump_win"]:
            lo, td = m["jump_win"]
            jw = max(jw, float(sstep((s - (lo - 1.1)) / 0.95) * (1 - sstep((s - (td + 0.1)) / 0.9))))
        px = float(np.interp(s, tr.s, m["px"]))
        py = float(np.interp(s, tr.s, m["py"]))
        psi = float(m["psi"](s))
        kap = float(m["kappa"](s))
        pitch = 0.06 + 0.05 * d["sf"] + CROUCH["pitch"] * d["cw"] + 0.06 * d["cl"] + 0.05 * jw
        roll = float(np.clip(-0.6 * math.atan(v * v * kap / 9.81), -0.2, 0.2))
        Rp = Rz(psi) @ Ry(pitch) @ Rx(roll)
        U = 9.0
        for fo in (0, 1):
            pos, g, _, _ = d["st"][fo]
            ank = np.array([*pos[:2], pos[2] + _foot_clear(g)])
            hp = np.array([px, py, 0.0]) + Rp @ np.array([0, (HIP_Y if fo == 0 else -HIP_Y), HIP_DZ])
            h = math.hypot(*(ank[:2] - hp[:2]))
            U = min(U, ank[2] - HIP_DZ + math.sqrt(max(0.83 ** 2 - h * h, 1e-4)))
        pre.append(dict(jw=jw, px=px, py=py, pitch=pitch, roll=roll, Rp=Rp, U=U))

    zc = np.minimum(np.array([d_["zc"] for d_ in data]), np.array([p_["U"] for p_ in pre]))
    zf = np.minimum(gsmooth(zc, 2.0), np.array([p_["U"] for p_ in pre]) + 0.02)
    for k, d in enumerate(data):
        pr = pre[k]
        jw, px, py, pitch, roll, Rp, z = pr["jw"], pr["px"], pr["py"], pr["pitch"], pr["roll"], pr["Rp"], float(zf[k])
        pel = np.array([px, py, z])
        q, loc = {}, {}
        for fo, side in ((0, "left"), (1, "right")):
            pos, g, _, _ = d["st"][fo]
            ank = np.array([*pos[:2], pos[2] + _foot_clear(g)])
            hip = pel + Rp @ np.array([0, (HIP_Y if fo == 0 else -HIP_Y), HIP_DZ])
            phi, hy, kn, err = leg_ik(hip, Rp, ank)
            reach_err.append(err)
            loc[fo] = (Rp.T @ (ank - hip))[0]
            q[f"{side}_hip_x"] = phi
            q[f"{side}_hip_y"] = hy
            q[f"{side}_knee"] = kn
            q[f"{side}_ankle_y"] = g + pitch - (hy - kn)
            q[f"{side}_ankle_x"] = -phi - roll
        A = 0.65 * d["sf"]
        base_a = 0.15
        arm = {"left": base_a + A * float(np.clip(loc[1] / 0.4, -1, 1)), "right": base_a + A * float(np.clip(loc[0] / 0.4, -1, 1))}
        for side, sg in (("left", 1), ("right", -1)):
            y = arm[side]
            y = y * (1 - d["cl"]) + 0.95 * d["cl"]
            y = y * (1 - d["cw"]) + 0.55 * d["cw"]
            y = y * (1 - jw) + 1.45 * jw
            q[f"{side}_shoulder_y"] = y
            q[f"{side}_shoulder_x"] = sg * (0.12 + 0.22 * jw + 0.08 * d["cl"])
            q[f"{side}_elbow"] = 0.22 + 0.25 * d["sf"] + 0.3 * jw + 0.15 * d["cl"]
        q["abdomen_y"] = 0.06 + 0.08 * d["sf"] + CROUCH["lean"] * d["cw"] + 0.12 * d["cl"] + 0.05 * jw
        q["abdomen_z"] = 0.15 * d["sf"] * float(np.clip((loc[0] - loc[1]) / 0.8, -1, 1))
        q["abdomen_x"] = -0.4 * roll
        P, R = rig.fk(pel, Rp, q)
        for i in range(len(BODIES)):
            poses[k, i, :3] = P[i]
            poses[k, i, 3:] = quat_wxyz(R[i])
        qlog.append(q)
    return dict(poses=poses, ts=ts, rig=rig, track=tr, reach_err=np.array(reach_err), qlog=qlog, data=data)


def check_pose_qa(res: dict, every: int = 6) -> dict:
    """Check foot-to-ground penetration and capsule-vs-box obstacle clearances along a parkour rollout."""
    rig, poses, tr = res["rig"], res["poses"], res["track"]
    obst = [b for b in tr.boxes if not b["name"].startswith(("wall_", "root_"))]
    a, b, r = tr.trunk["a"], tr.trunk["b"], tr.trunk["r"]
    ab = b - a
    worst = dict(obstacle=0.0, foot_ground=0.0, trunk=0.0)
    bad_foot, bad_obst, frames = 0, 0, 0
    centers = np.array([bx["c"][:2] for bx in obst] + [(a[:2] + b[:2]) / 2])
    for k in range(0, len(poses), max(1, every)):
        P = poses[k, :, :3].astype(float)
        R = np.array([R_from_quat(poses[k, i, 3:]) for i in range(len(P))])
        frames += 1
        for side in ("left", "right"):
            sole = rig.sole_points(P, R, side)
            h = tr.height(sole[:, 0], sole[:, 1], fallback=-9.0)
            pen = float((h - sole[:, 2]).max())
            worst["foot_ground"] = max(worst["foot_ground"], pen)
            bad_foot += pen > 0.02
        hit = 0.0
        if np.min(np.linalg.norm(centers - P[0, :2], axis=1)) <= 5.0:
            for bx in obst:
                c, yaw, hbox = bx["c"], bx["yaw"], bx["h"]
                ca, sa = math.cos(yaw), math.sin(yaw)
                d = P - c
                lx = ca * d[:, 0] + sa * d[:, 1]
                ly = -sa * d[:, 0] + ca * d[:, 1]
                q = np.stack([np.abs(lx), np.abs(ly), np.abs(d[:, 2])], 1) - hbox
                dist = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0)
                hit = max(hit, float((0.06 - dist).max()))
            tt = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
            dd = np.linalg.norm(P - (a + tt[:, None] * ab), axis=1)
            worst["trunk"] = max(worst["trunk"], float((r + 0.06 - dd).max()))
            worst["obstacle"] = max(worst["obstacle"], hit)
            bad_obst += hit > 0.02
    return {
        "max_foot_ground_penetration_m": round(worst["foot_ground"], 3),
        "max_obstacle_penetration_m": round(worst["obstacle"], 3),
        "max_trunk_penetration_m": round(worst["trunk"], 3),
        "frames_checked": frames,
        "frames_foot_in_ground_over_2cm": int(bad_foot),
        "frames_in_obstacle_over_2cm": int(bad_obst),
    }


def make_parkour_animation(output: str | Path, qa: bool = True, qa_every: int = 8) -> dict:
    """Solve & save ``trajectory.npz`` / ``trajectory.json`` / ``animation_report.json`` in ``output``."""
    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    m = _build_motion()
    res = solve_parkour(m)
    np.savez_compressed(out / "trajectory.npz", poses=res["poses"])
    (out / "trajectory.json").write_text(json.dumps(dict(
        bodies=BODIES, fps=FPS,
        recording="Authored kinematic parkour animation (footstep plan + two-link leg IK) on Ruins Runner course.",
        source="kits.robot.parkour",
    )), encoding="utf-8")
    report = dict(
        frames=int(len(res["poses"])),
        seconds=round(len(res["poses"]) / FPS, 1),
        fps=FPS,
        path_m=round(float(m["track"].length), 1),
        foot_targets_out_of_reach_over_2cm=int((res["reach_err"] > 0.02).sum()),
    )
    if qa:
        report["qa"] = check_pose_qa(res, every=qa_every)
    (out / "animation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
