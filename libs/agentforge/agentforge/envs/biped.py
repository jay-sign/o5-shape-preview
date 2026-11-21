"""A compact planar biped task for learning stable foot placement on rough ground."""
from __future__ import annotations

import math
import random
from typing import Any

from ..core import EpisodeResult


TERRAIN = ("flat", "uphill", "downhill", "rough", "step", "gap", "rock")
ACTION_NAMES = ("cautious", "walk", "high_step", "leap", "brace")
STRIDES = (0.46, 0.76, 0.68, 1.18, 0.12)
CLEARANCE = (0.22, 0.34, 0.78, 1.02, 0.16)
ENERGY = (0.025, 0.055, 0.095, 0.17, 0.018)


class BipedTerrain:
    """Finite-state locomotion proxy for Q-learning and visual rollouts.

    The state tracks the local surface class and a three-level torso-balance
    estimate. Actions choose stride, foot-clearance, and stabilization presets.
    This is a lightweight planar control task, not a rigid-body or MuJoCo model.
    """

    n_states = len(TERRAIN) * 3
    n_actions = len(ACTION_NAMES)
    max_steps = 90
    course_tiles = 36

    def __init__(self, *, course_tiles: int = 36, max_steps: int = 90) -> None:
        if course_tiles < 12 or max_steps < 1:
            raise ValueError("course_tiles must be at least 12 and max_steps must be positive")
        self.course_tiles = course_tiles
        self.max_steps = max_steps
        self._rng = random.Random()
        self.course: list[dict[str, Any]] = []
        self.x = 0.0
        self.tilt = 0.0
        self.steps = 0
        self._fallen = False

    def _make_course(self, seed: int) -> list[dict[str, Any]]:
        rng = random.Random(seed)
        # Every seed gets a new obstacle layout along the whole course. Keep the
        # start and finish safe, and guarantee enough hazards for the policy to
        # practice without making short custom courses impossible to generate.
        kinds = ["flat"] * self.course_tiles
        interior = list(range(2, self.course_tiles - 2))
        required = {
            "gap": max(1, round(self.course_tiles * 0.055)),
            "step": max(1, round(self.course_tiles * 0.08)),
            "rock": max(1, round(self.course_tiles * 0.08)),
            "rough": max(1, round(self.course_tiles * 0.12)),
            "uphill": max(1, round(self.course_tiles * 0.055)),
            "downhill": max(1, round(self.course_tiles * 0.055)),
        }
        while sum(required.values()) > len(interior):
            largest = max(required, key=required.get)
            required[largest] -= 1
        rng.shuffle(interior)
        assigned = interior[:sum(required.values())]
        offset = 0
        for kind, count in required.items():
            for index in assigned[offset:offset + count]:
                kinds[index] = kind
            offset += count
        for index in interior[offset:]:
            kinds[index] = rng.choices(TERRAIN, weights=(7, 1, 1, 2, 0.7, 0.5, 0.8), k=1)[0]
        heights = [0.0]
        course = []
        for index, kind in enumerate(kinds):
            start = heights[-1]
            if kind == "uphill":
                delta = rng.uniform(0.12, 0.23)
            elif kind == "downhill":
                delta = rng.uniform(-0.23, -0.12)
            elif kind == "step":
                delta = rng.uniform(0.28, 0.42)
            elif kind == "rough":
                delta = rng.uniform(-0.12, 0.12)
            else:
                delta = 0.0
            end = start + delta
            heights.append(end)
            course.append({"index": index, "kind": kind, "start_height": start, "end_height": end, "gap": kind == "gap"})
        return course

    def _terrain_index(self, x: float | None = None) -> int:
        return min(self.course_tiles - 1, max(0, int(self.x if x is None else x)))

    def _terrain_kind(self, x: float | None = None) -> str:
        return self.course[self._terrain_index(x)]["kind"]

    def _height_at(self, x: float) -> float:
        if x <= 0:
            return self.course[0]["start_height"]
        if x >= self.course_tiles:
            return self.course[-1]["end_height"]
        index = int(x)
        fraction = x - index
        tile = self.course[index]
        if tile["kind"] == "gap":
            return tile["start_height"]
        if tile["kind"] == "step":
            return tile["start_height"] if fraction < 0.26 else tile["end_height"]
        if tile["kind"] == "rough":
            ripple = 0.035 * math.sin(x * 16.0) + 0.018 * math.sin(x * 31.0)
            return tile["start_height"] + fraction * (tile["end_height"] - tile["start_height"]) + ripple
        return tile["start_height"] + fraction * (tile["end_height"] - tile["start_height"])

    def _balance_bin(self) -> int:
        return 0 if self.tilt < -0.16 else 2 if self.tilt > 0.16 else 1

    def _observation(self) -> int:
        return TERRAIN.index(self._terrain_kind()) * 3 + self._balance_bin()

    def _info(self, *, action: int | None = None, event: str | None = None, success: bool = False) -> dict[str, Any]:
        index = self._terrain_index()
        return {
            "x": self.x,
            "ground_height": self._height_at(self.x),
            "tilt": self.tilt,
            "stability": max(0.0, 1.0 - abs(self.tilt) / 0.85),
            "terrain_type": self._terrain_kind(),
            "terrain_index": index,
            "gait_phase": self.steps % 2,
            "action_name": ACTION_NAMES[action] if action is not None else "ready",
            "event": event,
            "success": success,
        }

    def reset(self, *, seed: int) -> tuple[int, dict[str, Any]]:
        self._rng = random.Random(seed)
        self.course = self._make_course(seed)
        self.x = 0.0
        self.tilt = 0.0
        self.steps = 0
        self._fallen = False
        return self._observation(), {"seed": seed, "course": self.course, **self._info()}

    def step(self, action: int) -> EpisodeResult:
        if self._fallen:
            raise RuntimeError("episode ended after a fall; call reset(seed=...) before stepping again")
        if not isinstance(action, int) or isinstance(action, bool) or not 0 <= action < self.n_actions:
            raise ValueError(f"action must be an integer from 0 to {self.n_actions - 1}")

        old_x = self.x
        tile = self.course[self._terrain_index()]
        kind = tile["kind"]
        stride = STRIDES[action]
        clearance = CLEARANCE[action]
        event = None
        impact = 0.0

        if kind == "step" and clearance < 0.55:
            stride *= 0.42
            impact += 0.25
            event = "toe_collision"
        elif kind == "gap" and action != 3:
            stride *= 0.34
            impact += 0.37
            event = "unsupported_step"
        elif kind == "rock" and clearance < 0.55:
            stride *= 0.58
            impact += 0.14
            event = "rock_contact"

        self.x = min(float(self.course_tiles), old_x + stride)
        slope = self._height_at(self.x) - self._height_at(old_x)
        if kind == "uphill":
            impact += 0.075 if action in (0, 2, 3) else 0.12
        elif kind == "downhill":
            impact += 0.09 if action in (0, 2, 4) else 0.14
        elif kind == "rough":
            impact += 0.10 * abs(math.sin((old_x + stride) * 16.0))

        control = (0.035, 0.018, 0.065, 0.045, 0.30)[action]
        if self.tilt < 0:
            control *= -1.0
        self.tilt = max(-1.0, min(1.0, 0.72 * self.tilt + 0.72 * slope + impact - control))
        self.steps += 1

        progress = self.x - old_x
        reward = 3.2 * progress + 0.22 * max(0.0, 1.0 - abs(self.tilt) / 0.85) - 0.42 * abs(self.tilt) - ENERGY[action]
        if event:
            reward -= impact * 1.5
        terminated = False
        success = False
        if abs(self.tilt) >= 0.85:
            self._fallen = True
            reward -= 6.0
            terminated = True
            event = "fall"
        elif self.x >= self.course_tiles:
            reward += 12.0
            terminated = True
            success = True
            event = "course_complete"
        truncated = self.steps >= self.max_steps and not terminated
        return EpisodeResult(
            observation=self._observation(),
            reward=float(reward),
            terminated=terminated,
            truncated=truncated,
            info=self._info(action=action, event=event, success=success),
        )

    def close(self) -> None:
        """The reference locomotion proxy has no external resources to release."""
