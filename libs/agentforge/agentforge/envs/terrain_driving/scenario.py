"""Plain-Python API: describe a world, load the trained driver, let it drive.

    from carnav import Scenario, Driver

    world = (Scenario.flat()
             .set_start(5, 5, heading_deg=90)
             .set_goal(35, 34)
             .add_hill(20, 20, height=4, width=6)          # morph the terrain
             .add_obstacle(18, 18, radius=2.5))            # drop obstacles anywhere

    driver = Driver()                                      # bundled trained weights
    result = driver.drive(world)
    print(result.success, result.reason, result.seconds)
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

import numpy as np

from . import sim
from .model import load_model

L, G = sim.L, sim.G


@dataclass
class DriveResult:
    success: bool
    reason: str                 # reached / obstacle / edge / rollover / timeout
    steps: int
    seconds: float
    path: np.ndarray            # (T, 3) columns: x, y, heading
    goal_distance: float        # distance to the goal at the end of the run

    def __repr__(self):
        return (f"DriveResult(success={self.success}, reason='{self.reason}', "
                f"seconds={self.seconds:.1f}, final_distance={self.goal_distance:.1f}m)")


class Scenario:
    """A 40 x 40 m world: terrain height-map, circular obstacles, start pose, goal."""

    def __init__(self, height: Optional[np.ndarray] = None,
                 obstacles: Sequence[Tuple[float, float, float]] = (),
                 start: Tuple[float, float] = (6.0, 6.0), goal: Tuple[float, float] = (34.0, 34.0),
                 heading_deg: float = 45.0):
        self.height = np.zeros((G, G)) if height is None else np.asarray(height, float).copy()
        if self.height.shape != (G, G):
            raise ValueError(f"height must have shape ({G}, {G}) (1 m grid over {L:.0f} x {L:.0f} m)")
        self.obstacles: List[Tuple[float, float, float]] = [tuple(map(float, o)) for o in obstacles]
        self.start = tuple(map(float, start))
        self.goal = tuple(map(float, goal))
        self.heading_deg = float(heading_deg)

    @classmethod
    def flat(cls) -> "Scenario":
        return cls()

    @classmethod
    def random(cls, seed: Optional[int] = None, difficulty: sim.Difficulty = sim.NORMAL) -> "Scenario":
        b = sim.random_scenarios(1, difficulty, np.random.default_rng(seed))
        obs = [tuple(o) for o in b["obs"][0] if o[2] > 0]
        return cls(b["height"][0], obs, tuple(b["start"][0]), tuple(b["goal"][0]),
                   float(np.rad2deg(b["heading"][0])))

    @classmethod
    def from_world_2d(cls, plan) -> "Scenario":
        """Build a 40 x 40 m driving Scenario from a ``kernel.world_2d.Plan2D`` map (maze/rooms/terrain/streets)."""
        height = np.zeros((G, G), dtype=float)
        obstacles: List[Tuple[float, float, float]] = []
        sx = L / max(1.0, float(plan.width))
        sy = L / max(1.0, float(plan.height))
        for x, y, w, h, role, _ in getattr(plan, "rects", ()):
            cx = (x + 0.5 * w) * sx
            cy = (y + 0.5 * h) * sy
            rx, ry = 0.5 * w * sx, 0.5 * h * sy
            if role in ("wall", "building"):
                # Place circular obstacle(s) along elongated wall/building footprints
                span = max(rx, ry)
                r_use = float(np.clip(min(rx, ry), 0.7, 3.2))
                if span > r_use * 2.0 and rx >= ry:
                    n = min(6, max(2, int(round(rx / max(r_use, 0.8)))))
                    for px in np.linspace(cx - rx + r_use, cx + rx - r_use, n):
                        obstacles.append((float(px), float(cy), r_use))
                elif span > r_use * 2.0 and ry > rx:
                    n = min(6, max(2, int(round(ry / max(r_use, 0.8)))))
                    for py in np.linspace(cy - ry + r_use, cy + ry - r_use, n):
                        obstacles.append((float(cx), float(py), r_use))
                else:
                    obstacles.append((float(cx), float(cy), r_use))
            elif role in ("rock", "forest", "water"):
                amp = 2.6 if role == "rock" else (-1.2 if role == "water" else 1.2)
                sig = max(1.8, min(5.5, 0.6 * max(w * sx, h * sy)))
                height += sim.terrain_from_hills([[[cx, cy, amp, sig]]])[0]
        start = ((plan.start[0] * sx, plan.start[1] * sy) if getattr(plan, "start", None) else (6.0, 6.0))
        goal = ((plan.goal[0] * sx, plan.goal[1] * sy) if getattr(plan, "goal", None) else (34.0, 34.0))
        dx, dy = goal[0] - start[0], goal[1] - start[1]
        hdg = float(np.rad2deg(np.arctan2(dy, dx))) if (dx or dy) else 45.0
        # Keep immediate start/goal pads obstacle-free
        clean_obs = [o for o in obstacles if min(np.hypot(o[0] - start[0], o[1] - start[1]), np.hypot(o[0] - goal[0], o[1] - goal[1])) > o[2] + 1.8][:18]
        return cls(height=height, obstacles=clean_obs, start=start, goal=goal, heading_deg=hdg)

    @classmethod
    def from_project_world(cls, project_dir) -> "Scenario":
        """Load the project's 2D world raster/svg if present, falling back to a random seed=0 terrain scenario."""
        from pathlib import Path
        from PIL import Image
        p = Path(project_dir)
        png_path = p / "world.png"
        if png_path.is_file():
            arr = np.asarray(Image.open(png_path).convert("L").resize((G, G)), dtype=float) / 255.0
            height = (1.0 - arr) * 2.2
            return cls(height=height, obstacles=[], start=(5.0, 5.0), goal=(35.0, 35.0), heading_deg=45.0)
        return cls.random(seed=0)

    def set_start(self, x, y, heading_deg: Optional[float] = None):
        self.start = (float(x), float(y))
        if heading_deg is not None:
            self.heading_deg = float(heading_deg)
        return self

    def set_goal(self, x, y):
        self.goal = (float(x), float(y))
        return self

    def add_obstacle(self, x, y, radius=2.0):
        self.obstacles.append((float(x), float(y), float(radius)))
        return self

    def clear_obstacles(self):
        self.obstacles = []
        return self

    def add_hill(self, x, y, height=3.0, width=5.0):
        """Raise (height>0) or dig (height<0) a smooth Gaussian bump of the given width (m)."""
        self.height = self.height + sim.terrain_from_hills([[[x, y, height, width]]])[0]
        return self

    def set_height(self, height: np.ndarray):
        """Provide your own (41, 41) height map in metres."""
        self.height = np.asarray(height, float).copy()
        return self

    def to_batch(self):
        obs = np.zeros((1, max(len(self.obstacles), 1), 3))
        obs[..., :2] = -100.0
        for i, o in enumerate(self.obstacles):
            obs[0, i] = o
        return sim.finish_scenario(self.height[None], obs, [self.start], [self.goal],
                                   [np.deg2rad(self.heading_deg)])

    def check(self) -> List[str]:
        """Return a list of problems (empty = world looks fine and is solvable)."""
        b = self.to_batch()
        issues = []
        for name, (x, y) in (("start", self.start), ("goal", self.goal)):
            if not (sim.CAR_R < x < L - sim.CAR_R and sim.CAR_R < y < L - sim.CAR_R):
                issues.append(f"{name} is outside / too close to the arena edge")
            for ox, oy, r in self.obstacles:
                if np.hypot(x - ox, y - oy) < r + sim.CAR_R:
                    issues.append(f"{name} is inside an obstacle")
        if not issues and not sim.solvable(b)[0]:
            issues.append("no obstacle-free, gentle-slope route exists between start and goal")
        return issues

    def height_at(self, x, y):
        x = np.asarray(x, float)
        return sim._bilinear(self.to_batch()["height"], np.zeros(x.shape, int), x, np.asarray(y, float))


class Driver:
    """The trained model. ``Driver()`` loads the bundled weights."""

    def __init__(self, path: Optional[str] = None):
        if path is None:
            path = os.path.join(os.path.dirname(__file__), "weights", "best.npz")
        self.net, self.theta = load_model(path)

    def drive(self, scenario: Scenario, max_steps: int = 600) -> DriveResult:
        s = sim.rollout(self.net.policy(self.theta), scenario.to_batch(), P=1,
                        max_steps=max_steps, record=True)
        path = np.stack([t[0, 0] for t in s.traj])
        reasons = {0: "timeout", 1: "obstacle", 2: "edge", 3: "rollover"}
        ok = bool(s.success[0, 0])
        d = float(np.hypot(s.goal[0, 0] - s.x[0, 0], s.goal[0, 1] - s.y[0, 0]))
        return DriveResult(ok, "reached" if ok else reasons[int(s.crash[0, 0])], s.t, s.t * sim.DT, path, d)

    def drive_many(self, batch, max_steps: int = 350) -> sim.CarSim:
        """Fast bulk evaluation on a batch dict from sim.random_scenarios()."""
        return sim.rollout(self.net.policy(self.theta), batch, P=1, max_steps=max_steps)
