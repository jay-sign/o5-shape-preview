"""A small continuous-control task with a lazy Gymnasium adapter."""
from __future__ import annotations

import math
import random
from typing import Any

from ..core import EpisodeResult


class PointNavigation:
    """Accelerate a damped point mass to a target in a bounded 2D plane.

    This task is intentionally simple: it exercises a continuous observation
    and action space without requiring MuJoCo or a renderer. It is a software
    integration example, not a calibrated physical model.
    """

    def __init__(self, *, max_steps: int = 160, dt: float = 0.05) -> None:
        self.max_steps = max_steps
        self.dt = dt
        self.goal = (0.8, 0.8)
        self.position = (0.0, 0.0)
        self.velocity = (0.0, 0.0)
        self.steps = 0
        self.action_dim = 2
        self.observation_dim = 4
        self._rng = random.Random()

    def reset(self, *, seed: int) -> tuple[list[float], dict[str, Any]]:
        self._rng = random.Random(seed)
        self.position = (self._rng.uniform(-0.9, -0.5), self._rng.uniform(-0.9, -0.5))
        self.velocity = (0.0, 0.0)
        self.steps = 0
        return self._observation(), {"position": list(self.position), "goal": list(self.goal)}

    def _observation(self) -> list[float]:
        return [*self.position, *self.velocity]

    def step(self, action: Any) -> EpisodeResult:
        try:
            ax, ay = float(action[0]), float(action[1])
        except (TypeError, ValueError, IndexError) as exc:
            raise ValueError("action must contain two continuous values") from exc
        if not (math.isfinite(ax) and math.isfinite(ay)):
            raise ValueError("action values must be finite")
        ax, ay = max(-1.0, min(1.0, ax)), max(-1.0, min(1.0, ay))
        old_x, old_y = self.position
        vx = 0.92 * self.velocity[0] + 1.2 * ax * self.dt
        vy = 0.92 * self.velocity[1] + 1.2 * ay * self.dt
        x = max(-1.0, min(1.0, old_x + vx * self.dt))
        y = max(-1.0, min(1.0, old_y + vy * self.dt))
        self.velocity = (vx, vy)
        self.position = (x, y)
        self.steps += 1
        old_distance = math.dist((old_x, old_y), self.goal)
        distance = math.dist(self.position, self.goal)
        terminated = distance <= 0.10
        truncated = self.steps >= self.max_steps and not terminated
        reward = (old_distance - distance) - 0.01 * (ax * ax + ay * ay)
        if terminated:
            reward += 1.0
        return EpisodeResult(
            observation=self._observation(),
            reward=reward,
            terminated=terminated,
            truncated=truncated,
            info={"position": list(self.position), "distance_to_goal": distance, "success": terminated},
        )

    def close(self) -> None:
        """The point-navigation task has no external resources to release."""

    def gymnasium(self):
        """Return a Gymnasium adapter; import Gymnasium only when requested."""
        try:
            import gymnasium as gym
            import numpy as np
        except ModuleNotFoundError as exc:
            raise RuntimeError("install the optional extra with `pip install -e '.[rl]'` to use Gymnasium") from exc

        environment = self

        class PointNavigationGymnasium(gym.Env):
            metadata = {"render_modes": []}

            def __init__(self) -> None:
                super().__init__()
                self.observation_space = gym.spaces.Box(
                    low=np.asarray([-1.0, -1.0, -2.0, -2.0], dtype=np.float32),
                    high=np.asarray([1.0, 1.0, 2.0, 2.0], dtype=np.float32),
                    dtype=np.float32,
                )
                self.action_space = gym.spaces.Box(low=-1.0, high=1.0, shape=(2,), dtype=np.float32)

            def reset(self, *, seed: int | None = None, options: dict | None = None):
                super().reset(seed=seed)
                actual_seed = int(self.np_random.integers(0, 2**32 - 1)) if seed is None else seed
                observation, info = environment.reset(seed=actual_seed)
                return np.asarray(observation, dtype=np.float32), info

            def step(self, action):
                result = environment.step(action)
                return (
                    np.asarray(result.observation, dtype=np.float32),
                    float(result.reward),
                    result.terminated,
                    result.truncated,
                    dict(result.info),
                )

            def close(self):
                environment.close()

        return PointNavigationGymnasium()

