"""Vectorised terrain-driving simulator (numpy only).

World   : 40 x 40 m arena, height-field terrain (1 m grid), circular obstacles.
Car     : bicycle-model steering, throttle/brake, gravity pulls it up/down slopes,
          rolls over on steep side slopes, crashes into obstacles / arena edge.
Sensing : everything is egocentric (relative to the car), so the policy never
          sees absolute coordinates -> it cannot memorise a map or a route.

State arrays are shaped (P, K): P policies x K scenarios, simulated in lock-step.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np

L = 40.0                  # arena size (m)
G = 41                    # height-map grid points per side (1 m spacing)
DT = 0.1                  # seconds per step
WHEELBASE = 2.0
CAR_R = 1.0               # car collision radius (m)
MAX_STEER = 0.55          # rad
MAX_THROTTLE = 5.0        # m/s^2
GRAV = 9.81
DRAG = 0.25
V_MIN, V_MAX = -3.0, 7.0
HAZARD = 0.5              # slope (rise/run) above which terrain counts as "blocked" for sensing
ROLLOVER = 0.65           # side-slope that flips the car
CLIFF = 1.1               # any slope this steep is a crash
GOAL_R = 2.0

N_RAYS = 11
RAY_SPAN = np.deg2rad(100.0)
RAY_STEP = 1.2
RAY_N = 10                # ray range = 12 m
RAY_RANGE = RAY_STEP * RAY_N
N_OBS = 3 + 1 + 2 + 2 + 2 + N_RAYS     # = 21 sensor inputs
N_ACT = 2                               # steer, throttle

_X, _Y = np.meshgrid(np.arange(G, dtype=float), np.arange(G, dtype=float))


@dataclass
class Difficulty:
    """How nasty the randomly generated worlds are."""
    max_obstacles: int = 10
    roughness: float = 1.0        # 0 = flat ground, 1 = hills that include impassable slopes
    min_goal_dist: float = 8.0
    max_goal_dist: float = 55.0

    @classmethod
    def at(cls, d: float) -> "Difficulty":
        """Curriculum helper: d in [0,1] -> from easy to the full training range."""
        return cls(max_obstacles=int(round(2 + 8 * d)), roughness=0.25 + 0.75 * d,
                   min_goal_dist=8.0, max_goal_dist=16.0 + 39.0 * d)


EASY = Difficulty(max_obstacles=3, roughness=0.3, max_goal_dist=30.0)
NORMAL = Difficulty()                                              # training range
HARD = Difficulty(max_obstacles=14, roughness=1.3, min_goal_dist=20.0)     # beyond training
EXTREME = Difficulty(max_obstacles=18, roughness=1.5, min_goal_dist=25.0)  # far beyond training


def terrain_from_hills(hills) -> np.ndarray:
    """hills: array (K, H, 4) of [cx, cy, amplitude, sigma] -> heights (K, G, G)."""
    h = np.asarray(hills, float)
    d2 = (_X[None, None] - h[:, :, 0, None, None]) ** 2 + (_Y[None, None] - h[:, :, 1, None, None]) ** 2
    return (h[:, :, 2, None, None] * np.exp(-d2 / (2 * h[:, :, 3, None, None] ** 2))).sum(1)


def finish_scenario(height, obstacles, start, goal, heading) -> Dict[str, np.ndarray]:
    """Derive slope grids etc. from raw ingredients. All arrays have leading dim K."""
    height = np.asarray(height, float)
    gy, gx = np.gradient(height, axis=(1, 2))
    return dict(height=height, gx=gx, gy=gy, smag=np.hypot(gx, gy),
                obs=np.asarray(obstacles, float), start=np.asarray(start, float),
                goal=np.asarray(goal, float), heading=np.asarray(heading, float))


def _free_points(pts, obs, smag, margin=0.8, max_slope=0.35):
    K = pts.shape[0]
    d2 = ((pts[:, :, None, :] - obs[:, None, :, :2]) ** 2).sum(-1)
    near = (d2 < (obs[:, None, :, 2] + CAR_R + margin) ** 2).any(-1)
    ix = np.clip(np.rint(pts[..., 0]).astype(int), 0, G - 1)
    iy = np.clip(np.rint(pts[..., 1]).astype(int), 0, G - 1)
    steep = smag[np.arange(K)[:, None], iy, ix] > max_slope
    return ~near & ~steep


def solvable(scen: Dict[str, np.ndarray]) -> np.ndarray:
    """Is there ANY path (4-connected on the 1 m grid) from start to goal avoiding
    obstacles and steep slopes? Keeps impossible worlds out of training/testing."""
    K = scen["start"].shape[0]
    obs = scen["obs"]
    d2 = (_X[None, None] - obs[:, :, 0, None, None]) ** 2 + (_Y[None, None] - obs[:, :, 1, None, None]) ** 2
    blocked = (d2 < (obs[:, :, 2, None, None] + CAR_R + 0.3) ** 2).any(1)
    free = ~blocked & (scen["smag"] < HAZARD)
    free[:, 0, :] = free[:, -1, :] = free[:, :, 0] = free[:, :, -1] = False
    ar = np.arange(K)
    si = np.clip(np.rint(scen["start"]).astype(int), 0, G - 1)
    gi = np.clip(np.rint(scen["goal"]).astype(int), 0, G - 1)
    free[ar, si[:, 1], si[:, 0]] = True
    free[ar, gi[:, 1], gi[:, 0]] = True
    reach = np.zeros_like(free)
    reach[ar, si[:, 1], si[:, 0]] = True
    for _ in range(400):
        n = reach.copy()
        n[:, 1:, :] |= reach[:, :-1, :]
        n[:, :-1, :] |= reach[:, 1:, :]
        n[:, :, 1:] |= reach[:, :, :-1]
        n[:, :, :-1] |= reach[:, :, 1:]
        n &= free
        if (n == reach).all():
            break
        reach = n
    return reach[ar, gi[:, 1], gi[:, 0]]


def random_scenarios(K: int, diff: Difficulty, rng: np.random.Generator,
                     only_solvable: bool = True) -> Dict[str, np.ndarray]:
    """Generate K random worlds: new terrain, obstacles, start, goal, heading."""
    out, have = [], 0
    while have < K:
        n = K - have if not only_solvable else int((K - have) * 1.3) + 4
        s = _random_batch(n, diff, rng)
        if only_solvable:
            ok = solvable(s)
            s = {k: v[ok] for k, v in s.items()}
        out.append(s)
        have += s["start"].shape[0]
    return {k: np.concatenate([o[k] for o in out])[:K] for k in out[0]}


def _random_batch(K, diff, rng):
    H = 10
    hills = np.stack([rng.uniform(-5, L + 5, (K, H)), rng.uniform(-5, L + 5, (K, H)),
                      rng.uniform(-1, 1, (K, H)) * 5.0 * (diff.roughness * rng.uniform(0.2, 1.0, (K, 1))),
                      rng.uniform(3.5, 9.0, (K, H))], axis=-1)
    height = terrain_from_hills(hills)

    M = max(diff.max_obstacles, 1)
    n_obs = rng.integers(0, diff.max_obstacles + 1, K)
    obs = np.zeros((K, M, 3))
    obs[..., :2] = rng.uniform(3, L - 3, (K, M, 2))
    obs[..., 2] = rng.uniform(1.0, 3.0, (K, M))
    unused = np.arange(M)[None, :] >= n_obs[:, None]
    obs[unused] = [-100.0, -100.0, 0.0]

    gy, gx = np.gradient(height, axis=(1, 2))
    smag = np.hypot(gx, gy)

    C = 80
    ar = np.arange(K)
    sc = rng.uniform(3, L - 3, (K, C, 2))
    gc = rng.uniform(3, L - 3, (K, C, 2))
    sv, gv = _free_points(sc, obs, smag), _free_points(gc, obs, smag)
    si = np.argmax(rng.random((K, C)) * sv, axis=1)
    start = sc[ar, si]
    dist = np.linalg.norm(gc - start[:, None, :], axis=-1)
    ok = gv & (dist >= diff.min_goal_dist) & (dist <= diff.max_goal_dist)
    gi = np.argmax(rng.random((K, C)) * ok, axis=1)
    goal = gc[ar, gi]
    valid = sv[ar, si] & ok[ar, gi]
    heading = rng.uniform(0, 2 * np.pi, K)
    s = finish_scenario(height, obs, start, goal, heading)
    return {k: v[valid] for k, v in s.items()}


def _bilinear(grid, k, x, y):
    x = np.clip(x, 0.0, G - 1.001)
    y = np.clip(y, 0.0, G - 1.001)
    x0 = x.astype(int)
    y0 = y.astype(int)
    fx, fy = x - x0, y - y0
    return ((1 - fx) * (1 - fy) * grid[k, y0, x0] + fx * (1 - fy) * grid[k, y0, x0 + 1]
            + (1 - fx) * fy * grid[k, y0 + 1, x0] + fx * fy * grid[k, y0 + 1, x0 + 1])


class CarSim:
    """P policies x K scenarios simulated simultaneously."""

    def __init__(self, scen: Dict[str, np.ndarray], P: int = 1, record: bool = False):
        self.s = scen
        self.P = P
        self.K = scen["start"].shape[0]
        self.k = np.arange(self.K)[None, :]
        shape = (P, self.K)
        self.x = np.broadcast_to(scen["start"][:, 0], shape).copy()
        self.y = np.broadcast_to(scen["start"][:, 1], shape).copy()
        self.th = np.broadcast_to(scen["heading"], shape).copy()
        self.v = np.zeros(shape)
        self.prev = np.zeros(shape + (2,))
        self.alive = np.ones(shape, bool)
        self.success = np.zeros(shape, bool)
        self.crash = np.zeros(shape, int)               # 0 none, 1 obstacle, 2 edge, 3 rollover/cliff
        self.t_goal = np.full(shape, np.nan)
        self.t = 0
        self.goal = scen["goal"]
        self.d0 = np.hypot(self.goal[:, 0] - scen["start"][:, 0], self.goal[:, 1] - scen["start"][:, 1])[None, :]
        self.record = record
        self.traj = [] if record else None
        self._rec()

    def _rec(self):
        if self.record:
            self.traj.append(np.stack([self.x, self.y, self.th], -1).copy())

    def _slopes(self, x, y, th):
        gx = _bilinear(self.s["gx"], self.k, x, y)
        gy = _bilinear(self.s["gy"], self.k, x, y)
        c, s = np.cos(th), np.sin(th)
        return gx * c + gy * s, -gx * s + gy * c, np.hypot(gx, gy)

    def observe(self) -> np.ndarray:
        x, y, th = self.x, self.y, self.th
        dx, dy = self.goal[None, :, 0] - x, self.goal[None, :, 1] - y
        dist = np.hypot(dx, dy)
        bearing = np.arctan2(dy, dx) - th
        along, lat, _ = self._slopes(x, y, th)
        c, s = np.cos(th), np.sin(th)
        a3, _, _ = self._slopes(x + 3 * c, y + 3 * s, th)
        a6, _, _ = self._slopes(x + 6 * c, y + 6 * s, th)

        rel = np.linspace(-RAY_SPAN, RAY_SPAN, N_RAYS)
        ang = th[..., None] + rel
        ds = RAY_STEP * np.arange(1, RAY_N + 1)
        px = x[..., None, None] + np.cos(ang)[..., None] * ds
        py = y[..., None, None] + np.sin(ang)[..., None] * ds
        ox, oy, orad = self.s["obs"][..., 0], self.s["obs"][..., 1], self.s["obs"][..., 2]
        d2 = (px[..., None] - ox[None, :, None, None, :]) ** 2 + (py[..., None] - oy[None, :, None, None, :]) ** 2
        blocked = (d2 < (orad[None, :, None, None, :] + CAR_R + 0.3) ** 2).any(-1)
        blocked |= (px < CAR_R) | (px > L - CAR_R) | (py < CAR_R) | (py > L - CAR_R)
        ix = np.clip(np.rint(px).astype(int), 0, G - 1)
        iy = np.clip(np.rint(py).astype(int), 0, G - 1)
        blocked |= self.s["smag"][self.k[..., None, None], iy, ix] > HAZARD
        first = np.argmax(blocked, -1)
        hit = blocked.any(-1)
        rays = 1.0 - np.where(hit, (first + 1) * RAY_STEP, RAY_RANGE) / RAY_RANGE

        f = np.stack([np.cos(bearing), np.sin(bearing), np.tanh(dist / 20.0), self.v / V_MAX,
                      np.clip(along / 0.5, -2, 2), np.clip(lat / 0.5, -2, 2),
                      np.clip(a3 / 0.5, -2, 2), np.clip(a6 / 0.5, -2, 2),
                      self.prev[..., 0], self.prev[..., 1]], -1)
        return np.concatenate([f, rays], -1)

    def step(self, act: np.ndarray):
        act = np.clip(act, -1.0, 1.0)
        al = self.alive
        steer, thr = act[..., 0], act[..., 1]
        along, _, _ = self._slopes(self.x, self.y, self.th)
        sinp = along / np.sqrt(1 + along ** 2)
        acc = MAX_THROTTLE * thr - GRAV * sinp - DRAG * self.v
        v_new = np.clip(self.v + acc * DT, V_MIN, V_MAX)
        th_new = self.th + self.v / WHEELBASE * np.tan(steer * MAX_STEER) * DT
        x_new = self.x + v_new * np.cos(th_new) * DT
        y_new = self.y + v_new * np.sin(th_new) * DT

        self.v = np.where(al, v_new, 0.0)
        self.th = np.where(al, th_new, self.th)
        self.x = np.where(al, x_new, self.x)
        self.y = np.where(al, y_new, self.y)
        self.prev = np.where(al[..., None], act, self.prev)
        self.t += 1

        ox, oy, orad = self.s["obs"][..., 0], self.s["obs"][..., 1], self.s["obs"][..., 2]
        d2 = (self.x[..., None] - ox[None]) ** 2 + (self.y[..., None] - oy[None]) ** 2
        hit_obs = (d2 < (orad[None] + CAR_R) ** 2).any(-1)
        edge = (self.x < CAR_R) | (self.x > L - CAR_R) | (self.y < CAR_R) | (self.y > L - CAR_R)
        _, lat, mag = self._slopes(self.x, self.y, self.th)
        flip = (np.abs(lat) > ROLLOVER) | (mag > CLIFF)
        reached = np.hypot(self.goal[None, :, 0] - self.x, self.goal[None, :, 1] - self.y) < GOAL_R

        newly_ok = al & reached & ~hit_obs
        crash = al & ~newly_ok & (hit_obs | edge | flip)
        self.crash = np.where(crash, np.where(hit_obs, 1, np.where(edge, 2, 3)), self.crash)
        self.success |= newly_ok
        self.t_goal = np.where(newly_ok, self.t, self.t_goal)
        self.alive = al & ~newly_ok & ~crash
        self.v = np.where(self.alive, self.v, 0.0)
        self._rec()

    def fitness(self, max_steps: int, crash_penalty: float = 0.3) -> np.ndarray:
        d = np.hypot(self.goal[None, :, 0] - self.x, self.goal[None, :, 1] - self.y)
        prog = np.clip((self.d0 - d) / self.d0, -0.5, 1.0)
        speed_bonus = 0.5 * (1.0 - np.nan_to_num(self.t_goal, nan=max_steps) / max_steps)
        return prog + self.success * (1.0 + speed_bonus) - crash_penalty * (self.crash > 0)


def rollout(policy, scen, P=1, max_steps=350, record=False) -> CarSim:
    """policy(obs[P,K,N_OBS]) -> actions[P,K,2]"""
    sim = CarSim(scen, P, record)
    obs = sim.observe()
    for _ in range(max_steps):
        sim.step(policy(obs))
        if not sim.alive.any():
            break
        obs = sim.observe()
    return sim
