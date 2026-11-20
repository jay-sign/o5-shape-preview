"""Wheeled rover that learns to follow a route (slalom, oval track, obstacle field) and dodge obstacles.

This is a deliberately simple embodiment (a two-wheel differential-drive rover, not a legged robot or a humanoid):
it is the embodiment for which route following can be learned reliably in about a minute of evolution strategies.

`build_course(kind, seed)` makes waypoints plus obstacles; `RouteEnv` wraps a MuJoCo model of the rover on a flat
ground with those obstacles. The env follows the same protocol as `LocomotionEnv` (reset/step/obs_dim/n_act) so
`policy.train_es` / `policy.evaluate` work unchanged. `info["x"]` is route progress in metres, `info["fallen"]` is
"failed" (crashed too often or stuck).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import mujoco

from .cinema import outcome_banner

COURSES = ("slalom", "oval_track", "obstacle_field")

WHEEL_R = 0.12
HALF_TRACK = 0.27
MAX_WHEEL_RAD_S = 12.0          # about 1.4 m/s at the rim
CHECKPOINT_R = 0.75
RAY_ANGLES = np.radians([-90, -60, -30, 0, 30, 60, 90])
RAY_MAX = 3.0


@dataclass
class Course:
    kind: str
    waypoints: np.ndarray                      # (n, 2) in order; for loops the last connects back to the first
    obstacles: list[dict] = field(default_factory=list)    # {"type": "box"|"cylinder", "pos": (x,y), "size": (a,b), "yaw": rad}
    start: tuple[float, float, float] = (0.0, 0.0, 0.0)    # x, y, heading
    loop: bool = False
    laps: int = 1
    track_width: float = 0.0                   # >0 draws a painted track ribbon along the path

    def route(self) -> np.ndarray:
        """Full ordered list of checkpoints over all laps."""
        wp = self.waypoints
        return np.concatenate([wp] * self.laps) if self.loop and self.laps > 1 else wp

    def length(self) -> float:
        pts = np.vstack([np.array(self.start[:2])[None], self.route()])
        return float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))


def build_course(kind: str = "slalom", seed: int = 0, laps: int = 1, difficulty: float = 0.5) -> Course:
    """Waypoints + obstacles. `seed` jitters obstacle placement so training sees many variants."""
    if kind not in COURSES:
        raise ValueError(f"unknown course '{kind}'; choose from {list(COURSES)}")
    rng = np.random.default_rng(seed)
    d = float(np.clip(difficulty, 0.0, 1.0))
    obstacles: list[dict] = []
    if kind == "slalom":
        n = 5 + int(round(4 * d))
        xs = np.linspace(2.5, 2.5 + 2.8 * (n - 1), n)
        wps = []
        for i, x in enumerate(xs):
            side = 1 if i % 2 == 0 else -1
            wps.append((x, side * (1.35 + rng.uniform(-0.15, 0.15))))
            obstacles.append({"type": "cylinder", "pos": (x + rng.uniform(-0.2, 0.2), -side * 0.15), "size": (0.34, 0.5), "yaw": 0.0})
        wps.append((xs[-1] + 3.0, 0.0))
        return Course(kind, np.array(wps), obstacles, start=(0.0, 0.0, 0.0), loop=False, laps=1)
    if kind == "oval_track":
        a, b, n = 7.0, 4.0, 16
        th = np.linspace(0, 2 * math.pi, n, endpoint=False)
        wps = np.stack([a * np.sin(th), b * (1 - np.cos(th))], axis=1)         # closed oval through (0,0), heading +x
        wps = np.vstack([wps[1:], wps[:1]])                                     # finish by returning to the start point
        start = (0.0, 0.0, 0.0)
        n_obs = 2 + int(round(4 * d))
        for k in range(n_obs):                                                  # chicane blocks sitting on the racing line
            idx = (k * (len(wps) // max(n_obs, 1)) + 3) % len(wps)
            x, y = wps[idx]
            ang = math.atan2(*(wps[(idx + 1) % len(wps)] - wps[idx])[::-1])
            off = (0.45 if k % 2 == 0 else -0.45) + rng.uniform(-0.1, 0.1)
            obstacles.append({"type": "box", "pos": (x - math.sin(ang) * off, y + math.cos(ang) * off),
                              "size": (0.28, 0.28), "yaw": ang})
        return Course(kind, wps, obstacles, start=start, loop=True, laps=max(1, int(laps)), track_width=1.6)
    # obstacle_field
    n_wp = 4 + int(round(3 * d))
    wps = [(3.0 + 3.2 * i, float(rng.uniform(-1.8, 1.8))) for i in range(n_wp)]
    n_obs = 5 + int(round(8 * d))
    tries = 0
    while len(obstacles) < n_obs and tries < 400:
        tries += 1
        x, y = rng.uniform(1.8, wps[-1][0] - 1.0), rng.uniform(-2.6, 2.6)
        if min(math.hypot(x - wx, y - wy) for wx, wy in wps) < 1.2:
            continue
        if any(math.hypot(x - o["pos"][0], y - o["pos"][1]) < 0.9 for o in obstacles):
            continue
        shape = "box" if rng.random() < 0.5 else "cylinder"
        s = float(rng.uniform(0.22, 0.42))
        obstacles.append({"type": shape, "pos": (x, y), "size": (s, 0.5 if shape == "cylinder" else s), "yaw": float(rng.uniform(0, math.pi))})
    return Course(kind, np.array(wps), obstacles, start=(0.0, 0.0, 0.0), loop=False, laps=1)


def build_xml(course: Course) -> str:
    sx, sy, sh = course.start
    obs = []
    for i, o in enumerate(course.obstacles):
        x, y = o["pos"]; a, b = o["size"]
        if o["type"] == "box":
            obs.append(f'<geom name="obs_{i}" type="box" pos="{x:.3f} {y:.3f} {0.3:.2f}" size="{a:.3f} {a:.3f} 0.3" '
                       f'euler="0 0 {o["yaw"]:.3f}" material="obstacle"/>')
        else:
            obs.append(f'<geom name="obs_{i}" type="cylinder" pos="{x:.3f} {y:.3f} {b * 0.6:.2f}" size="{a:.3f} {b * 0.6:.2f}" material="obstacle"/>')
    marks = []
    route = course.waypoints
    for i, (x, y) in enumerate(route):
        marks.append(f'<geom name="wp_{i}" type="cylinder" pos="{x:.3f} {y:.3f} 0.004" size="{CHECKPOINT_R * 0.55:.2f} 0.004" '
                     f'contype="0" conaffinity="0" group="2" rgba="0.10 0.65 0.50 0.6"/>')
    ribbon = []
    if course.track_width > 0:
        pts = np.vstack([route, route[:1]]) if course.loop else route
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            L = math.hypot(x1 - x0, y1 - y0); yaw = math.atan2(y1 - y0, x1 - x0)
            ribbon.append(f'<geom type="box" pos="{mx:.3f} {my:.3f} 0.002" size="{L / 2 + 0.06:.3f} {course.track_width / 2:.2f} 0.002" '
                          f'euler="0 0 {yaw:.3f}" contype="0" conaffinity="0" group="2" rgba="0.16 0.17 0.21 1"/>')
    return f"""<mujoco model="rover_course">
  <compiler angle="radian"/>
  <option timestep="0.01" integrator="implicitfast"/>
  <visual><global offwidth="1280" offheight="720"/><quality shadowsize="4096"/><map znear="0.02" zfar="80"/>
    <headlight ambient="0.28 0.28 0.3" diffuse="0.35 0.35 0.35" specular="0 0 0"/></visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.62 0.76 0.92" rgb2="0.18 0.22 0.34" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.46 0.50 0.44" rgb2="0.40 0.44 0.39" width="256" height="256" mark="edge" markrgb="0.33 0.36 0.32"/>
    <material name="ground" texture="grid" texrepeat="60 60" reflectance="0.0"/>
    <material name="obstacle" rgba="0.93 0.42 0.25 1" specular="0.3"/>
  </asset>
  <worldbody>
    <light pos="4 -6 12" dir="-0.2 0.4 -1" directional="true" diffuse="0.55 0.55 0.5" specular="0.1 0.1 0.1" castshadow="true"/>
    <light pos="-4 6 10" dir="0.2 -0.3 -1" directional="true" diffuse="0.2 0.22 0.28" castshadow="false"/>
    <geom name="ground" type="plane" size="40 40 0.1" group="1" material="ground" friction="1.0 0.02 0.001"/>
    {''.join(ribbon)}
    {''.join(marks)}
    {''.join(obs)}
    <body name="rover" pos="{sx:.3f} {sy:.3f} 0.14" euler="0 0 {sh:.4f}">
      <freejoint name="root"/>
      <geom name="chassis" type="box" size="0.30 0.19 0.06" mass="5" rgba="0.2 0.5 0.85 1"/>
      <geom name="cab" type="box" pos="-0.05 0 0.09" size="0.16 0.15 0.04" mass="0.5" rgba="0.92 0.94 0.97 1" contype="0" conaffinity="0"/>
      <geom name="nose" type="box" pos="0.3 0 0.0" size="0.02 0.12 0.03" rgba="1 0.8 0.2 1" contype="0" conaffinity="0"/>
      <geom name="caster_f" type="sphere" pos="0.24 0 -0.10" size="0.04" friction="0.01 0.001 0.0001" priority="1" mass="0.1" rgba="0.3 0.3 0.3 1"/>
      <geom name="caster_r" type="sphere" pos="-0.24 0 -0.10" size="0.04" friction="0.01 0.001 0.0001" priority="1" mass="0.1" rgba="0.3 0.3 0.3 1"/>
      <body name="wheel_l" pos="0 {HALF_TRACK} -0.02">
        <joint name="wl" type="hinge" axis="0 1 0" damping="0.05"/>
        <geom name="wheel_l_g" type="cylinder" size="{WHEEL_R} 0.04" euler="1.5708 0 0" mass="0.4" friction="1.4 0.02 0.001" rgba="0.1 0.1 0.12 1"/>
      </body>
      <body name="wheel_r" pos="0 {-HALF_TRACK} -0.02">
        <joint name="wr" type="hinge" axis="0 1 0" damping="0.05"/>
        <geom name="wheel_r_g" type="cylinder" size="{WHEEL_R} 0.04" euler="1.5708 0 0" mass="0.4" friction="1.4 0.02 0.001" rgba="0.1 0.1 0.12 1"/>
      </body>
    </body>
  </worldbody>
  <actuator>
    <velocity name="lm" joint="wl" kv="1.2" forcerange="-1.6 1.6" ctrlrange="-{MAX_WHEEL_RAD_S} {MAX_WHEEL_RAD_S}"/>
    <velocity name="rm" joint="wr" kv="1.2" forcerange="-1.6 1.6" ctrlrange="-{MAX_WHEEL_RAD_S} {MAX_WHEEL_RAD_S}"/>
  </actuator>
</mujoco>"""


def _wrap(a: float) -> float:
    return (a + math.pi) % (2 * math.pi) - math.pi


class RouteEnv:
    """Gym-like env. action = (left, right) wheel speed in [-1,1]. obs = goal bearing/distance, range scan, motion."""

    def __init__(self, course: Course, horizon_s: float | None = None, control_dt: float = 0.05, max_collision_steps: int = 40):
        self.course = course
        self.model = mujoco.MjModel.from_xml_string(build_xml(course))
        self.data = mujoco.MjData(self.model)
        self.sub = max(1, int(round(control_dt / self.model.opt.timestep)))
        self.dt = self.sub * self.model.opt.timestep
        self.route = course.route()
        self.total_length = course.length()
        # generous: enough time to finish at a third of top speed
        self.horizon_s = horizon_s or max(30.0, self.total_length / 0.45)
        self.horizon = int(self.horizon_s / self.dt)
        self.max_collision_steps = max_collision_steps
        self.n_act = 2
        self.rover_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "rover")
        self.obs_geoms = {i for i in range(self.model.ngeom)
                          if (mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_GEOM, i) or "").startswith("obs_")}
        self.geomgroup = np.array([1, 0, 0, 0, 0, 0], dtype=np.uint8)     # rays see obstacles only (group 0)
        self.obs_dim = len(self._obs())
        self.x0 = 0.0
        self.t = 0
        self.reset()

    # ---- state helpers -----------------------------------------------------------------
    def pose(self):
        q = self.data.qpos
        w, x, y, z = q[3:7]
        yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        return float(q[0]), float(q[1]), yaw

    def _scan(self, x, y, yaw):
        out = np.ones(len(RAY_ANGLES))
        gid = np.zeros(1, dtype=np.int32)
        for i, a in enumerate(RAY_ANGLES):
            vec = np.array([math.cos(yaw + a), math.sin(yaw + a), 0.0])
            d = mujoco.mj_ray(self.model, self.data, np.array([x, y, 0.2]), vec, self.geomgroup, 1, self.rover_id, gid)
            if d >= 0:
                out[i] = min(d, RAY_MAX) / RAY_MAX
        return out

    def _goal_features(self, x, y, yaw):
        feats = []
        for k in range(2):
            idx = min(self.next_idx + k, len(self.route) - 1)
            gx, gy = self.route[idx]
            bearing = _wrap(math.atan2(gy - y, gx - x) - yaw)
            dist = math.hypot(gx - x, gy - y)
            feats += [math.sin(bearing), math.cos(bearing)] + ([min(dist / 5.0, 2.0)] if k == 0 else [])
        return feats

    def _obs(self):
        x, y, yaw = self.pose()
        v = self.data.qvel
        fwd = float(v[0] * math.cos(yaw) + v[1] * math.sin(yaw))
        feats = self._goal_features(x, y, yaw) if hasattr(self, "next_idx") else [0.0] * 5
        scan = self._scan(x, y, yaw)
        return np.concatenate([feats, scan, [fwd / 1.5, float(v[5]) / 2.0]])

    def reset(self):
        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        self.next_idx = 0
        self.t = 0
        self.collision_steps = 0
        self.collisions = 0
        self._in_collision = False
        self.stuck_t = 0.0
        self.progress_m = 0.0
        self._best_dist = self._dist_to_goal()
        self.checkpoints = 0
        self.done_reason = ""
        return self._obs()

    def _dist_to_goal(self):
        x, y, _ = self.pose()
        gx, gy = self.route[min(self.next_idx, len(self.route) - 1)]
        return math.hypot(gx - x, gy - y)

    def _touching_obstacle(self) -> bool:
        d = self.data
        for i in range(d.ncon):
            c = d.contact[i]
            if (c.geom1 in self.obs_geoms) or (c.geom2 in self.obs_geoms):
                return True
        return False

    def step(self, action):
        a = np.clip(np.asarray(action, float), -1, 1)
        self.data.ctrl[:] = a * MAX_WHEEL_RAD_S
        for _ in range(self.sub):
            mujoco.mj_step(self.model, self.data)
        self.t += 1
        x, y, yaw = self.pose()
        reward = 0.0
        # progress towards the current checkpoint
        dist = self._dist_to_goal()
        reward += (self._best_dist - dist) * 1.5 if dist < self._best_dist else 0.0
        self._best_dist = min(self._best_dist, dist)
        if dist < CHECKPOINT_R and self.next_idx < len(self.route):
            seg_start = np.array(self.route[self.next_idx - 1]) if self.next_idx > 0 else np.array(self.course.start[:2])
            self.progress_m += float(np.linalg.norm(np.array(self.route[self.next_idx]) - seg_start))
            self.next_idx += 1; self.checkpoints += 1
            reward += 4.0
            self._best_dist = self._dist_to_goal() if self.next_idx < len(self.route) else 0.0
            self.stuck_t = 0.0
        touching = self._touching_obstacle()
        if touching:
            self.collision_steps += 1
            reward -= 0.4
            if not self._in_collision:
                self.collisions += 1; reward -= 2.0
        self._in_collision = touching
        reward -= 0.003 * float(np.mean(a ** 2))
        # stuck detection: no new best distance for 8 s
        self.stuck_t = 0.0 if dist <= self._best_dist + 1e-9 and reward > 0 else self.stuck_t + self.dt
        complete = self.next_idx >= len(self.route)
        tipped = not np.all(np.isfinite(self.data.qpos)) or self.data.qpos[2] < 0.05
        stuck = self.stuck_t > 9.0
        crashed = self.collision_steps >= self.max_collision_steps
        timeout = self.t >= self.horizon
        done = complete or tipped or stuck or crashed or timeout
        if done:
            self.done_reason = ("complete" if complete else "tipped over" if tipped else "stuck" if stuck
                                else "crashed" if crashed else "out of time")
            if complete:
                reward += 10.0
        partial = 0.0
        if not complete and self.next_idx < len(self.route):
            seg_start = np.array(self.route[self.next_idx - 1]) if self.next_idx > 0 else np.array(self.course.start[:2])
            seg = float(np.linalg.norm(np.array(self.route[self.next_idx]) - seg_start))
            partial = max(0.0, seg - dist)
        info = {"x": self.progress_m + partial, "fallen": bool(done and not complete), "complete": complete,
                "collisions": self.collisions, "checkpoints": self.checkpoints, "reason": self.done_reason,
                "energy": float(np.mean(a ** 2)), "time_s": self.t * self.dt}
        return self._obs(), reward, done, info


class RouteRecorder:
    """Chase camera that follows the rover's heading, with a HUD and a route minimap inset."""

    def __init__(self, env: RouteEnv, width: int = 640, height: int = 400, label: str = ""):
        self.env, self.w, self.h, self.label = env, width, height, label
        self.renderer = mujoco.Renderer(env.model, height, width)
        self.cam = mujoco.MjvCamera()
        self.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self.cam.distance, self.cam.elevation = 4.2, -26.0
        self._yaw = None
        self._look = None
        self.trail: list[tuple[float, float]] = []
        pts = np.vstack([np.array(env.course.start[:2])[None], env.course.waypoints] + (
            [np.array([[o["pos"][0], o["pos"][1]] for o in env.course.obstacles])] if env.course.obstacles else []))
        self.lo, self.hi = pts.min(0) - 1.5, pts.max(0) + 1.5

    def frame(self, status: str = ""):
        env = self.env
        x, y, yaw = env.pose()
        self._yaw = yaw if self._yaw is None else self._yaw + 0.12 * _wrap(yaw - self._yaw)
        look = np.array([x + 1.0 * math.cos(self._yaw), y + 1.0 * math.sin(self._yaw), 0.15])
        self._look = look if self._look is None else 0.8 * self._look + 0.2 * look
        self.cam.lookat[:] = self._look
        self.cam.azimuth = math.degrees(self._yaw)
        self.renderer.update_scene(env.data, self.cam)
        img = self.renderer.render().copy()
        self.trail.append((x, y))
        return self._overlay(img, status)

    def _overlay(self, img, status: str):
        try:
            from PIL import Image, ImageDraw
        except Exception:
            return img
        env = self.env
        im = Image.fromarray(img).convert("RGBA")
        d = ImageDraw.Draw(im, "RGBA")
        d.rectangle([0, 0, self.w, 28], fill=(12, 16, 26, 170))
        d.text((12, 8), self.label, fill=(255, 255, 255, 255))
        txt = f"checkpoint {min(env.checkpoints, len(env.route))}/{len(env.route)}  |  hits {env.collisions}  |  {env.t * env.dt:.1f}s"
        d.text((self.w - 12 - d.textlength(txt), 8), txt, fill=(255, 224, 140, 255))
        # minimap
        mw = mh = 132
        mx0, my0 = self.w - mw - 10, self.h - mh - 10
        d.rounded_rectangle([mx0, my0, mx0 + mw, my0 + mh], radius=8, fill=(10, 14, 22, 190), outline=(255, 255, 255, 60))
        span = np.maximum(self.hi - self.lo, 1e-6); sc = min((mw - 14) / span[0], (mh - 14) / span[1])
        cx = lambda px, py: (mx0 + 7 + (px - self.lo[0]) * sc, my0 + mh - 7 - (py - self.lo[1]) * sc)
        route = env.course.waypoints
        pts = [cx(*p) for p in (np.vstack([route, route[:1]]) if env.course.loop else route)]
        d.line(pts, fill=(120, 140, 170, 200), width=2)
        for o in env.course.obstacles:
            ox, oy = cx(*o["pos"]); r = max(2.0, o["size"][0] * sc)
            d.ellipse([ox - r, oy - r, ox + r, oy + r], fill=(237, 107, 64, 255))
        for i, (px, py) in enumerate(route):
            qx, qy = cx(px, py); done = i < env.checkpoints % max(len(route), 1) or env.checkpoints >= len(env.route)
            d.ellipse([qx - 3, qy - 3, qx + 3, qy + 3], fill=(60, 220, 170, 255) if done else (255, 200, 70, 255))
        if len(self.trail) > 1:
            d.line([cx(*p) for p in self.trail[-400:]], fill=(90, 160, 255, 220), width=2)
        rx, ry = cx(*self.trail[-1])
        d.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=(255, 255, 255, 255), outline=(40, 100, 220, 255))
        return np.asarray(im.convert("RGB"))

    def close(self):
        self.renderer.close()


def film_episode(env: RouteEnv, policy, label: str, width: int = 640, height: int = 400, lead_s: float = 1.0, tail_s: float = 2.2,
                 fps: int = 20):
    """Run one full episode (until it completes, fails or times out) and return frames with a lead-in and an outcome hold."""
    rec = RouteRecorder(env, width, height, label)
    obs = env.reset(); frames = [rec.frame()]
    done, info = False, {}
    while not done:
        obs, _, done, info = env.step(policy(obs))
        frames.append(rec.frame())
    rec.close()
    ok = bool(info.get("complete"))
    head = "ROUTE COMPLETE" if ok else info.get("reason", "stopped").upper()
    detail = f"{min(env.checkpoints, len(env.route))}/{len(env.route)} checkpoints  {env.collisions} hits  {info.get('time_s', 0):.1f}s"
    final = outcome_banner(frames[-1], ok, head, detail)
    return [frames[0]] * int(lead_s * fps) + frames + [final] * int(tail_s * fps), info
